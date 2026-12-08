#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
surface_integration.py — RC4.1 Surface-aware Visual Gate 集成回归。

覆盖三件事（不扩大视觉 mutation）：
  1. 四种展示位 readme=900 / prd=1100 / deck=1100 / proposal=1200 全部能解析到契约宽度；
     Deck 另检查最大内容高度 → 用合成图验证各 surface 的可读性与二维展示框。
  2. Surface Fail-Fast：missing_surface / unknown_surface 必须 Hard-Fail
     （render_from_ir / _surface_width 对缺 surface 或拼错 surface 直接抛错，绝不退回 1240）。
  3. Surface IR 集成（render_from_ir 读 IR.diagram.target_surface → 契约宽度 → Gate→渲染）：
     IR 说 readme 就用 900 检查；IR 说 proposal 就用 1200 检查。档位错配（图在窄档不可读）
     必须 FAIL。

不触碰现有任意图（golden/negative/unseen）；只用最小合成样例。退出码 0 = 全 PASS。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)
SCRIPTS = os.path.join(SK, 'scripts')
TMP = os.path.join(HERE, '_surface_tmp')
sys.path.insert(0, SCRIPTS)
import svgkit as S
import render_svg
from diagram_contract import CONTRACT

SURFACES = CONTRACT['visual_gate']['surfaces']


def _chip(design_w, height=300):
    """做一个"足够窄、在目标宽下必可读"的最小 flowchart SVG（start→task→end）。

    height 必须完整容纳所有节点（end 胶囊底部 y=218 <= 300），不能裁掉画布。
    """
    d = S.Diagram()
    s = S.Node(design_w / 2 - 60, 40, 120, 38, 'start')
    d.add_node(s, S.capsule_shape(s, 'startend'), 's0', 'start',
               S.node_texts(s, '开始'))
    t = S.Node(design_w / 2 - 75, 110, 150, 40)
    d.add_node(t, S.rect_shape(t), 't1', 'task', S.node_texts(t, '处理中'))
    e = S.Node(design_w / 2 - 60, 180, 120, 38, 'end')
    d.add_node(e, S.capsule_shape(e, 'startend'), 'e0', 'end', S.node_texts(e, '结束'))
    d.add_edge(S.route_between(s, t), 'control')
    d.add_edge(S.route_between(t, e), 'control')
    d.height = height
    return d


def _write_chip(p, design_w, surface):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    d = _chip(design_w)
    svg = p + '.svg'
    d.write(svg)
    ir = {'diagram': {'target_surface': surface, 'type': 'flowchart'},
          'nodes': [{'id': 's0', 'type': 'start', 'title': '开始'},
                    {'id': 't1', 'type': 'task', 'title': '处理中'},
                    {'id': 'e0', 'type': 'end', 'title': '结束'}],
          'edges': [{'from': 's0', 'to': 't1'}, {'from': 't1', 'to': 'e0'}]}
    import yaml
    with open(p + '.ir.yaml', 'w', encoding='utf-8') as f:
        yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
    return svg, p + '.ir.yaml'


def _write_raw_svg(p, design_w, title_font=20, desc_font=16, edge_font=14, height=140):
    """写一个裸 SVG：设计宽 design_w、各文字角色字号足够大，使四个展示位都可读。

    height 必须完整容纳最靠下的边缘标签（y=110，约 16px 基线 → 120+ 被画布包住）。"""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{design_w}" height="{height}" '
        f'viewBox="0 0 {design_w} {height}">',
        '<style>.gtitle{{font-size:{t}px}}.n-title{{font-size:{t}px}}'
        '.n-desc{{font-size:{d}px}}.elabel{{font-size:{e}px}}</style>'.format(
            t=title_font, d=desc_font, e=edge_font),
        '<text class="gtitle" x="20" y="40">标题</text>',
        '<text class="n-title" x="20" y="70">节点标题</text>',
        '<text class="n-desc" x="20" y="90">节点描述</text>',
        '<text class="elabel" x="20" y="110">边标签</text>',
        '</svg>',
    ]
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    return p


