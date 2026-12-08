#!/usr/bin/env python3
"""Import a validated specialist envelope as a pending lifecycle artifact."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from artifact_envelope import EnvelopeError, hash_file, validate_envelope


class ImportError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _object_no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ImportError("duplicate_json_key", f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_json(path: Path) -> Any:
    if path.is_symlink():
        raise ImportError("unsafe_path", f"symbolic link refused: {path}")
    try:
        st = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        raise ImportError("missing_file", str(exc)) from None
    if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        raise ImportError("unsafe_file", f"single-link regular file required: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_object_no_duplicates)
    except ImportError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ImportError("invalid_json", str(exc)) from None


def _project_root(value: str) -> Path:
    raw = Path(value).expanduser()
    if raw.is_symlink():
        raise ImportError("unsafe_path", "project root must not be a symbolic link")
    try:
        root = raw.resolve(strict=True)
    except OSError as exc:
        raise ImportError("missing_project", str(exc)) from None
    if not root.is_dir():
        raise ImportError("invalid_project", "project root must be a directory")
    return root


def _write_json_atomic(path: Path, payload: Any) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def import_envelope(project_value: str, envelope_value: str) -> dict[str, Any]:
    root = _project_root(project_value)
    envelope_path = Path(envelope_value).expanduser()
    payload = _read_json(envelope_path)
    try:
        envelope = validate_envelope(payload, root)
    except EnvelopeError as exc:
        raise ImportError(exc.code, exc.detail) from None

    state_path = root / "state" / "artifacts.json"
    records = _read_json(state_path)
    if not isinstance(records, list):
        raise ImportError("invalid_state", "state/artifacts.json must contain an array")
    for record in records:
        if not isinstance(record, dict):
            raise ImportError("invalid_state", "state/artifacts.json contains a non-object record")
        if record.get("artifact_id") == envelope["artifact_id"]:
            raise ImportError("duplicate_artifact_id", envelope["artifact_id"])

    handoff_dir = root / "artifacts" / "handoffs"
    if handoff_dir.exists() and (handoff_dir.is_symlink() or not handoff_dir.is_dir()):
        raise ImportError("unsafe_path", "artifacts/handoffs must be a regular directory")
    handoff_dir.mkdir(parents=True, exist_ok=True)
    handoff_name = f"{envelope['artifact_id']}-v{envelope['artifact_version']}-envelope.json"
    frozen_envelope = handoff_dir / handoff_name
    if frozen_envelope.exists() or frozen_envelope.is_symlink():
        raise ImportError("handoff_already_exists", handoff_name)

    source_refs = [item["ref"] for item in envelope["source_refs"]]
    handoff_ref = frozen_envelope.relative_to(root).as_posix()
    source_refs.append(handoff_ref)
    evidence_tag = envelope["evidence_tag"]
    if evidence_tag in {"pending_assumption", "dependency_unavailable"}:
        evidence_tag = "pending_assumption"
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "artifact_id": envelope["artifact_id"],
        "stage_id": envelope["target_stage"],
        "type": envelope["canonical_type"],
        "title": f"Imported {envelope['artifact_type']} {envelope['artifact_id']}",
        "path": envelope["artifact_ref"],
        "version": envelope["artifact_version"],
        "status": "in_review",
        "evidence_tag": evidence_tag,
        "source_refs": source_refs,
        "input_artifacts": envelope["input_artifacts"],
        "content_hash": envelope["artifact_content_hash"],
        "acceptance": {
            "required": True,
            "result": "pending",
            "checked_at": None,
            "notes": "Imported specialist evidence requires lifecycle validation and human acceptance.",
        },
        "specialist_handoff": {
            "producer_skill": envelope["producer_skill"],
            "producer_gate_status": envelope["producer_gate_status"],
            "normalized_gate_status": envelope["normalized_gate_status"],
            "runtime_status": envelope["runtime_status"],
            "envelope_ref": handoff_ref,
            "envelope_hash": envelope["envelope_hash"],
            "unknowns": envelope["unknowns"],
        },
        "created_at": now,
        "updated_at": now,
    }

    frozen_envelope.write_text(
        json.dumps(envelope, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    records.append(record)
    try:
        _write_json_atomic(state_path, records)
    except Exception:
        frozen_envelope.unlink(missing_ok=True)
        raise
    return {
        "ok": True,
        "artifact_id": record["artifact_id"],
        "stage_id": record["stage_id"],
        "canonical_type": record["type"],
        "status": record["status"],
        "acceptance": record["acceptance"]["result"],
        "artifact_content_hash": hash_file(root / record["path"]),
        "envelope_ref": handoff_ref,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root")
    parser.add_argument("envelope")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = import_envelope(args.project_root, args.envelope)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except ImportError as exc:
        result = {"ok": False, "error": {"code": exc.code, "detail": exc.detail}}
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
