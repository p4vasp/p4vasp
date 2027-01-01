"""Sidebar MLIP (from V2, 1.3.0): real run with ASE's EMT test potential.

Needs a display and a Python with ASE named by P4VASP_SCIENCE_PYTHON (or
P4VASP_ASE_PYTHON); without ASE the test checks the page and the missing-environment
hint only.
"""
import os, sys, time, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'lib'), str(ROOT/'src')]
folder = Path(tempfile.mkdtemp(prefix='p4v-relax-'))
# two Cu atoms too close along x in a 6 Å box: EMT pushes them apart
(folder/'POSCAR').write_text('Cu2 too close\n1.0\n6 0 0\n0 6 0\n0 0 6\nCu\n2\nCartesian\n0 0 0\n2.0 0 0\n')
os.chdir(folder)
sys.argv = ['p4v.py', str(folder/'POSCAR')]

from p4vasp.gtk3 import Gtk
from p4vasp import scheduler
from p4vasp.applet import getAppletFrame, applets
assert Gtk.init_check()[0], 'no display'
ns = {'__name__': 'relax_test', '__file__': str(ROOT/'p4v.py')}
exec(compile((ROOT/'p4v.py').read_text().split('\nschedule(init())')[0], str(ROOT/'p4v.py'), 'exec'), ns)
# Exercise the real sidebar resource and applet registry without FLTK/X11 or
# restoring a user's desktop/session setup.
from p4vasp.gtk3.glade import XML
from p4vasp.applet import appletfactory, setAppletFrame
from p4vasp.SystemPM import PoscarSystemPM, systemlist
systemlist().activate(PoscarSystemPM(str(folder/'POSCAR')))
frame = ns['Frame']()
frame.xml = XML(str(ROOT/'data/glade2/frame.glade'), 'frame_box')
frame.applet_box = frame.xml.get_widget('applet_box')
frame.toolbar = frame.xml.get_widget('toolbar')
host = Gtk.OffscreenWindow()
host.set_default_size(1100, 850)
host.add(frame.xml.get_widget('frame_box'))
frame.root_window = host
setAppletFrame(frame)
appletfactory().registerApplets()
applets().notify_on_append.append(lambda repository, applet: frame.showApplet(applet))
for button in frame.toolbar.get_children():
    if button.get_name().startswith('astart '):
        button.connect('clicked', ns['startApplet'], button.get_name().split()[1], frame)
host.show_all()


def pump(t=1.5, until=None):
    end = time.monotonic()+t
    while time.monotonic() < end:
        for _ in range(40):
            next(scheduler())
            if Gtk.events_pending():
                Gtk.main_iteration()
        if until is not None and until():
            return True
        time.sleep(.01)
    return False


pump(5)
frame = getAppletFrame()
frame.xml.get_widget('astart p4vasp.applet.MlipApplet.MlipApplet').emit('clicked')
pump(2)
mlip = frame.embedded_applet
assert type(mlip).__name__ == 'MlipApplet'
page = mlip.page

def displayed():
    buf = page.output.get_buffer()
    return buf.get_text(*buf.get_bounds(), True)

right = page.get_child2()
assert right.get_orientation() == Gtk.Orientation.VERTICAL
assert right.get_child1() is page.viewer and page.output.is_ancestor(right.get_child2())
assert page.settings.is_ancestor(page.get_child1())
assert page.viewer.get_mapped() and page.output.get_mapped()
assert page.viewer.get_allocated_height() > 200 and page.output.get_allocated_height() > 60
assert not page.output.get_editable()
print('PASS MLIP split layout', page.viewer.get_allocated_height(), page.output.get_allocated_height())
buttons = frame.xml.get_widget('astart p4vasp.applet.MlipApplet.MlipApplet').get_parent().get_children()
mlip_button = frame.xml.get_widget('astart p4vasp.applet.MlipApplet.MlipApplet')
assert frame.xml.get_widget('astart p4vasp.applet.HelpApplet.HelpApplet') is None
assert buttons[-3] is mlip_button and mlip_button.get_mapped()
assert buttons[-1].get_name().endswith('ChatContextApplet.ChatContextApplet')
shot = os.environ.get('P4VASP_MLIP_SHOT')
if shot: host.get_pixbuf().savev(shot, 'png', [], [])
from p4vasp.gtk3.ai_window import MenuWindow
assert any(c[0] == 'Sidebar › MLIP' for c in MenuWindow()._sidebar())
assert page.source.get_active_text() == 'POSCAR' or page.chosen_system() is not None, page.source.get_active_text()
assert page.frame.get_active_id() == 'shown' and page.model.get_active_id() == 'mace-mp-medium'
assert not page.task_choice.get_visible()
page.model.set_active_id('uma-s-1p1')
assert page.task_choice.get_visible(), 'UMA needs a task'
page.model.set_active_id('emt')
assert not page.save_button.get_sensitive() and not page.open_button.get_sensitive()
from unittest.mock import patch
from threading import Event
from p4vasp.mlip_manager import Operation

