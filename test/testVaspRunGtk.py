"""Private-display VASP runner UI using a fake process and synthetic inputs."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from p4vasp import vasp_run as runner
from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.glade import XML
from p4vasp.applet import appletfactory, applets, setAppletFrame
from p4vasp.gtk3.ai_window import MenuWindow
from p4vasp.gtk3 import icons

ROOT = Path(__file__).resolve().parents[1]
assert Gtk.init_check()[0], 'Requires private GTK display'


def pump(done=lambda: True):
    deadline = time.monotonic()+8
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if done():
            return
        time.sleep(.02)
    raise AssertionError('GUI timed out')


with tempfile.TemporaryDirectory() as temp, patch.object(Path, 'home', return_value=Path(temp)), \
     patch.object(runner, 'SESSION', runner.RunSession()):
    folder = Path(temp)/'job space 中文'; folder.mkdir()
    poscar = 'Cu\n1\n4 0 0\n0 4 0\n0 0 4\nCu\n1\nCartesian\n2 2 2\n'
    for name, text in dict(POSCAR=poscar, POTCAR='synthetic marker', INCAR='ENCUT = 300\n',
                           KPOINTS='Gamma\n0\nGamma\n1 1 1\n').items():
        (folder/name).write_text(text)
    history = poscar.split('Cartesian')[0] + ''.join(
        'Direct configuration= %d\n%s 0.5 0.5\n' % (i, x)
        for i, x in enumerate((0.5, 0.6, 0.7), 1))
    exe = Path(temp)/'fake-vasp'
    exe.write_text('#!' + sys.executable + '\nimport pathlib, time\nprint("iteration output\\n"*250)\nprint("FAKE VASP START",flush=True)\n'
                   'while not pathlib.Path("STOPCAR").exists(): time.sleep(.02)\n'
                   'pathlib.Path("CONTCAR").write_text(pathlib.Path("POSCAR").read_text().replace("2 2 2","2.8 2 2"))\n'
                   f'if not pathlib.Path("XDATCAR").exists(): pathlib.Path("XDATCAR").write_text({history!r})\n')
    exe.chmod(0o755)
    runner.save_settings(dict(runner.DEFAULTS, program=str(exe), ranks=1, folder=str(folder)))
    ns = {'__name__': 'vasp_ui_test', '__file__': str(ROOT/'p4v.py')}
    exec(compile((ROOT/'p4v.py').read_text().split('\nschedule(init())')[0], str(ROOT/'p4v.py'), 'exec'), ns)
    frame = ns['Frame']()
    frame.xml = XML(str(ROOT/'data/glade2/frame.glade'), 'frame_box')
    frame.applet_box = frame.xml.get_widget('applet_box')
    frame.toolbar = frame.xml.get_widget('toolbar')
    frame.menubar = frame.xml.get_widget('menubar')
    host = Gtk.OffscreenWindow(); host.set_size_request(1160, 900)
    host.add(frame.xml.get_widget('frame_box')); frame.root_window = host
    setAppletFrame(frame); appletfactory().registerApplets()
    applets().notify_on_append.append(lambda repo, applet: frame.showApplet(applet))
    frame.createHelpMenu()
    for button in frame.toolbar.get_children():
        if button.get_name().startswith('astart '):
            button.connect('clicked', ns['startApplet'], button.get_name().split()[1], frame)
    with patch.object(icons, 'classic', return_value=False):
        icons.style_sidebar(frame.toolbar)
    host.show_all(); pump()
    labels = [b.get_label() for b in frame.toolbar.get_children()]
    assert labels[-3:] == ['MLIP', 'VASP', 'AI chat']
    vasp = frame.xml.get_widget('astart p4vasp.applet.VaspRunApplet.VaspRunApplet')
    vasp.emit('clicked'); pump()
    page = frame.embedded_applet.page
    assert page.program.get_text() == str(exe) and page.ranks.get_value_as_int() == 1
    assert page.run_button.get_mapped() and page.viewer.frames
    assert not page.viewer.loop.get_sensitive() and not page.viewer.buttons["play"].get_sensitive()
    assert any(c[0] == 'Sidebar › VASP' for c in MenuWindow()._sidebar())
    assert not page.mpi_options.get_visible() and page.threads.get_mapped()
    from p4vasp.gtk3.general_settings import GeneralSettings
    from p4vasp.resource_data import ResourceStore
    general = GeneralSettings(ResourceStore(), lambda: host)
    assert general.program.get_text() == str(exe)
    general.mpi.set_text(str(exe))
    general.launcher_save.clicked()
    assert runner.load_settings()['mpi'] == page.mpi.get_text() == str(exe)
    assert runner.load_settings()['folder'] == str(folder)
    general.mpi.set_text('')
    general.launcher_save.clicked()
    assert page.mpi.get_text() == ''
    general.destroy()
    page.threads.set_value(3)
    with patch.object(runner, 'detect_mpi', return_value='/opt/mpi/bin/mpiexec'):
        page.ranks.set_value(4)
        assert page.mpi_options.get_visible() and not page.mpi_options.get_expanded()
        assert page.settings()['mpi'] == '/opt/mpi/bin/mpiexec'
        assert not page.preferences()['mpi']
        page.mpi_options.set_expanded(True)
        page.mpi.set_text('/other/mpi')
        assert page.settings()['mpi'] == '/other/mpi'
        assert '/other/mpi' in page.launch_hint.get_text()
        page.program.set_text(str(Path(temp)/'run-vasp'))
        host.show_all(); pump()
        assert not page.mpi_options.get_mapped() and not page.threads.get_mapped()
        assert 'run-vasp' in page.launch_hint.get_text()
        assert page.settings()['threads'] == 1 and not page.settings()['mpi']
        page.program.set_text(r'C:\VASP\Run-VASP.CMD')
        host.show_all(); pump()
        assert not page.mpi_options.get_mapped() and not page.threads.get_mapped()
        assert page.settings()['threads'] == 1 and not page.settings()['mpi']
        page.save_button.clicked()
        assert runner.load_settings()['threads'] == 3
        page.program.set_text(str(exe))
        assert page.settings()['threads'] == 3 and page.settings()['mpi'] == '/other/mpi'
        page.mpi.set_text('')
        page.ranks.set_value(1)
    with patch.object(runner, 'detect_mpi', return_value=''):
        host.set_size_request(765, 635)
        page.ranks.set_value(4)
        page.set_position(245)
        pump(lambda: page.mpi.get_mapped() and page.get_allocated_width() < 765)
        assert page.mpi_options.get_expanded()
        assert page.get_child1().translate_coordinates(host,0,0)[0] >= frame.toolbar.get_allocated_width()
        for control in (page.folder, page.program, page.mpi, page.check, page.run_button):
            assert control.translate_coordinates(host,0,0)[0] > frame.toolbar.get_allocated_width()
        assert page.viewer.get_allocated_width() > 200
    page.ranks.set_value(1)
    page.threads.set_value(1)
    page.set_position(400)
    host.set_size_request(1160, 900)
    broken = Path(temp)/'vasp_gam'
    broken.write_text('#!' + sys.executable + '\nprint("vasp_gam: error while loading shared libraries: '
                      'libmkl_intel_lp64.so.3: cannot open shared object file: No such file or directory")\n'
                      'raise SystemExit(127)\n')
    broken.chmod(0o755)
    page.program.set_text(str(broken))
    page.variant.set_active_id('gam')
    page.run_button.clicked()
    pump(lambda: runner.SESSION.poll() == 127)
    page.refresh()
    assert 'libmkl_intel_lp64.so.3' in page.status.get_text() and 'oneAPI' in page.status.get_text()
    # Use a temporary log and real GTK layout to check scrolling across refreshes.
    def displayed():
        buf = page.output.get_buffer()
        return buf.get_text(*buf.get_bounds(), True)

    def at_end():
        adj = page.output.get_parent().get_vadjustment()
        return adj.get_upper() > adj.get_page_size() and adj.get_upper()-adj.get_page_size()-adj.get_value() < 2

    test_log = folder/'scroll.log'
    with patch.object(runner.SESSION, 'log', test_log):
        test_log.write_text(''.join('iteration %d\n' % i for i in range(300)))
        page.refresh()
        pump(at_end)
        with test_log.open('a') as stream:
            stream.write('latest line\n')
        page.refresh()
        pump(lambda: displayed().endswith('latest line\n') and at_end())
        adj = page.output.get_parent().get_vadjustment()
        adj.set_value(175)
        pump()
        position = adj.get_value()
        before = displayed()
        with test_log.open('a') as stream:
            stream.write(''.join('next iteration %d\n' % i for i in range(5000)))
        page.refresh()
        pump()
        assert adj.get_value() == position and displayed() == before
        adj.set_value(adj.get_upper()-adj.get_page_size())
        page.refresh()
        pump(lambda: displayed() == runner.SESSION.tail() and at_end())
        with test_log.open('a') as stream:
            stream.write('final line\n')
        page.refresh()
        pump(lambda: displayed().endswith('final line\n') and at_end())
        adj.set_value(0)
    page.refresh()
    assert 'libmkl_intel_lp64.so.3' in displayed()
    print('PASS VASP log follows output, pauses while reading and resumes across 64 KiB rollover')
    page.program.set_text(str(exe))
    page.variant.set_active_id('std')
    page.check.clicked(); pump()
    assert 'Input files and launcher found' in page.status.get_text()
    page.run_button.clicked()
    pump(lambda: runner.SESSION.running() and 'FAKE VASP START' in runner.SESSION.tail())
    assert not page.run_button.get_sensitive() and page.stop_button.get_sensitive()
    old_page = page
    frame.getMenuItem(['Tips']).activate(); pump()
    assert old_page.alive and not old_page.get_mapped() and runner.SESSION.running()
    vasp.emit('clicked'); pump()
    page = frame.embedded_applet.page
    assert page is old_page and page.get_mapped() and not page.run_button.get_sensitive()
    assert 'Running' in page.summary.get_text()
    pump(lambda: 'FAKE VASP START' in displayed() and at_end())
    with runner.SESSION.log.open('a') as stream:
        stream.write('new output while running\n')
    pump(lambda: displayed().endswith('new output while running\n') and at_end())
    page.stop_button.clicked()
    pump(lambda: runner.SESSION.poll() is not None)
    page.refresh(); pump()
    assert runner.SESSION.details['returncode'] == 0
    assert page.run_button.get_sensitive() and not page.stop_button.get_sensitive()
    assert 'Finished' in page.summary.get_text()
    view = page.viewer
    pump(lambda: len(view.frames) == 3)
    assert view.loop.get_sensitive() and view.index == 2 and all(b.get_sensitive() for b in view.buttons.values())
    view.buttons['first'].clicked()
    view.buttons['forward'].clicked()
    assert view.index == 1 and view.view.data['positions'][0][0] == 2.4
    page.refresh()
    assert view.index == 1
    view.buttons['back'].clicked()
    assert view.index == 0
    view.buttons['last'].clicked()
    view.loop.set_active(True)
    view.buttons['play'].clicked()
    assert view.index == 0
    pump(lambda: view.index == 2)
    pump(lambda: view.index == 0)
    view.buttons['play'].clicked()
    assert view.play_id is None
    view.scale.set_value(1)
    assert view.index == 1
    print('PASS VASP finished job step, seek, refresh, play, pause and loop')
    with patch.object(frame, 'openDroppedPaths') as opened:
        page.open_button.clicked()
        opened.assert_called_once_with([str(folder/'CONTCAR')])
    assert page.restart.get_mapped() and not page.restart.get_active()
    (folder/'STOPCAR').unlink()
    with patch('p4vasp.run_backup.shutil.copy2', side_effect=OSError('disk full')):
        page.restart.set_active(True)
        page.run_button.clicked()
        pump(lambda: not runner.SESSION.preparing)
        assert page.run_button.get_sensitive() and 'disk full' in page.status.get_text()
        assert not runner.SESSION.running()
    page.restart.set_active(True)
    page.check.clicked()
    assert not list((folder/'p4vasp_backups').iterdir())
    page.run_button.clicked()
    assert not page.run_button.get_sensitive()
    pump(lambda: not runner.SESSION.preparing and runner.SESSION.running())
    backup = Path(runner.SESSION.details['backup'])
    assert (backup/'CONTCAR').is_file() and str(backup) in page.summary.get_text()
    assert not page.restart.get_active()
    page.stop_button.clicked()
    pump(lambda: runner.SESSION.poll() is not None)
    page.refresh()
    assert [name for name, _ in page.viewer.frames] == ['POSCAR', 'CONTCAR']
    assert 'XDATCAR' in runner.SESSION.previous_files
    draw_deadline = time.monotonic()+.2
    pump(lambda: time.monotonic() > draw_deadline)
    if os.environ.get('P4VASP_VASP_SHOT'):
        host.get_pixbuf().savev(os.environ['P4VASP_VASP_SHOT'], 'png', [], [])
    host.destroy()
print('PASS VASP sidebar settings/check/run/preview/log/STOPCAR/results and page-switch persistence')
