"""Browse EIGENVAL without GTK, NumPy or a WAVECAR."""
import argparse
import csv
from dataclasses import dataclass, field
import gzip
import math
from pathlib import Path
import re
import sys
from typing import NamedTuple, Optional


class State(NamedTuple):
    band: int
    kpoint: int
    spin: int
    energy: float
    occupation: float


@dataclass
class Spectrum:
    path: Path
    nb: int
    spins: int
    points: list
    states: list
    ef: Optional[float]
    reference: str
    labels: dict = field(default_factory=dict)

    def at(self, band, kpoint, spin):
        if not (1 <= band <= self.nb and 1 <= spin <= self.spins and 1 <= kpoint <= len(self.points)):
            raise ValueError('State outside EIGENVAL dimensions')
        return self.states[((kpoint-1)*self.nb+band-1)*self.spins+spin-1]

    def expected(self, state):
        values = (len(self.points), self.nb, self.spins, state.band, state.kpoint, state.spin,
                  *self.points[state.kpoint-1][:3], state.energy)
        return ','.join(map(str, values))

    def command(self, state):
        b, k, s = state[:3]
        return (f'p4v wave WAVECAR --band {b} --kpoint {k} --spin {s} --density '
                f'--expect-state {self.expected(state)} -o wave_b{b}_k{k}_s{s}.cube')


def verify(expected, dims, selection, point, energy):
    fields = numbers(expected.split(','))
    if (len(fields) != 10 or fields[:6] != (*dims, *selection)
            or any(abs(x-y) > 2e-6 for x, y in zip(fields[6:9], point))
            or abs(energy-fields[-1]) > 1e-4):
        raise ValueError('WAVECAR does not match the selected EIGENVAL state. Check the calculation files.')


def numbers(tokens):
    values = tuple(float(x.replace('D','E')) for x in tokens)
    if not all(map(math.isfinite, values)):
        raise ValueError('Non-finite electronic data')
    return values


def text_file(path):
    opener = gzip.open if path.suffix == '.gz' else open
    return opener(path, 'rt', encoding='utf-8-sig', errors='replace')


def fermi_level(folder, override):
    if override is not None:
        if not math.isfinite(override):
            raise ValueError('Invalid Fermi energy')
        return override, 'manual'
    for name in ('DOSCAR', 'DOSCAR.gz'):
        path = folder/name
        if path.is_file():
            with text_file(path) as f:
                lines = [f.readline() for _ in range(6)]
            try:
                return numbers(lines[-1].split())[3], name
            except (IndexError, ValueError):
                pass
    out = folder/'OUTCAR'
    if out.is_file():
        # Bound the fallback read even for multi-GB calculations.
        with out.open('rb') as f:
            f.seek(max(0, out.stat().st_size-2**20))
            matches = re.findall(rb'E-fermi\s*:\s*([-+0-9.eE]+)', f.read())
        if matches:
            return numbers([matches[-1].decode()])[0], 'OUTCAR'
    return None, '—'


def point_labels(folder, points):
    # Only attach line-mode labels if every interpolated point agrees in order.
    labels = {i:'Γ' for i, p in enumerate(points, 1) if max(map(abs,p[:3])) < 1e-8}
    try:
        with (folder/'KPOINTS').open(encoding='utf-8-sig') as f:
            _, count, mode, basis = [f.readline().strip() for _ in range(4)]
            n = int(count.split()[0])
            if not mode.lower().startswith('l') or not basis.lower().startswith('r') or n < 2:
                return labels
            ends = []
            for line in f:
                if line.strip():
                    words = line.replace('!', ' ').split()
                    xyz = numbers(words[:3])
                    if len(xyz) != 3:
                        return labels
                    name = words[3] if len(words)>3 else ''
                    ends.append((xyz, name))
        if len(ends)%2 or len(ends)//2*n != len(points):
            return labels
        additions = {}
        for j, ((a, first), (b, last)) in enumerate(zip(ends[::2], ends[1::2])):
            for i in range(n):
                point = points[j*n+i]
                if any(abs(x+(y-x)*i/(n-1)-z)>2e-6 for x,y,z in zip(a,b,point)):
                    return labels
            for index, label in ((j*n+1, first), ((j+1)*n, last)):
                if label and label[0].isalpha() and index not in labels:
                    additions[index] = label
        labels.update(additions)
    except (OSError, ValueError, IndexError):
        pass
    return labels


