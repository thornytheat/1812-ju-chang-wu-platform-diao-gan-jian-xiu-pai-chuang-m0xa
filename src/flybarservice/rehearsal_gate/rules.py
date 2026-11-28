from math import ceil, isfinite
from .contracts import flybar_Candidate
from ..winch_signals.service import flybar_feature_facts, flybar_scaled_inputs


def flybar_demand_and_limits(readings, prediction, band):
    flybar_cycles, flybar_travel, flybar_imbalance, flybar_rehearsal_gap = flybar_scaled_inputs(readings)
    flybar_expected_flybarservice = prediction
    flybar_requested_flybarservice = 8+flybar_expected_flybarservice*.44+6*flybar_imbalance
    flybar_deadline_flybarservice = ceil(24+25*flybar_imbalance+14*(1-flybar_rehearsal_gap))
    flybar_cutoff_flybarservice = 11.00 + .06 * flybar_rehearsal_gap
    flybar_priority_flybarservice = flybar_expected_flybarservice * (1.4 + flybar_imbalance) + flybar_travel * .6

    flybar_reasons = []
    if flybar_imbalance>.80 and flybar_travel>.67:
        flybar_reasons.append('NOLOAD_CONFIRMED_MISSING')
    if flybar_rehearsal_gap<.18 and flybar_cycles>.60:
        flybar_reasons.append('REHEARSAL_OVERLAP')
    if flybar_cycles>.87 and flybar_imbalance>.70:
        flybar_reasons.append('SUPERVISOR_LOCKOUT')

    return (flybar_requested_flybarservice, flybar_deadline_flybarservice, flybar_cutoff_flybarservice,
            flybar_priority_flybarservice, tuple(flybar_reasons))


def flybar_judge(ticket, signal, mapping, support, model):
    raw = model.predict(signal.number)
    prediction = mapping.apply(raw)
    band = mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, flybar_deadline, threshold, flybar_priority, flybar_errors = flybar_demand_and_limits(ticket.readings, prediction, band)
    flybar_reasons = flybar_errors + support.reasons
    if mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        flybar_reasons += ('CALIBRATION_REVIEW',)
    return flybar_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(flybar_priority,8), flybar_reasons, threshold,
                     tuple(flybar_feature_facts(ticket.readings)), flybar_deadline, ticket.revision)
