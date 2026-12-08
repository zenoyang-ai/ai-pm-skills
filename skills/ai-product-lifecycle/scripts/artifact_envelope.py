#!/usr/bin/env python3
"""Validate and seal ai-artifact-envelope/v2 without external packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence
from urllib.parse import urlsplit


ENVELOPE_VERSION = "ai-artifact-envelope/v2"
HASH_SPEC = "sha256:jcs-utf8-excluding-envelope-hash-v1"
SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

TYPE_MAP = {
    ("ai-evaluation", "evaluation"): ("F13", "evaluation_report"),
    ("ai-competitive-analysis", "competitor_report"): ("F05", "competitor_canvas"),
    ("ai-annotation-and-dataset-qa", "dataset_card"): ("F06", "data_availability"),
    ("ai-annotation-and-dataset-qa", "change_record"): ("F13", "dataset_change_record"),
}

GATE_MAP = {
    "ai-evaluation": {
        "draft": {"draft"},
        "pending": {"pending"},
        "go": {"accepted"},
        "conditional": {"iterate"},
        "iterate": {"iterate"},
        "stop": {"stop"},
    },
    "ai-competitive-analysis": {
        "draft": {"draft"},
        "pending": {"pending"},
        "recommend": {"accepted"},
        "no_recommendation": {"stop"},
        "blocked": {"iterate", "stop"},
    },
    "ai-annotation-and-dataset-qa": {
        "draft": {"draft"},
        "pending": {"pending"},
        "accept": {"accepted"},
        "hold": {"iterate", "stop"},
        "iterate": {"iterate"},
        "stop": {"stop"},
    },
}

EVIDENCE_TAGS = {
    "historical_fact",
    "reconstruction",
    "new_validation",
    "result_claim",
    "pending_assumption",
    "dependency_unavailable",
}
RUNTIME_STATUSES = {"design-run", "execute-supported", "analyze-results", "blocked", "not_run"}
LOCAL_SOURCE_KINDS = {"local_file", "ledger", "raw_record", "versioned_input"}
SOURCE_KINDS = LOCAL_SOURCE_KINDS | {"external_uri", "artifact"}
NORMALIZED_STATUSES = {"draft", "pending", "accepted", "iterate", "stop"}

REQUIRED_FIELDS = {
    "envelope_version",
    "artifact_type",
    "canonical_type",
    "target_stage",
    "artifact_id",
    "artifact_version",
    "producer_skill",
    "artifact_owner",
    "handoff_target",
    "evidence_tag",
    "runtime_status",
    "producer_gate_status",
    "normalized_gate_status",
    "artifact_ref",
    "artifact_content_hash",
    "source_refs",
    "input_artifacts",
    "unknowns",
    "hash_spec",
    "envelope_hash",
}


class EnvelopeError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _fail(code: str, detail: str) -> None:
    raise EnvelopeError(code, detail)


def _json_string(value: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _fail("invalid_unicode", "strings must not contain unpaired surrogates")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _utf16_sort_key(value: str) -> bytes:
    try:
        return value.encode("utf-16-be")
    except UnicodeEncodeError:
        _fail("invalid_unicode", "object keys must not contain unpaired surrogates")


def _canonical_json(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        _fail("unsupported_number", "envelope v2 does not allow floating-point values")
    if isinstance(value, str):
        return _json_string(value)
    if isinstance(value, list):
        return "[" + ",".join(_canonical_json(item) for item in value) + "]"
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            _fail("invalid_object_key", "JSON object keys must be strings")
        keys = sorted(value, key=_utf16_sort_key)
        return "{" + ",".join(
            _json_string(key) + ":" + _canonical_json(value[key]) for key in keys
        ) + "}"
    _fail("unsupported_json_type", f"unsupported JSON value: {type(value).__name__}")


def envelope_hash(payload: Mapping[str, Any]) -> str:
    material = dict(payload)
    material.pop("envelope_hash", None)
    encoded = _canonical_json(material).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def seal_envelope(payload: Mapping[str, Any]) -> dict[str, Any]:
    sealed = dict(payload)
    sealed["envelope_hash"] = envelope_hash(sealed)
    return sealed


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def _nonempty_string(payload: Mapping[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        _fail("schema_error", f"{field} must be a non-empty string")
    return value


def _relative_ref(value: str, field: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or any(part in {"", ".."} for part in path.parts):
        _fail("unsafe_path", f"{field} must be a project-relative path without '..'")
    return path


def _safe_project_file(root: Path, value: str, field: str) -> Path:
    relative = _relative_ref(value, field)
    root = root.resolve(strict=True)
    candidate = root / relative
    current = root
    for part in relative.parts:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except OSError as exc:
            _fail("missing_file", f"{field} cannot be read: {exc}")
        if stat.S_ISLNK(mode):
            _fail("unsafe_path", f"{field} contains a symbolic link")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(root):
        _fail("unsafe_path", f"{field} escapes the project root")
    st = os.stat(resolved, follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        _fail("unsafe_file", f"{field} must be a single-link regular file")
    return resolved


def _validate_source_refs(source_refs: Any, project_root: Optional[Path]) -> None:
    if not isinstance(source_refs, list) or not source_refs:
        _fail("schema_error", "source_refs must be a non-empty array")
    seen = set()
    for index, item in enumerate(source_refs):
        if not isinstance(item, dict) or set(item) - {"kind", "ref", "content_hash"}:
            _fail("schema_error", f"source_refs[{index}] has invalid fields")
        kind = item.get("kind")
        ref = item.get("ref")
        if kind not in SOURCE_KINDS or not isinstance(ref, str) or not ref.strip():
            _fail("schema_error", f"source_refs[{index}] has invalid kind/ref")
        identity = (kind, ref)
        if identity in seen:
            _fail("duplicate_source_ref", f"duplicate source ref: {kind}:{ref}")
        seen.add(identity)
        content_hash = item.get("content_hash")
        if kind in LOCAL_SOURCE_KINDS:
            if not isinstance(content_hash, str) or not SHA256_RE.fullmatch(content_hash):
                _fail("source_hash_required", f"source_refs[{index}] requires a sha256 hash")
            _relative_ref(ref, f"source_refs[{index}].ref")
            if project_root is not None:
                actual = hash_file(_safe_project_file(project_root, ref, f"source_refs[{index}].ref"))
                if actual != content_hash:
                    _fail("source_content_hash_mismatch", f"source_refs[{index}] content changed")
        elif content_hash is not None and (
            not isinstance(content_hash, str) or not SHA256_RE.fullmatch(content_hash)
        ):
            _fail("schema_error", f"source_refs[{index}].content_hash is invalid")
        if kind == "external_uri":
            parsed = urlsplit(ref)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                _fail("invalid_external_uri", f"source_refs[{index}] must be http(s)")


def _validate_unknowns(unknowns: Any) -> bool:
    if not isinstance(unknowns, list):
        _fail("schema_error", "unknowns must be an array")
    blocking = False
    for index, item in enumerate(unknowns):
        if not isinstance(item, dict) or set(item) != {"code", "detail", "blocking"}:
            _fail("schema_error", f"unknowns[{index}] has invalid fields")
        if not isinstance(item["code"], str) or not item["code"].strip():
            _fail("schema_error", f"unknowns[{index}].code is invalid")
        if not isinstance(item["detail"], str) or not item["detail"].strip():
            _fail("schema_error", f"unknowns[{index}].detail is invalid")
        if type(item["blocking"]) is not bool:
            _fail("schema_error", f"unknowns[{index}].blocking must be boolean")
        blocking = blocking or item["blocking"]
    return blocking


def validate_envelope(payload: Any, project_root: Optional[Path] = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        _fail("schema_error", "envelope must be a JSON object")
    missing = sorted(REQUIRED_FIELDS - set(payload))
    extra = sorted(set(payload) - REQUIRED_FIELDS)
    if missing or extra:
        _fail("schema_error", f"missing={missing}; extra={extra}")

    if payload.get("envelope_version") != ENVELOPE_VERSION:
        _fail("unsupported_envelope_version", "only ai-artifact-envelope/v2 is accepted")
    if payload.get("hash_spec") != HASH_SPEC:
        _fail("unsupported_hash_spec", f"hash_spec must be {HASH_SPEC}")
    for field in ("artifact_id", "artifact_type", "canonical_type", "target_stage", "producer_skill"):
        _nonempty_string(payload, field)
    version = payload.get("artifact_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        _fail("schema_error", "artifact_version must be a positive integer")
    if payload.get("artifact_owner") != "specialist":
        _fail("invalid_owner", "artifact_owner must be specialist")
    if payload.get("handoff_target") != "ai-product-lifecycle":
        _fail("invalid_handoff_target", "handoff_target must be ai-product-lifecycle")

    producer = payload["producer_skill"]
    type_key = (producer, payload["artifact_type"])
    expected = TYPE_MAP.get(type_key)
    if expected is None:
        _fail("producer_artifact_mismatch", f"unsupported producer/artifact pair: {type_key}")
    if (payload["target_stage"], payload["canonical_type"]) != expected:
        _fail("canonical_mapping_mismatch", f"expected target/canonical mapping {expected}")

    evidence_tag = payload.get("evidence_tag")
    runtime_status = payload.get("runtime_status")
    normalized = payload.get("normalized_gate_status")
    native = payload.get("producer_gate_status")
    if evidence_tag not in EVIDENCE_TAGS or runtime_status not in RUNTIME_STATUSES:
        _fail("schema_error", "invalid evidence_tag or runtime_status")
    if normalized not in NORMALIZED_STATUSES:
        _fail("schema_error", "invalid normalized_gate_status")
    allowed = GATE_MAP.get(producer, {}).get(native)
    if allowed is None or normalized not in allowed:
        _fail("invalid_gate_mapping", f"{producer}:{native} cannot normalize to {normalized}")

    blocking_unknown = _validate_unknowns(payload.get("unknowns"))
    if blocking_unknown and normalized == "accepted":
        _fail("blocking_unknown_cannot_accept", "blocking unknowns cannot normalize to accepted")
    if evidence_tag == "dependency_unavailable":
        if not blocking_unknown:
            _fail("dependency_unknown_required", "dependency_unavailable requires a blocking unknown")
        if runtime_status not in {"blocked", "not_run"} or normalized not in {"iterate", "stop"}:
            _fail("dependency_must_be_non_accepting", "unavailable dependency must remain blocked")
    if evidence_tag == "pending_assumption" and not payload["unknowns"]:
        _fail("pending_unknown_required", "pending_assumption requires an explicit unknown")
    if runtime_status in {"blocked", "not_run"} and normalized == "accepted":
        _fail("runtime_cannot_accept", "blocked/not_run evidence cannot normalize to accepted")

    artifact_ref = _nonempty_string(payload, "artifact_ref")
    _relative_ref(artifact_ref, "artifact_ref")
    artifact_content_hash = payload.get("artifact_content_hash")
    if not isinstance(artifact_content_hash, str) or not SHA256_RE.fullmatch(artifact_content_hash):
        _fail("schema_error", "artifact_content_hash must be lowercase sha256")
    _validate_source_refs(payload.get("source_refs"), project_root)
    input_artifacts = payload.get("input_artifacts")
    if not isinstance(input_artifacts, list) or not all(
        isinstance(item, str) and item.strip() for item in input_artifacts
    ) or len(input_artifacts) != len(set(input_artifacts)):
        _fail("schema_error", "input_artifacts must contain unique non-empty strings")

    supplied_envelope_hash = payload.get("envelope_hash")
    if not isinstance(supplied_envelope_hash, str) or not SHA256_RE.fullmatch(supplied_envelope_hash):
        _fail("schema_error", "envelope_hash must be lowercase sha256")
    if envelope_hash(payload) != supplied_envelope_hash:
        _fail("envelope_hash_mismatch", "envelope metadata changed after sealing")
    if project_root is not None:
        actual_artifact_hash = hash_file(_safe_project_file(project_root, artifact_ref, "artifact_ref"))
        if actual_artifact_hash != artifact_content_hash:
            _fail("artifact_content_hash_mismatch", "artifact payload changed after sealing")
    return dict(payload)


def _read_json(path: Path) -> Any:
    if path.is_symlink():
        _fail("unsafe_path", "envelope path must not be a symbolic link")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail("invalid_json", str(exc))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "validate"))
    parser.add_argument("envelope")
    parser.add_argument("--project-root")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        payload = _read_json(Path(args.envelope))
        if args.action == "seal":
            result = {"ok": True, "envelope": seal_envelope(payload)}
        else:
            project_root = Path(args.project_root) if args.project_root else None
            result = {"ok": True, "envelope": validate_envelope(payload, project_root)}
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except EnvelopeError as exc:
        result = {"ok": False, "error": {"code": exc.code, "detail": exc.detail}}
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
