#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
arch_mutation_runner.py — Architecture v1.1 (RC2.1) 突变测试。

RC2 基础 6 项（信息语法 / 层级 / 边界 / 法向）：
  A01 no_hierarchy         所有框同尺寸、无层级反模式             → qa_arch.structure           必须 FAIL
  A02 saturated_edges      产品架构画成满屏依赖图（关系超预算）      → qa_arch.saturation           必须 FAIL
  A03 missing_layer_band   IR 声明了 layer 但 SVG 没画层带         → qa_arch.layer_band_present   必须 FAIL
  A04 invalid_crosscut_span cross-cutting 的 spans 指向不存在的层  → qa_arch.cross_cutting        必须 FAIL
  A05 missing_system_boundary style=system_boundary 却没有边界盒   → qa_arch.boundary             必须 FAIL
  A06 bad_anchor_normality 边沿切向滑进 top/bottom/left/right 锚   → qa_arch.anchor_normality     必须 FAIL

RC2.1 Release Truth Closure 新增 6 项（IR ↔ SVG 最终成品一致 + 目标盒）：
  A07 swapped_layer_y      SVG 层带真实 y 顺序与 IR.layer_order 相反 → qa_arch.layer_order_vs_svg 必须 FAIL
  A08 missing_relation     IR 声明 relation 但 SVG 未画出 / 多画未声明 → qa_arch.relation_consistency 必须 FAIL
  A09 missing_title        IR 声明 title/subtitle 但 SVG 未渲染       → qa_arch.title              必须 FAIL
  A10 invalid_style_mode   diagram.style 拼错（超出枚举）              → qa_arch.style_mode          必须 FAIL
  A11 empty_crosscut_spans SVG data-spans 空而 IR spans 非空（空逃逸） → qa_arch.cross_cutting        必须 FAIL
  A12 deck_overflow        design 高超 deck 目标盒（缩放后高>660）    → qa_arch.surface_box         必须 FAIL

每种突变都带「正控」：一个结构干净、法向进出、无跨切声明的 healthy 架构 IR+SVG
跑同一套 qa_arch 必须 0 issue，证明"不是 runner 一跑就报失败"。

usage: python3 arch_mutation_runner.py [--m A01,A02]
exit: 0 = N/N ALL-KILLED 且正控通过；1 = 任一 LEAKED
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SK, 'scripts'))

import qa_arch

TMP = os.path.join(HERE, '_arch_mutation_tmp')
os.makedirs(TMP, exist_ok=True)
FONT = 14


# ---------- SVG 构造 helpers（与 qa_arch.parse_svg 约定对齐）----------
def svg_layer_band(svg, lid, x, y, w, h):
    svg["bands"].append(
        f'<rect class="layer-band" data-layer="{lid}" x="{x}" y="{y}" '
        f'width="{w}" height="{h}"/>')
    return y, y + h


def svg_container(svg, cid, x, y, w, h, kind='group'):
    svg["cont"].append(
        f'<rect class="container" data-container="{cid}" data-kind="{kind}" '
        f'x="{x}" y="{y}" width="{w}" height="{h}"/>')
    return (x, y, w, h)


def svg_cross_cutting(svg, cid, x, y, w, h, spans):
    svg["cc"].append(
        f'<rect class="cross-cutting" data-cross-cutting="{cid}" '
        f'data-spans="{",".join(spans)}" x="{x}" y="{y}" width="{w}" height="{h}"/>')


def svg_node(svg, nid, x, y, w, h, layer=None, container=None):
    attrs = f'data-layer="{layer}"' if layer else ''
    if container:
        attrs += f' data-container="{container}"'
    shape = f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/>'
    svg["nodes"].append(
        f'<g class="node" data-id="{nid}" {attrs.strip()}>'
        f'{shape}<text x="{x + w / 2}" y="{y + h / 2}" text-anchor="middle" '
        f'font-size="{FONT}">{nid}</text></g>')
    return (x, y, w, h)