def main():
    fails = []
    # ---- 1. 四 surface 都能解析到正确契约宽度，且该档位是可用的（放大字号样本可读）----
    design_w = 1000
    raw = _write_raw_svg(os.path.join(TMP, 'raw4.svg'), design_w)
    for surf, target_w in sorted(SURFACES.items()):
        got = S._surface_width(surf)
        if got != target_w:
            fails.append(f"surface {surf}: _surface_width {got} != contract {target_w}")
        spec = render_svg.surface_spec(surf)
        ok, rep = render_svg.check_readability(
            raw, spec['width'], max_height=spec['max_height'])
        if not ok:
            fails.append(f"surface {surf} @ {target_w}px: a properly-sized design SHOULD be "
                         f"readable but FAIL: {rep['fail_reason']}")

    # Deck 是目前唯一声明二维展示框的流程图 surface；超高图必须被拦截，
    # 防止“宽度可读但塞不进 16:9 页面”被误判为可交付。
    tall = _write_raw_svg(os.path.join(TMP, 'tall_deck.svg'), 1000, height=800)
    deck = render_svg.surface_spec('deck')
    tall_ok, tall_rep = render_svg.check_readability(
        tall, deck['width'], max_height=deck['max_height'])
    if tall_ok or tall_rep['fits_box']:
        fails.append('deck height box: over-height design should fail the 660px box')
    import yaml
    tall_ir = os.path.join(TMP, 'tall_deck.ir.yaml')
    with open(tall_ir, 'w', encoding='utf-8') as f:
        yaml.safe_dump({'diagram': {'target_surface': 'deck', 'type': 'flowchart'},
                        'nodes': [], 'edges': []}, f)
    try:
        render_svg_to = os.path.join(TMP, 'tall_deck.png')
        S.render_from_ir(tall, render_svg_to, tall_ir)
        fails.append('deck height box: render_from_ir should reject an over-height deck')
    except RuntimeError as ex:
        if 'surface box overflow' not in str(ex):
            fails.append(f'deck height box: render_from_ir failed for the wrong reason: {ex}')

    # ---- 2. Fail-Fast：missing / unknown surface ----
    # 用真实存在的 raw.svg 作 fixture：断言必须抛 ValueError 且消息含 'surface-gate'。
    # 绝不用 except(ValueError,OSError) 把「SVG 文件不存在」产生的 OSError 误判成通过。
    os.makedirs(TMP, exist_ok=True)
    png_here = os.path.join(TMP, 'raw4.png')

    def _expect_surface_error(fn, ctx):
        try:
            fn()
        except ValueError as e:
            if 'surface-gate' not in str(e):
                fails.append(f'{ctx}: raised ValueError but msg missing surface-gate: {e}')
            return
        except OSError as e:
            fails.append(f'{ctx}: FAILED with OSError({e!r}) — wanted surface-gate ValueError; '
                         f'confirm a real SVG fixture is used, not a missing file')
            return
        fails.append(f'{ctx}: should Hard-Fail (missing/unknown surface) but did not raise')

    _expect_surface_error(lambda: S._surface_width(''),
                          "missing surface '' via _surface_width")
    _expect_surface_error(lambda: S._surface_width('proposla'),
                          "unknown surface 'proposla' (no 1240 fallback)")
    _expect_surface_error(lambda: S.render_svg_to_png(raw, png_here),
                          "render_svg_to_png w/o target_surface nor width (no bare 1240)")
    bad_ir = os.path.join(TMP, 'missing_surface.ir.yaml')
    with open(bad_ir, 'w', encoding='utf-8') as f:
        yaml.safe_dump({'diagram': {'type': 'flowchart'}, 'nodes': [], 'edges': []}, f)
    _expect_surface_error(lambda: S.render_from_ir(raw, png_here, bad_ir),
                          "render_from_ir on IR w/o diagram.target_surface")

    # ---- 3. IR 集成：档位错配必须 FAIL（图在窄档不可读）----
    # 造一个"设计宽大、只在 proposal 可读"的图，IR 却标 readme → 必须 FAIL。
    big_w = 1400
    svg_big, ir_big = _write_chip(os.path.join(TMP, 'chip_readme_mismatch'), big_w, 'readme')
    try:
        S.render_from_ir(svg_big, os.path.join(TMP, 'chip_readme_mismatch.png'), ir_big)
        fails.append('IR surface=readme(900) with design_w=1400 should FAIL the visual gate '
                     '(no silent 1240 bypass)')
    except RuntimeError:
        pass  # 期望抛错（gate FAIL）
    # 反向：同图 IR 标 proposal → 应通过
    ir_prop = os.path.join(TMP, 'chip_proposal.ir.yaml')
    with open(ir_prop, 'w', encoding='utf-8') as f:
        yaml.safe_dump({'diagram': {'target_surface': 'proposal', 'type': 'flowchart'},
                        'nodes': [], 'edges': []}, f)
    try:
        S.render_from_ir(svg_big, os.path.join(TMP, 'chip_proposal.png'), ir_prop)
    except (RuntimeError, OSError) as ex:
        fails.append(f'IR surface=proposal(1200) with design_w=1400 should PASS the gate '
                     f'but failed: {ex}')

    # ---- 4. Missing-whole-IR-file Release Guard：Regression 必须 Hard-Fail ----
    # CASES 每个 case 都声明 IR；IR 文件整体缺失时，semantic/layout/visual_surface
    # 绝不能 pass=None 被整体跳过。用真实存在的 SVG + 不存在的 IR，断言整 case FAIL。
    import regression_runner
    miss = regression_runner.run_case(
        'missing_ir_guard', 'flowchart', 'guard',
        'assets/golden/golden01_swimlane.svg', 'assets/golden/__missing_guard__.ir.yaml')
    if miss['pass'] is not False:
        fails.append('missing_ir_file: Regression must Hard-Fail when the whole IR file is '
                     f'missing, but got pass={miss.get("pass")!r}')
    else:
        for k in ('semantic', 'layout', 'visual_surface'):
            if miss['layers'][k].get('pass') is not False:
                fails.append(f'missing_ir_file: layer {k} should be False when IR missing, '
                             f'got {miss["layers"][k]!r}')

    if fails:
        print(f'=== surface_integration: {len(fails)} FAILURE(S) ===')
        for f in fails:
            print('  [FAIL]', f)
        return 1
    print('=== surface_integration: ALL PASS '
          '(4 surfaces resolvable+readable, missing/unknown Hard-Fail, IR mismatch caught, '
          'missing-IR-file Hard-Fail) ===')
    return 0


if __name__ == '__main__':
    sys.exit(main())
