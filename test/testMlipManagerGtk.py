"""Offscreen Model Manager checks, with no remote service or actual credentials."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from p4vasp.gtk3 import Gtk, theme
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
        patch.dict(os.environ, P4VASP_FAIRCHEM_PYTHON='', P4VASP_DEEPMD_PYTHON='', P4VASP_ALPHANET_PYTHON=''), \
        patch('p4vasp.mlip_launcher.venv_python', return_value=None), \
        patch.object(setup, 'bootstrap_python', return_value='/trusted/python312'):
    theme.apply()
    host = Gtk.OffscreenWindow()
    host.set_size_request(960, 770)
    page = RelaxPage()
    host.add(page)
    host.show_all()
    page.model.set_active_id('uma-s-1p1')
    m = page.manager
    assert m.base_python == '/trusted/python312'
    assert m.get_expanded()
    assert m.state_label.get_text() == 'Not Installed'
    assert m.state_label.get_style_context().has_class('mlip-missing')
    assert m.install.get_style_context().has_class('mlip-install')
    pump(lambda: m.check.get_mapped())
    end = time.monotonic() + .3
    pump(lambda: time.monotonic() > end)
    assert m.uma.get_mapped() and not m.token.get_visibility()
    request, create, hint, paste, row, access = m.uma.get_children()
    assert request.get_label() == 'Step 1. Request UMA access'
    assert request.get_uri() == 'https://huggingface.co/facebook/UMA'
    assert create.get_label() == 'Step 2. Create a token'
    assert create.get_uri() == 'https://huggingface.co/settings/tokens'
    assert 'Token type, select Read (middle tab). Skip Presets.' in hint.get_text()
    assert paste.get_text() == 'Step 3. Paste your token below'
    assert row.get_children() == [m.token, m.login] and access == m.access
    assert all(w.get_mapped() for w in m.uma.get_children())
    assert page.install_model.get_allocated_width() > 10 and m.install.get_mapped()
    assert not m.files.get_visible()
    if os.getenv('P4VASP_MANAGER_SCREENSHOT'):
        host.get_pixbuf().savev(os.environ['P4VASP_MANAGER_SCREENSHOT'], 'png', [], [])
    assert m.current.get_children() == [m.path, m.check, m.install]
    assert not hasattr(m, 'use') and not hasattr(m, 'forget')
    with patch.object(setup.Operation, 'check', return_value=dict(installed=False, update=None, message='Not installed')):
        m.check.clicked(); pump(lambda: not m.job)
    assert m.install.get_sensitive() and m.install.get_label() == 'Install'
    setup._save('python.fairchem', sys.executable)
    m.refresh()
    assert m.install.get_label() == 'Update' and not m.install.get_sensitive()
    assert m.state_label.get_text() == 'Environment found'
    assert not m.state_label.get_style_context().has_class('mlip-missing')
    assert not m.install.get_style_context().has_class('mlip-install')
    def check_result(result):
        with patch.object(setup.Operation, 'check', return_value=result) as check:
            m.check.clicked()
            assert not page.build_button.get_sensitive()
            pump(lambda: not m.job)
            check.assert_called_once_with('fairchem', sys.executable)
    check_result(dict(installed=False, update=None, message='Missing package'))
    assert m.state_label.get_text() == 'Not Installed' and m.install.get_sensitive()
    check_result(dict(installed=True, update='2.0.0', message='Update available'))
    assert m.install.get_sensitive() and m.install.get_label() == 'Update'
    host.show_all()
    assert m.check.get_mapped() and m.install.get_mapped()
    assert m.path.get_text() == sys.executable and m.login.get_sensitive()
    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=(Path(tmp)/'updates', sys.executable, True)), \
         patch.object(setup.Operation, 'install', side_effect=RuntimeError('update failed')) as install:
        m.install.clicked(); pump(lambda: not m.job)
        install.assert_called_once_with('fairchem', sys.executable, True, root=Path(tmp)/'updates', version='2.0.0')
        assert setup.selected_python('fairchem') == sys.executable
        assert 'update failed' in m.status.get_text()
    check_result(dict(installed=True, update=None, message='Online version check unavailable'))
    assert not m.install.get_sensitive() and m.check.get_sensitive()
    prompt = 'Paste your Hugging Face token here'
    assert m.token.get_placeholder_text() == prompt and not m.token.get_visibility()
    assert m.login.get_label() == 'Verify & Save'
    def check_verified():
        assert m.status.get_text() == 'UMA access verified.'
        style = m.status.get_style_context()
        assert style.has_class('uma-verified')
        color = style.get_color(m.status.get_state_flags())
        assert color.green > max(color.red, color.blue)
        assert style.get_property('font-weight', m.status.get_state_flags()) >= 700

    with patch.object(setup.Operation, 'auth', return_value='UMA access verified.') as auth:
        m.access.clicked()
        pump(lambda: not m.job)
        assert m.token.get_placeholder_text() == prompt
        check_verified()
        auth.reset_mock()
        m.token.set_text('placeholder')
        m.login.clicked()
        assert not m.token.get_text()
        pump(lambda: not m.job)
        check_verified()
        auth.assert_called_once_with(sys.executable, 'placeholder')
    assert m.token.get_placeholder_text() == 'Token saved on this computer.' and not m.token.get_text()
    with patch.object(setup.Operation, 'auth', side_effect=RuntimeError('Invalid token')):
        m.token.set_text('placeholder')
        m.login.clicked()
        pump(lambda: not m.job)
        assert not m.status.get_style_context().has_class('uma-verified')
        assert m.token.get_placeholder_text() == prompt and not m.token.get_text()
    assert 'placeholder' not in setup.settings_path().read_text()
    with patch.dict(os.environ, P4VASP_FAIRCHEM_PYTHON=sys.executable):
        m.refresh()
        assert not m.install.get_sensitive() and m.check.get_mapped()
    setup.forget_python('fairchem')
    m.refresh()
    assert m.install.get_label() == 'Install' and m.install.get_sensitive()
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
    missing = Gtk.OffscreenWindow()
    with patch.object(sys, 'platform', 'win32'):
        prompt = InstallForm(missing, 'mace', '', True)
    missing.add(prompt)
    missing.show_all()
    pump(lambda: prompt.command.get_mapped())
    assert 'Python.Python.3.12 --architecture x64' in prompt.command.get_text()
    assert not prompt.command.get_editable() and prompt.cpu.get_active()
    prompt.command.select_region(0, -1)
    assert prompt.command.get_selection_bounds() == (0, len(prompt.command.get_text()))
    missing.destroy()
    form_host = Gtk.OffscreenWindow()
    form_host.set_size_request(560, 390)
    form = InstallForm(form_host, 'dpa-3', sys.executable, True)
    form_host.add(form)
    form_host.show_all()
    pump(lambda: form.advanced.get_mapped())
    assert not form.folder.get_mapped() and not form.python.get_mapped()
    form.advanced.set_expanded(True)
    pump(lambda: form.warning.get_mapped() and form.folder.get_allocated_width() > 150)
    assert form.folder.get_text() == str(global_dir)
    assert form.folder.get_allocated_width() > 150
    with patch('p4vasp.gtk3.mlip_folder.FolderDialog') as picker:
        picker.return_value.run.return_value = custom
        form.folder.get_parent().get_children()[1].clicked()
        assert form.folder.get_text() == str(custom)
    choice = form.selection()
    assert choice[3] is True
    form_host.destroy()
    assert page.install_model.get_mapped()
    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=None), \
            patch.object(setup.Operation, 'install') as canceled:
        page.install_model.clicked()
        assert m.job is None and not canceled.called
    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=choice), \
            patch.object(setup.Operation, 'install', return_value='ok') as install, \
            patch.object(setup.Operation, 'prepare_dpa3', return_value='ok') as prepare:
        page.install_model.clicked()
        pump(lambda: not m.job)
        install.assert_called_once_with('deepmd', sys.executable, True, root=custom, version=None)
        prepare.assert_called_once_with(None, custom)
        assert setup.install_root() == global_dir
    page.model.set_active_id('dpa-4')
    assert not m.prepare.get_visible()
    setup_host = Gtk.OffscreenWindow()
    form = InstallForm(setup_host, 'dpa-4', sys.executable, True)
    setup_host.add(form)
    setup_host.show_all()
    pump(lambda: form.advanced.get_mapped())
    assert not form.prepare.get_mapped() and not form.cpu.get_mapped()
    assert form.selection()[-1] is True
    form.advanced.set_expanded(True)
    pump(lambda: form.prepare.get_mapped())
    assert form.selection()[-1] is True
    form.cpu.set_active(False)
    assert form.selection()[-1] is False
    setup_host.destroy()
    target = custom/'DPA4/OC20M.pt2'

    def mock_install(*args, **kwargs):
        setup._save('python.deepmd', sys.executable)
        target.parent.mkdir(parents=True)
        target.touch()
        return 'installed'

    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=choice), \
            patch.object(setup.Operation, 'install', side_effect=mock_install), \
            patch.object(setup.Operation, 'run', return_value='OC20M ready'):
        m.install.clicked()
        pump(lambda: not m.job)
        assert page.file_entries['checkpoint'].get_text() == str(target)
        assert page.device.get_active_id() == 'cpu'
        assert not m.get_expanded()
        assert not page.file_entries['checkpoint'].get_mapped()
        page.model.set_active_id('dpa-3')
        assert m.prepare.get_visible() and page.device.get_active_id() == 'auto'
        assert 'Omat24' in m.status.get_text() and not page.advanced.get_expanded()
        dpa3 = custom/'DPA3/Omat24.pth'
        dpa3.parent.mkdir()
        dpa3.touch()
        source = ('input', object(), 'initial')
        with patch('p4vasp.mlip_dpa3.prepare', return_value=dpa3) as freeze, \
                patch.object(page, 'structure_input', return_value=source), patch.object(page, 'build') as resume:
            page.build_button.clicked()
            pump(lambda: not m.job)
            freeze.assert_called_once()
            resume.assert_called_once_with()
            assert str(dpa3) in page.request()[0]['args']
            assert not page.advanced.get_expanded()
            assert not page.file_entries['checkpoint'].get_mapped()
        page.model.set_active_id('dpa-4')
        assert page.file_entries['checkpoint'].get_text() == str(target)
    page.model.set_active_id('alphanet')
    alpha = custom/'AlphaNet'
    alpha.mkdir()
    (alpha/'oma.ckpt').touch()
    (alpha/'oma.json').write_text('{}')
    def prepare_oma(python, root=None):
        setup.save_files('alphanet', {'checkpoint': str(alpha/'oma.ckpt'), 'config': str(alpha/'oma.json')})
        return 'OMA ready'
    with patch.dict(os.environ, P4VASP_ALPHANET_PYTHON=sys.executable), \
            patch.object(setup.Operation, 'prepare_oma', side_effect=prepare_oma):
        m.refresh()
        assert not page.advanced.get_expanded() and not m.prepare.get_mapped()
        assert not any(e.get_mapped() for e in page.file_entries.values())
        source = ('input', object(), 'initial')
        with patch.object(page, 'structure_input', return_value=source), patch.object(page, 'build') as resume:
            page.build_button.clicked()
            pump(lambda: not m.job)
            resume.assert_called_once_with()
        assert not m.get_expanded()
        with patch.object(page, 'structure_input', return_value=source):
            args = page.request()[0]['args']
            assert args[args.index('--checkpoint') + 1] == str(alpha/'oma.ckpt')
            assert args[args.index('--config') + 1] == str(alpha/'oma.json')
        assert page.file_entries['checkpoint'].get_text() == str(alpha/'oma.ckpt')
        assert page.file_entries['config'].get_text() == str(alpha/'oma.json')
    form = InstallForm(host, 'alphanet', sys.executable, True)
    assert form.prepare is None and not form.auto_prepare  # remembered model
    setup.save_files('alphanet', None)
    form = InstallForm(host, 'alphanet', sys.executable, True)
    assert form.selection()[-1] is True and form.prepare is None
    with patch.dict(os.environ, P4VASP_ALPHANET_PYTHON=sys.executable), \
            patch.object(setup.Operation, 'prepare_oma', side_effect=prepare_oma), \
            patch.object(page, 'structure_input', side_effect=[source, ('new', source[1], 'initial')]), \
            patch.object(page, 'build') as resume:
        page.apply_files('alphanet', {})
        m.refresh()
        page.build_button.clicked()
        pump(lambda: not m.job)
        resume.assert_not_called()
        assert 'Input changed' in page.status.get_text()
    setup.save_files('alphanet', None)
    page.apply_files('alphanet', {})
    m.refresh()
    def install_alpha(*args, **kwargs):
        setup._save('python.alphanet', sys.executable)
        return 'installed'
    with patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=choice), \
            patch.object(setup.Operation, 'install', side_effect=install_alpha), \
            patch.object(setup.Operation, 'prepare_oma', side_effect=prepare_oma), \
            patch.object(page, 'structure_input', return_value=source), \
            patch.object(page, 'build') as resume:
        page.build_button.clicked()
        pump(lambda: not m.job)
        resume.assert_called_once_with()
        assert not m.get_expanded() and not page.advanced.get_expanded()
    page.model.set_active_id('emt')
    assert not m.get_visible() and page.build_button.get_sensitive()
    host.destroy()
print('Model Manager offscreen passed')
