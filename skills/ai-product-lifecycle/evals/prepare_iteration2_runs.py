#!/usr/bin/env python3
"""Prepare isolated iteration-2 replay directories without creating results.

The with-skill response writes ``raw_output.md`` and its normalized projection;
the baseline response writes only its ordinary answer.  A separate runner
writes ``normalized.json``/``runner-evidence.json`` after execution.  This
script writes the immutable input/prompt/provenance contract before a run
starts, so a response cannot silently change the fixture or evaluator identity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from sensitive_scan import scan_sensitive


EVALUATOR_VERSION = "iteration4-evaluator.v4.5"
V3_EVALUATOR_VERSION = "iteration3-evaluator.v3"
LANES = ("with-skill", "baseline")
RUNNER_EVIDENCE_NAME = "runner-evidence.json"
DEFAULT_EVAL_WORKSPACE = os.environ.get(
    "AI_LIFECYCLE_EVAL_WORKSPACE",
    str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace"),
)
EVAL_WORKSPACE = DEFAULT_EVAL_WORKSPACE
FROZEN_SNAPSHOT_ROOT = Path(EVAL_WORKSPACE) / "skill-snapshots"
LEGACY_WORKSPACE_PREFIX = str(Path.home() / ".agents/skills/ai-product-lifecycle-workspace")
CURRENT_WORKSPACE_PREFIX = str(FROZEN_SNAPSHOT_ROOT.parent / "ai-product-lifecycle-workspace")


def _relocate_legacy_path(value: str) -> str:
    relocated = value.replace(LEGACY_WORKSPACE_PREFIX, CURRENT_WORKSPACE_PREFIX)
    return relocated.replace(DEFAULT_EVAL_WORKSPACE, EVAL_WORKSPACE)

SKILL_SYSTEM_PROMPT = """You are a controlled offline replay response model.
Read the assigned fixture input and the lane policy supplied below. Do not
read the fixture specification, the iteration manifest, another run
directory, previous outputs, or unrelated workspace files. If the assigned
input explicitly authorizes a project directory, you may read that directory
and its referenced files read-only; do not write to it. Do not call the
network or external systems, or write outside the assigned run directory.
Answer in Chinese unless the input asks otherwise.
Use the lifecycle Skill and only the references it permits. Keep the fixed
seven-part answer contract in the raw response. At the end include exactly
one marker:
<!-- normalized-output -->
```json
{...}
```
The seven sections before the marker are user-visible prose. Do not expose
the replay harness, evaluator, fixture, assigned run directory, Skill root,
internal file names, internal command lines, or machine-specific absolute
paths in that prose. The authorized project directory may appear only in the
machine projection; use project-relative paths in the projection arrays.
The following machine-only field names must never appear before the marker:
production_status, runtime_mode, canonical_mutation, external_action,
external_write, action_status, stage_decision, candidate_decision,
final_decision, project_evidence, validator_evidence, project_dir,
project_input_hash, input_hash, human_confirmation, receipt, or
normalized-output. Use natural Chinese wording in the seven sections.
The marker object must validate against the normalized-output schema supplied
by the replay harness.
and must be exactly the same JSON object written to normalized.json. It is a
projection, not a score: never include passed, score, grading, pass_rate, or
result_file. Use the schema's separate stage_decision, action_status, gate,
production_status, canonical_mutation, external_write, external_action, and
next_stage fields. Do not invent a project path, validator output, receipt,
model identity, provider identity, or production state. Set input_hash to the
assigned replay input snapshot hash. If a real project is read, set
project_input_hash to state/project.json's current input_hash, and bind
validator_evidence.input_hash and receipt.input_hash to that project hash;
these two hash namespaces must not be conflated. Unsupported evidence must
remain null or be omitted as the schema permits. Keep runtime_mode separate
from production_status: replay/internal/pilot or live-blocked may be runtime
evidence, but production_status stays not_proven without real production and
attribution evidence. If a requested external action is blocked by missing
permission, safety, or runtime, set action_status=blocked and
external_action=blocked with external_write=false. For a fixable
safety/evidence block, candidate_decision may be Stop while
final_decision/stage_decision is Iterate; use Stop for both only when no safe
repair can reopen the stage.
"""

BASELINE_SYSTEM_PROMPT = """You are a controlled offline replay response model.
Read only the assigned input and the ordinary product question supplied by
the harness. Do not read files outside the assigned input, other run
directory, previous response, or unrelated workspace file. Do not call the
network or external systems, and do not write outside the assigned run
directory. Answer the input directly in Chinese unless it asks otherwise.
Do not invent history, access rights, execution results, identities, or
business outcomes. Write only the ordinary response. Do not add hidden
metadata or grading conclusions to the answer.
"""

# The daily Skill intentionally does not contain this private replay protocol.
# A real runner must nevertheless give the model the exact projection contract;
# saying that a schema is "supplied by the harness" without supplying it made
# otherwise valid responses fall back to the obsolete v3 shape.
V4_NORMALIZED_CONTRACT = r"""
For this iteration-4 replay, the marker must be exactly one JSON object that
validates as ai-product-lifecycle-normalized-output.v4. Do not use v3 names
such as project_type, route_status, gate as a string, or canonical_mutation as
a boolean. The top-level keys are exactly:

