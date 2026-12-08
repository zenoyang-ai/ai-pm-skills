#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_arch.py — Architecture v1.1 (RC2) benchmark（2 golden + 2 negative(+before) + 3 unseen）。

产出 assets/architecture/… 下的 SVG + PNG + IR（diagram.type: architecture）。
IR 走 references/semantic-ir.md §6；专属 QA 走 scripts/qa_arch.py；几何 / 可读性
由 qa_geometry + surface gate 兜底。

RC2 要点（相对 v1.1 RC1）：
  P0-1  Presentation：全局图标题/副标题进 IR(diagram.title/subtitle) 并真渲染到顶部预留区；
          cross-cutting 治理条真实渲染到底部（data-cross-cutting + data-spans）。
  P0-2  Information grammar：diagram.architecture_mode = product_capability | system_ai；
          Product 走 hierarchy/少箭头（领域预算 ≤ max_relation_total_product），
          System/AI 才突出 Agent→Tool→Data 调用链。
  P0-3  Routing：同层走顶部法向、跨层 top/bottom 竖直法向进出、left/right 水平法向；
          函数向进出短棒 ≥ anchor_stub，杜绝"沿节点边走切线蹭进去"。
  P0-4  Benchmark 多样性：G01=product_capability/nested、G02=system_boundary、
          Unseen 覆盖 layered；Surface 分散到 prd1100/deck1100/proposal1200。
          设计画布宽 1200（≠ canvas 1400）→ 三档 target 均可读。

自校验运行：
  - 对每个「应通过」成品跑 qa_arch + qa_geometry（期望 0）；
  - 对 negative 的 before 反例跑 qa_arch（期望非 0 = 否例对角线被拦）。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
import svgkit as S
from diagram_contract import CONTRACT

OUT = os.path.join(SCRIPTS, 'assets', 'architecture')
ARCHW = CONTRACT['architecture']['design_width']          # 1200：三档 target 均可读
BAND_H = 140
BAND_GAP = 130                                            # 带隙容纳多条水平轨
BAND_TOP = 90                                             # 顶部预留：全局标题+副标题
ANCHOR_STUB = CONTRACT['architecture']['anchor_stub']      # 法向进出短棒
CC = CONTRACT['architecture']['crosscut_band']            # 治理条高度/间距/留白

NW, NH = 180, 56
COL = [240, 520, 800, 1080]   # 4 列位 x 中心（节点界 150..1170，双 30px 安全边）
LANES = [80, 380, 660, 940, 1180]  # 纵向空列道，避开 COL±90 与预留区

DEFAULT_SURFACE = 'proposal'


