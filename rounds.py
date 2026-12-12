"""SL1 coordinator for the four reviewed policies. All paths relative to project root."""
from copy import deepcopy
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

import numpy as np

import replay
from evaluator import (ARMS, RIGS, RULE, canonical, digest, filehash, keys, now, read,
                       require, stamp, unique, validate, validate_plan, write)

POLICIES = {'native': 'entrants/native.py', 'xfactor': 'entrants/xfactor.py',
            'design': 'physics.py', 'physics': 'physics.py'}
COMMON = ('rounds.py', 'replay.py', 'public/hardware.json', 'release/lock.json')
EXTRA = {'simulation': ('trial.py', 'analysis.py', 'STUDY.md'),
         'physical': ('custody.py', 'blocks.py', 'BENCH.md', 'hardware/parts.csv',
                      'hardware/settings.csv', 'raw/README.md', 'raw/synthetic/record.json')}


def sources(mode):
    # The published SL1 receipt pins the reviewed entrants, original rules and evaluator.
    base = replay.committed()['plan']['sources'].copy()
    return {**base, **{p: filehash(p) for p in COMMON + EXTRA[mode]}}


def directory(name):
    """Create private files only under a local, ignored, non-symlink directory."""
    root = Path('private')
    require(not root.is_symlink() and Path(name).name == name and name not in ('', '.', '..'),
            'use a new round name without path components')
    root.mkdir(mode=0o700, exist_ok=True)
    require(root.stat().st_mode & 0o077 == 0, 'private/ must have mode 0700')
    require(not (root / name).is_symlink(), 'round path cannot be a symlink')
    return root / name


def reviewed(arm, method, task, *history):
    """One clean process and one JSON message. No handles to the custodian's data.

    Staging is data minimization, NOT an OS sandbox. Never run a third party module here.
    The outer host must isolate any unreviewed entries (see TASK.md).
    """
    require((method, len(history)) in (('choose', 0), ('predict', 1)), 'invalid input')
    source = POLICIES[arm]
    packet = canonical([task, *history])
    Path('work').mkdir(exist_ok=True)
    # Some read-mostly hosts retain empty directories. Inputs are never written here.
    with tempfile.TemporaryDirectory(dir='work', ignore_cleanup_errors=True) as cwd:
        for name in ('invoke.py', source):
            dest = Path(cwd, name)
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(Path(name).read_bytes())
        # A user-site NumPy installation also works with isolated Python.
        entry = ("import runpy,sys;sys.path.insert(0,sys.argv.pop(1));"
                 "runpy.run_path('invoke.py',run_name='__main__')")
        child = subprocess.run([sys.executable, '-I', '-B', '-S', '-c', entry,
                                str(Path(np.__file__).resolve().parents[1]), arm, method],
                               input=packet, capture_output=True, cwd=cwd, timeout=90,
                               env={k: os.environ[k] for k in ('SYSTEMROOT', 'PATH') if k in os.environ},
                               check=True)
    return json.loads(child.stdout, object_pairs_hook=unique)


def direct(arm, method, task, *history):
    """Fast, in-process equivalent for openly seeded sensitivity analysis only."""
    module = runpy.run_path(POLICIES[arm])
    args = deepcopy([task, *history])
    if arm not in ('native', 'xfactor'):
        args.append(arm)
    return module[method](*args)


def contract(task):
    template = read('public/hardware.json')['R1']
    keys(task, template)
    keys(task['start'], ('g', 'y'))
    require(dict(task, start={'g': task['start']['g']}) == template, 'changed SL1 geometry or grid')


def choose(tasks, mode, details, starts=None, *, call=reviewed):
    hashes = sources(mode)
    for t in tasks.values():
        contract(t)
    choices = {c: {a: call(a, 'choose', t) for a in ARMS} for c, t in tasks.items()}
    plan = dict(mode=mode, created=now(), sources=hashes, rules=RULE, tasks=tasks,
                choices=choices, starts=starts, details=details)
    validate_plan(plan)
    return plan


def check_plan(plan, expected, mode):
    require(digest(plan) == expected, 'wrong plan commitment')
    keys(plan, ('mode', 'created', 'sources', 'rules', 'tasks', 'choices', 'starts', 'details'))
    require(plan['mode'] == mode and plan['sources'] == sources(mode), 'source or track changed')
    validate_plan(plan)
    for t in plan['tasks'].values():
        contract(t)


def seal(plan, expected, histories, *, captures=None, schedule=None, call=reviewed):
    check_plan(plan, expected, plan['mode'])
    keys(histories, plan['tasks'])
    cases = {}
    for c, t in plan['tasks'].items():
        keys(histories[c], set(plan['choices'][c].values()))
        cases[c] = {}
        for p, h in histories[c].items():
            keys(h, ('id', 'g', 'y'))
            require(h['id'] == p and h['g'] == t['probes'][p], 'wrong probe')
            # The interpreter sees no chooser ID, case label or other history.
            answers = {a: call(a, 'predict', t, h) for a in ARMS}
            cases[c][p] = dict(history=h, responses=answers)
    require(plan['sources'] == sources(plan['mode']), 'source changed during forecast')
    lock = dict(plan=plan, cases=cases, created=now(), captures=captures,
                schedule_sha256=digest(schedule))
    validate(lock)
    return lock


def publish(root, lock):
    require(read(root / 'plan.json') == lock['plan'], 'plan changed during forecast')
    write(root / 'lock.json', lock)
    receipt = dict(created=now(), sha256=digest(lock), plan_sha256=digest(lock['plan']),
                   mode=lock['plan']['mode'])
    require(stamp(receipt['created']) >= stamp(lock['created']), 'receipt clock')
    write(root / 'receipt.json', receipt)
    return receipt['sha256']


def check(root, expected, mode):
    """Bind a self-contained forecast to a separately supplied, witnessed digest."""
    lock = read(root / 'lock.json')
    require(digest(lock) == expected, 'forecast commitment mismatch')
    keys(lock, ('plan', 'created', 'cases', 'captures', 'schedule_sha256'))
    receipt = read(root / 'receipt.json')
    keys(receipt, ('created', 'sha256', 'plan_sha256', 'mode'))
    require(receipt['mode'] == mode and receipt['sha256'] == expected and
            stamp(receipt['created']) >= stamp(lock['created']), 'receipt mismatch')
    check_plan(lock['plan'], receipt['plan_sha256'], mode)
    require(lock['plan'] == read(root / 'plan.json'), 'plan changed')
    validate(lock)
    return lock


def aggregate(result):
    """No case-specific scores or target values are sent to the blind leaderboard."""
    matrix = {}
    diagonal = {}
    for a in ARMS:
        matrix[a] = {}
        for b in ARMS:
            group = [r for r in result['rows'] if r['chooser'] == a and r['interpreter'] == b]
            matrix[a][b] = float(np.mean([r['nll'] for r in group]))
            if a == b:
                metrics = {k: float(np.mean([r[k] for r in group]))
                           for k in ('nll', 'coverage90', 'width90_db', 'transfer_nll', 'cost')}
                metrics['rmse_db'] = float(np.sqrt(np.mean([r['rmse_db']**2 for r in group])))
                for rig in RIGS:
                    metrics[rig] = float(np.mean([r[rig]['nll'] for r in group]))
                diagonal[a] = metrics
    return dict(matrix=matrix, diagonal=diagonal)
