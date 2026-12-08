#!/usr/bin/env python3
"""Validate a project's artifacts against a lifecycle stage registry."""

import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_FILENAME = "stage-registry.json"
DEFAULT_EVIDENCE_TAGS = {
    "historical_fact",
    "new_validation",
    "pending_assumption",
    "reconstruction",
    "result_claim",
}
DEFAULT_RUNTIME_MODES = {
    "historical_record",
    "local_reconstruction",
    "new_validation",
    "fake_offline",
    "replay_only",
    "live_blocked",
    "live_unverified",
    "internal_use",
    "pilot_uat",
    "production_verified",
}
DEFAULT_ARTIFACT_STATUSES = {
    "accepted",
    "archived",
    "approved",
    "blocked",
    "complete",
    "completed",
    "done",
    "draft",
    "final",
    "in_progress",
    "in_review",
    "needs_review",
    "not_applicable",
    "not_started",
    "pending",
    "published",
    "ready",
    "rejected",
    "stale",
    "superseded",
    "verified",
}
PASS_STATUS_CANDIDATES = {
    "accepted",
    "approved",
    "complete",
    "completed",
    "done",
    "final",
    "published",
    "verified",
}
STOP_STATUSES = {"blocked", "rejected", "stale"}
VALID_ROUTES = {
    "general",
    "agent",
    "rag",
    "generation_workflow",
    "ai_workbench",
    "knowledge_graph",
    "sft",
}
VALID_CAPABILITY_OVERLAYS = {
    "retrieval",
    "generation",
    "agent_actions",
    "graph",
    "training",
    "workbench",
    "multimodal",
    "growth",
    "voice_realtime",
}
VALID_ASSURANCE_PROFILES = {"personal-local", "team", "regulated"}
VALID_CONTEXT_TAGS = {
    "complex_tob",
    "document_intelligence",
    "compliance_review",
    "org_approval_chain",
    "async_workflow",
    "platform_release",
}
DEFAULT_ASSURANCE_PROFILE = "team"
TRUSTED_HUMAN_RECEIPT_FIELDS = {
    "approval_system",
    "approval_event_id",
    "approver_role",
    "approval_signature",
    "evidence_uri",
    "evidence_sha256",
}
UNTRUSTED_APPROVAL_SYSTEMS = {"", "local_json", "self_generated", "manual_json", "fixture"}
NOT_APPLICABLE_REQUIRED_FIELDS = (
    "reason",
    "confirmed_by",
    "confirmation_id",
    "impact",
    "reopen_when",
    "blocking",
)
DEFAULT_STAGE_STATUSES = {
    "not_started",
    "in_progress",
    "draft",
    "blocked",
    "passed",
    "stale",
    "archived",
}
# A gate may omit ``status`` for backwards-compatible state records, but when
# present it must be a known state-machine value.  Treating arbitrary strings
# as valid would let a malformed/revoked gate continue to satisfy Go.
VALID_GATE_STATUSES = {
    "pending",
    "in_progress",
    "accepted",
    "approved",
    "complete",
    "completed",
    "passed",
    "stale",
    "rejected",
    "blocked",
    "superseded",
    "invalid",
}
# A gate may be present while work is still pending or in progress, but those
# states must never satisfy the final Go/Archive receipt. A missing status is
# retained as a backwards-compatible form for older receipts.
FINAL_GATE_STATUSES = {"accepted", "approved", "complete", "completed", "passed"}
ADVANCE_STAGE_STATUSES = {"in_progress", "draft", "passed"}
ACCEPTANCE_RESULTS = {"pending", "accepted", "rejected"}
PASS_ACCEPTANCE_RESULT = "accepted"
SHA256_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
STAGE_ID_RE = re.compile(r"^F\d{2}S?$")
DEFAULT_SECURITY_REVIEW_POLICY = {
    "max_age_days": 30,
    "invalidate_on": [
        "data_source_changed",
        "permission_changed",
        "model_provider_changed",
        "external_action_changed",
        "deployment_scope_changed",
    ],
}
SECURITY_REVIEW_POLICY_FIELDS = {"max_age_days", "invalidate_on"}
PLACEHOLDER_VALUES = {
    "",
    "pending",
    "unknown",
    "tbd",
    "todo",
    "n/a",
    "na",
    "none",
    "null",
}


class StageValidationError(ValueError):
    """The project or registry cannot be validated."""

    def __init__(self, message, code="validation_error"):
        super().__init__(message)
        self.code = code


def _normalise_type(value):
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _normalise_evidence(value):
    if not isinstance(value, str):
        return None
    return value.strip().lower().replace("-", "_")


def _as_list(value, label):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise StageValidationError(f"{label} must be a string or list")


def _first(mapping, keys, default=None):
    for key in keys:
        if key in mapping:
            return mapping[key]
    return default


def _reject_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise StageValidationError(
                f"duplicate JSON key: {key}", code="duplicate_json_key"
            )
        result[key] = value
    return result


def _reject_nonfinite_constant(value):
    """Reject JSON extensions (NaN/Infinity) that are not valid JSON."""
    raise ValueError(f"non-finite JSON number is not allowed: {value}")


def _read_bytes_safely(path, label):
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    file_descriptor = None
    try:
        file_descriptor = os.open(path, flags)
        file_stat = os.fstat(file_descriptor)
        if not stat.S_ISREG(file_stat.st_mode):
            raise StageValidationError(
                f"refusing to read non-regular {label}: {path}",
                code="invalid_file_type",
            )
        if file_stat.st_nlink > 1:
            raise StageValidationError(
                f"refusing to read hard-linked {label}: {path}",
                code="hard_link_refused",
            )
        with os.fdopen(file_descriptor, "rb") as handle:
            file_descriptor = None
            return handle.read()
    except StageValidationError:
        raise
    except OSError as exc:
        raise StageValidationError(f"cannot read {label}: {path}: {exc}", code="read_error") from exc
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


