"""Run with the science interpreter. No VASP installation required."""
import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np
from ase.io.cube import read_cube
from ase.io.xsf import read_xsf
from ase.units import Bohr
from p4vasp.density_export import convert, read_grid


class Grid(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = np.arange(24.).reshape((2, 3, 4), order='F')
        self.ab = self.sample('CHGCAR_AB', self.data)

    def sample(self, name, *blocks, atoms='Li O', xyz='0 0 0\n0.5 0.5 0.5'):
        counts = '1 ' * len(atoms.split())
        text = f'test\n1\n2 0 0\n0.5 3 0\n0 0 4\n{atoms}\n{counts}\nDirect\n{xyz}\n\n'
        for block in blocks:
            text += ' '.join(map(str, block.shape)) + '\n'
            text += ' '.join(str(x) for x in block.ravel(order='F')) + '\n'
            if name.startswith('CHGCAR'):
                text += 'augmentation occupancies   1  2\n 1.0 2.0\n'
        path = self.root/name
        path.write_text(text)
        return path

    def test_spin(self):
        p = self.sample('CHGCAR', self.data, self.data*.25)
        for name, factor in [('total', 1), ('magnetization', .25), ('up', .625), ('down', .375)]:
            _, data = read_grid(p, 'chgcar', name)
            np.testing.assert_allclose(data, self.data*factor/24)
        p = self.sample('CHGCAR', *[self.data]*4)
        with self.assertRaisesRegex(ValueError, 'collinear'):
            read_grid(p, 'chgcar', 'up')

    def test_formats(self):
        for suffix in ('cube', 'xsf', 'h5', 'npz'):
            out = self.root/('test.' + suffix)
            convert([self.ab], out)
            if suffix == 'cube':
                with out.open() as f:
                    cube = read_cube(f, read_data=True)
                    np.testing.assert_allclose(cube['data']/Bohr**3, self.data/24, atol=1e-6)
                    np.testing.assert_allclose(cube['atoms'].cell.volume, 24, atol=1e-4)
            elif suffix == 'xsf':
                with out.open() as f:
                    data, origin, spans, atoms = read_xsf(f, read_data=True)
                    np.testing.assert_allclose(data, np.pad(self.data/24, ((0,1),)*3, 'wrap'), atol=1e-6)
                    np.testing.assert_allclose(spans, atoms.cell)
            else:
                with (h5py.File(out) if suffix == 'h5' else np.load(out)) as archive:
                    np.testing.assert_allclose(archive['density'][:], self.data/24)
                    np.testing.assert_array_equal(archive['atomic_numbers'][:], [3, 8])

    def test_small_values_and_type_guard(self):
        p = self.sample('CHGCAR_weak', self.data*1e-11)
        out = self.root/'weak.xsf'
        with self.assertRaises(ValueError):
            convert([p], out, kind='locpot')
        convert([p], out)
        with out.open() as f:
            data, *_ = read_xsf(f, read_data=True)
            np.testing.assert_allclose(data[:-1, :-1, :-1], self.data*1e-11/24, atol=1e-24)

    def test_units(self):
        for name, key in [('ELFCAR','elf'), ('LOCPOT','potential'), ('PARCHG.0001','density')]:
            p = self.sample(name, self.data)
            out = self.root/(name + '.npz')
            convert([p], out)
            with np.load(out) as archive:
                np.testing.assert_allclose(archive[key], self.data/(24 if key == 'density' else 1))

    def test_difference(self):
        a = self.sample('CHGCAR_A', self.data*.4, atoms='Li', xyz='1 0 0')
        b = self.sample('CHGCAR_B', self.data*.5, atoms='O', xyz='.5 .5 .5')
        out = self.root/'delta.npz'
        convert([self.ab, a, b], out)
        with np.load(out) as archive:
            np.testing.assert_allclose(archive['density'], self.data*.1/24)
        for change in ('.4 .5 .5', '0 0 0'):
            bad = self.sample('CHGCAR_C', self.data, atoms='O', xyz=change)
            with self.assertRaisesRegex(ValueError, 'atom mismatch'):
                convert([self.ab, a, bad], out, force=True)
        for bad in (self.sample('CHGCAR_D', self.data[:1]), self.sample('CHGCAR_E', self.data)):
            if bad.name.endswith('E'):
                bad.write_text(bad.read_text().replace('2 0 0','3 0 0'))
            with self.assertRaisesRegex(ValueError, 'Cell or FFT'):
                convert([self.ab, a, bad], out, force=True)

    def test_safety(self):
        out = self.root/'test.npz'
        out.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            convert([self.ab], out)
        with self.assertRaises(ValueError):
            convert([out], out, force=True)
        self.ab.write_text(self.ab.read_text().split('10.0')[0])
        with self.assertRaises(ValueError):
            convert([self.ab], out, force=True)
        self.assertEqual(out.read_bytes(), b'keep')
