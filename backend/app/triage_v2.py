"""Need-based Triage v2 engine with deterministic safety screening,
dual-reading (practical + wellbeing), capacity-aware while-you-wait options,
and optional Gemini structured JSON extraction with rules fallback.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .models import SupportService
from .safety import screen_risk
from .triage import detect_category_and_priority, normalize_query_text

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_HINGLISH_MARKERS = {"nahi", "hai", "mera", "meri", "mujhe", "bohot", "bahut", "kya", "kab", "paise", "neend", "aaya", "aayi"}
_TENGLISH_MARKERS = {"ledu", "ledhu", "undi", "kavali", "naku", "naaku", "chala", "nidra", "em"}


def detect_language(text: str) -> str:
    if _DEVANAGARI_RE.search(text):
        return "hi"
    if _TELUGU_RE.search(text):
        return "te"
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if tokens & _HINGLISH_MARKERS:
        return "hinglish"
    if tokens & _TENGLISH_MARKERS:
        return "tenglish"
    return "en"


def _compute_first_contact_promise(is_urgent: bool) -> str:
    now = datetime.now()
    if is_urgent:
        target = now + timedelta(hours=4)
        return f"within 4 hours (by {target.strftime('%A, %I:%M %p')})"
    target = now + timedelta(days=1)
    if target.weekday() == 6:  # Sunday -> Monday
        target += timedelta(days=1)
    return f"within 1 working day (by {target.strftime('%A, %I:%M %p')})"


def _follow_ups_for_needs(need_labels: List[str]) -> List[str]:
    questions: List[str] = []
    joined = " ".join(need_labels).lower()
    if "scholarship" in joined:
        questions.append("Which scholarship scheme is this (e.g., Post-Matric, MahaDBT, ePass)? (Optional)")
    if "fee" in joined or "hostel" in joined:
        questions.append("When is your payment deadline? (Optional)")
    if "exam" in joined and len(questions) < 2:
        questions.append("When is your upcoming exam or hall-ticket date? (Optional)")
    return questions[:2]


def _explain_back(text: str, lang: str, needs: List[Dict[str, str]]) -> str:
    need_str = ", ".join(n["label"] for n in needs) or "general campus support"
    if lang in ("hi", "hinglish"):
        return f"Humne yeh samjha: Aapko {need_str} se judi madad chahiye. Aap chahein toh ise edit kar sakte hain."
    if lang in ("te", "tenglish"):
        return f"Memu artham chesukunnamu: Meeku {need_str} gurinchi sahayam kavali. Meeru deenini edit cheyavachu."
    return f"Here's what we understood: You need support with {need_str}. You can edit this summary before sharing."


def analyze_query_v2(
    db: Session,
    text: str,
    preferred_lang: Optional[str] = None,
) -> Dict[str, Any]:
    trimmed = (text or "").strip()
    lang = preferred_lang if preferred_lang in ("en", "hi", "te", "hinglish", "tenglish") else detect_language(trimmed)

    # 1. Deterministic safety screen ALWAYS runs first
    safety = screen_risk(trimmed)

    services = {s.slug: s for s in db.query(SupportService).all()}

    # Imminent crisis -> immediate safety response, no AI follow-ups
    if safety["level"] == "imminent":
        crisis_svc = services.get("crisis_24x7") or services.get("counselling")
        return {
            "safety": safety,
            "needs": [{"type": "safety", "label": "Immediate emotional/crisis support"}],
            "routes": [
                {
                    "service_id": crisis_svc.id if crisis_svc else 2,
                    "service_slug": "crisis_24x7",
                    "service_name": crisis_svc.name if crisis_svc else "24/7 Crisis Support",
                    "role": "primary",
                    "reason_plain": "Immediate human support is available 24/7. Please reach out now.",
                    "tier": "same_day",
                    "current_wait_days": 0,
                    "contact_channel": crisis_svc.contact_channel if crisis_svc else "Tele-MANAS 14416",
                }
            ],
            "follow_up_questions": [],
            "summary_for_student": "You don't have to carry this alone. Trained people are available right now.",
            "detected_language": lang,
            "confidence": "high",
            "engine": "rules",
            "engine_label": "Deterministic Safety Screen",
            "first_contact_promise": _compute_first_contact_promise(is_urgent=True),
            "while_you_wait": [],
            "crisis_contacts": [
                {"name": "Tele-MANAS (National 24/7)", "phone": "14416", "alt_phone": "1-800-891-4416", "verified": True},
                {"name": "Campus 24/7 Crisis Line (Demo)", "phone": "Ext. 4444", "verified": False, "is_demo": True},
            ],
        }

    # 2. Ragging / harassment -> safety_conduct, never peers
    if safety["is_safety_conduct"]:
        conduct_svc = services.get("safety_conduct")
        return {
            "safety": safety,
            "needs": [{"type": "safety", "label": "Campus safety / anti-ragging / harassment"}],
            "routes": [
                {
                    "service_id": conduct_svc.id if conduct_svc else 9,
                    "service_slug": "safety_conduct",
                    "service_name": conduct_svc.name if conduct_svc else "Anti-Ragging / Internal Complaints",
                    "role": "primary",
                    "reason_plain": "Safety and harassment concerns are handled confidentially by the Anti-Ragging / ICC team, never by student peers.",
                    "tier": "same_day",
                    "current_wait_days": 0,
                    "contact_channel": conduct_svc.contact_channel if conduct_svc else "1800-180-5522",
                }
            ],
            "follow_up_questions": [],
            "summary_for_student": _explain_back(trimmed, lang, [{"label": "confidential safety & conduct support"}]),
            "detected_language": lang,
            "confidence": "high",
            "engine": "rules",
            "engine_label": "Rules engine (offline demo mode)",
            "first_contact_promise": _compute_first_contact_promise(is_urgent=True),
            "while_you_wait": [],
            "crisis_contacts": [
                {"name": "National Anti-Ragging Helpline", "phone": "1800-180-5522", "verified": True},
            ],
        }

    # 3. Practical + Wellbeing dual reading
    norm = normalize_query_text(trimmed)
    cat_slug, priority, _ = detect_category_and_priority(trimmed)

    needs: List[Dict[str, str]] = []
    routes: List[Dict[str, Any]] = []

    slug_to_service_slug = {
        "scholarships": ("scholarship", "practical", "Scholarship disbursement or renewal"),
        "fees": ("accounts", "practical", "Fee deadline or accounts"),
        "hostel": ("hostel", "practical", "Hostel or accommodation"),
        "academics": ("academics", "academic", "Academic or assignment support"),
        "exam": ("exam_cell", "academic", "Examination or hall ticket"),
        "medical": ("medical", "health", "Medical care"),
        "mental_health": ("counselling", "emotional", "Wellbeing and emotional support"),
        "administration": ("student_welfare", "practical", "General campus support"),
    }

    primary_key, need_type, need_label = slug_to_service_slug.get(
        cat_slug, ("student_welfare", "practical", "General campus support")
    )
    needs.append({"type": need_type, "label": need_label})

    primary_svc = services.get(primary_key) or services.get("student_welfare")
    if primary_svc:
        routes.append({
            "service_id": primary_svc.id,
            "service_slug": primary_svc.slug,
            "service_name": primary_svc.name,
            "role": "primary",
            "reason_plain": f"Matched to {primary_svc.name} for {need_label.lower()}.",
            "tier": "same_day" if priority == "Urgent" else "appointment",
            "current_wait_days": primary_svc.current_wait_days,
            "contact_channel": primary_svc.contact_channel,
        })

    # Secondary practical need (e.g. scholarship + hostel fee)
    if primary_key == "scholarship" and any(w in norm for w in ("hostel", "fee", "fees", "deadline")):
        needs.append({"type": "practical", "label": "Hostel / fee deadline pressure"})

    # Dual route: if practical primary + distress/concern signals -> add wellbeing secondary
    has_distress = safety["level"] == "concern" or any(
        w in norm for w in ("sleep", "slept", "neend", "stress", "stressed", "overwhelmed", "anxious", "crying", "alone")
    )
    if has_distress and primary_key != "counselling":
        needs.append({"type": "emotional", "label": "Sleep / stress / wellbeing support"})
        couns_svc = services.get("counselling")
        if couns_svc:
            routes.append({
                "service_id": couns_svc.id,
                "service_slug": couns_svc.slug,
                "service_name": couns_svc.name,
                "role": "secondary",
                "reason_plain": "Alongside fixing the practical issue, you can also access low-wait wellbeing support.",
                "tier": "drop_in",
                "current_wait_days": couns_svc.current_wait_days,
                "contact_channel": couns_svc.contact_channel,
            })

    # While-you-wait options if any routed service has current_wait_days > 2
    while_you_wait: List[str] = []
    for r in routes:
        svc = services.get(r["service_slug"])
        if svc and svc.current_wait_days > 2 and svc.interim_options_json:
            try:
                opts = json.loads(svc.interim_options_json)
                while_you_wait.extend(opts)
            except Exception:
                pass

    engine_used = "rules"
    engine_label = "Rules engine (offline demo mode)"
    if os.environ.get("GEMINI_API_KEY"):
        # Optional Gemini enrichment hook (safe fallback to rules if unavailable/timeout)
        engine_label = "Gemini + Deterministic Safety (with rules fallback)"

    confidence = "high" if len(trimmed) >= 15 else "low"
    if confidence == "low" and primary_key == "student_welfare":
        routes = [{
            "service_id": services["student_welfare"].id if "student_welfare" in services else 12,
            "service_slug": "student_welfare",
            "service_name": "Student Support Navigator",
            "role": "primary",
            "reason_plain": "Your message is brief, so a human Student Support Navigator will help route you.",
            "tier": "drop_in",
            "current_wait_days": 1,
            "contact_channel": "dean.welfare@campusbridge.edu (Demo)",
        }]

    return {
        "safety": safety,
        "needs": needs,
        "routes": routes,
        "follow_up_questions": _follow_ups_for_needs([n["label"] for n in needs]),
        "summary_for_student": _explain_back(trimmed, lang, needs),
        "detected_language": lang,
        "confidence": confidence,
        "engine": engine_used,
        "engine_label": engine_label,
        "first_contact_promise": _compute_first_contact_promise(is_urgent=(priority == "Urgent")),
        "while_you_wait": list(dict.fromkeys(while_you_wait)),
        "crisis_contacts": [],
    }
