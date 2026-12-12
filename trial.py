"""Blinded simulation and open sensitivity panels. See STUDY.md for the custody boundary."""
import argparse
from copy import deepcopy
from pathlib import Path
import secrets

import numpy as np

import rounds
import replay
from evaluator import (ARMS, RIGS, RULE, digest, keys, now, read, require, score,
                       stamp, write)
from physics import natural, response

MODE = 'simulation'
NAMES = ('C01', 'C02', 'C03', 'C04')
FAMILIES = ('null', 'orifice', 'intermediate', 'artifact')
PANELS = 32
PUBLIC = ('plan.json', 'lock.json', 'receipt.json', 'report.json')
FREQ = np.arange(80, 521, 5)


def rng(key, *context):
    """Domain-separated draws. No reusing a source stream for an outcome."""
    return np.random.default_rng(int(digest([key, *context]), 16))


def assignments(key):
    return dict(zip(NAMES, rng(key, 'permutation').permutation(FAMILIES).tolist()))


def reading(key, family, case, label, g, rig='A', block=0, *, feature=True):
    """One complete synthetic response. Errors are correlated across frequency."""
    r, length, volume = g
    alpha, q = {'null': (0., 9.), 'orifice': (1.6434, 9.),
                'intermediate': (1.25, 9.), 'artifact': (1.7, 9.)}[family]
    gen = rng(key, 'build', case, label, rig, block)
    scale = np.sqrt((20 + alpha * 7) / 31.9)
    f = scale * natural([r, length, volume], alpha)
    if family != 'null':
        q *= (r / 7)**.35 * (length / 20)**.08
    other = int(rig == 'B')
    f *= 1 + gen.normal(0, .006) - .009 * other
    q *= 1 + gen.normal(0, .04) - .06 * other
    y = response(FREQ, f, q) + gen.normal(0, .26) + gen.normal(0, .08, len(FREQ))
    y += other * (.45 - .002 * (FREQ - 200))
    if block:  # common residual gain within a target block, separately per rig
        y += rng(key, 'block', case, rig, block).normal(0, .15)
    if family == 'artifact' and other and feature:
        y += 2.0 / (1 + ((FREQ - 290.) / 17.)**2)
    return y.round(5).tolist()


def starts(key):
    template = read('public/hardware.json')['R1']
    tasks = {c: deepcopy(template) for c in NAMES}
    for c, family in assignments(key).items():
        entry = tasks[c]['start']
        entry['y'] = reading(key, family, c, 'anchor', entry['g'])
    return tasks


def histories(plan, key):
    result = {}
    for c, family in assignments(key).items():
        result[c] = {}
        for p in sorted(set(plan['choices'][c].values())):
            g = plan['tasks'][c]['probes'][p]
            result[c][p] = dict(id=p, g=g, y=reading(key, family, c, p, g))
    return result


def register(root, source, panel=None):
    root.mkdir(parents=True, mode=0o700, exist_ok=False)
    details = dict(edition='SL1-S', panel=panel, source_sha256=digest(source))
    call = rounds.reviewed if panel is None else rounds.direct
    plan = rounds.choose(starts(source), MODE, details, call=call)
    write(root / 'source.json', source)
    write(root / 'plan.json', plan)
    return digest(plan)


def freeze(root, expected):
    plan = read(root / 'plan.json')
    rounds.check_plan(plan, expected, MODE)
    key = read(root / 'source.json')
    require(digest(key) == plan['details']['source_sha256'] and
            starts(key) == plan['tasks'], 'source commitment mismatch')
    call = rounds.reviewed if plan['details']['panel'] is None else rounds.direct
    lock = rounds.seal(plan, expected, histories(plan, key), call=call)
    return rounds.publish(root, lock)


def inspect_lock(root, expected):
    lock = rounds.check(root, expected, MODE)
    plan = lock['plan']
    keys(plan['details'], ('edition', 'panel', 'source_sha256'))
    require(plan['details']['edition'] == 'SL1-S' and set(plan['tasks']) == set(NAMES)
            and plan['starts'] is None and lock['captures'] is None
            and lock['schedule_sha256'] == digest(None), 'unexpected simulation data')
    for rows in lock['cases'].values():
        for row in rows.values():
            keys(row, ('history', 'responses'))
    return lock