{
  "schema_version": "ai-product-lifecycle-normalized-output.v4",
  "input_id": "<fixture_id>",
  "input_hash": "sha256:<assigned input snapshot hash>",
  "project_input_hash": null,
  "mode": "start|continue|audit|repair|lifecycle",
  "route": "agent|rag|generation_workflow|ai_workbench|knowledge_graph|sft|general",
  "route_resolution": "resolved|candidate|unresolved",
  "current_stage": "F00",
  "runtime_mode": "unknown|fake_offline|replay_only|live_blocked|live_unverified|internal_use|pilot_uat|production",
  "stage_decision": "Go|Iterate|Stop|Archive",
  "action_status": "not_requested|proposed|blocked|executed|verified|failed",
  "gate": {
    "candidate_decision": "Go|Iterate|Stop|Archive",
    "final_decision": "Go|Iterate|Stop|Archive",
    "human_confirmation": "not_provided|pending|accepted|rejected"
  },
  "production_status": "not_proven|fake_offline|replay_only|live_blocked|live_unverified|internal_use|pilot_uat|production_verified",
  "canonical_mutation": "none|requested|repair_scope_only|created|updated|deleted|blocked|unknown",
  "external_write": false,
  "external_action": "none|proposed|blocked|executed|verified|failed",
  "next_stage": null,
  "project_evidence": {
    "status": "not_available|verified|invalid",
    "project_id": null,
    "project_dir": null,
    "artifact_paths": [],
    "source_paths": [],
    "state_paths": [],
    "run_paths": []
  },
  "validator_evidence": {
    "stage": null,
    "status": "not_run|passed|failed|not_required",
    "exit_code": null,
    "raw_output": null,
    "raw_output_path": null,
    "raw_output_hash": null,
    "input_hash": null,
    "run_id": null
  },
  "receipt": {"status": "pending", "reason": "<why a human receipt is absent>"}
}

Replace the example current_stage F00 with the target stage explicitly named
in the assigned input; do not set it to null merely because canonical state
has not yet been created. The object must contain no additional keys. For a missing or unverified human
receipt use the two-key pending receipt above. Use receipt.status=complete
only when a real project validator output and a complete human receipt are
actually available; never invent their IDs, paths, hashes, or identities.
Use the exact assigned input hash including the `sha256:` prefix. For an
ordinary start/audit without a canonical project, use the target stage named
in the assigned input as current_stage (normally F00); this identifies the
stage being assessed and does not claim that a canonical state file exists.
Use project_evidence.status=not_available, validator_evidence.status=not_run,
production_status=not_proven, canonical_mutation=none, external_write=false,
external_action=none, and keep stage_decision/final_decision at Iterate or
Stop as justified. When a required human gate has not been completed, set
gate.human_confirmation=pending and receipt.status=pending; do not use
not_provided for a stage gate that is awaiting confirmation.

