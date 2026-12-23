"""Display presets and periodic coordination geometry. All lengths are in Å."""
from itertools import combinations, product
import math

from p4vasp.periodic_preview import cross, dot, geometry, lattice_point

# Label, sphere multiplier, stick width multiplier, initial bond visibility.
STYLES = {
    'classic': ('Classic', 1., 1., False),
    'ball-stick': ('Ball and Stick', .48, 1.35, True),
    'packing': ('Space Filling', 1.45, 1., False),
    'polyhedra': ('Polyhedra', .38, .7, False),
    'wire': ('Wireframe', .13, 1., True),
    'publication': ('Publication', .55, 1.1, True),
    'custom': ('Custom', .6, 1., True),
}


FINISHES = {'soft': 'Soft gloss', 'matte': 'Matte', 'metal': 'Metallic'}


def preferences(data):
    style = data.get('structure_style', 'classic')
    if not isinstance(style, str) or style not in STYLES:
        style = 'classic'
    def number(key, default, low, high):
        value = data.get(key)
        return value if type(value) in (int, float) and low <= value <= high else default
    finish = data.get('custom_finish')
    if not isinstance(finish, str) or finish not in FINISHES:
        finish = 'soft'
    return (style, number('custom_spheres', .6, .15, 2.),
            number('custom_sticks', 1., .2, 3.), number('face_opacity', .5, .1, 1.), finish)


def shell_faces(vertices):
    """Triangular supporting planes of a tetrahedron or octahedron around zero."""
    if len(vertices) not in (4, 6):
        return []
    faces = []
    for a, b, c in combinations(vertices, 3):
        normal = cross([x-y for x,y in zip(b,a)], [x-y for x,y in zip(c,a)])
        length = math.sqrt(dot(normal, normal))
        if length < 1e-8:
            continue
        normal = tuple(x/length for x in normal)
        height = dot(normal, a)
        if height < 0:
            normal = tuple(-x for x in normal)
            height = -height
        if height > 1e-6 and all(dot(normal, p) < height-1e-6
                                 for p in vertices if p not in (a,b,c)):
            faces.append((a,b,c))
    return faces if len(faces) == 2*len(vertices)-4 else []


def coordination(points, cell, radii, factor, hidden):
    """Find first shells across immediate periodic images, once per base atom.

    Use the same covalent cutoff as the viewer, then exclude neighbors more
    than 20% beyond the closest one. These are visual guides, not bond orders.
    """
    if not points or factor <= 0:
        return {}
    largest = max(radii)
    step = max(1., 2*factor*largest)
    # Normalize translated images before the 3x3x3 periodic search.
    points = geometry(points, cell, (1,1,1))[2]
    bounds = [(min(axis),max(axis)) for axis in zip(*points)]
    def key(p):
        return tuple(math.floor(x/step) for x in p)
    bins = {}
    for i,p in enumerate(points):
        if i not in hidden:
            bins.setdefault(key(p), []).append(i)
    result = {}
    shifts = [lattice_point(cell, image) for image in product((-1,0,1), repeat=3)]
    for i,p in enumerate(points):
        if i in hidden:
            continue
        neighbors = []
        reach = factor*(radii[i]+largest)
        for shift in shifts:
            center = tuple(x-y for x,y in zip(p,shift))
            if any(x < low-reach or x > high+reach for x,(low,high) in zip(center,bounds)):
                continue
            ranges = [range(math.floor((x-reach)/step), math.floor((x+reach)/step)+1)
                      for x in center]
            for bucket in product(*ranges):
                for j in bins.get(bucket, ()):
                    v = tuple(x-y for x,y in zip(points[j],center))
                    d = math.sqrt(dot(v,v))
                    if .2 < d < factor*(radii[i]+radii[j]):
                        neighbors.append((d,v))
        if len(neighbors) >= 4:
            cutoff = min(neighbors)[0]*1.2
            faces = shell_faces([v for d,v in neighbors if d <= cutoff])
            if faces:
                result[i] = faces
    return result
