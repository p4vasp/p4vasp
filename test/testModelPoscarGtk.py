"""Offscreen model export and handoff through real menu and toolbar widgets."""
from pathlib import Path
import json
from testPotcar import fake
import sys
import tempfile
import time
from unittest.mock import patch

from p4vasp import scheduler
from p4vasp.applet import appletfactory, applets, setAppletFrame
from p4vasp.gtk3 import Gdk, Gtk
from p4vasp.gtk3.structure_shortcuts import StructureShortcuts
from p4vasp.gtk3.glade import XML
from p4vasp.SystemPM import getCurrentSystemPM, PoscarSystemPM, SetupPM, systemlist

ROOT = Path(__file__).resolve().parents[1]
assert Gtk.init_check()[0]
ns = {'__name__': 'model_poscar_test', '__file__': str(ROOT/'p4v.py')}
exec(compile((ROOT/'p4v.py').read_text().split('\nschedule(init())')[0], str(ROOT/'p4v.py'), 'exec'), ns)
frame = ns['Frame']()
frame.xml = XML(str(ROOT/'data/glade2/frame.glade'), 'frame_box')
frame.applet_box = frame.xml.get_widget('applet_box')
frame.toolbar = frame.xml.get_widget('toolbar')
host = Gtk.OffscreenWindow()
host.set_size_request(1120, 850)
host.add(frame.xml.get_widget('frame_box'))
frame.root_window = host
setAppletFrame(frame)
appletfactory().registerApplets()
applets().notify_on_append.append(lambda repo, applet: frame.showApplet(applet))
frame.initToolbarAppletButtons()
menu = frame.xml.get_widget('save_system')
frame.xml.signal_connect('show_save_system_fileselection', frame.show_save_system_fileselection)
StructureShortcuts(host, frame.show_save_system_fileselection, getCurrentSystemPM)
host.show_all()


def pump():
    for _ in range(15):
        next(scheduler())
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.01)


def click(name):
    frame.xml.get_widget('astart p4vasp.applet.%s.%s' % (name, name)).emit('clicked')
    pump()


