import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

client = TestClient(app)


def _login(email: str, password: str = "password123") -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_dual_route_isolation_and_internal_notes():
    student_token = _login("priya.cse@campusbridge.edu")
    accounts_token = _login("accounts.officer@campusbridge.edu")
    counsellor_token = _login("dr.meera@campusbridge.edu")
    admin_token = _login("dean.admin@campusbridge.edu")

    # 1. Analyze scholarship + hostel fee + sleep distress
    tri = client.post(
        "/api/v2/triage/analyze",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"text": "My scholarship is delayed, hostel fee is due, and I haven't been sleeping"},
    )
    assert tri.status_code == 200
    routes = [r["service_slug"] for r in tri.json()["routes"]]
    assert "scholarship" in routes and "counselling" in routes

    # 2. Submit practical scholarship case + separate counselling referral
    sch_res = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {student_token}"},
        json={
            "title": "Scholarship delayed & hostel fee due",
            "description": "Approved summary: Scholarship delayed 2 months, hostel fee deadline approaching.",
            "category_slug": "scholarships",
            "is_anonymous": True,
        },
    )
    assert sch_res.status_code == 200
    sch_id = sch_res.json()["id"]

    couns_res = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {student_token}"},
        json={
            "title": "Sleep & stress support",
            "description": "Approved summary: Experiencing sleep difficulties due to financial pressure.",
            "category_slug": "mental_health",
            "is_anonymous": True,
        },
    )
    assert couns_res.status_code == 200
    couns_id = couns_res.json()["id"]

    # 3. Accounts sees scholarship, NOT counselling
    acc_inbox = [q["id"] for q in client.get("/api/queries/inbox", headers={"Authorization": f"Bearer {accounts_token}"}).json()]
    assert sch_id in acc_inbox
    assert couns_id not in acc_inbox

    # 4. Counsellor sees counselling, NOT scholarship
    couns_inbox = [q["id"] for q in client.get("/api/queries/inbox", headers={"Authorization": f"Bearer {counsellor_token}"}).json()]
    assert couns_id in couns_inbox
    assert sch_id not in couns_inbox

    # 5. Admin cannot see counselling case
    admin_inbox = [q["id"] for q in client.get("/api/queries/inbox", headers={"Authorization": f"Bearer {admin_token}"}).json()]
    assert couns_id not in admin_inbox

    # 6. Staff adds internal note -> hidden from student
    note_res = client.post(
        f"/api/v2/cases/{sch_id}/responses",
        headers={"Authorization": f"Bearer {accounts_token}"},
        json={"message": "Internal: check ePass batch 4", "is_internal_note": True},
    )
    assert note_res.status_code == 200

    student_detail = client.get(f"/api/queries/{sch_id}", headers={"Authorization": f"Bearer {student_token}"}).json()
    msgs = [r["message"] for r in student_detail.get("responses", [])]
    assert "Internal: check ePass batch 4" not in msgs


def test_support_map_auth_and_12_services():
    # Unauthenticated -> 401
    assert client.get("/api/v2/support-map").status_code == 401

    token = _login("priya.cse@campusbridge.edu")
    res = client.get("/api/v2/support-map", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    services = res.json()
    assert len(services) == 12
    assert all("is_demo_data" in s for s in services)
