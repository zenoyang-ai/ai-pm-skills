#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qa_arch.py — Architecture v1.1 (RC2) 专属 QA（产品 / AI 架构图）。

与 Flowchart / Swimlane 的 qa_semantic/qa_layout 完全隔离：架构图是**静态结构 +
少量交互方向**，没有 start/end/decision/closure，所以不套用流程建模动作清单。

读取 IR（references/semantic-ir.md §6，diagram.type: architecture）+ 对应 SVG：

  结构 / 层级
   1. structure              架构必须有 ≥1 层带 layer-band 或 ≥1 容器 container
                             否则 =「所有框一样大、没有层级」反模式 → Hard Fail
   2. layer_band_present     每个 IR.layers 声明的 layer 必须真有 SVG layer-band，缺 → FAIL
   3. layer_order_vs_svg     IR.layer_order 必须与 SVG 层带自上而下 y 顺序一致
   4. layer_containment      每个组件落在其所属 layer 的纵向带内（band_pad 容差）
   5. container_conta        组件/子容器完全落在其 container 内；容器必有内容；
                             子容器 parent 引用的父容器 SVG box 缺失 → FAIL（不许静默跳过）

  关系 / 方向 / 布线
   6. relation_refs          from/to 必须存在；无自环 / 无重复
   7. relation_direction     关系 .direction 必须与实际层序一致（forward/backward/sideways）
   8. cross_layer            层索引差 > max_layer_jump → FAIL，除非显式 cross_layer/justification
   9. anchor_normality       top/bottom 锚点必须沿法向（竖直）进出，left/right 水平进出
                             → 禁止"沿节点边 tangently 横着滑进去"（RC2 P0-C）
  10. unrelated_container_crossing  连线不得穿越与两端无关的容器/系统边界盒（Hard Fail）

  密度 / 反模式
  11. density                单层 ≤ max_per_layer、总 ≤ max_total
  12. saturation             关系总数/单点度 超限 → 满屏箭头反模式；product_capability 档
                             使用更小的 max_relation_total_product（产品架构图箭头必须稀疏）
  13. boundary               system_boundary / nested 风格必须有 ≥1 虚线系统边界盒
  14. cross_cutting          IR 声明 → SVG 必须真渲染（data-cross-cutting），且其 spans
                             必须引用真实存在的 layer；不得误画成普通 layer band（RC2 P0-A）

几何硬伤（溢出/连线穿节点/锚点/重叠）仍由 qa_geometry 管；连线锚点合法性、法向进出的
"语义方向正确性" 用 anchor_normality 在这里管（qa_geometry 只校验锚点在不在合法点上）。

RC2.1 Release Truth Closure（IR ↔ SVG 最终成品一致性的最后一道门）：
  15. relation_consistency  IR relation 必须真画出对应连线；SVG 不得多画未声明关系；
                          每条架构边都必须能溯源回 IR relation（双向真值闭环）
  16. title                IR 声明的 title/subtitle 必须真渲染且与 SVG 文本完全一致
  17. style_mode           diagram.style / architecture_mode 必须严格枚举（拼错不得 PASS）
  18. surface_box          architecture surface 目标盒：缩放后高 > max_height → 硬 FAIL，
                          须 reflow/减层距/拆 Overview·Detail，禁止缩字硬过（RC2.1 P0-4）
  19. cross_cutting 双向   冗余治理条（SVG 有、IR 没有）也 FAIL；spans 空逃逸口已封

