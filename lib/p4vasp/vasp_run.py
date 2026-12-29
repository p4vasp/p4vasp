"""Local VASP launcher and job state; no GTK, licensed binaries or potentials."""
import json
import base64
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

INPUTS = ('INCAR', 'POSCAR', 'POTCAR')
OUTPUTS = ('OUTCAR', 'vasprun.xml', 'CONTCAR', 'OSZICAR', 'WAVECAR', 'CHGCAR', 'DOSCAR',
           'vaspout.h5', 'vaspwave.h5', 'PROCAR', 'EIGENVAL', 'CHG', 'LOCPOT', 'XDATCAR')
VARIANTS = ('std', 'gam', 'ncl')
DEFAULTS = dict(program='', mpi='', variant='std', ranks=4, threads=1, folder='')
WINDOWS = os.name == 'nt'


def settings_path():
    return Path.home()/'.p4vasp'/'vasp-run.json'


def load_settings():
    try:
        data = json.loads(settings_path().read_text(encoding='utf-8'))
        saved = dict(DEFAULTS, **{key: value for key, value in data.items() if key in DEFAULTS})
        saved['ranks'] = integer(saved['ranks'], 'MPI processes', 4096)
        saved['threads'] = integer(saved['threads'], 'Threads per process', 256)
        if saved['variant'] not in VARIANTS or any(not isinstance(saved[k], str) for k in ('program', 'mpi', 'folder')):
            return DEFAULTS.copy()
        return saved
    except (OSError, ValueError, AttributeError):
        return DEFAULTS.copy()


def save_settings(settings):
    data = {key: settings.get(key, default) for key, default in DEFAULTS.items()}
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as out:
        json.dump(data, out, indent=2, ensure_ascii=False)
    try:
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def local_path(value):
    value = str(value).strip()
    if not value:
        raise ValueError('Choose an absolute path.')
    if not WINDOWS and re.match(r'^[A-Za-z]:[\\/]', value):
        value = convert_path(value, '-u')
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError('Choose an absolute path: ' + value)
    return path


def convert_path(value, style):
    try:
        return subprocess.check_output(['wslpath', style, str(value)], text=True, timeout=5).strip()
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError('Cannot translate the Windows/WSL path: ' + str(value)) from error


def detect_program():
    for name in ('Run-VASP.cmd', 'vasp_std', 'vasp_std.exe', 'vasp'):
        found = shutil.which(name)
        if found:
            return found
    local = os.environ.get('LOCALAPPDATA')
    roots = [Path(local)] if local else []
    if not WINDOWS:
        roots.append(Path('/mnt/c/Users')/Path.home().name/'AppData/Local')
    for root in roots:
        script = root/'VASP-build/VASP-6.6.1-Win64/Run-VASP.cmd'
        if script.is_file():
            return str(script)
    return ''


def detect_mpi():
    # Keep the launcher choice identical in the form and the native command.
    for name in ('mpiexec', 'mpirun'):
        found = shutil.which(name)
        if found:
            return str(Path(found).absolute())
    return ''


def integer(value, name, maximum):
    try:
        number = int(value)
    except (ValueError, TypeError):
        raise ValueError(name + ' must be an integer.') from None
    if str(value).strip() != str(number) or not 1 <= number <= maximum:
        raise ValueError(name + ' is out of range.')
    return number


def executable(value, fallback):
    found = value or shutil.which(fallback)
    if not found:
        raise ValueError('Choose the executable: ' + fallback)
    path = local_path(found)
    if not path.is_file() or (not WINDOWS and not os.access(path, os.X_OK)):
        raise ValueError('Cannot run: ' + str(path))
    return path


