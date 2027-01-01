"""Offline DPA-4 setup tests. No real model or compiler required."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from p4vasp import mlip_dpa4 as dpa, mlip_manager as manager


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root/'DPA4'
        self.folder.mkdir()
        self.target = self.folder/dpa.NAME
        self.job = manager.Operation(lambda _: None)
        self.python = str(self.root/'environments/deepmd-sample/Scripts/python.exe')
        home = patch.object(Path, 'home', return_value=self.root)
        home.start()
        self.addCleanup(home.stop)

    def test_local(self):
        self.target.write_bytes(b'existing')
        self.assertEqual(manager.discover_files('dpa-4', self.python), {'checkpoint': str(self.target)})
        with patch.object(self.job, 'run', return_value='OC20M ready') as run:
            self.job.prepare_oc20m(self.python)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[1][1], dpa.PROBE)
        other = self.folder/'another.pt2'
        other.touch()
        self.assertEqual(manager.discover_files('dpa-4', self.python)['checkpoint'], str(self.target))
        manager.save_files('dpa-4', None)
        self.assertFalse(manager.discover_files('dpa-4', self.python))
        with patch.object(self.job, 'run', side_effect=RuntimeError('incompatible')):
            with self.assertRaisesRegex(RuntimeError, 'Move'):
                self.job.prepare_oc20m(self.python)
        self.assertFalse(manager.saved_files('dpa-4'))
        self.assertEqual(self.target.read_bytes(), b'existing')

    def test_prepare(self):
        def simulate(python, args, **kwargs):
            if args[1] == dpa.FREEZE:
                self.assertEqual(args[-2:], ['--model-branch', 'OC20M'])
                (Path(args[2])/dpa.NAME).write_bytes(b'compiled')
            if args[1] == dpa.PROBE:
                self.assertEqual(Path(args[2]).read_bytes(), b'compiled')
                return 'OC20M ready'
        with patch('p4vasp.mlip_download.urlopen', return_value=io.BytesIO(b'abc')), \
                patch.object(dpa, 'SIZE', 3), patch.object(dpa, 'SHA256', hashlib.sha256(b'abc').hexdigest()), \
                patch.object(self.job, 'run', side_effect=simulate):
            self.job.prepare_oc20m(self.python, self.root)
        self.assertEqual(self.target.read_bytes(), b'compiled')
        self.assertEqual(manager.saved_files('dpa-4')['checkpoint'], str(self.target))

    def test_bad_download_and_cancel(self):
        with patch('p4vasp.mlip_download.urlopen', return_value=io.BytesIO(b'bad')), patch.object(self.job, 'run'):
            with self.assertRaisesRegex(ValueError, 'checksum'):
                self.job.prepare_oc20m(self.python)
        self.job.cancel()
        with self.assertRaisesRegex(RuntimeError, 'Canceled'):
            self.job.prepare_oc20m(self.python)
        self.assertFalse(list(self.folder.iterdir()))
        self.assertFalse(manager.saved_files('dpa-4'))

    def test_other_files(self):
        for folder, model, names in [('DPA3','dpa-3',['model.pth']),
                                     ('AlphaNet','alphanet',['model.ckpt','config.json'])]:
            directory = self.root/folder
            directory.mkdir()
            for name in names:
                (directory/name).write_text('{}')
            self.assertEqual(len(manager.discover_files(model, root=self.root)), len(names))


if __name__ == '__main__':
    unittest.main()
