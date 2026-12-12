"""Numerical evidence for the paper. No access to any private simulation or WAV."""
from pathlib import Path

import numpy as np

import physics
import replay
import rounds
import trial
from evaluator import ARMS, RIGS, RULE, keys, read, require
from tolerance import limits


def between(values):
    v = np.asarray(values, dtype=float)
    require(v.ndim == 1 and v.size >= 2 and np.all(np.isfinite(v)), 'replication unit')
    return dict(mean=float(v.mean()), se=float(v.std(ddof=1)/np.sqrt(len(v))))


def correction(task, alpha):
    """Start-only, fixed-Q curves. The fit is shared across all diagnostic coefficients."""
    f, q, gain = physics.fit(task['hz'], task['start']['y'])
    return {k: gain + physics.response(task['hz'], physics.fc(g, task['start']['g'], f, alpha), q)
            for k, g in task['targets'].items()}


def fixed_rmse(task, truth, alpha):
    means = correction(task, alpha)
    return physics.rms([expected-y for k, expected in means.items()
                        for r in RIGS for y in truth[r][k]])


def reference():
    lock = replay.committed()
    truth = replay.practice(lock)
    result = replay.verify()
    tasks = lock['plan']['tasks']
    t = tasks['J']
    f, q, gain = physics.fit(t['hz'], t['start']['y'])
    curves = np.asarray([physics.alternatives(t, g) for g in
                         (t['start']['g'], t['probes']['p1'], t['targets']['short'])])
    anchor, probe, target = curves
    np.testing.assert_allclose(anchor[0], anchor[1], rtol=0, atol=1e-10)
    observations = [t['start']['y'], lock['cases']['J']['p1']['history']['y'],
                    np.mean(truth['cases']['J']['A']['short'], axis=0)]
    info = dict(f=f, q=q, gain=gain, residual=physics.rms(anchor[0] - observations[0]),
                probe_peaks=[t['hz'][np.argmax(y)] for y in probe],
                max_gap=float(np.max(abs(probe[1]-probe[0]))),
                probe_gaps={k: physics.rms(np.subtract(*physics.alternatives(t, g)))
                            for k, g in t['probes'].items()},
                limits=limits(t, 'p1'), reserved=limits(t, 'p1', bias_db=1.),
                target_gap=physics.rms(target[0]-target[1]))
    info['sample_sd_limit'] = float(info['reserved']['max_projected_sd_db'] * np.sqrt(3.325112843/9))
    info['fixed'] = {case: {str(a): fixed_rmse(task, truth['cases'][case], a)
                            for a in (0, 1.5, 1.6434, 1.7)}
                     for case, task in tasks.items()}
    info['revised'] = {r['case']: r['rmse_db'] for r in result['rows']
                       if r['chooser'] == r['interpreter'] == 'native'}
    info.update(rounds.aggregate(result))
    return info, t, curves, observations, result['rows']


def raw_effects(panels):
    """Paired within-panel comparisons. The same panel supplies both terms."""
    comparisons = {
        'xfactor_minus_native': lambda m: m['xfactor']['xfactor'] - m['native']['native'],
        'xfactor_minus_native_p3': lambda m: m['physics']['xfactor'] - m['physics']['native'],
        'design_minus_native': lambda m: m['design']['design'] - m['native']['native'],
        'physics_minus_native': lambda m: m['physics']['physics'] - m['native']['native'],
    }
    evals = {name: np.array([fn(p['matrix']) for p in panels])
             for name, fn in comparisons.items()}
    for arm in ARMS:
        evals[arm + '_p3_minus_p1'] = np.array([
            p['matrix']['physics'][arm] - p['matrix']['native'][arm] for p in panels])
    return evals


def summarize(panels):
    require(len(panels) == trial.PANELS and
            [p['panel'] for p in panels] == list(range(trial.PANELS)), 'incomplete panel set')
    require(len({p['forecast'] for p in panels}) == len(panels), 'reused panel')
    for p in panels:
        keys(p['by_family'], trial.FAMILIES)
        for item in [p, *p['by_family'].values()]:
            for a in ARMS:
                r = item['diagonal'][a]
                require(r['cost'] == 1 and r['nll'] == item['matrix'][a][a], 'diagonal mismatch')
                require(abs(r['B'] - r['A'] - r['transfer_nll']) < 1e-10, 'transfer mismatch')
            require(item['matrix']['native'] == item['matrix']['xfactor'] ==
                    item['matrix']['design'], 'p1 history inequality')
        for a in ARMS:
            for b in ARMS:
                replay.compare(p['matrix'][a][b], float(np.mean([
                    fam['matrix'][a][b] for fam in p['by_family'].values()])))
    def diagonal(group):
        out = {}
        for a in ARMS:
            data = [p['diagonal'][a] for p in group]
            stats = {k: float(np.mean([d[k] for d in data]))
                     for k in data[0] if k != 'rmse_db'}
            stats['rmse_db'] = physics.rms([d['rmse_db'] for d in data])
            stats['nll_se'] = between([d['nll'] for d in data])['se']
            out[a] = stats
        return out
    out = dict(panels=len(panels), fresh_curves=len(panels)*len(trial.FAMILIES)*4*2*RULE['replicates'],
               diagonal=diagonal(panels),
               families={k: diagonal([p['by_family'][k] for p in panels]) for k in trial.FAMILIES},
               effects={k: between(v) for k, v in raw_effects(panels).items()})
    out['matrix'] = {a: {b: float(np.mean([p['matrix'][a][b] for p in panels]))
                         for b in ARMS} for a in ARMS}
    return out


def load(panel_file='study/panels.json'):
    data = read(Path(panel_file))
    return data, summarize(data)


if __name__ == '__main__':
    import json
    import sys
    panels, stats = load(*sys.argv[1:])
    info = reference()[0]
    print(json.dumps(dict(reference=info, sensitivity=stats), indent=2, sort_keys=True))
