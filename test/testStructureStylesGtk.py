"""Offscreen Show toolbar, geometry, PNG, and personal settings regression."""
import copy
from pathlib import Path
import sys
import time
import gc
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from p4vasp import general_settings
from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.structure_window import CairoStructureWindow, PreviewViewControls
from p4vasp.gtk3.structure_view import StructureView
from p4vasp.gtk3.style_picker import save_canvas
from p4vasp.structure_styles import STYLES, preferences

def pump():
    end = time.monotonic()+.12
    while time.monotonic()<end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.005)

def check(folder):
    Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
    owner = SimpleNamespace(system=None)
    window = CairoStructureWindow(owner, embedded=True)
    owner._cairo_window = window
    host = Gtk.OffscreenWindow()
    host.set_size_request(520, 500)
    host.add(window.widget)
    view = window.view
    data = dict(positions=[[0,0,0],[2,2,2],[2,2,0],[2,0,2],[0,2,2]],
                cell=[[4,0,0],[0,4,0],[0,0,4]], symbols=['Sr','Ti','O','O','O'],
                radii=[1.95,1.6,.66,.66,.66],colors=[[.2,.7,.5],[.1,.4,.9]]+[[.9,.2,.1]]*3)
    original = copy.deepcopy(data)
    view.set_data(data)
    view.zoom = 1.
    camera = copy.deepcopy((view.pan,view.rotation,view.zoom))
    host.show_all()
    pump()
    tools = window.view_tools
    assert view.display_style == 'classic' and not view.show_bonds
    for button in (tools.style_button,tools.sphere_button,tools.bond_toggle,tools.cell_repeat_button):
        assert button.get_mapped() and button.get_allocated_width()>0
    # Offscreen GTK cannot size native popovers on all backends. Map the
    # actual menu contents on a second offscreen surface to check allocation.
    popover = tools.style_button.get_popover()
    menu = popover.get_child()
    popover.remove(menu)
    pane = Gtk.OffscreenWindow()
    pane.add(menu)
    pane.show()
    pump()
    assert all(r.get_mapped() and r.get_allocated_height()>1 for r in tools.style_choices.values())
    sizes, widths, faces, material = tools.style_controls
    view.selected.setSelection([(1,0,0,0)])
    images = set()
    for key in STYLES:
        tools.style_choices[key].set_active(True)
        pump()
        assert sizes.get_mapped() == widths.get_mapped() == material.get_mapped() == (key=='custom')
        assert faces.get_mapped() == (key=='polyhedra')
        assert view.display_style == key and view.show_bonds == STYLES[key][3]
        assert preferences(general_settings.load(refresh=True))[0] == key
        path = folder/(key+'.png')
        save_canvas(view,path)
        images.add(path.read_bytes())
        if key == 'polyhedra':
            assert len(view.shells[1]) == 8, view.shells.keys()
            view.hidden.add(2)
            assert not list(view.extra_objects())
            view.hidden.clear()
        if key == 'wire':
            tools.bond_toggle.set_active(False)
            assert not view.show_bonds
    assert len(images)==len(STYLES),len(images)
    assert (view.pan,view.rotation,view.zoom)==camera and data==original
    assert list(view.selected.getAtoms())==[1]
    view.selected.setSelection([])
    sizes.set_value(.85)
    widths.set_value(1.8)
    material.set_active_id('metal')
    popover.emit('closed')
    assert (view.sphere_multiplier,view.stick_multiplier,view.finish)==(.85,1.8,'metal')
    pane.destroy()
    preview = StructureView(owner)
    toolbar = PreviewViewControls(preview).createTools()
    assert preview.display_style=='custom' and toolbar.bond_toggle.get_active()
    assert (preview.sphere_multiplier,preview.stick_multiplier,preview.finish)==(.85,1.8,'metal')
    toolbar.destroy()
    host.destroy()
    pump()

with tempfile.TemporaryDirectory() as directory, patch.object(Path, 'home', return_value=Path(directory)):
    general_settings.load(refresh=True)
    errors=[]
    with patch.object(sys, 'excepthook', lambda *args:errors.append(args)):
        check(Path(directory))
    if errors:
        raise errors[0][1].with_traceback(errors[0][2])
    gc.collect()
    general_settings.load(refresh=True)
print('Offscreen structure styles passed')
