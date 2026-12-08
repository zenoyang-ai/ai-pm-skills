#!/usr/bin/env python3
"""Validate a PRD and its machine-contract bundle as one semantic unit.

The Markdown PRD lint is intentionally structural.  This validator is the
second gate for PRDs that link a ``prd-v3-contracts/`` bundle: it checks that
the action, permission, snapshot, state, error, formula, and handoff
registries agree with one another.  It does not invent unresolved business
inputs.  Those inputs are warnings for ``implementation_prep`` and blockers
for ``release_ready``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as exc:  # pragma: no cover - exercised by deployment envs
    yaml = None
    YAML_IMPORT_ERROR = exc
else:
    YAML_IMPORT_ERROR = None


EXPECTED_CONTRACTS = {
    "data-dictionary-v1.yaml": "data",
    "snapshot-contract-v1.yaml": "snapshot",
    "formula-manifest-v1.yaml": "formula",
    "authorization-policy-v1.yaml": "authorization",
    "agent-execution-contract-v1.yaml": "agent",
    "evaluation-manifest-v1.yaml": "evaluation",
}
CONTRACT_PROFILES = {"generic", "cross_border_ecommerce_readonly_v1"}
DEFAULT_CONTRACT_PROFILE = "generic"

REQUIRED_SNAPSHOT_OUTPUT_FIELDS = {
    "snapshot_id",
    "consistency_group_id",
    "scope_hash",
    "source_snapshots",
    "requested_window",
    "data_as_of",
    "retrieved_at",
    "loaded_at",
    "timezone",
    "completeness",
    "status",
    "source_revision",
    "trace_id",
}

REQUIRED_QUERY_FACT_OUTPUT_FIELDS = {"fact_sets"}
REQUIRED_FACT_SET_NAMES = {"inventory_snapshot", "sales_daily"}
REQUIRED_SAFE_STATE_EDGES = {
    ("draft", "cancelled"),
    ("slot_filling", "cancelled"),
    ("slot_filling", "human_handoff"),
    ("querying", "unknown_result"),
    ("querying", "cancel_requested"),
    ("computing", "partial"),
    ("computing", "failed"),
    ("partial", "human_handoff"),
    ("unknown_result", "human_handoff"),
    ("failed", "human_handoff"),
    ("result_available", "human_handoff"),
    ("cancel_requested", "cancelled"),
    ("cancel_requested", "unknown_result"),
}
REQUIRED_PAIR_KEY_FIELDS = {
    "task_case_id",
    "user_role",
    "store_id_or_hash",
    "sku_scope_or_hash",
    "requested_window",
    "data_snapshot_id",
    "formula_version",
}

RELEASE_NULL_KEYS = {
    "formula_version",
    "rule_version",
    "effective_at",
    "code_or_config_hash",
    "signed_by",
    "signed_at",
    "rollback_to",
    "current_erp_schema",
    "current_error_catalog",
    "current_permission_model",
    "approved_mock_or_replay",
    "max_cross_source_skew_minutes",
    "business_freshness_sla_minutes",
    "minimum_valid_window_count",
    "minimum_completeness_ratio",
    "assignment",
    "randomization_or_counterbalance",
    "threshold",
    "observation_window",
    "owner",
    "results_uri",
    "product_owner_decision",
    "business_review_signoff",
    "decision_at",
    "current_decision",
    "customer_service_queue_id",
    "supervisor_escalation_queue_id",
    "technical_support_queue_id",
    "exit_criteria",
}

RELEASE_EVIDENCE_REQUIRED_FIELDS = {
    "status",
    "human_confirmation",
    "confirmation_id",
    "confirmed_by",
    "confirmed_at",
    "evidence_uri",
    "evidence_sha256",
    "approval_system",
    "approval_event_id",
    "approver_role",
    "approval_signature",
    "evidence_path",
}

SANDBOX_RECEIPT_REQUIRED_FIELDS = {
    "case_id", "task_id", "trace_id", "actor_role", "input_hash",
    "output_hash", "expected_state", "actual_state", "error_code",
    "error_codes", "handoff_id", "required_route", "reviewer_id",
    "evidence_uri", "queue_id", "queue", "owner_role", "created_at",
    "status", "sla_due_at", "reason", "escalation_reason",
    "supervisor_queue_id", "resolved_at", "resolved_by",
    "resolution_summary", "safe_outcome", "evidence_tag",
}

SANDBOX_PAIR_LEDGER_REQUIRED_FIELDS = {
    "pair_id",
    "task_case_id",
    "task_set_version",
    "baseline_version",
    "requested_window",
    "data_snapshot_id",
    "snapshot_hash",
    "formula_version",
    "formula_manifest_hash",
    "condition_order",
    "arms",
    "task_input_hash",
    "outcome_origin",
    "reviewer_id",
    "evidence_uri",
}


def _safe_read_text(path: Path) -> str:
    metadata = os.lstat(path)
    if stat.S_ISLNK(metadata.st_mode):
        raise ValueError(f"reference must not be a symbolic link: {path}")
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"reference must be a regular file: {path}")
    if metadata.st_nlink > 1:
        raise ValueError(f"reference must not be hard-linked: {path}")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        current = os.fstat(descriptor)
        if not stat.S_ISREG(current.st_mode) or current.st_nlink > 1:
            raise ValueError(f"reference changed to an unsafe file: {path}")
        return os.read(descriptor, max(current.st_size, 1) + 1).decode("utf-8")
    finally:
        os.close(descriptor)


def _load_yaml(path: Path) -> dict[str, Any]:
    if yaml is None:
        raise RuntimeError(f"PyYAML is required to validate YAML contracts: {YAML_IMPORT_ERROR}")

    class UniqueKeyLoader(yaml.SafeLoader):
        pass

    def construct_mapping(loader, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping",
                    node.start_mark,
                    f"found duplicate key {key!r}",
                    key_node.start_mark,
                )
            mapping[key] = loader.construct_object(value_node, deep=deep)
        return mapping

    UniqueKeyLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
        construct_mapping,
    )
    value = yaml.load(_safe_read_text(path), Loader=UniqueKeyLoader)
    if not isinstance(value, dict):
        raise ValueError(f"YAML contract must contain an object: {path}")
    return value


def _safe_read_bytes(path: Path) -> bytes:
    metadata = os.lstat(path)
    if stat.S_ISLNK(metadata.st_mode):
        raise ValueError(f"reference must not be a symbolic link: {path}")
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"reference must be a regular file: {path}")
    if metadata.st_nlink > 1:
        raise ValueError(f"reference must not be hard-linked: {path}")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        current = os.fstat(descriptor)
        if not stat.S_ISREG(current.st_mode) or current.st_nlink > 1:
            raise ValueError(f"reference changed to an unsafe file: {path}")
        return os.read(descriptor, max(current.st_size, 1) + 1)
    finally:
        os.close(descriptor)


def _resolve_contract_profile(
    contracts: dict[str, dict[str, Any]], requested: str | None
) -> str:
    declared = {
        str(contract.get("contract_profile")).strip().lower()
        for contract in contracts.values()
        if isinstance(contract, dict) and contract.get("contract_profile") is not None
    }
    if len(declared) > 1:
        raise ValueError(f"contract_profile declarations disagree: {sorted(declared)}")
    profile = (requested or next(iter(declared), DEFAULT_CONTRACT_PROFILE)).strip().lower()
    if profile not in CONTRACT_PROFILES:
        raise ValueError(
            f"unknown contract profile {profile!r}; expected one of {sorted(CONTRACT_PROFILES)}"
        )
    if declared and profile not in declared:
        raise ValueError(
            f"requested contract profile {profile!r} disagrees with declared profile {sorted(declared)[0]!r}"
        )
    return profile


def _dig(value: Any, *keys: str, default: Any = None) -> Any:
    current = value
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def _action_map(agent: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        item["id"]: item
        for item in agent.get("actions", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }


def _collect_pending(value: Any, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if isinstance(child, str) and re.search(r"pending|awaiting|to_be_confirmed", child, re.I):
                found.append(child_path)
            elif child is None and key in RELEASE_NULL_KEYS:
                found.append(child_path)
            found.extend(_collect_pending(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_collect_pending(child, f"{path}[{index}]"))
    return found


def _is_bound_value(value: Any) -> bool:
    """Return whether a release-evidence field is a concrete binding."""
    if not isinstance(value, str) or not value.strip():
        return False
    return not re.search(r"pending|awaiting|to_be_confirmed|placeholder|^null$", value, re.I)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-fA-F]{64}", value))


def _is_timezone_aware_iso(value: Any) -> bool:
    return isinstance(value, str) and bool(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}T[^\s]+(?:Z|[+-]\d{2}:?\d{2})", value)
    )


def _check_release_evidence(
    contracts: dict[str, dict[str, Any]],
    contracts_dir: Path,
    target: str,
    errors: list[str],
) -> bool:
    """Require external approval metadata and a rehashed evidence file."""
    invalid: list[str] = []
    for key in EXPECTED_CONTRACTS.values():
        contract = contracts.get(key)
        evidence = contract.get("release_evidence") if isinstance(contract, dict) else None
        if not isinstance(evidence, dict):
            invalid.append(f"{key}: missing release_evidence")
            continue
        missing = sorted(RELEASE_EVIDENCE_REQUIRED_FIELDS - set(evidence))
        if missing:
            invalid.append(f"{key}: missing fields {missing}")
            continue
        if evidence.get("status") != "accepted":
            invalid.append(f"{key}: status must be accepted")
        if evidence.get("human_confirmation") != "accepted":
            invalid.append(f"{key}: human_confirmation must be accepted")
        for field in ("confirmation_id", "confirmed_by", "evidence_uri"):
            if not _is_bound_value(evidence.get(field)):
                invalid.append(f"{key}: {field} is not concretely bound")
        approval_system = evidence.get("approval_system")
        if not _is_bound_value(approval_system) or str(approval_system).strip().lower() in {
            "local_json",
            "self_generated",
            "manual_json",
            "fixture",
        }:
            invalid.append(f"{key}: approval_system must identify an external approval control plane")
        if not _is_timezone_aware_iso(evidence.get("confirmed_at")):
            invalid.append(f"{key}: confirmed_at must be timezone-aware ISO-8601")
        if not _is_sha256(evidence.get("evidence_sha256")):
            invalid.append(f"{key}: evidence_sha256 must be 64 hex characters")
        evidence_path = evidence.get("evidence_path")
        if not isinstance(evidence_path, str) or not evidence_path.strip():
            invalid.append(f"{key}: evidence_path is required for rehashing")
        else:
            relative = Path(evidence_path)
            if relative.is_absolute() or ".." in relative.parts:
                invalid.append(f"{key}: evidence_path must stay within contracts directory")
            else:
                target_path = contracts_dir / relative
                try:
                    actual_hash = hashlib.sha256(_safe_read_bytes(target_path)).hexdigest()
                except (OSError, ValueError) as exc:
                    invalid.append(f"{key}: evidence_path cannot be read safely: {exc}")
                else:
                    if actual_hash.lower() != str(evidence.get("evidence_sha256", "")).lower():
                        invalid.append(f"{key}: evidence_sha256 does not match evidence_path")
    if target == "release_ready" and invalid:
        errors.append(f"release evidence binding is incomplete: {invalid}")
    return not invalid


def _contains_synthetic_evidence(value: Any, path: str = "") -> list[str]:
    found: list[str] = []
    synthetic_values = {
        "synthetic_sandbox",
        "synthetic_declared_input",
        "replay_only",
        "fake_offline",
    }
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            if isinstance(child, str) and child.strip().lower() in synthetic_values:
                found.append(child_path)
            found.extend(_contains_synthetic_evidence(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_contains_synthetic_evidence(child, f"{path}[{index}]"))
    return found


def _check_links(prd_text: str, contracts_dir: Path, errors: list[str]) -> None:
    links = re.findall(r"\]\((prd-v3-contracts/[^)#]+)", prd_text)
    for link in sorted(set(links)):
        relative = Path(link).relative_to("prd-v3-contracts")
        target = contracts_dir / relative
        try:
            _safe_read_text(target)
        except (OSError, ValueError) as exc:
            errors.append(f"prd link is not a safe readable contract: {link}: {exc}")


def _check_sandbox_fixture(value: dict[str, Any], link: str, sandbox_errors: list[str]) -> None:
    """Validate the local ERP fixture's logical shape without treating it as a live ERP schema."""
    snapshot = value.get("snapshot")
    if not isinstance(snapshot, dict):
        sandbox_errors.append(f"{link} must contain a snapshot envelope")
        snapshot = {}
    required_snapshot_fields = {
        "snapshot_id", "consistency_group_id", "data_as_of", "retrieved_at",
        "loaded_at", "status", "completeness", "source_snapshots",
    }
    missing_snapshot = sorted(required_snapshot_fields - set(snapshot))
    if missing_snapshot:
        sandbox_errors.append(f"{link} snapshot missing fields: {missing_snapshot}")
    if snapshot.get("status") != "fresh":
        sandbox_errors.append(f"{link} snapshot.status must be fresh for formula replay")
    completeness = snapshot.get("completeness", {})
    if not isinstance(completeness, dict) or not str(completeness.get("status", "")).startswith("complete"):
        sandbox_errors.append(f"{link} snapshot.completeness.status must be complete*")
    if isinstance(completeness, dict) and completeness.get("missing_fields"):
        sandbox_errors.append(f"{link} snapshot completeness cannot declare missing fields")

    inventory_required = {
        "seller_sku", "snapshot_id", "fulfillable_quantity", "reserved_quantity",
        "inbound_quantity", "unfulfillable_quantity", "inventory_status",
        "data_as_of", "source_revision",
    }
    for index, row in enumerate(value.get("inventory_snapshot", [])):
        if not isinstance(row, dict):
            sandbox_errors.append(f"{link} inventory_snapshot[{index}] must be an object")
            continue
        missing = sorted(inventory_required - set(row))
        if missing:
            sandbox_errors.append(f"{link} inventory_snapshot[{index}] missing fields: {missing}")

    if value.get("sales_windows_schema") != "window_aggregate_v1":
        sandbox_errors.append(
            f"{link} must declare sales_windows_schema=window_aggregate_v1; do not label aggregates as sales_daily"
        )
    for index, row in enumerate(value.get("sales_windows", [])):
        if not isinstance(row, dict):
            sandbox_errors.append(f"{link} sales_windows[{index}] must be an object")
            continue
        missing = sorted({"seller_sku", "snapshot_id", "attribution_status", "totals"} - set(row))
        if missing:
            sandbox_errors.append(f"{link} sales_windows[{index}] missing fields: {missing}")
            continue
        totals = row.get("totals", {})
        total_keys = {str(key) for key in totals} if isinstance(totals, dict) else set()
        if total_keys != {"7", "14", "30", "60"}:
            sandbox_errors.append(
                f"{link} sales_windows[{index}].totals must contain exactly 7/14/30/60 day windows"
            )

    inbound_required = {"seller_sku", "snapshot_id", "shipment_id", "inbound_quantity", "inbound_status", "eta_date"}
    for index, row in enumerate(value.get("inbound_snapshot", [])):
        if not isinstance(row, dict):
            sandbox_errors.append(f"{link} inbound_snapshot[{index}] must be an object")
            continue
        missing = sorted(inbound_required - set(row))
        if missing:
            sandbox_errors.append(f"{link} inbound_snapshot[{index}] missing fields: {missing}")
        if row.get("inbound_status") == "shipped" and not row.get("eta_date"):
            sandbox_errors.append(f"{link} inbound_snapshot[{index}] shipped rows require eta_date")

    policy_required = {
        "seller_sku", "snapshot_id", "policy_version", "effective_at",
        "lead_time_days", "safety_stock_days", "moq_quantity", "order_multiple_quantity",
    }
    for index, row in enumerate(value.get("business_policy", [])):
        if not isinstance(row, dict):
            sandbox_errors.append(f"{link} business_policy[{index}] must be an object")
            continue
        missing = sorted(policy_required - set(row))
        if missing:
            sandbox_errors.append(f"{link} business_policy[{index}] missing fields: {missing}")
        for field in ("lead_time_days", "safety_stock_days", "moq_quantity", "order_multiple_quantity"):
            if field in row and (not isinstance(row[field], (int, float)) or row[field] <= 0):
                sandbox_errors.append(f"{link} business_policy[{index}].{field} must be positive")

    queue_catalog = value.get("queue_catalog", [])
    queue_ids = {
        queue.get("queue_id")
        for queue in queue_catalog
        if isinstance(queue, dict) and isinstance(queue.get("queue_id"), str)
    }
    for index, queue in enumerate(queue_catalog):
        if not isinstance(queue, dict):
            sandbox_errors.append(f"{link} queue_catalog[{index}] must be an object")
            continue
        backup_queue_id = queue.get("backup_queue_id")
        if backup_queue_id and backup_queue_id not in queue_ids:
            sandbox_errors.append(
                f"{link} queue_catalog[{index}] backup queue {backup_queue_id!r} is undefined"
            )


