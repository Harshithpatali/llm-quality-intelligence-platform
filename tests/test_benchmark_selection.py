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



def test_benchmark_run_persists_provenance_and_isolates_provider_failures(monkeypatch):
    from backend import benchmark

    cases = [
        {
            **_case("A1", "A"),
            "group_id": "family-a",
            "risk_level": "high",
            "provenance": "project_authored_synthetic",
        },
        {
            **_case("B1", "B"),
            "group_id": "family-b",
            "risk_level": "low",
            "provenance": "project_authored_synthetic",
        },
    ]
    monkeypatch.setattr(benchmark, "load_dataset", lambda: cases)
    monkeypatch.setattr(
        benchmark,
        "load_dataset_manifest",
        lambda: {"dataset_id": "unit-test", "version": "1.0.0"},
    )
    monkeypatch.setattr(
        benchmark,
        "configured_models",
        lambda providers: [
            {"provider": "groq", "model": "good-model"},
            {"provider": "groq", "model": "failing-model"},
        ],
    )
    def fake_provider(provider, model, prompt):
        if model == "failing-model":
            from backend.providers import ProviderError
            raise ProviderError("rate limited", error_type="rate_limited", retryable=True)
        return {
            "response": "Reference answer",
            "latency_ms": 10,
            "prompt_tokens": 20,
            "completion_tokens": 5,
            "estimated_cost_usd": 0.00001,
        }
    monkeypatch.setattr(benchmark, "call_provider", fake_provider)
    saved = {}
    monkeypatch.setattr(
        benchmark.db,
        "save_run",
        lambda run_id, created, status, config, results: saved.update(
            {"run_id": run_id, "config": config, "results": results}
        ),
    )

    report = benchmark.run_benchmark(["groq"], limit=2)
    assert report["successful_responses"] == 2
    assert report["failed_responses"] == 2
    assert saved["config"]["dataset_id"] == "unit-test"
    assert saved["config"]["selected_case_ids"] == ["A1", "B1"]
    assert all(row["provenance"] == "project_authored_synthetic" for row in saved["results"])
    assert {row["status"] for row in saved["results"]} == {"success", "error"}


def test_benchmark_judge_mode_rejects_more_than_ten_cases(monkeypatch):
    import pytest
    from backend import benchmark

    cases = [_case(f"T-{i}", "A") for i in range(12)]
    monkeypatch.setattr(benchmark, "load_dataset", lambda: cases)
    monkeypatch.setattr(
        benchmark,
        "configured_models",
        lambda providers: [{"provider": "groq", "model": "model"}],
    )
    with pytest.raises(ValueError, match="limited to 10 cases"):
        benchmark.run_benchmark(["groq"], limit=11, include_judge=True)



def test_paired_model_comparison_matches_case_and_run_and_bootstraps():
    from backend.paired_comparison import paired_model_comparison

    rows = []
    for i, (baseline, candidate) in enumerate([(70, 80), (75, 75), (90, 85), (60, 80)]):
        rows.extend([
            {
                "run_id": "run-1",
                "case_id": f"C-{i}",
                "provider": "groq",
                "model": "baseline",
                "status": "success",
                "rubric_evaluation": {"overall_score": baseline},
            },
            {
                "run_id": "run-1",
                "case_id": f"C-{i}",
                "provider": "groq",
                "model": "candidate",
                "status": "success",
                "rubric_evaluation": {"overall_score": candidate},
            },
        ])

    # A failed model response and an unmatched case are not treated as paired scores.
    rows.append({
        "run_id": "run-1", "case_id": "C-4", "provider": "groq",
        "model": "baseline", "status": "success",
        "rubric_evaluation": {"overall_score": 90},
    })
    rows.append({
        "run_id": "run-1", "case_id": "C-5", "provider": "groq",
        "model": "candidate", "status": "error",
    })

    report = paired_model_comparison(
        rows,
        "groq/baseline",
        "groq/candidate",
        metric="rubric_score",
        bootstrap_iterations=500,
        seed=7,
    )
    assert report["matched_pairs"] == 4
    assert report["candidate_wins"] == 2
    assert report["ties"] == 1
    assert report["candidate_losses"] == 1
    assert report["unmatched_baseline_cases"] == 1
    assert report["mean_paired_difference"] == 6.25
    assert report["bootstrap_mean_difference_ci_95"][0] <= 7.5
    assert report["small_sample_warning"] is not None


def test_paired_model_comparison_rejects_duplicate_model_case_pairs():
    import pytest
    from backend.paired_comparison import paired_model_comparison

    rows = [
        {"case_id": "C1", "provider": "p", "model": "a", "status": "success",
         "evaluation": {"heuristic_score": 80}},
        {"case_id": "C1", "provider": "p", "model": "a", "status": "success",
         "evaluation": {"heuristic_score": 80}},
        {"case_id": "C1", "provider": "p", "model": "b", "status": "success",
         "evaluation": {"heuristic_score": 90}},
    ]
    with pytest.raises(ValueError, match="Duplicate score"):
        paired_model_comparison(rows, "p/a", "p/b", metric="heuristic_score")


def test_paired_model_comparison_requires_matching_successful_scores():
    import pytest
    from backend.paired_comparison import paired_model_comparison

    with pytest.raises(ValueError, match="No matched successful"):
        paired_model_comparison(
            [{"case_id": "C1", "provider": "p", "model": "a", "status": "success",
              "evaluation": {"heuristic_score": 90}}],
            "p/a", "p/b", metric="heuristic_score",
        )
