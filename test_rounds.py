"""Exercise the prospective coordinator with synthetic and deliberately invalid inputs."""
from copy import deepcopy
import csv
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

import bench
import blocks
import custody
from evaluator import ARMS, RIGS, digest, filehash, read, score, write
import physics
import replay
import rounds
import trial


def temporary(parent):
    parent = Path(parent)
    if not parent.exists():
        parent.mkdir(mode=0o700)
    return tempfile.TemporaryDirectory(dir=parent, ignore_cleanup_errors=True)


class Contract(unittest.TestCase):
    def test_settings(self):
        task = read('public/hardware.json')['R1']
        geometry = dict(anchor=task['start']['g'], **task['probes'], **task['targets'])
        with open('hardware/settings.csv') as stream:
            records = list(csv.DictReader(stream))
        self.assertEqual({r['id'] for r in records}, set(geometry))
        for row in records:
            r, length, volume = geometry[row['id']]
            self.assertEqual(float(row['radius_mm']), r)
            self.assertEqual(float(row['bore_diameter_mm']), 2*r)
            self.assertEqual(float(row['plate_thickness_mm']), length)
            self.assertEqual(float(row['volume_mL']), volume)
            self.assertAlmostEqual(float(row['ideal_depth_mm']),
                                   1000*volume/(np.pi*40**2), places=2)
        self.assertAlmostEqual(physics.natural([7, 20, 500], 1.7),
                               343/(2*np.pi) * np.sqrt(np.pi*.007**2/(.0005*.0319)))

    def test_replay_does_not_read_holdouts(self):
        calls = []
        orig = Path.read_bytes
        def traced(p):
            calls.append(str(p))
            return orig(p)
        with patch.object(Path, 'read_bytes', traced):
            report = replay.verify()
        self.assertFalse(any(p.startswith(('private/', 'work/')) or 'outcomes' in p for p in calls))
        self.assertEqual(report['outcomes'], replay.PRACTICE)
        self.assertEqual(len(report['rows']), 48)

    def test_budget_and_visible_message(self):
        task = replay.committed()['plan']['tasks']['K']
        altered = deepcopy(task)
        altered['targets']['short'] = dict(g=[7, 8, 500], y=[0]*89)
        with self.assertRaises(ValueError):
            rounds.contract(altered)
        with self.assertRaises(ValueError):
            rounds.contract(dict(task, oracle='extra'))
        with self.assertRaises(ValueError):
            rounds.reviewed('design', 'choose', task, {'id': 'p1'})
        with self.assertRaises(ValueError):
            rounds.directory('../out')

    def test_exchange_and_blind_boundary(self):
        # Synthetic rehearsal with a *known test key*, never a benchmark run.
        with temporary('work') as d:
            root = Path(d) / 'round'
            source = digest('test source')
            choices, seen = [], []
            def watched(a, method, task, *history):
                self.assertFalse((root / 'entropy.json').exists())
                self.assertFalse((root / 'outcomes.json').exists())
                rounds.contract(task)
                if method == 'choose':
                    self.assertFalse(history)
                    choices.append((a, digest(task)))
                else:
                    self.assertEqual(len(choices), 16)
                    self.assertEqual(set(history[0]), {'id','y','g'})
                    seen.append((a, digest(task), digest(history)))
                return rounds.direct(a, method, task, *history)
            with patch.object(rounds, 'reviewed', watched):
                plan_hash = trial.register(root, source)
                with self.assertRaises(ValueError):
                    trial.freeze(root, '0'*64)
                expected = trial.freeze(root, plan_hash)
            self.assertEqual(len(seen), 32)
            for a in ARMS:
                self.assertEqual({t for arm,t in choices if arm == a}, {t for _,t in choices})
                self.assertEqual({(t,h) for arm,t,h in seen if arm == a}, {(t,h) for _,t,h in seen})
            self.assertFalse((root / 'entropy.json').exists())
            def mint(size):
                self.assertEqual(size, 32)
                self.assertEqual(read(root / 'receipt.json')['sha256'], expected)
                self.assertEqual(digest(read(root / 'lock.json')), expected)
                self.assertFalse((root / 'outcomes.json').exists())
                return digest('test future')
            with patch.object(trial.secrets, 'token_hex', side_effect=mint) as entropy:
                with self.assertRaises(ValueError):
                    trial.draw(root, 'f'*64)
                entropy.assert_not_called()
                draw_hash = trial.draw(root, expected)
                self.assertFalse((root / 'outcomes.json').exists())
                with self.assertRaises(ValueError):
                    trial.draw(root, expected)
                with self.assertRaisesRegex(ValueError, 'draw commitment'):
                    trial.open_round(root, expected, '0'*64)
                report_hash = trial.open_round(root, expected, draw_hash)
                with self.assertRaisesRegex(ValueError, 'round closed'):
                    trial.open_round(root, expected, draw_hash)
                entropy.assert_called_once()
            result = trial.audit(root, expected, draw_hash, report_hash)
            self.assertEqual(result, read(root / 'scores.json'))
            with self.assertRaisesRegex(ValueError, 'report commitment'):
                trial.audit(root, expected, draw_hash, 'a'*64)
            # A full second post-lock set, internally valid but externally uncommitted.
            swapped = Path(d) / 'swapped'
            swapped.mkdir()
            for name in ('source.json','plan.json','lock.json','receipt.json'):
                shutil.copyfile(root / name, swapped / name)
            with patch.object(trial.secrets, 'token_hex', return_value=digest('other')):
                changed = trial.draw(swapped, expected)
            alternate = trial.open_round(swapped, expected, changed)
            self.assertNotEqual(alternate, report_hash)
            with self.assertRaisesRegex(ValueError, 'draw commitment'):
                trial.audit(swapped, expected, draw_hash, report_hash)
            dest = Path(d) / 'view'
            dest.mkdir()
            for name in trial.PUBLIC:
                (dest / name).write_bytes((root / name).read_bytes())
                content = (dest / name).read_text()
                self.assertNotIn(digest('test future'), content)
                self.assertNotIn(source, content)
            valid = trial.public_check(dest, expected, draw_hash, report_hash)
            for key in ('coverage90', 'width90_db', 'rmse_db', 'matrix'):
                bad = deepcopy(valid)
                if key == 'matrix':
                    bad['matrix']['native']['design'] += .1
                else:
                    bad['diagonal']['native'][key] = -1.
                (dest / 'report.json').write_bytes(rounds.canonical(bad))
                with self.assertRaisesRegex(ValueError, 'impossible metric|tied rows'):
                    trial.public_check(dest, expected, draw_hash, digest(bad))
            (dest / 'report.json').write_bytes(rounds.canonical(valid))
            write(dest / 'leak.json', {'future': True})
            with self.assertRaisesRegex(ValueError, 'unexpected public'):
                trial.public_check(dest, expected, draw_hash, report_hash)
            truth = read(root / 'outcomes.json')
            truth['cases']['C01']['A']['wide'][0][1] += 1.
            (root / 'outcomes.json').write_bytes(rounds.canonical(truth))
            with self.assertRaisesRegex(ValueError, 'outcome replay'):
                trial.audit(root, expected, draw_hash, report_hash)

    def test_null_and_perturbation(self):
        g = [7, 8, 500]
        key = 'identical nuisance'
        template = trial.reading(key, 'null', 's', 't', g)
        diff = np.asarray(trial.reading(key, 'orifice', 's', 't', g)) - template
        self.assertGreater(physics.rms(diff), 4)
        for rig in RIGS:
            for geometry in (g, [7, 4, 500], [7, 20, 500], [9, 12, 500]):
                y = trial.reading(key, 'artifact', 's', 't', geometry, rig)
                y0 = trial.reading(key, 'artifact', 's', 't', geometry, rig, feature=False)
                delta = np.asarray(y)-y0
                expected = (rig == 'B') * 2 / (1 + ((bench.HZ - 290.)/17.)**2)
                np.testing.assert_allclose(delta, expected, atol=1.01e-5)

    def test_duplicate_and_nonfinite(self):
        with temporary('work') as d:
            for value in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}'):
                path = Path(d) / 'bad'
                path.write_text(value)
                with self.assertRaises(ValueError):
                    read(path)

    def test_paired_blocks(self):
        lock = replay.committed()
        truth = replay.practice(lock)
        data = list(blocks.paired(lock, truth))
        for r in score(lock, truth, replay.SL1)['rows']:
            z = [x for x in data if (r['case'],r['chooser'],r['interpreter']) ==
                 (x['case'],x['chooser'],x['interpreter'])]
            self.assertEqual(len(z), 5)
            self.assertAlmostEqual(np.mean([x['mean_loss'] for x in z]), r['nll'])
            self.assertAlmostEqual(np.mean([x['transfer'] for x in z]), r['transfer_nll'])


