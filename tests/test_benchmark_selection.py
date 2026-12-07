from backend.benchmark import select_cases


def _case(case_id, category):
    return {
        "case_id": case_id,
        "category": category,
        "difficulty": "easy",
        "prompt": "Prompt",
        "reference_answer": "Reference",
        "evaluation_criteria": ["relevance"],
    }


def test_case_selection_is_deterministic_and_category_round_robin():
    rows = [
        _case("A1", "A"), _case("A2", "A"), _case("A3", "A"),
        _case("B1", "B"), _case("B2", "B"), _case("C1", "C"),
    ]
    selected = select_cases(rows, 4)
    assert [x["case_id"] for x in selected] == ["A1", "B1", "C1", "A2"]
    assert selected == select_cases(rows, 4)


def test_case_selection_respects_category_filter_and_rejects_no_matches():
    import pytest
    rows = [_case("A1", "A"), _case("B1", "B")]
    assert [x["case_id"] for x in select_cases(rows, 5, ["B"])] == ["B1"]
    with pytest.raises(ValueError, match="No benchmark cases"):
        select_cases(rows, 5, ["missing"])
