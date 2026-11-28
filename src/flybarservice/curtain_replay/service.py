from collections import defaultdict
from statistics import mean, median
from .calibration import flybar_calibrate, flybar_residual_radius
from .contracts import flybar_Validation


def flybar_benchmark(labels, classification):
    flybar_settled = [flybar_label for flybar_label in labels if flybar_label is not None]
    if not flybar_settled:
        raise ValueError('参考线缺少成熟结果')
    return mean(flybar_settled) if classification else median(flybar_settled)


def flybar_average_precision(points):
    flybar_total = sum(flybar_actual == 1 for _, flybar_actual in points)
    if not flybar_total:
        return None
    flybar_buckets = defaultdict(list)
    for flybar_estimate, flybar_actual in points:
        flybar_buckets[flybar_estimate].append(flybar_actual)
    flybar_considered = flybar_retrieved = 0
    flybar_result = 0.0
    for flybar_score in sorted(flybar_buckets, reverse=True):
        flybar_group = flybar_buckets[flybar_score]
        flybar_hits = int(sum(flybar_group))
        flybar_retrieved += flybar_hits
        flybar_considered += len(flybar_group)
        flybar_result += flybar_hits / flybar_total * flybar_retrieved / flybar_considered
    return flybar_result


def flybar_evaluate(pairs, mapping, baseline, classification):
    flybar_by_area = defaultdict(list)
    for raw, row in pairs:
        if row.target is None or row.censored:
            continue
        flybar_estimate = mapping.apply(raw)
        low, high = mapping.band(raw)
        flybar_by_area[row.area].append((flybar_estimate, row.target, low <= row.target <= high))
    rows = [flybar_record for flybar_group in flybar_by_area.values() for flybar_record in flybar_group]
    flybar_loss = lambda guess, flybar_actual: (guess-flybar_actual)**2 if classification else abs(guess-flybar_actual)
    flybar_strata = tuple({'area': area, 'n': len(records), 'loss': round(mean(flybar_loss(e, y) for e, y, _ in records), 6),
                    'covered': sum(flybar_covered for _, _, flybar_covered in records)} for area, records in sorted(flybar_by_area.items()))
    return flybar_Validation('Brier' if classification else 'MAE',
                      mean(flybar_loss(flybar_estimate, flybar_actual) for flybar_estimate, flybar_actual, _ in rows) if rows else None,
                      mean(flybar_loss(baseline, flybar_actual) for _, flybar_actual, _ in rows) if rows else None,
                      len(rows), sum(y == 1 for _, y, _ in rows) if classification else 0,
                      sum(flybar_overlap for _, _, flybar_overlap in rows),
                      flybar_average_precision([(e,y) for e,y,_ in rows]) if classification else None, flybar_strata)


def flybar_audit_residuals(pairs,calibration):
    from statistics import median
    residuals = [(calibration.apply(flybar_score)-row.target,row.area) for flybar_score,row in pairs
                 if row.target is not None and not row.censored]
    if not residuals:
        return {'median':None,'bias':None,'coverage':None,'bands':[]}
    flybar_buckets = []
    for area in sorted({name for _,name in residuals}):
        flybar_signed = [flybar_error for flybar_error,name in residuals if name==area]
        flybar_inside = sum(abs(flybar_error)<=calibration.radius+1e-12 for flybar_error in flybar_signed)
        flybar_buckets.append({'area':area,'observed':len(flybar_signed),'bias':mean(flybar_signed),
                        'covered':flybar_inside,'overestimate':sum(flybar_error>0 for flybar_error in flybar_signed),
                        'underestimate':sum(flybar_error<0 for flybar_error in flybar_signed)})
    flybar_global_error = [flybar_error for flybar_error,_ in residuals]
    return {'median':median(flybar_global_error),'bias':mean(flybar_global_error),'bands':flybar_buckets,
            'coverage':sum(row['covered'] for row in flybar_buckets)/len(flybar_global_error)}


def flybar_reliability_points(pairs,mapping):
    flybar_effective = [(mapping.apply(flybar_score),row.target) for flybar_score,row in pairs if row.target is not None and not row.censored]
    if not mapping.classification:
        return []
    flybar_bins = [[] for _ in range(5)]
    for flybar_projection,flybar_actual in flybar_effective:
        flybar_bins[min(4,int(flybar_projection*5))].append((flybar_projection,flybar_actual))
    flybar_reliability = []
    for flybar_index,points in enumerate(flybar_bins):
        if points:
            flybar_avg_pred = mean(prediction for prediction,_ in points)
            flybar_rate = mean(flybar_actual for _,flybar_actual in points)
        else:
            flybar_avg_pred = flybar_rate = None
        flybar_reliability.append({'bin':flybar_index,'bounds':[flybar_index/5,(flybar_index+1)/5],'n':len(points),
                            'predicted':flybar_avg_pred,'observed':flybar_rate,
                            'gap':abs(flybar_avg_pred-flybar_rate) if points else None})
    return flybar_reliability
def flybar_choose_operating_threshold(pairs,mapping,missed_cost=3.,false_cost=1.):
    if min(missed_cost,false_cost)<=0:
        raise ValueError('复核成本须为正')
    if not mapping.classification:
        return None
    labels = [(mapping.apply(flybar_score),flybar_point.target) for flybar_score,flybar_point in pairs if not flybar_point.censored and flybar_point.target is not None]
    if len({flybar_label for _,flybar_label in labels})<2:
        return None
    flybar_cases = []
    for flybar_level in (.15,.25,.35,.45,.55,.65,.75,.85):
        flybar_missed = sum(flybar_score<flybar_level and flybar_observed==1 for flybar_score,flybar_observed in labels)
        flybar_unnecessary = sum(flybar_score>=flybar_level and flybar_observed==0 for flybar_score,flybar_observed in labels)
        flybar_cases.append({'threshold':flybar_level,'missed':flybar_missed,'unnecessary':flybar_unnecessary,
                      'dispatch_loss':missed_cost*flybar_missed+false_cost*flybar_unnecessary})
    return {'minimum':min(flybar_cases,key=lambda flybar_item:(flybar_item['dispatch_loss'],flybar_item['missed'],flybar_item['threshold'])),'grid':flybar_cases}
