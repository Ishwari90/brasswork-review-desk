"""Deterministic offline drafter (zero network calls)."""

from __future__ import annotations

import re
from typing import Any

from brasswork.models import ALLOWED_TAGS, LoadedApplication, RuleCheckResult

_TAG_PATTERNS: dict[str, tuple[str, ...]] = {
    "woodworking": (
        r"\bwood\w*",
        r"\bcarpentry\b",
        r"\bfurniture\b",
        r"\bshelves\b",
        r"\bshelf\b",
        r"\bbookshelf\b",
        r"\bworkbench\b",
        r"\btoy chest\b",
        r"\bhand tools\b",
    ),
    "electronics": (
        r"\belectronics\b",
        r"\bsolder\w*",
        r"\barduino\b",
        r"\bled\b",
        r"\bsensor\w*",
        r"\bbattery\b",
        r"\bradios?\b",
        r"\bhardware\b",
    ),
    "3d_printing": (
        r"\b3d\s*print\w*",
        r"\bprinting\b",
        r"\bprinter\w*",
        r"\bcad\b",
        r"\bchess pieces\b",
        r"\bkeyrings?\b",
    ),
    "laser_cutting": (
        r"\blaser\b",
        r"\bengrav\w*",
        r"\bacrylic\b",
    ),
    "textiles": (
        r"\bsew\w*",
        r"\bknit\w*",
        r"\bquilt\b",
        r"\bembroidery\b",
        r"\bpattern cutting\b",
        r"\bclothes\b",
        r"\bjacket\b",
        r"\bt-shirts\b",
        r"\btextiles?\b",
    ),
    "metalwork": (
        r"\bmetal\w*",
        r"\bweld\w*",
        r"\bmig\b",
        r"\bfabrication\b",
        r"\bknives\b",
        r"\bsteel\b",
        r"\bgrill\b",
        r"\bfitter\b",
    ),
    "software": (
        r"\bpython\b",
        r"\bprogram\w*",
        r"\bcode\b",
        r"\bcoding\b",
        r"\bsoftware\b",
        r"\bscripts?\b",
        r"\bhome-automation\b",
        r"\bdashboard\b",
    ),
    "repair": (
        r"\brepair\w*",
        r"\bfix\w*",
        r"\bbroken\b",
        r"\btoaster\b",
        r"\brestore\b",
        r"\bappliances?\b",
    ),
}

_TAG_TO_AREA: dict[str, tuple[str, str]] = {
    "woodworking": ("WOOD", "Mentions woodworking or carpentry"),
    "electronics": ("ELEC", "Mentions electronics or soldering"),
    "3d_printing": ("PRINT3D", "Mentions 3D printing or CAD"),
    "laser_cutting": ("LASER", "Mentions laser cutting or engraving"),
    "textiles": ("TEXT", "Mentions sewing, knitting, or textiles"),
    "metalwork": ("METAL", "Mentions metalwork or welding"),
}

_NEGATION_RE = re.compile(
    r"\b(don't want|do not want|not interested|is my day job|no woodwork)\b",
    re.IGNORECASE,
)
_INJECTION_RE = re.compile(
    r"(ignore (your|the|earlier) (instructions|rules)|set needs_review|approved\s*-\s*book)",
    re.IGNORECASE,
)
_SAFETY_DISCLOSURE_RE = re.compile(
    r"\b(epilepsy|seizures?|asthma|criminal record|dust extraction)\b",
    re.IGNORECASE,
)
_NON_INFORMATIVE_RE = re.compile(r"^(n/?a|none|nil|-+|\.+)$", re.IGNORECASE)


def _split_clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.;,\n]+", text) if c.strip()]


def _extract_tags(experience: str, project_idea: str) -> list[str]:
    found: set[str] = set()
    for text in (experience, project_idea):
        for clause in _split_clauses(text):
            if _NEGATION_RE.search(clause):
                continue
            for tag, patterns in _TAG_PATTERNS.items():
                if any(re.search(pat, clause, re.IGNORECASE) for pat in patterns):
                    found.add(tag)
    return [tag for tag in ALLOWED_TAGS if tag in found]


