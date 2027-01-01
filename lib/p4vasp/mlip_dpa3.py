"""Freeze the general-purpose DPA-3.3-1M branch in the user's DeePMD environment."""
from pathlib import Path
import tempfile

from p4vasp.mlip_download import verified_file

SOURCE = ('https://huggingface.co/deepmodelingcommunity/DPA-3.3-1M/resolve/'
          '3fd3eb72425381bcade321a89b3f77143f8fe128/DPA-3.3-1M.pt')
SHA256 = '36fe440c111108d60cda54aa7d3fccac743794de25abef4d49564b9fb896a55b'
SIZE = 41612295
NAME = 'DPA-3.3-1M-Omat24.pth'

FREEZE = '''
import os, sys
os.environ['DEVICE'] = 'cpu'
os.chdir(sys.argv.pop(1))
from deepmd.main import main
main()
'''

PROBE = '''
import os, sys, math
os.environ['DEVICE'] = 'cpu'
from deepmd.calculator import DP
from ase.build import bulk
atoms = bulk('Cu', 'fcc', a=3.61, cubic=True)
atoms.rattle(0.02, seed=4)
atoms.calc = DP(sys.argv[1])
if not math.isfinite(atoms.get_potential_energy()) or not all(map(math.isfinite, atoms.get_forces().flat)):
    sys.exit('Nonfinite DPA-3 energy or forces.')
print('Omat24 ready')
'''


def prepare(job, python, root):
    job.check_cancelled()
    directory = root/'DPA3'
    directory.mkdir(parents=True, exist_ok=True)
    target = directory/NAME
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        candidate = target
        if not target.is_file():
            source = verified_file(job, directory/'DPA-3.3-1M.pt', Path(tmp)/'download',
                                   SOURCE, SIZE, SHA256)
            job.progress('Preparing DPA-3 Omat24…')
            job.run(python, ['-c', FREEZE, tmp, '--pt', 'freeze', '-c', str(source),
                             '-o', NAME, '--model-branch', 'Omat24'], timeout=900)
            candidate = Path(tmp)/NAME
        job.progress('Testing DPA-3 energy and forces on CPU…')
        result = job.run(python, ['-c', PROBE, str(candidate)], timeout=300)
        if not result.endswith('Omat24 ready'):
            raise RuntimeError('DPA-3 Omat24 CPU test failed.')
        job.check_cancelled()
        if candidate != target:
            if target.exists():
                raise FileExistsError(str(target))
            candidate.rename(target)
    return target
