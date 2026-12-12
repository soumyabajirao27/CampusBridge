import { getToken } from "./client";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

function authHeaders() {
  const token = getToken();
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function req(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { ...authHeaders(), ...(options.headers || {}) },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

export const v2Api = {
  previewTriage: (title, description) =>
    req("/api/v2/triage/preview", { method: "POST", body: JSON.stringify({ title, description }) }),
  listCases: (queue = "all", search = "") =>
    req(`/api/v2/cases?queue=${encodeURIComponent(queue)}&search=${encodeURIComponent(search)}`),
  claimCase: (id) => req(`/api/v2/cases/${id}/claim`, { method: "POST" }),
  reassignCase: (id, to_user_id, reason) =>
    req(`/api/v2/cases/${id}/reassign`, { method: "POST", body: JSON.stringify({ to_user_id, reason }) }),
  updateStatus: (id, status, note = "") =>
    req(`/api/v2/cases/${id}/status`, { method: "POST", body: JSON.stringify({ status, note }) }),
  reopenCase: (id, reason) =>
    req(`/api/v2/cases/${id}/reopen`, { method: "POST", body: JSON.stringify({ reason }) }),
  addResponse: (id, message, is_internal_note = false) =>
    req(`/api/v2/cases/${id}/responses`, { method: "POST", body: JSON.stringify({ message, is_internal_note }) }),
  runSlaCheck: (test_clock_offset_hours = 0) =>
    req("/api/v2/sla/run-check", { method: "POST", body: JSON.stringify({ test_clock_offset_hours }) }),
  listIncidents: () => req("/api/v2/incidents"),
  confirmIncident: (id) => req(`/api/v2/incidents/${id}/confirm`, { method: "POST" }),
  listAlerts: () => req("/api/v2/alerts"),
  resolveAlert: (id) => req(`/api/v2/alerts/${id}/resolve`, { method: "POST" }),
  predictiveAnalytics: () => req("/api/v2/analytics/predictive"),
  auditLogs: () => req("/api/v2/audit-logs"),
  supportMap: () => req("/api/v2/support-map"),
  analyzeTriage: (text, preferred_lang = null) =>
    req("/api/v2/triage/analyze", { method: "POST", body: JSON.stringify({ text, preferred_lang }) }),
  submitCheckIn: (caseId, outcome, note = "") =>
    req(`/api/v2/cases/${caseId}/check-in`, { method: "POST", body: JSON.stringify({ outcome, note }) }),
  runTriageLab: () => req("/api/v2/triage-lab"),
};
