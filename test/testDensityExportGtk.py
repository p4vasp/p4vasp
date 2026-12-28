"""Offscreen applet and real scientific subprocess."""
import os
import struct
from pathlib import Path
import tempfile
import time

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.analysis_hub import menu_order
from p4vasp.applet.DensityExportApplet import DensityExportApplet
from p4vasp.applet.appletlist import appletlist


def pump(done):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if done():
            return
        time.sleep(.01)
    raise AssertionError('GTK timed out')


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root/'CHGCAR'
    src.write_text('Li\n1\n2 0 0\n0 2 0\n0 0 2\nLi\n1\nDirect\n0 0 0\n\n2 1 1\n0.5 1.5\n')
    applet = DensityExportApplet()
    assert applet.menupath[1] in menu_order()
    assert applet.__module__ + '.DensityExportApplet' in appletlist()
    host = Gtk.OffscreenWindow()
    host.set_size_request(630, 510)
    host.add(applet.createPanel())
    applet.initUI()
    page = applet.page
    page.set_folder(root)
    host.show_all()
    pump(lambda: page.export.get_mapped())
    assert page.source.get_text() == str(src)
    assert not page.a.get_mapped() and not page.b.get_mapped()
    page.diff.set_active(True)
    pump(lambda: page.a.get_allocated_width() > 80)
    assert page.a.get_mapped() and page.b.get_mapped()
    assert page.export.translate_coordinates(host, 0, 0)[1] + page.export.get_allocated_height() < host.get_allocated_height()
    if os.getenv('DENSITY_SCREENSHOT'):
        until = time.monotonic() + .2
        pump(lambda: time.monotonic() > until)
        host.get_pixbuf().savev(os.environ['DENSITY_SCREENSHOT'], 'png', [], [])
    page.diff.set_active(False)
    page.destination.set_text(str(root/'output.cube'))
    page.format.set_active_id('npz')
    page.export.clicked()
    assert not page.grid.get_sensitive()
    pump(lambda: page.grid.get_sensitive())
    assert (root/'output.npz').is_file(), page.status.get_text()
    assert 'integral = 1 e' in page.status.get_text()
    # One complex plane wave with nonzero k. Build without science packages in GTK.
    (root/'POSCAR').write_text(src.read_text().split('\n\n')[0] + '\n')
    wave = root/'WAVECAR'
    records = [[128, 1, 45210], [1, 1, 8, 2,0,0, 0,2,0, 0,0,2, 0],
               [1,.25,0,0,-2,0,1], [1,0]]
    wave.write_bytes(b''.join(struct.pack('<%dd' % len(row), *row).ljust(128, b'\0') for row in records))
    host.set_size_request(630, 670)
    page.source.set_text(str(wave))
    pump(lambda: page.band.get_mapped() and page.spin.get_allocated_width() > 20)
    pump(lambda: page.band.get_adjustment().get_upper() == 1)
    assert not page.spin.get_sensitive() and page.kpoint.get_tooltip_text() == '1 – 1'
    assert not page.status.get_text()
    assert not page.component.get_visible() and not page.diff.get_sensitive()
    assert page.structure.get_text() == str(root/'POSCAR')
    page.part.set_active_id('imag')
    page.destination.set_text(str(root/'imag.npz'))
    if os.getenv('DENSITY_SCREENSHOT'):
        until = time.monotonic()+.25
        pump(lambda: time.monotonic() > until)
        host.get_pixbuf().savev(os.environ['DENSITY_SCREENSHOT']+'.wave.png', 'png', [], [])
    page.export.clicked()
    pump(lambda: page.grid.get_sensitive())
    assert (root/'imag.npz').is_file(), page.status.get_text()
    assert 'wave_imag_b1_k1_s1' in page.status.get_text()
    page.source.set_text(str(src))
    assert page.component.get_visible() and not page.state.get_visible()
    eigen = root/'EIGENVAL'
    eigen.write_text('1 1 1 1\na\nb\nc\nd\n1 1 1\n\n.25 0 0 1\n1 -2 1\n')
    applet.tabs.set_current_page(1)
    explorer = applet.explorer
    explorer.set_folder(root)
    explorer.search('list')
    pump(lambda: not explorer.busy)
    assert explorer.selected and explorer.selected.energy == -2, explorer.status.get_text()
    assert explorer.preview.get_sensitive()
    explorer.preview.clicked()
    pump(lambda: not explorer.busy)
    assert explorer.image.get_pixbuf(), explorer.status.get_text()
    if os.getenv('DENSITY_SCREENSHOT'):
        until = time.monotonic()+.25
        pump(lambda: time.monotonic() > until)
        host.get_pixbuf().savev(os.environ['DENSITY_SCREENSHOT']+'.states.png', 'png', [], [])
    wave.rename(root/'elsewhere')
    explorer.search('list')
    pump(lambda: not explorer.busy)
    assert explorer.copy.get_sensitive() and not explorer.preview.get_sensitive()
    host.destroy()
print('Offscreen density applet and export OK')
