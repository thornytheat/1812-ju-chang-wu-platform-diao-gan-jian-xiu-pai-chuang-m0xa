from dataclasses import replace
import numpy as np
import pytest
from flybarservice.inspection_fit.service import flybar_fit,flybar_paired,flybar_local_sensitivity
from flybarservice.inspection_fit.diagnosis import flybar_stable_slice,flybar_error_band
from flybarservice.winch_signals.service import flybar_signal_row


def test_batch_and_singleton_agree(session):
    # TRAP-53
    flybar_result=flybar_stable_slice(session.model,list(session.live_signals.values())[::2])
    assert flybar_result['passed'] and flybar_result['samples']>=10


def test_shape_validation_rejects_ragged_projection(session):
    with pytest.raises(ValueError,match='列数'):
        session.model.batch(np.ones((7,4)))
    with pytest.raises(ValueError,match='非有限'):
        session.model.batch(np.full((7,8), np.inf))
    assert session.model.batch(np.empty((0,8))).shape==(0,)


def test_model_parameter_signature_has_no_holdout(session):
    flybar_matured=tuple(flybar_signal_row(row) for row in session.replay.fit.booked)
    assert flybar_fit(flybar_matured).describe()==session.model.describe()
    flybar_modified=replace(flybar_matured[0],target=1.-flybar_matured[0].target if session.model.classification else flybar_matured[0].target+4)
    assert flybar_fit((flybar_modified,)+flybar_matured[1:]).parameters['fit_sha256']!=session.model.parameters['fit_sha256']


def test_duplicate_fit_cannot_silently_change_weight(session):
    row=flybar_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='重复'):
        flybar_fit([row]*13)


def test_sensitivity_matches_independent_probe(session):
    ticket=next(iter(session.live_signals.values()))
    flybar_base=session.model.predict(ticket.number)
    flybar_facts=flybar_local_sensitivity(session.model,ticket)
    flybar_revised=list(ticket.number)
    flybar_revised[0]+=.04
    assert flybar_facts[0]['difference']==pytest.approx(session.model.predict(flybar_revised)-flybar_base,abs=1e-8)
    assert len(flybar_facts)==8


def test_training_error_summary_matches_paired_projection(session):
    rows=tuple(flybar_signal_row(row) for row in session.replay.fit.booked)
    flybar_actual=flybar_error_band(session.model,rows)
    flybar_comparison=[abs(flybar_estimate-row.target) for flybar_estimate,row in flybar_paired(session.model,rows) if not row.censored]
    assert flybar_actual['count']==len(flybar_comparison)
    assert flybar_actual['maximum']==max(flybar_comparison)


def test_grouped_effects_match_raw_training(session):
    from flybarservice.inspection_fit.service import flybar_grouped_fit_effects
    flybar_groups=flybar_grouped_fit_effects(session.model,session.training)
    expected=sum(not flybar_record.censored for flybar_record in session.training)
    assert sum(flybar_group['votes'] for flybar_group in flybar_groups)==expected
    for flybar_group in flybar_groups:
        assert flybar_group['prediction_min']<=flybar_group['prediction_max']
        assert flybar_group['underestimate_count']+flybar_group['overestimate_count']<=flybar_group['votes']


def test_physical_bounds_equal_direct_scoring(session):
    from flybarservice.inspection_fit.service import flybar_measurement_uncertainty
    from flybarservice.winch_signals.service import flybar_perturbation_paths
    flybar_paths=flybar_perturbation_paths(session.replay.live[0],session.geometry)
    flybar_reported=flybar_measurement_uncertainty(session.model,flybar_paths)
    for flybar_item,expected in zip(flybar_reported,flybar_paths,strict=True):
        flybar_estimate=session.model.predict(expected['upper_input'])
        assert flybar_item['forecast_at_high']==pytest.approx(flybar_estimate,abs=1e-8)
        assert flybar_item['forecast_at_high']-flybar_item['forecast_at_low']==flybar_item['marginal_difference']
    assert not flybar_measurement_uncertainty(session.model,[])


def test_attribution_shares_reconcile(session):
    from flybarservice.inspection_fit.service import flybar_attribution_breakdown
    row=next(iter(session.live_signals.values()))
    flybar_facts=flybar_attribution_breakdown(session.model,row)
    flybar_magnitudes=[abs(flybar_item['difference']) for flybar_item in flybar_facts]
    assert flybar_magnitudes==sorted(flybar_magnitudes,reverse=True)
    expected=1 if any(flybar_magnitudes) else 0
    assert sum(row['share'] for row in flybar_facts)==pytest.approx(expected)
