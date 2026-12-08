#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qa_layout.py — Layout QA for product-diagram-design.

Checks layout-structure invariants that geometry alone doesn't fully capture, using
both the IR (semantics, **按 data-id 关联**) and the SVG (coordinates):
  1. Happy-path edges stay roughly vertical / don't snake (no main-path zag)
  2. **Exception/rollback/timeout 不横切中心主走廊**（红线走外围，禁止穿中心）
  3. backward edge 不从中部切过中心脊柱（回切走外侧回流，当前并入 2 的几何判定）
  4. 跨 Owner handoff 是短横向跳跃（不超契约 handoff_max_span）
  5. 两条 feedback 回传边不能在中段互相穿越

实现状态诚实声明：
  已实现 1 (snake)、2 (exception-cross-corridor)、3 (backward-edge-center，与 2 同几何口径)、
  4 (handoff span)、5 (feedback-feedback crossing)。几何匹配全部通过 SVG data-id -> IR node.id
  关联，不用文本标题猜。
  这是启发式检查——辅助人眼/视觉 QA，不替代它。

Reads IR + SVG. Exit 0 = pass, 1 = issues.
"""

import sys
import json
import math
import re

try:
    import yaml
except ImportError:
    print("ERROR: pyyaml required")
    sys.exit(2)

from diagram_contract import CONTRACT

LAY = CONTRACT['layout']
SNAKE_JITTER = LAY['snake_jitter']
CORRIDOR_PAD = LAY['corridor_pad']
HANDOFF_MAX_SPAN = LAY['handoff_max_span']
ANCHOR_TOL = CONTRACT['geometry']['anchor_tolerance']
EXCEPTION_KINDS = {'exception', 'rollback', 'timeout'}
OUTER_PATH_ROLES = {'exception', 'rollback', 'retry', 'async', 'feedback'}

CANVAS_W = CONTRACT['canvas']['width']
COMP = CONTRACT['composition']
CENTER_OFFSET = COMP['center_offset_ratio']
UTIL_MIN = COMP['utilization_min']
UTIL_MAX = COMP['utilization_max']
LANE_TOL = 1.5   # lane containment 判定容差（px）
L_HEADER_H = CONTRACT['lane']['header_height']
L_HEADER_GAP = CONTRACT['lane']['header_gap']
L_INNER_PAD = CONTRACT['lane']['inner_padding']


def _load_ir(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)


def _shape_bbox(body):
    rect = re.search(r'<rect\b([^>]*)/?>', body)
    poly = re.search(r'<polygon\b([^>]*)/?>', body)
    circ = re.search(r'<circle\b([^>]*)/?>', body)
    if rect:
        a = rect.group(1)
        return (float(re.search(r'x="(-?[\d.]+)"', a).group(1)),
                float(re.search(r'y="(-?[\d.]+)"', a).group(1)),
                float(re.search(r'width="(-?[\d.]+)"', a).group(1)),
                float(re.search(r'height="(-?[\d.]+)"', a).group(1)))
    if poly:
        pts = re.search(r'points="([^"]*)"', poly.group(1)).group(1)
        xs = [float(v) for v in re.split(r'[, ]+', pts)[0::2]]
        ys = [float(v) for v in re.split(r'[, ]+', pts)[1::2]]
        return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    if circ:
        a = circ.group(1)
        cx = float(re.search(r'cx="(-?[\d.]+)"', a).group(1))
        cy = float(re.search(r'cy="(-?[\d.]+)"', a).group(1))
        r = float(re.search(r'r="(-?[\d.]+)"', a).group(1))
        return (cx - r, cy - r, 2 * r, 2 * r)
    return None


def _read_src(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def _parse_svg(src):
    nodes = []
    edges = []
    for m in re.finditer(r'<g\b([^>]*)class="([^"]*\bnode\b[^"]*)"([^>]*)>(.*?)</g>', src, re.S):
        attrs = m.group(1) + m.group(3)
        body = m.group(4)
        mid = re.search(r'data-id="([^"]*)"', attrs)
        mtype = re.search(r'data-type="([^"]*)"', attrs)
        bbox = _shape_bbox(body)
        if bbox is None:
            continue
        nodes.append({'id': mid.group(1) if mid else None,
                      'type': mtype.group(1) if mtype else None, 'bbox': bbox})
    for m in re.finditer(r'<path\b([^>]*)d="([^"]*)"([^>]*)/?>', src, re.S):
        attrs = m.group(1) + m.group(3)
        if 'edge' not in attrs:
            continue
        pts = [(float(a), float(b)) for cmd, a, b in
               re.findall(r'([ML])\s*(-?[\d.]+)[, ]\s*(-?[\d.]+)', m.group(2))]
        if not pts:
            continue
        kind = re.search(r'data-kind="([^"]*)"', attrs)
        relation_id = re.search(r'data-relation-id="([^"]*)"', attrs)
        path_role = re.search(r'data-path-role="([^"]*)"', attrs)
        edges.append({'kind': kind.group(1) if kind else 'control', 'pts': pts,
                      'relation_id': relation_id.group(1) if relation_id else None,
                      'path_role': path_role.group(1) if path_role else None})
    return nodes, edges


def _parse_lanes(src):
    """从 SVG background 中收集带 data-lane=\"<lane_id>\" 的泳道底色矩形 → 边距 bbox。

    每个泳道由一张颜色底色 rect 承载 data-lane；qa 据此判断节点是否完全落在其
    所属泳道容器内（Lane = Owner 的视觉兑现）。"""
    lanes = {}
    for m in re.finditer(r'<rect\b([^>]*)data-lane="([^"]+)"([^>]*)/?>', src):
        attrs = m.group(1) + m.group(3)
        gx = re.search(r'x="(-?[\d.]+)"', attrs)
        gy = re.search(r'y="(-?[\d.]+)"', attrs)
        gw = re.search(r'width="(-?[\d.]+)"', attrs)
        gh = re.search(r'height="(-?[\d.]+)"', attrs)
        if not (gx and gy and gw and gh):
            continue
        x = float(gx.group(1)); y = float(gy.group(1))
        w = float(gw.group(1)); h = float(gh.group(1))
        lanes[m.group(2)] = (x, y, x + w, y + h)
    return lanes


def _primary_linear_chains(ir_nodes, ir_edges):
    """Return maximal one-in/one-out primary chains.

    A whole DAG must not be flattened into one edge-order sequence: a
    fan-out/fan-in is an intentional parallel layout, and its branch order is
    not a user-facing reading path.  Splitting at junctions makes the snake
    heuristic apply only to genuinely linear stretches while preserving the
    warning for a real zig-zag chain.
    """
    primary_ids = {n.get('id') for n in ir_nodes if n.get('importance') == 'primary'}
    eligible = []
    outgoing = {nid: [] for nid in primary_ids}
    incoming = {nid: [] for nid in primary_ids}
    for edge in ir_edges:
        frm, to = edge.get('from'), edge.get('to')
        if frm not in primary_ids or to not in primary_ids:
            continue
        index = len(eligible)
        eligible.append((frm, to))
        outgoing[frm].append(index)
        incoming[to].append(index)

    visited = set()
    chains = []
    # Start at junctions first; the second pass covers a graph made entirely
    # of linear components or a cycle without needing special-case recursion.
    start_indexes = [i for i, (frm, _)
                     in enumerate(eligible)
                     if len(incoming[frm]) != 1 or len(outgoing[frm]) != 1]
    start_indexes.extend(range(len(eligible)))
    for start in start_indexes:
        if start in visited:
            continue
        frm, to = eligible[start]
        chain = [frm, to]
        visited.add(start)
        current = to
        while len(incoming[current]) == 1 and len(outgoing[current]) == 1:
            next_index = outgoing[current][0]
            if next_index in visited:
                break
            _, next_node = eligible[next_index]
            chain.append(next_node)
            visited.add(next_index)
            current = next_node
        chains.append(chain)
    return chains


def _snake_warning_for_xs(xs):
    """Return a snake warning fragment for one linear chain, if present."""
    if len(xs) < 4:
        return None
    significant = [xs[0]]
    for value in xs[1:]:
        if abs(value - significant[-1]) >= SNAKE_JITTER:
            significant.append(value)
    swings = sum(1 for i in range(2, len(significant))
                 if (significant[i] - significant[i - 1]) *
                 (significant[i - 1] - significant[i - 2]) < 0)
    if swings >= max(2, len(significant) // 2):
        return f"({swings} direction swings)"
    return None


def _node_anchors(bbox):
    x, y, w, h = bbox
    return {'top': (x + w / 2, y), 'bottom': (x + w / 2, y + h),
            'left': (x, y + h / 2), 'right': (x + w, y + h / 2)}


def _anchor_match(nodes, px, py, tol=ANCHOR_TOL):
    for n in nodes:
        for ax, ay in _node_anchors(n['bbox']).values():
            if math.hypot(px - ax, py - ay) <= tol + 1:
                return n['id']
    return None


def _corridor(happy_boxes):
    cxs = [x + w / 2 for (x, y, w, h) in happy_boxes]
    widths = [w for (x, y, w, h) in happy_boxes]
    sxs = sorted(cxs)
    center = sxs[len(sxs) // 2]
    wmed = sorted(widths)[len(widths) // 2]
    half = max(110.0, wmed / 2 + CORRIDOR_PAD)
    ymin = min(y for (x, y, w, h) in happy_boxes)
    ymax = max(y + h for (x, y, w, h) in happy_boxes)
    return center, half, (ymin, ymax)


def _orthogonal_interior_crossing(first, second):
    """Return an interior H/V crossing point, or ``None`` for no crossing.

    Strict interior comparisons intentionally ignore shared endpoints: a
    legitimate feedback edge may return to the same node or junction, while a
    crossing in both edge interiors is the spaghetti route this guard targets.
    """
    (x1, y1), (x2, y2) = first
    (x3, y3), (x4, y4) = second
    first_horizontal = abs(y1 - y2) <= 0.5
    second_horizontal = abs(y3 - y4) <= 0.5
    first_vertical = abs(x1 - x2) <= 0.5
    second_vertical = abs(x3 - x4) <= 0.5
    if first_horizontal and second_vertical:
        if min(x1, x2) < x3 < max(x1, x2) and min(y3, y4) < y1 < max(y3, y4):
            return x3, y1
    elif first_vertical and second_horizontal:
        if min(x3, x4) < x1 < max(x3, x4) and min(y1, y2) < y3 < max(y1, y2):
            return x1, y3
    return None


def _feedback_crossing_issues(edges, ir_edge_by_id=None):
    """Reject crossing independent feedback corridors.

    Feedback edges that intentionally share an aggregate target are a fan-in
    and may converge into that target's return bus. Independent feedback
    relations still must not cross in their interiors.
    """
    issues = []
    feedback = [edge for edge in edges if edge.get('route_role') == 'feedback']
    ir_edge_by_id = ir_edge_by_id or {}
    for index, first in enumerate(feedback):
        for second in feedback[index + 1:]:
            first_ir = ir_edge_by_id.get(first.get('relation_id'), {})
            second_ir = ir_edge_by_id.get(second.get('relation_id'), {})
            if first_ir.get('to') and first_ir.get('to') == second_ir.get('to'):
                continue
            crossing = None
            for first_segment in zip(first['pts'], first['pts'][1:]):
                for second_segment in zip(second['pts'], second['pts'][1:]):
                    crossing = _orthogonal_interior_crossing(
                        first_segment, second_segment)
                    if crossing is not None:
                        break
                if crossing is not None:
                    break
            if crossing is None:
                continue
            first_id = first.get('relation_id') or first.get('kind') or '<feedback>'
            second_id = second.get('relation_id') or second.get('kind') or '<feedback>'
            issues.append(f"[layout][feedback-crossing] feedback edges '{first_id}' and "
                          f"'{second_id}' cross at ({crossing[0]:.0f},{crossing[1]:.0f}); "
                          "route them through separate corridors")
    return issues


def run(ir_path, svg_path, json_out=None):
    ir = _load_ir(ir_path)
    ir_nodes = ir.get('nodes', [])
    ir_edges = ir.get('edges', [])
    ir_by_id = {n['id']: n for n in ir_nodes}
    ir_edge_by_id = {e.get('id'): e for e in ir_edges if e.get('id')}
    src = _read_src(svg_path)
    svg_nodes, svg_edges = _parse_svg(src)

    # Edge-level path_role is the routing source of truth.  For legacy SVG, use
    # the IR relation id before falling back to the edge kind heuristic.
    for edge in svg_edges:
        ir_edge = ir_edge_by_id.get(edge.get('relation_id'), {})
        edge['route_role'] = (
            edge.get('path_role')
            or ir_edge.get('path_role')
            or (edge.get('kind') if edge.get('kind') in EXCEPTION_KINDS else None)
        )

    # data-id 一一对应（SVG 每个 id 最多一个节点）
    node_by_id = {}
    for n in svg_nodes:
        if n['id'] and n['id'] not in node_by_id:
            node_by_id[n['id']] = n

    issues = []
    warnings = []   # 软审美启发式：snake / handoff span 超限 —— 提示但不算硬失败

    # Feedback is an outer return path; two feedback edges crossing one another
    # is independently invalid even when neither one cuts the happy corridor.
    issues.extend(_feedback_crossing_issues(svg_edges, ir_edge_by_id))

    # happy path 节点及其 SVG bbox
    happy_ids = set()
    happy_boxes = []
    for in_ in ir_nodes:
        if in_.get('path_role') == 'happy_path':
            happy_ids.add(in_['id'])
            sn = node_by_id.get(in_['id'])
            if sn:
                happy_boxes.append(sn['bbox'])

    # 未在 SVG 中找到的 IR 节点 => 数据不一致（IR 与图脱节）
    for in_ in ir_nodes:
        if in_.get('type') in ('start', 'end', 'task', 'decision', 'rule_group') \
                and in_['id'] not in node_by_id:
            issues.append(f"[layout][mismatch] IR node '{in_.get('title') or in_['id']}' "
                          f"({in_['id']}) not present in SVG (data-id missing)")

    # ---- 5. lane containment：每个节点必须完全位于其 Owner 泳道容器内 ----
    #     Lane = Owner 的视觉兑现：泳道底色（data-lane）就是该 Owner 的责任边界，
    #     节点（含决策/终态）掉出泳道 = 责任归属视觉上“没收干净”。
    ir_lanes = ir.get('lanes') or []
    if ir_lanes:
        svg_lanes = _parse_lanes(src)
        for in_ in ir_nodes:
            lid = in_.get('lane')
            if not lid:
                continue
            bx = svg_lanes.get(lid)
            if bx is None:
                issues.append(f"[layout][lane] IR node '{in_.get('title') or in_['id']}' "
                              f"references lane '{lid}' but SVG has no <rect data-lane=\"{lid}\">")
                continue
            sn = node_by_id.get(in_['id'])
            if sn is None:
                continue
            x, y, w, h = sn['bbox']
            x1, y1, x2, y2 = bx
            # 容差方向：仅当节点超出泳道边界 > LANE_TOL 才报警（贴边的节点不算溢出）
            if x + w > x2 + LANE_TOL or x + LANE_TOL < x1 or \
               y + h > y2 + LANE_TOL or y + LANE_TOL < y1:
                issues.append(f"[layout][lane] node '{in_.get('title') or in_['id']}' "
                              f"({x:.0f},{y:.0f},{w:.0f}x{h:.0f}) spills out of Owner lane "
                              f"'{lid}' bounds ({x1:.0f},{y1:.0f})-({x2:.0f},{y2:.0f})")

    # ---- 7. lane inner padding（RC3 P0-1）：节点必须「明显待在 Lane 内部」----
    #     不仅不越界，还要距 Lane 四边框 ≥ inner_padding，且必须落在 Header 之下并
    #     与 Header 保持 ≥ header_gap 间距。贴边（如 e_exc x420..620 顶到 lane x20..620）
    #     也判 FAIL。
    if ir_lanes:
        svg_lanes = _parse_lanes(src)
        for in_ in ir_nodes:
            lid = in_.get('lane')
            if not lid:
                continue
            bx = svg_lanes.get(lid)
            if bx is None:
                continue
            sn = node_by_id.get(in_['id'])
            if sn is None:
                continue
            x, y, w, h = sn['bbox']
            lx1, ly1, lx2, ly2 = bx
            pad = L_INNER_PAD
            if x < lx1 + pad - LANE_TOL or x + w > lx2 - pad + LANE_TOL:
                over = max(lx1 + pad - x, x + w - (lx2 - pad))
                issues.append(f"[layout][lane-pad] node '{in_.get('title') or in_['id']}' "
                              f"too close to Owner lane '{lid}' horizontal edge "
                              f"(needs ≥{pad}px inner margin, {over:.0f}px short) "
                              f"[x {x:.0f}..{x+w:.0f} vs lane {lx1:.0f}..{lx2:.0f}]")
            if y + h > ly2 - pad + LANE_TOL:
                over = y + h - (ly2 - pad)
                issues.append(f"[layout][lane-pad] node '{in_.get('title') or in_['id']}' "
                              f"too close to lane '{lid}' bottom (needs ≥{pad}px, "
                              f"{over:.0f}px short) [bottom {y+h:.0f} vs lane {ly2:.0f}]")
            # header 之下：顶边至少要贴在 Header 底边 + header_gap
            if y < ly1 + L_HEADER_H + L_HEADER_GAP - LANE_TOL:
                over = (ly1 + L_HEADER_H + L_HEADER_GAP) - y
                issues.append(f"[layout][lane-pad] node '{in_.get('title') or in_['id']}' "
                              f"enters lane '{lid}' header zone (needs top ≥ "
                              f"Header+{L_HEADER_GAP}px, {over:.0f}px short)")

    # ---- 6. composition：内容相对画布是否偏置 / 浪费留白（软 WARN，不阻断）----
    if svg_nodes:
        xs = [n['bbox'][0] for n in svg_nodes] + [n['bbox'][0] + n['bbox'][2] for n in svg_nodes]
        cmin, cmax = min(xs), max(xs)
        content_center = (cmin + cmax) / 2.0
        canvas_center = CANVAS_W / 2.0
        offset = content_center - canvas_center
        utilization = (cmax - cmin) / float(CANVAS_W)
        if abs(offset) > CENTER_OFFSET * CANVAS_W:
            side = 'left(左重)' if offset < 0 else 'right(右重)'
            warnings.append(f"[layout][composition] content center x={content_center:.0f} "
                            f"deviates {abs(offset):.0f}px from canvas center "
                            f"({canvas_center:.0f}) — content is {side}; recenter or crop")
        if utilization < UTIL_MIN:
            warnings.append(f"[layout][composition] content width utilization "
                            f"{utilization:.2f} < {UTIL_MIN:.2f} — diagram is very thin; "
                            f"consider letting Canvas serve the content")
        elif utilization > UTIL_MAX:
            warnings.append(f"[layout][composition] content width utilization "
                            f"{utilization:.2f} > {UTIL_MAX:.2f} — content almost touches "
                            f"canvas edges; add margin")

    # ---- 1. snake：只检查线性 happy 链，不把并行 DAG 的边序当成阅读顺序 ----
    for chain in _primary_linear_chains(ir_nodes, ir_edges):
        centers = []
        for node_id in chain:
            node = node_by_id.get(node_id)
            if node:
                centers.append(node['bbox'][0] + node['bbox'][2] / 2)
        fragment = _snake_warning_for_xs(centers)
        if fragment:
            warnings.append(f"[layout][snake] linear happy-path chain zig-zags horizontally "
                            f"{fragment} — check column alignment")

    # ---- 2 & 3. 横切中心主走廊（异常/回滚/超时 + 反向回切）----
    # 「穿透式穿越」：某异常横段若同时跨越走廊左右边界（lo≤corr_lo 且 hi≥corr_hi），
    # 说明它从主脊柱一侧穿到另一侧，切割了 happy path。仅从节点侧边向外退出的
    # 横段不算穿越（否则会把正常的外围出口误报成红线穿中心）。
    if happy_boxes:
        center, half, yext = _corridor(happy_boxes)
        corr_lo, corr_hi = center - half, center + half
        for e in svg_edges:
            if e.get('route_role') not in OUTER_PATH_ROLES and \
               e.get('kind') not in EXCEPTION_KINDS:
                continue
            pts = e['pts']
            for i in range(len(pts) - 1):
                p1, p2 = pts[i], pts[i + 1]
                if abs(p2[1] - p1[1]) > 0.5:
                    continue
                y = (p1[1] + p2[1]) / 2
                if not (yext[0] <= y <= yext[1]):
                    continue
                lo, hi = min(p1[0], p2[0]), max(p1[0], p2[0])
                if not (lo + CORRIDOR_PAD < corr_lo and hi - CORRIDOR_PAD > corr_hi):
                    continue
                # 两端都落在任意 happy 节点锚点上 => 是进出主路径，不算穿越
                if _anchor_match(list(node_by_id.values()), *p1) in happy_ids or \
                        _anchor_match(list(node_by_id.values()), *p2) in happy_ids:
                    continue
                issues.append(f"[layout][corridor] {e['kind']} edge cuts THROUGH the happy-path "
                              f"corridor from x={lo:.0f} to x={hi:.0f} (segment y={y:.0f}) "
                              f"— route to outer corridor")
                break

    # ---- 4. handoff span：跨 Owner handoff 应为短横向跳跃 ----
    if svg_nodes:
        for e in ir_edges:
            if not e.get('handoff'):
                continue
            frm, dat = e.get('from'), e.get('to')
            for se in svg_edges:
                sf = _anchor_match(svg_nodes, *se['pts'][0])
                st = _anchor_match(svg_nodes, *se['pts'][-1])
                if sf == frm and st == dat:
                    xs = [p[0] for p in se['pts']]
                    span = max(xs) - min(xs)
                    if span > HANDOFF_MAX_SPAN:
                        warnings.append(f"[layout][handoff] '{frm}->{dat}' spans {span:.0f}px "
                                        f"(> {HANDOFF_MAX_SPAN}) — cross-Owner handoff should "
                                        f"be a short hop")
                    break

    total = len(issues)
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as f:
            json.dump({'svg': svg_path, 'issues': issues, 'warnings': warnings,
                       'total': total}, f, ensure_ascii=False, indent=2)
    print(f"=== qa_layout: {svg_path} ===")
    if total == 0:
        print("PASS (heuristic): no hard layout-structure issues")
    else:
        for it in issues:
            print("   ", it)
    for w in warnings:
        print("   [warn]", w)
    return 0 if total == 0 else 1


if __name__ == '__main__':
    args = sys.argv[1:]
    ir_path = args[0]
    svg_path = args[1]
    json_out = None
    if '--json' in args:
        json_out = args[args.index('--json') + 1]
    sys.exit(run(ir_path, svg_path, json_out))
