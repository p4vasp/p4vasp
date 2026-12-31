"""No network, tokens or neural packages required."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from p4vasp import mlip_manager as manager
from p4vasp.mlip_launcher import ENVIRONMENTS, find_python
from p4vasp.mlip_packages import IMPORTS, PACKAGES, install_packages


class ManagerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        home = patch.object(Path, 'home', return_value=self.root)
        home.start()
        self.addCleanup(home.stop)
        self.job = manager.Operation(lambda text: None)

    def test_packages(self):
        self.assertEqual(set(PACKAGES), set(ENVIRONMENTS))
        self.assertEqual(set(IMPORTS), set(ENVIRONMENTS))
        for backend in ENVIRONMENTS:
            commands = []
            with patch.object(sys, 'platform', 'win32'):
                install_packages(backend, True, lambda args: commands.append(args) or 'cpu')
            self.assertIn('ase', commands[-2])
            self.assertIn('https://download.pytorch.org/whl/cpu', commands[-2])
            if backend == 'alphanet':
                self.assertIn('torch-scatter', commands[3])
            compile(IMPORTS[backend], backend, 'exec')

    def test_mace_install_and_update_require_torchscript(self):
        for cpu in (True, False):
            for version in (None, '0.3.17'):
                commands = []
                with patch.object(sys, 'platform', 'win32'):
                    install_packages('mace', cpu, commands.append, version=version)
                pip = next(args for args in commands if 'ase' in args)
                self.assertIn('torch<2.16', pip)
                self.assertIn('mace-torch' if version is None else 'mace-torch==' + version, pip)
        self.assertEqual(PACKAGES['fairchem'][0], 'torch')

    def test_update_keeps_pins_and_extras(self):
        commands = []
        install_packages('deepmd', False, lambda args: commands.append(args), version='3.2.1')
        self.assertIn('deepmd-kit[torch]==3.2.1', commands[-1])
        with self.assertRaises(ValueError):
            install_packages('orb', False, lambda args: None, version='99.0')
        with self.assertRaises(ValueError):
            install_packages('matris', False, lambda args: None, version='1.0')
        with self.assertRaises(ValueError):
            install_packages('mace', False, lambda args: None, version='--bad')

    def test_check_installed_missing_offline_and_discovery(self):
        with patch.object(self.job, 'verify', return_value='model imports OK'), \
             patch.object(self.job, 'run', return_value='{"update":"0.7.0","message":"Update available"}'):
            result = self.job.check('orb', sys.executable)
            self.assertTrue(result['installed'])
            self.assertEqual(result['update'], '0.7.0')
        with patch.object(self.job, 'verify', return_value='model imports OK'), \
             patch.object(self.job, 'run', side_effect=RuntimeError('Offline')):
            result = self.job.check('orb', sys.executable)
            self.assertTrue(result['installed'])
            self.assertIsNone(result['update'])
            self.assertIn('unavailable', result['message'])
        with patch.object(self.job, 'verify', side_effect=RuntimeError('broken')), \
             patch.object(manager, 'scientific_python', return_value=sys.executable), \
             patch.object(manager, 'bootstrap_python', return_value=sys.executable):
            self.assertFalse(self.job.check('orb')['installed'])
            self.assertFalse(self.job.check('orb', sys.executable)['installed'])
        with patch.object(self.job, 'verify', return_value='imports OK'), \
             patch.object(manager, 'scientific_python', return_value=sys.executable), \
             patch.object(manager, 'bootstrap_python', return_value=sys.executable), \
             patch.object(self.job, 'run', return_value='{"update":null,"message":"Current"}'):
            self.assertTrue(self.job.check('orb')['installed'])
            self.assertEqual(manager.selected_python('orb'), sys.executable)

    def test_update_switches_only_after_validation(self):
        manager._save('python.orb', sys.executable)
        calls = []
        def fake_run(python, args, **kwargs):
            calls.append(args)
            if args[:2] == ['-m', 'venv']:
                target = Path(args[2])/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
                target.parent.mkdir(); target.touch()
            return sys.base_prefix
        root = self.root/'updates'
        with patch.object(self.job, 'run', side_effect=fake_run), \
             patch.object(manager, 'install_packages') as packages, \
             patch.object(self.job, 'verify', side_effect=RuntimeError('import failed')):
            with self.assertRaisesRegex(RuntimeError, 'import failed'):
                self.job.install('orb', sys.executable, root=root, version='0.7.0')
            self.assertEqual(packages.call_args.kwargs, dict(version='0.7.0'))
        self.assertEqual(manager.selected_python('orb'), sys.executable)
        self.assertFalse(list((root/'environments').iterdir()))
        with patch.object(self.job, 'run', side_effect=fake_run), \
             patch.object(manager, 'install_packages'), \
             patch.object(self.job, 'verify', return_value='verified'):
            self.job.install('orb', sys.executable, root=root, version='0.7.0')
        self.assertNotEqual(manager.selected_python('orb'), sys.executable)
        self.assertTrue(Path(manager.selected_python('orb')).is_file())
        self.assertIn(['-m', 'pip', 'check'], calls)

    def test_bootstrap_finds_conda_instead_of_incompatible_science(self):
        conda = self.root/'anaconda3/envs/p4vasp'/('python.exe' if os.name=='nt' else 'bin/python')
        conda.parent.mkdir(parents=True);conda.touch()
        with patch.object(manager.shutil,'which',return_value=None), \
             patch.object(manager,'scientific_python',return_value='/incompatible/science/python'), \
             patch.object(manager,'bootstrap_usable',side_effect=lambda p:str(p)==str(conda)):
            self.assertEqual(manager.bootstrap_python(),str(conda))

    def test_bootstrap_registry_and_missing_compatible_runtime(self):
        registry = self.root/'.conda/environments.txt';registry.parent.mkdir()
        custom = self.root/'custom environment'
        registry.write_text(str(custom)+'\n')
        python = custom/('python.exe' if os.name=='nt' else 'bin/python')
        with patch.object(manager.shutil,'which',return_value=None), \
             patch.object(manager,'scientific_python',return_value=sys.executable), \
             patch.object(manager,'bootstrap_usable',side_effect=lambda p:str(p)==str(python)):
            self.assertEqual(manager.bootstrap_python(),str(python))
        with patch.object(manager,'bootstrap_usable',return_value=False):
            self.assertEqual(manager.bootstrap_python(),'')

    def test_bootstrap_probe_checks_version_venv_and_base_location(self):
        with patch.object(manager.subprocess,'run') as run:
            run.return_value.returncode=1;run.return_value.stdout=''
            self.assertFalse(manager.bootstrap_usable(sys.executable))
            command=run.call_args.args[0]
            self.assertIn('-I',command);self.assertIn('venv, ensurepip',command[-1])
            self.assertIn('sys.version_info[:2] == (3,12)',command[-1])
            run.return_value.returncode=0;run.return_value.stdout=str(self.root)+'\n'
            self.assertTrue(manager.bootstrap_usable(sys.executable))
            with patch.object(manager,'application_dir',return_value=self.root):
                self.assertFalse(manager.bootstrap_usable(sys.executable))

    def test_connect_override_and_failure(self):
        key = ENVIRONMENTS['chgnet'][0]
        with patch.dict(os.environ, {key: ''}), patch.object(self.job, 'verify', return_value='ok'):
            self.job.connect('chgnet', sys.executable)
            self.assertEqual(find_python('chgnet'), sys.executable)
            os.environ[key] = '/override'
            self.assertEqual(find_python('chgnet'), '/override')
        manager.set_install_root(self.root/'mlips')
        with patch.object(self.job, 'run', side_effect=[sys.base_prefix, RuntimeError('venv failed')]):
            with self.assertRaisesRegex(RuntimeError, 'venv failed'):
                self.job.install('chgnet', sys.executable)
        self.assertFalse(list((manager.install_root()/'environments').iterdir()))
        self.assertEqual(manager.selected_python('chgnet'), sys.executable)
        manager.forget_python('chgnet')
        self.assertIsNone(manager.selected_python('chgnet'))

    def test_frozen_install_location(self):
        app = self.root.resolve()/'p4vasp'
        app.mkdir()
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', str(app/'p4vasp.exe')):
            self.assertEqual(manager.default_root(), app.parent/'p4vasp_mlips')
            for path in (app, app/'models', app.parent/'p4vasp.previous-1'/'models', 'relative'):
                with self.assertRaises(ValueError):
                    manager.set_install_root(path)
            custom = app.parent/'other models'
            manager.set_install_root(custom)
            self.assertEqual(manager.install_root(), custom)
            self.assertFalse(custom.exists())
            with patch.object(self.job, 'run', return_value=str(app/'python')):
                with self.assertRaisesRegex(ValueError, 'outside'):
                    self.job.install('chgnet', sys.executable)
            self.assertFalse(custom.exists())
            manager.set_install_root('')
            self.assertEqual(manager.install_root(), manager.default_root())

    def test_one_off_install_and_app_replacement(self):
        app = self.root.resolve()/'p4vasp'
        app.mkdir()
        other = app.parent/'models with spaces'
        def fake_run(python, args, **kwargs):
            if args[:2] == ['-m', 'venv']:
                exe = Path(args[2])/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
                exe.parent.mkdir()
                exe.touch()
            return sys.base_prefix
        with patch.object(manager, 'application_dir', return_value=app), \
                patch.object(self.job, 'run', side_effect=fake_run), \
                patch.object(self.job, 'verify', return_value='ok'), \
                patch.dict(os.environ, P4VASP_CHGNET_PYTHON=''):
            manager.set_install_root(app.parent/'global')
            self.job.install('chgnet', sys.executable, root=other)
            app.rename(app.with_name('p4vasp.previous-42'))
            app.mkdir()
            self.assertEqual(manager.install_root(), app.parent/'global')
            self.assertTrue(Path(find_python('chgnet')).is_relative_to(other/'environments'))
            manager.set_install_root('')
            self.assertTrue(Path(find_python('chgnet')).is_relative_to(other/'environments'))

    @unittest.skipIf(os.name == 'nt', 'symlink privileges vary')
    def test_redirected_environments(self):
        app = self.root/'p4vasp'
        app.mkdir()
        (self.root/'environments').symlink_to(app, target_is_directory=True)
        with patch.object(manager, 'application_dir', return_value=app.resolve()):
            with self.assertRaisesRegex(ValueError, 'outside'):
                manager.validate_root(self.root)

    def test_checkpoint_paths(self):
        checkpoint = self.root/'test model.pt'
        checkpoint.touch()
        config = self.root/'settings.json'
        config.write_text('[]')
        files = dict(checkpoint=str(checkpoint), config=str(config))
        with self.assertRaises(ValueError):
            manager.save_files('alphanet', files)
        config.write_text('{}')
        valid = manager.save_files('alphanet', files)
        self.assertEqual(manager.saved_files('alphanet'), valid)
        self.assertEqual(manager.saved_files('dpa-3'), {})
        manager.save_files('alphanet', None)
        self.assertTrue(checkpoint.exists())
        self.assertEqual(manager.saved_files('alphanet'), {})

    def test_auth_stdin_only(self):
        token = 'test-placeholder'
        with patch.dict(os.environ, HF_TOKEN='', HUGGING_FACE_HUB_TOKEN=''), \
                patch.object(manager.subprocess, 'Popen') as popen:
            proc = popen.return_value.__enter__.return_value
            proc.communicate.return_value = (token.encode(), None)
            proc.returncode = 1
            with self.assertRaises(RuntimeError) as error:
                self.job.auth(sys.executable, token)
            self.assertNotIn(token, str(error.exception))
            self.assertNotIn(token, str(popen.call_args))
            self.assertEqual(proc.communicate.call_args.args[0], token.encode())
            self.assertFalse(manager.settings_path().exists())
            proc.returncode = 0
            self.assertNotIn(token, self.job.auth(sys.executable, token))
        self.job.cancel()
        with self.assertRaisesRegex(RuntimeError, 'Canceled'):
            self.job.verify('chgnet', sys.executable)
