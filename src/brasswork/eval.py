"""Evaluation script for measuring drafting quality, stability, and latency."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from brasswork.drafter import draft_offline
from brasswork.llm_drafter import draft_with_llm, load_llm_config
from brasswork.models import ALLOWED_TAGS, LoadedApplication
from brasswork.rules import load_areas_config


def load_labelled_samples(path: Path) -> list[dict[str, Any]]:
    """Load labelled_sample.jsonl records."""
    samples: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                samples.append(json.loads(stripped))
    return samples


def _safe_div(num: float, den: float) -> float:
    return num / den if den > 0 else 0.0


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * precision * recall, precision + recall)
    return precision, recall, f1


def compute_tag_metrics(
    expected_list: list[list[str]], predicted_list: list[list[str]]
) -> dict[str, Any]:
    """Compute exact-set accuracy and micro/macro Precision, Recall, F1."""
    n = len(expected_list)
    exact_matches = sum(
        1 for exp, pred in zip(expected_list, predicted_list) if set(exp) == set(pred)
    )

    total_tp = total_fp = total_fn = 0
    per_tag_f1: list[float] = []

    for exp, pred in zip(expected_list, predicted_list):
        exp_set, pred_set = set(exp), set(pred)
        total_tp += len(exp_set & pred_set)
        total_fp += len(pred_set - exp_set)
        total_fn += len(exp_set - pred_set)

    for tag in ALLOWED_TAGS:
        tp = sum(1 for exp, pred in zip(expected_list, predicted_list) if tag in exp and tag in pred)
        fp = sum(1 for exp, pred in zip(expected_list, predicted_list) if tag not in exp and tag in pred)
        fn = sum(1 for exp, pred in zip(expected_list, predicted_list) if tag in exp and tag not in pred)
        _, _, f1 = _prf(tp, fp, fn)
        per_tag_f1.append(f1)

    micro_p, micro_r, micro_f1 = _prf(total_tp, total_fp, total_fn)
    return {
        "total": n,
        "exact_matches": exact_matches,
        "exact_accuracy": _safe_div(exact_matches, n),
        "micro_precision": micro_p,
        "micro_recall": micro_r,
        "micro_f1": micro_f1,
        "macro_f1": _safe_div(sum(per_tag_f1), len(per_tag_f1)),
    }


def compute_needs_review_metrics(
    expected_list: list[bool], predicted_list: list[bool]
) -> dict[str, Any]:
    """Compute accuracy, P/R/F1, and confusion counts for needs_review."""
    tp = sum(1 for e, p in zip(expected_list, predicted_list) if e and p)
    fp = sum(1 for e, p in zip(expected_list, predicted_list) if not e and p)
    tn = sum(1 for e, p in zip(expected_list, predicted_list) if not e and not p)
    fn = sum(1 for e, p in zip(expected_list, predicted_list) if e and not p)
    n = len(expected_list)
    precision, recall, f1 = _prf(tp, fp, fn)
    return {
        "total": n,
        "correct": tp + tn,
        "accuracy": _safe_div(tp + tn, n),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def compute_stability(all_runs: list[list[dict[str, Any]]]) -> dict[str, Any]:
    """Measure run-to-run consistency across multiple evaluation passes."""
    if not all_runs:
        return {"runs": 0, "total": 0, "stable_tags": 0, "stable_review": 0, "stable_both": 0}
    num_samples = len(all_runs[0])
    stable_tags = 0
    stable_review = 0
    stable_both = 0

    for idx in range(num_samples):
        tag_sets = {tuple(sorted(run[idx]["tags"])) for run in all_runs}
        rev_vals = {bool(run[idx]["needs_review"]) for run in all_runs}
        if len(tag_sets) == 1:
            stable_tags += 1
        if len(rev_vals) == 1:
            stable_review += 1
        if len(tag_sets) == 1 and len(rev_vals) == 1:
            stable_both += 1

    return {
        "runs": len(all_runs),
        "total": num_samples,
        "stable_tags": stable_tags,
        "stable_tags_pct": _safe_div(stable_tags, num_samples) * 100.0,
        "stable_review": stable_review,
        "stable_review_pct": _safe_div(stable_review, num_samples) * 100.0,
        "stable_both": stable_both,
        "stable_both_pct": _safe_div(stable_both, num_samples) * 100.0,
    }


def compute_latency_stats(latencies: list[float]) -> dict[str, float]:
    """Compute mean, median, and p95 latency in seconds."""
    if not latencies:
        return {"count": 0, "mean": 0.0, "median": 0.0, "p95": 0.0}
    ordered = sorted(latencies)
    p95_idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))
    return {
        "count": len(ordered),
        "mean": statistics.mean(ordered),
        "median": statistics.median(ordered),
        "p95": ordered[p95_idx],
    }


def _sample_to_app(sample: dict[str, Any], idx: int) -> LoadedApplication:
    return LoadedApplication(
        line_number=idx + 1,
        application_id=sample["sample_id"],
        submitted_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        raw={
            "application_id": sample["sample_id"],
            "channel": "eval",
            "requested_areas": [],
            "experience": sample.get("experience", ""),
            "project_idea": sample.get("project_idea", ""),
            "availability": {"notes": ""},
        },
    )


def run_evaluation(
    input_dir: Path,
    output_path: Path,
    offline: bool,
    runs: int = 3,
) -> dict[str, Any]:
    """Run drafting on labelled_sample.jsonl and write evaluation report."""
    samples = load_labelled_samples(input_dir / "labelled_sample.jsonl")
    areas_config = load_areas_config(input_dir / "areas.json")
    llm_config = None if offline else load_llm_config()

    all_runs: list[list[dict[str, Any]]] = []
    latencies: list[float] = []

    for _ in range(max(1, runs)):
        run_drafts: list[dict[str, Any]] = []
        for idx, sample in enumerate(samples):
            app = _sample_to_app(sample, idx)
            start = time.perf_counter()
            if offline:
                draft = draft_offline(app, [])
            else:
                assert llm_config is not None
                draft = draft_with_llm(app, [], areas_config, llm_config)
            latencies.append(time.perf_counter() - start)
            run_drafts.append(draft)
        all_runs.append(run_drafts)

    first_run = all_runs[0]
    expected_tags = [s["expected_tags"] for s in samples]
    predicted_tags = [d["tags"] for d in first_run]
    expected_review = [bool(s["expected_needs_review"]) for s in samples]
    predicted_review = [bool(d["needs_review"]) for d in first_run]

    tag_metrics = compute_tag_metrics(expected_tags, predicted_tags)
    review_metrics = compute_needs_review_metrics(expected_review, predicted_review)
    stability = compute_stability(all_runs)
    latency = compute_latency_stats(latencies)

    mismatches: list[dict[str, Any]] = []
    for sample, draft in zip(samples, first_run):
        tag_ok = set(sample["expected_tags"]) == set(draft["tags"])
        rev_ok = bool(sample["expected_needs_review"]) == bool(draft["needs_review"])
        if not tag_ok or not rev_ok:
            mismatches.append(
                {
                    "sample_id": sample["sample_id"],
                    "expected_tags": sample["expected_tags"],
                    "predicted_tags": draft["tags"],
                    "expected_needs_review": bool(sample["expected_needs_review"]),
                    "predicted_needs_review": bool(draft["needs_review"]),
                    "experience": sample.get("experience", ""),
                    "project_idea": sample.get("project_idea", ""),
                }
            )

    mode_label = "offline" if offline else f"llm ({llm_config.model})"  # type: ignore[union-attr]
    report = render_eval_markdown(
        mode_label=mode_label,
        tag_metrics=tag_metrics,
        review_metrics=review_metrics,
        stability=stability,
        latency=latency,
        mismatches=mismatches,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")

    return {
        "mode": mode_label,
        "tag_metrics": tag_metrics,
        "review_metrics": review_metrics,
        "stability": stability,
        "latency": latency,
        "mismatches": mismatches,
    }


def render_eval_markdown(
    mode_label: str,
    tag_metrics: dict[str, Any],
    review_metrics: dict[str, Any],
    stability: dict[str, Any],
    latency: dict[str, float],
    mismatches: list[dict[str, Any]],
) -> str:
    """Format calculated evaluation metrics as Markdown."""
    lines = [
        "# Drafting Evaluation Report",
        "",
        f"- **Mode:** `{mode_label}`",
        f"- **Samples evaluated:** {tag_metrics['total']}",
        f"- **Stability runs:** {stability['runs']}",
        "",
        "## Tag Matching",
        "",
        f"- **Exact-set accuracy:** {tag_metrics['exact_matches']}/{tag_metrics['total']} ({tag_metrics['exact_accuracy'] * 100:.1f}%)",
        f"- **Micro Precision:** {tag_metrics['micro_precision']:.3f}",
        f"- **Micro Recall:** {tag_metrics['micro_recall']:.3f}",
        f"- **Micro F1:** {tag_metrics['micro_f1']:.3f}",
        f"- **Macro F1 (across 8 allowed tags):** {tag_metrics['macro_f1']:.3f}",
        "",
        "## `needs_review` Matching",
        "",
        f"- **Accuracy:** {review_metrics['correct']}/{review_metrics['total']} ({review_metrics['accuracy'] * 100:.1f}%)",
        f"- **Precision:** {review_metrics['precision']:.3f}",
        f"- **Recall:** {review_metrics['recall']:.3f}",
        f"- **F1:** {review_metrics['f1']:.3f}",
        f"- **Confusion matrix:** TP={review_metrics['tp']}, FP={review_metrics['fp']}, TN={review_metrics['tn']}, FN={review_metrics['fn']}",
        "",
        "## Run-to-Run Stability",
        "",
        f"- **Identical `tags` across {stability['runs']} runs:** {stability['stable_tags']}/{stability['total']} ({stability['stable_tags_pct']:.1f}%)",
        f"- **Identical `needs_review` across {stability['runs']} runs:** {stability['stable_review']}/{stability['total']} ({stability['stable_review_pct']:.1f}%)",
        f"- **Identical both across {stability['runs']} runs:** {stability['stable_both']}/{stability['total']} ({stability['stable_both_pct']:.1f}%)",
        "",
        "## Drafting Latency",
        "",
        f"- **Drafts timed:** {latency['count']}",
        f"- **Mean:** {latency['mean']:.5f} s",
        f"- **Median:** {latency['median']:.5f} s",
        f"- **p95:** {latency['p95']:.5f} s",
        "",
        f"## Incorrect / Mismatched Cases ({len(mismatches)})",
        "",
    ]

    if not mismatches:
        lines.append("All samples matched both `expected_tags` and `expected_needs_review`.")
    else:
        lines.append("| Sample | Expected Tags | Predicted Tags | Expected Review | Predicted Review | Text |")
        lines.append("|---|---|---|---|---|---|")
        for m in mismatches:
            text_snippet = f"{m['experience']} / {m['project_idea']}".replace("|", "\\|").strip()
            if len(text_snippet) > 90:
                text_snippet = text_snippet[:87] + "..."
            lines.append(
                f"| {m['sample_id']} | `{m['expected_tags']}` | `{m['predicted_tags']}` | "
                f"`{m['expected_needs_review']}` | `{m['predicted_needs_review']}` | {text_snippet} |"
            )

    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brasswork-eval",
        description="Evaluate Brasswork drafting on labelled_sample.jsonl.",
    )
    parser.add_argument("--input", type=Path, default=Path("data"), help="Input folder containing labelled_sample.jsonl")
    parser.add_argument("--output", type=Path, default=Path("output/eval.md"), help="Output Markdown report path")
    parser.add_argument("--offline", action="store_true", help="Evaluate the offline drafter")
    parser.add_argument("--runs", type=int, default=3, help="Number of runs for stability measurement")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run_evaluation(args.input, args.output, offline=args.offline, runs=args.runs)
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
