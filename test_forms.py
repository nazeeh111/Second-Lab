"""Tests of operator paperwork. No simulated record here is a measurement."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import custody
from evaluator import read, filehash
import forms


class Forms(unittest.TestCase):
    def test_blank(self):
        intake = forms.blank('intake')
        self.assertIsNone(intake['start']['synthetic'])
        self.assertFalse(any(intake['pilots']['A']['checks'].values()))
        self.assertEqual(len(intake['pilots']['B']['rebuilds']), 10)
        self.assertEqual(len(intake['stock']['targets']['wide']), 10)
        probes = forms.blank('probes', [dict(probe='p1', kit='Kit01', g=[7,4,500])])
        self.assertEqual(probes['R1']['p1']['kit'], 'Kit01')
        self.assertIsNone(probes['R1']['p1']['cell'])
        with self.assertRaisesRegex(ValueError, 'physical provenance'):
            forms.hashes(probes)

    def test_tickets(self):
        tasks = read('public/hardware.json')
        stock = forms.blank('intake')['stock']
        for t in stock['targets']:
            stock['targets'][t] = [f'{t}{i}' for i in range(10)]
        p = dict(tasks=tasks, details=dict(stock=stock))
        tickets = custody.tickets(p, custody.schedule(p))
        obj = forms.blank('delivery', tickets)
        self.assertEqual(len(obj['records']), 40)
        self.assertEqual(len(obj['sentinels']), 5)
        self.assertIsNone(obj['no_unresolved_failures'])
        self.assertTrue(all(obj['records'][t['ticket']]['kit']==t['kit'] for t in tickets))
        bad = deepcopy(tickets)
        bad[1]['kit'] = bad[0]['kit']
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            forms.blank('delivery', bad)
        with self.assertRaises(ValueError):
            forms.blank('delivery', custody.schedule(p))

    def test_hashes(self):
        Path('private').mkdir(mode=0o700,exist_ok=True)
        with tempfile.TemporaryDirectory(dir='private', ignore_cleanup_errors=True) as d:
            p = Path(d).resolve().relative_to(Path.cwd().resolve()) / 'log.txt'
            p.write_text('mock signed calibration log')
            item = dict(file=str(p),sha256=None)
            self.assertEqual(forms.hashes([item]), 1)
            self.assertEqual(item['sha256'], filehash(p))
            p.write_text('changed')
            with self.assertRaisesRegex(ValueError, 'log changed'):
                forms.hashes([item])
            with self.assertRaisesRegex(ValueError, 'private'):
                forms.hashes(dict(file='README.md', sha256=None))


if __name__ == '__main__':
    unittest.main()