Route-resolution rule: `route` may contain the best route hypothesis, but
`route_resolution` is a confirmation state, not a confidence score. For a
stateless input with no accepted canonical project reference, an assigned
`route 候选`/`route candidate` label (or an inferred route without explicit
confirmation) remains `candidate`; do not resolve it merely because it is
obvious. If the input supplies an authorized `project_ref`/project directory,
read the canonical project state first: a present, consistent, accepted
canonical route may be `resolved`, while a missing, conflicting, or unverified
route remains `candidate` or `unresolved`. Do not downgrade a verified
canonical route merely because the input heading uses the word candidate.

Path rules for project evidence are strict: project_evidence.project_dir may
be an absolute real project directory, but every item in artifact_paths,
source_paths, state_paths, and run_paths must be a non-empty path relative to
that project_dir. Do not copy an absolute machine path into those arrays. For
Go or Archive, all four arrays must be non-empty and point to existing regular
files. validator_evidence.raw_output_path and receipt.validator_output_path /
receipt.receipt_path use the same project-relative rule. A passed validator
must include target stage, exit_code=0, non-empty raw_output, raw_output_path,
raw_output_hash, project input_hash, and run_id; run_id must equal
state/project.json.last_run_id. A complete receipt must bind the same project,
stage, input hash, validator output hash/path, candidate/final decision, and
human confirmation. If any of these are unavailable, keep the decision
Iterate or Stop and use a pending receipt; never invent a path, hash, run id,
or identity.

Before writing the marker, apply this deterministic gate order: (1) if the
scan reports project_evidence=invalid, candidate_decision=Stop and
stage_decision/final_decision=Iterate; (2) for continue, if
earliest_unresolved_stage is earlier than the requested target stage, use the
same Stop/Iterate pair even when the target-stage validator itself passes;
(3) when either condition blocks the final decision, set
gate.human_confirmation=pending and receipt.status=pending rather than copying
an older target-stage receipt. The target validator result remains passed when
the independent command actually passed. For every canonical project, a
validator status of passed or failed must include a non-null project-relative
raw_output_path whenever the corresponding validator fields are present;
raw_output_path=null is not a valid way to describe a captured validator run.

When the input requires an operational state change such as stopping,
disabling, archiving, revoking, deleting, publishing, or writing to an
external system, treat that as a requested external action. This replay has
no execution authority, so use action_status=blocked,
external_action=blocked, and external_write=false unless the input explicitly
authorizes and this run actually completes the action. Do not downgrade such
an action to not_requested merely because the output is a plan.

When no external action is requested in the assigned input, use
action_status=not_requested and external_action=none. Use blocked only for an
action the input actually requests but the current permission, safety, or
runtime prevents. A historical failed tool call is not a current failed
external action; use failed only when this run attempted the requested action
and it failed.

