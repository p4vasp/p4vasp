"""Optional POTCAR export regression; synthetic inputs/potentials, no desktop dialogs."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.model_poscar import generate_model_inputs
from p4vasp.single_atom_inputs import input_contents as atom_inputs
from p4vasp.gas_phase_inputs import Molecule, input_contents as gas_inputs
from testPotcar import fake


class OptionalPotcarTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        root = Path(__file__).resolve().parents[1]
        self.config = json.loads((root/'data/resources/potcar.json').read_text())
        self.page = SimpleNamespace(directory=self.root, status=Gtk.Label())
        library = patch('p4vasp.potcar.library_root', return_value=self.root/'libraries')
        library.start(); self.addCleanup(library.stop)
        self.atom = atom_inputs('H')
        molecule = Molecule(None, 'Water', ('O', 'H', 'H'), ((0, 0, 0), (.76, 0, .5), (-.76, 0, .5)))
        self.gas = gas_inputs(molecule, '0', '1', (14, 14, 14))

    def export(self, files, name='out'):
        folder = self.root/name; folder.mkdir(exist_ok=True)
        self.page.poscar_path = None
        with patch('p4vasp.potcar.settings', return_value=self.config), \
             patch('p4vasp.gtk3.model_poscar.choose_output_folder', return_value=folder):
            self.assertTrue(generate_model_inputs(self.page, None, 'Generate inputs', files))
        for key in ('INCAR', 'POSCAR', 'KPOINTS'):
            self.assertEqual((folder/key).read_text(), files[key])
        return folder

    def test_unset_library_atom_and_molecule(self):
        for name, files in (('atom', self.atom), ('gas', self.gas)):
            with self.subTest(name=name), patch('p4vasp.potcar.prepare_for_poscar_text') as prepare:
                folder = self.export(files, name)
                prepare.assert_not_called()
            self.assertFalse((folder/'POTCAR').exists())
            self.assertIn('POTCAR not generated', self.page.status.get_text())

    def test_unavailable_saved_path_does_not_abort(self):
        self.config['library'] = str(self.root/'not-installed')
        for name, files in (('atom', self.atom), ('gas', self.gas)):
            folder = self.export(files, name)
            self.assertFalse((folder/'POTCAR').exists())
            self.assertIn('Library not found', self.page.status.get_text())

    def test_incomplete_library_preserves_existing_potcar(self):
        library = self.root/'library'; fake(library, 'H')
        self.config['library'] = str(library)
        folder = self.root/'out'; folder.mkdir()
        (folder/'POTCAR').write_bytes(b'keep existing POTCAR')
        self.export(self.gas)
        self.assertEqual((folder/'POTCAR').read_bytes(), b'keep existing POTCAR')
        self.assertIn('POTCAR not generated', self.page.status.get_text())
        self.assertIn('Existing POTCAR was left unchanged', self.page.status.get_text())

    def test_valid_library_still_generates_exact_bytes(self):
        library = self.root/'library'; fake(library, 'H'); fake(library, 'O')
        self.config['library'] = str(library)
        folder = self.export(self.gas)
        self.assertEqual((folder/'POTCAR').read_bytes(), b''.join(
            (library/symbol/'POTCAR').read_bytes() for symbol in self.gas['POSCAR'].splitlines()[5].split()))
        self.assertNotIn('POTCAR not generated', self.page.status.get_text())

    def test_bad_optional_config_and_charged_template(self):
        folder = self.root/'charged'; folder.mkdir()
        files = atom_inputs('H', settings={'charge': -1})
        with patch('p4vasp.potcar.settings', side_effect=ValueError('Invalid library configuration')), \
             patch('p4vasp.gtk3.model_poscar.choose_output_folder', return_value=folder):
            self.assertTrue(generate_model_inputs(self.page, None, 'Generate inputs', files))
        self.assertIn('SET_AFTER_POTCAR', (folder/'INCAR').read_text())
        self.assertIn('Fill NELECT', self.page.status.get_text())
        self.assertIn('Invalid library configuration', self.page.status.get_text())

    def test_saved_geometry_reused_and_real_validation_still_blocks(self):
        saved = self.root/'saved.vasp'; saved.write_text(self.atom['POSCAR'])
        self.page.poscar_path = saved
        stamp = saved.stat().st_mtime_ns
        with patch('p4vasp.potcar.settings', return_value=self.config), \
             patch('p4vasp.gtk3.model_poscar.choose_output_folder') as chooser:
            self.assertTrue(generate_model_inputs(self.page, None, 'Generate inputs', self.atom))
            chooser.assert_not_called()
        self.assertEqual(saved.stat().st_mtime_ns, stamp)
        self.assertTrue((self.root/'INCAR').is_file())
        with patch('p4vasp.potcar.settings', return_value=self.config), \
             patch('p4vasp.gtk3.model_poscar.confirm_files', return_value=True):
            def changed(): raise ValueError('Source changed')
            with self.assertRaisesRegex(ValueError, 'Source changed'):
                generate_model_inputs(self.page, None, 'Generate inputs', self.atom, validate=changed)


if __name__ == '__main__':
    unittest.main()