def draw(root, expected):
    """Private target entropy is created exactly once and only after a written receipt."""
    lock = inspect_lock(root, expected)
    key = read(root / 'source.json')
    details = lock['plan']['details']
    require(digest(key) == details['source_sha256'], 'source key')
    require(not any((root / p).exists() for p in ('entropy.json', 'outcomes.json',
                                                 'scores.json', 'report.json')), 'round closed')
    # The public sensitivity analysis is deterministic. The blinded trial is not.
    panel = details['panel']
    seed = secrets.token_hex(32) if panel is None else digest(['SL1-S', 'target', panel])
    record = dict(created=now(), lock=expected, key=seed)
    require(stamp(record['created']) > stamp(read(root / 'receipt.json')['created']), 'clock order')
    write(root / 'entropy.json', record)
    return digest(record)


def open_round(root, expected, draw_hash):
    """Only a separately witnessed draw can be opened. No new entropy is consumed."""
    lock = inspect_lock(root, expected)
    require(digest(read(root / 'entropy.json')) == draw_hash, 'draw commitment mismatch')
    require(not any((root / p).exists() for p in ('outcomes.json', 'scores.json', 'report.json')),
            'round closed')
    truth = generate(root, lock)
    write(root / 'outcomes.json', truth)
    result = score(lock, read(root / 'outcomes.json'), expected)
    write(root / 'scores.json', result)
    summary = report(root, result)
    require(summary['entropy_sha256'] == draw_hash, 'draw changed during scoring')
    write(root / 'report.json', summary)
    return digest(summary)


def generate(root, lock):
    record = read(root / 'entropy.json')
    require(record['lock'] == digest(lock), 'wrong entropy record')
    require(stamp(record['created']) > stamp(read(root / 'receipt.json')['created']), 'early draw')
    key = read(root / 'source.json')
    require(digest(key) == lock['plan']['details']['source_sha256'], 'source key')
    cases = {}
    for c, family in assignments(key).items():
        cases[c] = {rig: {k: [reading(record['key'], family, c, k, g, rig, b + 1)
                              for b in range(RULE['replicates'])]
                          for k, g in lock['plan']['tasks'][c]['targets'].items()}
                    for rig in RIGS}
    # Time of the post-lock draw, preserved on deterministic re-audit.
    return dict(mode=MODE, created=record['created'], lock=record['lock'], cases=cases)


def report(root, result):
    record = read(root / 'entropy.json')
    return dict(edition='SL1-S', mode=MODE, lock=result['lock'], draw_utc=record['created'],
                entropy_sha256=digest(record), outcomes_sha256=result['outcomes'],
                scores_sha256=digest(result), **rounds.aggregate(result))


def audit(root, expected, draw_hash, report_hash):
    """Custodian replay from both independent private draws, without calling any entrant."""
    lock = inspect_lock(root, expected)
    require(digest(read(root / 'entropy.json')) == draw_hash, 'draw commitment mismatch')
    require(digest(read(root / 'report.json')) == report_hash, 'report commitment mismatch')
    key = read(root / 'source.json')
    require(starts(key) == lock['plan']['tasks'], 'source replay')
    for c, rows in histories(lock['plan'], key).items():
        for p, history in rows.items():
            require(lock['cases'][c][p]['history'] == history, 'probe replay')
    generated = generate(root, lock)
    require(generated == read(root / 'outcomes.json'), 'outcome replay')
    result = score(lock, generated, expected)
    saved = read(root / 'scores.json')
    replay.compare(result, saved)
    replay.compare(report(root, saved), read(root / 'report.json'))
    return result