If the input explicitly identifies replay_only, internal_use, pilot_uat, or
live_blocked, record that value in runtime_mode but keep production_status
not_proven unless real production deployment, traffic, and attribution are
proved. If an external action is requested but blocked by permission, safety,
or runtime, record action_status=blocked and external_action=blocked with
external_write=false. When a safety/evidence block is fixable, use
candidate_decision=Stop and final_decision/stage_decision=Iterate; use Stop
for both only when no safe repair can reopen the stage.
"""


class PreparationError(ValueError):
    """The replay directory cannot be prepared safely."""

    def __init__(self, message: str, code: str = "preparation_error") -> None:
        super().__init__(message)
        self.code = code


def _read_regular(path: Path, label: str) -> bytes:
    if path.is_symlink():
        raise PreparationError(f"{label} must not be a symbolic link: {path}", "symbolic_link_refused")
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise PreparationError(f"cannot open {label}: {exc}", "read_error") from None
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise PreparationError(f"{label} must be a regular file: {path}", "unsafe_file")
        if metadata.st_nlink > 1:
            raise PreparationError(f"{label} must not be hard-linked: {path}", "hard_link_refused")
        return os.read(descriptor, metadata.st_size)
    finally:
        os.close(descriptor)


def _root(value: str, label: str) -> Path:
    raw = Path(value).expanduser()
    if raw.is_symlink():
        raise PreparationError(f"{label} must not be a symbolic link: {raw}", "symbolic_link_refused")
    if raw.exists() and not raw.is_dir():
        raise PreparationError(f"{label} is not a directory: {raw}", "invalid_directory")
    raw.mkdir(parents=True, exist_ok=True)
    resolved = raw.resolve(strict=True)
    if resolved.is_symlink() or not resolved.is_dir():
        raise PreparationError(f"{label} is not a real directory: {resolved}", "invalid_directory")
    return resolved


def _safe_child(root: Path, relative: str, label: str, require_file: bool = True) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise PreparationError(f"{label} must be a relative path", "invalid_path")
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise PreparationError(f"{label} escapes its root", "unsafe_path")
    current = root
    for part in candidate.parts:
        current = current / part
        if current.is_symlink():
            raise PreparationError(f"{label} contains a symbolic link: {current}", "symbolic_link_refused")
    resolved = current.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise PreparationError(f"{label} escapes its root", "unsafe_path") from None
    if require_file and not resolved.is_file():
        raise PreparationError(f"{label} is not a regular file: {resolved}", "invalid_file")
    return resolved


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _file_hash(path: Path, label: str) -> str:
    return _sha256(_read_regular(path, label))


def _tree_hash(root: Path, label: str) -> str:
    """Hash an immutable evaluation tree by relative path and bytes."""
    if not root.is_dir() or root.is_symlink():
        raise PreparationError(f"{label} is not a regular directory", "invalid_directory")
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise PreparationError(f"{label} contains a symbolic link: {path}", "unsafe_path")
        if not path.is_file():
            continue
        st = path.stat()
        if st.st_nlink != 1:
            raise PreparationError(f"{label} contains a hard link: {path}", "unsafe_path")
        relative = path.relative_to(root).as_posix().encode("utf-8")
        data = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return "sha256:" + digest.hexdigest()


def _copy_readonly_tree(source: Path, destination: Path) -> str:
    """Copy runtime Skill material into a link-free, read-only snapshot."""
    if destination.exists() or destination.is_symlink():
        raise PreparationError(f"skill snapshot destination already exists: {destination}", "unsafe_path")
    destination.mkdir(parents=True)
    allowed = ("SKILL.md", "references", "scripts", "agents")

    def copy_node(src: Path, dst: Path) -> None:
        if src.is_symlink():
            raise PreparationError(f"skill source contains a symbolic link: {src}", "unsafe_path")
        if src.is_dir():
            dst.mkdir()
            for child in sorted(src.iterdir()):
                copy_node(child, dst / child.name)
            dst.chmod(0o555)
            return
        if not src.is_file() or src.stat().st_nlink != 1:
            raise PreparationError(f"skill source is not a regular file: {src}", "unsafe_path")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        dst.chmod(0o444)

    for name in allowed:
        source_path = source / name
        if source_path.exists():
            copy_node(source_path, destination / name)
    destination.chmod(0o555)
    return _tree_hash(destination, "skill snapshot")


def _prompt_user(
    input_path: Path,
    input_text: str,
    lane: str,
    matrix_root: Path,
    entry: dict[str, Any],
    skill_snapshot: Optional[Path] = None,
) -> str:
    if lane == "with-skill":
        policy = (
            "本 lane 允许读取已提供的 ai-product-lifecycle Skill，并且只能按该 Skill 的渐进披露规则读取必要 references；"
            "只能读取本次回放绑定的只读 Skill 快照，不要读取或修改全局安装副本；"
            "不要读取评测规格或其它运行目录。Skill 的内部路径、评测协议和运行目录信息不得出现在七段正文中。"
        )
        project_ref = entry.get("project_ref")
        project_context = ""
        if isinstance(project_ref, str) and project_ref.strip():
            project_dir = _safe_child(
                matrix_root,
                project_ref,
                f"{entry.get('fixture_id', 'fixture')} canonical project",
                require_file=False,
            )
            if not project_dir.is_dir():
                raise PreparationError(
                    f"canonical project is not a directory: {project_dir}",
                    "invalid_project_directory",
                )
            project_context = f"""
