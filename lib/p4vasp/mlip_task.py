"""V2 预优化: run `p4v relax` (bin/mlip_relax.py) for a structure in the background, no GTK.

The structure is written to a scratch folder as POSCAR; the relax script runs with
the Python of the model's environment (mlip_launcher.relax_command; in the Windows package
the bundled model worker, EMT only) in JSON mode.
Afterwards this file, run isolated with the same Python, turns the ASE trajectory
into POSCAR texts so the GUI can show the steps without ASE. Cancelling terminates
the process; no time limit (a relaxation can take minutes).
"""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
try:
    from p4vasp.i18n import tr
    from p4vasp.mlip_models import PRESETS, model_files
except ImportError:  # run as a script by the model's Python with -I (trajectory frames): no p4vasp there
    PRESETS = {}
    def tr(text):
        return text

MODELS = (('mace-mp-medium', tr('MACE-MP medium (default)')), ('mace-mp-small', tr('MACE-MP small (faster)')),
          ('mace-mp-medium-mpa-0', 'MACE-MP medium MPA-0'), ('mace-mp-medium-omat-0', 'MACE-MP medium OMAT-0'),
          ('uma-s-1p1', tr('UMA s-1p1 (Meta, license required)')),
          *((key, spec[0]) for key, spec in PRESETS.items()),
          ('emt', tr('EMT (ASE test potential, for testing only)')))
TASKS = (('oc20', tr('oc20 surface + adsorbate')), ('omat', tr('omat bulk')), ('omol', tr('omol molecule')), ('odac', 'odac MOF'),
         ('omc', tr('omc molecular crystal')))
OPTIMIZERS = ('BFGS', 'LBFGS', 'FIRE')
DEVICES = ('auto', 'cpu', 'cuda')
MAX_FRAMES = 300  # longer trajectories are thinned evenly (first and last kept)
FRAMES_SCRIPT = Path(__file__).resolve()


def relax_script():
    import p4vasp
    return Path(p4vasp.p4vasp_home)/'bin'/'mlip_relax.py'


def options(model, task=None, fmax='0.05', steps='500', optimizer='BFGS', cell=False, single=False, device='auto',
            checkpoint=None, config=None):
    """Validated relax arguments (without input and output); raises ValueError in Chinese."""
    from p4vasp.mlip_launcher import backend_of
    backend = backend_of(model)
    if backend is None:
        raise ValueError(tr('Unknown model %s.') % model)
    try:
        fmax = float(str(fmax).strip())
    except ValueError:
        raise ValueError(tr('fmax must be a number (eV/Å).')) from None
    if not fmax > 0:
        raise ValueError(tr('fmax must be greater than 0.'))
    try:
        steps = int(str(steps).strip())
    except ValueError:
        raise ValueError(tr('The maximum number of steps must be an integer.')) from None
    if steps < 0:
        raise ValueError(tr('The maximum number of steps cannot be negative.'))
    if single and cell:
        raise ValueError(tr('A single-point calculation cannot also relax the cell.'))
    if optimizer not in OPTIMIZERS or device not in DEVICES:
        raise ValueError(tr('Invalid optimizer or device.'))
    args = ['--model', model]
    for key, path in model_files(model.lower(), checkpoint, config).items():
        args.extend(['--' + key, path])
    if backend == 'fairchem':
        if task not in dict(TASKS):
            raise ValueError(tr('%s needs a task: oc20 for surface + adsorbate, omat for bulk, omol for molecules.') % model)
        args += ['--task', task]
    args += ['--fmax', repr(fmax), '--steps', str(steps), '--optimizer', optimizer, '--device', device]
    if cell:
        args.append('--cell')
    if single:
        args.append('--single')
    return dict(args=args, backend=backend, model=model, single=single)


def install_target(backend):
    """install-mlip.sh argument for a missing environment."""
    from p4vasp.mlip_launcher import ENVIRONMENTS
    return backend if backend in ENVIRONMENTS else 'mace'


def thin(count, limit=MAX_FRAMES):
    if count <= limit:
        return list(range(count))
    return sorted({round(i*(count-1)/(limit-1)) for i in range(limit)})


class StepGeometry:
    """Index the GUI worker's complete records without loading a long trajectory."""

    def __init__(self, folder, natoms):
        self.path = folder/'optimizer.bin'
        self.size = (natoms + 3) * 24
        self.count = self.path.stat().st_size // self.size

    def __len__(self):
        return self.count

    def __getitem__(self, index):
        if index < 0:
            index += self.count
        if not 0 <= index < self.count:
            raise IndexError(index)
        with self.path.open('rb') as stream:
            stream.seek(index * self.size)
            record = stream.read(self.size)
        if len(record) != self.size:
            raise OSError('Incomplete optimizer frame')
        vectors = [list(v) for v in struct.iter_unpack('<3d', record)]
        return vectors[:3], vectors[3:]


