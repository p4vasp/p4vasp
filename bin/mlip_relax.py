#!/usr/bin/env python3
"""Relax or single-point a structure with a machine-learned force field (ASE calculator).

Usually started as `p4v relax POSCAR --model mace-mp-medium`; see doc/mlip-relax-zh.md.
Runs with the Python of the model's own environment (install/install-mlip.sh) and isolated
(-I), so it cannot import p4vasp. Models:
  mace-mp-<name>   MACE foundation models via mace_mp(model=<name>), e.g. mace-mp-medium,
                   mace-mp-medium-mpa-0, mace-mp-medium-omat-0; or mace-file:/path/x.model
  uma-*, esen-*    Meta FAIR Chemistry models (fairchem-core), need --task, e.g.
                   uma-s-1p1 --task oc20; weights are gated on Hugging Face
  orb-v3, sevennet, mattersim, chgnet, matris   pretrained potentials
  dpa-3, dpa-4     --checkpoint frozen.pth (DPA-3) or frozen.pt2 (DPA-4)
  alphanet         --checkpoint model.ckpt --config model.json
  emt              ASE EMT test potential (Cu, Ag, Au, Ni, Pd, Pt, Al, H, C, N, O); tests only
Model energies are not VASP energies: use the result as a starting structure for VASP.
Selective dynamics (F F F) is kept as fixed atoms. Outputs are never replaced without --force.
"""
import argparse
import contextlib
import inspect
import json
import math
import os
from pathlib import Path
import sys
import time

if getattr(sys, 'frozen', False):
    from p4vasp.mlip_models import PRESETS, model_files
else:
    # Load just the stdlib-only registry without adding the checkout to sys.path.
    import runpy
    registry = runpy.run_path(str(Path(__file__).resolve().parents[1]/'lib/p4vasp/mlip_models.py'))
    PRESETS, model_files = registry['PRESETS'], registry['model_files']

SCHEMA = 'p4vasp-cli/1'  # same envelope as lib/p4vasp/cli_json.py (this script runs isolated with -I)
FAIRCHEM_PREFIXES = ('uma-', 'esen-', 'eqv2-')
FAIRCHEM_TASKS = ('oc20', 'omat', 'omol', 'odac', 'omc')
DEFAULT_MODEL = 'mace-mp-medium'


def clean(value):
    if isinstance(value, float): return value if math.isfinite(value) else None
    if isinstance(value, dict): return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [clean(v) for v in value]
    if isinstance(value, Path): return str(value)
    if hasattr(value, 'item') and not isinstance(value, (str, bytes)): return clean(value.item())
    return value


def emit(result=None, error=None, files=(), warnings=()):
    data = dict(schema=SCHEMA, command='relax', ok=error is None, result=result,
                files=[str(Path(f).resolve()) for f in files], warnings=list(warnings))
    if error is not None: data['error'] = str(error)
    print(json.dumps(clean(data), ensure_ascii=False, allow_nan=False))


def backend_of(model):
    if model in PRESETS: return PRESETS[model][1]
    if model == 'emt': return 'emt'
    if model.startswith('mace-'): return 'mace'
    if model.startswith(FAIRCHEM_PREFIXES): return 'fairchem'
    raise ValueError(f'Unknown model {model!r}. See p4v relax --help for supported models.')


@contextlib.contextmanager
def stdout_to_stderr(enabled):
    """Keep stdout clean for the JSON object: library chatter (also from C code) goes to stderr."""
    if not enabled:
        yield
        return
    sys.stdout.flush()
    saved = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


def pick_device(device):
    if device != 'auto': return device
    try:
        import torch
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    except ImportError:
        return 'cpu'


def missing(backend):
    return RuntimeError(f'This Python ({sys.executable}) has no {backend} installation. '
                        f'Run: bash install/install-mlip.sh {backend}')