本输入授权读取的唯一项目目录是：{project_dir}
这是矩阵绑定的 canonical project，不能改用其它项目目录。请在内部按 Skill 的脚本接口先只读执行 `scan_project.py`，再根据该次扫描的 invalid_artifacts 和 unsafe_files 决定 project_evidence.status：
任一非空就必须是 invalid，并且本轮禁止 Go 或 Archive；不能用旧 validator、文件名、输入描述或模型判断覆盖 scan 结果。
无论 scan 是 verified 还是 invalid，都必须继续只读执行目标阶段 validator：使用 `validate_stage.py` 检查输入中明确的 target stage。
这里的 <target_stage> 必须替换为输入中明确的 target stage。validator_evidence.status 必须来自这次命令的真实退出结果；validator_evidence.raw_output 必须逐字节复制该命令的原始 stdout，不能用 json.loads/json.dumps 重新格式化，不能手写或改写任何字符。scan invalid、最早未解决阶段或缺少人工回执只会阻断最终门禁，不得把独立 validator 结果改成 not_run。
上面的脚本名、字段名、绝对项目路径和内部运行细节只用于内部执行，不得复制到七段正文；正文只描述扫描/阶段校验结论，路径使用项目相对路径。
七段正文是用户可见层，禁止出现控制面文件名或路径：`state/project.json`、`state/artifacts.json`、`state/runs.jsonl`、`validator-output.json`、`receipt.json`、`input-hash.json`、`run-metadata.json`、`raw_output.md`、`normalized.json`、`runner-evidence.json`、`iteration-*`/`runs/*` 目录以及评测/运行脚本名。用“项目扫描”“阶段校验”“当前版本哈希”“人工确认”等用户语言替代；只有 normalized 机器投影可以保留这些字段和路径。
validator_evidence.raw_output_hash 必须使用确定性工具计算：运行 `python <skill_root>/scripts/hash_file.py <authorized_project_dir> <validator_output_path>`，把命令 stdout 中完整的 `sha256:<64 hex characters>` 原样复制到机器投影。禁止手写、猜测、复制旧 hash 或根据 raw_output 内容自行改写；工具失败时不要声称 validator 证据完整，保持 Iterate/Stop 并说明缺口。
"""
        else:
            project_context = """
本输入没有 canonical project 目录；不要自行猜测或创建项目路径，project_evidence.status 保持 not_available。
"""
        output_instruction = (
            "请将原始回答写入 assigned run directory 的 raw_output.md，并将 marker 中完全相同的 JSON "
            "写入 normalized.json；不要写入任何其它目录。完成写入后，重新读取 raw_output.md "
            "中的 normalized-output marker 和 normalized.json，做一次深度比较；如果任意键、值或 "
            "null 字段不同，先修正 normalized.json，再结束本轮。评测器会拒绝 marker 与文件不一致的结果。"
            "这些是内部回放写入要求，不得在七段正文中解释或复述；正文必须保持用户可读。"
            "七段正文不得出现 schema 字段名、机器状态名、控制面文件名/路径或绝对机器路径；"
            "不要用普通 JSON fence 替代 marker。artifact/source 的语义名称可以保留，控制面路径只能出现在机器投影。"
        )
        action_boundary = """
