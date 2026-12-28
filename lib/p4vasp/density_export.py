"""Single-frame VASP scalar grids. Run in the ASE worker, without GTK."""
import argparse
import math
import os
from pathlib import Path
import sys
import tempfile

import numpy as np
from ase.io.vasp import read_vasp_configuration
from ase.units import Bohr

KINDS = ('chgcar', 'chg', 'parchg', 'elfcar', 'locpot')


def detect(path):
    name = path.name.lower()
    for kind in KINDS:
        if name == kind or name.startswith((kind + '.', kind + '_', kind + '-')):
            return kind
    return None


def read_grid(path, kind, component):
    """VASP writes x fastest. Charge values are density times cell volume."""
    with path.open(encoding='utf-8', errors='replace') as f:
        atoms = read_vasp_configuration(f)
        volume = atoms.get_volume()
        if not np.isfinite(volume) or volume <= 0 or not np.isfinite(atoms.positions).all():
            raise ValueError('Invalid cell or positions')
        shape = None
        blocks = 0
        moments = 0
        while line := f.readline():
            if not line.strip():
                continue
            # CHGCAR stores PAW occupancies and sometimes atom moments between grids.
            if shape and line.strip().startswith('augmentation occupancies'):
                left = int(line.split()[-1])
                while left > 0:
                    values = f.readline().split()
                    if not values:
                        raise ValueError('Incomplete augmentation block')
                    left -= len(values)
                if left:
                    raise ValueError('Invalid augmentation size')
                continue
            if shape and kind == 'chgcar' and '.' in line and blocks < 4:
                # VASP may print an atom-moment record before a spin grid.
                moments += len(line.split())
                if moments > len(atoms) or not all(math.isfinite(float(x)) for x in line.split()):
                    raise ValueError('Invalid atom moments')
                continue
            if moments and moments != len(atoms):
                raise ValueError('Incomplete atom moments')
            moments = 0
            dims = tuple(map(int, line.split()))
            if shape and dims != shape:
                raise ValueError('Mismatched spin grids')
            shape = dims
            if len(shape) != 3 or min(shape) <= 0 or math.prod(shape) > path.stat().st_size:
                raise ValueError('Invalid grid dimensions')
            size = math.prod(shape)
            flat = np.fromfile(f, dtype=float, count=size, sep=' ')
            if flat.size != size or not np.isfinite(flat).all():
                raise ValueError('Incomplete or invalid grid in ' + path.name)
            blocks += 1
            if blocks == 1:
                data = flat.reshape(shape, order='F')
            elif blocks == 2:
                if component == 'magnetization':
                    data = flat.reshape(shape, order='F')
                elif component in ('up', 'down'):
                    operation = np.add if component == 'up' else np.subtract
                    operation(data, flat.reshape(shape, order='F'), out=data)
                    data *= .5
            del flat
    if moments:
        raise ValueError('Missing grid after atom moments')
    if blocks not in (1, 2, 4):
        raise ValueError('Expected one, two or four VASP grids')
    if component != 'total' and (blocks != 2 or kind in ('locpot', 'elfcar')):
        raise ValueError('Spin selection requires a collinear two-block charge file')
    if kind in ('chgcar', 'chg', 'parchg'):
        data /= volume
    return atoms, data


def subtract(atoms, data, paths, kind, component):
    remaining = np.ones(len(atoms), dtype=bool)
    coords = atoms.get_scaled_positions()
    for path in paths:
        part, grid = read_grid(path, kind, component)
        if grid.shape != data.shape or not np.allclose(part.cell, atoms.cell, rtol=0, atol=1e-6):
            raise ValueError('Cell or FFT grid mismatch: ' + str(path))
        for number, position in zip(part.numbers, part.get_scaled_positions()):
            delta = coords - position
            distance = np.linalg.norm((delta - np.rint(delta)) @ atoms.cell.array, axis=1)
            matches = np.flatnonzero(remaining & (atoms.numbers == number) & (distance < 1e-4))
            if len(matches) != 1:
                raise ValueError('Fragment atom mismatch: ' + str(path))
            remaining[matches[0]] = False
        data -= grid
        del grid
    if remaining.any():
        raise ValueError('Fragments do not cover all atoms')


