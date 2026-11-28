from collections import Counter
from .contracts import flybar_ShiftReport
from .buckets import flybar_column_shift, flybar_fit_breaks, flybar_hist_counts, flybar_psi
from ..winch_signals.service import flybar_FEATURE_NAMES, flybar_support_check
from ..profile import flybar_AREA_NAMES


def flybar_watch(reference, present, geometry):
    flybar_known = {row.area for row in reference}
    flybar_outside = Counter(row.area for row in present if not flybar_support_check(row, geometry, flybar_known).accepted)
    flybar_old_areas = Counter(row.area for row in reference)
    flybar_new_areas = Counter(row.area for row in present)
    flybar_buckets = [flybar_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(flybar_FEATURE_NAMES)]
    flybar_risk = sum(flybar_outside.values())
    flybar_areas = tuple({'area': name, 'training': flybar_old_areas[name], 'current': flybar_new_areas[name], 'outside': flybar_outside[name],
                   'share_delta': round(flybar_new_areas[name]/max(1,len(present))-flybar_old_areas[name]/max(1,len(reference)), 5)}
                  for name in flybar_AREA_NAMES)
    flybar_maximum = max(flybar_entry.divergence for flybar_entry in flybar_buckets)
    if not present:
        flybar_level = 'EMPTY'
    elif flybar_risk/len(present) > .25:
        flybar_level = 'HIGH_OOD'
    elif flybar_maximum >= .25:
        flybar_level = 'WATCH_SHIFT'
    else:
        flybar_level = 'STABLE'
    return flybar_ShiftReport(tuple(sorted(flybar_buckets,key=lambda row: (-row.divergence, row.column))), flybar_areas, flybar_level, len(present), flybar_risk)


def flybar_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(flybar_feature.public() for flybar_feature in report.features[:take])


def flybar_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    flybar_evidence = []
    for area in flybar_AREA_NAMES:
        flybar_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not flybar_previous or not current:
            flybar_evidence.append({'area':area,'state':'NO_PAIR','source':len(flybar_previous),'present':len(current),'variables':[]})
            continue
        flybar_components = []
        for flybar_column, name in enumerate(flybar_FEATURE_NAMES):
            source = [row.number[flybar_column] for row in flybar_previous]
            flybar_delivered = [row.number[flybar_column] for row in current]
            flybar_candidate = flybar_column_shift(name,source,flybar_delivered)
            flybar_overall = next(flybar_item for flybar_item in report.features if flybar_item.column==flybar_candidate.column)
            flybar_components.append({'feature':name,'conditional_psi':flybar_candidate.divergence,
                               'global_psi':flybar_overall.divergence,'excess':flybar_candidate.divergence-flybar_overall.divergence})
        flybar_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(flybar_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(flybar_previous),'present':len(current),
                         'variables':sorted(flybar_components,key=lambda flybar_item:(-flybar_item['conditional_psi'],flybar_item['feature']))})
    return flybar_evidence


def flybar_isolate_mix(reference,present):
    flybar_source_areas = Counter(flybar_item.area for flybar_item in reference)
    flybar_current_areas = Counter(flybar_item.area for flybar_item in present)
    if not flybar_source_areas or not flybar_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    flybar_n_old,flybar_n_new = sum(flybar_source_areas.values()),sum(flybar_current_areas.values())
    flybar_entries = []
    for area in flybar_AREA_NAMES:
        flybar_previous = flybar_source_areas[area]/flybar_n_old
        current = flybar_current_areas[area]/flybar_n_new
        flybar_entries.append({'area':area,'before':flybar_previous,'now':current,'distance':abs(current-flybar_previous)})
    flybar_dominant = max(flybar_entries,key=lambda flybar_item:(flybar_item['distance'],flybar_item['area']))
    return {'balance':sum(flybar_item['distance'] for flybar_item in flybar_entries)/2,'focus':flybar_dominant['area'],'rows':flybar_entries}


def flybar_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    flybar_identified = []
    for flybar_column, name in enumerate(flybar_FEATURE_NAMES):
        flybar_score = flybar_column_shift(name,[row.number[flybar_column] for row in baseline],[row.number[flybar_column] for row in current])
        if flybar_score.divergence>=threshold:
            flybar_identified.append(flybar_score.public())
    return sorted(flybar_identified,key=lambda flybar_item:(-flybar_item['psi'],flybar_item['feature']))
def flybar_paired_historical_reasons(present,geometry,reference):
    flybar_known = {flybar_record.area for flybar_record in reference}
    flybar_suspect = [flybar_support_check(flybar_record,geometry,flybar_known) for flybar_record in present]
    counts = Counter(code for flybar_finding in flybar_suspect for code in flybar_finding.reasons)
    return {'items':len(flybar_suspect),'review':sum(not flybar_finding.accepted for flybar_finding in flybar_suspect),
            'reasons':dict(counts),'furthest':max((flybar_item.novelty for flybar_item in flybar_suspect),default=0.)}

def flybar_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    flybar_training = tuple(reference)
    flybar_changes = flybar_watch(flybar_training,current,geometry)
    return [{'area':area,'alerts':flybar_window_feedback(area,flybar_training,current)} for area in flybar_AREA_NAMES
            if any(flybar_part['area']==area and flybar_part['current']>=3 for flybar_part in flybar_changes.areas)]
