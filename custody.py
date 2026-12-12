"""Prospective physical edition. No simulation fallback. See BENCH.md."""
import argparse
import itertools
from pathlib import Path
import re
import secrets
import wave

import numpy as np

import bench
import rounds
from evaluator import (RIGS, RULE, digest, filehash, keys, now, read, require,
                       score, stamp, write)
from physics import fit, rms
from tolerance import limits

MODE = 'physical'
ROLES = ('pre', 'cell', 'post')
RECORD = (*ROLES, 'sha256', 'operator', 'kit', 'instrument', 'temperature_C',
          'rh_percent', 'begin', 'end', 'synthetic', 'g')
ANCHOR = [7, 20, 500]
SENTINEL = ANCHOR
CHECKS = ('ports', 'plug', 'channels', 'drive', 'azimuth', 'distance', 'noise', 'linearity')
RANDOM = secrets.SystemRandom()


def code(value):
    require(type(value) is str and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', value),
            'use a nonempty pseudonymous ID')
    return value


def under_private(path):
    root = Path('private')
    p = Path(path)
    require(not root.is_symlink() and not p.is_absolute() and p.is_file() and not p.is_symlink()
            and p.resolve().is_relative_to(root.resolve()) and '..' not in p.parts,
            'raw file must be inside private/')
    return p


def log_receipt(entry):
    keys(entry, ('file', 'sha256'))
    require(filehash(under_private(entry['file'])) == entry['sha256'], 'audit log changed')


def adjacent_noise(path):
    """SL1-P supplements the reference FFT with a check on BOTH neighboring bins."""
    with wave.open(str(path), 'rb') as handle:
        require(handle.getparams()[:4] == (2, 2, bench.RATE, 6 * bench.RATE), 'WAV format')
        samples = np.frombuffer(handle.readframes(6 * bench.RATE), '<i2')
    require(samples.size == 12 * bench.RATE, 'short WAV')
    periods = samples.reshape(6, bench.RATE, 2)[2:].astype(float) / 32768
    amplitudes = abs(np.fft.rfft(periods, axis=1)) * (2 / bench.RATE)
    tones = amplitudes[:, bench.HZ, :].mean(axis=0)
    for offset in (-1, 1):
        noise = np.sqrt(np.mean(amplitudes[:, bench.HZ + offset, :]**2, axis=0))
        require(np.all(tones > 10 * noise), 'adjacent-bin noise')


def measure(rec, used, geometry, *, rig=None, operator=None, after=None, before=None):
    keys(rec, RECORD)
    keys(rec['sha256'], ROLES)
    require(rec['synthetic'] is False, 'positive physical declaration required')
    require(rec['g'] == geometry, 'recorded geometry mismatch')
    for field in ('operator', 'instrument', 'kit'):
        code(rec[field])
    require(rig is None or rig == rec['instrument'], 'instrument mismatch')
    require(operator is None or operator == rec['operator'], 'operator mismatch')
    require(before is None or stamp(rec['end']) < stamp(before), 'late capture')
    fixtures = set(read('raw/synthetic/record.json')['sha256'].values())
    for role in ROLES:
        require(under_private(rec[role]).suffix.lower() == '.wav', 'need WAV')
        require(rec['sha256'][role] not in fixtures, 'digital fixture')
    curve = bench.audit(rec, used, after)
    for role in ROLES:
        adjacent_noise(rec[role])
    return curve


def screen(pilots, used, kits, before):
    keys(pilots, RIGS)
    template = read('public/hardware.json')['R1']
    results, rigs = {}, {}
    for rig in RIGS:
        item = pilots[rig]
        keys(item, ('anchor', 'rebuilds', 'checks', 'log'))
        keys(item['checks'], CHECKS)
        require(all(x is True for x in item['checks'].values()), 'failed control')
        log_receipt(item['log'])
        require(len(item['rebuilds']) == 10, 'ten pilot builds')
        records = [item['anchor'], *item['rebuilds']]
        rigs[rig] = records[0]['instrument']
        curves = []
        last = None
        for i, rec in enumerate(records):
            require(rec['kit'] not in kits, 'pilot kit reuse')
            kits.add(rec['kit'])
            curves.append(measure(rec, used, ANCHOR if i == 0 else template['probes']['p1'],
                                  rig=rigs[rig], operator=records[0]['operator'],
                                  after=last, before=before))
            last = rec['end']
        template['start']['y'] = curves[0]
        result = limits(template, 'p1', curves[1:], 1.)
        require(result['pass_screen'], f'pilot {rig} failed: {result}')
        results[rig] = result
    require(rigs['A'] != rigs['B'], 'commission two different instruments')
    return rigs, results


