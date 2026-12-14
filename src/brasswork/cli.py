"""CLI entry point for the Brasswork Makerspace triage pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from brasswork.drafter import draft_offline
from brasswork.llm_drafter import (
    build_hosted_failure_draft,
    draft_with_llm,
    load_llm_config,
)
from brasswork.loader import load_applications
from brasswork.models import RuleCheckResult
from brasswork.rules import evaluate_application_rules, load_areas_config


def run_pipeline(input_dir: Path, output_dir: Path, offline: bool) -> None:
    """Execute validation, deduplication, rule checks, and drafting."""
    llm_config = None if offline else load_llm_config()

    applications_path = input_dir / "applications.jsonl"
    areas_path = input_dir / "areas.json"

    load_result = load_applications(applications_path)
    areas_config = load_areas_config(areas_path)

    all_rule_checks: list[RuleCheckResult] = []
    drafts: list[dict] = []

    for app in load_result.current:
        checks = evaluate_application_rules(app, areas_config)
        all_rule_checks.extend(checks)
        if offline:
            drafts.append(draft_offline(app, checks))
        else:
            assert llm_config is not None
            try:
                drafts.append(draft_with_llm(app, checks, areas_config, llm_config))
            except RuntimeError as exc:
                # A valid application must not disappear because one hosted
                # model response failed. Keep it reviewable and continue.
                print(f"Warning: {exc}; continuing with a human-review fallback.", file=sys.stderr)
                drafts.append(build_hosted_failure_draft(app, llm_config, exc))

    output_dir.mkdir(parents=True, exist_ok=True)

    with (output_dir / "rejected.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["line_number", "application_id", "reason"])
        for r in load_result.rejected:
            writer.writerow([r.line_number, r.application_id, r.reason])

    with (output_dir / "superseded.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["application_id", "replaced_by"])
        for s in load_result.superseded:
            writer.writerow([s.application_id, s.replaced_by])

    with (output_dir / "rule_checks.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["application_id", "area_id", "check", "result", "detail"])
        for rc in all_rule_checks:
            writer.writerow([rc.application_id, rc.area_id, rc.check, rc.result, rc.detail])

    with (output_dir / "drafts.jsonl").open("w", encoding="utf-8") as f:
        for draft in drafts:
            f.write(json.dumps(draft, ensure_ascii=False) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brasswork",
        description="Brasswork Makerspace application triage pipeline.",
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Input directory containing applications.jsonl and areas.json",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Output directory for rejected.csv, superseded.csv, rule_checks.csv, drafts.jsonl",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Run deterministic offline drafting with zero network calls",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run_pipeline(args.input, args.output, offline=args.offline)
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
