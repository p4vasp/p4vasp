"""Top-menu Tips dispatch, tutorial links and retained guides, without FLTK."""
import os
from pathlib import Path
from unittest.mock import patch

from p4vasp.gtk3 import Gtk, Gdk
from p4vasp.gtk3.glade import XML
from p4vasp.applet import appletfactory, applets, setAppletFrame
from p4vasp.gtk3.ai_window import MenuWindow
from p4vasp.gtk3.help_page import SECTIONS
from p4vasp.gtk3 import icons

ROOT = Path(__file__).resolve().parents[1]
assert Gtk.init_check()[0], 'Requires a private GTK display'
ns = {'__name__': 'tips_regression', '__file__': str(ROOT/'p4v.py')}
exec(compile((ROOT/'p4v.py').read_text().split('\nschedule(init())')[0],
             str(ROOT/'p4v.py'), 'exec'), ns)
frame = ns['Frame']()
frame.xml = XML(str(ROOT/'data/glade2/frame.glade'), 'frame_box')
frame.applet_box = frame.xml.get_widget('applet_box')
frame.toolbar = frame.xml.get_widget('toolbar')
frame.menubar = frame.xml.get_widget('menubar')
host = Gtk.OffscreenWindow()
host.set_size_request(1050, 800)
host.add(frame.xml.get_widget('frame_box'))
frame.root_window = host
setAppletFrame(frame)
appletfactory().registerApplets()
applets().notify_on_append.append(lambda repo, applet: frame.showApplet(applet))
frame.createHelpMenu()
host.show_all()


def pump():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


pump()
names = [item.get_name() for item in frame.menubar.get_children()]
assert names[names.index('Community')+1] == 'Tips'
assert 'Tutorials' not in names
assert frame.xml.get_widget('astart p4vasp.applet.HelpApplet.HelpApplet') is None
buttons = frame.toolbar.get_children()
assert [b.get_label() for b in buttons][-4:] == ['Models', 'MLIP', 'VASP', 'AI chat']
with patch.object(icons, 'classic', return_value=False):
    icons.style_sidebar(frame.toolbar)
    pump()
    modern = {b.get_label(): b.get_icon_widget() for b in buttons}
    assert modern['MLIP'].icon_name == 'mlip' and modern['MLIP'].tile
    assert modern['AI chat'].icon_name == 'ai'
    assert icons.TILE_COLORS['mlip'] != icons.TILE_COLORS['ai']
with patch.object(icons, 'classic', return_value=True):
    icons.style_sidebar(frame.toolbar)
    pump()
    classic = {b.get_label(): b.get_icon_widget() for b in buttons}
    assert all(isinstance(classic[name], Gtk.Image) for name in ('MLIP', 'AI chat'))
    assert classic['MLIP'].get_pixbuf().get_pixels() != classic['AI chat'].get_pixbuf().get_pixels()
    assert classic['MLIP'].get_pixbuf().get_width() == classic['AI chat'].get_pixbuf().get_width() == 32
with patch.object(icons, 'classic', return_value=False):
    icons.style_sidebar(frame.toolbar)
pump()
assert buttons[-1].get_mapped() and buttons[-2].get_mapped()
assert buttons[-1].get_allocated_width() == buttons[-2].get_allocated_width()
tips = frame.getMenuItem(['Tips'])
assert tips.get_submenu() is None
tips.activate()
pump()
assert type(frame.embedded_applet).__name__ == 'HelpApplet'
page = frame.embedded_applet.page
urls = ['https://p4vasp.github.io', 'https://github.com/p4vasp/p4vasp',
        'https://www.bigbrosci.com', 'https://www.bigbrosci.cn']
assert [link.get_uri() for link in page.website_links] == urls
assert all(link.get_mapped() for link in page.website_links)
for link in page.website_links:
    # Intercept the real activation signal; never launch a user's browser.
    activated = []
    link.connect('activate-link', lambda button: activated.append(button.get_uri()) or True)
    link.emit('activate-link')
    assert activated == [link.get_uri()]
    copy = page.copy_buttons[link.get_uri()]
    assert copy.get_mapped() and copy.get_allocation().y == link.get_allocation().y
    copy.clicked()
    pump()
    assert Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() == link.get_uri()
rows = [link.get_allocation() for link in page.website_links]
line = page.website_links[0].get_child().get_preferred_height()[1]
for first, second in zip(rows, rows[1:]):
    assert line <= second.y - first.y <= line + 8, (line, first.y, second.y)
print('Website row heights:', [row.height for row in rows], 'text height:', line)
page.copy_buttons['p4v energy'].clicked()
pump()
assert Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() == 'p4v energy'
assert {'Getting started', 'Mouse in the structure view', 'Keyboard in the structure view',
        'Command-line tools (no window)', 'Scripts in the p4vasp folder'} <= {s[0] for s in SECTIONS}
assert page.getting_started_grid.get_child_at(0, 8).get_text() == 'AI chat'
commands = MenuWindow()._items()
assert any(item[0] == 'Tips' for item in commands)
assert not any(item[0].endswith('Tips') for item in MenuWindow()._sidebar())
shot = os.environ.get('P4VASP_TIPS_SHOT')
if shot:
    host.get_pixbuf().savev(shot, 'png', [], [])
host.destroy()
print('PASS top-menu Tips, no sidebar shortcut, website activation/copy and retained guides')