# An install must survive navigation even if it completes while detached.
models_button = frame.xml.get_widget('astart p4vasp.applet.ModelsApplet.ModelsApplet')
def install_across_pages(outcome):
    release = Event()
    def install(job, *args, **kwargs):
        job.progress('Installing packages…')
        assert release.wait(10)
        job.check_cancelled()
        return 'Installation finished'

    with patch('p4vasp.gtk3.mlip_manager.find_python', return_value=None), \
            patch.dict(os.environ, P4VASP_MACE_PYTHON=''), \
            patch('p4vasp.gtk3.mlip_folder.install_dialog', return_value=(folder, sys.executable, True)), \
            patch.object(Operation, 'install', autospec=True, side_effect=install) as worker:
        page.model.set_active_id('mace-mp-medium')
        manager = page.manager
        manager.refresh()
        manager.install.clicked()
        job = manager.job
        try:
            assert job and pump(3, lambda: manager.status.get_text() == 'Installing packages…')
            models_button.emit('clicked')
            pump(.15)
            assert frame.embedded_applet is not mlip and not page.get_mapped()
            assert page.alive and not job.cancelled.is_set(), 'Leaving MLIP canceled installation'
            mlip_button.emit('clicked')
            pump(.15)
            assert frame.embedded_applet is mlip and manager.job is job
            assert manager.stop.get_mapped() and not manager.install.is_sensitive()
            assert manager.status.get_text() == 'Installing packages…'
            if outcome == 'cancel':
                manager.stop.clicked()
                assert job.cancelled.is_set()
            else:
                models_button.emit('clicked')
                if outcome == 'quit':
                    with patch.object(ns['gtk'], 'main_quit') as quit_loop:
                        frame.quitNow(host)
                        quit_loop.assert_called_once()
                    assert job.cancelled.is_set() and not page.alive
                    return
        finally:
            release.set()
        assert pump(3, lambda: manager.job is None)
        if outcome != 'cancel':
            mlip_button.emit('clicked')
            pump(.15)
        assert frame.embedded_applet is mlip and page.get_mapped()
        assert manager.status.get_text() == ('Installation finished' if outcome == 'finish' else 'Canceled.')
        assert not manager.stop.get_visible() and manager.install.is_sensitive()
        worker.assert_called_once()
    page.model.set_active_id('emt')

for outcome in ('finish', 'cancel'):
    install_across_pages(outcome)
print('PASS MLIP install survives navigation, background completion and explicit cancellation')
from p4vasp.gtk3.file_dialogs import FolderDialog, CompactFileDialog
original = page.chosen_system()
for button in (page.open_poscar, page.open_folder):
    assert button.get_mapped() and button.get_allocated_width() > 50
alternate = folder/'CONTCAR'
alternate.write_text((folder/'POSCAR').read_text().replace('2.0 0 0', '2.5 0 0'))
with patch.object(Gtk.Dialog, 'run', return_value=Gtk.ResponseType.OK), patch.object(
        CompactFileDialog, 'destination', return_value=alternate):
    page.open_poscar.clicked()
