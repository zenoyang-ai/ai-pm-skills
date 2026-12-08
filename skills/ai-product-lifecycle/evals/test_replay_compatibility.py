#!/usr/bin/env python3
"""Tests for explicit replay compatibility classification."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path


class ReplayCompatibilityTests(unittest.TestCase):
    @staticmethod
    def _file_hash(path: Path) -> str:
        return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()

    def test_every_manifest_is_classified_without_model_execution(self):
        from build_replay_compat_index import build_index
        from run_codex_replays import _tree_hash

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            matrix.mkdir()
            (matrix / "manifest.json").write_text('{"fixtures":[]}\n', encoding="utf-8")
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "SKILL.md").write_text("---\nname: demo\n---\n", encoding="utf-8")

            replayable = root / "runs" / "replayable"
            replayable.mkdir(parents=True)
            (replayable / "run-manifest.json").write_text(
                json.dumps(
                    {
                        "matrix_root": str(matrix),
                        "matrix_tree_hash": _tree_hash(matrix),
                        "skill_snapshot_path": str(snapshot),
                        "skill_snapshot_hash": _tree_hash(snapshot),
                    }
                ),
                encoding="utf-8",
            )
            archived = root / "runs" / "archived"
            archived.mkdir()
            (archived / "run-manifest.json").write_text(
                json.dumps({"matrix_root": str(matrix)}),
                encoding="utf-8",
            )

            result = build_index(root / "runs")

            self.assertEqual(result["manifest_count"], 2)
            statuses = {Path(item["manifest_ref"]).parent.name: item for item in result["entries"]}
            self.assertEqual(statuses["replayable"]["status"], "replayable")
            self.assertEqual(statuses["replayable"]["reasons"], [])
            self.assertEqual(statuses["archived"]["status"], "archive_only")
            self.assertIn("historical_snapshot_unavailable", statuses["archived"]["reasons"])
            self.assertFalse(any(root.rglob("raw_output.md")))

    def test_current_workspace_absolute_paths_relocate_cross_machine(self):
        import run_codex_replays as runner

        original = runner.EVAL_WORKSPACE
        try:
            runner.EVAL_WORKSPACE = "/new-machine/evaluation-workspace"
            relocated = runner._relocate_legacy_paths(
                runner.DEFAULT_EVAL_WORKSPACE + "/ai-product-lifecycle-workspace/iteration-11"
            )
        finally:
            runner.EVAL_WORKSPACE = original
        self.assertEqual(
            relocated,
            "/new-machine/evaluation-workspace/ai-product-lifecycle-workspace/iteration-11",
        )


if __name__ == "__main__":
    unittest.main()
