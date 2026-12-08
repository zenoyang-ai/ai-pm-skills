#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mutation_runner.py — 突变测试：故意注入缺陷，校验自动 QA 不会放过"错误/劣质图"。

对应用户验收 Gate：
  y_overflow             节点压到画布底部安全区外 → geometry.overflow       必须 FAIL
  pure_cycle             IR 出现与任何 End 断开的纯死循环 → semantic.closure  必须 FAIL
  wrong_anchor           边终点不在任何节点锚点上   → geometry.anchors       必须 FAIL
  line_thru_node         边直穿无关节点 bbox        → geometry.line_through_node 必须 FAIL
  exception_cross_corridor 异常横段穿透 happy-path 主走廊 → layout.corridor  至少 WARN/FAIL
  target_size_unreadable 目标宽度下正文过小          → visual_gate           必须 FAIL
  small_label            正文可读但 edge-label 过小 → visual_gate           必须 FAIL
  lane_containment       节点落出 Owner 泳道容器     → layout.lane           必须 FAIL

每种突变都带「正控」：对未突变的真实 golden02 跑同一套 QA 必须全 PASS，
证明"不是 mutation_runner 一跑就报失败"。

  usage: python3 mutation_runner.py [--m y_overflow,pure_cycle]
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SK, 'scripts'))

import qa_geometry
import qa_semantic
import qa_layout
import render_svg

TMP = os.path.join(HERE, '_mutation_tmp')
os.makedirs(TMP, exist_ok=True)
FONT = 14


def svg_node(d, nid, x, y, w, h, ntype='task'):
    shape = f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/>'
    d["nodes"].append(
        f'<g class="node" data-id="{nid}" data-type="{ntype}">'
        f'{shape}<text x="{x + w/2}" y="{y + h/2}" text-anchor="middle" '
        f'font-size="{FONT}">{nid}</text></g>')
    return (x, y, w, h)


def svg_node_txt(d, nid, x, y, w, h, ntype, cls, fsize, label=None):
    """带文字角色 class 的节点，供 Visual Gate / lane containment 突变构造真实角色文本。"""
    label = label or nid
    shape = f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/>'
    d["nodes"].append(
        f'<g class="node {cls}" data-id="{nid}" data-type="{ntype}">'
        f'{shape}<text class="{cls}" x="{x + w/2}" y="{y + h/2}" '
        f'text-anchor="middle" font-size="{fsize}">{label}</text></g>')
    return (x, y, w, h)


def svg_edge(d, pts, kind='control'):
    dd = ' '.join(f'M {pts[0][0]} {pts[0][1]}' if i == 0 else f'L {p[0]} {p[1]}'
                  for i, p in enumerate(pts))
    d["edges"].append(f'<path class="edge" data-kind="{kind}" d="{dd}"/>')


def render_svg_str(d):
    out = [f'<svg viewBox="0 0 {d["w"]} {d["h"]}" width="{d["w"]}" height="{d["h"]}">',
           '  <defs><marker id="arrow" orient="auto">'
           '<path d="M0,0 L0,6 L9,3 z" fill="#444"/></marker></defs>']
    out += ['  ' + e for e in d["edges"]]
    out += ['  ' + n for n in d["nodes"]]
    out.append('</svg>')
    return '\n'.join(out)


def write_text(path, s):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(s)
    return path


def m_y_overflow():
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 'n1', 100, 580, 120, 40, 'end')          # 底边 620 > 572(600-28)
    p = write_text(os.path.join(TMP, 'y_overflow.svg'), render_svg_str(d))
    return qa_geometry.check_overflow(qa_geometry.parse_svg(p))


def m_pure_cycle():
    ir = {'diagram': {'type': 'flowchart'},
          'nodes': [{'id': 'start', 'type': 'start'}, {'id': 'end', 'type': 'end'},
                    {'id': 'cycA', 'type': 'task', 'title': '循环A'},
                    {'id': 'cycB', 'type': 'task', 'title': '循环B'}],
          'edges': [{'from': 'cycA', 'to': 'cycB', 'type': 'control', 'label': ''},
                    {'from': 'cycB', 'to': 'cycA', 'type': 'control', 'label': ''}]}
    p = write_text(os.path.join(TMP, 'pure_cycle.ir.yaml'), json.dumps(ir))
    return qa_semantic.run(p, json_out=os.path.join(TMP, 'pure_cycle.json')), \
        json.load(open(os.path.join(TMP, 'pure_cycle.json')))['issues']


