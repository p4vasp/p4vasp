"""Run with an MLIP/base Python containing pip; all network responses are mocked."""
import contextlib
import io
import json
import sys
import unittest
from unittest.mock import patch
from p4vasp.mlip_versions import CHECK_CODE
from p4vasp.mlip_packages import package_specs


class VersionsTest(unittest.TestCase):
    def query(self, spec, current, latest, pinned=None):
        def fetch(url, **kwargs):
            info = pinned if '/0.7.0/json' in url else latest
            if isinstance(info, Exception):
                raise info
            return io.StringIO(json.dumps(dict(info=info)))
        output = io.StringIO()
        with patch.object(sys, 'argv', ['query', spec]), \
             patch('importlib.metadata.version', return_value=current), \
             patch('urllib.request.urlopen', side_effect=fetch), contextlib.redirect_stdout(output):
            exec(CHECK_CODE, {})
        return json.loads(output.getvalue())

    def test_update_and_pep440_order(self):
        result = self.query('mace-torch', '0.9', dict(version='0.10', requires_python='>=3.10'))
        self.assertEqual(result['update'], '0.10')
        self.assertIsNone(self.query('mace-torch', '0.11', dict(version='0.10'))['update'])

    def test_pinned_target_and_newer_upstream(self):
        result = self.query('orb-models==0.7.0', '0.6.0', dict(version='0.8.0'), dict(version='0.7.0'))
        self.assertEqual(result['update'], '0.7.0')
        self.assertIn('Latest upstream: 0.8.0', result['message'])
        result = self.query('orb-models==0.7.0', '0.7.0', dict(version='0.8.0'), dict(version='0.7.0'))
        self.assertIsNone(result['update'])

    def test_excludes_yanked_prerelease_and_incompatible_python(self):
        for info in (dict(version='2.0', yanked=True), dict(version='2.0rc1'),
                     dict(version='2.0.dev1'), dict(version='2.0', requires_python='>=3.13')):
            self.assertIsNone(self.query('mace-torch', '1.0', info)['update'])

    def test_offline_and_pinned_source(self):
        result = self.query('mace-torch', '1.0', OSError('offline'))
        self.assertIsNone(result['update'])
        self.assertIn('unavailable', result['message'])
        result = self.query(package_specs('matris')[1], '1.0', AssertionError('no network'))
        self.assertIsNone(result['update'])
        self.assertIn('Pinned source', result['message'])