class Physical(unittest.TestCase):
    def test_two_sided_snr(self):
        with temporary('work') as d:
            for offset in (0, -1, 1):
                path = Path(d, f'snr{offset}.wav')
                spectrum = np.zeros(bench.RATE//2+1, complex)
                spectrum[bench.HZ] = .002
                if offset:
                    spectrum[80+offset] = .001
                samples = np.fft.irfft(spectrum) * (bench.RATE / 2)
                pcm = np.round(np.tile(samples[:,None], (6,2))*32768).astype('<i2')
                with wave.open(str(path), 'wb') as w:
                    w.setparams((2, 2, bench.RATE, 0, 'NONE', ''))
                    w.writeframes(pcm.tobytes())
                if offset:
                    with self.assertRaisesRegex(ValueError, 'adjacent-bin'):
                        custody.adjacent_noise(path)
                else:
                    custody.adjacent_noise(path)

    def test_sentinel(self):
        y = physics.response(bench.HZ, 170, 9)
        custody.verify_drift(y, y + .25)
        with self.assertRaisesRegex(ValueError, 'drift'):
            custody.verify_drift(y, y + .51)
        with self.assertRaisesRegex(ValueError, 'drift'):
            custody.verify_drift(y, physics.response(bench.HZ, 172, 9))

    def test_reject_audio_substitution(self):
        r = dict(read('raw/synthetic/record.json'), g=custody.ANCHOR)
        with self.assertRaisesRegex(ValueError, 'positive physical'):
            custody.measure(r, set(), custody.ANCHOR)
        with self.assertRaisesRegex(ValueError, 'inside private'):
            custody.measure(dict(r, synthetic=False), set(), custody.ANCHOR)

    def test_custody_path(self):
        # The FFT is tested against real PCM files separately in test_lab.py.
        # Here stub spectra exercise the complete stock, time, drift and scoring flow.
        with temporary('private') as d:
            self.base = Path(d).resolve().relative_to(Path.cwd().resolve())
            self.clock = datetime(2000, 1, 1, tzinfo=timezone.utc)
            self.spectra = {}
            with patch.object(custody, 'now', self.tick), patch.object(rounds, 'now', self.tick), \
                 patch.object(bench, 'transfer', self.spectra.__getitem__), \
                 patch.object(custody, 'adjacent_noise'):
                self.rehearsal()

    def tick(self):
        self.clock += timedelta(minutes=1)
        return self.clock.isoformat()

    def shot(self, kit, rig, g, who='O1'):
        rec = dict(g=g, kit=kit, operator=who, instrument=rig, temperature_C=20,
                   rh_percent=45, begin=self.tick(), end=self.tick(), sha256={}, synthetic=False)
        for role in custody.ROLES:
            path = self.base / f'test-{len(self.spectra)}.wav'
            path.write_bytes(f'dummy signal {len(self.spectra)}'.encode())
            rec[role] = str(path)
            rec['sha256'][role] = filehash(path)
            y = physics.response(bench.HZ, physics.natural(g, 1.7), 9.)
            self.spectra[str(path)] = y if role == 'cell' else np.zeros_like(y)
        return rec

    def rehearsal(self):
        root = self.base / 'round'
        log = self.base / 'test-log'
        log.write_text('test only')
        evidence = dict(file=str(log), sha256=filehash(log))
        g = custody.ANCHOR
        t = read('public/hardware.json')['R1']
        pilots = {r: dict(anchor=self.shot('pilot'+r, r, g),
                          rebuilds=[self.shot(f'pilot{r}{i}', r, t['probes']['p1'])
                                    for i in range(10)],
                          log=evidence, checks=dict.fromkeys(custody.CHECKS, True)) for r in RIGS}
        stock = dict(probes=[f'p{i}' for i in range(5)],
                     targets={k:[f'{k}{i}' for i in range(10)] for k in t['targets']})
        intake = dict(pilots=pilots, stock=stock, start=self.shot('start','A',g))
        pilots['B']['checks']['plug'] = False
        with self.assertRaisesRegex(ValueError, 'failed control'):
            custody.plan(root, intake)
        pilots['B']['checks']['plug'] = True
        plan_hash = custody.plan(root, intake)
        probes = {'R1': {row['probe']: self.shot(row['kit'], 'A', row['g'])
                         for row in read(root / 'probe-tickets.json')}}
        expected = custody.freeze(root, plan_hash, probes)
        self.assertFalse((root / 'tickets.json').exists())
        with self.assertRaisesRegex(ValueError, 'commitment'):
            custody.issue(root, plan_hash)
        dispatched = custody.issue(root, expected)
        deck = read(root / 'tickets.json')
        self.assertEqual(len({r['kit'] for r in deck}), 40)
        self.assertTrue(all(set(r) == {'g','kit','block','ticket','rig'} for r in deck))
        order = read(root / 'order.json')
        with self.assertRaisesRegex(ValueError, 'incomplete block'):
            custody.tickets(read(root / 'plan.json'), [order[1], *order[1:]])
        def sentinel():
            return {r:self.shot('sentinel'+r, r, g, 'O2') for r in RIGS}
        sentinels, records = {}, {}
        for block in range(1, 6):
            before = sentinel()
            for row in deck:
                if row['block'] == block:
                    records[row['ticket']] = self.shot(row['kit'], row['rig'], row['g'], 'O2')
            sentinels[str(block)] = dict(before=before, after=sentinel())
        data = dict(sentinels=sentinels, records=records, log=evidence, no_unresolved_failures=True)
        with self.assertRaisesRegex(ValueError, 'dispatch commitment'):
            custody.collect(root, expected, '0'*64, data)
        first = records[deck[0]['ticket']]
        for field, val, reason in [('kit','other','substitution'), ('operator','O1','second operator'),
                                   ('g',g,'geometry'), ('synthetic',True,'positive physical')]:
            original, first[field] = first[field], val
            with self.assertRaisesRegex(ValueError, reason):
                custody.evaluate(root, expected, dispatched, data, self.tick())
            first[field] = original
        last = sentinels['5']['after']['B']['cell']
        failed = self.base / 'deliberate-failure'
        shutil.copytree(root, failed)
        self.spectra[last] += .6
        with self.assertRaisesRegex(ValueError, 'drift'):
            custody.collect(failed, expected, dispatched, data)
        self.spectra[last] -= .6
        with self.assertRaises(FileExistsError):
            custody.collect(failed, expected, dispatched, data)
        self.assertIn('drift', read(failed / 'failure.json')['reason'])
        self.assertFalse((failed / 'scores.json').exists())
        scored = custody.collect(root, expected, dispatched, data)
        self.assertEqual(custody.audit(root, expected, dispatched, scored), scored)
        with self.assertRaisesRegex(ValueError, 'dispatch commitment'):
            custody.audit(root, expected, '0'*64, scored)
        with self.assertRaises(FileExistsError):
            custody.issue(root, expected)
        log.write_text('changed')
        with self.assertRaisesRegex(ValueError, 'log changed'):
            custody.audit(root, expected, dispatched, scored)


if __name__ == '__main__':
    unittest.main(verbosity=2)
