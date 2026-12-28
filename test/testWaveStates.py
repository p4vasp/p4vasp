"""Offline state browsing, matched projections and portable state identity."""
import csv
import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from p4vasp import wave_states as ws

BANDS = """1 1 1 1
line
line
line
name
2 2 3

0 0 0 0.5
1 -2 1
2 -0.4 1
3 0.7 0

.5 0 0 0.5
1 -3 1
2 -0.1 1
3 1.3 0
"""


class Explorer(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.path = self.folder/'EIGENVAL'
        self.path.write_text(BANDS)

    def test_occupied_and_empty(self):
        spec = ws.load(self.path)
        self.assertIsNone(spec.ef)
        self.assertEqual(ws.edges(spec)[0], (-.1,.7))
        for action in ('vbm','homo'):
            self.assertEqual(ws.select(spec,action)[0], [spec.at(2,2,1)])
        for action in ('cbm','lumo'):
            self.assertEqual(ws.select(spec,action)[0], [spec.at(3,1,1)])
        with self.assertRaisesRegex(ValueError,'DOSCAR'):
            ws.select(spec,'near')
        self.path.write_text(BANDS.replace('-0.4 1','-0.1 1'))
        self.assertEqual(len(ws.select(ws.load(self.path),'vbm')[0]),2)

    def test_reference_window_and_labels(self):
        (self.folder/'OUTCAR').write_text('E-fermi : 3.2\nE-fermi : 0.3\n')
        self.assertEqual(ws.load(self.path).ef,.3)
        (self.folder/'DOSCAR').write_text('comment\n'*5+' 5 -3 10 0.2 1\n')
        (self.folder/'KPOINTS').write_text('bands\n2\nLine-mode\nReciprocal\n0 0 0 ! G\n.5 0 0 ! X\n')
        spec = ws.load(self.path)
        self.assertEqual(spec.labels, {1:'Γ',2:'X'})
        self.assertEqual(ws.load(self.path, .45).ef,.45)
        self.assertEqual(ws.select(spec,'near',-.3,.5)[0], [spec.at(3,1,1),spec.at(2,2,1)])
        with self.assertRaises(ValueError):
            ws.select(spec,'near',2,1)
        (self.folder/'KPOINTS').write_text('bands\n2\nLine-mode\nReciprocal\n0 0 0 ! G\n0 .5 0 ! Y\n')
        self.assertNotIn(2, ws.load(self.path).labels)

    def test_metal_and_invalid(self):
        for value in ('0.5','0'):
            self.path.write_text(BANDS.replace('-0.1 1','-0.1 '+value))
            with self.assertRaises(ValueError):
                ws.select(ws.load(self.path),'vbm')
        for invalid in (BANDS[:-10], BANDS.replace('0.7','nan'), BANDS.replace('2 -0.4','3 -0.4')):
            self.path.write_text(invalid)
            with self.assertRaises(ValueError):
                ws.load(self.path)

    def test_spin_and_gzip(self):
        path = self.folder/'EIGENVAL.gz'
        path.write_bytes(gzip.compress(b'1 1 1 2\na\nb\nc\nd\n2 1 2\n0 0 0 1\n1 -1 -2 1 1\n2 3 4 0 0\n'))
        spec = ws.load(path)
        self.assertEqual(ws.select(spec,'cbm',spin=2)[0][0].energy,4)
        self.assertEqual(ws.select(spec,'vbm',spin=1)[0][0].energy,-1)

    def test_projection(self):
        spec = ws.load(self.path)
        (self.folder/'POSCAR').write_text('title\n1\n1 0 0\n0 1 0\n0 0 1\nCu O\n1 1\n')
        lines = ['# of k-points: 2 # of bands: 3 # of ions: 2']
        for s in spec.states:
            if s.band == 1:
                lines.append(' k-point %d : %.8f 0.00000000 0.00000000 weight = .5' %
                             (s.kpoint,spec.points[s.kpoint-1][0]))
            lines += [f'band  {s.band} # energy {s.energy} # occ. {s.occupation}',
                      'ion s dxy x2-y2 tot', '1 0.1 0.3 0.2 0.6', '2 0.2 0 0 0.2','tot .3 .3 .2 .8']
        pro = self.folder/'PROCAR'
        pro.write_text('\n'.join(lines))
        rows,scores,_ = ws.select(spec,'cbm',element='Cu',orbital='d',minimum=60)
        self.assertAlmostEqual(scores[rows[0]],62.5)
        self.assertEqual(ws.select(spec,element='Cu',orbital='d',minimum=70)[0],[])
        pro.write_text(pro.read_text().replace('energy -2.0','energy -3.0'))
        with self.assertRaisesRegex(ValueError,'energy'):
            ws.select(spec,orbital='d')

    def test_cli_outputs(self):
        script, table = self.folder/'run.sh', self.folder/'states.csv'
        with patch('builtins.print'):
            self.assertEqual(ws.main(['cbm',str(self.path),'--csv',str(table),'--script',str(script)]),0)
            self.assertEqual(ws.main(['list',str(self.path),'--csv',str(table)]),1)
        with table.open(encoding='utf-8-sig') as stream:
            self.assertEqual(list(csv.reader(stream))[1][:3],['3','1','1'])
        self.assertIn('p4v wave WAVECAR --band 3 --kpoint 1 --spin 1',script.read_text())
        self.assertIn('--expect-state',script.read_text())
