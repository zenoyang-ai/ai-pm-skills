import json
import hashlib
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"


def run_script(script_name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name), *(str(arg) for arg in args)],
        capture_output=True,
        text=True,
    )


def load_validation_module():
    module_path = SCRIPTS_DIR / "validate_stage.py"
    spec = importlib.util.spec_from_file_location("validate_stage_under_test", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LifecycleScriptsTests(unittest.TestCase):
    def test_prd_reference_lint_accepts_enterprise_ai_prd_structure(self):
        result = run_script(
            "lint_prd_reference.py",
            "--file",
            SKILL_ROOT / "references/prd-fewshot-intelligent-document-platform.md",
        )
        payload = self.assert_json_success(result)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["checks"]["revision_record"])
        self.assertTrue(payload["checks"]["requirements"])
        self.assertTrue(payload["checks"]["nfr"])
        self.assertTrue(payload["checks"]["release_rollback"])

    def test_prd_reference_lint_rejects_missing_enterprise_sections(self):
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "prd.md"
            reference.write_text(
                """
## 来源边界与证据标签
source_refs
historical_fact reconstruction new_validation pending_assumption result_claim
## 用户与场景
## 业务问题与目标
## As-Is
## 产品判断与 To-Be
## 功能结构
## 字段、状态、权限与可编辑性
## AI、规则与人工职责
输入 输出 失败状态 人工
## 异常、降级与人工接管
## 验收标准、评测与埋点
REQ-001 AC-001
## 非目标、风险与版本边界
## 需求追溯
""",
                encoding="utf-8",
            )
            result = run_script("lint_prd_reference.py", "--file", reference)
            payload = self.assert_json_error(result, "revision record section is missing")
            self.assertIn("nfr section is missing", json.dumps(payload).lower())
            self.assertIn("release rollback section is missing", json.dumps(payload).lower())

    def test_prd_reference_lint_rejects_non_executable_nfr_and_release_plan(self):
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "prd.md"
            reference.write_text(
                """
## 来源边界与证据标签
source_refs
historical_fact reconstruction new_validation pending_assumption result_claim
## 修订记录
## 用户与场景
## 业务问题与目标
## As-Is
## 范围与条件章节
## 本期需求清单
REQ-001
## 产品判断与 To-Be
## 功能结构
## 字段、状态、权限与可编辑性
## AI、规则与人工职责
输入 输出 失败状态 人工
## 异常、降级与人工接管
## 验收标准、评测与埋点
AC-001
## 非功能需求
无特殊要求
## 发布、监控、灰度与回滚
计划发布
## 资源与时间线
## 非目标、风险与版本边界
## 需求追溯
REQ-001 AC-001
""",
                encoding="utf-8",
            )
            result = run_script("lint_prd_reference.py", "--file", reference)
            payload = self.assert_json_error(result, "nfr must include")
            self.assertIn("release plan must define", json.dumps(payload).lower())

    def test_prd_reference_lint_rejects_empty_sections_and_keyword_only_contracts(self):
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "prd.md"
            reference.write_text(
                """
## 来源边界与证据标签
source_refs
historical_fact reconstruction new_validation pending_assumption result_claim
## 修订记录
版本 状态 变更摘要 责任人
## 用户与场景
## 业务问题与目标
问题
## As-Is 流程
现状
## 范围与条件章节
本期范围，非目标；确认后重开
## 本期需求清单
REQ-001 优先级 依赖 本期
## 产品判断与 To-Be
方案
## 功能结构
功能
## 字段、状态、权限与可编辑性
字段 状态 权限 可编辑
## AI、规则与人工职责
输入 输出 失败状态 版本 权限 人工
## 异常、降级与人工接管
异常
## 验收标准、评测与埋点
AC-001 条件 动作 预期
## 非功能需求
安全
## 发布、监控、灰度与回滚
回滚
## 资源与时间线
里程碑
## 非目标、风险与版本边界
风险
## 需求追溯
REQ-001 AC-001
""",
                encoding="utf-8",
            )
            result = run_script("lint_prd_reference.py", "--file", reference)
            payload = self.assert_json_error(result, "user scene section has no body")
            errors = json.dumps(payload, ensure_ascii=False)
            self.assertIn("NFR must include measurement", errors)
            self.assertIn("release plan must define triggers", errors)
            self.assertIn("acceptance must include failure handling", errors)
            self.assertIn("traceability must include function mapping", errors)

    def test_prd_reference_lint_rejects_traceability_drift_and_global_conditional_declaration(self):
        reference_path = SKILL_ROOT / "references/prd-fewshot-intelligent-document-platform.md"
        source = reference_path.read_text(encoding="utf-8")
        drifted = source.replace(
            "| REQ-001 | 授权文档的来源、权利、版本与处理状态可追溯 |",
            "| REQ-999 | 授权文档的来源、权利、版本与处理状态可追溯 |",
            1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "drifted.md"
            reference.write_text(drifted, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            payload = self.assert_json_error(result, "traceability is missing requirements")
            self.assertIn("REQ-999", json.dumps(payload, ensure_ascii=False))

        declaration_removed = source.replace(
            "竞品、商业模式、产品/系统架构、第三方集成、RAG、合规",
            "竞品、商业模式、产品/系统架构、第三方集成、合规",
            1,
        )
        declaration_removed = declaration_removed.replace(
            "数据集、Prompt 和 RAG 章节",
            "数据集、Prompt 章节",
            1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "conditional.md"
            reference.write_text(declaration_removed, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            payload = self.assert_json_error(
                result,
                "conditional section requires applicability declaration: RAG",
            )
            self.assertIn("RAG", json.dumps(payload, ensure_ascii=False))

    def test_prd_reference_lint_rejects_acceptance_row_without_failure_owner(self):
        reference_path = SKILL_ROOT / "references/prd-fewshot-intelligent-document-platform.md"
        source = reference_path.read_text(encoding="utf-8")
        broken = source.replace(
            "| AC-002 | 抽取字段与原文冲突 | 提交复核 | 系统显示冲突，不自动发布 | 无法定位原文则阻断复核并保留草稿 | 业务复核人 |",
            "| AC-002 | 抽取字段与原文冲突 | 提交复核 | 系统显示冲突，不自动发布 |  | 业务复核人 |",
            1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "broken-ac.md"
            reference.write_text(broken, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            self.assert_json_error(result, "acceptance row AC-002 is missing failure handling")

    def test_prd_reference_lint_rejects_semantic_nfr_and_traceability_mutations(self):
        reference_path = SKILL_ROOT / "references/prd-fewshot-intelligent-document-platform.md"
        source = reference_path.read_text(encoding="utf-8")
        weak_nfr = source.replace(
            "| 性能口径 | 当前项目另行定义任务、样本、分位口径、超时阈值和测量环境；没有运行记录不写成结果 | `pending_assumption`，由性能测试确认 |",
            "| 性能口径 | 性能要好 | 进行验证 |",
            1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "weak-nfr.md"
            reference.write_text(weak_nfr, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            self.assert_json_error(result, "NFR row")

        unknown_trace = source.replace(
            "| REQ-001 | 文档来源和字段需要可复核；当前来源待补（`pending_assumption`） | F-001/F-002；来源、版本、复核状态和权限 | 解析/抽取候选；人工复核 | 解析与权限边界待确认 | AC-001/AC-002 |",
            "| REQ-001 | 文档来源和字段需要可复核；当前来源待补（`pending_assumption`） | F-001/F-002；来源、版本、复核状态和权限 | 解析/抽取候选；人工复核 | 解析与权限边界待确认 | AC-999 |",
            1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "unknown-trace.md"
            reference.write_text(unknown_trace, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            self.assert_json_error(result, "unknown acceptance")

    def test_prd_reference_lint_rejects_vague_release_monitoring_rows(self):
        reference_path = SKILL_ROOT / "references/prd-fewshot-intelligent-document-platform.md"
        source = reference_path.read_text(encoding="utf-8")
        release_table = """
| 监控维度 | 触发条件 | 执行责任 | 动作与回执 |
|---|---|---|---|
| 稳定性 | 出现问题 | 技术负责人 | 处理问题 |
"""
        weak_release = source.replace(
            "每次发布、降级和回滚都保留原因、执行人、时间、版本和回执。以上是流程结构，不是已执行生产事实。",
            "每次发布、降级和回滚都保留原因、执行人、时间、版本和回执。以上是流程结构，不是已执行生产事实。\n\n" + release_table,
            1,
        )
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "weak-release.md"
            reference.write_text(weak_release, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            self.assert_json_error(result, "release row")

    def test_prd_reference_lint_requires_async_task_applicability_declaration(self):
        reference_path = SKILL_ROOT / "references/prd-fewshot-intelligent-document-platform.md"
        source = reference_path.read_text(encoding="utf-8")
        broken = source + "\n本产品包含异步任务，但未登记异步任务契约。\n"
        with tempfile.TemporaryDirectory() as temporary:
            reference = Path(temporary) / "missing-async-contract.md"
            reference.write_text(broken, encoding="utf-8")
            result = run_script("lint_prd_reference.py", "--file", reference)
            self.assert_json_error(
                result,
                "conditional section requires applicability declaration",
            )

    def assert_json_success(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"expected JSON stdout: {exc}: {result.stdout!r}")

    def assert_json_error(self, result, message_fragment):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"expected JSON error stdout: {exc}: {result.stdout!r}")
        self.assertIn(message_fragment.lower(), json.dumps(payload).lower())
        return payload

    def test_hash_file_emits_exact_safe_sha256(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "iteration-3" / "validator-output.json"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"validator bytes\n")
            result = run_script("hash_file.py", root, "iteration-3/validator-output.json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                result.stdout.strip(),
                "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest(),
            )

    def test_hash_file_rejects_symlink_and_hardlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "artifact.md"
            target.write_text("content\n", encoding="utf-8")
            linked = root / "linked.md"
            linked.symlink_to(target)
            result = run_script("hash_file.py", root, "linked.md")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("symbolic link", result.stderr.lower())

            hard = root / "hard.md"
            os.link(target, hard)
            result = run_script("hash_file.py", root, "hard.md")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("hard-linked", result.stderr.lower())

    def write_registry(self, project_dir, stages):
        registry_path = project_dir / "references" / "stage-registry.json"
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        registry_path.write_text(json.dumps({"stages": stages}), encoding="utf-8")
        return registry_path

    def write_artifacts(self, project_dir, artifacts):
        project_dir.mkdir(parents=True, exist_ok=True)
        registry_path = project_dir / "references" / "stage-registry.json"
        if not registry_path.is_file():
            registry_path.parent.mkdir(parents=True, exist_ok=True)
            registry_path.write_text(
                (SKILL_ROOT / "references/stage-registry.json").read_text(
                    encoding="utf-8"
                ),
                encoding="utf-8",
            )

        state_dir = project_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        state_path = state_dir / "project.json"
        state = {}
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                state = {}
        stage_id = state.get("current_stage")
        if not isinstance(stage_id, str) or not stage_id.strip():
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            stages = registry.get("stages", registry) if isinstance(registry, dict) else {}
            if isinstance(stages, dict) and len(stages) == 1:
                stage_id = next(iter(stages))
            else:
                stage_id = "F01"
        stage_id = str(stage_id).strip().upper()
        state.setdefault("schema_version", "1.0.0")
        state.setdefault("project_id", "fixture-project")
        state.setdefault("name", "Fixture project")
        state.setdefault("route", "general")
        state.setdefault("current_stage", stage_id)
        state.setdefault("stage_status", "in_progress")
        state.setdefault("run_mode", "local_reconstruction")
        state.setdefault("input_version", "input-v1")
        state.setdefault(
            "security_scope",
            {"actions": ["read"], "data_domains": ["fixture"], "version": "scope-v1"},
        )
        state.setdefault("human_gate_required", True)
        state.setdefault("stage_gates", {})
        state.setdefault("stage_history", {})
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        normalized = []
        for index, raw in enumerate(artifacts):
            item = dict(raw)
            artifact_type = item.get("type", item.get("artifact_type", "artifact"))
            artifact_type = str(artifact_type).strip().lower().replace("-", "_")
            item.setdefault("stage_id", stage_id)
            item.setdefault("artifact_id", f"{stage_id}-{artifact_type}-v{index + 1}")
            item.setdefault("title", artifact_type)
            item.setdefault(
                "path", f"artifacts/{item['artifact_id']}.md"
            )
            item.setdefault("version", 1)
            item.setdefault("input_artifacts", [])
            item.setdefault("source_refs", [f"fixture-source.md:{index + 1}"])
            item.setdefault("acceptance", {"result": "accepted"})
            for source_ref in item["source_refs"]:
                if not isinstance(source_ref, str) or "://" in source_ref:
                    continue
                source_token = source_ref.split("#", 1)[0].split(":", 1)[0]
                source_path = Path(source_token)
                if source_path.is_absolute() or ".." in source_path.parts:
                    continue
                source_file = project_dir / source_path
                if not source_file.exists():
                    source_file.parent.mkdir(parents=True, exist_ok=True)
                    source_file.write_text(
                        f"fixture source for {source_ref}\n", encoding="utf-8"
                    )
            path = Path(item["path"])
            if not path.is_absolute() and ".." not in path.parts:
                artifact_path = project_dir / path
                if not artifact_path.exists():
                    artifact_path.parent.mkdir(parents=True, exist_ok=True)
                    artifact_path.write_text(
                        f"fixture for {item['artifact_id']}\n", encoding="utf-8"
                    )
            normalized.append(item)

        state_dir = project_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "artifacts.json").write_text(
            json.dumps(normalized), encoding="utf-8"
        )

    def confirm_stage_gate(self, project_dir, stage_id):
        state_path = project_dir / "state/project.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        registry = json.loads(
            (project_dir / "references/stage-registry.json").read_text(encoding="utf-8")
        )
        stages = registry.get("stages", registry)
        stage = stages[stage_id] if isinstance(stages, dict) else next(
            item for item in stages if item.get("id") == stage_id
        )
        dependencies = stage.get("depends_on", stage.get("dependencies", []))
        for dependency in dependencies:
            dependency = str(dependency).upper()
            state["current_stage"] = dependency
            state["stage_status"] = "in_progress"
            state_path.write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            dependency_result = run_script(
                "validate_stage.py", project_dir, dependency, "--json"
            )
            self.assertEqual(dependency_result.returncode, 0, dependency_result.stderr)
            dependency_payload = json.loads(dependency_result.stdout)
            self.assertEqual(
                dependency_payload["candidate_decision"], "Go", dependency_payload
            )
            state.setdefault("stage_gates", {})[dependency] = {
                "stage_id": dependency,
                "route": state["route"],
                "project_id": state["project_id"],
                "input_hash": dependency_payload["input_hash"],
                "candidate_decision": "Go",
                "decision": "Go",
                "human_confirmation": "accepted",
                "confirmation_id": f"test-confirmation-{dependency}",
                "confirmed_by": "test-human-reviewer",
                "confirmed_at": "2026-08-08T00:00:00Z",
            }

        state["current_stage"] = stage_id
        state["stage_status"] = "in_progress"
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        result = run_script("validate_stage.py", project_dir, stage_id, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertIn(payload["candidate_decision"], {"Go", "Archive"}, payload)
        expected_decision = payload["candidate_decision"]
        state.setdefault("stage_gates", {})[stage_id] = {
            "stage_id": stage_id,
            "route": state["route"],
            "project_id": state["project_id"],
            "input_hash": payload["input_hash"],
            "candidate_decision": expected_decision,
            "decision": expected_decision,
            "human_confirmation": "accepted",
            "confirmation_id": f"test-confirmation-{stage_id}",
            "confirmed_by": "test-human-reviewer",
            "confirmed_at": "2026-08-08T00:00:00Z",
        }
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def write_f01_artifacts(self, project_dir, draft_type=None):
        registry_path = project_dir / "references" / "stage-registry.json"
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        registry_path.write_text(
            (SKILL_ROOT / "references/stage-registry.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        artifact_types = [
            "source_materials_or_user_facts",
            "fact_ledger",
            "evidence_map",
            "timeline",
            "role_boundary",
            "project_charter",
            "problem_statement",
            "goals_and_non_goals",
            "brd_draft",
            "project_approval_narrative",
            "budget_request",
        ]
        artifacts = []
        for artifact_type in artifact_types:
            artifacts.append(
                {
                    "stage_id": (
                        "F00"
                        if artifact_type
                        in {
                            "source_materials_or_user_facts",
                            "fact_ledger",
                            "evidence_map",
                            "timeline",
                            "role_boundary",
                        }
                        else "F01"
                    ),
                    "type": artifact_type,
                    "status": "draft" if artifact_type == draft_type else "accepted",
                    "evidence_tag": "reconstruction",
                    "source_refs": [f"source.md:{len(artifacts) + 1}"],
                }
            )
        self.write_artifacts(project_dir, artifacts)
        state_path = project_dir / "state/project.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["current_stage"] = "F01"
        state["stage_gates"] = {}
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def test_init_creates_layout_and_default_route(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "demo"
            result = run_script("init_project.py", project_dir, "--name", "Demo Project")
            self.assert_json_success(result)

            for relative_path in (
                "MASTER.md",
                "state/project.json",
                "state/artifacts.json",
                "state/runs.jsonl",
                "state/decisions.md",
            ):
                self.assertTrue((project_dir / relative_path).is_file())
            for relative_path in (
                "artifacts",
                "diagrams",
                "evaluations",
                "audits",
            ):
                self.assertTrue((project_dir / relative_path).is_dir())

            project_state = json.loads(
                (project_dir / "state/project.json").read_text(encoding="utf-8")
            )
            self.assertEqual(project_state["name"], "Demo Project")
            self.assertEqual(project_state["route"], "auto")
            self.assertEqual(project_state["status"], "initialized")
            self.assertEqual(
                json.loads(
                    (project_dir / "state/artifacts.json").read_text(encoding="utf-8")
                ),
                [],
            )
            self.assertEqual(
                (project_dir / "state/runs.jsonl").read_text(encoding="utf-8"), ""
            )

    def test_init_is_idempotent_and_force_overwrites_generated_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "demo"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "auto")
            )
            master_path = project_dir / "MASTER.md"
            master_path.write_text("user-owned content\n", encoding="utf-8")

            result = run_script(
                "init_project.py", project_dir, "Changed", "--route", "agent"
            )
            self.assert_json_success(result)
            self.assertEqual(master_path.read_text(encoding="utf-8"), "user-owned content\n")
            self.assertEqual(
                json.loads(
                    (project_dir / "state/project.json").read_text(encoding="utf-8")
                )["name"],
                "Demo",
            )

            self.assert_json_success(
                run_script(
                    "init_project.py",
                    project_dir,
                    "Changed",
                    "--route",
                    "agent",
                    "--force",
                )
            )
            self.assertNotEqual(master_path.read_text(encoding="utf-8"), "user-owned content\n")
            forced_state = json.loads(
                (project_dir / "state/project.json").read_text(encoding="utf-8")
            )
            self.assertEqual(forced_state["name"], "Changed")
            self.assertEqual(forced_state["route"], "agent")

    def test_set_route_updates_canonical_state_and_master(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "demo"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "auto")
            )

            result = run_script(
                "init_project.py", project_dir, "--set-route", "general"
            )
            payload = self.assert_json_success(result)
            self.assertEqual(payload["previous_route"], "auto")
            self.assertEqual(payload["route"], "general")
            self.assertEqual(
                json.loads(
                    (project_dir / "state/project.json").read_text(encoding="utf-8")
                )["route"],
                "general",
            )
            self.assertIn("- Route: general", (project_dir / "MASTER.md").read_text(encoding="utf-8"))

    def test_set_route_rejects_unresolved_auto_route(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "demo"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "auto")
            )

            result = run_script("init_project.py", project_dir, "--set-route", "auto")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("resolved route", result.stderr.lower())

    def test_init_rejects_path_traversal_targets(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            name_result = run_script("init_project.py", root / "safe", "../escaped")
            self.assertNotEqual(name_result.returncode, 0)
            self.assertIn("path", name_result.stderr.lower())
            self.assertFalse((root / "escaped" / "MASTER.md").exists())
            directory_result = run_script(
                "init_project.py", root / "safe" / ".." / "escaped", "Demo"
            )
            self.assertNotEqual(directory_result.returncode, 0)
            self.assertIn("path", directory_result.stderr.lower())
            self.assertFalse((root / "escaped" / "MASTER.md").exists())

    def test_init_rejects_symlinked_generated_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "project"
            project_dir.mkdir()
            outside_state = root / "outside-state"
            outside_state.mkdir()
            (project_dir / "state").symlink_to(outside_state, target_is_directory=True)

            result = run_script("init_project.py", project_dir, "Demo")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("symbolic link", result.stderr.lower())
            self.assertFalse((outside_state / "project.json").exists())

    def test_set_route_rejects_symlinked_state_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "project"
            self.assert_json_success(run_script("init_project.py", project_dir, "Demo"))
            state_dir = project_dir / "state"
            real_state = root / "real-state"
            state_dir.rename(real_state)
            state_dir.symlink_to(real_state, target_is_directory=True)

            result = run_script("init_project.py", project_dir, "--set-route", "agent")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("symbolic link", result.stderr.lower())

    def test_draft_validators_reject_symlinked_draft_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "project"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "agent")
            )
            self.assert_json_success(run_script("draft_full.py", project_dir))
            draft_dir = project_dir / "drafts"
            real_drafts = root / "real-drafts"
            draft_dir.rename(real_drafts)
            draft_dir.symlink_to(real_drafts, target_is_directory=True)

            validation = run_script("validate_draft_full.py", project_dir)
            quality = run_script("review_draft_quality.py", project_dir)

            self.assert_json_error(validation, "symbolic link")
            self.assert_json_error(quality, "symbolic link")

    def test_draft_manifest_duplicate_keys_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "project"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "agent")
            )
            self.assert_json_success(run_script("draft_full.py", project_dir))
            manifest = project_dir / "drafts" / "manifest.json"
            manifest.write_text(
                '{"schema_version":"ai-product-lifecycle-draft-full.v1",'
                '"accepted_count":0,"accepted_count":1,"stages":[]}',
                encoding="utf-8",
            )

            validation = run_script("validate_draft_full.py", project_dir)
            quality = run_script("review_draft_quality.py", project_dir)

            self.assert_json_error(validation, "valid JSON")
            self.assert_json_error(quality, "valid JSON")

    def test_draft_full_rejects_malformed_registry_without_traceback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "project"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "agent")
            )
            registry = project_dir / "references" / "stage-registry.json"
            payload = json.loads(registry.read_text(encoding="utf-8"))
            payload["route_overrides"] = []
            registry.write_text(json.dumps(payload), encoding="utf-8")

            result = run_script("draft_full.py", project_dir)

            self.assert_json_error(result, "route_overrides")

    def test_draft_validators_reject_non_object_manifest_stage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "project"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "agent")
            )
            self.assert_json_success(run_script("draft_full.py", project_dir))
            manifest = project_dir / "drafts" / "manifest.json"
            payload = json.loads(manifest.read_text(encoding="utf-8"))
            payload["stages"] = ["not-an-object"]
            manifest.write_text(json.dumps(payload), encoding="utf-8")

            validation = run_script("validate_draft_full.py", project_dir)
            quality = run_script("review_draft_quality.py", project_dir)

            self.assert_json_error(validation, "list of objects")
            self.assert_json_error(quality, "list of objects")

    def test_draft_quality_rejects_accepted_manifest_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "project"
            self.assert_json_success(
                run_script("init_project.py", project_dir, "Demo", "--route", "agent")
            )
            self.assert_json_success(run_script("draft_full.py", project_dir))
            manifest = project_dir / "drafts" / "manifest.json"
            payload = json.loads(manifest.read_text(encoding="utf-8"))
            payload["accepted_count"] = 1
            manifest.write_text(json.dumps(payload), encoding="utf-8")

            quality = run_script("review_draft_quality.py", project_dir)

            self.assert_json_error(quality, "automatic upgrade")

    def test_scan_detects_stages_evidence_artifacts_conflicts_and_gaps(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "scan"
            (project_dir / "docs").mkdir(parents=True)
            (project_dir / "nested").mkdir()
            (project_dir / ".hidden").mkdir()
            (project_dir / "state").mkdir()
            (project_dir / "audits").mkdir()
            (project_dir / "docs/02.md").write_text(
                "F02 and F06S\n"
                "artifact_type: prd\n"
                "evidence_tag: internal\n"
                "evidence_tag: replay\n"
                "conflict: pricing differs\n"
                "gap: retention data missing\n",
                encoding="utf-8",
            )
            (project_dir / "nested/01.txt").write_text("F15\n", encoding="utf-8")
            (project_dir / "nested/10.csv").write_text(
                "artifact_type,evidence_tag\nevaluation_plan,local\n", encoding="utf-8"
            )
            (project_dir / "data.json").write_text(
                '{"artifact_type": "problem_brief", "evidence_tag": "production"}',
                encoding="utf-8",
            )
            (project_dir / "config.yml").write_text("evidence: production\n", encoding="utf-8")
            (project_dir / "config.yaml").write_text("kind: notes\n", encoding="utf-8")
            (project_dir / ".hidden/secret.md").write_text("F00\n", encoding="utf-8")
            (project_dir / "state/ignored.md").write_text("F01\n", encoding="utf-8")
            (project_dir / "audits/ignored.md").write_text("F03\n", encoding="utf-8")
            (project_dir / "ignored.png").write_bytes(b"not a document")

            first = run_script("scan_project.py", project_dir, "--json")
            first_payload = self.assert_json_success(first)
            second = run_script("scan_project.py", project_dir, "--json")
            self.assertEqual(first.stdout, second.stdout)

            document_paths = [item["path"] for item in first_payload["documents"]]
            self.assertEqual(document_paths, sorted(document_paths))
            self.assertNotIn("state/ignored.md", document_paths)
            self.assertNotIn("audits/ignored.md", document_paths)
            self.assertNotIn(".hidden/secret.md", document_paths)
            self.assertIn("docs/02.md", document_paths)
            self.assertEqual(first_payload["stages"], ["F02", "F06S", "F15"])
            self.assertEqual(
                first_payload["evidence_tags"],
                ["internal", "local", "production", "replay"],
            )
            self.assertIn("prd", first_payload["artifact_types"])
            self.assertIn("evaluation_plan", first_payload["artifact_types"])
            self.assertIn("problem_brief", first_payload["artifact_types"])
            self.assertTrue(any("conflict" in item["text"].lower() for item in first_payload["conflicts"]))
            self.assertTrue(any("gap" in item["text"].lower() for item in first_payload["gaps"]))

    def test_scan_empty_project_returns_empty_json_summary(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "empty"
            project_dir.mkdir()
            (project_dir / "state").mkdir()
            (project_dir / "audits").mkdir()
            (project_dir / "references").mkdir()
            (project_dir / "references/stage-registry.json").write_text(
                '{"id": "F00", "gap": "configuration only"}', encoding="utf-8"
            )
            payload = self.assert_json_success(
                run_script("scan_project.py", project_dir, "--json")
            )
            self.assertEqual(payload["documents"], [])
            self.assertEqual(payload["stages"], [])
            self.assertEqual(payload["artifact_types"], [])
            self.assertEqual(payload["evidence_tags"], [])
            self.assertEqual(payload["conflicts"], [])
            self.assertEqual(payload["gaps"], [])
            self.assertEqual(payload["summary"]["document_count"], 0)

    def test_draft_full_creates_seventeen_editable_stage_dossiers_without_acceptance(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "draft-full"
            initialized = self.assert_json_success(
                run_script("init_project.py", project_dir, "Draft full project", "--route", "agent")
            )
            self.assertIn("state/project.json", initialized["created"])

            result = self.assert_json_success(
                run_script("draft_full.py", project_dir)
            )
            self.assertEqual(result["stage_count"], 17)
            self.assertEqual(result["accepted_count"], 0)
            manifest_path = project_dir / result["manifest"]
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema_version"], "ai-product-lifecycle-draft-full.v1")
            self.assertEqual(len(manifest["stages"]), 17)
            self.assertEqual(
                [item["stage_id"] for item in manifest["stages"]],
                [
                    "F00", "F01", "F02", "F03", "F04", "F05", "F06", "F06S",
                    "F07", "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15",
                ],
            )
            for item in manifest["stages"]:
                dossier = project_dir / item["path"]
                self.assertTrue(dossier.is_file())
                text = dossier.read_text(encoding="utf-8")
                self.assertIn("status: draft", text)
                self.assertIn("evidence_tag: pending_assumption", text)
                self.assertIn("## 必交产物初稿", text)
            state = json.loads((project_dir / "state/project.json").read_text(encoding="utf-8"))
            self.assertEqual(state["current_stage"], "F00")
            self.assertEqual(json.loads((project_dir / "state/artifacts.json").read_text()), [])
            validated = self.assert_json_success(
                run_script("validate_draft_full.py", project_dir)
            )
            self.assertTrue(validated["ok"])
            self.assertEqual(validated["stage_count"], 17)
            quality = self.assert_json_success(
                run_script("review_draft_quality.py", project_dir)
            )
            self.assertEqual(quality["stage_count"], 17)
            self.assertTrue(quality["human_review_required"])
            self.assertEqual(quality["minimum_score"], 2)

            first_dossier = project_dir / manifest["stages"][0]["path"]
            first_dossier.write_text(
                first_dossier.read_text(encoding="utf-8").replace("status: draft", "status: accepted"),
                encoding="utf-8",
            )
            rejected = run_script("validate_draft_full.py", project_dir)
            self.assert_json_error(rejected, "automatic upgrade")

    def test_draft_full_routes_include_each_route_specific_artifact_contract(self):
        expected = {
            "agent": {"agent_execution_contract", "agent_evaluation_dimensions"},
            "rag": {"retrieval_spec", "rag_evaluation_dimensions", "knowledge_release_record"},
            "generation_workflow": {"generation_constraints", "platform_rule_fixtures", "template_rule_release"},
            "ai_workbench": {"artifact_contract", "step_run_contract", "replay_protocol", "export_redaction_audit"},
            "knowledge_graph": {"graph_schema", "graph_quality_report", "knowledge_update_log"},
            "sft": {"training_data_card", "training_config", "generalization_report", "model_release_record"},
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            for route, required in expected.items():
                project_dir = root / route
                self.assert_json_success(
                    run_script("init_project.py", project_dir, route, "--route", route)
                )
                result = self.assert_json_success(run_script("draft_full.py", project_dir))
                manifest = json.loads((project_dir / result["manifest"]).read_text(encoding="utf-8"))
                actual = {
                    artifact_type
                    for stage in manifest["stages"]
                    for artifact_type in stage["artifact_types"]
                }
                self.assertTrue(required <= actual, {"route": route, "missing": sorted(required - actual)})

    def test_draft_full_rejects_project_root_symlink(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            alias = Path(temp_dir) / "project-link"
            alias.symlink_to(root, target_is_directory=True)
            result = run_script("draft_full.py", alias)
            self.assert_json_error(result, "symbolic link")

    def test_response_section_validator_enforces_ordered_seven_part_envelope(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            response = Path(temp_dir) / "response.md"
            sections = [
                "模式、项目类型、当前阶段",
                "已读取来源与证据状态",
                "已有产物、缺失产物、过期产物",
                "本轮生成或修改",
                "阶段门禁结果",
                "需要用户确认的问题",
                "下一步入口",
            ]
            response.write_text("\n".join(f"## {section}\n内容" for section in sections), encoding="utf-8")
            valid = self.assert_json_success(
                run_script("validate_response_sections.py", response)
            )
            self.assertTrue(valid["ok"])
            self.assertEqual(valid["hygiene_violations"], [])
            response.write_text("## 模式、项目类型、当前阶段\n内容", encoding="utf-8")
            invalid = run_script("validate_response_sections.py", response)
            self.assert_json_error(invalid, "missing")
            outside = Path(temp_dir) / "outside-response.md"
            outside.write_text("\n".join(f"## {section}\n内容" for section in sections), encoding="utf-8")
            response.unlink()
            response.symlink_to(outside)
            unsafe = run_script("validate_response_sections.py", response)
            self.assert_json_error(unsafe, "symbolic link")

    def test_response_section_validator_rejects_visible_control_plane_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            response = Path(temp_dir) / "response.md"
            sections = [
                "模式、项目类型、当前阶段",
                "已读取来源与证据状态",
                "已有产物、缺失产物、过期产物",
                "本轮生成或修改",
                "阶段门禁结果",
                "需要用户确认的问题",
                "下一步入口",
            ]
            response.write_text(
                "\n".join(f"## {section}\n内容" for section in sections)
                + "\n本轮写入 state/project.json，目录为 /Users/tester/projects/demo。",
                encoding="utf-8",
            )
            invalid = run_script("validate_response_sections.py", response)
            payload = self.assert_json_error(invalid, "hygiene")
            self.assertTrue(payload["hygiene_violations"])

    def test_response_section_validator_does_not_count_body_mentions_as_headings(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            response = Path(temp_dir) / "body-only.md"
            response.write_text(
                "本段文字提到："
                + "、".join(
                    [
                        "模式、项目类型、当前阶段",
                        "已读取来源与证据状态",
                        "已有产物、缺失产物、过期产物",
                        "本轮生成或修改",
                        "阶段门禁结果",
                        "需要用户确认的问题",
                        "下一步入口",
                    ]
                ),
                encoding="utf-8",
            )
            invalid = run_script("validate_response_sections.py", response)
            payload = self.assert_json_error(invalid, "missing")
            self.assertEqual(payload.get("section_count"), 0)

    def test_validate_blocks_draft_and_reports_missing_items(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "validate"
            self.write_f01_artifacts(project_dir, draft_type="brd_draft")

            result = run_script("validate_stage.py", project_dir, "F01", "--json")
            payload = self.assert_json_success(result)
            self.assertEqual(payload["decision"], "Iterate")
            self.assertTrue(any("draft" in item.lower() for item in payload["missing"]))
            self.assertNotEqual(payload["decision"], "Go")

    def test_validate_reports_go_and_archive_for_complete_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "validate"
            self.write_f01_artifacts(project_dir)
            self.confirm_stage_gate(project_dir, "F01")

            go_payload = self.assert_json_success(
                run_script("validate_stage.py", project_dir, "F01", "--json")
            )
            self.assertEqual(go_payload["decision"], "Go")
            self.assertEqual(go_payload["missing"], [])

            archive_project = Path(temp_dir) / "archive"
            archive_registry = archive_project / "references/stage-registry.json"
            archive_registry.parent.mkdir(parents=True)
            archive_registry.write_text(
                json.dumps(
                    {
                        "artifact_statuses": ["draft", "approved", "complete", "archived"],
                        "evidence_tags": ["internal", "local", "replay", "production"],
                        "stages": {
                            "F02": {
                                "inputs": ["prd"],
                                "required_artifacts": ["release_note"],
                                "outcome": "Archive",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            self.write_artifacts(
                archive_project,
                [
                    {
                        "type": "prd",
                        "status": "approved",
                        "evidence_tag": "internal",
                        "source_refs": ["prd.md"],
                    },
                    {
                        "type": "release_note",
                        "status": "complete",
                        "evidence_tag": "replay",
                        "source_refs": ["run.json"],
                    },
                ],
            )
            self.confirm_stage_gate(archive_project, "F02")
            archive_payload = load_validation_module().validate_stage(
                archive_project, "F02", registry_path=archive_registry.resolve()
            )
            self.assertEqual(archive_payload["decision"], "Archive")

    def test_validate_errors_for_missing_files_and_unknown_stage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "validate"
            project_dir.mkdir()
            validation_module = load_validation_module()
            with self.assertRaisesRegex(
                validation_module.StageValidationError, "stage-registry.json"
            ):
                validation_module.validate_stage(
                    project_dir,
                    "F01",
                    registry_path=project_dir / "missing-stage-registry.json",
                )

            self.write_registry(project_dir, {"F01": {"required_artifacts": []}})
            (project_dir / "state").mkdir(parents=True, exist_ok=True)
            (project_dir / "state/project.json").write_text(
                json.dumps(
                    {
                        "project_id": "missing-artifacts",
                        "route": "general",
                        "current_stage": "F01",
                        "stage_status": "in_progress",
                        "input_version": "input-v1",
                        "run_mode": "local_reconstruction",
                        "stage_gates": {},
                        "stage_history": {},
                    }
                ),
                encoding="utf-8",
            )
            missing_artifacts = run_script(
                "validate_stage.py", project_dir, "F01", "--json"
            )
            self.assert_json_error(missing_artifacts, "artifacts.json")

            self.write_artifacts(project_dir, [])
            unknown_stage = run_script(
                "validate_stage.py", project_dir, "F99", "--json"
            )
            self.assert_json_error(unknown_stage, "unknown stage")

    def test_validate_errors_for_invalid_status_and_evidence_tag(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "validate"
            self.write_registry(project_dir, {"F01": {"required_artifacts": ["prd"]}})
            self.write_artifacts(
                project_dir,
                [
                    {
                        "type": "prd",
                        "status": "mystery",
                        "evidence_tag": "internal",
                        "source_refs": ["prd.md"],
                    }
                ],
            )
            invalid_status = run_script("validate_stage.py", project_dir, "F01", "--json")
            self.assert_json_error(invalid_status, "invalid artifact status")

            self.write_artifacts(
                project_dir,
                [
                    {
                        "type": "prd",
                        "status": "accepted",
                        "evidence_tag": "made_up",
                        "source_refs": ["prd.md"],
                    }
                ],
            )
            invalid_tag = run_script("validate_stage.py", project_dir, "F01", "--json")
            self.assert_json_error(invalid_tag, "invalid evidence tag")

    def test_init_records_lifecycle_fields_and_registry_snapshot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "demo"
            result = run_script("init_project.py", project_dir, "Demo")
            self.assert_json_success(result)
            state = json.loads(
                (project_dir / "state/project.json").read_text(encoding="utf-8")
            )
            for field in (
                "created_at",
                "updated_at",
                "reconstruction_status",
                "evidence_status",
                "run_mode",
                "strict_experiment_status",
                "real_user_value_status",
                "source_version_status",
                "stage_history",
                "stage_gates",
            ):
                self.assertIn(field, state)
            self.assertTrue((project_dir / "references/stage-registry.json").is_file())

    def test_validate_accepts_only_accepted_and_blocks_archived(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "validate"
            self.write_registry(
                project_dir,
                {
                    "F01": {"required_artifacts": ["prd"]},
                },
            )
            self.write_artifacts(
                project_dir,
                [
                    {
                        "artifact_id": "prd-1",
                        "type": "prd",
                        "status": "accepted",
                        "evidence_tag": "historical_fact",
                        "source_refs": ["prd.md"],
                    }
                ],
            )
            self.confirm_stage_gate(project_dir, "F01")
            accepted = self.assert_json_success(
                run_script("validate_stage.py", project_dir, "F01", "--json")
            )
            self.assertEqual(accepted["decision"], "Go")

            self.write_artifacts(
                project_dir,
                [
                    {
                        "artifact_id": "prd-1",
                        "type": "prd",
                        "status": "archived",
                        "evidence_tag": "pending_assumption",
                        "source_refs": ["prd.md"],
                    }
                ],
            )
            archived = self.assert_json_success(
                run_script("validate_stage.py", project_dir, "F01", "--json")
            )
            self.assertEqual(archived["decision"], "Iterate")

    def test_f06s_fails_closed_without_project_gate_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "security"
            self.write_registry(
                project_dir,
                {
                    "F06S": {
                        "required_inputs": [],
                        "required_artifacts": [
                            "data_rights_register",
                            "privacy_and_security_assessment",
                            "permission_matrix",
                            "deletion_audit_degradation_boundary",
                        ],
                    }
                },
            )
            self.write_artifacts(
                project_dir,
                [
                    {
                        "artifact_id": artifact_type,
                        "type": artifact_type,
                        "status": "accepted",
                        "evidence_tag": "reconstruction",
                        "source_refs": [f"{artifact_type}.md:1"],
                        "acceptance": {"result": "accepted"},
                    }
                    for artifact_type in (
                        "data_rights_register",
                        "privacy_and_security_assessment",
                        "permission_matrix",
                        "deletion_audit_degradation_boundary",
                    )
                ],
            )
            (project_dir / "state/project.json").unlink()
            missing_state = run_script("validate_stage.py", project_dir, "F06S", "--json")
            self.assert_json_error(missing_state, "state/project.json")

    def test_invalidate_marks_recursive_dependents_stale(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "invalidate"
            project_dir.mkdir()
            state_dir = project_dir / "state"
            state_dir.mkdir()
            artifacts = [
                {
                    "artifact_id": "source-v2",
                    "type": "fact_ledger",
                    "status": "accepted",
                    "evidence_tag": "historical_fact",
                    "source_refs": ["facts.md:1"],
                    "version": 2,
                    "input_artifacts": [],
                },
                {
                    "artifact_id": "charter-v1",
                    "type": "project_charter",
                    "status": "accepted",
                    "evidence_tag": "reconstruction",
                    "source_refs": ["charter.md:1"],
                    "version": 1,
                    "input_artifacts": ["source-v2"],
                },
                {
                    "artifact_id": "prd-v1",
                    "type": "prd",
                    "status": "accepted",
                    "evidence_tag": "reconstruction",
                    "source_refs": ["prd.md:1"],
                    "version": 1,
                    "input_artifacts": ["charter-v1"],
                },
            ]
            self.write_artifacts(project_dir, artifacts)
            (state_dir / "project.json").write_text(
                json.dumps({"current_stage": "F11", "stage_status": "passed"}),
                encoding="utf-8",
            )
            result = self.assert_json_success(
                run_script(
                    "validate_stage.py",
                    project_dir,
                    "F11",
                    "--invalidate-from",
                    "source-v2",
                    "--json",
                )
            )
            self.assertEqual(result["stale_artifacts"], ["charter-v1", "prd-v1"])
            updated = json.loads((state_dir / "artifacts.json").read_text(encoding="utf-8"))
            self.assertEqual(
                {item["artifact_id"] for item in updated if item["status"] == "stale"},
                {"charter-v1", "prd-v1"},
            )

    def test_route_override_adds_required_artifact_to_gate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "rag"
            registry = {
                "artifact_statuses": ["accepted", "draft", "stale", "archived"],
                "evidence_tags": ["historical_fact", "reconstruction", "result_claim"],
                "route_overrides": {
                    "rag": {
                        "F10": {"required_artifacts": ["retrieval_spec"]}
                    }
                },
                "stages": {
                    "F10": {"required_artifacts": ["prompt_spec"]}
                },
            }
            registry_path = project_dir / "references/stage-registry.json"
            registry_path.parent.mkdir(parents=True)
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            (project_dir / "state").mkdir(parents=True)
            (project_dir / "state/project.json").write_text(
                json.dumps({"route": "rag"}), encoding="utf-8"
            )
            self.write_artifacts(
                project_dir,
                [
                    {
                        "type": "prompt_spec",
                        "status": "accepted",
                        "evidence_tag": "reconstruction",
                        "source_refs": ["prompt.md:1"],
                    }
                ],
            )
            result = self.assert_json_success(
                run_script("validate_stage.py", project_dir, "F10", "--json")
            )
            self.assertEqual(result["decision"], "Iterate")
            self.assertTrue(any("retrieval_spec" in item for item in result["missing"]))

    def test_result_claim_requires_metric_claim_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "metrics"
            self.write_registry(
                project_dir,
                {"F15": {"required_artifacts": ["metric_claim_card"]}},
            )
            self.write_artifacts(
                project_dir,
                [
                    {
                        "type": "metric_claim_card",
                        "status": "accepted",
                        "evidence_tag": "result_claim",
                        "source_refs": ["metric.md:1"],
                        "metric_claim": {"baseline": 10},
                    }
                ],
            )
            result = run_script("validate_stage.py", project_dir, "F15", "--json")
            self.assert_json_error(result, "metric_claim")


if __name__ == "__main__":
    unittest.main()
