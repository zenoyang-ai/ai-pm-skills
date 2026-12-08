#!/usr/bin/env python3
"""泳道图 SVG 自检（v2）：零出界 + 文本宽度预算 + 4 项内容检查。

内容检查（每项独立报错，不阻塞其他项）：
  1. DANGLING_NODE  断头节点：任务卡既无出边（右/下边中点 ±3px 无连线起点或事件圆），
                     又不是终态（胶囊形状或近旁文本含 成功/失败/取消/回滚/转人工）
  2. NO_LEGEND      图面无「图例」，判不合格
  3. PHASE_BAND_MISSING  阶段带少于 3（文本匹配 阶段\\s*数字）
  4. STATE_BADGE_MISSING 标题/文案含「状态机」但全文 ⏸ 徽标数为 0
"""
import re, sys, unicodedata

PATH = sys.argv[1]
X_MIN, X_MAX = 50.0, 1350.0
src = open(PATH, encoding="utf-8").read()

ERRORS = []


def char_w(ch, fs):
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return fs
    if ch in "⏸➔●✓✕·|":
        return fs * 1.0
    return fs * 0.55


# ---------- 几何检查（保留） ----------
# 1. 零出界：rect / circle / line / polygon 的显式坐标
for m in re.finditer(r'<rect[^>]*?x="([\d.]+)"[^>]*?width="([\d.]+)"[^>]*?y="([\d.]+)"[^>]*?height="([\d.]+)"', src):
    x, w, y, h = map(float, m.groups())
    if x < X_MIN or x + w > X_MAX:
        ERRORS.append(f"RECT 出界: x={x} w={w}")
for m in re.finditer(r'<circle[^>]*?cx="([\d.]+)"[^>]*?r="([\d.]+)"', src):
    cx, r = map(float, m.groups())
    if cx - r < X_MIN or cx + r > X_MAX:
        ERRORS.append(f"CIRCLE 出界: cx={cx} r={r}")
for m in re.finditer(r'<line[^>]*?x1="([\d.]+)"[^>]*?x2="([\d.]+)"', src):
    x1, x2 = map(float, m.groups())
    if min(x1, x2) < X_MIN or max(x1, x2) > X_MAX:
        ERRORS.append(f"LINE 出界: x1={x1} x2={x2}")
for m in re.finditer(r'<polygon[^>]*?points="([^"]+)"', src):
    for pt in m.group(1).split():
        x, y = map(float, pt.split(","))
        if x < X_MIN or x > X_MAX:
            ERRORS.append(f"POLYGON 出界: x={x}")

# 2. path 直角折线顶点近似（只检查带连线 class 的 path，跳过 marker 内部坐标系）
for m in re.finditer(r'<path class="(l-[^"]+)" d="([^"]+)"', src):
    nums = re.findall(r'[ML]\s*([\d.]+)\s+([\d.]+)', m.group(2))
    xs = [float(x) for x, _ in nums]
    if xs and (min(xs) < X_MIN or max(xs) > X_MAX):
        ERRORS.append(f"PATH 出界: min={min(xs)} max={max(xs)} d={m.group(2)[:50]}")

# 3. 文本宽度预算：估算每个 text 宽度，检查是否越出泳道带或画布
TEXT_W_BASE = {"t-title": 24, "t-subtitle": 13, "lane-hdr": 15, "lane-sub": 10.5, "phase-name": 12,
               "phase-goal": 11, "pill-node": 13, "box-title": 13, "box-desc": 11.5, "dia-title": 12.5,
               "edge-label": 11, "state-badge": 11, "state-tag": 10, "legend-t": 11.5,
               "tt": 24, "ts": 13, "lh": 15, "ls": 10.5, "pn": 13, "bt": 13, "bd": 11.5,
               "dt": 12.5, "el": 11, "sb": 11, "st": 10, "lg": 11.5, "pn2": 12, "pg": 11}
for m in re.finditer(r'<text x="([\d.]+)"[^>]*?class="([^"]*)"[^>]*?(?:font-size="([\d.]+)")?[^>]*>([^<]*)</text>', src):
    x, cls, fso, txt = float(m.group(1)), m.group(2), m.group(3), m.group(4)
    base = TEXT_W_BASE.get(cls.strip(), 13)
    fs = float(fso) if fso else base
    w = sum(char_w(c, fs) for c in txt)
    start_anchored = cls.strip() in ("state-tag", "legend-t", "phase-name", "phase-goal", "st", "lg", "pn2", "pg")
    left = x if start_anchored else x - w / 2
    right = left + w
    if right > X_MAX + 2:
        ERRORS.append(f"TEXT 越右界: '{txt[:20]}' right={right:.0f}")
    if left < X_MIN - 2:
        ERRORS.append(f"TEXT 越左界: '{txt[:20]}' left={left:.0f}")
    if cls.strip() in ("box-title", "box-desc", "pill-node"):
        cap = {"box-title": 226 / 13, "box-desc": 226 / 11.5, "pill-node": 146 / 13}[cls.strip()]
        eq = sum(char_w(c, 1) for c in txt)
        if eq > cap:
            ERRORS.append(f"TEXT 超预算: '{txt}' {eq:.1f}当量 > {cap:.1f} ({cls.strip()})")

TOL = 3.0