def load(path, fermi=None):
    path = Path(path).expanduser()
    if path.is_dir():
        path = path/'EIGENVAL'
    states, points = [], []
    with text_file(path) as stream:
        head = [stream.readline().split() for _ in range(6)]
        if len(head[0]) < 4 or len(head[5]) != 3:
            raise ValueError('Invalid EIGENVAL header')
        spins = int(head[0][3])
        nk, nb = map(int, head[5][1:])
        if spins not in (1, 2) or min(nk, nb) < 1:
            raise ValueError('Invalid EIGENVAL dimensions')
        lines = (line.split() for line in stream if line.strip())
        for k in range(1, nk+1):
            point = numbers(next(lines, []))
            if len(point) != 4:
                raise ValueError(f'Missing k-point {k}')
            points.append(point)
            for b in range(1, nb+1):
                row = next(lines, [])
                if len(row) != 1+2*spins or int(row[0]) != b:
                    raise ValueError(f'Invalid EIGENVAL band or missing occupations at k-point {k}, band {b}')
                values = numbers(row[1:])
                for s in range(spins):
                    states.append(State(b, k, s+1, values[s], values[s+spins]))
        if next(lines, None):
            raise ValueError('Unexpected extra EIGENVAL records')
    return Spectrum(path, nb, spins, points, states, *fermi_level(path.parent, fermi),
                    labels=point_labels(path.parent, points))


def edges(spec, spin=None):
    """Conservative sampled gap. Do not round smeared states into a band gap."""
    full = 2 if spec.spins == 1 and any(s.occupation > 1.5 for s in spec.states) else 1
    top, bottom = -math.inf, math.inf
    occupied = [0]*len(spec.points)
    for s in spec.states:
        if spin and spin != s.spin:
            continue
        if abs(s.occupation-full) <= 1e-3:
            top = max(top, s.energy)
            occupied[s.kpoint-1] += 1
        elif abs(s.occupation) <= 1e-3:
            bottom = min(bottom, s.energy)
        else:
            return None, 'Partial occupations'
    if not math.isfinite(bottom-top):
        return None, 'Missing occupied or empty states'
    if min(occupied) != max(occupied) or bottom-top <= 1e-5:
        return None, 'No resolved gap'
    high = {s.kpoint for s in spec.states if (not spin or s.spin == spin) and abs(s.energy-top) <= 1e-5}
    low = {s.kpoint for s in spec.states if (not spin or s.spin == spin) and abs(s.energy-bottom) <= 1e-5}
    kind = 'same k' if high & low else 'different k'
    return (top, bottom), f'Sampled gap {bottom-top:.5g} eV ({kind})'


def select(spec, action='list', emin=None, emax=None, spin=None, element='', orbital='', minimum=0):
    if spin and spin > spec.spins:
        raise ValueError('Spin channel unavailable')
    bounds, note = edges(spec, spin)
    target = None
    if action in ('vbm','cbm','homo','lumo'):
        if not bounds:
            raise ValueError(note)
        target = bounds[int(action in ('cbm','lumo'))]
    if action == 'near' or emin is not None or emax is not None:
        if spec.ef is None:
            raise ValueError('E−Ef needs DOSCAR or a manual Fermi energy')
        if action == 'near':
            emin = -1 if emin is None else emin
            emax = 1 if emax is None else emax
        if any(v is not None and not math.isfinite(v) for v in (emin, emax)) or (
                emin is not None and emax is not None and emin > emax):
            raise ValueError('Invalid energy window')
    rows = [s for s in spec.states if (not spin or spin == s.spin)
            and (target is None or abs(s.energy-target) <= 1e-5)
            and (emin is None or s.energy-spec.ef >= emin-1e-10)
            and (emax is None or s.energy-spec.ef <= emax+1e-10)]
    if not 0 <= minimum <= 100 or (minimum and not (element or orbital)):
        raise ValueError('Select an element or orbital and a percentage from 0 to 100')
    scores = {}
    if element or orbital:
        scores = projections(spec, element, orbital)
        rows = [s for s in rows if scores[s] >= minimum]
    return rows, scores, note


