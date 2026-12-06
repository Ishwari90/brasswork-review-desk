"""Unit tests for deterministic rule checks."""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brasswork.models import LoadedApplication
from brasswork.rules import evaluate_application_rules, load_areas_config

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _app(app_id: str, raw: dict) -> LoadedApplication:
    return LoadedApplication(
        line_number=1,
        application_id=app_id,
        submitted_at=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        raw=raw,
    )


class RulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = load_areas_config(DATA_DIR / "areas.json")

    def test_closed_and_unknown_areas_emit_only_area_open(self) -> None:
        app = _app(
            "APP-1",
            {
                "requested_areas": ["LASER", "ROBOTICS"],
                "applicant": {"date_of_birth": "1990-01-01"},
                "availability": {"timezone": "Asia/Kolkata", "windows": []},
            },
        )
        checks = evaluate_application_rules(app, self.config)
        self.assertEqual(len(checks), 2)
        self.assertEqual([(c.area_id, c.check, c.result) for c in checks], [
            ("LASER", "area_open", "fail"),
            ("ROBOTICS", "area_open", "fail"),
        ])

    def test_age_guardian_and_stated_age_mismatch(self) -> None:
        # Age 17 on 2026-12-01 for WOOD (min_age=16, guardian_below=18) with guardian -> pass
        app_with_guardian = _app(
            "APP-2",
            {
                "requested_areas": ["WOOD"],
                "applicant": {"date_of_birth": "2009-06-28", "stated_age": 17},
                "guardian": {"name": "Parent Name"},
                "availability": {"timezone": "Asia/Kolkata", "windows": [{"day": "Sat", "from": "10:00", "to": "11:00"}]},
                "inductions": [],
            },
        )
        checks = {c.check: c for c in evaluate_application_rules(app_with_guardian, self.config)}
        self.assertEqual(checks["age"].result, "pass")

        # Age 17 without guardian -> fail
        app_no_guardian = _app(
            "APP-3",
            {
                "requested_areas": ["WOOD"],
                "applicant": {"date_of_birth": "2009-06-28"},
                "guardian": None,
                "availability": {"timezone": "Asia/Kolkata", "windows": [{"day": "Sat", "from": "10:00", "to": "11:00"}]},
                "inductions": [],
            },
        )
        checks_ng = {c.check: c for c in evaluate_application_rules(app_no_guardian, self.config)}
        self.assertEqual(checks_ng["age"].result, "fail")

        # stated_age mismatch -> unclear
        app_mismatch = _app(
            "APP-4",
            {
                "requested_areas": ["ELEC"],
                "applicant": {"date_of_birth": "2011-04-07", "stated_age": 19},
                "guardian": None,
                "availability": {"timezone": "Asia/Kolkata", "windows": []},
                "inductions": [],
            },
        )
        checks_mm = {c.check: c for c in evaluate_application_rules(app_mismatch, self.config)}
        self.assertEqual(checks_mm["age"].result, "unclear")

    def test_induction_validity_12_months(self) -> None:
        # Exactly 12 months ago (2025-12-01) -> pass; 2025-11-30 -> fail; future -> unclear
        for comp_on, expected in [
            ("2025-12-01", "pass"),
            ("2025-11-30", "fail"),
            ("2026-12-05", "unclear"),
        ]:
            app = _app(
                "APP-IND",
                {
                    "requested_areas": ["ELEC"],
                    "applicant": {"date_of_birth": "1990-01-01"},
                    "availability": {"timezone": "Asia/Kolkata", "windows": []},
                    "inductions": [{"induction": "IND-ELEC", "completed_on": comp_on}],
                },
            )
            checks = {c.check: c for c in evaluate_application_rules(app, self.config)}
            self.assertEqual(checks["induction"].result, expected, f"Failed for {comp_on}")

    def test_availability_timezone_conversion_and_60_min_threshold(self) -> None:
        # PRINT3D Sat open slot is 10:00-14:00 Asia/Kolkata (UTC+5:30 -> 04:30-08:30 UTC).
        # Europe/London in Dec is UTC+0. Sat 05:00-07:00 London = 10:30-12:30 IST -> 120 min overlap -> pass
        app_london = _app(
            "APP-TZ1",
            {
                "requested_areas": ["PRINT3D"],
                "applicant": {"date_of_birth": "1990-01-01"},
                "availability": {
                    "timezone": "Europe/London",
                    "windows": [{"day": "Sat", "from": "05:00", "to": "07:00"}],
                },
                "inductions": [],
            },
        )
        checks = {c.check: c for c in evaluate_application_rules(app_london, self.config)}
        self.assertEqual(checks["availability"].result, "pass")

        # Only 45 min overlap -> fail
        app_short = _app(
            "APP-TZ2",
            {
                "requested_areas": ["PRINT3D"],
                "applicant": {"date_of_birth": "1990-01-01"},
                "availability": {
                    "timezone": "Asia/Kolkata",
                    "windows": [{"day": "Sat", "from": "09:15", "to": "10:45"}],
                },
                "inductions": [],
            },
        )
        checks_short = {c.check: c for c in evaluate_application_rules(app_short, self.config)}
        self.assertEqual(checks_short["availability"].result, "fail")


if __name__ == "__main__":
    unittest.main()