def preset_calculator(model, device, files):
    from importlib.metadata import version, PackageNotFoundError
    _, backend, distribution = PRESETS[model]
    try:
        release = version(distribution)
    except PackageNotFoundError as error:
        raise missing(backend) from error
    info = dict(backend=distribution, backend_version=release, device=device, **files)
    if model == 'orb-v3':
        from orb_models.forcefield import pretrained
        from orb_models.forcefield.inference.calculator import ORBCalculator
        network, adapter = pretrained.orb_v3_conservative_inf_omat(device=device, precision='float32-high')
        calc = ORBCalculator(network, atoms_adapter=adapter, device=device)
        info['preset'] = 'orb_v3_conservative_inf_omat'
    elif model == 'sevennet':
        from sevenn.calculator import SevenNetCalculator
        calc = SevenNetCalculator(model='7net-0', device=device)
        info['preset'] = '7net-0'
    elif model == 'mattersim':
        from mattersim.forcefield import MatterSimCalculator
        calc = MatterSimCalculator(device=device, load_path='MatterSim-v1.0.0-1M.pth')
        info['preset'] = 'MatterSim-v1.0.0-1M'
    elif model == 'chgnet':
        from chgnet.model.dynamics import CHGNetCalculator
        calc = CHGNetCalculator(use_device=device)
    elif backend == 'deepmd':
        # DeePMD reads DEVICE on import. This process handles a single job.
        os.environ['DEVICE'] = device
        from deepmd.calculator import DP
        calc = DP(files['checkpoint'])
    elif model == 'alphanet':
        from alphanet.config import All_Config
        from alphanet.infer.calc import AlphaNetCalculator
        calc = AlphaNetCalculator(ckpt_path=files['checkpoint'], device=device, precision='32',
                                  config=All_Config().from_json(files['config']))
    elif model == 'matris':
        from matris.applications.base import MatRISCalculator
        calc = MatRISCalculator(model='matris_10m_oam', task='efsm', device=device, mode='torch')
        info['preset'] = 'matris_10m_oam'
    else:
        raise ValueError(f'No calculator for {model}')
    return calc, info


def load_calculator(model, task, device, files=None):
    """Return (calculator, info dict). Imports only the backend that the model needs."""
    backend = backend_of(model)
    if backend == 'emt':
        import ase
        from ase.calculators.emt import EMT
        return EMT(), dict(backend='ase-emt', backend_version=ase.__version__, device='cpu')
    device = pick_device(device)
    if model in PRESETS:
        if device == 'cuda':
            import torch
            if not torch.cuda.is_available():
                raise ValueError('CUDA is unavailable. Choose CPU or Auto.')
        return preset_calculator(model, device, files or {})
    if backend == 'mace':
        try:
            import mace
            from mace.calculators import mace_mp
        except ImportError as error:
            raise missing('mace') from error
        if model.startswith('mace-file:'):
            name = str(Path(model[len('mace-file:'):]).expanduser())
        elif model.startswith('mace-mp-'):
            name = model[len('mace-mp-'):]
        else:
            raise ValueError('MACE models are named mace-mp-<name> (e.g. mace-mp-medium) or mace-file:<path>.')
        calc = mace_mp(model=name, device=device, default_dtype='float64')
        return calc, dict(backend='mace-torch', backend_version=getattr(mace, '__version__', None), device=device)
    try:
        import fairchem.core
        from fairchem.core import FAIRChemCalculator, pretrained_mlip
    except ImportError as error:
        raise missing('fairchem') from error
    # New FAIR Chemistry requires a mode. Older releases default to
    # "default" and may not recognize the newer single_point preset.
    load = pretrained_mlip.get_predict_unit
    mode = inspect.signature(load).parameters.get('inference_settings')
    options = {}
    if mode is not None and mode.default in (None, inspect.Parameter.empty):
        # ASE still iterates, requesting energy and forces for each geometry.
        options['inference_settings'] = 'single_point'
    try:
        predictor = load(model, device=device, **options)
    except Exception as error:
        text = str(error)
        if any(word in text for word in ('401', '403', 'gated', 'GatedRepo', 'token', 'login', 'authenticated')):
            raise RuntimeError(f'Could not download {model}: the weights are gated. Accept the licence on '
                               'https://huggingface.co/facebook/UMA, then run: hf auth login '
                               '(in the fairchem environment). Details: '+text[:300]) from error
        raise
    calc = FAIRChemCalculator(predictor, task_name=task)
    return calc, dict(backend='fairchem-core', backend_version=getattr(fairchem.core, '__version__', None),
                      device=device, **options)


def movable_fmax(atoms):
    """Largest force on atoms that may move (get_forces zeroes FixAtoms)."""
    import numpy as np
    forces = atoms.get_forces()
    if len(forces) == 0: return 0.0
    return float(np.sqrt((forces**2).sum(axis=1)).max())


def fixed_count(atoms):
    from ase.constraints import FixAtoms
    fixed = set()
    for constraint in atoms.constraints:
        if isinstance(constraint, FixAtoms): fixed.update(int(i) for i in constraint.index)
    return len(fixed)