def _load_json(path, label):
    if path.is_symlink():
        raise StageValidationError(
            f"refusing to follow symbolic link for {label}: {path}",
            code="symbolic_link_refused",
        )
    if not path.is_file():
        raise StageValidationError(f"missing {label}: {path}", code="missing_file")
    try:
        return json.loads(
            _read_bytes_safely(path, label).decode("utf-8"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except json.JSONDecodeError as exc:
        raise StageValidationError(
            f"invalid JSON in {label}: {path}: {exc}", code="invalid_json"
        ) from exc
    except ValueError as exc:
        raise StageValidationError(
            f"invalid JSON in {label}: {path}: {exc}", code="invalid_json"
        ) from exc
    except UnicodeError as exc:
        raise StageValidationError(
            f"cannot read {label}: {path}: {exc}", code="read_error"
        ) from exc


def _validate_project_root(project_dir):
    raw_root = Path(project_dir).expanduser()
    if raw_root.is_symlink():
        raise StageValidationError(
            f"project directory must not be a symbolic link: {raw_root}",
            code="symbolic_link_refused",
        )
    project_root = raw_root.resolve()
    if not project_root.is_dir():
        raise StageValidationError(
            f"project directory does not exist: {project_root}",
            code="missing_project",
        )
    return project_root


def _assert_no_symlink_components(path, root, label):
    """Reject symlinked path components before a read or write."""
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise StageValidationError(
            f"{label} must be inside project root: {path}", code="path_outside_project"
        ) from exc

    current = root
    for component in relative.parts:
        if component in {"", "."}:
            continue
        current = current / component
        if current.is_symlink():
            raise StageValidationError(
                f"refusing to follow symbolic link in {label}: {current}",
                code="symbolic_link_refused",
            )


def _reject_hard_link(path, label):
    try:
        file_stat = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        raise StageValidationError(
            f"cannot inspect {label}: {path}: {exc}", code="file_stat_error"
        ) from exc
    if not stat.S_ISREG(file_stat.st_mode):
        raise StageValidationError(
            f"{label} must be a regular file: {path}", code="invalid_file_type"
        )
    if file_stat.st_nlink > 1:
        raise StageValidationError(
            f"refusing to use hard-linked {label}: {path}",
            code="hard_link_refused",
        )


def _artifact_file_path(project_root, raw_path, index):
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise StageValidationError(
            f"artifact at index {index} needs a non-empty path", code="invalid_artifact_path"
        )
    if "\x00" in raw_path:
        raise StageValidationError(
            f"artifact path at index {index} contains a NUL character",
            code="invalid_artifact_path",
        )
    relative = Path(raw_path.strip())
    if relative.is_absolute() or any(part == ".." for part in relative.parts):
        raise StageValidationError(
            f"artifact path at index {index} must be a relative path inside the project",
            code="path_outside_project",
        )
    candidate = project_root / relative
    _assert_no_symlink_components(candidate, project_root, f"artifact path at index {index}")
    try:
        resolved = candidate.resolve(strict=False)
        resolved.relative_to(project_root)
    except ValueError as exc:
        raise StageValidationError(
            f"artifact path at index {index} resolves outside the project",
            code="path_outside_project",
        ) from exc
    if not candidate.exists():
        raise StageValidationError(
            f"artifact file does not exist at index {index}: {raw_path}",
            code="missing_artifact_file",
        )
    if not candidate.is_file():
        raise StageValidationError(
            f"artifact path at index {index} is not a regular file: {raw_path}",
            code="invalid_artifact_path",
        )
    _reject_hard_link(candidate, f"artifact at index {index}")
    return candidate


def _state_file_path(project_root, filename, required=True):
    state_dir = project_root / "state"
    if state_dir.is_symlink():
        raise StageValidationError(
            f"refusing to follow symbolic link for state directory: {state_dir}",
            code="symbolic_link_refused",
        )
    path = state_dir / filename
    _assert_no_symlink_components(path, project_root, f"state/{filename}")
    if required and not path.is_file():
        raise StageValidationError(f"missing state/{filename}: {path}", code="missing_file")
    if path.is_file():
        _reject_hard_link(path, f"state/{filename}")
    return path


def _write_text_safely(path, content, label):
    """Write a checked state file without following a replaced final symlink."""
    try:
        existing_stat = os.stat(path, follow_symlinks=False)
    except FileNotFoundError:
        existing_stat = None
    except OSError as exc:
        raise StageValidationError(
            f"cannot inspect {label}: {path}: {exc}", code="write_error"
        ) from exc
    if existing_stat is not None and existing_stat.st_nlink > 1:
        raise StageValidationError(
            f"refusing to write hard-linked {label}: {path}",
            code="hard_link_refused",
        )
    flags = os.O_WRONLY | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    elif path.is_symlink():
        raise StageValidationError(
            f"refusing to write symbolic link {label}: {path}",
            code="symbolic_link_refused",
        )
    file_descriptor = None
    try:
        file_descriptor = os.open(path, flags, 0o600)
        opened_stat = os.fstat(file_descriptor)
        if opened_stat.st_nlink > 1:
            raise StageValidationError(
                f"refusing to write hard-linked {label}: {path}",
                code="hard_link_refused",
            )
        if not stat.S_ISREG(opened_stat.st_mode):
            raise StageValidationError(
                f"refusing to write non-regular {label}: {path}",
                code="invalid_file_type",
            )
        os.ftruncate(file_descriptor, 0)
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            file_descriptor = None
            handle.write(content)
    except StageValidationError:
        raise
    except OSError as exc:
        raise StageValidationError(f"cannot write {label}: {path}: {exc}", code="write_error") from exc
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


def _canonical_sha256(value, label):
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value.strip()):
        raise StageValidationError(
            f"{label} must be a SHA-256 hash", code="invalid_hash"
        )
    return value.strip().lower().removeprefix("sha256:")


def _format_sha256(digest):
    return f"sha256:{digest}"


def _canonical_scope_hash(scope_manifest, label="security scope"):
    if not isinstance(scope_manifest, (dict, list)) or not scope_manifest:
        raise StageValidationError(
            f"{label} must be a non-empty object or list", code="invalid_scope_manifest"
        )
    try:
        canonical = json.dumps(
            scope_manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise StageValidationError(
            f"{label} is not canonically serializable: {exc}",
            code="invalid_scope_manifest",
        ) from exc
    return _format_sha256(hashlib.sha256(canonical).hexdigest())


def _parse_timestamp(value, label):
    if not isinstance(value, str) or not value.strip():
        raise StageValidationError(f"{label} must be an ISO-8601 timestamp", code="invalid_timestamp")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise StageValidationError(
            f"{label} must be an ISO-8601 timestamp: {value}", code="invalid_timestamp"
        ) from exc
    if parsed.tzinfo is None:
        raise StageValidationError(
            f"{label} must include a timezone: {value}", code="invalid_timestamp"
        )
    return parsed


def _normalise_security_event(value, label, code):
    if not isinstance(value, str) or not value.strip():
        raise StageValidationError(f"{label} must contain non-empty event names", code=code)
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def _validate_security_review_policy(raw_policy, label, allow_partial=False):
    if not isinstance(raw_policy, dict):
        raise StageValidationError(
            f"{label} must be an object", code="invalid_security_review_policy"
        )
    unknown_fields = set(raw_policy) - SECURITY_REVIEW_POLICY_FIELDS
    if unknown_fields:
        raise StageValidationError(
            f"{label} contains unknown fields: {', '.join(sorted(unknown_fields))}",
            code="invalid_security_review_policy",
        )
    required_fields = SECURITY_REVIEW_POLICY_FIELDS - set(raw_policy)
    if required_fields and not allow_partial:
        raise StageValidationError(
            f"{label} is missing fields: {', '.join(sorted(required_fields))}",
            code="invalid_security_review_policy",
        )

    policy = {}
    if "max_age_days" in raw_policy:
        max_age_days = raw_policy["max_age_days"]
        if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days <= 0:
            raise StageValidationError(
                f"{label}.max_age_days must be a positive integer",
                code="invalid_security_review_policy",
            )
        policy["max_age_days"] = max_age_days

    if "invalidate_on" in raw_policy:
        raw_events = raw_policy["invalidate_on"]
        if not isinstance(raw_events, list) or not raw_events:
            raise StageValidationError(
                f"{label}.invalidate_on must be a non-empty list",
                code="invalid_security_review_policy",
            )
        events = []
        for index, event in enumerate(raw_events):
            events.append(
                _normalise_security_event(
                    event,
                    f"{label}.invalidate_on[{index}]",
                    "invalid_security_review_policy",
                )
            )
        if len(events) != len(set(events)):
            raise StageValidationError(
                f"{label}.invalidate_on must not contain duplicate events",
                code="invalid_security_review_policy",
            )
        policy["invalidate_on"] = events

    return policy


def _security_review_policy(registry, project_state, stage=None):
    if isinstance(registry, dict) and "security_review_policy" in registry:
        raw_registry_policy = registry["security_review_policy"]
    elif isinstance(stage, dict) and "security_review_policy" in stage:
        raw_registry_policy = stage["security_review_policy"]
    else:
        raw_registry_policy = DEFAULT_SECURITY_REVIEW_POLICY
    policy = _validate_security_review_policy(
        raw_registry_policy, "security_review_policy"
    )

    if isinstance(project_state, dict) and "security_review_policy" in project_state:
        project_policy = _validate_security_review_policy(
            project_state["security_review_policy"],
            "state/project.json security_review_policy",
            allow_partial=True,
        )
        policy.update(project_policy)
    return policy


def _security_review_events(project_state):
    if not isinstance(project_state, dict) or "security_review_events" not in project_state:
        return []
    raw_events = project_state["security_review_events"]
    if not isinstance(raw_events, list):
        raise StageValidationError(
            "state/project.json security_review_events must be a list",
            code="invalid_security_review_events",
        )
    events = []
    for index, event in enumerate(raw_events):
        events.append(
            _normalise_security_event(
                event,
                f"state/project.json security_review_events[{index}]",
                "invalid_security_review_events",
            )
        )
    if len(events) != len(set(events)):
        raise StageValidationError(
            "state/project.json security_review_events must not contain duplicate events",
            code="invalid_security_review_events",
        )
    return events


def _normalise_route(value):
    if not isinstance(value, str):
        return None
    return value.strip().lower().replace("-", "_").replace(" ", "_") or None


def _find_registry(project_root, registry_path=None):
    if registry_path is not None:
        raw_path = Path(registry_path).expanduser()
        candidate = raw_path if raw_path.is_absolute() else project_root / raw_path
        candidates = [Path(os.path.abspath(candidate))]
    else:
        candidates = [project_root / "references" / REGISTRY_FILENAME]
    for candidate in candidates:
        if candidate.is_symlink():
            raise StageValidationError(
                f"refusing to follow symbolic link for stage registry: {candidate}",
                code="symbolic_link_refused",
            )
        resolved = candidate.resolve(strict=False)
        try:
            resolved.relative_to(project_root)
        except ValueError as exc:
            raise StageValidationError(
                f"stage registry must be inside project root: {candidate}",
                code="path_outside_project",
            ) from exc
        _assert_no_symlink_components(resolved, project_root, "stage registry")
        if resolved.is_file():
            _reject_hard_link(resolved, "stage registry")
            return resolved
    checked = ", ".join(str(candidate) for candidate in candidates)
    raise StageValidationError(
        f"missing {REGISTRY_FILENAME}; checked: {checked}"
    )


def _stage_entries(registry):
    if isinstance(registry, list):
        container = registry
    elif isinstance(registry, dict):
        container = registry.get("stages", registry)
    else:
        raise StageValidationError("stage registry must be an object or list")

    entries = {}
    if isinstance(container, list):
        for entry in container:
            if not isinstance(entry, dict):
                raise StageValidationError("each stage registry entry must be an object")
            stage_id = _first(entry, ("id", "stage_id", "stageId"))
            if not isinstance(stage_id, str) or not stage_id.strip():
                raise StageValidationError("each stage registry entry needs an id")
            normalized_stage_id = stage_id.strip().upper()
            if not STAGE_ID_RE.fullmatch(normalized_stage_id):
                raise StageValidationError(f"invalid stage id in registry: {stage_id}")
            if normalized_stage_id in entries:
                raise StageValidationError(f"duplicate stage id in registry: {normalized_stage_id}")
            entries[normalized_stage_id] = entry
    elif isinstance(container, dict):
        for key, value in container.items():
            if not isinstance(value, dict):
                raise StageValidationError(f"stage definition must be an object: {key}")
            entry = dict(value)
            entry.setdefault("id", key)
            normalized_stage_id = str(key).strip().upper()
            if not STAGE_ID_RE.fullmatch(normalized_stage_id):
                raise StageValidationError(f"invalid stage id in registry: {key}")
            if normalized_stage_id in entries:
                raise StageValidationError(f"duplicate stage id in registry: {normalized_stage_id}")
            entries[normalized_stage_id] = entry
    else:
        raise StageValidationError("stage registry stages must be an object or list")
    if not entries:
        raise StageValidationError("stage registry contains no stages")
    return entries


def _requirement_list(value, label):
    raw_items = _as_list(value, label)
    requirements = []
    for item in raw_items:
        if isinstance(item, str):
            artifact_type = item.strip()
            if not artifact_type:
                raise StageValidationError(f"{label} contains an empty artifact type")
            requirements.append({"type": artifact_type})
            continue
        if not isinstance(item, dict):
            raise StageValidationError(f"{label} entries must be strings or objects")

        explicit_type = _first(item, ("type", "artifact_type", "artifactType"))
        if explicit_type is not None:
            if not isinstance(explicit_type, str) or not explicit_type.strip():
                raise StageValidationError(f"{label} contains an invalid artifact type")
            requirement = dict(item)
            requirement["type"] = explicit_type.strip()
            requirements.append(requirement)
            continue

        for artifact_type, options in item.items():
            if not isinstance(artifact_type, str) or not artifact_type.strip():
                raise StageValidationError(f"{label} contains an invalid artifact type")
            requirement = {"type": artifact_type.strip()}
            if isinstance(options, dict):
                requirement.update(options)
            elif options not in (None, True):
                requirement["status"] = options
            requirements.append(requirement)
    return requirements


def _normalise_requirements(stage):
    inputs = _requirement_list(
        _first(stage, ("input_artifacts", "required_inputs", "inputs", "inputArtifacts")),
        "stage inputs",
    )
    required = _requirement_list(
        _first(
            stage,
            (
                "required_artifacts",
                "required_outputs",
                "required_artifact_types",
                "deliverables",
                "outputs",
                "requiredArtifactTypes",
            ),
        ),
        "stage required artifacts",
    )
    return inputs, required


def _allowed_tags(stage, valid_evidence_tags):
    raw_tags = _first(stage, ("allowed_evidence_tags", "evidence_tags"))
    if raw_tags is None:
        return set(valid_evidence_tags)
    tags = set()
    for value in _as_list(raw_tags, "stage evidence tags"):
        canonical = _normalise_evidence(value)
        if canonical not in valid_evidence_tags:
            raise StageValidationError(f"invalid evidence tag in stage registry: {value}")
        tags.add(canonical)
    return tags


def _metric_value_present(value):
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    if isinstance(value, (list, dict, tuple, set, frozenset)):
        return bool(value)
    return True


def _metric_value_is_placeholder(value):
    if isinstance(value, str):
        normalized = value.strip().lower()
        return normalized in PLACEHOLDER_VALUES or (
            normalized.startswith("<") and normalized.endswith(">")
        )
    return value is None


def _positive_metric_value(value):
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value)) and value > 0
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            return False
        return math.isfinite(parsed) and parsed > 0
    return False


