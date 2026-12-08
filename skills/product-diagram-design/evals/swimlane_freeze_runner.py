#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small regression guard for the Swimlane Production Freeze Contract.

It keeps the new evidence deliberately narrow: two unseen swimlane topologies
and five negative cases for the failure modes called out in the final review.
The negative cases are generated in a temporary directory and are never part of
the shipped asset set.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
sys.path.insert(0, str(SKILL_ROOT / 'scripts'))
sys.path.insert(0, str(HERE))

import qa_geometry
import qa_layout
import regression_runner
import svgkit as S


def _node(diagram, node, data_id, title, kind='task', style='primary'):
    shape = S.rect_shape(node, style)
    diagram.add_node(node, shape, data_id, kind, S.node_texts(node, title))


def _simple_flow(path, *, label=None, label_pos=None, junction=False):
    d = S.Diagram()
    d.height = 420
    start = S.Node(600, 50, 200, 54, 'start')
    end = S.Node(600, 260, 200, 54, 'end')
    _node(d, start, 'start', '开始', 'start', 'startend')
    _node(d, end, 'end', '结束', 'end', 'startend')
    pts = S.route_between(start, end)
    d.add_edge(pts, 'control', label=label, label_pos=label_pos,
               rid='r1', frm='start', to='end', path_role='happy_path')
    if junction:
        d.background.append('<circle data-junction="routing" cx="700" cy="180" r="5"/>')
    d.write(path)


def _broken_t_junction(path, _ir_path):
    """Create a real five-pixel gap between a branch and its declared spine."""
    d = S.Diagram()
    d.height = 420
    spine_start = S.Node(555, 40, 100, 40, 'start')
    spine_end = S.Node(555, 300, 100, 40, 'end')
    branch_source = S.Node(400, 160, 100, 40)
    branch_target = S.Node(550, 160, 50, 40, 'end')
    _node(d, spine_start, 'spine_start', '主干开始', 'start', 'startend')
    _node(d, spine_end, 'spine_end', '主干结束', 'end', 'startend')
    _node(d, branch_source, 'branch_source', '分支开始')
    _node(d, branch_target, 'branch_target', '分', 'end', 'startend')
    d.add_edge([(605, 80), (605, 300)], 'control',
               rid='spine', frm='spine_start', to='spine_end',
               path_role='happy_path')
    # The branch lands at x=600, while the declared T-junction is x=605: the
    # geometry guard must report this five-pixel gap without relying on an
    # ordinary dangling-anchor failure.
    d.add_edge([(500, 180), (600, 180)], 'data',
               rid='branch', frm='branch_source', to='branch_target',
               path_role='secondary')
    d.background.append(
        '<g data-t-junction="t1" data-x="605" data-y="180" '
        'data-edges="spine,branch"></g>')
    d.write(path)
    ir = {
        'diagram': {'type': 'flowchart', 'target_surface': 'proposal',
                    'relation_traceability': 'required'},
        'nodes': [
            {'id': 'spine_start', 'type': 'start', 'title': '主干开始',
             'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'spine_end', 'type': 'end', 'title': '主干结束',
             'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'branch_source', 'type': 'task', 'title': '分支开始',
             'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'branch_target', 'type': 'end', 'title': '分支完成',
             'importance': 'secondary', 'path_role': 'secondary'},
        ],
        'edges': [
            {'id': 'spine', 'from': 'spine_start', 'to': 'spine_end',
             'type': 'control', 'path_role': 'happy_path'},
            {'id': 'branch', 'from': 'branch_source', 'to': 'branch_target',
             'type': 'data', 'path_role': 'secondary'},
        ],
    }
    return _ir_path, ir


def _feedback_crossing(path, ir_path):
    d = S.Diagram()
    d.height = 500
    happy_a = S.Node(600, 70, 200, 54)
    happy_b = S.Node(600, 360, 200, 54, 'end')
    feedback_a_source = S.Node(80, 200, 100, 40)
    feedback_a_target = S.Node(480, 200, 100, 40)
    feedback_b_source = S.Node(280, 80, 40, 40)
    feedback_b_target = S.Node(280, 320, 40, 40)
    _node(d, happy_a, 'happy_a', '主路径一')
    _node(d, happy_b, 'happy_b', '主路径二', 'end', 'startend')
    _node(d, feedback_a_source, 'feedback_a_source', '反馈横线起点')
    _node(d, feedback_a_target, 'feedback_a_target', '反馈横线终点')
    _node(d, feedback_b_source, 'feedback_b_source', '反馈竖线起点')
    _node(d, feedback_b_target, 'feedback_b_target', '反馈竖线终点')
    d.add_edge(S.route_between(happy_a, happy_b), 'control',
               rid='happy', frm='happy_a', to='happy_b', path_role='happy_path')
    # Both feedback paths stay outside the happy corridor but cross each other
    # in their interiors at (300, 220).
    d.add_edge([(180, 220), (480, 220)], 'data',
               rid='feedback_a', frm='feedback_a_source', to='feedback_a_target',
               path_role='feedback')
    d.add_edge([(300, 120), (300, 320)], 'data',
               rid='feedback_b', frm='feedback_b_source', to='feedback_b_target',
               path_role='feedback')
    d.write(path)
    ir = {
        'diagram': {'type': 'flowchart', 'target_surface': 'proposal',
                    'relation_traceability': 'required'},
        'nodes': [
            {'id': 'happy_a', 'type': 'task', 'title': '主路径一',
             'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'happy_b', 'type': 'end', 'title': '主路径二',
             'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'feedback_a_source', 'type': 'task', 'title': '反馈横线起点',
             'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'feedback_a_target', 'type': 'task', 'title': '反馈横线终点',
             'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'feedback_b_source', 'type': 'task', 'title': '反馈竖线起点',
             'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'feedback_b_target', 'type': 'task', 'title': '反馈竖线终点',
             'importance': 'secondary', 'path_role': 'secondary'},
        ],
        'edges': [
            {'id': 'happy', 'from': 'happy_a', 'to': 'happy_b', 'type': 'control',
             'path_role': 'happy_path'},
            {'id': 'feedback_a', 'from': 'feedback_a_source', 'to': 'feedback_a_target',
             'type': 'data', 'path_role': 'feedback'},
            {'id': 'feedback_b', 'from': 'feedback_b_source', 'to': 'feedback_b_target',
             'type': 'data', 'path_role': 'feedback'},
        ],
    }
    return ir_path, ir