def svg_edge(svg, pts, rid=None, frm=None, to=None):
    dd = ' '.join(f'M {pts[0][0]} {pts[0][1]}' if i == 0 else f'L {p[0]} {p[1]}'
                  for i, p in enumerate(pts))
    rel = ''
    if rid:
        rel += f' data-relation-id="{rid}"'
    if frm:
        rel += f' data-from="{frm}"'
    if to:
        rel += f' data-to="{to}"'
    svg["edges"].append(f'<path class="edge" data-kind="control"{rel} d="{dd}"/>')


def svg_gtitle(svg, text, x=24, y=38):
    svg["bands"].append(f'<text x="{x}" y="{y}" class="gtitle">{text}</text>')


def svg_subtitle(svg, text, x=24, y=62):
    svg["bands"].append(f'<text x="{x}" y="{y}" class="lane-sub" data-arch-sub="1" '
                        f'font-size="12">{text}</text>')


def svg_str(svg, w=1200, h=700):
    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    out += ['  ' + e for e in svg["bands"]]
    out += ['  ' + e for e in svg["cont"]]
    out += ['  ' + e for e in svg["cc"]]
    out += ['  ' + e for e in svg["edges"]]
    out += ['  ' + n for n in svg["nodes"]]
    out.append('</svg>')
    return '\n'.join(out)


def new_svg():
    return {"nodes": [], "edges": [], "bands": [], "cont": [], "cc": []}


def write_text(path, s):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(s)
    return path


def write_ir(path, ir):
    return write_text(path, json.dumps(ir, ensure_ascii=False))


def run_qa(ir, svg, name, w=1200, h=700):
    """写 IR+SVG 临时文件，跑 qa_arch，返回 (issues, exit_code)。"""
    ir_path = write_ir(os.path.join(TMP, name + '.ir.yaml'), ir)
    svg_path = write_text(os.path.join(TMP, name + '.svg'), svg_str(svg, w=w, h=h))
    json_path = os.path.join(TMP, name + '.json')
    qa_arch.run(ir_path, svg_path, json_out=json_path)
    rep = json.load(open(json_path, encoding='utf-8'))
    return rep['issues']


# ---------- 正控：干净健康架构（14 项检查全过）----------
def positive_control():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a', 'l_b'],
                      'title': '健康示例', 'subtitle': 'PASS'},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''},
                     {'id': 'l_b', 'label': '数据层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': 'high'},
                         {'id': 'c2', 'layer': 'l_b', 'container': None,
                          'kind': 'database', 'responsibility': '', 'importance': 'high'}],
          'relations': [{'from': 'c1', 'to': 'c2', 'kind': 'call',
                         'direction': 'forward', 'type': 'http'}]}
    svg = new_svg()
    svg_gtitle(svg, '健康示例')
    svg_subtitle(svg, 'PASS')
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 200)      # y0=60 y1=260
    svg_layer_band(svg, 'l_b', 60, 280, 1080, 200)     # y0=280 y1=480
    svg_node(svg, 'c1', 500, 100, 150, 40, layer='l_a')   # 中心 y=120 ∈[72,248]
    svg_node(svg, 'c2', 500, 300, 150, 40, layer='l_b')   # 中心 y=320 ∈[292,468]
    # 正控必须带 relation 溯源（data-from/data-to），否则 IR 有 relation、SVG 无对应边 → relation_consistency FAIL
    svg_edge(svg, [(575, 140), (575, 300)], rid='r_c1__c2', frm='c1', to='c2')  # bottom→top 法向
    issues = run_qa(ir, svg, 'pos')
    return issues


# ---------- A01 no_hierarchy ----------
def m_no_hierarchy():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai'},
          'layers': [],
          'components': [{'id': 'c1', 'layer': None, 'kind': 'service',
                          'responsibility': '', 'importance': ''},
                         {'id': 'c2', 'layer': None, 'kind': 'service',
                          'responsibility': '', 'importance': ''}],
          'relations': []}
    svg = new_svg()                      # 无 layer-band、无 container
    svg_node(svg, 'c1', 200, 100, 160, 40)   # 所有框同尺寸、无层级
    svg_node(svg, 'c2', 200, 200, 160, 40)
    return run_qa(ir, svg, 'A01')


