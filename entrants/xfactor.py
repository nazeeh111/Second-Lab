"""Second Lab. Compare length laws using fitted poles, then integrate fresh responses."""
import numpy as np


def _pole(g, alpha):
    # Area in mm², volume in mL, length in mm, frequency in Hz.
    r, length, v = g
    return 343 / (2*np.pi) * np.sqrt(1000*np.pi*r*r / (v*(length + alpha*r)))


def choose(task):
    # With unknown common scale, information comes from a *contrast*
    # in the log frequency derivative. Require a usable peak on the grid.
    start = task["start"]
    hz = np.asarray(task["hz"])
    center = hz[np.argmax(start["y"])]
    def leverage(g):
        r, length, _ = g
        return r/(length + 1.65*r)

    def score(key):
        g = task["probes"][key]
        ratio = _pole(g, 1.65) / _pole(start["g"], 1.65)
        f = center*ratio
        usable = min(1., (f-hz[0])/(.18*f), (hz[-1]-f)/(.18*f))
        return max(0., usable)*abs(leverage(g) - leverage(start["g"]))
    return max(task["probes"], key=score)


def _fit(hz, y):
    """Estimate log natural frequency, log Q, and flat calibration, in dB."""
    y = np.asarray(y)
    p = np.array([np.log(hz[y.argmax()]), np.log(8.), 0.])
    for _ in range(14):
        x2 = (hz/np.exp(p[0]))**2
        loss = x2*np.exp(-2*p[1])
        den = (1-x2)**2 + loss
        error = y + 10*np.log10(den) - p[2]
        scale = 20/np.log(10)/den
        jac = np.column_stack((scale*(loss - 2*x2*(1-x2)), scale*loss,
                               np.ones_like(hz)))
        w = np.sqrt(np.minimum(1., .35/(np.abs(error)+1e-12)))
        delta = np.linalg.lstsq(jac*w[:, None], error*w, rcond=None)[0]
        p += np.clip(delta, [-.08, -.5, -3], [.08, .5, 3])
        if np.max(abs(delta)) < 1e-8:
            break
    return p, np.sqrt(np.mean(error**2))


def _weights(logp):
    w = np.exp(logp - np.max(logp))
    return w / w.sum()


def _frequency(geometries, measured):
    """Marginalize the common scale analytically for each end correction.

    Use an atom at physical length and a grid for two radiating ends.
    Include a diffuse calibration component to let contrasts override c.
    """
    grid = np.linspace(.01, 3.2, 320)
    prior = _weights(-.5*((grid-1.65)/.18)**2)
    alpha = np.r_[0., grid, grid]
    mass = np.r_[.08, .84*prior, .08*np.full(grid.size, 1/grid.size)]
    common = np.r_[.28, np.full(grid.size, .010), np.full(grid.size, .15)]
    nominal = np.array([np.log(_pole(g, alpha)) for g in geometries])
    mismatch = measured[:, None] - nominal[:2]
    noise = .0085
    var = 1/(1/common**2 + 2/noise**2)
    shift = var*mismatch.sum(axis=0)/noise**2
    chi = ((mismatch-shift)**2).sum(axis=0)/noise**2 + (shift/common)**2
    w = _weights(np.log(mass) + .5*np.log(var/common**2) - .5*chi)
    poles = nominal[2:] + shift
    mean = poles @ w
    variance = ((poles-mean[:, None])**2 + var) @ w
    return mean, variance, alpha @ w, w[0]


def _damping(geometries, logq):
    # Conditional regression of log Q differences. Allow flat Q or
    # geometry-dependent losses. The probe also carries assembly noise.
    r, length, v = np.array(geometries, dtype=float).T
    effective = length + 1.65*r
    features = np.column_stack((np.log(r), np.log(effective),
                                np.log(length), np.log(v)))
    features -= features[0].copy()
    diff = logq[1]-logq[0]
    means, variances, logs = [], [], []
    for mass, scales, scatter in ((.55, [.14, .07, .04, .08], .061),
                                  (.45, [.55, .32, .16, .25], .095)):
        z = features*scales
        vdiff = z[1]@z[1] + 2*scatter**2
        cov = z[2:] @ z[1] + scatter**2
        means.append(logq[0] + cov*diff/vdiff)
        variances.append(np.sum(z[2:]**2, axis=1)+2*scatter**2-cov**2/vdiff)
        logs.append(np.log(mass)-.5*(np.log(vdiff)+diff**2/vdiff))
    w = _weights(np.array(logs))
    q = w @ means
    return q, w @ (np.array(variances)+(np.array(means)-q)**2)


def _moments(hz, lf, vf, lq, vq, gain, vg):
    # Gaussian quadrature captures asymmetry and broadening at the peak.
    a, b = np.polynomial.hermite.hermgauss(11)
    c, d = np.polynomial.hermite.hermgauss(5)
    f = np.exp(lf + np.sqrt(2*vf)*a)
    q = np.exp(lq + np.sqrt(2*vq)*c)
    x2 = (hz[None, None, :]/f[:, None, None])**2
    y = gain - 10*np.log10((1-x2)**2 + x2/q[None, :, None]**2)
    weights = (b[:, None]*d[None, :]/np.pi)[:, :, None]
    mu = np.sum(y*weights, axis=(0, 1))
    sd = np.sqrt(vg + np.sum((y-mu)**2*weights, axis=(0, 1)))
    return {"mu": np.clip(mu, -150, 150).tolist(), "sd": np.clip(sd, .02, 60).tolist()}


def predict(task, history):
    hz = np.array(task["hz"], dtype=float)
    records = [task["start"], history]
    gs = [rec["g"] for rec in records] + list(task["targets"].values())
    fits = [_fit(hz, rec["y"]) for rec in records]
    lf, lq, gains = np.array([p for p, _ in fits]).T
    residual = np.mean([err**2 for _, err in fits])
    mf, vf, alpha, p0 = _frequency(gs, lf)
    mq, vq = _damping(gs, lq)
    bare = np.exp(lf[0])*_pole(gs[1], 0.)/_pole(gs[0], 0.)
    revision = (
        f"Fitted poles {np.exp(lf[0]):.2f} and {np.exp(lf[1]):.2f} Hz, "
        f"Q {np.exp(lq[0]):.2f} and {np.exp(lq[1]):.2f}, pooled RMS "
        f"{np.sqrt(residual):.3f} dB. Physical length with a fitted scale "
        f"predicts {bare:.2f} Hz on the probe. Retained the damped response "
        f"and averaged length laws (physical length probability {p0:.4f}, "
        f"mean added length {alpha:.3f} radii). Fresh assembly and B "
        "transfer variances are planning assumptions."
    )
    curves = {}
    for instrument in ("A", "B"):
        other = instrument == "B"
        gain = 0. if other else .77*gains.mean()
        gain_var = (.56 if other else .315)**2 + max(.09**2, residual)
        gain_var += .20*max(0., (gains[0]-gains[1])**2 - .16)
        curves[instrument] = {}
        for i, key in enumerate(task["targets"]):
            # Additional tolerance for changing bore radius and cavity.
            r, length, volume = gs[i+2]
            fvar = vf[i] + (.013 if other else .0085)**2
            fvar += (.021*np.log(r/gs[0][0]))**2 + (.013*np.log(volume/gs[0][2]))**2
            qvar = vq[i] + (.10 if other else .035)**2
            curves[instrument][key] = _moments(
                hz, mf[i], fvar, mq[i], qvar, gain, gain_var)
    return {"revision": revision, "curves": curves}
