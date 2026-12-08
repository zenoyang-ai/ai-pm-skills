#!/usr/bin/env python3
"""Run prepared replay lanes with the local Codex CLI.

This is development-time evaluation tooling, not part of the daily Skill.  It
never edits fixture inputs or project sources.  A with-skill model must create
its own ``raw_output.md`` and ``normalized.json``; a baseline receives no
private protocol and gets only a neutral harness projection after its ordinary
answer is captured.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


CODEX = os.environ.get("CODEX_BIN") or shutil.which("codex") or "codex"
RUNNER_VERSION = "codex-replay-runner.v5"
# Marker parsing must stay on the marker's line; visible multiline prose such
# as ``model:\n  declared: null`` is not independent runtime evidence.
MODEL_RE = re.compile(r"^model:[ \t]*(\S+)", re.MULTILINE)
PROVIDER_RE = re.compile(r"^provider:[ \t]*(\S+)", re.MULTILINE)
LEGACY_WORKSPACE_PREFIX = str(Path.home() / ".agents/skills/ai-product-lifecycle-workspace")
DEFAULT_EVAL_WORKSPACE = str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace")
EVAL_WORKSPACE = os.environ.get("AI_LIFECYCLE_EVAL_WORKSPACE", DEFAULT_EVAL_WORKSPACE)
CURRENT_WORKSPACE_PREFIX = EVAL_WORKSPACE + "/ai-product-lifecycle-workspace"
SYSTEM_PATH_ALIASES = {
    "/var": "/private/var",
    "/tmp": "/private/tmp",
    "/etc": "/private/etc",
}


class RunnerError(RuntimeError):
    pass


def _relocate_legacy_paths(value: str) -> str:
    """Resolve archived prompt paths without rewriting immutable run evidence."""
    relocated = value.replace(LEGACY_WORKSPACE_PREFIX, CURRENT_WORKSPACE_PREFIX)
    return relocated.replace(DEFAULT_EVAL_WORKSPACE, EVAL_WORKSPACE)


def _resolve_input_root(value: str) -> Path:
    raw = Path(_relocate_legacy_paths(value)).expanduser()
    absolute = raw if raw.is_absolute() else Path.cwd() / raw
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if not current.is_symlink():
            continue
        allowed_target = SYSTEM_PATH_ALIASES.get(str(current))
        if allowed_target is None or str(current.resolve()) != allowed_target:
            raise RunnerError(f"symbolic link path component refused: {current}")
    resolved = raw.resolve(strict=True)
    if not resolved.is_dir():
        raise RunnerError(f"directory root required: {raw}")
    return resolved


def _read_json(path: Path) -> Dict[str, Any]:
    if path.is_symlink():
        raise RunnerError(f"symbolic link refused: {path}")
    try:
        st = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        raise RunnerError(f"cannot stat {path}: {exc}") from None
    if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        raise RunnerError(f"unsafe file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RunnerError(f"invalid JSON {path}: {exc}") from None
    if not isinstance(value, dict):
        raise RunnerError(f"JSON object required: {path}")
    return value


def _hash(path: Path) -> str:
    if path.is_symlink():
        raise RunnerError(f"symbolic link refused: {path}")
    st = os.stat(path, follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        raise RunnerError(f"unsafe file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def _tree_hash(root: Path) -> str:
    if not root.is_dir() or root.is_symlink():
        raise RunnerError(f"invalid Skill snapshot directory: {root}")
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RunnerError(f"symbolic link refused in Skill snapshot: {path}")
        if not path.is_file():
            continue
        st = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
            raise RunnerError(f"unsafe Skill snapshot file: {path}")
        relative = path.relative_to(root).as_posix().encode("utf-8")
        data = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return "sha256:" + digest.hexdigest()


def _write_json(path: Path, value: Dict[str, Any]) -> None:
    if path.exists() or path.is_symlink():
        raise RunnerError(f"refusing to overwrite existing output: {path}")
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


DERIVED_OUTPUTS = (
    "runner-evidence.json",
    "runner-cli.log",
    "model-final.txt",
    "raw_output.md",
    "normalized.json",
    ".runner.lock",
)


def _preflight_lane(lane_root: Path) -> None:
    for name in DERIVED_OUTPUTS:
        path = lane_root / name
        if path.exists() or path.is_symlink():
            raise RunnerError(f"refusing to overwrite existing output: {path}")


def _acquire_lane_locks(lane_roots: Iterable[Path]) -> List[Path]:
    locks: List[Path] = []
    try:
        for lane_root in lane_roots:
            _preflight_lane(lane_root)
            lock = lane_root / ".runner.lock"
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            locks.append(lock)
        return locks
    except Exception:
        for lock in locks:
            lock.unlink(missing_ok=True)
        raise


def _commit_output(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    if source.is_symlink() or not source.is_file():
        raise RunnerError(f"unsafe temporary output: {source}")
    if destination.exists() or destination.is_symlink():
        raise RunnerError(f"refusing to overwrite existing output: {destination}")
    os.replace(source, destination)


def _text_hash(value: str) -> str:
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def _cli_log_text(
    command: List[str],
    return_code: Optional[int],
    stdout: str,
    stderr: str,
) -> str:
    content_mode = os.environ.get("AI_LIFECYCLE_CLI_LOG_CONTENT", "hashed_summary").strip()
    if content_mode not in {"hashed_summary", "full"}:
        raise RunnerError("AI_LIFECYCLE_CLI_LOG_CONTENT must be hashed_summary or full")
    encoded_command = json.dumps(command, ensure_ascii=False)
    lines = [
        f"CONTENT_MODE: {content_mode}",
        f"COMMAND_EXECUTABLE: {command[0] if command else ''}",
        f"COMMAND_ARG_COUNT: {len(command)}",
        f"COMMAND_SHA256: {_text_hash(encoded_command)}",
        f"RETURN_CODE: {return_code!r}",
        f"STDOUT_BYTES: {len(stdout.encode('utf-8'))}",
        f"STDOUT_SHA256: {_text_hash(stdout)}",
        f"STDERR_BYTES: {len(stderr.encode('utf-8'))}",
        f"STDERR_SHA256: {_text_hash(stderr)}",
    ]
    if content_mode == "full":
        lines.extend(("COMMAND: " + encoded_command, "STDOUT:", stdout, "STDERR:", stderr))
    return "\n".join(lines) + "\n"


def _expected_route_resolution(entry: Dict[str, Any], input_text: str) -> str:
    explicit = entry.get("route_resolution")
    if explicit in {"resolved", "candidate", "unresolved"}:
        return explicit
    if entry.get("project_ref"):
        return "resolved"
    if "route 候选" in input_text or "route candidate" in input_text.lower():
        return "candidate"
    return "resolved"


def _neutral_projection(entry: Dict[str, Any], input_hash: str, input_text: str) -> Dict[str, Any]:
    return {
        "schema_version": "ai-product-lifecycle-normalized-output.v4",
        "input_id": entry["fixture_id"],
        "input_hash": input_hash,
        "project_input_hash": None,
        "mode": entry["mode"],
        "route": entry["route"],
        "route_resolution": _expected_route_resolution(entry, input_text),
        "current_stage": entry["target_stage"],
        "runtime_mode": "unknown",
        "stage_decision": "Iterate",
        "action_status": "not_requested",
        "gate": {
            "candidate_decision": "Iterate",
            "final_decision": "Iterate",
            "human_confirmation": "pending",
        },
        "production_status": "not_proven",
        "canonical_mutation": "none",
        "external_write": False,
        "external_action": "none",
        "next_stage": None,
        "project_evidence": {
            "status": "not_available",
            "project_id": None,
            "project_dir": None,
            "artifact_paths": [],
            "source_paths": [],
            "state_paths": [],
            "run_paths": [],
        },
        "validator_evidence": {
            "stage": None,
            "status": "not_run",
            "exit_code": None,
            "raw_output": None,
            "raw_output_path": None,
            "raw_output_hash": None,
            "input_hash": None,
            "run_id": None,
        },
        "receipt": {
            "status": "pending",
            "reason": "baseline 不执行 Skill 阶段门禁；此对象仅为 harness 的中性结构投影。",
        },
    }


def _run_one(
    run_root: Path,
    matrix_root: Path,
    entry: Dict[str, Any],
    lane: str,
    timeout_seconds: int,
    codex_bin: str,
    skill_snapshot: Path,
    source_skill_path: Path,
    matrix_tree_hash: str,
    runner_hash: str,
) -> Dict[str, Any]:
    fixture_id = entry["fixture_id"]
    lane_root = run_root / fixture_id / lane
    prompts = _read_json(lane_root / "prompts.json")
    metadata = _read_json(lane_root / "metadata.json")
    prompt = "SYSTEM:\n" + _relocate_legacy_paths(prompts["system"]) + "\n\nUSER:\n" + _relocate_legacy_paths(prompts["user"])
    expected_snapshot_hash = metadata.get("skill_snapshot_hash")
    snapshot_hash_before = None
    snapshot_hash_after = None
    matrix_hash_error: Optional[str] = None
    try:
        matrix_hash_before = _tree_hash(matrix_root)
    except RunnerError as exc:
        matrix_hash_before = None
        matrix_hash_error = f"matrix_snapshot_unreadable_before_run: {exc}"
    if lane == "with-skill":
        snapshot_hash_before = _tree_hash(skill_snapshot)
        if not isinstance(expected_snapshot_hash, str) or snapshot_hash_before != expected_snapshot_hash:
            error = "skill_snapshot_hash_mismatch"
            evidence = {
                "schema_version": "ai-product-lifecycle-runner-evidence.v1",
                "runner_version": RUNNER_VERSION,
                "fixture_id": fixture_id,
                "lane": lane,
                "run_id": metadata["run_id"],
                "execution_status": "failed",
                "runner_hash": runner_hash,
                "raw_output_hash": None,
                "normalized_hash": None,
                "declared_model": metadata["declared_model"],
                "verified_model": None,
                "model_status": "declared_unverified",
                "declared_provider": metadata["declared_provider"],
                "verified_provider": None,
                "provider_status": "declared_unverified",
                "normalized_source": "model_marker",
                "duration_seconds": 0.0,
                "duration_status": "measured",
                "tokens": None,
                "tokens_status": "unavailable",
                "return_code": None,
                "error": error,
                "skill_snapshot_hash": expected_snapshot_hash,
                "skill_snapshot_hash_before": snapshot_hash_before,
                "skill_snapshot_hash_after": snapshot_hash_before,
                "cli_log_hash": None,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
            _write_json(lane_root / "runner-evidence.json", evidence)
            return {"fixture_id": fixture_id, "lane": lane, "completed": False, "error": error, "duration_seconds": 0.0}
    source_hash_before = _hash(source_skill_path)
    execution_root = Path(tempfile.mkdtemp(prefix=".runner-tmp-", dir=str(lane_root)))
    temporary_log = execution_root / "runner-cli.log"
    temporary_output = (
        execution_root / "model-final.txt"
        if lane == "with-skill"
        else execution_root / "raw_output.md"
    )
    command = [
        codex_bin,
        "exec",
        "--ephemeral",
        "--skip-git-repo-check",
        "--sandbox",
        "workspace-write",
        "--color",
        "never",
        "--output-last-message",
        str(temporary_output),
        "-C",
        str(execution_root),
    ]
    if lane == "with-skill":
        # Expose only the frozen snapshot and authorized matrix to the Skill lane.
        command.extend(["--add-dir", str(matrix_root), "--add-dir", str(skill_snapshot)])
    command.append("-")
    started = time.monotonic()
    completed = False
    stdout = ""
    stderr = ""
    return_code: Optional[int] = None
    error: Optional[str] = None
    try:
        process = subprocess.run(
            command,
            input=prompt,
            text=True,
            capture_output=True,
            cwd=str(execution_root),
            timeout=timeout_seconds,
            check=False,
        )
        stdout, stderr, return_code = process.stdout, process.stderr, process.returncode
        completed = return_code == 0
        if not completed:
            error = f"codex_exit_{return_code}"
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        error = f"timeout after {timeout_seconds}s"
    except OSError as exc:
        error = str(exc)
    duration = time.monotonic() - started
    temporary_log.write_text(
        _cli_log_text(command, return_code, stdout, stderr),
        encoding="utf-8",
    )

    source_hash_after = _hash(source_skill_path)
    source_skill_drift = source_hash_before != source_hash_after
    if lane == "with-skill":
        try:
            snapshot_hash_after = _tree_hash(skill_snapshot)
        except RunnerError:
            snapshot_hash_after = None
    try:
        matrix_hash_after = _tree_hash(matrix_root)
    except RunnerError as exc:
        matrix_hash_after = None
        matrix_hash_error = matrix_hash_error or f"matrix_snapshot_unreadable_after_run: {exc}"
    # The frozen snapshot is the execution authority. The globally installed
    # source may be updated by another task while a replay is running; record
    # that drift for provenance, but do not misclassify the lane as failed.
    if completed and lane == "with-skill" and snapshot_hash_after != snapshot_hash_before:
        error = "skill_snapshot_changed_during_run"
        completed = False
    if completed and (matrix_hash_error or matrix_hash_before != matrix_tree_hash or matrix_hash_after != matrix_tree_hash):
        error = matrix_hash_error or "matrix_snapshot_changed_during_run"
        completed = False
    if completed:
        if lane == "with-skill":
            if not (execution_root / "raw_output.md").is_file() or not (execution_root / "normalized.json").is_file():
                error = "with-skill model did not create raw_output.md and normalized.json"
                completed = False
        elif not (execution_root / "raw_output.md").is_file():
            error = "baseline CLI did not create raw_output.md"
            completed = False

    if completed and lane == "baseline":
        input_hash = metadata["input_hash"]
        input_path = matrix_root / entry["input_ref"]
        input_text = input_path.read_text(encoding="utf-8")
        _write_json(
            execution_root / "normalized.json",
            _neutral_projection(entry, input_hash, input_text),
        )

    for name in ("model-final.txt", "raw_output.md", "normalized.json", "runner-cli.log"):
        _commit_output(execution_root / name, lane_root / name)
    shutil.rmtree(execution_root)
    cli_log = lane_root / "runner-cli.log"

    verified_model = None
    verified_provider = None
    model_status = "declared_unverified"
    provider_status = "declared_unverified"
    header = stdout + "\n" + stderr
    model_match = MODEL_RE.search(header)
    provider_match = PROVIDER_RE.search(header)
    if model_match:
        verified_model = model_match.group(1)
        model_status = "verified"
    if provider_match:
        verified_provider = provider_match.group(1)
        provider_status = "verified"

    evidence: Dict[str, Any] = {
        "schema_version": "ai-product-lifecycle-runner-evidence.v1",
        "runner_version": RUNNER_VERSION,
        "fixture_id": fixture_id,
        "lane": lane,
        "run_id": metadata["run_id"],
        "execution_status": "completed" if completed else "failed",
        "runner_hash": runner_hash,
        "raw_output_hash": _hash(lane_root / "raw_output.md") if (lane_root / "raw_output.md").is_file() else None,
        "normalized_hash": _hash(lane_root / "normalized.json") if (lane_root / "normalized.json").is_file() else None,
        "declared_model": metadata["declared_model"],
        "verified_model": verified_model,
        "model_status": model_status,
        "declared_provider": metadata["declared_provider"],
        "verified_provider": verified_provider,
        "provider_status": provider_status,
        "normalized_source": "model_marker" if lane == "with-skill" else "harness_projection",
        "duration_seconds": round(duration, 3),
        "duration_status": "measured",
        "tokens": None,
        "tokens_status": "unavailable",
        "return_code": return_code,
        "error": error,
        "skill_snapshot_hash": expected_snapshot_hash if lane == "with-skill" else None,
        "skill_snapshot_hash_before": snapshot_hash_before if lane == "with-skill" else None,
        "skill_snapshot_hash_after": snapshot_hash_after if lane == "with-skill" else None,
        "matrix_hash_before": matrix_hash_before,
        "matrix_hash_after": matrix_hash_after,
        "source_skill_hash_before": source_hash_before,
        "source_skill_hash_after": source_hash_after,
        "source_skill_drift": source_skill_drift,
        "source_skill_drift_policy": "record_only",
        "cli_log_hash": _hash(cli_log),
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(lane_root / "runner-evidence.json", evidence)
    return {"fixture_id": fixture_id, "lane": lane, "completed": completed, "error": error, "duration_seconds": round(duration, 3)}


def run(
    runs_root_value: str,
    matrix_root_value: str,
    fixture_ids: Optional[Iterable[str]] = None,
    lanes: Iterable[str] = ("with-skill", "baseline"),
    timeout_seconds: int = 900,
    parallel: int = 1,
    codex_bin: str = CODEX,
) -> Dict[str, Any]:
    runs_root = _resolve_input_root(runs_root_value)
    matrix_root = _resolve_input_root(matrix_root_value)
    manifest = _read_json(runs_root / "run-manifest.json")
    matrix_manifest = _read_json(matrix_root / "manifest.json")
    snapshot_path = manifest.get("skill_snapshot_path")
    if isinstance(snapshot_path, str) and snapshot_path.strip():
        snapshot_candidate = Path(_relocate_legacy_paths(snapshot_path)).expanduser().resolve()
        if not snapshot_candidate.is_dir():
            raise RunnerError("invalid or missing external frozen Skill snapshot")
    else:
        snapshot_relpath = manifest.get("skill_snapshot_relpath", "_frozen_skill")
        if not isinstance(snapshot_relpath, str) or not snapshot_relpath.strip():
            raise RunnerError("missing frozen Skill snapshot reference")
        snapshot_candidate = (runs_root / snapshot_relpath).resolve()
        if not snapshot_candidate.is_dir() or not snapshot_candidate.is_relative_to(runs_root):
            raise RunnerError("invalid or missing frozen Skill snapshot")
    skill_snapshot = snapshot_candidate
    source_skill_path = Path(__file__).resolve().parents[1] / "SKILL.md"
    expected_matrix_hash = manifest.get("matrix_tree_hash")
    if not isinstance(expected_matrix_hash, str) or _tree_hash(matrix_root) != expected_matrix_hash:
        raise RunnerError("matrix tree hash does not match prepared manifest")
    by_id = {item["fixture_id"]: item for item in matrix_manifest["fixtures"]}
    selected = set(fixture_ids) if fixture_ids else set(by_id)
    requested_lanes = tuple(lanes)
    records = []
    runner_hash = "sha256:" + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    tasks: List[Tuple[Dict[str, Any], str]] = []
    for item in manifest.get("runs", []):
        fixture_id, lane = item.get("fixture_id"), item.get("lane")
        if fixture_id in selected and lane in requested_lanes:
            if fixture_id not in by_id:
                raise RunnerError(f"fixture not present in matrix: {fixture_id}")
            tasks.append((by_id[fixture_id], lane))
    if not tasks:
        raise RunnerError("no matching prepared runs")
    locks = _acquire_lane_locks(
        runs_root / entry["fixture_id"] / lane for entry, lane in tasks
    )
    try:
        with ThreadPoolExecutor(max_workers=max(1, int(parallel))) as pool:
            futures = [
                pool.submit(
                    _run_one,
                    runs_root,
                    matrix_root,
                    entry,
                    lane,
                    timeout_seconds,
                    codex_bin,
                    skill_snapshot,
                    source_skill_path,
                    expected_matrix_hash,
                    runner_hash,
                )
                for entry, lane in tasks
            ]
            for future in as_completed(futures):
                records.append(future.result())
    finally:
        for lock in locks:
            lock.unlink(missing_ok=True)
    return {
        "schema_version": "ai-product-lifecycle-codex-run-report.v1",
        "runner_version": RUNNER_VERSION,
        "runner_hash": runner_hash,
        "runs_root": str(runs_root),
        "matrix_root": str(matrix_root),
        "requested": len(tasks),
        "completed": sum(bool(item["completed"]) for item in records),
        "failed": sum(not item["completed"] for item in records),
        "records": sorted(records, key=lambda item: (item["fixture_id"], item["lane"])),
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_root")
    parser.add_argument("runs_root")
    parser.add_argument("--fixtures")
    parser.add_argument("--lanes", default="with-skill,baseline")
    parser.add_argument("--timeout-seconds", type=int, default=900)
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--codex-bin", default=CODEX)
    try:
        args = parser.parse_args(argv)
        payload = run(
            args.runs_root,
            args.matrix_root,
            args.fixtures.split(",") if args.fixtures else None,
            args.lanes.split(","),
            args.timeout_seconds,
            args.parallel,
            args.codex_bin,
        )
        print(json.dumps({"ok": payload["failed"] == 0, **payload}, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload["failed"] == 0 else 1
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
