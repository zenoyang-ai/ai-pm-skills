import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
VALID_INPUT_HASH = "sha256:" + "b" * 64
SECURITY_SCOPE = {
    "actions": ["read"],
    "data_domains": ["fixture"],
    "tenant": "security-fixture",
    "version": "scope-v1",
}
VALID_SCOPE_HASH = "sha256:" + hashlib.sha256(
    json.dumps(
        SECURITY_SCOPE, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
).hexdigest()
VALID_CHECKED_AT = "2026-08-08T00:00:00Z"
HUMAN_RECEIPT = {
    "confirmation_id": "human-confirmation-fixture",
    "confirmed_by": "human-reviewer-fixture",
    "confirmed_at": VALID_CHECKED_AT,
}
F00_ARTIFACT_TYPES = (
    "source_materials_or_user_facts",
    "fact_ledger",
    "evidence_map",
    "timeline",
    "role_boundary",
)
F06S_INPUT_TYPES = ("data_availability", "model_selection", "role_boundary")
F06S_ARTIFACT_TYPES = (
    "data_rights_register",
    "privacy_and_security_assessment",
    "permission_matrix",
    "deletion_audit_degradation_boundary",
)


def run_script(script_name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name), *(str(arg) for arg in args)],
        capture_output=True,
        text=True,
    )


class ValidateStageSecurityRegressionTests(unittest.TestCase):
    def install_registry(self, project_dir):
        registry_path = project_dir / "references" / "stage-registry.json"
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        registry_path.write_text(
            (SKILL_ROOT / "references/stage-registry.json").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def write_project_state(self, project_dir, **overrides):
        state = {
            "schema_version": "1.0.0",
            "project_id": "security-fixture",
            "name": "Security fixture",
            "route": "general",
            "current_stage": "F00",
            "stage_status": "in_progress",
            "reconstruction_status": "partial",
            "evidence_status": "partial",
            "run_mode": "local_reconstruction",
            "strict_experiment_status": "not_started",
            "real_user_value_status": "not_proven",
            "source_version_status": "unchecked",
            "lifecycle_status": "not_started",
            "input_version": "input-v1",
            "security_scope": SECURITY_SCOPE,
            "last_run_id": None,
            "human_gate_required": True,
            "stage_history": {},
            "stage_gates": {},
        }
        state.update(overrides)
        self.write_json(project_dir / "state/project.json", state)

    def write_artifacts(self, project_dir, artifacts):
        self.write_json(project_dir / "state/artifacts.json", artifacts)

    def artifact(
        self,
        project_dir,
        stage_id,
        artifact_type,
        *,
        artifact_id=None,
        version=1,
        status="accepted",
        evidence_tag="reconstruction",
        path=None,
        input_artifacts=None,
        acceptance_result="accepted",
        create_file=True,
    ):
        artifact_id = artifact_id or f"{stage_id}-{artifact_type}-v{version}"
        path = path or f"artifacts/{artifact_id}.md"
        if create_file:
            artifact_path = Path(path)
            if not artifact_path.is_absolute() and ".." not in artifact_path.parts:
                target = project_dir / artifact_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"fixture for {artifact_id}\n", encoding="utf-8")
        source_path = project_dir / "fixture-source.md"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        if not source_path.exists():
            source_path.write_text("fixture source\n", encoding="utf-8")
        return {
            "artifact_id": artifact_id,
            "stage_id": stage_id,
            "type": artifact_type,
            "title": artifact_type,
            "path": path,
            "version": version,
            "status": status,
            "evidence_tag": evidence_tag,
            "source_refs": [f"fixture-source.md:{version}"],
            "input_artifacts": input_artifacts or [],
            "acceptance": {
                "required": True,
                "result": acceptance_result,
                "checked_at": VALID_CHECKED_AT,
                "notes": "fixture acceptance",
            },
            "created_at": VALID_CHECKED_AT,
            "updated_at": VALID_CHECKED_AT,
        }

    def make_stage_project(
        self,
        project_dir,
        *,
        stage_id="F00",
        route="general",
        stage_status="in_progress",
        human_confirmation="accepted",
        artifact_types=F00_ARTIFACT_TYPES,
    ):
        project_dir.mkdir(parents=True, exist_ok=True)
        self.install_registry(project_dir)
        artifacts = [
            self.artifact(project_dir, stage_id, artifact_type)
            for artifact_type in artifact_types
        ]
        self.write_project_state(
            project_dir,
            route=route,
            current_stage=stage_id,
            stage_status=stage_status,
            stage_gates={
                stage_id: {
                    "candidate_decision": "Go",
                    "decision": "Go",
                    "human_confirmation": human_confirmation,
                    **HUMAN_RECEIPT,
                }
            },
        )
        self.write_artifacts(project_dir, artifacts)
        return artifacts

    def make_metric_project(self, project_dir, metric_claim):
        project_dir.mkdir(parents=True, exist_ok=True)
        registry = {
            "schema_version": "1.0.0",
            "artifact_statuses": [
                "draft",
                "in_review",
                "accepted",
                "rejected",
                "stale",
                "archived",
            ],
            "evidence_tags": [
                "historical_fact",
                "reconstruction",
                "new_validation",
                "pending_assumption",
                "result_claim",
            ],
            "runtime_modes": ["local_reconstruction"],
            "stages": {
                "F15": {
                    "id": "F15",
                    "required_inputs": [],
                    "required_artifacts": ["metric_claim_card"],
                    "depends_on": [],
                }
            },
        }
        self.write_json(
            project_dir / "references/stage-registry.json", registry
        )
        record = self.artifact(
            project_dir,
            "F15",
            "metric_claim_card",
            evidence_tag="result_claim",
        )
        record["metric_claim"] = metric_claim
        self.write_project_state(
            project_dir,
            current_stage="F15",
            stage_gates={
            "F15": {
                "candidate_decision": "Go",
                "decision": "Go",
                "human_confirmation": "accepted",
                **HUMAN_RECEIPT,
                }
            },
        )
        self.write_artifacts(project_dir, [record])

    def make_f06s_project(
        self,
        project_dir,
        *,
        scope_hash=VALID_SCOPE_HASH,
        checked_at=VALID_CHECKED_AT,
        run_id="run-f06s-current",
        run_records=None,
    ):
        project_dir.mkdir(parents=True, exist_ok=True)
        self.install_registry(project_dir)
        all_types = F06S_INPUT_TYPES + F06S_ARTIFACT_TYPES
        artifacts = [
            self.artifact(project_dir, "F06S", artifact_type)
            for artifact_type in all_types
        ]
        f06s_gate = {
            "candidate_decision": "Go",
            "decision": "Go",
            "human_confirmation": "accepted",
            **HUMAN_RECEIPT,
            "scope_hash": scope_hash,
            "check_id": "F06S-check-1",
            "recheck_reason": "security fixture recheck",
            "checked_at": checked_at,
            "run_id": run_id,
            "project_id": "security-fixture",
            "route": "general",
            "input_hash": VALID_INPUT_HASH,
            "input_version": "input-v1",
            "scope_manifest": SECURITY_SCOPE,
        }
        self.write_project_state(
            project_dir,
            current_stage="F06S",
            stage_gates={
                "F06": {
                    "candidate_decision": "Go",
                    "decision": "Go",
                    "human_confirmation": "accepted",
                    **HUMAN_RECEIPT,
                },
                "F06S": f06s_gate,
            },
            last_run_id=run_id,
        )
        self.write_artifacts(project_dir, artifacts)
        if run_records is None:
            run_records = [
                {
                    "run_id": run_id,
                    "project_id": "security-fixture",
                    "mode": "audit",
                    "stage_id": "F06S",
                    "route": "general",
                    "input_hash": VALID_INPUT_HASH,
                    "input_version": "input-v1",
                    "runtime_mode": "local_reconstruction",
                    "output_refs": ["F06S-check-1"],
                    "candidate_decision": "Go",
                    "decision": "Go",
                    "human_confirmation": "accepted",
                    **HUMAN_RECEIPT,
                    "scope_hash": scope_hash,
                    "scope_manifest": SECURITY_SCOPE,
                    "check_id": "F06S-check-1",
                    "recheck_reason": "security fixture recheck",
                    "checked_at": checked_at,
                    "created_at": VALID_CHECKED_AT,
                }
            ]
        runs_path = project_dir / "state/runs.jsonl"
        runs_path.parent.mkdir(parents=True, exist_ok=True)
        runs_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in run_records),
            encoding="utf-8",
        )

    def make_valid_policy_f06s_project(
        self,
        project_dir,
        *,
        review_due_at=None,
        checked_at=None,
        security_review_policy=None,
        security_review_events=None,
    ):
        project_dir.mkdir(parents=True, exist_ok=True)
        registry = {
            "artifact_statuses": ["accepted", "draft", "stale", "archived"],
            "evidence_tags": ["reconstruction"],
            "runtime_modes": ["local_reconstruction"],
            "security_review_policy": {
                "max_age_days": 30,
                "invalidate_on": ["provider_change"],
            },
            "stages": {
                "F06": {
                    "id": "F06",
                    "sequence": 6,
                    "required_artifacts": [],
                },
                "F06S": {
                    "id": "F06S",
                    "sequence": 6.5,
                    "required_inputs": ["data_availability"],
                    "required_artifacts": list(F06S_ARTIFACT_TYPES),
                    "depends_on": ["F06"],
                },
            },
        }
        self.write_json(project_dir / "references/stage-registry.json", registry)
        artifacts = [self.artifact(project_dir, "F06", "data_availability")]
        artifacts.extend(
            self.artifact(project_dir, "F06S", artifact_type)
            for artifact_type in F06S_ARTIFACT_TYPES
        )
        self.write_project_state(
            project_dir,
            current_stage="F06",
            stage_gates={},
            last_run_id=None,
        )
        state_path = project_dir / "state/project.json"
        self.write_artifacts(project_dir, artifacts)

        f06_probe = self.assert_json_payload(
            run_script("validate_stage.py", project_dir, "F06", "--json")
        )
        self.assertEqual(f06_probe["candidate_decision"], "Go", f06_probe)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["current_stage"] = "F06S"
        state["stage_gates"] = {
            "F06": {
                "stage_id": "F06",
                "route": "general",
                "project_id": "security-fixture",
                "input_hash": f06_probe["input_hash"],
                "candidate_decision": "Go",
                "decision": "Go",
                "human_confirmation": "accepted",
                **HUMAN_RECEIPT,
            }
        }
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        f06s_probe = self.assert_json_payload(
            run_script("validate_stage.py", project_dir, "F06S", "--json")
        )
        run_id = "run-f06s-policy"
        checked_at_value = checked_at or VALID_CHECKED_AT
        f06s_gate = {
            "stage_id": "F06S",
            "route": "general",
            "project_id": "security-fixture",
            "input_hash": f06s_probe["input_hash"],
            "input_version": "input-v1",
            "candidate_decision": "Go",
            "decision": "Go",
            "human_confirmation": "accepted",
            **HUMAN_RECEIPT,
            "scope_hash": VALID_SCOPE_HASH,
            "scope_manifest": SECURITY_SCOPE,
            "check_id": "F06S-policy-check",
            "recheck_reason": "security policy fixture",
            "checked_at": checked_at_value,
            "run_id": run_id,
        }
        if review_due_at is not None:
            f06s_gate["review_due_at"] = review_due_at
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["input_hash"] = f06s_probe["input_hash"]
        state["last_run_id"] = run_id
        if security_review_policy is not None:
            state["security_review_policy"] = security_review_policy
        if security_review_events is not None:
            state["security_review_events"] = security_review_events
        state["stage_gates"]["F06S"] = f06s_gate
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        run_record = {
            "run_id": run_id,
            "project_id": "security-fixture",
            "mode": "audit",
            "stage_id": "F06S",
            "route": "general",
            "input_hash": f06s_probe["input_hash"],
            "input_version": "input-v1",
            "runtime_mode": "local_reconstruction",
            "output_refs": ["F06S-policy-check"],
            "candidate_decision": "Go",
            "decision": "Go",
            "human_confirmation": "accepted",
            **HUMAN_RECEIPT,
            "scope_hash": VALID_SCOPE_HASH,
            "scope_manifest": SECURITY_SCOPE,
            "check_id": "F06S-policy-check",
            "recheck_reason": "security policy fixture",
            "checked_at": checked_at_value,
            "created_at": checked_at_value,
        }
        if review_due_at is not None:
            run_record["review_due_at"] = review_due_at
        runs_path = project_dir / "state/runs.jsonl"
        runs_path.write_text(
            json.dumps(run_record, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def assert_json_payload(self, result):
        self.assertEqual(result.stderr, "", result.stderr)
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"expected JSON stdout: {exc}: {result.stdout!r}")
        self.assertIsInstance(payload, dict, payload)
        return payload

    def assert_rejected(self, result):
        payload = self.assert_json_payload(result)
        if result.returncode == 0:
            self.assertNotEqual(payload.get("decision"), "Go", payload)
        else:
            self.assertIn("error", payload, payload)
            self.assertNotIn("traceback", json.dumps(payload).lower())
        return payload

    def assert_structured_error(self, result, fragment):
        self.assertNotEqual(result.returncode, 0)
        payload = self.assert_json_payload(result)
        self.assertIsInstance(payload.get("error"), str, payload)
        self.assertIn(fragment.lower(), json.dumps(payload).lower())
        self.assertNotIn("traceback", json.dumps(payload).lower())
        return payload

    def accept_current_stage(self, project_dir, stage_id):
        result = run_script("validate_stage.py", project_dir, stage_id, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["candidate_decision"], "Go", payload)
        state_path = project_dir / "state/project.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["input_hash"] = payload["input_hash"]
        state.setdefault("stage_gates", {})[stage_id] = {
            "stage_id": stage_id,
            "route": state["route"],
            "project_id": state["project_id"],
            "input_hash": payload["input_hash"],
            "candidate_decision": "Go",
            "decision": "Go",
            "human_confirmation": "accepted",
            **HUMAN_RECEIPT,
        }
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def test_stage_cannot_go_without_human_confirmation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "no-human"
            self.make_stage_project(project_dir, human_confirmation="pending")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

    def test_human_gate_needs_a_receipt_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "missing-receipt"
            self.make_stage_project(project_dir)
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stage_gates"]["F00"].pop("confirmation_id", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

    def test_unknown_gate_status_cannot_return_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "unknown-gate-status"
            self.make_stage_project(project_dir)
            self.accept_current_stage(project_dir, "F00")
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stage_gates"]["F00"]["status"] = "totally-invalid"
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

    def test_nonterminal_gate_status_cannot_return_go(self):
        for gate_status in ("pending", "in_progress"):
            with self.subTest(gate_status=gate_status):
                with tempfile.TemporaryDirectory() as temp_dir:
                    project_dir = Path(temp_dir) / f"nonterminal-{gate_status}"
                    self.make_stage_project(project_dir)
                    self.accept_current_stage(project_dir, "F00")
                    state_path = project_dir / "state/project.json"
                    state = json.loads(state_path.read_text(encoding="utf-8"))
                    state["stage_gates"]["F00"]["status"] = gate_status
                    state_path.write_text(json.dumps(state), encoding="utf-8")

                    payload = self.assert_rejected(
                        run_script("validate_stage.py", project_dir, "F00", "--json")
                    )
                    self.assertIn("human", json.dumps(payload).lower())

    def test_placeholder_human_receipt_cannot_return_go(self):
        for field in ("confirmation_id", "confirmed_by"):
            with self.subTest(field=field):
                with tempfile.TemporaryDirectory() as temp_dir:
                    project_dir = Path(temp_dir) / f"placeholder-{field}"
                    self.make_stage_project(project_dir)
                    self.accept_current_stage(project_dir, "F00")
                    state_path = project_dir / "state/project.json"
                    state = json.loads(state_path.read_text(encoding="utf-8"))
                    state["stage_gates"]["F00"][field] = "unknown"
                    state_path.write_text(json.dumps(state), encoding="utf-8")

                    payload = self.assert_rejected(
                        run_script("validate_stage.py", project_dir, "F00", "--json")
                    )
                    self.assertIn("human", json.dumps(payload).lower())

    def test_nonfinite_json_state_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "nonfinite-state"
            self.make_stage_project(project_dir)
            state_path = project_dir / "state/project.json"
            state_path.write_text(
                state_path.read_text(encoding="utf-8").replace(
                    '"input_version": "input-v1"',
                    '"input_version": NaN',
                ),
                encoding="utf-8",
            )

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "invalid JSON",
            )

    def test_self_referential_artifact_dependency_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "self-cycle"
            self.make_stage_project(project_dir)
            artifacts_path = project_dir / "state/artifacts.json"
            artifacts = json.loads(artifacts_path.read_text(encoding="utf-8"))
            artifacts[0]["input_artifacts"] = [artifacts[0]["artifact_id"]]
            artifacts_path.write_text(json.dumps(artifacts), encoding="utf-8")

            payload = self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "cyclic_dependency",
            )
            self.assertNotIn("traceback", json.dumps(payload).lower())

    def test_cyclic_artifact_dependency_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "two-node-cycle"
            self.make_stage_project(project_dir)
            artifacts_path = project_dir / "state/artifacts.json"
            artifacts = json.loads(artifacts_path.read_text(encoding="utf-8"))
            first_id = artifacts[0]["artifact_id"]
            second_id = artifacts[1]["artifact_id"]
            artifacts[0]["input_artifacts"] = [second_id]
            artifacts[1]["input_artifacts"] = [first_id]
            artifacts_path.write_text(json.dumps(artifacts), encoding="utf-8")

            payload = self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "cyclic_dependency",
            )
            self.assertNotIn("traceback", json.dumps(payload).lower())

    def test_artifact_content_change_invalidates_current_gate_hash(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "content-drift"
            artifacts = self.make_stage_project(project_dir)
            self.accept_current_stage(project_dir, "F00")

            accepted = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertEqual(accepted["decision"], "Go", accepted)
            (project_dir / artifacts[0]["path"]).write_text(
                "changed after approval\n", encoding="utf-8"
            )

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("input", json.dumps(payload).lower())

    def test_input_artifact_wrong_producer_stage_cannot_satisfy_requirement(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "wrong-input-stage"
            project_dir.mkdir(parents=True)
            registry = {
                "artifact_statuses": ["accepted", "draft", "stale", "archived"],
                "evidence_tags": ["reconstruction"],
                "runtime_modes": ["local_reconstruction"],
                "stages": {
                    "F00": {
                        "id": "F00",
                        "required_artifacts": ["fact_ledger"],
                    },
                    "F01": {
                        "id": "F01",
                        "required_inputs": ["fact_ledger"],
                        "required_artifacts": ["project_charter"],
                        "depends_on": ["F00"],
                    },
                },
            }
            self.write_json(project_dir / "references/stage-registry.json", registry)
            artifacts = [
                self.artifact(project_dir, "F01", "fact_ledger"),
                self.artifact(project_dir, "F01", "project_charter"),
            ]
            self.write_project_state(
                project_dir,
                current_stage="F01",
                stage_gates={},
            )
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F01", "--json")
            )
            self.assertIn("producer", json.dumps(payload).lower())

    def test_errors_are_structured_without_json_flag(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "plain-cli-error"
            self.make_stage_project(project_dir, route="unknown-route")
            result = run_script("validate_stage.py", project_dir, "F00")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stderr, "")
            payload = json.loads(result.stdout)
            self.assertIsInstance(payload.get("error"), str, payload)
            self.assertIn("route", json.dumps(payload).lower())

    def test_artifact_from_wrong_stage_cannot_satisfy_target_stage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "wrong-artifact-stage"
            artifacts = self.make_stage_project(project_dir)
            artifacts[1]["stage_id"] = "F01"
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("stage", json.dumps(payload).lower())

    def test_requested_stage_must_match_project_current_stage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "target-mismatch"
            self.make_stage_project(project_dir)
            state = json.loads(
                (project_dir / "state/project.json").read_text(encoding="utf-8")
            )
            state["current_stage"] = "F01"
            self.write_json(project_dir / "state/project.json", state)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("stage", json.dumps(payload).lower())

    def test_missing_artifact_file_blocks_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "missing-file"
            artifacts = self.make_stage_project(project_dir)
            missing_path = project_dir / artifacts[0]["path"]
            missing_path.unlink()

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertTrue(
                any(
                    word in json.dumps(payload).lower()
                    for word in ("file", "path", "exist")
                ),
                payload,
            )

    def test_artifact_path_traversal_blocks_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "path-traversal"
            artifacts = self.make_stage_project(project_dir)
            artifacts[0]["path"] = "../outside.md"
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("path", json.dumps(payload).lower())

    def test_artifact_path_symlink_blocks_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "artifact-symlink"
            artifacts = self.make_stage_project(project_dir)
            link_path = project_dir / artifacts[0]["path"]
            link_path.unlink()
            outside_path = Path(temp_dir) / "outside.md"
            outside_path.write_text("outside\n", encoding="utf-8")
            link_path.symlink_to(outside_path)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("symlink", json.dumps(payload).lower())

    def test_empty_result_claim_values_block_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "empty-metric"
            metric_claim = {
                "metric_scope": "processing time",
                "formula": "(before-after)/before",
                "baseline": None,
                "comparison_value": None,
                "numerator": None,
                "denominator": None,
                "window": None,
                "sample_size": None,
                "quality_guardrail": None,
                "period": None,
                "sample": None,
                "data_source": None,
                "attribution": None,
                "allowed_usage": "pending",
            }
            self.make_metric_project(project_dir, metric_claim)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F15", "--json")
            )
            self.assertIn("metric", json.dumps(payload).lower())

    def test_placeholder_result_claim_values_block_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "placeholder-metric"
            metric_claim = {
                "metric_scope": "processing time",
                "formula": "TBD",
                "baseline": "pending",
                "comparison_value": "unknown",
                "numerator": "tbd",
                "denominator": 1,
                "window": "pending",
                "sample_size": 1,
                "quality_guardrail": "TBD",
                "period": "pending",
                "sample": "unknown",
                "data_source": "synthetic_db",
                "attribution": "team",
                "allowed_usage": "TBD",
            }
            self.make_metric_project(project_dir, metric_claim)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F15", "--json")
            )
            self.assertIn("metric", json.dumps(payload).lower())

    def test_auto_route_cannot_be_treated_as_resolved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "auto-route"
            self.make_stage_project(project_dir, route="auto")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("route", json.dumps(payload).lower())

    def test_unknown_route_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "unknown-route"
            self.make_stage_project(project_dir, route="unknown-route")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("route", json.dumps(payload).lower())

    def test_invalid_project_stage_status_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "invalid-stage-status"
            self.make_stage_project(project_dir, stage_status="not-a-status")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("status", json.dumps(payload).lower())

    def test_not_started_stage_status_cannot_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "not-started"
            self.make_stage_project(project_dir, stage_status="not_started")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("status", json.dumps(payload).lower())

    def test_f06s_rejects_fake_scope_hash(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "fake-scope-hash"
            self.make_f06s_project(project_dir, scope_hash="not-a-sha256")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertIn("scope_hash", json.dumps(payload).lower())

    def test_f06s_can_go_with_current_project_route_input_and_run_binding(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fresh_checked_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            project_dir = Path(temp_dir) / "f06s-positive"
            project_dir.mkdir(parents=True)
            registry = {
                "artifact_statuses": ["accepted", "draft", "stale", "archived"],
                "evidence_tags": ["reconstruction"],
                "runtime_modes": ["local_reconstruction"],
                "stages": {
                    "F06": {
                        "id": "F06",
                        "sequence": 6,
                        "required_artifacts": [],
                    },
                    "F06S": {
                        "id": "F06S",
                        "sequence": 6.5,
                        "required_inputs": ["data_availability"],
                        "required_artifacts": list(F06S_ARTIFACT_TYPES),
                        "depends_on": ["F06"],
                    },
                },
            }
            self.write_json(project_dir / "references/stage-registry.json", registry)
            artifacts = [self.artifact(project_dir, "F06", "data_availability")]
            artifacts.extend(
                self.artifact(project_dir, "F06S", artifact_type)
                for artifact_type in F06S_ARTIFACT_TYPES
            )
            self.write_project_state(
                project_dir,
                current_stage="F06",
                input_version="input-v1",
                stage_gates={},
                last_run_id=None,
            )
            self.write_artifacts(project_dir, artifacts)

            f06_probe = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06", "--json")
            )
            self.assertEqual(f06_probe["candidate_decision"], "Go", f06_probe)
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["current_stage"] = "F06S"
            state["stage_gates"] = {
                "F06": {
                    "stage_id": "F06",
                    "route": "general",
                    "project_id": "security-fixture",
                    "input_hash": f06_probe["input_hash"],
                    "candidate_decision": "Go",
                    "decision": "Go",
                    "human_confirmation": "accepted",
                    **HUMAN_RECEIPT,
                }
            }
            state_path.write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            f06s_probe = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertIn(f06s_probe["decision"], {"Iterate", "Go"}, f06s_probe)
            scope_hash = VALID_SCOPE_HASH
            run_id = "run-f06s-positive"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["input_hash"] = f06s_probe["input_hash"]
            state["last_run_id"] = run_id
            state["stage_gates"]["F06S"] = {
                "stage_id": "F06S",
                "route": "general",
                "project_id": "security-fixture",
                "input_hash": f06s_probe["input_hash"],
                "input_version": "input-v1",
                "candidate_decision": "Go",
                "decision": "Go",
                "human_confirmation": "accepted",
                **HUMAN_RECEIPT,
                    "scope_hash": scope_hash,
                    "scope_manifest": SECURITY_SCOPE,
                "check_id": "F06S-positive-check",
                "recheck_reason": "positive security fixture",
                "checked_at": fresh_checked_at,
                "run_id": run_id,
            }
            state_path.write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            (project_dir / "state/runs.jsonl").write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "project_id": "security-fixture",
                        "mode": "audit",
                        "stage_id": "F06S",
                        "route": "general",
                        "input_hash": f06s_probe["input_hash"],
                        "input_version": "input-v1",
                        "runtime_mode": "local_reconstruction",
                        "output_refs": ["F06S-positive-check"],
                        "candidate_decision": "Go",
                        "decision": "Go",
                        "human_confirmation": "accepted",
                        **HUMAN_RECEIPT,
                        "scope_hash": scope_hash,
                        "scope_manifest": SECURITY_SCOPE,
                        "check_id": "F06S-positive-check",
                        "recheck_reason": "positive security fixture",
                        "checked_at": fresh_checked_at,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            final = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertEqual(final["candidate_decision"], "Go", final)
            self.assertEqual(final["decision"], "Go", final)
            self.assertTrue(final["human_gate_valid"], final)

    def test_f06s_rejects_invalid_checked_at(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "invalid-checked-at"
            self.make_f06s_project(project_dir, checked_at="yesterday")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertIn("checked_at", json.dumps(payload).lower())

    def test_f06s_requires_matching_run_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "missing-run"
            self.make_f06s_project(
                project_dir,
                run_records=[
                    {
                        "run_id": "run-f06s-other",
                        "project_id": "security-fixture",
                        "mode": "audit",
                        "stage_id": "F06S",
                        "route": "general",
                        "input_hash": VALID_INPUT_HASH,
                        "input_version": "input-v1",
                        "runtime_mode": "local_reconstruction",
                        "decision": "Go",
                        "human_confirmation": "accepted",
                        "scope_hash": VALID_SCOPE_HASH,
                        "check_id": "F06S-check-1",
                        "recheck_reason": "security fixture recheck",
                        "checked_at": VALID_CHECKED_AT,
                    }
                ],
            )

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertIn("run", json.dumps(payload).lower())

    def test_f06s_requires_candidate_decision_in_run_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "missing-candidate-decision"
            self.make_f06s_project(project_dir)
            runs_path = project_dir / "state/runs.jsonl"
            record = json.loads(runs_path.read_text(encoding="utf-8"))
            record.pop("candidate_decision", None)
            runs_path.write_text(
                json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8"
            )

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertIn("run", json.dumps(payload).lower())

    def test_run_mode_is_required_and_must_match_project(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "runtime-mode"
            self.make_f06s_project(project_dir)
            runs_path = project_dir / "state/runs.jsonl"
            record = json.loads(runs_path.read_text(encoding="utf-8"))
            record.pop("runtime_mode", None)
            runs_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F06S", "--json"),
                "runtime_mode",
            )

            self.make_f06s_project(project_dir)
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["run_mode"] = "fake_offline"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F06S", "--json"),
                "runtime_mode",
            )

    def test_project_json_array_returns_structured_json_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "project-array"
            self.make_stage_project(project_dir)
            self.write_json(project_dir / "state/project.json", [])

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "project.json",
            )

    def test_invalid_artifacts_json_returns_structured_json_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "invalid-artifacts-json"
            self.make_stage_project(project_dir)
            (project_dir / "state/artifacts.json").write_text(
                '{"artifacts":', encoding="utf-8"
            )

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "artifacts.json",
            )

    def test_duplicate_artifact_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "duplicate-id"
            artifacts = self.make_stage_project(project_dir)
            artifacts[1]["artifact_id"] = artifacts[0]["artifact_id"]
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("duplicate", json.dumps(payload).lower())

    def test_duplicate_stage_type_version_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "duplicate-version"
            artifacts = self.make_stage_project(project_dir)
            duplicate = dict(artifacts[0])
            duplicate["artifact_id"] = "F00-fact-ledger-copy-v1"
            duplicate["path"] = "artifacts/F00-fact-ledger-copy-v1.md"
            (project_dir / duplicate["path"]).write_text(
                "duplicate version fixture\n", encoding="utf-8"
            )
            artifacts.append(duplicate)
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("duplicate", json.dumps(payload).lower())
            self.assertIn("version", json.dumps(payload).lower())

    def test_invalidation_marks_all_recursive_dependents_stale(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "recursive-stale"
            project_dir.mkdir(parents=True)
            self.install_registry(project_dir)
            artifacts = [
                self.artifact(
                    project_dir,
                    "F00",
                    "fact_ledger",
                    artifact_id="source-v2",
                ),
                self.artifact(
                    project_dir,
                    "F01",
                    "project_charter",
                    artifact_id="charter-v1",
                    input_artifacts=["source-v2"],
                    status="in_review",
                ),
                self.artifact(
                    project_dir,
                    "F02",
                    "user_profile",
                    artifact_id="profile-v1",
                    input_artifacts=["charter-v1"],
                    status="draft",
                ),
                self.artifact(
                    project_dir,
                    "F03",
                    "research_findings",
                    artifact_id="research-v1",
                    input_artifacts=["profile-v1"],
                ),
                self.artifact(
                    project_dir,
                    "F04",
                    "as-is-process",
                    artifact_id="archived-branch-v1",
                    input_artifacts=["source-v2"],
                    status="archived",
                ),
            ]
            self.write_artifacts(project_dir, artifacts)
            self.write_project_state(
                project_dir,
                current_stage="F03",
                stage_status="passed",
            )

            payload = self.assert_json_payload(
                run_script(
                    "validate_stage.py",
                    project_dir,
                    "--invalidate-from",
                    "source-v2",
                    "--json",
                )
            )
            self.assertEqual(payload["decision"], "Iterate")
            self.assertEqual(
                payload["stale_artifacts"], ["charter-v1", "profile-v1", "research-v1"]
            )
            updated = json.loads(
                (project_dir / "state/artifacts.json").read_text(encoding="utf-8")
            )
            by_id = {item["artifact_id"]: item for item in updated}
            for artifact_id in payload["stale_artifacts"]:
                self.assertEqual(by_id[artifact_id]["status"], "stale")
                self.assertEqual(by_id[artifact_id]["stale_from"], "source-v2")
            self.assertEqual(by_id["archived-branch-v1"]["status"], "archived")
            updated_state = json.loads(
                (project_dir / "state/project.json").read_text(encoding="utf-8")
            )
            self.assertEqual(updated_state["current_stage"], "F01")
            self.assertEqual(updated_state["stage_status"], "in_progress")

    def test_invalidation_rejects_symlinked_artifact_store_without_external_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "symlinked-store"
            project_dir.mkdir()
            self.install_registry(project_dir)
            artifacts = [
                self.artifact(
                    project_dir,
                    "F00",
                    "fact_ledger",
                    artifact_id="source-v2",
                ),
                self.artifact(
                    project_dir,
                    "F01",
                    "project_charter",
                    artifact_id="charter-v1",
                    input_artifacts=["source-v2"],
                ),
            ]
            state_dir = project_dir / "state"
            state_dir.mkdir(parents=True)
            outside_store = root / "outside-artifacts.json"
            outside_store.write_text(
                json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            (state_dir / "artifacts.json").symlink_to(outside_store)
            before = outside_store.read_text(encoding="utf-8")

            payload = self.assert_structured_error(
                run_script(
                    "validate_stage.py",
                    project_dir,
                    "--invalidate-from",
                    "source-v2",
                    "--json",
                ),
                "symlink",
            )
            self.assertIn("error", payload)
            self.assertEqual(outside_store.read_text(encoding="utf-8"), before)

    def test_invalidation_rejects_hardlinked_artifact_store_without_external_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "hardlinked-store"
            project_dir.mkdir()
            self.install_registry(project_dir)
            artifacts = [
                self.artifact(project_dir, "F00", "fact_ledger", artifact_id="source-v2"),
                self.artifact(
                    project_dir,
                    "F01",
                    "project_charter",
                    artifact_id="charter-v1",
                    input_artifacts=["source-v2"],
                ),
            ]
            self.write_artifacts(project_dir, artifacts)
            outside_store = root / "outside-artifacts.json"
            outside_store.write_bytes((project_dir / "state/artifacts.json").read_bytes())
            (project_dir / "state/artifacts.json").unlink()
            os.link(outside_store, project_dir / "state/artifacts.json")
            before = outside_store.read_bytes()

            payload = self.assert_structured_error(
                run_script(
                    "validate_stage.py",
                    project_dir,
                    "--invalidate-from",
                    "source-v2",
                    "--json",
                ),
                "hard-linked",
            )
            self.assertIn("error", payload)
            self.assertEqual(outside_store.read_bytes(), before)

    def test_input_version_and_registry_changes_invalidate_gate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "input-version"
            self.make_stage_project(project_dir)
            self.accept_current_stage(project_dir, "F00")
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["input_version"] = "input-v2"
            state.pop("input_hash", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")
            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

            self.make_stage_project(project_dir)
            self.accept_current_stage(project_dir, "F00")
            registry_path = project_dir / "references/stage-registry.json"
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            registry["stages"][0]["gate"].append("registry changed")
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state.pop("input_hash", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")
            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

    def test_source_reference_content_change_invalidates_gate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "source-content"
            artifacts = self.make_stage_project(project_dir)
            source_path = project_dir / "source.md"
            source_path.write_text("source version one\n", encoding="utf-8")
            artifacts[0]["source_refs"] = ["source.md:1"]
            self.write_artifacts(project_dir, artifacts)
            self.accept_current_stage(project_dir, "F00")
            source_path.write_text("source version two\n", encoding="utf-8")
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state.pop("input_hash", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

    def test_missing_local_source_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "missing-source"
            artifacts = self.make_stage_project(project_dir)
            artifacts[0]["source_refs"] = ["does-not-exist.md:1"]
            self.write_artifacts(project_dir, artifacts)

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "source reference",
            )

    def test_external_only_source_refs_cannot_satisfy_required_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "external-only-source"
            artifacts = self.make_stage_project(project_dir)
            for record in artifacts:
                record["source_refs"] = ["https://unverified.example/source"]
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("external_unverified", json.dumps(payload).lower())

    def test_default_evidence_policy_does_not_accept_legacy_tags(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "legacy-evidence-tag"
            self.write_json(
                project_dir / "references/stage-registry.json",
                {
                    "stages": {
                        "F00": {
                            "id": "F00",
                            "required_artifacts": ["fact_ledger"],
                        }
                    }
                },
            )
            artifact = self.artifact(
                project_dir, "F00", "fact_ledger", evidence_tag="production"
            )
            self.write_project_state(project_dir, current_stage="F00")
            self.write_artifacts(project_dir, [artifact])

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("evidence", json.dumps(payload).lower())

    def test_latest_stale_version_cannot_satisfy_requirement(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "latest-stale"
            project_dir.mkdir(parents=True)
            self.write_json(
                project_dir / "references/stage-registry.json",
                {
                    "artifact_statuses": ["accepted", "draft", "stale", "archived"],
                    "evidence_tags": ["reconstruction"],
                    "runtime_modes": ["local_reconstruction"],
                    "stages": {
                        "F00": {
                            "id": "F00",
                            "required_artifacts": ["fact_ledger"],
                        }
                    },
                },
            )
            artifacts = [
                self.artifact(
                    project_dir,
                    "F00",
                    "fact_ledger",
                    artifact_id="fact-ledger-v1",
                    version=1,
                    status="accepted",
                ),
                self.artifact(
                    project_dir,
                    "F00",
                    "fact_ledger",
                    artifact_id="fact-ledger-v2",
                    version=2,
                    status="stale",
                ),
            ]
            self.write_project_state(project_dir, current_stage="F00")
            self.write_artifacts(project_dir, artifacts)

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertNotEqual(payload["decision"], "Go", payload)
            self.assertIn("stale", json.dumps(payload).lower())

    def test_duplicate_json_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "duplicate-json-key"
            self.make_stage_project(project_dir)
            (project_dir / "state/project.json").write_text(
                '{"project_id":"one","project_id":"two"}', encoding="utf-8"
            )

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "duplicate",
            )

    def test_f06s_scope_manifest_and_hash_are_bound_to_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "scope-drift"
            self.make_f06s_project(project_dir)
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["security_scope"] = {
                **SECURITY_SCOPE,
                "data_domains": ["different-domain"],
            }
            state.pop("input_hash", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertIn("scope", json.dumps(payload).lower())

    def test_f06s_recheck_reason_is_required(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "scope-reason"
            self.make_f06s_project(project_dir)
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stage_gates"]["F06S"].pop("recheck_reason", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F06S", "--json"),
                "recheck_reason",
            )

    def test_f06s_expired_review_due_at_must_iterate_even_with_old_receipt(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "expired-review"
            self.make_valid_policy_f06s_project(
                project_dir,
                review_due_at="2026-08-08T00:00:01Z",
            )

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertEqual(payload["candidate_decision"], "Iterate", payload)
            self.assertEqual(payload["decision"], "Iterate", payload)
            self.assertFalse(payload["human_gate_valid"], payload)
            self.assertIn("review_due_at", json.dumps(payload).lower())

    def test_f06s_invalidation_event_must_iterate_even_with_old_receipt(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "event-invalidated-review"
            self.make_valid_policy_f06s_project(
                project_dir,
                security_review_events=["provider_change"],
            )

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertEqual(payload["candidate_decision"], "Iterate", payload)
            self.assertEqual(payload["decision"], "Iterate", payload)
            self.assertFalse(payload["human_gate_valid"], payload)
            self.assertIn("provider_change", json.dumps(payload).lower())

    def test_f06s_required_invalidation_events_all_force_iterate(self):
        events = (
            "data_source_changed",
            "permission_changed",
            "model_provider_changed",
            "external_action_changed",
            "deployment_scope_changed",
        )
        for event in events:
            with self.subTest(event=event):
                with tempfile.TemporaryDirectory() as temp_dir:
                    project_dir = Path(temp_dir) / "event-boundary"
                    self.make_valid_policy_f06s_project(
                        project_dir,
                        security_review_policy={
                            "max_age_days": 30,
                            "invalidate_on": [event],
                        },
                        security_review_events=[event],
                    )
                    payload = self.assert_json_payload(
                        run_script("validate_stage.py", project_dir, "F06S", "--json")
                    )
                    self.assertEqual(payload["candidate_decision"], "Iterate", payload)
                    self.assertEqual(payload["decision"], "Iterate", payload)

    def test_f06s_legacy_gate_uses_registry_default_review_policy(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fresh_checked_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            project_dir = Path(temp_dir) / "legacy-review-policy"
            self.make_valid_policy_f06s_project(project_dir, checked_at=fresh_checked_at)

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertEqual(payload["candidate_decision"], "Go", payload)
            self.assertEqual(payload["decision"], "Go", payload)
            self.assertTrue(payload["human_gate_valid"], payload)

    def test_f06s_future_review_due_at_keeps_current_receipt_valid(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "future-review"
            now = datetime.now(timezone.utc)
            self.make_valid_policy_f06s_project(
                project_dir,
                checked_at=(now - timedelta(minutes=1)).isoformat(),
                review_due_at=(now + timedelta(days=1)).isoformat(),
            )

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertEqual(payload["candidate_decision"], "Go", payload)
            self.assertEqual(payload["decision"], "Go", payload)
            self.assertTrue(payload["human_gate_valid"], payload)

    def test_f06s_rejects_review_due_at_without_timezone(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "invalid-review-due-at"
            self.make_valid_policy_f06s_project(
                project_dir,
                review_due_at="2099-01-01T00:00:00",
            )

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F06S", "--json"),
                "review_due_at",
            )

    def test_f06s_rejects_review_due_at_beyond_max_age(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "review-due-at-too-far"
            self.make_valid_policy_f06s_project(
                project_dir,
                review_due_at="2099-01-01T00:00:00Z",
            )

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F06S", "--json"),
                "max_age_days",
            )

    def test_f06s_rejects_invalid_security_review_policy_fields(self):
        invalid_policies = (
            {
                "max_age_days": "30",
                "invalidate_on": ["provider_change"],
            },
            {
                "max_age_days": 30,
                "invalidate_on": "provider_change",
            },
        )
        for index, policy in enumerate(invalid_policies):
            with self.subTest(policy=policy):
                with tempfile.TemporaryDirectory() as temp_dir:
                    project_dir = Path(temp_dir) / f"invalid-policy-{index}"
                    self.make_valid_policy_f06s_project(
                        project_dir,
                        security_review_policy=policy,
                    )

                    self.assert_structured_error(
                        run_script("validate_stage.py", project_dir, "F06S", "--json"),
                        "security_review_policy",
                    )

    def test_stale_human_gate_cannot_return_go(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "stale-gate"
            self.make_stage_project(project_dir)
            self.accept_current_stage(project_dir, "F00")
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stage_gates"]["F00"]["status"] = "stale"
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_rejected(
                run_script("validate_stage.py", project_dir, "F00", "--json")
            )
            self.assertIn("human", json.dumps(payload).lower())

    def test_registry_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "registry-symlink"
            self.make_stage_project(project_dir)
            registry_path = project_dir / "references/stage-registry.json"
            outside_registry = Path(temp_dir) / "outside-registry.json"
            outside_registry.write_bytes(registry_path.read_bytes())
            registry_path.unlink()
            registry_path.symlink_to(outside_registry)

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "symlink",
            )

    def test_regulated_release_stage_rejects_replay_only_even_with_shape_receipt(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "regulated-replay"
            project_dir.mkdir(parents=True)
            registry = {
                "artifact_statuses": ["accepted", "draft", "stale", "rejected", "archived"],
                "evidence_tags": ["reconstruction", "new_validation", "production"],
                "runtime_modes": ["replay_only", "production_verified"],
                "assurance_profiles": {
                    "regulated": {
                        "allow_not_applicable": False,
                        "requires_live_evidence": True,
                        "require_trusted_human_receipt": True,
                        "live_evidence_stages": ["F14"],
                    }
                },
                "stages": [{
                    "id": "F14",
                    "sequence": 14,
                    "required_artifacts": ["runtime_evidence"],
                    "outcome": "Go",
                }],
            }
            self.write_json(project_dir / "references/stage-registry.json", registry)
            artifact = self.artifact(
                project_dir,
                "F14",
                "runtime_evidence",
                evidence_tag="new_validation",
            )
            self.write_project_state(
                project_dir,
                current_stage="F14",
                stage_status="in_progress",
                assurance_profile="regulated",
                run_mode="replay_only",
                stage_gates={},
            )
            self.write_artifacts(project_dir, [artifact])

            probe = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F14", "--json")
            )
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stage_gates"] = {
                "F14": {
                    "stage_id": "F14",
                    "route": "general",
                    "project_id": "security-fixture",
                    "input_hash": probe["input_hash"],
                    "candidate_decision": "Go",
                    "decision": "Go",
                    "human_confirmation": "accepted",
                    **HUMAN_RECEIPT,
                }
            }
            state["input_hash"] = probe["input_hash"]
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F14", "--json")
            )
            self.assertNotEqual(payload["candidate_decision"], "Go", payload)
            self.assertIn("production_verified", json.dumps(payload).lower())

    def test_regulated_release_stage_requires_external_human_receipt_binding(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "regulated-human-receipt"
            project_dir.mkdir(parents=True)
            registry = {
                "artifact_statuses": ["accepted", "draft", "stale", "rejected", "archived"],
                "evidence_tags": ["new_validation", "production"],
                "runtime_modes": ["production_verified"],
                "assurance_profiles": {
                    "regulated": {
                        "allow_not_applicable": False,
                        "requires_live_evidence": True,
                        "require_trusted_human_receipt": True,
                        "live_evidence_stages": ["F14"],
                    }
                },
                "stages": [{
                    "id": "F14",
                    "sequence": 14,
                    "required_artifacts": ["runtime_evidence"],
                    "outcome": "Go",
                }],
            }
            self.write_json(project_dir / "references/stage-registry.json", registry)
            artifact = self.artifact(
                project_dir,
                "F14",
                "runtime_evidence",
                evidence_tag="production",
            )
            self.write_project_state(
                project_dir,
                current_stage="F14",
                stage_status="in_progress",
                assurance_profile="regulated",
                run_mode="production_verified",
                stage_gates={},
            )
            self.write_artifacts(project_dir, [artifact])
            probe = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F14", "--json")
            )
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["stage_gates"] = {
                "F14": {
                    "stage_id": "F14",
                    "route": "general",
                    "project_id": "security-fixture",
                    "input_hash": probe["input_hash"],
                    "candidate_decision": "Go",
                    "decision": "Go",
                    "human_confirmation": "accepted",
                    **HUMAN_RECEIPT,
                }
            }
            state["input_hash"] = probe["input_hash"]
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F14", "--json")
            )
            self.assertNotEqual(payload["decision"], "Go", payload)
            self.assertIn("trusted", json.dumps(payload).lower())

    def test_profile_not_applicable_allowlist_blocks_security_artifact(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "not-applicable-security"
            project_dir.mkdir(parents=True)
            registry = {
                "artifact_statuses": ["accepted", "not_applicable", "draft", "stale", "rejected", "archived"],
                "evidence_tags": ["reconstruction"],
                "runtime_modes": ["local_reconstruction"],
                "assurance_profiles": {
                    "team": {
                        "allow_not_applicable": True,
                        "allow_not_applicable_types": ["design_note"],
                    }
                },
                "stages": [{
                    "id": "F06S",
                    "sequence": 6.5,
                    "required_artifacts": ["security_review"],
                    "outcome": "Go",
                }],
            }
            self.write_json(project_dir / "references/stage-registry.json", registry)
            artifact = self.artifact(
                project_dir,
                "F06S",
                "security_review",
                status="not_applicable",
            )
            artifact["not_applicable"] = {
                "reason": "not part of this fixture",
                "confirmed_by": "reviewer",
                "confirmation_id": "receipt-1",
                "impact": "security gate cannot be evidenced",
                "reopen_when": "security scope changes",
                "blocking": False,
            }
            self.write_project_state(
                project_dir,
                current_stage="F06S",
                stage_status="in_progress",
                assurance_profile="team",
                run_mode="local_reconstruction",
                stage_gates={},
            )
            self.write_artifacts(project_dir, [artifact])
            payload = self.assert_json_payload(
                run_script("validate_stage.py", project_dir, "F06S", "--json")
            )
            self.assertTrue(
                any("security_review" in item for item in payload["missing"]),
                payload,
            )

    def test_extended_input_hash_binds_coverage_metadata(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "coverage-hash"
            self.make_stage_project(project_dir)
            state_path = project_dir / "state/project.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["schema_version"] = "1.1.0"
            state.pop("input_hash", None)
            state_path.write_text(json.dumps(state), encoding="utf-8")
            self.accept_current_stage(project_dir, "F00")

            artifacts_path = project_dir / "state/artifacts.json"
            artifacts = json.loads(artifacts_path.read_text(encoding="utf-8"))
            artifacts[0]["covered_requirements"] = [{"stage_id": "F00", "type": "fact_ledger"}]
            artifacts_path.write_text(json.dumps(artifacts), encoding="utf-8")
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["input_hash"] = state["input_hash"]
            state_path.write_text(json.dumps(state), encoding="utf-8")

            self.assert_structured_error(
                run_script("validate_stage.py", project_dir, "F00", "--json"),
                "input_hash",
            )


if __name__ == "__main__":
    unittest.main()