def _validate_metric_claim(metric_claim, artifact_index):
    required_metric_fields = {
        "metric_scope",
        "formula",
        "baseline",
        "comparison_value",
        "numerator",
        "denominator",
        "window",
        "sample_size",
        "quality_guardrail",
        "data_source",
        "attribution",
        "allowed_usage",
        "period",
        "sample",
    }
    missing_metric_fields = sorted(required_metric_fields - set(metric_claim))
    if missing_metric_fields:
        raise StageValidationError(
            "metric_claim missing fields at artifact index "
            f"{artifact_index}: "
            + ", ".join(missing_metric_fields),
            code="invalid_metric_claim",
        )

    invalid_fields = []
    for field in required_metric_fields:
        if not _metric_value_present(metric_claim.get(field)) or _metric_value_is_placeholder(
            metric_claim.get(field)
        ):
            invalid_fields.append(field)

    for field in ("metric_scope", "formula", "window", "data_source", "attribution", "allowed_usage"):
        value = metric_claim.get(field)
        if not isinstance(value, str) or not value.strip():
            invalid_fields.append(field)

    for field in ("baseline", "comparison_value", "numerator", "denominator", "sample_size"):
        value = metric_claim.get(field)
        if not isinstance(value, (int, float, str)) or isinstance(value, bool):
            invalid_fields.append(field)
        elif isinstance(value, str) and not value.strip():
            invalid_fields.append(field)
        elif isinstance(value, (int, float)) and not math.isfinite(float(value)):
            invalid_fields.append(field)

    for field in ("denominator", "sample_size"):
        if not _positive_metric_value(metric_claim.get(field)):
            invalid_fields.append(field)

    invalid_fields = sorted(set(invalid_fields))
    if invalid_fields:
        raise StageValidationError(
            "metric_claim has empty or invalid fields at artifact index "
            f"{artifact_index}: "
            + ", ".join(invalid_fields),
            code="invalid_metric_claim",
        )


