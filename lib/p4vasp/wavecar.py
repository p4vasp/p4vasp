"""Read one fixed-record WAVECAR state and sample its pseudo Bloch function."""
import argparse
import math
from pathlib import Path

import numpy as np
from ase.io.vasp import read_vasp_configuration
from p4vasp.wave_header import header

# VASP plane-wave kinetic cutoff convention, 2m / hbar^2 in 1/(eV Å²).
KINETIC = 0.262465831


def record(stream, offset, count, dtype='<f8'):
    stream.seek(offset)
    values = np.fromfile(stream, dtype=dtype, count=count)
    if len(values) != count or not np.isfinite(values).all():
        raise ValueError('Incomplete or non-finite WAVECAR record')
    return values


def indices(cell, k, cutoff):
    # Bound each G component by projecting the cutoff sphere on the direct axes.
    bound = np.linalg.norm(cell, axis=1)*math.sqrt(cutoff*KINETIC)/(2*np.pi) + abs(k)
    if not np.isfinite(bound).all() or math.prod(2*bound+1) > 50_000_000:
        raise ValueError('Invalid or excessive plane-wave search grid')
    axes = [np.r_[0:n+1, -n:0] for n in np.ceil(bound).astype(int)]
    reciprocal = 2*np.pi*np.linalg.inv(cell).T
    x, y, z = axes
    # Iterate z planes, preserving VASP's x-fast ordering including negative G.
    xy = np.column_stack((np.tile(x, len(y)), np.repeat(y, len(x))))
    base = (xy+k[:2]) @ reciprocal[:2]
    planes = []
    for iz in z:
        q = base + (iz+k[2])*reciprocal[2]
        inside = xy[np.einsum('ij,ij->i', q, q) < cutoff*KINETIC]
        planes.append(np.column_stack((inside, np.full(len(inside), iz))))
    return np.concatenate(planes)


def state(path, band, kpoint=1, spin=1, gamma_half='x', expect_state=None):
    with path.open('rb') as f:
        h = header(f)
        cell = np.array(h.cell).reshape(3, 3)
        if np.linalg.det(cell) <= 0:
            raise ValueError('Invalid WAVECAR lattice')
        for key, index, total in [('band', band, h.nb), ('k-point', kpoint, h.nk), ('spin', spin, h.spins)]:
            if not 1 <= index <= total:
                raise ValueError(f'{key} must be in 1..{total}')
        stride = h.info_records + h.nb
        start = (2+((spin-1)*h.nk+kpoint-1)*stride)*h.recl
        count, *point = record(f, start, 4)
        k = np.array(point)
        dtype = np.dtype('<c8' if h.tag in (45200, 53300) else '<c16')
        if count < 1 or count % 1 or count*dtype.itemsize > h.recl:
            raise ValueError('Invalid plane-wave count')
        energy, _, occupation = record(f, start+32+24*(band-1), 3)
        if expect_state is not None:
            from p4vasp.wave_states import verify
            verify(expect_state, (h.nk, h.nb, h.spins), (band, kpoint, spin), point, energy)
        g = indices(cell, k, h.cutoff)
        coeff = record(f, start+(h.info_records+band-1)*h.recl, int(count), dtype).astype(complex)
    mode = 'standard'
    if count == 2*len(g) and h.spins == 1:
        mode = 'spinor'
    elif count != len(g):
        if h.nk != 1 or np.max(abs(k)) > 1e-8 or 2*count-1 != len(g):
            raise ValueError('Plane-wave count does not match cutoff and k-point')
        mode = 'gamma-' + gamma_half
        a, b, c = g.T if gamma_half == 'x' else g.T[::-1]
        g = g[(a > 0) | ((a == 0) & ((b > 0) | ((b == 0) & (c >= 0))))]
        if len(g) != count or np.any(g[0]):
            raise ValueError('Invalid Gamma half-grid')
        coeff[1:] /= math.sqrt(2)
        coeff = np.r_[coeff, coeff[1:].conj()]
        g = np.vstack((g, -g[1:]))
    info = dict(band=band, kpoint=kpoint, spin=spin, k_fractional=k, mode=mode,
                energy_eV=energy, occupation=occupation, cutoff_eV=h.cutoff)
    return cell, g, coeff.reshape(-1, len(g)), info


