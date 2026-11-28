import math
import numpy as np
from .contracts import flybar_Calibration


def flybar_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def flybar_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def flybar_residual_radius(residuals):
    residuals = sorted(float(abs(flybar_error)) for flybar_error in residuals)
    if not residuals:
        return 0.0
    flybar_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[flybar_rank - 1]


def flybar_calibrate(pairs, classification):
    flybar_known = flybar_observed_pairs(pairs)
    if not flybar_known:
        return flybar_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    flybar_estimated, flybar_measured = np.asarray(flybar_known, dtype=float).T
    if classification and len(set(flybar_measured)) < 2:
        return flybar_Calibration(0., 1., flybar_residual_radius(flybar_estimated-flybar_measured), len(flybar_known), 'SINGLE_CLASS', classification)
    if len(flybar_known) < 8:
        return flybar_Calibration(0., 1., flybar_residual_radius(flybar_estimated-flybar_measured), len(flybar_known), 'LOW_SUPPORT', classification)
    if classification:
        flybar_limited = np.clip(flybar_estimated, 1e-6, 1.-1e-6)
        logits = np.log(flybar_limited / (1-flybar_limited))
        flybar_alternatives = []
        for flybar_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            flybar_probabilities = flybar_stable_probability(logits / flybar_temp)
            flybar_alternatives.append((float(np.mean((flybar_probabilities-flybar_measured)**2)), abs(flybar_temp-1.), flybar_temp))
        flybar_temperature = min(flybar_alternatives)[2]
        flybar_shaped = flybar_stable_probability(logits / flybar_temperature)
        flybar_spread = float(np.var(flybar_shaped))
        flybar_slope = float(np.clip(np.mean((flybar_shaped-flybar_shaped.mean()) * (flybar_measured-flybar_measured.mean())) / (flybar_spread+.022), .50, 1.35))
        flybar_bias = float((flybar_measured.mean() - flybar_slope * flybar_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        flybar_candidate = np.clip(flybar_bias+flybar_slope*flybar_estimated, 0., 1.)
        if np.mean((flybar_candidate-flybar_measured)**2) >= np.mean((flybar_estimated-flybar_measured)**2):
            flybar_bias, flybar_slope, flybar_candidate = 0., 1., flybar_estimated
        return flybar_Calibration(flybar_bias, flybar_slope, flybar_residual_radius(flybar_candidate-flybar_measured), len(flybar_known), 'AFFINE_VALIDATED', True)
    flybar_bias = float(np.median(flybar_measured-flybar_estimated))
    return flybar_Calibration(flybar_bias, 1., flybar_residual_radius(flybar_measured-flybar_estimated-flybar_bias), len(flybar_known), 'RESIDUAL_VALIDATED', False)
