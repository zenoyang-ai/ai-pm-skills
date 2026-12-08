#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
svgkit.py — canonical SVG generator for product-diagram-design.

Implements references/svg-contract.md + references/layout-system.md as*code*:
  - Node(w,h) with edge-midpoint / vertex / circle anchors
  - orthogonal polyline connectors (Manhattan, 90°, no diagonals)
  - text-width budget (CJK/ASCII/symbol weights)  ← 数值来自 diagram-contract.yaml
  - semantic color stroke/fill + arrow markers per data-kind
  - corridor layout helpers (happy-path central)
  - SVG/PNG emission

几何 / 排版常量一律从 references/diagram-contract.yaml 读取（单一真源），
不在本文件硬编码魔法数字。

This is the ONE rendering primitive the whole skill's sample/golden/regression deliverables
share. It contains NO business content — content lives in callers / IR.
"""

import math
import re
import shutil
import subprocess

from diagram_contract import CONTRACT

# ---------- shared contract (single source) ----------
X_MIN = CONTRACT['canvas']['x_min']
X_MAX = CONTRACT['canvas']['x_max']
CANVAS_W = CONTRACT['canvas']['width']
Y_MIN = CONTRACT['canvas']['y_min']
SAFE_BOTTOM = CONTRACT['canvas']['safe_bottom']

TEXT_MARGIN = CONTRACT['typography']['text_margin']
TITLE_MAX_FULL = CONTRACT['typography']['title_max_full']
WS = CONTRACT['typography']['weights']
FULL_W, ASCII_W, SYMBOL_W = WS['full'], WS['ascii'], WS['symbol']
TS = CONTRACT['typography']['scale']
TITLE_FONT, DESC_FONT, EDGE_FONT = TS['body'], TS['desc'], TS['edge_label']

# Route Quality / Swimlane（RC3，数值来自 diagram-contract.yaml）
STUB_MIN = CONTRACT['geometry']['stub_min']
L_HEADER_H = CONTRACT['lane']['header_height']
L_HEADER_GAP = CONTRACT['lane']['header_gap']
L_INNER_PAD = CONTRACT['lane']['inner_padding']
L_GUTTER = CONTRACT['lane']['gutter']
L_BORDER = CONTRACT['lane']['border_width']
SWIM = CONTRACT['swimlane']
EDGE_LABEL = SWIM['edge_label']
EDGE_LABEL_MIN_WIDTH = EDGE_LABEL['min_width']
EDGE_LABEL_HORIZONTAL_PADDING = EDGE_LABEL['horizontal_padding']
EDGE_LABEL_HEIGHT = EDGE_LABEL['height']
EDGE_LABEL_BASELINE_OFFSET = EDGE_LABEL['baseline_offset']

SYMBOLS = set("→|·▲✓✕⏸➔●►▶★☆⚠")

# visual system
C = {
    # Secondary text must remain readable on semantic light fills at the
    # smallest supported diagram size. Keep this palette shared by all callers.
    'canvas': '#FAFAFB', 'border': '#C7D0DC', 'text': '#1F2937', 'muted': '#374151',
    'blue': '#1D4ED8', 'blue_bg': '#EAF2FF', 'blue_t': '#1D4ED8',
    'green': '#16A34A', 'green_bg': '#F0FDF4', 'green_t': '#15803D',
    'amber': '#D97706', 'amber_bg': '#FFFBEB', 'amber_t': '#B45309',
    'red': '#DC2626', 'red_bg': '#FEF2F2', 'red_t': '#B91C1C',
    'gray': '#64748B', 'gray_bg': '#EEF2F7', 'gray_t': '#334155',
}
FONT = "-apple-system,'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif"


# ---------- text width ----------
def text_width(s, font):
    w = 0.0
    for ch in s:
        code = ord(ch)
        if ch in SYMBOLS:
            w += SYMBOL_W * font
        elif 0x2E80 <= code <= 0x9FFF or 0xFF00 <= code <= 0xFFEF or \
             0x3000 <= code <= 0x303F or 0xAC00 <= code <= 0xD7A3 or \
             0x3040 <= code <= 0x30FF:
            w += FULL_W * font
        else:
            w += ASCII_W * font
    return w


def fit_wrap(title, box_w, font, max_chars=TITLE_MAX_FULL):
    """Return at most two lines and explicitly mark any dropped text."""
    budget = box_w - TEXT_MARGIN
    lines = []
    cur = ''
    for ch in title:
        if text_width(cur + ch, font) <= budget:
            cur += ch
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)

    def ellipsize(line):
        ellipsis = '…'
        if text_width(ellipsis, font) > budget:
            return ellipsis
        body_budget = budget - text_width(ellipsis, font)
        acc = ''
        for ch in line:
            if text_width(acc + ch, font) > body_budget:
                break
            acc += ch
        return acc + ellipsis

    out = []
    for ln in lines[:2]:
        if text_width(ln, font) > budget:
            out.append(ellipsize(ln))
        else:
            out.append(ln)
    if len(lines) > 2 and out:
        # A third wrapped line used to disappear without any signal. Keep the
        # two-line contract, but make truncation visible to the reader.
        out[-1] = ellipsize(out[-1])
    return out


# ---------- node ----------
class Node:
    def __init__(self, x, y, w, h, kind='task'):
        self.x, self.y = x, y
        self.w, self.h = w, h
        self.kind = kind  # task | decision | start | end | event | error | rule_group
        self.idx = None

    @property
    def top(self):
        return (self.x + self.w / 2, self.y)

    @property
    def bottom(self):
        return (self.x + self.w / 2, self.y + self.h)

    @property
    def left(self):
        return (self.x, self.y + self.h / 2)

    @property
    def right(self):
        return (self.x + self.w, self.y + self.h / 2)

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2


# ---------- route engine (RC3: facing-port auto-selection + clean-up) ----------
def _relative_ports(source, target, source_hint=None, target_hint=None):
    """根据两节点相对位置自动选择「相向」端口。

    House rule（RC3 P0-2）：
      - 目标在右侧 → source.right, target.left
      - 目标在左侧 → source.left,  target.right
      - 目标在下 →   source.bottom → target.top
      - 目标在上 →   source.top → target.bottom
    业务 Builder 禁止手工 `a.right → b.right` 反向口；source_hint/target_hint 仅用于
    显式走外围走廊（如回流）等需要覆盖默认口的情形。
    """
    if source_hint and target_hint:
        return source_hint, target_hint
    x_overlap = source.x < target.x + target.w and target.x < source.x + source.w
    y_overlap = source.y < target.y + target.h and target.y < source.y + source.h
    if not x_overlap:                       # 左右分明 → 水平相向
        return ('right', 'left') if target.x > source.x else ('left', 'right')
    if not y_overlap:                       # 上下分明 → 垂直相向
        return ('bottom', 'top') if target.y > source.y else ('top', 'bottom')
    # 轴重叠且双方相叠（少见）→ 按中心垂直趋势兜底
    return ('bottom', 'top') if target.cy > source.cy else ('right', 'left')


def _port_point(node, port):
    return {'top': node.top, 'bottom': node.bottom,
            'left': node.left, 'right': node.right}[port]


def _rotate2(a, b):
    """两点间的曼哈顿正交折线，优先让更长的那段贴住端部（避免一出去就转弯的 micro-jog）。"""
    ax, ay = a; bx, by = b
    if abs(ax - bx) < 0.5 or abs(ay - by) < 0.5:
        return [a, b]
    via_vertical_first = (ax, by)          # 先竖直后水平
    via_horiz_first = (bx, ay)             # 先水平后竖直
    stub_v = abs(by - ay)                  # 竖直首棒长度
    stub_h = abs(bx - ax)                  # 水平首棒长度
    via = via_vertical_first if stub_v >= stub_h else via_horiz_first
    return [a, via, b]


def _clean_pts(pts):
    """后处理：去重连续重复点 → 移除零长段 → 折叠共线点。"""
    if not pts:
        return pts
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) < 0.5 and abs(p[1] - out[-1][1]) < 0.5:
            continue
        out.append(p)
    res = [out[0]]
    for i in range(1, len(out) - 1):
        a = res[-1]; b = out[i]; c = out[i + 1]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        same_dir = (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) >= 0
        if abs(cross) < 0.5 and same_dir:
            continue                        # b 是共线中间点 → 折叠
        res.append(b)
    res.append(out[-1])
    return res


def route_between(source, target, via=None, source_port=None, target_port=None):
    """RC3 主路由器：自动选 facing 相向端口 + 正交折线 + 后处理。

    返回干净的点序列（已去重 / 去零长 / 折叠共线）。via 为显式中间过路点（外围走廊 /
    回流轨道），路由会按序穿过它们。横向 handoff 请先在布局层把 source/target 的
    center-y 对齐 —— 对齐后本函数直接产出单水平直线（第一性原理：能靠节点对齐解决，
    不靠 Edge 加折点）。
    """
    sp, tp = _relative_ports(source, target, source_port, target_port)
    s = _port_point(source, sp)
    t = _port_point(target, tp)
    if via:
        chain = [s] + [tuple(v) for v in via] + [t]
        pts = []
        for a, b in zip(chain, chain[1:]):
            seg = _rotate2(a, b)
            pts += seg[:-1]                 # 段间共享转折点
        pts.append(t)
    else:
        pts = _rotate2(s, t)
    return _clean_pts(pts)


def ortho(p_start, p_end, via=None):
    """RC2 兼容薄封装：接收坐标点，走同样的段路由 + 后处理（去重/零长/共线）。

    新代码请使用 route_between(source_node, target_node)。"""
    chain = [p_start]
    if via:
        chain += [tuple(v) for v in via]
    chain.append(p_end)
    pts = []
    for a, b in zip(chain, chain[1:]):
        pts += _rotate2(a, b)[:-1]          # 段间共享转折点
    pts.append(p_end)
    return _clean_pts(pts)


def path_d(pts):
    d = f"M {pts[0][0]:.0f} {pts[0][1]:.0f}"
    for p in pts[1:]:
        d += f" L {p[0]:.0f} {p[1]:.0f}"
    return d


# ---------- document ----------
class Diagram:
    def __init__(self, width=CANVAS_W):
        self.width = width
        self.nodes = []
        self.node_bodies = []   # (svg string, kind, bbox)
        self.edges = []         # dicts
        self.background = []    # decoration shapes (lanes, phase bands) — NOT nodes
        self.defs = ''
        self.height = 400
        self.labels_extra = []
        self.offset_x = 0.0   # 内容水平居中平移量（recenter 计算；渲染时应用到三个内容层）
        self._markers = set()
        self._arch = False    # v1.1：带容器/层带原语时注入架构 CSS，避免污染 v1.0 输出

    def add_bg(self, svg):
        self.background.append(svg)

    def add_swimlane(self, x, y, w, h, name, sub, color, lane_id):
        """RC3 P0-1：泳道视觉容器 v2。

        组装一个连贯、有明确边界、可直接辨认 Owner 的 Lane Panel：
          完整 panel（淡底 + 1px 完整边框）→ Owner Header → Header 分隔线 → Header 正文。
        data-lane=<lane_id> 供 qa_layout._parse_lanes 读取（Lane=Owner 兑现）。
        节点内边距 / Header 到首节点 / gutter 由布局层按契约 lane.* 保证。
        """
        pane = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" '
                f'opacity="0.42" data-lane="{lane_id}" class="lane-panel"/>')
        head = (f'<rect x="{x}" y="{y}" width="{w}" height="{L_HEADER_H}" '
                f'fill="white" opacity="0.92" class="lane-header"/>')
        divider = (f'<line x1="{x}" y1="{y + L_HEADER_H}" x2="{x + w}" y2="{y + L_HEADER_H}" '
                   f'stroke="{C["border"]}" stroke-width="{L_BORDER}"/>')
        title = (f'<text x="{x + w / 2:.0f}" y="{y + 20}" class="lane-title" '
                 f'text-anchor="middle" dominant-baseline="middle">{name}</text>')
        subt = (f'<text x="{x + w / 2:.0f}" y="{y + 36}" class="lane-sub" '
                f'text-anchor="middle" dominant-baseline="middle">{sub}</text>')
        self.background += [pane, head, divider, title, subt]
        return pane

    def add_node(self, node, shape_svg, data_id, data_type, texts,
                 layer=None, container=None):
        """Architecture v1.1：可选携带 layer / container 归属，供 qa_arch 按容器边界判定。
        未提供（flow/swimlane）时不在 SVG 输出任何归属属性，输出与此前字节一致。"""
        self.nodes.append(node)
        self.node_bodies.append((node, shape_svg, data_id, data_type, texts, layer, container))
        return node

    def add_layer_band(self, y, h, lid, label, note='', x=0, w=None):
        """Architecture v1.1：横向层带（layer band）→ 淡底 body + 左上标题/副标题。
        data-layer=<lid> 供 qa_arch 读取各层纵向带，校验组件落在所属层内。"""
        w = w if w is not None else self.width
        self._arch = True
        body = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="layer-band" '
                f'data-layer="{lid}" fill="{C["gray_bg"]}" opacity="0.22"/>')
        title = f'<text x="{x + 14}" y="{y + 20}" class="layer-title">{label}</text>'
        note_svg = (f'<text x="{x + 14}" y="{y + 36}" class="lane-sub">{note}</text>'
                    if note else '')
        self.background += [body, title, note_svg]
        return body

    def add_title(self, title, subtitle=None):
        """Architecture v1.1（RC2）：全局图标题块，使用此前空置的顶部预留区。

        Title 走 .gtitle（title 视觉角色，20px，visual-gate 校验 ≥16px），
        subtitle 走 .lane-sub + 内联 12px（edge_label 角色）。同构图与 IR.diagram.title
        对齐，补齐「交付级信息层级缺失」——架构图必须能回答“这到底是什么系统”。"""
        self._arch = True
        self.background.append(f'<text x="24" y="38" class="gtitle">{title}</text>')
        if subtitle:
            self.background.append(
                f'<text x="24" y="62" class="lane-sub" data-arch-sub="1" '
                f'font-size="12">{subtitle}</text>')
        return title

    def add_cross_cutting(self, cid, x, y, w, h, label, spans=(), scope=''):
        """Architecture v1.1（RC2）：真正渲染横向切治理条（cross-cutting band）。

        data-cross-cutting=<cid> + data-spans=<layer 列表> 供 qa_arch 校验
        「IR 声明 → SVG 真渲染」一致性与 spans 引用真实性。RC2 Must Fix：
        之前 IR 写了 cross_cutting 但图里消失，仍被 check_cross_cutting 放过。
        RC2.1 Should Fix：scope（人眼可见的"覆盖哪几层"）直接印在条内，杜绝
        "机器知道 spans、人眼不知道"。"""
        self._arch = True
        span_attr = ','.join(spans)
        band = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="cross-cutting" '
                f'data-cross-cutting="{cid}" data-spans="{span_attr}" '
                f'fill="{C["amber_bg"]}" opacity="0.55"/>')
        t = f'<text x="{x + 14}" y="{y + h / 2 - 2}" class="cross-title">{label}</text>'
        self.background += [band, t]
        if scope:
            st = (f'<text x="{x + 14}" y="{y + h / 2 + 16}" class="cross-title cross-scope" '
                  f'data-role="edge-label">覆盖：{scope}</text>')
            self.background.append(st)
        return band

    def add_container(self, x, y, w, h, cid, title, kind='system', sub=None):
        """Architecture v1.1：嵌套容器 / 系统边界盒（虚线）→ data-container 供归属判定。
        kind: system(虚线边界盒) | module(实线模块) | group(弱组)。"""
        dash = '5 3' if kind == 'system' else ('3 3' if kind == 'group' else None)
        attrs = f'stroke-dasharray="{dash}"' if dash else ''
        self._arch = True
        box = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="container c-{kind}" '
               f'data-container="{cid}" data-kind="{kind}" fill="{C["canvas"]}" '
               f'stroke="{C["gray"]}" stroke-width="1.2" {attrs}/>')
        t = f'<text x="{x + 12}" y="{y + 18}" class="lane-title">{title}</text>'
        st = (f'<text x="{x + 12}" y="{y + 34}" class="lane-sub">{sub}</text>'
              if sub else '')
        self.background += [box, t, st]
        return box

    def add_edge(self, pts, kind, label=None, color=None, dashed=False,
                 label_pos=None, label_font=EDGE_FONT, rid=None, frm=None, to=None,
                 path_role=None):
        """RC2.1 P0-1（Relation IR↔SVG 一致）：携带 relation 溯源属性。

        rid/frm/to 一旦提供就以 data-relation-id / data-from / data-to 写进 <path>，
        供 qa_arch 校验「IR 的每条 relation 必须真渲染、SVG 不得多画 IR 没有的关系」。
        path_role 若提供则写成 data-path-role，供泳道布局按边级路径角色选走廊。
        v1.0 Flowchart/Swimlane 不传这三个参数 → 输出字节与之前完全一致（Frozen 隔离）。"""
        self.edges.append({'pts': pts, 'kind': kind, 'label': label,
                           'label_pos': label_pos, 'label_font': label_font,
                           'color': color, 'dashed': dashed,
                           'rid': rid, 'frm': frm, 'to': to,
                           'path_role': path_role})
        return pts

    def marker(self, kind, color):
        m = f"a-{kind}"
        if m in self._markers:
            return m
        self._markers.add(m)
        self.defs += (
            f'<marker id="{m}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" '
            f'fill="{color}"/></marker>\n')
        return m

    def styles(self, extra=''):
        _arch_css = (''
                     if not self._arch else
                     (f'.layer-band{{stroke:{C["border"]};stroke-width:1}}\n'
                      f'.layer-title{{fill:{C["text"]};font-size:{TS["desc"] + 0.5}px;'
                      f'font-weight:600}}\n'
                      f'.container{{fill:none;rx:6}}\n'
                      f'.cross-cutting{{fill:{C["amber_bg"]};stroke:{C["amber"]};'
                      f'stroke-width:1;stroke-dasharray:6 3}}\n'
                      f'.cross-title{{fill:{C["amber_t"]};font-size:{TS["edge_label"]}px;'
                      f'font-weight:600}}'))
        bd, bdc = TITLE_FONT, DESC_FONT
        return f"""
