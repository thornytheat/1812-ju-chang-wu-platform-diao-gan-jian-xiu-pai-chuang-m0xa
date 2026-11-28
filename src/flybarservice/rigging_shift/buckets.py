import numpy as np
from .contracts import flybar_FeatureShift


def flybar_hist_counts(values, cuts):
    flybar_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(flybar_assignments, minlength=len(cuts)+1)


def flybar_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        flybar_center = float(source[0])
        return (flybar_center-max(1e-8, abs(flybar_center)*1e-7), flybar_center+max(1e-8, abs(flybar_center)*1e-7))
    return tuple(float(flybar_bound) for flybar_bound in np.unique(raw) if source.min() < flybar_bound < source.max())


def flybar_stabilized_distribution(counts):
    flybar_padded = np.asarray(counts, dtype=float) + .5
    return flybar_padded / flybar_padded.sum()


def flybar_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    flybar_ref = flybar_stabilized_distribution(reference_counts)
    flybar_new = flybar_stabilized_distribution(live_counts)
    return float(np.sum((flybar_new-flybar_ref)*np.log(flybar_new/flybar_ref)))


def flybar_column_shift(name, train, live):
    cuts = flybar_fit_breaks(train)
    flybar_old = flybar_hist_counts(train, cuts)
    flybar_new = flybar_hist_counts(live, cuts)
    return flybar_FeatureShift(name, flybar_psi(flybar_old,flybar_new), len(train), len(live),
                        tuple(int(v) for v in flybar_old), tuple(int(v) for v in flybar_new), cuts)
