"""Unit tests for application validation and duplicate/superseded handling."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brasswork.loader import load_applications


def _make_app(
    app_id: str,
    submitted_at: str,
    name: str,
    email: str = "a@example.com",
    phone: str = "7000100001",
    dob: str = "1995-01-01",
    areas: list[str] | None = None,
) -> str:
    return json.dumps(
        {
            "application_id": app_id,
            "submitted_at": submitted_at,
            "channel": "web",
            "applicant": {
                "name": name,
                "email": email,
                "phone": phone,
                "date_of_birth": dob,
            },
            "guardian": None,
            "requested_areas": ["ELEC"] if areas is None else areas,
            "availability": {"timezone": "Asia/Kolkata", "windows": []},
            "experience": "Soldering",
            "project_idea": "LED lamp",
            "inductions": [],
        }
    )


class LoaderTests(unittest.TestCase):
    def test_validation_rejects_bad_lines_without_stopping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "applications.jsonl"
            lines = [
                '{"application_id": "APP-BADJSON", "broken": ',
                _make_app("APP-NOCONTACT", "2026-11-01T10:00:00+05:30", "A", email="", phone=""),
                _make_app("APP-NOAREA", "2026-11-01T10:00:00+05:30", "B", areas=[]),
                _make_app("APP-OK", "2026-11-01T10:00:00+05:30", "C"),
            ]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            res = load_applications(path)
            self.assertEqual(len(res.current), 1)
            self.assertEqual(res.current[0].application_id, "APP-OK")
            self.assertEqual(len(res.rejected), 3)
            self.assertEqual([r.line_number for r in res.rejected], [1, 2, 3])
            self.assertEqual(res.rejected[0].application_id, "APP-BADJSON")

    def test_duplicates_supersede_earlier_and_preserve_family_emails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "applications.jsonl"
            lines = [
                # Earlier submission for Zoya (with normal email)
                _make_app(
                    "APP-Z1",
                    "2026-11-05T10:00:00+05:30",
                    "Zoya Menon",
                    email="zoya@example.com",
                    phone="70001-11111",
                    dob="1995-03-07",
                ),
                # Newer submission for Zoya (with zero-width char & uppercase email)
                _make_app(
                    "APP-Z2",
                    "2026-11-20T18:00:00+05:30",
                    "Zoya Menon",
                    email="ZOYA\u200b@EXAMPLE.COM",
                    phone="07000222222",
                    dob="1995-03-07",
                ),
                # Siblings sharing family email (must NOT supersede each other)
                _make_app(
                    "APP-K1",
                    "2026-11-10T10:00:00+05:30",
                    "Kiran Kulkarni",
                    email="family@example.net",
                    phone="7000333333",
                    dob="2011-03-23",
                ),
                _make_app(
                    "APP-K2",
                    "2026-11-15T10:00:00+05:30",
                    "Divya Kulkarni",
                    email="family@example.net",
                    phone="7000444444",
                    dob="2013-09-29",
                ),
                # Exact duplicate application_id
                _make_app("APP-DUP", "2026-11-12T10:00:00+05:30", "Same Id", email="s@example.com"),
                _make_app("APP-DUP", "2026-11-12T10:00:00+05:30", "Same Id", email="s@example.com"),
            ]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            res = load_applications(path)
            current_ids = {a.application_id for a in res.current}
            self.assertEqual(current_ids, {"APP-Z2", "APP-K1", "APP-K2", "APP-DUP"})
            self.assertEqual(len(res.superseded), 2)
            sup_map = [(s.application_id, s.replaced_by) for s in res.superseded]
            self.assertIn(("APP-Z1", "APP-Z2"), sup_map)
            self.assertIn(("APP-DUP", "APP-DUP"), sup_map)


if __name__ == "__main__":
    unittest.main()