.n-box{{fill:#FFFFFF;stroke:{C['border']};stroke-width:1.2}}
.n-title{{fill:{C['text']};font-size:{bd}px;font-weight:600}}
.n-desc{{fill:{C['muted']};font-size:{bdc}px}}
.n-rule{{fill:{C['gray_t']};font-size:{EDGE_FONT}px}}
.n-box.primary{{fill:{C['blue_bg']};stroke:{C['blue']}}}
.n-box.startend{{fill:{C['gray_bg']};stroke:{C['gray']}}}
.n-box.decision{{fill:{C['amber_bg']};stroke:{C['amber']}}}
.n-box.exception{{fill:{C['red_bg']};stroke:{C['red']}}}
.n-box.rule_group{{fill:#FFFFFF;stroke:{C['gray']};stroke-dasharray:4 3}}
.edge{{fill:none;stroke-width:1.6}}
.edge.control{{stroke:{C['blue']}}}
.edge.data{{stroke:{C['gray']};stroke-dasharray:5 3}}
.edge.exception{{stroke:{C['red']};stroke-dasharray:5 3}}
.edge.timeout{{stroke:{C['amber']};stroke-dasharray:5 3}}
.edge.rollback{{stroke:{C['red']};stroke-dasharray:6 3}}
.elabel{{fill:{C['muted']};font-size:{EDGE_FONT}px}}
.clabel{{fill:#FFFFFF;stroke:{C['border']}}}
.lane-head{{fill:{C['gray_bg']}}}
.lane-title{{fill:{C['text']};font-size:{TS['desc']+1}px;font-weight:600}}
.lane-sub{{fill:{C['gray_t']};font-size:{EDGE_FONT}px}}
.lane-panel{{stroke:{C['border']};stroke-width:{L_BORDER}}}
.phase{{fill:none;stroke:{C['border']}}}
.phase-title{{fill:{C['gray_t']};font-size:12px;font-weight:600}}
.phase-goal{{fill:{C['muted']};font-size:{EDGE_FONT}px}}
.gtitle{{fill:{C['text']};font-size:20px;font-weight:700}}
.refnote{{fill:{C['gray_t']};font-size:{EDGE_FONT}px;font-weight:600}}
{_arch_css}{extra}
""".strip() + "\n"

    def svg(self):
        edge_svg = []
        for e in self.edges:
            cls = e['kind']
            color = e.get('color')
            if color is None:
                color = {'control': C['blue'], 'data': C['gray'], 'exception': C['red'],
                         'timeout': C['amber'], 'rollback': C['red']}.get(cls, C['gray'])
            marker = self.marker(cls, color)
            rel_attrs = ''
            if e.get('rid'):
                rel_attrs += f' data-relation-id="{e["rid"]}"'
            if e.get('frm'):
                rel_attrs += f' data-from="{e["frm"]}"'
            if e.get('to'):
                rel_attrs += f' data-to="{e["to"]}"'
            if e.get('path_role'):
                rel_attrs += f' data-path-role="{e["path_role"]}"'
            e_svg = f'<path class="edge {cls}" data-kind="{cls}"{rel_attrs} marker-end="url(#{marker})" ' \
                    f'd="{path_d(e["pts"])}"/>'
            edge_svg.append(e_svg)
            if e.get('label'):
                lx, ly = e['label_pos'] or self._label_default(e['pts'])
                lbl = e['label']
                font = e['label_font']
                # 标签背景宽度按文字实际宽度计算并居中（而非固定 80px 左偏 3px）
                label_w = max(EDGE_LABEL_MIN_WIDTH,
                              text_width(lbl, font) + EDGE_LABEL_HORIZONTAL_PADDING)
                rect_x = lx - label_w / 2
                label_rel = (f' data-relation-id="{e["rid"]}"'
                             if e.get('rid') else '')
                edge_svg.append(
                    f'<g{label_rel}><rect data-role="edge-label"{label_rel} '
                    f'x="{rect_x:.1f}" y="{ly-EDGE_LABEL_BASELINE_OFFSET}" '
                    f'width="{label_w:.1f}" height="{EDGE_LABEL_HEIGHT}" '
                    f'fill="white" stroke="{C["border"]}" rx="3"/><text x="{lx:.0f}" y="{ly:.0f}" '
                    f'class="elabel" text-anchor="middle" font-size="{font}">'
                    f'{lbl}</text></g>')
        node_svg = []
        for (node, shape, did, dtype, texts, layer, container) in self.node_bodies:
            extra = ''
            if layer is not None:
                extra += f' data-layer="{layer}"'
            if container is not None:
                extra += f' data-container="{container}"'
            node_svg.append(
                f'<g class="node" data-id="{did}" data-type="{dtype}"{extra}>\n'
                f'{shape}\n{texts}\n</g>')
        h = self.height
        bg_svg = '\n'.join(self.background)
        ejoin = '\n'.join(edge_svg)
        njoin = '\n'.join(node_svg)
        if abs(self.offset_x) >= 0.01:
            bg_svg = self._shift_block(bg_svg, self.offset_x)
            ejoin = self._shift_block(ejoin, self.offset_x)
            njoin = self._shift_block(njoin, self.offset_x)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{h}" '
            f'viewBox="0 0 {self.width} {h}" font-family="{FONT}">\n'
            f'<rect x="0" y="0" width="{self.width}" height="{h}" fill="{C["canvas"]}"/>\n'
            f'<defs>\n{self.defs}</defs>\n'
            f'<style>\n{self.styles()}</style>\n'
            f'<g id="background">\n{bg_svg}\n</g>\n'
            f'<g id="edges">\n{ejoin}\n</g>\n'
            f'<g id="nodes">\n{njoin}\n</g>\n'
            f'</svg>\n')

    def recenter(self, margin=90):
        """把内容（节点+边+背景）相对画布水平居中，返回平移量 dx。

        以当前绝对坐标为 content bbox，算 dx 让内容中心落在画布中心；并对齐到安全边
        (X_MIN / X_MAX)。仅平移不改变相对几何 → 三份 QA 读到的仍是同一结构。"""
        xs = []
        for (node, *_args) in self.node_bodies:
            xs += [node.x, node.x + node.w]
        for e in self.edges:
            for pt in e['pts']:
                xs.append(pt[0])
        for s in self.background:
            for m in re.finditer(r'x="(-?[\d.]+)"', s):
                xs.append(float(m.group(1)))
        if not xs:
            self.offset_x = 0.0
            return 0.0
        cmin, cmax = min(xs), max(xs)
        target = self.width / 2.0
        dxx = target - (cmin + cmax) / 2.0
        dxx = max(X_MIN - cmin, min(X_MAX - cmax, dxx))
        self.offset_x = dxx
        return dxx

    # ---------- 坐标平移（recenter 用），只平移水平坐标，垂直 axis 保持 ----------
    @staticmethod
    def _f(x):
        return '%.1f' % x

    def _shift_block(self, block, dx):
        if abs(dx) < 0.01:
            return block

        def shx(m):
            return m.group(1) + self._f(float(m.group(2)) + dx) + m.group(3)

        def shx2(m):
            return 'x="' + self._f(float(m.group(1)) + dx) + m.group(2)

        def shp(m):
            out = []
            for p in m.group(2).split(' '):
                xx, yy = p.split(',')
                out.append(self._f(float(xx) + dx) + ',' + yy)
            return 'points="' + ' '.join(out) + '"'

        def shd(m):
            toks = m.group(2).split()
            out = []
            i = 0
            for t in toks:
                if t in ('M', 'L', 'm', 'l', 'Z', 'z', 'H', 'V', 'h', 'v'):
                    out.append(t)
                else:
                    out.append(self._f(float(t) + dx) if i % 2 == 0 else t)
                    i += 1
            return ' d="' + ' '.join(out) + '"'

        block = re.sub(r'(?<![cr])x="(-?[\d.]+)(")', shx2, block)
        block = re.sub(r'(cx=")(-?[\d.]+)(")', shx, block)
        block = re.sub(r'(points=")([^"]+)(")', shp, block)
        block = re.sub(r'( d=")([^"]+)(")', shd, block)
        return block

    def _label_default(self, pts):
        """RC4-lite P0-B：找最长可用线段，在其几何中点放 label 并垂直/水平偏移。

        旧实现 `pts[len(pts)//2]` 对两点直线取到 end 端点 → label 落到终点旁，压进
        目标图框（NEG-01「无异常」「是」真实命中）。改为最长线段的中点，避开节点。"""
        best_i, best_len = -1, -1.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]; x2, y2 = pts[i + 1]
            L = abs(x2 - x1) + abs(y2 - y1)
            if L > best_len:
                best_len, best_i = L, i
        if best_i < 0:
            return (pts[0][0], pts[0][1] - 6)
        x1, y1 = pts[best_i]; x2, y2 = pts[best_i + 1]
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        if abs(x2 - x1) >= abs(y2 - y1):      # 水平段 → 上方偏移
            return (mx, my - 12)
        return (mx + 14, my)                  # 垂直段 → 右侧偏移

    def write(self, path):
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.svg())
        return path


# ---------- shape builders ----------
def rect_shape(node, cls=''):
    return f'<rect x="{node.x}" y="{node.y}" width="{node.w}" height="{node.h}" ' \
           f'rx="8" class="n-box {cls}"/>'


def capsule_shape(node, cls=''):
    return f'<rect x="{node.x}" y="{node.y}" width="{node.w}" height="{node.h}" ' \
           f'rx="{node.h/2}" class="n-box {cls}"/>'


def diamond_shape(node):
    x, y, w, h = node.x, node.y, node.w, node.h
    pts = f"{x+w/2},{y} {x+w},{y+h/2} {x+w/2},{y+h} {x},{y+h/2}"
    return f'<polygon points="{pts}" class="n-box decision"/>'


def circle_shape(node, r=None, cls=''):
    r = r if r is not None else node.h / 2
    return f'<circle cx="{node.cx}" cy="{node.cy}" r="{r}" class="n-box {cls}"/>'


def node_texts(node, title, desc=None, title_font=TITLE_FONT, desc_font=DESC_FONT,
               title_cls='n-title', lines_desc=None):
    """Emit a vertically and horizontally centered text group.

    Treat the title plus all description/rule lines as one group.  Calculating
    the total height prevents multi-line cards from becoming top-heavy, while
    ``dominant-baseline=middle`` keeps the SVG baseline behavior explicit.
    """
    lines = [(title, title_font, title_cls)]
    if desc:
        lines.append((desc, desc_font, 'n-desc'))
    else:
        lines.extend((ln, desc_font, 'n-rule') for ln in (lines_desc or []))

    gap = 2
    total_h = sum(font for _, font, _ in lines) + gap * max(0, len(lines) - 1)
    top = node.cy - total_h / 2
    out = []
    for text, font, cls in lines:
        y = top + font / 2
        out.append(f'<text x="{node.cx:.0f}" y="{y:.1f}" class="{cls}" '
                   f'text-anchor="middle" dominant-baseline="middle" '
                   f'font-size="{font}">{text}</text>')
        top += font + gap
    return '\n'.join(out)


def _surface_width(surface, _surfaces=None):
    """RC4.1 P0-2：surface 名 → 契约宽度。未知/缺失 surface 必须 Hard-Fail。

    这是 fail-fast 的唯一解析点，禁止 `.get(surface, 1240)` 静默 fallback——
    否则 typo（proposla/reedme）反而会退回「更宽、更容易过 Gate」的 1240。"""
    surfaces = _surfaces or CONTRACT['visual_gate']['surfaces']
    if not surface or not str(surface).strip():
        raise ValueError(
            f"[surface-gate] missing/empty target_surface {surface!r} — must be one of "
            f"{sorted(surfaces)} (fail-fast, no 1240 fallback)")
    if surface not in surfaces:
        raise ValueError(
            f"[surface-gate] unknown target_surface {surface!r} — must be one of "
            f"{sorted(surfaces)} (fail-fast, no 1240 fallback)")
    return surfaces[surface]


def render_svg_to_png(svg_path, png_path, width=None, target_surface=None):
    """渲染 PNG 前先过 role-aware Visual Gate；文字或声明的二维展示框不满足 → 抛错。

    这是全 Skill 唯一产 PNG 的入口：Golden / Sample / Negative / Unseen 一律走这里，
    禁止直接用裸 rsvg-convert 旁路质量门。

    RC4.1 Surface Gate Wiring：
    * 显式传 `width` → 仅手工/测试 override（记录为 override，不走契约）。
    * 否则必须传 `target_surface`，经契约 fail-fast 解析真实展示位宽度及可选高度框。
    * 两者都缺 → 抛错（不再静默退回 1240，杜绝"强制过宽再缩小"的旁路）。"""
    import render_svg as RG
    origin = None
    max_height = None
    if width is None:
        if target_surface is None:
            raise ValueError(
                "[surface-gate] render_svg_to_png requires target_surface OR explicit width; "
                "a bare default 1240 is not allowed (would bypass the real display size)")
        spec = RG.surface_spec(target_surface)
        width = spec['width']
        max_height = spec['max_height']
        origin = f'surface:{target_surface}'
    else:
        origin = 'explicit-width-override'
    ok, rep = RG.check_readability(svg_path, width, max_height=max_height)
    if not ok:
        raise RuntimeError(
            f"visual gate FAIL @ {svg_path}: {rep['fail_reason']} "
            f"(target {origin} width {width}px unreadable for some "
            f"text role; use a wider surface, split the diagram, or reduce content)")
    rsvg = shutil.which('rsvg-convert')
    if not rsvg:
        raise RuntimeError('rsvg-convert not found')
    subprocess.run([rsvg, '-b', 'white', '-w', str(width), svg_path, '-o', png_path],
                   check=True, capture_output=True)
    return png_path


def render_from_ir(svg_path, png_path, ir_path):
    """RC4.1 P0-1：IR 是 target_surface 唯一真源。

    读取 IR.diagram.target_surface → 契约 surfaces/二维框 → Visual Gate → 渲染。
    Builder 禁止再自行硬编码 target_surface；surface 只能来自 IR 一处，杜绝
    "Builder 与 IR 各维护一份字符串再漂移"。"""
    try:
        import yaml
    except ImportError:
        raise RuntimeError('[surface-gate] pyyaml required for render_from_ir')
    with open(ir_path, encoding='utf-8') as f:
        ir = yaml.safe_load(f)
    surface = (ir or {}).get('diagram', {}).get('target_surface')
    if not surface:
        raise ValueError(
            f"[surface-gate] IR {ir_path} has no diagram.target_surface — cannot pick the "
            f"real display width (fail-fast, no 1240 fallback)")
    return render_svg_to_png(svg_path, png_path, target_surface=surface)
