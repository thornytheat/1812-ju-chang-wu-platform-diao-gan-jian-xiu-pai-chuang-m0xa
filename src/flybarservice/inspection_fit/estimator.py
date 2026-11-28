import numpy as np


def train(x,y,censored):
    flybar_base = x.mean(axis=0)
    flybar_spread = np.maximum(x.std(axis=0),.045)
    flybar_shifted = (x-flybar_base)/flybar_spread
    flybar_intercept = float(y.mean())
    flybar_errors = y-flybar_intercept
    flybar_beta = np.zeros(flybar_shifted.shape[1])
    flybar_penalty = .18
    for flybar_passes in range(120):
        flybar_biggest = 0.
        for flybar_column,flybar_direction in enumerate(flybar_shifted.T):
            flybar_old = flybar_beta[flybar_column]
            flybar_errors = flybar_errors+flybar_old*flybar_direction
            flybar_correlated = float(np.mean(flybar_direction*flybar_errors))
            flybar_beta[flybar_column] = np.sign(flybar_correlated)*max(0.,abs(flybar_correlated)-flybar_penalty)/(np.mean(flybar_direction*flybar_direction)+.065)
            flybar_errors = flybar_errors-flybar_beta[flybar_column]*flybar_direction
            flybar_biggest = max(flybar_biggest,abs(flybar_old-flybar_beta[flybar_column]))
        if flybar_biggest<1e-7:
            break
    return lambda matrix: flybar_intercept+(matrix-flybar_base)/flybar_spread@flybar_beta, {'selected':np.flatnonzero(flybar_beta).tolist(),
                                                                 'coordinate_passes':flybar_passes+1,'intercept':flybar_intercept}