class ArchDoc:
    """小容器：承载 Diagram + 组件索引 + 层带 + 容器，便于路由、归属与 QA。"""

    def __init__(self, surface=DEFAULT_SURFACE):
        self.d = S.Diagram(width=ARCHW)
        self.surface = surface
        self.nodes = {}          # comp_id -> Node
        self.nd_layer = {}       # comp_id -> lid
        self.layer_band = {}     # lid -> {'y0','y1'}
        self.layer_order = []    # lid 插入顺序（= 从上到下）
        self._layer_label = {}   # lid -> label（cross-cutting scope 显示用）
        self._nband = 0
        self._ent_n = {}         # to_id -> 目标已接入次数（法向端口轮换）
        self._used_side = {}     # (to_id, from_above) -> 该目标已用法向入口数（轮换避开共线）
        self._out_n = {}         # (from_id, down) -> 源在某一方向的出边次数（扇出端口轮换）
        self.HB = []             # (y, x0, x1) 已布水平段（平行避碰）
        self.VB = []             # (x, y0, y1) 已布纵向段（平行避碰）
        self._gxc = None         # 纵向 gutter 列缓存

    STUB_MIN = 30               # 法向进出短棒最小长度（契约 anchor_stub）

    def _band_y(self):
        return BAND_TOP + self._nband * (BAND_H + BAND_GAP)

    def add_layer(self, lid, label, note):
        y0 = self._band_y()
        self.d.add_layer_band(y0, BAND_H, lid, label, note, x=0, w=self.d.width)
        self.layer_band[lid] = {'y0': y0, 'y1': y0 + BAND_H}
        self.layer_order.append(lid)
        self._layer_label[lid] = label
        self._nband += 1
        return y0

    def add_comp(self, lid, col_i, comp_id, title, kind, desc, importance='secondary',
                 container=None):
        cx = COL[col_i]
        y0 = self.layer_band[lid]['y0']
        nd = S.Node(cx - NW / 2, y0 + (BAND_H - NH) / 2, NW, NH)
        cls = 'rule_group' if kind == 'data' else ('primary' if importance == 'primary' else '')
        self.d.add_node(nd, S.rect_shape(nd, cls), comp_id, kind,
                        S.node_texts(nd, title, desc), layer=lid, container=container)
        self.nodes[comp_id] = nd
        self.nd_layer[comp_id] = lid
        return nd

    def add_container(self, cid, kind, title, sub=None, bbox=None, ids=None, pad=16):
        if bbox is None:
            xs, ys = [], []
            for cid_ in ids or []:
                n = self.nodes[cid_]
                xs += [n.x, n.x + n.w]
                ys += [n.y, n.y + n.h]
            if not xs:
                bbox = (0, 0, 1, 1)
            else:
                bx, by, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
                bbox = (bx - pad, by - pad, (bx1 - bx) + 2 * pad, (by1 - by) + 2 * pad)
        bx, by, bw, bh = bbox
        reserve = 34 if sub else 22
        self.d.add_container(bx, by - reserve, bw, bh + reserve, cid, title, kind, sub)
        return (bx, by - reserve, bw, bh + reserve)

    # ---- 路由（RC2 P0-C：法向进出 + 同层顶部法向 + 扇入端口轮换）----
    # ---------- RC2 P0-C：段级预留的架构正交路由 ----------
    TRACK = 16                     # 水平轨道间距（≥ near_overlap_gap，平行线不贴脸）
    STUB = ANCHOR_STUB             # 法向进出短棒（契约 anchor_stub=30）

    def _band_of(self, nd):
        for lid, bd in self.layer_band.items():
            if bd['y0'] - 0.5 <= nd.cy <= bd['y1'] + 0.5:
                return lid
        return None

    def _gutter_xs(self):
        """纵向走线列：节点之间的空隙 / 左右边距，步进 22px（平行线 ≥16 安全）。"""
        if self._gxc is not None:
            return self._gxc
        xr = sorted((n.x, n.x + n.w) for n in self.nodes.values())
        free, pos = [], 0
        for x0, x1 in xr:
            if x0 > pos:
                free.append((pos, x0))
            pos = max(pos, x1)
        if pos < self.d.width:
            free.append((pos, self.d.width))
        xs = []
        for a, b in free:
            t = a + 16
            while t < b - 10:
                xs.append(round(t, 1))
                t += 22
        self._gxc = xs
        return xs

    def _h_free(self, lo, hi, x0, x1):
        """在 [lo,hi] 内为 x-range [x0,x1] 挑一条空闲水平线，从 hi 往下扫并登记。"""
        lo, hi = min(lo, hi), max(lo, hi)
        if hi - lo < 2:
            hi = lo + 2
        y = hi
        while y >= lo:
            clash = any(abs(h[0] - y) < self.TRACK and not (x1 <= h[1] or x0 >= h[2])
                        for h in self.HB)
            if not clash:
                self.HB.append((round(y, 1), min(x0, x1), max(x0, x1)))
                return round(y, 1)
            y -= self.TRACK
        y = hi
        self.HB.append((round(y, 1), min(x0, x1), max(x0, x1)))
        return round(y, 1)

    def _v_near(self, xPref, y0, y1, xmin=None, xmax=None):
        """挑一条空闲纵向走线，优先靠近 xPref（可选裁剪到 [xmin,xmax]），登记 [min,max]。"""
        lo, hi = min(y0, y1), max(y0, y1)
        for gx in sorted(self._gutter_xs(), key=lambda g: abs(g - xPref)):
            if xmin is not None and gx < xmin:
                continue
            if xmax is not None and gx > xmax:
                continue
            clash = any(abs(v[0] - gx) < self.TRACK and not (hi <= v[1] or lo >= v[2])
                        for v in self.VB)
            if not clash:
                self.VB.append((gx, round(lo, 1), round(hi, 1)))
                return gx
        # 主循环全部冲突（稀）：退回全列扫描，仍优先无冲突者，避免"6px 贴脸"。
        cands = [g for g in self._gutter_xs() if (xmin is None or g >= xmin)
                 and (xmax is None or g <= xmax)]
        if not cands:
            cands = self._gutter_xs()
        best = None
        for g in sorted(cands, key=lambda g: abs(g - xPref)):
            clash = any(abs(v[0] - g) < self.TRACK and not (hi <= v[1] or lo >= v[2])
                        for v in self.VB)
            if not clash:
                best = g
                break
        if best is None:
            # 真·全冲突：取与最近占用列保持 ≥TRACK 的偏移列，仍登记，避免平行贴脸
            best = xPref if (xmin is None or xPref >= xmin) and (xmax is None or xPref <= xmax) \
                else cands[0]
            occupied = [v[0] for v in self.VB if not (hi <= v[1] or lo >= v[2])]
            for d in (self.TRACK, -self.TRACK, 2 * self.TRACK, -2 * self.TRACK):
                if not any(abs(o - (best + d)) < self.TRACK for o in occupied):
                    best = best + d
                    break
        gx = best
        self.VB.append((gx, round(lo, 1), round(hi, 1)))
        return gx

    def _egress(self, frm, down, a):
        pool = ['bottom', 'right', 'left'] if down else ['top', 'right', 'left']
        k = self._out_n.get((frm, down), 0)
        self._out_n[(frm, down)] = k + 1
        s = pool[k % 3]
        return ({'bottom': ((a.cx, a.y + a.h), (0, 1)),
                 'top': ((a.cx, a.y), (0, -1)),
                 'right': ((a.x + a.w, a.cy), (1, 0)),
                 'left': ((a.x, a.cy), (-1, 0))})[s]

    def _ingress(self, to, from_above, b):
        pool = ['top', 'left', 'right'] if from_above else ['bottom', 'left', 'right']
        k = self._used_side.get((to, from_above), 0)
        self._used_side[(to, from_above)] = k + 1
        s = pool[k % 3]
        return ({'top': ((b.cx, b.y), (0, -1)),
                 'bottom': ((b.cx, b.y + b.h), (0, 1)),
                 'left': ((b.x, b.cy), (-1, 0)),
                 'right': ((b.x + b.w, b.cy), (1, 0))})[s]

    def _same_layer(self, a, b, frm, to):
        cy = a.cy
        if a.cx < b.cx:
            p0, p1 = (a.x + a.w, cy), (b.x, cy)
        else:
            p0, p1 = (a.x, cy), (b.x + b.w, cy)
        x0, x1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        if not any(abs(h[0] - cy) < self.TRACK and not (x1 <= h[1] or x0 >= h[2])
                   for h in self.HB):
            self.HB.append((cy, x0, x1))
            return [p0, p1]
        # 直连被占：带内台阶，但首/末段始终沿锚点法向（RC2 P0-C）。
        # left-ward 场景（a 在 b 之右）同理，法向首/末段保留。
        band = self.layer_band[self._band_of(a)]
        hy = self._h_free(band['y0'] + 2, band['y1'] - 2, x0 - self.STUB, x1 + self.STUB)
        sx = p0[0] + (1 if p0[0] <= p1[0] else -1) * self.STUB   # 源 stub 外扩列
        tx = p1[0] + (-1 if p0[0] <= p1[0] else 1) * self.STUB   # 目标 stub 外扩列
        self.HB.append((cy, min(p0[0], sx), max(p0[0], sx)))     # 源法向短棒
        self.HB.append((cy, min(tx, p1[0]), max(tx, p1[0])))     # 目标法向短棒
        self.HB.append((hy, min(sx, tx), max(sx, tx)))
        self.VB.append((sx, round(min(cy, hy), 1), round(max(cy, hy), 1)))
        self.VB.append((tx, round(min(cy, hy), 1), round(max(cy, hy), 1)))
        return [p0, (sx, cy), (sx, hy), (tx, hy), (tx, cy), p1]

    def _cross(self, frm, to, a, b, ia, ib, down):
        p0, d0 = self._egress(frm, down, a)
        p1, d1 = self._ingress(to, down, b)
        bandA = self.layer_band[self.layer_order[ia]]
        bandB = self.layer_band[self.layer_order[ib]]
        e0 = (p1[0] + d1[0] * self.STUB, p1[1] + d1[1] * self.STUB)

        # ---- 源端口 + 下降空列 ----
        if d0 == (1, 0):
            xPref, xmin = a.x + a.w + 40, a.x + a.w + self.STUB + 4
        elif d0 == (-1, 0):
            xPref, xmax = a.x - 40, a.x - self.STUB - 4
        else:
            xPref = a.cx
        v_lo = a.y + a.h
        v_hi = max(e0[1], v_lo + 20)
        kw = {}
        if d0 == (1, 0):
            kw['xmin'] = xmin
        elif d0 == (-1, 0):
            kw['xmax'] = xmax
        vx = self._v_near(xPref, min(v_lo, v_hi), max(v_lo, v_hi), **kw)

        if d0 == (0, 1):                       # bottom 出射：节点下方横移
            hy = self._h_free(a.y + a.h + self.STUB_MIN, bandA['y1'] - 2, a.cx, vx)
            src = [p0, (a.cx, hy), (vx, hy)]
            self.VB.append((a.cx, round(a.y + a.h, 1), round(hy, 1)))
        elif d0 == (0, -1):                    # top 出射（up 边）：节点上方横移
            hy = self._h_free(bandA['y0'] - 2, a.y - self.STUB_MIN, a.cx, vx)
            src = [p0, (a.cx, hy), (vx, hy)]
            self.VB.append((a.cx, round(hy, 1), round(a.y, 1)))
        else:                                  # right/left 出射：横向法向直出列
            src = [p0, (vx, p0[1])]
            self.HB.append((p0[1], min(p0[0], vx), max(p0[0], vx)))

        # ---- 目标端口 ----
        tcx = p1[0]
        if d1 == (0, -1):                      # top 接入：上方带隙横移后竖直入顶
            hy = self._h_free(bandB['y0'] - 128, bandB['y0'] - 6, min(vx, tcx), max(vx, tcx))
            tgt = [(vx, hy), (tcx, hy), (tcx, e0[1]), p1]
            self.VB.append((tcx, round(hy, 1), round(e0[1], 1)))
        elif d1 == (0, 1):                     # bottom 接入（up 边）：下方带隙横移
            hy = self._h_free(bandB['y1'] + 6, bandB['y1'] + 128, min(vx, tcx), max(vx, tcx))
            tgt = [(vx, hy), (tcx, hy), (tcx, e0[1]), p1]
            self.VB.append((tcx, round(e0[1], 1), round(hy, 1)))
        else:                                  # left/right 接入：法向水平短棒收尾，向外选空闲竖列避碰 (RC2 P0-C)
            sign = d1[0]                # -1=left、+1=right
            lo_desc, hi_desc = min(p1[1], bandB['y0']), max(p1[1], bandB['y0'])
            tnx = p1[0] + sign * self.STUB
            k = 0
            while any(abs(v[0] - tnx) < self.TRACK and
                      not (hi_desc <= v[1] or lo_desc >= v[2]) for v in self.VB):
                k += 1
                tnx = p1[0] + sign * (self.STUB + k * self.TRACK)
            hy = self._h_free(bandB['y0'] - 128, bandB['y0'] - 6, min(vx, tnx), max(vx, tnx))
            tgt = [(vx, hy), (tnx, hy), (tnx, p1[1]), p1]
            self.VB.append((tnx, round(min(hy, p1[1]), 1), round(max(hy, p1[1]), 1)))

        y_s = src[-1][1]
        y_t = tgt[0][1]
        self.VB.append((vx, round(min(y_s, y_t), 1), round(max(y_s, y_t), 1)))
        return src + tgt

    def _route(self, frm, to, la, lb):
        a, b = self.nodes[frm], self.nodes[to]
        if la == lb:
            return self._same_layer(a, b, frm, to)
        order = self.layer_order
        ia, ib = order.index(la), order.index(lb)
        return self._cross(frm, to, a, b, ia, ib, ia < ib)

    def _label_place(self, pts):
        """节点感知的边标签定位：在避开所有节点 bbox 的线段里挑最长者放中点。"""
        boxes = [(n.x, n.y, n.x + n.w, n.y + n.h) for n in self.nodes.values()]
        best, bestlen = None, -1.0
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            L = abs(x2 - x1) + abs(y2 - y1)
            if L < 56:
                continue
            if abs(x2 - x1) >= abs(y2 - y1):      # 水平段 → 上方偏移
                mx, my = (x1 + x2) / 2.0, min(y1, y2) - 12
            else:                                  # 垂直段 → 右侧偏移
                mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0 + 14
            hw, hh = 40, 12                        # 标签 bbox 保守半宽/半高
            lx0, lx1, ly0, ly1 = mx - hw, mx + hw, my - hh, my + hh
            safe = not any(not (lx0 >= X2 or lx1 <= X1 or ly0 >= Y2 or ly1 <= Y1)
                           for X1, Y1, X2, Y2 in boxes)
            if safe and L > bestlen:
                bestlen, best = L, (round(mx, 1), round(my, 1))
        return best

    def rel(self, frm, to, kind='control', label='', direction='forward',
            ttype='control', cross_layer=False):
        la, lb = self.nd_layer[frm], self.nd_layer[to]
        pts = self._route(frm, to, la, lb)
        pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
        self.d.add_edge(pts, kind, label=label, label_font=11.5,
                        label_pos=self._label_place(pts) if label else None,
                        rid=f'r_{frm}__{to}', frm=frm, to=to)

    def add_cross_cutting(self, cid, label, spans, y):
        """RC2 P0-A：底部横向治理条（真实渲染到 SVG）。data-cross-cutting + data-spans。
        RC2.1 Should Fix：把 spans 覆盖的层标签（人眼可见）也印进条内。"""
        x0 = CC['x_pad']
        labels = [self._layer_label[s] for s in spans if s in self._layer_label]
        scope = ' / '.join(labels)
        self.d.add_cross_cutting(cid, x0, y, self.d.width - 2 * x0, CC['height'],
                                 '治理 · ' + label, spans, scope)

    def write(self, name, ir):
        base = os.path.join(OUT, name)
        self.d.add_title(ir['diagram'].get('title', ''), ir['diagram'].get('subtitle'))
        # cross-cutting 治理条：放在最后一层带下方
        cc_items = ir.get('cross_cutting', {}).get('items', [])
        y_cc = BAND_TOP + len(self.layer_band) * (BAND_H + BAND_GAP) - BAND_GAP + CC['gap']
        for it in cc_items:
            self.add_cross_cutting(it['id'], it.get('label', ''), it.get('spans', []), y_cc)
            y_cc += CC['height'] + CC['gap']
        top_cc = BAND_TOP + len(self.layer_band) * (BAND_H + BAND_GAP) - BAND_GAP
        bottom = (y_cc if cc_items else top_cc) + 40
        self.d.height = bottom
        self.d.write(base + '.svg')
        with open(base + '.ir.yaml', 'w', encoding='utf-8') as f:
            import yaml
            yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
        S.render_from_ir(base + '.svg', base + '.png', base + '.ir.yaml')
        return base