assert page.chosen_system().file == alternate and not page.frame.get_sensitive()
assert page.viewer.frames[0][1]['positions'][1][0] == 2.5
page.refresh_systems()
assert page.chosen_system().file == alternate
page.source.set_active(page.systems.index(original))
assert page.frame.get_sensitive() and page.chosen_system() is original
assert page.frame.get_active_id() == 'shown'
assert page.viewer.frames[0][1]['positions'][1][0] == 2.0
page.frame.set_active_id('final')
assert page.viewer.frames[0][1]['positions'][1][0] == 2.5
page.frame.set_active_id('initial')
assert page.viewer.frames[0][1]['positions'][1][0] == 2.0
other = folder/'other'
other.mkdir()
(other/'CONTCAR').write_bytes(alternate.read_bytes())
with patch.object(FolderDialog, 'run', return_value=str(other)):
    page.open_folder.clicked()
assert page.chosen_system().file == other/'CONTCAR'
page.source.set_active(page.systems.index(original))
with patch.object(FolderDialog, 'run', side_effect=[None, str(folder/'missing'), str(folder)]):
    page.open_folder.clicked()
    assert page.chosen_system() is original
    page.open_folder.clicked()
    assert page.chosen_system() is original and 'missing' in page.input_info.get_text()
    page.open_folder.clicked()
assert page.chosen_system().file == folder/'POSCAR'
assert page.viewer.frames[0][1]['positions'][1][0] == 2.0
assert page.request()[2].PATH == str(folder)
print('PASS MLIP direct input, preview, refresh, cancel and POSCAR priority')

# A growing scratch file, including a partially written last record.
from p4vasp.mlip_task import StepGeometry
import struct
page.input_style = page.viewer.frames[0][1]
def record(i):
    return struct.pack('<15d', 6,0,0, 0,6,0, 0,0,6+i/1000, 0,0,0, 2+i/1000,0,0)
with (folder/'optimizer.bin').open('wb') as stream:
    stream.write(record(0)+record(1)+record(2)[:16])
page.show_steps(StepGeometry(folder, 2))
assert page.viewer.index == 1 and len(page.viewer.frames) == 2
page.viewer.buttons['play'].clicked()
assert page.viewer.playing and page.viewer.index == 0
with (folder/'optimizer.bin').open('ab') as stream:
    stream.write(record(2)[16:])
    for i in range(3, 501):
        stream.write(record(i))
page.show_steps(StepGeometry(folder, 2))
assert page.viewer.playing and page.viewer.index == 0 and len(page.viewer.frames) == 501
page.viewer.buttons['play'].clicked()
page.viewer.scale.set_value(317)
assert page.viewer.view.data['positions'][1][0] == 2.317
assert page.viewer.view.data['cell'][2][2] == 6.317
page.preview_input()
print('PASS MLIP live preview, partial record, 501 steps, cell, inspection and seek')
page.fmax.set_text('abc')
page.build()
assert 'fmax must be a number' in page.status.get_text(), page.status.get_text()
page.fmax.set_text('0.05')
print('PASS AI pre-relax tab: systems, frame, models (task only for UMA), input check')

from p4vasp.mlip_launcher import find_python
if find_python('emt') is None:
    print('SKIP real EMT run: no Python with ASE (set P4VASP_SCIENCE_PYTHON)')
    os._exit(0)
page.build()
assert page.task is not None and page.cancel_button.get_sensitive() and not page.build_button.get_sensitive()
with patch.object(page.task, 'progress', return_value='BFGS: live step'):
    assert page.tick('Running') and displayed() == 'BFGS: live step'
models_button.emit('clicked')
assert page.alive and not page.get_mapped()
assert pump(120, until=lambda: page.task is None), 'relaxation did not finish'
mlip_button.emit('clicked')
pump(.2)
assert frame.embedded_applet is mlip and page.get_mapped()
assert page.result is not None, page.status.get_text()
result = page.result
assert result['model'] == 'emt' and result['natoms'] == 2 and result['converged'], result
frames = page.viewer.frames
assert len(frames) == len(result['frames']) >= 2 and page.viewer.index == len(frames)-1
assert frames[0][0] == 'Before relaxation' and frames[-1][0].startswith('After relaxation')
import numpy as np
first, last = (np.array(frames[i][1]['positions']) for i in (0, -1))
assert np.linalg.norm(last[1]-last[0]) > np.linalg.norm(first[1]-first[0])+0.1, 'atoms should move apart'
assert len(frames) == result['steps'] + 1
view = page.viewer
assert view.loop.get_sensitive() and all(button.get_sensitive() for button in view.buttons.values())
view.buttons['first'].clicked()
view.buttons['forward'].clicked()
assert view.index == 1
view.buttons['back'].clicked()
assert view.index == 0
view.buttons['last'].clicked()
view.loop.set_active(True)
view.buttons['play'].clicked()
assert view.index == 0
assert pump(8, until=lambda: view.index == len(frames)-1)
assert pump(2, until=lambda: view.index == 0)
view.buttons['play'].clicked()
assert not view.playing
view.scale.set_value(1)
assert view.index == 1
assert 'BFGS:' in displayed() and 'Energy' in displayed() and 'fmax' in displayed(), displayed()
assert 'Converged' in displayed() and 'not VASP energies' in displayed()
assert page.save_button.get_sensitive()
print('PASS real EMT pre-relax: steps in the viewer, summary, save enabled')

