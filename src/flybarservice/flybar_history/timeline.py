from collections import defaultdict
from datetime import timedelta
from .contracts import flybar_Window


def flybar_visible_versions(records, at):
    flybar_active = {}
    for flybar_record in records:
        if flybar_record.happened > at or flybar_record.received > at:
            continue
        current = flybar_active.get(flybar_record.reference)
        if current is None or (flybar_record.revision, flybar_record.received) > (current.revision, current.received):
            flybar_active[flybar_record.reference] = flybar_record
    return tuple(sorted(flybar_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def flybar_classify_interval(records, low, high, gap):
    flybar_visible = flybar_visible_versions(records, high)
    candidates = [flybar_record for flybar_record in flybar_visible if low <= flybar_record.happened < high]
    flybar_exclusions = []
    flybar_available = []
    for flybar_item in candidates:
        flybar_resolved = flybar_item.resolved
        if flybar_item.happened >= high - gap:
            flybar_exclusions.append((flybar_item.reference, 'EMBARGO'))
        elif flybar_item.censored:
            # 右截尾单据只登记已耗时，标签无需成熟；进入窗口用于区间上界漏报核对。
            flybar_available.append(flybar_item)
        elif flybar_resolved is None or flybar_resolved >= high:
            flybar_exclusions.append((flybar_item.reference, 'LABEL_NOT_MATURE'))
        else:
            flybar_available.append(flybar_item)
    flybar_seen = {flybar_item.reference for flybar_item in candidates}
    flybar_delayed = defaultdict(list)
    for flybar_record in records:
        if flybar_record.reference not in flybar_seen and low <= flybar_record.happened < high and flybar_record.received > high:
            flybar_delayed[flybar_record.reference].append(flybar_record)
    flybar_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(flybar_delayed))
    return tuple(flybar_available), tuple(flybar_exclusions)


def flybar_make_window(records, name, low, high, gap):
    flybar_staged, flybar_exclusions = flybar_classify_interval(records, low, high, gap)
    return flybar_Window(name, (low, high), flybar_staged, flybar_exclusions)


def flybar_drop_overlaps(window, keys):
    flybar_flagged = tuple((flybar_record.reference, 'ALREADY_SEEN') for flybar_record in window.booked if flybar_record.reference in keys)
    flybar_remaining = tuple(flybar_record for flybar_record in window.booked if flybar_record.reference not in keys)
    return flybar_Window(window.position, window.dates, flybar_remaining, window.excluded + flybar_flagged)


def flybar_outstanding(records, at, trained):
    keys = {flybar_record.reference for flybar_record in records if flybar_record.happened <= at}
    flybar_visible = flybar_visible_versions(records, at)
    live = tuple(ticket for ticket in flybar_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    flybar_carried = tuple(sorted(keys.difference(ticket.reference for ticket in flybar_visible)))
    return live, flybar_carried
