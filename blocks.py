"""Export private paired block contrasts after the full raw-data audit."""
import csv
from pathlib import Path
import sys

import numpy as np

from custody import audit
from evaluator import ARMS, RIGS, RULE, metrics, read, require


def paired(lock, truth):
    for c, task in lock['plan']['tasks'].items():
        for i in range(RULE['replicates']):
            losses = {}
            for chooser, probe in lock['plan']['choices'][c].items():
                for model, pred in lock['cases'][c][probe]['responses'].items():
                    by_rig = {}
                    for rig in RIGS:
                        by_rig[rig] = float(np.mean([
                            metrics(truth['cases'][c][rig][k][i], **pred['curves'][rig][k])[0]
                            for k in task['targets']]))
                    losses[chooser, model] = by_rig
            baseline = losses['native', 'native']
            for (chooser, model), val in losses.items():
                yield dict(case=c, block=i + 1, chooser=chooser, interpreter=model,
                           A=val['A'], B=val['B'], transfer=val['B'] - val['A'],
                           mean_loss=(val['A'] + val['B']) / 2,
                           minus_native=float(np.mean([val[r] - baseline[r] for r in RIGS])))


if __name__ == '__main__':
    _, folder, expected, dispatch_hash, score_hash = sys.argv
    root = Path(folder)
    require(root.resolve().is_relative_to(Path('private').resolve()), 'use a private round')
    audit(root, expected, dispatch_hash, score_hash)
    rows = list(paired(read(root / 'lock.json'), read(root / 'truth.json')))
    require(len(rows) == len(ARMS)**2 * RULE['replicates'], 'missing pair')
    with (root / 'blocks.csv').open('x', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
