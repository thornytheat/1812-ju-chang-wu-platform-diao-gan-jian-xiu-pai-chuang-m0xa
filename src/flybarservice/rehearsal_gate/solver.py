from collections import Counter, defaultdict, deque
from .contracts import flybar_Placement, flybar_Plan
from ..profile import flybar_AREA_NAMES

def flybar_ranking(items):
    """Bump near-term work into the first board, then order by avoided loss."""
    return sorted(items, key=lambda flybar_item: (bool(flybar_item.reasons), flybar_item.deadline//10,
                                           -flybar_item.priority, flybar_item.request, flybar_item.reference))


def flybar_reconcile(placements, budget, quantities):
    flybar_booked = sum(flybar_item.units for flybar_item in placements)
    flybar_identifiers = {flybar_item.candidate.reference for flybar_item in placements}
    if len(flybar_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if flybar_booked != sum(quantities.values()) or not 0 <= flybar_booked <= budget:
        raise ValueError('方案容量不守恒')
    for flybar_item in placements:
        if (flybar_item.state == 'scheduled') != (flybar_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if flybar_item.units and flybar_item.units != flybar_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return flybar_Plan(budget, budget-flybar_booked, tuple(placements), tuple((area, quantities[area]) for area in flybar_AREA_NAMES))
