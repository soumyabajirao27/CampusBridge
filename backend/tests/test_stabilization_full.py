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
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


def test_auth_all_7_roles_and_negative_cases():
    accounts = [
        "priya.cse@campusbridge.edu",
        "vikram.mentor@campusbridge.edu",
        "prof.sharma@campusbridge.edu",
        "accounts.officer@campusbridge.edu",
        "dr.meera@campusbridge.edu",
        "dr.kiran@campusbridge.edu",
        "dean.admin@campusbridge.edu",
    ]
    for email in accounts:
        tok = _login(email)
        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert me.status_code == 200
        assert me.json()["email"] == email

    # Invalid credentials
    assert client.post("/api/auth/login", json={"email": "priya.cse@campusbridge.edu", "password": "wrong"}).status_code == 401
    # Invalid token
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401
    # Missing token
    assert client.get("/api/auth/me").status_code == 401


def test_idor_and_role_boundaries():
    priya_tok = _login("priya.cse@campusbridge.edu")
    ananya_tok = _login("ananya.cse@campusbridge.edu")
    mentor_tok = _login("vikram.mentor@campusbridge.edu")
    admin_tok = _login("dean.admin@campusbridge.edu")

    # Priya creates a private query
    q = client.post(
        "/api/queries",
        headers={"Authorization": f"Bearer {priya_tok}"},
        json={"title": "Private query", "description": "My personal issue", "category_slug": "academics", "is_anonymous": True},
    ).json()

    # Ananya cannot reply to or access Priya's query (IDOR check)
    assert (
        client.post(
            f"/api/queries/{q['id']}/responses",
            headers={"Authorization": f"Bearer {ananya_tok}"},
            json={"message": "hi"},
        ).status_code
        == 403
    )

    # Student cannot access staff/admin endpoints
    for path in ["/api/queries/inbox", "/api/v2/analytics/predictive", "/api/v2/audit-logs", "/api/v2/triage-lab", "/api/admin/analytics"]:
        assert client.get(path, headers={"Authorization": f"Bearer {priya_tok}"}).status_code == 403, f"Student accessed {path}"

    # Mentor inbox never contains safety_conduct or mental_health
    mentor_inbox = client.get("/api/queries/inbox", headers={"Authorization": f"Bearer {mentor_tok}"})
    assert mentor_inbox.status_code == 200
    for item in mentor_inbox.json():
        assert item["category_slug"] not in ("safety_conduct", "mental_health", "medical")

    # Admin can access analytics & audit logs
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert client.get("/api/v2/analytics/predictive", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert client.get("/api/v2/audit-logs", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200


def test_existing_v1_and_v2_modules_healthy():
    student_tok = _login("priya.cse@campusbridge.edu")
    staff_tok = _login("prof.sharma@campusbridge.edu")
    headers_s = {"Authorization": f"Bearer {student_tok}"}
    headers_f = {"Authorization": f"Bearer {staff_tok}"}

    for path in [
        "/api/resources",
        "/api/community/posts",
        "/api/events",
        "/api/campus/locations",
        "/api/wellbeing/slots",
        "/api/notifications",
        "/api/assistant/knowledge",
        "/api/v2/support-map",
    ]:
        res = client.get(path, headers=headers_s)
        assert res.status_code == 200, f"Failed {path}: {res.status_code}"

    for path in ["/api/v2/cases", "/api/v2/incidents", "/api/v2/alerts"]:
        res = client.get(path, headers=headers_f)
        assert res.status_code == 200, f"Failed {path}: {res.status_code}"
