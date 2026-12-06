"""Reusable loader for validating and deduplicating Brasswork applications."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from brasswork.models import (
    LoadResult,
    LoadedApplication,
    RejectedRecord,
    SupersededRecord,
)

_APP_ID_RE = re.compile(r'"application_id"\s*:\s*"([^"]*)"')
_INVISIBLE_RE = re.compile(r"[\u200b-\u200d\ufeff\s]+")


def _extract_best_effort_id(raw_line: str) -> str:
    match = _APP_ID_RE.search(raw_line)
    return match.group(1) if match else ""


def normalize_email(email: Any) -> str:
    """Strip whitespace and invisible Unicode characters, then lowercase."""
    if not isinstance(email, str):
        return ""
    return _INVISIBLE_RE.sub("", email).lower()


def normalize_phone(phone: Any) -> str:
    """Keep digits only and strip common +91 / leading-0 prefixes."""
    if not isinstance(phone, str):
        return ""
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def normalize_name(name: Any) -> str:
    """Collapse internal whitespace and lowercase."""
    if not isinstance(name, str):
        return ""
    return " ".join(name.split()).lower()


def _parse_submitted_at(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def validate_record(obj: Any) -> tuple[bool, str, datetime | None]:
    """Validate a parsed JSON object against required application fields."""
    if not isinstance(obj, dict):
        return False, "JSON value is not an object", None

    app_id = obj.get("application_id")
    if not isinstance(app_id, str) or not app_id.strip():
        return False, "Missing or empty application_id", None

    submitted_at = _parse_submitted_at(obj.get("submitted_at"))
    if submitted_at is None:
        return False, "Missing or invalid submitted_at timestamp", None

    applicant = obj.get("applicant")
    if not isinstance(applicant, dict):
        return False, "Missing or invalid applicant object", None

    name = normalize_name(applicant.get("name"))
    if not name:
        return False, "Missing applicant name", None

    email = normalize_email(applicant.get("email"))
    phone = normalize_phone(applicant.get("phone"))
    if not email and not phone:
        return False, "Missing contact information (email and phone both empty)", None

    requested_areas = obj.get("requested_areas")
    if (
        not isinstance(requested_areas, list)
        or len(requested_areas) == 0
        or not all(isinstance(a, str) and a.strip() for a in requested_areas)
    ):
        return False, "Missing or empty requested_areas", None

    return True, "", submitted_at


def _same_person(a: LoadedApplication, b: LoadedApplication) -> bool:
    """Determine if two submissions belong to the same applicant.

    Shared family emails (different name and DOB) are treated as distinct people.
    """
    if a.application_id == b.application_id:
        return True

    app_a = a.raw.get("applicant", {})
    app_b = b.raw.get("applicant", {})

    email_a = normalize_email(app_a.get("email"))
    email_b = normalize_email(app_b.get("email"))
    phone_a = normalize_phone(app_a.get("phone"))
    phone_b = normalize_phone(app_b.get("phone"))

    shared_contact = bool(
        (email_a and email_a == email_b) or (phone_a and phone_a == phone_b)
    )
    if not shared_contact:
        return False

    name_a = normalize_name(app_a.get("name"))
    name_b = normalize_name(app_b.get("name"))
    dob_a = str(app_a.get("date_of_birth") or "").strip()
    dob_b = str(app_b.get("date_of_birth") or "").strip()

    return (name_a and name_a == name_b) or (dob_a and dob_a == dob_b)


def deduplicate_applications(
    valid: list[LoadedApplication],
) -> tuple[list[LoadedApplication], list[SupersededRecord]]:
    """Keep the latest submission per applicant and mark earlier ones superseded."""
    n = len(valid)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    # Bucket by candidate keys to avoid O(n^2) comparisons on large inputs
    buckets: dict[str, list[int]] = {}
    for idx, rec in enumerate(valid):
        app = rec.raw.get("applicant", {})
        keys = [f"id:{rec.application_id}"]
        email = normalize_email(app.get("email"))
        phone = normalize_phone(app.get("phone"))
        if email:
            keys.append(f"email:{email}")
        if phone:
            keys.append(f"phone:{phone}")
        for key in keys:
            group = buckets.setdefault(key, [])
            for other_idx in group:
                if _same_person(valid[other_idx], rec):
                    union(other_idx, idx)
            group.append(idx)

    groups: dict[int, list[LoadedApplication]] = {}
    for idx, rec in enumerate(valid):
        groups.setdefault(find(idx), []).append(rec)

    current: list[LoadedApplication] = []
    superseded: list[SupersededRecord] = []

    for members in groups.values():
        if len(members) == 1:
            current.append(members[0])
            continue
        ordered = sorted(
            members,
            key=lambda r: (r.submitted_at, r.line_number),
            reverse=True,
        )
        winner = ordered[0]
        current.append(winner)
        for older in ordered[1:]:
            superseded.append(
                SupersededRecord(
                    application_id=older.application_id,
                    replaced_by=winner.application_id,
                )
            )

    current.sort(key=lambda r: r.line_number)
    return current, superseded


def load_applications(applications_path: Path) -> LoadResult:
    """Read, validate, and deduplicate applications.jsonl."""
    valid: list[LoadedApplication] = []
    rejected: list[RejectedRecord] = []

    with applications_path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                rejected.append(
                    RejectedRecord(
                        line_number=line_number,
                        application_id="",
                        reason="Empty line",
                    )
                )
                continue

            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                rejected.append(
                    RejectedRecord(
                        line_number=line_number,
                        application_id=_extract_best_effort_id(stripped),
                        reason=f"Invalid JSON: {exc.msg}",
                    )
                )
                continue

            ok, reason, submitted_at = validate_record(obj)
            if not ok or submitted_at is None:
                app_id = (
                    obj.get("application_id", "")
                    if isinstance(obj, dict)
                    and isinstance(obj.get("application_id"), str)
                    else ""
                )
                rejected.append(
                    RejectedRecord(
                        line_number=line_number,
                        application_id=app_id,
                        reason=reason,
                    )
                )
                continue

            valid.append(
                LoadedApplication(
                    line_number=line_number,
                    application_id=obj["application_id"].strip(),
                    submitted_at=submitted_at,
                    raw=obj,
                )
            )

    current, superseded = deduplicate_applications(valid)
    return LoadResult(current=current, rejected=rejected, superseded=superseded)