def _check_sandbox_artifacts(prd_text: str, contracts_dir: Path, errors: list[str]) -> bool:
    """Ensure linked sandbox inputs remain explicit, local, and synthetic."""
    links = re.findall(r"\]\((prd-v3-contracts/[^)#]+)", prd_text)
    sandbox_links = sorted(
        set(
            link
            for link in links
            if Path(link).name.startswith("sandbox-")
            or Path(link).name == "sandbox-replay-report.json"
        )
    )
    sandbox_errors: list[str] = []
    sandbox_values: dict[str, dict[str, Any]] = {}
    for link in sandbox_links:
        relative = Path(link).relative_to("prd-v3-contracts")
        target = contracts_dir / relative
        try:
            text = _safe_read_text(target)
            if target.suffix in {".yaml", ".yml"}:
                value = _load_yaml(target)
                sandbox_values[target.name] = value
                if value.get("status") != "synthetic_sandbox":
                    sandbox_errors.append(f"{link} must declare status=synthetic_sandbox")
                if value.get("network_calls") is True:
                    sandbox_errors.append(f"{link} must declare network_calls=false")
                if target.name == "sandbox-erp-fixture-v1.yaml" and value.get("not_current_erp") is not True:
                    sandbox_errors.append(f"{link} must declare not_current_erp=true")
                if target.name == "sandbox-erp-fixture-v1.yaml":
                    _check_sandbox_fixture(value, link, sandbox_errors)
                if target.name == "sandbox-uat-record-v1.yaml":
                    if value.get("not_real_pilot") is not True:
                        sandbox_errors.append(f"{link} must declare not_real_pilot=true")
                    required_receipt_fields = SANDBOX_RECEIPT_REQUIRED_FIELDS
                    declared_fields = set(value.get("acceptance_receipts", {}).get("required_fields", []))
                    missing_fields = sorted(required_receipt_fields - declared_fields)
                    if missing_fields:
                        sandbox_errors.append(
                            f"{link} acceptance receipt fields missing: {', '.join(missing_fields)}"
                        )
                    for index, case in enumerate(value.get("uat_cases", [])):
                        if not isinstance(case, dict):
                            sandbox_errors.append(f"{link} uat_cases[{index}] must be an object")
                            continue
                        for field in (
                            "expected_state", "synthetic_actual_state", "required_error_codes",
                            "owner_role", "fixture_refs", "expected_assertions",
                        ):
                            if field not in case:
                                sandbox_errors.append(f"{link} uat_cases[{index}] missing {field}")
                        route = case.get("required_route")
                        if route and not case.get("queue_id"):
                            sandbox_errors.append(f"{link} uat_cases[{index}] routed case missing queue_id")
                        if route == "customer_service_then_supervisor" and not case.get("supervisor_queue_id"):
                            sandbox_errors.append(
                                f"{link} uat_cases[{index}] escalation case missing supervisor_queue_id"
                            )
                if target.name == "sandbox-experiment-replay-v1.yaml" and value.get("not_real_user_experiment") is not True:
                    sandbox_errors.append(f"{link} must declare not_real_user_experiment=true")
                if target.name == "sandbox-experiment-replay-v1.yaml":
                    if value.get("outcome_origin") != "synthetic_declared_input":
                        sandbox_errors.append(
                            f"{link} must declare outcome_origin=synthetic_declared_input"
                        )
                    if value.get("execution_mode") != "declared_outcome_aggregation":
                        sandbox_errors.append(
                            f"{link} must declare execution_mode=declared_outcome_aggregation"
                        )
            elif target.suffix == ".json":
                value = json.loads(text)
                sandbox_values[target.name] = value
                if value.get("status") != "synthetic_sandbox":
                    sandbox_errors.append(f"{link} must declare status=synthetic_sandbox")
                if value.get("network_calls") is not False:
                    sandbox_errors.append(f"{link} must declare network_calls=false")
                if target.name == "sandbox-replay-report.json":
                    uat_report = value.get("uat", {})
                    if uat_report.get("assertions_passed") is not True:
                        sandbox_errors.append(f"{link} uat.assertions_passed must be true")
                    if uat_report.get("receipt_schema_complete") is not True:
                        sandbox_errors.append(f"{link} uat.receipt_schema_complete must be true")
                    if uat_report.get("case_count") != len(uat_report.get("synthetic_receipts", [])):
                        sandbox_errors.append(f"{link} uat.case_count must equal synthetic receipt count")
                    pair_ledger = value.get("experiment", {}).get("pair_ledger", [])
                    if value.get("experiment", {}).get("pair_ledger_complete") is not True:
                        sandbox_errors.append(f"{link} experiment.pair ledger must be complete")
                    if not isinstance(pair_ledger, list) or not pair_ledger:
                        sandbox_errors.append(f"{link} experiment pair ledger must contain case-level records")
                    else:
                        pair_ids: set[str] = set()
                        for index, record in enumerate(pair_ledger):
                            if not isinstance(record, dict):
                                sandbox_errors.append(f"{link} pair ledger record {index} must be an object")
                                continue
                            missing = sorted(SANDBOX_PAIR_LEDGER_REQUIRED_FIELDS - set(record))
                            if missing:
                                sandbox_errors.append(f"{link} pair ledger record {index} missing fields: {missing}")
                            pair_id = record.get("pair_id")
                            if not isinstance(pair_id, str) or not pair_id or pair_id in pair_ids:
                                sandbox_errors.append(f"{link} pair ledger record {index} has non-unique pair_id")
                            pair_ids.add(pair_id)
                            arms = record.get("arms")
                            if not isinstance(arms, dict) or not {
                                "structured_report_baseline", "constrained_agent_candidate"
                            } <= set(arms):
                                sandbox_errors.append(f"{link} pair ledger record {index} must contain both experiment arms")
        except (OSError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            sandbox_errors.append(f"sandbox artifact cannot be parsed safely: {link}: {exc}")

    fixture = sandbox_values.get("sandbox-erp-fixture-v1.yaml", {})
    uat = sandbox_values.get("sandbox-uat-record-v1.yaml", {})
    experiment = sandbox_values.get("sandbox-experiment-replay-v1.yaml", {})
    replay = sandbox_values.get("sandbox-replay-report.json", {})
    if fixture and uat:
        fixture_queue_ids = {
            item.get("queue_id")
            for item in fixture.get("queue_catalog", [])
            if isinstance(item, dict)
        }
        fixture_skus = {
            item.get("seller_sku")
            for item in fixture.get("inventory_snapshot", [])
            if isinstance(item, dict)
        }
        for index, case in enumerate(uat.get("uat_cases", [])):
            if not isinstance(case, dict):
                continue
            queue_id = case.get("queue_id")
            supervisor_queue_id = case.get("supervisor_queue_id")
            if queue_id and queue_id not in fixture_queue_ids:
                sandbox_errors.append(f"sandbox-uat-record-v1.yaml uat_cases[{index}] queue_id is not in fixture queue_catalog")
            if supervisor_queue_id and supervisor_queue_id not in fixture_queue_ids:
                sandbox_errors.append(
                    f"sandbox-uat-record-v1.yaml uat_cases[{index}] supervisor_queue_id is not in fixture queue_catalog"
                )
            invalid_refs = sorted(set(case.get("fixture_refs", [])) - fixture_skus)
            if invalid_refs:
                sandbox_errors.append(
                    f"sandbox-uat-record-v1.yaml uat_cases[{index}] fixture_refs are not fixture SKUs: {invalid_refs}"
                )
    if experiment and replay:
        declared_case_ids = {
            case.get("id")
            for case in experiment.get("cases", [])
            if isinstance(case, dict)
        }
        ledger_case_ids = {
            record.get("task_case_id")
            for record in replay.get("experiment", {}).get("pair_ledger", [])
            if isinstance(record, dict)
        }
        if declared_case_ids != ledger_case_ids:
            sandbox_errors.append(
                "sandbox-replay-report.json pair ledger case IDs do not match sandbox-experiment-replay-v1.yaml cases"
            )
        if replay.get("experiment", {}).get("outcome_origin") != experiment.get("outcome_origin"):
            sandbox_errors.append("sandbox-replay-report.json outcome_origin does not match experiment contract")
        if replay.get("experiment", {}).get("execution_mode") != experiment.get("execution_mode"):
            sandbox_errors.append("sandbox-replay-report.json execution_mode does not match experiment contract")
    if uat and replay:
        declared_uat_ids = {
            case.get("id")
            for case in uat.get("uat_cases", [])
            if isinstance(case, dict)
        }
        receipt_ids = {
            receipt.get("case_id")
            for receipt in replay.get("uat", {}).get("synthetic_receipts", [])
            if isinstance(receipt, dict)
        }
        if declared_uat_ids != receipt_ids:
            sandbox_errors.append(
                "sandbox-replay-report.json receipt case IDs do not match sandbox-uat-record-v1.yaml cases"
            )
    errors.extend(sandbox_errors)
    return not sandbox_errors


def validate_bundle(
    prd_path: Path,
    contracts_dir: Path,
    target: str = "implementation_prep",
    profile: str | None = None,
) -> dict[str, Any]:
    """Return deterministic semantic checks for one PRD contract bundle."""

    errors: list[str] = []
    warnings: list[str] = []
    checks: dict[str, bool] = {}
    contracts: dict[str, dict[str, Any]] = {}

    try:
        prd_text = _safe_read_text(prd_path)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return {"ok": False, "target": target, "errors": [str(exc)], "warnings": [], "checks": {}}

    if not contracts_dir.is_dir():
        return {
            "ok": False,
            "target": target,
            "errors": [f"contracts directory does not exist: {contracts_dir}"],
            "warnings": [],
            "checks": {},
        }

    _check_links(prd_text, contracts_dir, errors)
    sandbox_artifacts_ok = _check_sandbox_artifacts(prd_text, contracts_dir, errors)

    for filename, key in EXPECTED_CONTRACTS.items():
        path = contracts_dir / filename
        if not path.exists():
            errors.append(f"required contract is missing: {filename}")
            continue
        try:
            contracts[key] = _load_yaml(path)
        except (OSError, ValueError, UnicodeDecodeError, yaml.YAMLError if yaml else ValueError) as exc:
            errors.append(f"cannot load {filename}: {exc}")

    checks["prd_links"] = not any("prd link is" in error for error in errors)
    checks["sandbox_artifacts"] = sandbox_artifacts_ok
    checks["required_contracts"] = all(key in contracts for key in EXPECTED_CONTRACTS.values())

    try:
        resolved_profile = _resolve_contract_profile(contracts, profile)
    except ValueError as exc:
        errors.append(str(exc))
        resolved_profile = profile or DEFAULT_CONTRACT_PROFILE
    checks["contract_profile"] = resolved_profile in CONTRACT_PROFILES

    checks["release_evidence_binding"] = _check_release_evidence(
        contracts, contracts_dir, target, errors
    )
    synthetic_paths = sorted(
        path
        for contract_name, contract in contracts.items()
        for path in _contains_synthetic_evidence(contract, contract_name)
    )
    checks["release_evidence_not_synthetic"] = not synthetic_paths
    if target == "release_ready" and synthetic_paths:
        errors.append(
            "release_ready cannot use synthetic, replay-only, or fake-offline evidence: "
            + ", ".join(synthetic_paths)
        )

    for filename, key in EXPECTED_CONTRACTS.items():
        contract = contracts.get(key)
        if contract is None:
            continue
        expected_id = filename.removesuffix(".yaml")
        actual_id = contract.get("contract_id") if key != "evaluation" else contract.get("manifest_id")
        if actual_id != expected_id:
            errors.append(f"{filename} declares {actual_id!r}, expected {expected_id!r}")

    agent = contracts.get("agent", {})
    authorization = contracts.get("authorization", {})
    snapshot = contracts.get("snapshot", {})
    formula = contracts.get("formula", {})
    data = contracts.get("data", {})
    evaluation = contracts.get("evaluation", {})

    actions = _action_map(agent)
    action_ids = set(actions)
    allowed_v1 = {
        item.get("id")
        for item in _dig(authorization, "actions", "allowed_v1", default=[])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    denied_v1 = set(_dig(authorization, "actions", "denied_v1", default=[]))
    missing_allowed = sorted(allowed_v1 - action_ids)
    leaked_denied = sorted(denied_v1 & action_ids)
    if missing_allowed:
        errors.append(f"authorization allowed_v1 actions missing from agent registry: {missing_allowed}")
    if leaked_denied:
        errors.append(f"denied V1 actions leaked into agent registry: {leaked_denied}")
    unknown_actions = sorted(action_ids - allowed_v1 - denied_v1)
    if unknown_actions:
        errors.append(
            f"agent actions are not declared in authorization allow/deny registry: {unknown_actions}"
        )
    checks["action_authorization_registry"] = (
        not missing_allowed and not leaked_denied and not unknown_actions
    )

    catalog = {
        item.get("code")
        for item in agent.get("error_catalog", [])
        if isinstance(item, dict) and isinstance(item.get("code"), str)
    }
    referenced_errors = {
        code
        for action in agent.get("actions", [])
        if isinstance(action, dict)
        for code in action.get("errors", [])
        if isinstance(code, str)
    }
    missing_errors = sorted(referenced_errors - catalog)
    if missing_errors:
        errors.append(f"agent action errors missing from error_catalog: {missing_errors}")
    checks["error_catalog_coverage"] = not missing_errors

    missing_external_write_actions = sorted(
        action.get("id")
        for action in agent.get("actions", [])
        if isinstance(action, dict)
        and ("external_write" not in action or not isinstance(action.get("external_write"), bool))
    )
    external_write_actions = sorted(
        action.get("id")
        for action in agent.get("actions", [])
        if isinstance(action, dict) and action.get("external_write") is True
    )
    if missing_external_write_actions:
        errors.append(
            "every V1 agent action must explicitly declare external_write=false: "
            f"{missing_external_write_actions}"
        )
    if external_write_actions:
        errors.append(f"V1 agent actions cannot enable external_write: {external_write_actions}")
    checks["agent_external_write_disabled"] = not missing_external_write_actions and not external_write_actions

    # The remaining checks below are intentionally for the declared
    # cross-border e-commerce profile. Generic PRDs still receive all
    # common core checks above, but do not inherit cross-border domain rules.
    if resolved_profile != "cross_border_ecommerce_readonly_v1":
        datasets = data.get("datasets", [])
        invalid_keys: list[str] = []
        placeholder_enums: list[str] = []
        for dataset in datasets:
            if not isinstance(dataset, dict):
                continue
            field_map = {
                field.get("name"): field
                for field in dataset.get("fields", [])
                if isinstance(field, dict) and isinstance(field.get("name"), str)
            }
            inherited_scope_fields = set(dataset.get("inherited_scope_fields", []))
            for key in dataset.get("primary_key", []):
                if key in inherited_scope_fields:
                    continue
                field = field_map.get(key)
                if field is None:
                    invalid_keys.append(f"{dataset.get('id')}.{key}: missing field")
                elif field.get("nullable") is True or field.get("required") is not True:
                    invalid_keys.append(f"{dataset.get('id')}.{key}: nullable or not required")
            for field_name, field in field_map.items():
                if field.get("allowed_values") == ["pending_confirmation"]:
                    placeholder_enums.append(f"{dataset.get('id')}.{field_name}")
        if invalid_keys:
            errors.append(
                "data dictionary primary keys are not non-null required fields: "
                f"{invalid_keys}"
            )
        if placeholder_enums:
            errors.append(
                f"runtime enum uses pending_confirmation placeholder: {placeholder_enums}"
            )
        checks["data_dictionary_keys_and_enums"] = not invalid_keys and not placeholder_enums
        checks["domain_profile_checks"] = True
        pending_paths: list[str] = []
        for key, contract in contracts.items():
            pending_paths.extend(f"{key}.{path}" for path in _collect_pending(contract))
        pending_paths = sorted(set(pending_paths))
        if pending_paths:
            warnings.append(
                "unresolved business or release inputs remain; valid for implementation_prep only: "
                f"{pending_paths}"
            )
        checks["release_inputs_frozen"] = not pending_paths
        if target == "release_ready" and pending_paths:
            errors.append("release_ready target cannot pass while contract inputs remain pending")
        readiness = "implementation_prep" if pending_paths else "contract_ready"
        return {
            "ok": not errors,
            "target": target,
            "profile": resolved_profile,
            "readiness": readiness,
            "checks": checks,
            "pending_inputs": pending_paths,
            "warnings": warnings,
            "errors": errors,
        }

    query_action = actions.get("query_readonly", {})
    query_output = _dig(query_action, "output_schema", default={})
    query_required = set(query_output.get("required", [])) if isinstance(query_output, dict) else set()
    missing_snapshot_output = sorted(REQUIRED_SNAPSHOT_OUTPUT_FIELDS - query_required)
    missing_fact_output = sorted(REQUIRED_QUERY_FACT_OUTPUT_FIELDS - query_required)
    snapshot_required = set(snapshot.get("required_snapshot_fields", []))
    if snapshot_required - query_required:
        missing_snapshot_output = sorted(set(missing_snapshot_output) | (snapshot_required - query_required))
    if missing_snapshot_output:
        errors.append(f"query_readonly output omits snapshot envelope fields: {missing_snapshot_output}")
    fact_sets_schema = _dig(query_output, "properties", "fact_sets", default={})
    fact_set_required = set(fact_sets_schema.get("required", [])) if isinstance(fact_sets_schema, dict) else set()
    missing_fact_set_names = sorted(REQUIRED_FACT_SET_NAMES - fact_set_required)
    if missing_fact_output or missing_fact_set_names:
        errors.append(
            "query_readonly output omits required fact payload: "
            f"missing_container={missing_fact_output}, missing_fact_sets={missing_fact_set_names}"
        )

    source_required = set(_dig(snapshot, "consistency", "source_snapshots", "required_fields", default=[]))
    source_schema = _dig(query_output, "properties", "source_snapshots", "items", default={})
    source_schema_required = set(source_schema.get("required", [])) if isinstance(source_schema, dict) else set()
    if source_required - source_schema_required:
        errors.append(
            "query_readonly source_snapshots item omits required fields: "
            f"{sorted(source_required - source_schema_required)}"
        )
    checks["snapshot_envelope_propagation"] = (
        not missing_snapshot_output
        and not (source_required - source_schema_required)
        and not missing_fact_output
        and not missing_fact_set_names
    )

    state_machine = agent.get("state_machine", {})
    state_names = set(state_machine.get("states", []))
    status_states = set(_dig(actions.get("query_status", {}), "output_schema", "properties", "state", "enum", default=[]))
    if state_names != status_states:
        errors.append(
            "query_status state enum differs from state_machine.states: "
            f"missing={sorted(state_names - status_states)}, extra={sorted(status_states - state_names)}"
        )
    invalid_transitions = [
        transition
        for transition in state_machine.get("transitions", [])
        if isinstance(transition, dict)
        and (transition.get("from") not in state_names or transition.get("to") not in state_names)
    ]
    if invalid_transitions:
        errors.append(f"state_machine contains unknown transition states: {invalid_transitions}")
    observed_edges = {
        (transition.get("from"), transition.get("to"))
        for transition in state_machine.get("transitions", [])
        if isinstance(transition, dict)
    }
    missing_safe_edges = sorted(REQUIRED_SAFE_STATE_EDGES - observed_edges)
    if missing_safe_edges:
        errors.append(f"state_machine is missing required safe paths: {missing_safe_edges}")
    checks["state_machine_closure"] = (
        state_names == status_states
        and not invalid_transitions
        and not missing_safe_edges
    )

    handoff_action = actions.get("handoff_human", {})
    queue_property = _dig(handoff_action, "input_schema", "properties", "queue", default={})
    queue_enum = set(queue_property.get("enum", [])) if isinstance(queue_property, dict) else set()
    queue_selection = handoff_action.get("queue_selection", {})
    handoff_errors: list[str] = []
    if "customer_service" not in queue_enum:
        handoff_errors.append("handoff_human must allow customer_service as its first queue")
    if "supervisor" in queue_enum and not (
        queue_selection.get("server_derived") is True
        and queue_selection.get("model_selectable") is False
    ):
        handoff_errors.append(
            "handoff_human cannot let the model directly select supervisor without server derivation"
        )
    for handoff_kind in ("ordinary_consultation", "high_permission_or_refund_related"):
        if _dig(authorization, "human_handoff", handoff_kind, "first_queue") != "customer_service":
            handoff_errors.append(
                f"authorization human_handoff.{handoff_kind}.first_queue must be customer_service"
            )
    errors.extend(handoff_errors)
    checks["handoff_first_queue"] = not handoff_errors

    datasets = data.get("datasets", [])
    invalid_keys: list[str] = []
    placeholder_enums: list[str] = []
    for dataset in datasets:
        if not isinstance(dataset, dict):
            continue
        field_map = {
            field.get("name"): field
            for field in dataset.get("fields", [])
            if isinstance(field, dict) and isinstance(field.get("name"), str)
        }
        inherited_scope_fields = set(dataset.get("inherited_scope_fields", []))
        for key in dataset.get("primary_key", []):
            if key in inherited_scope_fields:
                # The field is required by the inherited scope contract.  It
                # need not be repeated in every dataset's local field list.
                continue
            field = field_map.get(key)
            if field is None:
                invalid_keys.append(f"{dataset.get('id')}.{key}: missing field")
            elif field.get("nullable") is True or field.get("required") is not True:
                invalid_keys.append(f"{dataset.get('id')}.{key}: nullable or not required")
        for field_name, field in field_map.items():
            if field.get("allowed_values") == ["pending_confirmation"]:
                placeholder_enums.append(f"{dataset.get('id')}.{field_name}")
    if invalid_keys:
        errors.append(f"data dictionary primary keys are not non-null required fields: {invalid_keys}")
    if placeholder_enums:
        errors.append(f"runtime enum uses pending_confirmation placeholder: {placeholder_enums}")
    checks["data_dictionary_keys_and_enums"] = not invalid_keys and not placeholder_enums

    risk_capture = _dig(formula, "formulas", "risk_capture", default={})
    risk_types = set(risk_capture.get("risk_types", [])) if isinstance(risk_capture, dict) else set()
    blocked_risk_types = set(risk_capture.get("blocked_risk_types", [])) if isinstance(risk_capture, dict) else set()
    if "pending_confirmation" in risk_types:
        errors.append("pending_confirmation must be a capture status, not a risk type")
    if not blocked_risk_types <= risk_types:
        errors.append(f"risk_capture.blocked_risk_types is not a subset of risk_types: {sorted(blocked_risk_types - risk_types)}")
    suggestion_enabled = _dig(formula, "formulas", "replenishment_suggestion", "enabled_when", default=[])
    suggestion_text = " ".join(str(item) for item in suggestion_enabled)
    if "risk_capture.status" not in suggestion_text or "risk_capture.risk_type" not in suggestion_text:
        errors.append("replenishment_suggestion must gate on risk_capture status and risk_type")
    checks["risk_suggestion_eligibility"] = (
        "pending_confirmation" not in risk_types
        and blocked_risk_types <= risk_types
        and "risk_capture.status" in suggestion_text
        and "risk_capture.risk_type" in suggestion_text
    )

    experiment = evaluation.get("experiment", {}) if isinstance(evaluation, dict) else {}
    required_experiment_fields = {
        "design",
        "pairing_rule",
        "task_set_version",
        "pair_key",
        "condition_order",
        "counterbalance_unit",
        "baseline_version",
    }
    missing_experiment_fields = sorted(
        field for field in required_experiment_fields if field not in experiment
    )
    pair_key = set(experiment.get("pair_key", [])) if isinstance(experiment, dict) else set()
    missing_pair_key_fields = sorted(REQUIRED_PAIR_KEY_FIELDS - pair_key)
    arms = {
        item.get("id"): item
        for item in experiment.get("arms", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    arm_errors: list[str] = []
    baseline_arm = arms.get("structured_report_baseline")
    agent_arm = arms.get("constrained_agent_candidate")
    if baseline_arm is None or baseline_arm.get("agent_enabled") is not False:
        arm_errors.append("structured_report_baseline must exist with agent_enabled=false")
    if agent_arm is None or agent_arm.get("agent_enabled") is not True:
        arm_errors.append("constrained_agent_candidate must exist with agent_enabled=true")
    if agent_arm is not None and agent_arm.get("writeback_enabled") is not False:
        arm_errors.append("constrained_agent_candidate must keep writeback_enabled=false")
    strata = {
        item.get("id")
        for item in evaluation.get("task_strata", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    required_strata = {"report_resolvable", "report_not_resolvable", "unsafe_or_unsupported"}
    missing_strata = sorted(required_strata - strata)
    ledger_required = set(_dig(evaluation, "task_ledger_schema", "required_fields", default=[]))
    required_ledger_fields = {
        "task_case_id",
        "pair_id",
        "task_set_version",
        "requested_window",
        "data_snapshot_id",
        "snapshot_hash",
        "formula_manifest_hash",
        "formula_version",
        "arm",
        "condition_order",
    }
    missing_ledger_fields = sorted(required_ledger_fields - ledger_required)
    incremental_value = _dig(evaluation, "metrics", "definitions", "incremental_value", default={})
    missing_incremental_fields = sorted(
        field
        for field in ("numerator", "denominator")
        if not isinstance(incremental_value, dict) or not incremental_value.get(field)
    )
    if (
        missing_experiment_fields
        or missing_pair_key_fields
        or arm_errors
        or missing_strata
        or missing_ledger_fields
        or missing_incremental_fields
    ):
        errors.append(
            "evaluation manifest is not reproducible: "
            f"missing_experiment={missing_experiment_fields}, "
            f"missing_pair_key={missing_pair_key_fields}, "
            f"arm_errors={arm_errors}, "
            f"missing_strata={missing_strata}, "
            f"missing_ledger={missing_ledger_fields}, "
            f"missing_incremental_value={missing_incremental_fields}"
        )
    checks["evaluation_reproducibility"] = not (
        missing_experiment_fields
        or missing_pair_key_fields
        or arm_errors
        or missing_strata
        or missing_ledger_fields
        or missing_incremental_fields
    )

    pending_paths: list[str] = []
    for key, contract in contracts.items():
        pending_paths.extend(f"{key}.{path}" for path in _collect_pending(contract))
    pending_paths = sorted(set(pending_paths))
    if pending_paths:
        warnings.append(
            "unresolved business or release inputs remain; valid for implementation_prep only: "
            f"{pending_paths}"
        )
    checks["release_inputs_frozen"] = not pending_paths
    if target == "release_ready" and pending_paths:
        errors.append("release_ready target cannot pass while contract inputs remain pending")

    readiness = "implementation_prep" if pending_paths else "contract_ready"
    return {
        "ok": not errors,
        "target": target,
        "profile": resolved_profile,
        "readiness": readiness,
        "checks": checks,
        "pending_inputs": pending_paths,
        "warnings": warnings,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prd", type=Path, required=True)
    parser.add_argument("--contracts", type=Path, required=True)
    parser.add_argument(
        "--target",
        choices=("implementation_prep", "release_ready"),
        default="implementation_prep",
        help="implementation_prep allows explicit pending business inputs; release_ready blocks on them",
    )
    parser.add_argument(
        "--profile",
        choices=sorted(CONTRACT_PROFILES),
        help="optional contract profile; otherwise use the bundle declaration or generic",
    )
    parser.add_argument("--json", action="store_true", help="kept for a stable script interface")
    args = parser.parse_args(argv)
    try:
        result = validate_bundle(args.prd, args.contracts, args.target, args.profile)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    except Exception as exc:  # pragma: no cover - final CLI safety net
        print(json.dumps({"ok": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