def m_wrong_anchor():
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 'a', 100, 100, 100, 40)
    svg_node(d, 'b', 100, 300, 100, 40)
    svg_edge(d, [(150, 140), (150, 296)])     # 终点离 b.top(300) 4px > tol3
    p = write_text(os.path.join(TMP, 'wrong_anchor.svg'), render_svg_str(d))
    return qa_geometry.check_anchors(qa_geometry.parse_svg(p))


def m_line_thru_node():
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 'a', 100, 100, 100, 40)
    svg_node(d, 'b', 100, 300, 100, 40)
    svg_node(d, 'c', 100, 180, 120, 40)       # 无关节点横在 a.bottom..b.top 之间
    svg_edge(d, [(150, 140), (150, 300)])     # 竖直段穿过 c 的 bbox
    p = write_text(os.path.join(TMP, 'line_thru_node.svg'), render_svg_str(d))
    return qa_geometry.check_line_through_node(qa_geometry.parse_svg(p))


def m_no_failout():
    ir = {'diagram': {'type': 'flowchart'},
          'nodes': [{'id': 'start', 'type': 'start'}, {'id': 'end', 'type': 'end'},
                    {'id': 'ext', 'type': 'task', 'title': '调用外部服务'},
                    {'id': 'ok', 'type': 'task', 'title': '成功继续'}],
          'edges': [{'from': 'start', 'to': 'ext', 'type': 'control', 'label': ''},
                    {'from': 'ext', 'to': 'ok', 'type': 'control', 'label': '成功'},
                    {'from': 'ok', 'to': 'end', 'type': 'control', 'label': ''}]}
    p_ = write_text(os.path.join(TMP, 'no_failout.ir.yaml'), json.dumps(ir))
    qa_semantic.run(p_, json_out=os.path.join(TMP, 'no_failout.json'))
    return json.load(open(os.path.join(TMP, 'no_failout.json')))['issues']


def m_exception_cross_corridor():
    d = dict(w=800, h=360, nodes=[], edges=[])
    svg_node(d, 'h1', 350, 100, 100, 40)
    svg_node(d, 'h2', 350, 180, 100, 40)
    svg_node(d, 'h3', 350, 260, 100, 40)      # happy 链 corridor center≈400 half≈122
    svg_node(d, 'x1', 100, 200, 80, 40)
    svg_node(d, 'x2', 620, 200, 80, 40)
    svg_edge(d, [(180, 220), (700, 220)], 'exception')   # x 180..700 穿透 corridor[~278..522]
    sp = write_text(os.path.join(TMP, 'corridor.svg'), render_svg_str(d))
    ir = {'diagram': {'type': 'flowchart'},
          'nodes': [{'id': f'h{i}', 'type': 'task', 'importance': 'primary', 'path_role': 'happy_path'}
                    for i in (1, 2, 3)],
          'edges': []}
    ip = write_text(os.path.join(TMP, 'corridor.ir.yaml'), json.dumps(ir))
    qa_layout.run(ip, sp, json_out=os.path.join(TMP, 'corridor.json'))
    rep = json.load(open(os.path.join(TMP, 'corridor.json')))
    return rep['issues'], rep['warnings']


def m_target_size_unreadable():
    # 目标宽度下即使唯一角色(n-title)也过小 → Visual Gate 必须 FAIL。
    d = dict(w=1400, h=800, nodes=[], edges=[])
    svg_node_txt(d, 'n1', 640, 100, 120, 40, 'task', 'n-title', 14, '正文节点')
    p = write_text(os.path.join(TMP, 'tsize.svg'), render_svg_str(d))
    ok, rep = render_svg.check_readability(p, 360)   # scale0.257 → node_title≈3.6px<11
    return [] if ok else [rep['fail_reason']]


