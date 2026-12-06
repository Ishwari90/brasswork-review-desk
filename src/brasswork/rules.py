"""Deterministic rule checks against areas.json."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from brasswork.models import LoadedApplication, RuleCheckResult

_DAY_INDEX = {
    "Mon": 0,
    "Tue": 1,
    "Wed": 2,
    "Thu": 3,
    "Fri": 4,
    "Sat": 5,
    "Sun": 6,
}

# Monday of the reference week containing 2026-12-01 (Tuesday)
_REF_MONDAY = date(2026, 11, 30)


@dataclass(frozen=True)
class AreasConfig:
    """Parsed areas.json configuration."""

    as_of: date
    slot_timezone: ZoneInfo
    areas: dict[str, dict[str, Any]]


def load_areas_config(areas_path: Path) -> AreasConfig:
    """Load and parse areas.json."""
    data = json.loads(areas_path.read_text(encoding="utf-8"))
    as_of = date.fromisoformat(data.get("as_of", "2026-12-01"))
    slot_tz = ZoneInfo(data.get("slot_timezone", "Asia/Kolkata"))
    areas = {area["area_id"]: area for area in data.get("areas", [])}
    return AreasConfig(as_of=as_of, slot_timezone=slot_tz, areas=areas)


def _compute_age(dob: date, as_of: date) -> int:
    return as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))


def _subtract_one_year(d: date) -> date:
    """Return the date 12 months before d, handling Feb 29 safely."""
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        return d.replace(year=d.year - 1, day=28)


def _check_age(
    app_id: str, area: dict[str, Any], raw: dict[str, Any], as_of: date
) -> RuleCheckResult:
    applicant = raw.get("applicant", {})
    dob_str = applicant.get("date_of_birth")
    if not isinstance(dob_str, str) or not dob_str.strip():
        return RuleCheckResult(
            app_id, area["area_id"], "age", "unclear", "Missing date_of_birth"
        )
    try:
        dob = date.fromisoformat(dob_str.strip())
    except ValueError:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "age",
            "unclear",
            f"Invalid date_of_birth: {dob_str}",
        )

    age = _compute_age(dob, as_of)
    stated_age = applicant.get("stated_age")
    if stated_age is not None and stated_age != age:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "age",
            "unclear",
            f"DOB gives age {age} on {as_of.isoformat()}, but stated_age is {stated_age}",
        )

    min_age = area["min_age"]
    if age < min_age:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "age",
            "fail",
            f"Applicant age {age} is below min_age {min_age}",
        )

    guardian_below = area["guardian_below"]
    if age < guardian_below:
        guardian = raw.get("guardian")
        guardian_name = (
            guardian.get("name", "").strip() if isinstance(guardian, dict) else ""
        )
        if not guardian_name:
            return RuleCheckResult(
                app_id,
                area["area_id"],
                "age",
                "fail",
                f"Age {age} is below {guardian_below} and no named guardian is provided",
            )
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "age",
            "pass",
            f"Age {age} meets min_age {min_age} with guardian {guardian_name}",
        )

    return RuleCheckResult(
        app_id,
        area["area_id"],
        "age",
        "pass",
        f"Age {age} meets min_age {min_age}",
    )


def _check_induction(
    app_id: str, area: dict[str, Any], raw: dict[str, Any], as_of: date
) -> RuleCheckResult:
    required_ind = area["induction"]
    cutoff = _subtract_one_year(as_of)
    inductions = raw.get("inductions") or []

    saw_unclear = False
    unclear_detail = ""
    saw_expired = False
    expired_date = ""

    for entry in inductions:
        if not isinstance(entry, dict) or entry.get("induction") != required_ind:
            continue
        comp_str = entry.get("completed_on")
        if not isinstance(comp_str, str) or not comp_str.strip():
            saw_unclear = True
            unclear_detail = f"Induction {required_ind} missing completed_on date"
            continue
        try:
            comp_date = date.fromisoformat(comp_str.strip())
        except ValueError:
            saw_unclear = True
            unclear_detail = f"Invalid completed_on date: {comp_str}"
            continue

        if comp_date > as_of:
            saw_unclear = True
            unclear_detail = (
                f"Induction {required_ind} completed_on {comp_date.isoformat()} "
                f"is after {as_of.isoformat()}"
            )
            continue

        if comp_date >= cutoff:
            return RuleCheckResult(
                app_id,
                area["area_id"],
                "induction",
                "pass",
                f"Valid {required_ind} completed on {comp_date.isoformat()}",
            )
        saw_expired = True
        expired_date = comp_date.isoformat()

    if saw_unclear:
        return RuleCheckResult(
            app_id, area["area_id"], "induction", "unclear", unclear_detail
        )
    if saw_expired:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "induction",
            "fail",
            f"Induction {required_ind} completed on {expired_date} is older than 12 months",
        )
    return RuleCheckResult(
        app_id,
        area["area_id"],
        "induction",
        "fail",
        f"No {required_ind} induction on record; induction required",
    )


def _window_to_utc_interval(
    day: str, start_hm: str, end_hm: str, tz: ZoneInfo, week_offset_days: int = 0
) -> tuple[datetime, datetime] | None:
    day_idx = _DAY_INDEX.get(day)
    if day_idx is None:
        return None
    try:
        start_t = time.fromisoformat(start_hm)
        end_t = time.fromisoformat(end_hm)
    except ValueError:
        return None

    base_day = _REF_MONDAY + timedelta(days=day_idx + week_offset_days)
    start_dt = datetime.combine(base_day, start_t, tzinfo=tz)
    end_day = base_day + timedelta(days=1) if end_t <= start_t else base_day
    end_dt = datetime.combine(end_day, end_t, tzinfo=tz)
    return start_dt.astimezone(ZoneInfo("UTC")), end_dt.astimezone(ZoneInfo("UTC"))


def _check_availability(
    app_id: str,
    area: dict[str, Any],
    raw: dict[str, Any],
    slot_tz: ZoneInfo,
) -> RuleCheckResult:
    avail = raw.get("availability")
    if not isinstance(avail, dict):
        return RuleCheckResult(
            app_id, area["area_id"], "availability", "unclear", "Missing availability"
        )

    tz_name = avail.get("timezone")
    if not isinstance(tz_name, str) or not tz_name.strip():
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "availability",
            "unclear",
            "Missing availability timezone",
        )
    try:
        applicant_tz = ZoneInfo(tz_name.strip())
    except ZoneInfoNotFoundError:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "availability",
            "unclear",
            f"Unknown timezone: {tz_name}",
        )

    windows = avail.get("windows")
    if not isinstance(windows, list) or len(windows) == 0:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "availability",
            "unclear",
            "No availability windows provided",
        )

    slot_intervals: list[tuple[datetime, datetime]] = []
    for slot in area.get("open_slots", []):
        if len(slot) != 3:
            continue
        for offset in (-7, 0, 7):
            interval = _window_to_utc_interval(
                slot[0], slot[1], slot[2], slot_tz, offset
            )
            if interval is not None:
                slot_intervals.append(interval)

    best_overlap_minutes = 0
    saw_malformed = False

    for win in windows:
        if not isinstance(win, dict):
            saw_malformed = True
            continue
        interval = _window_to_utc_interval(
            str(win.get("day", "")),
            str(win.get("from", "")),
            str(win.get("to", "")),
            applicant_tz,
        )
        if interval is None:
            saw_malformed = True
            continue
        w_start, w_end = interval
        for s_start, s_end in slot_intervals:
            overlap_start = max(w_start, s_start)
            overlap_end = min(w_end, s_end)
            if overlap_end > overlap_start:
                mins = int((overlap_end - overlap_start).total_seconds() // 60)
                if mins > best_overlap_minutes:
                    best_overlap_minutes = mins

    if best_overlap_minutes >= 60:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "availability",
            "pass",
            f"Overlaps open slot by {best_overlap_minutes} minutes (>= 60 min)",
        )
    if saw_malformed:
        return RuleCheckResult(
            app_id,
            area["area_id"],
            "availability",
            "unclear",
            "One or more availability windows could not be parsed",
        )
    return RuleCheckResult(
        app_id,
        area["area_id"],
        "availability",
        "fail",
        f"Max overlap with open slots is {best_overlap_minutes} minutes (< 60 min)",
    )


def evaluate_application_rules(
    application: LoadedApplication, config: AreasConfig
) -> list[RuleCheckResult]:
    """Evaluate all deterministic rules for each requested area of an application."""
    results: list[RuleCheckResult] = []
    app_id = application.application_id
    raw = application.raw

    for area_id in raw.get("requested_areas", []):
        area = config.areas.get(area_id)
        if area is None:
            results.append(
                RuleCheckResult(
                    app_id,
                    area_id,
                    "area_open",
                    "fail",
                    f"Unknown area_id: {area_id}",
                )
            )
            continue

        if area.get("status") != "open":
            note = area.get("note") or f"Area status is {area.get('status')}"
            results.append(
                RuleCheckResult(app_id, area_id, "area_open", "fail", note)
            )
            continue

        results.append(
            RuleCheckResult(
                app_id, area_id, "area_open", "pass", f"{area['name']} is open"
            )
        )
        results.append(_check_age(app_id, area, raw, config.as_of))
        results.append(_check_induction(app_id, area, raw, config.as_of))
        results.append(_check_availability(app_id, area, raw, config.slot_timezone))

    return results
