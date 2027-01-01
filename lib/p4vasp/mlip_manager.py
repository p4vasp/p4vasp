"""Per-user MLIP environments. All Python and model imports run in child processes."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading

from p4vasp.mlip_models import model_files, CHECKPOINTS
from p4vasp.mlip_packages import IMPORTS, PACKAGES, install_packages, package_specs
from p4vasp.model_worker import launch_options, scientific_python


def settings_path():
    return Path.home()/'.p4vasp'/'mlip.json'


def settings():
    try:
        data = json.loads(settings_path().read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError('Invalid MLIP settings')
    return data


def _save(key, value):
    data = settings()
    if value:
        data[key] = value
    else:
        data.pop(key, None)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as out:
        json.dump(data, out, indent=2)
    try:
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def application_dir():
    # A PyInstaller build keeps its data in _internal, inside the replaced folder.
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    import p4vasp
    return Path(p4vasp.p4vasp_home).resolve()


def default_root():
    return application_dir().parent/'p4vasp_mlips'


def install_root():
    try:
        value = settings().get('install_root')
        if isinstance(value, str) and Path(value).is_absolute():
            return Path(value)
    except (ValueError, OSError):
        pass
    return default_root()


def check_location(path):
    app = application_dir()
    path = path.resolve()
    if path == app or app in path.parents:
        raise ValueError('Choose a folder outside p4vasp. An update could delete files here.')
    if app.parent in path.parents:
        first = path.relative_to(app.parent).parts[0]
        if first.casefold().startswith(app.name.casefold() + '.previous-'):
            raise ValueError('Choose a folder outside the p4vasp update backups.')
    return path


def validate_root(value):
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError('Enter an absolute MLIP folder path.')
    root = check_location(path)
    environments = check_location(root/'environments')
    for directory in (root, environments):
        if directory.exists() and not directory.is_dir():
            raise ValueError('Expected a folder: ' + str(directory))
    return root


def set_install_root(value):
    root = validate_root(value) if value else default_root()
    _save('install_root', None if root == default_root() else str(root))
    return root


def selected_python(backend):
    try:
        value = settings().get('python.' + backend)
        if isinstance(value, str) and Path(value).is_absolute() and Path(value).is_file():
            return value
    except (ValueError, OSError):
        pass
    return None


def forget_python(backend):
    _save('python.' + backend, None)


def save_files(model, files):
    paths = model_files(model, **files) if files else {}
    if 'config' in paths:
        if not isinstance(json.loads(Path(paths['config']).read_text(encoding='utf-8')), dict):
            raise ValueError('AlphaNet requires a JSON object.')
    _save('files.' + model, paths)
    return paths


def saved_files(model):
    try:
        value = settings().get('files.' + model, {})
        if isinstance(value, dict):
            return {k: v for k, v in value.items() if k in ('checkpoint', 'config') and isinstance(v, str)}
    except (ValueError, OSError):
        pass
    return {}


def model_root(python):
    # A per-install destination may differ from the global preference.
    if python:
        envs = Path(python).parent.parent.parent
        if envs.name == 'environments':
            return envs.parent
    return install_root()


def discover_files(model, python=None, root=None):
    """Prefer a remembered selection. Never guess between multiple models."""
    if model not in CHECKPOINTS:
        return {}
    saved = saved_files(model)
    if saved:
        try:
            return model_files(model, **saved)
        except (ValueError, OSError, TypeError):
            pass
    folder = {'dpa-4': 'DPA4', 'dpa-3': 'DPA3', 'alphanet': 'AlphaNet'}[model]
    directory = (root or model_root(python))/folder
    try:
        files = [p for p in directory.iterdir() if p.is_file() and not p.name.startswith('.')]
        candidates = [p for p in files if p.suffix in CHECKPOINTS[model]]
        if len(candidates) != 1:
            return {}
        config = None
        if model == 'alphanet':
            configs = [p for p in files if p.suffix == '.json']
            if len(configs) != 1:
                return {}
            config = configs[0]
        return model_files(model, candidates[0], config)
    except (ValueError, OSError):
        return {}


# Use the same check for automatic discovery and manual Browse selections.
BOOTSTRAP_CHECK = """
import sys, sysconfig
if not sys.version_info[:2] == (3,12):
    sys.exit("Choose Python 3.12 with venv and pip. Selected Python: " + sys.version.split()[0])
if sys.platform == "win32" and (sys.implementation.name != "cpython" or sysconfig.get_platform() != "win-amd64"):
    sys.exit("Choose the 64-bit x64 Windows version of CPython 3.12.")
try:
    import venv, ensurepip
