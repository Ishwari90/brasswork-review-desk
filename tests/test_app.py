"""Tests for the local review web app and SQLite decision store."""

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brasswork.app import create_app
from brasswork.cli import run_pipeline
from brasswork.decisions import get_decision_history

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class ReviewAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.out_dir = Path(self._tmp.name) / "output"
        run_pipeline(DATA_DIR, self.out_dir, offline=True)
        self.client = TestClient(create_app(DATA_DIR, self.out_dir))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_application_list_and_detail_load(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("APP-52884", resp.text)
        self.assertIn("Showing <strong>205</strong> of <strong>205</strong>", resp.text)

        detail = self.client.get("/applications/APP-52884")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("AI DRAFT — NOT A DECISION", detail.text)
        self.assertIn("Sofia Mehta", detail.text)
        self.assertIn("IND-METAL", detail.text)

    def test_filtering_by_query_area_needs_review_and_rule_status(self) -> None:
        # Search by ID
        r_id = self.client.get("/?q=APP-45073")
        self.assertEqual(r_id.status_code, 200)
        self.assertIn("APP-45073", r_id.text)
        self.assertIn("Showing <strong>1</strong>", r_id.text)

        # Filter by closed area LASER
        r_area = self.client.get("/?area=LASER")
        self.assertEqual(r_area.status_code, 200)
        self.assertIn("APP-89616", r_area.text)
        self.assertNotIn("APP-52884", r_area.text)

        # Filter by needs_review=true
        r_nr = self.client.get("/?needs_review=true")
        self.assertEqual(r_nr.status_code, 200)
        self.assertIn("APP-45073", r_nr.text)

        # Filter by rule_status=unclear
        r_unc = self.client.get("/?rule_status=unclear")
        self.assertEqual(r_unc.status_code, 200)
        self.assertIn("APP-45073", r_unc.text)

    def test_decline_requires_reason(self) -> None:
        resp = self.client.post(
            "/applications/APP-52884/decision",
            data={"decision": "decline", "reason": "   ", "reviewer": "alice"},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("A reason is required when declining", resp.text)
        self.assertEqual(get_decision_history(self.out_dir / "decisions.db", "APP-52884"), [])

    def test_save_decision_history_and_export_csv(self) -> None:
        # First decision: ask_more_info
        r1 = self.client.post(
            "/applications/APP-52884/decision",
            data={"decision": "ask_more_info", "reason": "Confirm welding experience", "reviewer": "alice"},
            follow_redirects=False,
        )
        self.assertEqual(r1.status_code, 303)

        # Second decision: book_induction (updates latest, preserves history)
        r2 = self.client.post(
            "/applications/APP-52884/decision",
            data={"decision": "book_induction", "reason": "Verified", "reviewer": "bob"},
            follow_redirects=False,
        )
        self.assertEqual(r2.status_code, 303)

        # Decline another application with valid reason
        r3 = self.client.post(
            "/applications/APP-89616/decision",
            data={"decision": "decline", "reason": "Laser cutter is closed for renovation", "reviewer": "bob"},
            follow_redirects=False,
        )
        self.assertEqual(r3.status_code, 303)

        # Check append-only history on detail page
        detail = self.client.get("/applications/APP-52884")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("Confirm welding experience", detail.text)
        self.assertIn("Verified", detail.text)
        history = get_decision_history(self.out_dir / "decisions.db", "APP-52884")
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["decision"], "book_induction")
        self.assertEqual(history[1]["decision"], "ask_more_info")

        # Filter by decision=book_induction
        r_dec = self.client.get("/?decision=book_induction")
        self.assertIn("APP-52884", r_dec.text)
        self.assertNotIn("APP-89616", r_dec.text)

        # Export decisions.csv
        r_exp = self.client.post("/export", follow_redirects=False)
        self.assertEqual(r_exp.status_code, 303)
        csv_path = self.out_dir / "decisions.csv"
        self.assertTrue(csv_path.is_file())

        with csv_path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2)
        by_id = {row["application_id"]: row for row in rows}
        self.assertEqual(by_id["APP-52884"]["decision"], "book_induction")
        self.assertEqual(by_id["APP-52884"]["reviewer"], "bob")
        self.assertEqual(by_id["APP-89616"]["decision"], "decline")
        self.assertEqual(by_id["APP-89616"]["reason"], "Laser cutter is closed for renovation")


if __name__ == "__main__":
    unittest.main()
