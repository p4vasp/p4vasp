"""Read just the two WAVECAR header records, also available without NumPy."""
from dataclasses import dataclass
import math
import os
import struct


@dataclass(frozen=True)
class Header:
    recl: int
    spins: int
    tag: int
    nk: int
    nb: int
    cutoff: float
    cell: tuple
    info_records: int


def header(stream):
    def numbers(offset, count):
        stream.seek(offset)
        raw = stream.read(count*8)
        if len(raw) != count*8:
            raise ValueError('Incomplete WAVECAR header')
        data = struct.unpack(f'<{count}d', raw)
        if not all(map(math.isfinite, data)):
            raise ValueError('Invalid WAVECAR header')
        return data

    size = os.fstat(stream.fileno()).st_size
    recl, spins, tag = numbers(0, 3)
    if tag not in (45200, 45210, 53300, 53310) or spins not in (1, 2):
        raise ValueError('Unsupported WAVECAR precision tag or spin count')
    if recl < 96 or recl > size//2 or recl % 8:
        raise ValueError('Invalid WAVECAR record size')
    recl = int(recl)
    nk, nb, cutoff, *cell = numbers(recl, 12)
    if nk % 1 or nb % 1 or min(nk, nb) < 1 or cutoff <= 0:
        raise ValueError('Invalid WAVECAR dimensions or cutoff')
    nk, nb = int(nk), int(nb)
    info_records = ((4+3*nb)*8 + recl-1)//recl
    if (2+(info_records+nb)*nk*int(spins))*recl > size:
        raise ValueError('Truncated WAVECAR or unsupported record layout')
    return Header(recl, int(spins), int(tag), nk, nb, cutoff, tuple(cell), info_records)