def command(settings, folder):
    variant = settings.get('variant', 'std')
    if variant not in VARIANTS:
        raise ValueError('Choose std, gam or ncl.')
    ranks = integer(settings.get('ranks', 4), 'MPI processes', 4096)
    threads = integer(settings.get('threads', 1), 'Threads per process', 256)
    program = executable(settings.get('program') or detect_program(), 'vasp_std')
    env = dict(os.environ, OMP_NUM_THREADS=str(threads))
    if program.suffix.casefold() in ('.cmd', '.bat'):
        if program.name.casefold() != 'run-vasp.cmd':
            raise ValueError('Select Run-VASP.cmd, or a native VASP executable.')
        if threads != 1:
            raise ValueError('Run-VASP.cmd uses one thread per MPI process.')
        if WINDOWS:
            script = str(program)
            bridge = str(Path(os.environ.get('SystemRoot', r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe')
        else:
            script = convert_path(program, '-m').replace('/', '\\')
            cwd = convert_path(folder, '-m')
            if not re.match(r'^[A-Za-z]:[/\\]', cwd):
                raise ValueError('For Windows VASP from WSL, choose a calculation folder on a Windows drive (/mnt/c/...).')
            cmd = executable(shutil.which('cmd.exe') or '/mnt/c/Windows/System32/cmd.exe', 'cmd.exe')
            bridge = str(executable(str(cmd.parent/'WindowsPowerShell/v1.0/powershell.exe'), 'powershell.exe'))
        if any(char in script for char in '%!"\r\n'):
            raise ValueError('Choose a launcher path without %, !, quotes or newlines.')
        # Passing quoted /c strings through WSL escapes their quotes. Encoded
        # PowerShell avoids that extra parser and preserves Unicode paths.
        invocation = "$ErrorActionPreference='Stop'; & '" + script.replace("'", "''") + "' " + variant + ' ' + str(ranks) + '; exit $LASTEXITCODE'
        encoded = base64.b64encode(invocation.encode('utf-16-le')).decode('ascii')
        return [bridge, '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded], env
    if re.fullmatch(r'vasp_(std|gam|ncl)(\.exe)?', program.name, re.I):
        program = executable(str(program.with_name('vasp_' + variant + program.suffix)), 'vasp_' + variant)
    if not WINDOWS and program.suffix.casefold() == '.exe':
        raise ValueError('For Windows VASP from WSL, select Run-VASP.cmd so Intel MPI and its DLLs are configured.')
    if WINDOWS and program.suffix.casefold() != '.exe':
        raise ValueError('Select Run-VASP.cmd or a native .exe.')
    if ranks == 1:
        return [str(program)], env
    selected = settings.get('mpi') or detect_mpi()
    if not selected:
        raise ValueError('Choose a compatible MPI executable or use one MPI process.')
    mpi = executable(selected, 'mpiexec')
    return [str(mpi), '-n', str(ranks), str(program)], env


def incar_values(folder):
    text = (folder/'INCAR').read_text(encoding='utf-8', errors='replace')
    text = re.sub(r'[!#].*', '', text)
    return {key.upper(): value.strip() for key, value in
            re.findall(r'(?:^|[;\n])\s*([A-Za-z][\w]*)\s*=\s*([^;\n]+)', text)}


def preflight(folder, settings, restart=False):
    folder = local_path(folder)
    if not folder.is_dir():
        raise ValueError('Calculation folder does not exist.')
    required = list(INPUTS)
    if not (folder/'INCAR').is_file():
        raise ValueError('Missing INCAR.')
    values = incar_values(folder)
    if not values.get('KSPACING'):
        required.append('KPOINTS')
    missing = [name for name in required if not (folder/name).is_file() or not (folder/name).stat().st_size]
    if missing:
        raise ValueError('Missing or empty: ' + ', '.join(missing))
    if (folder/'STOPCAR').exists():
        raise ValueError('Remove STOPCAR before starting a new calculation.')
    existing = [name for name in OUTPUTS if (folder/name).exists()]
    if existing and not restart:
        raise ValueError('Existing results: ' + ', '.join(existing) + '. Choose a fresh folder or enable restart.')
    variant = settings.get('variant', 'std')
    if variant != 'ncl' and any(values.get(key, '').upper().strip('. ').startswith('T')
                                for key in ('LSORBIT', 'LNONCOLLINEAR')):
        raise ValueError('LSORBIT/LNONCOLLINEAR requires the ncl variant.')
    if variant == 'gam':
        if values.get('KSPACING') and not (folder/'KPOINTS').is_file():
            raise ValueError('For gam, provide an explicit single-Gamma KPOINTS file.')
        lines = (folder/'KPOINTS').read_text(encoding='utf-8', errors='replace').splitlines()
        valid = False
        try:
            if int(lines[1].strip()) == 0 and lines[2].strip().lower().startswith('g'):
                valid = [int(x) for x in lines[3].split()] == [1, 1, 1]
                if len(lines) > 4 and lines[4].strip():
                    valid = valid and all(float(x) == 0 for x in lines[4].split()[:3])
            elif int(lines[1].strip()) == 1 and lines[2].strip().lower().startswith(('r', 'c')):
                valid = [float(x) for x in lines[3].split()[:3]] == [0, 0, 0]
        except (ValueError, IndexError):
            pass
        if not valid:
            raise ValueError('The gam variant requires a single Gamma point; use std for other meshes.')
    # This first local runner operates on a complete, single calculation folder.
    if int(values.get('IMAGES', '0').split()[0]) > 0:
        raise ValueError('Multi-image NEB runs are not supported by this local runner yet.')
    argv, env = command(settings, folder)
    return folder, argv, env


def now():
    return datetime.now(timezone.utc).isoformat()


class RunSession:
    """App-wide session: changing sidebar pages never kills an active job."""
    def __init__(self):
        self.process = self.folder = self.log = self.record = None
        self.details = {}
        self.preparing = False
        self.restart_message = None

    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self, folder, settings, restart=False):
        self.poll()
        if self.running():
            raise ValueError('A VASP calculation is already running in this p4vasp session.')
        settings = dict(DEFAULTS, **settings)
        folder, argv, env = preflight(folder, settings, restart)
        backup = None
        if restart:
            from p4vasp.run_backup import backup_vasp
            backup = str(backup_vasp(folder))
            # Large copies take time. Check inputs and STOPCAR again before launch.
            folder, argv, env = preflight(folder, settings, restart)
        opts = dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if WINDOWS else dict(start_new_session=True)
        with tempfile.NamedTemporaryFile(dir=folder, prefix='p4vasp-vasp-', suffix='.log', delete=False) as log:
            try:
                process = subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT, **opts)
            except OSError:
                log.close()
                Path(log.name).unlink(missing_ok=True)
                raise
        self.folder, self.process, self.log = folder, process, Path(log.name)
        self.record = self.log.with_suffix('.json')
        self.details = dict(command=argv, program=settings['program'], mpi=settings['mpi'], variant=settings['variant'], ranks=int(settings['ranks']),
                            threads=int(settings['threads']), pid=process.pid, started=now(),
                            folder=str(folder), log=str(self.log), returncode=None, restart=restart, backup=backup)
        self.write_record()

    def write_record(self):
        try:
            self.record.write_text(json.dumps(self.details, indent=2, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass  # A record write failure must not orphan a successfully started job.

    def poll(self):
        if self.process is None:
            return None
        code = self.process.poll()
        if code is not None and 'finished' not in self.details:
            self.details.update(returncode=code, finished=now())
            self.write_record()
        return code

    def stop(self):
        if not self.running():
            raise ValueError('No running calculation.')
        with (self.folder/'STOPCAR').open('x', encoding='ascii') as stream:
            stream.write('LSTOP = .TRUE.\n')
        self.details['stop_requested'] = now()
        self.write_record()

    def tail(self):
        if self.log is None:
            return ''
        with self.log.open('rb') as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell()-65536))
            return stream.read().decode('utf-8', 'replace')


SESSION = RunSession()
