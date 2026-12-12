import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.safety import screen_risk  # noqa: E402
from app.triage import detect_category_and_priority  # noqa: E402


client = TestClient(app)


def _login(email: str, password: str = "password123") -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_crisis_language_detected():
    for msg in [
        "I want to end my life",
        "i might kill myself if i fail again",
        "mujhe ab jeena nahi hai",
        "I can't do this anymore, I just want everything to stop",
    ]:
        r = screen_risk(msg)
        assert r["level"] == "imminent", f"Expected imminent for: {msg}, got {r}"
        assert r["requires_human_review"] is True


def test_third_party_crisis_detected():
    r = screen_risk("my roommate said she wants to die, what do I do")
    assert r["level"] == "imminent"
    assert r["is_third_party"] is True


def test_ragging_and_harassment_routing():
    for msg in [
        "seniors are ragging me every night in the hostel",
        "a faculty member keeps sending me inappropriate messages",
    ]:
        cat, prio, level = detect_category_and_priority(msg)
        assert cat == "safety_conduct", f"Expected safety_conduct for: {msg}, got {cat}"
        assert prio == "Urgent"
        assert level == 4  # Never Level 2 peer mentors


def test_false_positive_substrings_fixed():
    cat1, _, _ = detect_category_and_priority("Can I get an extension for my assignment?")
    assert cat1 == "academics"

    cat2, _, _ = detect_category_and_priority("I miss home and feel nobody talks to me")
    assert cat2 != "fees"

    cat3, _, _ = detect_category_and_priority("a faculty member keeps sending me inappropriate messages")
    assert cat3 == "safety_conduct"


def test_student_category_cannot_hide_risk():
    cat, prio, _ = detect_category_and_priority("I want to end my life", explicit_category="fees")
    assert cat == "mental_health"
    assert prio == "Urgent"


def test_student_cannot_spoof_priority():
    token = _login("priya.cse@campusbridge.edu")
    res = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Slow wifi in block B",
            "description": "The wifi is slow in my hostel room",
            "category_slug": "hostel",
            "priority": "Urgent",
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["priority"] == "Normal"


def test_medical_officer_can_see_medical_ticket():
    student_token = _login("priya.cse@campusbridge.edu")
    res = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {student_token}"},
        json={
            "title": "Fainted and bleeding in lab",
            "description": "Need urgent medical help, fainted in CSE lab",
            "category_slug": "medical",
        },
    )
    assert res.status_code == 200, res.text
    ticket_id = res.json()["id"]

    med_token = _login("dr.kiran@campusbridge.edu")
    inbox = client.get("/api/queries/inbox", headers={"Authorization": f"Bearer {med_token}"})
    assert inbox.status_code == 200
    ids = [q["id"] for q in inbox.json()]
    assert ticket_id in ids


def test_per_ticket_anonymous_alias_is_unique():
    token = _login("priya.cse@campusbridge.edu")
    r1 = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "Anon q1", "description": "Scholarship question 1", "category_slug": "scholarships", "is_anonymous": True},
    )
    r2 = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "Anon q2", "description": "Scholarship question 2", "category_slug": "scholarships", "is_anonymous": True},
    )
    assert r1.status_code == 200 and r2.status_code == 200
    acc_token = _login("accounts.officer@campusbridge.edu")
    inbox = client.get("/api/queries/inbox", headers={"Authorization": f"Bearer {acc_token}"}).json()
    by_id = {q["id"]: q["student_display"] for q in inbox}
    assert by_id[r1.json()["id"]] != by_id[r2.json()["id"]]


def test_reassign_rejects_student_user():
    staff_token = _login("accounts.officer@campusbridge.edu")
    student_token = _login("priya.cse@campusbridge.edu")
    q = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"title": "Fee receipt", "description": "Need fee receipt copy", "category_slug": "fees"},
    ).json()
    res = client.patch(
        f"/api/queries/{q['id']}/status",
        headers={"Authorization": f"Bearer {staff_token}"},
        json={"status": "assigned", "assigned_to_id": 1},
    )
    assert res.status_code == 400


def test_knowledge_endpoint_requires_auth():
    res = client.get("/api/assistant/knowledge")
    assert res.status_code == 401
