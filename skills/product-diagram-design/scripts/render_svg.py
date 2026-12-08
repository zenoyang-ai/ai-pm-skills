#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_svg.py — Render an SVG to a target-display-size PNG + role-aware visual gate.

使用 rsvg-convert (librsvg) 渲染。渲染前先做**目标尺寸可读性门**（Visual Gate）：
  1. 解析 SVG 设计画布宽度 vw；scale = target_width / vw；
  2. 按**文字角色**（title / node_title / node_desc / edge_label / lane_sub）分别取
     该角色在 SVG 中的最小设计字号，乘 scale 得 rendered size；
  3. 任一出现角色的 rendered size < 契约 visual_gate.min_rendered_px.该角色 → Hard-Fail，
     拒绝产出该目标尺寸的 PNG（即使正文/标题达标，边标签/描述等小字不可读也不行）。
  4. surface 声明了 max_height 时，按同一 scale 检查 rendered height，不满足二维展示框也拒绝。

每个走 render_svg_to_png 的生产路径（Golden / Sample / Negative / Unseen）都经过本门，
不得用裸 rsvg-convert 旁路。

  usage:
    render_svg.py input.svg output.png [--width 1000] [--bg white]
    render_svg.py input.svg output.png --surface readme|prd|deck|proposal
    render_svg.py input.svg output.png --ir ir.yaml          # surface 来自 IR.diagram.target_surface
    必须显式给出目标尺寸来源（--width / --surface / --ir）。不传任何来源会直接报错，
    不再默认 1240（那是 surface gate 的旁路）。--width 仅作为手工/测试 override。
