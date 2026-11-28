import numpy as np
from .contracts import flybar_Scaling, flybar_Support
from .derivations import flybar_FEATURE_NAMES, flybar_feature_facts, flybar_signal_row, flybar_scaled_inputs
from ..profile import flybar_AREA_NAMES


def flybar_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(flybar_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def flybar_learn_geometry(rows):
    matrix = flybar_as_matrix(rows)
    flybar_center = np.median(matrix, axis=0)
    flybar_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    flybar_width = flybar_quantiles[1] - flybar_quantiles[0]
    flybar_degenerate = flybar_width <= 1e-9
    return flybar_Scaling(tuple(flybar_center), tuple(np.where(flybar_degenerate, 1., flybar_width)),
                   tuple(name for name, flybar_closed in zip(flybar_FEATURE_NAMES, flybar_degenerate, strict=True) if flybar_closed), len(matrix))


def flybar_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def flybar_support_check(row, geometry, seen_areas):
    flybar_standard = flybar_to_standard(row.number, geometry)
    flybar_raw_positions = flybar_scaled_inputs(row.source_values)
    flybar_reasons = []
    flybar_novel = [flybar_FEATURE_NAMES[i] for i, flybar_position in enumerate(flybar_raw_positions) if not -.18 <= flybar_position <= 1.18]
    if flybar_novel:
        flybar_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        flybar_reasons.append('AREA_WITHOUT_HISTORY')
    flybar_columns = tuple(flybar_FEATURE_NAMES[i] for i in np.argsort(-np.abs(flybar_standard), kind='stable')[:3])
    flybar_distance = float(np.max(np.abs(flybar_standard)))
    if flybar_distance > 4.2:
        flybar_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return flybar_Support(flybar_distance, tuple(flybar_reasons), tuple(flybar_novel) or flybar_columns)


def flybar_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in flybar_AREA_NAMES}


def flybar_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import flybar_FIELDS
    flybar_origin = flybar_signal_row(ticket)
    raw = flybar_origin.source_values
    flybar_positive = []
    flybar_negative = []
    for flybar_position, (field,flybar_label,flybar_lower,flybar_upper) in enumerate(flybar_FIELDS):
        flybar_span = float(flybar_upper)-float(flybar_lower)
        flybar_step = max(.01, flybar_span*.04)
        flybar_measure = raw[flybar_position]
        flybar_upper_perturbation = list(raw)
        flybar_lower_perturbation = list(raw)
        flybar_upper_perturbation[flybar_position] = flybar_measure + flybar_step
        flybar_lower_perturbation[flybar_position] = max(0.,flybar_measure-flybar_step)
        flybar_up = flybar_signal_row(replace(ticket,readings=tuple(flybar_upper_perturbation)))
        flybar_down = flybar_signal_row(replace(ticket,readings=tuple(flybar_lower_perturbation)))
        flybar_positive.append((field,flybar_label,flybar_measure,flybar_upper_perturbation[flybar_position],flybar_up))
        flybar_negative.append((field,flybar_label,flybar_measure,flybar_lower_perturbation[flybar_position],flybar_down))
    flybar_findings = []
    baseline = flybar_to_standard(flybar_origin.number,geometry)
    for flybar_up,flybar_down in zip(flybar_positive,flybar_negative,strict=True):
        flybar_high_delta = flybar_to_standard(flybar_up[-1].number,geometry)-baseline
        flybar_low_delta = flybar_to_standard(flybar_down[-1].number,geometry)-baseline
        flybar_fields = tuple(flybar_FEATURE_NAMES[flybar_slot] for flybar_slot,value in enumerate(flybar_high_delta) if abs(value)>1e-8)
        flybar_findings.append({'field':flybar_up[0],'label':flybar_up[1],'original':flybar_up[2],'low':flybar_down[3],'high':flybar_up[3],
                         'lower_input':flybar_down[-1].number,'upper_input':flybar_up[-1].number,'affected':flybar_fields,
                         'span_movement':float(np.linalg.norm(flybar_high_delta-flybar_low_delta))})
    return flybar_findings


def flybar_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = flybar_to_standard(flybar_as_matrix(samples),geometry)
    flybar_violations = []
    for flybar_slot, name in enumerate(flybar_FEATURE_NAMES):
        flybar_column = matrix[:,flybar_slot]
        flybar_center = float(np.median(flybar_column))
        flybar_deviations = np.abs(flybar_column-flybar_center)
        flybar_violations.append({'feature':name,'max_robust_distance':float(np.max(flybar_deviations)),
                           'beyond_training_width':int(np.count_nonzero(flybar_deviations>1.)),
                           'same_center':int(np.count_nonzero(flybar_deviations<1e-6))})
    return flybar_violations
def flybar_summarize_feature_flags(rows, geometry, observed_areas):
    items = [flybar_support_check(row,geometry,observed_areas) for row in rows]
    flybar_counters = {}
    for flybar_item in items:
        for flybar_column in flybar_item.contributing:
            if flybar_item.reasons:
                flybar_counters[flybar_column] = flybar_counters.get(flybar_column,0) + 1
    return {'review_columns':flybar_counters,'observed':len(items),'accepted':sum(flybar_item.accepted for flybar_item in items),
            'out_of_support':sum(not flybar_item.accepted for flybar_item in items)}
