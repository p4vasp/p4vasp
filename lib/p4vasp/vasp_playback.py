"""Read completed VASP ionic steps off the GTK thread, without requiring ASE."""
import math
from xml.etree import ElementTree as ET

from p4vasp.Structure import Structure, physical_geometry
from p4vasp.util import ParseException
from p4vasp.xdatcar import XdatcarSequence

READ_ERRORS = (OSError, ValueError, IndexError, KeyError, TypeError, ArithmeticError, ParseException, ET.ParseError)


def geometry(structure):
    positions, cell = physical_geometry(structure)
    if not positions or not all(math.isfinite(x) for row in positions + cell for x in row):
        raise ValueError('Invalid structure geometry')
    return positions, cell


def xml_steps(path, template):
    """Read only calculation/structure, excluding initialpos and finalpos duplicates."""
    stack = []
    with path.open('rb') as stream:
        for event, node in ET.iterparse(stream, events=('start', 'end')):
            if event == 'start':
                stack.append(node)
                continue
            stack.pop()
            parent = stack[-1] if stack else None
            if node.tag == 'structure' and parent is not None and parent.tag == 'calculation':
                basis = node.findall("./crystal/varray[@name='basis']/v")
                positions = node.findall("./varray[@name='positions']/v")
                if len(basis) != 3 or len(positions) != len(template):
                    raise ValueError('Incomplete XML geometry')
                vectors = [list(map(float, (v.text or '').split())) for v in basis + positions]
                if any(len(v) != 3 for v in vectors):
                    raise ValueError('Incomplete XML vector')
                frame = Structure(template)
                frame.scaling = [1.]
                frame.coordinates = 'Direct'
                for i, vector in enumerate(vectors[:3]):
                    for j, value in enumerate(vector):
                        frame.basis[i][j] = value
                frame.updateRecipBasis()
                for i, vector in enumerate(vectors[3:]):
                    frame[i] = vector
                yield geometry(frame)
            if parent is not None and not any(e.tag == 'structure' for e in stack):
                parent.remove(node)


def trajectory(paths, template):
    """Return numbered Cartesian steps. Bound the preview and retain both ends."""
    limit = max(2, min(300, 150000 // len(template)))
    if 'XDATCAR' in paths:
        try:
            seq = XdatcarSequence(paths['XDATCAR'])
            if len(seq) >= 2:
                count = min(len(seq), limit)
                frames = []
                for i in range(count):
                    index = round(i * (len(seq)-1) / (count-1))
                    frame = seq[index]
                    if len(frame) != len(template):
                        raise ValueError('Atom count changed')
                    if i == 0:
                        for atom in range(len(frame)):
                            symbol = frame.getRecordForAtom(atom).element.strip()
                            expected = template.getRecordForAtom(atom).element.strip()
                            if symbol and expected and symbol != expected:
                                raise ValueError('Unexpected XDATCAR atom order')
                    frames.append(('XDATCAR · %d' % (index+1), geometry(frame)))
                return frames
        except READ_ERRORS:
            pass
    if 'vasprun.xml' in paths:
        frames, stride, last = [], 1, None
        try:
            for i, data in enumerate(xml_steps(paths['vasprun.xml'], template)):
                last = ('vasprun.xml · %d' % (i+1), data)
                if i % stride == 0:
                    frames.append(last)
                    if len(frames) > limit:
                        frames = frames[::2]
                        stride *= 2
        except READ_ERRORS:
            pass  # a stopped job may have complete steps before an unfinished XML tail
        if frames and frames[-1] is not last:
            frames.append(last)
        if len(frames) >= 2:
            return frames
    return []
