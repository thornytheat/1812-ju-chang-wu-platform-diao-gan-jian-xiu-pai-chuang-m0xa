from dataclasses import replace
from datetime import timedelta

import pytest

from flybarservice.curtain_replay.area_bands import (
    flybar_admission_gate, flybar_area_band_policy, flybar_holdout_sample_key, flybar_score_band)
from flybarservice.curtain_replay.area_policy import flybar_AREA_MIN_HOLDOUT
from flybarservice.curtain_replay.contracts import flybar_Calibration
from flybarservice.flybar_history.service import flybar_for_decision
from flybarservice.profile import flybar_AREA_NAMES


def _signal(session, reference):
    return session.live_signals[reference]


def _pairs(session, records):
    from flybarservice.inspection_fit.service import flybar_paired
    from flybarservice.winch_signals.service import flybar_signal_row
    return flybar_paired(session.model, tuple(flybar_signal_row(r) for r in records))


def _identity_calibration(radius):
    # 无偏、单位斜率的回归区间，便于在合成样本上精确控制覆盖与漏报。
    return flybar_Calibration(0., 1., radius, 16, 'RESIDUAL_VALIDATED', False)


def test_policy_uses_one_shared_holdout_sample_key(session):
    policy = session.area_policy
    assert policy.sample_key
    assert [decision.area for decision in policy.decisions] == list(flybar_AREA_NAMES)
    for decision in policy.decisions:
        assert decision.global_score.sample_key == policy.sample_key
        assert decision.area_score.sample_key == policy.sample_key


def test_coverage_drop_falls_back_to_global_band(session):
    decisions = {decision.area: decision for decision in session.area_policy.decisions}
    # 台口与后台的分区区间在同批留出单上覆盖率更低，必须沿用全场区间。
    for area in ('台口吊杆', '后台吊杆'):
        decision = decisions[area]
        assert decision.adopted == 'GLOBAL'
        assert decision.gate == 'COVERAGE_DROPPED'
        assert decision.area_score.covered < decision.global_score.covered
        assert session.area_policy.mapping_for(area) is session.calibration


def test_equal_coverage_adopts_narrower_area_band(session):
    decision = next(d for d in session.area_policy.decisions if d.area == '中台吊杆')
    assert decision.adopted == 'AREA'
    assert decision.gate == 'ADOPT_AREA'
    assert decision.area_score.covered == decision.global_score.covered
    assert decision.area_score.open_misses == decision.global_score.open_misses
    assert session.area_policy.mapping_for('中台吊杆') is decision.area_calibration


def test_pending_tickets_quote_only_approved_bands(session):
    for candidate in session.candidates:
        approved = session.area_policy.mapping_for(candidate.area)
        signal = session.live_signals[candidate.reference]
        expected = tuple(round(v, 6) for v in approved.band(session.model.predict(signal.number)))
        assert candidate.band == expected


def test_censored_record_counts_as_open_miss_but_not_coverage(session):
    anchor = next(iter(session.live_signals.values()))
    calibration = _identity_calibration(radius=2.0)
    # 已耗时 10 落在区间 [3,7] 上界之外：记一次未完工漏报。
    open_over = replace(anchor, target=10., censored=True)
    # 已耗时 4 仍在区间内：不漏报。
    open_inside = replace(anchor, target=4., censored=True)
    # 完工真值 5 在区间内：计入完工覆盖。
    closed = replace(anchor, target=5., censored=False)
    pairs = tuple((float(t), row) for t, row in ((5., open_over), (4., open_inside), (5., closed)))
    key = flybar_holdout_sample_key(pairs)
    score = flybar_score_band(pairs, calibration, key)
    assert score.completed == 1 and score.covered == 1
    assert score.open_elapsed == 2 and score.open_misses == 1
    assert score.coverage == 1.0 and score.open_miss_rate == 0.5


def test_censored_record_requires_elapsed_time(session):
    anchor = next(iter(session.live_signals.values()))
    pairs = ((5., replace(anchor, target=None, censored=True)),)
    with pytest.raises(ValueError, match='已耗时'):
        flybar_score_band(pairs, _identity_calibration(2.0), flybar_holdout_sample_key(pairs))


def test_open_miss_increase_vetoes_area_band(session):
    anchor = next(iter(session.live_signals.values()))
    area = anchor.area
    completed = [replace(anchor, area=area, target=5. + 0.2 * i, censored=False) for i in range(10)]
    open_rows = [replace(anchor, area=area, target=9., censored=True),
                 replace(anchor, area=area, target=2., censored=True)]
    rows = tuple(completed + open_rows)
    pairs = tuple((5., row) for row in rows)
    key = flybar_holdout_sample_key(pairs)
    global_mapping = _identity_calibration(radius=5.0)   # 上界 10，两张未完工单都不漏
    area_mapping = _identity_calibration(radius=2.0)     # 上界 7，已耗时 9 的单据漏报
    global_score = flybar_score_band(pairs, global_mapping, key)
    area_score = flybar_score_band(pairs, area_mapping, key)
    assert global_score.covered == area_score.covered
    gate = flybar_admission_gate(pairs, area_mapping, global_score, area_score, key)
    assert gate == 'OPEN_MISSES_RISEN'


def test_sample_mismatch_refuses_to_switch_version(session):
    anchor = next(iter(session.live_signals.values()))
    area = anchor.area
    rows = tuple(replace(anchor, area=area, target=5., censored=False) for _ in range(10))
    pairs = tuple((5., row) for row in rows)
    mapping = _identity_calibration(2.0)
    score = flybar_score_band(pairs, mapping, flybar_holdout_sample_key(pairs))
    foreign = replace(score, sample_key='另一个样本批次')
    assert flybar_admission_gate(pairs, mapping, score, foreign, score.sample_key) == 'SAMPLE_MISMATCH'


