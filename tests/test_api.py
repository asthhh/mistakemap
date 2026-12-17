from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import main

D0 = date(2026, 12, 17)
A = {"X-Student-Id": "student-aaaa-1111"}
B = {"X-Student-Id": "student-bbbb-2222"}
MISTAKE = {"section": "math", "domain": "algebra", "question": "If 3x + 7 = 22, what is 6x?",
           "my_answer": "5", "correct_answer": "30", "time_spent_sec": 60, "confidence": "sure"}


@pytest.fixture
def clock(monkeypatch):
    state = {"today": D0}
    monkeypatch.setattr(main, "today", lambda: state["today"])
    return state


@pytest.fixture
def client(tmp_path, monkeypatch, clock):
    monkeypatch.setenv("MISTAKEMAP_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with TestClient(main.app) as c:
        yield c


def test_student_header_is_required(client):
    assert client.get("/api/stats").status_code == 400
    assert client.get("/api/stats", headers={"X-Student-Id": "bad id!"}).status_code == 400


def test_log_and_diagnose(client):
    r = client.post("/api/mistakes", json=MISTAKE, headers=A)
    assert r.status_code == 201
    m = r.json()
    assert m["error_type"] == "misread" and m["classified_by"] == "rules"
    assert m["due_date"] == "2026-12-18" and "student_id" not in m


def test_identical_answers_are_rejected(client):
    bad = {**MISTAKE, "my_answer": "30"}
    assert client.post("/api/mistakes", json=bad, headers=A).status_code == 422


def test_domain_must_match_section(client):
    bad = {**MISTAKE, "domain": "conventions"}
    assert client.post("/api/mistakes", json=bad, headers=A).status_code == 422


def test_full_review_cycle_to_mastered(client, clock):
    mid = client.post("/api/mistakes", json=MISTAKE, headers=A).json()["id"]
    assert client.get("/api/reviews/due", headers=A).json() == []

    for gap in (1, 3, 7, 14):
        clock["today"] += timedelta(days=gap)
        due = client.get("/api/reviews/due", headers=A).json()
        assert [d["id"] for d in due] == [mid]
        client.post(f"/api/reviews/{mid}", json={"got_it": True}, headers=A)

    s = client.get("/api/stats", headers=A).json()
    assert s["mastered"] == 1 and s["active"] == 0 and s["reviews_done"] == 4


def test_miss_resets_and_shows_on_map(client, clock):
    mid = client.post("/api/mistakes", json=MISTAKE, headers=A).json()["id"]
    clock["today"] += timedelta(days=1)
    r = client.post(f"/api/reviews/{mid}", json={"got_it": False}, headers=A).json()
    assert r["lapses"] == 1 and r["due_date"] == "2026-12-19"
    algebra = next(d for d in client.get("/api/stats", headers=A).json()["by_domain"] if d["domain"] == "algebra")
    assert algebra["weakness"] == 3  # 1 open + 2 x 1 repeat miss


def test_students_cannot_see_or_touch_each_others_data(client):
    mid = client.post("/api/mistakes", json=MISTAKE, headers=A).json()["id"]
    assert client.get("/api/mistakes", headers=B).json() == []
    assert client.delete(f"/api/mistakes/{mid}", headers=B).status_code == 404
    assert client.post(f"/api/reviews/{mid}", json={"got_it": True}, headers=B).status_code == 404
    assert client.delete(f"/api/mistakes/{mid}", headers=A).status_code == 204


def test_demo_data_is_due_today_and_varied(client):
    assert client.post("/api/demo", headers=A).json()["created"] == 8
    due = client.get("/api/reviews/due", headers=A).json()
    assert len(due) == 8
    s = client.get("/api/stats", headers=A).json()
    assert sum(1 for t in s["by_type"] if t["count"] > 0) >= 4
    assert "weakest domain" in s["insight"]


def test_homepage_and_health(client):
    assert "MistakeMap" in client.get("/").text
    assert client.get("/healthz").json() == {"ok": True}
