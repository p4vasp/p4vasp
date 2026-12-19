"""Exercise the real sidebar and Run page with no desktop windows or VASP."""
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def main():
    from p4vasp.gtk3 import Gtk
    from p4vasp.gtk3.icons import style_sidebar
    from p4vasp.applet import applets, appletfactory, setAppletFrame
    from p4vasp import general_settings, util
    from p4vasp.gtk3.general_settings import GeneralSettings
    from p4vasp.resource_data import ResourceStore
    from p4vasp.applet.RunApplet import RunPage
    from p4vasp.vasp_run import RunSession

    def pump():
        for _ in range(10):
            while Gtk.events_pending():
                Gtk.main_iteration()
            time.sleep(.01)

    ns = {'__name__': 'run_test'}
    exec(compile((ROOT/'p4v.py').read_text().split('\nschedule(init())')[0], 'p4v.py', 'exec'), ns)
    frame = ns['Frame']()
    setAppletFrame(frame)
    appletfactory().registerApplets()
    frame.toolbar = util.loadGlade('frame.glade', 'toolbar').get_widget('toolbar')
    style_sidebar(frame.toolbar)
    frame.initToolbarAppletButtons()
    win = Gtk.OffscreenWindow()
    win.set_size_request(920, 700)
    box = Gtk.Box()
    win.add(box)
    box.pack_start(frame.toolbar, False, False, 0)

    def host(repo, applet):
        if not applet.applet_ready:
            frame.embedded_applet = applet
            box.pack_start(applet.createPanel(), True, True, 0)
            applet.initUI()
            applet.applet_ready = True

    applets().notify_on_append.append(host)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)/'calculation with spaces'
        folder.mkdir()
        (folder/'INCAR').write_text('ENCUT = 400')
        (folder/'POSCAR').write_text('Cu\n1\n3 0 0\n0 3 0\n0 0 3\nCu\n2\nDirect\n0 0 0\n.5 .5 .5\n')
        (folder/'POTCAR').write_text('TITEL = PAW Cu\nZVAL = 11; ENMAX = 300\nprivate data\n')
        exe = Path(temp)/'fake VASP.exe'
        exe.write_text('#!/bin/sh\npwd\necho "threads=$OMP_NUM_THREADS"\nsleep 0.3\n')
        exe.chmod(0o700)
        mpi = Path(temp)/'fake launcher'
        mpi.write_text('#!/bin/sh\necho "$1 $2"\nexec "$3"\n')
        mpi.chmod(0o700)
        store = ResourceStore(ROOT, Path(temp)/'backup', Path(temp)/'profile')
        with patch('p4vasp.resource_data.ResourceStore', return_value=store), patch.dict(os.environ, PATH=''):
            general_settings.load(refresh=True)
            run = next(b for b in frame.toolbar.get_children() if b.get_label() == 'Run')
            run.emit('clicked')
            page = frame.embedded_applet.page
            win.show_all()
            pump()
            assert run.get_mapped() and page.cores.get_value_as_int() == 4
            assert not page.start.get_sensitive() and page.help.get_mapped()
            assert page.help.get_children()[0].get_mapped()
            assert 'mpiexec' in page.notice.get_text()
            if len(sys.argv) > 1:
                win.get_pixbuf().savev(sys.argv[1]+'.initial.png', 'png', [], [])
            page.cores.set_value(1)
            assert not page.help.get_visible()
            page.cores.set_value(4)
            preferences = Gtk.OffscreenWindow()
            settings = GeneralSettings(store, lambda: preferences)
            preferences.add(settings)
            preferences.show_all()
            pump()
            assert settings.vasp_cores.get_mapped() and settings.vasp_cores.get_value_as_int() == 4
            assert all(field.get_mapped() for field in settings.executables.values())
            frame._settings_dialog = preferences
            preferences.general = settings
            settings.executables['mpi_executable'].set_text(str(mpi))
            settings.vasp_cores.set_value(2)
            assert settings.save(), settings.status.get_text()
            assert page.cores.get_value_as_int() == 2 and not page.help.get_visible()
            with patch('p4vasp.applet.RunApplet.FolderDialog') as choose:
                choose.return_value.run.return_value = str(folder)
                page.choose.clicked()
                assert page.folder == folder
            assert general_settings.load(store)['vasp_cores'] == 2
            assert not page.start.get_sensitive() and 'KPOINTS' in page.notice.get_text()
            (folder/'KPOINTS').write_text('Automatic\n0\nGamma\n2 2 2\n')
            page.refresh()
            assert not page.start.get_sensitive()
            assert page.buttons.get_children()[4] is page.program
            assert page.program.get_mapped()
            with patch('p4vasp.applet.RunApplet.CompactFileDialog') as picker:
                picker.return_value.run.return_value = None
                page.program.clicked()
                assert not page.start.get_sensitive()
                picker.return_value.run.return_value = str(exe)
                page.program.clicked()
            assert general_settings.load(store)['vasp_executable'] == str(exe)
            assert settings.executables['vasp_executable'].get_text() == str(exe)
            assert page.program_path.get_text() == str(exe)
            assert page.start.get_sensitive()
            (folder/'OUTCAR').write_text('old')
            with patch('p4vasp.applet.RunApplet.Gtk.MessageDialog') as warning:
                warning.return_value.run.return_value = Gtk.ResponseType.CANCEL
                page.start.clicked()
                assert warning.called and page.session.process is None
            (folder/'OUTCAR').unlink()
            buf = page.text.get_buffer()
            for name, expected in [('INCAR','ENCUT'), ('KPOINTS','Gamma'), ('POTCAR','ZVAL'), ('POSCAR','Direct')]:
                page.files[name].clicked()
                pump()
                text = buf.get_text(*buf.get_bounds(), True)
                assert expected in text and 'private data' not in text, text
            for name in ('INCAR', 'POSCAR', 'KPOINTS', 'POTCAR'):
                assert not page.files[name].get_child().get_layout().is_ellipsized()
            assert page.view.get_mapped() and page.view.data
            assert page.session.process is None
            if len(sys.argv) > 1:
                win.get_pixbuf().savev(sys.argv[1], 'png', [], [])
        if os.name != 'nt':
            page.start.clicked()
            assert page.session.running() and not page.start.get_sensitive(), page.notice.get_text()
            assert not page.program.get_sensitive()
            assert page.buttons.get_children()[4] is page.program
            other = RunPage(page.session)
            assert not other.start.get_sensitive()
            other.destroy()
            assert page.session.process.wait(timeout=5) == 0
            output = page.session.log.read_text()
            assert '-n 2' in output and str(folder.resolve()) in output and 'threads=1' in output, output
            for _ in range(10):
                pump()
                if page.start.get_sensitive():
                    break
            assert page.start.get_sensitive() and 'Exit code 0' in page.notice.get_text()
            serial = RunSession()
            serial.start(folder, {'vasp_executable': str(exe)}, 1)
            assert serial.process.wait(timeout=5) == 0 and '-n' not in serial.log.read_text()
    print('PASS Run sidebar, previews, MPI guidance, preferences and local launcher', flush=True)


if __name__ == '__main__':
    sys.excepthook = lambda *args: (traceback.print_exception(*args), os._exit(1))
    main()
    os._exit(0)
