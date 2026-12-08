#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
regression_runner.py — 四层核心 QA + 条件 Relation QA 一键回归 + Unseen 泛化打分辅助。

对 Golden（正例）+ Negative（重画版）+ Unseen（泛化）Diagram 依次跑
几何 / 语义 / 布局 / Surface Visual Gate 四层核心 QA；当 IR 声明关系追踪为 required
时追加 Relation QA，并把它纳入 overall。输出逐 case 逐层 PASS/FAIL 与汇总，并生成 JSON。

RC4.1 第四层 visual_surface：从 IR.diagram.target_surface 读取展示位，查契约
visual_gate.surfaces 得真实宽度，并在声明了二维框时检查高度，调
render_svg.check_readability。
overall = geometry and semantic and layout and visual_surface and required_relations。

Final Guard：CASES 中每个 case 都强制要求 IR；IR 文件缺失 = Release Hard-Fail
（semantic/layout/visual_surface/relations 全部 False，整体 FAIL），绝不能靠 pass=None 跳过。

语义/故事/主路径/层级等需人眼或强模型的维度：脚本只做几何/结构硬检查，
主观打分请按 evals/rubric.md 由审查者补充（参考 scoring.md 评分卡累加）。

  usage:
    python3 regression_runner.py            # 默认跑内置 case 清单 + 写 evals/run_summary.json
    python3 regression_runner.py --case u01 # 只跑指定 case
    python3 regression_runner.py --json x.json
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)          # skill 根目录
sys.path.insert(0, os.path.join(SK, 'scripts'))

import qa_geometry
from diagram_contract import CONTRACT

VG = CONTRACT.get('visual_gate', {})
SURFACES = VG.get('surfaces', {})

# ---- case 清单（相对 skill 根目录）----
CASES = [
    # (名字, 图型, 类型, svg, ir)
    ('golden01_swimlane', 'swimlane', 'golden',
     'assets/golden/golden01_swimlane.svg', 'assets/golden/golden01_swimlane.ir.yaml'),
    ('golden02_duallink', 'flowchart', 'golden',
     'assets/golden/golden02_duallink.svg', 'assets/golden/golden02_duallink.ir.yaml'),
    ('neg01_flowchart', 'flowchart', 'negative',
     'assets/negative/neg-01-stage4/after/after_neg01_flowchart.svg',
     'assets/negative/neg-01-stage4/after/after_neg01.ir.yaml'),
    ('neg02_swimlane', 'swimlane', 'negative',
     'assets/negative/neg-02-stage6/after/after_neg02_swimlane.svg',
     'assets/negative/neg-02-stage6/after/after_neg02.ir.yaml'),
    ('neg03_overview', 'flowchart', 'negative',
     'assets/negative/neg-03-overview/after/after_neg03_overview.svg',
     'assets/negative/neg-03-overview/after/after_neg03.ir.yaml'),
    ('u01_moderation', 'flowchart', 'unseen',
     'assets/unseen/u01_moderation/u01_moderation.svg', 'assets/unseen/u01_moderation/u01.ir.yaml'),
    ('u02_ingest', 'flowchart', 'unseen',
     'assets/unseen/u02_ingest/u02_ingest.svg', 'assets/unseen/u02_ingest/u02.ir.yaml'),
    ('u03_refund', 'flowchart', 'unseen',
     'assets/unseen/u03_refund/u03_refund.svg', 'assets/unseen/u03_refund/u03.ir.yaml'),
    ('u04_tools', 'swimlane', 'unseen',
     'assets/unseen/u04_tools/u04_tools.svg', 'assets/unseen/u04_tools/u04.ir.yaml'),
    ('u05_procure', 'flowchart', 'unseen',
     'assets/unseen/u05_procure/u05_procure.svg', 'assets/unseen/u05_procure/u05.ir.yaml'),
    ('u06_simple_approval', 'swimlane', 'unseen',
     'assets/unseen/u06_simple_approval/u06_simple_approval.svg',
     'assets/unseen/u06_simple_approval/u06_simple_approval.ir.yaml'),
    ('u07_fanout_feedback', 'swimlane', 'unseen',
     'assets/unseen/u07_fanout_feedback/u07_fanout_feedback.svg',
     'assets/unseen/u07_fanout_feedback/u07_fanout_feedback.ir.yaml'),
    # ---- Architecture v1.1（静态结构，走专属 qa_arch，跳过流程语义/layout）----
    ('arch_g01_product', 'architecture', 'golden',
     'assets/architecture/arch_g01_product.svg', 'assets/architecture/arch_g01_product.ir.yaml'),
    ('arch_g02_agent', 'architecture', 'golden',
     'assets/architecture/arch_g02_agent.svg', 'assets/architecture/arch_g02_agent.ir.yaml'),
    ('arch_neg_a_after', 'architecture', 'negative',
     'assets/architecture/arch_neg_a/after_nohierarchy.svg',
     'assets/architecture/arch_neg_a/after_nohierarchy.ir.yaml'),
    ('arch_neg_b_after', 'architecture', 'negative',
     'assets/architecture/arch_neg_b/after_saturated.svg',
     'assets/architecture/arch_neg_b/after_saturated.ir.yaml'),
    ('arch_u1_cs', 'architecture', 'unseen',
     'assets/architecture/arch_u1_cs.svg', 'assets/architecture/arch_u1_cs.ir.yaml'),
    ('arch_u2_research', 'architecture', 'unseen',
     'assets/architecture/arch_u2_research.svg', 'assets/architecture/arch_u2_research.ir.yaml'),
    ('arch_u3_qc', 'architecture', 'unseen',
     'assets/architecture/arch_u3_qc.svg', 'assets/architecture/arch_u3_qc.ir.yaml'),
]


