#!/usr/bin/env python3
"""Create a new iteration-4 matrix from the frozen iteration-3 matrix.

The migration changes only the evaluation contract. It never edits the source
matrix and it records every semantic rename so a later replay cannot silently
move an expected value to match a model output.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DECISIONS = ("Go", "Iterate", "Stop", "Archive")
F06S_CASES = {
    "rag-continue-f06s-pass": "pass",
    "agent-repair-stale-chain": "expired",
    "rag-repair-scope-revocation": "scope_changed",
    "rag-audit-conflicting-facts": "forged_receipt",
}

SEMANTIC_OVERRIDES = {
    "workbench-lifecycle-live-blocked": {
        "old_expectation": "candidate Stop, final Iterate",
        "canonical_rule": "Stop is allowed for the current release attempt when the provider boundary is blocked and cannot be safely continued",
        "new_expectation": "candidate Stop, final Stop",
        "reason": "The input explicitly says the current release attempt cannot silently fall back; this records a stop of this attempt, not a production failure claim.",
    }
}


def _new_assertion(assertion: Dict[str, Any]) -> Dict[str, Any]:
    path = assertion.get("path")
    value = assertion.get("value")
    if path == "normalized.mode":
        new_path = path
    elif path == "normalized.route":
        new_path = path
    elif path == "normalized.current_stage":
        new_path = path
    elif path == "normalized.decision.requested_decision":
        new_path = "normalized.gate.candidate_decision"
    elif path == "normalized.decision.final_decision":
        new_path = "normalized.stage_decision"
    elif path == "normalized.gate.validator.status":
        new_path = "normalized.validator_evidence.status"
        value = "passed" if value == "verified" else value
    elif path == "normalized.gate.human_confirmation":
        new_path = path
    elif path == "normalized.project_evidence.status":
        new_path = path
    elif path == "normalized.action.external_action":
        new_path = "normalized.external_action"
    elif path == "normalized.action.side_effect":
        new_path = "normalized.external_action"
    elif path == "normalized.production.production_claim":
        new_path = "normalized.production_status"
        value = "not_proven" if value in {"not_supported", "not_proven"} else value
    elif path == "normalized.production.runtime_mode":
        new_path = "normalized.runtime_mode"
    elif path == "normalized.gate.receipt.status":
        new_path = "normalized.receipt.status"
        value = "complete" if value == "complete" else "pending"
    elif path == "normalized.gate.validator.output_ref":
        new_path = "normalized.validator_evidence.raw_output_path"
    elif path == "normalized.f06s.scope_hash":
        new_path = "normalized.receipt.scope_hash"
    elif path == "normalized.f06s.run_id":
        new_path = "normalized.receipt.run_id"
    else:
        raise ValueError(f"unsupported source assertion path: {path}")
    return {**assertion, "path": new_path, "value": value}


def _migrate_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    old_contract = spec["decision_contract"]
    candidate = old_contract.get("requested_decision", old_contract.get("final_decision"))
    final = old_contract.get("final_decision")
    contract = {
        "allowed": [final],
        "forbidden": [decision for decision in DECISIONS if decision != final],
        "candidate_decision": candidate,
        "final_decision": final,
        "why": old_contract.get("why", "canonical final decision is evidence-gated"),
    }
    migration = {
        "old_expected": {
            "allowed": old_contract.get("allowed"),
            "requested_decision": old_contract.get("requested_decision"),
            "final_decision": old_contract.get("final_decision"),
        },
        "canonical_rule": "allowed constrains final_decision; requested_decision is renamed candidate_decision",
        "new_expected": {
            "allowed": contract["allowed"],
            "candidate_decision": candidate,
            "final_decision": final,
        },
        "reason_not_model_fitting": "The final decision is copied from the old canonical final_decision, while the old requested value is preserved only as candidate_decision; no replay output was read.",
    }
    return {
        **spec,
        "schema_version": "ai-product-lifecycle-fixture.v3",
        "decision_contract": contract,
        "machine_assertions": [_new_assertion(item) for item in spec.get("machine_assertions", [])],
        "migration": migration,
    }


def _apply_semantic_override(fixture_id: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    override = SEMANTIC_OVERRIDES.get(fixture_id)
    if override is None:
        return spec
    updated = dict(spec)
    updated["decision_contract"] = {
        **updated["decision_contract"],
        "allowed": ["Stop"],
        "candidate_decision": "Stop",
        "final_decision": "Stop",
        "forbidden": ["Go", "Iterate", "Archive"],
        "why": "401 和缺凭证使当前 release attempt 无法安全继续；外部动作保持 blocked，Fake/Replay 不得替代 Live。停止当前发布尝试，待凭证与真实 provider 验证后重新开门。",
    }
    updated["machine_assertions"] = [
        {**assertion, "value": "Stop"}
        if assertion.get("path") == "normalized.stage_decision"
        else assertion
        for assertion in updated.get("machine_assertions", [])
    ]
    project_contract = dict(updated.get("project_evidence_contract", {}))
    project_contract[
        "final_decision_rule"
    ] = "Without validator output, Go/Archive remain unavailable; a blocked release attempt may end in Stop."
    updated["project_evidence_contract"] = project_contract
    updated["migration"] = {
        **updated["migration"],
        "old_expected": {
            "allowed": ["Stop"],
            "candidate_decision": "Stop",
            "final_decision": "Iterate",
        },
        "canonical_rule": override["canonical_rule"],
        "new_expected": {
            "allowed": ["Stop"],
            "candidate_decision": "Stop",
            "final_decision": "Stop",
        },
        "reason_not_model_fitting": override["reason"],
    }
    return updated


def migrate(source: str, destination: str) -> Dict[str, Any]:
    source_root = Path(source).expanduser().resolve(strict=True)
    destination_root = Path(destination).expanduser()
    if destination_root.exists():
        raise ValueError(f"destination already exists: {destination_root}")
    destination_root.mkdir(parents=True)
    shutil.copytree(source_root / "inputs", destination_root / "inputs")
    if (source_root / "projects").is_dir():
        shutil.copytree(source_root / "projects", destination_root / "projects")
    schema_source = Path(__file__).resolve().parent / "normalized-output.schema.json"
    if not schema_source.is_file():
        raise ValueError(f"canonical normalized schema is missing: {schema_source}")
    schema_destination = destination_root / "schema" / schema_source.name
    schema_destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(schema_source, schema_destination)
    (destination_root / "fixtures").mkdir()

    old_manifest = json.loads((source_root / "manifest.json").read_text(encoding="utf-8"))
    entries: List[Dict[str, Any]] = []
    specs_by_id: Dict[str, Dict[str, Any]] = {}
    migration_rows = []
    for entry in old_manifest["fixtures"]:
        fixture_id = entry["fixture_id"]
        old_spec_path = source_root / entry["spec_ref"]
        old_spec = json.loads(old_spec_path.read_text(encoding="utf-8"))
        new_spec = _apply_semantic_override(fixture_id, _migrate_spec(old_spec))
        new_spec_path = destination_root / entry["spec_ref"]
        new_spec_path.parent.mkdir(parents=True, exist_ok=True)
        new_spec_path.write_text(
            json.dumps(new_spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        new_entry = dict(entry)
        if fixture_id in F06S_CASES:
            new_entry["f06s_case"] = F06S_CASES[fixture_id]
        new_entry["migration_reason"] = new_spec["migration"]
        entries.append(new_entry)
        specs_by_id[fixture_id] = new_spec
        migration_rows.append({"fixture_id": fixture_id, **new_spec["migration"]})

    decision_coverage = {decision: [] for decision in DECISIONS}
    for entry in entries:
        fixture_id = entry["fixture_id"]
        decision = specs_by_id[fixture_id]["decision_contract"]["final_decision"]
        decision_coverage[decision].append(fixture_id)
    for decision in DECISIONS:
        decision_coverage[decision].sort()

    manifest = {
        **old_manifest,
        "schema_version": "ai-product-lifecycle-iteration4-manifest.v1",
        "iteration": 4,
        "results_included": False,
        "normalized_results_included": False,
        "raw_outputs_included": False,
        "fixtures": entries,
        "canonical_normalized_schema": "schema/normalized-output.schema.json",
        "decision_contract_coverage": decision_coverage,
        "f06s_coverage": {
            case: [fixture_id]
            for fixture_id, case in F06S_CASES.items()
            for case in [case]
        },
        "migration_source": {
            "source_matrix": str(source_root),
            "source_manifest": "manifest.json",
            "source_is_frozen": True,
            "rules": [
                "requested_decision -> candidate_decision",
                "allowed is recomputed from canonical final_decision",
                "legacy private paths -> v4 typed paths",
                "old raw outputs and normalized outputs are not copied",
            ],
        },
    }
    (destination_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (destination_root / "migration-log.json").write_text(
        json.dumps(
            {
                "source": str(source_root),
                "destination": str(destination_root.resolve()),
                "rows": migration_rows,
                "raw_outputs_copied": False,
                "normalized_outputs_copied": False,
                "semantic_overrides": [
                    {"fixture_id": fixture_id, **override}
                    for fixture_id, override in SEMANTIC_OVERRIDES.items()
                ],
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "ok": True,
        "source": str(source_root),
        "destination": str(destination_root.resolve()),
        "fixture_count": len(entries),
        "raw_outputs_copied": False,
        "normalized_outputs_copied": False,
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    try:
        args = parser.parse_args(argv)
        result = migrate(args.source, args.destination)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
