#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the small Unseen fixtures used by the Swimlane Production Freeze Guard.

These fixtures deliberately exercise two different topologies rather than adding
more business examples: a simple approval handoff and a fan-out with edge-level
feedback/exception roles.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL_ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)

import svgkit as S


UNSEEN = os.path.join(SKILL_ROOT, 'assets', 'unseen')


def _write_yaml(path, value):
    import yaml

    with open(path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(value, f, allow_unicode=True, sort_keys=False)


def _edge(diagram, source, target, kind, edge_id, frm, to, path_role,
          label=None, label_pos=None, handoff=False, **route):
    points = S.route_between(source, target, **route)
    diagram.add_edge(points, kind, label=label, label_pos=label_pos,
                     rid=edge_id, frm=frm, to=to, path_role=path_role)


def _node(diagram, node, data_id, title, kind='task', style='primary', detail=None):
    shape = (S.diamond_shape(node) if kind == 'decision'
             else S.capsule_shape(node, style) if kind in ('start', 'end')
             else S.rect_shape(node, style))
    diagram.add_node(node, shape, data_id, kind,
                     S.node_texts(node, title, detail))


def _base_fixture_meta(title):
    return {
        'purpose': title,
        'audience': '产品/工程评审',
        'target_surface': 'proposal',
        'type': 'swimlane',
        'detail_level': 'detail',
        'notation_mode': 'editorial_product',
        'relation_traceability': 'required',
        'terminal_semantics': 'required',
        'evidence_scope': 'new_validation',
    }


def build_simple_approval():
    out = os.path.join(UNSEEN, 'u06_simple_approval')
    os.makedirs(out, exist_ok=True)
    d = S.Diagram()
    lane_y, lane_h = 40, 600
    lanes = [
        ('requester', 40, 400, '申请人', '提交申请', S.C['gray_bg']),
        ('approver', 460, 400, '审批人', '业务审批', S.C['amber_bg']),
        ('record', 880, 400, '记录台', '结果留痕', S.C['blue_bg']),
    ]
    for lane_id, x, w, name, sub, color in lanes:
        d.add_swimlane(x, lane_y, w, lane_h, name, sub, color, lane_id)

    submit = S.Node(120, 263, 240, 54, 'start')
    review = S.Node(540, 250, 240, 80, 'decision')
    record = S.Node(960, 263, 240, 54)
    wait = S.Node(540, 400, 240, 42, 'end')
    done = S.Node(1000, 370, 160, 42, 'end')
    _node(d, submit, 'u06_submit', '提交审批', 'start', 'startend', '申请内容')
    _node(d, review, 'u06_review', '主管审批?', 'decision', detail='通过或待处理')
    _node(d, record, 'u06_record', '记录审批结果', detail='结果与备注')
    _node(d, wait, 'u06_wait', '待主管处理', 'end', 'exception', '未确认')
    _node(d, done, 'u06_done', '审批完成', 'end', 'startend', '结果已记录')

    _edge(d, submit, review, 'control', 'u06_submit_review', 'u06_submit',
          'u06_review', 'happy_path', label='提交审批', label_pos=(450, 276), handoff=True)
    _edge(d, review, record, 'control', 'u06_review_record', 'u06_review',
          'u06_record', 'happy_path', label='是 → 记录', label_pos=(860, 276), handoff=True)
    _edge(d, review, wait, 'exception', 'u06_review_wait', 'u06_review',
          'u06_wait', 'exception', label='否 → 待处理', label_pos=(700, 365))
    _edge(d, record, done, 'control', 'u06_record_done', 'u06_record',
          'u06_done', 'happy_path')
    d.height = 680

    ir = {
        'diagram': _base_fixture_meta('简单审批：一次真实责任交接，审批结果进入记录或等待终态'),
        'lanes': [
            {'id': 'requester', 'owner': '申请人'},
            {'id': 'approver', 'owner': '审批人'},
            {'id': 'record', 'owner': '记录台'},
        ],
        'nodes': [
            {'id': 'u06_submit', 'lane': 'requester', 'type': 'start', 'title': '提交审批',
             'detail': '申请内容', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'u06_review', 'lane': 'approver', 'type': 'decision', 'title': '主管审批?',
             'detail': '通过或待处理', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'u06_record', 'lane': 'record', 'type': 'task', 'title': '记录审批结果',
             'detail': '结果与备注', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'u06_wait', 'lane': 'approver', 'type': 'end', 'title': '待主管处理',
             'detail': '未确认', 'importance': 'secondary', 'path_role': 'exception',
             'terminal_role': 'waiting'},
            {'id': 'u06_done', 'lane': 'record', 'type': 'end', 'title': '审批完成',
             'detail': '结果已记录', 'importance': 'primary', 'path_role': 'happy_path',
             'terminal_role': 'normal_complete'},
        ],
        'edges': [
            {'id': 'u06_submit_review', 'from': 'u06_submit', 'to': 'u06_review',
             'type': 'control', 'label': '提交审批', 'handoff': True, 'path_role': 'happy_path'},
            {'id': 'u06_review_record', 'from': 'u06_review', 'to': 'u06_record',
             'type': 'control', 'label': '是 → 记录', 'handoff': True, 'path_role': 'happy_path'},
            {'id': 'u06_review_wait', 'from': 'u06_review', 'to': 'u06_wait',
             'type': 'exception', 'label': '否 → 待处理', 'handoff': False, 'path_role': 'exception'},
            {'id': 'u06_record_done', 'from': 'u06_record', 'to': 'u06_done',
             'type': 'control', 'label': '', 'handoff': False, 'path_role': 'happy_path'},
        ],
    }
    return _write_fixture(d, out, 'u06_simple_approval', ir)


def build_fanout_feedback():
    out = os.path.join(UNSEEN, 'u07_fanout_feedback')
    os.makedirs(out, exist_ok=True)
    d = S.Diagram()
    lane_y, lane_h = 40, 1040
    lanes = [
        ('agent', 40, 220, 'Agent', '任务与汇总', S.C['blue_bg']),
        ('inventory', 300, 220, '库存分支', '快照与计算', S.C['gray_bg']),
        ('ads', 560, 220, '广告分支', '快照与计算', S.C['gray_bg']),
        ('coupon', 820, 220, '优惠券分支', '快照与检查', S.C['gray_bg']),
        ('summary', 1080, 220, '汇总', '结果收口', S.C['green_bg']),
    ]
    for lane_id, x, w, name, sub, color in lanes:
        d.add_swimlane(x, lane_y, w, lane_h, name, sub, color, lane_id)

    plan = S.Node(70, 120, 160, 54)
    fanout = S.Node(70, 230, 160, 54)
    inv_data = S.Node(330, 330, 160, 54)
    inv_calc = S.Node(330, 430, 160, 54)
    inv_fail = S.Node(330, 530, 160, 42, 'end')
    ads_data = S.Node(590, 450, 160, 54)
    ads_calc = S.Node(590, 550, 160, 54)
    coupon_data = S.Node(850, 570, 160, 54)
    coupon_check = S.Node(850, 670, 160, 54)
    summary = S.Node(1110, 860, 160, 54)
    done = S.Node(1110, 960, 160, 42, 'end')
    _node(d, plan, 'u07_plan', '制定执行计划', detail='任务与分支')
    _node(d, fanout, 'u07_fanout', '发起分支检查', detail='三条独立分支')
    _node(d, inv_data, 'u07_inv_data', '库存快照', detail='范围内数据')
    _node(d, inv_calc, 'u07_inv_calc', '库存风险计算', detail='确定性脚本')
    _node(d, inv_fail, 'u07_inv_fail', '库存异常', 'end', 'exception', '暂不生成建议')
    _node(d, ads_data, 'u07_ads_data', '广告快照', detail='范围内数据')
    _node(d, ads_calc, 'u07_ads_calc', '广告指标计算', detail='确定性脚本')
    _node(d, coupon_data, 'u07_coupon_data', '优惠券快照', detail='范围内数据')
    _node(d, coupon_check, 'u07_coupon_check', '优惠券状态检查', detail='状态校验')
    _node(d, summary, 'u07_summary', '汇总分支结果', detail='保留来源与状态')
    _node(d, done, 'u07_done', '检查完成', 'end', 'startend', '结果已收口')

    _edge(d, plan, fanout, 'control', 'u07_plan_fanout', 'u07_plan', 'u07_fanout', 'happy_path')
    _edge(d, fanout, inv_data, 'control', 'u07_fanout_inv', 'u07_fanout', 'u07_inv_data',
          'secondary', source_port='bottom', target_port='left', via=[(260, 357)])
    _edge(d, fanout, ads_data, 'control', 'u07_fanout_ads', 'u07_fanout', 'u07_ads_data',
          'secondary', source_port='right', target_port='left', via=[(540, 477)])
    _edge(d, fanout, coupon_data, 'control', 'u07_fanout_coupon', 'u07_fanout', 'u07_coupon_data',
          'secondary', source_port='top', target_port='left', via=[(800, 597)])
    _edge(d, inv_data, inv_calc, 'control', 'u07_inv_data_calc', 'u07_inv_data', 'u07_inv_calc',
          'secondary')
    _edge(d, inv_calc, inv_fail, 'exception', 'u07_inv_calc_fail', 'u07_inv_calc', 'u07_inv_fail',
          'exception')
    _edge(d, ads_data, ads_calc, 'control', 'u07_ads_data_calc', 'u07_ads_data', 'u07_ads_calc',
          'secondary')
    _edge(d, coupon_data, coupon_check, 'control', 'u07_coupon_data_check', 'u07_coupon_data',
          'u07_coupon_check', 'secondary')
    _edge(d, inv_calc, summary, 'data', 'u07_inv_feedback', 'u07_inv_calc', 'u07_summary',
          'feedback', source_port='right', target_port='right',
          via=[(530, 457), (530, 760), (1270, 760), (1270, 887)])
    _edge(d, ads_calc, summary, 'data', 'u07_ads_feedback', 'u07_ads_calc', 'u07_summary',
          'feedback', source_port='right', target_port='top',
          via=[(790, 577), (790, 800), (1190, 800), (1190, 860)])
    _edge(d, coupon_check, summary, 'data', 'u07_coupon_feedback', 'u07_coupon_check', 'u07_summary',
          'feedback', source_port='right', target_port='left',
          via=[(500, 697), (500, 820), (1110, 820), (1110, 887)])
    _edge(d, summary, done, 'control', 'u07_summary_done', 'u07_summary', 'u07_done', 'happy_path')
    d.height = 1120

    ir = {
        'diagram': {
            **_base_fixture_meta('扇出回传：三条独立分支完成后以边级 feedback 角色回到汇总'),
            'branch_groups': [{
                'id': 'u07_checks', 'entry': 'u07_fanout', 'join': 'u07_summary',
                'execution': 'independent_reorderable', 'concurrency_claim': 'none',
                'branches': [
                    {'id': 'inventory', 'entry': 'u07_inv_data', 'exit': 'u07_inv_calc'},
                    {'id': 'ads', 'entry': 'u07_ads_data', 'exit': 'u07_ads_calc'},
                    {'id': 'coupon', 'entry': 'u07_coupon_data', 'exit': 'u07_coupon_check'},
                ],
            }],
        },
        'lanes': [
            {'id': 'agent', 'owner': 'Agent'},
            {'id': 'inventory', 'owner': '库存分支'},
            {'id': 'ads', 'owner': '广告分支'},
            {'id': 'coupon', 'owner': '优惠券分支'},
            {'id': 'summary', 'owner': '汇总'},
        ],
        'nodes': [
            {'id': 'u07_plan', 'lane': 'agent', 'type': 'task', 'title': '制定执行计划',
             'detail': '任务与分支', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'u07_fanout', 'lane': 'agent', 'type': 'task', 'title': '发起分支检查',
             'detail': '三条独立分支', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'u07_inv_data', 'lane': 'inventory', 'type': 'task', 'title': '库存快照',
             'detail': '范围内数据', 'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'u07_inv_calc', 'lane': 'inventory', 'type': 'task', 'title': '库存风险计算',
             'detail': '确定性脚本', 'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'u07_inv_fail', 'lane': 'inventory', 'type': 'end', 'title': '库存异常',
             'detail': '暂不生成建议', 'importance': 'secondary', 'path_role': 'exception',
             'terminal_role': 'blocked'},
            {'id': 'u07_ads_data', 'lane': 'ads', 'type': 'task', 'title': '广告快照',
             'detail': '范围内数据', 'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'u07_ads_calc', 'lane': 'ads', 'type': 'task', 'title': '广告指标计算',
             'detail': '确定性脚本', 'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'u07_coupon_data', 'lane': 'coupon', 'type': 'task', 'title': '优惠券快照',
             'detail': '范围内数据', 'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'u07_coupon_check', 'lane': 'coupon', 'type': 'task', 'title': '优惠券状态检查',
             'detail': '状态校验', 'importance': 'secondary', 'path_role': 'secondary'},
            {'id': 'u07_summary', 'lane': 'summary', 'type': 'task', 'title': '汇总分支结果',
             'detail': '保留来源与状态', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'u07_done', 'lane': 'summary', 'type': 'end', 'title': '检查完成',
             'detail': '结果已收口', 'importance': 'primary', 'path_role': 'happy_path',
             'terminal_role': 'normal_complete'},
        ],
        'edges': [
            {'id': 'u07_plan_fanout', 'from': 'u07_plan', 'to': 'u07_fanout', 'type': 'control',
             'label': '', 'handoff': False, 'path_role': 'happy_path'},
            {'id': 'u07_fanout_inv', 'from': 'u07_fanout', 'to': 'u07_inv_data', 'type': 'control',
             'label': '', 'handoff': False, 'path_role': 'secondary'},
            {'id': 'u07_fanout_ads', 'from': 'u07_fanout', 'to': 'u07_ads_data', 'type': 'control',
             'label': '', 'handoff': False, 'path_role': 'secondary'},
            {'id': 'u07_fanout_coupon', 'from': 'u07_fanout', 'to': 'u07_coupon_data', 'type': 'control',
             'label': '', 'handoff': False, 'path_role': 'secondary'},
            {'id': 'u07_inv_data_calc', 'from': 'u07_inv_data', 'to': 'u07_inv_calc',
             'type': 'control', 'label': '', 'handoff': False, 'path_role': 'secondary'},
            {'id': 'u07_inv_calc_fail', 'from': 'u07_inv_calc', 'to': 'u07_inv_fail',
             'type': 'exception', 'label': '', 'handoff': False, 'path_role': 'exception'},
            {'id': 'u07_ads_data_calc', 'from': 'u07_ads_data', 'to': 'u07_ads_calc',
             'type': 'control', 'label': '', 'handoff': False, 'path_role': 'secondary'},
            {'id': 'u07_coupon_data_check', 'from': 'u07_coupon_data', 'to': 'u07_coupon_check',
             'type': 'control', 'label': '', 'handoff': False, 'path_role': 'secondary'},
            {'id': 'u07_inv_feedback', 'from': 'u07_inv_calc', 'to': 'u07_summary',
             'type': 'data', 'label': '', 'handoff': False, 'path_role': 'feedback'},
            {'id': 'u07_ads_feedback', 'from': 'u07_ads_calc', 'to': 'u07_summary',
             'type': 'data', 'label': '', 'handoff': False, 'path_role': 'feedback'},
            {'id': 'u07_coupon_feedback', 'from': 'u07_coupon_check', 'to': 'u07_summary',
             'type': 'data', 'label': '', 'handoff': False, 'path_role': 'feedback'},
            {'id': 'u07_summary_done', 'from': 'u07_summary', 'to': 'u07_done', 'type': 'control',
             'label': '', 'handoff': False, 'path_role': 'happy_path'},
        ],
    }
    return _write_fixture(d, out, 'u07_fanout_feedback', ir)


def _write_fixture(diagram, out, name, ir):
    svg = os.path.join(out, name + '.svg')
    png = os.path.join(out, name + '.png')
    ir_path = os.path.join(out, name + '.ir.yaml')
    diagram.write(svg)
    _write_yaml(ir_path, ir)
    S.render_from_ir(svg, png, ir_path)
    print(f'fixture written: {svg}, {png}, {ir_path}')
    return svg, png, ir_path


def main():
    build_simple_approval()
    build_fanout_feedback()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
