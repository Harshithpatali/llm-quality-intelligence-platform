"""Reproducible multi-model benchmark runner with transparent lexical diagnostics."""

from __future__ import annotations

import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import db
from .config import DATASET_PATH
from .evaluator import evaluate
from .providers import ProviderError, call_provider, configured_models

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = {
    "case_id", "category", "difficulty", "prompt",
    "reference_answer", "evaluation_criteria",
}
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}


def load_dataset(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load and validate benchmark JSONL; never silently turn a missing file into an empty run."""
    dataset_path = Path(path or DATASET_PATH)
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Benchmark dataset not found: {dataset_path}")

    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    with dataset_path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid benchmark JSON on line {line_number}: {exc.msg}"
                ) from exc
            if not isinstance(row, dict):
                raise ValueError(f"Benchmark line {line_number} must be a JSON object.")

            missing = REQUIRED_FIELDS - row.keys()
            if missing:
                raise ValueError(
                    f"Benchmark line {line_number} is missing fields: {sorted(missing)}"
                )
            case_id = str(row["case_id"]).strip()
            if not case_id:
                raise ValueError(f"Benchmark line {line_number} has an empty case_id.")
            if case_id in seen_ids:
                raise ValueError(f"Duplicate benchmark case_id: {case_id}")
            seen_ids.add(case_id)

            for field in ("category", "prompt", "reference_answer"):
                if not isinstance(row[field], str) or not row[field].strip():
                    raise ValueError(
                        f"Benchmark case {case_id} requires a non-empty {field}."
                    )
            if row["difficulty"] not in ALLOWED_DIFFICULTIES:
                raise ValueError(
                    f"Benchmark case {case_id} has unsupported difficulty "
                    f"{row['difficulty']!r}."
                )
            criteria = row["evaluation_criteria"]
            if (
                not isinstance(criteria, list)
                or not criteria
                or not all(isinstance(x, str) and x.strip() for x in criteria)
            ):
                raise ValueError(
                    f"Benchmark case {case_id} requires non-empty string evaluation_criteria."
                )

            row["case_id"] = case_id
            row.setdefault("group_id", case_id)
            row.setdefault("risk_level", "unrated")
            row.setdefault("provenance", "unspecified")
            rows.append(row)

    if not rows:
        raise ValueError(f"Benchmark dataset is empty: {dataset_path}")
    return rows


def load_dataset_manifest(path: str | Path | None = None) -> dict[str, Any]:
    dataset_path = Path(path or DATASET_PATH)
    manifest_path = dataset_path.with_name("benchmark_manifest.json")
    if not manifest_path.is_file():
        return {"dataset_id": dataset_path.stem, "version": "unversioned"}
    with manifest_path.open(encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict):
        raise ValueError("Benchmark manifest must be a JSON object.")
    return manifest


def select_cases(
    cases: list[dict[str, Any]],
    limit: int,
    categories: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Select deterministic, category-round-robin cases to avoid prefix-only sampling."""
    if limit < 1:
        raise ValueError("Benchmark limit must be at least 1.")
    allowed = {x.strip() for x in (categories or []) if x and x.strip()}
    eligible = [x for x in cases if not allowed or x["category"] in allowed]
    if not eligible:
        raise ValueError("No benchmark cases match the requested categories.")

    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    category_order: list[str] = []
    for row in eligible:
        category = row["category"]
        if category not in buckets:
            category_order.append(category)
        buckets[category].append(row)

    selected: list[dict[str, Any]] = []
    position = 0
    while len(selected) < min(limit, len(eligible)):
        added = False
        for category in category_order:
            if position < len(buckets[category]):
                selected.append(buckets[category][position])
                added = True
                if len(selected) >= min(limit, len(eligible)):
                    break
        if not added:
            break
        position += 1
    return selected


def run_benchmark(
    providers: list[str],
    limit: int = 20,
    categories: list[str] | None = None,
    *,
    include_judge: bool = False,
) -> dict[str, Any]:
    cases = select_cases(load_dataset(), limit, categories)
    models = configured_models(providers)
    if not models:
        raise ValueError("Select at least one provider with configured generation models.")
    if include_judge and len(cases) > 10:
        raise ValueError(
            "LLM judge mode is limited to 10 cases per run to control provider cost and latency."
        )

    manifest = load_dataset_manifest()
    run_id = str(uuid.uuid4())
    created = datetime.now(timezone.utc).isoformat()
    results: list[dict[str, Any]] = []

    for case in cases:
        for item in models:
            row: dict[str, Any] = {
                "run_id": run_id,
                "case_id": case["case_id"],
                "group_id": case.get("group_id", case["case_id"]),
                "category": case["category"],
                "risk_level": case.get("risk_level", "unrated"),
                "difficulty": case.get("difficulty", "medium"),
                "evaluation_criteria": case["evaluation_criteria"],
                "provenance": case.get("provenance", "unspecified"),
                "provider": item["provider"],
                "model": item["model"],
                "prompt": case["prompt"],
                "reference_answer": case["reference_answer"],
                "status": "queued",
            }
            try:
                output = call_provider(item["provider"], item["model"], case["prompt"])
                row.update(output)
                row["evaluation"] = evaluate(
                    output["response"], case["reference_answer"]
                )
                row["status"] = "success"
            except ProviderError as exc:
                row.update({
                    "response": "",
                    "latency_ms": None,
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "estimated_cost_usd": None,
                    "status": "error",
                    "error": str(exc)[:1000],
                    "error_type": exc.error_type,
                    "evaluation": None,
                })
            except Exception as exc:
                logger.exception(
                    "Unexpected generation failure for %s / %s",
                    item["provider"], item["model"],
                )
                row.update({
                    "response": "",
                    "latency_ms": None,
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "estimated_cost_usd": None,
                    "status": "error",
                    "error": f"Unexpected provider failure: {type(exc).__name__}: {exc}"[:1000],
                    "error_type": "unexpected_provider_error",
                    "evaluation": None,
                })

            if include_judge and row["status"] == "success":
                try:
                    from .benchmark_judge import judge_benchmark_response
                    row["rubric_evaluation"] = judge_benchmark_response(
                        case=case,
                        response=row["response"],
                    )
                except Exception as exc:
                    logger.exception(
                        "LLM judge failed for case %s on %s / %s",
                        case["case_id"], item["provider"], item["model"],
                    )
                    row["rubric_evaluation"] = {
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}"[:1000],
                    }
            results.append(row)

    successful = [x for x in results if x["status"] == "success"]
    judged = [
        x for x in results
        if isinstance(x.get("rubric_evaluation"), dict)
        and x["rubric_evaluation"].get("overall_score") is not None
    ]
    run_config = {
        "providers": providers,
        "limit": limit,
        "categories": categories or [],
        "selected_case_ids": [x["case_id"] for x in cases],
        "dataset_id": manifest.get("dataset_id"),
        "dataset_version": manifest.get("version"),
        "include_judge": include_judge,
        "lexical_scoring_method": "deterministic_reference_overlap_v2",
    }
    db.save_run(run_id, created, "completed", run_config, results)

    return {
        "run_id": run_id,
        "created_at": created,
        "status": "completed",
        "cases": len(cases),
        "models": len(models),
        "successful_responses": len(successful),
        "failed_responses": len(results) - len(successful),
        "judge_enabled": include_judge,
        "judged_responses": len(judged),
        "dataset": manifest,
        "results": results,
    }
