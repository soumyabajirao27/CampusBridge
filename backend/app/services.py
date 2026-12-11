import json
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from .models import (
    AuditLog,
    Department,
    EscalationHistory,
    IncidentCluster,
    Notification,
    Query,
    QueryCategory,
    SLAPolicy,
    User,
)


def log_audit(
    db: Session,
    actor_id: Optional[int],
    action: str,
    target_type: str,
    target_id: Optional[int] = None,
    details: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details,
    )
    db.add(entry)
    return entry


# ---------------------------------------------------------------------------
# Priority, Severity, Urgency & Routing Matrix
# ---------------------------------------------------------------------------
def compute_priority_matrix(
    category_slug: str,
    urgency: str,
    triage_level: int,
    deadline_detected: bool = False,
    safety_or_wellbeing: bool = False,
) -> Dict[str, Any]:
    """
    Separates Severity, Urgency, Priority, Routing Level, and SLA Target
    with a transparent rationale.
    """
    if safety_or_wellbeing or triage_level == 4:
        severity = "Critical"
        priority = "Urgent"
        routing_level = "L4_Emergency_Human"
        sla_hours = 2
        rationale = (
            "Level 4 Priority: Safety, wellbeing, or critical academic deadline requires "
            "immediate trained human review (2h SLA)."
        )
    elif urgency == "Immediate" or deadline_detected:
        severity = "High"
        priority = "Urgent"
        routing_level = "L3_Department"
        sla_hours = 4
        rationale = (
            "Urgent Priority: Imminent deadline or service blockage detected; "
            "prioritized for rapid department action (4h SLA)."
        )
    elif urgency == "High":
        severity = "High"
        priority = "High"
        routing_level = "L3_Department"
        sla_hours = 12
        rationale = "High Priority: Significant student impact or active service disruption (12h SLA)."
    elif triage_level == 2:
        severity = "Low"
        priority = "Normal"
        routing_level = "L2_Peer"
        sla_hours = 48
        rationale = "Normal Priority: Peer mentor / guidance request (48h SLA)."
    else:
        severity = "Moderate"
        priority = "Normal"
        routing_level = "L3_Department"
        sla_hours = 24
        rationale = "Normal Priority: Standard departmental service request (24h SLA)."

    return {
        "severity": severity,
        "urgency": urgency,
        "priority": priority,
        "routing_level": routing_level,
        "sla_hours": sla_hours,
        "priority_rationale": rationale,
    }


# ---------------------------------------------------------------------------
# Real SLA Engine
# ---------------------------------------------------------------------------
def add_business_hours(start_dt: datetime, hours: int, business_hours_only: bool = True) -> datetime:
    if not business_hours_only or hours <= 4:
        return start_dt + timedelta(hours=hours)
    current = start_dt
    remaining = hours
    while remaining > 0:
        current += timedelta(hours=1)
        # Mon-Sat (0..5), 9:00 to 17:00
        if current.weekday() < 6 and 9 <= current.hour < 17:
            remaining -= 1
    return current


def compute_sla_deadlines(
    db: Session,
    department_id: Optional[int],
    priority: str,
    created_at: Optional[datetime] = None,
) -> Tuple[datetime, datetime, int]:
    now = created_at or datetime.utcnow()
    policy = (
        db.query(SLAPolicy)
        .filter(SLAPolicy.department_id == department_id, SLAPolicy.priority == priority)
        .first()
    )
    if not policy:
        policy = (
            db.query(SLAPolicy)
            .filter(SLAPolicy.department_id == None, SLAPolicy.priority == priority)
            .first()
        )
    if policy:
        resp_h = policy.response_hours
        res_h = policy.resolution_hours
        biz_only = policy.business_hours_only
    else:
        defaults = {"Urgent": (1, 4, False), "High": (4, 12, True), "Normal": (8, 48, True)}
        resp_h, res_h, biz_only = defaults.get(priority, (8, 48, True))

    response_due = add_business_hours(now, resp_h, biz_only)
    resolution_due = add_business_hours(now, res_h, biz_only)
    return response_due, resolution_due, res_h


