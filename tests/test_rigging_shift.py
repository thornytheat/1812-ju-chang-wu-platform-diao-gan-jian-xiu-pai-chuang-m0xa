import math
from flybarservice.rigging_shift.service import flybar_fit_breaks,flybar_hist_counts,flybar_psi,flybar_watch,flybar_largest_contributors
from flybarservice.winch_signals.service import flybar_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=flybar_fit_breaks(reference)
    assert len(cuts)==2
    assert flybar_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert flybar_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert flybar_psi([0,15,5],[0,0,0])==0
    assert flybar_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(flybar_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(flybar_entry['current_buckets'])==report['live_count'] for flybar_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[flybar_signal_row(row) for row in session.replay.fit.booked]
    flybar_empty=flybar_watch(reference,(),session.geometry)
    assert flybar_empty.level=='EMPTY' and flybar_empty.reviewed==0
    assert all(value.divergence==0 for value in flybar_empty.features)


def test_report_preserves_training_fences(session):
    reference=[flybar_signal_row(row) for row in session.replay.fit.booked]
    flybar_empty=flybar_watch(reference,(),session.geometry)
    flybar_full=flybar_largest_contributors(session.shift,take=8)
    flybar_limits={flybar_entry.column:flybar_entry.cuts for flybar_entry in flybar_empty.features}
    assert all(tuple(flybar_entry['cuts'])==flybar_limits[flybar_entry['feature']] for flybar_entry in flybar_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from flybarservice.rigging_shift.service import flybar_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=flybar_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for flybar_subset in report:
        assert len(flybar_subset['variables'])==8
        for flybar_variable in flybar_subset['variables']:
            assert flybar_variable['excess']==flybar_variable['conditional_psi']-flybar_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from flybarservice.rigging_shift.service import flybar_isolate_mix
    flybar_full=session.training
    flybar_left=flybar_full[0].area
    flybar_first=[flybar_part for flybar_part in flybar_full if flybar_part.area==flybar_left]
    flybar_rest=[flybar_part for flybar_part in flybar_full if flybar_part.area!=flybar_left]
    assert flybar_isolate_mix(flybar_first,flybar_rest)['balance']>0.999
    assert flybar_isolate_mix(flybar_first,flybar_first)['balance']==0.
    assert flybar_isolate_mix(flybar_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from flybarservice.rigging_shift.service import flybar_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=flybar_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected
