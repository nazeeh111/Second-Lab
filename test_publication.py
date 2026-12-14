"""Check the released public simulation and reject altered paper exports."""
import csv
from copy import deepcopy
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import analysis
from evaluator import read
import verify


class Publication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = analysis.reference()
        cls.panels, cls.statistics = analysis.load()
        cls.report = read('blind/report.json')

    def check(self, folder):
        return verify.check_paper(folder, self.reference, self.panels, self.statistics, self.report)

    def test_released_records(self):
        self.assertEqual(self.check(Path('paper')), {
            'cells.csv': 48, 'curves.csv': 89, 'paired.csv': 32, 'revisions.csv': 24})
        with open('paper/paired.csv', newline='') as stream:
            for panel, row in zip(self.panels, csv.DictReader(stream), strict=True):
                # Independently reproduce the two plotted contrasts.
                matrix = panel['matrix']
                for field, chooser in [('xfactor_minus_native', 'native'),
                                       ('xfactor_minus_native_p3', 'physics')]:
                    x = matrix['xfactor' if chooser == 'native' else chooser]['xfactor']
                    self.assertAlmostEqual(float(row[field]), x - matrix[chooser]['native'], places=12)

    def test_changed_value_from_each_table(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'paper'
            shutil.copytree('paper', folder)
            for name, column, value in [('cells', 'nll', '50'),
                                        ('cells', 'cost', '1.0'),
                                        ('paired', 'xfactor_minus_native', '12'),
                                        ('curves', 'short_simulation_dB', '123'),
                                        ('curves', 'probe_physical_dB', 'nan'),
                                        ('revisions', 'revision', 'replacement')]:
                with self.subTest(table=name, column=column):
                    path = folder/(name + '.csv')
                    original = path.read_bytes()
                    with path.open(newline='') as stream:
                        rows = list(csv.reader(stream))
                    rows[1][rows[0].index(column)] = value
                    with path.open('w', newline='') as stream:
                        csv.writer(stream).writerows(rows)
                    changed = path.read_bytes()
                    with self.assertRaisesRegex(ValueError, f'{name}.csv row 2 / {column}'):
                        self.check(folder)
                    self.assertEqual(path.read_bytes(), changed)
                    path.write_bytes(original)

    def test_count_order_and_tolerance(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'pair.csv'
            def check(body):
                path.write_text(body)
                verify.check_csv(path, ['panel', 'metric'], [(0, .12), (1, .35)])
            check('panel,metric\n0,0.12\n1,0.3500000000001\n')
            for text in ['panel,metric\n0,0.12\n', 'panel,panel\n0,0.12\n1,0.35\n',
                         'panel,metric\n1,0.35\n0,0.12\n',
                         'panel,metric\n0,0.12\n1,0.35\n1,0.35\n',
                         'panel,metric\n0,0.12,\n1,0.35\n']:
                with self.subTest(text=text), self.assertRaises(ValueError):
                    check(text)

    def test_summary_counts_types_and_shape_follow_the_recomputed_values(self):
        expected = dict(reference=self.reference[0], sensitivity=self.statistics,
                        blind=self.report, source=read('paper/results.json')['source'])
        original = read('paper/results.json')
        verify.check_summary(original, expected)
        for value in (32.000000000001, 32.0, '32', False, None, {'value': 32}):
            bad = deepcopy(original)
            bad['sensitivity']['panels'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'sensitivity.panels'):
                verify.check_summary(bad, expected)
        for key, replacement in [('fresh_curves', 5120.0), ('matrix', []), ('effects', True)]:
            bad = deepcopy(original)
            bad['sensitivity'][key] = replacement
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f'sensitivity.{key}'):
                verify.check_summary(bad, expected)
        extra = deepcopy(original)
        extra['other'] = {}
        with self.assertRaisesRegex(ValueError, 'results.json.other'):
            verify.check_summary(extra, expected)
        near = deepcopy(original)
        near['reference']['gain'] += 1e-13
        verify.check_summary(near, expected)
        near['blind']['diagonal']['native']['nll'] += 1e-13
        with self.assertRaisesRegex(ValueError, 'blind.diagonal.native.nll'):
            verify.check_summary(near, expected)

    def test_trailer_must_be_present_and_match_the_tar(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'paper'
            shutil.copytree('paper', folder)
            path = folder/'source.tar.gz'
            original = path.read_bytes()
            for mutated in (original[:-8], original[:-1]+bytes([original[-1] ^ 1]),
                            original[:-8]+bytes([original[-8] ^ 1])+original[-7:]):
                path.write_bytes(mutated)
                with self.assertRaisesRegex(ValueError, 'source.tar.gz'):
                    verify.check_bundle(folder)
                self.assertEqual(path.read_bytes(), mutated)
            path.write_bytes(original)
            verify.check_bundle(folder)

    def test_stale_typesetting_or_source_package(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'paper'
            shutil.copytree('paper', folder)
            data = folder/'data.tex'
            original = data.read_bytes()
            data.write_bytes(original.replace(b'12.039', b'91.200'))
            with self.assertRaisesRegex(ValueError, 'data.tex differs'):
                self.check(folder)
            data.write_bytes(original)
            (folder/'main.tex').write_text('stale source')
            with self.assertRaisesRegex(ValueError, 'source archive differs at main.tex'):
                self.check(folder)