def run_sla_check(
    db: Session,
    test_clock_offset_hours: float = 0.0,
    actor_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Evaluates all active non-paused queries against their real SLA deadlines.
    If test_clock_offset_hours > 0, uses a simulated future clock and marks
    any resulting escalation with is_simulated_clock=True.
    """
    now = datetime.utcnow() + timedelta(hours=test_clock_offset_hours)
    is_sim = test_clock_offset_hours > 0

    active_queries = (
        db.query(Query)
        .filter(Query.status.notin_(["resolved", "closed"]))
        .all()
    )
    admin_user = (
        db.query(User)
        .join(User.role)
        .filter(User.is_active == True)
        .filter(User.role.has(name="admin"))
        .first()
    )

    breached_count = 0
    at_risk_count = 0
    escalated_tickets: List[str] = []

    for q in active_queries:
        if q.status == "waiting_for_student" or q.sla_paused_at is not None:
            q.sla_status = "paused"
            continue

        due = q.resolution_due_at or (q.created_at + timedelta(hours=q.sla_hours or 48))
        paused_delta = timedelta(seconds=q.sla_paused_seconds or 0)
        effective_due = due + paused_delta

        if now > effective_due:
            q.sla_status = "breached"
            breached_count += 1
            if not q.is_escalated:
                q.is_escalated = True
                q.escalated_at = now
                q.escalation_reason = (
                    f"SLA resolution deadline breached ({'Simulated test clock' if is_sim else 'Real-time SLA monitor'})."
                )
                q.escalated_to_id = admin_user.id if admin_user else None
                db.add(
                    EscalationHistory(
                        query_id=q.id,
                        event_type="sla_breach",
                        reason=q.escalation_reason,
                        escalated_from_id=q.assigned_to_id,
                        escalated_to_id=q.escalated_to_id,
                        is_simulated_clock=is_sim,
                    )
                )
                if admin_user:
                    db.add(
                        Notification(
                            user_id=admin_user.id,
                            title=f"SLA Breach Escalation: {q.ticket_code}",
                            message=f"{q.title} exceeded its SLA deadline and was escalated.",
                            notif_type="query",
                            link_path="/admin-analytics",
                        )
                    )
                escalated_tickets.append(q.ticket_code)
        elif (effective_due - now).total_seconds() <= 2 * 3600:
            q.sla_status = "at_risk"
            at_risk_count += 1
        else:
            q.sla_status = "on_track"

    if actor_id:
        log_audit(
            db,
            actor_id,
            "sla_check_run",
            "system",
            None,
            f"Checked {len(active_queries)} active cases; breached={breached_count}, escalated={len(escalated_tickets)}, sim_offset_h={test_clock_offset_hours}",
        )
    db.commit()
    return {
        "checked": len(active_queries),
        "breached": breached_count,
        "at_risk": at_risk_count,
        "newly_escalated": escalated_tickets,
        "is_simulated_clock": is_sim,
        "evaluated_at": now.isoformat(),
    }


# ---------------------------------------------------------------------------
# Multilingual & Advanced AI Triage Engine
# ---------------------------------------------------------------------------
MULTILINGUAL_MAP = {
    # Hindi & Hinglish
    "छात्रवृत्ति": "scholarship",
    "फीस": "fees",
    "परीक्षा": "exam",
    "हॉस्टल": "hostel",
    "वाईफाई": "wifi",
    "नहीं आ रहा": "not working",
    "कब आएगा": "when will it arrive",
    "मदद": "help",
    "तबीयत": "health sick",
    "बुखार": "fever sick",
    "तनाव": "stress",
    "परेशान": "distressed",
    # Marathi
    "शिष्यवृत्ती": "scholarship",
    "शुल्क": "fees",
    "परीक्षा": "exam",
    "वसतिगृह": "hostel",
    "हॉल तिकीट": "hall ticket",
    "मदत करा": "please help",
    "आरोग्य": "health medical",
    "ताण": "stress",
    "वेळापत्रक": "timetable",
    "ओळखपत्र": "id card",
}


def detect_language_and_normalize(text: str) -> Tuple[str, str]:
    """Detects en / hi / mr and produces an English-normalized string for triage."""
    has_devanagari = any("\u0900" <= ch <= "\u097f" for ch in text)
    lang = "en"
    if has_devanagari:
        # Simple heuristic: Marathi-specific words vs Hindi
        if any(w in text for w in ["शिष्यवृत्ती", "वसतिगृह", "ओळखपत्र", "ताण", "करा", "आहे", "नाही"]):
            lang = "mr"
        else:
            lang = "hi"
    normalized = text
    for src, tgt in MULTILINGUAL_MAP.items():
        if src in normalized:
            normalized = normalized.replace(src, f" {tgt} ")
    return lang, normalized.strip()


def analyze_query_v2(
    db: Session,
    title: str,
    description: str,
) -> Dict[str, Any]:
    raw_text = f"{title} {description}".strip()
    lang, normalized = detect_language_and_normalize(raw_text)
    lower = normalized.lower()

    # Intent & Category scoring
    intent_patterns = [
        ("wellbeing_crisis", "mental_health", ["suicide", "self-harm", "self harm", "depress", "panic", "hopeless", "anxious", "stress", "counsel", "overwhelmed", "distress"]),
        ("medical_assistance", "medical", ["fever", "sick", "bleeding", "faint", "injury", "hospital", "ambulance", "clinic", "doctor", "medical", "pain"]),
        ("hall_ticket_exam_block", "administration", ["hall ticket", "admit card", "exam", "midterm", "practical", "viva", "attendance"]),
        ("scholarship_delay", "scholarships", ["scholarship", "stipend", "epass", "nsp", "fellowship", "bursary"]),
        ("fee_reimbursement_or_dues", "fees", ["fee", "fees", "tuition", "reimburse", "reimbursement", "refund", "receipt", "challan", "payment", "dues"]),
        ("hostel_wifi_or_facility", "hostel", ["wifi", "wi-fi", "internet", "hostel", "mess", "water", "room", "warden", "outpass", "ragging"]),
        ("academic_resources", "academics", ["notes", "syllabus", "lab", "manual", "assignment", "timetable", "faculty", "hod", "subject", "dbms", "dsa"]),
        ("id_or_certificate", "administration", ["id card", "bonafide", "certificate", "transcript", "tc", "migration", "bus pass", "library"]),
    ]

    best_intent = "general_student_query"
    best_cat = "academics"
    best_hits = 0
    for intent, cat, kws in intent_patterns:
        hits = sum(1 for kw in kws if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_intent = intent
            best_cat = cat

    confidence = min(0.95, 0.45 + 0.15 * best_hits) if best_hits > 0 else 0.35

    # Deadline & urgency detection (even with calm language)
    deadline_kws = ["tomorrow", "today", "deadline", "hall ticket", "exam in", "blocked", "due", "last date", "this week"]
    deadline_detected = any(kw in lower for kw in deadline_kws)
    safety_or_wellbeing = best_cat in ("mental_health", "medical") or "ragging" in lower or "unsafe" in lower

    if safety_or_wellbeing or ("suicide" in lower or "bleeding" in lower or "faint" in lower):
        urgency = "Immediate"
        triage_level = 4
    elif deadline_detected or any(kw in lower for kw in ["urgent", "not working", "down", "blocked", "cannot access"]):
        urgency = "High"
        triage_level = 3
    else:
        urgency = "Medium"
        triage_level = 3

    # Missing info & follow-up questions
    follow_ups: List[str] = []
    missing_info_list: List[str] = []
    if best_cat == "scholarships":
        if not any(w in lower for w in ["nsp", "epass", "merit", "post-matric"]):
            missing_info_list.append("Scholarship scheme name")
            follow_ups.append("Could you clarify which scholarship scheme you applied for (e.g., NSP, ePASS, Merit)?")
        if not any(w in lower for w in ["approved", "sanctioned", "pending", "verified"]):
            missing_info_list.append("Approval status")
            follow_ups.append("Has your application been approved/verified by the institute?")
        if not re.search(r"\b\d{5,}\b", raw_text):
            missing_info_list.append("Application reference number")
            follow_ups.append("Do you have an application reference number?")
    elif best_cat == "fees":
        if not re.search(r"(rcp|txn|utr|ref|challan|\d{5,})", lower):
            missing_info_list.append("Transaction/Receipt ID")
            follow_ups.append("Please share your transaction ID, challan number, or upload the fee receipt.")
    elif best_cat == "hostel" and ("wifi" in lower or "wi-fi" in lower):
        if not any(w in lower for w in ["block", "floor", "room", "bh-", "gh-", "hostel-"]):
            missing_info_list.append("Hostel block / floor")
            follow_ups.append("Which hostel block and floor is experiencing the Wi-Fi outage?")

    matrix = compute_priority_matrix(
        category_slug=best_cat,
        urgency=urgency,
        triage_level=triage_level,
        deadline_detected=deadline_detected,
        safety_or_wellbeing=safety_or_wellbeing,
    )

    cat_obj = db.query(QueryCategory).filter(QueryCategory.slug == best_cat).first()
    dept_obj = (
        db.query(Department).filter(Department.id == cat_obj.default_department_id).first()
        if cat_obj and cat_obj.default_department_id
        else None
    )

    requires_human_review = safety_or_wellbeing or confidence < 0.55 or deadline_detected
    recommended_action = (
        "Escalate immediately to trained counsellor/medical team for human review."
        if safety_or_wellbeing
        else f"Route to {dept_obj.name if dept_obj else 'Administration'} ({matrix['routing_level']})."
    )

    return {
        "language": lang,
        "normalized_text": normalized,
        "detected_intent": best_intent,
        "suggested_category_slug": best_cat,
        "recommended_department_id": dept_obj.id if dept_obj else None,
        "recommended_department_name": dept_obj.name if dept_obj else "General Administration",
        "confidence": round(confidence, 2),
        "triage_level": triage_level,
        "severity": matrix["severity"],
        "urgency": matrix["urgency"],
        "priority": matrix["priority"],
        "routing_level": matrix["routing_level"],
        "sla_hours": matrix["sla_hours"],
        "priority_rationale": matrix["priority_rationale"],
        "missing_info": ", ".join(missing_info_list) if missing_info_list else "None",
        "follow_up_questions": follow_ups,
        "recommended_action": recommended_action,
        "requires_human_review": requires_human_review,
        "ai_reasoning": f"Detected intent '{best_intent}' (confidence {round(confidence*100)}%) in {lang.upper()}. {matrix['priority_rationale']}",
    }


def recommend_staff_assignee(db: Session, department_id: Optional[int]) -> Optional[User]:
    """Smart workload distribution: picks active staff in department with fewest open cases."""
    if not department_id:
        return None
    staff_members = (
        db.query(User)
        .join(User.role)
        .filter(User.department_id == department_id, User.is_active == True)
        .filter(User.role.has(name="staff") | User.role.has(name="counsellor"))
        .all()
    )
    if not staff_members:
        return None
    best_user = None
    min_load = 10**9
    for u in staff_members:
        load = (
            db.query(Query)
            .filter(Query.assigned_to_id == u.id, Query.status.notin_(["resolved", "closed"]))
            .count()
        )
        if load < min_load:
            min_load = load
            best_user = u
    return best_user


def detect_or_link_incident_cluster(
    db: Session,
    query: Query,
    category_slug: str,
) -> Optional[IncidentCluster]:
    """Detects semantically similar recent complaints (e.g., hostel Wi-Fi outage) and groups them."""
    text = f"{query.title} {query.description}".lower()
    tokens = {w for w in re.findall(r"[a-z0-9]{3,}", text) if w not in {"the", "and", "for", "not", "with", "this", "from", "have"}}
    if len(tokens) < 2:
        return None

    recent_open = (
        db.query(Query)
        .filter(Query.id != query.id, Query.status.notin_(["resolved", "closed"]))
        .order_by(Query.created_at.desc())
        .limit(30)
        .all()
    )
    matches = []
    for other in recent_open:
        o_tokens = {w for w in re.findall(r"[a-z0-9]{3,}", f"{other.title} {other.description}".lower()) if w not in {"the", "and", "for", "not", "with", "this", "from", "have"}}
        if not o_tokens:
            continue
        jaccard = len(tokens & o_tokens) / max(1, len(tokens | o_tokens))
        if jaccard >= 0.28:
            matches.append(other)

    if not matches:
        return None

    # Reuse existing cluster if any match already has one
    cluster = None
    for m in matches:
        if m.parent_incident_id:
            cluster = db.query(IncidentCluster).filter(IncidentCluster.id == m.parent_incident_id).first()
            if cluster:
                break

    if not cluster:
        cluster = IncidentCluster(
            title=f"Common Incident: {query.title[:120]}",
            category_slug=category_slug,
            department_id=query.routed_department_id,
            affected_location="Hostel / Campus" if "hostel" in text or "wifi" in text else "Campus",
            status="detected",
            report_count=len(matches) + 1,
        )
        db.add(cluster)
        db.flush()
        for m in matches:
            m.parent_incident_id = cluster.id
    else:
        cluster.report_count = (cluster.report_count or 1) + 1

    query.parent_incident_id = cluster.id
    return cluster