def sample(cell, g, coeff, info, part, spinor=None):
    if spinor is not None and len(coeff) != 2:
        raise ValueError('Spinor selection requires a noncollinear WAVECAR')
    if len(coeff) == 2 and part != 'density' and spinor is None:
        raise ValueError('Select spinor 1 or 2 for a real or imaginary amplitude')
    if spinor is not None:
        coeff = coeff[[spinor-1]]
    # Resolve differences G-G' as well as the wave itself, including both endpoints.
    shape = tuple(max(5, int(4*n+1)) for n in abs(g).max(axis=0))
    if math.prod(shape) > 32_000_000:
        raise ValueError('FFT grid exceeds the 32 million point memory limit')
    norm = float(np.sum(abs(coeff)**2))
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError('Invalid coefficient norm')
    info.update(spinor=spinor or 0, coefficient_norm_squared=norm)
    result = np.zeros(shape)
    for channel in coeff:
        spectrum = np.zeros(shape, complex)
        spectrum[tuple(g.T)] = channel
        psi = np.fft.ifftn(spectrum, norm='forward')
        del spectrum
        psi /= np.sqrt(np.linalg.det(cell))
        if part == 'density':
            result += abs(psi)**2
        else:
            for axis, (n, k) in enumerate(zip(shape, info['k_fractional'])):
                phase = np.exp(2j*np.pi*k*np.arange(n)/n)
                psi *= phase.reshape(tuple(n if j == axis else 1 for j in range(3)))
            result[:] = psi.real if part == 'real' else psi.imag
        del psi
    return result


def export(path, output, band, kpoint=1, spin=1, part='density', structure=None,
           spinor=None, gamma_half='x', force=False, expect_state=None):
    from p4vasp.density_export import check_output, save_grid

    structure = structure or path.with_name('POSCAR')
    sources = [path, structure]
    check_output(output, sources, force)
    if not structure.is_file():
        raise ValueError('Choose a matching POSCAR or CONTCAR with --structure')
    with structure.open(encoding='utf8', errors='replace') as stream:
        atoms = read_vasp_configuration(stream)
    cell, g, coeff, info = state(path, band, kpoint, spin, gamma_half, expect_state)
    if not np.allclose(cell, atoms.cell, rtol=0, atol=1e-6):
        raise ValueError('Structure cell does not match WAVECAR')
    if part != 'density' and output.suffix.lower() == '.xsf' and np.max(abs(info['k_fractional'])) > 1e-8:
        raise ValueError('Non-Gamma amplitudes are not periodic. Use Cube, NPZ or HDF5.')
    data = sample(cell, g, coeff, info, part, spinor)
    field = f'wave_{part}_b{band}_k{kpoint}_s{spin}'
    if spinor:
        field += f'_spinor{spinor}'
    unit = '1/angstrom^3' if part == 'density' else '1/angstrom^1.5'
    summary = f"{field} {info['mode']} {data.shape}  E = {info['energy_eV']:.8g} eV"
    if part == 'density':
        summary += f'  integral = {data.mean()*np.linalg.det(cell):.9g}'
    save_grid(output, sources, force, atoms, data, field, unit, info)
    return f'{summary}  ->  {output}'


def preview(args):
    # A normalized mean along lattice c, not a density file for calculations.
    path, band, kpoint, spin, expected, half, destination = args
    values = sample(*state(Path(path), int(band), int(kpoint), int(spin), half, expected), 'density')
    plane = values.mean(axis=2).T[::-1]
    peak = plane.max()
    image = np.sqrt(plane/peak)
    colors = np.array([[13, 16, 44], [63, 64, 158], [20, 175, 184], [255, 238, 153]])
    rgb = np.stack([np.interp(3*image, np.arange(4), channel) for channel in colors.T], axis=2)
    with Path(destination).open('xb') as f:
        f.write(f'P6\n{plane.shape[1]} {plane.shape[0]}\n255\n'.encode())
        f.write(rgb.astype('uint8').tobytes())
    return 0


def main(args):
    parser = argparse.ArgumentParser(prog='p4v wave', description='Export one unweighted pseudo Bloch state (1-based indices).',
                                     epilog='Browse without WAVECAR: p4v wave {list,vbm,cbm,homo,lumo,near} EIGENVAL --help')
    parser.add_argument('path', type=Path)
    parser.add_argument('--expect-state', help='EIGENVAL state check generated by the Explorer')
    parser.add_argument('--structure', type=Path, help='matching structure (default: adjacent POSCAR)')
    parser.add_argument('--band', type=int, required=True)
    parser.add_argument('--kpoint', type=int, default=1)
    parser.add_argument('--spin', type=int, default=1)
    parser.add_argument('--spinor', type=int, choices=(1, 2), help='spinor component (default: sum both densities)')
    parser.add_argument('--gamma-half', choices=('x', 'z'), default='x', help='storage axis for Gamma-only files')
    group = parser.add_mutually_exclusive_group()
    for name in ('density', 'real', 'imag'):
        group.add_argument('--'+name, dest='part', action='store_const', const=name)
    parser.set_defaults(part='density')
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--force', action='store_true')
    print(export(**vars(parser.parse_args(args))))
    return 0
