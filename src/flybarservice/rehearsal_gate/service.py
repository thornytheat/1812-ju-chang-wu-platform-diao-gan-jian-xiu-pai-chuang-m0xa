from collections import Counter
from .contracts import flybar_Placement
from .rules import flybar_judge, flybar_demand_and_limits
from .solver import flybar_ranking, flybar_reconcile
from ..profile import flybar_AREA_NAMES


def flybar_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(flybar_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    flybar_remaining = budget
    quantities = Counter()
    placements = []
    flybar_sequence = 0
    for flybar_item in flybar_ranking(candidates):
        if flybar_item.reasons:
            flybar_placement = flybar_Placement(flybar_item,'manual',0,None,flybar_item.reasons)
        elif flybar_item.area in scope:
            flybar_placement = flybar_Placement(flybar_item,'held',0,None,('AREA_UNAVAILABLE',))
        elif flybar_item.prediction < flybar_item.cutoff:
            flybar_placement = flybar_Placement(flybar_item,'monitor',0,None,('BELOW_ACTION_THRESHOLD',))
        elif flybar_item.request > flybar_remaining:
            flybar_placement = flybar_Placement(flybar_item,'waiting',0,None,('CAPACITY_SHORTFALL',))
        else:
            flybar_sequence += 1
            flybar_remaining -= flybar_item.request
            quantities[flybar_item.area] += flybar_item.request
            flybar_placement = flybar_Placement(flybar_item,'scheduled',flybar_item.request,flybar_sequence,('CAPACITY_RESERVED',))
        placements.append(flybar_placement)
    return flybar_reconcile(placements,budget,quantities)


def flybar_affected(before, after):
    flybar_previous = {flybar_item.candidate.reference: flybar_item for flybar_item in before.queue}
    if set(flybar_previous) != {flybar_item.candidate.reference for flybar_item in after.queue}:
        raise ValueError('待比较方案不属于同一批单据')
    return [{'reference': flybar_item.candidate.reference,'from': flybar_previous[flybar_item.candidate.reference].state,
             'to': flybar_item.state, 'units_delta': flybar_item.units-flybar_previous[flybar_item.candidate.reference].units}
            for flybar_item in after.queue if flybar_item.state != flybar_previous[flybar_item.candidate.reference].state or flybar_item.units != flybar_previous[flybar_item.candidate.reference].units]


def flybar_reserve_sensitivity(candidates, budget, scope):
    flybar_pool = tuple(candidates)
    flybar_scenarios = sorted({0, max(0,budget//2), budget, min(5000,budget+max(1,budget//4))})
    flybar_previous = None
    flybar_output = []
    for flybar_tests in flybar_scenarios:
        flybar_projected = flybar_build_plan(flybar_pool,flybar_tests,scope)
        flybar_totals = flybar_projected.summary()
        flybar_winner = {flybar_job.candidate.reference for flybar_job in flybar_projected.queue if flybar_job.state=='scheduled'}
        flybar_output.append({'capacity':flybar_tests,'used':flybar_totals['used'],'remaining':flybar_totals['remaining'],
                       'routed':sorted(flybar_winner),'gained':sorted(flybar_winner-flybar_previous) if flybar_previous is not None else [],
                       'lost':sorted(flybar_previous-flybar_winner) if flybar_previous is not None else []})
        flybar_previous = flybar_winner
    return flybar_output


def flybar_availability_impact(candidates, budget):
    flybar_frozen = tuple(candidates)
    flybar_actual = flybar_build_plan(flybar_frozen,budget)
    flybar_studies = []
    for area in flybar_AREA_NAMES:
        flybar_withheld = flybar_build_plan(flybar_frozen,budget,[area])
        flybar_changes = flybar_affected(flybar_actual,flybar_withheld)
        flybar_studies.append({'area':area,'released':flybar_actual.remaining-flybar_withheld.remaining,
                        'affected':len(flybar_changes),'released_from_area':dict(flybar_actual.area_usage)[area],
                        'newly_scheduled':sum(row['to']=='scheduled' and row['from']!='scheduled' for row in flybar_changes)})
    return flybar_studies
