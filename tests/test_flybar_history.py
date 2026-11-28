from dataclasses import replace
from datetime import timedelta
from flybarservice.flybar_history.service import flybar_for_decision, flybar_revision_chain,flybar_embargo_audit
from flybarservice.flybar_history.timeline import flybar_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    flybar_original=session.replay.fit.booked[0]
    flybar_future=replace(flybar_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    flybar_second=flybar_for_decision(session.source.rows+(flybar_future,),session.clock)
    assert flybar_second.fit.booked==session.replay.fit.booked
    assert flybar_second.calibration.booked==session.replay.calibration.booked
    assert flybar_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    flybar_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(flybar_groups[i].isdisjoint(flybar_groups[j]) for i in range(len(flybar_groups)) for j in range(i+1,len(flybar_groups)))
    assert sum(map(len,flybar_groups))==flybar_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    flybar_delays=[flybar_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,flybar_reason in window.excluded]
    assert 'LATE_DELIVERY' in flybar_delays
    assert 'EMBARGO' in flybar_delays
    assert 'LABEL_NOT_MATURE' in flybar_delays


def test_revision_chain_marks_future_unavailable(session):
    flybar_original=next(row for row in session.replay.live if row.revision>1)
    flybar_history=flybar_revision_chain(session.source.rows,flybar_original.reference,session.clock.scored)
    assert [row['state'] for row in flybar_history]==['已替代','使用中','未到达']
    assert flybar_history[1]['revision']==flybar_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    flybar_reversed_replay=flybar_for_decision(reversed(session.source.rows),session.clock)
    assert flybar_reversed_replay.fit.booked==session.replay.fit.booked
    assert flybar_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    flybar_record=session.replay.live[0]
    flybar_later=replace(flybar_record,received=session.clock.scored+timedelta(minutes=1))
    assert not flybar_visible_versions([flybar_later],session.clock.scored)
    assert flybar_visible_versions([flybar_record],session.clock.scored)==(flybar_record,)


def test_clock_reconciles_every_stored_revision(session):
    from flybarservice.flybar_history.service import flybar_clock_diagnostics
    flybar_total=flybar_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert flybar_total['total']==len(session.source.rows)
    assert flybar_total['by_status']['FUTURE']>=1
    assert flybar_total['by_status']['SUPERSEDED']>=1
    assert flybar_total['queued']==len(session.replay.live)
    assert flybar_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from flybarservice.flybar_history.service import flybar_cutoff_comparison
    ticket=next(flybar_item for flybar_item in session.replay.live if flybar_item.revision==2)
    flybar_result=flybar_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert flybar_result['before'] is None
    assert flybar_result['after']['revision']==2
    assert flybar_result['changed']
    flybar_same=flybar_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert flybar_same['before']==flybar_same['after']
    assert not flybar_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from flybarservice.flybar_history.contracts import flybar_Window
    from flybarservice.flybar_history.timeline import flybar_drop_overlaps
    flybar_record=session.replay.calibration.booked[0]
    window=flybar_Window('later',(session.clock.fit_end,session.clock.calibration_end),(flybar_record,),())
    after=flybar_drop_overlaps(window,{flybar_record.reference})
    assert after.count()==0
    assert after.excluded==((flybar_record.reference,'ALREADY_SEEN'),)
