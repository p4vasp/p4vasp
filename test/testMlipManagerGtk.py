"""Offscreen Model Manager checks, with no remote service or actual credentials."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.relax import RelaxPage
from p4vasp.gtk3.mlip_folder import InstallForm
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
        patch.dict(os.environ, P4VASP_FAIRCHEM_PYTHON='', P4VASP_DEEPMD_PYTHON=''), \
        patch('p4vasp.mlip_launcher.venv_python', return_value=None), \
        patch.object(setup, 'bootstrap_python', return_value='/trusted/python312'):
    host = Gtk.OffscreenWindow()
    host.set_size_request(960, 770)
    page = RelaxPage()
    host.add(page)
    host.show_all()
    page.model.set_active_id('uma-s-1p1')
    m = page.manager
    assert m.python.get_text() == '/trusted/python312'
    m.set_expanded(True)
    pump(lambda: m.use.get_mapped())
    end = time.monotonic() + .3
    pump(lambda: time.monotonic() > end)
    assert m.uma.get_mapped() and not m.token.get_visibility()
    assert page.install_model.get_allocated_width() > 10 and m.install.get_mapped()
    assert not m.files.get_visible()
    if os.getenv('P4VASP_MANAGER_SCREENSHOT'):
        host.get_pixbuf().savev(os.environ['P4VASP_MANAGER_SCREENSHOT'], 'png', [], [])
    m.python.set_text(sys.executable)
    with patch.object(setup.Operation, 'verify', return_value='ok'):
        m.use.clicked()
        assert not page.build_button.get_sensitive()
        pump(lambda: not m.job)
    assert not m.install.get_visible() and not m.use.get_visible() and not page.install_model.get_visible()
    assert not m.setup.get_visible() and m.current.get_mapped() and m.check.get_mapped()
    assert m.current.get_children() == [m.path, m.check]
    host.show_all()
    assert not m.setup.get_visible() and not m.install.get_visible() and not m.use.get_visible()
    assert m.path.get_text() == sys.executable and m.login.get_sensitive()
    with patch.object(setup.Operation, 'auth', return_value='verified') as auth:
        m.token.set_text('placeholder')
        m.login.clicked()
        assert not m.token.get_text()
        pump(lambda: not m.job)
        auth.assert_called_once_with(sys.executable, 'placeholder')
    assert 'placeholder' not in setup.settings_path().read_text()
    # Simulate the saved environment being removed externally, without a reset UI.
    setup.forget_python('fairchem')
    m.refresh()
    assert setup.selected_python('fairchem') is None
    assert m.setup.get_visible() and m.use.get_visible() and m.install.get_visible()
    # Auto-detected environments and explicit overrides have the same compact UI.
    with patch('p4vasp.gtk3.mlip_manager.find_python', return_value=sys.executable):
        m.refresh()
        assert m.current.get_mapped() and not m.setup.get_visible()
        assert not m.install.get_visible() and not m.use.get_visible() and not page.install_model.get_visible()
        assert m.check.get_mapped()
    with patch.dict(os.environ, P4VASP_FAIRCHEM_PYTHON=sys.executable):
        m.refresh()
        assert not m.setup.get_visible() and not m.install.get_visible() and not m.use.get_visible()
        assert m.current.get_mapped() and m.check.get_mapped()
    m.refresh()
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
    global_dir = setup.set_install_root(Path(tmp)/'global')
    custom = Path(tmp).resolve()/'custom location'
    form_host = Gtk.OffscreenWindow()
    form_host.set_size_request(560, 390)
    form = InstallForm(form_host, 'dpa-3', sys.executable, True)
    form_host.add(form)
    form_host.show_all()
    pump(lambda: form.warning.get_mapped())
    assert form.folder.get_text() == str(global_dir)
    assert form.folder.get_allocated_width() > 150
    with patch('p4vasp.gtk3.mlip_folder.FolderDialog') as picker:
        picker.return_value.run.return_value = custom
        form.folder.get_parent().get_children()[1].clicked()
        assert form.folder.get_text() == str(custom)
    choice = form.selection()
    form_host.destroy()
    assert page.install_model.get_mapped()
    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=None), \
            patch.object(setup.Operation, 'install') as canceled:
        page.install_model.clicked()
        assert m.job is None and not canceled.called
    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=choice), \
            patch.object(setup.Operation, 'install', return_value='ok') as install:
        page.install_model.clicked()
        pump(lambda: not m.job)
        install.assert_called_once_with('deepmd', sys.executable, True, root=custom)
        assert setup.install_root() == global_dir
    page.model.set_active_id('emt')
    assert not m.get_visible() and page.build_button.get_sensitive()
    host.destroy()
print('Model Manager offscreen passed')
