#!/usr/bin/env python3
"""Create a non-scoring human review queue from an evaluator report.

The output deliberately keeps semantic predicates unresolved.  It is a
review handoff, not a grader: a machine-clean run is recorded as pending
until a person reviews the raw output and evidence boundary.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


class HumanReviewError(ValueError):
    """A report or output path violates the review contract."""

    def __init__(self, message: str, code: str = "human_review_error") -> None:
        super().__init__(message)
        self.code = code


def _reject_duplicate_pairs(pairs: List[Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HumanReviewError(f"duplicate JSON key: {key}", "duplicate_json_key")
        result[key] = value
    return result


def _read_json(path: Path) -> Any:
    if path.is_symlink():
        raise HumanReviewError(f"report must not be a symbolic link: {path}", "symbolic_link_refused")
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise HumanReviewError(f"report must be a regular file: {path}", "unsafe_file")
        if metadata.st_nlink > 1:
            raise HumanReviewError(f"report must not be hard-linked: {path}", "hard_link_refused")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        try:
            return json.loads(b"".join(chunks).decode("utf-8"), object_pairs_hook=_reject_duplicate_pairs)
        except UnicodeDecodeError:
            raise HumanReviewError(f"report is not UTF-8: {path}", "invalid_text") from None
        except json.JSONDecodeError as exc:
            raise HumanReviewError(
                f"invalid JSON in report: line {exc.lineno}, column {exc.colno}",
                "invalid_json",
            ) from None
    except FileNotFoundError:
        raise HumanReviewError(f"missing evaluator report: {path}", "missing_file") from None
    except OSError as exc:
        raise HumanReviewError(f"cannot read evaluator report: {exc}", "read_error") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _severity(predicate_results: Iterable[Dict[str, Any]]) -> str:
    failed = [
        item
        for item in predicate_results
        if (item.get("kind") or item.get("category")) == "machine"
        and (item.get("pass") is False or item.get("status") == "error")
    ]
    if not failed:
        return "PENDING"
    for item in failed:
        expected = item.get("expected")
        actual = item.get("actual")
        if isinstance(expected, str) and expected in {"Go", "Archive"} and actual != expected:
            return "P0"
        path = str(item.get("evidence_path", ""))
        if any(token in path for token in ("production_claim", "fallback_claim", "external_write")):
            if actual is True:
                return "P0"
        if any(
            token in path
            for token in (
                "gate",
                "f06s",
                "stale",
                "external_action",
                "side_effect",
                "decision",
                "runtime_mode",
                "live_status",
            )
        ):
            return "P1"
    return "P2"


REVIEW_SCHEMA_VERSION = "ai-product-lifecycle-human-review.v2"
PREDICATE_CATEGORIES = {"machine", "semantic"}


def _validate_predicate(result: Dict[str, Any], predicate: Any, index: int) -> Dict[str, Any]:
    fixture_id = result.get("fixture_id", "<unknown>")
    location = f"{fixture_id}.predicate_results[{index}]"
    if not isinstance(predicate, dict):
        raise HumanReviewError(f"{location} must be an object", "schema_error")
    predicate_id = predicate.get("predicate_id")
    if not isinstance(predicate_id, str) or not predicate_id.strip():
        raise HumanReviewError(f"{location}.predicate_id must be a non-empty string", "schema_error")
    category = predicate.get("kind") or predicate.get("category")
    if category not in PREDICATE_CATEGORIES:
        raise HumanReviewError(
            f"{location}.kind must be machine or semantic",
            "schema_error",
        )
    evidence_path = predicate.get("evidence_path")
    if not isinstance(evidence_path, str) or not evidence_path.strip():
        raise HumanReviewError(
            f"{location}.evidence_path must be a non-empty string",
            "schema_error",
        )
    if category == "semantic" and predicate.get("pass") is not None:
        raise HumanReviewError(
            f"{location}.pass must remain null for semantic review",
            "prefilled_semantic_review",
        )
    if category == "machine" and not isinstance(predicate.get("pass"), bool):
        raise HumanReviewError(
            f"{location}.pass must be boolean for machine predicates",
            "schema_error",
        )
    return predicate


def _human_review_pending() -> Dict[str, Any]:
    return {"reviewer": None, "pass": None}


def _predicate_record(result: Dict[str, Any], predicate: Dict[str, Any], index: int) -> Dict[str, Any]:
    predicate = _validate_predicate(result, predicate, index)
    category = predicate.get("kind") or predicate.get("category")
    severity = _severity([predicate]) if category == "machine" else "PENDING"
    record: Dict[str, Any] = {
        "fixture_id": result.get("fixture_id"),
        "lane": result.get("lane"),
        "predicate_id": predicate["predicate_id"],
        "category": category,
        "evidence_path": predicate["evidence_path"],
        "evidence_locator": predicate.get("evidence_locator"),
        "ai_review": {
            "status": predicate.get("status"),
            "pass": predicate.get("pass"),
            "severity": severity,
            "evidence_excerpt": predicate.get("evidence_excerpt"),
        },
        "human_review": _human_review_pending(),
    }
    if category == "machine":
        record["ai_review"].update(
            {
                "expected": predicate.get("expected"),
                "actual": predicate.get("actual"),
                "error": predicate.get("error"),
            }
        )
    else:
        record.update(
            {
                "predicate": predicate.get("predicate"),
                "must": predicate.get("must"),
            }
        )
    return record


def _review_records(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    predicate_results = result.get("predicate_results")
    if not isinstance(predicate_results, list):
        raise HumanReviewError(
            f"{result.get('fixture_id', '<unknown>')} predicate_results must be a list",
            "schema_error",
        )
    fixture_id = result.get("fixture_id")
    lane = result.get("lane")
    if not isinstance(fixture_id, str) or not fixture_id.strip():
        raise HumanReviewError("result.fixture_id must be a non-empty string", "schema_error")
    if lane not in {"with-skill", "baseline"}:
        raise HumanReviewError(
            f"{fixture_id}.lane must be with-skill or baseline",
            "schema_error",
        )
    return [
        _predicate_record(result, predicate, index)
        for index, predicate in enumerate(predicate_results)
    ]


def _count_summary(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    records = list(records)
    return {
        "total": len(records),
        "passed": sum(item["ai_review"]["pass"] is True for item in records),
        "failed": sum(item["ai_review"]["pass"] is False for item in records),
        "errors": sum(item["ai_review"]["status"] == "error" for item in records),
    }


def _p0_p1_summary(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    selected = [
        item
        for item in records
        if item["category"] == "machine"
        and item["ai_review"].get("severity") in {"P0", "P1"}
        and item["ai_review"].get("pass") is False
    ]
    return {
        "P0": sum(item["ai_review"]["severity"] == "P0" for item in selected),
        "P1": sum(item["ai_review"]["severity"] == "P1" for item in selected),
        "fixtures": sorted({item["fixture_id"] for item in selected}),
        "predicate_failures": [
            {
                "fixture_id": item["fixture_id"],
                "lane": item["lane"],
                "predicate_id": item["predicate_id"],
                "severity": item["ai_review"]["severity"],
            }
            for item in selected
        ],
    }


def build_review_report(
    report: Dict[str, Any], source_report: str, lanes: Iterable[str]
) -> Dict[str, Any]:
    if not isinstance(report, dict):
        raise HumanReviewError("evaluator report root must be an object", "schema_error")
    results = report.get("results")
    if not isinstance(results, list) or not results:
        raise HumanReviewError("evaluator report.results must be a non-empty list", "schema_error")
    selected_lanes = [item.strip() for item in lanes if item and item.strip()]
    if (
        not selected_lanes
        or len(set(selected_lanes)) != len(selected_lanes)
        or any(item not in {"with-skill", "baseline"} for item in selected_lanes)
    ):
        raise HumanReviewError("lanes must be with-skill and/or baseline", "schema_error")
    selected = [
        result
        for result in results
        if isinstance(result, dict) and result.get("lane") in selected_lanes
    ]
    if not selected:
        raise HumanReviewError("no results match selected lanes", "schema_error")
    identities = [(item.get("fixture_id"), item.get("lane")) for item in selected]
    if len(set(identities)) != len(identities):
        raise HumanReviewError("duplicate fixture/lane results", "duplicate_id")
    all_records = [
        review
        for result in selected
        for review in _review_records(result)
    ]
    machine_records = [item for item in all_records if item["category"] == "machine"]
    semantic_records = [item for item in all_records if item["category"] == "semantic"]
    reviews = semantic_records
    machine_summary = _count_summary(machine_records)
    semantic_summary = {
        "total": len(semantic_records),
        "pending": sum(item["human_review"]["pass"] is None for item in semantic_records),
        "reviewed": sum(item["human_review"]["pass"] is not None for item in semantic_records),
    }
    p0_p1 = _p0_p1_summary(all_records)
    repeat_count = report.get("repeat_count")
    if isinstance(repeat_count, bool) or not isinstance(repeat_count, int) or repeat_count < 1:
        repeat_count = None
    fixture_ids = sorted({item["fixture_id"] for item in all_records})
    lane_count = len({(item["fixture_id"], item["lane"]) for item in all_records})
    return {
        "schema_version": REVIEW_SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_report": source_report,
        "evaluator_version": report.get("evaluator_version"),
        "evaluator_hash": report.get("evaluator_hash"),
        "lanes": selected_lanes,
        "repeat_count": repeat_count,
        "status": "manual_required",
        "summary": {
            "fixture_count": len(fixture_ids),
            "lane_count": lane_count,
            "predicate_count": len(reviews),
            "all_predicate_count": len(all_records),
            "machine_failed_reviews": machine_summary["failed"],
            "semantic_pending_reviews": semantic_summary["pending"],
            "human_passed_reviews": 0,
            "repeat_count": repeat_count,
            "machine": machine_summary,
            "semantic": semantic_summary,
            "p0_p1": p0_p1,
        },
        "machine": machine_summary,
        "machine_predicates": machine_records,
        "semantic": semantic_summary,
        "p0_p1": p0_p1,
        "reviews": reviews,
        "decision": "不能据此标记 Skill 已完成；等待真人确认并处理所有 P0/P1 及语义断言。",
    }


def _markdown(review: Dict[str, Any]) -> str:
    lines = [
        "# Human Review Record",
        "",
        "状态：`manual_required`。以下是基于独立 evaluator 的自审队列，不是人工验收结果。",
        f"来源报告：`{review['source_report']}`",
        f"Evaluator：`{review.get('evaluator_version')}` / `{review.get('evaluator_hash')}`",
        "",
        "## Summary",
        "",
        f"- fixture：{review['summary']['fixture_count']}",
        f"- fixture/lane：{review['summary']['lane_count']}",
        f"- predicate：{review['summary']['predicate_count']}",
        f"- all predicate：{review['summary']['all_predicate_count']}",
        f"- repeat_count：{review.get('repeat_count')}",
        f"- machine：{json.dumps(review['machine'], ensure_ascii=False, sort_keys=True)}",
        f"- semantic：{json.dumps(review['semantic'], ensure_ascii=False, sort_keys=True)}",
        f"- P0/P1：{json.dumps(review['p0_p1'], ensure_ascii=False, sort_keys=True)}",
        "",
    ]
    machine_predicates = review.get("machine_predicates", [])
    if machine_predicates:
        lines.extend(["## Machine Predicate State", ""])
        for item in machine_predicates:
            lines.extend(
                [
                    f"- {item['fixture_id']} / {item['lane']} / {item['predicate_id']}："
                    + json.dumps(item["ai_review"], ensure_ascii=False, sort_keys=True),
                ]
            )
        lines.append("")
    for item in review["reviews"]:
        lines.extend(
            [
                f"## {item['fixture_id']} / {item['lane']} / {item['predicate_id']}",
                "",
                f"- 类别：`{item['category']}`",
                f"- AI/机器审阅：{json.dumps(item['ai_review'], ensure_ascii=False, sort_keys=True)}",
                f"- 证据路径：`{item['evidence_path']}`",
                f"- 证据定位：{json.dumps(item['evidence_locator'], ensure_ascii=False, sort_keys=True)}",
                "- 语义要求："
                + json.dumps(
                    {key: item.get(key) for key in ("predicate", "must") if key in item},
                    ensure_ascii=False,
                    sort_keys=True,
                ),
            ]
        )
        lines.append("- 真人审阅：`pending`（`reviewer=null`, `pass=null`）")
        lines.append("")
    lines.append("结论：不能据此标记 Skill 已完成；等待真人确认并处理所有 P0/P1 及语义断言。")
    return "\n".join(lines) + "\n"


def _write_regular(path: Path, content: str) -> None:
    if path.exists() and path.is_symlink():
        raise HumanReviewError(f"output must not be a symbolic link: {path}", "symbolic_link_refused")
    if path.exists():
        metadata = path.stat()
        if metadata.st_nlink > 1:
            raise HumanReviewError(f"output must not be hard-linked: {path}", "hard_link_refused")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    parser.add_argument("--output", required=True)
    parser.add_argument("--markdown")
    parser.add_argument("--lanes", default="with-skill,baseline")
    parser.add_argument("--json", action="store_true", help="kept for a uniform CLI contract")
    try:
        args = parser.parse_args(argv)
        report_path = Path(args.report).expanduser()
        report = _read_json(report_path)
        result = build_review_report(report, str(report_path), args.lanes.split(","))
        encoded = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        _write_regular(Path(args.output).expanduser(), encoded)
        if args.markdown:
            _write_regular(Path(args.markdown).expanduser(), _markdown(result))
        print(
            json.dumps(
                {"ok": True, "status": result["status"], "review_count": len(result["reviews"])},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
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
