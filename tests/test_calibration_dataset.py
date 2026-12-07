import copy

import pytest

from backend.calibration_dataset import build_calibration_items


def _trace(trace_id, case_id, category="grounding", score=80, decision="pass"):
    return {
        "trace_id": trace_id,
        "case_id": case_id,
        "run_type": category,
        "user_query": "What does the supplied evidence say?",
        "response": "The evidence says this.",
        "status": "success",
        "automated_evaluation": {
            "overall_score": score,
            "decision": decision,
            "dimensions": {"grounding": {"score": 4, "rationale": "Evidence aligned."}},
        },
    }


def test_split_is_deterministic_and_prompt_groups_never_leak():
    traces = [
        _trace("t1", "case-1"),
        _trace("t2", "case-1"),
        _trace("t3", "case-2"),
        _trace("t4", "case-3"),
        _trace("t5", "case-4"),
        _trace("t6", "case-5"),
    ]
    first = build_calibration_items(traces, seed=11)
    second = build_calibration_items(traces, seed=11)
    assert [(x["trace_id"], x["split"]) for x in first] == [
        (x["trace_id"], x["split"]) for x in second
    ]
    group_splits = {}
    for row in first:
        group_splits.setdefault(row["group_id"], set()).add(row["split"])
    assert all(len(splits) == 1 for splits in group_splits.values())
    assert {row["split"] for row in first} == {"validation", "holdout"}


def test_review_items_are_blinded_and_never_contain_judge_labels():
    items = build_calibration_items([_trace("t1", "case-1"), _trace("t2", "case-2")])
    assert all("provider" not in row and "model" not in row for row in items)
    assert all("judge_decision" not in row and "judge_score" not in row for row in items)
    assert all(row["reviewer_a_decision"] is None for row in items)
    assert all(row["dimension_names"] == ["grounding"] for row in items)
    assert all(row["evidence_context"] == {"product_metadata": {}, "policy_context": {}} for row in items)


def test_failed_traces_are_excluded_and_invalid_judge_data_rejected():
    failed = _trace("bad", "bad-case")
    failed["status"] = "error"
    rows = [_trace("t1", "case-1"), _trace("t2", "case-2"), failed]
    assert len(build_calibration_items(rows)) == 2

    broken = copy.deepcopy(rows[:2])
    broken[0]["automated_evaluation"]["overall_score"] = 101
    with pytest.raises(ValueError, match=r"in \[0, 100\]"):
        build_calibration_items(broken)


def test_split_requires_two_distinct_prompt_groups():
    with pytest.raises(ValueError, match="two distinct"):
        build_calibration_items([_trace("t1", "same"), _trace("t2", "same")])
