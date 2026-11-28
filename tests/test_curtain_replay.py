from dataclasses import replace
import numpy as np
import pytest
from flybarservice.curtain_replay.service import flybar_calibrate,flybar_evaluate,flybar_average_precision,flybar_benchmark,flybar_residual_radius
from flybarservice.curtain_replay.calibration import flybar_stable_probability


def test_empty_calibration_signals_manual_review(session):
    flybar_rule=flybar_calibrate([],session.model.classification)
    assert flybar_rule.status=='NO_LABELS' and flybar_rule.count==0
    flybar_result=flybar_evaluate([],flybar_rule,0.,session.model.classification)
    assert flybar_result.model is None and flybar_result.baseline is None and flybar_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert flybar_average_precision([(.9,0),(.2,0)]) is None
    assert flybar_average_precision([(.9,1),(.2,0)])==1.
    assert flybar_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=flybar_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert flybar_residual_radius([3,1,7,2,2])==7.
    assert flybar_residual_radius([.5])==.5
    assert flybar_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert flybar_benchmark([1,1,100],False)==1
    assert flybar_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        flybar_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(flybar_group['n'] for flybar_group in row['strata'])==row['count']
    assert sum(flybar_group['covered'] for flybar_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    flybar_anchor=next(iter(session.live_signals.values()))
    flybar_pair=[(.9,replace(flybar_anchor,target=1.,censored=True))]
    assert flybar_evaluate(flybar_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from flybarservice.curtain_replay.service import flybar_audit_residuals
    flybar_anchor=next(iter(session.live_signals.values()))
    flybar_known=replace(flybar_anchor,target=.8,censored=False)
    pairs=[(.5,flybar_known),(.9,replace(flybar_known,censored=True))]
    report=flybar_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from flybarservice.curtain_replay.service import flybar_reliability_points
    flybar_anchor=next(iter(session.live_signals.values()))
    flybar_given=[(p,replace(flybar_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    flybar_output=flybar_reliability_points(flybar_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in flybar_output)==len(flybar_given)
        assert flybar_output[-1]['bounds']==[.8,1.]
        assert all(flybar_item['predicted'] is None for flybar_item in flybar_output if flybar_item['n']==0)
    else:
        assert flybar_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from flybarservice.curtain_replay.service import flybar_choose_operating_threshold
    flybar_anchor=next(iter(session.live_signals.values()))
    flybar_measured=[(.1,replace(flybar_anchor,target=0.)),(.7,replace(flybar_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        flybar_choose_operating_threshold(flybar_measured,session.calibration,missed_cost=0)
    flybar_result=flybar_choose_operating_threshold(flybar_measured,session.calibration)
    if session.model.classification:
        flybar_best=flybar_result['minimum']
        assert flybar_best['dispatch_loss']==min(flybar_item['dispatch_loss'] for flybar_item in flybar_result['grid'])
    else:
        assert flybar_result is None
