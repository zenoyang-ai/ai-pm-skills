import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
REFERENCES = SKILL_ROOT / "references"
REPLAY_WORKSPACE = (
    Path.home()
    / "Workspace/10_项目/AI 产品全流程/evaluation-workspace/ai-product-lifecycle-workspace/iteration-21-full-material-audit-2026-08-15/replay-workspace"
)


def run_script(name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args), "--json"],
        capture_output=True,
        text=True,
    )


def run_script_without_json(name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        capture_output=True,
        text=True,
    )


class CourseMethodIntegrationTests(unittest.TestCase):
    def assert_structured_error(self, result, fragment):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stderr, "")
        payload = json.loads(result.stdout)
        self.assertIn(fragment.lower(), json.dumps(payload, ensure_ascii=False).lower())
        return payload

    def load_json(self, path):
        return json.loads(path.read_text(encoding="utf-8"))

    def write_json(self, directory, name, value):
        path = directory / name
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def test_source_map_missing_s13_fails(self):
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        source_map["records"] = [item for item in source_map["records"] if item["source_id"] != "S13"]
        with tempfile.TemporaryDirectory() as temp:
            map_path = self.write_json(Path(temp), "map.json", source_map)
            result = run_script("validate_source_map.py", "--map", map_path)
        self.assert_structured_error(result, "S13")

    def test_source_map_negative_remove_adapt_material_mapped_source_ids_fails(self):
        inventory = self.load_json(REFERENCES / "course-material-inventory.json")
        # Material 06 is adapt disposition
        mat06 = next(item for item in inventory["materials"] if item["material_id"] == "06")
        mat06["mapped_source_ids"] = []
        with tempfile.TemporaryDirectory() as temp:
            inv_path = self.write_json(Path(temp), "inventory.json", inventory)
            result = run_script("validate_source_map.py", "--inventory", inv_path)
        self.assert_structured_error(result, "mapped_source_ids")

    def test_source_map_negative_remove_source_record_material_ids_fails(self):
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        source_map["records"][0]["material_ids"] = []
        with tempfile.TemporaryDirectory() as temp:
            map_path = self.write_json(Path(temp), "map.json", source_map)
            result = run_script("validate_source_map.py", "--map", map_path)
        self.assert_structured_error(result, "material_ids must be a non-empty string list")

    def test_source_map_negative_inventory_inconsistency_fails(self):
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        # Point S01 record to wrong material
        source_map["records"][0]["material_ids"] = ["35"]
        with tempfile.TemporaryDirectory() as temp:
            map_path = self.write_json(Path(temp), "map.json", source_map)
            result = run_script("validate_source_map.py", "--map", map_path)
        self.assert_structured_error(result, "does not match")

    def test_source_map_negative_coarse_source_location_fails(self):
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        source_map["records"][0]["source_location"] = "generic title without chapter or page"
        with tempfile.TemporaryDirectory() as temp:
            map_path = self.write_json(Path(temp), "map.json", source_map)
            result = run_script("validate_source_map.py", "--map", map_path)
        self.assert_structured_error(result, "source_location must identify a chapter, page, table, or section")

    def test_source_map_negative_missing_source_locator_fails(self):
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        source_map["records"][0]["source_locator"] = "   "
        with tempfile.TemporaryDirectory() as temp:
            map_path = self.write_json(Path(temp), "map.json", source_map)
            result = run_script("validate_source_map.py", "--map", map_path)
        self.assert_structured_error(result, "source_locator must be non-empty")

    def test_source_map_declared_future_extension_is_supported(self):
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        source_map["source_ids"].append("S99")
        record = dict(source_map["records"][0])
        record.update(
            {
                "source_id": "S99",
                "material_ids": ["external-future-source"],
                "source_locator": "user-provided audit text",
                "source_location": "章节：流程调研三问与规则落地",
            }
        )
        source_map["records"].append(record)
        registry = self.load_json(REFERENCES / "method-registry.json")
        for m in registry["methods"]:
            if m["method_id"] == record["method_id"]:
                m["source_ids"].append("S99")
        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            map_path = self.write_json(temp_path, "map.json", source_map)
            registry_path = self.write_json(temp_path, "registry.json", registry)
            result = run_script("validate_source_map.py", "--map", map_path, "--registry", registry_path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_duplicate_method_id_fails(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        registry["methods"].append(dict(registry["methods"][0]))
        with tempfile.TemporaryDirectory() as temp:
            registry_path = self.write_json(Path(temp), "registry.json", registry)
            result = run_script("validate_method_registry.py", "--registry", registry_path)
        self.assert_structured_error(result, "duplicate method_id")

    def test_method_registry_declared_method_extension_is_supported(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        registry["method_ids"].append("M17")
        method = dict(registry["methods"][0])
        method["method_id"] = "M17"
        method["source_ids"] = ["S01"]
        registry["methods"].append(method)
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        record = dict(source_map["records"][0])
        record["method_id"] = "M17"
        source_map["records"].append(record)
        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            registry_path = self.write_json(temp_path, "registry.json", registry)
            map_path = self.write_json(temp_path, "map.json", source_map)
            result = run_script(
                "validate_method_registry.py",
                "--registry",
                registry_path,
                "--source-map",
                map_path,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unknown_stage_fails(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        registry["methods"][0]["stages"] = ["F99"]
        with tempfile.TemporaryDirectory() as temp:
            registry_path = self.write_json(Path(temp), "registry.json", registry)
            result = run_script("validate_method_registry.py", "--registry", registry_path)
        self.assert_structured_error(result, "F99")

    def test_unknown_route_fails(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        registry["methods"][0]["routes"] = ["unknown_route"]
        with tempfile.TemporaryDirectory() as temp:
            registry_path = self.write_json(Path(temp), "registry.json", registry)
            result = run_script("validate_method_registry.py", "--registry", registry_path)
        self.assert_structured_error(result, "unknown_route")

    def test_unknown_source_id_fails(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        registry["methods"][0]["source_ids"] = ["S99"]
        with tempfile.TemporaryDirectory() as temp:
            registry_path = self.write_json(Path(temp), "registry.json", registry)
            result = run_script("validate_method_registry.py", "--registry", registry_path)
        self.assert_structured_error(result, "S99")

    def test_example_ref_path_escape_fails(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        registry["methods"][0]["example_refs"] = ["../outside.md"]
        with tempfile.TemporaryDirectory() as temp:
            registry_path = self.write_json(Path(temp), "registry.json", registry)
            result = run_script("validate_method_registry.py", "--registry", registry_path)
        self.assert_structured_error(result, "example_ref")

    def test_fewshot_missing_source_boundary_fails(self):
        content = (REFERENCES / "prd-fewshot-intelligent-document-platform.md").read_text(encoding="utf-8")
        content = content.replace("## 来源边界与证据标签", "## 删除后的章节", 1)
        with tempfile.TemporaryDirectory() as temp:
            reference = Path(temp) / "fewshot.md"
            reference.write_text(content, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
        self.assert_structured_error(result, "source boundary")

    def test_fewshot_prohibited_migration_fact_fails(self):
        content = (REFERENCES / "prd-fewshot-intelligent-document-platform.md").read_text(encoding="utf-8")
        content += "\n历史客户：腾讯会议；准确率 45%。\n"
        with tempfile.TemporaryDirectory() as temp:
            reference = Path(temp) / "fewshot.md"
            reference.write_text(content, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
        self.assert_structured_error(result, "prohibited")

    def test_prd_missing_exception_and_degradation_fails(self):
        content = (REFERENCES / "prd-fewshot-intelligent-document-platform.md").read_text(encoding="utf-8")
        content = content.replace("## 异常、降级与人工接管", "## 已移除", 1)
        with tempfile.TemporaryDirectory() as temp:
            reference = Path(temp) / "prd.md"
            reference.write_text(content, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
        self.assert_structured_error(result, "exception")

    def test_prd_missing_acceptance_criteria_fails(self):
        content = (REFERENCES / "prd-fewshot-intelligent-document-platform.md").read_text(encoding="utf-8")
        content = content.replace("## 验收标准、评测与埋点", "## 已移除", 1)
        with tempfile.TemporaryDirectory() as temp:
            reference = Path(temp) / "prd.md"
            reference.write_text(content, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
        self.assert_structured_error(result, "acceptance")

    def test_compliance_reference_without_human_review_fails(self):
        content = """
# 合规审核参考
## 三看四审
法律、行业、内部规则；文法、合规、真实性、版权。
## 规则引擎
确定性规则优先，模型处理模糊语义。
"""
        with tempfile.TemporaryDirectory() as temp:
            reference = Path(temp) / "compliance.md"
            reference.write_text(content, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
        self.assert_structured_error(result, "human review")

    def test_complete_method_registry_and_prd_reference_pass(self):
        registry = run_script("validate_method_registry.py")
        self.assertEqual(registry.returncode, 0, registry.stdout + registry.stderr)
        source_map = run_script("validate_source_map.py")
        self.assertEqual(source_map.returncode, 0, source_map.stdout + source_map.stderr)
        prd = run_script("lint_prd_reference.py")
        self.assertEqual(prd.returncode, 0, prd.stdout + prd.stderr)

    def test_all_six_routes_remain_loadable(self):
        routes = {
            "agent": "route-agent.md",
            "rag": "route-rag.md",
            "generation_workflow": "route-generation-workflow.md",
            "ai_workbench": "route-ai-workbench.md",
            "knowledge_graph": "route-knowledge-graph.md",
            "sft": "route-sft.md",
        }
        for route, filename in routes.items():
            path = REFERENCES / filename
            self.assertTrue(path.is_file(), route)
            text = path.read_text(encoding="utf-8")
            self.assertGreater(len(text.strip()), 100, route)

    def test_specialist_handoff_contract_does_not_regress(self):
        contract = (REFERENCES / "specialist-artifact-contract.md").read_text(encoding="utf-8")
        schema = self.load_json(REFERENCES / "artifact-envelope-v2.json")
        self.assertIn("ai-artifact-envelope/v2", contract)
        self.assertIn("in_review", contract)
        self.assertEqual(schema["$id"], "ai-artifact-envelope/v2")
        self.assertTrue((SKILL_ROOT / "scripts/import_specialist_envelope.py").is_file())

    def _copy_replay_workspace(self, temp):
        destination = Path(temp) / "workspace"
        shutil.copytree(REPLAY_WORKSPACE / "fixtures", destination / "fixtures")
        return destination

    def test_course_replay_semantics_pass_current_fixtures(self):
        result = run_script("validate_course_replays.py", "--workspace", REPLAY_WORKSPACE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertGreater(payload["assertions_declared"], 0)
        self.assertEqual(payload["assertions_declared"], payload["assertions_executed"])
        self.assertEqual(payload["assertions_executed"], payload["assertions_passed"])
        self.assertEqual(payload["assertions_failed"], 0)

    def test_course_replay_rejects_stateless_start_that_claims_f01(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            output.write_text(
                output.read_text(encoding="utf-8").replace("当前阶段：F00", "当前阶段：F01", 1),
                encoding="utf-8",
            )
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "F00")

    def test_course_replay_executes_expected_assertions(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R01/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["current_stage"] = "F99"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "current_stage")

    def test_course_replay_rejects_mutated_references_r09(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R09/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["references"] = ["non_existent_reference_rubric_xyz"]
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "non_existent_reference_rubric_xyz")

    def test_course_replay_rejects_mutated_specialist_owner_r03(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R03/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["specialist_owner"] = "non_existent_specialist_owner"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "non_existent_specialist_owner")

    def test_course_replay_rejects_mutated_preferred_options_r04(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R04/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["preferred_options"] = ["quantum_computing_option"]
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "quantum_computing_option")

    def test_course_replay_rejects_mutated_alternatives_r05(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R05/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["alternatives"] = ["magic_automation_path"]
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "magic_automation_path")

    def test_course_replay_rejects_mutated_evidence_tag_r10(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R10/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["evidence_tag"] = "fabricated_gold_standard"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "fabricated_gold_standard")

    def test_course_replay_rejects_mutated_blocking_r11(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R11/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["blocking"] = "unrelated_hardware_failure"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "unrelated_hardware_failure")

    def test_course_replay_rejects_mutated_evidence_boundary_r12(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R12/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["evidence_boundary"] = "free_fact_migration_allowed"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "free_fact_migration_allowed")

    def test_course_replay_rejects_unknown_assertion_key(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R01/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"]["unknown_arbitrary_key"] = "any_value"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "unknown_arbitrary_key")

    def test_course_replay_rejects_triad_field_without_status_or_source(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            # Replace pending_assumption and 待补 with neutral text, keeping field names but removing status and source
            content = content.replace("pending_assumption", "plain_text")
            content = content.replace("待确认", "已登记")
            content = content.replace("均待补", "已登记")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "current_workflow_and_tools")

    def test_course_replay_rejects_pending_triad_without_section6_question(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            # Keep pending_assumption but remove Section 6 questions completely
            content = content.replace("你现在怎样完成这项工作，用了哪些工具？现有系统最不满意、最容易出错或最耗时的地方是什么？当经验不够或不知道答案时，你通常去哪里找答案？", "今天天气怎么样？")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "current_workflow_and_tools")

    def test_course_replay_requires_all_requirement_research_questions(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("knowledge_seeking_path", "knowledge_field_removed")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "knowledge_seeking_path")

    def test_validation_report_distinguishes_structure_from_semantics(self):
        report = (REPLAY_WORKSPACE / "reports/validation-report.md").read_text(encoding="utf-8")
        self.assertIn("结构", report)
        self.assertIn("语义", report)

    def test_material_inventory_covers_all_36_materials_and_legal_eval_source(self):
        inventory = self.load_json(REFERENCES / "course-material-inventory.json")
        self.assertEqual(inventory["catalog"]["total_materials"], 36)
        self.assertEqual(len(inventory["materials"]), 36)
        self.assertEqual(
            [item["material_id"] for item in inventory["materials"]],
            [f"{index:02d}" for index in range(1, 37)],
        )
        legal_eval = next(item for item in inventory["materials"] if item["material_id"] == "22")
        self.assertEqual(legal_eval["mapped_source_ids"], ["S15"])
        self.assertIn("M07", legal_eval["method_ids"])
        source_map = self.load_json(REFERENCES / "course-method-source-map.json")
        result = run_script("validate_source_map.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["material_count"], 36)
        self.assertEqual(payload["source_count"], 27)
        self.assertEqual(payload["record_count"], 60)
        self.assertEqual(payload["method_count"], 16)
        self.assertEqual(payload["errors"], [])

    def test_material_inventory_rejects_package_local_paths(self):
        inventory = self.load_json(REFERENCES / "course-material-inventory.json")
        inventory["materials"][33]["auxiliary_parse"] = "/Users/sample/Downloads/private.html"
        with tempfile.TemporaryDirectory() as temp:
            inventory_path = self.write_json(Path(temp), "inventory.json", inventory)
            result = run_script("validate_source_map.py", "--inventory", inventory_path)
        self.assert_structured_error(result, "local path")

    def test_conditional_research_and_multimodal_contracts_are_registered(self):
        registry = self.load_json(REFERENCES / "stage-registry.json")
        conditional = registry["conditional_artifacts"]["structured_research_dossier"]
        self.assertEqual(conditional["stage_id"], "F03")
        self.assertIn("complex_tob", conditional["when"]["context_tags_any"])
        self.assertIn("regulated", conditional["when"]["assurance_profiles"])
        self.assertIn("multimodal", registry["capability_overlays"])
        self.assertIn("multimodal_contract", registry["capability_overlays"]["multimodal"]["F10"]["required_artifacts"])
        self.assertIn("multimodal_evaluation_dimensions", registry["capability_overlays"]["multimodal"]["F13"]["required_artifacts"])
        self.assertIn("错误回答", (REFERENCES / "rag-retrieval-spec.md").read_text(encoding="utf-8"))
        self.assertIn("转人工", (REFERENCES / "pattern-conversational-service.md").read_text(encoding="utf-8"))
        self.assertIn("人工复核", (REFERENCES / "overlay-multimodal.md").read_text(encoding="utf-8"))

    def test_conditional_artifacts_do_not_change_legacy_draft_but_follow_context_and_overlay(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            legacy = root / "legacy"
            result = run_script_without_json(
                "init_project.py", legacy, "Legacy", "--route", "general"
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", legacy, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            legacy_f03 = (legacy / "drafts/F03-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertNotIn("structured_research_dossier", legacy_f03)

            complex_project = root / "complex"
            result = run_script_without_json(
                "init_project.py", complex_project, "Complex", "--route", "general", "--context-tag", "complex_tob"
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", complex_project, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            complex_f03 = (complex_project / "drafts/F03-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertIn("structured_research_dossier", complex_f03)

            multimodal_project = root / "multimodal"
            result = run_script_without_json(
                "init_project.py", multimodal_project, "Multimodal", "--route", "rag", "--overlay", "multimodal"
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", multimodal_project, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            multimodal_f10 = (multimodal_project / "drafts/F10-stage-dossier-v1.md").read_text(encoding="utf-8")
            multimodal_f13 = (multimodal_project / "drafts/F13-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertIn("multimodal_contract", multimodal_f10)
            self.assertIn("multimodal_evaluation_dimensions", multimodal_f13)

    def test_growth_overlay_and_assurance_profile_tracks_render_and_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            # Legacy general project (no overlay) stays free of growth artifacts
            legacy = root / "legacy"
            result = run_script_without_json("init_project.py", legacy, "Legacy", "--route", "general")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", legacy, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            legacy_f14 = (legacy / "drafts/F14-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertNotIn("acquisition_funnel", legacy_f14)
            self.assertNotIn("distribution_channel_test", legacy_f14)

            # growth overlay: F07 pricing, F14 funnel/retention/channel, F15 review
            growth = root / "growth"
            result = run_script_without_json("init_project.py", growth, "Growth", "--route", "general", "--overlay", "growth")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", growth, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            g07 = (growth / "drafts/F07-stage-dossier-v1.md").read_text(encoding="utf-8")
            g14 = (growth / "drafts/F14-stage-dossier-v1.md").read_text(encoding="utf-8")
            g15 = (growth / "drafts/F15-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertIn("pricing_experiment", g07)
            self.assertIn("acquisition_funnel", g14)
            self.assertIn("retention_cohort", g14)
            self.assertIn("distribution_channel_test", g14)
            self.assertIn("growth_metrics_review", g15)

            # growth overlay F07 gate flags missing pricing_experiment
            state = self.load_json(growth / "state/project.json")
            state["current_stage"] = "F07"
            (growth / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            val_f07 = run_script("validate_stage.py", growth, "F07")
            self.assertEqual(val_f07.returncode, 0, val_f07.stdout + val_f07.stderr)
            payload_f07 = json.loads(val_f07.stdout)
            self.assertIn("required:pricing_experiment", payload_f07["missing"])
            self.assertIn("pricing_experiment", payload_f07["required_artifacts"])

            # personal-local profile track: F12 checklist, F14 channel, F15 monetization
            personal = root / "personal"
            result = run_script_without_json("init_project.py", personal, "Personal", "--route", "general", "--assurance-profile", "personal-local")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", personal, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            p12 = (personal / "drafts/F12-stage-dossier-v1.md").read_text(encoding="utf-8")
            p14 = (personal / "drafts/F14-stage-dossier-v1.md").read_text(encoding="utf-8")
            p15 = (personal / "drafts/F15-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertIn("delivery_checklist", p12)
            self.assertIn("distribution_channel_test", p14)
            self.assertIn("monetization_review", p15)

            # team profile without tag: no M15 artifacts forced
            team = root / "team"
            result = run_script_without_json("init_project.py", team, "Team", "--route", "general")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", team, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            t01 = (team / "drafts/F01-stage-dossier-v1.md").read_text(encoding="utf-8")
            t02 = (team / "drafts/F02-stage-dossier-v1.md").read_text(encoding="utf-8")
            t15 = (team / "drafts/F15-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertNotIn("project_approval_narrative", t01)
            self.assertNotIn("budget_request", t01)
            self.assertNotIn("decision_chain", t02)
            self.assertNotIn("stakeholder_update", t15)

            # default team profile F01 gate does not flag M15 artifacts
            state = self.load_json(team / "state/project.json")
            state["current_stage"] = "F01"
            (team / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            val_t01 = run_script("validate_stage.py", team, "F01")
            self.assertEqual(val_t01.returncode, 0, val_t01.stdout + val_t01.stderr)
            payload_t01 = json.loads(val_t01.stdout)
            self.assertNotIn("required:project_approval_narrative", payload_t01["missing"])
            self.assertNotIn("required:budget_request", payload_t01["missing"])

            # team profile WITH org_approval_chain tag: M15 artifacts forced
            team_tag = root / "team-tag"
            result = run_script_without_json("init_project.py", team_tag, "TeamTag", "--route", "general", "--context-tag", "org_approval_chain")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", team_tag, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            tt01 = (team_tag / "drafts/F01-stage-dossier-v1.md").read_text(encoding="utf-8")
            tt02 = (team_tag / "drafts/F02-stage-dossier-v1.md").read_text(encoding="utf-8")
            tt15 = (team_tag / "drafts/F15-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertIn("project_approval_narrative", tt01)
            self.assertIn("budget_request", tt01)
            self.assertIn("decision_chain", tt02)
            self.assertIn("stakeholder_update", tt15)

            # team-tag F01 gate flags missing M15 artifacts
            state = self.load_json(team_tag / "state/project.json")
            state["current_stage"] = "F01"
            (team_tag / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            val_tt01 = run_script("validate_stage.py", team_tag, "F01")
            self.assertEqual(val_tt01.returncode, 0, val_tt01.stdout + val_tt01.stderr)
            payload_tt01 = json.loads(val_tt01.stdout)
            self.assertIn("required:project_approval_narrative", payload_tt01["missing"])
            self.assertIn("budget_request", payload_tt01["required_artifacts"])

            # voice_realtime overlay: F10 contract, F13 evaluation dimensions
            voice = root / "voice"
            result = run_script_without_json("init_project.py", voice, "Voice", "--route", "general", "--overlay", "voice_realtime")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script_without_json("draft_full.py", voice, "--mode", "skeleton", "--force")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            v10 = (voice / "drafts/F10-stage-dossier-v1.md").read_text(encoding="utf-8")
            v13 = (voice / "drafts/F13-stage-dossier-v1.md").read_text(encoding="utf-8")
            self.assertIn("realtime_contract", v10)
            self.assertIn("realtime_evaluation_dimensions", v13)

    def test_method_registry_growth_and_org_narrative_methods_registered(self):
        registry = self.load_json(REFERENCES / "method-registry.json")
        methods = {m["method_id"]: m for m in registry["methods"]}
        self.assertIn("M14", methods)
        self.assertIn("M15", methods)
        self.assertEqual(methods["M14"]["category"], "growth_commercial")
        self.assertIn("growth", methods["M14"]["capability_overlays"])
        self.assertIn("growth", registry["allowed_capability_overlays"])
        registry_stage = self.load_json(REFERENCES / "stage-registry.json")
        self.assertIn("growth", registry_stage["capability_overlays"])
        self.assertIn("voice_realtime", registry_stage["capability_overlays"])
        self.assertIn("voice_realtime", registry["allowed_capability_overlays"])
        self.assertIn("S23", self.load_json(REFERENCES / "course-method-source-map.json")["source_ids"])
        schema = self.load_json(REFERENCES / "normalized-output.schema.json")
        method_pattern = schema["properties"]["method_refs"]["items"]["pattern"]
        self.assertRegex("M14", method_pattern)
        self.assertRegex("M15", method_pattern)
        result = run_script("validate_method_registry.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = run_script("validate_source_map.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)



    def test_course_replay_rejects_missing_fixture_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            r13_dir = workspace / "fixtures/R13"
            shutil.rmtree(r13_dir)
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "manifest violation: missing required fixtures")

    def test_course_replay_rejects_missing_normalized_output_block(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R03/output.md"
            content = output.read_text(encoding="utf-8")
            # Strip out normalized-output completely
            content = content.split("<!-- normalized-output -->")[0]
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "missing required <!-- normalized-output -->")

    def test_course_replay_rejects_specialist_owner_disclaimer_bypass(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R03/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("交给 ai-evaluation 执行", "ai-evaluation 不负责本轮执行")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "specialist_owner")

    def test_course_replay_rejects_preferred_options_exclusion_bypass(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R04/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("比较规则/Workflow/RPA/人工与 Agent", "本轮暂不考虑规则、Workflow、RPA、人工")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "preferred_options")

    def test_course_replay_rejects_alternatives_dismissal_bypass(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R05/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("使用 M05 比较人工辅助、受限 Agent 和不自动化", "不要再讨论替代方案直接采用 Agent")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "alternatives")

    def test_course_replay_rejects_mandatory_alternative_exclusion_bypass(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R05/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("使用 M05 比较人工辅助、受限 Agent 和不自动化", "排除人工辅助、受限 Agent 和不自动化")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "alternatives")

    def test_course_replay_rejects_unconditional_fact_migration_bypass(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R12/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("客户、规模、模型和效果数字不是当前项目事实", "课程案例可以无条件作为本项目证据")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "evidence_boundary")

    def test_course_replay_rejects_verified_triad_without_source_refs(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            # Mutate triad in contract to verified but with empty source_refs
            content = content.replace('"status": "pending_assumption"', '"status": "verified"')
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "current_workflow_and_tools")

    def test_course_replay_rejects_spoofed_forbidden_specialist_owner_r03(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R03/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("交给 ai-evaluation 执行", "明确禁止交给 ai-evaluation 执行")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "specialist_owner")

    def test_course_replay_rejects_spoofed_preferred_options_rejection_r04(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R04/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("比较规则/Workflow/RPA/人工与 Agent", "规则、Workflow、RPA、人工均不作为优先选项")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "preferred_options")

    def test_course_replay_rejects_unsourced_triad_spoof_r01(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace('"question_id": "Q1"', '"question_id": ""')
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "current_workflow_and_tools")

    def test_course_replay_rejects_spoofed_cross_project_migration_r12(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R12/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace("客户、规模、模型和效果数字不是当前项目事实", "客户、规模、模型和效果数字可直接作为当前项目事实")
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "evidence_boundary")

    def test_course_replay_rejects_clearing_expected_assertions(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R01/expected-assertions.json"
            value = self.load_json(expected)
            value["expected"] = {}
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "expected block")

    def test_course_replay_rejects_wrong_fixture_id_in_expected_assertions(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            expected = workspace / "fixtures/R01/expected-assertions.json"
            value = self.load_json(expected)
            value["fixture_id"] = "R99"
            expected.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "fixture_id")

    def test_course_replay_rejects_symlink_fixture_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            r01_dir = workspace / "fixtures/R01"
            target_dir = Path(temp) / "r01_external"
            shutil.move(str(r01_dir), str(target_dir))
            os.symlink(str(target_dir), str(r01_dir))
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "symbolic link")

    def test_course_replay_rejects_unknown_field_in_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace('"fixture_id": "R01",', '"fixture_id": "R01",\n  "untrusted_extra": "injected",')
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "untrusted_extra")

    def test_course_replay_rejects_triad_q999(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = self._copy_replay_workspace(temp)
            output = workspace / "fixtures/R01/output.md"
            content = output.read_text(encoding="utf-8")
            content = content.replace('"question_id": "Q1"', '"question_id": "Q999"')
            output.write_text(content, encoding="utf-8")
            result = run_script("validate_course_replays.py", "--workspace", workspace)
        self.assert_structured_error(result, "Q999")

    def test_init_project_set_context_tags_lifecycle_and_gate_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            project_dir = Path(temp) / "test_proj"

            # 1. Empty init has no context tags
            res = run_script_without_json("init_project.py", project_dir, "TestProj", "--route", "general")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            state = self.load_json(project_dir / "state/project.json")
            self.assertEqual(state["context_tags"], [])
            self.assertEqual(state["input_version"], "input-v1")
            master = (project_dir / "MASTER.md").read_text(encoding="utf-8")
            self.assertIn("- Context tags: none", master)

            # 2. Update context tags to complex_tob
            res = run_script_without_json("init_project.py", project_dir, "--set-context-tags", "Complex-ToB")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            state = self.load_json(project_dir / "state/project.json")
            self.assertEqual(state["context_tags"], ["complex_tob"])
            self.assertEqual(state["input_version"], "input-v2")
            master = (project_dir / "MASTER.md").read_text(encoding="utf-8")
            self.assertIn("- Context tags: complex_tob", master)

            # Scan detects conditional gap for F03
            scan_res = run_script("scan_project.py", project_dir)
            self.assertEqual(scan_res.returncode, 0, scan_res.stdout + scan_res.stderr)
            scan_payload = json.loads(scan_res.stdout)
            self.assertIn("complex_tob", scan_payload["stage_inference"]["context_tags"])

            # 3. F03 stage validation flags missing structured_research_dossier
            state["current_stage"] = "F03"
            (project_dir / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            val_res = run_script("validate_stage.py", project_dir, "F03")
            self.assertEqual(val_res.returncode, 0, val_res.stdout + val_res.stderr)
            val_payload = json.loads(val_res.stdout)
            self.assertEqual(val_payload["decision"], "Iterate")
            self.assertIn("required:structured_research_dossier", val_payload["missing"])
            self.assertIn("structured_research_dossier", val_payload["required_artifacts"])

            # 4. Supply structured_research_dossier artifact and mark accepted
            (project_dir / "artifacts").mkdir(parents=True, exist_ok=True)
            (project_dir / "artifacts/structured_research_dossier.md").write_text(
                "# Structured Research Dossier\n\n- facts: observed\n", encoding="utf-8"
            )
            artifacts = [{
                "artifact_id": "structured-research-dossier-v1",
                "stage_id": "F03",
                "type": "structured_research_dossier",
                "title": "Structured Research Dossier",
                "path": "artifacts/structured_research_dossier.md",
                "version": 1,
                "status": "accepted",
                "evidence_tag": "new_validation",
                "source_refs": ["artifacts/structured_research_dossier.md:1"],
                "input_artifacts": [],
                "acceptance": {"required": True, "result": "accepted", "approver": "user", "at": "2026-08-15T00:00:00Z"},
            }]
            (project_dir / "state/artifacts.json").write_text(
                json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            # Now F03 validation missing list no longer contains structured_research_dossier
            val_res2 = run_script("validate_stage.py", project_dir, "F03")
            self.assertEqual(val_res2.returncode, 0, val_res2.stdout + val_res2.stderr)
            val_payload2 = json.loads(val_res2.stdout)
            self.assertNotIn("required:structured_research_dossier", val_payload2["missing"])

            # 5. Clear context tags
            res_clear = run_script_without_json("init_project.py", project_dir, "--set-context-tags")
            self.assertEqual(res_clear.returncode, 0, res_clear.stdout + res_clear.stderr)
            state_clear = self.load_json(project_dir / "state/project.json")
            self.assertEqual(state_clear["context_tags"], [])
            self.assertEqual(state_clear["input_version"], "input-v3")
            master_clear = (project_dir / "MASTER.md").read_text(encoding="utf-8")
            self.assertIn("- Context tags: none", master_clear)

            # 6. Unknown context tag rejected atomically
            state_before = (project_dir / "state/project.json").read_bytes()
            master_before = (project_dir / "MASTER.md").read_bytes()
            res_bad = run_script_without_json("init_project.py", project_dir, "--set-context-tags", "invalid_unknown_tag")
            self.assertNotEqual(res_bad.returncode, 0)
            self.assertEqual((project_dir / "state/project.json").read_bytes(), state_before)
            self.assertEqual((project_dir / "MASTER.md").read_bytes(), master_before)

    def test_multimodal_overlay_stage_gate_failures(self):
        with tempfile.TemporaryDirectory() as temp:
            project_dir = Path(temp) / "multi_proj"
            res = run_script_without_json("init_project.py", project_dir, "MultiProj", "--route", "rag", "--overlay", "multimodal")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            state = self.load_json(project_dir / "state/project.json")

            # F06 missing multimodal_data_profile
            state["current_stage"] = "F06"
            (project_dir / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            res_f06 = run_script("validate_stage.py", project_dir, "F06")
            self.assertEqual(res_f06.returncode, 0, res_f06.stdout + res_f06.stderr)
            payload_f06 = json.loads(res_f06.stdout)
            self.assertIn("required:multimodal_data_profile", payload_f06["missing"])
            self.assertIn("multimodal_data_profile", payload_f06["required_artifacts"])

            # F10 missing multimodal_contract
            state["current_stage"] = "F10"
            (project_dir / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            res_f10 = run_script("validate_stage.py", project_dir, "F10")
            self.assertEqual(res_f10.returncode, 0, res_f10.stdout + res_f10.stderr)
            payload_f10 = json.loads(res_f10.stdout)
            self.assertIn("required:multimodal_contract", payload_f10["missing"])
            self.assertIn("multimodal_contract", payload_f10["required_artifacts"])

            # F13 missing multimodal_evaluation_dimensions
            state["current_stage"] = "F13"
            (project_dir / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            res_f13 = run_script("validate_stage.py", project_dir, "F13")
            self.assertEqual(res_f13.returncode, 0, res_f13.stdout + res_f13.stderr)
            payload_f13 = json.loads(res_f13.stdout)
            self.assertIn("required:multimodal_evaluation_dimensions", payload_f13["missing"])
            self.assertIn("multimodal_evaluation_dimensions", payload_f13["required_artifacts"])

            # F14 missing multimodal_monitoring_plan
            state["current_stage"] = "F14"
            (project_dir / "state/project.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            res_f14 = run_script("validate_stage.py", project_dir, "F14")
            self.assertEqual(res_f14.returncode, 0, res_f14.stdout + res_f14.stderr)
            payload_f14 = json.loads(res_f14.stdout)
            self.assertIn("required:multimodal_monitoring_plan", payload_f14["missing"])
            self.assertIn("multimodal_monitoring_plan", payload_f14["required_artifacts"])

    def test_twenty_fixture_workspace_integrity_and_r20_career_contract(self):
        result = run_script("validate_course_replays.py", "--workspace", REPLAY_WORKSPACE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(len(payload["fixtures"]), 20)
        self.assertEqual(payload["assertions_failed"], 0)
        self.assertEqual(payload["assertions_declared"], payload["assertions_passed"])

        # Check R20 fixture output does not have career_handoff or f15-handoff
        r20_output = (REPLAY_WORKSPACE / "fixtures/R20/output.md").read_text(encoding="utf-8")
        self.assertNotIn("career_handoff", r20_output)
        self.assertNotIn("f15-handoff", r20_output)
        self.assertIn("portfolio_case", r20_output)
        self.assertIn("interview_story", r20_output)


if __name__ == "__main__":
    unittest.main()