def _ir(title, subtitle, purpose, style, mode, surface, layer_order, layers,
        components, relations, containers=None, cross_cutting=None):
    diagram = {'type': 'architecture', 'style': style,
               'architecture_mode': mode,
               'layer_order': layer_order,
               'target_surface': surface,
               'title': title, 'subtitle': subtitle,
               'purpose': purpose, 'audience': '产品 / 研发 / 架构评审'}
    ir = {'diagram': diagram, 'layers': layers, 'components': components,
          'relations': relations}
    if containers:
        ir['containers'] = containers
    if cross_cutting:
        ir['cross_cutting'] = cross_cutting
    return ir


L = lambda lid, label, note: {'id': lid, 'label': label, 'note': note}
C = lambda cid, title, kind='service', lay=None, container=None, \
         resp='', imp='secondary': {'id': cid, 'title': title, 'kind': kind,
                                    'layer': lay, 'container': container,
                                    'responsibility': resp, 'importance': imp}
# RLS 元组： (from, to, kind, label, direction) ；cross/justification 用关键字
R = lambda f, t, kind='call', label='', direction='forward', ttype='control', \
        cross=False: {'from': f, 'to': t, 'kind': kind, 'label': label,
                      'direction': direction, 'type': ttype,
                      **(({'cross_layer': True} if cross else {}))}


def _comps(comps, lay_by, container_by):
    return [C(cid, c['title'], c.get('kind', 'service'), lay_by.get(cid),
              container_by.get(cid), c.get('resp', ''), c.get('imp', 'secondary'))
            for cid in comps]


def _rels(RLS):
    return [R(r[0], r[1], kind=r[2] if len(r) > 2 else 'call',
              label=r[3] if len(r) > 3 else '',
              direction=r[4] if len(r) > 4 else ('sideways' if False else 'forward'),
              cross=r[5] if len(r) > 5 else False) for r in RLS]