# ---------- 内容检查 ----------
def _rects():
    out = []
    for m in re.finditer(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"[^>]*filter="url\(#cs\)"', src):
        out.append(tuple(map(float, m.groups())))
    if out:  # v3 系：filter 标记
        return [(x, y, w, h) for x, y, w, h in out if 38 <= h <= 1500]
    out = []
    for m in re.finditer(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', src):
        out.append(tuple(map(float, m.groups())))
    # 无 filter 系：尺寸回退（排除背景大块/窄条）
    return [(x, y, w, h) for x, y, w, h in out if 38 <= h <= 100 and 100 <= w <= 340 and y >= 100]


def _line_starts():
    """连线起点：class 命中种系、带 marker-end、或端点落在节点锚点的 path 的 M 点"""
    rects = [(x, y, w, h) for x, y, w, h in _rects()]
    circles = [(float(m.group(1)), float(m.group(2)), 13 if 'r="13"' in m.group(0) else 11)
               for m in re.finditer(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="1[13]"', src)]
    diamonds = []
    for m in re.finditer(r'<polygon points="([^"]+)"', src):
        pts = [tuple(map(float, p.split(','))) for p in m.group(1).split()]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if len(pts) == 4 and max(xs) - min(xs) > 60:
            diamonds.append(pts)

    def on_node(x, y):
        for rx, ry, rw, rh in rects:
            if abs(x - (rx + rw / 2)) <= TOL and (abs(y - ry) <= TOL or abs(y - (ry + rh)) <= TOL):
                return True
            if abs(y - (ry + rh / 2)) <= TOL and (abs(x - rx) <= TOL or abs(x - (rx + rw)) <= TOL):
                return True
        for pts in diamonds:
            for vx, vy in pts:
                if abs(x - vx) <= TOL and abs(y - vy) <= TOL:
                    return True
        for cx, cy, r in circles:
            if abs(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 - r) <= TOL + 2:
                return True
        return False

    starts = []
    for m in re.finditer(r'<path\b([^>]*)>', src):
        tag = m.group(1)
        dm = re.search(r'd="([^"]+)"', tag)
        if not dm:
            continue
        d = dm.group(1)
        if d.strip().endswith('z') or d.strip().endswith('Z'):
            continue
        pts = re.findall(r'[ML]\s*([\d.]+)\s+([\d.]+)', d)
        if len(pts) < 2:
            continue
        cls_m = re.search(r'class="([^"]+)"', tag)
        cls = cls_m.group(1) if cls_m else ''
        x0, y0 = map(float, pts[0])
        xn, yn = map(float, pts[-1])
        if len(pts) >= 2 and on_node(x0, y0) and on_node(xn, yn):
            starts.append((x0, y0))
        elif cls.startswith('l-') or 'marker-end' in tag:
            starts.append((x0, y0))
    return starts


def _terminal_words_near(x, y, w, h):
    for m in re.finditer(r'<text[^>]*y="([\d.]+)"[^>]*>(?:<tspan[^>]*>)?([^<]*)', src):
        ty, txt = float(m.group(1)), m.group(2)
        if y - 40 <= ty <= y + h + 40 and any(kw in txt for kw in ("成功", "失败", "取消", "回滚", "转人工")):
            return True
    return False


def _is_capsule(w, h):
    return 150 <= w <= 200 and 35 <= h <= 42


def check_dangling():
    rects = [(x, y, w, h) for x, y, w, h in _rects() if h >= 38]
    starts = _line_starts()
    circles = [(float(m.group(1)), float(m.group(2)), 13 if 'r="13"' in m.group(0) else 11)
               for m in re.finditer(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="1[13]"', src)]
    dangling = []
    for x, y, w, h in rects:
        # 出边可从任意一边中点发起（正流下/右、跨道顶、回滚/数据回传上/左）
        exit_pts = ((x + w / 2, y), (x + w / 2, y + h), (x, y + h / 2), (x + w, y + h / 2))
        has_out = any(
            (abs(sx - ex) <= TOL and abs(sy - ey) <= TOL)
            for sx, sy in starts for ex, ey in exit_pts
        )
        # 事件圆（Timer/Error）挂边即视为具备退出通道
        has_evt = any(
            any((abs(cx - ex) <= 15 and abs(cy - ey) <= 15) for ex, ey in exit_pts)
            for cx, cy, _ in circles
        )
        if has_out or has_evt:
            continue
        if _is_capsule(w, h):  # 胶囊无出边即终态，必须带终态字样
            if _terminal_words_near(x, y, w, h):
                continue
            dangling.append(f"胶囊无出边且无终态字样: ({x:.0f},{y:.0f}) {w:.0f}x{h:.0f}")
        elif _terminal_words_near(x, y, w, h):
            continue
        else:
            dangling.append(f"任务卡无出边且无终态字样: ({x:.0f},{y:.0f}) {w:.0f}x{h:.0f}")
    return f"DANGLING_NODE: {len(dangling)} 处断头节点" + ("" if not dangling else " :: " + "; ".join(dangling[:6])) if dangling else None


def check_legend():
    return "NO_LEGEND: 图面无图例" if '图例' not in src else None


def check_phase_bands():
    if len(re.findall(r'阶段\s*[0-9]', src)) < 3:
        return "PHASE_BAND_MISSING: 阶段带少于 3 个"
    return None


def check_state_badge():
    if '状态机' in src and '⏸' not in src:
        return "STATE_BADGE_MISSING: 标题含状态机但无 ⏸ 徽标"
    return None


for name, check in (("几何/文本", None),):
    pass
for check in (check_dangling, check_legend, check_phase_bands, check_state_badge):
    err = check()
    if err:
        ERRORS.append(err)

if ERRORS:
    print(f"FAILED: {len(ERRORS)} 处问题")
    for e in ERRORS:
        print(" -", e)
    sys.exit(1)
print("PASS: 零出界 + 文本宽度预算 + 内容四项（断头/图例/阶段带/状态徽标）全部达标")