def _surface_gate(ir_path, svg):
    """RC4.1 P0-3：从 IR 读 target_surface → 契约宽度 → check_readability。

    返回 (pass|None, detail dict)。IR 缺失 → None（跳过）；target_surface missing/unknown
    → FAIL（fail-fast）；可读 → PASS。detail 携带：surface / target_w / scale /
    各文字角色最小 rendered px / threshold / fail 原因。"""
    if not os.path.exists(ir_path):
        return None, {'note': 'no IR'}
    import yaml
    with open(ir_path, encoding='utf-8') as f:
        ir = yaml.safe_load(f)
    surface = (ir or {}).get('diagram', {}).get('target_surface')
    if not surface:
        return False, {'fail_reason': f'missing diagram.target_surface in {ir_path}',
                       'target_surface': None, 'target_w': None}
    import render_svg
    try:
        spec = render_svg.surface_spec(surface)
    except ValueError as exc:
        return False, {'fail_reason': str(exc), 'target_surface': surface,
                       'target_w': None, 'target_h': None, 'target_height': None}
    target_w = spec['width']
    target_h = spec['max_height']
    ok, rep = render_svg.check_readability(svg, target_w, max_height=target_h)
    detail = {'target_surface': surface, 'target_w': target_w,
              'target_h': target_h, 'target_height': target_h,
              'scaled_h': rep['scaled_height'], 'scaled_height': rep['scaled_height'],
              'fits_box': rep['fits_box'], 'scale': rep['scale'],
              'design_w': rep['design_w'], 'design_h': rep['design_h']}
    per_role = {}
    for role, r in rep['roles'].items():
        if r['count'] == 0:
            continue
        per_role[role] = {'min_rendered': round(r['min_rendered'], 2),
                          'threshold': r['threshold'], 'ok': r['ok']}
    detail['roles'] = per_role
    detail['pass'] = bool(ok)
    if not ok:
        detail['fail_reason'] = rep['fail_reason']
    return bool(ok), detail


def _relation_gate(ir_path, svg):
    """Run Relation QA when the IR explicitly makes relation traceability required.

    Optional/legacy IR remains compatible and is represented as a skipped,
    non-blocking layer so the release summary cannot hide whether it ran.
    """
    import yaml

    with open(ir_path, encoding='utf-8') as f:
        ir = yaml.safe_load(f) or {}
    diagram = ir.get('diagram') or {}
    required = diagram.get('relation_traceability') == 'required'
    if not required:
        return True, {'required': False, 'skipped': True,
                      'note': 'relation_traceability is optional'}

    import qa_relations
    result = qa_relations.run(ir_path, svg, json_out=None)
    detail = {'required': True, 'pass': result == 0}
    if result != 0:
        detail['fail_reason'] = 'Relation QA failed'
    return result == 0, detail


