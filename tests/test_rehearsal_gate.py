from dataclasses import replace
import pytest
from flybarservice.rehearsal_gate.service import flybar_build_plan,flybar_affected,flybar_demand_and_limits
from flybarservice.profile import flybar_BASE_CAPACITY,flybar_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=flybar_build_plan(session.candidates,flybar_BASE_CAPACITY)
    flybar_used=sum(flybar_entry.units for flybar_entry in plan.queue)
    assert flybar_used>0
    assert flybar_used+plan.remaining==flybar_BASE_CAPACITY
    assert flybar_used==sum(value for _,value in plan.area_usage)
    assert all(flybar_entry.units in (0,flybar_entry.candidate.request) for flybar_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    flybar_result=flybar_build_plan(session.candidates,0)
    assert flybar_result.remaining==0 and flybar_result.summary()['used']==0
    assert 'scheduled' not in flybar_result.summary()['states']
    assert flybar_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    flybar_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    flybar_item=flybar_build_plan([flybar_force],0,[flybar_force.area]).queue[0]
    assert flybar_item.state=='manual'
    assert flybar_item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=flybar_AREA_NAMES[0]
    flybar_narrow=flybar_build_plan(session.candidates,flybar_BASE_CAPACITY,[area])
    assert 'held' in flybar_narrow.summary()['states']
    assert all(flybar_entry.candidate.area!=area for flybar_entry in flybar_narrow.queue if flybar_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    flybar_standard=flybar_build_plan(session.candidates,flybar_BASE_CAPACITY)
    flybar_reversed_result=flybar_build_plan(reversed(session.candidates),flybar_BASE_CAPACITY)
    assert flybar_standard==flybar_reversed_result
    assert flybar_affected(flybar_standard,flybar_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for flybar_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            flybar_build_plan(session.candidates,flybar_bad)
    with pytest.raises(ValueError,match='分区'):
        flybar_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    flybar_checked=[flybar_demand_and_limits(flybar_item.readings,10.,(3.,18.)) for flybar_item in session.replay.live]
    assert all(request>0 and flybar_deadline>0 for request,flybar_deadline,_,_,_ in flybar_checked)
    assert any(flybar_reasons for _,_,_,_,flybar_reasons in flybar_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from flybarservice.rehearsal_gate.service import flybar_reserve_sensitivity
    flybar_checkpoints=flybar_reserve_sensitivity(session.candidates,flybar_BASE_CAPACITY,())
    assert flybar_checkpoints[0]['capacity']==0 and flybar_checkpoints[0]['routed']==[]
    for before,after in zip(flybar_checkpoints,flybar_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from flybarservice.rehearsal_gate.service import flybar_availability_impact
    flybar_default=flybar_build_plan(session.candidates,flybar_BASE_CAPACITY)
    for flybar_result in flybar_availability_impact(session.candidates,flybar_BASE_CAPACITY):
        assert flybar_result['released_from_area']==dict(flybar_default.area_usage)[flybar_result['area']]
        after=flybar_build_plan(session.candidates,flybar_BASE_CAPACITY,[flybar_result['area']])
        assert flybar_result['released']==flybar_default.remaining-after.remaining
        assert flybar_result['affected']==len(flybar_affected(flybar_default,after))