def m_small_label():
    # 防当前 Visual Gate 漏洞：正文(node_title)可读，但更小的 edge-label 过小。
    # 设计 1400，目标 1120 → scale 0.8：node_title 14→11.2(≥11 可读)，edge_label 10.5→8.4(<9)。
    d = dict(w=1400, h=800, nodes=[], edges=[])
    d["nodes"].append(
        '<g class="node" data-id="a" data-type="task">'
        '<rect x="640" y="100" width="120" height="40"/>'
        '<text class="n-title" x="700" y="120" text-anchor="middle" '
        'font-size="14">成功继续</text></g>')
    d["nodes"].append(
        '<text class="elabel" x="700" y="220" text-anchor="middle" '
        'font-size="10.5">重试后仍失败 → 转人工</text>')
    p = write_text(os.path.join(TMP, 'small_label.svg'), render_svg_str(d))
    ok, rep = render_svg.check_readability(p, 1120)
    nr = rep['roles'].get('node_title', {})
    er = rep['roles'].get('edge_label', {})
    if not ok and nr.get('ok') and not er.get('ok'):
        return (nr.get('ok'), er.get('ok'), er.get('min_rendered'), er.get('threshold'),
                rep['fail_reason'])
    return None   # 场景未形成（正文不可读或 label 意外达标）→ 视为 LEAKED


def m_lane_containment():
    # 节点落出 Owner 泳道容器（泳道 y 96..556，节点底边 578>556）→ layout.lane 必须 FAIL。
    ir = {'diagram': {'type': 'swimlane'},
          'lanes': [{'id': 'agent', 'name': 'Agent'}],
          'nodes': [{'id': 'n1', 'type': 'task', 'title': '回复完成', 'lane': 'agent'}],
          'edges': []}
    d = dict(w=1400, h=800, nodes=[], edges=[])
    d["nodes"].append(
        '<rect class="lane-bg" x="40" y="96" width="1320" height="460" data-lane="agent"/>')
    svg_node_txt(d, 'n1', 640, 540, 160, 38, 'task', 'n-title', 14, '回复完成')
    ip = write_text(os.path.join(TMP, 'lane.ir.yaml'), json.dumps(ir))
    sp = write_text(os.path.join(TMP, 'lane.svg'), render_svg_str(d))
    qa_layout.run(ip, sp, json_out=os.path.join(TMP, 'lane.json'))
    rep = json.load(open(os.path.join(TMP, 'lane.json')))
    return rep['issues']


def m_wrong_side_target():
    # 边从目标框裸点进入其内部（source.right → target.right），最终才落 far-side 锚点。
    # 终段中点落在目标 bbox 内 → geometry(target_ingress) 必须 FAIL。
    d = dict(w=800, h=300, nodes=[], edges=[])
    svg_node(d, 'a', 60, 100, 100, 40)
    svg_node(d, 'b', 300, 100, 220, 40)          # b bbox x300..520, y100..140（宽目标，同 U04）
    svg_edge(d, [(160, 120), (520, 120)])        # 终段中点(340,120)进入 b 内部（301.5..518.5）
    p = write_text(os.path.join(TMP, 'wrong_side.svg'), render_svg_str(d))
    return qa_geometry.check_target_ingress(qa_geometry.parse_svg(p))


def m_micro_jog():
    # 首棒 15px(< stub_min 24) 随后立即 90° 转弯 → geometry(micro_jog) 必须 FAIL。
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 'a', 100, 100, 100, 40)
    svg_node(d, 'b', 300, 300, 100, 40)
    svg_edge(d, [(200, 120), (215, 120), (215, 300)])   # 首棒 15px 后转直下
    p = write_text(os.path.join(TMP, 'micro_jog.svg'), render_svg_str(d))
    return qa_geometry.check_micro_jog(qa_geometry.parse_svg(p))


def m_edge_near_overlap():
    # 两条平行竖直边仅相距 10px(< near_overlap_gap 16) 且并行 300px(>= len)
    # → geometry(edge_near_overlap) 必须 FAIL。
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_edge(d, [(200, 100), (200, 400)])
    svg_edge(d, [(210, 100), (210, 400)])
    p = write_text(os.path.join(TMP, 'near_overlap.svg'), render_svg_str(d))
    return qa_geometry.check_edge_near_overlap(qa_geometry.parse_svg(p))


