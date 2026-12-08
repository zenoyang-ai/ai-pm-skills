#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
product_mutation_runner.py — Architecture RC3 Product Grammar Reset 突变测试。

针对「产品能力分层总览（capability_matrix）」语法（图1/图2 / qa_product.py），每个突变
只注入一个「单点语法罪证」，证明 qa_product 能按契约硬门槛抓到 wrong-diagram-grammar。
若任一突变 LEAKED（qa_product 没报对应 issue → 语法失守），退出码 1。

  P01 dependency_edge       产品总览却画了 Agent→RAG→DB 依赖线  → dependency_edge_count 必须 FAIL
  P02 rail_left             横切治理 Rail 被放到左/非右          → cross_cutting 必须 FAIL
  P03 two_layers            只有 2 层，非 [3,5] 分层矩阵          → layer_count 必须 FAIL
  P04 missing_rail          完全没有右侧治理 Rail                → cross_cutting 必须 FAIL
  P05 single_group          某层只有 1 个能力域（应 2–4）         → group_per_layer 必须 FAIL
  P06 col_variance          同层列宽差 > 2px                    → column_width_variance 必须 FAIL
  P07 missing_prog_arrow    层间↓ 数量 ≠ 层数-1                  → layer_progression 必须 FAIL
  P08 missing_layer_header  层 Header 实色缺失（header_h=0）      → layer_header 必须 FAIL
  P09 inter_layer_gap       层间距越界（>28px）                  → inter_layer_gap 必须 FAIL
  P10 deck_surface          目标档 deck（产品总览禁用）           → surface_box 必须 FAIL
  P11 floating_pill         能力域 Pill 飘到标题上方             → pill_alignment 必须 FAIL
  P12 mechanism_text_overflow Mechanism 描述多行穿出卡片          → text_bbox_containment 必须 FAIL
  P13 insufficient_bottom_padding 底部留白 <28px                  → bottom_padding 必须 FAIL
  P14 four_column_overflow  4 列能力域越出 Main Frame             → group_bbox_containment 必须 FAIL
  P15 uneven_card_count_overflow 某层卡数超出本层层高（卡穿出）   → capability_bbox_containment 必须 FAIL
  P16 rail_anchor_mismatch  治理项漂离其锚定层带                 → rail_semantic_alignment 必须 FAIL
  P17 card_horizontal_overflow 单张能力卡横向拉宽越过其列界      → capability_bbox_containment 必须 FAIL
  P18 rail_sub_overflow       rail 副文本超宽单行横冲盒缘         → rail_sub_containment 必须 FAIL
  P19 missing_rail_item       整张治理卡在 SVG 中丢失（IR 仍声明）→ rail_item_identity_consistency 必须 FAIL
  P20 duplicate_rail_identity 两张治理卡相同 title（身份重复）    → rail_item_identity_consistency 必须 FAIL

RC3.2.2 Routing+Production Guard Closure 新增：
  P21 invalid_rail_layer_ref  治理项引用不存在的层 L99             → rail_item_layer_ref_integrity 必须 FAIL
  P22 long_capability_text    超长能力名单行穿出卡片（测试绿但肉眼看穿）→ text_budget 必须 FAIL

RC3.1 泛化：P14 用 4 列、P15 用每层 2/4 卡混合（L1×2卡 / L2 含 4卡组），
证明 qa 不只过拟合 3×3 Golden。

RC3.2 Truth：P16 的锚定带改由 IR+Layer SVG bbox 独立解析（Oracle 不再取自 Renderer 自报
anchor_cy）；P17 是针对 capability_bbox_containment 升级为 4 向 bbox 的横向越界守卫。

正控：一个健康的 product golden（图1 语法四条层全齐）跑同一套 qa_product 必须 0 issue，
证明"不是 runner 一跑就报失败"。

usage: python3 product_mutation_runner.py [--m P01,P02]
exit: 0 = N/N ALL-KILLED 且正控通过；1 = 任一 LEAKED
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SK, 'scripts'))