except ImportError:
    sys.exit("Choose a full Python 3.12 installation with venv and pip.")
print(sys.base_prefix)
"""


def windows_python_paths():
    """Official CPython installations, including custom destinations outside PATH."""
    try:
        import winreg
    except ImportError:
        return
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"Software\Python\PythonCore\3.12\InstallPath",
                                0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                try:
                    value = winreg.QueryValueEx(key, "ExecutablePath")[0]
                except FileNotFoundError:
                    value = str(Path(winreg.QueryValueEx(key, "")[0]) / "python.exe")
                if isinstance(value, str) and Path(value).is_absolute():
                    yield Path(value)
        except OSError:
            continue


def bootstrap_usable(path):
    """Check the install runtime in isolation, without importing model packages."""
    if not path:
        return False
    try:
        python = external_python(path)
        command = [python, '-I', '-X', 'utf8', '-c', BOOTSTRAP_CHECK]
        result = subprocess.run(command, capture_output=True, encoding='utf-8', timeout=3,
                                **launch_options(command))
        if result.returncode:
            return False
        runtime = Path(result.stdout.strip().splitlines()[-1])
        return runtime.is_absolute() and bool(check_location(runtime))
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return False


def bootstrap_python():
    candidates = []
    if os.name == 'nt':
        candidates.extend(windows_python_paths())
        for base in (Path.home()/'AppData'/'Local'/'Programs'/'Python', Path(os.environ.get('ProgramFiles', r'C:\Program Files'))):
            candidates.append(base/'Python312'/'python.exe')
    candidates.append(shutil.which('python3.12'))
    # The science environment may use Python 3.14 even when the installer has
    # already created a compatible p4vasp Conda environment elsewhere.
    relative = 'python.exe' if os.name == 'nt' else 'bin/python'
    for name in ('anaconda3', 'miniconda3', 'miniforge3', 'mambaforge'):
        candidates.append(Path.home()/name/'envs'/'p4vasp'/relative)
    registry = Path.home()/'.conda'/'environments.txt'
    try:
        candidates.extend(Path(line.strip())/relative for line in registry.read_text(encoding='utf-8').splitlines() if line.strip())
    except (OSError, UnicodeError):
        pass
    candidates.extend((scientific_python('ase'),
                       shutil.which('python') if os.name == 'nt' else shutil.which('python3')))
    seen = set()
    for path in candidates:
        if not path or str(path) in seen or 'WindowsApps' in str(path):
            continue
        seen.add(str(path))
        if bootstrap_usable(path):
            return str(path)
    return ''


def external_python(path):
    # Keep the venv symlink intact. Resolving it selects the base interpreter.
    python = Path(path).expanduser()
    if not python.is_absolute() or not python.is_file():
        raise ValueError('Select the full path to a trusted Python executable.')
    return str(python)


# Credentials are supplied on stdin only. No remote error text is returned to GTK.
AUTH = """
import sys
from huggingface_hub import HfApi, login
token = sys.stdin.read().strip() or None
api = HfApi(endpoint='https://huggingface.co')
api.auth_check('facebook/UMA', token=token)
if token:
    login(token=token, add_to_git_credential=False)
    api.auth_check("facebook/UMA")
