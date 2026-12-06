"""SQLite-backed append-only staff decision store and CSV export."""

from __future__ import annotations

import csv
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_DECISIONS: tuple[str, ...] = (
    "book_induction",
    "ask_more_info",
    "decline",
)

DECISION_LABELS: dict[str, str] = {
    "book_induction": "Book an induction",
    "ask_more_info": "Ask for more information",
    "decline": "Decline",
}


def init_db(db_path: Path) -> None:
    """Create the decision_events table if it does not exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS decision_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    application_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    reviewer TEXT NOT NULL DEFAULT '',
                    decided_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_decision_events_app_id "
                "ON decision_events (application_id, id)"
            )


def record_decision(
    db_path: Path,
    application_id: str,
    decision: str,
    reason: str = "",
    reviewer: str = "",
    decided_at: str | None = None,
) -> dict[str, Any]:
    """Validate and append a staff decision event to SQLite."""
    decision = decision.strip()
    if decision not in VALID_DECISIONS:
        raise ValueError(
            f"Invalid decision '{decision}'. Must be one of: {', '.join(VALID_DECISIONS)}"
        )

    clean_reason = reason.strip()
    if decision == "decline" and not clean_reason:
        raise ValueError("A reason is required when declining an application.")

    clean_reviewer = reviewer.strip() or "staff"
    timestamp = decided_at or datetime.now(timezone.utc).isoformat(timespec="seconds")

    init_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            cur = conn.execute(
                """
                INSERT INTO decision_events (application_id, decision, reason, reviewer, decided_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (application_id, decision, clean_reason, clean_reviewer, timestamp),
            )
            event_id = cur.lastrowid

    return {
        "id": event_id,
        "application_id": application_id,
        "decision": decision,
        "reason": clean_reason,
        "reviewer": clean_reviewer,
        "decided_at": timestamp,
    }


def get_latest_decisions(db_path: Path) -> dict[str, dict[str, Any]]:
    """Return the most recent decision event per application_id."""
    if not db_path.is_file():
        return {}
    init_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT d.id, d.application_id, d.decision, d.reason, d.reviewer, d.decided_at
            FROM decision_events d
            INNER JOIN (
                SELECT application_id, MAX(id) AS max_id
                FROM decision_events
                GROUP BY application_id
            ) latest ON d.id = latest.max_id
            ORDER BY d.application_id
            """
        ).fetchall()
    return {row["application_id"]: dict(row) for row in rows}


def get_decision_history(db_path: Path, application_id: str) -> list[dict[str, Any]]:
    """Return all recorded decision events for an application, newest first."""
    if not db_path.is_file():
        return []
    init_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, application_id, decision, reason, reviewer, decided_at
            FROM decision_events
            WHERE application_id = ?
            ORDER BY id DESC
            """,
            (application_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def export_decisions_csv(db_path: Path, csv_path: Path) -> int:
    """Export the latest decision for each decided application to decisions.csv."""
    latest = get_latest_decisions(db_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["application_id", "decision", "reason", "reviewer", "decided_at"])
        for app_id in sorted(latest):
            row = latest[app_id]
            writer.writerow(
                [
                    row["application_id"],
                    row["decision"],
                    row["reason"],
                    row["reviewer"],
                    row["decided_at"],
                ]
            )
    return len(latest)
