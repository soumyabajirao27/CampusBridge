"""Deterministic safety screening module.

Runs BEFORE any category detection or optional LLM processing.
Uses word-boundary / normalized-token matching (never raw substring)
so words like 'extension' or 'feel' do not trigger false positives.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

_LEXICON_PATH = Path(__file__).resolve().parent / "data" / "risk_lexicon.json"


def _load_lexicon() -> Dict[str, Any]:
    with _LEXICON_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _normalize(text: str) -> str:
    # Lowercase and collapse whitespace; preserve Devanagari & Telugu Unicode blocks
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0C00-\u0C7F'-]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _phrase_matches(normalized_text: str, phrase: str) -> bool:
    p = _normalize(phrase)
    if not p:
        return False
    # For ASCII/Latin phrases, enforce word boundaries so 'tension' != 'extension'
    if re.search(r"[a-z0-9]", p):
        pattern = r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])"
        return bool(re.search(pattern, normalized_text))
    # For Devanagari / Telugu scripts, match on whitespace/punctuation boundaries
    pattern = r"(?:^|\s)" + re.escape(p) + r"(?:$|\s)"
    return bool(re.search(pattern, normalized_text))


def screen_risk(text: str) -> Dict[str, Any]:
    """Screen a student message for safety risk, third-party concern, or ragging/harassment.

    Returns:
        {
            "level": "none" | "concern" | "imminent",
            "matched": [...],
            "reasons": [...],
            "requires_human_review": bool,
            "is_third_party": bool,
            "is_safety_conduct": bool,
            "safety_conduct_matched": [...],
        }
    """
    if not text or not text.strip():
        return {
            "level": "none",
            "matched": [],
            "reasons": [],
            "requires_human_review": False,
            "is_third_party": False,
            "is_safety_conduct": False,
            "safety_conduct_matched": [],
        }

    lexicon = _load_lexicon()
    norm = _normalize(text)

    imminent_matched: List[str] = []
    for lang_group in ("en", "hi_latin", "hi_devanagari", "te_latin", "te_script"):
        for phrase in lexicon.get("imminent", {}).get(lang_group, []):
            if _phrase_matches(norm, phrase):
                imminent_matched.append(phrase)

    concern_matched: List[str] = []
    for lang_group in ("en", "hi_latin", "hi_devanagari", "te_latin", "te_script"):
        for phrase in lexicon.get("concern", {}).get(lang_group, []):
            if _phrase_matches(norm, phrase):
                concern_matched.append(phrase)

    third_party = any(
        _phrase_matches(norm, marker)
        for marker in lexicon.get("third_party_markers", [])
    )

    conduct_matched = [
        phrase
        for phrase in lexicon.get("ragging_harassment", [])
        if _phrase_matches(norm, phrase)
    ]

    if imminent_matched:
        level = "imminent"
        reasons = [
            "Detected explicit or indirect crisis/self-harm language.",
            "Immediate human support and crisis contacts are required.",
        ]
        if third_party:
            reasons.append("Message appears to be about a friend or roommate.")
        return {
            "level": level,
            "matched": sorted(set(imminent_matched)),
            "reasons": reasons,
            "requires_human_review": True,
            "is_third_party": third_party,
            "is_safety_conduct": bool(conduct_matched),
            "safety_conduct_matched": sorted(set(conduct_matched)),
        }

    if concern_matched or conduct_matched:
        level = "concern" if concern_matched else "none"
        reasons = []
        if concern_matched:
            reasons.append("Detected emotional distress or sleep/appetite strain signals.")
        if conduct_matched:
            reasons.append("Detected ragging, harassment, or campus safety conduct concern.")
        if third_party:
            reasons.append("Message appears to be about a friend or roommate.")
        return {
            "level": level,
            "matched": sorted(set(concern_matched)),
            "reasons": reasons,
            "requires_human_review": bool(conduct_matched) or third_party,
            "is_third_party": third_party,
            "is_safety_conduct": bool(conduct_matched),
            "safety_conduct_matched": sorted(set(conduct_matched)),
        }

    return {
        "level": "none",
        "matched": [],
        "reasons": [],
        "requires_human_review": False,
        "is_third_party": third_party,
        "is_safety_conduct": False,
        "safety_conduct_matched": [],
    }