def run_case(name, ftype, ctype, svg_rel, ir_rel):
    svg = os.path.join(SK, svg_rel)
    ir = os.path.join(SK, ir_rel)
    results = {}
    # geometry (always)
    g = qa_geometry.run(svg, json_out=None)
    results['geometry'] = {'pass': g == 0}
    # semantic + layout + surface 都以 IR 为前提。CASES 中每个 case 都声明了 IR，
    # 因此 IR 文件缺失 = Release Hard-Fail（不再 pass=None 被 overall 忽略）。
    if not os.path.exists(ir):
        for k in ('semantic', 'layout', 'visual_surface', 'relations'):
            results[k] = {'pass': False, 'fail_reason': 'required IR missing',
                          'note': f'IR not found: {ir}'}
        results['overall'] = False
        results['fail_reason'] = 'required IR missing'
        return {'name': name, 'type': ftype, 'category': ctype,
                'svg': svg_rel, 'ir': ir_rel,
                'layers': results, 'pass': False,
                'fail_reason': 'required IR missing'}
    import qa_semantic
    import qa_layout
    if ftype == 'architecture':
        # 静态结构：走专属 qa_arch；无流程语义/布局层
        import qa_arch
        a = qa_arch.run(ir, svg, json_out=None)
        results['architectural'] = {'pass': a == 0}
        results['semantic'] = {'pass': None, 'note': 'n/a (architecture)'}
        results['layout'] = {'pass': None, 'note': 'n/a (architecture)'}
    else:
        s = qa_semantic.run(ir, json_out=None)
        l = qa_layout.run(ir, svg, json_out=None)
        results['semantic'] = {'pass': s == 0}
        results['layout'] = {'pass': l == 0}
    sv, sdetail = _surface_gate(ir, svg)
    results['visual_surface'] = {'pass': sv}
    if sdetail:
        results['visual_surface'].update(sdetail)
    rel, rdetail = _relation_gate(ir, svg)
    results['relations'] = {'pass': rel}
    if rdetail:
        results['relations'].update(rdetail)
    overall = all(r.get('pass') for r in results.values() if r.get('pass') is not None)
    results['overall'] = overall
    return {'name': name, 'type': ftype, 'category': ctype,
            'svg': svg_rel, 'ir': ir_rel,
            'layers': results, 'pass': overall}


def main():
    args = sys.argv[1:]
    json_path = os.path.join(HERE, 'run_summary.json')
    only = None
    if '--case' in args:
        only = args[args.index('--case') + 1]
    if '--json' in args:
        json_path = args[args.index('--json') + 1]

    selected = [c for c in CASES if only is None or c[0] == only]
    if not selected:
        print(f'no case matched: {only}'); sys.exit(2)

    print(f'=== regression_runner: {len(selected)} case(s) ===\n')
    summary = {'cases': []}
    nfails = 0
    for (name, ftype, ctype, svg_rel, ir_rel) in selected:
        r = run_case(name, ftype, ctype, svg_rel, ir_rel)
        summary['cases'].append(r)
        lyr = r['layers']
        tag = 'PASS' if r['pass'] else 'FAIL'
        if not r['pass']:
            nfails += 1
        print(f"[{tag}] {name:18s} ({ctype}/{ftype})  "
              f"{'arch=' + _mk(lyr.get('architectural')) if 'architectural' in lyr else ''}"
              f"  geometry={_mk(lyr['geometry'])}  semantic={_mk(lyr['semantic'])}  "
              f"layout={_mk(lyr['layout'])}  surface={_mk(lyr['visual_surface'])}  "
              f"relations={_mk(lyr['relations'])}")
    print()
    summary['total'] = len(selected)
    summary['passed'] = len(selected) - nfails
    summary['failed'] = nfails
    print(f'=== SUMMARY: {len(selected) - nfails}/{len(selected)} cases PASS'
          f'  ({"ALL PASS" if nfails == 0 else "HAS FAILURES"}) ===')
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f'summary written -> {json_path}')
    return 0 if nfails == 0 else 1


def _mk(r):
    if r.get('skipped'):
        return 'SKIP'
    if r.get('pass') is None:
        return r.get('note', '-')
    return 'PASS' if r['pass'] else 'FAIL'


if __name__ == '__main__':
    sys.exit(main())