def m_lane_inner_padding():
    # 节点虽落在泳道内（未越界）、但压到 Lane 底边、不满足 inner_padding≥24
    # → layout(lane-pad) 必须 FAIL。
    ir = {'diagram': {'type': 'swimlane'},
          'lanes': [{'id': 'agent', 'name': 'Agent'}],
          'nodes': [{'id': 'n1', 'type': 'task', 'title': '转人工接管', 'lane': 'agent'}],
          'edges': []}
    d = dict(w=1400, h=600, nodes=[], edges=[])
    d["nodes"].append(
        '<rect class="lane-bg" x="40" y="96" width="1320" height="460" data-lane="agent"/>')
    # 泳道底边 556，内边距要求底边≤532；节点底 570 → 差 38px
    svg_node_txt(d, 'n1', 640, 540, 160, 30, 'task', 'n-title', 14, '转人工接管')
    ip = write_text(os.path.join(TMP, 'lane_pad.ir.yaml'), json.dumps(ir))
    sp = write_text(os.path.join(TMP, 'lane_pad.svg'), render_svg_str(d))
    qa_layout.run(ip, sp, json_out=os.path.join(TMP, 'lane_pad.json'))
    return json.load(open(os.path.join(TMP, 'lane_pad.json')))['issues']


def m_off_center_anchor():
    # 端点虽落在矩形左边界上，但距左边界中点 14px（> anchor_tolerance 3）
    # → RC3 的 `tol+12` fallback 会放行；RC4-lite P0-A 收紧后 geometry(anchors) 必须 FAIL。
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 'a', 100, 100, 100, 40)          # 左 anchor (100,120)
    svg_node(d, 'b', 300, 300, 100, 40)          # 左 anchor (300,320)
    # 起点落到 a 左边界 (100,120) 精确中点；终点落到 b 左边界但 y=334（距中点14px）
    svg_edge(d, [(100, 120), (300, 334)])
    p = write_text(os.path.join(TMP, 'off_center_anchor.svg'), render_svg_str(d))
    return qa_geometry.check_anchors(qa_geometry.parse_svg(p))


def m_edge_label_collision():
    # Edge Label 背景（svgkit 生成的 data-role rect）压进节点 bbox
    # → geometry(label_collision) 必须 FAIL。
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 't', 600, 100, 160, 40)          # 目标节点 bbox x600..760,y100..140
    d["edges"].append(
        '<path class="edge" data-kind="control" '
        'd="M 200 120 L 600 120"/>'
        '<rect data-role="edge-label" x="640" y="116" width="80" height="16"/>')
    p = write_text(os.path.join(TMP, 'label_collision.svg'), render_svg_str(d))
    diag = qa_geometry.parse_svg(p)
    return qa_geometry.check_edge_label_collision(diag)


def m_source_egress():
    # 边从源节点 far-side 口露出后反向折回穿进源体内部（source.bottom → 折回 source 上区）
    # → geometry(source_egress) 必须 FAIL（target_ingress 的对称版）。
    d = dict(w=800, h=600, nodes=[], edges=[])
    svg_node(d, 's', 100, 100, 200, 40)          # 源 bbox x100..300,y100..140；bottom anchor(200,140)
    svg_node(d, 't', 100, 300, 200, 40)          # target top(200,300)
    # 起点 s.bottom(200,140)；首段上升折回源内部 (200,128)——中点(200,134) 落入 s bbox
    svg_edge(d, [(200, 140), (200, 128), (300, 128), (360, 128), (360, 300), (200, 300)])
    p = write_text(os.path.join(TMP, 'source_egress.svg'), render_svg_str(d))
    return qa_geometry.check_source_egress(qa_geometry.parse_svg(p))


def positive_control():
    svg = os.path.join(SK, 'assets', 'golden', 'golden02_duallink.svg')
    ir = os.path.join(SK, 'assets', 'golden', 'golden02_duallink.ir.yaml')
    return (qa_geometry.run(svg, json_out=None),
            qa_semantic.run(ir, json_out=None),
            qa_layout.run(ir, svg, json_out=None))