def _pending_outside_lane(path, ir_path):
    d = S.Diagram()
    d.height = 640
    d.add_swimlane(40, 40, 400, 560, '申请人', '提交请求', S.C['gray_bg'], 'requester')
    d.add_swimlane(460, 40, 400, 560, '审批人', '负责确认', S.C['amber_bg'], 'approver')
    submit = S.Node(120, 140, 200, 54, 'start')
    pending = S.Node(120, 350, 200, 54, 'end')
    _node(d, submit, 'submit', '提交请求', 'start', 'startend')
    _node(d, pending, 'pending', '待主管处理', 'end', 'exception')
    d.add_edge(S.route_between(submit, pending), 'exception',
               rid='submit_pending', frm='submit', to='pending', path_role='exception')
    d.write(path)
    ir = {
        'diagram': {'type': 'swimlane', 'target_surface': 'proposal'},
        'lanes': [
            {'id': 'requester', 'owner': '申请人'},
            {'id': 'approver', 'owner': '审批人'},
        ],
        'nodes': [
            {'id': 'submit', 'lane': 'requester', 'type': 'start',
             'title': '提交请求', 'path_role': 'happy_path'},
            # Deliberately declared in approver while rendered in requester.
            {'id': 'pending', 'lane': 'approver', 'type': 'end',
             'title': '待主管处理', 'path_role': 'exception'},
        ],
        'edges': [{'id': 'submit_pending', 'from': 'submit', 'to': 'pending',
                   'type': 'exception', 'path_role': 'exception'}],
    }
    return ir_path, ir


def _collect_messages(report, layout=False):
    if layout:
        return list(report.get('issues', [])) + list(report.get('warnings', []))
    messages = []
    for values in report.get('issues', {}).values():
        messages.extend(values)
    return messages


def _negative_case(name, build, runner, marker, root):
    svg_path = root / f'{name}.svg'
    ir_path = root / f'{name}.yaml'
    built = build(svg_path, ir_path)
    ir = None
    if isinstance(built, tuple):
        ir = built[1]
    if ir is not None:
        import yaml
        ir_path.write_text(yaml.safe_dump(ir, allow_unicode=True, sort_keys=False),
                           encoding='utf-8')
    report_path = root / f'{name}.json'
    if runner is qa_layout.run:
        code = runner(str(ir_path), str(svg_path), str(report_path))
    else:
        code = runner(str(svg_path), str(report_path))
    report = json.loads(report_path.read_text(encoding='utf-8'))
    messages = _collect_messages(report, layout=runner is qa_layout.run)
    hit = any(marker in message for message in messages)
    return {
        'name': name,
        'expected_failure': True,
        'exit_code': code,
        'guard_marker': marker,
        'marker_found': hit,
        'pass': code != 0 and hit,
        'messages': messages,
    }


def main():
    unseen = []
    for case in ('u06_simple_approval', 'u07_fanout_feedback'):
        item = next(c for c in regression_runner.CASES if c[0] == case)
        result = regression_runner.run_case(*item)
        unseen.append({'name': case, 'pass': result['pass'],
                       'layers': result['layers']})

    with tempfile.TemporaryDirectory(prefix='swimlane-freeze-') as tmp:
        root = Path(tmp)
        negatives = [
            _negative_case('NEG-SW01-broken-t-junction', _broken_t_junction,
                           qa_geometry.run, '[t-junction-gap]', root),
            _negative_case('NEG-SW02-feedback-crossing', _feedback_crossing,
                           qa_layout.run, '[layout][feedback-crossing]', root),
            _negative_case('NEG-SW03-visible-routing-junction',
                           lambda p, _ir: (_simple_flow(p, junction=True), None)[1],
                           qa_geometry.run, '[visible-junction]', root),
            _negative_case('NEG-SW04-decision-label-arrowhead',
                           lambda p, _ir: (_simple_flow(p, label='是',
                                                        label_pos=(700, 260)), None)[1],
                           qa_geometry.run, '[label-arrowhead]', root),
            _negative_case('NEG-SW05-pending-outside-approver-lane',
                           _pending_outside_lane, qa_layout.run, '[layout][lane]', root),
        ]

    summary = {
        'guard': 'Swimlane Production Freeze Guard',
        'unseen': unseen,
        'negative': negatives,
        'unseen_passed': sum(item['pass'] for item in unseen),
        'unseen_total': len(unseen),
        'negative_killed': sum(item['pass'] for item in negatives),
        'negative_total': len(negatives),
        'pass': all(item['pass'] for item in unseen + negatives),
    }
    out = HERE / 'swimlane_freeze_summary.json'
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: summary[k] for k in (
        'unseen_passed', 'unseen_total', 'negative_killed', 'negative_total', 'pass')},
        ensure_ascii=False))
    print(f'summary written -> {out}')
    return 0 if summary['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
