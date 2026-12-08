#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
diagram_contract.py — 读取机器可加载单一真源 references/diagram-contract.yaml。

所有生成器 / 校验器共享同一份数值，避免在多个脚本里各自硬编码魔法数字再漂移。
用法：
    from diagram_contract import CONTRACT
    CONTRACT['canvas']['width']
"""
import os

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACT_PATH = os.path.join(os.path.dirname(HERE), 'references', 'diagram-contract.yaml')

# 与 diagram-contract.yaml 严格同构的“测试兜底”值。生产路径禁止静默回落：
# 契约缺失/损坏 → FAIL FAST（见 load_contract）。
_DEFAULTS = {
    'canvas': {'width': 1400, 'x_min': 50, 'x_max': 1350, 'y_min': 16, 'safe_bottom': 28},
    'geometry': {'anchor_tolerance': 3, 'overlap_tolerance': 4, 'orthogonal_tol': 1.5,
                 'stub_min': 24, 'near_overlap_gap': 16, 'near_overlap_len': 60,
                 'ingress_tol': 1.5, 'label_edge_max_distance': 32},
    'lane': {'header_height': 42, 'header_gap': 20, 'inner_padding': 24,
             'gutter': 20, 'border_width': 1},
    'typography': {
        'scale': {'title': 20, 'body': 14, 'desc': 11.5, 'edge_label': 10.5, 'note': 10},
        'text_margin': 24, 'title_max_full': 12,
        'weights': {'full': 1.0, 'ascii': 0.55, 'symbol': 1.2},
    },
    'visual_gate': {
        'min_rendered_px': {'title': 16, 'node_title': 11, 'node_desc': 9.5,
                            'edge_label': 9, 'lane_sub': 9},
        'min_scale_warn': 0.85,
        'surfaces': {'prd': 1100, 'deck': 1100, 'readme': 900, 'proposal': 1200},
        'surface_boxes': {'deck': {'max_height': 660}},
    },
    'composition': {'center_offset_ratio': 0.08, 'utilization_min': 0.40,
                    'utilization_max': 0.92},
    'layout': {'snake_jitter': 30, 'corridor_pad': 12,
               'handoff_max_span': 480, 'backward_overlap_tol': 12},
    'swimlane': {
        'max_lanes': 7,
        'decision_gap_min': 36,
        'decision_gap_preferred': {'min': 44, 'max': 52},
        'edge_label': {
            'min_width': 56, 'horizontal_padding': 16, 'height': 16,
            'baseline_offset': 11, 'segment_ratio_min': 0.40,
            'segment_ratio_max': 0.60, 'min_line_clearance': 7,
        },
        'route': {
            'visible_geometry_junction': False,
            'bend_warning_threshold': 4,
            'feedback_corridor_gap': 24,
        },
    },
    'architecture': {'layer_gap_min': 8, 'band_pad': 12, 'max_per_layer': 6,
                     'max_total': 24, 'max_relation_total': 30, 'max_fanout': 6,
                     'max_layer_jump': 2},
}


def _deep_merge(base, override):
    """递归合并；override 中的值优先。返回一个新 dict。"""
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_contract(path=CONTRACT_PATH, allow_defaults=None):
    """契约必须是单一真源。生产环境（default）下契约缺失/损坏 → 抛错 FAIL FAST，
    绝不静默退回硬编码 _DEFAULTS。仅显式 allow_defaults=True（或设环境变量
    PRODUCT_DIAGRAM_ALLOW_DEFAULTS=1）时，才在测试/开发兜底到 _DEFAULTS。"""
    if allow_defaults is None:
        allow_defaults = os.environ.get('PRODUCT_DIAGRAM_ALLOW_DEFAULTS', '') == '1'
    if yaml is None:
        if allow_defaults:
            return dict(_DEFAULTS)
        raise RuntimeError('diagram_contract: pyyaml not installed; cannot load SSOT '
                           '"references/diagram-contract.yaml" (no silent fallback)')
    if not os.path.exists(path):
        if allow_defaults:
            return dict(_DEFAULTS)
        raise RuntimeError('diagram_contract: single source of truth MISSING at '
                           f'{path} — install the contract file (fail-fast, no defaults)')
    try:
        with open(path, encoding='utf-8') as f:
            data = yaml.safe_load(f) or {}
        return _deep_merge(_DEFAULTS, data)
    except Exception as ex:
        if allow_defaults:
            return dict(_DEFAULTS)
        raise RuntimeError(f'diagram_contract: SSOT parse/load FAILED at {path}: {ex} '
                           '(fail-fast, no defaults)')


CONTRACT = load_contract()