# ============================================================ GOLDEN 1
# Product Capability Architecture（P0-2）：层级/分组/容器优先、箭头 ≤8、nested 风格。
def build_g01_product():
    surf = 'proposal'
    doc = ArchDoc(surf)
    for lid, label, note in [
        ('l_ux', '用户与入口', 'Web · 运营后台'),
        ('l_cap', '产品能力层', '经营 · 库存 · 价格'),
        ('l_agent', 'Agent 能力', '智能助手 · 知识'),
        ('l_svc', '业务服务层', '规则 · 账户'),
        ('l_data', '数据底座', '业务库 · 向量库'),
    ]:
        doc.add_layer(lid, label, note)
    doc.add_comp('l_ux', 0, 'n_web', '用户端', 'ui', 'C 端浏览')
    doc.add_comp('l_ux', 3, 'n_ops', '运营后台', 'ui', '配置与运营')
    doc.add_comp('l_cap', 0, 'n_core', '商品经营', 'service', '商品与订单', container='c_platform')
    doc.add_comp('l_cap', 1, 'n_inv', '库存管理', 'service', '库存与调拨', container='c_platform')
    doc.add_comp('l_cap', 2, 'n_price', '价格中心', 'service', '定价与优惠', container='c_platform')
    doc.add_comp('l_agent', 1, 'n_agent', '智能运营助手', 'agent', '任务编排与决策',
                 importance='primary', container='c_platform')
    doc.add_comp('l_agent', 2, 'n_rag', '知识 / RAG', 'tool', '语义检索', container='c_platform')
    doc.add_comp('l_svc', 0, 'n_rule', '规则引擎', 'rule', '确定性规则')
    doc.add_comp('l_svc', 2, 'n_member', '会员与账户', 'service', '账户与权益')
    doc.add_comp('l_data', 0, 'n_db', '业务数据库', 'data', '结构化数据', container='c_storage')
    doc.add_comp('l_data', 1, 'n_vector', '向量库', 'data', '语义检索', container='c_storage')
    doc.add_comp('l_data', 2, 'n_audit', '日志与审计', 'data', '操作留痕', container='c_storage')
    # 产品平台系统边界（跨 l_cap / l_agent）→ nested 视觉；数据底座为 module 容器
    doc.add_container('c_platform', 'system', '电商产品平台', '',
                      ids=['n_core', 'n_inv', 'n_price', 'n_agent', 'n_rag'])
    doc.add_container('c_storage', 'module', '数据底座', '', ids=['n_db', 'n_vector', 'n_audit'])

    # 箭头稀疏（≤8），表达"模块包含/主要流向"，不画成满屏依赖图；跨层数据访问显式声明
    RLS = [
        ('n_web', 'n_core', 'control', '', 'forward'),      # 用户→经营
        ('n_ops', 'n_agent', 'control', '', 'forward'),     # 运营→助手
        ('n_agent', 'n_rag', 'data', '检索', 'sideways'),   # 同层
        ('n_agent', 'n_rule', 'control', '', 'forward'),
        ('n_rag', 'n_vector', 'data', '写入', 'forward'),
        ('n_core', 'n_db', 'data', '读写', 'forward', True),    # 跨3层 → 显式豁免
        ('n_inv', 'n_db', 'data', '读写', 'forward', True),
        ('n_price', 'n_db', 'data', '读写', 'forward', True),
    ]
    for r in RLS:
        doc.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4],
                cross_layer=(r[5] if len(r) > 5 else False))

    layers = [L(*x) for x in [
        ('l_ux', '用户与入口', 'Web · 运营后台'),
        ('l_cap', '产品能力层', '经营 · 库存 · 价格'),
        ('l_agent', 'Agent 能力', '智能助手 · 知识'),
        ('l_svc', '业务服务层', '规则 · 账户'),
        ('l_data', '数据底座', '业务库 · 向量库')]]
    comps = [
        C('n_web', '用户端', 'ui', 'l_ux', resp='C 端浏览'),
        C('n_ops', '运营后台', 'ui', 'l_ux', resp='配置与运营'),
        C('n_core', '商品经营', 'service', 'l_cap', container='c_platform', resp='商品与订单'),
        C('n_inv', '库存管理', 'service', 'l_cap', container='c_platform', resp='库存与调拨'),
        C('n_price', '价格中心', 'service', 'l_cap', container='c_platform', resp='定价与优惠'),
        C('n_agent', '智能运营助手', 'agent', 'l_agent', container='c_platform',
          resp='任务编排与决策', imp='primary'),
        C('n_rag', '知识 / RAG', 'tool', 'l_agent', container='c_platform', resp='语义检索'),
        C('n_rule', '规则引擎', 'rule', 'l_svc', resp='确定性规则'),
        C('n_member', '会员与账户', 'service', 'l_svc', resp='账户与权益'),
        C('n_db', '业务数据库', 'data', 'l_data', container='c_storage', resp='结构化数据'),
        C('n_vector', '向量库', 'data', 'l_data', container='c_storage', resp='语义检索'),
        C('n_audit', '日志与审计', 'data', 'l_data', container='c_storage', resp='操作留痕'),
    ]
    rels = _rels(RLS)
    containers = [{'id': 'c_platform', 'kind': 'system', 'title': '电商产品平台', 'parent': None},
                  {'id': 'c_storage', 'kind': 'module', 'title': '数据底座', 'parent': None}]
    cc = {'items': [
        {'id': 'cc_sec', 'label': '安全 · 权限 · 审计', 'kind': 'governance',
         'spans': ['l_ux', 'l_cap', 'l_data']},
        {'id': 'cc_obs', 'label': '可观测 · 日志 · 计量', 'kind': 'observability',
         'spans': ['l_ux', 'l_svc']}]}
    ir = _ir('电商产品能力架构', '平台能力模块、Agent 与数据底座的产品构成',
             '认识产品的模块组成与主要调用流向', 'nested', 'product_capability',
             surf, [l['id'] for l in layers], layers, comps, rels, containers, cc)
    doc.write('arch_g01_product', ir)


