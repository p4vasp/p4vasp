import unittest
from p4vasp.structure_styles import coordination, preferences, shell_faces


class StructureStyles(unittest.TestCase):
    def test_preferences(self):
        self.assertEqual(preferences({}), ('classic', .6, 1., .5, 'soft'))
        self.assertEqual(preferences(dict(structure_style=[], custom_spheres=True,
            custom_sticks=-2, face_opacity=float('nan'), custom_finish=5)), preferences({}))

    def test_tetrahedron_and_flat_sites(self):
        tetra = [(1,1,1),(1,-1,-1),(-1,1,-1),(-1,-1,1)]
        self.assertEqual(len(shell_faces(tetra)),4)
        self.assertFalse(shell_faces([(1,0,0),(0,1,0),(-1,0,0),(0,-1,0)]))
        self.assertFalse(shell_faces([(x,y,z+2) for x,y,z in tetra]))
        self.assertFalse(shell_faces(tetra[:3]))

    def test_periodic_and_hidden(self):
        cell = [(4,0,0),(0,4,0),(0,0,4)]
        points = [(2,2,2),(2,2,0),(2,0,2),(12,2,2)]
        def compute(hidden=(), factor=1.2):
            return coordination(points,cell,[1.6,.66,.66,.66],factor,hidden)
        self.assertEqual(len(compute()[0]),8)
        self.assertFalse(compute([2]))
        self.assertFalse(compute([0]))
        self.assertFalse(compute(factor=0))