def inventory(stock, task, used):
    keys(stock, ('probes', 'targets'))
    keys(stock['targets'], task['targets'])
    require(len(stock['probes']) == len(task['probes']), 'five source kits')
    all_ids = list(stock['probes'])
    for kits in stock['targets'].values():
        require(type(kits) is list and len(kits) == RULE['replicates'] * len(RIGS),
                'ten kits per target')
        all_ids.extend(kits)
    for kit in all_ids:
        require(code(kit) not in used, 'kit reused across stages')
        used.add(kit)


def plan(root, intake):
    keys(intake, ('pilots', 'start', 'stock'))
    rec = intake['start']
    used, kits = set(), set()
    rigs, results = screen(intake['pilots'], used, kits, rec['begin'])
    require(rec['kit'] not in kits, 'commissioning kit reused')
    kits.add(rec['kit'])
    tasks = read('public/hardware.json')
    t = tasks['R1']
    inventory(intake['stock'], t, kits)
    t['start']['y'] = measure(rec, used, ANCHOR, rig=rigs['A'], before=now())
    details = dict(edition='SL1-P', pilots=intake['pilots'], rigs=rigs, screens=results,
                   stock=intake['stock'])
    result = rounds.choose(tasks, MODE, details, starts={'R1': rec})
    probes = sorted(set(result['choices']['R1'].values()))
    RANDOM.shuffle(probes)
    allocated = RANDOM.sample(intake['stock']['probes'], len(probes))
    details['allocation'] = [dict(probe=p, kit=kit, g=t['probes'][p])
                             for p, kit in zip(probes, allocated)]
    result['created'] = now()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(root / 'plan.json', result)
    write(root / 'probe-tickets.json', details['allocation'])
    return digest(result)


def verify_source(plan, probes, before, used, kits):
    keys(plan['tasks'], ['R1'])
    keys(plan['starts'], ['R1'])
    keys(probes, ['R1'])
    t, rec, meta = plan['tasks']['R1'], plan['starts']['R1'], plan['details']
    keys(meta, ('edition', 'pilots', 'rigs', 'screens', 'stock', 'allocation'))
    require(meta['edition'] == 'SL1-P', 'wrong physical edition')
    rigs, results = screen(meta['pilots'], used, kits, rec['begin'])
    require(rigs == meta['rigs'] and results == meta['screens'], 'pilot evidence changed')
    require(rec['kit'] not in kits, 'commissioning kit reused')
    kits.add(rec['kit'])
    inventory(meta['stock'], t, kits)
    require(measure(rec, used, ANCHOR, rig=rigs['A'], before=plan['created']) == t['start']['y'],
            'anchor changed')
    expected = set(plan['choices']['R1'].values())
    keys(probes['R1'], expected)
    allocated = set()
    last = plan['created']
    histories = {'R1': {}}
    for item in meta['allocation']:
        p, kit = item['probe'], item['kit']
        reading = probes['R1'][p]
        require(kit in meta['stock']['probes'] and kit not in allocated and kit == reading['kit']
                and p not in histories['R1'] and item['g'] == t['probes'][p], 'source allocation')
        allocated.add(kit)
        y = measure(reading, used, t['probes'][p], rig=rigs['A'], operator=rec['operator'],
                    after=last, before=before)
        histories['R1'][p] = dict(id=p, g=t['probes'][p], y=y)
        last = reading['end']
    keys(histories['R1'], expected)
    return histories


def schedule(plan):
    rows = bench.schedule(plan)
    pools = {k: RANDOM.sample(ids, len(ids)) for k, ids in plan['details']['stock']['targets'].items()}
    for row in rows:
        row['kit'] = pools[row['target']].pop()
    tickets(plan, rows)
    return rows


