from dataclasses import replace
import numpy as np
import pytest
from flybarservice.winch_signals.service import flybar_signal_row,flybar_learn_geometry,flybar_as_matrix,flybar_support_check,flybar_feature_facts,flybar_FEATURE_NAMES,flybar_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    flybar_position=flybar_signal_row(session.replay.fit.booked[0])
    flybar_shape=flybar_learn_geometry([flybar_position]*15)
    assert tuple(flybar_shape.scales)==(1.,)*8
    assert set(flybar_shape.constant)==set(flybar_FEATURE_NAMES)
    assert np.array_equal(flybar_to_standard(flybar_position.number,flybar_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=flybar_signal_row(ticket)
    flybar_facts=flybar_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(flybar_facts)==4
    assert [flybar_fact['raw'] for flybar_fact in flybar_facts]==list(ticket.readings)
    assert flybar_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=flybar_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=flybar_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert flybar_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    flybar_fit=[flybar_signal_row(row) for row in session.replay.fit.booked]
    assert flybar_learn_geometry(flybar_fit)==session.geometry
    flybar_extended=flybar_learn_geometry(flybar_fit+[replace(flybar_fit[0],number=(9000.,)*8)]*len(flybar_fit))
    assert flybar_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=flybar_signal_row(session.replay.live[0])
    flybar_result=flybar_support_check(row,session.geometry,set())
    assert not flybar_result.accepted and 'AREA_WITHOUT_HISTORY' in flybar_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        flybar_as_matrix([])
    row=flybar_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        flybar_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from flybarservice.winch_signals.service import flybar_perturbation_paths
    ticket=session.replay.live[0]
    flybar_details=flybar_perturbation_paths(ticket,session.geometry)
    assert len(flybar_details)==4
    assert tuple(row['original'] for row in flybar_details)==ticket.readings
    for flybar_index,flybar_check in enumerate(flybar_details):
        assert flybar_check['upper_input'][flybar_index]>flybar_check['lower_input'][flybar_index]
        assert flybar_check['field'] in flybar_check['affected']
        assert flybar_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in flybar_details)


def test_perturbation_reads_physical_lower_bound(session):
    from flybarservice.winch_signals.service import flybar_perturbation_paths
    flybar_original=session.replay.live[0]
    flybar_at_zero=replace(flybar_original,readings=(0.,*flybar_original.readings[1:]))
    flybar_first=flybar_perturbation_paths(flybar_at_zero,session.geometry)[0]
    assert flybar_first['low']==0.
    assert flybar_first['low']==flybar_first['original']<flybar_first['high']
    assert flybar_first['lower_input']==flybar_signal_row(flybar_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from flybarservice.winch_signals.service import flybar_feature_quality
    flybar_roster=list(session.training)
    flybar_standard=flybar_feature_quality(flybar_roster,session.geometry)
    flybar_addition=replace(flybar_roster[0],number=(1000.,)*8)
    flybar_modified=flybar_feature_quality(flybar_roster+[flybar_addition],session.geometry)
    assert all(flybar_new['max_robust_distance']>flybar_prior['max_robust_distance'] for flybar_new,flybar_prior in zip(flybar_modified,flybar_standard,strict=True))
    assert [row['feature'] for row in flybar_standard]==list(flybar_FEATURE_NAMES)
