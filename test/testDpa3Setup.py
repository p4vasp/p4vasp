"""Offline tests for the DPA-3 Omat24 preparation worker."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from p4vasp import mlip_dpa3 as dpa, mlip_manager as manager


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.target = self.root/'DPA3'/dpa.NAME
        self.job = manager.Operation(lambda _: None)
        for ctx in (patch.object(Path, 'home', return_value=self.root),
                    patch.object(dpa, 'verified_file', return_value=self.root/'DPA-3.3-1M.pt')):
            self.addCleanup(ctx.stop)
            ctx.start()

    def simulate(self, python, args, **kwargs):
        if args[1] == dpa.FREEZE:
            self.assertEqual(args[-4:], ['-o', dpa.NAME, '--model-branch', 'Omat24'])
            (Path(args[2])/dpa.NAME).write_bytes(b'weights')
            return ''
        self.assertEqual(args[1], dpa.PROBE)
        self.assertEqual(Path(args[2]).read_bytes(), b'weights')
        return 'Omat24 ready'

    def test_freeze_once_and_reuse(self):
        with patch.object(self.job, 'run', side_effect=self.simulate) as run:
            for _ in range(2):
                self.job.prepare_dpa3('python', self.root)
            self.assertEqual(run.call_count, 3)
        dpa.verified_file.assert_called_once()
        self.assertEqual(manager.saved_files('dpa-3'), {'checkpoint': str(self.target)})
        self.assertEqual(manager.saved_files('dpa-4'), {})

    def test_failure_does_not_publish(self):
        def fail_probe(python, args, **kwargs):
            if args[1] == dpa.PROBE:
                return 'bad'
            return self.simulate(python, args, **kwargs)
        with patch.object(self.job, 'run', side_effect=fail_probe):
            with self.assertRaisesRegex(RuntimeError, 'CPU test failed'):
                self.job.prepare_dpa3('python', self.root)
        self.assertFalse(self.target.exists())
        self.assertFalse(manager.saved_files('dpa-3'))

    def test_cancel(self):
        self.job.cancel()
        with self.assertRaisesRegex(RuntimeError, 'Canceled'):
            self.job.prepare_dpa3('python', self.root)
        dpa.verified_file.assert_not_called()
        self.assertFalse(manager.saved_files('dpa-3'))


if __name__ == '__main__':
    unittest.main()