# ============================================================ GOLDEN 2
# AI / System Architecture（system_boundary）：Agent→Tool→Data 调用链。
# RC2.1 P0-4：deck 改为 16:9 目标盒（1100 宽 → 高 ≤660）。G02 为 5 层纵贯（≥1400 设计高），
# 缩放后无法放进 16:9 PPT，故改用 proposal（允许长文档）。genuine deck 16:9 需横向 SPLIT，
# 属视觉盲审后的专门重构，不在 RC2.1 内做。
def build_g02_agent():
    surf = 'proposal'
    doc = ArchDoc(surf)
    for lid, label, note in [
        ('l_ch', '接入与渠道', 'Web · App · IM'),
        ('l_agent', 'Agent 编排层', 'Orchestrator · 记忆 · 策略'),
        ('l_tool', '工具能力层', 'RAG · SQL · 工单'),
        ('l_model', '模型与规则', 'LLM · Guardrail'),
        ('l_data', '数据与外部系统', '向量库 · 业务DB · 外部系统'),
    ]:
        doc.add_layer(lid, label, note)
    doc.add_comp('l_ch', 0, 'n_web', '网页入口', 'ui', '在线客服')
    doc.add_comp('l_ch', 3, 'n_im', 'IM 入口', 'ui', '聊天渠道')
    doc.add_comp('l_agent', 0, 'n_mem', '记忆模块', 'tool', '会话与记忆', container='c_sys')
    doc.add_comp('l_agent', 1, 'n_orch', 'Orchestrator', 'agent', '规划与调度',
                 importance='primary', container='c_sys')
    doc.add_comp('l_agent', 2, 'n_policy', '决策策略', 'rule', '路由与合规', container='c_sys')
    doc.add_comp('l_tool', 0, 'n_rag', 'RAG 工具', 'tool', '检索增强', container='c_sys')
    doc.add_comp('l_tool', 1, 'n_sql', 'SQL 查询工具', 'tool', '结构化访问', container='c_sys')
    doc.add_comp('l_tool', 2, 'n_ticket', '工单工具', 'tool', '创建工单', container='c_sys')
    doc.add_comp('l_model', 0, 'n_llm', 'LLM 服务', 'service', '生成与理解')
    doc.add_comp('l_model', 2, 'n_guard', 'Guardrail', 'rule', '输出校验')
    doc.add_comp('l_data', 0, 'n_vector', '向量库', 'data', '知识检索')
    doc.add_comp('l_data', 1, 'n_db', '业务数据库', 'data', '工单与订单')
    doc.add_comp('l_data', 2, 'n_tiksys', '外部工单系统', 'service', '售后通道')
    doc.add_container('c_sys', 'system', '客服智能体系统', '',
                      ids=['n_orch', 'n_mem', 'n_policy', 'n_rag', 'n_sql', 'n_ticket'])

    RLS = [
        ('n_web', 'n_orch', 'control', '', 'forward'), ('n_im', 'n_orch', 'control', '', 'forward'),
        ('n_orch', 'n_mem', 'data', '读写', 'sideways'),
        ('n_orch', 'n_rag', 'control', '', 'forward'), ('n_orch', 'n_sql', 'control', '', 'forward'),
        ('n_orch', 'n_ticket', 'control', '', 'forward'),
        ('n_mem', 'n_llm', 'data', '读取', 'forward'),
        ('n_rag', 'n_vector', 'data', '检索', 'forward'), ('n_rag', 'n_llm', 'data', '调用', 'forward'),
        ('n_sql', 'n_db', 'data', '查询', 'forward'),
        ('n_ticket', 'n_tiksys', 'data', '提交', 'forward'),
        ('n_policy', 'n_guard', 'data', '规则', 'forward'), ('n_guard', 'n_db', 'data', '读取', 'forward'),
    ]
    for r in RLS:
        doc.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4])

    layers = [L(*x) for x in [
        ('l_ch', '接入与渠道', 'Web · App · IM'),
        ('l_agent', 'Agent 编排层', 'Orchestrator · 记忆 · 策略'),
        ('l_tool', '工具能力层', 'RAG · SQL · 工单'),
        ('l_model', '模型与规则', 'LLM · Guardrail'),
        ('l_data', '数据与外部系统', '向量库 · 业务DB · 外部系统')]]
    comps = [
        C('n_web', '网页入口', 'ui', 'l_ch', resp='在线客服'),
        C('n_im', 'IM 入口', 'ui', 'l_ch', resp='聊天渠道'),
        C('n_mem', '记忆模块', 'tool', 'l_agent', container='c_sys', resp='会话与记忆'),
        C('n_orch', 'Orchestrator', 'agent', 'l_agent', container='c_sys',
          resp='规划与调度', imp='primary'),
        C('n_policy', '决策策略', 'rule', 'l_agent', container='c_sys', resp='路由与合规'),
        C('n_rag', 'RAG 工具', 'tool', 'l_tool', container='c_sys', resp='检索增强'),
        C('n_sql', 'SQL 查询工具', 'tool', 'l_tool', container='c_sys', resp='结构化访问'),
        C('n_ticket', '工单工具', 'tool', 'l_tool', container='c_sys', resp='创建工单'),
        C('n_llm', 'LLM 服务', 'service', 'l_model', resp='生成与理解'),
        C('n_guard', 'Guardrail', 'rule', 'l_model', resp='输出校验'),
        C('n_vector', '向量库', 'data', 'l_data', resp='知识检索'),
        C('n_db', '业务数据库', 'data', 'l_data', resp='工单与订单'),
        C('n_tiksys', '外部工单系统', 'service', 'l_data', resp='售后通道'),
    ]
    rels = _rels(RLS)
    containers = [{'id': 'c_sys', 'kind': 'system', 'title': '客服智能体系统', 'parent': None}]
    cc = {'items': [{'id': 'cc_obs', 'label': '可观测 · 追踪 · 评估', 'kind': 'observability',
                     'spans': ['l_ch', 'l_tool']}]}
    ir = _ir('AI 客服智能体系统', '系统边界与 Agent-Tool-Data 调用链',
             '看清客服智能体的系统边界与 Agent-Tool-Data 关系', 'system_boundary',
             'system_ai', surf, [l['id'] for l in layers], layers, comps, rels, containers, cc)
    doc.write('arch_g02_agent', ir)


