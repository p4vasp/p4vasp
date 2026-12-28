"""Analytic plane waves, with no VASP binaries or proprietary data."""
import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np
from ase.io.cube import read_cube
from ase.units import Bohr
from p4vasp.wavecar import export, state, sample


def fixture(root, tag=45200, mode='standard'):
    # Cell length 4 Å gives the first shell energy 9.40 eV.
    # 11 eV includes the origin and six axial G vectors at Gamma.
    # At (1/4,0,0) +x falls outside, while -x, ±y, ±z remain.
    (root/'POSCAR').write_text('Li\n1\n4 0 0\n0 4 0\n0 0 4\nLi\n1\nDirect\n0 0 0\n')
    path = root/'WAVECAR'
    spins = nk = 2 if mode == 'standard' else 1
    with path.open('wb') as f:
        def put(values, dtype='<f8'):
            f.write(np.array(values, dtype=dtype).tobytes().ljust(256, b'\0'))
        put([256, spins, tag])
        put([nk, 2, 11, 4, 0, 0, 0, 4, 0, 0, 0, 4, 0])
        for s in range(spins):
            for k in range(nk):
                n = {'standard': 7-k, 'gamma': 4, 'spinor': 14}[mode]
                put([n, k/4, 0, 0, -1, 0, 1, 2, 0, .25])
                for band in range(2):
                    c = np.zeros(n, complex)
                    if mode == 'spinor':
                        c[0], c[7] = .3, .4j
                    elif mode == 'gamma':
                        c[1] = 1
                    else:
                        c[band] = (1j if s else 1)
                    put(c, '<c16' if tag in (45210,53310) else '<c8')
    return path


class Waves(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_non_gamma_bloch_phase(self):
        for tag in (45200,45210,53300,53310):
            p = fixture(self.root, tag)
            state_args = state(p, 2, 2, 2)
            real = sample(*state_args, 'real')
            imag = sample(*state_args, 'imag')
            expected = 1j*np.exp(-.75*2j*np.pi*np.arange(5)/5)/8
            np.testing.assert_allclose((real+1j*imag)[:,0,0], expected, atol=1e-14)
            np.testing.assert_allclose(sample(*state_args,'density'), 1/64)
            with self.assertRaisesRegex(ValueError, 'periodic'):
                export(p, self.root/'nonperiodic.xsf', 2, 2, part='real')

    def test_gamma(self):
        p = fixture(self.root, mode='gamma')
        for axis in ('x','z'):
            args = state(p, 1, gamma_half=axis)
            expected = np.sqrt(2)*np.cos(2*np.pi*np.arange(5)/5)/8
            np.testing.assert_allclose(sample(*args,'real')[:,0,0], expected)
            np.testing.assert_allclose(sample(*args,'imag'), 0, atol=1e-14)

    def test_spinors_preserve_norm(self):
        args = state(fixture(self.root, mode='spinor'), 1)
        np.testing.assert_allclose(sample(*args,'density'), .25/64)
        np.testing.assert_allclose(sample(*args,'imag',2), .4/8)
        np.testing.assert_allclose(sample(*args,'density',1), .09/64)
        with self.assertRaisesRegex(ValueError,'spinor'):
            sample(*args,'real')

    def test_formats(self):
        p = fixture(self.root)
        export(p, self.root/'a.npz', 1, part='real')
        with np.load(self.root/'a.npz') as d:
            np.testing.assert_allclose(d['amplitude'], 1/8)
            self.assertEqual(d['band'], 1)
        export(p, self.root/'d.h5', 2, 2)
        with h5py.File(self.root/'d.h5') as d:
            self.assertAlmostEqual(d['density'][:].mean()*64, 1)
            self.assertEqual(d.attrs['occupation'], .25)
            self.assertEqual(d.attrs['kpoint'], 2)
        export(p, self.root/'d.cube', 1)
        with (self.root/'d.cube').open() as stream:
            np.testing.assert_allclose(read_cube(stream, read_data=True)['data'], Bohr**3/64, rtol=1e-6)

    def test_selected_state_validation(self):
        p = fixture(self.root)
        ok = '2,2,2,2,2,2,0.25,0,0,2'
        state(p,2,2,2,expect_state=ok)
        for idx in range(10):
            fields = ok.split(',')
            fields[idx] = '9'
            with self.assertRaisesRegex(ValueError,'EIGENVAL'):
                state(p,2,2,2,expect_state=','.join(fields))

    def test_bad_input(self):
        p = fixture(self.root)
        for args in ((0,), (3,), (1,3), (1,1,3)):
            with self.assertRaises(ValueError):
                state(p,*args)
        pos = self.root/'POSCAR'
        pos.write_text(pos.read_text().replace('4 0 0','3 0 0'))
        with self.assertRaisesRegex(ValueError,'cell'):
            export(p, self.root/'bad.cube',1)
        p.write_bytes(p.read_bytes()[:-256])
        with self.assertRaisesRegex(ValueError,'Truncated'):
            state(p,1)
