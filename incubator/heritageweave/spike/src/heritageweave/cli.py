"""Command-line entry point for the bounded synthetic vertical slice."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from typing import Sequence

from .engine import reconstruct
from .evidence_adapter import adapt_reconstruction
from .synthetic import make_synthetic_dataset


def build_demo_report() -> dict[str, object]:
    """Run reconstruction, evidence commit, and replay for the pinned fixture."""

    dataset = make_synthetic_dataset()
    result = reconstruct(dataset)
    evidence = adapt_reconstruction(dataset, result)
    return {
        "schema": "heritageweave.demo-report/0.1",
        "dataset_id": dataset.id,
        "fragment_count": len(dataset.fragments),
        "candidate_count": len(result.hypotheses),
        "branch_count": len(result.branches),
        "evaluation": {
            "uses_synthetic_ground_truth": True,
            "ground_truth_in_top3": result.ground_truth_in_top3,
            "metrics": [asdict(metric) for metric in result.metrics],
        },
        "evidence_run": evidence["run_summary"],
        "initial_snapshot_hash": evidence["initial_snapshot_hash"],
        "result_snapshot_hash": evidence["committed_snapshot_hash"],
    }


def _write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def command_demo(output: str | None) -> int:
    report = build_demo_report()
    if output is None:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)
    _write_json(output_path / "report.json", report)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="heritageweave-spike",
        description="Run the bounded 12-fragment HeritageWeave vertical slice.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    demo = subparsers.add_parser(
        "demo",
        help="reconstruct the pinned synthetic fixture and verify evidence replay",
    )
    demo.add_argument(
        "--output",
        help=(
            "optional directory for report.json only; no portable "
            "EvidenceBundle is materialized"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        return command_demo(args.output)
    raise AssertionError(f"unhandled command: {args.command}")


__all__ = ["build_demo_report", "build_parser", "command_demo", "main"]