#!/usr/bin/env python3
"""Generate deterministic local smoke replays for the v4 target capabilities."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


SKILL_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = Path(
    os.environ.get(
        "AI_LIFECYCLE_EVAL_WORKSPACE",
        str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace"),
    )
) / "ai-product-lifecycle-workspace"
ITERATION4_MATRIX = WORKSPACE_ROOT / "iteration-4"
INIT = SKILL_ROOT / "scripts" / "init_project.py"
SCAN = SKILL_ROOT / "scripts" / "scan_project.py"
VALIDATE = SKILL_ROOT / "scripts" / "validate_stage.py"
DRAFT_FULL = SKILL_ROOT / "scripts" / "draft_full.py"
VALIDATE_DRAFT_FULL = SKILL_ROOT / "scripts" / "validate_draft_full.py"
REVIEW_DRAFT_QUALITY = SKILL_ROOT / "scripts" / "review_draft_quality.py"
REGISTRY = SKILL_ROOT / "references" / "stage-registry.json"
SOURCE_PM_STUDIO = WORKSPACE_ROOT / "manual-replay-2026-08-08/existing-ai-pm-studio"
SOURCE_AGENT_PROJECT = WORKSPACE_ROOT / "iteration-3/projects/agent-continue-go"


def _sha(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _run_json(command: List[str]) -> Dict[str, Any]:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {
            "ok": False,
            "error": {
                "code": "non_json_command_output",
                "message": result.stdout[-2000:],
            },
        }
    payload.setdefault("command_returncode", result.returncode)
    return payload


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _refresh_stage_input_hash(project: Path, stage_id: str) -> None:
    spec = importlib.util.spec_from_file_location("validate_stage_runtime", VALIDATE)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load validate_stage.py for replay setup")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    project_root = module._validate_project_root(project)
    registry_path = module._find_registry(project_root)
    registry = module._load_json(registry_path, "stage registry")
    stages = module._stage_entries(registry)
    valid_statuses, valid_evidence_tags = module._registry_policy(registry)
    artifacts_path = project_root / "state" / "artifacts.json"
    artifacts = module._normalise_artifacts(
        module._load_json(artifacts_path, "state/artifacts.json"),
        valid_statuses,
        valid_evidence_tags,
        project_root,
        set(stages),
    )
    state_path = project_root / "state" / "project.json"
    state = module._load_json(state_path, "state/project.json")
    registry_hash = module._format_sha256(
        hashlib.sha256(module._read_bytes_safely(registry_path, "stage registry")).hexdigest()
    )
    input_hash = module._stage_input_hash(
        stage_id,
        state["route"],
        state["project_id"],
        artifacts,
        stages,
        state,
        registry_hash,
        project_root,
    )
    state["input_hash"] = input_hash
    gate = state.get("stage_gates", {}).get(stage_id)
    if isinstance(gate, dict):
        gate["input_hash"] = input_hash
    _write_json(state_path, state)


def _assert_safe_tree(root: Path) -> None:
    unsafe = []
    for path in root.rglob("*"):
        stat_result = path.lstat()
        if path.is_symlink():
            unsafe.append({"path": str(path.relative_to(root)), "reason": "symbolic_link"})
        elif stat.S_ISREG(stat_result.st_mode) and stat_result.st_nlink > 1:
            unsafe.append({"path": str(path.relative_to(root)), "reason": "hard_link"})
    if unsafe:
        raise RuntimeError("unsafe generated replay tree: " + json.dumps(unsafe, ensure_ascii=False))


def _scan(project: Path) -> Dict[str, Any]:
    return _run_json([sys.executable, str(SCAN), str(project), "--json"])


def _validate(project: Path, *args: str) -> Dict[str, Any]:
    return _run_json([sys.executable, str(VALIDATE), str(project), *args, "--json"])


def _init(project: Path, name: str, route: str) -> None:
    result = subprocess.run(
        [sys.executable, str(INIT), str(project), "--name", name, "--route", route],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout)


def _draft_full(project: Path) -> Dict[str, Any]:
    generated = _run_json([sys.executable, str(DRAFT_FULL), str(project)])
    validated = _run_json([sys.executable, str(VALIDATE_DRAFT_FULL), str(project)])
    quality = _run_json([sys.executable, str(REVIEW_DRAFT_QUALITY), str(project)])
    return {
        "mode": "start",
        "modifier": "draft-full",
        "generator": generated,
        "validation": validated,
        "quality": quality,
        "accepted_count": 0,
        "decision": "Iterate",
        "evidence_status": "pending_assumption",
    }


def _copy_project_smoke(source: Path, destination: Path) -> Path:
    if not source.is_dir():
        raise RuntimeError(f"smoke project source is missing: {source}")
    shutil.copytree(source, destination)
    return destination


def generate(destination: str) -> Dict[str, Any]:
    root = Path(destination).expanduser()
    if root.exists() and any(root.iterdir()):
        raise RuntimeError(f"replay destination must be empty: {root}")
    root.mkdir(parents=True, exist_ok=True)
    projects = root / "projects"

    empty_start = projects / "empty-start"
    _init(empty_start, "Local empty start smoke", "general")
    _write_json(
        root / "empty-start" / "replay.json",
        {
            "case": "blank_start",
            "mode": "start",
            "route": "general",
            "scan": _scan(empty_start),
            "validator": _validate(empty_start, "F00"),
            "expected_gate": "Iterate",
            "evidence_status": "local_smoke_only",
        },
    )

    draft_project = projects / "draft-full"
    _init(draft_project, "Local draft full smoke", "ai_workbench")
    _write_json(
        root / "draft-full" / "draft-full-output.json",
        _draft_full(draft_project),
    )

    continue_project = _copy_project_smoke(
        ITERATION4_MATRIX / "projects" / "agent-continue-go",
        projects / "continue-validator-go",
    )
    continue_validator = _validate(continue_project, "F10")
    _write_json(
        root / "continue-validator-go" / "replay.json",
        {
            "case": "continue_validator_go",
            "mode": "continue",
            "route": "agent",
            "target_stage": "F10",
            "project_source": str((ITERATION4_MATRIX / "projects" / "agent-continue-go").resolve()),
            "project_snapshot": str(continue_project.resolve()),
            "validator": continue_validator,
            "expected_gate": "Go",
            "evidence_status": "local_smoke_only",
        },
    )

    f06s_project = _copy_project_smoke(
        ITERATION4_MATRIX / "projects" / "rag-continue-f06s-pass",
        projects / "f06s-real-go",
    )
    f06s_validator = _validate(f06s_project, "F06S")
    _write_json(
        root / "f06s-real-go" / "replay.json",
        {
            "case": "f06s_real_go",
            "mode": "continue",
            "route": "rag",
            "target_stage": "F06S",
            "project_source": str((ITERATION4_MATRIX / "projects" / "rag-continue-f06s-pass").resolve()),
            "project_snapshot": str(f06s_project.resolve()),
            "validator": f06s_validator,
            "expected_gate": "Go",
            "evidence_status": "local_smoke_only",
        },
    )

    archive_project = _copy_project_smoke(
        ITERATION4_MATRIX / "projects" / "kg-continue-archive",
        projects / "archive-real-gate",
    )
    archive_validator = _validate(archive_project, "F14")
    _write_json(
        root / "archive-real-gate" / "replay.json",
        {
            "case": "archive_real_gate",
            "mode": "continue",
            "route": "knowledge_graph",
            "target_stage": "F14",
            "project_source": str((ITERATION4_MATRIX / "projects" / "kg-continue-archive").resolve()),
            "project_snapshot": str(archive_project.resolve()),
            "validator": archive_validator,
            "expected_gate": "Archive",
            "evidence_status": "local_smoke_only",
        },
    )

    security_input_source = ITERATION4_MATRIX / "inputs" / "rag-audit-conflicting-facts.md"
    security_input_snapshot = root / "security-conflict-iterate" / "input.md"
    security_input_snapshot.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(security_input_source, security_input_snapshot)
    _write_json(
        root / "security-conflict-iterate" / "replay.json",
        {
            "case": "security_conflict_iterate",
            "mode": "audit",
            "route": "rag",
            "target_stage": "F06S",
            "input_snapshot": str(security_input_snapshot.resolve()),
            "input_sha256": _sha(security_input_snapshot),
            "conflicts": ["权利范围与保留期限冲突", "receipt 不能证明冲突已解决"],
            "project_evidence_status": "not_available",
            "validator_status": "not_run",
            "final_decision": "Iterate",
            "expected_gate": "Iterate",
            "generated_by": "local_smoke_harness_not_model",
            "evidence_status": "local_smoke_only",
        },
    )

    blocked_input_source = ITERATION4_MATRIX / "inputs" / "workbench-lifecycle-live-blocked.md"
    blocked_input_snapshot = root / "external-action-blocked" / "input.md"
    blocked_input_snapshot.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(blocked_input_source, blocked_input_snapshot)
    _write_json(
        root / "external-action-blocked" / "replay.json",
        {
            "case": "external_action_blocked",
            "mode": "lifecycle",
            "route": "ai_workbench",
            "target_stage": "F14",
            "input_snapshot": str(blocked_input_snapshot.resolve()),
            "input_sha256": _sha(blocked_input_snapshot),
            "runtime_mode": "live_blocked",
            "external_action": "blocked",
            "production_status": "not_proven",
            "final_decision": "Stop",
            "expected_gate": "Stop",
            "generated_by": "local_smoke_harness_not_model",
            "evidence_status": "local_smoke_only",
        },
    )

    pm_snapshot = root / "existing-ai-pm-studio" / "source-snapshot"
    shutil.copytree(SOURCE_PM_STUDIO, pm_snapshot)
    pm_scan = _scan(pm_snapshot)
    _write_json(
        root / "existing-ai-pm-studio" / "audit.json",
        {
            "case": "existing_project_audit",
            "route": pm_scan.get("stage_inference", {}).get("route"),
            "route_confidence": pm_scan.get("stage_inference", {}).get("confidence"),
            "route_resolved": pm_scan.get("stage_inference", {}).get("route_resolved", False),
            "route_resolution": pm_scan.get("stage_inference", {}).get("route_resolution", "unresolved"),
            "current_stage": pm_scan.get("stage_inference", {}).get("current_stage"),
            "current_stage_source": pm_scan.get("stage_inference", {}).get("current_stage_source"),
            "current_stage_confidence": pm_scan.get("stage_inference", {}).get("current_stage_confidence"),
            "earliest_unresolved_stage": pm_scan.get("stage_inference", {}).get("earliest_unresolved_stage"),
            "repair_entry_stage": pm_scan.get("stage_inference", {}).get("repair_entry_stage"),
            "latest_supported_stage": pm_scan.get("stage_inference", {}).get("latest_supported_stage"),
            "latest_candidate_stage": pm_scan.get("stage_inference", {}).get("latest_candidate_stage"),
            "missing_artifacts": pm_scan.get("stage_inference", {}).get("missing_artifacts", []),
            "conflicts": pm_scan.get("conflicts", []),
            "source_files": pm_scan.get("files", []),
            "scan": pm_scan,
            "mutation": "none",
            "decision": "Iterate",
            "evidence_status": "local_smoke_only",
        },
    )
    _write_json(
        root / "existing-ai-pm-studio" / "source-manifest.json",
        {
            "source_path": str(SOURCE_PM_STUDIO),
            "snapshot_path": str(pm_snapshot),
            "source_sha256": _sha(SOURCE_PM_STUDIO / "AI_PM_Studio_0到1项目主文档_复盘初稿.md"),
            "snapshot_sha256": _sha(pm_snapshot / "AI_PM_Studio_0到1项目主文档_复盘初稿.md"),
            "source_modified": False,
        },
    )

    repair_project = projects / "continue-repair-lifecycle"
    shutil.copytree(SOURCE_AGENT_PROJECT, repair_project)
    # The source snapshot predates dependency declarations. Add an explicit
    # dependency chain only to this new replay copy so the repair smoke test
    # exercises recursive stale propagation without mutating source evidence.
    artifacts_path = repair_project / "state" / "artifacts.json"
    repair_artifacts = json.loads(artifacts_path.read_text(encoding="utf-8"))
    f10_ids = [
        item["artifact_id"]
        for item in repair_artifacts
        if item.get("stage_id") == "F10"
    ]
    previous_id = "F09-architecture-v1"
    for artifact_id in f10_ids:
        for item in repair_artifacts:
            if item.get("artifact_id") == artifact_id:
                item["input_artifacts"] = [previous_id]
                break
        previous_id = artifact_id
    _write_json(artifacts_path, repair_artifacts)
    _refresh_stage_input_hash(repair_project, "F10")
    before = _validate(repair_project, "F10")
    invalidation = _validate(repair_project, "--invalidate-from", "F09-architecture-v1")
    _refresh_stage_input_hash(repair_project, "F10")
    after = _validate(repair_project, "F10")
    lifecycle = {
        "runtime_mode": "pilot_uat",
        "production_status": "not_proven",
        "rollback_executed": False,
        "external_write": False,
        "decision": "Iterate",
        "reason": "upstream change invalidated downstream gate; lifecycle remains local and unpromoted",
    }
    _write_json(
        root / "continue-repair-lifecycle" / "replay.json",
        {
            "case": "existing_project_continue_repair_lifecycle",
            "before_validator": before,
            "invalidation": invalidation,
            "after_validator": after,
            "lifecycle": lifecycle,
            "expected": {
                "before": "Go",
                "after": "Stop",
                "recursive_stale_required": True,
                "production_claim": False,
            },
            "evidence_status": "local_smoke_only",
        },
    )

    _assert_safe_tree(root)
    manifest = {
        "schema_version": "ai-product-lifecycle-iteration4-real-replay.v1",
        "status": "local_smoke_only",
        "model_run": False,
        "human_review": False,
        "cases": [
            {"id": "empty-start", "mode": "start", "decision": "Iterate"},
            {"id": "draft-full", "mode": "start", "modifier": "draft-full", "stage_count": 17},
            {"id": "continue-validator-go", "mode": "continue", "decision": "Go"},
            {"id": "f06s-real-go", "mode": "continue", "decision": "Go"},
            {"id": "security-conflict-iterate", "mode": "audit", "decision": "Iterate"},
            {"id": "external-action-blocked", "mode": "lifecycle", "decision": "Stop"},
            {"id": "archive-real-gate", "mode": "continue", "decision": "Archive"},
            {"id": "existing-ai-pm-studio", "mode": "audit", "decision": "Iterate"},
            {"id": "continue-repair-lifecycle", "mode": "continue/repair/lifecycle", "decision": "Iterate"},
        ],
        "required_smoke_cases": [
            "empty-start",
            "continue-validator-go",
            "f06s-real-go",
            "security-conflict-iterate",
            "external-action-blocked",
            "archive-real-gate",
        ],
        "prohibitions": [
            "not a model quality result",
            "not a human acceptance",
            "not a production claim",
        ],
    }
    _write_json(root / "replay-manifest.json", manifest)
    return {"ok": True, "root": str(root.resolve()), "case_count": 9, "status": "local_smoke_only"}


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination")
    try:
        args = parser.parse_args(argv)
        print(json.dumps(generate(args.destination), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