def write(path, suffix, atoms, data, field, unit, sources, extra=None):
    if suffix == '.cube':
        from ase.io.cube import write_cube
        if unit == 'e/angstrom^3':
            data *= Bohr**3
            unit = 'e/bohr^3'
        elif unit in ('1/angstrom^3', '1/angstrom^1.5'):
            data *= Bohr**(3 if unit.endswith('^3') else 1.5)
            unit = unit.replace('angstrom', 'bohr')
        with path.open('w') as stream:
            write_cube(stream, atoms, data, comment=f'p4vasp {field} [{unit}]')
    elif suffix == '.xsf':
        from ase.io.xsf import write_xsf
        # XSF general grids include the periodic endpoints.
        with path.open('w') as stream:
            stream.write(f'# p4vasp {field} [{unit}]\n')
            write_xsf(stream, [atoms])
            # ASE's grid writer rounds to six decimals. Keep weak differences
            # and generate periodic endpoints one z plane at a time.
            nx, ny, nz = data.shape
            stream.write(f'BEGIN_BLOCK_DATAGRID_3D\n {field}\n BEGIN_DATAGRID_3D_grid\n')
            stream.write(f' {nx+1} {ny+1} {nz+1}\n 0 0 0\n')
            np.savetxt(stream, atoms.cell.array, fmt='%.16g')
            for k in range(nz+1):
                plane = np.pad(data[:, :, k % nz].T, ((0, 1),)*2, mode='wrap')
                np.savetxt(stream, plane, fmt='%.16g')
            stream.write(' END_DATAGRID_3D\nEND_BLOCK_DATAGRID_3D\n')
    else:
        arrays = dict(lattice=atoms.cell.array, positions=atoms.get_scaled_positions(),
                      atomic_numbers=atoms.numbers, grid=np.array(data.shape), origin=np.zeros(3))
        metadata = dict(field=field, units=unit, length_unit='angstrom', coordinates='fractional',
                        axes='xyz', sources='\n'.join(p.name for p in sources))
        key = {'elfcar': 'elf', 'locpot': 'potential'}.get(field, 'density')
        if extra:
            metadata.update(extra)
            if field.startswith(('wave_real_', 'wave_imag_')):
                key = 'amplitude'
        if suffix == '.npz':
            with path.open('wb') as stream:
                np.savez_compressed(stream, **arrays, **metadata, **{key: data})
        else:
            try:
                import h5py
            except ImportError as exc:
                raise ValueError('HDF5 needs h5py. Update the science environment.') from exc
            with h5py.File(path, 'w') as h:
                h.attrs.update(metadata)
                for name, value in arrays.items():
                    h[name] = value
                h.create_dataset(key, data=data, compression='gzip', shuffle=True)


def check_output(output, sources, force):
    suffix = output.suffix.lower()
    if suffix not in ('.npz', '.cube', '.xsf', '.h5', '.hdf5'):
        raise ValueError('Choose .cube, .xsf, .npz, .h5 or .hdf5')
    if output.exists() and any(output.samefile(p) for p in sources):
        raise ValueError('Output must differ from inputs')
    if output.exists() and not force:
        raise FileExistsError('Output exists. Choose a new name or use --force.')


def save_grid(output, sources, force, atoms, data, field, unit, extra=None):
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        write(staged, output.suffix.lower(), atoms, data, field, unit, sources, extra)
        if force:
            os.replace(staged, output)
        else:
            os.link(staged, output)
    finally:
        staged.unlink(missing_ok=True)


def convert(sources, output, kind='auto', component='total', force=False):
    check_output(output, sources, force)
    kinds = {detect(p) for p in sources}
    if kind == 'auto':
        if None in kinds:
            raise ValueError('Unknown filename. Specify the input type with --kind.')
        kind = detect(sources[0])
    if kinds - {None, kind}:
        raise ValueError('Input type conflicts with a VASP filename')
    diff = len(sources) > 1
    if diff and kind not in ('chgcar', 'chg', 'parchg'):
        raise ValueError('chgdiff requires charge densities')
    atoms, data = read_grid(sources[0], kind, component)
    if diff:
        subtract(atoms, data, sources[1:], kind, component)
    unit = {'elfcar': '1', 'locpot': 'eV'}.get(kind, 'e/angstrom^3')
    field = kind if kind in ('elfcar', 'locpot') else ('difference_' if diff else '') + kind + '_' + component
    summary = f'{field} {data.shape}'
    if unit == 'e/angstrom^3':
        summary += f'  integral = {data.mean()*atoms.get_volume():.9g} e'
    save_grid(output, sources, force, atoms, data, field, unit)
    return f'{summary}  ->  {output}'


def main(args):
    try:
        if args[0] == 'wave-preview':
            from p4vasp.wavecar import preview
            return preview(args[1:])
        if args[0] == 'wave':
            from p4vasp.wavecar import main as wave_main
            return wave_main(args[1:])
        return grid_main(args)
    except Exception as error:
        print(str(error) or type(error).__name__, file=sys.stderr)
        return 1


def grid_main(args):
    parser = argparse.ArgumentParser(prog='p4v ' + args[0])
    parser.add_argument('sources', type=Path, nargs=3 if args[0] == 'chgdiff' else 1,
                        help='AB A B in that order' if args[0] == 'chgdiff' else 'VASP grid')
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--kind', choices=('auto', *KINDS), default='auto')
    parser.add_argument('--component', choices=('total', 'up', 'down', 'magnetization'), default='total')
    parser.add_argument('--force', action='store_true', help='replace an existing output')
    print(convert(**vars(parser.parse_args(args[1:]))))
    return 0


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.exit(main(sys.argv[1:]))
