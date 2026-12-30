"""Local launcher tests: fake executable, no licensed VASP/POTCAR required."""
import json
import base64
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from p4vasp import vasp_run as run

POSCAR = 'Cu\n1\n4 0 0\n0 4 0\n0 0 4\nCu\n1\nCartesian\n2 2 2\n'


class VaspRunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        home = patch.object(Path, 'home', return_value=self.root)
        home.start(); self.addCleanup(home.stop)
        self.folder = self.root/'calculation space 中文'
        self.folder.mkdir()
        for name, text in dict(INCAR='ENCUT = 300\n', POSCAR=POSCAR,
                               POTCAR='synthetic test marker only', KPOINTS='Gamma\n0\nGamma\n1 1 1\n0 0 0\n').items():
            (self.folder/name).write_text(text)
        self.exe = self.root/'fake-vasp'
        self.exe.write_text('#!' + sys.executable + '\nimport pathlib, time\n'
                            'print("FAKE VASP running", flush=True)\n'
                            'while not pathlib.Path("STOPCAR").exists(): time.sleep(.02)\n'
                            'pathlib.Path("CONTCAR").write_text(pathlib.Path("POSCAR").read_text())\n'
                            'print("FAKE VASP finished", flush=True)\n')
        self.exe.chmod(0o755)
        self.settings = dict(run.DEFAULTS, program=str(self.exe), ranks=1, folder=str(self.folder))

    def test_install_detection(self):
        vasp = self.root/'opt/vasp.6.5.1/bin/vasp_std'
        vasp.parent.mkdir(parents=True)
        mpi = self.root/'mpi tools/bin/mpirun'
        mpi.parent.mkdir(parents=True)
        for path in (vasp, mpi):
            path.write_text('never execute this file')
            path.chmod(0o755)
        with patch.dict(os.environ, {'PATH': '', 'MPI_HOME': str(mpi.parents[1])}, clear=True):
            paths = run.configure_launchers()
            self.assertEqual(paths, {'program': str(vasp), 'mpi': str(mpi)})
            self.assertEqual(run.load_settings()['ranks'], 4)
            with patch.object(run, 'save_settings') as write:
                run.configure_launchers()
                write.assert_not_called()
            run.save_settings(dict(self.settings, variant='gam', threads=3, extra='keep'))
            run.configure_launchers()
            self.assertEqual(run.load_settings(), dict(self.settings, mpi=str(mpi), variant='gam', threads=3, extra='keep'))

    def test_unavailable_and_broken_settings(self):
        with patch.object(run, 'detect_program', return_value=''), patch.object(run, 'detect_mpi', return_value=''):
            run.configure_launchers()
            self.assertFalse(run.settings_path().exists())
        run.settings_path().parent.mkdir()
        run.settings_path().write_text('{bad')
        with self.assertRaises(ValueError):
            run.configure_launchers()
        self.assertEqual(run.settings_path().read_text(), '{bad')

    def test_windows_install_locations(self):
        launcher = self.root/'VASP-build/VASP-6.7.0-Win64/Run-VASP.cmd'
        mpi = self.root/'Microsoft MPI/Bin/mpiexec.exe'
        for path in (launcher, mpi):
            path.parent.mkdir(parents=True)
            path.touch()
        env = {'PATH': '', 'LOCALAPPDATA':str(self.root), 'ProgramFiles':str(self.root)}
        with patch.dict(os.environ, env, clear=True), patch.object(run, 'WINDOWS', True):
            self.assertEqual(run.configure_launchers(), {'program':str(launcher), 'mpi':str(mpi)})

    def test_wsl_intel_runtime(self):
        oneapi = self.root/'intel/oneapi'
        mpi = oneapi/'mpi/latest/bin/mpiexec'
        mkl = oneapi/'mkl/latest/lib/intel64'
        compiler = oneapi/'compiler/latest/lib'
        build = self.root/'opt/vasp/vasp.6.6.1_vtst_intel/bin'
        for path in (mpi, mkl/'libmkl_intel_lp64.so.3', compiler/'libiomp5.so',
                     build/'vasp_std', build/'vasp_gam'):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
            path.chmod(0o755)
        settings = dict(self.settings, program=str(build/'vasp_std'), variant='gam',
                        ranks=4, mpi=str(mpi))
        with patch.object(sys, 'platform', 'linux'), patch.object(run, 'ONEAPI_SETUP', oneapi/'setvars.sh'), patch.dict(os.environ,
                {'PATH': '', 'LD_LIBRARY_PATH':'/existing'}, clear=True):
            self.assertEqual(run.detect_program(), str(build/'vasp_std'))
            _, argv, env = run.preflight(self.folder, settings)
            self.assertEqual(argv,[str(mpi),'-n','4',str(build/'vasp_gam')])
            self.assertEqual(env['LD_LIBRARY_PATH'].split(':'), ['/existing',str(mkl),str(compiler)])
            self.assertEqual(os.environ['LD_LIBRARY_PATH'], '/existing')
            os.environ['MKLROOT'] = str(mkl.parents[1])
            os.environ['LD_LIBRARY_PATH'] = str(mkl)
            _, serial = run.command(dict(settings,ranks=1),self.folder)
            self.assertEqual(serial['LD_LIBRARY_PATH'].split(':').count(str(mkl)),1)
            self.assertIn(str(mkl),serial['LD_LIBRARY_PATH'])
        with patch.object(sys, 'platform', 'linux'), patch.dict(os.environ, {}, clear=True):
            _, env = run.command(self.settings,self.folder)
            self.assertNotIn('LD_LIBRARY_PATH',env)

    def test_script_launches_its_own_mpi(self):
        launcher = self.root/'tools with spaces/run-vasp'
        launcher.parent.mkdir()
        launcher.write_text('#!/bin/bash\necho "$# $1 $2 $OMP_NUM_THREADS $MKL_NUM_THREADS"\n')
        launcher.chmod(0o755)
        settings = dict(self.settings, program=str(launcher), mpi='/unavailable/mpiexec', ranks=4, variant='gam')
        with patch.object(run, 'detect_mpi', side_effect=AssertionError('nested MPI')):
            job = run.RunSession()
            job.start(self.folder, settings)
            self.assertEqual(job.process.wait(timeout=5), 0)
            self.assertEqual(job.tail().strip(), '2 gam 4 1 1')
            self.assertEqual(job.details['command'], [str(launcher), 'gam', '4'])
            job.poll()
            for variant in ('std','gam','ncl'):
                argv, _ = run.command(dict(settings, variant=variant, ranks=1), self.folder)
                self.assertEqual(argv, [str(launcher),variant,'1'])

    def test_oneapi_setup_before_intel_mpi(self):
        root = self.root/'oneapi space'
        mpi = root/'mpi/latest/bin/mpiexec'
        mpi.parent.mkdir(parents=True)
        mpi.write_text('#!/bin/bash\nprintf "%s\\n" "$MKLROOT" "$@"\n')
        mpi.chmod(0o755)
        setup = root/'setvars.sh'
        setup.write_text('[[ $# == 1 && $1 == --force ]] || return 1\nexport MKLROOT=loaded\nset --\n')
        program = self.root/'build $space; test/vasp_gam'
        program.parent.mkdir()
        program.touch()
        program.chmod(0o755)
        settings = dict(self.settings, program=str(program), variant='gam', ranks=4, mpi=str(mpi))
        with patch.object(sys,'platform','linux'), patch.object(run,'ONEAPI_SETUP',setup), patch.dict(os.environ,{},clear=True):
            job = run.RunSession()
            job.start(self.folder, settings)
            self.assertEqual(job.process.wait(timeout=5),0)
            self.assertEqual(job.tail().splitlines(),['loaded','-n','4',str(program)])
            self.assertNotIn('MKLROOT',os.environ)
            job.poll()
            setup.write_text('return 1\n')
            job.start(self.folder, settings)
            self.assertEqual(job.process.wait(timeout=5),1)
            self.assertIn('oneAPI setup failed',job.tail())
            job.poll()
            with patch.dict(os.environ, SETVARS_COMPLETED='1', MKLROOT=str(root/'mkl/latest'), I_MPI_ROOT=str(mpi.parents[1])):
                argv,_ = run.command(settings,self.folder)
                self.assertEqual(argv,[str(mpi),'-n','4',str(program)])

    def test_restart_backup(self):
        wave = self.folder/'WAVECAR'
        wave.write_bytes(b'old wave')
        session = run.RunSession()
        root = self.folder/'p4vasp_backups'
        run.preflight(self.folder, self.settings, restart=True)
        self.assertFalse(root.exists())
        with patch('subprocess.Popen') as launch:
            with patch('p4vasp.run_backup.shutil.copy2', side_effect=OSError('disk full')):
                with self.assertRaisesRegex(OSError, 'disk full'):
                    session.start(self.folder, self.settings, restart=True)
            launch.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])
            self.assertEqual(wave.read_bytes(), b'old wave')

            def replace_wave(*args, **kwargs):
                self.assertEqual(next(root.glob('vasp-*/WAVECAR')).read_bytes(), b'old wave')
                wave.write_bytes(b'new wave')
                from types import SimpleNamespace
                return SimpleNamespace(pid=12, poll=lambda: 0)

            launch.side_effect = replace_wave
            session.start(self.folder, self.settings, restart=True)
            backup = Path(session.details['backup'])
            self.assertEqual((backup/'WAVECAR').read_bytes(), b'old wave')
            self.assertEqual((backup/'POSCAR').read_text(), POSCAR)
            launch.side_effect = None
            launch.return_value.pid = 13
            session.start(self.folder, self.settings, restart=True)
            second = Path(session.details['backup'])
            self.assertNotEqual(backup, second)
            self.assertFalse((second/root.name).exists())
            self.assertEqual((second/'WAVECAR').read_bytes(), b'new wave')

    def test_settings_and_command(self):
        run.save_settings(self.settings)
        self.assertEqual(run.load_settings(), self.settings)
        run.settings_path().write_text('{bad')
        self.assertEqual(run.load_settings(), run.DEFAULTS)
        run.settings_path().write_text('{"ranks":"invalid"}')
        self.assertEqual(run.load_settings(), run.DEFAULTS)
        argv, env = run.command(self.settings, self.folder)
        self.assertEqual(argv, [str(self.exe)])
        self.assertEqual(env['OMP_NUM_THREADS'], '1')
        mpi = self.root/'mpiexec'; mpi.write_text('fake'); mpi.chmod(0o755)
        argv, _ = run.command(dict(self.settings, ranks=2, threads=3, mpi=str(mpi)), self.folder)
        self.assertEqual(argv, [str(mpi), '-n', '2', str(self.exe)])
        for ranks in (0, -1, '1;echo bad', 100000):
            with self.assertRaises(ValueError):
                run.command(dict(self.settings, ranks=ranks), self.folder)

    def test_native_mpi_detection_and_override(self):
        launchers = [self.root/name for name in ('mpiexec', 'mpirun')]
        for path in launchers:
            path.touch()
            path.chmod(0o755)
        with patch.object(run.shutil, 'which', side_effect=lambda name: str(self.root/name)):
            argv, _ = run.command(dict(self.settings, ranks=4), self.folder)
            self.assertEqual(argv, [str(launchers[0]), '-n', '4', str(self.exe)])
        with patch.object(run.shutil, 'which', side_effect=[None, str(launchers[1])]):
            self.assertEqual(run.detect_mpi(), str(launchers[1]))
        with patch.object(run.shutil, 'which', return_value=None) as which:
            run.command(dict(self.settings, ranks=1), self.folder)
            run.command(dict(self.settings, ranks=2, mpi=str(launchers[1])), self.folder)
            which.assert_not_called()
            with patch.object(run, 'detect_mpi', return_value=''), self.assertRaisesRegex(ValueError, 'compatible MPI'):
                run.command(dict(self.settings, ranks=2), self.folder)

    def test_preflight_and_protection(self):
        run.preflight(self.folder, self.settings)
        (self.folder/'KPOINTS').unlink()
        with self.assertRaisesRegex(ValueError, 'KPOINTS'):
            run.preflight(self.folder, self.settings)
        (self.folder/'INCAR').write_text('KSPACING = 0.2\n')
        run.preflight(self.folder, self.settings)
        (self.folder/'POTCAR').write_text('')
        with self.assertRaisesRegex(ValueError, 'POTCAR'):
            run.preflight(self.folder, self.settings)
        (self.folder/'POTCAR').write_text('synthetic')
        (self.folder/'OUTCAR').write_text('keep this result')
        with self.assertRaisesRegex(ValueError, 'Existing results'):
            run.preflight(self.folder, self.settings)
        run.preflight(self.folder, self.settings, restart=True)
        self.assertEqual((self.folder/'OUTCAR').read_text(), 'keep this result')
        (self.folder/'STOPCAR').write_text('user stop file')
        with self.assertRaisesRegex(ValueError, 'STOPCAR'):
            run.preflight(self.folder, self.settings, restart=True)

    def test_variant_checks(self):
        gamma = dict(self.settings, variant='gam')
        run.preflight(self.folder, gamma)
        (self.folder/'KPOINTS').write_text('mesh\n0\nGamma\n2 2 2\n')
        with self.assertRaisesRegex(ValueError, 'single Gamma'):
            run.preflight(self.folder, gamma)
        (self.folder/'INCAR').write_text('LSORBIT = .TRUE.\n')
        with self.assertRaisesRegex(ValueError, 'ncl'):
            run.preflight(self.folder, self.settings)
        run.preflight(self.folder, dict(self.settings, variant='ncl'))

    def test_windows_wrapper_arguments(self):
        wrapper = self.root/'Windows wrapper'/ 'Run-VASP.cmd'
        wrapper.parent.mkdir(); wrapper.write_text('dummy'); wrapper.chmod(0o755)
        cfg = dict(self.settings, program=str(wrapper), ranks=8)
        with patch.object(run, 'WINDOWS', True):
            argv, _ = run.command(cfg, self.folder)
        self.assertEqual(argv[1:4], ['-NoProfile', '-NonInteractive', '-EncodedCommand'])
        self.assertIn("Run-VASP.cmd' std 8", base64.b64decode(argv[-1]).decode('utf-16-le'))
        with patch.object(run.subprocess, 'check_output', side_effect=[r'C:\VASP\Run-VASP.cmd', r'\\wsl.localhost\Ubuntu\home\user\job']):
            with self.assertRaisesRegex(ValueError, 'Windows drive'):
                run.command(cfg, self.folder)
        with self.assertRaisesRegex(ValueError, 'one thread'):
            run.command(dict(cfg, threads=2), self.folder)

    def test_native_variant_selection_and_nonzero_exit(self):
        for variant in ('std', 'gam', 'ncl'):
            (self.root/('vasp_' + variant + '.exe')).write_text('stand-in')
        with patch.object(run, 'WINDOWS', True):
            argv, _ = run.command(dict(self.settings, program=str(self.root/'vasp_std.exe'), variant='ncl'), self.folder)
        self.assertEqual(argv, [str(self.root/'vasp_ncl.exe')])
        self.exe.write_text('#!' + sys.executable + '\nprint("test failure")\nraise SystemExit(7)\n')
        job = run.RunSession(); job.start(self.folder, self.settings)
        self.assertEqual(job.process.wait(timeout=5), 7)
        self.assertEqual(job.poll(), 7)
        self.assertIn('test failure', job.tail())
        self.assertEqual(json.loads(job.record.read_text())['returncode'], 7)

    def test_actual_process_logging_stop_and_record(self):
        job = run.RunSession()
        job.start(self.folder, self.settings)
        self.addCleanup(lambda: job.process.poll() is None and job.process.kill())
        deadline = time.monotonic()+5
        while 'FAKE VASP running' not in job.tail() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertIn('FAKE VASP running', job.tail())
        self.assertTrue(job.running())
        with self.assertRaisesRegex(ValueError, 'already running'):
            job.start(self.folder, self.settings)
        job.stop()
        self.assertEqual((self.folder/'STOPCAR').read_text(), 'LSTOP = .TRUE.\n')
        self.assertEqual(job.process.wait(timeout=5), 0)
        self.assertEqual(job.poll(), 0)
        self.assertIn('FAKE VASP finished', job.tail())
        self.assertEqual((self.folder/'CONTCAR').read_text(), POSCAR)
        record = json.loads(job.record.read_text())
        self.assertEqual(record['variant'], 'std')
        self.assertEqual(record['returncode'], 0)
        self.assertIn('stop_requested', record)
        self.assertIn('finished', record)

    def test_launch_failure_does_not_leave_log(self):
        job = run.RunSession()
        with patch.object(run.subprocess, 'Popen', side_effect=OSError('launch failed')):
            with self.assertRaises(OSError):
                job.start(self.folder, self.settings)
        self.assertFalse(list(self.folder.glob('p4vasp-vasp-*')))
