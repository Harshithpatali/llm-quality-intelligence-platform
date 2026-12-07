"""Automated collection of real model answers and judge assessments for later human review."""
from __future__ import annotations
import argparse
import csv
import json
import logging
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from backend import config, db
from backend.benchmark import load_dataset, load_dataset_manifest, select_cases
from backend.benchmark_judge import judge_benchmark_response
from backend.evaluator import evaluate
from backend.providers import ProviderError, call_provider, configured_models

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("calibration-collection")
SYSTEM_PROMPT = (
    "You are an assistant completing a controlled benchmark. Answer the task "
    "directly, follow its requested format, and do not invent unsupported facts."
)

def now():
    return datetime.now(timezone.utc).isoformat()

def args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-count", type=int, default=36)
    parser.add_argument("--minimum-judged", type=int, default=30)
    parser.add_argument("--max-estimated-cost-usd", type=float, default=1.0)
    parser.add_argument("--output-dir", default="reports")
    value = parser.parse_args()
    if not 30 <= value.case_count <= 60:
        parser.error("case-count must be between 30 and 60")
    if not 30 <= value.minimum_judged <= value.case_count:
        parser.error("minimum-judged must be between 30 and case-count")
    if value.max_estimated_cost_usd <= 0:
        parser.error("max-estimated-cost-usd must be positive")
    return value

def summary_row(trace):
    judge = trace.get("rubric_evaluation") or {}
    return {
        "trace_id": trace["trace_id"],
        "case_id": trace["case_id"],
        "group_id": trace["group_id"],
        "category": trace["run_type"],
        "provider": trace["provider"],
        "model": trace["model"],
        "status": trace["status"],
        "judge_status": "scored" if judge.get("overall_score") is not None else "not_scored",
        "judge_score": judge.get("overall_score"),
        "judge_decision": judge.get("decision"),
        "generation_latency_ms": trace.get("latency_ms"),
        "judge_latency_ms": judge.get("judge_latency_ms"),
        "prompt_tokens": trace.get("prompt_tokens"),
        "completion_tokens": trace.get("completion_tokens"),
        "generation_cost_usd": trace.get("estimated_cost_usd"),
        "judge_cost_usd": judge.get("judge_estimated_cost_usd"),
        "error_type": trace.get("error_type"),
        "error": trace.get("error") or trace.get("judge_error"),
    }

