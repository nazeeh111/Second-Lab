"""Verify the retired SL1 demonstration without reading ANY captured target file."""
from pathlib import Path
import argparse
import math

from evaluator import ARMS, RIGS, RULE, digest, filehash, read, require, score, validate, write

# Public test vectors. Never accept a replacement receipt beside a modified lock.
SL1 = 'e053eca4e59b918ae87e95485e1f05465726c0ec32c7fa11b070d80773b66feb'
PRACTICE = '3b2f95995b7869ce61070393f5b6a974947ad03aae1e532ff48ef9003415a6be'
REVEALED = '2026-12-12T01:29:20.707287+00:00'


def committed():
    """Only material known at the reference forecast time may enter here."""
    root = Path('release')
    lock = read(root / 'lock.json')
    require(digest(lock) == SL1, 'wrong SL1 forecast')
    validate(lock)
    plan = lock['plan']
    require(plan == read(root / 'plan.json'), 'plan mismatch')
    require(read(root / 'receipt.json') == dict(
        created=lock['created'], sha256=SL1, plan_sha256=digest(plan), mode='simulation'
    ), 'receipt mismatch')
    require(plan['tasks'] == read('public/tasks.json'), 'changed reference tasks')
    for path, expected in plan['sources'].items():
        require(filehash(path) == expected, f'changed source {path}')
    return lock


def practice(lock):
    """Reconstruct *only* the retired public synthetic exercise after validation."""
    require(digest(lock) == SL1, 'only the fixed reference can be regenerated')
    import reference as ref
    tasks = lock['plan']['tasks']
    require(ref.tasks() == tasks, 'reference anchor mismatch')
    for c, probes in lock['cases'].items():
        for p, row in probes.items():
            obs = ref.obs(c, p, tasks[c]['probes'][p])
            require(row['history'] == dict(id=p, **obs), 'reference history mismatch')
    cases = {c: {rig: {k: [ref.obs(c, k, g, rig, i)['y'] for i in range(RULE['replicates'])]
                       for k, g in t['targets'].items()} for rig in RIGS}
             for c, t in tasks.items()}
    truth = dict(mode='simulation', created=REVEALED, lock=SL1, cases=cases)
    require(digest(truth) == PRACTICE, 'public practice outcomes changed')
    return truth


def compare(actual, expected):
    """Allow reduction roundoff only. Never tolerate differences in strings or counts."""
    if isinstance(expected, dict):
        require(actual.keys() == expected.keys(), 'score keys')
        for k in expected:
            compare(actual[k], expected[k])
    elif isinstance(expected, list):
        require(len(actual) == len(expected), 'score dimensions')
        for a, b in zip(actual, expected):
            compare(a, b)
    elif isinstance(expected, float):
        require(math.isclose(actual, expected, rel_tol=1e-11, abs_tol=1e-11), 'score drift')
    else:
        require(actual == expected, 'score identity')


def verify():
    lock = committed()
    result = score(lock, practice(lock), SL1)
    compare(result, read('release/scores.json'))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='new JSON score file')
    args = parser.parse_args()
    result = verify()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write(args.output, result)
    print(f"SL1 simulation verified  {result['lock']}")
    print('48 crossed scores, one probe per arm and case. Mean diagonal loss in nats')
    for arm in ARMS:
        rows = [r for r in result['rows'] if r['chooser'] == r['interpreter'] == arm]
        print(f"{arm:10s}  {sum(r['nll'] for r in rows) / len(rows):.3f}")


if __name__ == '__main__':
    main()
