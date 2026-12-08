#!/usr/bin/env python3
"""Aggregate independently recomputed high-risk replay repetitions.

This is a reporting helper, not a scorer.  Every row comes from a fresh
invocation of ``evaluate_iteration2.py``; no hand-written grading is read.
It reports machine-predicate consistency only.  Semantic review remains
manual and is recorded separately in human-review.json/md.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

try:
    from evaluate_iteration2 import LANES, evaluate_iteration2
    from generate_human_review import _severity
except ImportError:  # pragma: no cover - supports direct import from elsewhere
    from evals.evaluate_iteration2 import LANES, evaluate_iteration2
    from evals.generate_human_review import _severity


class StabilityError(ValueError):
    """The repetition set is incomplete or unsafe to aggregate."""

    def __init__(self, message: str, code: str = "stability_error") -> None:
        super().__init__(message)
        self.code = code


def _is_machine_failure(predicate: Dict[str, Any]) -> bool:
    return predicate.get("kind") == "machine" and (
        predicate.get("pass") is False or predicate.get("status") == "error"
    )


def _is_semantic_pending(predicate: Dict[str, Any]) -> bool:
    return predicate.get("kind") == "semantic" and (
        predicate.get("pass") is None or predicate.get("status") == "manual_required"
    )


def _observation(
    report: Dict[str, Any], repeat: int, fixture_id: str
) -> Dict[str, Any]:
    results = [
        item
        for item in report.get("results", [])
        if isinstance(item, dict) and item.get("fixture_id") == fixture_id
    ]
    if len(results) > 1:
        raise StabilityError(
            f"{fixture_id} has multiple observations in repeat {repeat}",
            "duplicate_observation",
        )
    if results:
        result = results[0]
        predicates = result.get("predicate_results", [])
        if not isinstance(predicates, list):
            raise StabilityError(
                f"{fixture_id} predicate_results must be a list",
                "schema_error",
            )
        return {
            "repeat": repeat,
            "status": result.get("status"),
            "machine_pass": result.get("machine_pass"),
            "machine_total": result.get("machine_total"),
            "raw_output_hash": result.get("raw_output_hash"),
            "predicate_results": predicates,
        }
    errors = [
        item
        for item in report.get("errors", [])
        if isinstance(item, dict) and item.get("fixture_id") == fixture_id
    ]
    if len(errors) > 1:
        raise StabilityError(
            f"{fixture_id} has multiple errors in repeat {repeat}",
            "duplicate_observation",
        )
    error = errors[0].get("error") if errors else {
        "code": "missing_observation",
        "message": f"no result or evaluator error for {fixture_id}",
    }
    return {
        "repeat": repeat,
        "status": "error",
        "machine_pass": False,
        "machine_total": None,
        "raw_output_hash": None,
        "predicate_results": [],
        "error": error,
    }


def _fixture_summary(observations: List[Dict[str, Any]]) -> Dict[str, Any]:
    predicates = [
        predicate
        for observation in observations
        for predicate in observation["predicate_results"]
        if isinstance(predicate, dict)
    ]
    machine_predicates = [item for item in predicates if item.get("kind") == "machine"]
    semantic_predicates = [item for item in predicates if item.get("kind") == "semantic"]
    machine_pass_count = sum(item.get("pass") is True for item in machine_predicates)
    machine_failed_count = sum(_is_machine_failure(item) for item in machine_predicates)
    machine_error_count = sum(item.get("status") == "error" for item in machine_predicates)
    evaluator_error_repeats = [
        item["repeat"] for item in observations if item.get("status") == "error"
    ]
    machine_repeat_passes = [item.get("machine_pass") is True for item in observations]
    p0_p1_failures = []
    for observation in observations:
        for predicate in observation["predicate_results"]:
            if not _is_machine_failure(predicate):
                continue
            severity = _severity([predicate])
            if severity in {"P0", "P1"}:
                p0_p1_failures.append(
                    {
                        "repeat": observation["repeat"],
                        "predicate_id": predicate.get("predicate_id"),
                        "severity": severity,
                        "status": predicate.get("status"),
                        "evidence_path": predicate.get("evidence_path"),
                    }
                )
    error_codes = sorted(
        {
            observation.get("error", {}).get("code")
            for observation in observations
            if isinstance(observation.get("error"), dict)
            and observation.get("error", {}).get("code")
        }
    )
    p0_p1 = {
        "P0": sum(item["severity"] == "P0" for item in p0_p1_failures),
        "P1": sum(item["severity"] == "P1" for item in p0_p1_failures),
        "observed": bool(p0_p1_failures),
        "predicate_failures": p0_p1_failures,
    }
    semantic_pending = sum(_is_semantic_pending(item) for item in semantic_predicates)
    semantic_status = "manual_required" if semantic_pending else (
        "unavailable" if evaluator_error_repeats else "not_present"
    )
    return {
        "repeat_count": len(observations),
        "machine_pass_count": sum(machine_repeat_passes),
        "machine_pass_rate": sum(machine_repeat_passes) / len(machine_repeat_passes),
        "machine_total_values": sorted(
            value
            for value in {item.get("machine_total") for item in observations}
            if value is not None
        ),
        "failed_repeats": [
            item["repeat"] for item in observations if item.get("machine_pass") is not True
        ],
        "error_codes": error_codes,
        "raw_output_hashes": [item.get("raw_output_hash") for item in observations],
        "p0_p1_observed": p0_p1["observed"],
        "machine": {
            "total": len(machine_predicates),
            "passed": machine_pass_count,
            "failed": machine_failed_count,
            "errors": machine_error_count + len(evaluator_error_repeats),
            "evaluator_error_repeats": evaluator_error_repeats,
            "repeat_pass_count": sum(machine_repeat_passes),
            "repeat_pass_rate": sum(machine_repeat_passes) / len(machine_repeat_passes),
        },
        "semantic": {
            "total": len(semantic_predicates),
            "pending": semantic_pending,
            "reviewed": len(semantic_predicates) - semantic_pending,
            "status": semantic_status,
            "unavailable_repeats": evaluator_error_repeats,
            "predicate_ids": sorted(
                {
                    item.get("predicate_id")
                    for item in semantic_predicates
                    if item.get("predicate_id")
                }
            ),
        },
        "p0_p1": p0_p1,
    }


def aggregate(
    matrix_root: str,
    run_roots: Iterable[str],
    fixture_ids: Iterable[str],
    lane: str = "with-skill",
) -> dict[str, Any]:
    selected = [item.strip() for item in fixture_ids if item and item.strip()]
    if not selected or len(set(selected)) != len(selected):
        raise StabilityError("fixture ids must be non-empty and unique", "schema_error")
    roots = [str(Path(item).expanduser()) for item in run_roots]
    if len(roots) < 5:
        raise StabilityError(
            "at least five independent run roots are required", "insufficient_repetitions"
        )
    if len(set(Path(item).resolve() for item in roots)) != len(roots):
        raise StabilityError("run roots must be distinct", "duplicate_run_root")
    if lane not in LANES:
        raise StabilityError("unsupported lane", "schema_error")

    reports = []
    for index, root in enumerate(roots, start=1):
        report = evaluate_iteration2(
            matrix_root,
            root,
            selected,
            [lane],
        )
        reports.append({"repeat": index, "runs_root": str(Path(root).resolve()), "report": report})

    rows: Dict[str, List[Dict[str, Any]]] = {
        fixture_id: [
            _observation(repeat["report"], repeat["repeat"], fixture_id)
            for repeat in reports
        ]
        for fixture_id in selected
    }

    summary = {}
    p0_p1 = []
    for fixture_id, observations in rows.items():
        summary[fixture_id] = _fixture_summary(observations)
        if summary[fixture_id]["p0_p1"]["observed"]:
            p0_p1.append(fixture_id)

    all_pass = all(item["machine_pass_rate"] == 1.0 for item in summary.values())
    machine = {
        "repeat_count": len(roots),
        "total": sum(item["machine"]["total"] for item in summary.values()),
        "passed": sum(item["machine"]["passed"] for item in summary.values()),
        "failed": sum(item["machine"]["failed"] for item in summary.values()),
        "errors": sum(item["machine"]["errors"] for item in summary.values()),
        "repeat_pass_count": sum(item["machine_pass_count"] for item in summary.values()),
        "repeat_pass_rate": (
            sum(item["machine_pass_count"] for item in summary.values())
            / (len(roots) * len(summary))
            if summary
            else 0.0
        ),
    }
    semantic = {
        "total": sum(item["semantic"]["total"] for item in summary.values()),
        "pending": sum(item["semantic"]["pending"] for item in summary.values()),
        "reviewed": sum(item["semantic"]["reviewed"] for item in summary.values()),
        "status": (
            "manual_required"
            if any(item["semantic"]["pending"] for item in summary.values())
            else (
                "unavailable"
                if any(item["semantic"]["status"] == "unavailable" for item in summary.values())
                else "not_present"
            )
        ),
    }
    p0_p1_summary = {
        "P0": sum(item["p0_p1"]["P0"] for item in summary.values()),
        "P1": sum(item["p0_p1"]["P1"] for item in summary.values()),
        "fixtures": p0_p1,
    }
    incomplete_repeats = [
        item["repeat"]
        for item in reports
        if item["report"].get("errors")
        or not isinstance(item["report"].get("results"), list)
        or not item["report"].get("results")
    ]
    if incomplete_repeats:
        status = "incomplete"
    elif all_pass and not p0_p1:
        status = "machine_stable"
    else:
        status = "machine_failures"
    return {
        "ok": all_pass and not p0_p1 and not incomplete_repeats,
        "status": status,
        "lane": lane,
        "fixture_ids": selected,
        "repeat_count": len(roots),
        "run_roots": [str(Path(item).resolve()) for item in roots],
        "machine": machine,
        "semantic": semantic,
        "p0_p1": p0_p1_summary,
        "incomplete_repeats": incomplete_repeats,
        "reports": [
            {
                "repeat": item["repeat"],
                "runs_root": item["runs_root"],
                "ok": item["report"].get("ok"),
                "machine_predicates": item["report"].get("machine_predicates"),
                "errors": item["report"].get("errors", []),
            }
            for item in reports
        ],
        "summary": summary,
        "p0_p1_fixtures": p0_p1,
        "semantic_review": semantic["status"],
        "performance_fields": {
            "duration_seconds": None,
            "duration_status": "unavailable",
            "tokens": None,
            "tokens_status": "unavailable",
            "reason": "execution tool does not expose reliable per-run measurements",
        },
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_root")
    parser.add_argument("run_roots", nargs="+")
    parser.add_argument("--fixtures", required=True, help="comma-separated high-risk fixture ids")
    parser.add_argument("--lane", default="with-skill")
    parser.add_argument("--output", help="optional JSON output path")
    try:
        args = parser.parse_args(argv)
        report = aggregate(
            args.matrix_root,
            args.run_roots,
            args.fixtures.split(","),
            args.lane,
        )
        rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output).expanduser()
            if output.exists() and output.is_symlink():
                raise StabilityError("output must not be a symbolic link", "symbolic_link_refused")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 0 if report["ok"] else 2
    except Exception as exc:
        print(
            json.dumps(
                {"ok": False, "error": {"code": getattr(exc, "code", "unexpected_error"), "message": str(exc)}},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