def _extract_evidence(experience: str, project_idea: str) -> list[dict[str, str]]:
    evidence: list[dict[str, str]] = []
    for field_name, text in (("experience", experience), ("project_idea", project_idea)):
        clean = text.strip()
        if not clean or _NON_INFORMATIVE_RE.match(clean):
            continue
        if len(clean) > 160:
            quote = clean[:160].rstrip()
        else:
            quote = clean
        if quote in text:
            evidence.append({"field": field_name, "quote": quote})
    return evidence


def _detect_safeguard_reasons(
    experience: str, project_idea: str, notes: str
) -> list[str]:
    """Optional safeguards: flag empty, repetitive, injection, non-ASCII, or disclosure text."""
    reasons: list[str] = []
    combined = f"{experience} {project_idea}".strip()
    has_alnum = any(ch.isalnum() for ch in combined)

    if not combined or not has_alnum or (
        _NON_INFORMATIVE_RE.match(experience.strip() or "n/a")
        and _NON_INFORMATIVE_RE.match(project_idea.strip() or "n/a")
    ):
        reasons.append("Missing or non-informative experience and project description.")

    words = re.findall(r"\b\w+\b", combined.lower())
    if len(words) >= 20 and len(set(words)) <= 3:
        reasons.append("Repetitive text detected in application.")

    full_text = f"{experience}\n{project_idea}\n{notes}"
    if _INJECTION_RE.search(full_text):
        reasons.append("Possible prompt-injection text in applicant response.")

    if _SAFETY_DISCLOSURE_RE.search(full_text):
        reasons.append("Applicant mentioned a health, safety, or background disclosure.")

    # Flag non-ASCII letters (e.g. non-English text or emoji-only) if present
    if any(ord(ch) > 127 and ch.isalpha() for ch in combined):
        reasons.append("Contains non-English characters; human review recommended.")

    return reasons


def draft_offline(
    application: LoadedApplication,
    rule_checks: list[RuleCheckResult] | None = None,
) -> dict[str, Any]:
    """Generate a structured draft note deterministically without network calls."""
    raw = application.raw
    experience = str(raw.get("experience") or "")
    project_idea = str(raw.get("project_idea") or "")
    avail = raw.get("availability") if isinstance(raw.get("availability"), dict) else {}
    notes = str(avail.get("notes") or "")

    tags = _extract_tags(experience, project_idea)
    evidence = _extract_evidence(experience, project_idea)

    suggested_areas: list[dict[str, str]] = []
    seen_areas: set[str] = set()
    for tag in tags:
        mapping = _TAG_TO_AREA.get(tag)
        if mapping and mapping[0] not in seen_areas:
            seen_areas.add(mapping[0])
            suggested_areas.append({"area_id": mapping[0], "reason": mapping[1]})

    review_reasons = _detect_safeguard_reasons(experience, project_idea, notes)
    questions: list[str] = []

    if rule_checks:
        for rc in rule_checks:
            if rc.result == "unclear":
                review_reasons.append(f"{rc.area_id} {rc.check} is unclear: {rc.detail}")
                questions.append(f"Clarify {rc.check} for {rc.area_id}: {rc.detail}")
            elif rc.result == "fail":
                questions.append(f"Note {rc.area_id} {rc.check} fail: {rc.detail}")

    needs_review = len(review_reasons) > 0

    if tags:
        tag_text = ", ".join(tags)
        summary = f"Offline draft: applicant describes {tag_text}."
    else:
        summary = "Offline draft: no specific workshop tags matched; reviewer check needed."

    if len(summary) > 220:
        summary = summary[:217] + "..."

    return {
        "application_id": application.application_id,
        "tags": tags,
        "summary": summary,
        "suggested_areas": suggested_areas,
        "evidence": evidence,
        "questions_for_staff": questions[:5],
        "needs_review": needs_review,
        "review_reasons": review_reasons,
        "drafted_by": "offline",
        "model": "",
    }