# ---------- A02 saturated_edges ----------
def m_saturated_edges():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'product_capability',   # 预算 8
                      'layer_order': ['l_a']},
          'layers': [{'id': 'l_a', 'label': '能力', 'note': ''}],
          'components': [{'id': c, 'layer': 'l_a', 'container': None,
                          'kind': 'capability', 'responsibility': '', 'importance': ''}
                         for c in ('c1', 'c2', 'c3', 'c4')],
          'relations': [
              {'from': 'c1', 'to': 'c2', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c1', 'to': 'c3', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c1', 'to': 'c4', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c2', 'to': 'c1', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c2', 'to': 'c3', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c2', 'to': 'c4', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c3', 'to': 'c1', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c3', 'to': 'c2', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c3', 'to': 'c4', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
              {'from': 'c4', 'to': 'c1', 'kind': 'call', 'direction': 'sideways', 'type': 'm'},
          ]}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 80, 1080, 280)    # y0=80 y1=360
    xs = [250, 520, 790, 1060]
    for i, c in enumerate(('c1', 'c2', 'c3', 'c4')):
        svg_node(svg, c, xs[i] - 70, 190, 140, 40, layer='l_a')   # 中心 y=210 ∈[92,348]
    return run_qa(ir, svg, 'A02')


# ---------- A03 missing_layer_band ----------
def m_missing_layer_band():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a', 'l_b']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''},
                     {'id': 'l_b', 'label': '数据层', 'note': ''}],
          'components': [],
          'relations': []}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 200)   # l_b 的 layer-band 缺失
    return run_qa(ir, svg, 'A03')


# ---------- A04 invalid_crosscut_span ----------
def m_invalid_crosscut_span():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''}],
          'components': [],
          'relations': [],
          'cross_cutting': {'items': [{'id': 'gov', 'label': '安全 · 审计',
                                       'spans': ['l_a', 'ghost_layer']}]}}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 200)
    svg_cross_cutting(svg, 'gov', 60, 620, 1080, 56, ['l_a', 'ghost_layer'])
    return run_qa(ir, svg, 'A04')


# ---------- A05 missing_system_boundary ----------
def m_missing_system_boundary():
    ir = {'diagram': {'type': 'architecture', 'style': 'system_boundary',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a']},
          'layers': [{'id': 'l_a', 'label': 'Agent', 'note': ''}],
          'containers': [{'id': 'grp', 'kind': 'group', 'title': '通用分组'}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': 'grp',
                          'kind': 'service', 'responsibility': '', 'importance': 'high'}],
          'relations': []}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 360)     # y0=60 y1=420
    svg_container(svg, 'grp', 100, 80, 900, 300, kind='group')   # 只有 group，无 system 边界盒
    svg_node(svg, 'c1', 500, 150, 150, 40, layer='l_a', container='grp')  # 中心 y=170 ∈[72,408]
    return run_qa(ir, svg, 'A05')


# ---------- A06 bad_anchor_normality ----------
def m_bad_anchor_normality():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'kind': 'service',
                          'responsibility': '', 'importance': ''},
                         {'id': 'c2', 'layer': 'l_a', 'kind': 'service',
                          'responsibility': '', 'importance': ''}],
          'relations': [{'from': 'c1', 'to': 'c2', 'kind': 'call',
                         'direction': 'sideways', 'type': 'http'}]}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 300)     # y0=60 y1=360
    svg_node(svg, 'c1', 100, 100, 100, 40, layer='l_a')      # 中心 y=120 ∈[72,348]
    svg_node(svg, 'c2', 300, 100, 100, 40, layer='l_a')      # top anchor (350,100)
    # 末段水平 (500,100)→(350,100) 滑进 c2 的 top 锚点 → 切向进入，非法向
    svg_edge(svg, [(150, 130), (150, 260), (500, 260), (500, 100), (350, 100)],
             rid='r_c1__c2', frm='c1', to='c2')
    return run_qa(ir, svg, 'A06')


