"""Verify the release boundary. Public checks never import or read the private draws."""
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess

import analysis
from evaluator import ARMS, canonical, digest, filehash, keys, read, require
import replay
import rounds
import trial

ROOT = Path('blind')
AUDIO = {'raw/drive.wav', *(f'raw/synthetic/{r}.wav' for r in ('pre', 'cell', 'post'))}
FORBIDDEN = {'.env', '.stackplus-review', 'private', 'work', 'reviews', 'tmp', 'results',
             '.agents', '.venv', '.aris', '__pycache__', '.DS_Store', 'truth.json',
             'outcomes.json', 'entropy.json', 'source.json', 'order.json', 'tickets.json',
             'dispatch.json', 'intake.json', 'probes.json', 'starts.json', 'targets.json',
             'delivery.json', 'failure.json', 'attempt.json'}


def public_paths():
    raw = subprocess.check_output(['git', 'ls-files', '-z'])
    paths = [Path(s.decode()) for s in raw.split(b'\0') if s]
    require(paths and Path('verify.py') in paths, 'run in a release checkout')
    for p in paths:
        require(not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(Path.cwd()),
                'unsafe tracked file')
        require(not set(p.parts).intersection(FORBIDDEN)
                and not any(name.startswith('.env.') for name in p.parts)
                and p.suffix.lower() not in ('.pem', '.pfx', '.key', '.sqlite', '.p12', '.env'),
                f'unexpected file {p}')
    require({str(p) for p in paths if p.suffix.lower() == '.wav'} == AUDIO, 'unexpected recordings')
    require({p.name for p in paths if p.parent == ROOT} == set(trial.PUBLIC), 'trial packet')
    require({p.name for p in paths if p.parent == Path('release')} ==
            {'lock.json', 'plan.json', 'receipt.json', 'scores.json'}, 'retired reference')
    return paths


def public(recompute=False):
    scores = replay.verify()
    rec = read('study/receipts.json')
    keys(rec, ('plan', 'lock', 'draw', 'report'))
    public_result = trial.public_check(ROOT, rec['lock'], rec['draw'], rec['report'])
    plan = read(ROOT / 'plan.json')
    require(digest(plan) == rec['plan'], 'plan receipt')
    require(read('study/draw.json') == dict(edition='SL1-S', plan=rec['plan'], lock=rec['lock'],
            draw=rec['draw'], draw_utc=public_result['draw_utc']), 'draw receipt')
    lock = read(ROOT / 'lock.json')
    for case, t in plan['tasks'].items():
        if recompute:
            for arm in ARMS:
                require(rounds.direct(arm, 'choose', t) == plan['choices'][case][arm], 'choice')
            for cell in lock['cases'][case].values():
                for arm in ARMS:
                    replay.compare(rounds.direct(arm, 'predict', t, cell['history']),
                                   cell['responses'][arm])
    results = read('paper/results.json')
    with open('paper/revisions.csv', newline='') as f:
        statements = list(csv.DictReader(f))
    expected = [dict(case=c, probe=p, interpreter=a, revision=item['responses'][a]['revision'])
                for c, history in replay.committed()['cases'].items()
                for p, item in history.items() for a in ARMS]
    require(statements == expected, 'reference revisions differ from the lock')
    replay.compare(analysis.reference()[0], results['reference'])
    replay.compare(analysis.load()[1], results['sensitivity'])
    require(public_result == results['blind'], 'published results')
    require(results['source'] == dict(reference=replay.SL1, panels=filehash('study/panels.json'),
            receipt=filehash('study/receipts.json')), 'wrong evidence')
    for k, h in read('raw/synthetic/record.json')['sha256'].items():
        require(filehash('raw/synthetic/' + k + '.wav') == h, 'changed synthetic fixture')
    print(f"Verified {len(scores['rows'])} reference scores, 32 panels and the private trial's public commitments.")
    if recompute:
        print('Replayed every blind policy choice and conditional distribution from public inputs.')
    print('Blind scores need the separate custodian audit. No private observations read.')
    return rec


def audit_private(root, rec, paths):
    result = trial.audit(root, rec['lock'], rec['draw'], rec['report'])
    for name in trial.PUBLIC:
        require(filehash(root / name) == filehash(ROOT / name), 'packet differs from custody')
    forbidden = [read(root / 'source.json').encode(), read(root / 'entropy.json')['key'].encode()]
    truth = read(root / 'outcomes.json')
    curves = [canonical(y) for byrig in truth['cases'].values() for target in byrig.values()
              for reps in target.values() for y in reps]
    require(len(curves) == 160, 'blind case count')
    forbidden_digests = {filehash(root / f) for f in
                         ('source.json', 'entropy.json', 'outcomes.json', 'scores.json')}
    for p in paths:
        data = p.read_bytes()
        require(hashlib.sha256(data).hexdigest() not in forbidden_digests, 'renamed private file')
        require(not any(k in data for k in forbidden), 'private key exposed')
        if p.suffix in ('.json', '.py', '.md', '.csv', '.tex'):
            require(not any(y in data for y in curves), 'target vector exposed')
    require(len(result['rows']) == 64, 'blind matrix')
    print('Custodian replay passed for 160 fresh simulated curves and 64 crossed cells.')
    print('No private file matches, literal keys or canonical target curves in tracked sources.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recompute', action='store_true', help='also regenerate the blind forecasts')
    parser.add_argument('--custodian', metavar='ROUND', help='local private round name for authorized audit')
    args = parser.parse_args()
    files = public_paths()
    receipts = public(args.recompute)
    if args.custodian:
        audit_private(rounds.directory(args.custodian), receipts, files)