import build_product as BP
import qa_product as QP

TMP = os.path.join(HERE, '_product_mutation_tmp')
os.makedirs(TMP, exist_ok=True)

BASE_TITLE = '跨境电商运营 Agent · 产品架构总览'
_BASE_SVG = None


def write_text(path, s):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(s)
    return path


def base_svg():
    global _BASE_SVG
    if _BASE_SVG is None:
        _BASE_SVG = BP.build_operator_golden().emit()
    return _BASE_SVG


def base_ir(**patch):
    ir = {'diagram': {'type': 'architecture', 'presentation_grammar': 'capability_matrix',
                      'architecture_mode': 'product_capability', 'style': 'layered',
                      'title': BASE_TITLE, 'target_surface': 'proposal', 'category': 'golden'}}
    d = ir['diagram']
    d.update(patch)
    return ir


def run_qa(name, ir, svg):
    ir_path = write_text(os.path.join(TMP, name + '.ir.yaml'),
                         _dump_yaml(ir))
    svg_path = write_text(os.path.join(TMP, name + '.svg'), svg)
    return QP.run(ir_path, svg_path)


def _dump_yaml(obj):
    import yaml
    return yaml.safe_dump(obj, allow_unicode=True, sort_keys=False)


def replace_nth(s, old, new, n):
    """把第 n 次出现的 old 替换为 new（n 从 1 起）。"""
    parts = s.split(old)
    if len(parts) <= n:
        return s
    return old.join(parts[:n]) + new + old.join(parts[n:])


# ---------- 正控：健康 product golden ----------
def positive_control():
    svg = base_svg()
    return run_qa('pos', base_ir(), svg)


# ---------- P01 dependency_edge ----------
def m_dependency_edge():
    svg = BP.build_neg_g01_as_dependency().emit()   # 依赖线 ×3
    return run_qa('P01', base_ir(), svg)


# ---------- P02 rail_left ----------
def m_rail_left():
    svg = base_svg().replace('data-placement="right"', 'data-placement="left"', 1)
    return run_qa('P02', base_ir(), svg)


# ---------- P03 two_layers ----------
def m_two_layers():
    s = BP.ProductCanvas('测试总览', 'mut', rail={'kind': 'governance', 'title': '治理',
                         'items': ['隔离', '审计']})
    s.add_layer('层A', [{'t': '域1', 'cards': ['能力1', '能力2']},
                        {'t': '域2', 'cards': ['能力1', '能力2']},
                        {'t': '域3', 'cards': ['能力1', '能力2']}])
    s.add_layer('层B', [{'t': '域1', 'cards': ['能力1', '能力2']},
                        {'t': '域2', 'cards': ['能力1', '能力2']},
                        {'t': '域3', 'cards': ['能力1', '能力2']}])
    ir = base_ir(title='测试总览', category='unseen')
    return run_qa('P03', ir, s.emit())


# ---------- P04 missing_rail ----------
def m_missing_rail():
    s = BP.ProductCanvas('测试总览', 'no rail', rail=None)
    for _ in range(4):
        s.add_layer('层X', [{'t': '域1', 'cards': ['能力1', '能力2']},
                            {'t': '域2', 'cards': ['能力1', '能力2']},
                            {'t': '域3', 'cards': ['能力1', '能力2']}])
    ir = base_ir(title='测试总览', category='unseen')
    return run_qa('P04', ir, s.emit())


