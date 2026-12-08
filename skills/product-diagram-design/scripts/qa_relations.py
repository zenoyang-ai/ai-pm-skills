#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QA for explicit IR-edge to SVG relation and edge-label traceability.

When ``diagram.relation_traceability`` is ``required``, every IR node and edge
must have matching SVG identity and key text. Edges also need matching
endpoints, and a labeled edge owns exactly one label whose rectangle stays
close to that edge. Legacy IR may omit this contract; in that case the checker
reports a warning and does not pretend that traceability was proved.
"""

import html
import json
import math
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from diagram_contract import CONTRACT


MAX_LABEL_DISTANCE = CONTRACT['geometry']['label_edge_max_distance']


def _attr(attrs, name):
    match = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', attrs)
    return match.group(1) if match else None


def _path_points(value):
    return [(float(x), float(y)) for _, x, y in
            re.findall(r'([ML])\s*(-?[\d.]+)[, ]\s*(-?[\d.]+)', value)]


def _normalize_label_text(value):
    """Normalize rendered SVG text before comparing it with IR edge.label."""
    without_tags = re.sub(r'<[^>]+>', ' ', value or '')
    return re.sub(r'\s+', ' ', html.unescape(without_tags)).strip()


def _parse_svg(path):
    with open(path, encoding='utf-8') as handle:
        source = handle.read()
    nodes = []
    node_titles = {}
    for match in re.finditer(
            r'<g\b([^>]*)class="([^"]*\bnode\b[^"]*)"([^>]*)>(.*?)</g>',
            source, re.S):
        attrs = match.group(1) + match.group(3)
        node_id = _attr(attrs, 'data-id')
        if node_id:
            nodes.append(node_id)
            title_values = re.findall(
                r'<text\b[^>]*class="[^"]*\bn-title\b[^"]*"[^>]*>'
                r'(.*?)</text>', match.group(4), re.S)
            node_titles.setdefault(node_id, []).append(
                _normalize_label_text(' '.join(title_values)))

    edges = []
    for match in re.finditer(r'<path\b([^>]*)d="([^"]*)"([^>]*)/?>', source, re.S):
        attrs = match.group(1) + match.group(3)
        if 'edge' not in attrs:
            continue
        points = _path_points(match.group(2))
        if not points:
            continue
        edges.append({
            'relation_id': _attr(attrs, 'data-relation-id'),
            'from': _attr(attrs, 'data-from'),
            'to': _attr(attrs, 'data-to'),
            'points': points,
        })

    labels = []
    for match in re.finditer(r'<rect\b([^>]*)data-role="edge-label"([^>]*)/?>',
                             source, re.S):
        attrs = match.group(1) + match.group(2)
        try:
            rect = (
                float(_attr(attrs, 'x') or 0),
                float(_attr(attrs, 'y') or 0),
                float(_attr(attrs, 'width') or 0),
                float(_attr(attrs, 'height') or 0),
            )
        except ValueError:
            rect = None
        # The shared renderer emits the label rect and its text inside the
        # same <g>.  Read the nearest enclosing label group so text can be
        # checked in addition to relation-id and geometry.
        group_start = source.rfind('<g', 0, match.start())
        group_end = source.find('</g>', match.end())
        group_body = (source[match.end():group_end]
                      if group_start >= 0 and group_end >= match.end() else '')
        text_values = re.findall(r'<text\b[^>]*>(.*?)</text>', group_body, re.S)
        labels.append({'relation_id': _attr(attrs, 'data-relation-id'),
                       'rect': rect,
                       'text': _normalize_label_text(' '.join(text_values))})
    return {'source': source, 'nodes': nodes, 'node_titles': node_titles,
            'edges': edges, 'labels': labels}


def _axis_segment_distance(rect, p1, p2):
    """Distance between a rectangle and one horizontal/vertical segment."""
    if rect is None:
        return math.inf
    rx, ry, rw, rh = rect
    rright, rbottom = rx + rw, ry + rh
    x1, y1 = p1
    x2, y2 = p2
    if abs(y1 - y2) <= 0.5:  # horizontal
        lo, hi = sorted((x1, x2))
        dx = max(rx - hi, lo - rright, 0)
        dy = 0 if ry <= y1 <= rbottom else min(abs(y1 - ry), abs(y1 - rbottom))
        return math.hypot(dx, dy)
    if abs(x1 - x2) <= 0.5:  # vertical
        lo, hi = sorted((y1, y2))
        dy = max(ry - hi, lo - rbottom, 0)
        dx = 0 if rx <= x1 <= rright else min(abs(x1 - rx), abs(x1 - rright))
        return math.hypot(dx, dy)
    return math.inf


def _label_route_distance(rect, points):
    return min((_axis_segment_distance(rect, a, b)
                for a, b in zip(points, points[1:])), default=math.inf)


def _duplicates(values):
    seen = set()
    duplicates = []
    for value in values:
        if value in seen and value not in duplicates:
            duplicates.append(value)
        seen.add(value)
    return duplicates


def run(ir_path, svg_path, json_out=None):
    if yaml is None:
        print('ERROR: pyyaml required')
        return 2
    with open(ir_path, encoding='utf-8') as handle:
        ir = yaml.safe_load(handle) or {}
    diagram = ir.get('diagram') or {}
    strict = diagram.get('relation_traceability') == 'required'
    ir_nodes = ir.get('nodes') or []
    ir_edges = ir.get('edges') or []
    svg = _parse_svg(svg_path)
    issues = []
    warnings = []

    ir_node_ids = [node.get('id') for node in ir_nodes]
    ir_edge_ids = [edge.get('id') for edge in ir_edges]
    for value in _duplicates(ir_node_ids):
        issues.append(f"[relations][node] duplicate IR node id '{value}'")
    if strict:
        for value in _duplicates(ir_edge_ids):
            issues.append(f"[relations][edge] duplicate IR edge id '{value}'")
        for edge in ir_edges:
            if not edge.get('id'):
                issues.append(f"[relations][edge] {edge.get('from')}->{edge.get('to')} "
                              'is missing required id')
        if set(ir_node_ids) != set(svg['nodes']):
            missing = sorted(set(ir_node_ids) - set(svg['nodes']))
            extra = sorted(set(svg['nodes']) - set(ir_node_ids))
            if missing:
                issues.append(f"[relations][node] SVG is missing IR nodes {missing}")
            if extra:
                issues.append(f"[relations][node] SVG has unregistered nodes {extra}")
        for value in _duplicates(svg['nodes']):
            issues.append(f"[relations][node] duplicate SVG node id '{value}'")
        for node in ir_nodes:
            node_id = node.get('id')
            expected_title = _normalize_label_text(node.get('title'))
            if not expected_title:
                continue
            rendered_titles = svg['node_titles'].get(node_id, [])
            rendered_title = _normalize_label_text(' '.join(rendered_titles))
            if rendered_title != expected_title:
                issues.append(f"[relations][node] title mismatch for '{node_id}': IR "
                              f"'{expected_title}', SVG '{rendered_title}'")
    else:
        warnings.append('[relations] relation_traceability is optional; exact IR↔SVG '
                        'relation coverage was not asserted')

    svg_edge_ids = [edge.get('relation_id') for edge in svg['edges']]
    if strict:
        if any(not value for value in svg_edge_ids):
            issues.append('[relations][edge] strict SVG relation path is missing '
                          'data-relation-id')
        for value in _duplicates(svg_edge_ids):
            issues.append(f"[relations][edge] duplicate SVG relation id '{value}'")
        if set(ir_edge_ids) != set(svg_edge_ids):
            missing = sorted(set(ir_edge_ids) - set(svg_edge_ids))
            extra = sorted(set(svg_edge_ids) - set(ir_edge_ids))
            if missing:
                issues.append(f"[relations][edge] SVG is missing IR relations {missing}")
            if extra:
                issues.append(f"[relations][edge] SVG has unregistered relations {extra}")

        svg_by_id = {edge.get('relation_id'): edge for edge in svg['edges']}
        for edge in ir_edges:
            relation_id = edge.get('id')
            rendered = svg_by_id.get(relation_id)
            if rendered is None:
                continue
            if rendered.get('from') != edge.get('from') or rendered.get('to') != edge.get('to'):
                issues.append(f"[relations][edge] '{relation_id}' endpoint mismatch: IR "
                              f"{edge.get('from')}->{edge.get('to')}, SVG "
                              f"{rendered.get('from')}->{rendered.get('to')}")

        labels_by_id = {}
        for label in svg['labels']:
            relation_id = label.get('relation_id')
            if not relation_id:
                issues.append('[relations][label] edge label is missing '
                              'data-relation-id')
                continue
            labels_by_id.setdefault(relation_id, []).append(label)
        for relation_id, labels in labels_by_id.items():
            if len(labels) > 1:
                issues.append(f"[relations][label] relation '{relation_id}' has "
                              f'{len(labels)} SVG labels (expect 1)')
            if relation_id not in set(ir_edge_ids):
                issues.append(f"[relations][label] SVG label references unregistered "
                              f"relation '{relation_id}'")
        for edge in ir_edges:
            relation_id = edge.get('id')
            if not (edge.get('label') or '').strip():
                if labels_by_id.get(relation_id):
                    issues.append(f"[relations][label] unlabeled relation '{relation_id}' "
                                  'has an SVG edge label')
                continue
            labels = labels_by_id.get(relation_id, [])
            if len(labels) != 1:
                issues.append(f"[relations][label] labeled relation '{relation_id}' "
                              f'has {len(labels)} SVG labels (expect 1)')
                continue
            rendered = svg_by_id.get(relation_id)
            distance = _label_route_distance(labels[0]['rect'],
                                             rendered['points']) if rendered else math.inf
            if distance > MAX_LABEL_DISTANCE:
                issues.append(f"[relations][label] label for '{relation_id}' is "
                              f'{distance:.1f}px from its edge (> {MAX_LABEL_DISTANCE}px)')
            expected_text = _normalize_label_text(edge.get('label'))
            rendered_text = labels[0].get('text', '')
            if rendered_text != expected_text:
                issues.append(f"[relations][label] text mismatch for '{relation_id}': IR "
                              f"'{expected_text}', SVG '{rendered_text}'")

    total = len(issues)
    result = {'ir': ir_path, 'svg': svg_path, 'strict': strict,
              'issues': issues, 'warnings': warnings, 'total': total}
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
    print(f'=== qa_relations: {svg_path} ===')
    if total == 0:
        print('PASS: IR↔SVG relation contract holds' if strict
              else 'PASS: legacy optional relation contract (not asserted)')
    else:
        for issue in issues:
            print('   ', issue)
    for warning in warnings:
        print('   [warn]', warning)
    return 0 if total == 0 else 1


if __name__ == '__main__':
    args = sys.argv[1:]
    if len(args) < 2:
        print('usage: qa_relations.py IR.yaml diagram.svg [--json report.json]')
        sys.exit(2)
    output = None
    if '--json' in args:
        output = args[args.index('--json') + 1]
    sys.exit(run(args[0], args[1], output))
