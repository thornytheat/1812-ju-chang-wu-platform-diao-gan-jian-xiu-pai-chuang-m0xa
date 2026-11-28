from datetime import timedelta
from .contracts import flybar_Replay
from .timeline import flybar_make_window, flybar_drop_overlaps, flybar_outstanding, flybar_visible_versions


def flybar_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    flybar_fit = flybar_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if flybar_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    flybar_cal = flybar_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    flybar_cal = flybar_drop_overlaps(flybar_cal, flybar_fit.row_keys())
    flybar_audit = flybar_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    flybar_observed = flybar_fit.row_keys() | flybar_cal.row_keys()
    flybar_audit = flybar_drop_overlaps(flybar_audit, flybar_observed)
    live, flybar_carried = flybar_outstanding(records, clock.scored, flybar_observed | flybar_audit.row_keys())
    return flybar_Replay(flybar_fit, flybar_cal, flybar_audit, live, flybar_carried)


def flybar_revision_chain(records, reference, at):
    flybar_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    flybar_visible = flybar_visible_versions(flybar_relevant, at)
    flybar_winner = flybar_visible[0].revision if flybar_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == flybar_winner else '已替代'}
                 for row in flybar_relevant)


def flybar_embargo_audit(replay):
    flybar_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(flybar_group.count() for flybar_group in flybar_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(flybar_reason == 'LABEL_NOT_MATURE' for flybar_group in flybar_groups for _, flybar_reason in flybar_group.excluded)}


def flybar_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import flybar_visible_versions
    flybar_active = flybar_visible_versions(records, clock.scored)
    flybar_by_key = {ticket.reference: ticket for ticket in flybar_active}
    flybar_transitions = Counter()
    flybar_changes = []
    for flybar_record in sorted(records, key=lambda flybar_item:(flybar_item.reference,flybar_item.revision)):
        if flybar_record.received > clock.scored or flybar_record.happened > clock.scored:
            flybar_transitions['FUTURE'] += 1
            flybar_visible = flybar_by_key.get(flybar_record.reference)
            if flybar_visible:
                flybar_changes.append({'reference':flybar_visible.reference,'active_version':flybar_visible.revision,
                                'excluded_revision':flybar_record.revision,'received':flybar_record.received.isoformat()})
        elif flybar_by_key[flybar_record.reference].revision != flybar_record.revision:
            flybar_transitions['SUPERSEDED'] += 1
        elif flybar_record.resolved and flybar_record.resolved <= clock.scored:
            flybar_transitions['CLOSED'] += 1
        else:
            flybar_transitions['OPEN'] += 1
    return {'by_status':dict(flybar_transitions),'changes':flybar_changes,'total':sum(flybar_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def flybar_cutoff_comparison(records,reference,at,other):
    flybar_earlier = flybar_revision_chain(records,reference,min(at,other))
    flybar_later = flybar_revision_chain(records,reference,max(at,other))
    flybar_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':flybar_selected(flybar_earlier),'after':flybar_selected(flybar_later),'changed':flybar_selected(flybar_earlier)!=flybar_selected(flybar_later)}