# ---------- A07 swapped_layer_y（RC2.1 P0：真实 y 顺序）----------
def m_swapped_layer_y():
    """IR.layer_order=[l_a,l_b]，但 SVG 把 l_a 画在 l_b 下方 → 真 y 顺序 [l_b,l_a] ≠ IR → FAIL。"""
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a', 'l_b']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''},
                     {'id': 'l_b', 'label': '数据层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': ''},
                         {'id': 'c2', 'layer': 'l_b', 'container': None,
                          'kind': 'database', 'responsibility': '', 'importance': ''}],
          'relations': [{'from': 'c1', 'to': 'c2', 'kind': 'call',
                         'direction': 'forward', 'type': 'http'}]}
    svg = new_svg()
    # 故意把 l_b 放上、l_a 放下：SVG 实际 y 顺序 [l_b, l_a]，与 IR 相反
    svg_layer_band(svg, 'l_b', 60, 60, 1080, 200)        # y0=60   （数据层却在最上）
    svg_layer_band(svg, 'l_a', 60, 300, 1080, 200)       # y0=300  （服务层却在最下）
    # 组件必须待在各自带内，使"唯一真罪证"是层序而非 contained
    svg_node(svg, 'c2', 500, 100, 150, 40, layer='l_b')  # 中心 y=120 ∈[72,248]
    svg_node(svg, 'c1', 500, 340, 150, 40, layer='l_a')  # 中心 y=360 ∈[312,488]
    # c1(l_a,下) → c2(l_b,上) 竖直法向：c1 top→c2 bottom
    svg_edge(svg, [(575, 340), (575, 140)], rid='r_c1__c2', frm='c1', to='c2')
    return run_qa(ir, svg, 'A07')


# ---------- A08 missing_relation（RC2.1 P0：IR↔SVG relation 强一致）----------
def m_missing_relation():
    """IR 声明 c1→c2，但 SVG 画的是 c1→c3（并漏掉 c1→c2）→ relation_consistency 双向都 FAIL。"""
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a', 'l_b']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''},
                     {'id': 'l_b', 'label': '数据层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': ''},
                         {'id': 'c3', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': ''},
                         {'id': 'c2', 'layer': 'l_b', 'container': None,
                          'kind': 'database', 'responsibility': '', 'importance': ''}],
          'relations': [{'from': 'c1', 'to': 'c2', 'kind': 'call',
                         'direction': 'forward', 'type': 'http'}]}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 200)        # y0=60 y1=260
    svg_layer_band(svg, 'l_b', 60, 280, 1080, 200)       # y0=280 y1=480
    svg_node(svg, 'c1', 200, 100, 140, 40, layer='l_a')  # 中心 y=120 ∈[72,248]
    svg_node(svg, 'c3', 420, 100, 140, 40, layer='l_a')  # 同层
    svg_node(svg, 'c2', 640, 300, 140, 40, layer='l_b')  # 中心 y=320 ∈[292,468]
    # 只画 c1→c3；IR 里声明的 c1→c2 故意漏画 → 双向都该 FAIL
    svg_edge(svg, [(340, 120), (420, 120)], rid='r_c1__c3', frm='c1', to='c3')  # 同层左右
    return run_qa(ir, svg, 'A08')


# ---------- A09 missing_title（RC2.1 P0：Title 进入 QA 闭环）----------
def m_missing_title():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a'],
                      'title': '必须有标题',
                      'subtitle': '必须有副标题'},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': ''}],
          'relations': []}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 300)
    svg_node(svg, 'c1', 525, 140, 150, 40, layer='l_a')               # 中心 y=160 ∈[72,348]
    # 不透出任何 gtitle / data-arch-sub → 与 IR 声明不一致 → title FAIL
    return run_qa(ir, svg, 'A09')


