"""Shared data models and constants for Brasswork Makerspace."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

ALLOWED_TAGS: tuple[str, ...] = (
    "woodworking",
    "electronics",
    "3d_printing",
    "laser_cutting",
    "textiles",
    "metalwork",
    "software",
    "repair",
)


@dataclass(frozen=True)
class RejectedRecord:
    """A line from applications.jsonl that failed parsing or validation."""

    line_number: int
    application_id: str
    reason: str


@dataclass(frozen=True)
class SupersededRecord:
    """An earlier or duplicate submission replaced by a newer one."""

    application_id: str
    replaced_by: str


@dataclass(frozen=True)
class RuleCheckResult:
    """Outcome of a single deterministic rule check for an application and area."""

    application_id: str
    area_id: str
    check: str
    result: str  # "pass" | "fail" | "unclear"
    detail: str


@dataclass
class LoadedApplication:
    """A validated, current application ready for rule checks and drafting."""

    line_number: int
    application_id: str
    submitted_at: datetime
    raw: dict[str, Any]


@dataclass
class LoadResult:
    """Result of loading, validating, and deduplicating applications.jsonl."""

    current: list[LoadedApplication] = field(default_factory=list)
    rejected: list[RejectedRecord] = field(default_factory=list)
    superseded: list[SupersededRecord] = field(default_factory=list)
