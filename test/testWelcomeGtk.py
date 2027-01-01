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
else:
    assert (welcome._artwork().get_width(), welcome._artwork().get_height()) == (1942, 809)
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

from gi.repository import Pango
for text, menu in (('Open a structure: File › Open, drag files here, or run p4v POSCAR', 'File › Open'),
                   ('打开结构：文件 › 打开，把文件拖到这里，或运行 p4v POSCAR', '文件 › 打开')):
    tip = welcome._hint_layout(applet.view, text, 1, 240)
    assert tip.get_font_description().get_weight() == Pango.Weight.BOLD
    assert tip.get_line_count() > 1 and tip.get_pixel_size()[0] <= 220
    spans = tip.get_attributes().get_attributes()
    assert len(spans) == 3
    labels = [text.encode()[a.start_index:a.end_index].decode() for a in spans]
    assert labels[0] == menu and labels[-1] == 'p4v POSCAR'

# Check the actual painted bounds in tall and wide panels. The title and
# opening hint must remain outside the image even when one dimension limits it.
from p4vasp.gtk3 import Gdk, GdkPixbuf
sample = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 400, 300)
sample.fill(0x000000ff)
for width, height in ((360, 540), (960, 390), (1920, 1080)):
    canvas = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(canvas)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    with patch.object(welcome, '_artwork', return_value=sample):
        welcome._background(cr, width, height, 60, 30)
    assert cr.get_operator() == cairo.OPERATOR_SOURCE
    data = canvas.get_data()
    def dark(x, y):
        return data[y * canvas.get_stride() + x * 4] < 128
    xs = [x for x in range(width) if dark(x, (height + 30)//2)]
    ys = [y for y in range(height) if dark(width//2, y)]
    assert len(xs) * 3 == len(ys) * 4
    assert xs[0] + xs[-1] == width - 1 and ys[0] + ys[-1] == height + 29
    assert ys[0] >= 60 and ys[-1] < height - 30
    if xs[0]:
        for edge in (0, width-1):
            blue = data[(height//2)*canvas.get_stride() + edge*4]
            assert 128 <= blue < 190, 'expected soft side fill on black canvas'

# The panorama may trim scenery, but both edges of the central 80% must
# remain visible. A 2.4:1 canvas should display both outer edges as well.
panorama = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 1200, 500)
panorama.fill(0xff0000ff)
panorama.new_subpixbuf(120, 0, 960, 500).fill(0x00ff00ff)
panorama.new_subpixbuf(140, 0, 920, 500).fill(0x000000ff)
panorama.new_subpixbuf(500, 150, 200, 200).fill(0x0000ffff)
for width, edge in ((800, (0, 255, 0)), (1200, (255, 0, 0)), (1340, (255, 0, 0))):
    canvas = cairo.ImageSurface(cairo.FORMAT_RGB24, width, 500)
    with patch.object(welcome, '_artwork', return_value=panorama):
        welcome._background(cairo.Context(canvas), width, 500, 0, 0)
    for x in (3, width-4):
        assert tuple(Gdk.pixbuf_get_from_surface(canvas, x, 250, 1, 1).get_pixels()[:3]) == edge
    if width == 1340:
        row = Gdk.pixbuf_get_from_surface(canvas, 0, 250, width, 1).get_pixels()
        col = Gdk.pixbuf_get_from_surface(canvas, width//2, 0, 1, 500)
        assert abs(sum(v > 128 for v in row[2::3])-sum(v > 128 for v in col.get_pixels()[2::col.get_rowstride()])) <= 1
        assert not any(min(row[i:i+3]) > 128 for i in range(0, len(row), 3))

# A wide panel uses the entire height for the artwork. Long quotes and
# portrait windows should still get a full-width heading above the picture.
for width, height, body, side in ((1280, 720, 'Short quote', True),
                                  (1440, 668, 'Short quote', True),
                                  (1280, 720, 'Long quotation. '*32, False),
                                  (480, 680, 'Short quote', False)):
    view = SimpleNamespace(get_allocated_width=lambda: width, get_allocated_height=lambda: height,
                           create_pango_layout=applet.view.create_pango_layout)
    canvas = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    with patch.object(welcome, '_artwork', return_value=sample):
        welcome.draw_welcome(view, cairo.Context(canvas), body, 'Author', quote_mark=True)
    data = canvas.get_data()
    edge = (width-4)*4
    assert all((data[y*canvas.get_stride()+edge] < 128) == side for y in (2, height-3))
    x, y, w, h = view.welcome_mark_box
    assert 0 <= x < x+w <= (width*.4 if side else width) and 0 <= y < y+h <= height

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
