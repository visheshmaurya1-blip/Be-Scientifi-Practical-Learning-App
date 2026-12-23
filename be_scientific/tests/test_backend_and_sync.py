import pytest
from fastapi.testclient import TestClient

from bescientific.db import Database
from bescientific.sync import SyncClient
from bescientific import tutor as client_tutor
from server.main import create_app


@pytest.fixture
def api(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("DASHBOARD_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    return TestClient(create_app("sqlite:///:memory:"))


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


def _post_via(client):
    # TestClient.post(url, json=..., headers=...) mirrors requests.post; `timeout` is not accepted.
    return lambda url, json=None, headers=None, timeout=None: client.post(url.replace("http://test", ""),
                                                                           json=json, headers=headers)


def _seed(db):
    sid = db.create_student("Asha", 4)
    db.record_attempt(sid, "gravity", "gravity_equal_fall", "gravity_q1", True)
    db.record_attempt(sid, "friction", "friction", "friction_q1", False)
    return sid


def test_full_offline_to_server_round_trip(api, db, monkeypatch):
    monkeypatch.setenv("API_KEY", "sync-test-key")
    monkeypatch.setenv("DASHBOARD_API_KEY", "dashboard-test-key")
    sid = _seed(db)
    sc = SyncClient(
        db, "http://test", api_key="sync-test-key", post=_post_via(api)
    )
    r = sc.sync_all()
    assert r.ok and r.sent == 7 and db.pending_counts() == 0
    headers = {"X-API-Key": "dashboard-test-key"}
    mastery = api.get(f"/v1/students/{sid}/mastery", headers=headers).json()
    assert set(mastery) == {"gravity_equal_fall", "friction"}
    dash = api.get("/v1/dashboard", headers=headers).json()
    assert dash["students"][0]["name"] == "Asha" and dash["students"][0]["attempts"] == 2
    assert dash["students"][0]["practical_attempts"] == 0


def test_retrying_the_same_upload_is_idempotent(api, db):
    _seed(db)
    batch = db.unsynced_batch()
    payload = {"device_id": db.device_id(), **batch}
    first = api.post("/v1/sync", json=payload).json()
    second = api.post("/v1/sync", json=payload).json()
    assert first["accepted_events"] == 2 and second["accepted_events"] == 0 and second["duplicate_events"] == 2
    assert first["accepted_activities"] == 2
    assert second["accepted_activities"] == 0


def test_learning_analytics_sync_is_idempotent_and_aggregated_for_dashboard(
    api, db, monkeypatch,
):
    monkeypatch.setenv("API_KEY", "sync-test-key")
    monkeypatch.setenv("DASHBOARD_API_KEY", "dashboard-test-key")
    student_id = db.create_student("Asha", 1)
    lesson = next(
        lesson for lesson in db.study_courses(1)["math"].lessons
        if lesson.id == "m03"
    )
    source = db.lesson_source(1, "math", lesson.id, "en")
    concept_id = f"{source.chapter_id}:concept:1"
    db.link_practical_lab(
        1, "math", lesson.id, concept_id, "math.counting"
    )
    db.record_lesson_open(student_id, "math", lesson.id, 1)
    db.complete_lesson(student_id, "math", lesson.id, 1)
    db.record_virtual_lab_progress(
        student_id, source.chapter_id, concept_id, "math.counting",
        "easy", False, False,
    )
    db.record_virtual_lab_progress(
        student_id, source.chapter_id, concept_id, "math.counting",
        "easy", True, True,
    )
    db.record_learning_time(
        student_id, 45, "reader", "math", lesson.id, 1
    )

    batch = db.unsynced_batch()
    payload = {"device_id": db.device_id(), **batch}
    first = api.post(
        "/v1/sync", json=payload,
        headers={"X-API-Key": "sync-test-key"},
    )
    second = api.post(
        "/v1/sync", json=payload,
        headers={"X-API-Key": "sync-test-key"},
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["accepted_activities"] == 5
    assert second.json()["accepted_activities"] == 0

    dashboard = api.get(
        "/v1/dashboard", headers={"X-API-Key": "dashboard-test-key"}
    ).json()
    student = dashboard["students"][0]
    assert student["chapters_opened"] == 1
    assert student["chapters_completed"] == 1
    assert student["practical_attempts"] == 2
    assert student["practical_completions"] == 1
    assert student["learning_time_seconds"] == 45


def test_failed_sync_keeps_data_queued(db):
    _seed(db)
    def offline(*a, **k):
        raise ConnectionError("no network")
    r = SyncClient(db, "http://test", post=offline).sync_once()
    assert not r.ok and "ConnectionError" in r.error and db.pending_counts() == 7


def test_chapter_reward_transactions_sync_idempotently(api, db):
    student_id = db.create_student("Asha", 1)
    lesson = db.study_courses(1)["math"].lessons[0]
    db.record_chapter_evidence(
        student_id, 1, "math", lesson.id, "read",
        f"reader:class-1-math-{lesson.id}",
    )
    batch = db.unsynced_batch()
    assert len(batch["reward_transactions"]) == 1

    payload = {"device_id": db.device_id(), **batch}
    first = api.post("/v1/sync", json=payload)
    second = api.post("/v1/sync", json=payload)
    assert first.status_code == second.status_code == 200
    assert first.json()["accepted_rewards"] == 1
    assert second.json()["accepted_rewards"] == 0

    synced = SyncClient(db, "http://test", post=_post_via(api)).sync_once()
    assert synced.ok
    assert db.pending_counts() == 0


def test_server_error_status_keeps_data_queued(db):
    _seed(db)
    class R: status_code = 503
    r = SyncClient(db, "http://test", post=lambda *a, **k: R()).sync_once()
    assert not r.ok and r.error == "HTTP 503" and db.pending_counts() == 7


def test_api_key_is_enforced_when_configured(monkeypatch, db):
    monkeypatch.setenv("API_KEY", "s3cret")
    api = TestClient(create_app("sqlite:///:memory:"))
    _seed(db)
    bad = SyncClient(db, "http://test", api_key="wrong", post=_post_via(api)).sync_once()
    assert not bad.ok and bad.error == "HTTP 401"
    good = SyncClient(db, "http://test", api_key="s3cret", post=_post_via(api)).sync_once()
    assert good.ok


def test_event_for_unknown_student_is_rejected(api, db):
    sid = _seed(db)
    batch = db.unsynced_batch()
    batch["students"] = []                           # student never uploaded
    r = api.post("/v1/sync", json={"device_id": "d", **batch})
    assert r.status_code == 422


def test_validation_rejects_bad_probabilities(api, db):
    _seed(db)
    batch = db.unsynced_batch()
    batch["events"][0]["p_after"] = 1.7
    assert api.post("/v1/sync", json={"device_id": "d", **batch}).status_code == 422


def test_dashboard_and_mastery_require_configured_key(api):
    assert api.get("/v1/dashboard").status_code == 503
    assert api.get("/v1/students/unknown/mastery").status_code == 503


def test_tutor_endpoint_falls_back_to_static_hint(api):
    r = api.post("/v1/tutor/hint", json={"skill_id": "friction", "lang": "hi", "attempt": 2})
    assert r.status_code == 200 and r.json()["source"] == "static" and "घर्षण" in r.json()["hint"]
    assert api.post("/v1/tutor/hint", json={"skill_id": "nope"}).status_code == 404


def test_client_cloud_hint_falls_back_to_none_on_failure():
    def boom(*a, **k):
        raise TimeoutError()
    assert client_tutor.cloud_hint("http://x", "friction", "q", "en", 1, post=boom) is None
    assert client_tutor.local_hint("friction", "en")