MUTATIONS = [
    ('y_overflow', m_y_overflow,
     lambda iss: len(iss) > 0,
     '节点压到画布底部安全区外，Geometry 必须 FAIL'),
    ('pure_cycle', m_pure_cycle, lambda r: any('closure' in i or 'has no path' in i for i in r[1]),
     '与 End 断开的纯死循环，Semantic(closure) 必须 FAIL'),
    ('wrong_anchor', m_wrong_anchor, lambda iss: len(iss) > 0,
     '边终点不在任何节点锚点上，Geometry(anchors) 必须 FAIL'),
    ('line_thru_node', m_line_thru_node, lambda iss: len(iss) > 0,
     '边直穿无关节点 bbox，Geometry(line_through_node) 必须 FAIL'),
    ('no_failout_external', m_no_failout, lambda iss: any('failout' in i for i in iss),
     '外部调用无任何失败出口，Semantic(failout) 必须 FAIL'),
    ('exception_cross_corridor', m_exception_cross_corridor,
     lambda r: len(r[0]) > 0 or any('corridor' in w for w in r[1]),
     '异常横段穿透主走廊，Layout 必须至少 WARN/FAIL'),
    ('target_size_unreadable', m_target_size_unreadable, lambda iss: len(iss) > 0,
     '目标尺寸下正文过小，Visual Gate 必须 FAIL'),
    ('small_label', m_small_label,
     lambda r: r is not None and r[0] is True and r[1] is False,
     '正文(node_title)可读但 edge-label 过小，Visual Gate 必须 FAIL（防旁路只查正文）'),
    ('lane_containment', m_lane_containment, lambda iss: any('lane' in i for i in iss),
     '节点落出 Owner 泳道容器，Layout(lane) 必须 FAIL'),
    ('wrong_side_target', m_wrong_side_target, lambda iss: any('target_ingress' in i for i in iss),
     '边从目标框错误一侧穿入再落 far-side 锚点，Geometry(target_ingress) 必须 FAIL'),
    ('micro_jog', m_micro_jog, lambda iss: any('micro_jog' in i for i in iss),
     '多段边首/尾短棒 <24px 后立即转弯，Geometry(micro_jog) 必须 FAIL'),
    ('edge_near_overlap', m_edge_near_overlap, lambda iss: any('near_overlap' in i for i in iss),
     '两条平行边长区间间距 <16px 挤成一团，Geometry(edge_near_overlap) 必须 FAIL'),
    ('lane_inner_padding', m_lane_inner_padding, lambda iss: any('lane-pad' in i for i in iss),
     '节点落在泳道内但压边不满足 inner_padding≥24，Layout(lane-pad) 必须 FAIL'),
    ('off_center_anchor', m_off_center_anchor, lambda iss: any('anchor' in i for i in iss),
     '端点落在矩形边界但距中点>anchor_tolerance，Geometry(anchors) 必须 FAIL（收紧 P0-A）'),
    ('edge_label_collision', m_edge_label_collision, lambda iss: any('label-collision' in i for i in iss),
     'Edge Label 背景压进节点 bbox，Geometry(label_collision) 必须 FAIL'),
    ('source_egress', m_source_egress, lambda iss: any('source_egress' in i for i in iss),
     '边从源节点 far-side 口反向折回穿进源体，Geometry(source_egress) 必须 FAIL（对称）'),
]


def run(spec=None):
    print('=== positive control: clean golden02 ===')
    g, s, l = positive_control()
    print('   geometry=%d semantic=%d layout=%d -> %s' % (g, s, l, 'PASS' if (g, s, l) == (0, 0, 0) else 'FAIL'))
    pok = (g, s, l) == (0, 0, 0)

    results = []
    for name, builder, pred, desc in MUTATIONS:
        if spec and name not in spec:
            continue
        caught = False
        payload = None
        try:
            payload = builder()
            caught = pred(payload)
        except Exception as ex:
            payload = ('ERROR', str(ex))
            print('   ! builder raised:', ex)
        label = 'PASS' if caught else "*** LEAKED (validator didn't catch) ***"
        print('\n[mutation] %-24s -> %s' % (name, label))
        print('   expect:', desc)
        if isinstance(payload, list) and payload:
            print('   detail:', payload[:3])
        results.append((name, caught))

    ok = pok and all(c for _, c in results)
    n_caught = sum(1 for _, c in results if c)
    print('\n=== mutation_runner RESULT: %s (%d/%d caught) ==='
          % ('ALL-KILLED' if ok else 'LEAKED', n_caught, len(results)))
    return 0 if ok else 1


if __name__ == '__main__':
    spec = None
    if '--m' in sys.argv:
        spec = set(sys.argv[sys.argv.index('--m') + 1].split(','))
    sys.exit(run(spec))
