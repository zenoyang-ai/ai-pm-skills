#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qa_product.py — RC3 Product Capability Matrix 专用 QA（与 system 的 qa_arch 分叉）。

Product Overview（presentation_grammar: capability_matrix / 图1/图2 语法）的硬门槛，
发现「名叫产品架构、实为系统依赖图」的 wrong-diagram-grammar 就 Fail（对应 NEG-P01）：

  1. layer_count ∈ [3,5]                每层 2–4 个能力域纵列（A/B/C）
  2. group_per_layer ∈ [2,4]
  3. capability_per_group ∈ [2,4]
  4. dependency_edge_count == 0          出现 Agent→RAG→DB 之类依赖线 → wrong grammar 硬 FAIL
  5. progression_arrow == layer_count-1  层间中心 ↓
  6. cross_cutting.placement == right    右侧纵向 Rail（rail_x > 主内容右缘）
  7. column_width_variance ≤ 2px         同层列宽一致
  8. inter_layer_gap ∈ [16,28]
  9. layer_header 存在且 body>0          Header 实色 + 同色淡底正文
 10. main_content_utilization ≥ 0.78%    主内容不缩在角落
 11. surface：presentation 目标盒（deck 不允许；缩放后高 ≤ max_height）

通用 Truth QA（IR↔SVG title、relation、overflow、font）由 render_svg 视觉门 + 本文 surface/
title 校验兜底；本文件聚焦「这是不是图1/图2那类产品架构图」。