def tickets(plan, rows):
    """Validate each complete block before stripping the custodian-only mapping."""
    t = plan['tasks']['R1']
    expected = set(itertools.product(RIGS, t['targets']))
    require(len(rows) == RULE['replicates'] * len(expected), 'incomplete schedule')
    seen, kits = set(), set()
    redacted = []
    for block in range(RULE['replicates']):
        group = rows[block * len(expected):(block + 1) * len(expected)]
        require({(r['rig'], r['target']) for r in group} == expected, 'incomplete block')
        for r in group:
            require(r['block'] == block + 1 and r['case'] == 'R1'
                    and r['g'] == t['targets'][r['target']], 'schedule geometry')
            require(code(r['ticket']) not in seen and r['kit'] not in kits
                    and r['kit'] in plan['details']['stock']['targets'][r['target']], 'ticket or stock')
            seen.add(r['ticket'])
            kits.add(r['kit'])
            redacted.append({k: r[k] for k in ('block', 'ticket', 'kit', 'rig', 'g')})
    return redacted


def freeze(root, expected, probes):
    p = read(root / 'plan.json')
    rounds.check_plan(p, expected, MODE)
    histories = verify_source(p, probes, now(), set(), set())
    order = schedule(p)
    lock = rounds.seal(p, expected, histories, captures=probes, schedule=order)
    write(root / 'order.json', order)
    return rounds.publish(root, lock)


def issue(root, expected):
    lock = rounds.check(root, expected, MODE)
    rows = read(root / 'order.json')
    require(digest(rows) == lock['schedule_sha256'], 'schedule commitment')
    instructions = tickets(lock['plan'], rows)
    dispatched = dict(created=now(), lock=expected, tickets_sha256=digest(instructions))
    require(stamp(dispatched['created']) > stamp(read(root / 'receipt.json')['created']), 'early issue')
    write(root / 'dispatch.json', dispatched)
    write(root / 'tickets.json', instructions)
    return digest(dispatched)


def verify_drift(y0, y1):
    shift = rms(np.asarray(y1) - y0)
    pole = abs(fit(bench.HZ, y1)[0] / fit(bench.HZ, y0)[0] - 1)
    require(shift <= .5 and pole <= .01, 'sentinel drift')
    return dict(rms_db=shift, fractional_pole_shift=pole)


def verify_targets(lock, delivery, rows, dispatch, receipt, before):
    p = lock['plan']
    keys(delivery, ('records', 'sentinels', 'log', 'no_unresolved_failures'))
    require(delivery['no_unresolved_failures'] is True, 'QC failure')
    log_receipt(delivery['log'])
    require(digest(rows) == lock['schedule_sha256'] and dispatch['lock'] == digest(lock)
            and stamp(dispatch['created']) > stamp(receipt['created'])
            and digest(tickets(p, rows)) == dispatch['tickets_sha256'], 'release evidence')
    used, kits = set(), set()
    histories = verify_source(p, lock['captures'], lock['created'], used, kits)
    for probe, h in histories['R1'].items():
        require(h == lock['cases']['R1'][probe]['history'], 'probe changed')
    records = delivery['records']
    keys(records, [r['ticket'] for r in rows])
    other = code(records[rows[0]['ticket']]['operator'])
    require(other != p['starts']['R1']['operator'], 'need a second operator')
    rigs = p['details']['rigs']
    sentinel_ids, baseline = {}, {}
    last = dispatch['created']
    drift = {}
    blocks = [str(i + 1) for i in range(RULE['replicates'])]
    keys(delivery['sentinels'], blocks)
    for block in blocks:
        refs = delivery['sentinels'][block]
        keys(refs, ('before', 'after'))
        pair = {}
        drift[block] = {}
        for phase in ('before', 'after'):
            keys(refs[phase], RIGS)
            if phase == 'after':
                for row in rows:
                    if str(row['block']) != block:
                        continue
                    rec = records[row['ticket']]
                    require(rec['kit'] == row['kit'], 'stock substitution')
                    measure(rec, used, row['g'], rig=rigs[row['rig']], operator=other,
                            after=last, before=before)
                    last = rec['end']
            for rig in RIGS:
                rec = refs[phase][rig]
                if rig not in sentinel_ids:
                    require(rec['kit'] not in kits, 'sentinel kit reused')
                    sentinel_ids[rig] = rec['kit']
                    kits.add(rec['kit'])
                require(rec['kit'] == sentinel_ids[rig], 'changed sentinel')
                y = measure(rec, used, SENTINEL, rig=rigs[rig], operator=other,
                            after=last, before=before)
                last = rec['end']
                if phase == 'before':
                    pair[rig] = y
                    baseline.setdefault(rig, y)
                    verify_drift(baseline[rig], y)
                else:
                    drift[block][rig] = verify_drift(pair[rig], y)
                    verify_drift(baseline[rig], y)
    return drift


