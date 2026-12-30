"""Actual GTK/ASE/embedded preview and POSCAR export to an existing folder."""
from io import StringIO
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
from p4vasp.gtk3 import Gtk, Gdk, GLib
from p4vasp.applet.ModelsApplet import ModelsApplet
from p4vasp.gtk3.bulk import BulkPage
from p4vasp.Structure import Structure

assert Gtk.init_check()[0]
window=Gtk.Window();window.set_default_size(700,540)
applet=ModelsApplet();window.add(applet.createPanel());applet.initUI();window.show_all()
applet.notebook.set_current_page(2)
page=applet.bulk_page

def spin(seconds=.1,until=None):
    limit=time.monotonic()+seconds
    while time.monotonic()<limit:
        while Gtk.events_pending():Gtk.main_iteration()
        if until is not None and until():return
        time.sleep(.005)
    if until is not None:assert until(),'timed out'

assert page.result is None and not page.save_button.get_sensitive()
import shlex
assert shlex.split(page.install_hint.command.get_text()) == ['bash', str(Path(__file__).resolve().parents[1]/'install/install-science.sh')]
assert not page.install_hint.command.get_editable()
page.install_hint.copy_button.clicked()
assert Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() == page.install_hint.command.get_text()
assert not page.fields['c'].get_sensitive()
page.mode.set_active(2)
for field in page.repeat:field.set_text('2')
ticks=[]
timer=GLib.timeout_add(10,lambda:(ticks.append(1),True)[1])
page.build_button.clicked()
assert not page.settings.get_sensitive()
spin(10,lambda:page.task is None)
GLib.source_remove(timer)
assert page.result is not None,page.status.get_text()
assert page.result['atoms']==32 and len(ticks)>=2
assert page.save_button.get_sensitive()
page.structure_view.zoom=2.
page.preview_button.clicked();spin(.3)
assert page.structure_view.get_toplevel() is window and page.structure_view.get_mapped()
assert len(page.structure_view.positions)==32 and page.structure_view.show_cell
assert page.structure_view.zoom==1.
with tempfile.TemporaryDirectory() as temporary:
    folder=Path(temporary)/'copper-test'
    folder.mkdir()
    with patch('p4vasp.gtk3.model_poscar.choose_output_folder',return_value=folder):
        page.save_button.clicked()
    saved=Path(temporary)/'copper-test/POSCAR'
    assert saved.read_text()==page.result['poscar']
    assert {p.name for p in saved.parent.iterdir()}=={'POSCAR','rebuild_bulk.py','rebuild_bulk.sh'}
    assert 'p4v bulk Cu fcc cubic --a 3.615 --repeat 2 2 2' in (saved.parent/'rebuild_bulk.sh').read_text()
    compile((saved.parent/'rebuild_bulk.py').read_text(),'rebuild_bulk.py','exec')
    assert 'Saved POSCAR and replay scripts' in page.status.get_text()
    structure=Structure();structure.read(StringIO(saved.read_text()));assert len(structure)==32
    before=saved.read_bytes()
    with patch('p4vasp.gtk3.model_poscar.choose_output_folder',return_value=folder), \
            patch('p4vasp.gtk3.model_poscar.confirm_files',return_value=False) as confirm:
        page.save_button.clicked()
        confirm.assert_called_once()
    with patch('p4vasp.gtk3.model_poscar.choose_output_folder',return_value=None):
        page.save_button.clicked()
    assert saved.read_bytes()==before
spin(.1)
adjustment=applet.notebook.get_nth_page(2).get_vadjustment()
adjustment.set_value(adjustment.get_upper()-adjustment.get_page_size())
spin(.1)
assert page.install_hint.copy_button.get_mapped()
Gdk.pixbuf_get_from_window(window.get_window(),0,0,window.get_allocated_width(),window.get_allocated_height()).savev('/tmp/p4vasp-bulk-page.png','png',[],[])
page.fields['a'].set_text('3.7')
assert page.result is None and not page.save_button.get_sensitive() and not page.preview_button.get_sensitive()
assert page.structure_view.data is None
page.crystal.set_active(list(__import__('p4vasp.ase_bulk',fromlist=['CRYSTALS']).CRYSTALS).index('hcp'))
assert page.fields['c'].get_sensitive() and not page.fields['b'].get_sensitive()
page.fields['c'].set_text('')
page.build_button.clicked();assert page.task is None and 'numeric c' in page.status.get_text()
# Small window: the notebook bulk page scrolls rather than forcing an oversized window.
scrolled=applet.notebook.get_nth_page(2)
applet.notebook.remove_page(2)
small=Gtk.Window();small.set_default_size(480,320);small.add(scrolled);small.show_all();spin(.3)
assert small.get_allocated_width()<=480 and small.get_allocated_height()<=320
small.destroy();window.destroy();spin(.1)
print('PASS: real ASE worker/UI responsiveness, 32-atom embedded read-only preview, real POSCAR save/cancel/no-overwrite, stale result invalidation and compact layout',flush=True)
import os;os._exit(0)
