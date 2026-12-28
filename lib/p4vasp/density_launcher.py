"""One worker command for the desktop and headless grid exporters."""
from pathlib import Path
import subprocess
import sys

from p4vasp.model_worker import bundled_worker, scientific_python, launch_options


def run(args, capture=False):
    worker = bundled_worker()
    if worker:
        command = [str(worker), '--density', *args]
    else:
        python = scientific_python('ase')
        if not python:
            raise ValueError('Run bash install/install-science.sh to enable grid export.')
        script = Path(__file__).with_name('density_export.py')
        command = [python, '-I', '-X', 'utf8', str(script), *args]
    opts = launch_options(command)
    if capture:
        opts.update(capture_output=True, encoding='utf-8', errors='replace')
    else:
        opts.pop('creationflags', None)
    return subprocess.run(command, **opts)


def main(args):
    try:
        return run(args).returncode
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
