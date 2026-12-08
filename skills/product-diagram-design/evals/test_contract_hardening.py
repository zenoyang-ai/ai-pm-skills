#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for the shared renderer/IR/QA contract.

These tests intentionally describe the failures found while reviewing the F04
As-Is diagram.  They are kept beside the existing evaluation scripts so the
contract can be checked without touching any production project asset.
"""

import contextlib
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SKILL_ROOT / "evals"))

import qa_layout  # noqa: E402
import qa_semantic  # noqa: E402
import check_diagram  # noqa: E402
import regression_runner  # noqa: E402
import svgkit  # noqa: E402


def _write_yaml(path, value):
    import yaml

    path.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False),
                    encoding="utf-8")


def _render_graph(nodes, edges, height=700):
    """Render a small graph and return (diagram, node map)."""
    diagram = svgkit.Diagram()
    diagram.height = height
    node_map = {}
    for item in nodes:
        node = svgkit.Node(*item["box"], kind=item.get("type", "task"))
        node_map[item["id"]] = node
        shape = svgkit.rect_shape(node, "primary")
        texts = svgkit.node_texts(node, item["title"], item.get("detail"))
        diagram.add_node(node, shape, item["id"], item.get("type", "task"), texts)
    for edge in edges:
        frm = node_map[edge["from"]]
        to = node_map[edge["to"]]
        pts = svgkit.route_between(frm, to)
        diagram.add_edge(pts, edge.get("type", "control"), edge.get("label"),
                         rid=edge.get("id"), frm=edge["from"], to=edge["to"],
                         path_role=edge.get("path_role"))
    return diagram, node_map


def _simple_ir(nodes, edges, **diagram):
    return {
        "diagram": {"type": "flowchart", "target_surface": "proposal", **diagram},
        "nodes": nodes,
        "edges": edges,
    }


def _simple_swimlane_ir(nodes, edges, lanes=None, stages=None, **diagram):
    ir = {
        "diagram": {"type": "swimlane", "target_surface": "proposal", **diagram},
        "lanes": lanes or [{"id": "ops", "owner": "运营"}],
        "nodes": nodes,
        "edges": edges,
    }
    if stages is not None:
        ir["stages"] = stages
    return ir


def _write_role_svg(path, design_w=1400, design_h=700,
                    title_font=24, node_font=18, desc_font=14, edge_font=12):
    """Write a text-only SVG whose role sizes are explicit for surface tests."""
    path.write_text(
        f'''<svg xmlns="http://www.w3.org/2000/svg" width="{design_w}" height="{design_h}"
viewBox="0 0 {design_w} {design_h}">
<text class="gtitle" x="20" y="40" font-size="{title_font}">标题</text>
<text class="n-title" x="20" y="80" font-size="{node_font}">节点标题</text>
<text class="n-desc" x="20" y="120" font-size="{desc_font}">节点描述</text>
<text class="elabel" x="20" y="160" font-size="{edge_font}">边标签</text>
</svg>''',
        encoding="utf-8",
    )


class ContractHardeningTests(unittest.TestCase):
    def test_swimlane_contract_has_shared_label_and_route_defaults(self):
        swimlane = svgkit.CONTRACT["swimlane"]
        self.assertEqual(swimlane["max_lanes"], 7)
        self.assertEqual(swimlane["decision_gap_min"], 36)
        self.assertEqual(swimlane["edge_label"]["min_width"],
                         svgkit.EDGE_LABEL_MIN_WIDTH)
        self.assertEqual(swimlane["edge_label"]["horizontal_padding"],
                         svgkit.EDGE_LABEL_HORIZONTAL_PADDING)
        self.assertFalse(swimlane["route"]["visible_geometry_junction"])

    def test_swimlane_vocabulary_matches_semantic_ir_and_validator(self):
        expected_execution = {
            "serial_required", "independent_reorderable", "parallel"
        }
        expected_concurrency = {"none", "declared"}
        self.assertEqual(set(qa_semantic.BRANCH_EXECUTIONS), expected_execution)
        self.assertEqual(set(qa_semantic.BRANCH_CONCURRENCY), expected_concurrency)

        semantic_ir = (SKILL_ROOT / "references" / "semantic-ir.md").read_text(
            encoding="utf-8")
        routing = (SKILL_ROOT / "references" / "swimlane-routing.md").read_text(
            encoding="utf-8")
        for token in expected_execution | expected_concurrency:
            self.assertIn(token, semantic_ir)
            self.assertIn(token, routing)
        self.assertIn("edges[].type", semantic_ir)
        self.assertIn("edges[].type", routing)
        self.assertNotIn("execution: reorderable", routing)
        self.assertNotIn("execution: independent", routing)
        self.assertIn("edges[].path_role", semantic_ir)
        self.assertIn("edges[].path_role", routing)
        self.assertNotIn("第二套 P0/P1/P2", routing)
        self.assertNotIn("每个人类等待都有超时", semantic_ir)

        for rel in ("SKILL.md", "references/diagram-routing.md",
                    "references/type-swimlane.md", "references/swimlane-routing.md"):
            content = (SKILL_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("Handoff 数 ≥ 2", content)

    def test_shared_node_text_group_is_vertically_centered(self):
        node = svgkit.Node(0, 0, 240, 100)
        rendered = svgkit.node_texts(node, "主标题", lines_desc=["第一行", "第二行"])
        self.assertEqual(rendered.count('dominant-baseline="middle"'), 3)
        text_lines = re.findall(
            r'<text[^>]*y="([\d.]+)"[^>]*font-size="([\d.]+)"', rendered)
        self.assertEqual(len(text_lines), 3)
        ink_top = min(float(y) - float(font) / 2 for y, font in text_lines)
        ink_bottom = max(float(y) + float(font) / 2 for y, font in text_lines)
        self.assertAlmostEqual((ink_top + ink_bottom) / 2, node.cy, delta=0.1)

    def test_shared_palette_keeps_small_secondary_text_readable(self):
        def luminance(hex_color):
            rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                      for v in rgb]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        fg = luminance(svgkit.C["muted"])
        bg = luminance(svgkit.C["blue_bg"])
        ratio = (max(fg, bg) + 0.05) / (min(fg, bg) + 0.05)
        self.assertGreaterEqual(ratio, 4.5)

    def test_fit_wrap_marks_truncation_instead_of_silently_dropping_lines(self):
        title = "这是一个需要被明确截断的超长节点标题，不能静默丢字"
        lines = svgkit.fit_wrap(title, box_w=100, font=16)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"), lines)

    def test_one_click_check_applies_target_surface_gate(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束",
             "importance": "primary", "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "surface.svg"
            ir_path = root / "surface.yaml"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(nodes, edges))
            ok, detail = check_diagram._surface_gate(str(ir_path), str(svg_path))
            self.assertTrue(ok, detail)
            self.assertEqual(detail["target_surface"], "proposal")

            ir = _simple_ir(nodes, edges)
            ir["diagram"].pop("target_surface")
            _write_yaml(ir_path, ir)
            ok, detail = check_diagram._surface_gate(str(ir_path), str(svg_path))
            self.assertFalse(ok)
            self.assertIn("target_surface", detail["fail_reason"])

    def test_deck_surface_gate_accounts_for_height_without_rejecting_proposal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / "tall.svg"
            ir_path = root / "tall.yaml"
            _write_role_svg(svg_path, design_h=1480)
            _write_yaml(ir_path, {"diagram": {"type": "flowchart",
                                                "target_surface": "deck"}})

            ok, detail = check_diagram._surface_gate(str(ir_path), str(svg_path))
            self.assertFalse(ok, detail)
            self.assertEqual(detail["target_height"], 660)
            self.assertFalse(detail["fits_box"])

            _write_yaml(ir_path, {"diagram": {"type": "flowchart",
                                                "target_surface": "proposal"}})
            ok, proposal_detail = check_diagram._surface_gate(
                str(ir_path), str(svg_path))
            self.assertTrue(ok, proposal_detail)
            self.assertEqual(proposal_detail["target_surface"], "proposal")

    def test_landscape_deck_fits_surface_box(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / "landscape.svg"
            ir_path = root / "landscape.yaml"
            _write_role_svg(svg_path, design_h=700)
            _write_yaml(ir_path, {"diagram": {"type": "flowchart",
                                                "target_surface": "deck"}})

            ok, detail = check_diagram._surface_gate(str(ir_path), str(svg_path))
            self.assertTrue(ok, detail)
            self.assertEqual(detail["target_height"], 660)
            self.assertTrue(detail["fits_box"])

    def test_fan_out_fan_in_is_not_reported_as_a_snake_chain(self):
        nodes = []
        for index, x in enumerate((100, 1100, 100, 1100), start=1):
            nodes.append({"id": f"b{index}", "type": "task", "title": f"分支{index}",
                          "importance": "primary", "path_role": "happy_path",
                          "box": (x, 100 + index * 70, 100, 40)})
        nodes.insert(0, {"id": "entry", "type": "task", "title": "入口",
                         "importance": "primary", "path_role": "happy_path",
                         "box": (650, 30, 100, 40)})
        nodes.append({"id": "join", "type": "task", "title": "汇总",
                      "importance": "primary", "path_role": "happy_path",
                      "box": (650, 440, 100, 40)})
        edges = []
        for index in range(1, 5):
            edges.append({"from": "entry", "to": f"b{index}"})
        for index in range(1, 5):
            edges.append({"from": f"b{index}", "to": "join"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=550)
            svg_path = root / "fanout.svg"
            ir_path = root / "fanout.yaml"
            report_path = root / "layout.json"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(nodes, edges))
            with contextlib.redirect_stdout(io.StringIO()):
                qa_layout.run(str(ir_path), str(svg_path), str(report_path))
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertFalse(any("[layout][snake]" in warning
                                 for warning in report["warnings"]))

    def test_linear_zigzag_still_gets_snake_warning(self):
        nodes = []
        xs = (100, 1000, 100, 1000, 100)
        for index, x in enumerate(xs):
            nodes.append({"id": f"n{index}", "type": "task", "title": f"步骤{index}",
                          "importance": "primary", "path_role": "happy_path",
                          "box": (x, 40 + index * 100, 100, 40)})
        edges = [{"from": f"n{index}", "to": f"n{index + 1}"}
                 for index in range(len(nodes) - 1)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=600)
            svg_path = root / "zigzag.svg"
            ir_path = root / "zigzag.yaml"
            report_path = root / "layout.json"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(nodes, edges))
            with contextlib.redirect_stdout(io.StringIO()):
                qa_layout.run(str(ir_path), str(svg_path), str(report_path))
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(any("[layout][snake]" in warning
                                for warning in report["warnings"]))

    def test_invalid_branch_execution_semantics_fail_semantic_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "end", "type": "end", "title": "结束"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_ir(nodes, edges, branch_groups=[{
            "id": "checks", "entry": "start", "join": "end",
            "execution": "maybe_parallel", "branches": ["a", "b"],
        }])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid-branch.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)

    def test_invalid_view_and_evidence_scope_fail_semantic_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "end", "type": "end", "title": "结束"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_ir(nodes, edges, view_mode="not_a_view", evidence_scope="not_evidence")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid-boundary.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)

    def test_invalid_relation_traceability_mode_fails_semantic_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "end", "type": "end", "title": "结束"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_ir(nodes, edges, relation_traceability="sometimes")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid-relations.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)

    def test_swimlane_node_missing_lane_fails_semantic_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始", "lane": "ops"},
            {"id": "end", "type": "end", "title": "结束", "importance": "primary"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_swimlane_ir(nodes, edges)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "swimlane-missing-lane.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(any("missing lane" in issue for issue in report["issues"]))

    def test_swimlane_unknown_lane_fails_semantic_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始", "lane": "ops"},
            {"id": "end", "type": "end", "title": "结束", "importance": "primary",
             "lane": "ghost"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_swimlane_ir(nodes, edges)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "swimlane-unknown-lane.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(any("unknown lane" in issue for issue in report["issues"]))

    def test_same_lane_handoff_true_fails_semantic_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始", "lane": "ops"},
            {"id": "end", "type": "end", "title": "结束", "importance": "primary",
             "lane": "ops"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control",
                  "label": "交给运营确认", "handoff": True}]
        ir = _simple_swimlane_ir(nodes, edges)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "swimlane-same-lane-handoff.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(any("same lane" in issue for issue in report["issues"]))

    def test_swimlane_lane_missing_owner_fails(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始", "lane": "ops"},
            {"id": "end", "type": "end", "title": "结束", "importance": "primary",
             "lane": "ops"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_swimlane_ir(nodes, edges, lanes=[{"id": "ops"}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "swimlane-missing-owner.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(any("owner" in issue for issue in report["issues"]))

    def test_node_unknown_stage_fails(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始", "lane": "ops",
             "stage": "s1"},
            {"id": "end", "type": "end", "title": "结束", "importance": "primary",
             "lane": "ops", "stage": "ghost"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        ir = _simple_swimlane_ir(
            nodes, edges, lanes=[{"id": "ops", "owner": "运营"}],
            stages=[{"id": "s1", "label": "触发"}],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "swimlane-unknown-stage.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(any("stage" in issue for issue in report["issues"]))

    def test_multiple_primary_ends_fail_but_exception_ends_are_allowed(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "done", "type": "end", "title": "完成", "importance": "primary"},
            {"id": "blocked", "type": "end", "title": "阻断", "importance": "secondary",
             "path_role": "exception"},
            {"id": "done2", "type": "end", "title": "另一个完成", "importance": "primary"},
        ]
        edges = [
            {"id": "e1", "from": "start", "to": "done", "type": "control"},
            {"id": "e2", "from": "start", "to": "blocked", "type": "exception"},
            {"id": "e3", "from": "start", "to": "done2", "type": "control"},
        ]
        ir = _simple_ir(nodes, edges)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "multiple-primary-ends.yaml"
            report_path = Path(tmp) / "semantic.json"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path), str(report_path))
            self.assertNotEqual(result, 0)

    def test_strict_terminal_semantics_require_a_role_on_every_end(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "done", "type": "end", "title": "完成", "importance": "primary"},
            {"id": "blocked", "type": "end", "title": "阻断", "importance": "secondary"},
        ]
        edges = [
            {"id": "e1", "from": "start", "to": "done", "type": "control"},
            {"id": "e2", "from": "start", "to": "blocked", "type": "exception"},
        ]
        ir = _simple_ir(nodes, edges, terminal_semantics="required")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "terminal-missing.yaml"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertNotEqual(result, 0)

    def test_strict_terminal_semantics_reject_unknown_role(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "done", "type": "end", "title": "完成", "importance": "primary",
             "terminal_role": "maybe_done"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "done", "type": "control"}]
        ir = _simple_ir(nodes, edges, terminal_semantics="required")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "terminal-invalid.yaml"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertNotEqual(result, 0)

    def test_invalid_terminal_role_fails_even_in_legacy_optional_mode(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "done", "type": "end", "title": "完成", "importance": "primary",
             "terminal_role": "not_a_terminal_role"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "done", "type": "control"}]
        ir = _simple_ir(nodes, edges)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "terminal-invalid-legacy.yaml"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertNotEqual(result, 0)

    def test_strict_terminal_semantics_do_not_require_normal_completion(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "blocked", "type": "end", "title": "阻断", "importance": "primary",
             "terminal_role": "blocked"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "blocked", "type": "exception"}]
        ir = _simple_ir(nodes, edges, terminal_semantics="required")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "terminal-blocked.yaml"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertEqual(result, 0)

    def test_relation_metadata_is_emitted_and_checked(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始", "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束", "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "r1", "from": "start", "to": "end", "type": "control",
                  "label": "继续"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "relation.svg"
            ir_path = root / "relation.yaml"
            diagram.write(svg_path)
            ir = _simple_ir(nodes, edges, relation_traceability="required")
            _write_yaml(ir_path, ir)
            svg = svg_path.read_text(encoding="utf-8")
            self.assertIn('data-relation-id="r1"', svg)
            self.assertIn('data-from="start"', svg)
            self.assertIn('data-to="end"', svg)
            self.assertRegex(svg, r'<g[^>]*data-relation-id="r1"')

            import qa_relations
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(qa_relations.run(str(ir_path), str(svg_path)), 0)

            mismatched_title_svg = svg.replace(
                '>开始</text>', '>错误节点标题</text>', 1)
            svg_path.write_text(mismatched_title_svg, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(
                    qa_relations.run(str(ir_path), str(svg_path)), 0)

            mismatched_label_svg = svg.replace(
                '>继续</text>', '>错误标签</text>', 1)
            svg_path.write_text(mismatched_label_svg, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(
                    qa_relations.run(str(ir_path), str(svg_path)), 0)

            detached_label_svg = svg.replace(
                'data-role="edge-label" data-relation-id="r1"',
                'data-role="edge-label" data-relation-id="ghost"', 1)
            svg_path.write_text(detached_label_svg, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(qa_relations.run(str(ir_path), str(svg_path)), 0)

            node = re.search(r'<g class="node" data-id="start".*?</g>', svg, re.S)
            self.assertIsNotNone(node)
            duplicate_node_svg = svg.replace(
                '\n</g>\n</svg>\n',
                f'\n{node.group(0)}\n</g>\n</svg>\n', 1)
            svg_path.write_text(duplicate_node_svg, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(qa_relations.run(str(ir_path), str(svg_path)), 0)

            svg_path.write_text(svg, encoding="utf-8")
            ir["edges"][0]["id"] = "r2"
            _write_yaml(ir_path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(qa_relations.run(str(ir_path), str(svg_path)), 0)

    def test_edge_path_role_is_emitted_and_mixed_fanout_cannot_be_guessed(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "importance": "primary", "path_role": "happy_path"},
            {"id": "normal", "type": "task", "title": "正常分支",
             "importance": "secondary", "path_role": "secondary"},
            {"id": "feedback", "type": "task", "title": "反馈分支",
             "importance": "secondary", "path_role": "feedback"},
            {"id": "end", "type": "end", "title": "完成",
             "importance": "primary", "path_role": "happy_path"},
        ]
        edges = [
            {"id": "start_normal", "from": "start", "to": "normal",
             "type": "control"},
            {"id": "start_feedback", "from": "start", "to": "feedback",
             "type": "data", "path_role": "feedback"},
            {"id": "normal_end", "from": "normal", "to": "end",
             "type": "control"},
            {"id": "feedback_end", "from": "feedback", "to": "end",
             "type": "data", "path_role": "feedback"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mixed-fanout.yaml"
            _write_yaml(path, _simple_ir(
                nodes, edges, relation_traceability="required"))
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertNotEqual(result, 0)

            render_nodes = [dict(node, box=(600, 40 + i * 100, 100, 40))
                            for i, node in enumerate(nodes)]
            diagram, _ = _render_graph(render_nodes, [edges[1]], height=500)
            svg_path = Path(tmp) / "path-role.svg"
            diagram.write(svg_path)
            self.assertIn('data-path-role="feedback"',
                          svg_path.read_text(encoding="utf-8"))

    def test_strict_mixed_fanout_with_zero_edge_roles_fails_optional_legacy_passes(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "importance": "primary", "path_role": "happy_path"},
            {"id": "normal", "type": "task", "title": "正常分支",
             "importance": "secondary", "path_role": "secondary"},
            {"id": "feedback", "type": "task", "title": "反馈分支",
             "importance": "secondary", "path_role": "feedback"},
            {"id": "end", "type": "end", "title": "完成",
             "importance": "primary", "path_role": "happy_path"},
        ]
        edges = [
            {"id": "start_normal", "from": "start", "to": "normal",
             "type": "control"},
            {"id": "start_feedback", "from": "start", "to": "feedback",
             "type": "data"},
            {"id": "normal_end", "from": "normal", "to": "end",
             "type": "control"},
            {"id": "feedback_end", "from": "feedback", "to": "end",
             "type": "data"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mixed-fanout-zero-roles.yaml"
            strict_ir = _simple_ir(nodes, edges, relation_traceability="required")
            _write_yaml(path, strict_ir)
            with contextlib.redirect_stdout(io.StringIO()):
                strict_result = qa_semantic.run(str(path))
            self.assertNotEqual(strict_result, 0)

            strict_ir["diagram"]["relation_traceability"] = "optional"
            _write_yaml(path, strict_ir)
            with contextlib.redirect_stdout(io.StringIO()):
                optional_result = qa_semantic.run(str(path))
            self.assertEqual(optional_result, 0)

    def test_waiting_terminal_does_not_require_invented_timeout(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始"},
            {"id": "wait", "type": "end", "title": "等待确认",
             "importance": "primary", "terminal_role": "waiting"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "wait", "type": "control"}]
        ir = _simple_ir(nodes, edges, terminal_semantics="required")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "waiting-without-timeout.yaml"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertEqual(result, 0)

    def test_cross_lane_data_is_not_automatically_a_handoff(self):
        nodes = [
            {"id": "start", "lane": "ops", "type": "start", "title": "提交"},
            {"id": "end", "lane": "service", "type": "end", "title": "收到",
             "importance": "primary"},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "data",
                  "handoff": False}]
        ir = _simple_swimlane_ir(
            nodes, edges,
            lanes=[{"id": "ops", "owner": "运营"},
                   {"id": "service", "owner": "数据服务"}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cross-lane-data.yaml"
            _write_yaml(path, ir)
            with contextlib.redirect_stdout(io.StringIO()):
                result = qa_semantic.run(str(path))
            self.assertEqual(result, 0)

    def test_visual_receipt_controls_delivery_ready_without_becoming_machine_qa(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束",
             "importance": "primary", "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "receipt.svg"
            ir_path = root / "receipt.yaml"
            report_path = root / "receipt.json"
            receipt_path = root / "receipt-review.yaml"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(
                nodes, edges, relation_traceability="required"))
            digest = hashlib.sha256(svg_path.read_bytes()).hexdigest()
            receipt = {
                "visual_review": {
                    "status": "pass",
                    "target_surface": "proposal",
                    "reviewed_asset_path": str(svg_path),
                    "reviewed_asset_sha256": digest,
                    "checks": {
                        "happy_path": "pass",
                        "decision_and_labels": "pass",
                        "line_dominance": "pass",
                    },
                    "source_svg_sha256": digest,
                }
            }
            _write_yaml(receipt_path, receipt)
            with patch.object(sys, "argv", [
                "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                "--release", "--visual-receipt", str(receipt_path),
                "--json", str(report_path),
            ]):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = check_diagram.main()
            self.assertEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(report["release_ready"])
            self.assertTrue(report["delivery_ready"])

            receipt["visual_review"]["status"] = "pending"
            _write_yaml(receipt_path, receipt)
            with patch.object(sys, "argv", [
                "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                "--release", "--visual-receipt", str(receipt_path),
                "--json", str(report_path),
            ]):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = check_diagram.main()
            self.assertEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(report["release_ready"])
            self.assertFalse(report["delivery_ready"])

    def test_visual_receipt_binding_fail_closed(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束",
             "importance": "primary", "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "receipt-binding.svg"
            ir_path = root / "receipt-binding.yaml"
            report_path = root / "receipt-binding.json"
            receipt_path = root / "receipt-binding-review.yaml"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(
                nodes, edges, relation_traceability="required"))
            digest = hashlib.sha256(svg_path.read_bytes()).hexdigest()
            base_review = {
                "status": "pass",
                "target_surface": "proposal",
                "source_svg_sha256": digest,
                "reviewed_asset_path": str(svg_path),
                "reviewed_asset_sha256": digest,
                "checks": {
                    "happy_path": "pass",
                    "decision_and_labels": "pass",
                    "line_dominance": "pass",
                },
            }
            mutations = {
                "missing_reviewed_path": lambda review: review.pop(
                    "reviewed_asset_path"),
                "wrong_reviewed_hash": lambda review: review.update(
                    reviewed_asset_sha256="0" * 64),
                "wrong_source_hash": lambda review: review.update(
                    source_svg_sha256="0" * 64),
                "wrong_target_surface": lambda review: review.update(
                    target_surface="readme"),
                "incomplete_checks": lambda review: review.update(
                    checks={"happy_path": "pass"}),
            }
            for name, mutate in mutations.items():
                with self.subTest(name=name):
                    review = dict(base_review)
                    review["checks"] = dict(base_review["checks"])
                    mutate(review)
                    _write_yaml(receipt_path, {"visual_review": review})
                    with patch.object(sys, "argv", [
                        "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                        "--release", "--visual-receipt", str(receipt_path),
                        "--json", str(report_path),
                    ]):
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = check_diagram.main()
                    self.assertNotEqual(result, 0)
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                    self.assertFalse(report["delivery_ready"])

    def test_required_relations_are_a_regression_release_gate(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束",
             "importance": "primary", "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "r1", "from": "start", "to": "end", "type": "control",
                  "label": "继续"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "regression.svg"
            ir_path = root / "regression.yaml"
            diagram.write(svg_path)
            ir = _simple_ir(nodes, edges, relation_traceability="required")
            _write_yaml(ir_path, ir)

            with patch.object(regression_runner, "SK", str(root)):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = regression_runner.run_case(
                        "required-relations", "flowchart", "test",
                        "regression.svg", "regression.yaml")
            self.assertIn("relations", result["layers"])
            self.assertTrue(result["layers"]["relations"]["pass"], result)
            self.assertTrue(result["pass"], result)

            ir["diagram"]["relation_traceability"] = "optional"
            _write_yaml(ir_path, ir)
            with patch.object(regression_runner, "SK", str(root)):
                with contextlib.redirect_stdout(io.StringIO()):
                    optional_result = regression_runner.run_case(
                        "optional-relations", "flowchart", "test",
                        "regression.svg", "regression.yaml")
            self.assertTrue(optional_result["layers"]["relations"]["pass"])
            self.assertTrue(optional_result["layers"]["relations"]["skipped"])

            ir["diagram"]["relation_traceability"] = "required"
            _write_yaml(ir_path, ir)
            mutated_svg = svg_path.read_text(encoding="utf-8").replace(
                ">继续</text>", ">错误标签</text>", 1)
            svg_path.write_text(mutated_svg, encoding="utf-8")
            with patch.object(regression_runner, "SK", str(root)):
                with contextlib.redirect_stdout(io.StringIO()):
                    failed = regression_runner.run_case(
                        "required-relations-mutated", "flowchart", "test",
                        "regression.svg", "regression.yaml")
            self.assertFalse(failed["layers"]["relations"]["pass"], failed)
            self.assertFalse(failed["pass"], failed)

    def test_check_without_ir_is_partial_and_not_release_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "no-ir.svg"
            report_path = Path(tmp) / "no-ir.json"
            _write_role_svg(svg_path, design_w=900, design_h=300)
            output = io.StringIO()
            with patch.object(sys, "argv", ["check_diagram.py", str(svg_path),
                                              "--json", str(report_path)]):
                with contextlib.redirect_stdout(output):
                    result = check_diagram.main()
            self.assertEqual(result, 0)
            self.assertIn("PARTIAL PASS", output.getvalue())
            self.assertIn("NOT RELEASE READY", output.getvalue())
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "partial")
            self.assertFalse(report["validation_complete"])
            self.assertFalse(report["release_ready"])

    def test_check_with_ir_without_release_is_not_release_ready(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束",
             "importance": "primary", "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "e1", "from": "start", "to": "end", "type": "control"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "compatible.svg"
            ir_path = root / "compatible.yaml"
            report_path = root / "compatible.json"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(nodes, edges, relation_traceability="optional"))
            output = io.StringIO()
            with patch.object(sys, "argv", [
                "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                "--json", str(report_path),
            ]):
                with contextlib.redirect_stdout(output):
                    result = check_diagram.main()
            self.assertEqual(result, 0, output.getvalue())
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")
            self.assertTrue(report["validation_complete"])
            self.assertFalse(report["release_ready"])

    def test_check_architecture_without_release_is_not_release_ready(self):
        svg_path = SKILL_ROOT / "assets/architecture/arch_g02_agent.svg"
        ir_path = SKILL_ROOT / "assets/architecture/arch_g02_agent.ir.yaml"
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "architecture.json"
            with patch.object(sys, "argv", [
                "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                "--json", str(report_path),
            ]):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = check_diagram.main()
            self.assertEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")
            self.assertTrue(report["validation_complete"])
            self.assertFalse(report["release_ready"])

    def test_check_release_mode_requires_ir(self):
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "release-no-ir.svg"
            report_path = Path(tmp) / "release-no-ir.json"
            _write_role_svg(svg_path, design_w=900, design_h=300)
            output = io.StringIO()
            with patch.object(sys, "argv", ["check_diagram.py", str(svg_path),
                                              "--release", "--json", str(report_path)]):
                with contextlib.redirect_stdout(output):
                    result = check_diagram.main()
            self.assertNotEqual(result, 0)
            self.assertIn("RELEASE", output.getvalue())
            self.assertIn("IR", output.getvalue())
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "fail")
            self.assertFalse(report["validation_complete"])
            self.assertTrue(report["release_required_ir"])
            self.assertFalse(report["release_ready"])

    def test_release_flowchart_optional_relation_fails(self):
        nodes = [
            {"id": "start", "type": "start", "title": "开始",
             "box": (600, 40, 100, 40)},
            {"id": "end", "type": "end", "title": "结束", "importance": "primary",
             "box": (600, 180, 100, 40)},
        ]
        edges = [{"id": "r1", "from": "start", "to": "end", "type": "control"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diagram, _ = _render_graph(nodes, edges, height=280)
            svg_path = root / "optional-release.svg"
            ir_path = root / "optional-release.yaml"
            report_path = root / "optional-release.json"
            diagram.write(svg_path)
            _write_yaml(ir_path, _simple_ir(nodes, edges, relation_traceability="optional"))
            output = io.StringIO()
            with patch.object(sys, "argv", [
                "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                "--release", "--json", str(report_path),
            ]):
                with contextlib.redirect_stdout(output):
                    result = check_diagram.main()
            self.assertNotEqual(result, 0)
            self.assertIn("relation_traceability", output.getvalue())
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "fail")
            self.assertFalse(report["validation_complete"])
            self.assertFalse(report["release_ready"])

    def test_release_swimlane_required_relation_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = SKILL_ROOT / "assets/golden/golden01_swimlane.svg"
            ir_path = SKILL_ROOT / "assets/golden/golden01_swimlane.ir.yaml"
            report_path = Path(tmp) / "strict-release.json"
            with patch.object(sys, "argv", [
                "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                "--release", "--json", str(report_path),
            ]):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = check_diagram.main()
            self.assertEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")
            self.assertTrue(report["validation_complete"])
            self.assertTrue(report["release_ready"])
            self.assertEqual(report["results"]["relations"], 0)

    def test_release_architecture_maturity_policies_fail_or_redirect(self):
        cases = [
            (
                "arch_g02_agent",
                SKILL_ROOT / "assets/architecture/arch_g02_agent.svg",
                SKILL_ROOT / "assets/architecture/arch_g02_agent.ir.yaml",
                "experimental",
            ),
            (
                "product_capability",
                SKILL_ROOT / "assets/product/pg01.svg",
                SKILL_ROOT / "assets/product/pg01.ir.yaml",
                "build_product.py",
            ),
        ]
        for name, svg_path, ir_path, expected_hint in cases:
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as tmp:
                    report_path = Path(tmp) / f"{name}.json"
                    output = io.StringIO()
                    with patch.object(sys, "argv", [
                        "check_diagram.py", str(svg_path), "--ir", str(ir_path),
                        "--release", "--json", str(report_path),
                    ]):
                        with contextlib.redirect_stdout(output):
                            result = check_diagram.main()
                    self.assertNotEqual(result, 0)
                    self.assertIn(expected_hint, output.getvalue())
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                    self.assertEqual(report["status"], "fail")
                    self.assertFalse(report["validation_complete"])
                    self.assertFalse(report["release_ready"])


if __name__ == "__main__":
    unittest.main()
