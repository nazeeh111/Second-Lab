"""Verify the release boundary. Public checks never import or read the private draws."""
import argparse
import csv
import gzip
import hashlib
from io import BytesIO
from itertools import zip_longest
import math
from numbers import Integral, Real
import tarfile
import zlib
from pathlib import Path
import subprocess

import analysis
import bundle
import paper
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
                f'{p}: missing or unsafe tracked file')
        require(not set(p.parts).intersection(FORBIDDEN)
                and not any(name.startswith('.env.') for name in p.parts)
                and p.suffix.lower() not in ('.pem', '.pfx', '.key', '.sqlite', '.p12', '.env'),
                f'unexpected file {p}')
    require({str(p) for p in paths if p.suffix.lower() == '.wav'} == AUDIO, 'unexpected recordings')
    require({p.name for p in paths if p.parent == ROOT} == set(trial.PUBLIC), 'trial packet')
    require({p.name for p in paths if p.parent == Path('release')} ==
            {'lock.json', 'plan.json', 'receipt.json', 'scores.json'}, 'retired reference')
    return paths


# Published with the forecast (fdc0108) and aggregate report (4a2a9f9).
# The computed paper summary alone cannot identify a replaced input beside it.
PANEL_HASH = 'd0df054fbade517089d5a3a05f7471119412c22577aefbc184fb3a7f76175538'
RECEIPT_HASH = 'd4ac6c4549adc33f6064b22487dbd4fbf2faa471036a4b27a77388f25315bb48'


def check_csv(path, header, records):
    """Compare identifiers literally. Allow only replay's numeric tolerance."""
    with path.open(encoding='utf-8', newline='') as stream:
        table = csv.reader(stream, strict=True)
        require(next(table, None) == list(header), f'{path}: column names or order')
        count = 0
        for line, (actual, expected) in enumerate(zip_longest(table, records), 2):
            where = f'{path} row {line}'
            require(actual is not None, f'{where}: missing row')
            require(expected is not None, f'{where}: unexpected row')
            require(len(actual) == len(header), f'{where}: column count')
            for name, text, value in zip(header, actual, expected, strict=True):
                if isinstance(value, Real) and not isinstance(value, Integral):
                    try:
                        number = float(text)
                    except ValueError:
                        raise ValueError(f'{where} / {name}: expected a number') from None
                    same = math.isfinite(number) and math.isclose(
                        number, value, rel_tol=1e-11, abs_tol=1e-11)
                else:
                    same = text == str(value)
                require(same, f'{where} / {name}: differs from the public analysis')
            count += 1
    return count


def check_bundle(folder):
    """Validate the complete gzip stream and compare source members in memory."""
    path = folder / 'source.tar.gz'
    try:
        # A tar reader can stop at the end of the members before gzip verifies
        # its CRC and byte count. Finish decompressing even for a readable tar.
        data = gzip.decompress(path.read_bytes())
        with tarfile.open(fileobj=BytesIO(data), mode='r:') as archive:
            require(tuple(archive.getnames()) == bundle.FILES, 'source archive file list')
            for member in archive:
                source = (folder / member.name).read_bytes()
                require(member.isfile() and member.size == len(source)
                        and archive.extractfile(member).read() == source,
                        f'source archive differs at {member.name}')
    except (OSError, EOFError, tarfile.TarError, zlib.error, ValueError) as exc:
        raise ValueError(f'{path}: {exc}') from exc


def check_summary(actual, expected, path='paper/results.json', *, exact=False):
    """Let regenerated evidence determine types and where roundoff is allowed."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict), f'{path}: expected an object')
        for key, value in expected.items():
            require(key in actual, f'{path}.{key}: missing field')
            # The blind report and source IDs are copied from pinned records.
            check_summary(actual[key], value, f'{path}.{key}',
                          exact=exact or key in ('blind', 'source', 'cost'))
        for key in actual.keys() - expected.keys():
            raise ValueError(f'{path}.{key}: unexpected field')
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected),
                f'{path}: expected {len(expected)} items')
        for index, (item, value) in enumerate(zip(actual, expected, strict=True)):
            check_summary(item, value, f'{path}[{index}]', exact=exact)
    elif isinstance(expected, Integral) and not isinstance(expected, bool):
        require(type(actual) is int and actual == expected, f'{path}: expected integer {expected}')
    elif isinstance(expected, Real) and not isinstance(expected, bool) and not exact:
        require(type(actual) in (int, float) and math.isfinite(actual)
                and math.isclose(actual, expected, rel_tol=1e-11, abs_tol=1e-11),
                f'{path}: measurement differs from public analysis')
    else:
        require(type(actual) is type(expected) and actual == expected,
                f'{path}: differs from released value')


def check_paper(folder, reference, panels, stats, blind):
    info, task, curves, observations, rows = reference
    revisions = paper.revision_rows()
    tables = paper.tables(task, curves, observations, rows, panels, revisions)
    counts = {name: check_csv(folder / name, header, data) for name, header, data in tables}
    require((folder / 'data.tex').read_text() == paper.tex_data(info, stats, blind, revisions),
            'data.tex differs from the public analysis')
    check_bundle(folder)
    return counts


def public(recompute=False):
    require(filehash('study/panels.json') == PANEL_HASH, 'changed published simulation panels')
    require(filehash('study/receipts.json') == RECEIPT_HASH, 'changed published blind receipts')
    reference = analysis.reference()  # Also verifies and scores the retired reference.
    panels, stats = analysis.load()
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
    counts = check_paper(Path('paper'), reference, panels, stats, public_result)
    expected = dict(reference=reference[0], sensitivity=stats, blind=public_result,
                    source=dict(reference=replay.SL1, panels=PANEL_HASH, receipt=RECEIPT_HASH))
    check_summary(results, expected)
    for k, h in read('raw/synthetic/record.json')['sha256'].items():
        require(filehash('raw/synthetic/' + k + '.wav') == h, 'changed synthetic fixture')
    print('Checked', ', '.join(f'{n} rows in {name}' for name, n in counts.items()))
    print('Verified paper data, source archive and public commitments.')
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
    try:
        files = public_paths()
        receipts = public(args.recompute)
    except (ValueError, OSError, KeyError, TypeError, csv.Error, OverflowError) as exc:
        parser.error(f'{exc}. Check the published files in a clean checkout before regenerating.')

    if args.custodian:
        audit_private(rounds.directory(args.custodian), receipts, files)
