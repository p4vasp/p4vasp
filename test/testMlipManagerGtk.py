"""Offscreen Model Manager checks, with no remote service or actual credentials."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.relax import RelaxPage
from p4vasp import mlip_manager as setup


def pump(done=lambda: True):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if done():
            return
        time.sleep(.01)
    raise AssertionError('Timed out waiting for Model Manager')


with tempfile.TemporaryDirectory() as tmp, patch.object(Path, 'home', return_value=Path(tmp)), \
        patch.dict(os.environ, P4VASP_FAIRCHEM_PYTHON=''):
    host = Gtk.OffscreenWindow()
    host.set_size_request(960, 770)
    page = RelaxPage()
    host.add(page)
    host.show_all()
    page.model.set_active_id('uma-s-1p1')
    m = page.manager
    m.set_expanded(True)
    pump(lambda: m.install.get_mapped())
    end = time.monotonic() + .3
    pump(lambda: time.monotonic() > end)
    assert m.uma.get_mapped() and not m.token.get_visibility()
    assert m.install.get_allocated_width() > 10
    assert not m.files.get_visible()
    if os.getenv('P4VASP_MANAGER_SCREENSHOT'):
        host.get_pixbuf().savev(os.environ['P4VASP_MANAGER_SCREENSHOT'], 'png', [], [])
    m.python.set_text(sys.executable)
    with patch.object(setup.Operation, 'verify', return_value='ok'):
        m.use.clicked()
        assert not page.build_button.get_sensitive()
        pump(lambda: not m.job)
    assert m.path.get_text() == sys.executable and m.login.get_sensitive()
    with patch.object(setup.Operation, 'auth', return_value='verified') as auth:
        m.token.set_text('placeholder')
        m.login.clicked()
        assert not m.token.get_text()
        pump(lambda: not m.job)
        auth.assert_called_once_with(sys.executable, 'placeholder')
    assert 'placeholder' not in setup.settings_path().read_text()
    m.forget.clicked()
    assert setup.selected_python('fairchem') is None
    page.model.set_active_id('dpa-3')
    assert m.files.get_visible() and not m.uma.get_visible()
    path = Path(tmp)/'frozen.pth'
    path.touch()
    page.file_entries['checkpoint'].set_text(str(path))
    m.remember(True)
    page.model.set_active_id('dpa-4')
    assert not page.file_entries['checkpoint'].get_text()
    page.model.set_active_id('dpa-3')
    assert page.file_entries['checkpoint'].get_text() == str(path.resolve())
    m.remember(False)
    assert path.exists() and not page.file_entries['checkpoint'].get_text()
    with patch.object(setup.Operation, 'install', return_value='ok') as install:
        m.install.clicked()
        pump(lambda: not m.job)
        install.assert_called_once_with('deepmd', sys.executable, True)
    page.model.set_active_id('emt')
    assert not m.get_visible() and page.build_button.get_sensitive()
    host.destroy()
print('Model Manager offscreen passed')
