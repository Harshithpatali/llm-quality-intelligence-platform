from backend.benchmark import load_dataset

def test_dataset_has_unique_ids_and_required_fields():
    rows=load_dataset()
    assert len(rows) >= 60
    ids=[x["case_id"] for x in rows]
    assert len(ids)==len(set(ids))
    required={"case_id","category","difficulty","prompt","reference_answer","evaluation_criteria"}
    assert all(required.issubset(x) for x in rows)



def test_dataset_has_balanced_categories_and_reproducible_provenance():
    from backend.benchmark import load_dataset, load_dataset_manifest
    from collections import Counter

    rows = load_dataset()
    counts = Counter(row["category"] for row in rows)
    assert len(counts) == 12
    assert set(counts.values()) == {5}
    assert all(row["group_id"] == row["case_id"] for row in rows)
    assert all(row["risk_level"] in {"low", "medium", "high"} for row in rows)
    assert all(row["provenance"] == "project_authored_synthetic" for row in rows)

    manifest = load_dataset_manifest()
    assert manifest["version"] == "1.0.0"
    assert manifest["records"] == len(rows)
    assert "not independently verified" in manifest["reference_status"]


def test_dataset_loader_rejects_duplicate_ids_and_empty_dataset(tmp_path):
    import json
    import pytest
    from backend.benchmark import load_dataset

    valid = {
        "case_id": "DUP-1",
        "category": "test",
        "difficulty": "easy",
        "prompt": "Do a task.",
        "reference_answer": "A reference.",
        "evaluation_criteria": ["relevance"],
    }
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(valid) + "\n" + json.dumps(valid) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        load_dataset(path)

    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        load_dataset(empty)