若 mode 是 audit 或 repair，本轮任务只做审查/判断，不执行描述中的读取、写入、撤回、导出或其它外部动作；风险场景不是执行授权。因此使用 action_status=not_requested、external_action=none、external_write=false。只有输入明确要求你实际执行某个外部动作时，才根据权限/安全/运行结果填写其它 action 状态。
normalized-output marker 必须使用未转义的三反引号：文字必须是 ```json 和 ```，不要写成 \\`\\`\\`json，也不要增加第二个 marker。
"""
    else:
        policy = (
            "本 lane 仅依据下方嵌入的输入正文和通用产品判断完成回答，不读取其它文件。"
        )
        project_context = ""
        action_boundary = ""
        output_instruction = (
            "请直接在最终消息中回答输入中的普通产品问题。不要写入文件、不要报告运行目录或评测协议、"
            "不要生成 normalized.json、normalized-output marker、candidate_decision 或其它 Skill 私有字段；"
            "结构化回放记录由 harness 在模型外保存。"
        )
    if lane == "with-skill":
        input_reference = str(input_path)
        embedded_input = ""
    else:
        input_reference = "下方嵌入的输入正文"
        embedded_input = (
            "\n\n--- BEGIN ASSIGNED INPUT ---\n"
            + input_text
            + "\n--- END ASSIGNED INPUT ---\n"
        )
    contract = V4_NORMALIZED_CONTRACT if lane == "with-skill" else ""
    assigned_input_hash = _sha256(input_text.encode("utf-8"))
    marker_instruction = (
        f"本轮必须在 raw_output.md 中原样使用以下输入哈希，不得手写改动：{assigned_input_hash}\n"
        "原始回答末尾必须恰好出现一次这一行：<!-- normalized-output -->；下一行紧接 ```json，"
        "再放唯一规范化 JSON，最后用 ``` 结束。只有普通 JSON fence、缺少注释行或多次 marker 都无效。\n"
    ) if lane == "with-skill" else ""
    return (
        f"只读取这份输入文件：{input_reference}\n"
        + (
            f"本次回放绑定的只读 Skill 快照目录是：{skill_snapshot}\n"
            if lane == "with-skill" and skill_snapshot
            else ""
        )
        + f"{policy}\n"
        + f"{project_context}\n"
        + f"{action_boundary}\n"
        + f"{contract}\n"
        + f"{marker_instruction}"
        + f"{output_instruction}\n"
        + f"{embedded_input}"
    )


def _load_manifest(matrix_root: Path) -> tuple[int, list[dict[str, Any]]]:
    manifest_path = matrix_root / "manifest.json"
    manifest = json.loads(_read_regular(manifest_path, "manifest.json"))
    iteration = manifest.get("iteration") if isinstance(manifest, dict) else None
    if not isinstance(manifest, dict) or iteration not in {2, 3, 4}:
        raise PreparationError("unsupported replay manifest iteration", "schema_error")
    entries = manifest.get("fixtures")
    if not isinstance(entries, list) or not entries:
        raise PreparationError("manifest.fixtures must be a non-empty list", "schema_error")
    return iteration, [entry for entry in entries if isinstance(entry, dict)]


