from hashlib import sha256

from .area_policy import (flybar_AreaBandPolicy, flybar_AreaDecision, flybar_BandScore,
                          flybar_AREA_MIN_HOLDOUT, flybar_AREA_MIN_SUPPORT)
from .calibration import flybar_calibrate
from .contracts import flybar_Calibration

# 数值比较时给上界留一个与残差审计一致的容差。
flybar_EPS = 1e-12


def flybar_holdout_sample_key(pairs):
    """留出样本指纹：迟到修订不改写截止时的回测样本，两种区间必须命中同一批单据。"""
    identity = '|'.join(f'{row.reference}:{row.area}:{row.censored}:{row.target}'
                        for _, row in pairs)
    return sha256(identity.encode('utf-8')).hexdigest()


def flybar_score_band(pairs, mapping, sample_key):
    """在固定的留出样本上评估一种区间，完工覆盖与未完工漏报分开记账。"""
    flybar_completed = flybar_covered = flybar_open = flybar_misses = 0
    for forecast, row in pairs:
        low, high = mapping.band(forecast)
        if row.censored:
            # 未完工单只有已耗时；超过区间上界即漏报，不计入完工覆盖率。
            if row.target is None:
                raise ValueError('截尾单据必须登记已耗时')
            flybar_open += 1
            if row.target > high + flybar_EPS:
                flybar_misses += 1
            continue
        if row.target is None:
            continue
        flybar_completed += 1
        if low - flybar_EPS <= row.target <= high + flybar_EPS:
            flybar_covered += 1
    return flybar_BandScore(sample_key, flybar_completed, flybar_covered, flybar_open, flybar_misses)


def flybar_area_band_policy(audit_pairs, calibration_pairs, global_calibration, classification, areas):
    """根据留出回测决定每个分区采用全场区间还是分区区间。

    全场区间对所有分区共用同一个样本键；分区区间在同一批留出单据上复核。
    任一门不通过（样本不一致、支持不足、覆盖率下降、未完工漏报增多）都沿用全场区间。
    """
    if classification:
        raise ValueError('分区时长区间仅用于检修耗时回归')
    sample_key = flybar_holdout_sample_key(audit_pairs)
    audit_by_area = {area: tuple(pair for pair in audit_pairs if pair[1].area == area) for area in areas}
    cal_by_area = {area: tuple(pair for pair in calibration_pairs if pair[1].area == area) for area in areas}

    decisions = []
    calibrations = {}
    for area in areas:
        area_audit = audit_by_area[area]
        global_score = flybar_score_band(area_audit, global_calibration, sample_key)
        area_calibration = flybar_calibrate(cal_by_area[area], classification)
        area_score = flybar_score_band(area_audit, area_calibration, sample_key)
        gate = flybar_admission_gate(area_audit, area_calibration, global_score, area_score, sample_key)
        if gate == 'ADOPT_AREA':
            decisions.append(flybar_AreaDecision(
                area, 'AREA', gate, area_score.completed, area_score.open_elapsed,
                global_score, area_score, area_calibration))
            calibrations[area] = area_calibration
        else:
            decisions.append(flybar_AreaDecision(
                area, 'GLOBAL', gate, global_score.completed, global_score.open_elapsed,
                global_score, area_score, area_calibration))
            calibrations[area] = global_calibration
    return flybar_AreaBandPolicy(sample_key, tuple(decisions), calibrations, tuple(areas))


def flybar_admission_gate(area_audit, area_calibration, global_score, area_score, sample_key):
    """按固定顺序走门，返回第一个否决门；全部通过才允许启用分区区间。"""
    if area_score.sample_key != global_score.sample_key or area_score.sample_key != sample_key:
        return 'SAMPLE_MISMATCH'
    if area_score.completed < flybar_AREA_MIN_HOLDOUT:
        return 'HOLDOUT_SUPPORT_LOW'
    if area_calibration.count < flybar_AREA_MIN_SUPPORT or area_calibration.status != 'RESIDUAL_VALIDATED':
        return 'CALIBRATION_SUPPORT_LOW'
    if area_score.covered < global_score.covered:
        return 'COVERAGE_DROPPED'
    if area_score.open_misses > global_score.open_misses:
        return 'OPEN_MISSES_RISEN'
    return 'ADOPT_AREA'
