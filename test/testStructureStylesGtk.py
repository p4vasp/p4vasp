"""Offscreen Show toolbar, geometry, PNG, and personal settings regression."""
import copy
import math
from pathlib import Path
import sys
import time
import gc
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from p4vasp import general_settings
from p4vasp.gtk3 import Gtk, Gdk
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
    data['masses'] = [87.62, 47.867, 16., 16., 16.]
    original = copy.deepcopy(data)
    view.set_data(data)
    view.zoom = 1.
    camera = copy.deepcopy((view.pan,view.rotation,view.zoom))
    host.show_all()
    pump()
    tools = window.view_tools
    assert view.display_style == 'classic' and not view.show_bonds
    for button in (tools.style_button,tools.sphere_button,tools.bond_toggle,tools.cell_toggle,tools.cell_repeat_button):
        assert button.get_mapped() and button.get_allocated_width()>0
    names = [item.get_name() for row in tools.get_children() for item in row.get_children()]
    from p4vasp.applet.StructureWindowControlApplet import StructureWindowControlApplet
    assert names == [name for group in StructureWindowControlApplet.VIEW_TOOLS for name in group]
    assert names[:4] == ['sphere_size_tool', 'style_tool', 'bonds_button', 'background_button']
    assert names[4:7] == ['cell_button', 'cell_repeat_tool', 'tuc_button']
    for width in (980, 720, 420, 260, 520):
        host.set_size_request(width, 500)
        host.resize(width, 500)
        pump()
        rows = [row for row in tools.get_children() if row.get_mapped()]
        items = [item for row in rows for item in row.get_children()]
        assert [item.get_name() for item in items] == names
        sizes = {(item.get_child().get_allocated_width(), item.get_child().get_allocated_height())
                 for item in items}
        potcar = items[-1]
        assert potcar.get_icon_widget().icon_name == 'potcar' and potcar.get_icon_widget().get_mapped()
        assert 'POTCAR' in potcar.get_accessible().get_name()
        assert 'POTCAR' in potcar.get_child().get_tooltip_text()
        assert len(sizes) == 1, sizes
        assert items[1].get_parent() is items[2].get_parent()
        for item in items:
            row = item.get_parent()
            left = item.translate_coordinates(row, 0, 0)[0]
            assert item.get_mapped() and item.get_allocated_width() > 1
            assert 0 <= left and left + item.get_allocated_width() <= row.get_allocated_width()
    with patch('p4vasp.gtk3.potcar.generate_from_view') as generate:
        potcar.emit('clicked')
        generate.assert_called_once_with(host, owner.system)
    indicator = tools.sphere_button.get_child()
    assert indicator.get_visible_child_name() == 'sphere'
    size_before = tools.sphere_button.get_allocated_width()
    event = Gdk.Event.new(Gdk.EventType.SCROLL)
    event.scroll.direction = Gdk.ScrollDirection.UP
    tools.sphere_button.emit('scroll-event', event)
    pump()
    assert indicator.get_visible_child_name() == 'size'
    assert tools.sphere_button.get_allocated_width() == size_before
    event.scroll.direction = Gdk.ScrollDirection.DOWN
    tools.sphere_button.emit('scroll-event', event)
    deadline = time.monotonic() + 2
    while indicator.get_visible_child_name() != 'sphere' and time.monotonic() < deadline:
        pump()
    assert indicator.get_visible_child_name() == 'sphere'
    assert not set(names).intersection({'zoom_11_button', 'ortho_button', 'persp_button',
                                        'cuc_button', 'showcell_button', 'hidecell_button'})
    assert tools.style_button.get_child().icon_name == 'style'
    assert tools.style_button.get_child().get_mapped()
    assert tools.cell_toggle.get_active() and view.show_cell
    view.zoom = 2.3
    view.pan = (11., -6., 0.)
    tools.cell_toggle.set_active(False)
    assert not view.show_cell and not window.structure_drawer.showcellflag
    assert tools.cell_toggle.get_child().get_tooltip_text() == 'Show Cell'
    window.showCell(True)
    assert tools.cell_toggle.get_active() and tools.cell_toggle.get_child().get_tooltip_text() == 'Hide Cell'
    assert not view.show_bonds
    assert view.zoom == 2.3 and view.pan == (11., -6., 0.)
    view.pan, view.rotation, view.zoom = camera
    # Offscreen GTK cannot size native popovers on all backends. Map the
    # actual menu contents on a second offscreen surface to check allocation.
    assert names.count('rotate_tool') == 1 and tools.rotation_button.get_mapped()
    rotation_menu = tools.rotation_button.get_popover()
    panel = rotation_menu.get_child()
    rotation_menu.remove(panel)
    rotation_host = Gtk.OffscreenWindow()
    rotation_host.add(panel)
    rotation_host.show_all()
    pump()
    reverse, forward = tools.rotation_actions
    step = tools.rotation_step
    assert all(w.get_mapped() for w in [*tools.rotation_axes, step, reverse, forward])
    assert tools.rotation_axes[0].get_active() and step.get_value() == 15.
    assert [b.get_child().icon_name for b in (reverse, forward)] == ['turn_left', 'turn_right']
    assert all(b.get_child().get_mapped() and not b.get_label() for b in (reverse, forward))
    for axis, choice in enumerate(tools.rotation_axes):
        before = view.rotation
        choice.set_active(True)
        degrees = (15., 30., 7.5)[axis]
        step.set_text(str(degrees))
        assert view.rotation == before
        forward.clicked()
        assert step.get_value() == degrees
        assert forward.get_tooltip_text() == f'Rotate {"XYZ"[axis]} · +{degrees:g}°'
        assert reverse.get_tooltip_text().endswith(f'−{degrees:g}°')
        assert all(math.isclose(row[axis], old[axis], abs_tol=1e-12)
                   for row, old in zip(view.rotation, before))
        other = (axis+1)%3
        dot = sum(row[other]*old[other] for row, old in zip(view.rotation, before))
        assert math.isclose(dot, math.cos(math.radians(degrees)), abs_tol=1e-12)
        reverse.clicked()
        assert all(math.isclose(x, y, abs_tol=1e-12) for row, old in zip(view.rotation, before)
                   for x, y in zip(row, old))
        assert choice.get_active() and view.zoom == camera[2] and data == original
    rotation_host.destroy()
    view.pan, view.rotation, view.zoom = camera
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
    preview.set_cell_visible(False)
    toolbar = PreviewViewControls(preview).createTools()
    assert not toolbar.cell_toggle.get_active()
    toolbar.cell_toggle.set_active(True)
    assert preview.show_cell
    assert toolbar.rotation_step.get_value() == 15. and toolbar.rotation_axes[0].get_active()
    background = next(item for row in toolbar.get_children() for item in row.get_children()
                      if item.get_name() == 'background_button')
    assert background.get_icon_widget().icon_name == 'background'
    # Inspect real GTK responses without mapping a native color dialog.
    preview.background = (.1, .2, .3)
    preview.cell_color = (1., 1., 1.)
    with patch.object(Gtk.ColorChooserDialog, 'show_all', lambda dialog: None):
        for response in (Gtk.ResponseType.CANCEL, Gtk.ResponseType.APPLY):
            background.emit('clicked')
            chooser = next(w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.ColorChooserDialog))
            assert chooser.get_widget_for_response(Gtk.ResponseType.APPLY).get_label() == 'Reset'
            chooser.response(response)
            if response == Gtk.ResponseType.CANCEL:
                assert preview.background == (.1, .2, .3)
    assert preview.modern('background') and preview.modern('cell_color')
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