# ---------- P05 single_group ----------
def m_single_group():
    s = BP.ProductCanvas('测试总览', 'mut', rail={'kind': 'governance', 'title': '治理',
                         'items': ['隔离', '审计']})
    s.add_layer('层A', [{'t': '域1', 'cards': ['能力1', '能力2']},
                        {'t': '域2', 'cards': ['能力1', '能力2']},
                        {'t': '域3', 'cards': ['能力1', '能力2']}])
    s.add_layer('层B', [{'t': '孤注一致', 'cards': ['能力1', '能力2', '能力3']}])
    s.add_layer('层C', [{'t': '域1', 'cards': ['能力1', '能力2']},
                        {'t': '域2', 'cards': ['能力1', '能力2']},
                        {'t': '域3', 'cards': ['能力1', '能力2']}])
    s.add_layer('层D', [{'t': '域1', 'cards': ['能力1', '能力2']},
                        {'t': '域2', 'cards': ['能力1', '能力2']},
                        {'t': '域3', 'cards': ['能力1', '能力2']}])
    ir = base_ir(title='测试总览', category='unseen')
    return run_qa('P05', ir, s.emit())


# ---------- P06 col_variance ----------
def m_col_variance():
    svg = base_svg()
    m = re.search(r'data-w="([\d.]+)"', svg)
    w = m.group(1) if m else '287.3'
    svg2 = replace_nth(svg, 'data-w="%s"' % w, 'data-w="%.1f"' % (float(w) - 6), 2)
    return run_qa('P06', base_ir(), svg2)


# ---------- P07 missing_prog_arrow ----------
def m_missing_prog_arrow():
    svg = re.sub(r'<g class="p-prog" data-progression-arrow="3">.*?</g>', '', base_svg(), flags=re.S)
    return run_qa('P07', base_ir(), svg)


# ---------- P08 missing_layer_header ----------
def m_missing_layer_header():
    svg = base_svg().replace('data-header-h="40"', 'data-header-h="0"', 1)
    return run_qa('P08', base_ir(), svg)


# ---------- P09 inter_layer_gap ----------
def m_inter_layer_gap():
    svg = base_svg().replace('data-y0="360"', 'data-y0="392"', 1)
    return run_qa('P09', base_ir(), svg)


# ---------- P10 deck_surface ----------
def m_deck_surface():
    svg = base_svg()
    return run_qa('P10', base_ir(target_surface='deck'), svg)


def _home(title='测试总览', mechanism=None, groups=None):
    """构造一个可用的 4 层 product matrix（3 组 × 3 卡），供 P11-P16 变异基底。"""
    s = BP.ProductCanvas(title, 'mut',
                         rail={'kind': 'governance', 'title': '治理',
                               'items': ['拦截', '审计']},
                         mechanism=mechanism)
    g = groups or [{'t': '域%d' % (j + 1), 'cards': ['能力1', '能力2', '能力3']}
                   for j in range(3)]
    for L in range(4):
        s.add_layer('层%d' % (L + 1), list(g))
    return s


# ---------- P11 floating_pill（P0-1）----------
def m_floating_pill():
    def lift(m):
        x, y = float(m.group(1)), float(m.group(2))
        return m.group(0).replace('y="%.1f"' % y, 'y="%.1f"' % (y - 10))
    svg = re.sub(r'<rect data-pill="1" x="([\d.]+)" y="([\d.]+)"[^>]*',
                 lift, base_svg(), count=1)
    return run_qa('P11', base_ir(), svg)


# ---------- P12 mechanism_text_overflow（P0-4）----------
def m_mechanism_text_overflow():
    long = ('这是一段故意设计得极长的机制描述文本用来验证描述文字换行与溢出守卫能否正确'
            '拦截超出卡片可视区域的描述内容它包含足够多的字符以保证必然多行渲染并最终越过'
            '卡片下边界触发text_bbox_containment告警')
    s = _home(mechanism={'title': '核心设计机制', 'cards': [('1', '机制A', long)]})
    return run_qa('P12', base_ir(title='测试总览', category='unseen'), s.emit())


# ---------- P13 insufficient_bottom_padding（P0-4）----------
def m_insufficient_bottom_padding():
    def shrink(m):
        h = int(m.group(1))
        return m.group(0).replace('height="%d"' % h, 'height="%d"' % (h - 34))
    svg = re.sub(r'data-canvas="1" x="0" y="0" width="\d+" height="(\d+)"',
                 shrink, base_svg(), count=1)
    return run_qa('P13', base_ir(), svg)