def test_thin_holdout_cannot_support_area_band(session):
    anchor = next(iter(session.live_signals.values()))
    area = anchor.area
    rows = tuple(replace(anchor, area=area, target=5., censored=False)
                 for _ in range(flybar_AREA_MIN_HOLDOUT - 1))
    pairs = tuple((5., row) for row in rows)
    mapping = _identity_calibration(2.0)
    key = flybar_holdout_sample_key(pairs)
    score = flybar_score_band(pairs, mapping, key)
    assert flybar_admission_gate(pairs, mapping, score, score, key) == 'HOLDOUT_SUPPORT_LOW'


def test_low_support_calibration_keeps_global_band(session):
    anchor = next(iter(session.live_signals.values()))
    area = anchor.area
    rows = tuple(replace(anchor, area=area, target=5., censored=False) for _ in range(10))
    pairs = tuple((5., row) for row in rows)
    weak = flybar_Calibration(0., 1., 1.0, 4, 'LOW_SUPPORT', False)
    key = flybar_holdout_sample_key(pairs)
    score = flybar_score_band(pairs, weak, key)
    assert flybar_admission_gate(pairs, weak, score, score, key) == 'CALIBRATION_SUPPORT_LOW'


def test_full_policy_compares_global_and_area_on_identical_rows(session):
    audit = _pairs(session, session.replay.audit.booked)
    calibration_pairs = _pairs(session, session.replay.calibration.booked)
    policy = flybar_area_band_policy(audit, calibration_pairs, session.calibration, False, flybar_AREA_NAMES)
    references = [row.reference for _, row in audit]
    assert len(references) == len(set(references))
    for decision in policy.decisions:
        area_rows = [pair for pair in audit if pair[1].area == decision.area]
        assert decision.holdout_completed + decision.holdout_open == len(area_rows)
        assert decision.global_score.completed == decision.area_score.completed
        assert decision.global_score.open_elapsed == decision.area_score.open_elapsed


def test_classification_mode_rejects_duration_policy(session):
    audit = _pairs(session, session.replay.audit.booked)
    with pytest.raises(ValueError, match='回归'):
        flybar_area_band_policy(audit, audit, session.calibration, True, flybar_AREA_NAMES)


def test_policy_function_routes_open_miss_veto(session, monkeypatch):
    # 穿过完整策略函数：把某分区校准收窄，让截尾单落在全场与分区两个上界之间。
    from flybarservice.curtain_replay import area_bands
    target_area = '中台吊杆'
    narrow = _identity_calibration(radius=1.0)
    wide = _identity_calibration(radius=5.0)

    def fake_calibrate(pairs, classification):
        return narrow if pairs and pairs[0][1].area == target_area else wide

    monkeypatch.setattr(area_bands, 'flybar_calibrate', fake_calibrate)
    anchor = next(row for _, row in _pairs(session, session.replay.audit.booked) if row.area == target_area)
    audit = list(_pairs(session, session.replay.audit.booked))
    # 预测值统一为 5：全场 [0,10] 容纳已耗时 9，分区 [4,6] 漏报；补足完工单数量越过支持门。
    audit = [(5., replace(row, target=5., censored=False)) for _, row in audit]
    audit.append((5., replace(anchor, target=9., censored=True)))
    policy = flybar_area_band_policy(tuple(audit), tuple(audit), wide, False, flybar_AREA_NAMES)
    decision = next(d for d in policy.decisions if d.area == target_area)
    assert decision.gate == 'OPEN_MISSES_RISEN'
    assert decision.adopted == 'GLOBAL'
    assert policy.mapping_for(target_area) is wide


def test_late_revision_does_not_rewrite_cutoff_holdout(session):
    # TRAP-42 的区间策略版本：截止后到达的修订不能改变留出样本，样本键必须保持不变。
    original_key = flybar_holdout_sample_key(_pairs(session, session.replay.audit.booked))
    anchor = session.replay.audit.booked[0]
    delayed = replace(anchor, reference='FLY-99001', revision=1,
                      happened=anchor.happened, received=session.clock.scored + timedelta(days=1),
                      outcome=999.)
    replayed = flybar_for_decision(session.source.rows + (delayed,), session.clock)
    assert replayed.audit.booked == session.replay.audit.booked
    assert flybar_holdout_sample_key(_pairs(session, replayed.audit.booked)) == original_key


def test_elapsed_only_record_enters_holdout_and_skips_coverage(session):
    anchor = session.replay.audit.booked[0]
    elapsed = replace(anchor, reference='FLY-99002', revision=1, resolved=None,
                      outcome=12.5, censored=True)
    replayed = flybar_for_decision(session.source.rows + (elapsed,), session.clock)
    assert elapsed.reference in replayed.audit.row_keys()
    from flybarservice.winch_signals.service import flybar_signal_row
    derived = flybar_signal_row(next(r for r in replayed.audit.booked if r.reference == elapsed.reference))
    assert derived.censored and derived.target == 12.5
    # 截尾单只走漏报核对，永远不进完工覆盖率的分母。
    score = flybar_score_band(((0., derived),), _identity_calibration(1.0),
                              flybar_holdout_sample_key(((0., derived),)))
    assert score.completed == 0 and score.open_elapsed == 1
