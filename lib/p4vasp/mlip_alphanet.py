"""Official AlphaNet OMA v1 preset for the msc-alphanet 0.1 calculator."""
from pathlib import Path
import tempfile

from p4vasp.mlip_download import verified_file

# Sources listed by the authors in pretrained/OMA/README.md at v0.1.2.
FILES = {
    'checkpoint': ('oma.ckpt', 'https://ndownloader.figshare.com/files/53851139', 19398138,
                   '879a477c09e2dd2614e029aeb352892ad21d0bdf80eaccbee40f47cf888e48c5'),
    'config': ('oma.json', 'https://raw.githubusercontent.com/zmyybc/AlphaNet/'
               'e64b8fe35077f342cb1b08cc71a76d9bd96b3bda/pretrained/OMA/oma.json', 1076,
               '9a8a9c2371435049a1ca12c52fa888a646dd734eb715e27f81548df7826d890d'),
}

PROBE = '''
import math, sys, torch
from ase.build import bulk
from alphanet.config import All_Config
from alphanet.infer.calc import AlphaNetCalculator
calc = AlphaNetCalculator(ckpt_path=sys.argv[1], config=All_Config().from_json(sys.argv[2]),
                          device='cpu', precision='32')
# The calculator loads non-strictly. OMA omits fixed ZBL buffers but no trained weights.
weights = torch.load(sys.argv[1], map_location='cpu', weights_only=True)
if set(dict(calc.model.named_parameters())) - weights.keys():
    sys.exit('Missing trained AlphaNet parameters.')
atoms = bulk('Cu', 'fcc', a=3.61, cubic=True)
atoms.rattle(0.02, seed=4)
atoms.calc = calc
if not math.isfinite(atoms.get_potential_energy()) or not all(map(math.isfinite, atoms.get_forces().flat)):
    sys.exit('Nonfinite AlphaNet energy or forces.')
print('OMA ready')
'''


def prepare(job, python, root):
    job.check_cancelled()
    directory = root/'AlphaNet'
    directory.mkdir(parents=True, exist_ok=True)
    files = {}
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        for key, (name, url, size, digest) in FILES.items():
            path = verified_file(job, directory/name, Path(tmp)/name, url, size, digest)
            files[key] = str(path)
    job.progress('Testing AlphaNet OMA energy and forces on CPU…')
    result = job.run(python, ['-c', PROBE, files['checkpoint'], files['config']], timeout=300)
    if not result.endswith('OMA ready'):
        raise RuntimeError('AlphaNet OMA CPU test failed.')
    job.check_cancelled()
    return files
