from .contracts import flybar_Signals

flybar_FEATURE_NAMES = ('cycles', 'travel', 'imbalance', 'rehearsal_gap', 'torque_travel', 'frequent_starts', 'clearance_load', 'rigging_strain')


def flybar_derive(values):
    flybar_cycles, flybar_travel, flybar_imbalance, flybar_rehearsal_gap = flybar_scaled_inputs(values)
    flybar_torque_travel = flybar_cycles*flybar_travel
    flybar_frequent_starts = flybar_cycles*flybar_imbalance
    flybar_clearance_load = flybar_imbalance*(1-flybar_rehearsal_gap)
    flybar_rigging_strain = flybar_travel*flybar_imbalance
    return (flybar_cycles, flybar_travel, flybar_imbalance, flybar_rehearsal_gap,
            flybar_torque_travel, flybar_frequent_starts, flybar_clearance_load, flybar_rigging_strain)


def flybar_signal_row(ticket):
    flybar_derived = flybar_derive(ticket.readings)
    return flybar_Signals(ticket.reference, ticket.area, flybar_derived, ticket.readings, ticket.outcome, ticket.censored)


def flybar_scaled_inputs(values):
    flybar_cycles, flybar_travel, flybar_imbalance, flybar_rehearsal_gap = values
    flybar_cycles_fraction = (flybar_cycles - 2.) / (43. - 2.)
    flybar_travel_fraction = (flybar_travel - 2.) / (55. - 2.)
    flybar_imbalance_fraction = (flybar_imbalance - 1.) / (22. - 1.)
    flybar_rehearsal_gap_fraction = (flybar_rehearsal_gap - 3.) / (42. - 3.)
    return flybar_cycles_fraction, flybar_travel_fraction, flybar_imbalance_fraction, flybar_rehearsal_gap_fraction


def flybar_feature_facts(values):
    flybar_normalized = flybar_scaled_inputs(values)
    flybar_calculated = flybar_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(flybar_pos, 4), 'derived': round(flybar_mix, 5)}
            for name, raw, flybar_pos, flybar_mix in zip(flybar_FEATURE_NAMES[:4], values, flybar_normalized, flybar_calculated[4:], strict=True)]