def parser():
    p = argparse.ArgumentParser(prog='p4v relax', description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('input', type=Path, help='structure file readable by ASE (POSCAR, CONTCAR, vasprun.xml, xyz, ...)')
    p.add_argument('--checkpoint', help='trusted frozen DeePMD model or AlphaNet checkpoint')
    p.add_argument('--config', help='matching AlphaNet JSON configuration')
    p.add_argument('--model', type=lambda name: name.lower() if name.lower() in PRESETS else name, default=DEFAULT_MODEL, help=f'force field (default: {DEFAULT_MODEL})')
    p.add_argument('--task', choices=FAIRCHEM_TASKS,
                   help='FAIR Chemistry task head (required for uma-*): oc20 surfaces+adsorbates, '
                        'omat bulk materials, omol molecules, odac MOFs, omc molecular crystals')
    p.add_argument('--fmax', type=float, default=0.05, help='force criterion in eV/Å (default: 0.05)')
    p.add_argument('--steps', type=int, default=500, help='maximum optimizer steps (default: 500)')
    p.add_argument('--optimizer', choices=('BFGS', 'LBFGS', 'FIRE'), default='BFGS', help='ASE optimizer (default: BFGS)')
    p.add_argument('--cell', action='store_true', help='also relax the cell (FrechetCellFilter); for bulk only')
    p.add_argument('--single', action='store_true', help='single point: energy and forces, no relaxation, no files')
    p.add_argument('--device', default='auto', help='auto, cpu or cuda (default: auto)')
    p.add_argument('-o', '--output', type=Path,
                   help='relaxed POSCAR (default: CONTCAR_p4v beside the input); a trajectory and a JSON record are written beside it, '
                        'with POSCAR/CONTCAR in the name replaced by relax (CONTCAR_p4v -> relax_p4v.traj, relax_p4v.json)')
    p.add_argument('--force', action='store_true', help='replace existing outputs')
    p.add_argument('--step-frames', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--step-log', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--json', action='store_true', help='print one JSON object (schema p4vasp-cli/1) instead of text')
    return p


def check_options(args):
    backend = backend_of(args.model)
    args.files = model_files(args.model, args.checkpoint, args.config)
    if args.model in PRESETS and args.device not in ('auto', 'cpu', 'cuda'):
        raise ValueError('Choose --device auto, cpu or cuda.')
    if backend == 'fairchem' and args.task is None:
        raise ValueError(f'{args.model} needs --task ({", ".join(FAIRCHEM_TASKS)}); oc20 for slabs with adsorbates, '
                         'omat for bulk, omol for molecules.')
    if backend != 'fairchem' and args.task is not None:
        raise ValueError('--task is only used by FAIR Chemistry models (uma-*, esen-*).')
    if args.fmax <= 0 or args.steps < 0:
        raise ValueError('--fmax must be positive and --steps not negative.')
    if args.single and args.cell:
        raise ValueError('--single and --cell cannot be combined.')
    if not args.input.is_file():
        raise FileNotFoundError(f'No such structure file: {args.input}')


def companion(name):
    """CONTCAR_p4v -> relax_p4v: ASE reads any file name containing POSCAR/CONTCAR as VASP."""
    for word in ('POSCAR', 'CONTCAR'):
        name = name.replace(word, 'relax')
    return name


def outputs(args):
    if args.single: return None, None, None
    output = (args.output or args.input.resolve().parent/'CONTCAR_p4v').expanduser()
    traj, meta = output.with_name(companion(output.name)+'.traj'), output.with_name(companion(output.name)+'.json')
    if output.resolve() == args.input.resolve():
        raise ValueError('The output would replace the input; choose another -o.')
    if not args.force:
        for path in (output, traj, meta):
            if path.exists() or path.is_symlink():
                raise FileExistsError(f'Output already exists: {path} (use --force to replace)')
    return output, traj, meta


def run(args, say):
    import ase
    from ase.io import read, write
    check_options(args)
    output, traj_path, meta_path = outputs(args)
    atoms = read(str(args.input))
    natoms, fixed = len(atoms), fixed_count(atoms)
    if args.task == 'omol':
        atoms.info.setdefault('charge', 0)
        atoms.info.setdefault('spin', 1)
    say(f'Loading {args.model}{" ("+args.task+")" if args.task else ""} ...')
    calc, info = load_calculator(args.model, args.task, args.device, args.files)
    atoms.calc = calc
    start = time.time()
    e_initial, f_initial = float(atoms.get_potential_energy()), movable_fmax(atoms)
    result = dict(input=str(args.input.resolve()), formula=atoms.get_chemical_formula(mode='metal'),
                  natoms=natoms, fixed_atoms=fixed, model=args.model, task=args.task, **info,
                  ase_version=ase.__version__, mode='single point' if args.single else 'relax',
                  e_initial_eV=e_initial, fmax_initial_eV_per_A=f_initial)
    if args.single:
        result.update(e_eV=e_initial, fmax_eV_per_A=f_initial, seconds=round(time.time()-start, 2))
        return result, []
    import ase.optimize
    from ase.io.trajectory import Trajectory
    target = atoms
    if args.cell:
        from ase.filters import FrechetCellFilter
        target = FrechetCellFilter(atoms)
    with contextlib.ExitStack() as stack:
        log = '-' if say.loud else None
        if args.step_log:
            log = stack.enter_context(output.with_name('optimizer.log').open('x', encoding='utf-8', buffering=1))
        optimizer = getattr(ase.optimize, args.optimizer)(target, logfile=log)
        trajectory = stack.enter_context(Trajectory(str(traj_path), 'w', atoms))
        optimizer.attach(trajectory.write, interval=1)
        if args.step_frames:
            # Fixed-size records: three cell vectors, then Cartesian positions.
            # Use the real atoms even when FrechetCellFilter adds cell coordinates.
            frames = stack.enter_context(output.with_name('optimizer.bin').open('xb'))

            def record_step():
                frames.write(atoms.cell.array.astype('<f8', copy=False).tobytes())
                frames.write(atoms.positions.astype('<f8', copy=False).tobytes())
                frames.flush()

            optimizer.attach(record_step, interval=1)
        converged = bool(optimizer.run(fmax=args.fmax, steps=args.steps))
    write(str(output), atoms, format='vasp', direct=True, sort=False)
    result.update(output=str(output.resolve()), trajectory=str(traj_path.resolve()), optimizer=args.optimizer,
                  cell_relaxed=args.cell, fmax_target_eV_per_A=args.fmax, max_steps=args.steps,
                  steps=int(optimizer.get_number_of_steps()), converged=converged,
                  e_final_eV=float(atoms.get_potential_energy()), fmax_final_eV_per_A=movable_fmax(atoms),
                  volume_A3=float(atoms.get_volume()) if atoms.pbc.all() else None,
                  seconds=round(time.time()-start, 2))
    meta_path.write_text(json.dumps(clean(dict(schema=SCHEMA, command='relax', result=result)), indent=2)+'\n')
    result['metadata'] = str(meta_path.resolve())
    return result, [output, traj_path, meta_path]


class Say:
    def __init__(self, loud): self.loud = loud
    def __call__(self, text):
        if self.loud: print(text, flush=True)


def main(argv=None):
    args = parser().parse_args(argv)
    say = Say(not args.json)
    warnings = [f'Energies are from the {args.model} model, not from VASP: do not mix them with VASP energies.']
    try:
        with stdout_to_stderr(args.json):
            result, files = run(args, say)
    except KeyboardInterrupt:
        if args.json: emit(error='Interrupted.', warnings=warnings)
        else: print('Interrupted; any trajectory written so far is kept.', file=sys.stderr)
        return 130
    except Exception as error:  # model back ends raise many types; report them all the same way
        message = f'{type(error).__name__}: {error}' if not isinstance(error, (ValueError, RuntimeError, OSError)) else str(error)
        if args.json: emit(error=message, warnings=warnings)
        else: print(f'p4v relax failed: {message}', file=sys.stderr)
        return 1
    if result['mode'] == 'relax' and not result['converged']:
        warnings.append(f'Not converged in {result["steps"]} steps (fmax {result["fmax_final_eV_per_A"]:.3f} eV/Å).')
    if args.json:
        emit(result, files=files, warnings=warnings)
        return 0
    if result['mode'] == 'single point':
        print(f'{result["formula"]}: E = {result["e_eV"]:.6f} eV, fmax = {result["fmax_eV_per_A"]:.4f} eV/Å '
              f'({result["fixed_atoms"]} fixed atoms excluded)')
    else:
        state = 'converged' if result['converged'] else 'NOT converged'
        print(f'{state} after {result["steps"]} steps: E {result["e_initial_eV"]:.6f} → {result["e_final_eV"]:.6f} eV, '
              f'fmax {result["fmax_final_eV_per_A"]:.4f} eV/Å')
        print(f'Saved {result["output"]}\n      {result["trajectory"]}\n      {result["metadata"]}')
    for text in warnings:
        print('Note: '+text, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
