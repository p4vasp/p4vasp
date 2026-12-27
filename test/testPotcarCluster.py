"""Cluster pp checks with isolated settings, no site-packages or real PAW files."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from testPotcar import ROOT, POSCAR, fake
from p4vasp.potcar import choose_library, settings


class Cluster(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        for key in ('P4VASP_HOME', 'PYTHONPATH', 'QROB_POTCAR_DIR'):
            self.env.pop(key, None)
        self.library = self.home/'.qrob/potcars'
        self.source = self.home/'source'
        for name in ('Cu', 'Cu_pv', 'O', 'O_h', 'C'):
            fake(self.source, name)

    def run_script(self, script, *args, code=0):
        result = subprocess.run([sys.executable, '-S', ROOT/script, *args], cwd=self.home,
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def pp(self, *args, **kwargs):
        return self.run_script('bin/pp.py', *args, **kwargs)

    def test_plain_python(self):
        self.env['QROB_POTCAR_DIR'] = str(self.source)
        self.pp('--default', 'Cu', 'O_h')
        self.assertEqual(self.pp('--list', 'Cu').splitlines(), ['* Cu', '  Cu_pv (VASP Wiki)'])
        self.assertNotIn('Cu', self.pp('--list', 'C'))
        before = self.pp('--defaults', '--json')
        self.assertEqual([r['wiki'] for r in json.loads(before)['result']['defaults']], ['Cu_pv', 'O'])
        self.pp('--default', 'Cu_pv', 'O_missing', code=1)
        self.pp('--default', 'Cu', 'Cu_pv', code=1)
        self.pp('--defaults', '--force', code=1)
        self.assertEqual(self.pp('--defaults', '--json'), before)
        self.assertFalse((self.home/'POTCAR').exists())
        (self.home/'POSCAR').write_text(POSCAR)
        self.pp()
        self.assertEqual((self.home/'POTCAR').read_bytes(),
                         b''.join((self.source/n/'POTCAR').read_bytes() for n in ('Cu','O_h','Cu')))
        self.pp('--default', 'Cu_pv', 'O')
        self.assertEqual(json.loads(self.pp('--defaults','--json'))['result']['defaults'], [])
        self.assertIn('* Cu_pv (VASP Wiki)', self.pp('--list', 'Cu'))

    def test_lookup(self):
        fake(self.library, 'Cu')
        with patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), QROB_POTCAR_DIR=''):
            config = dict(settings(), library='')
            self.assertEqual(choose_library(config), self.library)
            os.environ['QROB_POTCAR_DIR'] = str(self.source)
            self.assertEqual(choose_library(config), self.source)
            config['library'] = str(self.library)
            self.assertEqual(choose_library(config), self.library)
            self.assertEqual(choose_library(config, str(self.source)), self.source)

    def test_unavailable_cluster_directory(self):
        self.env['QROB_POTCAR_DIR'] = str(self.home/'missing')
        fake(self.library, 'Cu_pv')
        self.assertIn('* Cu_pv', self.pp('--list', 'Cu'))
        self.pp('--library', self.env['QROB_POTCAR_DIR'], code=1)

    @unittest.skipUnless(os.name == 'posix' and shutil.which('bash'), 'Bash cluster install')
    def test_cluster_launchers(self):
        checkout = self.home/'cluster checkout'
        archive = checkout/'cluster/files/potcars.tar.gz'
        archive.parent.mkdir(parents=True)
        for name in ('bin', 'lib', 'install', 'data', 'p4v.py'):
            (checkout/name).symlink_to(ROOT/name)
        with tarfile.open(archive, 'w:gz') as out:
            out.add(self.source, 'potcars')
        self.env['QROB_POTCAR_DIR'] = str(self.home/'not mounted')
        self.env['PYTHONNOUSERSITE'] = '1'
        def run(*args):
            result = subprocess.run(args, env=self.env, cwd=self.home, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout
        installer = checkout/'install/install_cluster.sh'
        run('bash', installer)
        self.assertFalse((checkout/'.cluster').exists())
        self.env['PATH'] = str(checkout/'bin') + os.pathsep + self.env['PATH']
        self.assertIn('* Cu_pv', run('p4v', 'pp', '--list', 'Cu'))
        commands = self.home/'.local/bin'
        alias = commands/'pp.py'
        self.assertTrue(alias.is_file())
        self.assertIn('* Cu_pv', run(alias, '--list', 'Cu'))
        run(commands/'p4v', 'pp', '--default', 'Cu', 'O_h')
        (self.home/'POSCAR').write_text(POSCAR)
        run(sys.executable, '-S', alias)
        self.assertEqual((self.home/'POTCAR').read_bytes(),
                         b''.join((self.source/n/'POTCAR').read_bytes() for n in ('Cu','O_h','Cu')))
        alias.unlink()
        alias.write_text('existing launcher')
        run('bash', installer)
        self.assertEqual(alias.read_text(), 'existing launcher')

    def test_archive(self):
        archive = self.home/'potcars.tar.gz'
        # Keep the install check independent of a developer's own database.
        shutil.copytree(ROOT/'data/resources', self.home/'data/resources')
        self.env.update(PYTHONPATH=str(ROOT/'lib'), P4VASP_HOME=str(self.home))
        script = 'install/cluster_potcars.py'
        with tarfile.open(archive, 'w:gz') as out:
            out.add(self.source/'Cu', 'Cu')
            out.add(self.source/'O', '../O')
        self.run_script(script, archive, code=1)
        self.assertFalse(self.library.exists())
        with tarfile.open(archive, 'w:gz') as out:
            out.add(self.source, 'potcars')
        self.env['QROB_POTCAR_DIR'] = str(self.source)
        self.run_script(script, archive)
        self.assertFalse(self.library.exists())
        del self.env['QROB_POTCAR_DIR']
        self.run_script(script, archive)
        self.assertIn('* Cu_pv', self.pp('--list', 'Cu'))
        target = self.library/'Cu/POTCAR'
        target.write_bytes(b'keep')
        self.run_script(script, archive)
        self.assertEqual(target.read_bytes(), b'keep')
