"""Package choices shared by install/install-mlip.sh and the desktop manager.

This file also runs with an isolated venv Python. Keep dependencies stdlib-only.
"""
import subprocess
import sys
import re


PACKAGES = {
    # e3nn 0.4.x imports torch.jit.script, removed from PyTorch 2.16.
    'mace': ('torch<2.16', 'mace-torch'),
    'fairchem': ('torch', 'fairchem-core', 'huggingface-hub>=0.36'),
    'orb': ('torch==2.11.0', 'orb-models==0.7.0'),
    'sevennet': ('torch==2.8.0', 'sevenn==0.13.0'),
    'mattersim': ('torch==2.8.0', 'mattersim==1.2.5'),
    'chgnet': ('torch', 'chgnet==0.4.2'),
    'deepmd': ('torch', 'deepmd-kit[torch]==3.2.1'),
    'alphanet': ('torch==2.9.1', 'msc-alphanet==0.1.3'),
    # Use the same pinned source without requiring git on the desktop PATH.
    'matris': ('torch==2.11.0',
               'matris @ https://github.com/HPC-AI-Team/MatRIS/archive/'
               'bd6307bd1d37dbf741ed586f44ae41a3a52ced19.zip'
               '#sha256=dc21942e28129f9ba1499e2c227d99502b711c3523663a4238ada4b2b0d90931'),
}

# Keep the Windows manager and its update check on the tested MACE stack.
# Require the explicit CPU wheel so pip cannot select a different build.
WINDOWS_MACE = ('torch==2.15.0', 'mace-torch==0.3.17', 'e3nn==0.4.4', 'ase==3.30.0')


def package_specs(backend, cpu=False):
    if backend == 'mace' and sys.platform == 'win32':
        torch, *rest = WINDOWS_MACE
        return (torch + '+cpu' if cpu else torch, *rest)
    return (*PACKAGES[backend], 'ase')


IMPORTS = {
    'mace': 'from mace.calculators import mace_mp',
    'fairchem': 'from fairchem.core import FAIRChemCalculator, pretrained_mlip',
    'orb': ('from orb_models.forcefield.pretrained import orb_v3_conservative_inf_omat\n'
            'from orb_models.forcefield.inference.calculator import ORBCalculator'),
    'sevennet': 'from sevenn.calculator import SevenNetCalculator',
    'mattersim': 'from mattersim.forcefield import MatterSimCalculator',
    'chgnet': 'from chgnet.model.dynamics import CHGNetCalculator',
    'deepmd': 'from deepmd.calculator import DP',
    'alphanet': 'from alphanet.config import All_Config\nfrom alphanet.infer.calc import AlphaNetCalculator',
    'matris': 'from matris.applications.base import MatRISCalculator',
}


def install_packages(backend, cpu, run, version=None):
    """run takes arguments following python -I and returns captured text."""
    packages = package_specs(backend, cpu)
    if version is not None:
        spec = packages[1]
        pin = re.search(r'==([^,; ]+)', spec)
        if (' @ ' in spec or not re.fullmatch(r'[0-9][A-Za-z0-9.!+_-]*', version)
                or (pin and pin.group(1) != version)):
            raise ValueError('Unsupported model package version.')
        name = re.match(r'[\w.-]+(?:\[[\w,-]+\])?', spec).group()
        packages = (packages[0], name + '==' + version, *packages[2:])
    pip = ['-m', 'pip', 'install', '--disable-pip-version-check', '--no-input']
    run([*pip, '--upgrade', 'pip'])
    cpu = cpu and sys.platform != 'darwin'
    if cpu:
        pip += ['--extra-index-url', 'https://download.pytorch.org/whl/cpu']
    if backend == 'alphanet':
        run([*pip, packages[0], 'numpy==1.26.4'])
        variant = run(['-c', 'import torch; print("cu"+torch.version.cuda.replace(".","") '
                        'if torch.version.cuda else "cpu")']).strip().splitlines()[-1]
        run([*pip, '--only-binary=:all:', '--no-index', '--find-links',
             f'https://data.pyg.org/whl/torch-2.9.0+{variant}.html', 'torch-scatter'])
    if backend == 'mace' and sys.platform == 'win32':
        pip += ['--timeout', '60', '--retries', '5', '--prefer-binary']
    run([*pip, *packages])
    if cpu:
        run(['-c', 'import torch, sys; sys.exit(0 if "+cpu" in torch.__version__ '
             'else "Expected CPU PyTorch, got "+torch.__version__)'])


if __name__ == '__main__':
    def execute(args):
        cmd = [sys.executable, '-I', *args]
        if args[0] == '-c':
            return subprocess.check_output(cmd, text=True)
        subprocess.run(cmd, check=True)

    install_packages(sys.argv[1], '--cpu' in sys.argv[2:], execute)
