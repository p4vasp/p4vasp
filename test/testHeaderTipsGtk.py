"""Exercise the actual frame header, Tips commands and element editor offscreen."""
from pathlib import Path
from unittest.mock import patch
import os
import tempfile
import time

from p4vasp.gtk3 import Gtk, glade
from p4vasp.gtk3.help_page import HelpPage
from p4vasp.gtk3.potcar import ElementPotential
from p4vasp.potcar_cli import main
from p4vasp.resource_data import ResourceStore
from testPotcar import ROOT, fake


def show(widget, width, height):
    host = Gtk.OffscreenWindow()
    host.set_default_size(width, height)
    host.add(widget)
    host.show_all()
    until = time.monotonic() + .12
    while time.monotonic() < until:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.005)
    return host


def header(width):
    xml = glade.XML(ROOT/'data/glade2/frame.glade', 'table1')
    table = xml.get_widget('table1')
    combo = xml.get_widget('system_menu')
    title = 'Cu (' + 'long path/' * 40 + 'vasprun.xml)'
    combo.append_text(title)
    combo.set_active(0)
    host = show(table, width, 60)
    assert combo.get_tooltip_text() == title
    assert host.get_allocated_width() <= width, host.get_allocated_width()
    right = 0
    positions = []
    top, bottom = 0, 60
    for name in ('label3','system_menu','label4','selection_entry','selection_set','selection_none'):
        widget = xml.get_widget(name)
        x, y = widget.translate_coordinates(table, 0, 0)
        w = widget.get_allocated_width()
        positions.append((name,x,y,w))
        assert widget.get_mapped() and x >= right and w > 10, positions
        top = max(y, top)
        bottom = min(bottom, y + widget.get_allocated_height())
        assert top < bottom, positions
        right = x + w
    print(positions)
    assert right <= width
    host.destroy()


for width in (540, 1000):
    header(width)
page = HelpPage()
host = show(page, 800, 480)
for section in page.guide_sections.values():
    assert section.get_mapped()
    section.set_expanded(True)
while Gtk.events_pending():
    Gtk.main_iteration_do(False)
for command in ('https://huggingface.co/facebook/UMA', '.venv-fairchem/bin/hf auth login',
                'p4v relax POSCAR --model uma-s-1p1 --task omat --single',
                'p4v relax POSCAR --model chgnet', 'p4v relax_p4v.json',
                'p4v pp --help', 'p4v pp', 'p4v pp --library ~/.qrob/potcars', 'p4v pp --default Cu O_h',
                'p4v pp --defaults', 'p4v pp --list Cu', 'p4v pp --default Cu_pv',
                'p4v pp --default Cu', 'p4v pp --defaults --json', 'p4v pp Cu_pv O',
                'p4v pp Cu=Cu O', 'p4v pp -o POTCAR.test', 'p4v pp -o POTCAR.test --force',
                'pp.py --list Cu', 'python3 bin/pp.py --help', 'p4v pp Cu O H',
                'p4v pp --library PATH --poscar POSCAR'):
    button = page.copy_buttons[command]
    assert button.get_mapped()
    with patch('p4vasp.gtk3.help_page.copy_text') as copy:
        button.clicked()
        copy.assert_called_once_with(command)
host.destroy()

with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, USERPROFILE=tmp):
    library = Path(tmp)/'lib'
    for name in ('Cu', 'Cu_pv'):
        fake(library, name)
    assert main(['--library', str(library)]) == 0
    for name in ('Cu', 'Cu_pv'):
        assert main(['--default', name]) == 0
        editor = ElementPotential(ResourceStore(), None, 'Cu')
        host = show(editor, 600, 200)
        assert editor.buttons[name].get_active() and editor.buttons[name].get_mapped()
        host.destroy()
print('Offscreen header, Tips copy actions and CLI → GTK defaults passed')
