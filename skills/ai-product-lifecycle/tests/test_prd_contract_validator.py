import importlib.util
import tempfile
import unittest
from pathlib import Path

import yaml


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
VALIDATOR_PATH = SCRIPTS_DIR / "validate_prd_contracts.py"
SPEC = importlib.util.spec_from_file_location("validate_prd_contracts_under_test", VALIDATOR_PATH)
VALIDATOR = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(VALIDATOR)


class PrdContractValidatorTests(unittest.TestCase):
    def write_bundle(
        self,
        root: Path,
        *,
        contract_profile: str = "cross_border_ecommerce_readonly_v1",
    ) -> tuple[Path, Path]:
        prd = root / "prd.md"
        contracts = root / "prd-v3-contracts"
        contracts.mkdir()
        links = "\n".join(
            f"[{filename}](prd-v3-contracts/{filename})"
            for filename in VALIDATOR.EXPECTED_CONTRACTS
        )
        prd.write_text(links, encoding="utf-8")

        fields = [
            {"name": "tenant_id", "required": True, "nullable": False},
            {"name": "scope_id", "required": True, "nullable": False},
        ]
        self.write_yaml(
            contracts / "data-dictionary-v1.yaml",
            {
                "contract_id": "data-dictionary-v1",
                "contract_profile": contract_profile,
                "datasets": [{"id": "scope", "primary_key": ["tenant_id", "scope_id"], "fields": fields}],
            },
        )
        self.write_yaml(
            contracts / "snapshot-contract-v1.yaml",
            {
                "contract_id": "snapshot-contract-v1",
                "required_snapshot_fields": sorted(VALIDATOR.REQUIRED_SNAPSHOT_OUTPUT_FIELDS),
                "consistency": {"source_snapshots": {"required_fields": [
                    "source_name", "source_snapshot_id", "source_revision", "data_as_of", "retrieved_at", "status"
                ]}},
            },
        )
        self.write_yaml(
            contracts / "formula-manifest-v1.yaml",
            {
                "contract_id": "formula-manifest-v1",
                "formulas": {
                    "risk_capture": {
                        "risk_types": ["stockout", "data_quality"],
                        "blocked_risk_types": ["data_quality"],
                    },
                    "replenishment_suggestion": {
                        "enabled_when": [
                            "risk_capture.status == captured",
                            "risk_capture.risk_type is in risk_capture.eligible_for_replenishment",
                        ]
                    },
                },
            },
        )
        self.write_yaml(
            contracts / "authorization-policy-v1.yaml",
            {
                "contract_id": "authorization-policy-v1",
                "actions": {
                    "allowed_v1": [{"id": action} for action in [
                        "query_readonly", "query_status", "handoff_human"
                    ]],
                    "denied_v1": ["refund_execute"],
                },
                "human_handoff": {
                    "ordinary_consultation": {"first_queue": "customer_service"},
                    "high_permission_or_refund_related": {"first_queue": "customer_service"},
                },
            },
        )
        state_names = [
            "draft", "slot_filling", "querying", "computing", "partial",
            "result_available", "failed", "unknown_result", "reconciling",
            "cancel_requested", "cancelled", "human_handoff",
        ]
        source_required = [
            "source_name", "source_snapshot_id", "source_revision", "data_as_of", "retrieved_at", "status"
        ]
        output_required = sorted(VALIDATOR.REQUIRED_SNAPSHOT_OUTPUT_FIELDS | {"task_id", "fact_sets"})
        self.write_yaml(
            contracts / "agent-execution-contract-v1.yaml",
            {
                "contract_id": "agent-execution-contract-v1",
                "actions": [
                    {
                        "id": "query_readonly",
                        "external_write": False,
                        "output_schema": {
                            "required": output_required,
                            "properties": {
                                "source_snapshots": {"items": {"required": source_required}},
                                "fact_sets": {"required": ["inventory_snapshot", "sales_daily"]},
                            },
                        },
                        "errors": ["ERR_QUERY"],
                    },
                    {"id": "query_status", "external_write": False, "output_schema": {"properties": {"state": {"enum": state_names}}}, "errors": ["ERR_STATUS"]},
                    {
                        "id": "handoff_human",
                        "external_write": False,
                        "input_schema": {"properties": {"queue": {"enum": ["customer_service"]}}},
                        "queue_selection": {"server_derived": True, "model_selectable": False},
                        "errors": ["ERR_HANDOFF"],
                    },
                ],
                "state_machine": {
                    "states": state_names,
                    "transitions": [
                        {"from": "draft", "to": "cancelled"},
                        {"from": "slot_filling", "to": "cancelled"},
                        {"from": "slot_filling", "to": "human_handoff"},
                        {"from": "querying", "to": "unknown_result"},
                        {"from": "querying", "to": "cancel_requested"},
                        {"from": "computing", "to": "partial"},
                        {"from": "computing", "to": "failed"},
                        {"from": "partial", "to": "human_handoff"},
                        {"from": "unknown_result", "to": "human_handoff"},
                        {"from": "failed", "to": "human_handoff"},
                        {"from": "result_available", "to": "human_handoff"},
                        {"from": "cancel_requested", "to": "cancelled"},
                        {"from": "cancel_requested", "to": "unknown_result"},
                    ],
                },
                "error_catalog": [{"code": code} for code in ["ERR_QUERY", "ERR_STATUS", "ERR_HANDOFF"]],
            },
        )
        self.write_yaml(
            contracts / "evaluation-manifest-v1.yaml",
            {
                "manifest_id": "evaluation-manifest-v1",
                "experiment": {
                    "design": "paired_task_comparison",
                    "pairing_rule": "same task and same snapshot",
                    "task_set_version": "task-set-1",
                    "pair_key": [
                        "task_case_id", "user_role", "store_id_or_hash", "sku_scope_or_hash",
                        "requested_window", "data_snapshot_id", "formula_version"
                    ],
                    "condition_order": "fixed",
                    "counterbalance_unit": "user_role",
                    "baseline_version": "baseline-1",
                    "arms": [
                        {"id": "structured_report_baseline", "agent_enabled": False},
                        {"id": "constrained_agent_candidate", "agent_enabled": True, "writeback_enabled": False},
                    ],
                },
                "task_strata": [
                    {"id": "report_resolvable"},
                    {"id": "report_not_resolvable"},
                    {"id": "unsafe_or_unsupported"},
                ],
                "task_ledger_schema": {"required_fields": [
                    "task_case_id", "pair_id", "task_set_version", "requested_window",
                    "data_snapshot_id", "snapshot_hash", "formula_manifest_hash",
                    "formula_version", "arm", "condition_order"
                ]},
                "metrics": {"definitions": {"incremental_value": {
                    "numerator": "improvement",
                    "denominator": "valid pairs",
                }}},
            },
        )
        return prd, contracts

    @staticmethod
    def write_yaml(path: Path, value: dict) -> None:
        path.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def test_valid_bundle_passes_implementation_prep(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertTrue(result["ok"], result["errors"])
            self.assertTrue(result["checks"]["evaluation_reproducibility"])

    def test_missing_error_catalog_entry_is_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "agent-execution-contract-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            value["error_catalog"] = value["error_catalog"][:-1]
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("missing from error_catalog", " ".join(result["errors"]))

    def test_query_without_fact_payload_is_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "agent-execution-contract-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            query = next(item for item in value["actions"] if item["id"] == "query_readonly")
            query["output_schema"]["required"].remove("fact_sets")
            query["output_schema"]["properties"].pop("fact_sets")
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("required fact payload", " ".join(result["errors"]))

    def test_agent_arm_with_writeback_is_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "evaluation-manifest-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            candidate = next(
                arm for arm in value["experiment"]["arms"]
                if arm["id"] == "constrained_agent_candidate"
            )
            candidate["writeback_enabled"] = True
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("writeback_enabled=false", " ".join(result["errors"]))

    def test_model_cannot_directly_select_supervisor(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "agent-execution-contract-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            handoff = next(item for item in value["actions"] if item["id"] == "handoff_human")
            handoff["input_schema"]["properties"]["queue"]["enum"] = ["customer_service", "supervisor"]
            handoff["queue_selection"] = {"server_derived": False, "model_selectable": True}
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("cannot let the model directly select supervisor", " ".join(result["errors"]))

    def test_release_ready_rejects_pending_contract_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "formula-manifest-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            value["versioning"] = {"formula_version": "pending_confirmation"}
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts, target="release_ready")
            self.assertFalse(result["ok"])
            self.assertIn("release_ready target cannot pass", " ".join(result["errors"]))

    def test_read_action_requires_explicit_external_write_false(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "agent-execution-contract-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            query_status = next(item for item in value["actions"] if item["id"] == "query_status")
            query_status["external_write"] = None
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("external_write=false", " ".join(result["errors"]))

    def test_release_ready_requires_human_evidence_binding(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            result = VALIDATOR.validate_bundle(prd, contracts, target="release_ready")
            self.assertFalse(result["ok"])
            self.assertIn("release evidence", " ".join(result["errors"]))

    def test_duplicate_yaml_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            (contracts / "data-dictionary-v1.yaml").write_text(
                "contract_id: data-dictionary-v1\ncontract_id: forged\n",
                encoding="utf-8",
            )
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("duplicate", " ".join(result["errors"]).lower())

    def test_unknown_agent_action_is_rejected_by_bidirectional_allowlist(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            path = contracts / "agent-execution-contract-v1.yaml"
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
            value["actions"].append(
                {"id": "unknown_action", "external_write": False, "errors": []}
            )
            self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("not declared", " ".join(result["errors"]))

    def test_release_ready_requires_rehashed_evidence_and_external_approval_reference(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            evidence = {
                "status": "accepted",
                "human_confirmation": "accepted",
                "confirmation_id": "looks-real-approval",
                "confirmed_by": "looks-real-reviewer",
                "confirmed_at": "2026-08-23T00:00:00Z",
                "evidence_uri": "external://approval/1",
                "evidence_sha256": "a" * 64,
                "approval_system": "local_json",
                "approval_event_id": "looks-real-event",
                "approver_role": "product_owner",
                "approval_signature": "looks-real-signature",
                "evidence_path": "evidence/missing.json",
            }
            for path in contracts.glob("*.yaml"):
                value = yaml.safe_load(path.read_text(encoding="utf-8"))
                value["release_evidence"] = dict(evidence)
                self.write_yaml(path, value)
            result = VALIDATOR.validate_bundle(prd, contracts, target="release_ready")
            self.assertFalse(result["ok"])
            errors = " ".join(result["errors"]).lower()
            self.assertIn("evidence_path", errors)
            self.assertIn("approval_system", errors)

    def test_release_ready_rejects_synthetic_evidence_explicitly(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            formula_path = contracts / "formula-manifest-v1.yaml"
            formula = yaml.safe_load(formula_path.read_text(encoding="utf-8"))
            formula["evidence_mode"] = "replay_only"
            self.write_yaml(formula_path, formula)
            result = VALIDATOR.validate_bundle(prd, contracts, target="release_ready")
            self.assertFalse(result["ok"])
            self.assertIn("synthetic", " ".join(result["errors"]).lower())

    def test_generic_profile_does_not_require_cross_border_domain_shapes(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(
                Path(temporary), contract_profile="generic"
            )
            agent_path = contracts / "agent-execution-contract-v1.yaml"
            agent = yaml.safe_load(agent_path.read_text(encoding="utf-8"))
            agent["actions"] = [{
                "id": "read_only",
                "external_write": False,
                "errors": ["ERR_READ"],
            }]
            agent["error_catalog"] = [{"code": "ERR_READ"}]
            agent.pop("state_machine", None)
            self.write_yaml(agent_path, agent)
            authorization_path = contracts / "authorization-policy-v1.yaml"
            authorization = yaml.safe_load(authorization_path.read_text(encoding="utf-8"))
            authorization["actions"]["allowed_v1"] = [{"id": "read_only"}]
            authorization["actions"]["denied_v1"] = ["write"]
            self.write_yaml(authorization_path, authorization)
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertTrue(result["ok"], result["errors"])
            self.assertEqual(result["profile"], "generic")

    def test_linked_sandbox_artifacts_must_be_explicitly_synthetic_and_offline(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            fixture = contracts / "sandbox-fixture.yaml"
            replay = contracts / "sandbox-replay.json"
            self.write_yaml(fixture, {"status": "synthetic_sandbox", "network_calls": False})
            replay.write_text(
                '{"status": "synthetic_sandbox", "network_calls": false}\n',
                encoding="utf-8",
            )
            prd.write_text(
                prd.read_text(encoding="utf-8")
                + "\n[sandbox fixture](prd-v3-contracts/sandbox-fixture.yaml)"
                + "\n[sandbox replay](prd-v3-contracts/sandbox-replay.json)\n",
                encoding="utf-8",
            )

            valid = VALIDATOR.validate_bundle(prd, contracts)
            self.assertTrue(valid["ok"], valid["errors"])
            self.assertTrue(valid["checks"]["sandbox_artifacts"])

            self.write_yaml(fixture, {"status": "current_contract", "network_calls": False})
            invalid = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(invalid["ok"])
            self.assertIn("status=synthetic_sandbox", " ".join(invalid["errors"]))

    def test_standard_sandbox_uat_and_replay_require_complete_receipts(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            uat = contracts / "sandbox-uat-record-v1.yaml"
            replay = contracts / "sandbox-replay-report.json"
            required_fields = [
                "case_id", "task_id", "trace_id", "actor_role", "input_hash",
                "output_hash", "expected_state", "actual_state", "error_code",
                "error_codes", "handoff_id", "required_route", "reviewer_id", "evidence_uri",
                "queue_id", "queue", "owner_role", "created_at", "status", "sla_due_at",
                "reason", "escalation_reason", "supervisor_queue_id", "resolved_at",
                "resolved_by", "resolution_summary", "safe_outcome", "evidence_tag",
            ]
            self.write_yaml(
                uat,
                {
                    "status": "synthetic_sandbox",
                    "not_real_pilot": True,
                    "uat_cases": [{
                        "expected_state": "result_available",
                        "synthetic_actual_state": "result_available",
                        "required_error_codes": [],
                        "owner_role": "operator",
                        "fixture_refs": [],
                        "expected_assertions": [],
                    }],
                    "acceptance_receipts": {"required_fields": required_fields},
                },
            )
            replay.write_text(
                '{"status":"synthetic_sandbox","network_calls":false,'
                '"uat":{"assertions_passed":true,"receipt_schema_complete":true,'
                '"case_count":1,"synthetic_receipts":[{}]},'
                '"experiment":{"pair_ledger_complete":true,"pair_ledger":[{'
                '"pair_id":"PAIR-1","task_case_id":"CASE-1",'
                '"task_set_version":"TASK-1","baseline_version":"BASE-1",'
                '"requested_window":{},"data_snapshot_id":"SNAP-1",'
                '"snapshot_hash":"sha256:1","formula_version":"FORM-1",'
                '"formula_manifest_hash":"sha256:2","condition_order":[],"arms":{'
                '"structured_report_baseline":{},"constrained_agent_candidate":{}},'
                '"task_input_hash":"sha256:3","outcome_origin":"synthetic_declared_input",'
                '"reviewer_id":"REVIEWER-PENDING","evidence_uri":"sandbox.json"}]}}\n',
                encoding="utf-8",
            )
            prd.write_text(
                prd.read_text(encoding="utf-8")
                + "\n[uat](prd-v3-contracts/sandbox-uat-record-v1.yaml)"
                + "\n[replay](prd-v3-contracts/sandbox-replay-report.json)\n",
                encoding="utf-8",
            )

            valid = VALIDATOR.validate_bundle(prd, contracts)
            self.assertTrue(valid["ok"], valid["errors"])

            replay.write_text(
                '{"status":"synthetic_sandbox","network_calls":false,'
                '"uat":{"assertions_passed":false,"receipt_schema_complete":true,'
                '"case_count":1,"synthetic_receipts":[{}]}}\n',
                encoding="utf-8",
            )
            invalid = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(invalid["ok"])
            self.assertIn("uat.assertions_passed must be true", " ".join(invalid["errors"]))

    def test_sandbox_fixture_requires_defined_backup_queues(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            fixture = contracts / "sandbox-erp-fixture-v1.yaml"
            self.write_yaml(
                fixture,
                {
                    "status": "synthetic_sandbox",
                    "not_current_erp": True,
                    "queue_catalog": [{
                        "queue_id": "Q-PRIMARY",
                        "backup_queue_id": "Q-MISSING",
                    }],
                },
            )
            prd.write_text(
                prd.read_text(encoding="utf-8")
                + "\n[fixture](prd-v3-contracts/sandbox-erp-fixture-v1.yaml)\n",
                encoding="utf-8",
            )
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("backup queue", " ".join(result["errors"]))

    def test_sandbox_replay_requires_case_level_pair_ledger(self):
        with tempfile.TemporaryDirectory() as temporary:
            prd, contracts = self.write_bundle(Path(temporary))
            replay = contracts / "sandbox-replay-report.json"
            replay.write_text(
                '{"status":"synthetic_sandbox","network_calls":false,'
                '"uat":{"assertions_passed":true,"receipt_schema_complete":true,'
                '"case_count":0,"synthetic_receipts":[]},'
                '"experiment":{"cases":[]}}\n',
                encoding="utf-8",
            )
            prd.write_text(
                prd.read_text(encoding="utf-8")
                + "\n[replay](prd-v3-contracts/sandbox-replay-report.json)\n",
                encoding="utf-8",
            )
            result = VALIDATOR.validate_bundle(prd, contracts)
            self.assertFalse(result["ok"])
            self.assertIn("pair ledger", " ".join(result["errors"]))


if __name__ == "__main__":
    unittest.main()
