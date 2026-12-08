#!/usr/bin/env python3
"""Finalize replay provenance after an independent runner has completed.

This command never edits ``raw_output.md`` or ``normalized.json``.  It only
marks a prepared run completed after a separate runner evidence file proves
that the runner captured both output files and their hashes.  A declaration
from ``prepare_iteration2_runs.py`` is never promoted to a verified model or
provider identity by this command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


RUNNER_EVIDENCE_NAME = "runner-evidence.json"
SHA256_RE = re.compile(r"^sha256:[0-9a-fA-F]{64}$")
PROVENANCE_STATUSES = {"declared_unverified", "verified", "mismatch", "unavailable"}


class FinalizationError(ValueError):
    def __init__(self, message: str, code: str = "finalization_error") -> None:
        super().__init__(message)
        self.code = code


def _reject_duplicate_pairs(pairs: List[Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FinalizationError(f"duplicate JSON key: {key}", "duplicate_json_key")
        result[key] = value
    return result


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink():
        raise FinalizationError(f"symbolic link refused: {label}: {path}", "symbolic_link_refused")
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
            raise FinalizationError(f"unsafe file: {label}: {path}", "unsafe_file")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        try:
            value = json.loads(
                b"".join(chunks).decode("utf-8"),
                object_pairs_hook=_reject_duplicate_pairs,
            )
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FinalizationError(f"invalid JSON in {label}: {exc}", "invalid_file") from None
    except FinalizationError:
        raise
    except FileNotFoundError:
        raise FinalizationError(f"missing {label}: {path}", "missing_file") from None
    except OSError as exc:
        raise FinalizationError(f"cannot read {label}: {exc}", "invalid_file") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)
    if not isinstance(value, dict):
        raise FinalizationError(f"{label} must be an object: {path}", "schema_error")
    return value


def _regular(path: Path, label: str) -> None:
    if path.is_symlink():
        raise FinalizationError(f"{label} is a symbolic link: {path}", "symbolic_link_refused")
    try:
        metadata = os.stat(path, follow_symlinks=False)
    except OSError:
        raise FinalizationError(f"missing {label}: {path}", "missing_file") from None
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
        raise FinalizationError(f"unsafe {label}: {path}", "unsafe_file")


def _hash_file(path: Path, label: str) -> str:
    _regular(path, label)
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        digest = hashlib.sha256()
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
        return "sha256:" + digest.hexdigest()
    finally:
        os.close(descriptor)


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise FinalizationError(f"{label} must be a SHA-256", "runner_evidence_invalid")
    return value


def _validate_identity(metadata: dict[str, Any], evidence: dict[str, Any], lane_root: Path) -> None:
    required = (
        "schema_version",
        "fixture_id",
        "lane",
        "run_id",
        "execution_status",
        "runner_hash",
        "raw_output_hash",
        "normalized_hash",
        "declared_model",
        "verified_model",
        "model_status",
        "declared_provider",
        "verified_provider",
        "provider_status",
    )
    missing = [field for field in required if field not in evidence]
    if missing:
        raise FinalizationError(
            f"runner evidence missing fields: {', '.join(missing)}",
            "runner_evidence_invalid",
        )
    if evidence.get("schema_version") != "ai-product-lifecycle-runner-evidence.v1":
        raise FinalizationError("unsupported runner evidence schema", "runner_evidence_invalid")
    for field in ("fixture_id", "lane", "run_id"):
        if evidence.get(field) != metadata.get(field):
            raise FinalizationError(
                f"runner evidence identity mismatch: {field}",
                "runner_evidence_mismatch",
            )
    if evidence.get("execution_status") != "completed":
        raise FinalizationError(
            "runner evidence execution_status must be completed",
            "runner_evidence_incomplete",
        )
    _require_hash(evidence.get("runner_hash"), "runner_hash")
    for field in ("declared_model", "declared_provider"):
        value = evidence.get(field)
        if not isinstance(value, str) or not value.strip():
            raise FinalizationError(f"{field} must be a non-empty declaration", "runner_evidence_invalid")
        if value != metadata.get(field):
            raise FinalizationError(
                f"runner evidence declaration mismatch: {field}",
                "runner_evidence_mismatch",
            )
    for identity, status_field in (
        ("verified_model", "model_status"),
        ("verified_provider", "provider_status"),
    ):
        status = evidence.get(status_field)
        value = evidence.get(identity)
        if status not in PROVENANCE_STATUSES:
            raise FinalizationError(f"invalid {status_field}", "runner_evidence_invalid")
        if status == "verified" and (not isinstance(value, str) or not value.strip()):
            raise FinalizationError(
                f"{identity} is required when {status_field}=verified",
                "runner_evidence_invalid",
            )
        if status == "declared_unverified" and value is not None:
            raise FinalizationError(
                f"{identity} must remain null when {status_field}=declared_unverified",
                "runner_evidence_invalid",
            )
    expected_raw = _hash_file(lane_root / "raw_output.md", "raw_output.md")
    expected_normalized = _hash_file(lane_root / "normalized.json", "normalized.json")
    if evidence.get("raw_output_hash") != expected_raw:
        raise FinalizationError("runner raw output hash mismatch", "runner_evidence_mismatch")
    if evidence.get("normalized_hash") != expected_normalized:
        raise FinalizationError("runner normalized output hash mismatch", "runner_evidence_mismatch")


def _update_provenance(metadata: dict[str, Any], evidence: dict[str, Any], completed_at: str) -> None:
    metadata.update(
        {
            "verified_model": evidence.get("verified_model"),
            "model_status": evidence.get("model_status"),
            "verified_provider": evidence.get("verified_provider"),
            "provider_status": evidence.get("provider_status"),
            "runner_hash": evidence.get("runner_hash"),
            "execution_status": "completed",
            "completed_at": completed_at,
        }
    )


def finalize(root_value: str) -> dict[str, Any]:
    root = Path(root_value).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise FinalizationError(f"runs root must be a real directory: {root}", "invalid_directory")
    completed_at = datetime.now(timezone.utc).isoformat()
    finalized = []
    skipped = []
    for metadata_path in sorted(root.glob("*/*/metadata.json")):
        lane_root = metadata_path.parent
        raw_path = lane_root / "raw_output.md"
        normalized_path = lane_root / "normalized.json"
        run_metadata_path = lane_root / "run-metadata.json"
        evidence_path = lane_root / RUNNER_EVIDENCE_NAME
        try:
            metadata = _read_json(metadata_path, "metadata.json")
            if metadata.get("runner_evidence_path") not in (None, RUNNER_EVIDENCE_NAME):
                raise FinalizationError(
                    "unsupported runner evidence path", "runner_evidence_invalid"
                )
            _regular(raw_path, "raw_output.md")
            _regular(normalized_path, "normalized.json")
            _regular(run_metadata_path, "run-metadata.json")
            if not evidence_path.is_file() or evidence_path.is_symlink():
                raise FinalizationError(
                    f"missing real runner evidence: {evidence_path}",
                    "runner_evidence_missing",
                )
            evidence = _read_json(evidence_path, RUNNER_EVIDENCE_NAME)
            _validate_identity(metadata, evidence, lane_root)
            run_metadata = _read_json(run_metadata_path, "run-metadata.json")
            if run_metadata.get("run_id") != metadata.get("run_id"):
                raise FinalizationError(
                    "run-metadata.json run_id mismatch", "metadata_mismatch"
                )
            _update_provenance(metadata, evidence, completed_at)
            metadata["runner_evidence_path"] = RUNNER_EVIDENCE_NAME
            metadata["runner_evidence_hash"] = _hash_file(evidence_path, RUNNER_EVIDENCE_NAME)
            run_metadata.update(
                {
                    "verified_model": evidence.get("verified_model"),
                    "model_status": evidence.get("model_status"),
                    "verified_provider": evidence.get("verified_provider"),
                    "provider_status": evidence.get("provider_status"),
                    "runner_hash": evidence.get("runner_hash"),
                    "runner_evidence_path": RUNNER_EVIDENCE_NAME,
                    "runner_evidence_hash": metadata["runner_evidence_hash"],
                    "execution_status": "completed",
                    "completed_at": completed_at,
                }
            )
            metadata_path.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            run_metadata_path.write_text(
                json.dumps(run_metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            finalized.append(str(lane_root))
        except FinalizationError as exc:
            skipped.append(
                {"path": str(lane_root), "error": {"code": exc.code, "message": str(exc)}}
            )
    if skipped:
        raise FinalizationError(
            f"{len(skipped)} run directories failed finalization: "
            + json.dumps(skipped, ensure_ascii=False),
            "incomplete_runs",
        )
    if not finalized:
        raise FinalizationError("no run directories found", "incomplete_runs")
    return {
        "ok": True,
        "root": str(root.resolve()),
        "completed_at": completed_at,
        "run_count": len(finalized),
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs_root")
    try:
        args = parser.parse_args(argv)
        result = finalize(args.runs_root)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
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
