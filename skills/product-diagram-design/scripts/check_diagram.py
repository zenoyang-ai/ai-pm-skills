#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_diagram.py — One-click QA for a product-diagram-design SVG (+ optional IR).

Runs geometry QA (always), and semantic + layout + target-surface readability QA
if an IR yaml is provided.
If the IR opts into relation_traceability=required, also verifies exact IR↔SVG
node-title/edge-label identity.  Without an IR it intentionally preserves the
geometry-only exit-code compatibility, but reports a partial, non-release result.
Use --release to enforce the production release policy: Flowchart/Swimlane
must use required Relation QA, while Architecture must use its dedicated
production/experimental entry point.

  usage:
    check_diagram.py path/to/diagram.svg [--ir diagram.ir.yaml] [--release]
        [--visual-receipt review.yaml] [--json out.json]

Exit code: 0 = all executed checks pass, 1 = any executed QA failed. With an IR,
``validation_complete`` means every applicable check passed; only an explicit
``--release`` plus the production policy can set ``release_ready``. Without an
IR, the compatible geometry-only result is explicitly partial and is not
release-ready.
"""

import os
import sys
import hashlib
import re

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import qa_geometry
import json

PRODUCTION_RELEASE_TYPES = {'flowchart', 'swimlane'}

VISUAL_CHECKS_BY_TYPE = {
    'flowchart': ('happy_path', 'decision_and_labels', 'line_dominance'),
    'swimlane': (
        'owner_readability', 'happy_path', 'fanout_readability',
        'feedback_readability', 'decision_and_labels', 'line_dominance',
    ),
}
VISUAL_CHECK_VALUES = {'pass', 'not_applicable'}
SHA256_RE = re.compile(r'^[0-9a-fA-F]{64}$')


def _load_diagram_meta(ir_path):
    try:
        import yaml
        with open(ir_path, encoding='utf-8') as f:
            ir = yaml.safe_load(f) or {}
        if not isinstance(ir, dict):
            return {}
        diagram = ir.get('diagram') or {}
        return diagram if isinstance(diagram, dict) else {}
    except Exception:
        return {}


def _diagram_type(ir_path):
    return _load_diagram_meta(ir_path).get('type')


def _relation_traceability_required(ir_path):
    return _load_diagram_meta(ir_path).get('relation_traceability') == 'required'


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _load_visual_receipt(path, current_svg_path=None, ir_path=None):
    """Load a visual receipt and bind a passing receipt to the current artifact.

    A receipt remains a human/visual evidence layer, not a replacement for
    geometry or semantic QA.  When it says ``pass``, though, it must prove which
    SVG and reviewed asset were inspected, at the declared target surface, and
    must provide the canonical checklist for that diagram type.
    """
    try:
        import yaml
        with open(path, encoding='utf-8') as f:
            payload = yaml.safe_load(f) or {}
    except Exception as exc:
        return {'status': 'fail', 'source': path}, [f'[visual-receipt] cannot read: {exc}']

    review = payload.get('visual_review', payload) if isinstance(payload, dict) else {}
    if not isinstance(review, dict):
        return {'status': 'fail', 'source': path}, ['[visual-receipt] visual_review must be an object']
    status = review.get('status')
    detail = dict(review)
    detail['source'] = path
    detail['bound_to_current_artifact'] = False
    detail['required_visual_checks_complete'] = False
    issues = []
    if status not in {'pass', 'fail', 'pending'}:
        issues.append('[visual-receipt] status must be pass, fail, or pending')
        detail['status'] = 'fail'
    if status == 'pass':
        diagram = _load_diagram_meta(ir_path) if ir_path else {}
        diagram_type = diagram.get('type')
        expected_surface = diagram.get('target_surface')
        target_surface = review.get('target_surface')
        target_surface_ok = bool(
            isinstance(expected_surface, str) and expected_surface and
            target_surface == expected_surface)
        if ir_path is None:
            issues.append('[visual-receipt] a pass receipt requires --ir to '
                          'bind target_surface and diagram type')
        elif not isinstance(expected_surface, str) or not expected_surface:
            issues.append('[visual-receipt] IR must declare diagram.target_surface '
                          'for a pass receipt')
        if not isinstance(target_surface, str) or not target_surface:
            issues.append('[visual-receipt] pass receipt must include target_surface')
        elif not target_surface_ok:
            issues.append('[visual-receipt] target_surface does not match '
                          f'IR diagram.target_surface ({expected_surface!r})')

        source_sha = review.get('source_svg_sha256')
        source_ok = False
        if not isinstance(source_sha, str) or not SHA256_RE.fullmatch(source_sha):
            issues.append('[visual-receipt] pass receipt must include a valid '
                          'source_svg_sha256')
        elif not current_svg_path:
            issues.append('[visual-receipt] current SVG path is required to bind '
                          'source_svg_sha256')
        elif not os.path.isfile(current_svg_path):
            issues.append(f'[visual-receipt] current SVG not found: {current_svg_path}')
        else:
            actual_source_sha = _sha256_file(current_svg_path)
            detail['actual_source_svg_sha256'] = actual_source_sha
            source_ok = actual_source_sha.lower() == source_sha.lower()
            if not source_ok:
                issues.append('[visual-receipt] source_svg_sha256 does not match '
                              f'{current_svg_path}')

        checks = review.get('checks')
        required_checks = VISUAL_CHECKS_BY_TYPE.get(diagram_type, ())
        detail['required_visual_check_keys'] = list(required_checks)
        checks_complete = False
        if not required_checks:
            issues.append('[visual-receipt] pass receipt requires a supported IR '
                          f'diagram type, got {diagram_type!r}')
        elif not isinstance(checks, dict):
            issues.append('[visual-receipt] a pass receipt must include checks as '
                          'an object')
        else:
            missing = [key for key in required_checks if key not in checks]
            unknown = sorted(set(checks) - set(required_checks))
            invalid = sorted(
                f'{key}={checks[key]!r}' for key in required_checks
                if key in checks and checks[key] not in VISUAL_CHECK_VALUES)
            if missing:
                issues.append('[visual-receipt] missing canonical visual checks: '
                              + ', '.join(missing))
            if unknown:
                issues.append('[visual-receipt] unknown visual check keys: '
                              + ', '.join(unknown))
            if invalid:
                issues.append('[visual-receipt] visual checks must be pass or '
                              'not_applicable: ' + ', '.join(invalid))
            checks_complete = not missing and not unknown and not invalid
        detail['required_visual_checks_complete'] = checks_complete

        expected_sha = review.get('reviewed_asset_sha256')
        asset_path = review.get('reviewed_asset_path')
        asset_ok = False
        if not isinstance(expected_sha, str) or not SHA256_RE.fullmatch(expected_sha):
            issues.append('[visual-receipt] pass receipt must include a valid '
                          'reviewed_asset_sha256')
        if not isinstance(asset_path, str) or not asset_path.strip():
            issues.append('[visual-receipt] pass receipt must include reviewed_asset_path')
        else:
            resolved = asset_path if os.path.isabs(asset_path) else os.path.join(
                os.path.dirname(os.path.abspath(path)), asset_path)
            detail['resolved_reviewed_asset_path'] = resolved
            if not os.path.isfile(resolved):
                issues.append(f'[visual-receipt] reviewed asset not found: {resolved}')
            elif isinstance(expected_sha, str) and SHA256_RE.fullmatch(expected_sha):
                actual_sha = _sha256_file(resolved)
                detail['actual_asset_sha256'] = actual_sha
                asset_ok = actual_sha.lower() == expected_sha.lower()
                if not asset_ok:
                    issues.append('[visual-receipt] reviewed_asset_sha256 does not match '
                                  f'{resolved}')
        detail['bound_to_current_artifact'] = bool(
            source_ok and asset_ok and target_surface_ok)
    return detail, issues


def _release_policy_issues(ir_path):
    """Return fail-closed maturity policy issues for ``--release``.

    The generic CLI is the production gate for Flowchart/Swimlane only.
    Architecture has a separate validator/renderer, and Product Capability
    Matrix has a separate production builder; allowing either through this
    path would turn a compatibility check into a false release certificate.
    """
    diagram = _load_diagram_meta(ir_path)
    diagram_type = diagram.get('type')
    if diagram_type in PRODUCTION_RELEASE_TYPES:
        if diagram.get('relation_traceability') != 'required':
            return [
                '[release] relation_traceability must be required for '
                f'production {diagram_type} diagrams'
            ]
        return []
    if diagram_type == 'architecture':
        if diagram.get('presentation_grammar') == 'capability_matrix':
            return [
                '[release] Product Capability Matrix uses its production entry: '
                'python scripts/build_product.py --from-ir <ir> --out <prefix>'
            ]
        return [
            '[release] System / AI Architecture is experimental and is not '
            'releasable via check_diagram.py --release'
        ]
    return [
        f"[release] diagram type '{diagram_type or '<missing>'}' is not a "
        'supported production type for check_diagram.py --release '
        '(expected flowchart or swimlane)'
    ]


def _surface_gate(ir_path, svg_path):
    """Check readability at IR.diagram.target_surface without rendering PNG.

    ``check_diagram`` is the normal one-click path, so it must not leave the
    surface gate to the separate regression runner.  Missing or unknown
    target_surface is a failure rather than an implicit default width.
    """
    try:
        import yaml
        import render_svg
        with open(ir_path, encoding='utf-8') as f:
            ir = yaml.safe_load(f) or {}
        surface = (ir.get('diagram') or {}).get('target_surface')
        try:
            spec = render_svg.surface_spec(surface)
        except ValueError as exc:
            return False, {
                'target_surface': surface,
                'target_width': None,
                'target_height': None,
                'fits_box': False,
                'fail_reason': str(exc),
            }
        width = spec['width']
        max_height = spec['max_height']
        ok, report = render_svg.check_readability(
            svg_path, width, max_height=max_height)
        roles = {}
        for role, item in report['roles'].items():
            if item['count'] == 0:
                continue
            roles[role] = {
                'count': item['count'],
                'min_rendered': round(item['min_rendered'], 2),
                'threshold': item['threshold'],
                'ok': item['ok'],
            }
        detail = {
            'target_surface': surface,
            'target_width': width,
            'target_height': report['target_height'],
            'scaled_height': report['scaled_height'],
            'fits_box': report['fits_box'],
            'scale': report['scale'],
            'roles': roles,
        }
        if not ok:
            detail['fail_reason'] = report['fail_reason']
        return bool(ok), detail
    except Exception as exc:
        return False, {'target_surface': None,
                       'target_width': None,
                       'fail_reason': f'surface gate error: {exc}'}


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    svg_path = args[0]
    ir_path = None
    json_out = None
    visual_receipt_path = None
    release_mode = '--release' in args
    if '--ir' in args:
        ir_path = args[args.index('--ir') + 1]
    if '--json' in args:
        json_out = args[args.index('--json') + 1]
    if '--visual-receipt' in args:
        visual_receipt_path = args[args.index('--visual-receipt') + 1]

    merged = {
        'svg': svg_path,
        'pass': True,
        'results': {},
        'validation_complete': False,
        'release_ready': False,
        'visual_review': {'status': 'pending', 'source': 'not_provided'},
        'visual_receipt_bound_to_current_artifact': False,
        'required_visual_checks_complete': False,
        'delivery_ready': False,
    }
    diagram_type = _diagram_type(ir_path) if ir_path else None
    if visual_receipt_path:
        visual_review, visual_issues = _load_visual_receipt(
            visual_receipt_path, current_svg_path=svg_path, ir_path=ir_path)
        merged['visual_review'] = visual_review
        merged['visual_review_issues'] = visual_issues
        merged['visual_receipt_bound_to_current_artifact'] = bool(
            visual_review.get('bound_to_current_artifact'))
        merged['required_visual_checks_complete'] = bool(
            visual_review.get('required_visual_checks_complete'))
        merged['pass'] = merged['pass'] and not visual_issues
    if release_mode and ir_path:
        policy_issues = _release_policy_issues(ir_path)
        merged['results']['release_policy'] = 0 if not policy_issues else 1
        merged['release_policy_issues'] = policy_issues
        merged['pass'] = merged['pass'] and not policy_issues

    # geometry
    g = qa_geometry.run(svg_path, json_out=None)
    merged['results']['geometry'] = 0 if g == 0 else 1
    merged['pass'] = merged['pass'] and g == 0

    # architecture: 静态结构，走专属 qa_arch；不再套用流程语义/layout
    if ir_path and diagram_type == 'architecture':
        import qa_arch
        a = qa_arch.run(ir_path, svg_path, json_out=None)
        merged['results']['arch'] = 0 if a == 0 else 1
        merged['pass'] = merged['pass'] and a == 0
        merged['results']['semantic'] = 'skipped (architecture)'
        merged['results']['layout'] = 'skipped (architecture)'
        merged['results']['relations'] = 'skipped (architecture)'
        surface_ok, surface_detail = _surface_gate(ir_path, svg_path)
        merged['results']['visual_surface'] = 0 if surface_ok else 1
        merged['pass'] = merged['pass'] and surface_ok
        merged['surface_detail'] = surface_detail
    elif ir_path:
        import qa_semantic
        s = qa_semantic.run(ir_path, json_out=None)
        merged['results']['semantic'] = 0 if s == 0 else 1
        merged['pass'] = merged['pass'] and s == 0

        # layout
        import qa_layout
        l = qa_layout.run(ir_path, svg_path, json_out=None)
        merged['results']['layout'] = 0 if l == 0 else 1
        merged['pass'] = merged['pass'] and l == 0
        if _relation_traceability_required(ir_path):
            import qa_relations
            r = qa_relations.run(ir_path, svg_path, json_out=None)
            merged['results']['relations'] = 0 if r == 0 else 1
            merged['pass'] = merged['pass'] and r == 0
        else:
            if release_mode and diagram_type in PRODUCTION_RELEASE_TYPES:
                merged['results']['relations'] = (
                    'blocked (release requires relation_traceability=required)')
            else:
                merged['results']['relations'] = 'skipped (optional)'
        surface_ok, surface_detail = _surface_gate(ir_path, svg_path)
        merged['results']['visual_surface'] = 0 if surface_ok else 1
        merged['pass'] = merged['pass'] and surface_ok
        merged['surface_detail'] = surface_detail
    else:
        merged['results']['semantic'] = 'skipped (no --ir)'
        merged['results']['layout'] = 'skipped (no --ir)'
        merged['results']['relations'] = 'skipped (no --ir)'
        merged['results']['visual_surface'] = 'skipped (no --ir)'

    if ir_path:
        merged['status'] = 'pass' if merged['pass'] else 'fail'
        merged['validation_complete'] = bool(merged['pass'])
        merged['release_ready'] = bool(release_mode and merged['pass'])
        merged['delivery_ready'] = bool(
            merged['release_ready']
            and merged['visual_review'].get('status') == 'pass'
            and merged['visual_receipt_bound_to_current_artifact']
            and merged['required_visual_checks_complete'])
        checkpoint = 'PASS' if merged['pass'] else 'FAIL'
    elif release_mode:
        merged['pass'] = False
        merged['status'] = 'fail'
        merged['release_ready'] = False
        merged['delivery_ready'] = False
        merged['release_required_ir'] = True
        checkpoint = 'RELEASE FAIL (missing IR; pass --ir; NOT RELEASE READY)'
    else:
        merged['status'] = 'partial' if merged['pass'] else 'partial_fail'
        merged['release_ready'] = False
        merged['delivery_ready'] = False
        checkpoint = ('PARTIAL PASS (geometry only; NOT RELEASE READY)'
                      if merged['pass'] else
                      'PARTIAL FAIL (geometry failed; NOT RELEASE READY)')
    for issue in merged.get('release_policy_issues', []):
        print(issue)
    for issue in merged.get('visual_review_issues', []):
        print(issue)
    print("\n=== checkpoint: %s ===" % checkpoint)
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
    return 0 if merged['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