Exit code: 0 = pass, 1 = issues found.
"""

import sys
import json
import re
import os

try:
    import yaml
except ImportError:
    yaml = None

from diagram_contract import CONTRACT

ARCH = CONTRACT['architecture']
BAND_PAD = ARCH['band_pad']
MAX_PER_LAYER = ARCH['max_per_layer']
MAX_TOTAL = ARCH['max_total']
MAX_REL = ARCH['max_relation_total']
MAX_REL_PRODUCT = ARCH['max_relation_total_product']
MAX_FANOUT = ARCH['max_fanout']
MAX_JUMP = ARCH['max_layer_jump']
D_WIDTH = ARCH['design_width']
CROSS = ARCH['crosscut_band']

CIRCULAR_TOL = 3.0  # bbox 包含判定用宽松容差（rounding）


def load_ir(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)


# ---------- SVG 解析 ----------
def _a(attrs, name):
    m = re.search(name + r'="([^"]*)"', attrs)
    return m.group(1) if m else None


def _num(attrs, name, default=0.0):
    m = re.search(name + r'="(-?[\d.]+)"', attrs)
    return float(m.group(1)) if m else default


def _edge_pts(d):
    """把 <path d="M x y L x y ..."> 解析成 [(x,y),...]。"""
    toks = d.replace(',', ' ').split()
    pts, i = [], 0
    while i < len(toks):
        if toks[i] in ('M', 'L', 'm', 'l'):
            i += 1
            continue
        if toks[i] in ('Z', 'z'):
            break
        try:
            x, y = float(toks[i]), float(toks[i + 1])
        except (ValueError, IndexError):
            i += 1
            continue
        pts.append((x, y))
        i += 2
    return pts


def parse_svg(path):
    with open(path, encoding='utf-8') as f:
        src = f.read()
    layers = {}          # id -> {'y0','y1'}
    containers = {}      # id -> {'bbox':(x,y,w,h), 'kind':str}
    nodes = {}           # id -> {'bbox':(x,y,w,h), 'layer':.., 'container':.., 'type':..}
    edges = []           # {'kind','pts','rfrom','rto'}
    cross_cutting = {}   # id -> {'spans': [...], 'bbox': (x,y,w,h)}
    title = subtitle = None
    # 根 svg 尺寸（Surface Box Gate：用设计宽 + 目标宽算缩放后高度）
    rm = re.search(r'<svg\b([^>]*)>', src)
    root = rm.group(1) if rm else ''
    width = _num(root, 'width', 0.0)
    height = _num(root, 'height', 0.0)
    # 全局标题 / 副标题（data-arch-sub=1）
    tm = re.search(r'<text\b([^>]*)class="gtitle"[^>]*>([^<]*)</text>', src)
    if tm:
        title = tm.group(2).strip()
    sm = re.search(r'<text\b[^>]*data-arch-sub="1"[^>]*>([^<]*)</text>', src)
    if sm:
        subtitle = sm.group(1).strip()
    # 层带
    for m in re.finditer(r'<rect\b([^>]*class="[^"]*layer-band[^>]*)>', src):
        a = m.group(1)
        lid = _a(a, 'data-layer')
        if not lid:
            continue
        x, y, w, h = _num(a, 'x'), _num(a, 'y'), _num(a, 'width'), _num(a, 'height')
        layers[lid] = {'y0': y, 'y1': y + h}
    # 容器
    for m in re.finditer(r'<rect\b([^>]*class="[^"]*container[^>]*)>', src):
        a = m.group(1)
        cid = _a(a, 'data-container')
        if not cid:
            continue
        x, y, w, h = _num(a, 'x'), _num(a, 'y'), _num(a, 'width'), _num(a, 'height')
        containers[cid] = {'bbox': (x, y, w, h), 'kind': _a(a, 'data-kind') or 'group'}
    # cross-cutting 治理条
    for m in re.finditer(r'<rect\b([^>]*class="[^"]*cross-cutting[^>]*)>', src):
        a = m.group(1)
        cid = _a(a, 'data-cross-cutting')
        if not cid:
            continue
        x, y, w, h = _num(a, 'x'), _num(a, 'y'), _num(a, 'width'), _num(a, 'height')
        spans = [s for s in (_a(a, 'data-spans') or '').split(',') if s]
        cross_cutting[cid] = {'spans': spans, 'bbox': (x, y, w, h)}
    # 组件节点（带 data-layer / data-container 归属）
    for m in re.finditer(r'<g\b([^>]*)class="[^"]*node[^"]*"([^>]*)>(.*?)</g>', src, re.S):
        attrs = m.group(1) + m.group(2)
        did = _a(attrs, 'data-id')
        if not did:
            continue
        body = m.group(3)
        shp = re.search(r'<rect\b([^>]*)/?>', body)
        if shp:
            s = shp.group(1)
            bx, by, bw, bh = _num(s, 'x'), _num(s, 'y'), _num(s, 'width'), _num(s, 'height')
        else:
            bx = by = bw = bh = 0.0
        nodes[did] = {'bbox': (bx, by, bw, bh),
                      'layer': _a(attrs, 'data-layer') or None,
                      'container': _a(attrs, 'data-container') or None,
                      'type': _a(attrs, 'data-type') or ''}
    # 边：按 d 属性捕获（不依赖 class 属性顺序），与 qa_geometry 约定一致
    for m in re.finditer(r'<path\b([^>]*)d="([^"]*)"([^>]*)/?>', src, re.S):
        attrs = m.group(1) + m.group(3)
        if 'edge' not in attrs:
            continue
        d = m.group(2)
        pts = _edge_pts(d)
        if len(pts) >= 2:
            edges.append({'kind': _a(attrs, 'data-kind') or '', 'pts': pts,
                          'rid': _a(attrs, 'data-relation-id') or None,
                          'rfrom': _a(attrs, 'data-from') or None,
                          'rto': _a(attrs, 'data-to') or None})
    return {'layers': layers, 'containers': containers, 'nodes': nodes,
            'edges': edges, 'cross_cutting': cross_cutting,
            'title': title, 'subtitle': subtitle, 'w': width, 'h': height}


def _bbox_contains(outer, inner, pad=1.0):
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return (ox - pad <= ix and iy >= oy - pad and
            ix + iw <= ox + ow + pad and iy + ih <= oy + oh + pad)


def _port_of(bbox, p, tol=3.0):
    """返回锚点落在节点哪条边的中点附近。返回 'top'/'bottom'/'left'/'right'/None（容差 tol）。"""
    x, y, w, h = bbox
    cx, cy = x + w / 2, y + h / 2
    px, py = p
    if abs(px - cx) <= tol and abs(py - y) <= tol:
        return 'top'
    if abs(px - cx) <= tol and abs(py - (y + h)) <= tol:
        return 'bottom'
    if abs(py - cy) <= tol and abs(px - x) <= tol:
        return 'left'
    if abs(py - cy) <= tol and abs(px - (x + w)) <= tol:
        return 'right'
    return None


# ---------- checks ----------
def check_structure(layers, containers, issues):
    if not layers and not containers:
        issues.append("[structure] 架构图没有任何层带(layer-band)或容器(container) —— "
                      "所有框同尺寸、无层级（反模式）")


def check_layer_band_present(svg, ir, issues):
    """RC2 P0-C-1：IR 声明的每个 layer 必须真画出了 layer-band；缺带 → FAIL（不再静默跳过）。"""
    svg_layers = set(svg['layers'].keys())
    for l in ir.get('layers', []):
        if l['id'] not in svg_layers:
            issues.append(f"[layer_band_present] IR 声明 layer {l['id']!r} 但 SVG 缺少对应 "
                          f"layer-band —— IR 有、图里没有（信息丢失）")


def check_layer_order_vs_svg(svg, ir, issues):
    """RC2.1 P0：真检查 SVG 层带实际 y 位置顺序必须与 IR.layer_order 完全一致。

    旧版只校验 IR 自洽 + 层 id 存在性，从不读 SVG 的 y 坐标——层带换位、同名错序会漏过。
    现改为：按 SVG 层带 y0 升序得到"实际显示顺序" actual，与 IR.layer_order / IR.layers 逐一比对。"""
    order = [l['id'] for l in ir.get('layers', [])]
    ir_order = ir.get('diagram', {}).get('layer_order')
    if ir_order and ir_order != order:
        issues.append(f"[layer_order_vs_svg] IR.diagram.layer_order {ir_order} 与 "
                      f"IR.layers 顺序 {order} 不一致")
    if ir_order:
        if ir_order != list(dict.fromkeys(ir_order)):
            issues.append(f"[layer_order_vs_svg] IR.diagram.layer_order 含重复 {ir_order}")
        unknown = [x for x in ir_order if x not in svg['layers']]
        if unknown:
            issues.append(f"[layer_order_vs_svg] layer_order 引用了 SVG 中不存在的层 {unknown}")
    # 真值：按 SVG 实际 y 坐标排序，与声明的层顺序比对（RC2.1 P0 核心修复）
    if svg['layers']:
        actual = sorted(svg['layers'], key=lambda k: svg['layers'][k]['y0'])
        expected = ir_order or order
        if expected and actual != expected:
            issues.append(f"[layer_order_vs_svg] SVG 实际层 y 顺序 {actual} 与 "
                          f"IR.layer_order/IR.layers 顺序 {expected} 不一致（层带换位）")


def check_layer_containment(svg, ir, issues):
    layers = svg['layers']
    layer_ids = {l['id'] for l in ir.get('layers', [])}
    for comp in ir.get('components', []):
        cid = comp.get('id')
        lay = comp.get('layer')
        node = svg['nodes'].get(cid)
        if node is None:
            issues.append(f"[layer_containment] 组件 {cid!r} 在 SVG 中不存在")
            continue
        if lay:
            if lay not in layer_ids:
                issues.append(f"[layer_containment] 组件 {cid!r} 的 layer {lay!r} 未在 IR.layers 声明")
                continue
            band = layers.get(lay)
            if band is None:
                issues.append(f"[layer_containment] 组件 {cid!r} 的 layer {lay!r} 无 layer-band")
                continue
            _, ny, _, nh = node['bbox']
            cy = ny + nh / 2
            if not (band['y0'] + BAND_PAD <= cy <= band['y1'] - BAND_PAD):
                issues.append(f"[layer_containment] 组件 {cid!r} 中心 y={cy:.0f} 落在 "
                              f"层带 {lay!r} [{band['y0']:.0f},{band['y1']:.0f}] 之外")


def check_container_conta(svg, ir, issues):
    containers = svg['containers']
    comps = ir.get('components', [])
    for comp in comps:
        cid = comp.get('id')
        cont = comp.get('container')
        node = svg['nodes'].get(cid)
        if not cont:
            continue
        box = containers.get(cont)
        if node is None:
            continue
        if box is None:
            issues.append(f"[container_conta] 组件 {cid!r} 引用的容器 {cont!r} 在 SVG 中不存在")
            continue
        if not _bbox_contains(box['bbox'], node['bbox']):
            issues.append(f"[container_conta] 组件 {cid!r} 超出容器 {cont!r} 边界")
    # 子容器 parent 引用：父容器 SVG box 必须存在，且子容器必须落进父容器
    for irec in ir.get('containers', []):
        cid = irec['id']
        p = irec.get('parent')
        if not p:
            continue
        cbox = containers.get(cid)
        pbox = containers.get(p)
        if pbox is None:
            issues.append(f"[container_conta] 子容器 {cid!r} 的父容器 {p!r} 在 SVG 中不存在")
            continue
        if cbox is None:
            issues.append(f"[container_conta] 子容器 {cid!r} 在 SVG 中不存在")
            continue
        if not _bbox_contains(pbox['bbox'], cbox['bbox']):
            issues.append(f"[container_conta] 子容器 {cid!r} 超出父容器 {p!r} 边界")
    # 每个容器至少装一个组件（empty 判定：无组件引用它，也无子容器挂在它下面）
    used = {c['container'] for c in comps if c.get('container')}
    ir_containers = ir.get('containers', [])
    for cid, box in containers.items():
        if cid not in used:
            nested_child = any(i.get('parent') == cid for i in ir_containers)
            if not nested_child:
                issues.append(f"[container_conta] 容器 {cid!r} 内没有任何组件/子容器（空框）")


def check_relation_refs(svg, ir, issues):
    ids = {c['id'] for c in ir.get('components', [])}
    seen = set()
    for r in ir.get('relations', []):
        f, t = r.get('from'), r.get('to')
        if f not in ids:
            issues.append(f"[relation_refs] 关系 from {f!r} 不是已声明的组件")
        if t not in ids:
            issues.append(f"[relation_refs] 关系 to {t!r} 不是已声明的组件")
        if f == t and f:
            issues.append(f"[relation_refs] 组件 {f!r} 自环")
        if (f, t) in seen:
            issues.append(f"[relation_refs] 重复关系 {f!r} -> {t!r}")
        seen.add((f, t))


def check_relation_consistency(svg, ir, issues):
    """RC2.1 P0-1：Relation IR ↔ SVG 强一致（双向真值闭环）。

    check_relation_refs 只验证 IR 内部的 from/to 合法，会让「IR 有 relation、SVG 因 bug
    漏画一条线」仍 PASS。这里要求：
      ① 每条 IR relation 必须真画出对应连线（data-from/data-to 匹配）→ 缺 = 信息丢失 FAIL；
      ② SVG 不得多画 IR 未声明的关系 → 冗余 FAIL；
      ③ 架构图中每条 edge 都必须能溯源到 IR relation（无 relation 元数据的边 → FAIL）。"""
    declared = set()
    for r in ir.get('relations', []):
        f, t = r.get('from'), r.get('to')
        if f and t:
            declared.add((f, t))
    rendered = set()
    for e in svg['edges']:
        f, t = e.get('rfrom'), e.get('rto')
        if f and t:
            rendered.add((f, t))
    for pair in declared:
        if pair not in rendered:
            issues.append(f"[relation_consistency] IR 声明 relation {'->'.join(pair)} 未在 SVG "
                          f"画出对应连线（data-from/data-to 缺失或端点不符）—— IR 有、图里没有")
    for f, t in sorted(rendered):
        if (f, t) not in declared:
            issues.append(f"[relation_consistency] SVG 多画了 IR 未声明的 relation {f}->{t}（数据冗余）")
    bare = [e for e in svg['edges'] if not (e.get('rfrom') and e.get('rto'))]
    if bare and declared:
        issues.append(f"[relation_consistency] SVG 有 {len(bare)} 条未携带 relation 元数据"
                      f"(data-relation-id/data-from/data-to) 的边，无法与 IR 关系对齐")


def check_title(svg, ir, issues):
    """RC2.1 P0：Renderer 支持画 title ≠ QA 保证 title 一定存在。IR 声明了 title/subtitle，
    SVG 必须真渲染且文本与 IR 完全一致（缺副标题 / 文本漂移都 FAIL）。"""
    diag = ir.get('diagram', {})
    it_t = diag.get('title', '').strip()
    it_s = (diag.get('subtitle') or '').strip()
    sv_t = (svg.get('title') or '').strip()
    sv_s = (svg.get('subtitle') or '').strip()
    if it_t and not sv_t:
        issues.append(f"[title] IR 声明标题 {it_t!r} 但 SVG 未渲染 .gtitle 标题")
    elif it_t and sv_t != it_t:
        issues.append(f"[title] SVG 标题 {sv_t!r} 与 IR.title {it_t!r} 不一致")
    if it_s and not sv_s:
        issues.append(f"[title] IR 声明副标题 {it_s!r} 但 SVG 未渲染（data-arch-sub 缺失）")
    elif it_s and sv_s != it_s:
        issues.append(f"[title] SVG 副标题 {sv_s!r} 与 IR.subtitle {it_s!r} 不一致")


VALID_STYLE = ('layered', 'nested', 'system_boundary')
VALID_MODE = ('product_capability', 'system_ai')


def check_style_mode(ir, issues):
    """RC2.1 P0：style / architecture_mode 必须严格枚举——拼错（layred/capability）不得静默
    当成合法而 PASS。这是两名 Free 枚举的 Hard-Fail 门槛。"""
    diag = ir.get('diagram', {})
    style = diag.get('style')
    if style and style not in VALID_STYLE:
        issues.append(f"[style_mode] diagram.style={style!r} 非法，必须是 {VALID_STYLE}（拼错不得 PASS）")
    mode = diag.get('architecture_mode')
    if mode and mode not in VALID_MODE:
        issues.append(f"[style_mode] diagram.architecture_mode={mode!r} 非法，必须是 "
                      f"{VALID_MODE}（拼错不得 PASS）")


def check_surface_box(svg, ir, issues):
    """RC2.1 P0-4：Surface Box Gate。仅当 IR 声明了 architecture surface 时强制：
    design 高 × (target宽 / design宽) 得缩放后高 scaled_h，超该 surface 的 max_height → 硬 FAIL。
    禁止为放得下而缩小字体；应横向重排 / 减层距 / 拆 Overview·Detail（见契约 surfaces 注释）。"""
    surf = ir.get('diagram', {}).get('target_surface')
    boxes = (ARCH.get('surfaces') or {})
    if not surf or surf not in boxes:
        return  # 未声明架构档或非架构 surface → 不强制
    box = boxes[surf]
    dw, dh = svg.get('w') or 0.0, svg.get('h') or 0.0
    tw, mh = box.get('width'), box.get('max_height')
    if dw <= 0 or dh <= 0 or not tw or not mh:
        return
    scaled_h = dh * (tw / dw)
    if scaled_h > mh + 1.0:
        issues.append(f"[surface_box] surface={surf}: 图设计 {dw:.0f}x{dh:.0f} 缩放到 {tw}px 宽后 "
                      f"高 {scaled_h:.0f}px > max_height {mh}px —— 超出目标盒，须 reflow/减层距/"
                      f"拆 Overview·Detail（禁止缩小字体硬过）")


def _layer_idx(ir):
    return {l['id']: i for i, l in enumerate(ir.get('layers', []))}


def check_relation_direction(ir, issues):
    """RC2 P0-C-2：声明的 direction 必须与实际层序一致。
    forward=自上而下、backward=自下而上、sideways=同层。仅层双方都已知时判定。"""
    idx = _layer_idx(ir)
    comps = {c['id']: c for c in ir.get('components', [])}
    for r in ir.get('relations', []):
        dec = r.get('direction')
        if not dec:
            continue
        f, t = r.get('from'), r.get('to')
        cf = comps.get(f, {}); ct = comps.get(t, {})
        lf, lt = cf.get('layer'), ct.get('layer')
        if lf not in idx or lt not in idx:
            continue
        actual = 'sideways' if lf == lt else (
            'forward' if idx[lf] < idx[lt] else 'backward')
        if dec != actual:
            issues.append(f"[relation_direction] 关系 {f!r}->{t!r} 声明 direction={dec!r} "
                          f"但实际为 {actual!r}（{lf!r}->{lt!r}）")


def check_cross_layer(ir, issues):
    idx = _layer_idx(ir)
    for r in ir.get('relations', []):
        if r.get('cross_layer') or r.get('justification'):
            continue  # 显式声明跨层设计意图 → 豁免
        f, t = r.get('from'), r.get('to')
        cf = next((c for c in ir.get('components', []) if c['id'] == f), {})
        ct = next((c for c in ir.get('components', []) if c['id'] == t), {})
        lf, lt = cf.get('layer'), ct.get('layer')
        if lf and lt and lf in idx and lt in idx:
            d = abs(idx[lf] - idx[lt])
            if d > MAX_JUMP:
                issues.append(f"[cross_layer] 关系 {f!r}->{t!r} 跨 {d} 层（>{MAX_JUMP}）"
                              f"——跨多层的依赖应显式声明 cross_layer/justification")


def check_density(ir, issues):
    per = {}
    for c in ir.get('components', []):
        lay = c.get('layer') or '__root__'
        per.setdefault(lay, 0)
        per[lay] += 1
    for lay, n in per.items():
        if lay != '__root__' and n > MAX_PER_LAYER:
            issues.append(f"[density] 层带 {lay!r} 有 {n} 个组件（> {MAX_PER_LAYER}）——应下沉或拆详图")
    total = len(ir.get('components', []))
    if total > MAX_TOTAL:
        issues.append(f"[density] 总组件 {total} 个（> {MAX_TOTAL}）——密度超标")


def check_saturation(ir, issues):
    mode = ir.get('diagram', {}).get('architecture_mode', 'system_ai')
    rel_budget = MAX_REL_PRODUCT if mode == 'product_capability' else MAX_REL
    rels = ir.get('relations', [])
    if len(rels) > rel_budget:
        issues.append(f"[saturation] 关系总数 {len(rels)}（>{rel_budget}，mode={mode}）"
                      f"——满屏箭头/依赖图（反模式）")
    degree = {}
    for r in rels:
        f, t = r.get('from'), r.get('to')
        if f:
            degree[f] = degree.get(f, 0) + 1
        if t:
            degree[t] = degree.get(t, 0) + 1
    for cid, d in degree.items():
        if d > MAX_FANOUT:
            issues.append(f"[saturation] 组件 {cid!r} 出+入度 {d}（> {MAX_FANOUT}）——全连接（反模式）")


def check_boundary(svg, ir, issues):
    style = ir.get('diagram', {}).get('style', '')
    if style in ('system_boundary', 'nested'):
        if not any(c['kind'] == 'system' for c in svg['containers'].values()):
            issues.append("[boundary] style=system_boundary/nested 但图中没有虚线系统边界盒 "
                          "(kind=system)")


def check_cross_cutting(svg, ir, issues):
    """RC2 P0-A：①不得误画成普通 layer；②IR 声明 → SVG 必须真渲染且 spans 引用真实 layer。
    RC2.1：③ spans 双向一致（即便 SVG data-spans 为空也不许用 空逃逸口 跳过）；④ SVG 渲染了
    IR 未声明的 cross-cutting → 冗余 FAIL。"""
    layer_ids = {l.get('id') for l in ir.get('layers', [])}
    svg_cc = svg['cross_cutting']
    ir_items = ir.get('cross_cutting', {}).get('items', [])
    # ④ SVG 多余 cross-cutting（IR 未声明）→ FAIL
    svg_ids = set(svg_cc.keys())
    ir_ids = {it.get('id') for it in ir_items}
    for cid in sorted(svg_ids - ir_ids):
        issues.append(f"[cross_cutting] SVG 渲染了 IR 未声明的 cross-cutting 治理条 {cid!r}（数据冗余）")
    for it in ir_items:
        cid = it.get('id')
        # ① 与 layer 重名/撞标签 → 误画成普通层
        if it.get('label') in {l.get('label') for l in ir.get('layers', [])} and \
                cid in layer_ids:
            issues.append(f"[cross_cutting] 跨切关注项 {it.get('label')!r} 被误画成普通 layer（应横切，不平级）")
        # ② IR 有 → SVG 必须真渲染（RC2 之前 IR 写了图里消失仍 PASS）
        band = svg_cc.get(cid)
        if band is None:
            issues.append(f"[cross_cutting] IR 声明 cross_cutting {cid!r} 但 SVG 未渲染 "
                          f"对应治理条（data-cross-cutting 缺失）")
            continue
        # ③ spans 必须引用真实存在的 layer
        for s in it.get('spans', []):
            if s not in layer_ids:
                issues.append(f"[cross_cutting] {cid!r} 的 spans 引用了不存在的 layer {s!r}")
        # ③ SVG data-spans 必须与 IR spans 完全双向一致（真实引用，防手滑；
        #   即便 SVG data-spans 为空也不得用「if band['spans'] …」跳过多出的 mismatch）
        if set(band['spans']) != set(it.get('spans', [])):
            issues.append(f"[cross_cutting] {cid!r} SVG data-spans={band['spans']} 与 "
                          f"IR spans={it.get('spans', [])} 不一致")


def check_unrelated_container_crossing(svg, ir, issues):
    """RC2 P0-C-5：连线不得穿越与它两端都无关的容器 / 系统边界盒。
    关联判定：边端点组件（data-container）或组件所属子容器继承的祖先里含该容器即视为相关。"""
    nodes = svg['nodes']
    containers = svg['containers']
    # 组件 id -> 其所属容器及祖先容器集合
    rel_containers = {}
    for cid, nd in nodes.items():
        acc = set()
        cur = nd.get('container')
        seen = set()
        while cur and cur not in seen:
            seen.add(cur)
            acc.add(cur)
            parent = None
            for irec in ir.get('containers', []):
                if irec['id'] == cur:
                    parent = irec.get('parent')
                    break
            cur = parent
        rel_containers[cid] = acc
    for e in svg['edges']:
        pts = e['pts']
        s_nd = _node_at(svg, pts[0])
        t_nd = _node_at(svg, pts[-1])
        if s_nd is None or t_nd is None:
            continue
        s_rel = rel_containers.get(s_nd, set())
        t_rel = rel_containers.get(t_nd, set())
        for cid, box in containers.items():
            if cid in s_rel or cid in t_rel:
                continue   # 与端点相关：允许在其内/边界走
            x, y, w, h = box['bbox']
            for i in range(len(pts) - 1):
                (x1, y1), (x2, y2) = pts[i], pts[i + 1]
                if _seg_crosses_rect(x1, y1, x2, y2, x, y, w, h):
                    if e['kind'] != '':  # 数据/控制边皆禁穿无关边界盒
                        issues.append(f"[container_crossing] 边穿过无关容器 {cid!r} "
                                      f"(segment {i}) —— 连接线不得穿越无关容器")
                        break
    # 去重：防止同一边多段重复上报
    issues[:] = list(dict.fromkeys(issues))


def _node_at(svg, p, tol=6.0):
    """p 落在哪个节点 bbox 内（含锚点容差）。"""
    px, py = p
    for cid, nd in svg['nodes'].items():
        x, y, w, h = nd['bbox']
        if x - tol <= px <= x + w + tol and y - tol <= py <= y + h + tol:
            return cid
    return None


def _seg_crosses_rect(x1, y1, x2, y2, rx, ry, rw, rh):
    """横/竖线段是否穿过矩形内部（排除端点落在矩形边上但不在内部的情形）。"""
    # clip the segment's bounding extent to the rect
    if x1 == x2:  # vertical
        return (rx + 1 <= x1 <= rx + rw - 1 and
                not (max(y1, y2) <= ry - 1 or min(y1, y2) >= ry + rh + 1) and
                (max(y1, y2) - min(y1, y2)) > 1e-9)
    if y1 == y2:  # horizontal
        return (ry + 1 <= y1 <= ry + rh - 1 and
                not (max(x1, x2) <= rx - 1 or min(x1, x2) >= rx + rw + 1) and
                (max(x1, x2) - min(x1, x2)) > 1e-9)
    return False  # 非正交段不计（架构应全正交）


def check_anchor_normality(svg, ir, issues):
    """RC2 P0-C-4：法向进出。源端口出边首段、目标端口入边末段必须沿该锚点法向。

    top/bottom → 竖直；left/right → 水平。禁止"沿节点边 tangentially 横着滑进去"。
    这是一条真正的"方向合法性"门槛（不只是"锚点在不在合法点上"）。

    注意：入边与出边的法向是**相反**的——进 bottom 为向上、出 bottom 为向下。
    故入边/出边使用两份相反的法向表。"""
    nodes = svg['nodes']
    INGRESS = {'top': ('down', 0), 'bottom': ('up', 0),
               'left': ('right', 1), 'right': ('left', 1)}
    EGRESS = {'top': ('up', 0), 'bottom': ('down', 0),
              'left': ('left', 1), 'right': ('right', 1)}

    def _normal(dx, dy, need_dir, axis):
        if need_dir == 'down':
            return axis == 0 and dx == 0 and dy > 0
        if need_dir == 'up':
            return axis == 0 and dx == 0 and dy < 0
        if need_dir == 'right':
            return axis == 1 and dy == 0 and dx > 0
        return axis == 1 and dy == 0 and dx < 0   # left

    for e in svg['edges']:
        pts = e['pts']
        if len(pts) < 2:
            continue
        p0, p1 = pts[0], pts[1]
        pl, pn = pts[-2], pts[-1]
        # 目标端口：末段方向（入边法向）
        t_nd = _node_at(svg, pn)
        if t_nd is not None:
            t_port = _port_of(nodes[t_nd]['bbox'], pn)
            if t_port in INGRESS:
                need_dir, axis = INGRESS[t_port]
                dx, dy = pn[0] - pl[0], pn[1] - pl[1]
                if not _normal(dx, dy, need_dir, axis):
                    issues.append(f"[anchor_normality] 边入 {t_nd!r} 的 {t_port} 锚点 "
                                  f"末段非 {need_dir}（当前 d=({dx:.0f},{dy:.0f})，应法向进入）")
        # 源端口：首段方向（出边法向，与入边相反）
        s_nd = _node_at(svg, p0)
        if s_nd is not None:
            s_port = _port_of(nodes[s_nd]['bbox'], p0)
            if s_port in EGRESS:
                need_dir, axis = EGRESS[s_port]
                dx, dy = p1[0] - p0[0], p1[1] - p0[1]
                if not _normal(dx, dy, need_dir, axis):
                    issues.append(f"[anchor_normality] 边出 {s_nd!r} 的 {s_port} 锚点 "
                                  f"首段非 {need_dir}（当前 d=({dx:.0f},{dy:.0f})，应法向出去）")
    # 去重（同一对端点重复上报）
    issues[:] = list(dict.fromkeys(issues))


def run(ir_path, svg_path=None, json_out=None):
    ir = load_ir(ir_path)
    svg = parse_svg(svg_path) if svg_path else {
        'layers': {}, 'containers': {}, 'nodes': {}, 'edges': [], 'cross_cutting': {},
        'title': None, 'subtitle': None, 'w': 0, 'h': 0}
    issues = []
    check_structure(svg['layers'], svg['containers'], issues)
    check_style_mode(ir, issues)
    check_layer_band_present(svg, ir, issues)
    check_layer_order_vs_svg(svg, ir, issues)
    check_layer_containment(svg, ir, issues)
    check_container_conta(svg, ir, issues)
    check_relation_refs(svg, ir, issues)
    check_relation_consistency(svg, ir, issues)
    check_relation_direction(ir, issues)
    check_cross_layer(ir, issues)
    check_anchor_normality(svg, ir, issues)
    check_unrelated_container_crossing(svg, ir, issues)
    check_density(ir, issues)
    check_saturation(ir, issues)
    check_boundary(svg, ir, issues)
    check_cross_cutting(svg, ir, issues)
    check_title(svg, ir, issues)
    check_surface_box(svg, ir, issues)
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as f:
            json.dump({'ir': ir_path, 'svg': svg_path, 'issues': issues,
                       'total': len(issues)}, f, ensure_ascii=False, indent=2)
    print(f"=== qa_arch: {ir_path}{(' + ' + svg_path) if svg_path else ''} ===")
    if issues:
        for it in issues[:40]:
            print("   ", it)
        if len(issues) > 40:
            print(f"   ... and {len(issues) - 40} more")
        return 1
    print("PASS: no architecture issues")
    return 0


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    ir_path = args[0]
    svg_path = None
    json_out = None
    if '--svg' in args:
        svg_path = args[args.index('--svg') + 1]
    if '--json' in args:
        json_out = args[args.index('--json') + 1]
    sys.exit(run(ir_path, svg_path, json_out))