def projections(spec, element, orbital):
    """Stream the first (charge) table per band, ignoring phase and spin-vector tables."""
    folder = spec.path.parent
    symbols = None
    if element:
        from p4vasp.potcar import poscar_text_species
        with (folder/'POSCAR').open(encoding='utf-8-sig') as f:
            names, counts = poscar_text_species(''.join(f.readline() for _ in range(7)))
        symbols = [name.split('_')[0].lower() for name, count in zip(names,counts) for _ in range(count)]
        if element.lower() not in symbols:
            raise ValueError('Element not in POSCAR')
    path = folder/'PROCAR'
    if not path.exists() and (folder/'PROCAR.gz').is_file():
        path = folder/'PROCAR.gz'
    scores = {}
    spin = k = ions = 0
    pending = None
    with text_file(path) as stream:
        for line in stream:
            line = line.strip()
            if line.startswith('# of k-points'):
                nk, nb, ions = map(int, re.findall(r':\s*(\d+)', line))
                if (nk,nb) != (len(spec.points),spec.nb) or ions < 1 or (symbols and len(symbols) != ions):
                    raise ValueError('PROCAR dimensions do not match')
            elif line.startswith('k-point'):
                prefix, coords = line.split(':',1)
                k = int(prefix.split()[1])
                if k == 1:
                    spin += 1
                xyz = numbers(re.findall(r'[-+]?\d*\.\d+(?:[Ee][-+]?\d+)?', coords.split('weight')[0]))
                if not 1 <= k <= len(spec.points) or len(xyz) != 3 or any(
                        abs(a-b) > 2e-6 for a,b in zip(xyz,spec.points[k-1])):
                    raise ValueError('PROCAR k-point mismatch')
            elif line.startswith('band '):
                pending = spec.at(int(line.split()[1]), k, spin)
                if pending in scores or 'energy' not in line or abs(
                        float(line.split('energy')[1].split()[0])-pending.energy) > 1e-4:
                    raise ValueError('PROCAR band energy mismatch')
            elif pending and line.startswith('ion '):
                labels = line.lower().split()[1:]
                if not ions or not labels or labels[-1] != 'tot':
                    raise ValueError('Unsupported PROCAR table')
                orb = orbital.lower()
                columns = [i for i,v in enumerate(labels[:-1]) if not orb or v == orb
                           or (orb in ('p','d','f') and v.startswith(orb))
                           or (orb == 'd' and v in ('x2-y2','x2y2','z2'))]
                if not columns:
                    raise ValueError('Orbital not in PROCAR')
                selected = total = 0.
                for index in range(ions):
                    row = next(stream, '').split()
                    if len(row) != len(labels)+1 or int(row[0]) != index+1:
                        raise ValueError('Incomplete PROCAR table')
                    weights = numbers(row[1:-1])
                    total += sum(weights)
                    if not symbols or symbols[index] == element.lower():
                        selected += sum(weights[i] for i in columns)
                scores[pending] = 100*selected/total if total > 0 else 0.
                pending = None
    if len(scores) != len(spec.states):
        raise ValueError('Incomplete PROCAR or spin mismatch')
    return scores


COLUMNS = ('Band','k-point','Spin','E (eV)','E−Ef (eV)','Occ.','kx','ky','kz','Weight','Proj. %','Label')


def display(spec, s, scores):
    return tuple(map(str, (s.band,s.kpoint,s.spin,f'{s.energy:.6f}',
                           '' if spec.ef is None else f'{s.energy-spec.ef:.6f}',f'{s.occupation:.6g}',
                           *spec.points[s.kpoint-1], f'{scores[s]:.3f}' if s in scores else '',
                           spec.labels.get(s.kpoint, ''))))


def summary(spec, note, count, translate=str):
    ef = '—' if spec.ef is None else f'{spec.ef:.6g} eV ({spec.reference})'
    if note.startswith('Sampled gap'):
        note = note.replace('Sampled gap', translate('Sampled gap')).replace('same k',translate('same k')).replace('different k',translate('different k'))
    else:
        note = translate(note)
    return (f"{translate('Band')} × {spec.nb}   k × {len(spec.points)}   {translate('Spin')} × {spec.spins}"
            f"   Ef {ef}   {note}   [{count}]")


def save_csv(path, spec, rows, scores):
    with open(path, 'x', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(display(spec, s, scores) for s in rows)


def save_script(path, spec, rows, half='x'):
    if not rows:
        raise ValueError('No states selected')
    with Path(path).open('x', encoding='utf-8', newline='\n') as f:
        f.write('#!/usr/bin/env bash\nset -euo pipefail\n')
        for s in rows:
            f.write(spec.command(s)+' --gamma-half '+half+'\n')


def main(args):
    parser = argparse.ArgumentParser(prog='p4v wave '+args[0])
    parser.add_argument('path', type=Path, nargs='?', default=Path('EIGENVAL'))
    for name in ('emin','emax','fermi','min-percent'):
        parser.add_argument('--'+name, type=float, default=0 if name=='min-percent' else None)
    parser.add_argument('--spin', type=int, choices=(1,2))
    parser.add_argument('--element', default='')
    parser.add_argument('--orbital', default='')
    parser.add_argument('--csv', type=Path)
    parser.add_argument('--gamma-half', choices=('x','z'), default='x')
    parser.add_argument('--script', type=Path, help='write checked extraction commands for the selected rows')
    opts = parser.parse_args(args[1:])
    try:
        spec = load(opts.path, opts.fermi)
        rows, scores, note = select(spec, args[0], opts.emin, opts.emax, opts.spin,
                                    opts.element, opts.orbital, opts.min_percent)
        print(summary(spec, note, len(rows)))
        if opts.csv:
            save_csv(opts.csv, spec, rows, scores)
        if opts.script:
            save_script(opts.script, spec, rows, opts.gamma_half)
        if not (opts.csv or opts.script):
            print('\t'.join(COLUMNS))
            for s in rows:
                print('\t'.join(display(spec, s, scores)))
    except (OSError, ValueError, EOFError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0