# ---------- P14 four_column_overflow（P0-2 泛化）----------
def m_four_column_overflow():
    groups4 = [{'t': '域%d' % (j + 1), 'cards': ['能1', '能2', '能3']} for j in range(4)]
    s = BP.ProductCanvas('测试总览', 'mut',
                         rail={'kind': 'governance', 'title': '治理', 'items': ['拦截', '审计']})
    s.add_layer('层1', groups4)
    for _ in range(3):
        s.add_layer('层X', [{'t': '域%d' % (j + 1), 'cards': ['能1', '能2', '能3']}
                            for j in range(3)])
    svg = s.emit()
    svg2 = svg.replace('data-col-right="970.0"', 'data-col-right="1000.0"', 1)
    return run_qa('P14', base_ir(title='测试总览', category='unseen'), svg2)


# ---------- P15 uneven_card_count_overflow（P0-3 泛化）----------
def m_uneven_card_count_overflow():
    s = BP.ProductCanvas('测试总览', 'mut',
                         rail={'kind': 'governance', 'title': '治理', 'items': ['拦截', '审计']})
    s.add_layer('层1', [{'t': '域A', 'cards': ['c1', 'c2']},
                        {'t': '域B', 'cards': ['c1', 'c2']},
                        {'t': '域C', 'cards': ['c1', 'c2']}])
    s.add_layer('层2', [{'t': '域A', 'cards': ['c1', 'c2', 'c3', 'c4']},
                        {'t': '域B', 'cards': ['c1', 'c2', 'c3']},
                        {'t': '域C', 'cards': ['c1', 'c2', 'c3']}])
    s.add_layer('层3', [{'t': '域A', 'cards': ['c1', 'c2', 'c3']},
                        {'t': '域B', 'cards': ['c1', 'c2', 'c3']},
                        {'t': '域C', 'cards': ['c1', 'c2', 'c3']}])
    s.add_layer('层4', [{'t': '域A', 'cards': ['c1', 'c2', 'c3']},
                        {'t': '域B', 'cards': ['c1', 'c2', 'c3']},
                        {'t': '域C', 'cards': ['c1', 'c2', 'c3']}])
    svg = s.emit()

    def shrink(m):
        cy, ch, bb = float(m.group(1)), float(m.group(2)), float(m.group(3))
        nb = cy + ch - 8
        return m.group(0).replace('data-body-bottom="%.1f"' % bb,
                                  'data-body-bottom="%.1f"' % nb)
    svg2 = re.sub(r'<rect data-cap="1" x="[\d.]+" y="([\d.]+)" '
                  r'width="[\d.]+" height="([\d.]+)"[^>]*?data-body-bottom="([\d.]+)"',
                  shrink, svg, count=1)
    return run_qa('P15', base_ir(title='测试总览', category='unseen'), svg2)


# ---------- P16 rail_anchor_mismatch（RC3.2 P0-2 Truth）----------
# 以全保真 IR 声明治理项锚定带为 Oracle；变异真实下移「锚定 L1」的 rail 盒几何，
# 制造「Timeline 均匀铺满」语义。QA 必须仅凭 IR 期望带 + 实测几何中心抓到漂移
# （不以 Renderer 自报的 data-anchor-cy / data-item-cy 为真值）。
def m_rail_anchor_mismatch():
    ir = dict(base_ir())
    ir['cross_cutting'] = {
        'placement': 'right_rail', 'kind': 'governance', 'title': '安全与治理',
        'items': [
            {'title': '店铺级数据隔离', 'anchor_layer': 'L1'},
            {'title': '最小权限访问', 'span_layers': ['L1', 'L2']},
            {'title': '写操作必经审批', 'anchor_layer': 'L2'},
            {'title': '全链路审计追溯', 'span_layers': ['L3', 'L4']},
            {'title': '敏感数据脱敏', 'anchor_layer': 'L4', 'emph': True},
        ]}
    def drag(m):
        old_y = m.group(2)
        return m.group(0).replace('y="%s"' % old_y, 'y="1200.0"')
    svg = re.sub(r'(<rect x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="[\d.]+" '
                 r'rx="8" fill="#FFFFFF" stroke="#[0-9a-fA-F]{6}" '
                 r'stroke-width="[12]" data-rail-title="店铺级数据隔离".*?/>)',
                 drag, base_svg(), count=1, flags=re.S)
    return run_qa('P16', ir, svg)