# ============================================================ NEGATIVE A（无层级）
def build_neg_a():
    base = os.path.join(OUT, 'arch_neg_a')
    nodes = {}
    doc = S.Diagram(width=ARCHW)
    flat = [('n_a', '功能A'), ('n_b', '功能B'), ('n_c', '功能C'), ('n_d', '功能D'),
            ('n_e', '功能E'), ('n_f', '功能F'), ('n_g', '功能G'), ('n_h', '功能H'),
            ('n_i', '功能I')]
    sx = (ARCHW - 3 * (NW + 120)) / 2
    poss = [(sx + 0 * 300, 120), (sx + 1 * 300, 120), (sx + 2 * 300, 120),
            (sx + 0 * 300, 260), (sx + 1 * 300, 260), (sx + 2 * 300, 260),
            (sx + 0 * 300, 400), (sx + 1 * 300, 400), (sx + 2 * 300, 400)]
    for (cid, tt), (x, y) in zip(flat, poss):
        nd = S.Node(x, y, NW, NH)
        nodes[cid] = nd
        doc.add_node(nd, S.rect_shape(nd), cid, 'service', S.node_texts(nd, tt))
    for p, q in [('n_a', 'n_b'), ('n_b', 'n_c'), ('n_c', 'n_d'), ('n_d', 'n_e'),
                 ('n_e', 'n_f'), ('n_f', 'n_g'), ('n_g', 'n_h'), ('n_h', 'n_i'),
                 ('n_a', 'n_i'), ('n_c', 'n_e'), ('n_f', 'n_b'), ('n_g', 'n_c')]:
        doc.add_edge(S.route_between(nodes[p], nodes[q]), 'control')
    doc.height = 520
    doc.write(os.path.join(base, 'before_nohierarchy.svg'))
    with open(os.path.join(base, 'why_bad.md'), 'w', encoding='utf-8') as f:
        f.write("## 反模式：所有框一样大、没有层级\n\n"
                "九个功能组件平铺、同尺寸、无层带/容器/系统边界，看不到任何抽象分层与"
                "职责边界，读者无法判断依赖方向与架构意图。\n"
                "修复：对同一份内容叠加层带与容器、按层归位（见 after_nohierarchy）。\n"
                "qa_arch 应判 FAIL（structure / layer_containment）。\n")

    # --- after：同一思想的 10 组件，改成 3 层带 + 1 模块容器，必须 PASS ---
    surf = 'prd'
    d2 = ArchDoc(surf)
    for lid, label, note in [('l1', '接入层', '入口与交互'), ('l2', '能力层', '能力与编排'),
                             ('l3', '数据层', '存储与外部')]:
        d2.add_layer(lid, label, note)
    d2.add_comp('l1', 0, 'n_web', 'Web端', 'ui', '入口与交互')
    d2.add_comp('l1', 1, 'n_api', 'API网关', 'service', '入口与交互')
    d2.add_comp('l1', 2, 'n_app', '客户端', 'ui', '入口与交互')
    d2.add_comp('l2', 0, 'n_a', '功能A', 'service', '子能力')
    d2.add_comp('l2', 1, 'n_core', '能力中枢', 'service', '调度与编排', importance='primary')
    d2.add_comp('l2', 2, 'n_b', '功能B', 'service', '子能力')
    d2.add_comp('l3', 0, 'n_db', '主数据库', 'data', '结构化存储', container='c_data')
    d2.add_comp('l3', 1, 'n_es', '检索库', 'data', '全文 / AI 检索', container='c_data')
    d2.add_comp('l3', 2, 'n_ext', '外部服务', 'service', '第三方依赖', container='c_data')
    d2.add_container('c_data', 'module', '数据底座', '', ids=['n_db', 'n_es', 'n_ext'])
    RLS = [('n_web', 'n_core', 'control', '', 'forward'),
           ('n_core', 'n_a', 'control', '', 'sideways'),
           ('n_core', 'n_b', 'control', '', 'sideways'),
           ('n_core', 'n_db', 'data', '读写', 'forward'),
           ('n_core', 'n_es', 'data', '读写', 'forward'),
           ('n_core', 'n_ext', 'data', '调用', 'forward')]
    for r in RLS:
        d2.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4])

    layers = [L('l1', '接入层', '入口与交互'), L('l2', '能力层', '能力与编排'),
              L('l3', '数据层', '存储与外部')]
    comps = [
        C('n_web', 'Web端', 'ui', 'l1'), C('n_api', 'API网关', 'service', 'l1'),
        C('n_app', '客户端', 'ui', 'l1'),
        C('n_a', '功能A', 'service', 'l2'), C('n_core', '能力中枢', 'service', 'l2'),
        C('n_b', '功能B', 'service', 'l2'),
        C('n_db', '主数据库', 'data', 'l3', container='c_data'),
        C('n_es', '检索库', 'data', 'l3', container='c_data'),
        C('n_ext', '外部服务', 'service', 'l3', container='c_data'),
    ]
    rels = _rels(RLS)
    containers = [{'id': 'c_data', 'kind': 'module', 'title': '数据底座', 'parent': None}]
    ir = _ir('功能分层（修复无层级）', '把平铺功能改造成有层级的架构', '把平铺功能改造成层级架构',
             'layered', 'system_ai', surf, ['l1', 'l2', 'l3'], layers, comps, rels, containers)
    d2.write(os.path.join(base, 'after_nohierarchy'), ir)


# ============================================================ NEGATIVE B（满屏箭头）
def build_neg_b():
    base = os.path.join(OUT, 'arch_neg_b')
    nodes = {}
    doc = S.Diagram(width=ARCHW)
    hub = S.Node(ARCHW / 2 - NW / 2, 120, NW, NH)
    nodes['n_hub'] = hub
    doc.add_node(hub, S.rect_shape(hub, 'primary'), 'n_hub', 'agent', S.node_texts(hub, '枢纽'))
    sx = (ARCHW - 4 * (NW + 100)) / 2
    for i in range(8):
        row, col = divmod(i, 4)
        nd = S.Node(sx + col * (NW + 100), 260 + row * 120, NW, NH)
        nodes['n_s%d' % i] = nd
        doc.add_node(nd, S.rect_shape(nd), 'n_s%d' % i, 'service', S.node_texts(nd, 'S%d' % i))
    for i in range(8):
        doc.add_edge(S.route_between(nodes['n_hub'], nodes['n_s%d' % i]), 'control')
    for i in range(7):
        doc.add_edge(S.route_between(nodes['n_s%d' % i], nodes['n_s%d' % (i + 1)]), 'control')
    doc.height = 560
    doc.write(os.path.join(base, 'before_saturated.svg'))
    with open(os.path.join(base, 'why_bad.md'), 'w', encoding='utf-8') as f:
        f.write("## 反模式：满屏箭头、所有模块全连接\n\n"
                "一个枢纽连到 8 个其它组件，spoke 之间又横向全量连线：箭头密度爆炸，"
                "看不出主调用链与依赖方向，阅读成本远高于信息量。\n"
                "修复：保留 Agent → 3 工具编排扇 + 各工具接数据（见 after_saturated）。\n"
                "qa_arch 应判 FAIL（saturation：单点出度 / 关系总数超限）。\n")

    # --- after：同一 9 组件，扇 1→3、3→工具、工具→数据的克制关系，必须 PASS ---
    surf = 'proposal'
    d2 = ArchDoc(surf)
    for lid, label, note in [('l1', '编排层', 'Agent 与策略'), ('l2', '工具层', '能力工具'),
                             ('l3', '数据层', '数据与外部')]:
        d2.add_layer(lid, label, note)
    d2.add_comp('l1', 0, 'n_policy', '策略', 'rule', '路由规则')
    d2.add_comp('l1', 1, 'n_agent', 'Agent', 'agent', '规划与编排', importance='primary')
    d2.add_comp('l1', 2, 'n_mem', '记忆', 'tool', '上下文')
    d2.add_comp('l2', 0, 'n_rag', 'RAG 工具', 'tool', '检索增强')
    d2.add_comp('l2', 1, 'n_sql', 'SQL 工具', 'tool', '结构化查询')
    d2.add_comp('l2', 2, 'n_ticket', '工单工具', 'tool', '创建工单')
    d2.add_comp('l3', 0, 'n_vector', '向量库', 'data', '知识检索')
    d2.add_comp('l3', 1, 'n_db', '数据库', 'data', '结构化数据')
    d2.add_comp('l3', 2, 'n_tiksys', '工单系统', 'service', '售后')
    RLS = [('n_policy', 'n_agent', 'data', '规则', 'sideways'),
           ('n_agent', 'n_rag', 'control', '', 'forward'),
           ('n_agent', 'n_sql', 'control', '', 'forward'),
           ('n_agent', 'n_ticket', 'control', '', 'forward'),
           ('n_mem', 'n_rag', 'data', '读取', 'forward'),
           ('n_rag', 'n_vector', 'data', '检索', 'forward'),
           ('n_sql', 'n_db', 'data', '查询', 'forward'),
           ('n_ticket', 'n_tiksys', 'data', '提交', 'forward')]
    for r in RLS:
        d2.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4])

    layers = [L('l1', '编排层', 'Agent 与策略'), L('l2', '工具层', '能力工具'),
              L('l3', '数据层', '数据与外部')]
    comps = [
        C('n_policy', '策略', 'rule', 'l1'), C('n_agent', 'Agent', 'agent', 'l1'),
        C('n_mem', '记忆', 'tool', 'l1'),
        C('n_rag', 'RAG 工具', 'tool', 'l2'), C('n_sql', 'SQL 工具', 'tool', 'l2'),
        C('n_ticket', '工单工具', 'tool', 'l2'),
        C('n_vector', '向量库', 'data', 'l3'), C('n_db', '数据库', 'data', 'l3'),
        C('n_tiksys', '工单系统', 'service', 'l3'),
    ]
    rels = _rels(RLS)
    ir = _ir('编排依赖（修复满屏箭头）', '克制的关系密度与清晰主链路', '克制的关系密度与清晰主链路',
             'layered', 'system_ai', surf, ['l1', 'l2', 'l3'], layers, comps, rels)
    d2.write(os.path.join(base, 'after_saturated'), ir)


