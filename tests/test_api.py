from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health_is_public():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_benchmark_is_public_and_has_cases():
    response = client.get("/benchmark")
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] >= 60
    assert len(payload["cases"]) == payload["count"]


def test_run_request_validation():
    response = client.post(
        "/benchmark/run",
        json={"providers": ["unsupported-provider"], "limit": 5},
    )
    assert response.status_code == 422



def test_benchmark_judge_mode_is_limited_to_ten_cases():
    response = client.post(
        "/benchmark/run",
        json={
            "providers": ["groq"],
            "limit": 11,
            "include_judge": True,
        },
    )
    assert response.status_code == 422
    assert "10 cases" in response.json()["detail"]


def test_benchmark_limit_is_bounded_by_dataset_size():
    response = client.post(
        "/benchmark/run",
        json={"providers": ["groq"], "limit": 61},
    )
    assert response.status_code == 422



def test_api_key_comparison_accepts_bearer_header(monkeypatch):
    import backend.main as main_module
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main_module, "API_ACCESS_TOKEN", "test-secret")
    protected_client = TestClient(main_module.app)
    assert protected_client.get("/runs", headers={"Authorization": "Bearer test-secret"}).status_code != 401
    assert protected_client.get("/runs", headers={"X-API-Key": "wrong"}).status_code == 401



def test_calibration_review_request_requires_distinct_reviewer_identifier():
    response = client.post(
        "/ops/calibration/items/item-1/reviews",
        json={
            "reviewer_id": "reviewer-1",
            "decision": "pass",
            "evidence": "The answer follows the supplied evidence.",
            "confidence": 4,
        },
    )
    assert response.status_code in {401, 503}


def test_calibration_dataset_request_validates_trace_count():
    response = client.post(
        "/ops/calibration/datasets",
        json={
            "dataset_name": "test",
            "trace_ids": ["only-one"],
            "created_by": "review-lead",
        },
    )
    assert response.status_code == 422


def test_benchmark_run_creates_background_job(monkeypatch):
    import backend.main as main_module
    from fastapi.testclient import TestClient

    created = {}
    scheduled = []

    def fake_create_job(job_id, job_type, request_json):
        created.update({
            "job_id": job_id,
            "job_type": job_type,
            "request_json": request_json,
        })
        return created

    monkeypatch.setattr(main_module.db, "create_evaluation_job", fake_create_job)

    original_add_task = main_module.BackgroundTasks.add_task

    def capture_task(self, func, *args, **kwargs):
        scheduled.append((func, args, kwargs))

    monkeypatch.setattr(main_module.BackgroundTasks, "add_task", capture_task)
    response = TestClient(main_module.app).post(
        "/benchmark/run",
        json={"providers": ["groq"], "limit": 2, "include_judge": False},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["job_id"] == created["job_id"]
    assert created["job_type"] == "benchmark_run"
    assert len(scheduled) == 1
    assert scheduled[0][0] is main_module._run_benchmark_job