# ---------- A10 invalid_style_or_mode（RC2.1 P0：枚举硬校验）----------
def m_invalid_style_mode():
    ir = {'diagram': {'type': 'architecture', 'style': 'layred',     # 拼错 style
                      'architecture_mode': 'system_ai', 'layer_order': ['l_a']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': ''}],
          'relations': []}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 300)
    svg_node(svg, 'c1', 525, 140, 150, 40, layer='l_a')
    return run_qa(ir, svg, 'A10')


# ---------- A11 empty_crosscut_spans（RC2.1 P0：spans 空逃逸口已封）----------
def m_empty_crosscut_spans():
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a', 'l_b']},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''},
                     {'id': 'l_b', 'label': '数据层', 'note': ''}],
          'components': [],
          'relations': [],
          'cross_cutting': {'items': [{'id': 'cov', 'label': '安全 · 审计',
                                       'spans': ['l_a', 'l_b']}]}}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 200)
    svg_layer_band(svg, 'l_b', 60, 280, 1080, 200)
    # SVG data-spans 为空字符串 —— 旧实现会因 `if band['spans']` 跳过 mismatch；新实现必须 FAIL
    svg_cross_cutting(svg, 'cov', 60, 620, 1080, 56, [])
    return run_qa(ir, svg, 'A11')


# ---------- A12 deck_overflow（RC2.1 P0-4：Surface Box Gate）----------
def m_deck_overflow():
    """target_surface=deck（1100 宽 → 高 ≤660）。设计 1200x1200 → 缩放后高 1100 > 660 → FAIL。
    结构完全健康，唯一罪证是超出 deck 目标盒，专杀「只检查宽度、不检查高度」的旧 gate。"""
    ir = {'diagram': {'type': 'architecture', 'style': 'layered',
                      'architecture_mode': 'system_ai',
                      'layer_order': ['l_a', 'l_b'],
                      'target_surface': 'deck'},
          'layers': [{'id': 'l_a', 'label': '服务层', 'note': ''},
                     {'id': 'l_b', 'label': '数据层', 'note': ''}],
          'components': [{'id': 'c1', 'layer': 'l_a', 'container': None,
                          'kind': 'service', 'responsibility': '', 'importance': ''},
                         {'id': 'c2', 'layer': 'l_b', 'container': None,
                          'kind': 'database', 'responsibility': '', 'importance': ''}],
          'relations': [{'from': 'c1', 'to': 'c2', 'kind': 'call',
                         'direction': 'forward', 'type': 'http'}]}
    svg = new_svg()
    svg_layer_band(svg, 'l_a', 60, 60, 1080, 200)        # y0=60 y1=260
    svg_layer_band(svg, 'l_b', 60, 280, 1080, 200)       # y0=280 y1=480
    svg_node(svg, 'c1', 500, 100, 150, 40, layer='l_a')  # 中心 y=120 ∈[72,248]
    svg_node(svg, 'c2', 500, 300, 150, 40, layer='l_b')  # 中心 y=320 ∈[292,468]
    svg_edge(svg, [(575, 140), (575, 300)], rid='r_c1__c2', frm='c1', to='c2')  # bottom→top 法向
    return run_qa(ir, svg, 'A12', w=1200, h=1200)      # 设计 1200x1200 → deck 缩放后 h=1100 > 660


