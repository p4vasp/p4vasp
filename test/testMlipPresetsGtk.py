"""Check the pre-relax selector, conditional inputs and install help offscreen."""
import time
from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.relax import RelaxPage
from p4vasp.mlip_models import PRESETS, CHECKPOINTS

host = Gtk.OffscreenWindow()
host.set_default_size(960, 620)
page = RelaxPage()
host.add(page)
host.show_all()
assert page.model.get_active_id() == 'mace-mp-medium'
for model, (_, backend, _) in PRESETS.items():
    assert page.model.set_active_id(model)
    until = time.monotonic() + .10
    while time.monotonic() < until:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.005)
    assert page.model.get_mapped() and page.build_button.get_sensitive()
    assert not page.task_choice.get_visible()
    assert not any(e.get_mapped() for e in page.file_entries.values())
    if model in CHECKPOINTS:
        page.manager.set_expanded(True)
        page.manager.files.set_expanded(True)
        until = time.monotonic() + .15
        while time.monotonic() < until:
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            time.sleep(.005)
    for key, row in page.file_rows.items():
        visible = model in CHECKPOINTS if key == 'checkpoint' else model == 'alphanet'
        assert all(w.get_mapped() == visible for w in row), (model, key)
        entry = page.file_entries[key]
        if visible:
            assert entry.get_allocated_width() > 50, (model, key, entry.get_allocated_width())
            entry.set_text('pending')
        else:
            assert not entry.get_text()
    page.show_install(backend)
    assert backend in page.install_command.get_text()
page.model.set_active_id('uma-s-1p1')
assert page.task_choice.get_visible() and not page.install_box.get_visible()
# Optionally exercise the actual async worker and trajectory viewer.
import os
if os.environ.get('P4VASP_TEST_CHGNET_POSCAR'):
    from types import SimpleNamespace
    from p4vasp.Structure import Structure
    structure = Structure()
    structure.read(os.environ['P4VASP_TEST_CHGNET_POSCAR'])
    page.systems = [SimpleNamespace(NAME='Si', INITIAL_STRUCTURE=structure)]
    page.source.remove_all()
    page.source.append_text('Si')
    page.source.set_active(0)
    page.frame.set_active_id('initial')
    page.model.set_active_id('chgnet')
    page.device.set_active_id('cpu')
    page.steps.set_text('8')
    page.build_button.clicked()
    assert page.task is not None, page.status.get_text()
    until = time.monotonic() + 90
    while page.task is not None and time.monotonic() < until:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.02)
    assert page.result and page.result['converged'], page.status.get_text()
    assert len(page.viewer.frames) == page.result['steps'] + 1
    assert page.save_button.get_sensitive()
    print('CHGNet CPU relaxation played back in the offscreen viewer')
host.destroy()
print('Eight pre-relax presets passed offscreen')
