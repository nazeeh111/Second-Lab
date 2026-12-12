"""Single-mode pressure response with inference over the bore end correction."""

import numpy as np


def _log_frequency(g, k):
    r, length, volume = g
    # mm and mL to SI. Include both ends in the dimensionless coefficient k.
    return np.log(343 * r / np.sqrt(4 * np.pi * .001 * volume * (length + k * r)))


def choose(task):
    """Maximize the separation in log frequency after matching the start."""
    def separation(g):
        return _log_frequency(g, 0) - _log_frequency(g, 1.67)

    base = separation(task["start"]["g"])
    return max(task["probes"], key=lambda key: abs(separation(task["probes"][key]) - base))


def _response(hz, log_f, log_q):
    x2 = (hz * np.exp(-log_f)) ** 2
    return -10 * np.log10((1 - x2) ** 2 + x2 * np.exp(-2 * log_q))


def _fit(hz, y):
    """Fit f0, Q and gain using the full curve and a robust final refinement."""
    y = np.asarray(y)
    p = np.array([np.log(hz[np.argmax(y)]), np.log(8.), 0.])
    for i in range(16):
        x2 = (hz * np.exp(-p[0])) ** 2
        loss = x2 * np.exp(-2 * p[1])
        d = (1 - x2) ** 2 + loss
        residual = y - p[2] + 10 * np.log10(d)
        scale = 20 / (np.log(10) * d)
        jac = np.column_stack((scale * (loss - 2 * x2 * (1 - x2)),
                               scale * loss, np.ones_like(hz)))
        w = np.minimum(1., (.25 if i >= 4 else 5.) / np.maximum(abs(residual), 1e-8)) ** .5
        step = np.linalg.lstsq(w[:, None] * jac, w * residual, rcond=None)[0]
        p += np.clip(step, [-.15, -.65, -6.], [.15, .65, 6.])
        if i >= 4 and np.linalg.norm(step) < 1e-9:
            break
    rms = np.sqrt(np.mean((y - p[2] - _response(hz, *p[:2])) ** 2))
    return (*p, rms)


def _frequency_posterior(gs, log_f):
    """Marginalize one unknown shared log frequency scale analytically."""
    grid = np.arange(.01, 4.01, .02)
    physical = np.exp(-.5 * ((grid - 1.67) / .32) ** 2)
    k = np.r_[0., grid]
    prior = np.r_[.10, .78 * physical / physical.sum() + .12 / len(grid)]
    # Allow the original model and empirical corrections with a free scale.
    k = np.tile(k, 2)
    prior = np.r_[prior * .85, prior * .15]
    scale_sd = np.repeat([.021, .26], len(grid) + 1)
    errors = np.array([observed - _log_frequency(g, k)
                       for g, observed in zip(gs, log_f)])
    delta = errors[1] - errors[0]
    midpoint = errors.mean(axis=0)
    noise = .0095
    variance = scale_sd**2 + noise**2 / 2
    score = (np.log(prior) - .5 * np.log(variance) - .5 * midpoint**2 / variance
             - .25 * (delta / noise)**2)
    weight = np.exp(score - score.max())
    weight /= weight.sum()
    keep = weight > 1e-10
    shrink = scale_sd**2 / variance
    return (k[keep], weight[keep] / weight[keep].sum(),
            (midpoint * shrink)[keep], (shrink * noise**2 / 2)[keep])


def _quality(gs, log_q, target, instrument):
    """Shrink weakly identified geometry slopes toward modest effects."""
    def features(g):
        r, length, volume = g
        return np.array([1., np.log(r / 7.), np.log((length + 1.67 * r) / 31.69),
                         np.log(volume / 500.)])

    x = np.array([features(g) for g in gs])
    t = features(target)
    center = np.array([np.log(8.), .20, 0., -.05])
    prior_sd = np.array([.42, .43, .32, .24])
    observation_var = .069**2
    cov = np.linalg.inv(np.diag(prior_sd**-2) + x.T @ x / observation_var)
    mean = center + cov @ x.T @ (log_q - x @ center) / observation_var
    scatter = .079 if instrument == "A" else .135
    return t @ mean, np.sqrt(t @ cov @ t + scatter**2)


def _moments(hz, f_mean, f_sd, weight, q_mean, q_sd):
    """Match moments in dB, including resonance curvature and model uncertainty."""
    nodes, weights = np.polynomial.hermite.hermgauss(7)
    nodes *= np.sqrt(2)
    weights /= np.sqrt(np.pi)
    f = (f_mean[:, None] + f_sd[:, None] * nodes).reshape(-1, 1)
    w = (weight[:, None] * weights).reshape(-1, 1)
    first, second = 0., 0.
    for z, prob in zip(nodes, weights):
        y = _response(hz, f, q_mean + z * q_sd)
        first += prob * np.sum(w * y, axis=0)
        second += prob * np.sum(w * y**2, axis=0)
    return first, np.maximum(0., second - first**2)


def predict(task, history):
    hz = np.asarray(task["hz"], dtype=float)
    observations = [task["start"], history]
    gs = [obs["g"] for obs in observations]
    log_f, log_q, gain, rms = np.array([_fit(hz, obs["y"]) for obs in observations]).T
    k, weight, scale, scale_var = _frequency_posterior(gs, log_f)
    naive = np.exp(log_f[0] + _log_frequency(gs[1], 0) - _log_frequency(gs[0], 0))
    revision = (
        f"Retain a damped mode. Fit RMS {rms[0]:.3f} and {rms[1]:.3f} dB, "
        f"Q {np.exp(log_q[0]):.2f} and {np.exp(log_q[1]):.2f}. "
        f"The start at {np.exp(log_f[0]):.2f} Hz predicts {naive:.2f} Hz with physical "
        f"length alone. The probe fit gives {np.exp(log_f[1]):.2f} Hz. "
        f"Average over L + k r with posterior mean k = {weight @ k:.3f}, "
        f"probability {weight[k == 0].sum():.3f} on physical length alone. "
        "Allow new assembly scatter and independent B calibration."
    )
    curves = {}
    for instrument in ("A", "B"):
        curves[instrument] = {}
        if instrument == "A":
            offset = .74 * gain.mean()
            gain_sd = np.hypot(.35, .33 * abs(gain[1] - gain[0]))
            freq_sd = .0095
        else:
            offset = 0.
            gain_sd = .62
            freq_sd = .015
        for key, target in task["targets"].items():
            q_mean, q_sd = _quality(gs, log_q, target, instrument)
            f_mean = _log_frequency(target, k) + scale
            # Transfer uncertainty for different radii and volumes.
            extra = (.026 * np.log(target[0] / gs[0][0]))**2 + (.014 * np.log(target[2] / gs[0][2]))**2
            f_sd = np.sqrt(scale_var + freq_sd**2 + extra)
            mu, var = _moments(hz, f_mean, f_sd, weight, q_mean, q_sd)
            sd = np.sqrt(var + gain_sd**2 + max(.09, rms.mean())**2)
            curves[instrument][key] = {"mu": np.clip(mu + offset, -150., 150.).tolist(),
                                       "sd": np.clip(sd, .02, 60.).tolist()}
    return {"revision": revision, "curves": curves}
