"""ASE adapter contract tests. No neural weights or GPU needed."""
from pathlib import Path
import os
import runpy
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from p4vasp import mlip_launcher, mlip_task
from p4vasp.mlip_models import PRESETS, model_files

ROOT = Path(__file__).resolve().parents[1]
worker = runpy.run_path(str(ROOT/'bin/mlip_relax.py'))


class Presets(unittest.TestCase):
    def test_routes(self):
        names = {'orb-v3', 'sevennet', 'mattersim', 'chgnet', 'dpa-4', 'dpa-3', 'alphanet', 'matris'}
        self.assertEqual(set(PRESETS), names)
        self.assertTrue(names <= dict(mlip_task.MODELS).keys())
        for name, (_, backend, _) in PRESETS.items():
            with self.subTest(name=name):
                self.assertEqual(worker['backend_of'](name), backend)
                self.assertEqual(mlip_launcher.backend_of(name.upper()), backend)
                self.assertEqual(mlip_task.install_target(backend), backend)
                env, folder = mlip_launcher.ENVIRONMENTS[backend]
                self.assertEqual(folder, '.venv-' + backend)
                with patch.dict(os.environ, {env: '/test/python'}):
                    self.assertEqual(mlip_launcher.relax_command(backend)[:2], ['/test/python', '-I'])

    def test_model_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'my model.pth'
            path.touch()
            with self.assertRaisesRegex(ValueError, 'pt2'):
                mlip_task.options('dpa-4', checkpoint=str(path))
            with self.assertRaisesRegex(ValueError, 'does not use'):
                model_files('chgnet', path)
            with self.assertRaisesRegex(ValueError, 'No such'):
                model_files('dpa-3', Path(tmp)/'not_here.pth')
            for name in ('dpa-4', 'dpa-3', 'alphanet'):
                with self.assertRaisesRegex(ValueError, '--checkpoint'):
                    mlip_task.options(name)
            alpha = path.with_suffix('.ckpt')
            alpha.touch()
            with self.assertRaisesRegex(ValueError, '--config'):
                mlip_task.options('alphanet', checkpoint=alpha)
            args = mlip_task.options('dpa-3', checkpoint=path)['args']
            self.assertEqual(args[args.index('--checkpoint')+1], str(path.resolve()))

    def test_ase_constructors(self):
        modules = {name: MagicMock() for name in (
            'sevenn.calculator', 'mattersim.forcefield', 'chgnet.model.dynamics', 'deepmd.calculator',
            'alphanet.config', 'alphanet.infer.calc', 'matris.applications.base',
            'orb_models.forcefield', 'orb_models.forcefield.inference.calculator')}
        modules['orb_models.forcefield'].pretrained.orb_v3_conservative_inf_omat.return_value = ('network','adapter')
        with patch.dict(sys.modules, modules), patch.dict(os.environ), patch('importlib.metadata.version', return_value='test'):
            for model, (_, backend, package) in PRESETS.items():
                files = {}
                if backend == 'deepmd':
                    files['checkpoint'] = 'model.pt2' if model == 'dpa-4' else 'model.pth'
                if model == 'alphanet':
                    files = dict(checkpoint='weights.ckpt', config='match.json')
                calc, info = worker['preset_calculator'](model, 'cpu', files)
                self.assertEqual(info['backend'], package)
                self.assertIsNotNone(calc)
            modules['deepmd.calculator'].DP.assert_any_call('model.pt2')
            modules['deepmd.calculator'].DP.assert_any_call('model.pth')
            modules['alphanet.config'].All_Config.return_value.from_json.assert_called_once_with('match.json')
            modules['orb_models.forcefield.inference.calculator'].ORBCalculator.assert_called_once_with(
                'network', atoms_adapter='adapter', device='cpu')
            modules['chgnet.model.dynamics'].CHGNetCalculator.assert_called_once_with(use_device='cpu')
