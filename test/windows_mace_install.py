"""Native Windows integration check. Downloads CPU packages, no model weights."""
from pathlib import Path
import os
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
    print('Registered Python paths:', list(manager.windows_python_paths()), flush=True)
    with tempfile.TemporaryDirectory(prefix='p4v-') as temp, \
            patch.object(manager, 'settings_path', return_value=Path(temp)/'settings.json'), \
            patch.dict(os.environ, P4VASP_MACE_PYTHON=''):
        job = manager.Operation(lambda message: print(message, flush=True))
        root = Path(temp)/'MACE test 测试'
        print(job.install('mace', sys.executable, cpu=True, root=root))
        python = manager.selected_python('mace')
        # Runner TEMP can include an 8.3 alias. The manager resolves it.
        actual = Path(python).resolve(strict=True)
        expected = (root / 'environments').resolve(strict=True)
        assert actual.is_relative_to(expected), (actual, expected)
        assert Path(find_python('mace')) == Path(python)
        print(job.run(python, ['-c', """
import torch, sys
from importlib.metadata import version
assert callable(torch.jit.script)
for spec in sys.argv[1:]:
    name, expected = spec.split('==')
    print(name, version(name))
    assert version(name) == expected
""", *package_specs('mace', cpu=True)]))


if __name__ == '__main__':
    main()
