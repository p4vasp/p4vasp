"""Resolve cluster backend names and check imports without fetching any weights."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

from p4vasp.mlip_launcher import ENVIRONMENTS, backend_of
from p4vasp.mlip_models import PRESETS

ROOT = Path(__file__).absolute().parents[1]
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


def resolve(spec):
    if spec.lower() == 'all':
        return list(ENVIRONMENTS)
    selected = []
    for name in spec.lower().split(','):
        name = name.strip()
        name = backend_of(name) or name
        if name == 'emt':
            continue  # included with ASE
        if name not in ENVIRONMENTS:
            raise ValueError(f'Unknown model {name!r}. Choose all, emt, mace, fairchem or {", ".join(PRESETS)}.')
        if name not in selected:
            selected.append(name)
    return selected


def verify(full, cpu, backends):
    if full:
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_foreign('cairo')
        from gi.repository import Gtk
        import cairo, _cp4vasp
        from OpenGL import GL, GLU, GLUT
        from p4vasp.ai import sdk
        sdk.use_installed()
        import anthropic
        print('Native extension, GTK3, Cairo, OpenGL and AI SDK imports passed.')
    # Smoke test the actual launcher in a fresh directory without a display or network.
    with tempfile.TemporaryDirectory() as tmp:
        poscar = Path(tmp)/'POSCAR'
        poscar.write_text('Cu\n1\n4 0 0\n0 4 0\n0 0 4\nCu\n2\nDirect\n0 0 0\n.5 .5 .5\n')
        subprocess.run([ROOT/'.cluster/bin/p4v', 'relax', 'POSCAR', '--model', 'emt', '--single'],
                       cwd=tmp, check=True)
    failed = []
    for backend in backends:
        variable, folder = ENVIRONMENTS[backend]
        python = os.environ.get(variable) or ROOT/folder/'bin/python'
        print(f'Checking {backend} with {python}', flush=True)
        code = ('import ase, torch\n' + IMPORTS[backend] +
                '\nprint("Torch", torch.__version__, "CUDA build:", torch.version.cuda)')
        if cpu:
            code += '\nif torch.version.cuda is not None: raise SystemExit("Expected a CPU torch build")'
        try:
            subprocess.run([python, '-I', '-m', 'pip', 'check'], check=True)
            subprocess.run([python, '-I', '-c', code], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f'{backend} check failed: {exc}', file=sys.stderr)
            failed.append(backend)
    if failed:
        raise SystemExit('Failed environment checks: ' + ', '.join(failed))


if __name__ == '__main__':
    if sys.argv[1] == '--resolve':
        try:
            print(*resolve(sys.argv[2]))
        except ValueError as error:
            sys.exit(str(error))
    elif sys.argv[1] == '--verify':
        verify(sys.argv[2] == '1', sys.argv[3] == '1', sys.argv[4:])
    else:
        sys.exit('Use bash install/install_cluster.sh --help')