def _is_external_source_reference(value):
    return bool(re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", value.strip()))


def _source_reference_path(project_root, reference, artifact_index):
    if _is_external_source_reference(reference):
        return None
    source_token = re.split(r"[#:]", reference, maxsplit=1)[0].strip()
    if not source_token:
        raise StageValidationError(
            f"source_refs at artifact index {artifact_index} has an empty path: {reference}",
            code="invalid_source_ref",
        )
    candidate = Path(source_token)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise StageValidationError(
            f"source reference at artifact index {artifact_index} must stay inside the project: {reference}",
            code="path_outside_project",
        )
    candidate = project_root / candidate
    _assert_no_symlink_components(
        candidate, project_root, f"source reference at artifact index {artifact_index}"
    )
    if not candidate.exists() or not candidate.is_file():
        raise StageValidationError(
            f"source reference does not exist at artifact index {artifact_index}: {reference}",
            code="missing_source_ref",
        )
    _reject_hard_link(candidate, f"source reference at artifact index {artifact_index}")
    return candidate


def _validate_source_refs(project_root, source_refs, artifact_index):
    local_count = 0
    for reference in source_refs:
        if _source_reference_path(project_root, reference, artifact_index) is not None:
            local_count += 1
    return local_count


def _normalise_artifacts(
    raw_artifacts,
    valid_statuses,
    valid_evidence_tags,
    project_root,
    stage_ids,
):
    if isinstance(raw_artifacts, dict):
        raw_artifacts = raw_artifacts.get("artifacts")
    if not isinstance(raw_artifacts, list):
        raise StageValidationError("state/artifacts.json must contain an artifact list")

    artifacts = []
    seen_ids = set()
    seen_id_versions = set()
    seen_stage_type_versions = set()
    for index, raw in enumerate(raw_artifacts):
        if not isinstance(raw, dict):
            raise StageValidationError(f"artifact at index {index} must be an object")
        artifact_type = _first(raw, ("type", "artifact_type", "artifactType"))
        if not isinstance(artifact_type, str) or not artifact_type.strip():
            raise StageValidationError(f"artifact at index {index} has no artifact type")

        artifact_id = _first(raw, ("artifact_id", "id", "artifactId"))
        if not isinstance(artifact_id, str) or not artifact_id.strip():
            raise StageValidationError(
                f"artifact at index {index} needs a non-empty artifact_id",
                code="invalid_artifact_id",
            )
        artifact_id = artifact_id.strip()
        if artifact_id in seen_ids:
            raise StageValidationError(
                f"duplicate artifact_id: {artifact_id}", code="duplicate_artifact_id"
            )
        seen_ids.add(artifact_id)

        stage_id = _first(raw, ("stage_id", "stageId"))
        if not isinstance(stage_id, str) or not stage_id.strip():
            raise StageValidationError(
                f"artifact at index {index} needs a non-empty stage_id",
                code="invalid_artifact_stage",
            )
        stage_id = stage_id.strip().upper()
        if not STAGE_ID_RE.fullmatch(stage_id) or stage_id not in stage_ids:
            raise StageValidationError(
                f"artifact at index {index} has an unknown stage_id: {stage_id}",
                code="invalid_artifact_stage",
            )

        title = raw.get("title")
        if not isinstance(title, str) or not title.strip():
            raise StageValidationError(
                f"artifact at index {index} needs a non-empty title",
                code="invalid_artifact_title",
            )
        title = title.strip()

        path = raw.get("path")
        artifact_file = _artifact_file_path(project_root, path, index)
        try:
            content_hash = _format_sha256(
                hashlib.sha256(
                    _read_bytes_safely(artifact_file, f"artifact at index {index}")
                ).hexdigest()
            )
        except (OSError, UnicodeError) as exc:
            raise StageValidationError(
                f"cannot hash artifact file at index {index}: {path}: {exc}",
                code="artifact_hash_error",
            ) from exc

        version = raw.get("version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise StageValidationError(
                f"artifact at index {index} needs a positive integer version",
                code="invalid_artifact_version",
            )
        id_version = (artifact_id, version)
        if id_version in seen_id_versions:
            raise StageValidationError(
                f"duplicate artifact_id/version: {artifact_id}@{version}",
                code="duplicate_artifact_version",
            )
        seen_id_versions.add(id_version)
        stage_type_version = (stage_id, _normalise_type(artifact_type), version)
        if stage_type_version in seen_stage_type_versions:
            raise StageValidationError(
                "duplicate stage_id/type/version: "
                f"{stage_id}/{_normalise_type(artifact_type)}@{version}",
                code="duplicate_artifact_version",
            )
        seen_stage_type_versions.add(stage_type_version)

        status = raw.get("status")
        if not isinstance(status, str) or status.strip().lower() not in valid_statuses:
            raise StageValidationError(f"invalid artifact status at index {index}: {status}")
        status = status.strip().lower()

        evidence_value = _first(raw, ("evidence_tag", "evidenceTag", "evidence"))
        evidence_tag = _normalise_evidence(evidence_value)
        if evidence_tag not in valid_evidence_tags:
            raise StageValidationError(
                f"invalid evidence tag at index {index}: {evidence_value}"
            )

        source_refs = raw.get("source_refs", raw.get("sourceRefs"))
        if not isinstance(source_refs, list) or not source_refs or not all(
            isinstance(ref, str) and ref.strip() for ref in source_refs
        ):
            raise StageValidationError(
                f"source_refs at artifact index {index} must be a non-empty-string list"
            )
        source_refs = [ref.strip() for ref in source_refs]
        local_source_ref_count = _validate_source_refs(project_root, source_refs, index)

        raw_inputs = raw.get("input_artifacts", raw.get("inputArtifacts"))
        if not isinstance(raw_inputs, list) or not all(
            isinstance(item, str) and item.strip() for item in raw_inputs
        ):
            raise StageValidationError(
                f"input_artifacts at artifact index {index} must be a string list"
            )
        input_artifacts = [item.strip() for item in raw_inputs]

        raw_covered = raw.get("covered_requirements", raw.get("covers", []))
        if raw_covered is None:
            raw_covered = []
        if not isinstance(raw_covered, list):
            raise StageValidationError(
                f"covered_requirements at artifact index {index} must be a list",
                code="invalid_covered_requirements",
            )
        covered_requirements = []
        seen_covered = set()
        for covered in raw_covered:
            if not isinstance(covered, dict):
                raise StageValidationError(
                    f"covered_requirements at artifact index {index} must contain objects",
                    code="invalid_covered_requirements",
                )
            covered_stage = covered.get("stage_id", covered.get("stageId"))
            covered_type = covered.get("type", covered.get("artifact_type", covered.get("artifactType")))
            if (
                not isinstance(covered_stage, str)
                or not isinstance(covered_type, str)
                or covered_stage.strip().upper() not in stage_ids
                or not covered_type.strip()
            ):
                raise StageValidationError(
                    f"covered_requirements at artifact index {index} has an invalid stage/type",
                    code="invalid_covered_requirements",
                )
            key = (covered_stage.strip().upper(), _normalise_type(covered_type))
            if key in seen_covered:
                raise StageValidationError(
                    f"duplicate covered requirement at artifact index {index}: {key[0]}/{key[1]}",
                    code="invalid_covered_requirements",
                )
            seen_covered.add(key)
            covered_requirements.append({"stage_id": key[0], "type": key[1]})

        acceptance = raw.get("acceptance")
        if not isinstance(acceptance, dict):
            raise StageValidationError(
                f"acceptance at artifact index {index} must be an object",
                code="invalid_acceptance",
            )
        acceptance_result = acceptance.get("result")
        if not isinstance(acceptance_result, str) or acceptance_result.strip().lower() not in ACCEPTANCE_RESULTS:
            raise StageValidationError(
                f"acceptance.result at artifact index {index} must be one of: "
                + ", ".join(sorted(ACCEPTANCE_RESULTS)),
                code="invalid_acceptance",
            )
        acceptance_result = acceptance_result.strip().lower()

        not_applicable = raw.get("not_applicable")
        not_applicable_valid = False
        if status == "not_applicable":
            if not isinstance(not_applicable, dict):
                raise StageValidationError(
                    f"not_applicable at artifact index {index} must be an object",
                    code="invalid_not_applicable",
                )
            for field in NOT_APPLICABLE_REQUIRED_FIELDS:
                value = not_applicable.get(field)
                if field == "blocking":
                    if not isinstance(value, bool):
                        raise StageValidationError(
                            f"not_applicable.blocking at artifact index {index} must be boolean",
                            code="invalid_not_applicable",
                        )
                elif (
                    not isinstance(value, str)
                    or not value.strip()
                    or value.strip().lower() in PLACEHOLDER_VALUES
                ):
                    raise StageValidationError(
                        f"not_applicable.{field} at artifact index {index} must be non-placeholder",
                        code="invalid_not_applicable",
                    )
            not_applicable_valid = True

        metric_claim = raw.get("metric_claim")
        if metric_claim is not None and not isinstance(metric_claim, dict):
            raise StageValidationError(
                f"metric_claim at artifact index {index} must be an object"
            )
        if evidence_tag == "result_claim" or _normalise_type(artifact_type) == "metric_claim_card":
            _validate_metric_claim(metric_claim or {}, index)

        artifacts.append(
            {
                "acceptance": acceptance,
                "acceptance_result": acceptance_result,
                "artifact_file": artifact_file,
                "content_hash": content_hash,
                "artifact_id": artifact_id,
                "evidence_tag": evidence_tag,
                "input_artifacts": input_artifacts,
                "metric_claim": metric_claim or {},
                "not_applicable": not_applicable or {},
                "not_applicable_valid": not_applicable_valid,
                "covered_requirements": covered_requirements,
                "path": path.strip(),
                "local_source_ref_count": local_source_ref_count,
                "source_refs": source_refs,
                "stage_id": stage_id,
                "status": status,
                "title": title,
                "type": _normalise_type(artifact_type),
                "version": version,
            }
        )

    for artifact in artifacts:
        for input_id in artifact["input_artifacts"]:
            if input_id not in seen_ids:
                raise StageValidationError(
                    f"artifact {artifact['artifact_id']} references unknown input artifact: {input_id}",
                    code="dangling_dependency",
                )

    _validate_dependency_graph(artifacts)

    return artifacts


def _validate_dependency_graph(artifacts):
    """Reject self-references and cycles in the artifact input graph."""
    graph = {
        artifact["artifact_id"]: list(artifact["input_artifacts"])
        for artifact in artifacts
    }
    colors = {}
    stack = []

    def visit(artifact_id):
        color = colors.get(artifact_id, 0)
        if color == 1:
            cycle_start = stack.index(artifact_id)
            cycle = stack[cycle_start:] + [artifact_id]
            raise StageValidationError(
                "cyclic artifact dependency: " + " -> ".join(cycle),
                code="cyclic_dependency",
            )
        if color == 2:
            return
        colors[artifact_id] = 1
        stack.append(artifact_id)
        for dependency_id in graph[artifact_id]:
            visit(dependency_id)
        stack.pop()
        colors[artifact_id] = 2

    for artifact_id in sorted(graph):
        visit(artifact_id)


def _requirement_statuses(requirement, valid_statuses, pass_statuses):
    raw_statuses = _first(
        requirement, ("allowed_statuses", "statuses", "status", "accepted_statuses")
    )
    if raw_statuses is None:
        statuses = set(pass_statuses)
    else:
        statuses = {str(value).strip().lower() for value in _as_list(raw_statuses, "artifact statuses")}
        invalid = statuses - valid_statuses
        if invalid:
            raise StageValidationError(
                f"invalid artifact status in stage registry: {', '.join(sorted(invalid))}"
            )
    statuses -= {"draft", "in_review", "rejected", "stale"}
    if requirement.get("allow_not_applicable") is True and "not_applicable" in valid_statuses:
        statuses.add("not_applicable")
    return statuses


def _requirement_tags(requirement, stage_tags, valid_evidence_tags):
    raw_tags = _first(
        requirement,
        ("allowed_evidence_tags", "evidence_tags", "evidence_tag", "evidenceTag"),
    )
    if raw_tags is None:
        return stage_tags
    tags = set()
    for value in _as_list(raw_tags, "artifact evidence tags"):
        canonical = _normalise_evidence(value)
        if canonical not in valid_evidence_tags:
            raise StageValidationError(f"invalid evidence tag in stage registry: {value}")
        tags.add(canonical)
    return tags


def _requirement_source_refs_required(requirement, stage):
    value = _first(requirement, ("source_refs_required", "sourceRefsRequired"))
    if value is None:
        value = _first(stage, ("source_refs_required", "sourceRefsRequired"), True)
    return bool(value)


def _check_requirement(
    requirement,
    scope,
    artifacts,
    stage,
    expected_stage_id,
    stage_tags,
    valid_statuses,
    pass_statuses,
    valid_evidence_tags,
    producer_stage_ids,
):
    artifact_type = _normalise_type(requirement["type"])
    requirement_stage_id = _first(requirement, ("stage_id", "stageId"))
    if requirement_stage_id is not None:
        if not isinstance(requirement_stage_id, str) or not requirement_stage_id.strip():
            raise StageValidationError(f"invalid stage_id in requirement: {requirement}")
        requirement_stage_id = requirement_stage_id.strip().upper()
    elif scope == "required":
        requirement_stage_id = expected_stage_id

    def covers_requirement(artifact):
        if artifact["type"] == artifact_type:
            return True
        for covered in artifact.get("covered_requirements", []):
            if covered["type"] != artifact_type:
                continue
            if requirement_stage_id is None or covered["stage_id"] == requirement_stage_id:
                return True
        return False

    type_matches = [artifact for artifact in artifacts if covers_requirement(artifact)]
    allowed_input_stages = None
    if scope == "input" and requirement_stage_id is None:
        allowed_input_stages = producer_stage_ids.get(artifact_type)
    matches = [
        artifact
        for artifact in type_matches
        if (
            requirement_stage_id is None
            and (not allowed_input_stages or artifact["stage_id"] in allowed_input_stages)
        )
        or (
            requirement_stage_id is not None
            and artifact["stage_id"] == requirement_stage_id
        )
    ]
    if not matches:
        if requirement_stage_id is not None and type_matches:
            return [
                f"{scope}:{artifact_type} stage_id={requirement_stage_id} not found"
            ], False
        if allowed_input_stages and type_matches:
            return [
                f"{scope}:{artifact_type} producer stage_id not found: "
                + ",".join(sorted(allowed_input_stages))
            ], False
        return [f"{scope}:{artifact_type}"], False

    # A newer version of the same stage/type supersedes every older version.
    # Otherwise an accepted v1 could silently satisfy a requirement after v2
    # was marked stale or rejected.
    latest_by_stage = {}
    for artifact in matches:
        stage_latest = latest_by_stage.get(artifact["stage_id"])
        if stage_latest is None or artifact["version"] > stage_latest:
            latest_by_stage[artifact["stage_id"]] = artifact["version"]
    matches = [
        artifact
        for artifact in matches
        if artifact["version"] == latest_by_stage[artifact["stage_id"]]
    ]

    accepted_statuses = _requirement_statuses(requirement, valid_statuses, pass_statuses)
    accepted_tags = _requirement_tags(requirement, stage_tags, valid_evidence_tags)
    source_refs_required = _requirement_source_refs_required(requirement, stage)
    reasons = []
    for artifact in matches:
        if artifact["status"] not in accepted_statuses:
            reasons.append(f"status={artifact['status']}")
            continue
        if artifact["evidence_tag"] not in accepted_tags:
            reasons.append(f"evidence_tag={artifact['evidence_tag']}")
            continue
        if source_refs_required and not artifact["source_refs"]:
            reasons.append("source_refs missing")
            continue
        if source_refs_required and artifact["local_source_ref_count"] == 0:
            reasons.append("source_refs only external_unverified")
            continue
        if artifact["status"] == "not_applicable":
            if not requirement.get("allow_not_applicable"):
                reasons.append("status=not_applicable is not allowed")
                continue
            if not artifact.get("not_applicable_valid"):
                reasons.append("not_applicable receipt is invalid")
                continue
        if artifact["acceptance_result"] != PASS_ACCEPTANCE_RESULT:
            reasons.append(f"acceptance.result={artifact['acceptance_result']}")
            continue
        return [], artifact["status"] in STOP_STATUSES

    reason_text = "; ".join(sorted(set(reasons))) or "does not satisfy requirements"
    return [f"{scope}:{artifact_type} {reason_text}"], any(
        artifact["status"] in STOP_STATUSES for artifact in matches
    )


def _registry_policy(registry):
    if not isinstance(registry, dict):
        return set(DEFAULT_ARTIFACT_STATUSES), set(DEFAULT_EVIDENCE_TAGS)

    raw_statuses = registry.get("artifact_statuses", DEFAULT_ARTIFACT_STATUSES)
    raw_tags = registry.get("evidence_tags", DEFAULT_EVIDENCE_TAGS)
    valid_statuses = {
        str(value).strip().lower() for value in _as_list(raw_statuses, "artifact statuses")
    }
    valid_evidence_tags = {
        _normalise_evidence(value)
        for value in _as_list(raw_tags, "evidence tags")
        if _normalise_evidence(value) is not None
    }
    if not valid_statuses:
        raise StageValidationError("stage registry defines no artifact statuses")
    if not valid_evidence_tags:
        raise StageValidationError("stage registry defines no evidence tags")
    return valid_statuses, valid_evidence_tags


def _registry_runtime_modes(registry):
    raw_modes = (
        registry.get("runtime_modes", DEFAULT_RUNTIME_MODES)
        if isinstance(registry, dict)
        else DEFAULT_RUNTIME_MODES
    )
    modes = {
        str(value).strip().lower()
        for value in _as_list(raw_modes, "runtime modes")
        if str(value).strip()
    }
    if not modes:
        raise StageValidationError("stage registry defines no runtime modes")
    return modes


def _utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_optional_project_state(project_root):
    state_path = _state_file_path(project_root, "project.json", required=False)
    if not state_path.exists():
        return None
    state = _load_json(state_path, "state/project.json")
    if not isinstance(state, dict):
        raise StageValidationError(
            "state/project.json must contain a JSON object", code="invalid_state_shape"
        )
    return state


def _load_run_records(project_root, runtime_modes=None, project_run_mode=None):
    runs_path = _state_file_path(project_root, "runs.jsonl", required=False)
    if not runs_path.exists():
        return []
    records = []
    try:
        lines = _read_bytes_safely(runs_path, "state/runs.jsonl").decode("utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise StageValidationError(f"cannot read runs.jsonl: {exc}", code="read_error") from exc
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(
                line,
                object_pairs_hook=_reject_duplicate_pairs,
                parse_constant=_reject_nonfinite_constant,
            )
        except json.JSONDecodeError as exc:
            raise StageValidationError(
                f"invalid JSON in runs.jsonl at line {line_number}: {exc}"
            ) from exc
        except ValueError as exc:
            raise StageValidationError(
                f"invalid JSON in runs.jsonl at line {line_number}: {exc}",
                code="invalid_json",
            ) from exc
        if not isinstance(record, dict):
            raise StageValidationError(
                f"runs.jsonl line {line_number} must contain an object"
            )
        runtime_value = record.get("runtime_mode")
        if not isinstance(runtime_value, str) or not runtime_value.strip():
            raise StageValidationError(
                f"runtime_mode is required in runs.jsonl at line {line_number}",
                code="invalid_runtime_mode",
            )
        runtime_mode = runtime_value.strip().lower()
        if runtime_modes is not None and runtime_mode not in runtime_modes:
            raise StageValidationError(
                f"invalid runtime_mode in runs.jsonl at line {line_number}: {record.get('runtime_mode')}"
            )
        if project_run_mode is not None and runtime_mode != project_run_mode:
            raise StageValidationError(
                "project run_mode does not match runs.jsonl runtime_mode at line "
                f"{line_number}: {runtime_value}",
                code="runtime_mode_mismatch",
            )
        records.append(record)
    return records


def _gate_is_go(gate):
    if not isinstance(gate, dict):
        return False
    return str(gate.get("decision", "")).strip().lower() == "go"


def _gate_human_accepted(gate):
    if not isinstance(gate, dict):
        return False
    return str(gate.get("human_confirmation", "")).strip().lower() == "accepted"


def _human_receipt_matches(gate):
    if not _gate_human_accepted(gate):
        return False
    for field in ("confirmation_id", "confirmed_by", "confirmed_at"):
        if not isinstance(gate.get(field), str) or not gate[field].strip():
            return False
        if gate[field].strip().lower() in PLACEHOLDER_VALUES:
            return False
    try:
        _parse_timestamp(gate["confirmed_at"], "human confirmation confirmed_at")
    except StageValidationError:
        return False
    return True


def _trusted_human_receipt_matches(gate):
    """Validate the shape of an external approval-control-plane binding.

    This still cannot prove the approver's identity offline; it deliberately
    requires enough external-system metadata that a hand-written local JSON
    receipt cannot satisfy a regulated gate.
    """
    if not _human_receipt_matches(gate):
        return False
    for field in TRUSTED_HUMAN_RECEIPT_FIELDS:
        value = gate.get(field)
        if not isinstance(value, str) or not value.strip():
            return False
        if value.strip().lower() in PLACEHOLDER_VALUES:
            return False
    approval_system = gate["approval_system"].strip().lower()
    if approval_system in UNTRUSTED_APPROVAL_SYSTEMS:
        return False
    if not SHA256_RE.fullmatch(gate["evidence_sha256"].strip()):
        return False
    return True


def _stage_statuses(registry):
    raw_statuses = registry.get("stage_statuses", DEFAULT_STAGE_STATUSES) if isinstance(registry, dict) else DEFAULT_STAGE_STATUSES
    statuses = {str(value).strip().lower() for value in _as_list(raw_statuses, "stage statuses")}
    if not statuses:
        raise StageValidationError("stage registry defines no stage statuses")
    return statuses


def _validate_project_state(project_state, requested_stage_id, stages, registry):
    if project_state is None:
        raise StageValidationError("state/project.json is required for stage validation", code="missing_state")
    current_stage = project_state.get("current_stage")
    if not isinstance(current_stage, str) or current_stage.strip().upper() not in stages:
        raise StageValidationError("state/project.json has an invalid current_stage", code="invalid_state")
    if current_stage.strip().upper() != requested_stage_id:
        raise StageValidationError(
            f"requested stage {requested_stage_id} does not match current_stage {current_stage}",
            code="stage_mismatch",
        )
    stage_status = project_state.get("stage_status")
    if not isinstance(stage_status, str) or stage_status.strip().lower() not in _stage_statuses(registry):
        raise StageValidationError(
            f"invalid stage_status in state/project.json: {stage_status}", code="invalid_state"
        )
    primary_route = project_state.get("primary_route")
    legacy_route = project_state.get("route")
    if primary_route is not None and legacy_route is not None:
        normalized_primary = _normalise_route(primary_route)
        normalized_legacy = _normalise_route(legacy_route)
        if normalized_primary != normalized_legacy:
            raise StageValidationError(
                "primary_route and legacy route disagree in state/project.json",
                code="route_conflict",
            )
    route = _normalise_route(primary_route if primary_route is not None else legacy_route)
    if route not in VALID_ROUTES:
        raise StageValidationError(
            f"route must be an explicit known route, not {project_state.get('route')}",
            code="invalid_route",
        )
    overlays = project_state.get("capability_overlays", [])
    if overlays is None:
        overlays = []
    if not isinstance(overlays, list) or not all(isinstance(item, str) and item.strip() for item in overlays):
        raise StageValidationError(
            "capability_overlays in state/project.json must be a string list",
            code="invalid_overlay",
        )
    normalized_overlays = sorted({_normalise_route(item) for item in overlays})
    unknown_overlays = set(normalized_overlays) - VALID_CAPABILITY_OVERLAYS
    if unknown_overlays:
        raise StageValidationError(
            "unknown capability overlay(s): " + ", ".join(sorted(unknown_overlays)),
            code="invalid_overlay",
        )
    context_tags = project_state.get("context_tags", [])
    if context_tags is None:
        context_tags = []
    if not isinstance(context_tags, list) or not all(isinstance(item, str) and item.strip() for item in context_tags):
        raise StageValidationError(
            "context_tags in state/project.json must be a string list",
            code="invalid_context_tag",
        )
    normalized_context_tags = sorted({_normalise_route(item) for item in context_tags})
    unknown_context_tags = set(normalized_context_tags) - VALID_CONTEXT_TAGS
    if unknown_context_tags:
        raise StageValidationError(
            "unknown context tag(s): " + ", ".join(sorted(unknown_context_tags)),
            code="invalid_context_tag",
        )
    profile = str(project_state.get("assurance_profile", DEFAULT_ASSURANCE_PROFILE)).strip().lower()
    if profile not in VALID_ASSURANCE_PROFILES:
        raise StageValidationError(
            f"unknown assurance_profile in state/project.json: {profile}",
            code="invalid_assurance_profile",
        )
    project_id = project_state.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        raise StageValidationError("state/project.json needs a non-empty project_id", code="invalid_state")
    input_version = project_state.get("input_version")
    if not isinstance(input_version, str) or not input_version.strip() or input_version.strip().lower() in PLACEHOLDER_VALUES:
        raise StageValidationError(
            "state/project.json needs a non-placeholder input_version",
            code="invalid_state",
        )
    run_mode = project_state.get("run_mode")
    if not isinstance(run_mode, str) or not run_mode.strip() or run_mode.strip().lower() in PLACEHOLDER_VALUES:
        raise StageValidationError(
            "state/project.json needs a non-placeholder run_mode",
            code="invalid_state",
        )
    for field in ("stage_gates", "stage_history"):
        if field in project_state and not isinstance(project_state[field], dict):
            raise StageValidationError(f"{field} in state/project.json must be an object", code="invalid_state")
    if project_state.get("human_gate_required") is False:
        raise StageValidationError("human_gate_required cannot be false", code="invalid_state")
    return route, stage_status.strip().lower(), project_id.strip()


def _effective_stage_overrides(registry, route, overlays, profile, context_tags=None):
    """Merge legacy route, capability overlays, and profile additions deterministically."""
    if not isinstance(registry, dict):
        return {}
    merged = {}

    def add_config(config, label):
        if config is None:
            return
        if not isinstance(config, dict):
            raise StageValidationError(f"{label} must be an object")
        for stage_id, stage_config in config.items():
            normalized_stage = str(stage_id).strip().upper()
            if not isinstance(stage_config, dict):
                raise StageValidationError(f"{label}/{normalized_stage} must be an object")
            target = merged.setdefault(normalized_stage, {"required_artifacts": [], "input_artifacts": []})
            for field in ("required_artifacts", "required_inputs", "input_artifacts"):
                if field not in stage_config:
                    continue
                target_field = "required_artifacts" if field == "required_artifacts" else "input_artifacts"
                values = stage_config[field]
                if isinstance(values, str):
                    values = [values]
                if not isinstance(values, list):
                    raise StageValidationError(f"{label}/{normalized_stage}/{field} must be a list")
                target[target_field].extend(values)

    route_overrides = registry.get("route_overrides", {})
    if route_overrides is not None and not isinstance(route_overrides, dict):
        raise StageValidationError("route_overrides must be an object")
    add_config(route_overrides.get(route, {}) if isinstance(route_overrides, dict) else {}, f"route override {route}")

    overlay_configs = registry.get("capability_overlays", {})
    if overlay_configs is not None and not isinstance(overlay_configs, dict):
        raise StageValidationError("capability_overlays registry section must be an object")
    for overlay in sorted(overlays):
        config = overlay_configs.get(overlay, {}) if isinstance(overlay_configs, dict) else {}
        add_config(config, f"capability overlay {overlay}")

    profile_configs = registry.get("assurance_profiles", {})
    if profile_configs is not None and not isinstance(profile_configs, dict):
        raise StageValidationError("assurance_profiles registry section must be an object")
    profile_config = profile_configs.get(profile, {}) if isinstance(profile_configs, dict) else {}
    if profile_config and not isinstance(profile_config, dict):
        raise StageValidationError(f"assurance profile {profile} must be an object")
    add_config(profile_config.get("stage_overrides", {}) if isinstance(profile_config, dict) else {}, f"assurance profile {profile}")

    conditional_artifacts = registry.get("conditional_artifacts", {})
    if conditional_artifacts is not None and not isinstance(conditional_artifacts, dict):
        raise StageValidationError("conditional_artifacts must be an object")
    normalized_context_tags = {
        str(item).strip().lower().replace("-", "_")
        for item in (context_tags or [])
        if isinstance(item, str) and item.strip()
    }
    for name, definition in (conditional_artifacts or {}).items():
        if not isinstance(definition, dict):
            raise StageValidationError(f"conditional artifact {name} must be an object")
        when = definition.get("when", {})
        if not isinstance(when, dict):
            raise StageValidationError(f"conditional artifact {name}/when must be an object")
        tag_matches = bool(
            normalized_context_tags.intersection(
                {
                    str(item).strip().lower().replace("-", "_")
                    for item in when.get("context_tags_any", [])
                    if isinstance(item, str) and item.strip()
                }
            )
        )
        profile_matches = profile in {
            str(item).strip().lower()
            for item in when.get("assurance_profiles", [])
            if isinstance(item, str) and item.strip()
        }
        if tag_matches or profile_matches:
            stage_id = str(definition.get("stage_id", "")).strip().upper()
            patch = {"required_artifacts": definition.get("required_artifacts", [])}
            if "input_artifacts" in definition:
                patch["input_artifacts"] = definition.get("input_artifacts", [])
            add_config(
                {stage_id: patch},
                f"conditional artifact {name}",
            )

    for stage_id, config in merged.items():
        for field in ("required_artifacts", "input_artifacts"):
            unique = []
            for item in config[field]:
                key = json.dumps(item, ensure_ascii=False, sort_keys=True) if isinstance(item, dict) else str(item)
                if key not in {json.dumps(existing, ensure_ascii=False, sort_keys=True) if isinstance(existing, dict) else str(existing) for existing in unique}:
                    unique.append(item)
            config[field] = unique
    return merged


def _assurance_profile_config(registry, profile):
    if not isinstance(registry, dict):
        return {}
    profiles = registry.get("assurance_profiles", {})
    if not isinstance(profiles, dict):
        return {}
    config = profiles.get(profile, {})
    return config if isinstance(config, dict) else {}


def _allowed_not_applicable_types(registry, profile, profile_config):
    """Return the explicit N/A artifact allowlist for the active profile.

    Older custom registries that only expose allow_not_applicable retain their
    compatibility behavior.  The shipped registry declares an explicit list,
    so security, UAT, release and rollback artifacts are not globally
    suppressible.
    """
    if profile_config.get("allow_not_applicable") is not True:
        return set()
    if "allow_not_applicable_types" in profile_config:
        raw = profile_config.get("allow_not_applicable_types")
        if not isinstance(raw, list):
            raise StageValidationError(
                f"assurance profile {profile} allow_not_applicable_types must be a list"
            )
        return {_normalise_type(item) for item in raw if isinstance(item, str) and item.strip()}
    return None


def _stage_requires_live_evidence(stage, profile_config):
    if profile_config.get("requires_live_evidence") is not True:
        return False
    live_stages = profile_config.get("live_evidence_stages", [])
    if not isinstance(live_stages, list):
        raise StageValidationError("assurance profile live_evidence_stages must be a list")
    normalized = {str(item).strip().upper() for item in live_stages if str(item).strip()}
    return bool(stage.get("requires_live_evidence") or str(stage.get("id", "")).upper() in normalized)


def _dedupe_requirements(requirements):
    """Deduplicate merged route/overlay requirements by stage and type."""
    result = []
    seen = set()
    for requirement in requirements:
        artifact_type = _normalise_type(requirement.get("type"))
        stage_id = str(requirement.get("stage_id", requirement.get("stageId", ""))).strip().upper()
        key = (stage_id, artifact_type)
        if key in seen:
            continue
        seen.add(key)
        result.append(requirement)
    return result


def _stage_order(stages):
    return {
        stage_id: (
            stages[stage_id].get("sequence", _stage_sort_key(stage_id)[0])
            if isinstance(stages[stage_id], dict)
            else _stage_sort_key(stage_id)[0]
        )
        for stage_id in stages
    }


def _producer_stage_ids(stages):
    producers = {}
    for stage_id, stage in stages.items():
        _, required = _normalise_requirements(stage)
        for requirement in required:
            artifact_type = _normalise_type(requirement["type"])
            producers.setdefault(artifact_type, set()).add(stage_id)
    return producers


def _source_reference_manifest(project_root, source_refs):
    manifest = []
    for reference in sorted(source_refs):
        entry = {
            "ref": reference,
            "kind": "local",
            "exists": False,
            "content_hash": None,
        }
        if _is_external_source_reference(reference):
            entry["kind"] = "external_unverified"
            manifest.append(entry)
            continue
        candidate = _source_reference_path(project_root, reference, "hash")
        try:
            entry["exists"] = True
            entry["content_hash"] = _format_sha256(
                hashlib.sha256(
                    _read_bytes_safely(candidate, f"source reference {reference}")
                ).hexdigest()
            )
        except (OSError, UnicodeError) as exc:
            raise StageValidationError(
                f"cannot hash source reference {reference}: {exc}",
                code="source_hash_error",
            ) from exc
        manifest.append(entry)
    return manifest


def _stage_input_hash(
    stage_id,
    route,
    project_id,
    artifacts,
    stages,
    project_state,
    registry_hash,
    project_root,
):
    order = _stage_order(stages)
    target_order = order[stage_id]
    schema_version = str(project_state.get("schema_version", "")).strip().lower()
    extended_contract = (
        schema_version == "1.1.0"
        or project_state.get("primary_route") is not None
        or project_state.get("capability_overlays") is not None
        or project_state.get("assurance_profile") is not None
    )
    manifest = []
    for artifact in artifacts:
        if order.get(artifact["stage_id"], 999) <= target_order:
            item = {
                "acceptance_result": artifact["acceptance_result"],
                "artifact_id": artifact["artifact_id"],
                "content_hash": artifact["content_hash"],
                "evidence_tag": artifact["evidence_tag"],
                "title": artifact["title"],
                "input_artifacts": artifact["input_artifacts"],
                "metric_claim": artifact["metric_claim"],
                "path": artifact["path"],
                "source_refs": artifact["source_refs"],
                "source_reference_manifest": _source_reference_manifest(
                    project_root, artifact["source_refs"]
                ),
                "stage_id": artifact["stage_id"],
                "status": artifact["status"],
                "type": artifact["type"],
                "version": artifact["version"],
            }
            if extended_contract:
                item.update(
                    {
                        "acceptance": artifact["acceptance"],
                        "covered_requirements": artifact.get("covered_requirements", []),
                        "not_applicable": artifact.get("not_applicable", {}),
                    }
                )
            manifest.append(item)
    payload = {
        "project_id": project_id,
        "route": route,
        "stage_id": stage_id,
        "input_version": project_state.get("input_version"),
        "run_mode": project_state.get("run_mode"),
        "security_scope": project_state.get("security_scope"),
        "registry_hash": registry_hash,
        "artifacts": sorted(manifest, key=lambda item: item["artifact_id"]),
    }
    # Keep the v1 replay fixtures hash-compatible. Once a project opts into
    # the 1.1 route/profile fields, those fields become part of its binding.
    if extended_contract:
        payload.update(
            {
                "primary_route": project_state.get("primary_route", route),
                "capability_overlays": sorted(project_state.get("capability_overlays") or []),
                "assurance_profile": project_state.get("assurance_profile", DEFAULT_ASSURANCE_PROFILE),
            }
        )
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return _format_sha256(digest)


def _gate_matches(
    gate,
    stage_id,
    route,
    project_id,
    input_hash,
    expected_decision="Go",
    *,
    require_trusted_receipt=False,
):
    if not isinstance(gate, dict):
        return False
    if str(gate.get("stage_id", "")).strip().upper() != stage_id:
        return False
    if _normalise_route(gate.get("route")) != route:
        return False
    if str(gate.get("project_id", "")).strip() != project_id:
        return False
    raw_gate_status = gate.get("status", gate.get("gate_status"))
    if raw_gate_status is not None:
        if not isinstance(raw_gate_status, str) or not raw_gate_status.strip():
            return False
        gate_status = raw_gate_status.strip().lower()
        if gate_status not in VALID_GATE_STATUSES:
            return False
        if gate_status not in FINAL_GATE_STATUSES:
            return False
    else:
        gate_status = ""
    try:
        gate_hash = _canonical_sha256(gate.get("input_hash"), f"{stage_id} gate input_hash")
    except StageValidationError:
        return False
    if gate_hash != _canonical_sha256(input_hash, f"{stage_id} current input_hash"):
        return False
    if str(gate.get("candidate_decision", "")).strip().lower() != expected_decision.lower():
        return False
    if str(gate.get("decision", "")).strip().lower() != expected_decision.lower():
        return False
    if require_trusted_receipt:
        return _trusted_human_receipt_matches(gate)
    return _human_receipt_matches(gate)


def _f06s_gate_checks(
    project_root,
    project_state,
    artifacts,
    required,
    runtime_modes,
    route,
    project_id,
    input_hash,
    stages,
    security_review_policy,
    security_review_events,
    require_trusted_receipt=False,
):
    if project_state is None:
        raise StageValidationError(
            "F06S requires project gate state: state/project.json is missing"
        )

    missing = []
    stage_gates = project_state.get("stage_gates", {})
    if not isinstance(stage_gates, dict):
        raise StageValidationError("stage_gates in state/project.json must be an object", code="invalid_state")
    input_version = project_state.get("input_version")
    if not isinstance(input_version, str) or not input_version.strip():
        missing.append("F06S:project input_version")
        input_version = None
    security_scope = project_state.get("security_scope")
    if not isinstance(security_scope, (dict, list)) or not security_scope:
        raise StageValidationError(
            "F06S requires a non-empty security_scope in state/project.json",
            code="invalid_scope_manifest",
        )
    expected_scope_hash = _canonical_scope_hash(security_scope)
    invalidating_events = sorted(
        set(security_review_events)
        & set(security_review_policy["invalidate_on"])
    )
    f06s_gate = stage_gates.get("F06S")
    required_gate_fields = (
        "scope_hash",
        "scope_manifest",
        "check_id",
        "recheck_reason",
        "checked_at",
    )
    if not isinstance(f06s_gate, dict):
        missing.append("F06S:stage gate record")
    else:
        for field in required_gate_fields:
            if field == "scope_manifest":
                valid_scope_value = isinstance(f06s_gate.get(field), (dict, list)) and bool(
                    f06s_gate.get(field)
                )
            else:
                valid_scope_value = isinstance(f06s_gate.get(field), str) and bool(
                    f06s_gate[field].strip()
                )
            if not valid_scope_value:
                raise StageValidationError(f"F06S gate field is invalid: {field}", code="invalid_f06s_gate")
        _canonical_sha256(f06s_gate["scope_hash"], "F06S gate scope_hash")
        if f06s_gate.get("scope_manifest") != security_scope:
            missing.append("F06S:gate scope_manifest does not match current security_scope")
        if _canonical_sha256(f06s_gate["scope_hash"], "F06S gate scope_hash") != _canonical_sha256(
            expected_scope_hash, "F06S expected scope_hash"
        ):
            missing.append("F06S:gate scope_hash does not match canonical security_scope")
        checked_at = _parse_timestamp(f06s_gate["checked_at"], "F06S gate checked_at")
        if "review_due_at" in f06s_gate:
            review_due_at = _parse_timestamp(
                f06s_gate["review_due_at"], "F06S gate review_due_at"
            )
        else:
            review_due_at = None
        try:
            max_review_due_at = checked_at + timedelta(
                days=security_review_policy["max_age_days"]
            )
        except OverflowError as exc:
            raise StageValidationError(
                "security_review_policy.max_age_days is too large",
                code="invalid_security_review_policy",
            ) from exc
        if review_due_at is None:
            review_due_at = max_review_due_at
        elif review_due_at > max_review_due_at:
            raise StageValidationError(
                "F06S gate review_due_at exceeds security_review_policy.max_age_days",
                code="invalid_f06s_gate",
            )
        if input_version is not None and f06s_gate.get("input_version") != input_version:
            missing.append("F06S:gate input_version does not match current project")
        if not _gate_matches(
            f06s_gate,
            "F06S",
            route,
            project_id,
            input_hash,
            require_trusted_receipt=require_trusted_receipt,
        ):
            missing.append("F06S:current human-accepted Go gate does not match current input")

        if datetime.now(timezone.utc) > review_due_at.astimezone(timezone.utc):
            missing.append("F06S:security review expired at review_due_at")
    if invalidating_events:
        missing.append(
            "F06S:security review invalidated by events: "
            + ", ".join(invalidating_events)
        )

    run_records = _load_run_records(
        project_root,
        runtime_modes,
        str(project_state.get("run_mode")).strip().lower(),
    )
    matching_runs = [record for record in run_records if str(record.get("stage_id", "")).strip().upper() == "F06S"]
    valid_recheck = False
    for record in matching_runs if isinstance(f06s_gate, dict) else []:
        if not isinstance(record.get("run_id"), str) or not record["run_id"].strip():
            continue
        record_review_due_at = None
        if "review_due_at" in record:
            record_review_due_at = _parse_timestamp(
                record["review_due_at"], "F06S run review_due_at"
            )
        if (
            str(record.get("candidate_decision", "")).strip().lower() != "go"
            or not _gate_is_go(record)
            or (
                not (
                    _trusted_human_receipt_matches(record)
                    if require_trusted_receipt
                    else _human_receipt_matches(record)
                )
            )
        ):
            continue
        if str(record.get("project_id", "")).strip() != project_id or _normalise_route(record.get("route")) != route:
            continue
        try:
            record_input_hash = _canonical_sha256(record.get("input_hash"), "F06S run input_hash")
            record_scope_hash = _canonical_sha256(record.get("scope_hash"), "F06S run scope_hash")
            _parse_timestamp(record.get("checked_at"), "F06S run checked_at")
        except StageValidationError:
            continue
        if record_input_hash != _canonical_sha256(input_hash, "F06S current input_hash"):
            continue
        if input_version is None or record.get("input_version") != input_version:
            continue
        if record.get("scope_manifest") != security_scope:
            continue
        if record.get("recheck_reason") != f06s_gate.get("recheck_reason"):
            continue
        if not isinstance(record.get("check_id"), str) or not record["check_id"].strip():
            continue
        if record["check_id"].strip() != str(f06s_gate.get("check_id", "")).strip():
            continue
        output_refs = record.get("output_refs")
        if not isinstance(output_refs, list) or record["check_id"].strip() not in output_refs:
            continue
        if any(record.get(field) != f06s_gate.get(field) for field in ("confirmation_id", "confirmed_by", "confirmed_at")):
            continue
        if record_scope_hash != _canonical_sha256(f06s_gate.get("scope_hash"), "F06S gate scope_hash"):
            continue
        if record_scope_hash != _canonical_sha256(expected_scope_hash, "F06S expected scope_hash"):
            continue
        if str(record.get("run_id")).strip() != str(f06s_gate.get("run_id", "")).strip():
            continue
        if project_state.get("last_run_id") != record.get("run_id"):
            continue
        if record.get("checked_at") != f06s_gate.get("checked_at"):
            continue
        if "review_due_at" in f06s_gate:
            if record_review_due_at is None or record_review_due_at != review_due_at:
                continue
        elif record_review_due_at is not None and record_review_due_at != review_due_at:
            continue
        valid_recheck = True
        break
    if not valid_recheck:
        missing.append("F06S:runs.jsonl security recheck record")

    required_types = {_normalise_type(item["type"]) for item in required}
    for artifact in artifacts:
        if artifact["stage_id"] != "F06S" or artifact["type"] not in required_types:
            continue
        if artifact["acceptance_result"] != PASS_ACCEPTANCE_RESULT:
            missing.append(f"F06S:{artifact['type']} acceptance.result=accepted")
        if artifact["evidence_tag"] in {"pending_assumption", "result_claim"}:
            missing.append(f"F06S:{artifact['type']} evidence_tag cannot be {artifact['evidence_tag']}")
    return sorted(set(missing))


def _stage_sort_key(stage_id):
    normalized = str(stage_id).strip().upper()
    if len(normalized) < 3 or normalized[0] != "F":
        return (999, 999, normalized)
    try:
        number = int(normalized[1:3])
    except ValueError:
        return (999, 999, normalized)
    return (number, 1 if normalized.endswith("S") else 0, normalized)


def invalidate_dependents(project_dir, changed_artifact_id):
    project_root = _validate_project_root(project_dir)
    if not isinstance(changed_artifact_id, str) or not changed_artifact_id.strip():
        raise StageValidationError("changed artifact id must not be empty")

    registry_file = _find_registry(project_root)
    registry = _load_json(registry_file, REGISTRY_FILENAME)
    valid_statuses, valid_evidence_tags = _registry_policy(registry)
    stages = _stage_entries(registry)

    artifacts_path = _state_file_path(project_root, "artifacts.json")
    raw_artifacts = _load_json(artifacts_path, "state/artifacts.json")
    if not isinstance(raw_artifacts, list):
        raise StageValidationError("state/artifacts.json must contain an artifact list")
    normalized_artifacts = _normalise_artifacts(
        raw_artifacts,
        valid_statuses,
        valid_evidence_tags,
        project_root,
        set(stages),
    )

    by_id = {}
    for raw, artifact in zip(raw_artifacts, normalized_artifacts):
        by_id[artifact["artifact_id"]] = raw

    root_id = changed_artifact_id.strip()
    if root_id not in by_id:
        raise StageValidationError(f"unknown artifact id: {root_id}")

    project_state_path = _state_file_path(project_root, "project.json", required=False)
    project_state = None
    if project_state_path.exists():
        project_state = _load_json(project_state_path, "state/project.json")
        if not isinstance(project_state, dict):
            raise StageValidationError(
                "state/project.json must contain a JSON object", code="invalid_state_shape"
            )

    children = {}
    for artifact_id, artifact in zip(by_id, normalized_artifacts):
        inputs = artifact["input_artifacts"]
        for input_id in inputs:
            children.setdefault(input_id.strip(), set()).add(artifact_id)

    stale_ids = []
    queue = list(sorted(children.get(root_id, set())))
    seen = set()
    while queue:
        artifact_id = queue.pop(0)
        if artifact_id in seen:
            continue
        seen.add(artifact_id)
        artifact = by_id[artifact_id]
        if str(artifact.get("status", "")).strip().lower() != "archived":
            artifact["status"] = "stale"
            artifact["stale_from"] = root_id
            artifact["stale_at"] = _utc_now()
            stale_ids.append(artifact_id)
        queue.extend(sorted(children.get(artifact_id, set())))

    _write_text_safely(
        artifacts_path,
        json.dumps(raw_artifacts, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        "state/artifacts.json",
    )

    if project_state is not None:
        stale_stages = sorted(
            {
                str(by_id[artifact_id].get("stage_id", "")).strip().upper()
                for artifact_id in stale_ids
                if str(by_id[artifact_id].get("stage_id", "")).strip()
            },
            key=_stage_sort_key,
        )
        if stale_stages:
            project_state["current_stage"] = stale_stages[0]
            project_state["stage_status"] = "in_progress"
        project_state["updated_at"] = _utc_now()
        _write_text_safely(
            project_state_path,
            json.dumps(project_state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            "state/project.json",
        )
    return {
        "changed_artifact_id": root_id,
        "decision": "Iterate" if stale_ids else "Go",
        "stale_artifacts": sorted(stale_ids),
    }


def validate_stage(project_dir, stage_id, registry_path=None):
    project_root = _validate_project_root(project_dir)
    if not isinstance(stage_id, str) or not stage_id.strip():
        raise StageValidationError("stage id must not be empty")

    registry_file = _find_registry(project_root, registry_path)
    registry = _load_json(registry_file, REGISTRY_FILENAME)
    try:
        registry_hash = _format_sha256(
            hashlib.sha256(_read_bytes_safely(registry_file, REGISTRY_FILENAME)).hexdigest()
        )
    except (OSError, UnicodeError) as exc:
        raise StageValidationError(
            f"cannot hash {REGISTRY_FILENAME}: {exc}", code="registry_hash_error"
        ) from exc
    valid_statuses, valid_evidence_tags = _registry_policy(registry)
    runtime_modes = _registry_runtime_modes(registry)
    pass_statuses = valid_statuses & PASS_STATUS_CANDIDATES
    if not pass_statuses:
        raise StageValidationError("stage registry defines no passing artifact status")
    stages = _stage_entries(registry)
    normalized_stage_id = stage_id.strip().upper()
    if normalized_stage_id not in stages:
        raise StageValidationError(f"unknown stage: {stage_id}")
    stage = stages[normalized_stage_id]
    project_state = _load_optional_project_state(project_root)
    if project_state is None and normalized_stage_id == "F06S":
        raise StageValidationError(
            "F06S requires project gate state: state/project.json is missing",
            code="missing_state",
        )
    route, stage_status, project_id = _validate_project_state(
        project_state, normalized_stage_id, stages, registry
    )
    if isinstance(project_state, dict) and project_state.get("run_mode") is not None:
        project_run_mode = str(project_state.get("run_mode")).strip().lower()
        if project_run_mode not in runtime_modes:
            raise StageValidationError(
                f"invalid run_mode in state/project.json: {project_state.get('run_mode')}"
            )
        _load_run_records(project_root, runtime_modes, project_run_mode)
    inputs, required = _normalise_requirements(stage)
    overlays = sorted(
        {
            _normalise_route(item)
            for item in (project_state.get("capability_overlays", []) if isinstance(project_state, dict) else [])
        }
    )
    profile = str(
        project_state.get("assurance_profile", DEFAULT_ASSURANCE_PROFILE)
        if isinstance(project_state, dict)
        else DEFAULT_ASSURANCE_PROFILE
    ).strip().lower()
    context_tags = sorted(
        {
            _normalise_route(item)
            for item in (project_state.get("context_tags", []) if isinstance(project_state, dict) else [])
        }
    )
    effective_overrides = _effective_stage_overrides(registry, route, overlays, profile, context_tags)
    stage_override = effective_overrides.get(normalized_stage_id, {})
    if isinstance(stage_override, dict):
        route_inputs, route_required = _normalise_requirements(stage_override)
        inputs.extend(route_inputs)
        required.extend(route_required)
    profile_config = _assurance_profile_config(registry, profile)
    allowed_not_applicable_types = _allowed_not_applicable_types(
        registry, profile, profile_config
    )
    if allowed_not_applicable_types is None:
        required = [dict(item, allow_not_applicable=True) for item in required]
    elif allowed_not_applicable_types:
        required = [
            dict(
                item,
                allow_not_applicable=(
                    item.get("allow_not_applicable") is True
                    or _normalise_type(item.get("type")) in allowed_not_applicable_types
                ),
            )
            for item in required
        ]
    inputs = _dedupe_requirements(inputs)
    required = _dedupe_requirements(required)
    stage_tags = _allowed_tags(stage, valid_evidence_tags)
    producer_stage_ids = _producer_stage_ids(stages)

    artifacts_file = _state_file_path(project_root, "artifacts.json")
    artifacts = _normalise_artifacts(
        _load_json(artifacts_file, "state/artifacts.json"),
        valid_statuses,
        valid_evidence_tags,
        project_root,
        set(stages),
    )
    computed_input_hash = _stage_input_hash(
        normalized_stage_id,
        route,
        project_id,
        artifacts,
        stages,
        project_state,
        registry_hash,
        project_root,
    )
    state_input_hash = project_state.get("input_hash")
    if state_input_hash is not None:
        canonical_state_hash = _canonical_sha256(
            state_input_hash, "state/project.json input_hash"
        )
        canonical_computed_hash = _canonical_sha256(
            computed_input_hash, "computed current input_hash"
        )
        if canonical_state_hash != canonical_computed_hash:
            raise StageValidationError(
                "state/project.json input_hash does not match current artifact inputs",
                code="stale_input_hash",
            )
    input_hash = computed_input_hash

    missing = []
    hard_stop = False
    dependencies = _as_list(_first(stage, ("depends_on", "dependencies"), []), "stage dependencies")
    stage_gates = project_state.get("stage_gates", {})
    stage_history = project_state.get("stage_history", {})
    for dependency in dependencies:
        dependency_id = str(dependency).strip().upper()
        if dependency_id not in stages:
            raise StageValidationError(f"unknown dependency stage: {dependency_id}")
        gate = stage_gates.get(dependency_id) or stage_history.get(dependency_id)
        dependency_hash = _stage_input_hash(
            dependency_id,
            route,
            project_id,
            artifacts,
            stages,
            project_state,
            registry_hash,
            project_root,
        )
        if not _gate_matches(
            gate,
            dependency_id,
            route,
            project_id,
            dependency_hash,
            require_trusted_receipt=profile_config.get("require_trusted_human_receipt") is True,
        ):
            missing.append(f"dependency:{dependency_id} human-accepted Go gate does not match current input")

    for requirement in inputs:
        current_missing, current_stop = _check_requirement(
            requirement,
            "input",
            artifacts,
            stage,
            normalized_stage_id,
            stage_tags,
            valid_statuses,
            pass_statuses,
            valid_evidence_tags,
            producer_stage_ids,
        )
        missing.extend(current_missing)
        hard_stop = hard_stop or current_stop
    for requirement in required:
        current_missing, current_stop = _check_requirement(
            requirement,
            "required",
            artifacts,
            stage,
            normalized_stage_id,
            stage_tags,
            valid_statuses,
            pass_statuses,
            valid_evidence_tags,
            producer_stage_ids,
        )
        missing.extend(current_missing)
        hard_stop = hard_stop or current_stop

    if normalized_stage_id == "F06S":
        security_review_policy = _security_review_policy(
            registry, project_state, stage
        )
        security_review_events = _security_review_events(project_state)
        missing.extend(
            _f06s_gate_checks(
                project_root,
                project_state,
                artifacts,
                required,
                runtime_modes,
                route,
                project_id,
                input_hash,
                stages,
                security_review_policy,
                security_review_events,
                require_trusted_receipt=profile_config.get("require_trusted_human_receipt") is True,
            )
        )

    if stage_status not in ADVANCE_STAGE_STATUSES:
        missing.append(f"stage_status={stage_status} cannot advance this stage")

    requested_decision = _first(stage, ("outcome", "decision", "on_success"))
    requested_decision = (
        requested_decision.strip().title()
        if isinstance(requested_decision, str)
        else None
    )
    if requested_decision not in {"Go", "Iterate", "Stop", "Archive"}:
        requested_decision = None

    live_evidence_required = _stage_requires_live_evidence(stage, profile_config)
    project_run_mode = str(project_state.get("run_mode", "")).strip().lower()
    if live_evidence_required and project_run_mode != "production_verified":
        missing.append(
            f"{normalized_stage_id}: requires run_mode=production_verified for live evidence"
        )
        hard_stop = True

    if requested_decision == "Stop" or hard_stop:
        candidate_decision = "Stop"
    elif missing:
        candidate_decision = "Iterate"
    elif requested_decision in {"Archive", "Iterate"}:
        candidate_decision = requested_decision
    elif bool(stage.get("archive")):
        candidate_decision = "Archive"
    else:
        candidate_decision = "Go"

    human_gate_valid = False
    human_receipt_shape_valid = False
    if candidate_decision in {"Go", "Archive"}:
        current_gate = stage_gates.get(normalized_stage_id)
        human_receipt_shape_valid = _human_receipt_matches(current_gate)
        human_gate_valid = _gate_matches(
            current_gate,
            normalized_stage_id,
            route,
            project_id,
            input_hash,
            expected_decision=candidate_decision,
            require_trusted_receipt=profile_config.get("require_trusted_human_receipt") is True,
        )
        if not human_gate_valid:
            missing.append(
                f"stage:{normalized_stage_id} human_confirmation=accepted with current input_hash"
            )
            if (
                profile_config.get("require_trusted_human_receipt") is True
                and human_receipt_shape_valid
            ):
                missing.append(
                    f"stage:{normalized_stage_id} trusted external human approval binding is missing"
                )

    missing = sorted(set(missing))
    if candidate_decision == "Stop":
        decision = "Stop"
    elif candidate_decision in {"Go", "Archive"} and human_gate_valid:
        decision = candidate_decision
    else:
        decision = "Iterate"

    return {
        "candidate_decision": candidate_decision,
        "decision": decision,
        "human_gate_valid": human_gate_valid,
        "human_receipt_shape_valid": human_receipt_shape_valid,
        "input_hash": input_hash,
        "input_artifacts": sorted({_normalise_type(item["type"]) for item in inputs}),
        "missing": missing,
        "required_artifacts": sorted(
            {_normalise_type(item["type"]) for item in required}
        ),
        "route": route,
        "primary_route": route,
        "capability_overlays": overlays,
        "assurance_profile": profile,
        "stage_id": normalized_stage_id,
        "stage_status": stage_status,
    }


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("stage_id", nargs="?")
    parser.add_argument("--registry", dest="registry_path")
    parser.add_argument("--invalidate-from", dest="invalidate_from")
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.invalidate_from:
            result = invalidate_dependents(args.project_dir, args.invalidate_from)
        elif not args.stage_id:
            raise StageValidationError("stage id is required unless --invalidate-from is used")
        else:
            result = validate_stage(args.project_dir, args.stage_id, args.registry_path)
    except Exception as exc:
        error_code = getattr(exc, "code", "unexpected_validation_error")
        print(
            json.dumps(
                {"error": str(exc), "error_code": error_code},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
