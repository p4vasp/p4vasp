"""Read p4v relaxation files copied together from a calculation directory."""
from io import StringIO
import json
import math
from pathlib import Path

from p4vasp.ase_import import load_structure
from p4vasp.Structure import Structure


class RelaxSequence:
    def __init__(self, path):
        path = Path(path)
        trajectory = path.with_suffix('.traj')
        record = path.with_suffix('.json')
        # Recorded absolute paths often refer to a different machine.
        if not trajectory.is_file():
            raise ValueError(f'Copy {trajectory.name} beside {record.name} to play the relaxation.')
        data = load_structure(trajectory, trajectory=True)
        self.frames = data['frames']
        self.result = None
        self.summary = f'{len(self)} frames'
        if record.is_file():
            try:
                self._read_record(record, data)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
                if path == record:
                    raise ValueError(f'Invalid or mismatched {record.name}: {exc}') from exc
                self.summary += f' · Ignoring invalid or mismatched {record.name}'

    def _read_record(self, record, data):
        doc = json.loads(record.read_text(encoding='utf-8'))
        result = doc['result']
        if (doc['schema'] != 'p4vasp-cli/1' or doc['command'] != 'relax'
                or result['mode'] != 'relax' or result['natoms'] != data['atoms']
                or result['steps'] != len(self)-1 or not isinstance(result['converged'], bool)):
            raise ValueError('Check the calculation type, atom count and step count.')
        energy, force = result['e_final_eV'], result['fmax_final_eV_per_A']
        if not (math.isfinite(energy) and math.isfinite(force)):
            raise ValueError('Invalid energy or force.')
        if data['energy'] is not None and not math.isclose(data['energy'], energy, abs_tol=1e-6):
            raise ValueError('Final energy differs from the trajectory.')
        status = 'converged' if result['converged'] else 'not converged'
        self.summary = (f"{result['model']} · {result['optimizer']} · {result['steps']} steps · {status}\n"
                        f"Final energy {energy:.6f} eV · fmax {force:.4f} eV/Å")
        self.result = result

    def __len__(self):
        return len(self.frames)

    def __getitem__(self, index):
        structure = Structure()
        structure.read(StringIO(self.frames[index]))
        return structure
