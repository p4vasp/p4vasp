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

    def test_connect_override_and_failure(self):
        key = ENVIRONMENTS['chgnet'][0]
        with patch.dict(os.environ, {key: ''}), patch.object(self.job, 'verify', return_value='ok'):
            self.job.connect('chgnet', sys.executable)
            self.assertEqual(find_python('chgnet'), sys.executable)
            os.environ[key] = '/override'
            self.assertEqual(find_python('chgnet'), '/override')
        with patch.object(self.job, 'run', side_effect=['', RuntimeError('venv failed')]):
            with self.assertRaisesRegex(RuntimeError, 'venv failed'):
                self.job.install('chgnet', sys.executable)
        self.assertFalse(list((manager.settings_path().parent/'models').iterdir()))
        self.assertEqual(manager.selected_python('chgnet'), sys.executable)
        manager.forget_python('chgnet')
        self.assertIsNone(manager.selected_python('chgnet'))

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