到 readable 后 exit 0；不可读 exit 1。
"""
import os
import re
import shutil
import subprocess
import sys

from diagram_contract import CONTRACT

VG = CONTRACT['visual_gate']
MIN_PX = VG['min_rendered_px']
MIN_SCALE_WARN = VG['min_scale_warn']
SURFACES = VG['surfaces']
SURFACE_BOXES = VG.get('surface_boxes', {})
TS = CONTRACT['typography']['scale']

# 角色 → 其对应的 CSS class 片段（SVG 中文本据此归入角色）
ROLE_CLASS = {
    'title':      ('gtitle',),
    'node_title': ('n-title',),
    'node_desc':  ('n-desc',),
    'edge_label': ('elabel', 'n-rule', 'refnote', 'phase-goal'),
    'lane_sub':   ('lane-title', 'lane-sub', 'phase-title'),
}
# 角色 → 设计字号（仅当文本未内联 font-size 时兜底；内联优先）
ROLE_DESIGN = {
    'title':      TS['title'],
    'node_title': TS['body'],
    'node_desc':  TS['desc'],
    'edge_label': TS['edge_label'],
    'lane_sub':   TS['edge_label'],
}
ROLE_ORDER = ['title', 'node_title', 'node_desc', 'edge_label', 'lane_sub']
ROLE_MIN = {r: MIN_PX[r] for r in ROLE_ORDER}


def svg_viewbox(path):
    with open(path, encoding='utf-8') as f:
        s = f.read(40000)
    m = re.search(r'viewBox="[^"]*?(\d+)\s+(\d+)\s+(\d+)\s+(\d+)"', s)
    if m:
        return int(m.group(3)), int(m.group(4))
    m2 = re.search(r'width="(\d+)"[^>]*height="(\d+)"', s)
    if m2:
        return int(m2.group(1)), int(m2.group(2))
    return None


def _role_of(class_attr):
    """根据 text 的 class 归入角色；无匹配返回 None。"""
    if not class_attr:
        return None
    for role, tokens in ROLE_CLASS.items():
        for t in tokens:
            if re.search(rf'(^|\s){re.escape(t)}(\s|$)', class_attr):
                return role
    return None


def collect_role_sizes(path):
    """扫描 SVG 所有 <text>，按角色采集其设计字号列表 {role: [design_px, ...]}。"""
    with open(path, encoding='utf-8') as f:
        s = f.read()
    roles = {r: [] for r in ROLE_ORDER}
    for m in re.finditer(r'<text\b([^>]*)>(.*?)</text>', s, re.S):
        attrs = m.group(1)
        cm = re.search(r'class="([^"]*)"', attrs)
        class_attr = cm.group(1) if cm else ''
        role = _role_of(class_attr)
        if role is None:
            continue
        fm = re.search(r'font-size="(-?[\d.]+)"', attrs)
        design = float(fm.group(1)) if fm else ROLE_DESIGN[role]
        if design > 0:
            roles[role].append(design)
    return roles


def surface_spec(surface):
    """解析展示位的宽度和可选高度框；未知或坏契约直接失败。"""
    if not surface or not str(surface).strip():
        raise ValueError(
            f"[surface-gate] missing/empty target_surface {surface!r}; expected one of "
            f"{sorted(SURFACES)} (fail-fast, no 1240 fallback)")
    if surface not in SURFACES:
        raise ValueError(
            f"[surface-gate] unknown target_surface {surface!r}; expected one of "
            f"{sorted(SURFACES)} (fail-fast, no 1240 fallback)")
    width = SURFACES[surface]
    if isinstance(width, bool) or not isinstance(width, (int, float)) or width <= 0:
        raise ValueError(f"[surface-gate] invalid width for surface {surface!r}: {width!r}")
    box = SURFACE_BOXES.get(surface, {}) if isinstance(SURFACE_BOXES, dict) else {}
    max_height = box.get('max_height') if isinstance(box, dict) else None
    if max_height is not None and (
            isinstance(max_height, bool) or not isinstance(max_height, (int, float))
            or max_height <= 0):
        raise ValueError(
            f"[surface-gate] invalid max_height for surface {surface!r}: {max_height!r}")
    return {'surface': surface, 'width': width, 'max_height': max_height}


def check_readability(src, width, max_height=None):
    """返回 (ok: bool, report: dict)，同时检查文字阈值和可选展示高度框。"""
    dims = svg_viewbox(src)
    vw = dims[0] if dims else width
    vh = dims[1] if dims else width
    scale = width / vw if vw else 1.0
    scaled_h = vh * scale
    fits_box = max_height is None or scaled_h <= max_height + 1e-9
    roles = collect_role_sizes(src)

    per_role = {}
    fails = []
    for role in ROLE_ORDER:
        designs = roles[role]
        threshold = ROLE_MIN[role]
        if not designs:
            per_role[role] = {'count': 0, 'design': None, 'min_rendered': None,
                              'threshold': threshold, 'ok': True}
            continue
        mn = min(designs)
        rendered = mn * scale
        ok = rendered >= threshold - 1e-9
        per_role[role] = {'count': len(designs), 'design_min': mn,
                          'min_rendered': rendered, 'threshold': threshold, 'ok': ok}
        if not ok:
            fails.append((role, rendered, threshold))

    all_min_fonts = [r['min_rendered'] for r in per_role.values() if r['min_rendered'] is not None]
    ok = len(fails) == 0 and fits_box
    fail_reason = None
    reasons = []
    if not fits_box:
        reasons.append(f"surface box overflow — rendered height {scaled_h:.1f}px > "
                       f"max {max_height:.1f}px")
    if fails:
        part = '; '.join(f"{r}: {v:.1f}px < {t:.1f}px" for r, v, t in fails)
        reasons.append(f"rendered text below per-role threshold — {part}")
    if reasons:
        fail_reason = '; '.join(reasons)
    report = {
        'design_w': vw, 'design_h': vh, 'target_w': width,
        'target_height': max_height, 'scaled_height': scaled_h,
        'fits_box': fits_box, 'scale': scale,
        'roles': per_role,
        'min_font_pt': min(all_min_fonts) if all_min_fonts else None,
        'readable': ok, 'fail_reason': fail_reason,
    }
    return ok, report


def _print_report(rep):
    print(f"design {rep['design_w']}x{rep['design_h']} -> target width {rep['target_w']}, "
          f"target height {rep['target_height']}, scale {rep['scale']:.2f}, "
          f"scaled height {rep['scaled_height']:.1f}, fits box {rep['fits_box']}")
    for role in ROLE_ORDER:
        r = rep['roles'][role]
        if r['count'] == 0:
            continue
        tag = 'ok ' if r['ok'] else 'FAIL'
        print(f"   [{tag}] {role:11s} min {r['min_rendered']:.2f}px (design min "
              f"{r['design_min']:.1f}, threshold {r['threshold']:.1f}, n={r['count']})")


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    src, out = args[0], args[1]
    bg = 'white'
    # 目标尺寸来源：--width（手工 override）/ --surface（契约）/ --ir（IR 唯一真源）。
    # 必须传其一；否则 fail-fast，不再默默用 1240（那是 surface gate 的旁路）。
    width = None
    max_height = None
    origin = None
    if '--width' in args:
        width = int(args[args.index('--width') + 1])
        origin = f'width-override:{width}'
    elif '--surface' in args:
        surf = args[args.index('--surface') + 1]
        try:
            spec = surface_spec(surf)
        except ValueError as exc:
            print(f"ERROR: {exc}")
            sys.exit(2)
        width = spec['width']
        max_height = spec['max_height']
        origin = f'surface:{surf}'
    elif '--ir' in args:
        ir_path = args[args.index('--ir') + 1]
        if not os.path.exists(ir_path):
            print(f"ERROR: --ir file not found: {ir_path}")
            sys.exit(2)
        try:
            import yaml
        except ImportError:
            print("ERROR: pyyaml required for --ir")
            sys.exit(2)
        with open(ir_path, encoding='utf-8') as f:
            ir = yaml.safe_load(f)
        surf = (ir or {}).get('diagram', {}).get('target_surface')
        try:
            spec = surface_spec(surf)
        except ValueError as exc:
            print(f"ERROR: {exc}")
            sys.exit(2)
        width = spec['width']
        max_height = spec['max_height']
        origin = f'ir:{surf}'
    if width is None:
        print("ERROR: no target size source given. Supply one of "
              "--width / --surface <name> / --ir <ir.yaml>. "
              "A bare 1240 default is not allowed (it bypasses the real display surface).")
        sys.exit(2)
    if '--bg' in args:
        bg = args[args.index('--bg') + 1]
    rsvg = shutil.which('rsvg-convert')
    if not rsvg:
        print("ERROR: rsvg-convert not found. Install librsvg (brew install librsvg)")
        sys.exit(2)

    ok, rep = check_readability(src, width, max_height=max_height)
    print(f"=== visual gate @ {src} (target {origin}) ===")
    _print_report(rep)
    if not ok:
        print(f"FAIL: {rep['fail_reason']}. "
              f"Use the correct surface, re-layout/split an over-height diagram, or "
              f"reduce content (do NOT shrink text below design scale).")
        return 1
    if rep['scale'] < MIN_SCALE_WARN:
        print(f"WARN: scale {rep['scale']:.2f} < {MIN_SCALE_WARN} (still readable; "
              f"verify no density/overlap issue).")

    cmd = [rsvg, '-b', bg, '-w', str(width), src, '-o', out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("ERROR rendering:", r.stderr[-2000:])
        sys.exit(1)
    print(f"rendered {src} -> {out}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
