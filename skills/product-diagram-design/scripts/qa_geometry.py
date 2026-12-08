#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qa_geometry.py — Geometry QA for product-diagram-design SVG.

Checks real geometric invariants (from references/layout-system.md, 数值读
references/diagram-contract.yaml):
  1. Canvas overflow      node/edge 必须在 [X_MIN,X_MAX] × [Y_MIN, height-safe_bottom]
  2. Node overlap         two node bboxes intersect beyond tolerance
  3. Anchor validity      edge endpoints land on node edge-midpoint / diamond-vertex
                          / circle circumference within tolerance
  4. Orthogonality        every line segment is horizontal or vertical (no diagonals)
  5. Line-through-node    an edge passes through an unrelated node bbox (not at its endpoint)
  6. Text budget          per-line text fits the (card_width-24)/font weight model
  7. Dangling node        a non-terminal node has no out-edge and no terminal meaning

SVG convention this checker expects (the skill's single source of truth):
  - Node:  <g class="node" data-type="task|decision|start|end|event|error|rule_group">
             <shape .../>  <text .../>
           </g>
  - Edge:  <path class="edge" data-kind="control|data|exception|timeout|message"
             d="M x y L x y L x y ..." marker-end/>

Exit code: 0 = pass, 1 = geometry issues found. Prints a report.
"""

import re
import sys
import math
import json

from diagram_contract import CONTRACT

# ---- shared contract (single source) ----
X_MIN = CONTRACT['canvas']['x_min']
X_MAX = CONTRACT['canvas']['x_max']
Y_MIN = CONTRACT['canvas']['y_min']
SAFE_BOTTOM = CONTRACT['canvas']['safe_bottom']
ANCHOR_TOL = CONTRACT['geometry']['anchor_tolerance']
OVERLAP_TOL = CONTRACT['geometry']['overlap_tolerance']
ORTHO_TOL = CONTRACT['geometry']['orthogonal_tol']
STUB_MIN = CONTRACT['geometry']['stub_min']
NEAR_OVERLAP_GAP = CONTRACT['geometry']['near_overlap_gap']
NEAR_OVERLAP_LEN = CONTRACT['geometry']['near_overlap_len']
INGRESS_TOL = CONTRACT['geometry']['ingress_tol']
T_JUNCTION_GAP = CONTRACT['geometry']['t_junction_gap']

TEXT_MARGIN = CONTRACT['typography']['text_margin']
TITLE_MAX_FULL = CONTRACT['typography']['title_max_full']
WS = CONTRACT['typography']['weights']
FULL_W, ASCII_W, SYMBOL_W = WS['full'], WS['ascii'], WS['symbol']
SYMBOLS = set("→|·▲✓✕⏸➔●►▶★☆⚠")
DEFAULT_HEIGHT = 400


def _ci(x):
    return float(x)


def _attr(attrs, name):
    m = re.search(name + r'="([^"]*)"', attrs)
    return m.group(1) if m else None


def _parse_t_junctions(src):
    """Read optional, invisible T-junction continuity assertions.

    The marker is a small contract escape hatch for diagrams that intentionally
    use a branch joining an existing spine without making the junction a visual
    node. It names the expected point and the edge relation ids that must pass
    through it; no marker means no extra assumption is imposed on legacy SVG.
    """
    junctions = []
    for match in re.finditer(r'<[A-Za-z][^>]*>', src):
        attrs = match.group(0)
        marker = _attr(attrs, 'data-t-junction')
        if not marker:
            continue
        x = _attr(attrs, 'data-x')
        y = _attr(attrs, 'data-y')
        edge_ids = [item.strip() for item in
                    (_attr(attrs, 'data-edges') or '').split(',') if item.strip()]
        try:
            x_value = float(x) if x is not None else None
        except ValueError:
            x_value = None
        try:
            y_value = float(y) if y is not None else None
        except ValueError:
            y_value = None
        junctions.append({
            'id': marker,
            'x': x_value,
            'y': y_value,
            'edges': edge_ids,
        })
    return junctions


def parse_svg(path):
    with open(path, encoding='utf-8') as f:
        src = f.read()
    nodes = []
    arch_flag = False
    for m in re.finditer(r'<g\b([^>]*)class="([^"]*node[^"]*)"([^>]*)>(.*?)</g>', src, re.S):
        attrs = m.group(1) + m.group(3)
        cls = m.group(2)
        body = m.group(4)
        data_id = _attr(attrs, 'data-id')
        data_type = _attr(attrs, 'data-type')
        if _attr(attrs, 'data-layer') or _attr(attrs, 'data-container'):
            arch_flag = True
        shape = _find_shape(body)
        if shape is None:
            continue
        texts = re.findall(r'<text[^>]*>(.*?)</text>', body, re.S)
        text_lines = [re.sub(r'<[^>]+>', '', t).strip() for t in texts]
        text_lines = [t for t in text_lines if t]
        text_content = ' '.join(text_lines)
        font = _max_font(body)
        nodes.append({
            'id': data_id, 'type': data_type, 'bbox': shape['bbox'],
            'shape': shape['kind'], 'text': text_content,
            'text_lines': text_lines, 'font': font,
        })
    edges = []
    for m in re.finditer(r'<path\b([^>]*)d="([^"]*)"([^>]*)/?>', src, re.S):
        attrs = m.group(1) + m.group(3)
        if 'class' not in attrs and 'data-kind' not in attrs:
            continue
        if 'edge' not in attrs:
            continue
        d = m.group(2)
        pts = _path_points(d)
        if not pts:
            continue
        kind = _attr(attrs, 'data-kind') or _edge_kind_from_class(attrs)
        edges.append({'d': d, 'pts': pts, 'kind': kind, 'attrs': attrs,
                      'relation_id': _attr(attrs, 'data-relation-id'),
                      'from': _attr(attrs, 'data-from'),
                      'to': _attr(attrs, 'data-to'),
                      'path_role': _attr(attrs, 'data-path-role')})
    height = _canvas_height(src)
    return {'src': src, 'nodes': nodes, 'edges': edges, 'height': height,
            'arch': arch_flag, 't_junctions': _parse_t_junctions(src)}


def _canvas_height(src):
    mvb = re.search(r'viewBox="\s*[-\d.]+\s+[-\d.]+\s+[-\d.]+\s+([-\d.]+)"', src)
    if mvb:
        return float(mvb.group(1))
    mh = re.search(r'height="(\d+)"', src)
    if mh:
        return float(mh.group(1))
    return DEFAULT_HEIGHT


def _find_shape(body):
    m = re.search(r'<rect\b([^>]*)/?>', body)
    if m:
        a = m.group(1)
        x, y = _ci(_attr(a, 'x') or 0), _ci(_attr(a, 'y') or 0)
        w, h = _ci(_attr(a, 'width') or 0), _ci(_attr(a, 'height') or 0)
        return {'kind': 'rect', 'bbox': (x, y, w, h)}
    m = re.search(r'<polygon\b([^>]*)/?>', body)
    if m:
        a = m.group(1)
        pts = _attr(a, 'points')
        if pts:
            xs = _poly_xs(pts); ys = _poly_ys(pts)
            x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
            return {'kind': 'polygon', 'bbox': (x0, y0, x1 - x0, y1 - y0)}
    m = re.search(r'<circle\b([^>]*)/?>', body)
    if m:
        a = m.group(1)
        cx, cy = _ci(_attr(a, 'cx') or 0), _ci(_attr(a, 'cy') or 0)
        r = _ci(_attr(a, 'r') or 0)
        return {'kind': 'circle', 'bbox': (cx - r, cy - r, 2 * r, 2 * r), 'cx': cx, 'cy': cy, 'r': r}
    m = re.search(r'<ellipse\b([^>]*)/?>', body)
    if m:
        a = m.group(1)
        cx, cy = _ci(_attr(a, 'cx') or 0), _ci(_attr(a, 'cy') or 0)
        rx, ry = _ci(_attr(a, 'rx') or 0), _ci(_attr(a, 'ry') or 0)
        return {'kind': 'ellipse', 'bbox': (cx - rx, cy - ry, 2 * rx, 2 * ry), 'cx': cx, 'cy': cy, 'rx': rx, 'ry': ry}
    m = re.search(r'<path\b([^>]*)d="([^"]*)"', body)
    if m:
        a = m.group(1); d = m.group(2)
        xs, ys = _path_xy(d)
        if xs:
            return {'kind': 'path', 'bbox': (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)),
                    'xs': xs, 'ys': ys}
    return None


def _poly_xs(pts):
    toks = re.split(r'[,\s]+', pts.strip())
    return [float(toks[i]) for i in range(0, len(toks), 2)]


def _poly_ys(pts):
    toks = re.split(r'[,\s]+', pts.strip())
    return [float(toks[i]) for i in range(1, len(toks), 2)]


def _path_points(d):
    pts = []
    for m in re.finditer(r'([ML])\s*([-\d.]+)[,\s]+([-\d.]+)', d):
        cmd, x, y = m.group(1), float(m.group(2)), float(m.group(3))
        pts.append((x, y))
    return pts


def _path_xy(d):
    pts = _path_points(d)
    if not pts:
        return [], []
    return [p[0] for p in pts], [p[1] for p in pts]


def _max_font(body):
    fonts = re.findall(r'font-size="([-\d.]+)"', body)
    return max([float(f) for f in fonts], default=0)


def _edge_kind_from_class(attrs):
    for k in ['exception', 'error', 'red']:
        if k in attrs:
            return 'exception'
    for k in ['data', 'dashed', 'gray']:
        if k in attrs:
            return 'data'
    return 'control'


# ---------- checks ----------

def check_overflow(diagram):
    """节点与连线都必须落在画布安全区内：X∈[X_MIN,X_MAX]，Y∈[Y_MIN, H-safe_bottom]。"""
    issues = []
    H = diagram.get('height') or DEFAULT_HEIGHT
    y_limit = H - SAFE_BOTTOM
    for n in diagram['nodes']:
        x, y, w, h = n['bbox']
        name = n['id'] or n['text'][:12] or '?'
        if x < X_MIN - 1 or x + w > X_MAX + 1:
            issues.append(f"[overflow] node {name!r} x-range [{x:.0f},{x+w:.0f}] "
                          f"outside [{X_MIN},{X_MAX}]")
        if y < Y_MIN - 1 or y + h > y_limit + 1:
            issues.append(f"[overflow] node {name!r} y-range [{y:.0f},{y+h:.0f}] "
                          f"of canvas height {H:.0f} outside [{Y_MIN},{y_limit:.0f}]")
    for e in diagram['edges']:
        for (x, y) in e['pts']:
            if x < X_MIN - 1 or x > X_MAX + 1:
                issues.append(f"[overflow] edge {e['kind']} point ({x:.0f},{y:.0f}) "
                              f"x outside [{X_MIN},{X_MAX}]")
            if y < Y_MIN - 1 or y > y_limit + 1:
                issues.append(f"[overflow] edge {e['kind']} point ({x:.0f},{y:.0f}) "
                              f"y outside [{Y_MIN},{y_limit:.0f}] (height {H:.0f})")
    return issues


def _node_lookup(nodes):
    out = []
    for n in nodes:
        x, y, w, h = n['bbox']
        kind = n['shape']
        anchors = {}
        if kind in ('rect', 'path', 'ellipse'):
            anchors = {'top': (x + w / 2, y), 'bottom': (x + w / 2, y + h),
                       'left': (x, y + h / 2), 'right': (x + w, y + h / 2)}
        elif kind == 'polygon':
            anchors = {'top': (x + w / 2, y), 'bottom': (x + w / 2, y + h),
                       'left': (x, y + h / 2), 'right': (x + w, y + h / 2)}
        elif kind == 'circle':
            c = n.get('cx', x + w / 2); cy = n.get('cy', y + h / 2); r = n.get('r', w / 2)
            anchors = {'top': (c, cy - r), 'bottom': (c, cy + r),
                       'left': (c - r, cy), 'right': (c + r, cy), 'circ': (c, cy, r)}
        out.append({'node': n, 'anchors': anchors})
    return out


def _on_anchor(node_entry, px, py, tol=ANCHOR_TOL):
    """端点必须精确落在锚点（矩形/胶囊四边中点、菱形四顶点、圆周）±tol。

    RC4-lite P0-A：删除 RC3 遗留的 `tol+12` 宽松 fallback —— 它曾让「端点虽在矩形
    边界上、却距其中点 +12px 内」也被放行（如左边界中点下 14px 点），也误接受了
    菱形 bbox 侧边中线上根本不是菱形顶点的点。现在只接受精确锚点。"""
    a = node_entry['anchors']
    n = node_entry['node']
    for k in ('top', 'bottom', 'left', 'right'):
        if k in a:
            ax, ay = a[k]
            if math.hypot(px - ax, py - ay) <= tol:
                return True
    if 'circ' in a:
        c, cy, r = a['circ']
        d = math.hypot(px - c, py - cy)
        if abs(d - r) <= tol:
            return True
    return False


def check_anchors(diagram):
    issues = []
    entries = _node_lookup(diagram['nodes'])
    for e in diagram['edges']:
        if not e['pts']:
            continue
        start, end = e['pts'][0], e['pts'][-1]
        start_ok = any(_on_anchor(en, start[0], start[1]) for en in entries)
        end_ok = any(_on_anchor(en, end[0], end[1]) for en in entries)
        if not start_ok:
            issues.append(f"[anchor] edge {e['kind']} starts at ({start[0]:.0f},{start[1]:.0f}) "
                          f"not on any node anchor")
        if not end_ok:
            issues.append(f"[anchor] edge {e['kind']} ends at ({end[0]:.0f},{end[1]:.0f}) "
                          f"not on any node anchor")
    return issues


def check_orthogonality(diagram):
    issues = []
    for e in diagram['edges']:
        pts = e['pts']
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]; x2, y2 = pts[i + 1]
            if abs(x2 - x1) > ORTHO_TOL and abs(y2 - y1) > ORTHO_TOL:
                issues.append(f"[orthogonal] edge {e['kind']} segment "
                              f"({x1:.0f},{y1:.0f})->({x2:.0f},{y2:.0f}) is diagonal")
    return issues


def _bboxes_overlap(a, b, pad=OVERLAP_TOL):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx + pad or bx + bw <= ax + pad or
                ay + ah <= by + pad or by + bh <= ay + pad)


def _edge_label_records(diagram):
    """收集 edge-label 背景框及其关系 id，供碰撞/箭头头部检查共用。"""
    src = diagram['src']
    out = []
    for m in re.finditer(r'<rect\b([^>]*)data-role="edge-label"([^>]*)/?>', src):
        attrs = m.group(1) + m.group(2)
        values = {key: _attr(attrs, key) for key in
                  ('x', 'y', 'width', 'height', 'data-relation-id')}
        if any(values[key] is None for key in ('x', 'y', 'width', 'height')):
            continue
        out.append({
            'bbox': (float(values['x']), float(values['y']),
                     float(values['width']), float(values['height'])),
            'relation_id': values['data-relation-id'],
        })
    return out


def _edge_labels(diagram):
    """兼容旧调用：只返回 edge-label 背景 bbox。"""
    return [record['bbox'] for record in _edge_label_records(diagram)]


def check_edge_label_collision(diagram):
    """RC4-lite P0-B：Edge Label 背景不得与任何 Node bbox 实质重叠。

    Hard-Fail：label bbox 与 node bbox / 另一 label bbox 有交叠（pad 用 2px，避免
    相邻但未接触的误报）。"""
    issues = []
    labels = _edge_labels(diagram)
    if not labels:
        return issues
    nodes = diagram['nodes']
    for li, lb in enumerate(labels):
        for n in nodes:
            if _bboxes_overlap(lb, n['bbox'], pad=2.0):
                name = n.get('id') or (n['text'][:10] if n['text'] else '?')
                issues.append(f"[label-collision] edge-label {li + 1} bbox "
                              f"({lb[0]:.0f},{lb[1]:.0f},{lb[2]:.0f}x{lb[3]:.0f}) overlaps "
                              f"node {name!r} bbox {n['bbox']}")
        for lj in range(li + 1, len(labels)):
            if _bboxes_overlap(lb, labels[lj], pad=0.5):
                issues.append(f"[label-collision] edge-label {li + 1} vs {lj + 1} overlap")
    return issues


def check_edge_label_arrowhead(diagram):
    """标签不能压在箭头头部附近，尤其不能遮住 decision 出口的方向。"""
    issues = []
    edges_by_relation = {
        edge.get('relation_id'): edge for edge in diagram['edges']
        if edge.get('relation_id')
    }
    for index, label in enumerate(_edge_label_records(diagram), start=1):
        edge = edges_by_relation.get(label.get('relation_id'))
        if edge is None or len(edge.get('pts', [])) < 2:
            continue
        x, y, w, h = label['bbox']
        center = (x + w / 2.0, y + h / 2.0)
        endpoint = edge['pts'][-1]
        if math.hypot(center[0] - endpoint[0], center[1] - endpoint[1]) <= 14:
            issues.append(f"[label-arrowhead] edge-label {index} is too close to arrowhead "
                          f"at ({endpoint[0]:.0f},{endpoint[1]:.0f}); move it to the "
                          "middle of its segment")
    return issues


def check_visible_routing_junction(diagram):
    """纯几何路由接头必须不可见；显式标记的 visible routing junction 直接失败。"""
    issues = []
    for m in re.finditer(r'<(?:circle|rect|path|g)\b([^>]*)>', diagram['src']):
        attrs = m.group(1)
        marker = _attr(attrs, 'data-junction')
        classes = _attr(attrs, 'class') or ''
        if marker in {'routing', 'geometry', 'visible'} or \
           re.search(r'\b(?:routing-junction|geometry-junction)\b', classes):
            issues.append('[visible-junction] routing-only junction is visible; '
                          'remove it or represent a real business event as a node')
    return issues


def check_overlap(diagram):
    issues = []
    ns = diagram['nodes']
    for i in range(len(ns)):
        for j in range(i + 1, len(ns)):
            a, b = ns[i], ns[j]
            if _bboxes_overlap(a['bbox'], b['bbox']):
                issues.append(f"[overlap] node {a['id'] or a['text'][:10]!r} overlaps "
                              f"{b['id'] or b['text'][:10]!r}")
    return issues


def _seg_intersects_bbox(p1, p2, bbox, pad=2.0):
    x0, y0, w, h = bbox
    xmin, xmax = x0 - pad, x0 + w + pad
    ymin, ymax = y0 - pad, y0 + h + pad
    x1, y1 = p1; x2, y2 = p2

    def inside(px, py):
        return xmin <= px <= xmax and ymin <= py <= ymax
    if inside(x1, y1) or inside(x2, y2):
        return True

    def seg_cross(a, b, c, d):
        def ccw(p, q, r):
            return (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
        d1 = ccw(c, d, a); d2 = ccw(c, d, b)
        d3 = ccw(a, b, c); d4 = ccw(a, b, d)
        return d1 * d2 < 0 and d3 * d4 < 0
    corners = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
    for i in range(4):
        if seg_cross(p1, p2, corners[i], corners[(i + 1) % 4]):
            return True
    return False


def check_line_through_node(diagram):
    issues = []
    entries = _node_lookup(diagram['nodes'])
    for e in diagram['edges']:
        pts = e['pts']
        if len(pts) < 2:
            continue
        start, end = pts[0], pts[-1]
        for en in entries:
            n = en['node']
            if _on_anchor(en, start[0], start[1]) or _on_anchor(en, end[0], end[1]):
                continue
            for i in range(len(pts) - 1):
                if _seg_intersects_bbox(pts[i], pts[i + 1], n['bbox']):
                    issues.append(f"[line-thru-node] edge {e['kind']} crosses node "
                                  f"{n['id'] or n['text'][:10]!r}")
                    break
    return issues


def _point_on_segment(point, start, end, tol):
    """Return whether an axis-aligned segment passes through ``point``."""
    px, py = point
    x1, y1 = start
    x2, y2 = end
    if abs(y1 - y2) <= ORTHO_TOL:
        return abs(py - y1) <= tol and min(x1, x2) - tol <= px <= max(x1, x2) + tol
    if abs(x1 - x2) <= ORTHO_TOL:
        return abs(px - x1) <= tol and min(y1, y2) - tol <= py <= max(y1, y2) + tol
    return False


def _point_segment_distance(point, start, end):
    """Return the Euclidean distance from a point to a line segment."""
    px, py = point
    x1, y1 = start
    x2, y2 = end
    dx, dy = x2 - x1, y2 - y1
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - x1, py - y1)
    ratio = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length_sq))
    qx, qy = x1 + ratio * dx, y1 + ratio * dy
    return math.hypot(px - qx, py - qy)


def check_t_junction_gap(diagram):
    """Check declared T-junctions without inventing junctions in old SVG.

    A marker is satisfied only when every named edge actually passes through the
    expected junction point. A near miss is reported with its nearest geometric
    gap so the negative fixture tests continuity rather than an unrelated anchor
    failure.
    """
    issues = []
    edge_by_id = {edge.get('relation_id'): edge for edge in diagram['edges']
                  if edge.get('relation_id')}
    for junction in diagram.get('t_junctions', []):
        jid = junction.get('id') or '<unnamed>'
        x, y = junction.get('x'), junction.get('y')
        edge_ids = junction.get('edges') or []
        if x is None or y is None:
            issues.append(f"[t-junction-gap] '{jid}' is missing data-x/data-y")
            continue
        if not edge_ids:
            issues.append(f"[t-junction-gap] '{jid}' is missing data-edges")
            continue
        point = (x, y)
        for edge_id in edge_ids:
            edge = edge_by_id.get(edge_id)
            if edge is None:
                issues.append(f"[t-junction-gap] '{jid}' references missing edge "
                              f"'{edge_id}'")
                continue
            pts = edge.get('pts') or []
            if any(_point_on_segment(point, a, b, T_JUNCTION_GAP)
                   for a, b in zip(pts, pts[1:])):
                continue
            gap = min((_point_segment_distance(point, a, b)
                       for a, b in zip(pts, pts[1:])), default=float('inf'))
            issues.append(f"[t-junction-gap] '{jid}' expects edge '{edge_id}' to "
                          f"pass through ({x:.0f},{y:.0f}); nearest segment is "
                          f"{gap:.1f}px away (max {T_JUNCTION_GAP}px)")
    return issues


def _text_width(s, font):
    w = 0.0
    for ch in s:
        code = ord(ch)
        if ch in SYMBOLS:
            w += SYMBOL_W * font
        elif 0x2E80 <= code <= 0x9FFF or 0xFF00 <= code <= 0xFFEF or 0x3000 <= code <= 0x303F:
            w += FULL_W * font
        elif 0xAC00 <= code <= 0xD7A3 or 0x3040 <= code <= 0x30FF:
            w += FULL_W * font
        else:
            w += ASCII_W * font
    return w


def check_text_budget(diagram):
    issues = []
    for n in diagram['nodes']:
        x, y, w, h = n['bbox']
        budget = w - TEXT_MARGIN
        if budget <= 0:
            continue
        font = n['font'] or 12
        lines = n.get('text_lines') or [t for t in (n['text'] or '').split('\n') if t.strip()]
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            tw = _text_width(ln, font)
            if tw > budget + 3:
                issues.append(f"[text-budget] node {n['id'] or n['text'][:10]!r} line "
                              f"{ln[:18]!r} width {tw:.0f} > budget {budget:.0f}")
    return issues


TERMINAL_KEYWORDS = ['成功', '失败', '取消', '回滚', '转人工', '完成', '拒绝', '归档',
                     'end', 'finish', '终止', '结束']
TERMINAL_TYPES = {'end'}


def check_dangling(diagram):
    issues = []
    entries = _node_lookup(diagram['nodes'])
    starts = set()
    for e in diagram['edges']:
        if not e['pts']:
            continue
        s = e['pts'][0]
        for idx, en in enumerate(entries):
            if _on_anchor(en, s[0], s[1]):
                starts.add(idx)
    for idx, n in enumerate(diagram['nodes']):
        if n['type'] in TERMINAL_TYPES or n['shape'] == 'circle':
            continue
        if any(k in (n['text'] or '') for k in TERMINAL_KEYWORDS):
            continue
        if idx not in starts:
            issues.append(f"[dangling] node {n['id'] or n['text'][:12]!r} has no out-edge "
                          f"and shows no terminal meaning")
    return issues


# ---------- RC3 route-quality checks ----------

def check_zero_length(diagram):
    """零长 / 重复连续点：路由后处理应已清掉；出现即说明去重失败。"""
    issues = []
    for e in diagram['edges']:
        pts = e['pts']
        for i in range(len(pts) - 1):
            if math.hypot(pts[i+1][0] - pts[i][0], pts[i+1][1] - pts[i][1]) < 1.0:
                issues.append(f"[zero_length] edge {e['kind']} has zero-length/duplicate "
                              f"segment at ({pts[i][0]:.0f},{pts[i][1]:.0f})->"
                              f"({pts[i+1][0]:.0f},{pts[i+1][1]:.0f})")
    return issues


def check_micro_jog(diagram):
    """多段边首/尾短棒 < stub_min 且随后立即转弯 → 一出去就拐的 micro-jog。"""
    issues = []
    for e in diagram['edges']:
        pts = e['pts']
        if len(pts) < 3:
            continue
        first = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        last = math.hypot(pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
        # 首端：seg0 与 seg1 相垂才叫「转弯」
        dot0 = (pts[1][0]-pts[0][0])*(pts[2][0]-pts[1][0]) + (pts[1][1]-pts[0][1])*(pts[2][1]-pts[1][1])
        if first < STUB_MIN and abs(dot0) < 0.5:
            issues.append(f"[micro_jog] edge {e['kind']} first stub {first:.1f}px < "
                          f"{STUB_MIN}px then turns at ({pts[1][0]:.0f},{pts[1][1]:.0f})")
        # 尾端：seg(-2,-1) 与其前一折线相垂
        dotL = (pts[-1][0]-pts[-2][0])*(pts[-2][0]-pts[-3][0]) + \
               (pts[-1][1]-pts[-2][1])*(pts[-2][1]-pts[-3][1])
        if last < STUB_MIN and abs(dotL) < 0.5:
            issues.append(f"[micro_jog] edge {e['kind']} last stub {last:.1f}px < "
                          f"{STUB_MIN}px after turn into ({pts[-1][0]:.0f},{pts[-1][1]:.0f})")
    return issues


def _node_target(diagram):
    """edges -> 目标节点条目（以最后端点所在锚点判定）."""
    entries = _node_lookup(diagram['nodes'])
    out = {}
    for e in diagram['edges']:
        if not e['pts']:
            continue
        end = e['pts'][-1]
        for en in entries:
            if _on_anchor(en, end[0], end[1]):
                out[id(e)] = en
                break
    return out


def check_target_ingress(diagram):
    """目标只能从「最后一个点」被触碰；禁止从错误一侧穿进目标 bbox 再落到 far-side 锚点。

    两把尺子：
      1) 最后一段的中点若落在目标 bbox 内部 ⇒ 该段横穿了目标体（如 t1.right→exc1.right）。
      2) 终点前的任一中间点若已进入目标 bbox 内部 ⇒ 提前入框。
    """
    issues = []
    targets = _node_target(diagram)
    for e in diagram['edges']:
        if id(e) not in targets:
            continue
        en = targets[id(e)]
        n = en['node']
        x, y, w, h = n['bbox']
        ix0, iy0, ix1, iy1 = x + INGRESS_TOL, y + INGRESS_TOL, x + w - INGRESS_TOL, y + h - INGRESS_TOL
        if ix1 <= ix0 or iy1 <= iy0:
            continue
        pts = e['pts']
        end = pts[-1]
        if len(pts) >= 2:
            A = pts[-2]
            mx = (A[0] + end[0]) / 2.0
            my = (A[1] + end[1]) / 2.0
            if ix0 < mx < ix1 and iy0 < my < iy1:
                issues.append(f"[target_ingress] edge {e['kind']} approaches "
                              f"{n.get('id') or (n['text'][:10] if n['text'] else '?')!r} "
                              f"crossing its interior (final-seg mid {mx:.0f},{my:.0f}); "
                              f"enter from the correct facing port")
        for p in pts[:-1]:
            if ix0 < p[0] < ix1 and iy0 < p[1] < iy1:
                issues.append(f"[target_ingress] edge {e['kind']} lands point "
                              f"({p[0]:.0f},{p[1]:.0f}) inside target bbox before the "
                              f"final anchor — entered target too early")
                break
    return issues


def _node_source(diagram):
    """edges -> 源节点条目（以开始端点所在锚点判定），target_ingress 的对称版。"""
    entries = _node_lookup(diagram['nodes'])
    out = {}
    for e in diagram['edges']:
        if not e['pts']:
            continue
        start = e['pts'][0]
        for en in entries:
            if _on_anchor(en, start[0], start[1]):
                out[id(e)] = en
                break
    return out


def check_source_egress(diagram):
    """RC4-lite P0-A′(对称)：Edge 从某节点出发后，第一段不得折回并穿进源节点内部。

    target_ingress 的镜像：仅当首段中点落入源 bbox 内部（含首段某中间点提前入框）
    才判 FAIL —— 防「从 far-side 口出来却反向穿回源体再绕出」的错误 egress。"""
    issues = []
    sources = _node_source(diagram)
    for e in diagram['edges']:
        if id(e) not in sources:
            continue
        en = sources[id(e)]
        n = en['node']
        x, y, w, h = n['bbox']
        ix0, iy0, ix1, iy1 = x + INGRESS_TOL, y + INGRESS_TOL, x + w - INGRESS_TOL, y + h - INGRESS_TOL
        if ix1 <= ix0 or iy1 <= iy0:
            continue
        pts = e['pts']
        start = pts[0]
        if len(pts) >= 2:
            B = pts[1]
            mx = (start[0] + B[0]) / 2.0
            my = (start[1] + B[1]) / 2.0
            if ix0 < mx < ix1 and iy0 < my < iy1:
                issues.append(f"[source_egress] edge {e['kind']} leaves "
                              f"{n.get('id') or (n['text'][:10] if n['text'] else '?')!r} "
                              f"re-entering its interior (first-seg mid {mx:.0f},{my:.0f}); "
                              f"exit from the correct facing port")
    return issues


def _segments(pts):
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def check_edge_near_overlap(diagram):
    """两条平行边在较长区间内间距 < near_overlap_gap → 挤成一团的 near-overlap。"""
    issues = []
    edges = diagram['edges']
    for i in range(len(edges)):
        for j in range(i + 1, len(edges)):
            E, F = edges[i], edges[j]
            for (m, mm) in _segments(E['pts']):
                for (n, nn) in _segments(F['pts']):
                    # 都水平且平行
                    if abs(m[1] - mm[1]) < 0.5 and abs(n[1] - nn[1]) < 0.5:
                        gap = abs(m[1] - n[1])
                        if gap >= NEAR_OVERLAP_GAP:
                            continue
                        lo = max(min(m[0], mm[0]), min(n[0], nn[0]))
                        hi = min(max(m[0], mm[0]), max(n[0], nn[0]))
                        if hi - lo >= NEAR_OVERLAP_LEN:
                            issues.append(f"[edge_near_overlap] {E['kind']} & {F['kind']} "
                                          f"run parallel {gap:.0f}px apart for {hi-lo:.0f}px "
                                          f"(y={m[1]:.0f}) — separate to >= {NEAR_OVERLAP_GAP}px")
                    # 都竖直且平行
                    if abs(m[0] - mm[0]) < 0.5 and abs(n[0] - nn[0]) < 0.5:
                        gap = abs(m[0] - n[0])
                        if gap >= NEAR_OVERLAP_GAP:
                            continue
                        lo = max(min(m[1], mm[1]), min(n[1], nn[1]))
                        hi = min(max(m[1], mm[1]), max(n[1], nn[1]))
                        if hi - lo >= NEAR_OVERLAP_LEN:
                            issues.append(f"[edge_near_overlap] {E['kind']} & {F['kind']} "
                                          f"run parallel {gap:.0f}px apart for {hi-lo:.0f}px "
                                          f"(x={m[0]:.0f}) — separate to >= {NEAR_OVERLAP_GAP}px")
    return issues


# ---------- runner ----------
def run(path, json_out=None, verbose=False):
    diagram = parse_svg(path)
    checks = {
        'overflow': check_overflow, 'anchors': check_anchors, 'orthogonal': check_orthogonality,
        'overlap': check_overlap, 'line_through_node': check_line_through_node,
        'text_budget': check_text_budget, 'dangling': check_dangling,
        'zero_length': check_zero_length, 'micro_jog': check_micro_jog,
        'target_ingress': check_target_ingress, 'edge_near_overlap': check_edge_near_overlap,
        'label_collision': check_edge_label_collision,
        'label_arrowhead': check_edge_label_arrowhead,
        'visible_routing_junction': check_visible_routing_junction,
        'source_egress': check_source_egress,
        't_junction_gap': check_t_junction_gap,
    }
    report = {}
    total = 0
    for name, fn in checks.items():
        # 架构图叶子（数据存储等）合法地没有出边；dangling 是流程专属概念，
        # 对带 data-layer/data-container 的架构图跳过（不套用泳道/流程规则）。
        if name == 'dangling' and diagram.get('arch'):
            continue
        iss = fn(diagram)
        report[name] = iss
        total += len(iss)
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as f:
            json.dump({'file': path, 'issues': report, 'total': total}, f, ensure_ascii=False, indent=2)
    print(f"=== qa_geometry: {path} ===")
    if total == 0:
        print("PASS: no geometry issues")
    else:
        for name, iss in report.items():
            if iss:
                print(f"[{name}] {len(iss)} issue(s)")
                for it in iss[:15]:
                    print("   ", it)
                if len(iss) > 15:
                    print(f"   ... and {len(iss) - 15} more")
    return 0 if total == 0 else 1


if __name__ == '__main__':
    args = sys.argv[1:]
    path = args[0]
    json_out = None
    if '--json' in args:
        json_out = args[args.index('--json') + 1]
    sys.exit(run(path, json_out))