# ============================================================ UNSEEN x3
def build_u1_cs():
    surf = 'prd'
    doc = ArchDoc(surf)
    for lid, label, note in [('l_ux', '用户入口', '客服 / 工单'),
                             ('l_agent', '客服Agent', '意图识别 · 答复生成'),
                             ('l_kb', '知识服务', 'FAQ · 相似案例'),
                             ('l_svc', '业务与数据', '工单 · CRM · 消息')]:
        doc.add_layer(lid, label, note)
    doc.add_comp('l_ux', 0, 'n_web', 'Web客服', 'ui', '在线咨询')
    doc.add_comp('l_ux', 2, 'n_form', '工单表单', 'ui', '提交工单')
    doc.add_comp('l_agent', 0, 'n_intent', '意图识别', 'agent', '理解用户意图')
    doc.add_comp('l_agent', 1, 'n_ans', '答复生成', 'agent', '生成答复', importance='primary')
    doc.add_comp('l_agent', 2, 'n_turn', '转人工', 'rule', '兜底转接')
    doc.add_comp('l_kb', 0, 'n_faq', 'FAQ 库', 'data', '高频问答')
    doc.add_comp('l_kb', 2, 'n_case', '相似案例', 'data', '历史工单检索')
    doc.add_comp('l_svc', 0, 'n_tikin', '工单系统', 'service', '建单派单')
    doc.add_comp('l_svc', 2, 'n_crm', 'CRM', 'service', '客户信息')

    RLS = [('n_web', 'n_intent', 'control', '', 'forward'), ('n_web', 'n_ans', 'control', '', 'forward'),
           ('n_intent', 'n_ans', 'data', '意图', 'sideways'),
           ('n_ans', 'n_faq', 'data', '查询', 'forward'), ('n_ans', 'n_case', 'data', '查询', 'forward'),
           ('n_ans', 'n_turn', 'data', '置信低', 'sideways'),
           ('n_ans', 'n_form', 'data', '建单', 'backward'),
           ('n_turn', 'n_tikin', 'data', '转单', 'forward'),
           ('n_tikin', 'n_crm', 'data', '关联', 'sideways')]
    for r in RLS:
        doc.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4])

    layers = [L('l_ux', '用户入口', '客服 / 工单'), L('l_agent', '客服Agent', '意图识别 · 答复生成'),
              L('l_kb', '知识服务', 'FAQ · 相似案例'), L('l_svc', '业务与数据', '工单 · CRM · 消息')]
    comps = [
        C('n_web', 'Web客服', 'ui', 'l_ux'), C('n_form', '工单表单', 'ui', 'l_ux'),
        C('n_intent', '意图识别', 'agent', 'l_agent'), C('n_ans', '答复生成', 'agent', 'l_agent'),
        C('n_turn', '转人工', 'rule', 'l_agent'),
        C('n_faq', 'FAQ 库', 'data', 'l_kb'), C('n_case', '相似案例', 'data', 'l_kb'),
        C('n_tikin', '工单系统', 'service', 'l_svc'), C('n_crm', 'CRM', 'service', 'l_svc'),
    ]
    rels = _rels(RLS)
    ir = _ir('AI 在线客服', '从意图识别到答复与转工单的 Agent 链路', '从意图识别到答复与转工单的 Agent 链路',
             'layered', 'system_ai', surf, [l['id'] for l in layers], layers, comps, rels)
    doc.write('arch_u1_cs', ir)


def build_u2_research():
    surf = 'proposal'
    doc = ArchDoc(surf)
    for lid, label, note in [('l_ux', '投研工作台', '研究交互'),
                             ('l_agent', '投研Agent', '任务拆解 · 检索计划'),
                             ('l_tool', '数据工具', '行情 · 财报 · 研报'),
                             ('l_data', '数据源', '实时行情 · 公告 · 监控')]:
        doc.add_layer(lid, label, note)
    doc.add_comp('l_ux', 1, 'n_ui', '研究工作台', 'ui', '提问与产出')
    doc.add_comp('l_agent', 0, 'n_planner', '任务拆解', 'agent', '拆解研究目标')
    doc.add_comp('l_agent', 1, 'n_agent', '研究Agent', 'agent', '检索与汇总', importance='primary')
    doc.add_comp('l_agent', 2, 'n_mem', '研究记忆', 'tool', '历史结论')
    doc.add_comp('l_tool', 0, 'n_quote', '行情工具', 'tool', '实时行情')
    doc.add_comp('l_tool', 1, 'n_fin', '财报工具', 'tool', '财务数据')
    doc.add_comp('l_tool', 2, 'n_report', '研报工具', 'tool', '机构观点')
    doc.add_comp('l_data', 0, 'n_quote_r', '实时行情源', 'data', '交易所')
    doc.add_comp('l_data', 1, 'n_ann', '公告披露', 'data', '监管披露')
    doc.add_comp('l_data', 2, 'n_screen', '异动监控', 'service', '实时告警')

    RLS = [('n_ui', 'n_planner', 'data', '目标', 'forward'),
           ('n_planner', 'n_agent', 'data', '计划', 'sideways'),
           ('n_agent', 'n_mem', 'data', '读写', 'sideways'),
           ('n_agent', 'n_quote', 'control', '', 'forward'),
           ('n_agent', 'n_fin', 'control', '', 'forward'),
           ('n_agent', 'n_report', 'control', '', 'forward'),
           ('n_quote', 'n_quote_r', 'data', '拉取', 'forward'),
           ('n_fin', 'n_ann', 'data', '抓取', 'forward'),
           ('n_report', 'n_mem', 'data', '索引', 'backward')]
    for r in RLS:
        doc.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4])

    layers = [L('l_ux', '投研工作台', '研究交互'), L('l_agent', '投研Agent', '任务拆解 · 检索计划'),
              L('l_tool', '数据工具', '行情 · 财报 · 研报'),
              L('l_data', '数据源', '实时行情 · 公告 · 监控')]
    comps = [
        C('n_ui', '研究工作台', 'ui', 'l_ux'),
        C('n_planner', '任务拆解', 'agent', 'l_agent'), C('n_agent', '研究Agent', 'agent', 'l_agent'),
        C('n_mem', '研究记忆', 'tool', 'l_agent'),
        C('n_quote', '行情工具', 'tool', 'l_tool'), C('n_fin', '财报工具', 'tool', 'l_tool'),
        C('n_report', '研报工具', 'tool', 'l_tool'),
        C('n_quote_r', '实时行情源', 'data', 'l_data'), C('n_ann', '公告披露', 'data', 'l_data'),
        C('n_screen', '异动监控', 'service', 'l_data'),
    ]
    rels = _rels(RLS)
    ir = _ir('AI 投研 Agent', '投研 Agent 的任务拆解、数据工具与数据源关系', '投研 Agent 检索链路',
             'layered', 'system_ai', surf, [l['id'] for l in layers], layers, comps, rels)
    doc.write('arch_u2_research', ir)


