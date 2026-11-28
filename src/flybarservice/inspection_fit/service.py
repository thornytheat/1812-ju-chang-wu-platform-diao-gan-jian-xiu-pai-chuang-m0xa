from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import flybar_Fitted
from .estimator import train
from ..profile import flybar_ALGORITHM,flybar_CLASSIFICATION
from ..winch_signals.service import flybar_as_matrix, flybar_FEATURE_NAMES


def flybar_fit(signals):
    flybar_pool = tuple(signals)
    if len({row.reference for row in flybar_pool})!=len(flybar_pool):
        raise ValueError('训练存在重复单据')
    flybar_matured = [r for r in flybar_pool if r.target is not None and (flybar_ALGORITHM=='survival' or not r.censored)]
    if len(flybar_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = flybar_as_matrix(flybar_matured)
    y = np.asarray([row.target for row in flybar_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if flybar_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in flybar_matured],dtype=bool)
    if flybar_CLASSIFICATION and len(set(y))==1:
        flybar_rate = float((y.sum()+1)/(len(y)+2))
        flybar_callback = lambda matrix: np.full(len(matrix),flybar_rate)
        flybar_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':flybar_rate}
    else:
        flybar_callback,flybar_parameters = train(x,y,censored)
    flybar_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return flybar_Fitted(flybar_ALGORITHM,flybar_callback,{**flybar_parameters,'fit_sha256':flybar_signature},len(flybar_FEATURE_NAMES),flybar_CLASSIFICATION,len(x))


def flybar_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    flybar_forecasts = model.batch(flybar_as_matrix(rows))
    return tuple((float(flybar_estimate),row) for flybar_estimate,row in zip(flybar_forecasts,rows,strict=True))


def flybar_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    flybar_origin = row.vector()
    flybar_patterns = np.repeat(flybar_origin[None,:],len(flybar_origin),axis=0)
    flybar_locations = np.arange(len(flybar_origin))
    flybar_patterns[flybar_locations,flybar_locations]+=delta
    prediction = model.predict(flybar_origin)
    flybar_change = model.batch(flybar_patterns)-prediction
    return [{'feature':name,'difference':round(float(flybar_effect),8),'change':delta}
            for name,flybar_effect in zip(flybar_FEATURE_NAMES,flybar_change,strict=True)]


def flybar_measurement_uncertainty(model, measurements):
    from .contracts import flybar_Fitted
    flybar_variants = tuple(measurements)
    if not flybar_variants:
        return []
    flybar_alternatives = []
    for flybar_probe in flybar_variants:
        flybar_alternatives += [flybar_probe['lower_input'],flybar_probe['upper_input']]
    forecast = model.batch(flybar_alternatives)
    flybar_summary = []
    for flybar_position,flybar_probe in enumerate(flybar_variants):
        low,high = forecast[2*flybar_position:2*flybar_position+2]
        flybar_center = {key:flybar_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        flybar_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        flybar_summary.append(flybar_center)
    return flybar_summary


def flybar_grouped_fit_effects(model, samples):
    from collections import defaultdict
    flybar_observations = flybar_paired(model,[flybar_item for flybar_item in samples if not flybar_item.censored and flybar_item.target is not None])
    flybar_lanes = defaultdict(list)
    for flybar_projection,flybar_point in flybar_observations:
        flybar_lanes[flybar_point.area].append((flybar_projection,flybar_point.target))
    flybar_evidence = []
    for flybar_district,pairs in sorted(flybar_lanes.items()):
        flybar_predictions, flybar_actual = np.asarray(pairs).T
        flybar_evidence.append({'district':flybar_district,'votes':len(pairs),'residual_mean':float(np.mean(flybar_actual-flybar_predictions)),
                         'prediction_min':float(flybar_predictions.min()),'prediction_max':float(flybar_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(flybar_predictions>flybar_actual)),
                         'underestimate_count':int(np.count_nonzero(flybar_predictions<flybar_actual))})
    return flybar_evidence
def flybar_attribution_breakdown(model,signal):
    flybar_measures = sorted(flybar_local_sensitivity(model,signal),key=lambda flybar_item:(-abs(flybar_item['difference']),flybar_item['feature']))
    flybar_total = sum(abs(flybar_item['difference']) for flybar_item in flybar_measures)
    return [{**flybar_score,'share':abs(flybar_score['difference'])/flybar_total if flybar_total else 0.} for flybar_score in flybar_measures]


def flybar_scored_revisions(model,records):
    flybar_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':flybar_score,
             'mature':row.target is not None,'censored':row.censored} for flybar_score,row in flybar_paired(model,flybar_features)]

def flybar_low_high_accounts(model, data):
    flybar_result = list(flybar_paired(model,data))
    if not flybar_result:
        return {'smallest':None,'largest':None,'n':0}
    flybar_sorted_results = sorted(flybar_result,key=lambda flybar_item:(flybar_item[0],flybar_item[1].reference))
    flybar_edges = flybar_sorted_results[0], flybar_sorted_results[-1]
    return {'smallest':{'forecast':flybar_edges[0][0],'ref':flybar_edges[0][1].reference},
            'largest':{'forecast':flybar_edges[1][0],'ref':flybar_edges[1][1].reference},'n':len(flybar_result)}