config = json.loads((ROOT/'data/resources/potcar.json').read_text())
with tempfile.TemporaryDirectory() as tmp, patch('p4vasp.potcar.settings', return_value=config), patch('p4vasp.gtk3.model_poscar.choose_save_file') as chooser:
    folder = Path(tmp)
    (folder/'water.xyz').write_text('3\nWater\nO 0 0 0\nH .76 0 .5\nH -.76 0 .5\n')
    original = folder/'POSCAR_original'
    original.write_text('He\n1\n5 0 0\n0 5 0\n0 0 5\nHe\n1\nDirect\n0 0 0\n')
    previous = PoscarSystemPM(str(original))
    systemlist().activate(previous)
    for index, action in enumerate(('StructureWindowApplet', 'BuilderApplet', 'StructureWindowControlApplet')):
        with patch('p4vasp.gtk3.gas_phase.library_path', return_value=folder):
            click('ModelsApplet')
            app = frame.embedded_applet
            app.notebook.set_current_page(1)
            pump()
        page = app.gas_phase_page
        assert menu.get_label() == 'Save'
        if index == 0:
            original_app = app
            assert not page.save_button.get_sensitive()
            chooser.reset_mock()
            menu.activate()
            chooser.assert_not_called()
            page.tree.get_selection().select_path('0')
            pump()
        else:
            assert app is original_app and page.molecule.name == 'Water'
            assert page.cell[0].get_text() == str(16+index)
        assert page.save_button.get_mapped() and page.save_button.get_sensitive()
        assert page.save_button.get_allocation().x < page.generate_button.get_allocation().x
        if index == 0:
            assert page.charge.get_text() == ''
        page.cell[0].set_text(str(17+index))
        if index == 1:
            path = folder/'POSCAR'
            chooser.return_value = str(path)
            page.save_button.clicked()
            assert path.read_text() == page.model_poscar()
            assert not (folder/'INCAR').exists() and not (folder/'KPOINTS').exists()
            path.write_text('old')
            with patch('p4vasp.gtk3.model_poscar.confirm_files', side_effect=[False, True]):
                page.save_button.clicked()
                assert path.read_text() == 'old'
                page.save_button.clicked()
                assert path.read_text() == page.model_poscar()
            library = (folder/'library').resolve()
            config['library'] = str(library)
            fake(library, 'H')
            fake(library, 'O')
            stamp = path.stat().st_mtime_ns
            page.charge.set_text('0')
            page.multiplicity.set_text('1')
            with patch('p4vasp.gtk3.model_poscar.choose_output_folder') as browser:
                page.generate_button.clicked()
                assert (folder/'KPOINTS').is_file() and 'ISPIN' in (folder/'INCAR').read_text()
                species = path.read_text().splitlines()[5].split()
                expected = b''.join((library/name/'POTCAR').read_bytes() for name in species)
                assert (folder/'POTCAR').read_bytes() == expected
                (folder/'POTCAR').write_bytes(b'old')
                (library/'H/POTCAR').unlink()
                with patch('p4vasp.gtk3.model_poscar.confirm_files', return_value=True):
                    page.generate_button.clicked()
                assert 'Missing H' in page.status.get_text() and (folder/'POTCAR').read_bytes() == b'old'
                assert 'POTCAR not generated' in page.status.get_text()
                assert 'Existing POTCAR was left unchanged' in page.status.get_text()
                fake(library, 'H')
                (folder/'INCAR').write_text('old')
                with patch('p4vasp.gtk3.model_poscar.confirm_files', side_effect=[False, True]):
                    page.generate_button.clicked()
                    assert (folder/'INCAR').read_text() == 'old'
                    assert (folder/'POTCAR').read_bytes() == b'old'
                    page.generate_button.clicked()
                browser.assert_not_called()
                assert (folder/'POTCAR').read_bytes() == expected
                config['library'] = ''
                assert path.stat().st_mtime_ns == stamp and 'ISPIN' in (folder/'INCAR').read_text()
                page.cell[0].set_text('22')
                browser.return_value = None
                page.generate_button.clicked()
                browser.assert_called_once()
                page.cell[0].set_text('18')
            print('PASS saved-folder generation, changed cell fallback and confirmed overwrites')
            other = folder/'copy.vasp'
            shortcut = folder/'shortcut.vasp'
            chooser.return_value = str(shortcut)
            event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
            event.keyval = Gdk.KEY_s
            event.state = Gdk.ModifierType.CONTROL_MASK
            assert host.emit('key-press-event', event)
            assert shortcut.read_bytes() == path.read_bytes()
            chooser.return_value = str(other)
            menu.activate()
            assert other.read_bytes() == path.read_bytes()
            chooser.return_value = None
            menu.activate()
            assert page.poscar_path == other
        if index == 2:
            path = folder/'stale.vasp'
            chooser.return_value = str(path)
            menu.activate()
            path.write_text(original.read_text())
            frame.model_owner.setSequenceType(frame.model_owner.NONE_SEQUENCE)
            page.cell[0].set_text('0')
            click(action)
            assert frame.embedded_applet is app and len(systemlist()) == 3
            page.cell[0].set_text('19')
        click(action)
        current = getCurrentSystemPM()
        assert current is not previous and len(current.INITIAL_STRUCTURE) == 3
        assert current.INITIAL_STRUCTURE.basis[0][0] == 17+index
        if index == 1:
            assert isinstance(current, PoscarSystemPM) and current.poscarpath == str(other)
        else:
            assert isinstance(current, SetupPM)
        assert frame.model_owner.system is current
        view = frame.model_owner._cairo_window.view
        assert view.get_mapped() and view.data['symbols'] == ['O', 'H', 'H']
        assert view.data['cell'][0][0] == 17+index
        assert frame.embedded_applet.system is current
        assert menu.get_label() != 'Save'
        assert len(previous.INITIAL_STRUCTURE) == 1
        if index == 0:
            click('BuilderApplet')
            click('StructureWindowControlApplet')
            assert getCurrentSystemPM() is current
        print('PASS', action)
    assert len(systemlist()) == 4
    system_path = folder/'saved_system'
    with patch('p4vasp.gtk3.file_dialogs.choose_save_file',side_effect=[None,str(system_path)]):
        menu.activate()
        assert not system_path.exists()
        menu.activate()
        assert len(PoscarSystemPM(str(system_path)).INITIAL_STRUCTURE) == 3
    print('PASS system Save and Cancel')
    click('ModelsApplet')
    app = frame.embedded_applet
    assert app is original_app and app.notebook.get_current_page() == 1
    if '--build-bulk' in sys.argv:
        app.notebook.set_current_page(2)
        bulk = app.bulk_page
        bulk.mode.set_active(2)
        bulk.fields['a'].set_text('3.64')
        bulk.repeat[0].set_text('2')
        bulk.build_button.clicked()
        assert bulk.task is not None
        click('IncarApplet')
        assert not bulk.get_mapped()
        deadline = time.monotonic()+30
        while bulk.task is not None and time.monotonic()<deadline:
            pump()
        assert bulk.result is not None, bulk.status.get_text()
        click('ModelsApplet')
        assert frame.embedded_applet is app and bulk.get_mapped()
        result, request = bulk.result, bulk.request()
        bulk.structure_view.zoom = 1.7
        count = len(systemlist())
        for action in ('StructureWindowApplet', 'StructureWindowApplet', 'BuilderApplet',
                       'StructureWindowControlApplet'):
            click(action)
            assert len(getCurrentSystemPM().INITIAL_STRUCTURE) == result['atoms']
            assert len(systemlist()) == count+1
            click('ModelsApplet')
            assert frame.embedded_applet is app and app.notebook.get_current_page() == 2
            assert bulk.request() == request and bulk.result is result and bulk.task is None
            assert bulk.structure_view.get_mapped() and bulk.structure_view.zoom == 1.7
            assert bulk.save_button.get_sensitive() and bulk.build_button.get_sensitive()
        click('BuilderApplet')
        edited = getCurrentSystemPM()
        initial_x = edited.INITIAL_STRUCTURE[0][0]
        edited.INITIAL_STRUCTURE[0][0] += 0.125
        click('ModelsApplet')
        assert bulk.result is result and bulk.model_poscar() == result['poscar']
        click('StructureWindowApplet')
        assert getCurrentSystemPM() is not edited and len(systemlist()) == count+2
        assert getCurrentSystemPM().INITIAL_STRUCTURE[0][0] == initial_x
        assert edited.INITIAL_STRUCTURE[0][0] == initial_x+0.125
        click('ModelsApplet')
        assert app.notebook.get_current_page() == 2
        print('PASS Build bulk, Show twice, Build and Control round trips and independent edits')
    app.notebook.set_current_page(0)
    atom = app.single_atom_page
    from p4vasp.gtk3.atom_input import AtomInputDialog
    atom.symbol = 'Cu'
    with patch.object(atom, 'get_toplevel', return_value=None):
        dialog = AtomInputDialog(atom)
    dialog.cell[0].set_text('18')
    dialog.charge.set_text('invalid')
    atom_dir = folder/'atom'; atom_dir.mkdir()
    chooser.return_value = atom_dir/'Cu.vasp'
    dialog.response(Gtk.ResponseType.ACCEPT)
    assert (atom_dir/'Cu.vasp').read_text() == atom.model_poscar()
    with patch.object(atom, 'get_toplevel', return_value=None), patch('p4vasp.gtk3.model_poscar.choose_output_folder') as browser:
        dialog = AtomInputDialog(atom)
        dialog.response(Gtk.ResponseType.APPLY)
        browser.assert_not_called()
    assert {p.name for p in atom_dir.iterdir()} == {'Cu.vasp', 'INCAR', 'KPOINTS'}
    assert '18 0 0' in atom.model_poscar()
    config['library'] = str(library)
    config['preferences'][str(library)] = {'Cu': 'Cu'}
    cu = fake(library, 'Cu')
    fake(library, 'Cu_pv')
    fresh = folder/'Cu'
    fresh.mkdir()
    with patch.object(atom, 'get_toplevel', return_value=None), patch(
            'p4vasp.gtk3.model_poscar.choose_output_folder', return_value=fresh):
        dialog = AtomInputDialog(atom)
        dialog.cell[0].set_text('19')
        dialog.response(Gtk.ResponseType.APPLY)
    assert {p.name for p in fresh.iterdir()} == {'POSCAR','INCAR','KPOINTS','POTCAR'}
    assert (fresh/'POTCAR').read_bytes() == cu.read_bytes()
    config['library'] = ''
    assert atom.directory == fresh and atom.poscar_path == fresh/'POSCAR'
    print('PASS direct single atom folder save')
    slab = 'Cu slab\n1\n3 0 0\n0 4 0\n0 0 7\nCu\n1\nSelective dynamics\nDirect\n.2 .3 .4 F F T\n'
    for i in (2, 3):
        app.notebook.set_current_page(i)
        page = app._page_contents[i]
        page.result = {'poscar': slab}
        chooser.return_value = folder/('slab%d.vasp' % i)
        menu.activate()
        assert page.poscar_path.read_text() == slab
    click('StructureWindowApplet')
    assert list(getCurrentSystemPM().INITIAL_STRUCTURE.selective[0]) == [False, False, True]
    click('ModelsApplet')
    app = frame.embedded_applet
    app.notebook.set_current_page(4)
    ads = app.adsorption_page
    ads.result.set_structure(getCurrentSystemPM().INITIAL_STRUCTURE)
    chooser.return_value = str(folder/'adsorption.vasp')
    ads.save()
    assert ads.poscar_path.read_text() == ads.model_poscar()
    app.notebook.set_current_page(5)
    neb = app.neb_page
    neb.result = {'folders': ['00', '01', '02'], 'images': [slab]}
    neb.sources = (original.read_text(), original.read_text())
    neb.show_images()
    neb.viewer.show(1)
    chooser.return_value = str(folder/'image.vasp')
    menu.activate()
    assert neb.poscar_path.read_text() == slab
    print('PASS adsorption and displayed NEB image')
    print('PASS atom cell, bulk, surface constraints, changed files and invalid input')
host.destroy()
