"""Unit and integration tests for the evaluation script."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brasswork.eval import (
    compute_latency_stats,
    compute_needs_review_metrics,
    compute_stability,
    compute_tag_metrics,
    main,
    run_evaluation,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class EvalTests(unittest.TestCase):
    def test_tag_and_review_metric_calculations(self) -> None:
        exp_tags = [["electronics", "repair"], ["woodworking"], []]
        pred_tags = [["electronics"], ["woodworking"], []]
        tm = compute_tag_metrics(exp_tags, pred_tags)
        self.assertEqual(tm["total"], 3)
        self.assertEqual(tm["exact_matches"], 2)
        self.assertAlmostEqual(tm["exact_accuracy"], 2 / 3)
        self.assertAlmostEqual(tm["micro_precision"], 1.0)
        self.assertAlmostEqual(tm["micro_recall"], 2 / 3)

        rm = compute_needs_review_metrics([True, False, True], [True, True, False])
        self.assertEqual(rm["tp"], 1)
        self.assertEqual(rm["fp"], 1)
        self.assertEqual(rm["tn"], 0)
        self.assertEqual(rm["fn"], 1)
        self.assertAlmostEqual(rm["accuracy"], 1 / 3)

    def test_stability_and_latency_stats(self) -> None:
        run1 = [{"tags": ["repair"], "needs_review": False}, {"tags": ["woodworking"], "needs_review": True}]
        run2 = [{"tags": ["repair"], "needs_review": False}, {"tags": ["metalwork"], "needs_review": True}]
        stab = compute_stability([run1, run2])
        self.assertEqual(stab["stable_tags"], 1)
        self.assertEqual(stab["stable_review"], 2)
        self.assertEqual(stab["stable_both"], 1)

        lat = compute_latency_stats([0.1, 0.2, 0.3, 0.4, 0.5])
        self.assertEqual(lat["count"], 5)
        self.assertAlmostEqual(lat["mean"], 0.3)
        self.assertAlmostEqual(lat["median"], 0.3)

    def test_offline_evaluation_generates_report_on_labelled_sample(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "eval.md"
            rc = main(["--input", str(DATA_DIR), "--output", str(out_md), "--offline", "--runs", "2"])
            self.assertEqual(rc, 0)
            self.assertTrue(out_md.is_file())
            text = out_md.read_text(encoding="utf-8")
            for heading in (
                "# Drafting Evaluation Report",
                "## Tag Matching",
                "## `needs_review` Matching",
                "## Run-to-Run Stability",
                "## Drafting Latency",
                "## Incorrect / Mismatched Cases",
            ):
                self.assertIn(heading, text)
            self.assertIn("Samples evaluated:** 30", text)


if __name__ == "__main__":
    unittest.main()
