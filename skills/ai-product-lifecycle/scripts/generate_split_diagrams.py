#!/usr/bin/env python3
"""
总-分三图生成器 · 视觉级排版重构版（彻底消除卡片/胶囊重叠 + 100% 边中点合法锚点）
"""

import argparse
from pathlib import Path

DEFS = """\
  <defs>
    <filter id="cs" x="-6%" y="-6%" width="112%" height="118%">
      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.07"/>
    </filter>
    <marker id="ag" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#64748b"/>
    </marker>
    <marker id="ab" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#2563eb"/>
    </marker>
    <marker id="ar" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#ef4444"/>
    </marker>
    <marker id="ao" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#ea580c"/>
    </marker>
    <style>
      text { font-family: -apple-system,"PingFang SC","Microsoft YaHei",sans-serif; }
      .tt  { font-size:22px; font-weight:800; fill:#0f172a; text-anchor:middle; }
      .ts  { font-size:11px; fill:#64748b; text-anchor:middle; }
      .lh  { font-size:14px; font-weight:700; text-anchor:middle; dominant-baseline:middle; }
      .ls  { font-size:10px; fill:#64748b; text-anchor:middle; dominant-baseline:middle; }
      .pn2 { font-size:11px; font-weight:700; fill:#334155; }
      .pg  { font-size:10px; fill:#64748b; }
      .bt  { font-size:12.5px; font-weight:700; fill:#1e293b; text-anchor:middle; dominant-baseline:middle; }
      .bd  { font-size:10.5px; fill:#64748b; text-anchor:middle; dominant-baseline:middle; }
      .dt  { font-size:12px; font-weight:700; fill:#92400e; text-anchor:middle; dominant-baseline:middle; }
      .dd  { font-size:10px; font-weight:500; fill:#b45309; text-anchor:middle; dominant-baseline:middle; }
      .el  { font-size:10.5px; font-weight:600; text-anchor:middle; dominant-baseline:middle; }
      .sb  { font-size:10px; font-weight:700; fill:#ffffff; text-anchor:middle; dominant-baseline:middle; }
      .ref { font-size:10px; fill:#7c3aed; font-weight:600; text-anchor:middle; dominant-baseline:middle; font-style:italic; }
      .lg  { font-size:10.5px; fill:#334155; }
      .cg  { fill:none; stroke:#64748b; stroke-width:1.8; marker-end:url(#ag); }
      .cb  { fill:none; stroke:#2563eb; stroke-width:2; marker-end:url(#ab); }
      .erd { fill:none; stroke:#ef4444; stroke-width:1.8; stroke-dasharray:5 3; marker-end:url(#ar); }
      .otd { fill:none; stroke:#ea580c; stroke-width:1.8; stroke-dasharray:5 3; marker-end:url(#ao); }
      .dta { fill:none; stroke:#94a3b8; stroke-width:1.8; stroke-dasharray:5 3; marker-end:url(#ag); }
    </style>
  </defs>"""


class Node:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = float(x), float(y), float(w), float(h)

    @property
    def cx(self): return self.x + self.w / 2.0
    @property
    def cy(self): return self.y + self.h / 2.0
    @property
    def top(self):   return (self.cx, self.y)
    @property
    def bot(self):   return (self.cx, self.y + self.h)
    @property
    def left(self):  return (self.x, self.cy)
    @property
    def right(self): return (self.x + self.w, self.cy)


class Dmd:
    def __init__(self, cx, cy, hw, hh):
        self.cx, self.cy, self.hw, self.hh = float(cx), float(cy), float(hw), float(hh)

    @property
    def top(self):   return (self.cx, self.cy - self.hh)
    @property
    def bot(self):   return (self.cx, self.cy + self.hh)
    @property
    def left(self):  return (self.cx - self.hw, self.cy)
    @property
    def right(self): return (self.cx + self.hw, self.cy)


def card(n, fill, stroke, title, desc1="", desc2=""):
    cx = n.cx
    if desc1 and desc2:
        ty, d1y, d2y = n.cy - 10, n.cy + 4, n.cy + 18
    elif desc1:
        ty, d1y, d2y = n.cy - 7, n.cy + 9, None
    else:
        ty, d1y, d2y = n.cy, None, None
    s  = f'  <rect x="{n.x:.0f}" y="{n.y:.0f}" width="{n.w:.0f}" height="{n.h:.0f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.2" filter="url(#cs)"/>\n'
    s += f'  <text x="{cx:.0f}" y="{ty:.0f}" class="bt">{title}</text>\n'
    if d1y: s += f'  <text x="{cx:.0f}" y="{d1y:.0f}" class="bd">{desc1}</text>\n'
    if d2y: s += f'  <text x="{cx:.0f}" y="{d2y:.0f}" class="bd">{desc2}</text>\n'
    return s


def pill(n, fill, stroke, text, color="#ffffff"):
    rx = n.h / 2.0
    s  = f'  <rect x="{n.x:.0f}" y="{n.y:.0f}" width="{n.w:.0f}" height="{n.h:.0f}" rx="{rx:.0f}" fill="{fill}" stroke="{stroke}" stroke-width="1.2" filter="url(#cs)"/>\n'
    s += f'  <text x="{n.cx:.0f}" y="{n.cy:.0f}" class="bt" fill="{color}" text-anchor="middle" dominant-baseline="middle">{text}</text>\n'
    return s


