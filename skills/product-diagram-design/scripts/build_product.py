#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_product.py — RC3.1 Product Visual & Generalization Closure 之后的独立 Product Renderer。

基线：d81ed80（RC3 Product Grammar Reset）。本文件只负责
`presentation_grammar: capability_matrix`（产品能力分层总览 / 图1/图2 语法）。

RC3.1 在 RC3 基础上收敛视觉与泛化（P0-1..P0-6，见 references/type-architecture.md §0）：
  P0-1 Group Header Row  能力域标题与 Pill 同行垂直对齐（|title_c - pill_c| ≤2px），消灭 y-12 飘浮
  P0-2 动态列            每层按 len(groups) 动态 2/3/4 列等分，全部落在 Main body bbox 内
  P0-3 动态层高          每层按该层 max(cards) 独立算高，支持不同层 2/3/4 卡，禁止穿出 Layer
  P0-4 Mechanism Strip   desc 按卡宽自动 <tspan> 换行(2-3行)，底部 padding≥28，badge 完全入卡
  P0-5 Governance Rail   anchor_layer/span_layers 锚到层 center，删除 item-to-item 流程连线
                          → 表达「横切治理」，不是 Timeline 均匀铺满
  P0-6 Typography        SVG root 固定 sans-serif 字体栈，杜绝跨机器 fallback 抖动

语法仍锁定：3-5 层 × A/B/C 能力域 × 能力卡、层间仅轻量 ↓、右侧纵向治理 Rail、默认 0 依赖线。
产生任意业务依赖线即 wrong grammar（qa_product 硬 FAIL，NEG-P01）。

对标：fig1（跨境电商运营 Agent）== Golden P-G01；fig2（跨境电商智能客服）== Golden P-G02。
产物 assets/product/。自校验：python3 scripts/build_product.py --validate
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'assets', 'product')
sys.path.insert(0, HERE)
from diagram_contract import CONTRACT

_ARCH = CONTRACT.get('architecture', {})
PC = _ARCH.get('product_capability', {})
SURF = _ARCH.get('product_surfaces', {})
DESIGN_W = PC.get('design_width', 1200)
PALETTE = PC.get('palette', [])
RAIL_PAL = PC.get('rail_palette', {})

# ---------- 布局常量（图1/图2 语法，缩放到 1200 设计宽）----------
MAIN_X, MAIN_W = 40, 950
MAIN_RIGHT = MAIN_X + MAIN_W                     # 990
BODY_LEFT = MAIN_X + PC.get('layer_body_pad', 20)     # 60
BODY_RIGHT = MAIN_RIGHT - PC.get('layer_body_pad', 20)  # 970
RAIL_GAP = 46
RAIL_X = MAIN_RIGHT + RAIL_GAP                   # 1036
RAIL_W = PC['rail']['width']                     # 150
RAIL_RIGHT = RAIL_X + RAIL_W                     # 1186
CONTENT_CX = MAIN_X + MAIN_W / 2                 # 515（层间 ↓ 中心）
TOP = 92                                         # 首层顶部（标题区下方）
RAIL_TOP = 14                                    # Rail 顶部对齐大标题行
LAYER_HDR = PC['layer_header_h']                 # 40
BODY_PAD = PC.get('layer_body_pad', 20)
GROUP_GAP = 24
GROUP_ROW_H = 30                                 # P0-1 Group Header Row 高度
CARD_H = PC['card_h']
CARD_GAP = PC['card_gap']
INTER_GAP = 26                                   # 16–28
RAIL_HDR = PC['rail']['header_h']
RAIL_ITEM_W = PC['rail']['item_w']
MECH_LABEL_H = 30
MECH_CARD_H = 136                                # P0-4 128–136；取上限给 2-3 行描述留足跨渲染器余量，不缩字
MECH_GAP = 26
MECH_PAD = 16                                    # 卡内左右/上方留白
MECH_DESC_LH = 17
BOTTOM_PAD = 40                                  # P0-4 底部留白：视觉终止感（≥28px 硬门槛）
PILL_H = 18
FONT_STACK = ('PingFang SC, Microsoft YaHei, Noto Sans CJK SC, '
              'Arial, sans-serif')


