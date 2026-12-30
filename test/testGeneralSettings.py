"""Settings › General: validation, personal overrides, sphere default use, and the offscreen tab.

Uses a temporary personal store and a synthetic POTCAR library, never ~/.p4vasp or real potentials.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'test'))
from testPotcar import fake  # noqa: E402

from p4vasp import general_settings  # noqa: E402
from p4vasp.resource_data import ResourceStore, validate  # noqa: E402

for good in (2.0, 0.5, 5, 3.3):
    validate('general', json.dumps(dict(version=1, sphere_size=good)))
for bad in (0.1, 6, True, '2', None):
    try: validate('general', json.dumps(dict(version=1, sphere_size=bad)))
    except ValueError: pass
    else: raise AssertionError('accepted sphere_size %r' % (bad,))

# Cell line width (Settings › General, 1.14.0): 0.5–6 px, default 2 px.
for good in (.5, 2, 6):
    validate('general', json.dumps(dict(version=1, sphere_size=2., cell_line_width=good)))
for bad in (.2, 7, True, '2'):
    try: validate('general', json.dumps(dict(version=1, sphere_size=2., cell_line_width=bad)))
    except ValueError: pass
    else: raise AssertionError('accepted cell_line_width %r' % (bad,))
assert general_settings.cell_line_width({}) == 2. and general_settings.cell_line_width({'cell_line_width': 3.5}) == 3.5

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp/'data/resources').mkdir(parents=True)
    for name in ('general.json', 'potcar.json'):
        shutil.copyfile(ROOT/'data/resources'/name, tmp/'data/resources'/name)
    store = ResourceStore(tmp, tmp/'backups', tmp/'profile')
    assert general_settings.load(store)['sphere_size'] == 2.0
    general_settings.save(store, dict(sphere_size=3.0))
    saved = json.loads((tmp/'profile/general.json').read_text())
    assert saved['changes'] == [dict(path=['sphere_size'], value=3.0)], saved
    assert json.loads((tmp/'data/resources/general.json').read_text())['sphere_size'] == 2.0  # shipped file untouched
    reopened = ResourceStore(tmp, tmp/'backups', tmp/'profile')
    assert general_settings.load(reopened)['sphere_size'] == 3.0

    # Structure views opened afterwards use the saved size.
    with patch('p4vasp.resource_data.ResourceStore', return_value=reopened):
        general_settings.load(refresh=True)
        from p4vasp.viewer_style import structure_radius_factor, structure_sphere_size
        assert structure_sphere_size() == 3.0 and structure_radius_factor() == 1.5
        from p4vasp.gtk3 import Gtk
        assert Gtk.init_check()[0]
        from p4vasp.gtk3.structure_view import StructureView
        from p4vasp.gtk3.structure_window import PreviewViewControls
        view = StructureView(None)
        assert view.radius_factor == 1.5
        tools = PreviewViewControls(view).createTools()
        assert tools.sphere_scale.get_value() == 3.0
        assert any(isinstance(w, Gtk.Label) and w.get_text() == '3.0×' for w in tools.sphere_scale.get_parent().get_children())

        # Keep the POTCAR action visible even when the page footer is offscreen.
        from p4vasp.gtk3.general_settings import GeneralSettings
        library = tmp/'potcars/PBE.64'
        for name in ('Cu', 'O', 'H'): fake(library, name)
        window = Gtk.OffscreenWindow()
        window.set_default_size(900, 300)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        window.add(scroll)
        page = GeneralSettings(reopened, lambda: window)
        scroll.add(page)
        window.show_all()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        button = page.library_save
        assert button.get_mapped() and button.get_label() == 'Save'
        x, y = button.translate_coordinates(window, 0, 0)
        assert x + button.get_allocated_width() <= window.get_allocated_width()
        assert 0 <= y < window.get_allocated_height() < page.save_button.translate_coordinates(window, 0, 0)[1]
        assert page.library.get_allocated_width() > 80
        assert page.library.get_text() == '' and page.sphere.get_value() == 3.0
        from p4vasp import vasp_run
        for field in (page.program, page.mpi, page.launcher_save):
            assert field.get_mapped() and field.get_allocated_width() > 40
            assert field.translate_coordinates(window, 0, 0)[0]+field.get_allocated_width() <= window.get_allocated_width()
        with patch.object(Path, 'home', return_value=tmp):
            fake_exe = tmp/'vasp_std'
            fake_exe.touch()
            fake_exe.chmod(0o755)
            page.load_launchers()
            assert page.program.get_text() == ''
            page.program.set_text(str(tmp/'missing'))
            page.launcher_save.clicked()
            assert 'Cannot run' in page.launcher_info.get_text() and not vasp_run.settings_path().exists()
            with patch.dict(os.environ, VASP_EXE=str(fake_exe)):
                grid = page.program.get_parent()
                grid.get_child_at(3, 7).get_children()[1].clicked()
            assert page.program.get_text() == str(fake_exe)
            page.launcher_save.clicked()
            assert vasp_run.load_settings()['program'] == str(fake_exe)
            page.mpi.set_text(str(fake_exe))
            assert page.save()
            assert vasp_run.load_settings()['mpi'] == str(fake_exe)
            page.program.set_text('')
            page.load_launchers()
            assert page.program.get_text() == str(fake_exe)
        from p4vasp import mlip_manager
        with patch.object(Path, 'home', return_value=tmp):
            page.load_mlip()
            assert page.mlip_folder.get_text() == str(mlip_manager.default_root())
            assert page.mlip_save.get_mapped() and page.mlip_folder.get_allocated_width() > 80
            page.mlip_folder.set_text(str(tmp/'ML models'))
            page.mlip_save.clicked()
            assert mlip_manager.install_root() == (tmp/'ML models').resolve()
            page.mlip_folder.set_text(str(mlip_manager.application_dir()/'unsafe'))
            page.mlip_save.clicked()
            assert 'outside' in page.mlip_info.get_text()
            assert mlip_manager.install_root() == (tmp/'ML models').resolve()
            page.mlip_auto.clicked()
            assert page.save()
            assert mlip_manager.install_root() == mlip_manager.default_root()
        with patch('p4vasp.potcar.library_root', return_value=tmp/'potcars'):
            page.describe_library()
            assert 'PBE.64' in page.library_info.get_text() and '3 potentials' in page.library_info.get_text()
            page.library.set_text(str(tmp/'nothing-here'))
            assert 'Not usable' in page.library_info.get_text()
            assert page.save() is False and 'Not saved' in page.status.get_text()
            assert not (tmp/'profile/potcar.json').exists()
            page.library.set_text(str(library)); page.sphere.set_value(2.5)
            assert page.save() is True, page.status.get_text()
            assert 'POTCAR library' in page.status.get_text() and '2.5' in page.status.get_text()
            config = json.loads(ResourceStore(tmp, tmp/'backups', tmp/'profile').read('potcar')[0])
            assert config['library'] == str(library.resolve())
            assert general_settings.load(ResourceStore(tmp, tmp/'backups', tmp/'profile'))['sphere_size'] == 2.5
            from p4vasp.potcar import choose_library, settings
            assert choose_library(settings(ResourceStore(tmp, tmp/'backups', tmp/'profile'))) == library.resolve()
            assert page.save() is True and page.status.get_text() == 'No changes to save.'
            page.sphere.set_value(1.5)
            page.library.set_text(str(tmp/'missing'))
            button.clicked()
            assert 'Not saved' in page.library_info.get_text()
            assert settings(reopened)['library'] == str(library.resolve())
            second = tmp/'second library'/'PBE'
            fake(second, 'Cu')
            page.library.set_text(str(second.parent))
            button.clicked()
            assert 'Saved' in page.library_info.get_text()
            assert settings(ResourceStore(tmp, tmp/'backups', tmp/'profile'))['library'] == str(second.resolve())
            assert page.sphere.get_value() == 1.5 and general_settings.load(reopened)['sphere_size'] == 2.5
            page.library.set_text(str(library))
            page.library.emit('activate')
            assert settings(reopened)['library'] == str(library.resolve())
            page.library.set_text('')  # Auto again
            assert page.save() is True
            assert json.loads(ResourceStore(tmp, tmp/'backups', tmp/'profile').read('potcar')[0])['library'] == ''
        window.destroy()
    general_settings.load(refresh=True)
print('general settings: OK', flush=True)
os._exit(0)