assert not page.restart.get_mapped() and not page.restart.get_active()
page.advanced.set_expanded(True)
assert pump(2, until=lambda: page.restart.get_mapped())
page.steps.set_text('200')
assert page.build() is None and page.result is result
previous = Path(result['folder'])
trajectory = (previous/'relax_mlip.traj').read_bytes()
with patch('p4vasp.run_backup.shutil.copy2', side_effect=OSError('disk full')), patch('p4vasp.mlip_task.RelaxTask.call') as call:
    page.restart.set_active(True)
    page.build()
    assert pump(30, until=lambda: page.task is None)
    call.assert_not_called()
    assert page.viewer.frames is frames and page.viewer.index == 1
    assert page.result is result and page.save_button.get_sensitive() and 'disk full' in page.status.get_text()
from types import SimpleNamespace
request, poscar, system, description = page.request()
unsaved = SimpleNamespace(NAME=system.NAME, PATH=None)
page.restart.set_active(True)
with patch.object(page, 'request', return_value=(request, poscar, unsaved, description)), patch(
        'p4vasp.gtk3.file_dialogs.FolderDialog') as chooser:
    chooser.return_value.run.return_value = None
    assert page.build() is None and page.result is result and page.task is None
    chooser.return_value.run.assert_called_once()
task = page.build()
assert pump(120, until=lambda: page.task is None)
assert task.backup.parent == folder/'p4vasp_backups', task.backup
assert task.backup.name.startswith('mlip-')
assert task.backup and str(task.backup) in displayed(), page.status.get_text()
assert not previous.exists() and not page.restart.get_active()
assert (task.backup/'previous'/'relax_mlip.traj').read_bytes() == trajectory
assert (task.backup/'POSCAR').read_text() == result['input_text']
result = page.result
print('PASS restart guard, failed backup, EMT rerun and retained trajectory')

# Save: the folder dialog writes through its writer; take the dialog out of the loop
import p4vasp.gtk3.single_atom as single_atom
target = Path(tempfile.mkdtemp(prefix='p4v-relax-out-'))


class Dialog:
    def __init__(self, parent, symbol, directory=None, **options):
        self.options = options

    def run(self):
        return self.options['writer'](str(target), self.options['folder_name'])


real = single_atom.InputFolderDialog
single_atom.InputFolderDialog = Dialog
try:
    output = page.save()
finally:
    single_atom.InputFolderDialog = real
out = Path(output)
assert out.name == 'Cu2_too_close_mlip', out
assert {p.name for p in out.iterdir()} >= {'POSCAR', 'POSCAR_initial', 'relax_mlip.traj', 'relax_mlip.json'}
assert (out/'POSCAR_initial').read_text().startswith('Cu2 too close')
assert page.open_button.get_sensitive()
before = len(list(applets())) and len(__import__('p4vasp.SystemPM', fromlist=['x']).systemlist())
page.open_saved()
pump(3)
from p4vasp.SystemPM import systemlist
assert len(systemlist()) == before+1, (before, len(systemlist()))
saved_frames = page.viewer.frames
models_button.emit('clicked')
mlip_button.emit('clicked')
pump(.2)
assert page.result is result and page.viewer.frames is saved_frames and page.open_button.get_sensitive()
print('PASS save to a new folder (POSCAR, POSCAR_initial, trajectory, record) and open in p4vasp')
page.changed()
assert page.result is None and not Path(result['folder']).exists(), 'scratch folder removed'
install_across_pages('quit')
print('PASS quit cancels detached installation')
os._exit(0)