class RelaxTask:
    """Relax one POSCAR text; callback(result, error) from a worker thread.

    result: the relax JSON result plus 'frames' (StepGeometry for live previews,
    otherwise POSCAR texts with 'frame_steps'), 'folder',
    'input_text' and 'warnings'. error mentions install-mlip.sh when the environment is missing.
    """

    def __init__(self, poscar, request, callback, python=None, restart=None, live=False):
        self.live = live and not request.get('single')
        self.restart = restart
        self.backup = None
        self.poscar, self.request, self.callback = poscar, request, callback
        self.python = python
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.process = None
        self.folder = None

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def cancel(self):
        self.cancelled.set()
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                try:
                    self.process.terminate()
                except ProcessLookupError:
                    pass

    def call(self, command):
        from p4vasp.model_worker import launch_options
        with self.lock:
            if self.cancelled.is_set():
                raise RuntimeError('cancelled')
            self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                            encoding='utf-8', errors='replace', **launch_options(command))
        output, stderr = self.process.communicate()
        if self.cancelled.is_set():
            raise RuntimeError('cancelled')
        lines = [line for line in output.splitlines() if line.strip().startswith('{')]
        try:
            return json.loads(lines[-1]), self.process.returncode
        except (IndexError, ValueError):
            raise RuntimeError(tr('The pre-relaxation process gave no result (exit code %s): %s') % (self.process.returncode,
                                                                     (stderr or output).strip()[-400:])) from None

    def run(self):
        result, error = None, None
        try:
            from p4vasp.mlip_launcher import frames_command, relax_command
            from p4vasp.model_worker import bundled_worker
            backend = self.request['backend']
            command = [self.python, '-I', str(relax_script())] if self.python else relax_command(backend)
            if command is None:
                if bundled_worker() is not None:
                    from p4vasp.mlip_launcher import missing_message
                    raise RuntimeError(missing_message(backend))
                raise RuntimeError(tr('This model needs the %s environment, which is not installed yet. Run bash install/install-mlip.sh %s --cpu') % (
                    install_target(backend), install_target(backend)))
            if self.restart is not None:
                from p4vasp.run_backup import backup_mlip
                self.backup = backup_mlip(self.poscar, *self.restart)
            self.folder = Path(tempfile.mkdtemp(prefix='p4v-relax-'))
            source = self.folder/'POSCAR'
            source.write_text(self.poscar, encoding='utf-8')
            response, code = self.call([*command, str(source), *self.request['args'], '--json', '--step-log',
                                        *(['--step-frames'] if self.live else []),
                                        '-o', str(self.folder/'POSCAR_mlip')])
            if code or not response.get('ok'):
                raise RuntimeError(response.get('error') or tr('Pre-relaxation failed.'))
            result = dict(response['result'], warnings=response.get('warnings', []), folder=str(self.folder),
                          input_text=self.poscar)
            if not self.request['single']:
                if self.live:
                    result['frames'] = StepGeometry(self.folder, result['natoms'])
                    if not result['frames']:
                        raise RuntimeError('No complete optimizer frames')
                else:
                    frames, code = self.call([*frames_command(command), result['trajectory']])
                    if code or not frames.get('ok'):
                        raise RuntimeError(tr('Cannot read the relaxation trajectory: %s') % frames.get('error'))
                    result.update(frames=frames['frames'], frame_steps=frames['steps'])
                result['output_text'] = Path(result['output']).read_text(encoding='utf-8')
        except Exception as exc:
            error = tr('Canceled.') if self.cancelled.is_set() else str(exc)
            result = None
            if not self.live:  # live viewer releases its files on the GTK thread
                self.discard()
        self.callback(result, error)

    def progress(self):
        """Tail the optimizer log without blocking on the worker's JSON response."""
        if self.folder is None:
            return ''
        try:
            with (self.folder/'optimizer.log').open('rb') as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell()-65536))
                return stream.read(65536).decode('utf-8', 'replace')
        except OSError:  # starting up, single point, or scratch already removed
            return ''

    def discard(self):
        if self.folder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)


def save_contents(result):
    """Files of 保存到新文件夹: relaxed POSCAR (ready for VASP), the input and the relax record."""
    folder = Path(result['folder'])
    return {'POSCAR': result['output_text'], 'POSCAR_initial': result['input_text'],
            'relax_mlip.traj': (folder/'relax_mlip.traj').read_bytes(),
            'relax_mlip.json': (folder/'relax_mlip.json').read_text(encoding='utf-8')}


def trajectory_frames(path):
    """Run isolated with the model's Python (needs ASE only): POSCAR texts of the trajectory."""
    from io import StringIO
    from ase.io import read, write
    images = read(path, index=':')
    steps = thin(len(images))
    texts = []
    for index in steps:
        stream = StringIO()
        write(stream, images[index], format='vasp', direct=True, sort=False)
        texts.append(stream.getvalue())
    return dict(frames=texts, steps=steps)


if __name__ == '__main__':
    try:
        print(json.dumps(dict(ok=True, **trajectory_frames(sys.argv[1]))))
    except Exception as error:
        print(json.dumps(dict(ok=False, error='%s: %s' % (type(error).__name__, error))))
        sys.exit(1)