def start_cap(n, fill, stroke, main_text, badge_text):
    rx = n.h / 2.0
    bw = 52.0
    bx = n.x + n.w - bw - 6.0
    s  = f'  <rect x="{n.x:.0f}" y="{n.y:.0f}" width="{n.w:.0f}" height="{n.h:.0f}" rx="{rx:.0f}" fill="{fill}" stroke="{stroke}" stroke-width="1.2" filter="url(#cs)"/>\n'
    s += f'  <text x="{n.x + (n.w - bw)/2.0:.0f}" y="{n.cy:.0f}" class="bt" fill="#ffffff" text-anchor="middle" dominant-baseline="middle">{main_text}</text>\n'
    s += f'  <rect x="{bx:.0f}" y="{n.y+5:.0f}" width="{bw:.0f}" height="{n.h-10:.0f}" rx="{(n.h-10)/2.0:.0f}" fill="rgba(255,255,255,0.25)"/>\n'
    s += f'  <text x="{bx+bw/2.0:.0f}" y="{n.cy:.0f}" class="sb">{badge_text}</text>\n'
    return s


def dmd_svg(d, fill, stroke, title, sub=""):
    pts = f"{d.cx:.0f},{d.cy-d.hh:.0f} {d.cx+d.hw:.0f},{d.cy:.0f} {d.cx:.0f},{d.cy+d.hh:.0f} {d.cx-d.hw:.0f},{d.cy:.0f}"
    s  = f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.2" filter="url(#cs)"/>\n'
    if sub:
        s += f'  <text x="{d.cx:.0f}" y="{d.cy-6:.0f}" class="dt">{title}</text>\n'
        s += f'  <text x="{d.cx:.0f}" y="{d.cy+10:.0f}" class="dd">{sub}</text>\n'
    else:
        s += f'  <text x="{d.cx:.0f}" y="{d.cy:.0f}" class="dt">{title}</text>\n'
    return s


def badge(x, y, w, h, color, text):
    rx = h / 2.0
    return (f'  <rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{rx:.0f}" fill="{color}"/>\n'
            f'  <text x="{x+w/2.0:.0f}" y="{y+h/2.0:.0f}" class="sb">{text}</text>\n')


def lbl(x, y, w, h, stroke, text, fc="#2563eb"):
    return (f'  <rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="4" fill="#ffffff" stroke="{stroke}" stroke-width="1"/>\n'
            f'  <text x="{x+w/2.0:.0f}" y="{y+h/2.0:.0f}" class="el" fill="{fc}">{text}</text>\n')


def ref_b(cx, y, text="→ 见详图"):
    w = 78.0
    x = cx - w / 2.0
    return (f'  <rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{20:.0f}" rx="4" fill="#ede9fe" stroke="#7c3aed" stroke-width="1"/>\n'
            f'  <text x="{cx:.0f}" y="{y+10:.0f}" class="ref">{text}</text>\n')


def lane(x, yt, w, H, hdr, bgc, bdc, title, sub, tc):
    h = H - yt
    cx = x + w / 2.0
    s  = f'  <rect x="{x:.0f}" y="{yt:.0f}" width="{w:.0f}" height="{h:.0f}" rx="8" fill="#ffffff" stroke="{bdc}" stroke-width="1.2"/>\n'
    s += f'  <rect x="{x:.0f}" y="{yt:.0f}" width="{w:.0f}" height="{hdr:.0f}" rx="8" fill="{bgc}"/>\n'
    s += f'  <rect x="{x:.0f}" y="{yt+hdr-6:.0f}" width="{w:.0f}" height="6" fill="{bgc}"/>\n'
    s += f'  <line x1="{x:.0f}" y1="{yt+hdr:.0f}" x2="{x+w:.0f}" y2="{yt+hdr:.0f}" stroke="{bdc}" stroke-width="1.2"/>\n'
    s += f'  <text x="{cx:.0f}" y="{yt+hdr/2.0-6:.0f}" class="lh" fill="{tc}">{title}</text>\n'
    s += f'  <text x="{cx:.0f}" y="{yt+hdr/2.0+10:.0f}" class="ls">{sub}</text>\n'
    return s


def band(x, y, w, h, acc, title, goal):
    s  = f'  <rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="4" fill="#f1f5f9"/>\n'
    s += f'  <rect x="{x:.0f}" y="{y:.0f}" width="4" height="{h:.0f}" fill="{acc}"/>\n'
    s += f'  <text x="{x+12:.0f}" y="{y+h/2.0:.0f}" class="pn2">{title}</text>\n'
    s += f'  <text x="360" y="{y+h/2.0:.0f}" class="pg">{goal}</text>\n'
    return s


def o(p_start, p_end, cls, *via):
    """
    Orthogonal path connection strictly between two (x, y) tuples.
    """
    x1, y1 = p_start
    x2, y2 = p_end
    pts = f"M {x1:.0f} {y1:.0f}"
    for vx, vy in via:
        pts += f" L {vx:.0f} {vy:.0f}"
    pts += f" L {x2:.0f} {y2:.0f}"
    return f'  <path d="{pts}" class="{cls}"/>\n'


def leg_lines(y, items):
    s = ""
    for x0, stroke, dash, mend, label in items:
        d = f' stroke-dasharray="{dash}"' if dash else ""
        s += f'  <line x1="{x0:.0f}" y1="{y:.0f}" x2="{x0+44:.0f}" y2="{y:.0f}" stroke="{stroke}" stroke-width="1.8"{d} marker-end="url({mend})"/>\n'
        s += f'  <text x="{x0+52:.0f}" y="{y:.0f}" class="lg">{label}</text>\n'
    return s


# ══════════════════════════════════════════════════════════════════════════════
#  1. 主图（端到端 7 阶段全景）· 1400 × 1480 px
# ══════════════════════════════════════════════════════════════════════════════
def build_main():
    W, H = 1400, 1480
    LT = 72; HDR = 44
    LLX = [50, 375, 700, 1025]
    LW  = [310, 310, 310, 325]
    
    PB  = [116, 276, 436, 596, 816, 1016, 1236]
    BH  = 26

    s  = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">\n'
    s += DEFS
    s += f'  <rect width="{W}" height="{H}" fill="#f8fafc"/>\n'
    s += f'  <text x="700" y="38" class="tt">跨境电商运营 Agent · 端到端全景状态机泳道图</text>\n'
    s += f'  <text x="700" y="58" class="ts">意图澄清 · 数据拉取 · 计算归因 · 决策风控 · 审批确认 · 执行回读 · 效果归档 · 共 7 阶段</text>\n'

    for x, w, (bgc, bdc, t, sub, tc) in zip(LLX, LW, [
        ("#eff6ff","#bfdbfe","1 · 一线运营人员",  "发起需求 · 确认 · 撤回决策","#1e40af"),
        ("#eff6ff","#bfdbfe","2 · Agent 编排引擎","意图解析 · 归因 · 超时","#1e40af"),
        ("#f0fdf4","#bbf7d0","3 · 确定性计算层",  "指标计算 · 规则引擎","#166534"),
        ("#f1f5f9","#cbd5e1","4 · 数据与业务系统","进销存 · 改价 · 回读","#334155"),
    ]):
        s += lane(x, LT, w, H - 90, HDR, bgc, bdc, t, sub, tc)

    for yb, (acc, ttl, goal) in zip(PB, [
        ("#3b82f6","阶段 1 · 意图澄清",   "目标：澄清到可执行参数 · 操作权限校验"),
        ("#3b82f6","阶段 2 · 数据拉取",   "目标：取到可用明细 · 充分性评估"),
        ("#3b82f6","阶段 3 · 计算归因",   "目标：可信归因 · 低置信度降级只读"),
        ("#ea580c","阶段 4 · 决策风控",   "目标：结论分型 + 5 道规则拦截   → 见详图 A"),
        ("#ea580c","阶段 5 · 审批确认",   "目标：人工确认 · 超时/取消互斥分支"),
        ("#ea580c","阶段 6 · 执行回读",   "目标：幂等改价 · 回读确认 · 乐观锁回滚   → 见详图 B"),
        ("#16a34a","阶段 7 · 效果归档",   "目标：度量调价效果 · 全程留痕"),
    ]):
        s += band(50, yb, 1300, BH, acc, ttl, goal)

    # ── 阶段 1 ──
    n_st   = Node(80,  154, 250, 38)
    n_par  = Node(405, 154, 250, 48)
    n_slot = Node(80,  222, 250, 42)
    n_asm  = Node(405, 222, 250, 42)

    s += start_cap(n_st, "#2563eb","#1d4ed8","● 发起排查任务","已创建")
    s += card(n_par, "#eff6ff","#2563eb","解析排查意图与提取参数","店铺 · 商品 · 时间 · 操作权限")
    s += badge(157, n_slot.y-20, 96, 18, "#7c3aed","⏸ 等待补槽")
    s += card(n_slot, "#fff7ed","#ea580c","追问补全槽位信息","规格 · 站点 · 调价权限")
    s += card(n_asm, "#f0fdf4","#16a34a","组装任务 · 持 SKU 写锁","状态落库 · 同 SKU 互斥")
    s += badge(607, n_asm.y+8, 40, 18, "#16a34a","规则")

    s += o(n_st.right, n_par.left, "cb", (330, n_st.cy), (330, n_par.cy))
    s += lbl(334, n_st.cy-10, 56, 20, "#2563eb","交 Agent")
    s += o(n_par.bot, n_asm.top, "cb")
    s += lbl(n_asm.top[0]+4, n_asm.top[1]-20, 64, 20, "#2563eb","参数完整")
    s += o(n_par.left, n_slot.right, "cb", (330, n_par.cy), (330, n_slot.cy))
    s += lbl(337, n_par.cy-10, 64, 20, "#2563eb","缺失信息")
    s += o(n_slot.top, n_par.left, "dta", (n_slot.cx, n_par.cy))

    # P1 → P2
    n_ftch = Node(1062, 314, 250, 44)
    s += o(n_asm.right, n_ftch.top, "cb", (n_ftch.cx, n_asm.cy))
    s += lbl(730, n_asm.cy-10, 130, 20, "#2563eb","调度拉取进销存+广告")

    # ── 阶段 2 ──
    s += badge(1139, n_ftch.y-20, 96, 18, "#7c3aed","⏸ 等待数据")
    s += card(n_ftch, "#f8fafc","#94a3b8","拉取进销存与广告数据","多仓库存 · 历史销量 · 广告明细")
    n_suf = Node(730, 314, 250, 44)
    s += card(n_suf, "#f0fdf4","#16a34a","数据充分性校验","新品无历史 → 标低置信度")
    s += badge(933, n_suf.y+8, 40, 18, "#16a34a","规则")

    s += o(n_ftch.left, n_suf.right, "dta")
    s += lbl(n_suf.right[0]+4, n_suf.cy-10, 58, 20, "#64748b","回传明细","#64748b")

    n_ftail = Node(1062, 380, 250, 38)
    s += o(n_ftch.bot, n_ftail.top, "erd")
    s += lbl(n_ftail.cx-40, n_ftch.bot[1]+3, 80, 20, "#ef4444","拉取失败","#ef4444")
    s += pill(n_ftail, "#64748b","#475569","✕ 转人工（拉取超限）")

    n_rpt2  = Node(80, 380, 250, 42)
    s += card(n_rpt2, "#f8fafc","#94a3b8","生成排查报表","低置信度标记 · 风险卡片")
    s += o(n_suf.left, n_rpt2.top, "cb", (n_rpt2.cx, n_suf.cy))
    s += lbl(230, n_suf.cy-10, 50, 20, "#2563eb","不足")

    # ── 阶段 3 ──
    n_calc = Node(730, 474, 250, 44)
    s += o(n_suf.bot, n_calc.top, "cb")
    s += lbl(n_calc.top[0]+4, n_suf.bot[1]+4, 64, 20, "#2563eb","数据可用")
    s += card(n_calc, "#f0fdf4","#16a34a","确定性指标计算","加权日销 · 周转天数 · ACOS")
    s += badge(933, n_calc.y+8, 40, 18, "#16a34a","规则")

    n_att = Node(405, 474, 250, 44)
    s += card(n_att, "#eff6ff","#2563eb","业务指标异常归因","双层漏斗 · 输出置信度")
    s += o(n_calc.left, n_att.right, "dta")

    n_rpt3 = Node(80, 474, 250, 44)
    s += card(n_rpt3, "#f8fafc","#94a3b8","生成排查报表","低置信度标记 · 风险卡片")
    s += o(n_att.left, n_rpt3.right, "cb")
    s += lbl(335, n_att.cy-10, 64, 20, "#2563eb","低置信度")
    
    n_rpt3e = Node(80, 538, 250, 38)
    s += o(n_rpt3.bot, n_rpt3e.top, "cg")
    s += pill(n_rpt3e, "#16a34a","#15803d","✓ 已成功：报表已输出")

    # ── 阶段 4 ──
    dm4 = Dmd(530, 650, 100, 32)
    s += o(n_att.bot, dm4.top, "cb")
    s += lbl(dm4.top[0]+4, n_att.bot[1]+4, 72, 20, "#2563eb","置信度达标")
    s += dmd_svg(dm4, "#fef3c7","#d97706","归因结论类型？","断货/价格/无异常")

    # 无异常 -> L1 胶囊 (y=631)
    n_noa = Node(80, 631, 250, 38)
    s += o(dm4.left, n_noa.right, "cb")
    s += lbl(340, n_noa.cy-10, 50, 20, "#2563eb","无异常")
    s += pill(n_noa, "#16a34a","#15803d","✓ 已成功：排查完成")

    # 价格问题 -> 规则引擎 (L3 y=625)
    n_re = Node(730, 625, 250, 50)
    s += card(n_re, "#f0fdf4","#16a34a","调价风控规则引擎","保本价 · 竞品 · 频控 · 幅度")
    s += badge(933, n_re.y+8, 40, 18, "#16a34a","规则")
    s += ref_b(n_re.cx, n_re.bot[1]+6, "→ 见详图 A")
    s += o(dm4.right, n_re.left, "cb")
    s += lbl(640, n_re.cy-10, 62, 20, "#2563eb","价格问题")

    # 违反 -> L1 拦截卡片与胶囊
    n_blk  = Node(80, 700, 250, 42)
    n_blke = Node(80, 758, 250, 38)
    s += card(n_blk, "#fef2f2","#ef4444","拦截改价并告警","附违反项 · 建议转人工")
    s += o(n_re.left, n_blk.right, "erd", (655, n_re.cy), (655, n_blk.cy))
    s += lbl(390, n_blk.cy-10, 42, 20, "#ef4444","违反","#ef4444")
    s += o(n_blk.bot, n_blke.top, "cg")
    s += pill(n_blke, "#ef4444","#dc2626","✕ 结束：超限拦截")

    # ── 阶段 5 ──
    n_conf = Node(80, 856, 250, 50)
    s += o(n_re.bot, n_conf.right, "cb", (n_re.cx, n_conf.cy))
    s += lbl(480, n_conf.cy-10, 130, 20, "#2563eb","通过 · 交运营确认")

    s += badge(157, n_conf.y-20, 96, 18, "#7c3aed","⏸ 等待审批")
    s += card(n_conf, "#fff7ed","#f97316","弹出调价确认卡片","SKU · 原价→新价 · 归因摘要")

    n_tout = Node(405, 936, 250, 38)
    s += o(n_conf.left, n_tout.top, "otd",
           (64, n_conf.cy), (64, n_tout.top[1]), (n_tout.cx, n_tout.top[1]))
    s += lbl(180, n_conf.cy+4, 120, 20, "#ea580c","审批超时 30min","#ea580c")
    s += pill(n_tout, "#64748b","#475569","✕ 结束：确认超时")

    n_canc = Node(80, 936, 250, 38)
    s += o(n_conf.bot, n_canc.top, "cg")
    s += lbl(n_canc.cx+4, n_conf.bot[1]+4, 44, 20, "#64748b","取消","#64748b")
    s += pill(n_canc, "#64748b","#475569","✓ 结束：人工取消")

    # ── 阶段 6 ──
    n_lock = Node(730, 1056, 250, 44)
    s += o(n_conf.right, n_lock.top, "cb", (n_lock.cx, n_conf.cy))
    s += lbl(460, n_conf.cy-10, 130, 20, "#2563eb","确认 · 交锁与幂等校验")
    s += card(n_lock, "#f0fdf4","#16a34a","校验 SKU 锁与幂等键","乐观锁条件写 · 崩溃可恢复")
    s += badge(933, n_lock.y+8, 40, 18, "#16a34a","规则")

    n_prc = Node(1062, 1056, 250, 44)
    s += card(n_prc, "#eff6ff","#2563eb","调用业务系统改价","含操作人 · 幂等键 · API")
    s += o(n_lock.right, n_prc.left, "cb")

    n_rb = Node(1062, 1128, 250, 44)
    s += card(n_rb, "#f0fdf4","#22c55e","回读确认平台实际价","成功/失败均回读")
    s += badge(1265, n_rb.y+8, 40, 18, "#16a34a","规则")
    s += ref_b(n_rb.cx, n_rb.bot[1]+6, "→ 见详图 B")
    s += o(n_prc.bot, n_rb.top, "cg")

    n_fterm = Node(405, 1128, 250, 38)
    s += o(n_prc.right, n_fterm.top, "erd",
           (1325, n_prc.cy), (1325, n_fterm.top[1]), (n_fterm.cx, n_fterm.top[1]))
    s += lbl(1240, n_prc.cy-10, 70, 20, "#ef4444","失败/超时","#ef4444")
    s += pill(n_fterm, "#64748b","#475569","⏸ 转人工对账")

    n_efail = Node(730, 1128, 250, 38)
    s += o(n_rb.left, n_efail.right, "erd", (n_rb.left[0], n_efail.cy))
    s += lbl(1000, n_efail.cy-10, 50, 20, "#ef4444","未生效","#ef4444")
    s += pill(n_efail, "#ef4444","#dc2626","✕ 结束：执行失败")

    n_rev = Node(80, 1128, 250, 44)
    s += badge(157, n_rev.y-20, 96, 18, "#7c3aed","⏸ 撤回窗口")
    s += card(n_rev, "#fff7ed","#f97316","改价生效 · 开启撤回窗口","线上同步 · 快照 · 10 分钟")
    s += o(n_rb.bot, n_rev.right, "cb", (n_rb.cx, n_rev.cy+14), (n_rev.right[0], n_rev.cy+14))
    s += lbl(450, n_rev.cy+4, 160, 20, "#2563eb","已生效 · 开启撤回窗口")

    # ── 阶段 7 ──
    n_trk = Node(730, 1276, 250, 44)
    s += o(n_rev.right, n_trk.left, "cb", (n_rev.right[0]+40, n_rev.cy), (n_rev.right[0]+40, n_trk.cy))
    s += lbl(440, n_trk.cy-10, 140, 20, "#2563eb","不撤回 · 进入效果追踪")
    s += card(n_trk, "#f0fdf4","#22c55e","定时效果追踪 T+3/T+7","销量 · 周转 · 排名 · 回填")
    s += badge(933, n_trk.y+8, 40, 18, "#16a34a","规则")

    n_rpt7 = Node(405, 1276, 250, 44)
    s += card(n_rpt7, "#eff6ff","#2563eb","生成调价效果报告","效果 vs 目标 · 供下次归因")
    s += o(n_trk.left, n_rpt7.right, "dta")

    n_arc  = Node(1062, 1276, 250, 44)
    s += card(n_arc, "#f0fdf4","#22c55e","归档并留痕","审计 · 前后价 · 历史快照")
    s += o(n_rpt7.right, n_arc.left, "cb")
    s += lbl(718, n_rpt7.cy-10, 60, 20, "#2563eb","归档")

    n_arce = Node(1062, 1342, 250, 38)
    s += o(n_arc.bot, n_arce.top, "cg")
    s += pill(n_arce, "#16a34a","#15803d","✓ 已成功：任务已归档")

    # ── 图例 ──
    LY = 1400
    s += f'  <rect x="50" y="{LY:.0f}" width="1300" height="64" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>\n'
    s += f'  <rect x="50" y="{LY:.0f}" width="1300" height="24" rx="8" fill="#f1f5f9"/>\n'
    s += f'  <line x1="50" y1="{LY+24:.0f}" x2="1350" y2="{LY+24:.0f}" stroke="#cbd5e1" stroke-width="1.2"/>\n'
    s += f'  <text x="66" y="{LY+14:.0f}" class="pn2">图例</text>\n'
    s += leg_lines(LY+44, [
        (70, "#2563eb","","#ab","控制流（跨道调度）"),
        (260,"#64748b","","#ag","同泳道流转"),
        (400,"#94a3b8","5 3","#ag","数据回传"),
        (545,"#ef4444","5 3","#ar","异常·失败"),
        (695,"#ea580c","5 3","#ao","超时转移"),
    ])
    s += badge(870, LY+34, 68, 18, "#7c3aed","⏸ 等待")
    s += f'  <text x="948" y="{LY+44:.0f}" class="lg">状态机挂起</text>\n'
    s += badge(1060, LY+34, 40, 18, "#16a34a","规则")
    s += f'  <text x="1110" y="{LY+44:.0f}" class="lg">确定性规则节点</text>\n'

    s += '</svg>'
    return s


# ══════════════════════════════════════════════════════════════════════════════
#  2. 详图 A（阶段 4 · 决策风控与 5 道规则引擎）· 1400 × 900 px
# ══════════════════════════════════════════════════════════════════════════════
def build_sub_a():
    W, H = 1400, 900
    LT = 72; HDR = 44; CT = LT + HDR

    LLX = [50, 375, 700, 1025]
    LW  = [310, 310, 310, 325]

    s  = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">\n'
    s += DEFS
    s += f'  <rect width="{W}" height="{H}" fill="#f8fafc"/>\n'
    s += f'  <text x="700" y="34" class="tt">阶段 4 · 决策与风控 · 详图 A</text>\n'
    s += f'  <text x="700" y="54" class="ts">归因结论分型 → 调价风控规则引擎（5 道检查）→ 通过或拦截 · 入口：阶段 3 置信度达标</text>\n'

    for x, w, (bgc, bdc, t, sub, tc) in zip(LLX, LW, [
        ("#eff6ff","#bfdbfe","1 · 一线运营人员",  "拦截告警 · 补货建议","#1e40af"),
        ("#eff6ff","#bfdbfe","2 · Agent 编排引擎","归因结论分型","#1e40af"),
        ("#f0fdf4","#bbf7d0","3 · 确定性计算层",  "规则引擎逐项检查","#166534"),
        ("#f1f5f9","#cbd5e1","4 · 数据与业务系统","本阶段不涉及写入","#334155"),
    ]):
        s += lane(x, LT, w, H-80, HDR, bgc, bdc, t, sub, tc)

    s += band(50, CT, 1300, 26, "#ea580c","阶段 4 · 决策与风控",
              "目标：结论分型 + 规则引擎 5 道拦截")

    s += f'  <text x="530" y="{CT+42:.0f}" class="el" fill="#64748b" text-anchor="middle">↓ 来自阶段 3（置信度达标）</text>\n'

    # Diamond 居中 (cy = 200)
    dm = Dmd(530, 200, 105, 34)
    s += dmd_svg(dm, "#fef3c7","#d97706","归因结论类型？","断货 / 价格问题 / 无异常")

    # 分支 1: 无异常 -> L1 胶囊 (y=181)
    n_noa = Node(80, 181, 250, 38)
    s += o(dm.left, n_noa.right, "cb")
    s += lbl(337, n_noa.cy-10, 50, 20, "#2563eb","无异常")
    s += pill(n_noa, "#16a34a","#15803d","✓ 已成功：排查完成")

    # 分支 2: 断货 -> L1 补货卡与胶囊 (y=260, 324)
    n_rst  = Node(80, 260, 250, 44)
    n_rste = Node(80, 324, 250, 38)
    s += o(dm.bot, n_rst.top, "cb", (dm.cx, n_rst.top[1]-12), (n_rst.cx, n_rst.top[1]-12))
    s += lbl(320, n_rst.top[1]-22, 50, 20, "#2563eb","断货")
    s += card(n_rst, "#eff6ff","#2563eb","产出补货 / 调拨建议","对接采购 · 在途 ATP")
    s += o(n_rst.bot, n_rste.top, "cg")
    s += pill(n_rste, "#16a34a","#15803d","✓ 已成功：补货已产出")

    # 分支 3: 价格 -> L3 调价建议卡 (y=178)
    n_rec = Node(730, 178, 250, 44)
    s += card(n_rec, "#eff6ff","#2563eb","生成调价建议","方向 · 幅度 · 含保本/竞品参考")
    s += o(dm.right, n_rec.left, "cb")
    s += lbl(645, n_rec.cy-10, 62, 20, "#2563eb","价格问题")

    # 规则引擎 5 道卡片依次纵向展开
    RTOP = 250
    RH, RG = 38, 14
    rules = [
        ("R1 · 保本价检查",   "新价 ≥ 成本×(1+利润底线)"),
        ("R2 · 竞品区间检查", "新价在竞品均价 ±15% 内"),
        ("R3 · 方向一致检查", "方向与归因结论一致"),
        ("R4 · 频控检查",     "同 SKU 24h ≤ 3 次"),
        ("R5 · 幅度检查",     "单次幅度 ≤ ±20%"),
    ]
    rnodes = []
    for i, (rt, rd) in enumerate(rules):
        rn = Node(730, RTOP + i*(RH+RG), 250, RH)
        rnodes.append(rn)
        s += card(rn, "#f0fdf4","#16a34a", rt, rd)
        if i > 0:
            s += o(rnodes[i-1].bot, rn.top, "cg")

    s += o(n_rec.bot, rnodes[0].top, "cg")

    # 违规拦截出口
    MID = 2
    n_blk  = Node(80, 440, 250, 44)
    n_blke = Node(80, 508, 250, 38)
    s += card(n_blk, "#fef2f2","#ef4444","拦截改价并告警","附违反项 · 建议转人工")
    s += o(rnodes[MID].left, n_blk.right, "erd",
           (655, rnodes[MID].cy), (655, n_blk.cy))
    s += lbl(593, rnodes[MID].cy-10, 50, 20, "#ef4444","任一违反","#ef4444")
    s += o(n_blk.bot, n_blke.top, "cg")
    s += pill(n_blke, "#ef4444","#dc2626","✕ 结束：超限拦截")

    # 5 项全部通过
    n_pass = Node(730, rnodes[-1].bot[1] + 20, 250, 38)
    s += o(rnodes[-1].bot, n_pass.top, "cb")
    s += lbl(n_pass.cx+4, rnodes[-1].bot[1]+6, 82, 20, "#2563eb","5 项全部通过")
    s += pill(n_pass, "#2563eb","#1d4ed8","→ 已成功：进入阶段 5 审批")

    # 图例
    LY = H - 66
    s += f'  <rect x="50" y="{LY:.0f}" width="1300" height="58" rx="6" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>\n'
    s += f'  <rect x="50" y="{LY:.0f}" width="1300" height="24" rx="6" fill="#f1f5f9"/>\n'
    s += f'  <line x1="50" y1="{LY+24:.0f}" x2="1350" y2="{LY+24:.0f}" stroke="#cbd5e1" stroke-width="1.2"/>\n'
    s += f'  <text x="66" y="{LY+14:.0f}" class="pn2">图例</text>\n'
    s += leg_lines(LY+42, [
        (70, "#2563eb","","#ab","控制流（跨道调度）"),
        (260,"#64748b","","#ag","同泳道流转"),
        (400,"#94a3b8","5 3","#ag","数据回传"),
        (540,"#ef4444","5 3","#ar","违规拦截"),
    ])
    s += badge(740, LY+32, 40, 18, "#16a34a","规则")
    s += f'  <text x="790" y="{LY+42:.0f}" class="lg">确定性规则检查节点（5 项全部通过方可进入下阶段）</text>\n'

    s += '</svg>'
    return s


# ══════════════════════════════════════════════════════════════════════════════
#  3. 详图 B（阶段 6 · 执行·回读·回滚闭环）· 1400 × 880 px
# ══════════════════════════════════════════════════════════════════════════════
def build_sub_b():
    W, H = 1400, 880
    LT = 72; HDR = 44; CT = LT + HDR

    LLX = [50, 375, 700, 1025]
    LW  = [310, 310, 310, 325]

    s  = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">\n'
    s += DEFS
    s += f'  <rect width="{W}" height="{H}" fill="#f8fafc"/>\n'
    s += f'  <text x="700" y="34" class="tt">阶段 6 · 执行·回读·回滚 · 详图 B</text>\n'
    s += f'  <text x="700" y="54" class="ts">SKU 写锁 · 幂等改价 → 回读确认 → 撤回窗口（Timer）→ 乐观锁回滚</text>\n'

    for x, w, (bgc, bdc, t, sub, tc) in zip(LLX, LW, [
        ("#eff6ff","#bfdbfe","1 · 一线运营人员",  "改价确认 · 撤回决策","#1e40af"),
        ("#eff6ff","#bfdbfe","2 · Agent 编排引擎","失败通知 · 人工对账","#1e40af"),
        ("#f0fdf4","#bbf7d0","3 · 确定性计算层",  "锁校验 · 乐观锁回滚","#166534"),
        ("#f1f5f9","#cbd5e1","4 · 数据与业务系统","价格写入 · 回读确认","#334155"),
    ]):
        s += lane(x, LT, w, H-80, HDR, bgc, bdc, t, sub, tc)

    s += band(50, CT, 1300, 26, "#ea580c","阶段 6 · 执行·回读·回滚",
              "目标：幂等写 · 回读确认 · 乐观锁回滚闭环 · 入口：阶段 5 运营已确认")

    s += f'  <text x="855" y="{CT+42:.0f}" class="el" fill="#64748b" text-anchor="middle">↓ 来自阶段 5（运营已确认）</text>\n'

    # 1. 锁校验
    n_lck = Node(730, 180, 250, 54)
    s += card(n_lck, "#f0fdf4","#16a34a","校验 SKU 锁与幂等键","乐观锁条件写 · 防重=task+SKU","目标价+版本号 · 崩溃可恢复")
    s += badge(933, n_lck.y+10, 40, 18, "#16a34a","规则")

    # 2. 调用业务系统改价
    n_prc = Node(1062, 180, 250, 54)
    s += card(n_prc, "#eff6ff","#2563eb","调用业务系统改价","含操作人 · 幂等键","API 写入 · 同步返回码")
    s += o(n_lck.right, n_prc.left, "cb")
    s += lbl(n_lck.right[0]+4, n_lck.cy-10, 56, 20, "#2563eb","交业务系统")

    # 3. 回读确认
    n_rb = Node(1062, 276, 250, 54)
    s += card(n_rb, "#f0fdf4","#22c55e","回读确认平台实际价","成功/失败均回读","防伪确认 · 含时间戳")
    s += badge(1265, n_rb.y+10, 40, 18, "#16a34a","规则")
    s += o(n_prc.bot, n_rb.top, "cg")

    # 异常 1: 改价失败/超时 -> 转人工 (L2 y=276)
    n_fterm = Node(405, 276, 250, 38)
    s += o(n_prc.right, n_fterm.top, "erd",
           (1325, n_prc.cy), (1325, n_fterm.top[1]), (n_fterm.cx, n_fterm.top[1]))
    s += lbl(1240, n_prc.cy-10, 70, 20, "#ef4444","失败/超时","#ef4444")
    s += pill(n_fterm, "#64748b","#475569","⏸ 结束：转人工对账")

    # 异常 2: 未生效 -> 执行失败 (L3 y=276)
    n_efail = Node(730, 276, 250, 38)
    s += o(n_rb.left, n_efail.right, "erd", (n_rb.left[0], n_efail.cy))
    s += lbl(1000, n_efail.cy-10, 50, 20, "#ef4444","未生效","#ef4444")
    s += pill(n_efail, "#ef4444","#dc2626","✕ 结束：执行失败")

    # 4. 改价生效 -> 撤回窗口 (L1 y=380)
    n_rev = Node(80, 380, 250, 50)
    s += badge(157, n_rev.y-20, 96, 18, "#7c3aed","⏸ 撤回窗口")
    s += card(n_rev, "#fff7ed","#f97316","改价生效 · 开启撤回窗口","线上同步 · 快照 · 10 分钟")
    s += o(n_rb.bot, n_rev.right, "cb", (n_rb.cx, n_rev.cy), (n_rev.right[0], n_rev.cy))
    s += lbl(470, n_rev.cy-10, 160, 20, "#2563eb","已生效 · 交运营撤回决策")

    # 5. Timer 超时未撤回 -> 进入阶段 7 (L2 y=476)
    n_next7 = Node(405, 476, 250, 38)
    s += o(n_rev.left, n_next7.top, "otd",
           (64, n_rev.cy), (64, n_next7.top[1]), (n_next7.cx, n_next7.top[1]))
    s += lbl(160, n_rev.cy+4, 120, 20, "#ea580c","超时/未撤回","#ea580c")
    s += pill(n_next7, "#2563eb","#1d4ed8","→ 进入阶段 7 效果追踪")

    # 6. 窗口内撤回菱形判断 (L1 y=490)
    dm_r = Dmd(205, 490, 100, 34)
    s += o(n_rev.bot, dm_r.top, "cg")
    s += dmd_svg(dm_r, "#fef3c7","#d97706","窗口内撤回？","误操作补救")

    # 7. 不撤回 -> 胶囊 (L1 y=570)
    n_nr = Node(80, 570, 250, 38)
    s += o(dm_r.bot, n_nr.top, "cg")
    s += lbl(n_nr.cx+4, dm_r.bot[1]+4, 50, 20, "#64748b","不撤回","#64748b")
    s += pill(n_nr, "#2563eb","#1d4ed8","→ 进入阶段 7 效果追踪")

    # 8. 点击撤回 -> L3 乐观锁回滚 (y=465)
    n_olr = Node(730, 465, 250, 50)
    s += card(n_olr, "#f0fdf4","#22c55e","乐观锁校验后回滚","当前价=快照才回滚","冲突转人工 · 留痕防重")
    s += badge(933, n_olr.y+10, 40, 18, "#16a34a","规则")
    s += o(dm_r.right, n_olr.left, "cb", (dm_r.right[0], n_olr.cy))
    s += lbl(565, n_olr.cy-10, 110, 20, "#2563eb","点击撤回·二次确认")

    # 9. 回滚结果
    n_ok = Node(730, 570, 250, 38)
    s += o(n_olr.bot, n_ok.top, "cg")
    s += lbl(n_ok.cx+4, n_olr.bot[1]+4, 70, 20, "#16a34a","回滚成功","#16a34a")
    s += pill(n_ok, "#64748b","#475569","✓ 结束：已回滚")

    n_rf = Node(405, 570, 250, 38)
    s += o(n_olr.left, n_rf.top, "erd",
           (655, n_olr.cy), (655, n_rf.top[1]), (n_rf.cx, n_rf.top[1]))
    s += lbl(580, n_olr.cy-10, 90, 20, "#ef4444","回滚失败/冲突","#ef4444")
    s += pill(n_rf, "#64748b","#475569","⏸ 结束：回滚转人工")

    # 图例
    LY = H - 66
    s += f'  <rect x="50" y="{LY:.0f}" width="1300" height="58" rx="6" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>\n'
    s += f'  <rect x="50" y="{LY:.0f}" width="1300" height="24" rx="6" fill="#f1f5f9"/>\n'
    s += f'  <line x1="50" y1="{LY+24:.0f}" x2="1350" y2="{LY+24:.0f}" stroke="#cbd5e1" stroke-width="1.2"/>\n'
    s += f'  <text x="66" y="{LY+14:.0f}" class="pn2">图例</text>\n'
    s += leg_lines(LY+42, [
        (70, "#2563eb","","#ab","控制流（跨道调度）"),
        (248,"#64748b","","#ag","同泳道流转"),
        (386,"#94a3b8","5 3","#ag","数据回传"),
        (534,"#ef4444","5 3","#ar","异常·失败"),
        (682,"#ea580c","5 3","#ao","超时转移（Timer）"),
    ])
    s += badge(858, LY+32, 86, 18, "#7c3aed","⏸ 撤回窗口")
    s += f'  <text x="954" y="{LY+42:.0f}" class="lg">状态机等待挂起点</text>\n'
    s += badge(1090, LY+32, 40, 18, "#16a34a","规则")
    s += f'  <text x="1140" y="{LY+42:.0f}" class="lg">确定性规则节点</text>\n'

    s += '</svg>'
    return s


def main():
    parser = argparse.ArgumentParser(description="Generate the three swimlane SVGs into explicit output directories.")
    default_references = Path(__file__).resolve().parents[1] / "references"
    parser.add_argument("--references-dir", default=str(default_references))
    parser.add_argument(
        "--output-dir",
        help="optional second output directory; omit it for a portable skill-only generation",
    )
    args = parser.parse_args()
    output_dirs = [Path(args.references_dir).resolve()]
    if args.output_dir:
        output_dirs.append(Path(args.output_dir).resolve())
    contents = {
        "跨境电商运营Agent_多轮任务状态机泳道图_主图_端到端全景版.svg": build_main(),
        "跨境电商运营Agent_多轮任务状态机泳道图_详图A_决策与风控.svg": build_sub_a(),
        "跨境电商运营Agent_多轮任务状态机泳道图_详图B_执行回读回滚.svg": build_sub_b(),
    }
    for directory in output_dirs:
        directory.mkdir(parents=True, exist_ok=True)
        for filename, content in contents.items():
            path = directory / filename
            path.write_text(content, encoding="utf-8")
            print(f"✓ {path}")

if __name__ == "__main__":
    main()