usage: python3 qa_product.py ir.yaml svg.svg      exit 0=通过 1=Fail
"""
import os
import re
import sys
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from diagram_contract import CONTRACT

_ARCH = CONTRACT.get('architecture', {})
PC = _ARCH.get('product_capability', {})
SURF = _ARCH.get('product_surfaces', {})
DESIGN_W = PC.get('design_width', 1200)
COL_VAR = PC.get('column_width_variance_max', 2)
GAP_MIN, GAP_MAX = PC.get('inter_layer_gap_min', 16), PC.get('inter_layer_gap_max', 28)
UTIL_MIN = PC.get('main_content_utilization_min', 0.78)


def _num(s):
    return float(s)


def _tw(s, fs):
    """文本像素宽估算，与 build_product 渲染测宽完全同构：CJK 全宽=fs，ascii 半宽=0.55*fs。
    RC3.2.2 文本预算守卫专用——用同一模型判断「长标题会不会横向穿出卡片/列」，
    否则 Renderer 自带宽、QA 用另一套，二者对不上就会自洽而漏检。"""
    return sum((fs if ord(c) > 127 else fs * 0.55) for c in s)


def parse_svg(path):
    src = open(path, encoding='utf-8').read()
    width = height = 0.0
    m = re.search(r'viewBox="\d+ \d+ (\d+) (\d+)"', src)
    if m:
        width, height = _num(m.group(1)), _num(m.group(2))
    title = subtitle = None
    tm = re.search(r'<text\b([^>]*)class="gtitle"[^>]*>([^<]*)</text>', src)
    if tm:
        title = tm.group(2).strip()
    sm = re.search(r'<text\b[^>]*data-arch-sub="1"[^>]*>([^<]*)</text>', src)
    if sm:
        subtitle = sm.group(1).strip()

    layer_starts = [mm.start() for mm in re.finditer(r'<g data-layer=', src)]
    layers = []
    for k, pos in enumerate(layer_starts):
        end = layer_starts[k + 1] if k + 1 < len(layer_starts) else len(src)
        blk = src[pos:end]
        ym = re.search(r'data-y0="([\d.]+)" data-y1="([\d.]+)" data-header-h="([\d.]+)"', blk)
        y0, y1, hh = (_num(ym.group(1)), _num(ym.group(2)), _num(ym.group(3))) if ym else (0, 0, 0)
        mm_line = re.search(r'data-main-left="([\d.]+)" data-main-right="([\d.]+)"', blk)
        main_l, main_r = (_num(mm_line.group(1)), _num(mm_line.group(2))) if mm_line else (None, None)
        # 该层第一个 rect 是 Header（宽度=层容器宽）→ 主内容利用率
        hm = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)"', blk)
        hw = _num(hm.group(3)) if hm else 0.0
        cols = []
        cstarts = [c.start() for c in re.finditer(r'<g data-column=', blk)]
        for j, cp in enumerate(cstarts):
            cend = cstarts[j + 1] if j + 1 < len(cstarts) else len(blk)
            cs = blk[cp:cend]
            cwm = re.search(r'data-w="([\d.]+)"', cs)
            cars = cs.count('class="n-desc p-cap"')
            col_bounds = re.search(r'data-col-left="([\d.]+)" data-col-right="([\d.]+)"', cs)
            cl, cr = (_num(col_bounds.group(1)), _num(col_bounds.group(2))) if col_bounds else (None, None)
            pills = [( _num(p.group(1)), _num(p.group(2)), _num(p.group(3)) )
                     for p in re.finditer(r'data-pill="1" x="[\d.]+" y="([\d.]+)" '
                                          r'width="[\d.]+" height="([\d.]+)"[^>]*data-tc="([\d.-]+)"', cs)]
            caps = []
            for c in re.finditer(r'<rect data-cap="1" x="([\d.]+)" y="([\d.]+)" '
                                 r'width="([\d.]+)" height="([\d.]+)"[^>]*?'
                                 r'data-col-left="([\d.]+)" data-col-right="([\d.]+)" '
                                 r'data-body-top="([\d.]+)" data-body-bottom="([\d.]+)"', cs):
                caps.append({'x': _num(c.group(1)), 'y': _num(c.group(2)),
                             'w': _num(c.group(3)), 'h': _num(c.group(4)),
                             'cl': _num(c.group(5)), 'cr': _num(c.group(6)),
                             'bt': _num(c.group(7)), 'bb': _num(c.group(8))})
            cols.append({'w': _num(cwm.group(1)) if cwm else 0.0, 'cards': cars,
                         'left': cl, 'right': cr, 'pills': pills, 'caps': caps})
        layers.append({'y0': y0, 'y1': y1, 'header_h': hh, 'header_w': hw,
                       'main_left': main_l, 'main_right': main_r, 'cols': cols})

    dep_edges = len(re.findall(r'data-kind="dependency"|class="edge"', src))
    prog_arrows = len(re.findall(r'data-progression-arrow', src))
    rail = None
    rm = re.search(r'data-cross-cutting="rail" data-placement="([a-z]+)" '
                   r'data-rail-x="([\d.]+)" data-main-right="([\d.]+)"', src)
    rail_items = []
    # data-rail-title 提供 identity（IR item <-> SVG box 按标题匹配）；x/y/w/h 为几何实际值
    for ri in re.finditer(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" '
                          r'height="([\d.]+)" rx="8" fill="#FFFFFF" stroke="#[0-9a-fA-F]{6}" '
                          r'stroke-width="[12]" data-rail-title="([^"]*)" '
                          r'data-rail-anchor="([^"]*)" '
                          r'data-anchor-cy="([\d.]+)" data-item-cy="([\d.]+)"', src):
        rail_items.append({'x': _num(ri.group(1)), 'y': _num(ri.group(2)),
                           'w': _num(ri.group(3)), 'h': _num(ri.group(4)),
                           'title': ri.group(5), 'anchor': ri.group(6),
                           'anchor_cy': _num(ri.group(7)), 'item_cy': _num(ri.group(8))})
    if rm:
        rail = {'placement': rm.group(1), 'rail_x': _num(rm.group(2)),
                'main_right': _num(rm.group(3)), 'items': rail_items}
    # 右侧 rail 的 sub 副文本行（RC3.2：折行后逐行，用于横向 containment 守卫）
    rail_subs = [( _num(m.group(1)), m.group(2) )
                 for m in re.finditer(r'<text x="([\d.]+)" y="[\d.]+" class="n-desc '
                                      r'p-rail-sub"[^>]*>([^<]*)</text>', src)]
    mechanism = 'data-mechanism="1"' in src
    mech_cards = []
    mm = re.finditer(r'<g data-mech-card="1" data-x="([\d.]+)" data-y="([\d.]+)" '
                     r'data-w="([\d.]+)" data-h="([\d.]+)" data-lines="(\d+)" '
                     r'data-lh="([\d.]+)" data-la="(\d+)" data-maxw="([\d.]+)" '
                     r'data-pad="(\d+)"', src)
    for c in mm:
        mech_cards.append({'x': _num(c.group(1)), 'y': _num(c.group(2)),
                           'w': _num(c.group(3)), 'h': _num(c.group(4)),
                           'lines': int(c.group(5)), 'lh': _num(c.group(6)),
                           'la': _num(c.group(7)), 'maxw': _num(c.group(8)),
                           'pad': _num(c.group(9))})
    canvas_h = 0.0
    cm = re.search(r'<rect data-canvas="1".*?height="([\d.]+)"', src)
    if cm:
        canvas_h = _num(cm.group(1))
    return {'w': width, 'h': height, 'title': title, 'subtitle': subtitle,
            'layers': layers, 'dep_edges': dep_edges, 'prog_arrows': prog_arrows,
            'rail': rail, 'rail_subs': rail_subs, 'mechanism': mechanism,
            'mech_cards': mech_cards, 'canvas_h': canvas_h}


def surface_box(svg_w, svg_h, surface):
    """presentation 目标盒：surface 必须在 product_surfaces 且非 null；缩放后高≤max_height。"""
    if surface not in SURF or not SURF[surface]:
        return (f"[surface_box] target_surface={surface!r} 不在 product_surfaces 或该档被禁用(deck) "
                f"-> Product Overview 不允许此档")
    if svg_w <= 0 or svg_h <= 0:
        return None
    tw = SURF[surface]['width']
    mh = SURF[surface]['max_height']
    scaled_h = svg_h * (tw / svg_w)
    if scaled_h > mh:
        return (f"[surface_box] surface={surface}: {svg_w:.0f}x{svg_h:.0f} 缩放 {tw}px 宽后高 "
                f"{scaled_h:.0f}px > max_height {mh}px")
    return None


def check_surface_box_direct(size, surface, ir_path):
    """被 build_product 引用：直接判定，返回报告 dict（不抛异常）。"""
    (w, h) = size
    err = surface_box(w, h, surface)
    return {'surface': surface, 'ok': err is None, 'error': err,
            'design': '%dx%d' % (int(w), int(h))}


def run(ir_path, svg_path):
    svg = parse_svg(svg_path)
    ir = yaml.safe_load(open(ir_path, encoding='utf-8')) or {}
    issues = []

    layers = svg['layers']
    L = len(layers)
    if not (3 <= L <= 5):
        issues.append(f"[layer_count] {L} 层，须 ∈[3,5]（产品总览为分层矩阵，非任意堆叠）")

    for i, ly in enumerate(layers):
        g = len(ly['cols'])
        if not (2 <= g <= 4):
            issues.append(f"[group_per_layer] L{i+1} 有 {g} 个能力域，须 ∈[2,4]（A/B/C 式纵列）")
        for j, c in enumerate(ly['cols']):
            if not (2 <= c['cards'] <= 4):
                issues.append(f"[capability_per_group] L{i+1} 第{j+1}组 {c['cards']} 张能力卡，须 ∈[2,4]")
        ws = [c['w'] for c in ly['cols']]
        if ws and (max(ws) - min(ws)) > COL_VAR + 1e-6:
            issues.append(f"[column_width_variance] L{i+1} 列宽差 {max(ws)-min(ws):.1f}px > {COL_VAR}px")
        if ly['header_h'] <= 0 or (ly['y1'] - ly['y0'] - ly['header_h']) <= 0:
            issues.append(f"[layer_header] L{i+1} 缺 Header 实色/正文明淡底（header_h 或 body 高度缺失）")

    for k in range(L - 1):
        gap = layers[k + 1]['y0'] - layers[k]['y1']
        if not (GAP_MIN - 1e-6 <= gap <= GAP_MAX + 1e-6):
            issues.append(f"[inter_layer_gap] L{k+1}->L{k+2} 层间距 {gap:.0f}px，须 [{GAP_MIN},{GAP_MAX}]")

    if svg['dep_edges'] != 0:
        issues.append(f"[dependency_edge_count] 发现 {svg['dep_edges']} 条业务依赖线 "
                      f"-> wrong diagram grammar：产品总览必须是能力矩阵，不是依赖图（NEG-P01）")

    expect_arrows = L - 1
    if svg['prog_arrows'] != expect_arrows:
        issues.append(f"[layer_progression] 层间↓ {svg['prog_arrows']} 个，须 = {expect_arrows}（层数-1）")

    if not svg['rail']:
        issues.append("[cross_cutting] 缺右侧 Cross-cutting Rail")
    else:
        if svg['rail']['placement'] != 'right':
            issues.append(f"[cross_cutting] Rail 必须在右侧（placement={svg['rail']['placement']}）")
        if svg['rail']['rail_x'] <= svg['rail']['main_right']:
            issues.append("[cross_cutting] Rail 必须位于主内容右侧之外（right_rail 语义）")

    # 主内容利用率：首层 header 宽 / 设计宽（防内容缩在角落）
    if layers and layers[0]['header_w'] > 0:
        util = layers[0]['header_w'] / svg['w']
        if util < UTIL_MIN - 1e-6:
            issues.append(f"[utilization] 主内容宽度利用率 {util:.3f} < {UTIL_MIN}")

    # 标题 / 副标题一致性（IR 声明与否）
    ir_d = ir.get('diagram', {}) or {}
    it_t = (ir_d.get('title') or '').strip()
    if it_t and (svg['title'] or '') != it_t:
        issues.append(f"[title] SVG 标题 {svg['title']!r} 与 IR {it_t!r} 不一致")

    # Surface Box（deck 禁用 + 缩放高不越盒）
    surf = ir_d.get('target_surface')
    if surf:
        err = surface_box(svg['w'], svg['h'], surf)
        if err:
            issues.append(err)

    # ===== RC3.1 Visual & Generalization Guards（新增 6 个）=====

    # G1 pill_alignment: 能力域标题与 Pill 同一垂直中心带，|pill_c - title_c| ≤ 2px
    #                    且 Pill 不得高于 Group Header Row（不侵入 Layer Header）
    for i, ly in enumerate(layers):
        for j, c in enumerate(ly['cols']):
            for (py, ph, tc) in c.get('pills', []):
                pill_c = py + ph / 2
                if abs(pill_c - tc) > 2 + 1e-6:
                    issues.append(f"[pill_alignment] L{i+1} 第{j+1}组 Pill 中心 "
                                  f"{pill_c:.1f} 与标题中心 {tc:.1f} 偏差 {abs(pill_c-tc):.1f}px > 2px")
                if py < ly['y0'] + ly['header_h'] + fc():
                    issues.append(f"[pill_alignment] L{i+1} 第{j+1}组 Pill y={py:.0f} 入侵 Layer "
                                  f"Header（header 底 {ly['y0']+ly['header_h']:.0f}）")

    # G2 text_bbox_containment: Mechanism 描述不得穿出 Card（底部 / 右侧）
    mech_pad_tol = 0.0
    for mc in svg.get('mech_cards', []):
        # 底部：首行 desc 从 y+la 开始，rows 行，lh 行距 → 末行 baseline + 行高 ≤ 卡底 - 3px
        last_asc = mc['la'] + mc['lines'] * mc['lh']
        if last_asc > mc['h'] - 3:
            issues.append(f"[text_bbox_containment] 机制卡 {mc['lines']} 行 desc 底 "
                          f"{mc['la']:.0f}+{mc['lines']}*{mc['lh']:.0f}={last_asc:.0f} > 卡高 {mc['h']:.0f} 溢出")
        # 右侧：最宽行右缘 ≤ 卡右缘
        text_r = mc['x'] + mc['pad'] + mc['maxw']
        if text_r > mc['x'] + mc['w'] + 2:
            issues.append(f"[text_bbox_containment] 机制卡 desc 右缘 {text_r:.0f} > 卡右 {mc['x']+mc['w']:.0f} 穿出")

    # G3 bottom_padding: 底部空白 ≥ 28px（BOTTOM_PAD）
    content_bottom = 0.0
    if svg['mechanism'] and svg.get('mech_cards'):
        content_bottom = max(mc['y'] + mc['h'] for mc in svg['mech_cards'])
    elif layers:
        content_bottom = layers[-1]['y1']
    if svg['canvas_h'] > 0 and content_bottom > 0:
        pad = svg['canvas_h'] - content_bottom
        if pad < 28 - 1e-6:
            issues.append(f"[bottom_padding] 底部留白 {pad:.0f}px < 28px（内容贴底/被裁风险）")

    # G4 group_bbox_containment: 能力域列必须完整落在 Main Content bbox 内
    for i, ly in enumerate(layers):
        if ly['main_left'] is None or ly['main_right'] is None:
            continue
        for j, c in enumerate(ly['cols']):
            if c['left'] is not None and c['left'] < ly['main_left'] - 2:
                issues.append(f"[group_bbox_containment] L{i+1} 第{j+1}组 列左 {c['left']:.0f} < "
                              f"Main 左界 {ly['main_left']:.0f} 越出")
            if c['right'] is not None and c['right'] > ly['main_right'] + 2:
                issues.append(f"[group_bbox_containment] L{i+1} 第{j+1}组 列右 {c['right']:.0f} > "
                              f"Main 右界 {ly['main_right']:.0f} 越出")

    # G5 capability_bbox_containment: 真实 4 向 containment（RC3.2 由「只看卡底」升级）
    #     card ∈ [group col_left, col_right] × [layer body_top, layer x1]；任一向越界即 FAIL
    cap_mar = 4.0
    for i, ly in enumerate(layers):
        for j, c in enumerate(ly['cols']):
            for cap in c.get('caps', []):
                xr, btm = cap['x'] + cap['w'], cap['y'] + cap['h']
                if cap['x'] < cap['cl'] - cap_mar:
                    issues.append(f"[capability_bbox_containment] L{i+1} 第{j+1}组 卡左 "
                                  f"{cap['x']:.0f} < 列左界 {cap['cl']:.0f}（横向越出）")
                if xr > cap['cr'] + cap_mar:
                    issues.append(f"[capability_bbox_containment] L{i+1} 第{j+1}组 卡右 "
                                  f"{xr:.0f} > 列右界 {cap['cr']:.0f}（横向越出）")
                if cap['y'] < cap['bt'] - cap_mar:
                    issues.append(f"[capability_bbox_containment] L{i+1} 第{j+1}组 卡顶 "
                                  f"{cap['y']:.0f} < body 顶 {cap['bt']:.0f}")
                if btm > cap['bb'] + cap_mar:
                    issues.append(f"[capability_bbox_containment] L{i+1} 第{j+1}组 卡底 "
                                  f"{btm:.0f} > Layer body 下界 {cap['bb']:.0f}")

    # G5.5 rail_item_identity_consistency（RC3.2.1 P1）：IR↔SVG rail item 必须 1:1 身份一致。
    #     此前 G6 对「SVG 丢了整张治理卡」或「标题重复」会 continue 静默跳过——锚点再强，
    #     整卡丢失 / 身份重复都不报错（Truth 缺口）。这里先按 count/unique/title-set 硬校验。
    if svg.get('rail') and (ir or {}).get('cross_cutting'):
        _iri = (ir or {}).get('cross_cutting') or {}
        _ir_titles = [it['title'] for it in (_iri.get('items') or [])
                      if isinstance(it, dict) and it.get('title')]
        _svg_titles = [it['title'] for it in svg['rail'].get('items', []) if it.get('title')]
        if len(_ir_titles) != len(_svg_titles):
            issues.append(f"[rail_item_identity_consistency] IR rail item {len(_ir_titles)} 个 "
                          f"≠ SVG {len(_svg_titles)} 个（治理项丢失 / 多画）")
        _dup_ir = sorted({t for t in _ir_titles if _ir_titles.count(t) > 1})
        if _dup_ir:
            issues.append(f"[rail_item_identity_consistency] IR rail title 重复：{_dup_ir}")
        _dup_svg = sorted({t for t in _svg_titles if _svg_titles.count(t) > 1})
        if _dup_svg:
            issues.append(f"[rail_item_identity_consistency] SVG rail title 重复：{_dup_svg}")
        _sir, _ssvg = set(_ir_titles), set(_svg_titles)
        if _sir != _ssvg:
            issues.append(f"[rail_item_identity_consistency] IR↔SVG rail title 集合不一致 "
                          f"missing={[t for t in _ir_titles if t not in _ssvg]} "
                          f"extra={[t for t in _svg_titles if t not in _sir]}")

    # G5.6 rail_item_layer_ref_integrity（RC3.2.2 P0-3）：治理项的 layer 引用必须真实存在。
    #     此前 _rail_item_centers 对不存在的 L99 会**偷偷 fallback 到最后一层中心**，
    #     G6 对映射不到真实层的项还会 `ir_expect=None → continue` 静默跳过——语义引用错了，
    #     Renderer 帮你猜一个位、QA 反而放行，违背「Semantic correctness > visual correctness」。
    #     这里对 IR 里每个 governance item 硬校验 anchor_layer/span_layers 的真实性与互斥性。
    if (ir or {}).get('cross_cutting'):
        _rr = (ir or {}).get('cross_cutting') or {}
        _items = _rr.get('items') or []
        # 合法层 id = 仅 canonical L1..Ln（Renderer 按 ^L\d+$ 位置寻层；任意 id / 缺 id fallback
        # 都是「IR 声明了 Renderer 实际忽略」的契约空洞 → 视为非法）。
        _valid_ids = set('L%d' % k for k in range(1, L + 1))
        for _it in _items:
            if not isinstance(_it, dict):
                continue
            _a = _it.get('anchor_layer')
            _sp = _it.get('span_layers')
            _has_a = bool(_a)
            _has_sp = _sp is not None and len(_sp) > 0
            if _has_a == _has_sp:
                issues.append(f"[rail_item_layer_ref_integrity] 治理项「{_it.get('title')}」须给 "
                              f"anchor_layer 或 span_layers 二选一（不能既给/都给空）")
                continue
            if _has_a and _a not in _valid_ids:
                issues.append(f"[rail_item_layer_ref_integrity] 治理项「{_it.get('title')}」"
                              f"anchor_layer={_a!r} 不存在（合法层 {sorted(_valid_ids)}）")
            if _has_sp:
                _bad = [s for s in _sp if s not in _valid_ids]
                if _bad:
                    issues.append(f"[rail_item_layer_ref_integrity] 治理项「{_it.get('title')}」"
                                  f"span_layers 含不存在层 {_bad}（合法层 {sorted(_valid_ids)}）")

    # G5.7 text_budget（RC3.2.2 P0-4）：capability title / group title 横向文本预算 Hard Fail。
    #     此前 qa 只查 mechanism description（text_bbox_containment），cap/group 标题是单行不折行，
    #     Visual Gate 只看「字号够不够大」不看「是否穿出卡片」。于是超长真实业务名称可能：
    #     字号够大 + Card bbox 不越界 + Surface 高度不越界，却已穿到隔壁能力域——测试绿、肉眼看就穿。
    #     这里用与 Renderer 同源的 _tw 测宽，硬校验「标题右缘 ≤ 卡片/列右缘 - 边距」，超限提示压缩措辞/拆图；
    #     不自动缩字号（缩字号是视觉降级，不做）。
    _src2 = open(svg_path, encoding='utf-8').read()
    _TXT_RM = 8  # 右边界距
    # 能力卡标题：卡 `<rect data-cap>` 给出 x/y/width/height，标题 `<text class="n-desc p-cap">`。
    # 按「文本 (x,y) 落在某卡 bbox 内」配对：单靠 x 会跨层误配（不同层同 x 区间但不同 y 的卡），
    # 必须 x 与 y 同时包含才唯一。
    _cards = [( _num(m.group(1)), _num(m.group(2)), _num(m.group(3)), _num(m.group(4)) )
              for m in re.finditer(
        r'<rect data-cap="1" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"[^>]*>', _src2)]
    for _cm in re.finditer(
            r'<text x="([\d.]+)" y="([\d.]+)"[^>]*class="n-desc p-cap"[^>]*font-size="([\d.]+)"[^>]*>([^<]*)</text>',
            _src2):
        _tx = _num(_cm.group(1)); _ty = _num(_cm.group(2)); _t = _cm.group(4).strip()
        if not _t:
            continue
        _own = [ (_cx, _cy, _cw, _chh) for (_cx, _cy, _cw, _chh) in _cards
                 if _cx <= _tx < _cx + _cw and _cy <= _ty < _cy + _chh ]
        if not _own:
            continue
        _cx, _cy, _cw, _chh = _own[0]
        _avail = _cw - (_tx - _cx) - _TXT_RM   # 卡可用文本宽 = 卡宽 - 左pad(14) - 右距
        if _tw(_t, _num(_cm.group(3))) > _avail + 1e-6:
            issues.append(f"[text_budget] 能力卡标题「{_t}」测宽 {_tw(_t,_num(_cm.group(3))):.0f}px "
                          f"> 卡可用宽 {_avail:.0f}px（超长标题穿出卡片。压缩措辞 / 改名 / 拆图，禁止缩字号硬过）")
    for _col in re.finditer(
            r'data-column="[^"]*" data-letter="[^"]*" data-x="([\d.]+)" data-w="([\d.]+)"[^>]*>', _src2):
        _gx = _num(_col.group(1)); _gw = _num(_col.group(2))
        _gav = _gw - _TXT_RM
        _gm = re.search(
            r'<text x="%s" y="[\d.]+"[^>]*class="lane-sub p-group-title"[^>]*font-size="([\d.]+)"[^>]*>([^<]*)</text>'
            % re.escape(_col.group(1)), _src2)
        if _gm and _gm.group(2).strip():
            _t = _gm.group(2).strip(); _fs = _num(_gm.group(1))
            if _tw(_t, _fs) > _gav + 1e-6:
                issues.append(f"[text_budget] 能力域标题「{_t}」测宽 {_tw(_t,_fs):.0f}px "
                              f"> 列可用宽 {_gav:.0f}px（超长标题穿出能力域。压缩措辞 / 改名 / 拆图，禁止缩字号硬过）")

    # G6 rail_semantic_alignment（RC3.2 以 IR 为唯一 Oracle）：
    #     期望带由 IR 的 anchor_layer / span_layers + 各层 SVG bbox 独立解析；
    #     实测中心由 SVG rail rect 几何（y + h/2）计算，NOT 依赖 Renderer 自报的
    #     data-anchor-cy / data-item-cy / data-rail-anchor（这些会与业务语义一起错而自洽）。
    #     IR item <-> SVG box 按 data-rail-title 身份匹配，避免 index 错位。
    if svg['rail'] and len(layers) > 1:
        ir_rr = (ir or {}).get('cross_cutting') or {}
        ir_items = ir_rr.get('items') or []
        svg_by_title = {it.get('title'): it for it in svg['rail'].get('items', [])
                        if it.get('title')}
        rail_ih = 80.0 if ir_rr.get('kind') == 'product_rule' else 56.0
        seen = set()
        for ir_it in ir_items:
            if not isinstance(ir_it, dict) or not ir_it.get('title'):
                continue
            # RC3.2 不把 Renderer 自报 label 当真值；band 只由 IR + 每层 SVG bbox 派生
            ir_expect = None
            if ir_it.get('anchor_layer') and re.match(r'^L\d+$', ir_it['anchor_layer'] or ''):
                li = int(ir_it['anchor_layer'][1:]) - 1
                if 0 <= li < len(layers):
                    ir_expect = layers[li]['y0'], layers[li]['y1'], ir_it['anchor_layer']
            elif ir_it.get('span_layers'):
                dig = sorted(int(s[1:]) - 1 for s in ir_it['span_layers']
                             if re.match(r'^L\d+$', s or '') and 0 <= int(s[1:]) - 1 < len(layers))
                if dig:
                    lo, hi = layers[dig[0]]['y0'], layers[dig[-1]]['y1']
                    ir_expect = (lo, hi, 'L%d-L%d' % (dig[0] + 1, dig[-1] + 1))
            if ir_expect is None:
                continue                          # IR 未声明 anchor/span → 不判带
            elo, ehi, elab = ir_expect
            hit = svg_by_title.get(ir_it['title'])
            if hit is None or ir_it['title'] in seen:
                continue                          # 无对应 SVG box / 标题重复 → 不重复判
            seen.add(ir_it['title'])
            icy = hit['y'] + hit['h'] / 2         # 实测几何中心（非 anchor_cy）
            tol = rail_ih + 12
            if icy < elo - tol or icy > ehi + tol:
                issues.append(f"[rail_semantic_alignment] IR 治理项「{ir_it['title']}」期望带 "
                              f"[{elo:.0f},{ehi:.0f}]（{elab}）实测卡心 {icy:.0f} 漂离 "
                              f"（疑似 Timeline 均匀铺满/锚定错层）")

    # G7 rail_sub_containment（RC3.2 Must-Fix 回归守卫）：右侧 rail 的 sub 副文本
    #     折行后仍不得横向冲出 rail 盒右缘（此前单行长副文本 216px > 盒可用 108px）。
    #     文本来自 SVG 实际内容，宽度按 CJK 全宽/ascii 半宽估计（非 renderer 自报 metadata）。
    if svg['rail'] and svg['rail_subs']:
        rail_w = PC['rail']['width']
        rail_iw = PC['rail']['item_w']
        rx = svg['rail']['rail_x'] + (rail_w - rail_iw) / 2
        box_right = rx + rail_iw
        sub_fs = 9.5
        import html as _html
        for (tx, txt) in svg['rail_subs']:
            raw = _html.unescape(txt)             # &lt;→< 等，与 renderer 原始宽度口径一致
            tw = sum((sub_fs if ord(c) > 127 else sub_fs * 0.55) for c in raw)
            if tx + tw > box_right + 1:
                issues.append(f"[rail_sub_containment] rail 副文本「{txt[:12]}{'…' if len(txt)>12 else ''}」"
                              f"右缘 {tx+tw:.0f} > rail 盒右界 {box_right:.0f}（横向溢出）")

    return issues


def fc():
    """Pill 距 Group Header Row 顶的最小安全间隔（视觉守卫阈值）。"""
    return 2.0


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    issues = run(sys.argv[1], sys.argv[2])
    for i in issues:
        print("FAIL:", i)
    print(f"qa_product: {len(issues)} issues")
    sys.exit(0 if not issues else 1)


if __name__ == '__main__':
    main()