# ---------- 渲染工具 ----------
def _esc(t):
    return (str(t).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def _tw(s, fs):
    """按字符宽度估算文本像素宽：CJK 全宽，ascii 半宽。"""
    return sum((fs if ord(c) > 127 else fs * 0.55) for c in s)


class ProductCanvas:
    """把 SVG 文本拼出来（Product 图型与 v1.0 Flow / v1.1 System 完全隔离）。"""

    def __init__(self, title, subtitle, rail=None, mechanism=None):
        self.title = title
        self.subtitle = subtitle
        self.rail = rail            # {'kind','title','items':[str|{'t','sub','anchor_layer','span_layers'}]}
        self.mechanism = mechanism  # {'title','cards':[(num,title,desc),...]}
        self.layers = []            # [{'title', 'groups':[{'t','tag','tagc','cards':[...]}]}]
        self.tops = []              # [(y0,y1) per layer]
        self._mcs = []              # per-layer body height

    def add_layer(self, ltitle, groups):
        self.layers.append({'title': ltitle, 'groups': groups})

    # ---- 每层度量：P0-3 每层按本层 max(cards) 独立算高 ----
    def _layer_metrics(self, layer):
        maxc = max((len(g['cards']) for g in layer['groups']), default=3)
        body = GROUP_ROW_H + maxc * (CARD_H + CARD_GAP) - CARD_GAP + 2 * 8
        return LAYER_HDR + body, body, maxc

    def _compute(self):
        tops = []
        mcs = []
        y = TOP
        for layer in self.layers:
            h, body, _ = self._layer_metrics(layer)
            tops.append((y, y + h))
            mcs.append(body)
            y += h + INTER_GAP
        self.tops = tops
        self._mcs = mcs
        return tops, mcs

    # ---- P0-2 动态列宽：2/3/4 列等分，恒落在 [BODY_LEFT, BODY_RIGHT] ----
    @staticmethod
    def _col_w(n):
        return (MAIN_W - 2 * BODY_PAD - (n - 1) * GROUP_GAP) / n

    # ---- P0-4 描述自动换行 ----
    @staticmethod
    def _wrap(text, max_w, fs):
        lines = []
        cur = ''
        for ch in text:
            if _tw(cur + ch, fs) <= max_w:
                cur += ch
            else:
                if cur:
                    lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
        return lines

    def canvas_h(self):
        self._compute()
        base = self.tops[-1][1]
        if self.mechanism:
            return int(base + 46 + MECH_LABEL_H + 10 + MECH_CARD_H + BOTTOM_PAD)
        return int(base + BOTTOM_PAD)

    def emit(self):
        self._compute()
        pad = []
        # 底部内容终止点（供 QA bottom_padding）
        if self.mechanism:
            mtop = self.tops[-1][1] + 46
            self._content_bottom = mtop + 34 + MECH_CARD_H
        else:
            self._content_bottom = self.tops[-1][1]
        pad.append(f'<rect data-canvas="1" x="0" y="0" width="{DESIGN_W}" '
                   f'height="{self.canvas_h()}" fill="#FFFFFF"/>')
        pad.append(f'<text x="{MAIN_X}" y="34" class="gtitle" '
                   f'font-size="24" font-weight="700" fill="#111827">{_esc(self.title)}</text>')
        if self.subtitle:
            pad.append(f'<text x="{MAIN_X}" y="62" class="lane-sub p-subtitle" '
                       f'font-size="13" fill="#6B7280" data-arch-sub="1">{_esc(self.subtitle)}</text>')
        for i, (lt, lb) in enumerate(self.tops):
            pal = PALETTE[i % len(PALETTE)]
            pad.append(self._layer(i, self.layers[i], lt, lb, pal['header'], pal['body']))
        for i, (lt, lb) in enumerate(self.tops[:-1]):
            pad.append(self._arrow(i, lb + INTER_GAP / 2))
        if getattr(self, 'dependency_edges', None):
            for k, _e in enumerate(self.dependency_edges):
                seg = (self.tops[:-1] or None)
                ref = seg[k % len(seg)] if seg else self.tops[0]
                ay = ref[1] + INTER_GAP / 2
                pad.append(f'<path class="edge" data-kind="dependency" stroke="{PALETTE[0]["header"]}" '
                           f'stroke-width="1.5" d="M {CONTENT_CX-24} {ay-10} L {CONTENT_CX-24} {ay+10} '
                           f'L {CONTENT_CX} {ay+30}"/>')
        if self.rail:
            pad.append(self._rail(RAIL_TOP, self.tops[-1][1]))
        if self.mechanism:
            pad.append(self._mechanism(self.tops[-1][1] + 46))
        h = self.canvas_h()
        body = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
                'viewBox="0 0 %d %d" font-family="%s"><defs>%s</defs>%s</svg>'
                % (DESIGN_W, h, DESIGN_W, h, FONT_STACK,
                   self._defs(), ''.join(pad)))
        return body

    def _defs(self):
        d = [f'<clipPath id="clipLayer"><rect x="0" y="0" width="{MAIN_W}" '
             f'height="{LAYER_HDR}" rx="12" ry="12"/></clipPath>',
             '<marker id="pill" viewBox="0 0 10 10" refX="5" refY="5"/>']
        return ''.join(d)

    def _layer(self, i, layer, y0, y1, hdr, bgc):
        n = len(layer['groups'])
        col_w = self._col_w(n)
        out = [f'<g data-layer="L{i+1}" data-idx="{i}" data-y0="{y0}" data-y1="{y1}" '
               f'data-header-h="{LAYER_HDR}" data-main-left="{BODY_LEFT:.1f}" '
               f'data-main-right="{BODY_RIGHT:.1f}">']
        out.append(f'<rect x="{MAIN_X}" y="{y0}" width="{MAIN_W}" height="{LAYER_HDR}" '
                   f'rx="12" ry="12" fill="{hdr}"/>')
        out.append(f'<rect x="{MAIN_X}" y="{y0+LAYER_HDR}" width="{MAIN_W}" '
                   f'height="{y1-y0-LAYER_HDR}" rx="12" ry="12" fill="{bgc}"/>')
        out.append(f'<text x="{MAIN_X+20}" y="{y0+LAYER_HDR-13}" class="lane-sub p-layer-title" '
                   f'font-size="14" font-weight="600" fill="#FFFFFF">{_esc(layer["title"])}</text>')
        body_top = y0 + LAYER_HDR
        x = BODY_LEFT
        for j, g in enumerate(layer['groups']):
            out.append(self._group(x, col_w, body_top, y1, g, hdr, bgc, n, chr(65 + j)))
            x += col_w + GROUP_GAP
        out.append('</g>')
        return ''.join(out)

    def _group(self, x, col_w, body_top, layer_y1, g, hdr, bgc, ncols, letter):
        # P0-2 列 bbox（QA group_bbox_containment）
        col_r = x + col_w
        o = [f'<g data-column="{g["t"]}" data-letter="{letter}" data-x="{x}" '
             f'data-w="{col_w:.1f}" data-col-left="{x:.1f}" data-col-right="{col_r:.1f}" '
             f'data-body-top="{body_top:.1f}" data-body-bottom="{layer_y1:.1f}">']
        label = f'{letter} · {g["t"]}'
        # P0-1 Group Header Row：标题与 Pill 同一垂直中心带
        title_y = body_top + 20                    # 标题 baseline
        o.append(f'<text x="{x}" y="{title_y:.1f}" class="lane-sub p-group-title" '
                 f'font-size="13" font-weight="600" fill="#374151">{_esc(label)}</text>')
        tag = g.get('tag')
        if tag:
            px = x + _tw(label, 13) + 10
            pw = 10 + len(tag[0]) * 9
            if px + pw > col_r:                    # 防 Pill 侵出列
                px = col_r - pw
            # P0-1 光学中心：13px 字形视觉中心 ≈ baseline-6px（CJK 质量偏上）。
            # Pill 中心对齐字形光学中心，而非 baseline 中线，杜绝"Pill 偏下"观感。
            title_c = title_y - 6.0
            py = title_c - PILL_H / 2
            # title/pill 垂直中心：|pill_c - title_c| ≤ 2px（QA pill_alignment）
            pill_c = py + PILL_H / 2
            o.append(f'<rect data-pill="1" x="{px:.1f}" y="{py:.1f}" width="{pw}" '
                     f'height="{PILL_H}" rx="9" fill="{tag[1]}" data-tc="{title_c:.1f}"/>')
            o.append(f'<text x="{px+pw/2}" y="{py+13.5:.1f}" font-size="10.5" font-weight="500" '
                     f'fill="#FFFFFF" text-anchor="middle">{_esc(tag[0])}</text>')
        # 能力卡
        cy = body_top + GROUP_ROW_H + 6
        for c in g['cards']:
            o.append(f'<rect data-cap="1" x="{x:.1f}" y="{cy:.1f}" width="{col_w:.1f}" '
                     f'height="{CARD_H}" rx="8" fill="#FFFFFF" stroke="{hdr}22" stroke-width="1" '
                     f'data-col-left="{x:.1f}" data-col-right="{col_r:.1f}" '
                     f'data-body-top="{body_top:.1f}" data-body-bottom="{layer_y1:.1f}"/>')
            o.append(f'<text x="{x+14}" y="{cy+CARD_H/2+4}" class="n-desc p-cap" font-size="12.5" '
                     f'fill="#4B5563">{_esc(c)}</text>')
            cy += CARD_H + CARD_GAP
        o.append('</g>')
        return ''.join(o)

    def _arrow(self, i, y):
        c = PALETTE[0]['header']
        x = CONTENT_CX
        return (f'<g class="p-prog" data-progression-arrow="{i+1}">'
                f'<line x1="{x}" y1="{y-12}" x2="{x}" y2="{y-5}" '
                f'stroke="{c}" stroke-width="2"/>'
                f'<path d="M {x} {y} L {x-6} {y-7} L {x+6} {y-7} Z" fill="{c}"/></g>')

    # ---- P0-5 Governance Rail：锚到层 center / span，非均匀 Timeline ----
    def _rail_item_centers(self):
        tops = self.tops
        n = len(tops)
        items = self.rail['items']
        band = []                                  # [(item, want_cy, anchor_label)]
        auto = 0
        for it in items:
            d = it if isinstance(it, dict) else {'t': it}
            anch = d.get('anchor_layer')
            span = d.get('span_layers')
            if anch and re.match(r'^L[0-9]+$', anch or ''):
                li = int(anch[1:]) - 1
                if 0 <= li < n:
                    band.append((d, (tops[li][0] + tops[li][1]) / 2, anch))
                else:
                    band.append((d, (tops[-1][0] + tops[-1][1]) / 2, anch or f'L{n}'))
            elif span:
                idxs = [int(s[1:]) - 1 for s in span if re.match(r'^L[0-9]+$', s or '')
                        and 0 <= int(s[1:]) - 1 < n]
                if idxs:
                    lo, hi = min(idxs), max(idxs)
                    cy = (tops[lo][0] + tops[hi][1]) / 2
                    band.append((d, cy, f'L{lo+1}-L{hi+1}'))
                else:
                    band.append((d, (tops[0][0] + tops[-1][1]) / 2, 'L1-L' + str(n)))
            else:
                li = auto % n
                cy = (tops[li][0] + tops[li][1]) / 2 + (auto // n) * 18
                band.append((d, cy, f'L{li+1}*'))
                auto += 1
        # 最小间距去碰撞（保持近似层对齐，但不均匀铺满全高）
        band.sort(key=lambda b: b[1])
        ih = self._rail_item_h()
        min_sep = ih / 2 + 6
        for k in range(1, len(band)):
            pre = band[k - 1]
            cur = band[k]
            if cur[1] - pre[1] < min_sep:
                d, cy, lab = cur
                band[k] = (d, pre[1] + min_sep, lab)
        return band

    def _rail_item_h(self):
        return 64 if self.rail and self.rail.get('kind') == 'product_rule' \
            else PC['rail']['item_h']

    def _rail(self, y0, y1):
        r = self.rail
        pal = RAIL_PAL.get(r.get('kind'), RAIL_PAL.get('governance', {}))
        hcol = pal.get('header', '#EA580C')
        bcol = pal.get('body', '#FFF7ED')
        o = [f'<g data-cross-cutting="rail" data-placement="right" '
             f'data-rail-x="{RAIL_X}" data-main-right="{MAIN_RIGHT}">']
        o.append(f'<rect x="{RAIL_X}" y="{y0}" width="{RAIL_W}" height="{RAIL_HDR}" '
                 f'rx="12" ry="12" fill="{hcol}"/>')
        o.append(f'<text x="{RAIL_X+RAIL_W/2}" y="{y0+RAIL_HDR-13}" class="lane-sub p-rail-title" '
                 f'font-size="14" font-weight="600" fill="#FFFFFF" text-anchor="middle">'
                 f'{_esc(r.get("title", "横切治理"))}</text>')
        o.append(f'<rect x="{RAIL_X}" y="{y0+RAIL_HDR}" width="{RAIL_W}" '
                 f'height="{y1-y0-RAIL_HDR}" rx="12" ry="12" fill="{bcol}"/>')
        ih = self._rail_item_h()
        top_lim = y0 + RAIL_HDR + 6
        bot_lim = y1 - 6
        for it, cy, lab in self._rail_item_centers():
            is_d = isinstance(it, dict)
            title = it.get('t') if is_d else it
            sub = it.get('sub') if is_d else None
            emph = it.get('emph') if is_d else (it is r['items'][-1] and r.get('emph_last'))
            item_y = cy - ih / 2
            item_y = max(top_lim, min(bot_lim - ih, item_y))
            rx = RAIL_X + (RAIL_W - RAIL_ITEM_W) / 2
            o.append(f'<rect x="{rx:.0f}" y="{item_y:.1f}" width="{RAIL_ITEM_W}" height="{ih}" '
                     f'rx="8" fill="#FFFFFF" stroke="{("aa" if emph else "88") and (pal.get("emphasis", hcol) if emph else hcol)}" '
                     f'stroke-width="{2 if emph else 1}" data-rail-title="{_esc(title)}" '
                     f'data-rail-anchor="{lab}" '
                     f'data-anchor-cy="{cy:.1f}" data-item-cy="{item_y+ih/2:.1f}"/>')
            if sub:
                o.append(f'<text x="{rx+8}" y="{item_y+18}" font-size="12" font-weight="600" '
                         f'fill="{hcol}">{_esc(it["t"])}</text>')
                # RC3.2 Must-Fix：sub 副文本按盒内可用宽折行（RAIL_ITEM_W-16），
                # 杜绝单行长副文本横向冲出 rail 盒/画布右缘（此前最长 216px > 盒 108px）
                for k, line in enumerate(self._wrap(sub, RAIL_ITEM_W - 16, 9.5)):
                    o.append(f'<text x="{rx+8}" y="{item_y+30 + k*12:.1f}" class="n-desc p-rail-sub" '
                             f'font-size="9.5" fill="#7C7280">{_esc(line)}</text>')
            else:
                o.append(f'<text x="{rx+8}" y="{item_y+ih/2+4}" class="n-desc p-rail-item" '
                         f'font-size="12" font-weight="{600 if emph else 500}" '
                         f'fill="{pal.get("emphasis", hcol) if emph else "#92400E"}">'
                         f'{_esc(it if isinstance(it, str) else it["t"])}</text>')
        o.append('</g>')
        return ''.join(o)

    # ---- P0-4 Mechanism Strip：desc 自动 <tspan> 换行 + badge 完全入卡 ----
    def _mechanism(self, y0):
        m = self.mechanism
        o = [f'<g data-mechanism="1" data-y0="{y0}">']
        o.append(f'<text x="{MAIN_X}" y="{y0+22}" class="lane-sub p-mech-label" '
                 f'font-size="15" font-weight="600" fill="#111827">{_esc(m.get("title", "核心设计机制"))}</text>')
        w = (MAIN_W - 3 * MECH_GAP) / 4
        x = MAIN_X
        for (num, t, d) in m.get('cards', []):
            cy = y0 + 34
            lines = self._wrap(d, w - 2 * MECH_PAD, 11.5)
            maxw = max((_tw(ln, 11.5) for ln in lines), default=0.0)
            o.append(f'<g data-mech-card="1" data-x="{x:.1f}" data-y="{cy:.1f}" '
                     f'data-w="{w:.1f}" data-h="{MECH_CARD_H}" data-lines="{len(lines)}" '
                     f'data-lh="{MECH_DESC_LH}" data-la="58" data-maxw="{maxw:.1f}" '
                     f'data-pad="{MECH_PAD}">')
            o.append(f'<rect x="{x}" y="{cy}" width="{w:.1f}" height="{MECH_CARD_H}" '
                     f'rx="12" fill="#FFFFFF" stroke="#E5E7EB" stroke-width="1"/>')
            o.append(f'<circle cx="{x+16}" cy="{cy+26}" r="11" fill="{PALETTE[0]["header"]}"/>')
            o.append(f'<text x="{x+16}" y="{cy+30}" font-size="11" font-weight="600" '
                     f'fill="#FFFFFF" text-anchor="middle">{num}</text>')
            o.append(f'<text x="{x+34}" y="{cy+33}" class="n-title" font-size="14" '
                     f'font-weight="600" fill="#111827">{_esc(t)}</text>')
            for k, ln in enumerate(lines):
                o.append(f'<text x="{x+MECH_PAD}" y="{cy+58+k*MECH_DESC_LH}" class="n-desc p-mech-desc" '
                         f'font-size="11.5" fill="#6B7280"><tspan>{_esc(ln)}</tspan></text>')
            o.append('</g>')
            x += w + MECH_GAP
        o.append('</g>')
        return ''.join(o)


# ========================= Golden / Benchmark 数据 =========================

def _tag_governance():
    return {'kind': 'governance', 'title': '安全与治理',
            'items': [
                {'t': '店铺级数据隔离', 'anchor_layer': 'L1'},
                {'t': '最小权限访问', 'span_layers': ['L1', 'L2']},
                {'t': '写操作必经审批', 'anchor_layer': 'L2'},
                {'t': '全链路审计追溯', 'span_layers': ['L3', 'L4']},
                {'t': '敏感数据脱敏', 'anchor_layer': 'L4', 'emph': True},
            ]}


def _g01():
    return ProductCanvas(
        title='跨境电商运营 Agent · 产品架构总览',
        subtitle='四层业务视图 · 横切安全与治理 · 产品能力分层总览（Overview）',
        rail=_tag_governance(),
        mechanism={'title': '核心设计机制',
                   'cards': [('①', '动静解耦', '确定性指标计算与 AI 生成严格分离，快慢链路互不拖累'),
                             ('②', '上下文工程', '按任务精准组装上下文，在控制成本的同时维持意图准确'),
                             ('③', '人机协同闭环', '高风险写操作全部经人工审批后执行，责任留人可追溯'),
                             ('④', '权限与数据隔离', '店铺级权限贯穿全链路，外部数据只读为主，写必须审批')],
                   },
    )


def build_operator_golden():
    spec = _g01()
    spec.add_layer('L1 · 用户触达与交互层', [
        {'t': '运营工作台', 'tag': ('规则', '#64748B'),
         'cards': ['核心经营指标看板', '库存与广告预算监控', '异常预警与待办通知']},
        {'t': '智能助手', 'tag': ('AI', '#8B5CF6'),
         'cards': ['自然语言经营咨询', '多轮上下文追问澄清', '方案建议与置信度解释']},
        {'t': 'HITL 人机审批', 'tag': ('人工', '#EA580C'),
         'cards': ['高风险操作审批队列', '写操作人工确认闸门', '审批留痕与任务审计']},
    ])
    spec.add_layer('L2 · 指标计算与智能诊断层', [
        {'t': '确定性指标计算', 'tag': ('规则', '#64748B'),
         'cards': ['GMV / 转化 / 退款指标', '快照期数据对账', '预算与消耗统计']},
        {'t': '智能诊断与归因', 'tag': ('AI', '#8B5CF6'),
         'cards': ['异常波动根因分析', '指标联动相关性解释', '经营健康度评分']},
        {'t': '受控执行与建议', 'tag': ('人工+AI', '#7C3AED'),
         'cards': ['可执行动作清单', '执行前的影响估算', '失败自动回滚预案']},
    ])
    spec.add_layer('L3 · 编排与模型支撑层', [
        {'t': '任务编排引擎', 'tag': ('AI', '#8B5CF6'),
         'cards': ['多智能体任务拆解', '上下文窗口按需组装', '工具调用并行调度']},
        {'t': '上下文工程', 'tag': ('AI', '#8B5CF6'),
         'cards': ['会话与指标上下文', '检索增强（RAG）', 'Token 成本控制']},
        {'t': '模型底座', 'tag': ('AI', '#8B5CF6'),
         'cards': ['大语言模型推理', '向量检索与重排', '意图与实体识别']},
    ])
    spec.add_layer('L4 · 数据与集成层', [
        {'t': '外部系统适配', 'tag': ('集成', '#64748B'),
         'cards': ['电商平台 API 适配', 'ERP / 库存 / 广告接入', '限流与重试降级']},
        {'t': '数据资产', 'tag': ('数据', '#64748B'),
         'cards': ['经营数据仓库', '指标血缘与口径', '数据质量巡检']},
        {'t': '审计与追溯', 'tag': ('治理', '#EA580C'),
         'cards': ['操作日志全链路留痕', '指标计算可复现', '问题样本回放']},
    ])
    return spec


def _g02():
    return ProductCanvas(
        title='跨境电商智能客服 · 产品架构总览',
        subtitle='四层业务总览架构 × 横切 6 大转人工治理 · 与系统工程实现架构互为承接与映射',
        rail={'kind': 'product_rule', 'title': '横切 · 6大转人工治理',
              'items': [
                  {'t': '① 主动转人工', 'sub': '用户显式要求找人类，0 阻拦立即转接', 'anchor_layer': 'L1'},
                  {'t': '② 追问衰减', 'sub': '连续 2 轮反问槽位仍不完整，防死锁转接', 'anchor_layer': 'L2'},
                  {'t': '③ 置信度不足', 'sub': 'RAG 相似度 <0.75 或意图分值相当，禁止猜测',
                   'span_layers': ['L3']},
                  {'t': '④ 高危写操作硬锁', 'sub': '退款改址赔偿零写权限，100% 结构化工单',
                   'span_layers': ['L2', 'L3']},
                  {'t': '⑤ 接口熔断降级', 'sub': 'ERP/TMS 超时或模型 500，优雅话术转人工',
                   'anchor_layer': 'L4'},
                  {'t': '⑥ 差评反思排障', 'sub': '点踩辱骂自动触发危机干预，主管级质检归因',
                   'span_layers': ['L3', 'L4'], 'emph': True},
              ]},
    )


def build_cs_golden():
    spec = _g02()
    spec.add_layer('L1 · 用户触达与全渠道接入层', [
        {'t': '独立站与渠道端', 'tag': ('渠道', '#2563EB'),
         'cards': ['独立站 Web / H5 咨询悬浮窗', '移动 App 嵌入式客服 SDK', '多平台买家消息中心接入']},
        {'t': '智能交互界面', 'tag': ('AI', '#8B5CF6'),
         'cards': ['自然语言多轮对话卡片', '结构化订单/物流轨迹渲染', '政策引用来源与依据展开']},
        {'t': '人机协同与坐席端', 'tag': ('人工', '#EA580C'),
         'cards': ['一键转接人工客服入口', '工单摘要与历史会话流转', '坐席辅助建议与快捷回复']},
    ])
    spec.add_layer('L2 · 智能网关与意图调度层', [
        {'t': 'Query 理解与槽位', 'tag': ('AI', '#8B5CF6'),
         'cards': ['实体抽取（订单号/商品/时间）', '多轮指代消解与上下文维护', '关键槽位缺失单轮反问补全']},
        {'t': '意图分类与链路路由', 'tag': ('路由', '#64748B'),
         'cards': ['36 个核心业务意图分类器', '动静链路分流判定（RAG/SQL）', '混合多意图并行并发调度']},
        {'t': '安全前置与情绪分析', 'tag': ('安全', '#EA580C'),
         'cards': ['敏感词过滤与超权数据阻断', '买家负向情绪识别（>0.85）', '6 大转人工前置策略判定']},
    ])
    spec.add_layer('L3 · 双核心业务与编排执行层', [
        {'t': 'RAG 知识检索链路', 'tag': ('AI', '#8B5CF6'),
         'cards': ['Milvus 密集向量检索（Top-20）', 'BM25 稀疏关键词精确倒排', 'BGE Rerank 重排与 Chunk 过滤']},
        {'t': '双链整合与风控校验', 'tag': ('风控', '#EA580C'),
         'cards': ['事实一致性检查与幻觉过滤', '模板化结构响应与证据绑定', '置信度评分（阈值 0.75 门禁）']},
        {'t': 'SQL 业务查询链路', 'tag': ('数据', '#64748B'),
         'cards': ['受限 Text-to-SQL 模板化生成', 'OMS / TMS 只读 API 适配', '租户权限与买家身份校验']},
    ])
    spec.add_layer('L4 · 数据底座与基础设施层', [
        {'t': '知识与内容底座', 'tag': ('知识', '#64748B'),
         'cards': ['商品规格·尺码对照·保养知识库', '促销活动规则·跨境税费政策', '售后退换货与客服 SOP 手册']},
        {'t': '结构化业务数据源', 'tag': ('数据', '#64748B'),
         'cards': ['OMS 订单状态与历史交易库', 'TMS 跨境物流与海关轨迹数据库', 'ERP 售后工单与退款流水中台']},
        {'t': '评测与可观测性', 'tag': ('质量', '#64748B'),
         'cards': ['OpenTelemetry 会话级 Trace 打点', '60 Case 结构化沙盘基准评测集', '7 层 Badcase 归因与排障池']},
    ])
    return spec


def build_neg_g01_as_dependency():
    spec = _g01()
    spec.add_layer('L1 · 用户触达与交互层', [
        {'t': '运营工作台', 'tag': ('规则', '#64748B'),
         'cards': ['核心经营指标看板', '库存与广告预算监控', '异常预警与待办通知']},
        {'t': '智能助手', 'tag': ('AI', '#8B5CF6'),
         'cards': ['自然语言经营咨询', '多轮上下文追问澄清', '方案建议与置信度解释']},
        {'t': 'HITL 人机审批', 'tag': ('人工', '#EA580C'),
         'cards': ['高风险操作审批队列', '写操作人工确认闸门', '审批留痕与任务审计']},
    ])
    spec.add_layer('L2 · 指标计算与智能诊断层', [
        {'t': '确定性指标计算', 'tag': ('规则', '#64748B'),
         'cards': ['GMV / 转化 / 退款指标', '快照期数据对账', '预算与消耗统计']},
        {'t': '智能诊断与归因', 'tag': ('AI', '#8B5CF6'),
         'cards': ['异常波动根因分析', '指标联动相关性解释', '经营健康度评分']},
        {'t': '受控执行与建议', 'tag': ('人工+AI', '#7C3AED'),
         'cards': ['可执行动作清单', '执行前的影响估算', '失败自动回滚预案']},
    ])
    spec.add_layer('L3 · 编排与模型支撑层', [
        {'t': '任务编排引擎', 'tag': ('AI', '#8B5CF6'),
         'cards': ['多智能体任务拆解', '上下文窗口按需组装', '工具调用并行调度']},
        {'t': '上下文工程', 'tag': ('AI', '#8B5CF6'),
         'cards': ['会话与指标上下文', '检索增强（RAG）', 'Token 成本控制']},
        {'t': '模型底座', 'tag': ('AI', '#8B5CF6'),
         'cards': ['大语言模型推理', '向量检索与重排', '意图与实体识别']},
    ])
    spec.add_layer('L4 · 数据与集成层', [
        {'t': '外部系统适配', 'tag': ('集成', '#64748B'),
         'cards': ['电商平台 API 适配', 'ERP / 库存 / 广告接入', '限流与重试降级']},
        {'t': '数据资产', 'tag': ('数据', '#64748B'),
         'cards': ['经营数据仓库', '指标血缘与口径', '数据质量巡检']},
        {'t': '审计与追溯', 'tag': ('治理', '#EA580C'),
         'cards': ['操作日志全链路留痕', '指标计算可复现', '问题样本回放']},
    ])
    spec.dependency_edges = [('智能助手', '检索增强（RAG）'), ('任务编排引擎', '外部系统适配'),
                             ('上下文工程', '向量检索与重排')]
    return spec


def build_unseen_rag():
    spec = ProductCanvas(
        title='企业级 RAG 知识问答平台 · 产品架构总览',
        subtitle='四层业务视图 · 横切企业安全与知识治理 · 面向企业内部知识问答',
        rail={'kind': 'governance', 'title': '知识安全与治理',
              'items': [
                  {'t': '细粒度权限隔离', 'anchor_layer': 'L1'},
                  {'t': '敏感内容脱敏', 'span_layers': ['L2']},
                  {'t': '引用须可溯源', 'anchor_layer': 'L3'},
                  {'t': '知识更新审批', 'anchor_layer': 'L4', 'emph': True},
              ]})
    for ltitle, groups in [
        ('L1 · 用户触达与查询层', [
            {'t': '多端查询入口', 'tag': ('入口', '#2563EB'), 'cards': ['Web / 桌面 / 移动端', '企业 IM 内嵌问答', '语音转写查询']},
            {'t': '查询理解', 'tag': ('AI', '#8B5CF6'), 'cards': ['问题改写与补全', '意图与实体识别', '查询语义检索']},
            {'t': '结果呈现', 'tag': ('UX', '#64748B'), 'cards': ['结构化片段卡片', '引用出处高亮', '流式生成回复']},
        ]),
        ('L2 · 知识检索与生成层', [
            {'t': '混合检索', 'tag': ('AI', '#8B5CF6'), 'cards': ['向量密集检索', '关键词稀疏检索', '重排融合排序']},
            {'t': '生成与校验', 'tag': ('风控', '#EA580C'), 'cards': ['受控生成', '事实一致性校验', '置信度门禁']},
            {'t': '多轮对话编排', 'tag': ('AI', '#8B5CF6'), 'cards': ['上下文维护', '指代消解', '澄清反问']},
        ]),
        ('L3 · 知识治理与运维层', [
            {'t': '知识入库流水线', 'tag': ('知识', '#64748B'), 'cards': ['文档解析与切分', '向量化与索引', '增量同步']},
            {'t': '权限与合规', 'tag': ('安全', '#EA580C'), 'cards': ['知识域细粒度授权', '密级与访问审计', '合规脱敏']},
            {'t': '质量监控', 'tag': ('质量', '#64748B'), 'cards': ['命中率 / 拒答率追踪', 'Badcase 回收', '评测集回归']},
        ]),
        ('L4 · 数据与基础设施层', [
            {'t': '知识数据源', 'tag': ('数据', '#64748B'), 'cards': ['知识库与文档中心', 'FAQ 与结构化条目', '外部授权资料']},
            {'t': '基础服务', 'tag': ('底座', '#64748B'), 'cards': ['向量数据库', '对象存储', '消息与任务队列']},
            {'t': '可观测性', 'tag': ('运维', '#64748B'), 'cards': ['链路追踪', '成本与用量统计', '告警与容量规划']},
        ])]:
        spec.add_layer(ltitle, groups)
    return spec


def build_unseen_qc():
    spec = ProductCanvas(
        title='AI 制造质检 · 产品架构总览',
        subtitle='感知-分析-决策-集成 四层业务视图 · 横切质量安全与闭环治理',
        rail={'kind': 'governance', 'title': '质量安全治理',
              'items': [
                  {'t': '缺陷标准分级', 'anchor_layer': 'L1'},
                  {'t': '误判责任追溯', 'span_layers': ['L2']},
                  {'t': '产线写权限管控', 'anchor_layer': 'L3'},
                  {'t': '模型再训练审批', 'anchor_layer': 'L4', 'emph': True},
              ]})
    for ltitle, groups in [
        ('L1 · 产线感知与数据采集层', [
            {'t': '在线监测', 'tag': ('感知', '#2563EB'), 'cards': ['高速相机实时采集', '尺寸 / 外观光学检测', '多工位同步触发']},
            {'t': '数据接入', 'tag': ('接入', '#64748B'), 'cards': ['PLC / MES 对接', '图像流预处理', '断流与缓存降级']},
            {'t': '现场展示', 'tag': ('UX', '#2563EB'), 'cards': ['实时良率看板', '缺陷图像标注回显', '产线报警弹窗']},
        ]),
        ('L2 · 视觉分析与判定层', [
            {'t': '缺陷识别', 'tag': ('AI', '#8B5CF6'), 'cards': ['小样本缺陷检测', '多缺陷类型分类', '置信度分级输出']},
            {'t': '判定规则引擎', 'tag': ('规则', '#64748B'), 'cards': ['标准卡阈值判定', 'AQL 抽样规则', '人工复判队列']},
            {'t': '根因分析', 'tag': ('AI', '#8B5CF6'), 'cards': ['缺陷关联工位归因', '批次级趋势预警', '参数组合影响推断']},
        ]),
        ('L3 · 决策与产线联动层', [
            {'t': '分级处置', 'tag': ('决策', '#EA580C'), 'cards': ['NG 拦截与放行', '停机 vs 降速策略', '不合格品隔离']},
            {'t': '工单联动', 'tag': ('集成', '#64748B'), 'cards': ['自动生成返修工单', 'MES 报工联动', '批次追溯绑定']},
            {'t': '人工复核', 'tag': ('人工', '#EA580C'), 'cards': ['AI 候选人工终审', '复核留痕', '误判回填优化']},
        ]),
        ('L4 · 数据与模型底座层', [
            {'t': '样本与标注', 'tag': ('数据', '#64748B'), 'cards': ['缺陷样本库', '标注工作台', '版本管理']},
            {'t': '模型生命周期', 'tag': ('AI', '#8B5CF6'), 'cards': ['训练与评估', '金标评测回归', '灰度与回滚']},
            {'t': '追溯与报告', 'tag': ('治理', '#EA580C'), 'cards': ['全链路质量追溯', '质检报告导出', '月度良率复盘']},
        ])]:
        spec.add_layer(ltitle, groups)
    return spec


def build_unseen_invest():
    spec = ProductCanvas(
        title='AI 投研助手 · 产品架构总览',
        subtitle='四层业务视图 · 横切合规风控与数据治理 · 面向研究与投资场景',
        rail={'kind': 'product_rule', 'title': '合规风控 · 关键守门',
              'items': [
                  {'t': '① 研报引用必溯源', 'sub': '关键数据须标注出处，禁止无依据断言', 'anchor_layer': 'L1'},
                  {'t': '② 预测偏差标注', 'sub': '收益预测必须附置信区间与回撤假设', 'anchor_layer': 'L2'},
                  {'t': '③ 内幕信息拦截', 'sub': '未公开敏感信息命中立即熔断', 'span_layers': ['L3']},
                  {'t': '④ 高风险工具锁', 'sub': '下单类动作强制人工确认', 'span_layers': ['L2', 'L3']},
                  {'t': '⑤ 数据时效校验', 'sub': '引用行情自动标注时点与重算', 'anchor_layer': 'L4', 'emph': True},
              ]})
    for ltitle, groups in [
        ('L1 · 研究交互与工作台层', [
            {'t': '议题研究工作台', 'tag': ('入口', '#2563EB'), 'cards': ['议题立项与跟踪', '研报创作工作区', '观点与草稿沉淀']},
            {'t': '对话式研报助手', 'tag': ('AI', '#8B5CF6'), 'cards': ['自然语言财务问答', '多轮论点追问', '结论可信度说明']},
            {'t': '推送与关注', 'tag': ('UX', '#64748B'), 'cards': ['行业 / 个股异动提醒', '财报季日历', '自选组合监控']},
        ]),
        ('L2 · 研究分析与推理层', [
            {'t': '数据洞察', 'tag': ('AI', '#8B5CF6'), 'cards': ['财务指标同比分析', '产业链上下游传导', '估值分位对比']},
            {'t': '推理与建模', 'tag': ('AI', '#8B5CF6'), 'cards': ['多源论据链构建', '情景假设推演', '风险因子识别']},
            {'t': '观点质检', 'tag': ('风控', '#EA580C'), 'cards': ['事实一致性核查', '时效性与更新提示', '禁限词合规检查']},
        ]),
        ('L3 · 工具与数据服务层', [
            {'t': '研究报告生成', 'tag': ('AI', '#8B5CF6'), 'cards': ['结构化研报模板', '图表自动生成', '参考索引自动标注']},
            {'t': '行情与智能体工具', 'tag': ('工具', '#64748B'), 'cards': ['行情快照服务', '财报解析智能体', 'Wind / 券商数据适配']},
            {'t': '投资动作支持', 'tag': ('集成', '#EA580C'), 'cards': ['组合回测', '风险敞口试算', '下单前置校验']},
        ]),
        ('L4 · 数据与合规底座层', [
            {'t': '数据资产', 'tag': ('数据', '#64748B'), 'cards': ['行情库 / 财报库', '公告与新闻库', '另类数据分析']},
            {'t': '合规审计', 'tag': ('合规', '#EA580C'), 'cards': ['全链路操作留痕', '引用溯源登记', '合规审批工作流']},
            {'t': '评测与可观测', 'tag': ('质量', '#64748B'), 'cards': ['研报质量盲评集', 'Badcase 复盘池', '服务可用性监控']},
        ])]:
        spec.add_layer(ltitle, groups)
    return spec


# ========================= Generalization Probes（RC3.2 P0-3）=========================
# 只加两个极小正例，证明 renderer 对非 3×3 Golden 的 2/3/4 列与不等卡数仍稳定出图。
# 这些是「合法布局长得依旧漂亮」的正向泛化证据，区别于 mutation 的「坏图被杀」。

def build_probe_gp01():
    """2 列层 + 2/4 卡混合：全部为 2 列（某组 2 卡、某组 4 卡）。"""
    spec = ProductCanvas(
        title='AI 客服知识问答 · 产品架构总览',
        subtitle='2 列能力域 × 2/4 卡混合 · 泛化探针 GP01 · 证明 renderer 不锁 3×3',
        rail={'kind': 'governance', 'title': '内容治理',
              'items': [
                  {'t': '知识域权限', 'anchor_layer': 'L1'},
                  {'t': '引用须溯源', 'span_layers': ['L2', 'L3']},
                  {'t': '更新审批', 'anchor_layer': 'L3', 'emph': True},
              ]},
        mechanism={'title': '核心设计机制',
                   'cards': [('A', '动静分流', '确定性检索结果与生成内容分离，结构卡片不参与 LLM 改写'),
                             ('B', '引用绑定', '每条回答绑定知识出处，溯源链完整可点击展开'),
                             ('C', '转人工闸门', '连续追问不命中或置信度不足时，自动转接人工坐席'),
                             ('D', '权限穿透', '知识域细粒度授权贯穿整条问答链路，越权零放行')]})
    for ltitle, groups in [
        ('L1 · 入口与问答层（2 列）', [
            {'t': '多端问答入口', 'tag': ('入口', '#2563EB'),
             'cards': ['Web / IM / 语音', '会话续接']},
            {'t': '对话式问答', 'tag': ('AI', '#8B5CF6'),
             'cards': ['自然语言提问', '多轮上下文追问', '澄清反问补全', '结构化引用卡片']},
        ]),
        ('L2 · 检索与生成层（2 列）', [
            {'t': '混合检索', 'tag': ('AI', '#8B5CF6'),
             'cards': ['向量密集检索', '关键词稀疏检索', '重排融合排序']},
            {'t': '生成与校验', 'tag': ('风控', '#EA580C'),
             'cards': ['受控生成', '事实一致性校验', '置信度门禁', '幻觉兜底降级']},
        ]),
        ('L3 · 治理与底座层（2 列）', [
            {'t': '知识治理', 'tag': ('治理', '#EA580C'),
             'cards': ['入库流水线', '权限与合规', '质量监控', '版本回滚']},
            {'t': '知识底座', 'tag': ('数据', '#64748B'),
             'cards': ['知识库 / FAQ', '向量索引']},
        ]),
    ]:
        spec.add_layer(ltitle, groups)
    return spec


def build_probe_gp02():
    """4 列层 + 不等卡数：L1/L3 为 4 列（2/3/3/2 与 2/2/3/4），L2 为 3 列。"""
    spec = ProductCanvas(
        title='AI 营销增长工作台 · 产品架构总览',
        subtitle='4 列能力域 × 不等卡数 · 泛化探针 GP02 · 证明 renderer 支持 2-4 列动态等分',
        rail={'kind': 'governance', 'title': '营销合规治理',
              'items': [
                  {'t': '素材合规', 'anchor_layer': 'L1'},
                  {'t': '预算红线', 'span_layers': ['L2', 'L3']},
                  {'t': '投放审批', 'anchor_layer': 'L2'},
                  {'t': '数据脱敏', 'anchor_layer': 'L3', 'emph': True},
              ]})
    for ltitle, groups in [
        ('L1 · 触点与活动层（4 列）', [
            {'t': '落地页', 'tag': ('端点', '#2563EB'), 'cards': ['活动页构建', 'AB 实验']},
            {'t': '广告投放', 'tag': ('外投', '#64748B'), 'cards': ['渠道排期', '预算控制', '素材下发']},
            {'t': '消息触达', 'tag': ('推送', '#8B5CF6'), 'cards': ['站内信', 'Email', '短信通道']},
            {'t': '活动引擎', 'tag': ('营销', '#EA580C'), 'cards': ['券码发放', '满减规则']},
        ]),
        ('L2 · 策略与转化层（3 列）', [
            {'t': '策略编排', 'tag': ('AI', '#8B5CF6'), 'cards': ['人群圈选', '智能出价', '触达时机']},
            {'t': '转化分析', 'tag': ('数据', '#64748B'), 'cards': ['漏斗归因', '转化率拆解', 'LTV 建模']},
            {'t': '效果风控', 'tag': ('风控', '#EA580C'), 'cards': ['羊毛党拦截', '预算异常告警', '素材违规拦截']},
        ]),
        ('L3 · 数据与合规底座层（4 列）', [
            {'t': '行为数据', 'tag': ('数据', '#64748B'), 'cards': ['埋点采集', '实时数仓']},
            {'t': '画像平台', 'tag': ('数据', '#64748B'), 'cards': ['用户标签', '人群包']},
            {'t': '合规审计', 'tag': ('合规', '#EA580C'), 'cards': ['操作留痕', '审批工作流', '引用登记']},
            {'t': '可观测性', 'tag': ('运维', '#64748B'), 'cards': ['链路追踪', '成本统计', '告警', '容量规划']},
        ]),
    ]:
        spec.add_layer(ltitle, groups)
    return spec


# ========================= Product Semantic IR（全保真 = 单一真源）=========================

def _tag_ir_mask(it):
    """把 rail item 的 dict 压回 IR 需要的字段，字符串/缺字段自动容错。"""
    m = {'title': it['t'] if isinstance(it, dict) else it}
    if isinstance(it, dict):
        if it.get('sub'):
            m['sub'] = it['sub']
        if it.get('anchor_layer'):
            m['anchor_layer'] = it['anchor_layer']
        if it.get('span_layers'):
            m['span_layers'] = it['span_layers']
        if it.get('emph'):
            m['emph'] = True
    return m


def _spec_to_ir(spec, cid, surface, kind, title):
    """全保真 Product Semantic IR：仅凭此 IR 即可用 render_product_from_ir 完整重建 SVG。
    不再像 RC3.1 的 _to_ir() 那样把 groups 塌缩成 [g['t']]、把 rail/mechanism 压成 count。"""
    rails = spec.rail.get('items', []) if spec.rail else []
    return {
        'diagram': {'type': 'architecture', 'presentation_grammar': 'capability_matrix',
                    'architecture_mode': 'product_capability', 'style': 'layered',
                    'title': title, 'subtitle': spec.subtitle,
                    'target_surface': surface, 'category': kind},
        'layers': [
            {'id': 'L%d' % (i + 1), 'title': l['title'],
             'groups': [
                 {'id': 'L%d-%s' % (i + 1, chr(65 + j)), 'title': g['t'],
                  'tag': ({'text': g['tag'][0], 'color': g['tag'][1]} if g.get('tag') else None),
                  'capabilities': [{'title': c} for c in g['cards']]}
                 for j, g in enumerate(l['groups'])]}
            for i, l in enumerate(spec.layers)],
        'cross_cutting': (None if not spec.rail else {
            'placement': 'right_rail', 'kind': spec.rail.get('kind'),
            'title': spec.rail.get('title', '横切治理'),
            'items': [_tag_ir_mask(it) for it in rails]}),
        'mechanism': (None if not spec.mechanism else {
            'title': spec.mechanism['title'],
            'cards': [{'number': n, 'title': t, 'description': d}
                      for (n, t, d) in spec.mechanism['cards']]}),
        'dependency_edges': [list(e) for e in getattr(spec, 'dependency_edges', [])],
        '_build': {'canonical': 'fig1' if cid in ('pg01', 'neg_p01') else ('fig2' if cid == 'pg02' else 'unseen')},
    }


def _canvas_from_ir(ir):
    """IR → ProductCanvas（RC3.2 生产入口：IR 是唯一真源，fixture 只产语义 dict）。"""
    d = ir['diagram']
    rr = ir.get('cross_cutting') or {}
    mech = ir.get('mechanism') or {}
    rail = None
    if rr.get('items'):
        rail = {'kind': rr.get('kind'), 'title': rr.get('title', '横切治理'), 'items': []}
        for it in rr['items']:
            itm = {'t': it['title']}
            if it.get('sub'):
                itm['sub'] = it['sub']
            if it.get('anchor_layer'):
                itm['anchor_layer'] = it['anchor_layer']
            if it.get('span_layers'):
                itm['span_layers'] = it['span_layers']
            if it.get('emph'):
                itm['emph'] = True
            rail['items'].append(itm)
    mechanism = None
    if mech.get('cards'):
        mechanism = {'title': mech.get('title', '核心设计机制'),
                     'cards': [(c['number'], c['title'], c['description'])
                               for c in mech['cards']]}
    spec = ProductCanvas(d['title'], d.get('subtitle', ''), rail=rail, mechanism=mechanism)
    for l in ir.get('layers', []):
        groups = [
            {'t': g['title'],
             'tag': (g['tag']['text'], g['tag']['color']) if g.get('tag') else None,
             'cards': [c['title'] for c in g.get('capabilities', [])]}
            for g in l.get('groups', [])]
        spec.add_layer(l['title'], groups)
    deps = ir.get('dependency_edges') or []
    if deps:
        spec.dependency_edges = [tuple(e) for e in deps]
    return spec


def render_product_from_ir(ir_path, out_svg):
    """正式生产入口：读 IR → 重建 Canvas → 渲染 SVG（IR→SVG 单向真值）。"""
    import yaml as _y
    ir = _y.safe_load(open(ir_path, encoding='utf-8')) or {}
    spec = _canvas_from_ir(ir)
    svg = spec.emit()
    with open(out_svg, 'w', encoding='utf-8') as f:
        f.write(svg)
    return out_svg


def _render_png(svg_path, png_path, width):
    import render_svg as R
    ok, rep = R.check_readability(svg_path, width)
    print(f"  visual gate {os.path.basename(svg_path)} -> target {width}: "
          f"readable={ok} design {rep['design_w']}x{rep['design_h']} scale {rep['scale']:.2f}")
    if not ok:
        raise SystemExit(f"visual gate FAIL: {rep['fail_reason']}")
    rsvg = shutil.which('rsvg-convert')
    subprocess.run([rsvg, '-b', 'white', '-w', str(width), svg_path, '-o', png_path], check=True)


CASES = [
    ('pg01', build_operator_golden, '跨境电商运营 Agent · 产品架构总览', 'golden'),
    ('pg02', build_cs_golden, '跨境电商智能客服 · 产品架构总览', 'golden'),
    ('pu1', build_unseen_rag, '企业级 RAG 知识问答平台 · 产品架构总览', 'unseen'),
    ('pu2', build_unseen_qc, 'AI 制造质检 · 产品架构总览', 'unseen'),
    ('pu3', build_unseen_invest, 'AI 投研助手 · 产品架构总览', 'unseen'),
    ('gp01', build_probe_gp01, 'AI 客服知识问答 · 产品架构总览（泛化探针 2 列）', 'golden'),
    ('gp02', build_probe_gp02, 'AI 营销增长工作台 · 产品架构总览（泛化探针 4 列）', 'golden'),
    ('neg_p01', build_neg_g01_as_dependency, '（反例）电商运营 · 产品能力被画成依赖图', 'negative'),
]
SURFACE_FOR = {'pg01': 'proposal', 'pg02': 'proposal', 'pu1': 'prd',
               'pu2': 'proposal', 'pu3': 'proposal',
               'gp01': 'prd', 'gp02': 'proposal', 'neg_p01': 'proposal'}


def _emit(cid, builder, title, kind, surface):
    spec = builder()
    os.makedirs(OUT, exist_ok=True)
    irp = os.path.join(OUT, cid + '.ir.yaml')
    import yaml
    ir_d = _spec_to_ir(spec, cid, surface, kind, title)
    with open(irp, 'w', encoding='utf-8') as f:
        yaml.safe_dump(ir_d, f, allow_unicode=True, sort_keys=False)
    # RC3.2 生产链路：SVG 一律由 IR 重建，fixture 只产语义 dict（IR→SVG 单向真值）
    svgp = os.path.join(OUT, cid + '.svg')
    render_product_from_ir(irp, svgp)
    from qa_product import check_surface_box_direct
    box_report = check_surface_box_direct(_svg_size(svgp), surface, irp)
    if not box_report.get('ok'):
        raise SystemExit(f"[surface_box] {cid}: {box_report['error']}")
    # RC3.2.1 SSOT：目标宽度一律从 diagram-contract.yaml 的 product_surfaces 读取，
    # 不在此重复硬编码（否则 contract 改一次、这里忘改即漂移）
    width = SURF[surface]['width']
    pngp = svgp.replace('.svg', '.png')
    _render_png(svgp, pngp, width)
    return svgp, pngp, irp, spec


def _svg_size(svp):
    s = open(svp, encoding='utf-8').read(20000)
    m = re.search(r'viewBox="\d+ \d+ (\d+) (\d+)"', s)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _roundtrip(cid, failsp):
    """P0-1 round-trip：仅凭 .ir.yaml 重建 SVG，须与已提交 .svg 逐字节一致且语义完整。"""
    import yaml as _y
    irp = os.path.join(OUT, cid + '.ir.yaml')
    svgp = os.path.join(OUT, cid + '.svg')
    if not (os.path.exists(irp) and os.path.exists(svgp)):
        failsp.append(f"[roundtrip:{cid}] 缺 IR 或 SVG")
        return
    ir = _y.safe_load(open(irp, encoding='utf-8')) or {}
    # 语义完整：capabilities / tag / rail items / mechanism 不得被塌缩成 count-only
    n_cap = sum(len(g.get('capabilities') or [])
                for l in ir.get('layers') or [] for g in l.get('groups') or [])
    n_rail = len((ir.get('cross_cutting') or {}).get('items') or [])
    mech = ir.get('mechanism') or {}
    if n_cap == 0:
        failsp.append(f"[roundtrip:{cid}] IR 丢失 capabilities（不可重建）")
        return
    # 用生产入口重建并逐字节比对
    tmp = os.path.join(OUT, '.roundtrip_' + cid + '.svg')
    render_product_from_ir(irp, tmp)
    ref = open(svgp, encoding='utf-8').read()
    got = open(tmp, encoding='utf-8').read()
    os.remove(tmp)
    if got != ref:
        failsp.append(f"[roundtrip:{cid}] IR 重建 SVG ≠ 提交 SVG（size {len(got)} vs {len(ref)}）")
    else:
        print(f"[roundtrip:{cid}] ok capabilities={n_cap} rail_items={n_rail} mech_cards={len(mech.get('cards') or [])} -> 字节一致")


def validate():
    import qa_product
    fails = 0
    fails_all = []
    for cid, builder, title, kind in CASES:
        svgp = os.path.join(OUT, cid + '.svg')
        irp = os.path.join(OUT, cid + '.ir.yaml')
        if not os.path.exists(svgp) or not os.path.exists(irp):
            print(f"[missing] {cid} not built; run build first")
            fails += 1
            continue
        issues = qa_product.run(irp, svgp)
        if kind == 'negative':
            if len(issues) == 0:
                print(f"[KILL-FAIL] negative {cid} expected FAIL but PASSED")
                fails += 1
            else:
                print(f"[killed] negative {cid}: {len(issues)} issues (as expected)")
        else:
            if len(issues) != 0:
                print(f"[FAIL] {cid}: {issues}")
                fails += 1
            else:
                print(f"[pass] {cid} qa_product=0")
        if kind != 'negative':
            _roundtrip(cid, fails_all)
    fails += len(fails_all)
    for msg in fails_all:
        print("[roundtrip-FAIL]", msg)
    if fails:
        print(f'=== product benchmark VALIDATE: {fails} FAIL ===')
        return 1
    print('=== product benchmark OK ===')
    return 0


def validate_product_ir(ir):
    """RC3.2.1 生产入口前置校验：IR 必须满足 capability_matrix 契约，否则 Hard Fail。"""
    errs = []
    if not isinstance(ir, dict) or not isinstance(ir.get('diagram'), dict):
        return ['[validate_product_ir] IR 缺 diagram 顶层']
    d = ir['diagram']
    if d.get('presentation_grammar') != 'capability_matrix':
        errs.append(f"[validate_product_ir] presentation_grammar 必须为 capability_matrix（当前 {d.get('presentation_grammar')}）")
    if d.get('architecture_mode') != 'product_capability':
        errs.append(f"[validate_product_ir] architecture_mode 必须为 product_capability（当前 {d.get('architecture_mode')}）")
    surf = d.get('target_surface')
    if surf not in ('prd', 'proposal', 'readme'):
        errs.append(f"[validate_product_ir] target_surface 仅限 prd|proposal|readme，deck 禁用（当前 {surf}）")
    # RC3.2.3 Schema Guard：Diagram 级语义字段必须落在 Product Renderer 真正支持的值域内。
    #   「IR 声明了但 Renderer 不消费、Validator 又不拒绝」＝契约空洞；契约不支持的输入直接拒绝，
    #   比 Renderer 偷偷猜（如无条件画右 Rail）更专业。
    if d.get('type') != 'architecture':
        errs.append(f"[validate_product_ir] diagram.type 必须为 architecture（当前 {d.get('type')!r}）")
    if d.get('style') != 'layered':
        errs.append(f"[validate_product_ir] diagram.style 必须为 layered（当前 {d.get('style')!r}）")
    layers = ir.get('layers') or []
    if not layers:
        errs.append('[validate_product_ir] 缺 layers')
    elif not (3 <= len(layers) <= 5):
        errs.append(f"[validate_product_ir] layers 应在 3–5 层（当前 {len(layers)}）")
    # RC3.2.3 P0: Product Layer IDs 锁死为 canonical L1..Ln——Renderer 按 ^L\d+$ 用位置寻层，
    #   _canvas_from_ir 会丢掉任意 id。允许 arbitrary id / 缺 id fallback = 「IR 说锚 ai，Renderer 没按 ai 画，
    #   QA 仍可能全绿」的真值漏洞 → 一律 Hard Fail，禁止自行补位。
    valid_ids = set()
    _exp_ids = ['L%d' % (i + 1) for i in range(len(layers))]
    _act_ids = [l.get('id') for l in layers]
    if any(not x for x in _act_ids):
        errs.append('[validate_product_ir] 每层必须显式声明 id（L1..Ln），不允许缺 id 自动 fallback')
    elif _act_ids != _exp_ids:
        errs.append(f"[validate_product_ir] 层 id 必须为连续 canonical L1..Ln（期望 {_exp_ids}，实际 {_act_ids}）")
    else:
        valid_ids = set(_act_ids)   # canonical 连续即唯一
    for i, l in enumerate(layers):
        if not l.get('title'):
            errs.append(f"[validate_product_ir] L{i+1} 缺 title")
        groups = l.get('groups') or []
        if not (2 <= len(groups) <= 4):
            errs.append(f"[validate_product_ir] L{i+1} 有 {len(groups)} 个能力域，须 ∈[2,4]")
        for g in groups:
            if not g.get('title'):
                errs.append(f"[validate_product_ir] L{i+1} 某 group 缺 title")
            caps = g.get('capabilities') or []
            if not caps:
                errs.append(f"[validate_product_ir] group「{g.get('title')}」缺 capabilities")
            elif not (2 <= len(caps) <= 4):
                errs.append(f"[validate_product_ir] group「{g.get('title')}」{len(caps)} 张能力卡，须 ∈[2,4]")
    deps = ir.get('dependency_edges') or []
    if deps:
        errs.append('[validate_product_ir] capability_matrix 铁律：dependency_edges 必须为空（=0）')
    # RC3.2.2 P1：cross_cutting = 产品 v1.1 必填且 ≥1 item（与 qa_product 的「缺 Right Rail = FAIL」统一，
    #   不再写「可空」——那份可空只是 system 的 dependency_graph 才允许）。
    rr = ir.get('cross_cutting')
    if not isinstance(rr, dict) or not (rr.get('items') or []):
        errs.append('[validate_product_ir] 产品 v1.1 要求 cross_cutting 右侧治理 Rail 且 ≥1 item')
    else:
        # RC3.2.3 Schema Guard：Renderer 无条件画在右 Rail；IR 若声明其他 placement/kind 即契约空洞 → 拒绝。
        if rr.get('placement') != 'right_rail':
            errs.append(f"[validate_product_ir] cross_cutting.placement 必须为 right_rail"
                        f"（Product Renderer 只画右侧 Rail；当前 {rr.get('placement')!r}）")
        if rr.get('kind') not in ('governance', 'product_rule'):
            errs.append(f"[validate_product_ir] cross_cutting.kind 仅限 governance|product_rule"
                        f"（当前 {rr.get('kind')!r}）")
        for it in rr.get('items') or []:
            if not isinstance(it, dict) or not it.get('title'):
                errs.append('[validate_product_ir] rail item 须为带 title 的对象')
                continue
            a = it.get('anchor_layer')
            sp = it.get('span_layers')
            has_a = bool(a)
            has_sp = sp is not None and len(sp) > 0
            if has_a == has_sp:
                errs.append(f"[validate_product_ir] rail item「{it.get('title')}」须给 "
                            f"anchor_layer 或 span_layers 二选一（不能既给/都给空）")
                continue
            # RC3.2.2 P0-3 referential integrity：layer 引用必须真实存在，禁止偷偷 fallback。
            if has_a and a not in valid_ids:
                errs.append(f"[validate_product_ir] rail item「{it.get('title')}」anchor_layer={a!r} "
                            f"不存在（合法层 {sorted(valid_ids)}）")
            if has_sp:
                bad = [s for s in sp if s not in valid_ids]
                if bad:
                    errs.append(f"[validate_product_ir] rail item「{it.get('title')}」span_layers 含不存在层 "
                                f"{bad}（合法层 {sorted(valid_ids)}）")
    # RC3.2.2 P1：mechanism 存在时 v1.1 固定 4 卡（Renderer 按 /4 等分宽；5 张会穿出主内容）
    mech = ir.get('mechanism')
    if mech:
        mc = (mech.get('cards') or [])
        if len(mc) != 4:
            errs.append(f"[validate_product_ir] mechanism 存在时必须恰好 4 张机制卡（当前 {len(mc)}）——"
                        f"v1.1 固定 4 卡布局，5+ 会穿出主内容；v1.2 再做 2/3/4 动态")
    return errs


def render_product_entry(ir_path, out_prefix):
    """RC3.2.1 一键生产入口：IR 校验 → SVG → qa_product → contract surface → 目标尺寸 PNG。
    调用方不必自己拼 QA / width / PNG；任一环节问题 → exit 非 0（Hard Fail）。"""
    import yaml as _y
    ir = _y.safe_load(open(ir_path, encoding='utf-8')) or {}
    errs = validate_product_ir(ir)
    if errs:
        for e in errs:
            print(e)
        print(f"[render_product_entry] IR 校验 FAIL：{ir_path}")
        return 1
    surface = ir['diagram']['target_surface']
    os.makedirs(os.path.dirname(out_prefix) or '.', exist_ok=True)
    svgp = out_prefix + '.svg'
    pngp = out_prefix + '.png'
    irp = out_prefix + '.ir.yaml'          # RC3.2.2 P1：交付三件套 SVG+PNG+IR，保存 IR 原件
    render_product_from_ir(ir_path, svgp)
    import qa_product as Q
    issues = Q.run(ir_path, svgp)
    if issues:
        for i in issues:
            print(f"  [qa] {i}")
        print(f"[render_product_entry] qa_product FAIL：{len(issues)} issue，{ir_path}")
        return 1
    box = Q.check_surface_box_direct(_svg_size(svgp), surface, ir_path)
    if not box.get('ok'):
        print(f"[render_product_entry] surface_box FAIL：{box.get('error')}")
        return 1
    width = SURF[surface]['width']
    _render_png(svgp, pngp, width)
    import shutil as _sh
    _sh.copyfile(ir_path, irp)
    print(f"[render_product_entry] OK -> {svgp} / {pngp} / {irp} (surface={surface} width={width})")
    return 0


def main():
    import sys as _s
    argv = _s.argv[1:]
    if '--from-ir' in argv:
        name = argv[argv.index('--from-ir') + 1] if argv.index('--from-ir') + 1 < len(argv) else ''
        out = None
        if '--out' in argv:
            out = argv[argv.index('--out') + 1] if argv.index('--out') + 1 < len(argv) else None
        if not name:
            print('usage: build_product.py --from-ir <input.ir.yaml> --out <prefix>')
            return 2
        if out is None:
            base = os.path.splitext(os.path.basename(name))[0]
            out = os.path.join(OUT, base)
        return render_product_entry(name, out)
    if '--validate' in argv:
        return validate()
    for cid, builder, title, kind in CASES:
        surf = SURFACE_FOR[cid]
        if surf not in ('proposal', 'prd', 'readme'):
            surf = 'proposal'
            SURFACE_FOR[cid] = surf
        svgp, pngp, irp, spec = _emit(cid, builder, title, kind, surf)
        print(f"[built] {cid} -> {os.path.basename(svgp)} surface={surf}")
    print('--- product benchmark built ---')
    return main_validate()


def main_validate():
    return validate()


if __name__ == '__main__':
    sys.exit(main())