MUTATIONS = [
    ('A01_no_hierarchy', m_no_hierarchy,
     lambda iss: any('structure' in i for i in iss),
     '所有框同尺寸、无层级（无 layer-band/container）→ structure 必须 FAIL'),
    ('A02_saturated_edges', m_saturated_edges,
     lambda iss: any('saturation' in i for i in iss),
     '产品架构关系超预算（10>8）→ saturation 必须 FAIL'),
    ('A03_missing_layer_band', m_missing_layer_band,
     lambda iss: any('layer_band_present' in i for i in iss),
     'IR 声明 l_b 但 SVG 缺 l_b 层带 → layer_band_present 必须 FAIL（信息丢失）'),
    ('A04_invalid_crosscut_span', m_invalid_crosscut_span,
     lambda iss: any('cross_cutting' in i and '不存在' in i for i in iss),
     'cross-cutting spans 指向不存在的 layer → cross_cutting 必须 FAIL'),
    ('A05_missing_system_boundary', m_missing_system_boundary,
     lambda iss: any('boundary' in i for i in iss),
     'style=system_boundary 但无 kind=system 边界盒 → boundary 必须 FAIL'),
    ('A06_bad_anchor_normality', m_bad_anchor_normality,
     lambda iss: any('anchor_normality' in i for i in iss),
     '边切向滑进 top 锚点（末段水平）→ anchor_normality 必须 FAIL'),
    ('A07_swapped_layer_y', m_swapped_layer_y,
     lambda iss: any('layer_order_vs_svg' in i for i in iss),
     'SVG 层带真实 y 顺序与 IR.layer_order 相反 → layer_order_vs_svg 必须 FAIL'),
    ('A08_missing_relation', m_missing_relation,
     lambda iss: any('relation_consistency' in i for i in iss),
     'IR 声明 relation 但 SVG 未画出 / 多画未声明 → relation_consistency 必须 FAIL'),
    ('A09_missing_title', m_missing_title,
     lambda iss: any('title' in i for i in iss),
     'IR 声明 title/subtitle 但 SVG 未渲染 → title 必须 FAIL'),
    ('A10_invalid_style_mode', m_invalid_style_mode,
     lambda iss: any('style_mode' in i for i in iss),
     'diagram.style 拼错（layred）→ style_mode 必须 FAIL'),
    ('A11_empty_crosscut_spans', m_empty_crosscut_spans,
     lambda iss: any('cross_cutting' in i for i in iss),
     'SVG data-spans 为空而 IR spans 非空 → cross_cutting 必须 FAIL（空逃逸口已封）'),
    ('A12_deck_overflow', m_deck_overflow,
     lambda iss: any('surface_box' in i for i in iss),
     'design 高超 deck 目标盒（缩放后高>660）→ surface_box 必须 FAIL'),
]


def main(spec=None):
    print('=== positive control: clean healthy architecture ===')
    issues = positive_control()
    # 正控必须干净：除 cross_cutting/boundary 相关可忽略（本正控未声明，绝不应出现）
    pok = len(issues) == 0
    print('   qa_arch issues=%d -> %s' % (len(issues), 'PASS' if pok else 'FAIL'))
    if issues:
        for i in issues[:10]:
            print('     ', i)

    results = []
    for name, builder, pred, desc in MUTATIONS:
        if spec and name not in spec and name[3:] not in spec:
            continue
        caught = False
        payload = None
        try:
            payload = builder()
            caught = pred(payload)
        except Exception as ex:
            payload = ('ERROR', str(ex))
            print('   ! builder raised:', ex)
        label = 'PASS' if caught else "*** LEAKED (qa_arch didn't catch) ***"
        print('\n[mutation] %-26s -> %s' % (name, label))
        print('   expect:', desc)
        if isinstance(payload, list) and payload:
            print('   detail:', payload[:3])
        results.append((name, caught))

    ok = pok and all(c for _, c in results)
    n_caught = sum(1 for _, c in results if c)
    print('\n=== arch_mutation_runner RESULT: %s (%d/%d caught) ==='
          % ('ALL-KILLED' if ok else 'LEAKED', n_caught, len(MUTATIONS)))
    return 0 if ok else 1


if __name__ == '__main__':
    spec = None
    if '--m' in sys.argv:
        spec = set(sys.argv[sys.argv.index('--m') + 1].split(','))
    sys.exit(main(spec))