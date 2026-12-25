"""Empty startup view: p4vasp-py3 logo with the daily quote; the quote returns to the footer
once a structure is loaded or the view is hidden.

GTK only; works under GDK_BACKEND=broadway (no window on the desktop).
"""
from io import StringIO
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'lib'))
os.environ.setdefault('P4VASP_HOME', str(ROOT))

from p4vasp.gtk3 import Gtk  # noqa: E402
import cairo  # noqa: E402
from p4vasp.gtk3 import daily_status  # noqa: E402
from p4vasp.gtk3.daily_status import DailyStatus  # noqa: E402
from p4vasp.applet.StructurePreviewApplet import StructurePreviewApplet  # noqa: E402
from p4vasp.Structure import Structure  # noqa: E402

POSCAR = """Cu
3.615
1 0 0
0 1 0
0 0 1
Cu
4
Direct
0 0 0
0 .5 .5
.5 0 .5
.5 .5 0
"""


def pump(seconds=.2):
    end = time.time()+seconds
    while time.time() < end:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(.01)


def ink(widget):
    """Share of non-background pixels in the widget."""
    w, h = widget.get_allocated_width(), widget.get_allocated_height()
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    widget.draw(cairo.Context(surface))
    data = surface.get_data()
    return sum(1 for i in range(0, len(data), 4*7) if data[i:i+3] != b'\xff\xff\xff')/(len(data)/(4*7))


window = Gtk.OffscreenWindow()
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
footer = Gtk.Label()
daily = DailyStatus(footer)
assert daily_status.current() is daily and daily.quote_body
assert footer.get_text().startswith(daily.quote_body)

applet = StructurePreviewApplet()
panel = applet.createPanel(include_view_tools=False)
box.pack_start(panel, True, True, 0); box.pack_start(footer, False, False, 0)
window.add(box); window.set_size_request(800, 600); window.show_all(); pump()
applet.updateSystem()  # no system: welcome
pump()
assert applet.welcome_showing()
assert footer.get_text() == '' and not daily.in_footer, footer.get_text()
assert applet.summary.get_text() == ''
assert ink(applet.view) > .02, 'welcome screen not drawn'

# The bundled artwork must decode and visibly change the empty canvas only.
from unittest.mock import patch
from p4vasp.gtk3 import welcome
assert welcome._artwork() is not None
from p4vasp.version import DISPLAY_VERSION
if DISPLAY_VERSION.endswith('_CHRISTMAS'):
    assert (welcome._artwork().get_width(), welcome._artwork().get_height()) == (1792, 1344)
if os.environ.get('WELCOME_SCREENSHOT'):
    window.get_pixbuf().savev(os.environ['WELCOME_SCREENSHOT'], 'png', [], [])
def pixels():
    view = applet.view
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, view.get_allocated_width(), view.get_allocated_height())
    view.draw(cairo.Context(surface))
    return bytes(surface.get_data())

illustrated = pixels()
with patch.object(welcome, '_artwork', return_value=None):
    assert pixels() != illustrated
assert pixels() == illustrated

# No startup QR images or invisible click targets. Menu entries stay available.
assert not getattr(applet.view, 'welcome_qr_boxes', ())
assert not getattr(applet, '_qr_codes', ())
from p4vasp.gtk3.community import CONTACTS, MENU_SHORTCUTS
assert {'QQ群', '微信公众号', 'QQ群 VI', '百度网盘'} <= {entry[0] for entry in CONTACTS}
assert '微信公众号' in {name for _, titles in MENU_SHORTCUTS for name in titles}

# Task text still uses the footer while the welcome is shown; OK brings back the empty footer.
daily.status('Parsing synthetic file'); assert footer.get_text() == 'Parsing synthetic file'
daily.status('OK'); assert footer.get_text() == ''

# Load a structure: the quote goes back to the footer.
structure = Structure(); structure.read(StringIO(POSCAR))
applet.system = SimpleNamespace(INITIAL_STRUCTURE=structure)
applet.updateSystem(); pump()
assert applet.view.data is not None and not applet.welcome_showing()
with patch.object(welcome, '_artwork') as background:
    pixels()
    background.assert_not_called()
assert daily.in_footer and footer.get_text().startswith(daily.quote_body)

# Back to empty, then hide the view (another panel): footer again.
applet.system = None; applet.updateSystem(); pump()
assert footer.get_text() == ''
panel.hide(); pump()
assert footer.get_text().startswith(daily.quote_body)
panel.show(); pump()
assert footer.get_text() == ''

# The Show window's controller never draws the welcome.
from p4vasp.gtk3.structure_window import ShowController  # noqa: E402
assert ShowController.__mro__[1] is StructurePreviewApplet

if len(sys.argv) > 1:  # optional screenshot path
    w, h = applet.view.get_allocated_width(), applet.view.get_allocated_height()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); applet.view.draw(cairo.Context(surface))
    surface.write_to_png(sys.argv[1])

window.destroy(); pump()
assert daily_status.current() is None
print('welcome screen: OK', flush=True)
