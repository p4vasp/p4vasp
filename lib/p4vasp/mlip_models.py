"""Optional ASE model presets. Also loaded directly by the isolated -I worker."""
from pathlib import Path

# CLI name -> (desktop label, environment, distribution)
PRESETS = {
    'orb-v3': ('Orb-v3 · conservative OMAT', 'orb', 'orb-models'),
    'sevennet': ('SevenNet · 7net-0', 'sevennet', 'sevenn'),
    'mattersim': ('MatterSim · 1M', 'mattersim', 'mattersim'),
    'chgnet': ('CHGNet', 'chgnet', 'chgnet'),
    'dpa-4': ('DPA-4 · DeePMD', 'deepmd', 'deepmd-kit'),
    'dpa-3': ('DPA-3 · DeePMD', 'deepmd', 'deepmd-kit'),
    'alphanet': ('AlphaNet', 'alphanet', 'msc-alphanet'),
    'matris': ('MatRIS · 10M OAM', 'matris', 'matris'),
}

CHECKPOINTS = {'dpa-3': ('.pth',), 'dpa-4': ('.pt2',), 'alphanet': ('.ckpt', '.pt')}


def model_files(model, checkpoint=None, config=None):
    """Validate before starting a worker, resolving paths before any cwd change."""
    files = {}
    for name, value, suffixes in [('checkpoint', checkpoint, CHECKPOINTS.get(model)),
                                  ('config', config, ('.json',) if model == 'alphanet' else None)]:
        if not suffixes:
            if value:
                raise ValueError(f'{model} does not use --{name}.')
            continue
        if not value or Path(value).suffix not in suffixes:
            raise ValueError(f'{model} requires --{name} ({" or ".join(suffixes)}).')
        path = Path(value).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f'No such {name} file: {path}')
        files[name] = str(path)
    return files