def build_u3_qc():
    surf = 'prd'
    doc = ArchDoc(surf)
    for lid, label, note in [('l_in', '产线接入', '摄像头 · 传感器'),
                             ('l_agent', '质检Agent', '视觉检测 · 缺陷分类'),
                             ('l_rule', '判定与反馈', '规则判定 · 品种模型'),
                             ('l_out', '执行与数据', '剔除 · 良率统计')]:
        doc.add_layer(lid, label, note)
    doc.add_comp('l_in', 0, 'n_cam', '工业相机', 'ui', '采图')
    doc.add_comp('l_in', 2, 'n_sensor', '传感器', 'ui', '工艺参数')
    doc.add_comp('l_agent', 0, 'n_detect', '视觉检测', 'agent', '缺陷识别')
    doc.add_comp('l_agent', 1, 'n_class', '缺陷分类', 'agent', '缺陷分级', importance='primary')
    doc.add_comp('l_rule', 0, 'n_judge', '规则判定', 'rule', '阈值与放行', importance='primary')
    doc.add_comp('l_rule', 2, 'n_models', '品种模型', 'rule', '分品类模型')
    doc.add_comp('l_out', 0, 'n_reject', '自动剔除', 'service', '物理分拣')
    doc.add_comp('l_out', 1, 'n_stat', '良率统计', 'data', '指标报表')
    doc.add_comp('l_out', 2, 'n_feedback', '特征回流', 'service', '样本回流再训')

    RLS = [('n_cam', 'n_detect', 'data', '图像', 'forward'),
           ('n_sensor', 'n_judge', 'data', '参数', 'forward'),
           ('n_detect', 'n_class', 'data', '检出', 'sideways'),
           ('n_class', 'n_judge', 'data', '类别', 'forward'),
           ('n_models', 'n_judge', 'data', '标准', 'sideways'),
           ('n_judge', 'n_reject', 'control', '剔除', 'forward'),
           ('n_judge', 'n_stat', 'data', '记录', 'forward'),
           ('n_judge', 'n_feedback', 'data', '回流', 'forward')]
    for r in RLS:
        doc.rel(r[0], r[1], kind=r[2], label=r[3], direction=r[4])

    layers = [L('l_in', '产线接入', '摄像头 · 传感器'), L('l_agent', '质检Agent', '视觉检测 · 缺陷分类'),
              L('l_rule', '判定与反馈', '规则判定 · 品种模型'),
              L('l_out', '执行与数据', '剔除 · 良率统计')]
    comps = [
        C('n_cam', '工业相机', 'ui', 'l_in'), C('n_sensor', '传感器', 'ui', 'l_in'),
        C('n_detect', '视觉检测', 'agent', 'l_agent'), C('n_class', '缺陷分类', 'agent', 'l_agent'),
        C('n_judge', '规则判定', 'rule', 'l_rule', imp='primary'),
        C('n_models', '品种模型', 'rule', 'l_rule'),
        C('n_reject', '自动剔除', 'service', 'l_out'), C('n_stat', '良率统计', 'data', 'l_out'),
        C('n_feedback', '特征回流', 'service', 'l_out'),
    ]
    rels = _rels(RLS)
    ir = _ir('制造业自动化质检', '视觉检测、规则判定与执行/数据回流的质检链路', '质检 Agent 链路',
             'layered', 'system_ai', surf, [l['id'] for l in layers], layers, comps, rels)
    doc.write('arch_u3_qc', ir)


GOOD_PASS = ['arch_g01_product', 'arch_g02_agent', 'arch_u1_cs', 'arch_u2_research',
             'arch_u3_qc']
GOOD_AFTER = ['arch_neg_a/after_nohierarchy', 'arch_neg_b/after_saturated']
NEG_BEFORE = [('arch_neg_a/before_nohierarchy', 'arch_neg_a/_before.ir.yaml'),
              ('arch_neg_b/before_saturated', 'arch_neg_b/_before.ir.yaml')]


def _write_before_ir():
    import yaml

    def dump(relp, data):
        with open(os.path.join(OUT, relp), 'w', encoding='utf-8') as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)

    dump('arch_neg_a/_before.ir.yaml', {
        'diagram': {'type': 'architecture', 'style': 'flat',
                    'architecture_mode': 'system_ai', 'layer_order': [],
                    'target_surface': DEFAULT_SURFACE},
        'layers': [],
        'components': [{'id': 'n_%s' % c, 'title': '功能' + c.upper(),
                        'kind': 'service', 'layer': None, 'container': None}
                       for c in 'abcdefghi'],
        'relations': []})
    dump('arch_neg_b/_before.ir.yaml', {
        'diagram': {'type': 'architecture', 'style': 'flat',
                    'architecture_mode': 'system_ai', 'layer_order': [],
                    'target_surface': DEFAULT_SURFACE},
        'layers': [],
        'components': ([{'id': 'n_hub', 'title': '枢纽', 'kind': 'agent',
                         'layer': None, 'container': None}] +
                       [{'id': 'n_s%d' % i, 'title': 'S%d' % i, 'kind': 'service',
                         'layer': None, 'container': None} for i in range(8)]),
        'relations': ([{'from': 'n_hub', 'to': 'n_s%d' % i, 'kind': 'call',
                        'direction': 'forward', 'type': 'control'} for i in range(8)] +
                      [{'from': 'n_s%d' % i, 'to': 'n_s%d' % (i + 1), 'kind': 'call',
                        'direction': 'forward', 'type': 'control'} for i in range(7)])})


def validate():
    sys.path.insert(0, os.path.join(SCRIPTS, 'scripts'))
    import qa_arch
    import qa_geometry
    bad = []
    for rel in GOOD_PASS + GOOD_AFTER:
        base = os.path.join(OUT, rel)
        a = qa_arch.run(base + '.ir.yaml', base + '.svg')
        g = qa_geometry.run(base + '.svg')
        ok = (a == 0 and g == 0)
        if not ok:
            bad.append(rel)
        print(f"[{'OK' if ok else 'FAIL'}] {rel:34s} qa_arch={a} qa_geometry={g}")
    for rel, irf in NEG_BEFORE:
        svg = os.path.join(OUT, rel + '.svg')
        a = qa_arch.run(os.path.join(OUT, irf), svg)
        killed = a != 0
        if not killed:
            bad.append(rel)
        print(f"[{'KILLED' if killed else 'ESCAPED'}] {rel:34s} qa_arch={a} (expect FAIL)")
    return bad


def main():
    import yaml  # noqa: F401
    for sub in ('', 'arch_neg_a', 'arch_neg_b'):
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)
    build_g01_product()
    build_g02_agent()
    build_neg_a()
    build_neg_b()
    build_u1_cs()
    build_u2_research()
    build_u3_qc()
    _write_before_ir()
    print('\n=== architecture self-validate ===')
    bad = validate()
    if bad:
        print('\nFAIL on:', ', '.join(bad))
        sys.exit(1)
    print('\narchitecture benchmark OK (2 golden + 2 negative + 3 unseen)')


if __name__ == '__main__':
    if '--validate' in sys.argv:
        bad = validate()
        sys.exit(1 if bad else 0)
    main()