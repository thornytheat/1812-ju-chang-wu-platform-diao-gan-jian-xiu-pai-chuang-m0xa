from statistics import mean, median
from .service import flybar_paired


def flybar_error_band(model, rows):
    flybar_guesses = flybar_paired(model,rows)
    flybar_errors = sorted(abs(prediction-flybar_record.target) for prediction,flybar_record in flybar_guesses if flybar_record.target is not None and not flybar_record.censored)
    if not flybar_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(flybar_errors),'mean':mean(flybar_errors),'median':median(flybar_errors),'maximum':flybar_errors[-1]}


def flybar_stable_slice(model, rows):
    flybar_bulk = flybar_paired(model,rows)
    flybar_worst = max((abs(prediction-model.predict(flybar_item.number)) for prediction,flybar_item in flybar_bulk),default=0.)
    return {'samples':len(flybar_bulk),'singleton_delta':flybar_worst,'passed':flybar_worst<=1e-8}
