"""Exercise the actual AI chat notebook with no credentials, provider or calculation."""
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from p4vasp.gtk3 import Gtk
from p4vasp.applet.ChatContextApplet import ChatContextApplet


def pump():
    end = time.monotonic() + .12
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.005)


with tempfile.TemporaryDirectory() as directory, patch.object(Path, 'home', return_value=Path(directory)), \
        patch('p4vasp.ai.assistant.make_provider', side_effect=AssertionError('unexpected model')):
    host = Gtk.OffscreenWindow()
    host.set_size_request(830, 510)
    applet = ChatContextApplet()
    host.add(applet.createPanel())
    applet.initUI()
    host.show_all()
    pump()
    assert not applet.assistant.enabled.get_active()
    assert applet.notebook.get_current_page() == 0
    applet.notebook.set_current_page(2)
    pump()
    page = applet.guide
    assert page.search.get_mapped() and page.rows['language'][0].get_mapped()
    assert page.scroll.get_vadjustment().get_upper() > page.scroll.get_allocated_height()
    if os.environ.get('GUIDE_SCREENSHOT'):
        host.get_pixbuf().savev(os.environ['GUIDE_SCREENSHOT'], 'png', [], [])
    for query, key in [('How do I change the theme?', 'theme'), ('restart', 'language'), ('dark', 'theme'), ('TDOS','dos'), ('PNG','png')]:
        page.search.set_text(query)
        pump()
        assert page.rows[key][0].get_mapped() and not page.empty.get_visible()
    if os.environ.get('P4VASP_LANGUAGE', '').startswith('zh'):
        page.search.set_text('深色')
        pump()
        assert page.rows['theme'][0].get_mapped() and not page.empty.get_visible()
    page.search.set_text('nonexistent-topic')
    pump()
    assert page.empty.get_mapped() and not any(row.get_mapped() for row,_ in page.rows.values())
    page.search.set_text('')
    pump()
    assert all(row.get_visible() for row,_ in page.rows.values())
    applet.notebook.set_current_page(1)
    pump()
    assert applet.page.get_mapped()
    host.destroy()
print('AI guide offscreen OK')
