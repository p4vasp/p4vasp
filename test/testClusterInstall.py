"""Offline checks for the no-sudo installer and batch entry point."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'lib'))
from p4vasp import mlip_launcher


class ClusterInstall(unittest.TestCase):
    def plan(self, *args):
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run(
                ['bash', ROOT/'install/install.sh', '--cluster', *args, '--dry-run'],
                env=dict(os.environ, HOME=home, PYTHON=sys.executable),
                capture_output=True, text=True)
            self.assertFalse(list(Path(home).iterdir()))
            return result

    def test_plans(self):
        result = self.plan('--models', 'dpa-3,DPA-4,CHGNet,orb-v3,emt,eqv2-test', '--cpu')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Model environments: deepmd chgnet orb fairchem', result.stdout)
        full = self.plan('--full')
        self.assertEqual(full.returncode, 0, full.stderr)
        self.assertIn('Model environments: ' + ' '.join(mlip_launcher.ENVIRONMENTS), full.stdout)
        for flags in [('--models', 'oops'), ('--cpu',), ('--models', 'emt', '--full')]:
            self.assertNotEqual(self.plan(*flags).returncode, 0)

    def test_slurm(self):
        with tempfile.TemporaryDirectory() as tmp:
            launcher = Path(tmp)/'.cluster/bin/p4v'
            launcher.parent.mkdir(parents=True)
            launcher.write_text('#!/bin/bash\npwd\nprintf "%s\\n" "$@"\nexit 7\n')
            launcher.chmod(0o755)
            env = dict(os.environ, P4VASP_ROOT=tmp, SLURM_SUBMIT_DIR=tmp,
                       model='dpa-4', CHECKPOINT='a b.pt2', DEVICE='cpu')
            cmd = ['bash', ROOT/'bin/relax.slurm']
            run = subprocess.run(cmd, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 7, run.stderr)
            self.assertEqual(run.stdout.splitlines()[1:], [
                'relax', 'POSCAR', '--model', 'dpa-4', '--device', 'cpu', '--checkpoint', 'a b.pt2'])
            del env['CHECKPOINT']
            self.assertIn('CHECKPOINT', subprocess.run(cmd, env=env, capture_output=True, text=True).stderr)

    def test_threads(self):
        with patch.object(mlip_launcher, 'relax_command', return_value=['python']), \
                patch.dict(os.environ, SLURM_CPUS_PER_TASK='4'), \
                patch.object(subprocess, 'call', return_value=0) as run:
            self.assertEqual(mlip_launcher.main(['POSCAR']), 0)
            self.assertEqual(run.call_args.kwargs['env']['OMP_NUM_THREADS'], '4')
