"""Paired, case-matched model comparisons with bootstrap uncertainty intervals.

This module compares models only on the same benchmark cases within the same run.
It intentionally avoids p-values and automatic claims of statistical significance.
"""

from __future__ import annotations

import math
import random
from statistics import mean, median
from typing import Any


SUPPORTED_METRICS = {"rubric_score", "heuristic_score"}


def _model_identity(row: dict[str, Any]) -> str:
    model = str(row.get("model") or "").strip()
    provider = str(row.get("provider") or "").strip()
    if not model:
        raise ValueError("Every comparison row must identify its model.")
    return f"{provider}/{model}" if provider else model


def _metric_value(row: dict[str, Any], metric: str) -> float | None:
    if metric == "rubric_score":
        evaluation = row.get("rubric_evaluation")
        value = evaluation.get("overall_score") if isinstance(evaluation, dict) else row.get(metric)
    elif metric == "heuristic_score":
        evaluation = row.get("evaluation")
        value = evaluation.get("heuristic_score") if isinstance(evaluation, dict) else row.get(metric)
    else:
        raise ValueError(f"Unsupported comparison metric: {metric}")

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    numeric = float(value)
    if not math.isfinite(numeric):
        return None
    return numeric


def _percentile(sorted_values: list[float], probability: float) -> float:
    if not sorted_values:
        raise ValueError("Cannot calculate a percentile from an empty sample.")
    position = (len(sorted_values) - 1) * probability
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return sorted_values[lower]
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def paired_model_comparison(
    rows: list[dict[str, Any]],
    baseline_model: str,
    candidate_model: str,
    *,
    metric: str = "rubric_score",
    bootstrap_iterations: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare candidate minus baseline for matched case/run pairs."""
    if metric not in SUPPORTED_METRICS:
        raise ValueError(f"metric must be one of: {sorted(SUPPORTED_METRICS)}")
    if not baseline_model or not candidate_model or baseline_model == candidate_model:
        raise ValueError("Choose two different, non-empty model identities.")
    if bootstrap_iterations < 100:
        raise ValueError("Use at least 100 bootstrap iterations.")

    scores: dict[tuple[str, str], dict[str, float]] = {}
    attempts = {baseline_model: 0, candidate_model: 0}
    valid_scores = {baseline_model: 0, candidate_model: 0}

    for row in rows:
        if not isinstance(row, dict):
            continue
        identity = _model_identity(row)
        if identity not in attempts:
            continue
        attempts[identity] += 1
        if row.get("status") != "success":
            continue
        value = _metric_value(row, metric)
        if value is None:
            continue
        case_id = str(row.get("case_id") or "").strip()
        if not case_id:
            raise ValueError("Every scored row must contain case_id.")
        run_id = str(
            row.get("run_id")
            or row.get("evaluation_id")
            or "single_run"
        )
        key = (run_id, case_id)
        per_case = scores.setdefault(key, {})
        if identity in per_case:
            raise ValueError(
                f"Duplicate score for model {identity} on run/case {run_id}/{case_id}."
            )
        per_case[identity] = value
        valid_scores[identity] += 1

    paired: list[dict[str, Any]] = []
    unmatched_baseline = 0
    unmatched_candidate = 0
    for (run_id, case_id), case_scores in sorted(scores.items()):
        has_baseline = baseline_model in case_scores
        has_candidate = candidate_model in case_scores
        if has_baseline and has_candidate:
            baseline_value = case_scores[baseline_model]
            candidate_value = case_scores[candidate_model]
            paired.append({
                "run_id": run_id,
                "case_id": case_id,
                "baseline_score": baseline_value,
                "candidate_score": candidate_value,
                "difference_candidate_minus_baseline": candidate_value - baseline_value,
            })
        elif has_baseline:
            unmatched_baseline += 1
        elif has_candidate:
            unmatched_candidate += 1

    if not paired:
        raise ValueError(
            f"No matched successful {metric} observations are available for these models."
        )

    differences = [row["difference_candidate_minus_baseline"] for row in paired]
    rng = random.Random(seed)
    bootstrap_means = [
        mean(rng.choices(differences, k=len(differences)))
        for _ in range(bootstrap_iterations)
    ]
    bootstrap_means.sort()

    wins = sum(value > 0 for value in differences)
    ties = sum(value == 0 for value in differences)
    losses = sum(value < 0 for value in differences)
    pair_count = len(differences)

    return {
        "metric": metric,
        "metric_direction": "higher_is_better",
        "baseline_model": baseline_model,
        "candidate_model": candidate_model,
        "matched_pairs": pair_count,
        "unmatched_baseline_cases": unmatched_baseline,
        "unmatched_candidate_cases": unmatched_candidate,
        "baseline_mean": round(mean(row["baseline_score"] for row in paired), 3),
        "candidate_mean": round(mean(row["candidate_score"] for row in paired), 3),
        "mean_paired_difference": round(mean(differences), 3),
        "median_paired_difference": round(median(differences), 3),
        "bootstrap_mean_difference_ci_95": [
            round(_percentile(bootstrap_means, 0.025), 3),
            round(_percentile(bootstrap_means, 0.975), 3),
        ],
        "candidate_wins": wins,
        "ties": ties,
        "candidate_losses": losses,
        "candidate_win_rate_excluding_ties": (
            round(wins / (wins + losses), 4) if wins + losses else None
        ),
        "attempt_counts": attempts,
        "valid_metric_counts": valid_scores,
        "case_differences": paired,
        "bootstrap_iterations": bootstrap_iterations,
        "bootstrap_seed": seed,
        "interpretation": (
            "Descriptive paired comparison over the matched cases in the selected run(s). "
            "The percentile interval quantifies resampling uncertainty for this case sample; "
            "it does not correct benchmark bias, validate synthetic reference answers, "
            "or establish production superiority."
        ),
        "small_sample_warning": (
            "Fewer than 30 matched pairs: treat estimates as exploratory."
            if pair_count < 30 else None
        ),
    }