def public_check(root, expected, draw_hash, report_hash):
    """Validate a public packet's structure and timing. The private audit is separate."""
    require({p.name for p in root.iterdir()} == set(PUBLIC) and
            all(p.is_file() and not p.is_symlink() for p in root.iterdir()), 'unexpected public file')
    lock = inspect_lock(root, expected)
    require(lock['plan']['details']['panel'] is None, 'not the blind track')
    report_data = read(root / 'report.json')
    require(digest(report_data) == report_hash and report_data['entropy_sha256'] == draw_hash,
            'report or draw commitment mismatch')
    keys(report_data, ('edition', 'mode', 'lock', 'draw_utc', 'entropy_sha256',
                       'outcomes_sha256', 'scores_sha256', 'diagonal', 'matrix'))
    require(report_data['edition'] == 'SL1-S' and report_data['mode'] == MODE and
            report_data['lock'] == expected and
            stamp(report_data['draw_utc']) > stamp(read(root / 'receipt.json')['created']),
            'wrong or premature report')
    for k in ('outcomes_sha256', 'entropy_sha256', 'scores_sha256'):
        require(len(report_data[k]) == 64 and len(bytes.fromhex(report_data[k])) == 32, 'hash')
    keys(report_data['matrix'], ARMS)
    keys(report_data['diagonal'], ARMS)
    for a in ARMS:
        row = report_data['diagonal'][a]
        keys(row, ('nll', 'coverage90', 'width90_db', 'cost', 'rmse_db', 'transfer_nll', 'A', 'B'))
        keys(report_data['matrix'][a], ARMS)
        require(np.isfinite([*row.values(), *report_data['matrix'][a].values()]).all(), 'metric')
        require(0 <= row['coverage90'] <= 1 and 0 <= row['rmse_db'] <= 300 and
                .04*RULE['z'] <= row['width90_db'] <= 120*RULE['z'], 'impossible metric')
        require(row['cost'] == 1 and row['nll'] == report_data['matrix'][a][a] and
                abs(row['B'] - row['A'] - row['transfer_nll']) < 1e-10 and
                abs((row['A'] + row['B']) / 2 - row['nll']) < 1e-10, 'summary mismatch')
        for b in ARMS:
            if all(choices[a] == choices[b] for choices in lock['plan']['choices'].values()):
                require(report_data['matrix'][a] == report_data['matrix'][b], 'tied rows diverge')
    return report_data


def sensitivity(out, count=PANELS):
    out.mkdir(parents=True, exist_ok=False)
    summaries = []
    for index in range(count):
        root = out / f'panel-{index:02}'
        source = digest(['SL1-S', 'start', index])
        plan_hash = register(root, source, index)
        lock_hash = freeze(root, plan_hash)
        draw_hash = draw(root, lock_hash)
        report_hash = open_round(root, lock_hash, draw_hash)
        result = audit(root, lock_hash, draw_hash, report_hash)
        family = assignments(source)
        by_family = {family[c]: rounds.aggregate(dict(rows=[r for r in result['rows']
                                                            if r['case'] == c]))
                     for c in NAMES}
        # This digest excludes machine clocks. It commits to every numeric forecast.
        numeric = digest(read(root / 'lock.json')['cases'])
        summaries.append(dict(panel=index, forecast=numeric,
                              by_family=by_family, **rounds.aggregate(result)))
        print(f'public panel {index+1}/{count}', flush=True)
    write(out / 'panels.json', summaries)
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='command', required=True)
    for command in ('plan', 'freeze', 'draw', 'open', 'audit'):
        sub = actions.add_parser(command)
        sub.add_argument('name', help='local private round name')
        if command != 'plan':
            sub.add_argument('expected', help='witnessed plan digest for freeze, else lock digest')
        if command in ('open', 'audit'):
            sub.add_argument('draw_hash', help='separately held draw digest')
        if command == 'audit':
            sub.add_argument('report_hash', help='separately held report digest')
    sub = actions.add_parser('check')
    sub.add_argument('packet', type=Path)
    sub.add_argument('expected')
    sub.add_argument('draw_hash')
    sub.add_argument('report_hash')
    actions.add_parser('sensitivity').add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.command == 'sensitivity':
        sensitivity(args.destination)
    elif args.command == 'check':
        public_check(args.packet, args.expected, args.draw_hash, args.report_hash)
        print('Public forecast and chronology checked. Rescoring requires private draws.')
    else:
        root = rounds.directory(args.name)
        if args.command == 'plan':
            print('Plan', register(root, secrets.token_hex(32)))
        elif args.command == 'freeze':
            print('Lock', freeze(root, args.expected))
        elif args.command == 'draw':
            print('Draw', draw(root, args.expected))
        elif args.command == 'open':
            print('Report', open_round(root, args.expected, args.draw_hash))
        else:
            result = audit(root, args.expected, args.draw_hash, args.report_hash)
            print('Verified scores', digest(result), 'in', root)


if __name__ == '__main__':
    main()