def write_reports(output_dir, run_id, report, traces):
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = "calibration_collection_" + run_id
    json_path = output_dir / (stem + ".json")
    jsonl_path = output_dir / (stem + ".jsonl")
    csv_path = output_dir / (stem + ".csv")
    md_path = output_dir / (stem + ".md")
    records = []
    for trace in traces:
        record = summary_row(trace)
        record.update({
            "prompt": trace.get("prompt"),
            "reference_answer": trace.get("evaluation_context", {}).get("reference_answer"),
            "evaluation_criteria": trace.get("evaluation_context", {}).get("evaluation_criteria"),
            "response": trace.get("response"),
            "judge_evaluation": trace.get("rubric_evaluation"),
        })
        records.append(record)
    full = dict(report)
    full["records"] = records
    json_path.write_text(json.dumps(full, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    fields = list(summary_row(traces[0]).keys()) if traces else []
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for trace in traces:
            writer.writerow(summary_row(trace))
    lines = [
        "# Calibration trace collection report",
        "",
        "- Run ID: " + run_id,
        "- Prompt families requested: " + str(report["prompt_families_requested"]),
        "- Prompt families with judged responses: " + str(report["prompt_families_with_judged_response"]),
        "- Persisted traces: " + str(report["persisted_trace_count"]),
        "- Successful generations: " + str(report["successful_generation_count"]),
        "- Judge-scored responses: " + str(report["judge_scored_count"]),
        "- Collection status: " + report["collection_status"],
        "",
        "These are real model responses and model-generated judge assessments. They are not human labels or validated ground truth.",
        "Project-authored references are guidance, not independently verified gold answers.",
        "Estimated cost is based on provider-reported usage and the repository pricing snapshot; it is not an invoice or hard billing limit.",
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "json": str(json_path),
        "jsonl": str(jsonl_path),
        "csv": str(csv_path),
        "markdown": str(md_path),
    }

def main():
    options = args()
    if not config.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing from the workflow environment")
    if not (os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")):
        raise RuntimeError("SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY is missing")

    cases = select_cases(load_dataset(), options.case_count)
    manifest = load_dataset_manifest()
    if len({str(row.get("group_id") or row["case_id"]) for row in cases}) < 18:
        raise RuntimeError("At least 18 distinct prompt-family groups are required")

    generators = configured_models(["groq"])
    judge_provider = config.JUDGE_PROVIDER or "groq"
    judge_model = config.JUDGE_MODEL or config.GROQ_MODEL
    generators = [
        model for model in generators
        if not (model["provider"] == judge_provider and model["model"] == judge_model)
    ]
    if not generators:
        raise RuntimeError("No generation model remains after separating the judge identity")

    run_id = str(uuid4())
    job_id = str(uuid4())
    created_at = now()
    client = db.get_client()
    request_config = {
        "case_count": len(cases),
        "minimum_judged_prompt_families": options.minimum_judged,
        "generator_models": generators,
        "judge_provider": judge_provider,
        "judge_model": judge_model,
        "max_estimated_cost_usd": options.max_estimated_cost_usd,
        "dataset_id": manifest.get("dataset_id"),
        "dataset_version": manifest.get("version"),
        "selected_case_ids": [row["case_id"] for row in cases],
        "human_labels_created": False,
    }
    client.table("evaluation_jobs").insert({
        "job_id": job_id,
        "job_type": "calibration_trace_collection",
        "status": "running",
        "request_json": request_config,
        "started_at": created_at,
    }).execute()

    known_cost = 0.0
    unknown_cost_calls = 0
    budget_exhausted = False
    traces = []
    results = []
    for case in cases:
        for model in generators:
            if known_cost >= options.max_estimated_cost_usd:
                budget_exhausted = True
                break
            trace = {
                "trace_id": str(uuid4()),
                "run_id": run_id,
                "run_type": case["category"],
                "case_id": case["case_id"],
                "group_id": str(case.get("group_id") or case["case_id"]),
                "user_query": case["prompt"],
                "prompt": case["prompt"],
                "evaluation_context": {
                    "reference_answer": case["reference_answer"],
                    "evaluation_criteria": case["evaluation_criteria"],
                    "provenance": case.get("provenance", "unspecified"),
                    "benchmark_dataset_id": manifest.get("dataset_id"),
                    "benchmark_dataset_version": manifest.get("version"),
                    "difficulty": case.get("difficulty"),
                    "risk_level": case.get("risk_level"),
                    "collection_type": "judge_calibration_seed",
                },
                "provider": model["provider"],
                "model": model["model"],
                "response": "",
                "status": "error",
                "error_type": None,
                "error": None,
                "latency_ms": None,
                "prompt_tokens": None,
                "completion_tokens": None,
                "estimated_cost_usd": None,
                "rubric_evaluation": None,
                "judge_error": None,
                "review_status": "unreviewed",
            }
            try:
                output = call_provider(
                    model["provider"], model["model"], case["prompt"],
                    system_prompt=SYSTEM_PROMPT, timeout=90,
                )
                trace.update(output)
                trace["status"] = "success"
                trace["evaluation"] = evaluate(output["response"], case["reference_answer"])
                gen_cost = output.get("estimated_cost_usd")
                if gen_cost is None:
                    unknown_cost_calls += 1
                else:
                    known_cost += float(gen_cost)
                if known_cost < options.max_estimated_cost_usd:
                    try:
                        judge = judge_benchmark_response(case=case, response=output["response"])
                        trace["rubric_evaluation"] = judge
                        judge_cost = judge.get("judge_estimated_cost_usd")
                        if judge_cost is None:
                            unknown_cost_calls += 1
                        else:
                            known_cost += float(judge_cost)
                    except Exception as exc:
                        logger.exception("Judge failed for %s / %s", case["case_id"], model["model"])
                        trace["judge_error"] = (type(exc).__name__ + ": " + str(exc))[:1000]
                else:
                    trace["judge_error"] = "Estimated cost cap reached before judge call"
                    budget_exhausted = True
            except ProviderError as exc:
                trace["error_type"] = exc.error_type
                trace["error"] = str(exc)[:1000]
            except Exception as exc:
                logger.exception("Generation failed for %s / %s", case["case_id"], model["model"])
                trace["error_type"] = "unexpected_generation_error"
                trace["error"] = (type(exc).__name__ + ": " + str(exc))[:1000]
            traces.append(trace)
            results.append(trace)
            if known_cost >= options.max_estimated_cost_usd:
                budget_exhausted = True
                break
        if budget_exhausted:
            break

    db.save_run(
        run_id, created_at, "completed",
        {
            **request_config,
            "run_type": "calibration_trace_collection",
            "prompt_families_attempted": len({row["case_id"] for row in traces}),
            "estimated_cost_cap_is_soft": True,
        },
        results,
    )
    persisted = db.save_evaluation_traces(run_id, traces)
    persistence_error = None
    if len(persisted) != len(traces):
        persistence_error = "Supabase accepted " + str(len(persisted)) + " of " + str(len(traces)) + " traces"

    successful = [row for row in traces if row["status"] == "success"]
    judged = [
        row for row in traces
        if isinstance(row.get("rubric_evaluation"), dict)
        and row["rubric_evaluation"].get("overall_score") is not None
    ]
    judged_groups = {row["group_id"] for row in judged}
    model_rows = defaultdict(list)
    category_counts = Counter()
    for row in traces:
        model_rows[row["provider"] + "/" + row["model"]].append(row)
        category_counts[row["run_type"]] += 1

    by_model = {}
    for identity, rows in model_rows.items():
        scores = [
            row["rubric_evaluation"]["overall_score"] for row in rows
            if isinstance(row.get("rubric_evaluation"), dict)
            and row["rubric_evaluation"].get("overall_score") is not None
        ]
        by_model[identity] = {
            "attempts": len(rows),
            "successful_generations": sum(row["status"] == "success" for row in rows),
            "judge_scored": len(scores),
            "mean_judge_score": round(sum(scores) / len(scores), 2) if scores else None,
        }

    report = {
        "report_version": "1.0",
        "run_id": run_id,
        "job_id": job_id,
        "created_at": created_at,
        "completed_at": now(),
        "dataset_id": manifest.get("dataset_id"),
        "dataset_version": manifest.get("version"),
        "generator_models": generators,
        "judge": {"provider": judge_provider, "model": judge_model},
        "prompt_families_requested": len(cases),
        "prompt_families_with_judged_response": len(judged_groups),
        "expected_trace_count": len(cases) * len(generators),
        "persisted_trace_count": len(persisted),
        "successful_generation_count": len(successful),
        "judge_scored_count": len(judged),
        "minimum_judged_prompt_families_required": options.minimum_judged,
        "category_trace_counts": dict(sorted(category_counts.items())),
        "by_model": by_model,
        "known_estimated_cost_usd": round(known_cost, 6),
        "cost_unknown_call_count": unknown_cost_calls,
        "estimated_cost_cap_usd": options.max_estimated_cost_usd,
        "estimated_cost_cap_is_soft": True,
        "budget_exhausted": budget_exhausted,
        "persistence_error": persistence_error,
        "human_labels_created": False,
        "adjudications_created": False,
        "collection_status": (
            "completed"
            if len(judged_groups) >= options.minimum_judged and persistence_error is None
            else "incomplete"
        ),
        "interpretation": (
            "Actual model answers and independent model-judge assessments are stored. "
            "They are not human labels or adjudicated ground truth. Reviewer fields remain empty. "
            "Project-authored reference answers are guidance, not verified gold labels."
        ),
    }
    files = write_reports(Path(options.output_dir), run_id, report, traces)
    report["report_files"] = files
    report["trace_ids"] = [row["trace_id"] for row in persisted]
    report["records"] = [summary_row(row) for row in traces]
    status = "completed" if report["collection_status"] == "completed" else "failed"
    client.table("evaluation_jobs").update({
        "status": status,
        "result_json": report,
        "error_message": persistence_error or (
            None if status == "completed"
            else "Only " + str(len(judged_groups)) + " prompt families were judged; "
                 + str(options.minimum_judged) + " required"
        ),
        "completed_at": report["completed_at"],
    }).eq("job_id", job_id).execute()
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if status == "completed" else 2

if __name__ == "__main__":
    raise SystemExit(main())
