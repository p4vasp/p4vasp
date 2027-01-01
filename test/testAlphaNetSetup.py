"""Offline checks for the paired AlphaNet OMA files."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from p4vasp import mlip_alphanet as alpha, mlip_manager as manager


class AlphaNetSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root/'AlphaNet'
        self.folder.mkdir()
        self.job = manager.Operation(lambda _: None)
        files = {key: (name, url, len(data), hashlib.sha256(data).hexdigest())
                 for (key, (name, url, _, _)), data in zip(alpha.FILES.items(), [b'weights', b'{}'])}
        for context in (patch.object(Path, 'home', return_value=self.root),
                        patch.object(alpha, 'FILES', files)):
            context.start()
            self.addCleanup(context.stop)

    def test_download_and_reuse(self):
        with patch('p4vasp.mlip_download.urlopen', side_effect=[io.BytesIO(b'weights'), io.BytesIO(b'{}')]) as fetch, \
                patch.object(self.job, 'run', return_value='OMA ready') as probe:
            for _ in range(2):
                self.job.prepare_oma('external', self.root)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(probe.call_count, 2)
        pair = manager.saved_files('alphanet')
        self.assertEqual(pair, dict(checkpoint=str(self.folder/'oma.ckpt'), config=str(self.folder/'oma.json')))
        self.assertEqual(probe.call_args.args[1][-2:], [pair['checkpoint'], pair['config']])

    def test_failed_setup_preserves_selection(self):
        custom = self.folder/'custom.pt'
        custom.touch()
        config = self.folder/'custom.json'
        config.write_text('{}')
        saved = manager.save_files('alphanet', dict(checkpoint=custom, config=config))
        (self.folder/'oma.ckpt').write_bytes(b'weights')
        path = self.folder/'oma.json'
        path.write_bytes(b'[]')
        with patch.object(self.job, 'run', return_value='failed') as probe:
            with self.assertRaisesRegex(ValueError, 'checksum'):
                self.job.prepare_oma('external', self.root)
            probe.assert_not_called()
            self.assertEqual(path.read_bytes(), b'[]')
            path.write_bytes(b'{}')
            with self.assertRaisesRegex(RuntimeError, 'CPU test failed'):
                self.job.prepare_oma('external', self.root)
        self.assertEqual(manager.discover_files('alphanet', root=self.root), saved)


if __name__ == '__main__':
    unittest.main()
