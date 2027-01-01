"""Install MatRIS on Windows with no Git or pre-existing MLIP configuration."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from p4vasp import mlip_manager as manager
from p4vasp.mlip_launcher import find_python
from p4vasp.mlip_packages import package_specs


def main():
    if sys.platform != 'win32' or not manager.bootstrap_usable(sys.executable):
        raise SystemExit('Run with Windows CPython 3.12 x64.')
    windows = Path(os.environ['SystemRoot'])
    # GitHub runners include Git. Restrict only the test process and its children.
    env = dict(PATH=os.pathsep.join(map(str, (windows/'System32', windows))),
               P4VASP_MATRIS_PYTHON='', PIP_NO_CACHE_DIR='1')
    with tempfile.TemporaryDirectory(prefix='p4v-') as temp, \
            patch.object(manager, 'settings_path', return_value=Path(temp)/'settings.json'), \
            patch.dict(os.environ, env):
        assert shutil.which('git') is None
        job = manager.Operation(lambda message: print(message, flush=True))
        root = Path(temp)/'MatRIS 测试'
        print(job.install('matris', sys.executable, cpu=True, root=root))
        python = Path(find_python('matris')).resolve(strict=True)
        assert python.is_relative_to((root/'environments').resolve(strict=True))
        spec = package_specs('matris', cpu=True)[1]
        print(job.run(str(python), ['-c', """
import json, shutil, sys
from importlib.metadata import distribution
assert shutil.which('git') is None
source = json.loads(distribution('matris').read_text('direct_url.json'))
digest = source['archive_info']['hashes']['sha256']
assert 'matris @ ' + source['url'] + '#sha256=' + digest == sys.argv[1]
print('Verified MatRIS source ZIP and SHA256 without Git')
""", spec]))


if __name__ == '__main__':
    main()