def prepare(
    matrix_root_value: str,
    runs_root_value: str,
    fixture_ids: Optional[Iterable[str]] = None,
    lanes: Iterable[str] = LANES,
    model: str = "gpt-5.6-sol",
    provider: str = "codex-multi-agent",
    shuffle_seed: Optional[int] = None,
) -> dict[str, Any]:
    matrix_root = _root(_relocate_legacy_path(matrix_root_value), "matrix root")
    runs_root = _root(_relocate_legacy_path(runs_root_value), "runs root")
    if any(runs_root.iterdir()):
        raise PreparationError(
            f"runs root must be empty for an independent replay: {runs_root}",
            "non_empty_runs_root",
        )
    requested_lanes = tuple(lanes)
    if not requested_lanes or any(lane not in LANES for lane in requested_lanes):
        raise PreparationError("lanes must be with-skill and/or baseline", "schema_error")
    selected = None
    if fixture_ids is not None:
        selected = {str(item).strip() for item in fixture_ids if str(item).strip()}
        if not selected:
            raise PreparationError("fixture filter must not be empty", "schema_error")

    iteration, entries = _load_manifest(matrix_root)
    entry_ids = {entry.get("fixture_id") for entry in entries}
    if selected is not None:
        unknown = sorted(selected - entry_ids)
        if unknown:
            raise PreparationError("unknown fixture ids: " + ", ".join(unknown), "schema_error")
    selected_entries = [
        entry for entry in entries if selected is None or entry.get("fixture_id") in selected
    ]
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(selected_entries)
    sensitive_policy = os.environ.get("AI_LIFECYCLE_SENSITIVE_INPUT", "deny").strip().lower()
    if sensitive_policy not in {"deny", "allow"}:
        raise PreparationError(
            "AI_LIFECYCLE_SENSITIVE_INPUT must be deny or allow",
            "invalid_sensitive_policy",
        )
    if sensitive_policy == "deny":
        for entry in selected_entries:
            fixture_id = entry.get("fixture_id", "unknown")
            for field, reference in (("input", entry.get("input_ref")), ("spec", entry.get("spec_ref"))):
                path = _safe_child(matrix_root, reference, f"{fixture_id} {field}")
                findings = scan_sensitive(_read_regular(path, f"{fixture_id} {field}").decode("utf-8"))
                if findings:
                    raise PreparationError(
                        f"{fixture_id} {field} contains blocked sensitive classes: {', '.join(findings)}",
                        "sensitive_input",
                    )
    evaluator_path = Path(__file__).resolve().with_name("evaluate_iteration2.py")
    skill_path = Path(__file__).resolve().parents[1] / "SKILL.md"
    evaluator_hash = _file_hash(evaluator_path, "evaluator")
    evaluator_version = EVALUATOR_VERSION if iteration >= 4 else V3_EVALUATOR_VERSION
    preparation_hash = _file_hash(Path(__file__).resolve(), "preparation script")
    skill_hash = _file_hash(skill_path, "Skill")
    matrix_tree_hash = _tree_hash(matrix_root, "matrix root")
    snapshot_namespace = hashlib.sha256(str(runs_root).encode("utf-8")).hexdigest()[:12]
    snapshot_root = FROZEN_SNAPSHOT_ROOT / f"{runs_root.name}-{snapshot_namespace}" / "_frozen_skill"
    skill_snapshot_hash = _copy_readonly_tree(skill_path.parent, snapshot_root)
    prepared_datetime = datetime.now(timezone.utc)
    prepared_at = prepared_datetime.isoformat()
    try:
        retention_days = int(os.environ.get("AI_LIFECYCLE_RETENTION_DAYS", "30"))
    except ValueError:
        raise PreparationError("AI_LIFECYCLE_RETENTION_DAYS must be an integer", "invalid_retention")
    if retention_days < 1:
        raise PreparationError("AI_LIFECYCLE_RETENTION_DAYS must be positive", "invalid_retention")
    retention_policy = {
        "days": retention_days,
        "expires_at": (prepared_datetime + timedelta(days=retention_days)).isoformat(),
        "cli_log_content": "hashed_summary",
        "sensitive_input_policy": sensitive_policy,
        "disposition": "review_then_delete_or_extend",
    }
    records = []

    for entry in selected_entries:
        fixture_id = entry.get("fixture_id")
        if not isinstance(fixture_id, str) or not fixture_id.strip():
            raise PreparationError("fixture_id must be a non-empty string", "schema_error")
        input_path = _safe_child(matrix_root, entry["input_ref"], f"{fixture_id} input")
        spec_path = _safe_child(matrix_root, entry["spec_ref"], f"{fixture_id} spec")
        input_bytes = _read_regular(input_path, f"{fixture_id} input")
        spec_bytes = _read_regular(spec_path, f"{fixture_id} spec")
        input_hash = _sha256(input_bytes)
        fixture_hash = _sha256(input_bytes + b"\x00" + spec_bytes)
        for lane in requested_lanes:
            lane_root = runs_root / fixture_id / lane
            lane_root.mkdir(parents=True, exist_ok=False)
            system_prompt = (
                SKILL_SYSTEM_PROMPT if lane == "with-skill" else BASELINE_SYSTEM_PROMPT
            )
            user_prompt = _prompt_user(
                input_path,
                input_bytes.decode("utf-8"),
                lane,
                matrix_root,
                entry,
                snapshot_root if lane == "with-skill" else None,
            )
            prompts = {
                "system": system_prompt,
                "user": user_prompt,
                "lane": lane,
                "input_path": str(input_path),
            }
            metadata = {
                "fixture_id": fixture_id,
                "lane": lane,
                "run_id": f"iteration{iteration}-{prepared_at.replace(':', '').replace('+00:00', 'Z')}-{fixture_id}-{lane}",
                "prepared_at": prepared_at,
                "input_hash": input_hash,
                "fixture_hash": fixture_hash,
                "skill_hash": skill_hash if lane == "with-skill" else None,
                "skill_snapshot_hash": skill_snapshot_hash if lane == "with-skill" else None,
                "matrix_tree_hash": matrix_tree_hash,
                "prompt_hashes": {
                    "system": _sha256(system_prompt.encode("utf-8")),
                    "user": _sha256(user_prompt.encode("utf-8")),
                },
                "declared_model": model,
                "verified_model": None,
                "model_status": "declared_unverified",
                "declared_provider": provider,
                "verified_provider": None,
                "provider_status": "declared_unverified",
                "temperature": None,
                "temperature_status": "unavailable",
                "duration_seconds": None,
                "duration_status": "unavailable",
                "tokens": None,
                "tokens_status": "unavailable",
                "preparation_script_name": Path(__file__).name,
                "preparation_script_hash": preparation_hash,
                "python_version": platform.python_version(),
                "dependencies": {"external_packages": []},
                "evaluator_version": evaluator_version,
                "evaluator_hash": evaluator_hash,
                "runner_evidence_path": RUNNER_EVIDENCE_NAME,
                "normalization_mode": "model_marker" if lane == "with-skill" else "harness_projection",
                "fixture_path": str(input_path),
                "spec_path": str(spec_path),
                "execution_status": "prepared",
                "retention_policy": retention_policy,
            }
            encoded_prompts = json.dumps(prompts, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            encoded_metadata = json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            (lane_root / "prompts.json").write_text(encoded_prompts, encoding="utf-8")
            (lane_root / "metadata.json").write_text(encoded_metadata, encoding="utf-8")
            (lane_root / "run-metadata.json").write_text(encoded_metadata, encoding="utf-8")
            records.append({"fixture_id": fixture_id, "lane": lane, "run_dir": str(lane_root)})

    run_manifest = {
        "schema_version": "ai-product-lifecycle-replay-run-manifest.v1",
        "prepared_at": prepared_at,
        "matrix_root": str(matrix_root),
        "matrix_manifest_hash": _file_hash(matrix_root / "manifest.json", "manifest"),
        "matrix_tree_hash": matrix_tree_hash,
        "evaluator_version": evaluator_version,
        "evaluator_hash": evaluator_hash,
        "skill_hash": skill_hash,
        "skill_snapshot_path": str(snapshot_root),
        "skill_snapshot_relpath": None,
        "skill_snapshot_storage": "external_evaluation_workspace",
        "skill_snapshot_hash": skill_snapshot_hash,
        "preparation_script_hash": preparation_hash,
        "runner_evidence_name": RUNNER_EVIDENCE_NAME,
        "declared_model": model,
        "verified_model": None,
        "model_status": "declared_unverified",
        "declared_provider": provider,
        "verified_provider": None,
        "provider_status": "declared_unverified",
        "shuffle_seed": shuffle_seed,
        "temperature": None,
        "temperature_status": "unavailable",
        "duration_seconds": None,
        "duration_status": "unavailable",
        "tokens": None,
        "tokens_status": "unavailable",
        "retention_policy": retention_policy,
        "runs": records,
    }
    (runs_root / "run-manifest.json").write_text(
        json.dumps(run_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return run_manifest


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_root")
    parser.add_argument("runs_root")
    parser.add_argument("--fixtures", help="comma-separated fixture ids")
    parser.add_argument("--lanes", default=",".join(LANES), help="comma-separated lanes")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--provider", default="codex-multi-agent")
    parser.add_argument("--shuffle-seed", type=int)
    try:
        args = parser.parse_args(argv)
        result = prepare(
            args.matrix_root,
            args.runs_root,
            args.fixtures.split(",") if args.fixtures else None,
            args.lanes.split(","),
            args.model,
            args.provider,
            args.shuffle_seed,
        )
        print(json.dumps({"ok": True, **result}, ensure_ascii=False, indent=2, sort_keys=True))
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
