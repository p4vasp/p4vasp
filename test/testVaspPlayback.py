"""Synthetic, completed VASP folder playback."""
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from p4vasp.Structure import Structure
from p4vasp.vasp_playback import trajectory


HEADER = 'Cu\n1\n4 0 0\n0 4 0\n0 0 4\nCu\n1\n'


def step(a):
    return f"""<calculation><structure><crystal><varray name="basis">
    <v>{a} 0 0</v><v>0 4 0</v><v>0 0 4</v></varray></crystal>
    <varray name="positions"><v>0.5 0 0</v></varray></structure></calculation>"""


class PlaybackTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.xdat = Path(tmp.name)/'XDATCAR'
        self.xml = Path(tmp.name)/'vasprun.xml'
        self.paths = {'XDATCAR': self.xdat, 'vasprun.xml': self.xml}
        self.template = Structure()
        self.template.read(StringIO(HEADER+'Cartesian\n2 0 0\n'))

    def test_variable_cell_xml_fallback_and_truncation(self):
        self.xdat.write_text(HEADER+'Direct configuration= 1\n0 0 0\n')
        for tail in ('</modeling>', '<calculation>'):
            self.xml.write_text('<modeling><structure name="initialpos"/>'+step(4)+step(6)+tail)
            frames = trajectory(self.paths, self.template)
            self.assertEqual([data[0][0][0] for _, data in frames], [2., 3.])
            self.assertEqual(frames[-1][1][1][0][0], 6.)

    def test_long_xdatcar(self):
        self.xdat.write_text(HEADER+''.join('Direct configuration= %d\n%.3f 0 0\n' %
                                            (i+1, i/1000) for i in range(501)))
        frames = trajectory(self.paths, self.template)
        self.assertEqual(len(frames), 300)
        self.assertEqual(frames[0][1][0][0][0], 0.)
        self.assertEqual(frames[-1][1][0][0][0], 2.)

    def test_missing_and_invalid(self):
        self.assertEqual(trajectory(self.paths, self.template), [])
        self.xdat.write_text(HEADER+'Direct configuration= 1\n0')
        self.xml.write_text('<modeling>'+step(4)+'</modeling>')
        self.assertEqual(trajectory(self.paths, self.template), [])