# ---------- P17 card_horizontal_overflow（RC3.2 P0-2 四向 bbox Truth）----------
def m_card_horizontal_overflow():
    def widen(m):
        x, w = float(m.group(1)), float(m.group(3))
        return m.group(0).replace('width="%.1f"' % w, 'width="%.1f"' % (w + 40))
    svg = re.sub(r'<rect data-cap="1" x="([\d.]+)" y="([\d.]+)" '
                 r'width="([\d.]+)" height="([\d.]+)"',
                 widen, base_svg(), count=1)
    return run_qa('P17', base_ir(), svg)


# ---------- P18 rail_sub_overflow（RC3.2 Must-Fix 回归守卫）----------
# 右侧 rail 的 sub 副文本被拉成超宽单行（模拟未折行/横冲）→ rail_sub_containment 必须 FAIL
def m_rail_sub_overflow():
    svg = BP.build_cs_golden().emit()   # product_rule rail 含 sub
    def drag(m):
        x = float(m.group(1))
        return m.group(0).replace('x="%.1f"' % x, 'x="%.1f"' % (x + 200))
    svg = re.sub(r'<text x="([\d.]+)" y="[\d.]+" class="n-desc p-rail-sub"',
                 drag, svg, count=1)
    return run_qa('P18', base_ir(), svg)


# ---------- P19/P20 rail_item_identity_consistency（RC3.2.1 P1 身份 Truth）----------
# 此前 G6 只做「锚点对齐」；对「整张治理卡根本没画出来」或「两张卡同名」会 continue 静默跳过。
# P19 删整卡、P20 制造 SVG 重复 title，二者 G6 原逻辑都放过 → rail_item_identity_consistency 必须 FAIL。
def _full_rail_ir():
    ir = dict(base_ir())
    ir['cross_cutting'] = {
        'placement': 'right_rail', 'kind': 'governance', 'title': '安全与治理',
        'items': [
            {'title': '店铺级数据隔离', 'anchor_layer': 'L1'},
            {'title': '最小权限访问', 'span_layers': ['L1', 'L2']},
            {'title': '写操作必经审批', 'anchor_layer': 'L2'},
            {'title': '全链路审计追溯', 'span_layers': ['L3', 'L4']},
            {'title': '敏感数据脱敏', 'anchor_layer': 'L4', 'emph': True},
        ]}
    return ir


def _del_rail_box(svg, title):
    i = svg.find('data-rail-title="%s"' % title)
    if i < 0:
        return svg
    s = svg.rfind('<rect ', 0, i)
    e = svg.find('/>', i) + 2
    return svg[:s] + svg[e:]


def m_missing_rail_item():
    svg = _del_rail_box(base_svg(), '店铺级数据隔离')
    return run_qa('P19', _full_rail_ir(), svg)


def m_duplicate_rail_identity():
    svg = base_svg()
    i = svg.find('data-rail-title="敏感数据脱敏"')
    s = svg.rfind('<rect ', 0, i)
    e = svg.find('/>', i) + 2
    new = svg[s:e].replace('敏感数据脱敏', '店铺级数据隔离', 1)
    return run_qa('P20', _full_rail_ir(), svg[:s] + new + svg[e:])


