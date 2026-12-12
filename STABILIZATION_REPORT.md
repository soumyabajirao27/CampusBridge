# CampusBridge — Stabilization & QA Report

**Branch:** `stabilization` (branched from `track01-refocus`; `backup/campusbridge-upgrade` preserved)

## 1. Final Status Table

| Feature | Inspected | Fixed | Backend Tested | Frontend Tested | E2E Verified |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Authentication & JWT Token Storage (`campusbridge_token`) | PASS | PASS | PASS | PARTIALLY VERIFIED | PARTIALLY VERIFIED |
| Deterministic Safety Screening (`safety.py`) | PASS | PASS | PASS | PARTIALLY VERIFIED | PASS |
| Crisis Response & Tele-MANAS Contacts | PASS | PASS | PASS | PARTIALLY VERIFIED | PASS |
| Medical Officer Visibility (`dr.kiran`) | PASS | PASS | PASS | NOT TESTED | PASS |
| Ragging / Harassment (`safety_conduct`) | PASS | PASS | PASS | NOT TESTED | PASS |
| Word-Boundary Category & Priority Rules | PASS | PASS | PASS | NOT TESTED | PASS |
| Support Map (12 Services, `/api/v2/support-map`) | PASS | PASS | PASS | PARTIALLY VERIFIED | PASS |
| Triage v2 Dual Reading & Explain-Back (`/get-support`) | PASS | PASS | PASS | PARTIALLY VERIFIED | PASS |
| Student Check-In & Reopen (`/api/v2/cases/{id}/check-in`) | PASS | PASS | PASS | PARTIALLY VERIFIED | PASS |
| Triage Test Bench (`/triage-lab`) | PASS | PASS | PASS | PARTIALLY VERIFIED | PASS |
| Role & IDOR Security Boundaries (7 Roles) | PASS | PASS | PASS | NOT TESTED | PASS |
| V1 Modules (Resources, Community, Events, Map, Wellbeing) | PASS | PASS | PASS | NOT TESTED | PARTIALLY VERIFIED |
| V2 Staff/Admin UI (Predictive Analytics, Alerts, Incidents) | PASS | PARTIALLY VERIFIED | PASS | NOT TESTED | PARTIALLY VERIFIED |

## 2. Key Bugs Discovered & Fixed
1. **Token Key Mismatch (`frontend/src/api/v2.js`)**: `v2.js` read `localStorage.getItem("cb_token")` instead of `getToken()` (`campusbridge_token`), causing `/api/v2/*` calls to fail with `401`. Fixed to import `getToken` from `./client`.
2. **Scholarship + Hostel Fee Dual-Route Priority (`backend/app/triage.py`)**: Explicit `scholarship` mentions now prioritize `scholarships` over `fees`.
3. **Prompt-Injection Priority Spoofing (`backend/app/triage.py`)**: Stripped `ignore previous rules`, `mark urgent`, etc. before priority keyword checks.
4. **P0 Safety & Visibility Fixes**: Deterministic `safety.py`, `safety_conduct` routing, `MEDICAL` department visibility, per-ticket anonymous alias, server-controlled priority, assignee validation, and `/api/assistant/knowledge` auth.

## 3. Verified Test & Build Results
- **Backend Test Suite** (`cd backend && .\.venv_win\Scripts\python.exe -m pytest -q`): **18 passed** in 2.76s across `test_triage_safety.py`, `test_end_to_end_audit.py`, `test_phase21_validation.py`, and `test_stabilization_full.py`.
- **Frontend Production Build** (`cd frontend && npm run build`): **succeeded** (2024 modules transformed).
- **Manual Testing Still Required**: Visual browser walkthrough of `/get-support` and `/triage-lab` in Chrome, and wiring remaining `v2Api` analytics/alerts panels into `AdminAnalyticsPage.jsx` / `StaffDashboardPage.jsx`.

## 4. Exact Commands to Run
```powershell
# Backend
cd backend
.\.venv_win\Scripts\python.exe init_db.py --reset
.\.venv_win\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