"""


class Operation:
    """One cancellable operation. Call from a worker thread."""
    def __init__(self, progress):
        self.progress = progress
        self.cancelled = threading.Event()
        self.process = None

    def cancel(self):
        self.cancelled.set()
        process = self.process
        if process is not None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass

    def check_cancelled(self):
        if self.cancelled.is_set():
            raise RuntimeError('Canceled.')

    def run(self, python, args, *, secret=None, timeout=180):
        self.check_cancelled()
        command = [external_python(python), '-I', '-X', 'utf8', *args]
        opts = launch_options(command)
        env = opts['env']
        for key in ('PYTHONHOME', 'PYTHONPATH', 'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER'):
            env.pop(key, None)
        env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
        env['GIT_TERMINAL_PROMPT'] = '0'
        env['PIP_NO_INPUT'] = '1'
        if secret is not None:
            if secret and (env.get('HF_TOKEN') or env.get('HUGGING_FACE_HUB_TOKEN')):
                raise ValueError('An environment token overrides saved login. Check access instead.')
            env['HF_ENDPOINT'] = 'https://huggingface.co'
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, **opts) as proc:
            self.process = proc
            try:
                if self.cancelled.is_set():
                    proc.terminate()
                output = proc.communicate((secret or '').encode(), timeout=timeout)[0]
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise RuntimeError('Operation timed out.') from None
            finally:
                self.process = None
        self.check_cancelled()
        if secret is not None:
            if proc.returncode:
                raise RuntimeError('UMA access failed. Check the license approval, token, network and huggingface_hub version.')
            return 'UMA access verified.'
        text = output.decode('utf-8', 'replace').strip()
        if proc.returncode:
            detail = re.sub(r'https?://\S+|hf_[\w-]+', '[redacted]', text[-800:])
            raise RuntimeError(detail or f'Python exited with code {proc.returncode}')
        return text

    def verify(self, backend, python):
        self.progress('Checking model imports…')
        package = re.match(r'[\w.-]+', package_specs(backend)[1]).group()
        code = ('from importlib.metadata import version\nimport ase, torch\n' + IMPORTS[backend] +
                f'\nprint("{package}", version("{package}"), "· PyTorch", torch.__version__, '
                '"· CUDA" if torch.cuda.is_available() else "· CPU")')
        output = self.run(python, ['-c', code])
        if not output or not output.splitlines()[-1].startswith(package + ' '):
            raise ValueError('The selected interpreter returned no version information.')
        return output.splitlines()[-1]

    def connect(self, backend, python):
        python = external_python(python)
        status = self.verify(backend, python)
        self.check_cancelled()
        _save('python.' + backend, python)
        return status

    def check(self, backend, python=None):
        if python is None:
            for candidate in dict.fromkeys((scientific_python('ase'), bootstrap_python())):
                if not candidate:
                    continue
                try:
                    status = self.connect(backend, candidate)
                except (RuntimeError, OSError, ValueError):
                    self.check_cancelled()
                    continue
                python = candidate
                break
            else:
                return dict(installed=False, update=None, message='Not installed. Click Install.')
        else:
            try:
                status = self.verify(backend, python)
            except (RuntimeError, OSError, ValueError) as error:
                self.check_cancelled()
                return dict(installed=False, update=None, message='Environment check failed: ' + str(error))
        self.progress('Checking package versions…')
        from p4vasp.mlip_versions import CHECK_CODE
        try:
            result = json.loads(self.run(python, ['-c', CHECK_CODE, package_specs(backend)[1]], timeout=45))
        except (RuntimeError, ValueError, OSError):
            self.check_cancelled()
            result = dict(update=None, message='Online version check unavailable; try Check again.')
        result['installed'] = True
        result['message'] = status + '\n' + result['message']
        return result

    def install(self, backend, base, cpu=True, root=None, version=None):
        if backend not in PACKAGES:
            raise ValueError('Unknown backend')
        root = validate_root(install_root() if root is None else root)
        self.progress('Checking Python 3.12…')
        # A venv still depends on its base Python after the app is replaced.
        runtime = self.run(base, ['-c', BOOTSTRAP_CHECK])
        if not runtime.strip() or not Path(runtime.strip().splitlines()[-1]).is_absolute():
            raise ValueError('Unable to locate the base Python installation.')
        check_location(Path(runtime.strip().splitlines()[-1]))
        environments = root/'environments'
        environments.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix=backend+'-', dir=environments))
        try:
            self.progress('Creating an isolated environment…')
            self.run(base, ['-m', 'venv', str(folder)])
            python = str(folder/('Scripts/python.exe' if os.name == 'nt' else 'bin/python'))

            def run(args):
                self.progress('Installing packages…' if args[0] == '-m' else 'Checking PyTorch…')
                return self.run(python, args, timeout=3600)

            install_packages(backend, cpu, run, version=version)
            self.progress('Checking dependencies…')
            self.run(python, ['-m', 'pip', 'check'])
            return self.connect(backend, python)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def prepare_dpa3(self, python, root=None):
        from p4vasp.mlip_dpa3 import prepare
        path = prepare(self, python, validate_root(root or model_root(python)))
        self.check_cancelled()
        save_files('dpa-3', dict(checkpoint=str(path)))
        return 'DPA-3 Omat24 ready'

    def prepare_oma(self, python, root=None):
        from p4vasp.mlip_alphanet import prepare
        files = prepare(self, python, validate_root(root or model_root(python)))
        save_files('alphanet', files)
        return 'AlphaNet OMA ready · ' + files['checkpoint']

    def prepare_oc20m(self, python, root=None):
        from p4vasp.mlip_dpa4 import prepare
        path = prepare(self, python, validate_root(root or model_root(python)))
        self.check_cancelled()
        save_files('dpa-4', dict(checkpoint=str(path)))
        return 'OC20M ready on CPU · ' + str(path)

    def auth(self, python, token=''):
        return self.run(python, ['-c', AUTH], secret=token.strip(), timeout=60)