# ---------- P21 invalid_rail_layer_ref（RC3.2.2 P0-3 Referential Integrity）----------
# validate_product_ir 已 Hard-Fail 非法层引用；这里直接跑 qa_product 的运行时守卫
# rail_item_layer_ref_integrity：IR 里 anchor_layer 指向不存在的 L99 → 必须 FAIL。
def _bad_ref_ir():
    ir = dict(base_ir())
    ir['cross_cutting'] = {
        'placement': 'right_rail', 'kind': 'governance', 'title': '安全与治理',
        'items': [
            {'title': '店铺级数据隔离', 'anchor_layer': 'L99'},          # 不存在的层
            {'title': '最小权限访问', 'span_layers': ['L1', 'L2']},
            {'title': '全链路审计追溯', 'span_layers': ['L3', 'L99']},   # span 含非法层
        ]}
    return ir


def m_invalid_rail_layer_ref():
    return run_qa('P21', _bad_ref_ir(), base_svg())


# ---------- P22 long_capability_text_overflow（RC3.2.2 P0-4 Text Budget）----------
# Renderer 单行不折行：真实超长能力名即使卡 bbox / 字号都合规，也会横向穿出卡片。
# text_budget 守卫必须 FAIL（禁止缩字号硬过）。
def m_long_capability_text():
    svg = re.sub(
        r'(<text x="[\d.]+" y="[\d.]+"[^>]*class="n-desc p-cap"[^>]*font-size="[\d.]+"[^>]*>)[^<]*(</text>)',
        r'\1超级超级长能力名称横穿卡片右缘穿到隔壁能力域需要压缩措辞拆图\2',
        base_svg(), count=1)
    return run_qa('P22', base_ir(), svg)