def evaluate(root, expected, dispatch_hash, delivery, finished):
    lock = rounds.check(root, expected, MODE)
    rows = read(root / 'order.json')
    dispatch = read(root / 'dispatch.json')
    require(digest(dispatch) == dispatch_hash, 'dispatch commitment mismatch')
    receipt = read(root / 'receipt.json')
    require(digest(read(root / 'tickets.json')) == dispatch['tickets_sha256'], 'changed ticket deck')
    drift = verify_targets(lock, delivery, rows, dispatch, receipt, finished)
    truth = dict(mode=MODE, created=finished, lock=expected, schedule=rows,
                 records=delivery['records'], dispatch=dispatch, receipt=receipt,
                 sentinels=delivery['sentinels'], log=delivery['log'], drift=drift,
                 no_unresolved_failures=delivery['no_unresolved_failures'],
                 delivery_sha256=digest(delivery))
    truth['cases'] = bench.physical_cases(lock, rows, delivery['records'], finished)
    result = score(lock, truth, expected)
    result['track'] = 'second operator, A same apparatus and B replacement apparatus'
    return truth, result


def collect(root, expected, dispatch_hash, delivery):
    # Fail closed after the first submitted delivery, including an interrupted run.
    require(digest(read(root / 'lock.json')) == expected, 'forecast commitment mismatch')
    require(digest(read(root / 'dispatch.json')) == dispatch_hash, 'dispatch commitment mismatch')
    attempt = dict(lock=expected, dispatch=dispatch_hash, delivery=digest(delivery), created=now())
    write(root / 'attempt.json', attempt)
    try:
        truth, result = evaluate(root, expected, dispatch_hash, delivery, attempt['created'])
    except Exception as error:
        write(root / 'failure.json', dict(attempt=digest(attempt), recorded=now(),
                                          reason=str(error)))
        raise
    write(root / 'truth.json', truth)
    write(root / 'scores.json', result)
    return digest(result)


def audit(root, expected, dispatch_hash, score_hash):
    require(not (root / 'failure.json').exists(), 'failed round')
    sealed = read(root / 'truth.json')
    delivery = dict(records=sealed['records'], sentinels=sealed['sentinels'],
                    log=sealed['log'], no_unresolved_failures=sealed['no_unresolved_failures'])
    require(read(root / 'attempt.json') == dict(lock=expected, dispatch=dispatch_hash,
            delivery=digest(delivery), created=sealed['created']), 'attempt or dispatch commitment')
    truth, result = evaluate(root, expected, dispatch_hash, delivery, sealed['created'])
    require(truth == sealed and result == read(root / 'scores.json') and
            digest(result) == score_hash, 'post-capture evidence changed')
    return score_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for name in ('plan', 'freeze', 'issue', 'collect', 'audit'):
        sub = actions.add_parser(name)
        sub.add_argument('name', help='round name under private/')
        if name != 'plan':
            sub.add_argument('expected', help='plan hash for freeze, otherwise forecast hash')
        if name in ('collect', 'audit'):
            sub.add_argument('dispatch', help='independently held ticket dispatch hash')
        if name in ('plan', 'freeze', 'collect'):
            sub.add_argument('manifest')
        if name == 'audit':
            sub.add_argument('scores', help='independently held score hash')
    args = parser.parse_args()
    root = rounds.directory(args.name)
    if args.action == 'plan':
        value = plan(root, read(under_private(args.manifest)))
    elif args.action == 'freeze':
        value = freeze(root, args.expected, read(under_private(args.manifest)))
    elif args.action == 'issue':
        value = issue(root, args.expected)
    elif args.action == 'collect':
        value = collect(root, args.expected, args.dispatch, read(under_private(args.manifest)))
    else:
        value = audit(root, args.expected, args.dispatch, args.scores)
    print(args.action, value)


if __name__ == '__main__':
    main()
