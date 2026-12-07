"""Build a leakage-safe, human-review calibration dataset from persisted traces.

The split is assigned at prompt-family level before any new human labels are collected.
This module never fabricates reviewer labels or adjudicated ground truth.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any


def _stable_bucket(seed: int, category: str, group_id: str) -> float:
    payload = f"{seed}|{category}|{group_id}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "big") / (2**64)


def _judge_fields(trace: dict[str, Any]) -> tuple[str, float, dict[str, Any]]:
    evaluation = trace.get("automated_evaluation")
    if not isinstance(evaluation, dict):
        raise ValueError(f"Trace {trace.get('trace_id')} has no automated rubric evaluation.")
    decision = str(evaluation.get("decision") or "").strip().casefold()
    if decision not in {"fail", "review", "pass"}:
        raise ValueError(f"Trace {trace.get('trace_id')} has an invalid judge decision.")
    score = evaluation.get("overall_score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= float(score) <= 100:
        raise ValueError(f"Trace {trace.get('trace_id')} judge score must be in [0, 100].")
    dimensions = evaluation.get("dimensions") or {}
    if not isinstance(dimensions, dict):
        raise ValueError(f"Trace {trace.get('trace_id')} judge dimensions must be an object.")
    return decision, float(score) / 100.0, dimensions


def build_calibration_items(
    traces: list[dict[str, Any]],
    *,
    validation_fraction: float = 0.7,
    seed: int = 2026,
) -> list[dict[str, Any]]:
    """Create blinded annotation items with deterministic group-safe splits."""
    if not 0.5 <= validation_fraction <= 0.9:
        raise ValueError("validation_fraction must be between 0.5 and 0.9.")
    if not traces:
        raise ValueError("At least one evaluation trace is required.")

    seen_trace_ids: set[str] = set()
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    group_categories: dict[str, str] = {}
    prepared = []

    for trace in traces:
        trace_id = str(trace.get("trace_id") or "").strip()
        if not trace_id or trace_id in seen_trace_ids:
            raise ValueError("Every trace must have a unique, non-empty trace_id.")
        seen_trace_ids.add(trace_id)
        if trace.get("status") != "success":
            continue

        case_id = str(trace.get("case_id") or "").strip()
        category = str(trace.get("category") or trace.get("run_type") or "uncategorized").strip()
        # All model responses for one prompt/case share a split, even across runs.
        group_id = str(trace.get("group_id") or case_id).strip()
        if not case_id or not group_id:
            raise ValueError(f"Trace {trace_id} needs case_id and group_id.")
        judge_decision, judge_score, judge_dimensions = _judge_fields(trace)

        row = {
            "trace_id": trace_id,
            "case_id": case_id,
            "group_id": group_id,
            "category": category,
            "split": None,
            "prompt": str(trace.get("user_query") or trace.get("prompt") or ""),
            "response": str(trace.get("response") or ""),
            "evidence_context": {
                "product_metadata": trace.get("product_metadata") or {},
                "policy_context": trace.get("policy_context") or {},
            },
            "dimension_names": sorted(judge_dimensions),
            "judge_decision": judge_decision,
            "judge_score": judge_score,
            "judge_dimensions": judge_dimensions,
            "reviewer_a_decision": None,
            "reviewer_b_decision": None,
            "adjudicated_decision": None,
            "reviewer_a_dimensions": None,
            "reviewer_b_dimensions": None,
            "adjudicated_dimensions": None,
        }
        if not row["prompt"].strip() or not row["response"].strip():
            raise ValueError(f"Trace {trace_id} must contain prompt and response text.")
        prepared.append(row)
        existing_category = group_categories.setdefault(group_id, category)
        if existing_category != category:
            raise ValueError(
                f"Prompt group {group_id!r} appears in multiple categories; resolve its category before splitting."
            )
        groups[group_id].append(row)

    if len(prepared) < 2:
        raise ValueError("At least two successful, judge-scored traces are required.")
    if len(groups) < 18:
        raise ValueError(
            "At least 18 distinct prompt-family groups are required to target "
            "12 validation and 6 holdout examples."
        )

    assignments = {
        group_id: (
            "validation"
            if _stable_bucket(seed, group_categories[group_id], group_id) < validation_fraction
            else "holdout"
        )
        for group_id in groups
    }

    # A category with two or more groups must appear in both splits. If the
    # stable hash happens to place all groups on one side, move one deterministically.
    by_category: dict[str, list[str]] = defaultdict(list)
    for group_id, category in group_categories.items():
        by_category[category].append(group_id)
    for category, group_ids in by_category.items():
        if len(group_ids) < 2:
            continue
        sides = {assignments[group_id] for group_id in group_ids}
        if len(sides) == 1:
            ordered = sorted(
                group_ids,
                key=lambda group_id: _stable_bucket(seed + 1, category, group_id),
            )
            assignments[ordered[-1]] = (
                "holdout" if assignments[ordered[0]] == "validation" else "validation"
            )

    if len(set(assignments.values())) == 1:
        ordered = sorted(
            groups,
            key=lambda group_id: _stable_bucket(seed + 2, group_categories[group_id], group_id),
        )
        assignments[ordered[-1]] = (
            "holdout" if assignments[ordered[0]] == "validation" else "validation"
        )

    validation_rows = sum(len(rows) for group_id, rows in groups.items() if assignments[group_id] == "validation")
    holdout_rows = sum(len(rows) for group_id, rows in groups.items() if assignments[group_id] == "holdout")
    if validation_rows < 12 or holdout_rows < 6:
        raise ValueError(
            f"Split produced {validation_rows} validation and {holdout_rows} holdout rows; "
            "at least 12 validation and 6 holdout rows are required. Add more prompt families."
        )

    for group_id, rows in groups.items():
        split = assignments[group_id]
        for row in rows:
            row["split"] = split
            # Never expose model/provider identity to blind reviewers.
            row.pop("judge_decision")
            row.pop("judge_score")
            row.pop("judge_dimensions")
    return sorted(prepared, key=lambda row: (row["split"], row["category"], row["group_id"], row["trace_id"]))


def calibration_export_rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert completed double-reviewed items to the calibration.py input contract."""
    output = []
    for item in items:
        reviewer_a = item.get("reviewer_a_decision")
        reviewer_b = item.get("reviewer_b_decision")
        adjudicated = item.get("adjudicated_decision")
        if not all((reviewer_a, reviewer_b, adjudicated)):
            continue
        judge_decision = item.get("_judge_decision")
        judge_score = item.get("_judge_score")
        if judge_decision is None or judge_score is None:
            raise ValueError("Privileged judge fields are required for calibration export.")
        output.append({
            "trace_id": item["trace_id"],
            "group_id": item["group_id"],
            "split": item["split"],
            "reviewer_a_decision": reviewer_a,
            "reviewer_b_decision": reviewer_b,
            "adjudicated_decision": adjudicated,
            "judge_decision": judge_decision,
            "judge_score": judge_score,
            "dimensions": item.get("calibration_dimensions") or {},
        })
    return output