MUTATIONS = [
    ('P01_dependency_edge', m_dependency_edge,
     lambda iss: any('dependency_edge_count' in i for i in iss),
     '产品总览出现依赖线 → wrong diagram grammar（dependency_edge_count）必须 FAIL'),
    ('P02_rail_left', m_rail_left,
     lambda iss: any('cross_cutting' in i for i in iss),
     '治理 Rail 不在右侧 → cross_cutting 必须 FAIL'),
    ('P03_two_layers', m_two_layers,
     lambda iss: any('layer_count' in i for i in iss),
     '层数=2 越出 [3,5] → layer_count 必须 FAIL'),
    ('P04_missing_rail', m_missing_rail,
     lambda iss: any('cross_cutting' in i for i in iss),
     '缺右侧治理 Rail → cross_cutting 必须 FAIL'),
    ('P05_single_group', m_single_group,
     lambda iss: any('group_per_layer' in i for i in iss),
     '单层仅 1 个能力域 → group_per_layer 必须 FAIL'),
    ('P06_col_variance', m_col_variance,
     lambda iss: any('column_width_variance' in i for i in iss),
     '同层列宽差>2px → column_width_variance 必须 FAIL'),
    ('P07_missing_prog_arrow', m_missing_prog_arrow,
     lambda iss: any('layer_progression' in i for i in iss),
     '层间↓ 数量≠层数-1 → layer_progression 必须 FAIL'),
    ('P08_missing_layer_header', m_missing_layer_header,
     lambda iss: any('layer_header' in i for i in iss),
     '层 Header 实色缺失 → layer_header 必须 FAIL'),
    ('P09_inter_layer_gap', m_inter_layer_gap,
     lambda iss: any('inter_layer_gap' in i for i in iss),
     '层间距越界>28px → inter_layer_gap 必须 FAIL'),
    ('P10_deck_surface', m_deck_surface,
     lambda iss: any('surface_box' in i for i in iss),
     '产品总览目标档 deck（禁用）→ surface_box 必须 FAIL'),
    ('P11_floating_pill', m_floating_pill,
     lambda iss: any('pill_alignment' in i for i in iss),
     '能力域 Pill 飘到标题上方/偏离同行中心 → pill_alignment 必须 FAIL'),
    ('P12_mechanism_text_overflow', m_mechanism_text_overflow,
     lambda iss: any('text_bbox_containment' in i for i in iss),
     'Mechanism 描述多行穿出卡片 → text_bbox_containment 必须 FAIL'),
    ('P13_insufficient_bottom_padding', m_insufficient_bottom_padding,
     lambda iss: any('bottom_padding' in i for i in iss),
     '底部留白 <28px（内容贴底被裁）→ bottom_padding 必须 FAIL'),
    ('P14_four_column_overflow', m_four_column_overflow,
     lambda iss: any('group_bbox_containment' in i for i in iss),
     '4 列能力域越出 Main Frame → group_bbox_containment 必须 FAIL'),
    ('P15_uneven_card_count_overflow', m_uneven_card_count_overflow,
     lambda iss: any('capability_bbox_containment' in i for i in iss),
     '某层卡数超出本层层高（卡穿出 Layer）→ capability_bbox_containment 必须 FAIL'),
    ('P16_rail_anchor_mismatch', m_rail_anchor_mismatch,
     lambda iss: any('rail_semantic_alignment' in i for i in iss),
     '治理项漂离其锚定层带（Timeline 均匀铺满）→ rail_semantic_alignment 必须 FAIL'),
    ('P17_card_horizontal_overflow', m_card_horizontal_overflow,
     lambda iss: any('capability_bbox_containment' in i for i in iss),
     '单张能力卡横向拉宽越过其列界 → capability_bbox_containment 必须 FAIL'),
    ('P18_rail_sub_overflow', m_rail_sub_overflow,
     lambda iss: any('rail_sub_containment' in i for i in iss),
     'rail 副文本超宽单行横冲盒缘 → rail_sub_containment 必须 FAIL'),
    ('P19_missing_rail_item', m_missing_rail_item,
     lambda iss: any('rail_item_identity_consistency' in i for i in iss),
     '整张治理卡在 SVG 中丢失（IR 仍声明）→ rail_item_identity_consistency 必须 FAIL'),
    ('P20_duplicate_rail_identity', m_duplicate_rail_identity,
     lambda iss: any('rail_item_identity_consistency' in i for i in iss),
     '两张治理卡相同 title（身份重复）→ rail_item_identity_consistency 必须 FAIL'),
    ('P21_invalid_rail_layer_ref', m_invalid_rail_layer_ref,
     lambda iss: any('rail_item_layer_ref_integrity' in i for i in iss),
     '治理项引用不存在的层 L99（anchor/span 非法）→ rail_item_layer_ref_integrity 必须 FAIL'),
    ('P22_long_capability_text', m_long_capability_text,
     lambda iss: any('text_budget' in i for i in iss),
     '超长能力名单行穿出卡片（测试绿但肉眼看穿）→ text_budget 必须 FAIL'),
]


def main(spec=None):
    print('=== positive control: clean product-golden grammar ===')
    issues = positive_control()
    pok = len(issues) == 0
    print('   qa_product issues=%d -> %s' % (len(issues), 'PASS' if pok else 'FAIL'))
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
        label = 'PASS' if caught else "*** LEAKED (qa_product didn't catch) ***"
        print('\n[mutation] %-26s -> %s' % (name, label))
        print('   expect:', desc)
        if isinstance(payload, list) and payload:
            print('   detail:', payload[:3])
        results.append((name, caught))

    ok = pok and all(c for _, c in results)
    n_caught = sum(1 for _, c in results if c)
    print('\n=== product_mutation_runner RESULT: %s (%d/%d caught) ==='
          % ('ALL-KILLED' if ok else 'LEAKED', n_caught, len(MUTATIONS)))
    return 0 if ok else 1


if __name__ == '__main__':
    spec = None
    if '--m' in sys.argv:
        spec = set(sys.argv[sys.argv.index('--m') + 1].split(','))
    sys.exit(main(spec))