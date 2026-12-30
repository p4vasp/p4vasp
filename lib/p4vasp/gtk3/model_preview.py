"""Read-only in-page previews for molecular and slab builders."""
from io import StringIO
from math import pi

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.mode_view import ModeView, _show_rotation
from p4vasp.gtk3.structure_view import structure_data
from p4vasp.Structure import Structure


class ModelPreview(Gtk.Stack):
    def __init__(self, *, molecular=False):
        super().__init__()
        self.empty = Gtk.Label(label='Preview 3D')
        self.add_named(self.empty, 'empty')
        self.view = ModeView()
        self.view.wrap_positions = False
        self.view.show_cell = not molecular
        self.view.radius_factor = .5
        if molecular:
            self.view.bond_factor = 1.2
            self.view.default_zoom = 1.2
            self.view.rotation = _show_rotation(.75, -.25)
        else:
            self.view.rotation = _show_rotation(pi/2, 0)  # slab normal points up
        self.initial_rotation = self.view.rotation
        self.add_named(self.view, 'structure')
        self.set_hexpand(True)
        self.set_vexpand(True)

    def clear(self):
        self.set_visible_child(self.empty)
        self.view.data = None

    def load(self, poscar):
        structure = Structure()
        structure.read(StringIO(poscar))
        self.view.rotation = self.initial_rotation
        self.view.set_data(structure_data(structure))
        self.set_visible_child(self.view)
