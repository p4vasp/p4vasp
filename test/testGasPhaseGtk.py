"""Displayed local library, embedded preview, metadata and generated files."""
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
from p4vasp.gtk3 import Gtk, GLib
from p4vasp.gtk3.gas_phase import GasPhasePage
from p4vasp.incar_generator import parse_custom


def draw():
    for _ in range(20):
        while Gtk.events_pending():Gtk.main_iteration()
        time.sleep(.01)


def main():
    assert Gtk.init_check()[0]
    with tempfile.TemporaryDirectory() as temporary:
        root=Path(temporary)
        (root/'water.xyz').write_text('3\nname="Water" charge=0 multiplicity=1 units=angstrom\nO 0 0 0\nH .76 0 .50\nH -.76 0 .50\n')
        (root/'unknown.xyz').write_text('1\nNo metadata\nHe 0 0 0\n')
        (root/'bad.xyz').write_text('1\n\nWrong 0 0 0\n')
        page=GasPhasePage(root)
        window=Gtk.OffscreenWindow();window.set_size_request(780,500);window.add(page);window.show_all();draw()
        assert len(page.model)==3 and not page.generate_button.get_sensitive()
        def select(filename):
            index=next(i for i,row in enumerate(page.model) if row[0]==filename)
            page.tree.get_selection().select_path(str(index));draw()
        select('bad.xyz');assert not page.generate_button.get_sensitive() and 'bad.xyz:3' in page.status.get_text()
        select('unknown.xyz');assert page.charge.get_text()=='' and page.multiplicity.get_text()==''
        page.generate_button.clicked();assert 'integer' in page.status.get_text()
        select('water.xyz');assert page.charge.get_text()=='0' and page.multiplicity.get_text()=='1'
        page.multiplicity.set_text('3');page.refresh();assert page.multiplicity.get_text()=='3'
        page.multiplicity.set_text('1');before=page.molecule.positions
        from p4vasp.util import getAtomtypes
        baseline_radius=getAtomtypes().getRecordForElement('O').radius
        view=page.preview_panel.view
        assert view.get_mapped() and view.get_toplevel() is window and len(view.positions)==3
        assert not view.show_cell and not view.wrap_positions and len(view.bonds)==2
        assert abs(view.radii[0]-getAtomtypes().getRecordForElement('O').covalent)<1e-6
        assert view.radius_factor==.5 and getAtomtypes().getRecordForElement('O').radius==baseline_radius
        view.zoom=2.
        page.preview_button.clicked()
        assert view.zoom==view.default_zoom and view.get_toplevel() is window
        assert page.molecule.positions==before
        page.charge.set_text('1');page.multiplicity.set_text('2')
        assert not hasattr(page,'nelect')
        from p4vasp.gtk3.single_atom import InputFolderDialog
        def destination_dialog(*args,**kwargs):
            dialog=InputFolderDialog(None,*args[1:],**kwargs)
            dialog.folder.set_text(str(root));dialog.name.set_text('created')
            GLib.idle_add(lambda:(dialog.dialog.response(Gtk.ResponseType.OK),False)[1])
            return dialog
        with patch('p4vasp.gtk3.gas_phase.InputFolderDialog',side_effect=destination_dialog) as factory:
            page.generate_button.clicked()
            assert factory.call_args.kwargs['folder_name']=='water_gas_phase'
        params=parse_custom((root/'created/INCAR').read_text())
        assert params['NELECT']=='SET_AFTER_POTCAR' and params['NUPDOWN']=='1'
        assert 'created' in page.status.get_text() and 'Fill NELECT' in page.status.get_text()
        with patch('p4vasp.gtk3.gas_phase.InputFolderDialog') as factory, \
                patch('p4vasp.gtk3.model_poscar.confirm_files', return_value=False) as confirm:
            page.generate_button.clicked()
            factory.assert_not_called()
            confirm.assert_called_once()
        from gi.repository import Gio
        with patch.object(Gio.AppInfo,'launch_default_for_uri') as opener:
            page.open_button.clicked();opener.assert_called_once_with(root.as_uri(),None)
        import shlex
        assert shlex.split(page.install_hint.command.get_text())[-1].endswith('/install/install-science.sh')
        assert not page.install_hint.command.get_editable()
        select('bad.xyz')
        assert not view.get_mapped() and view.data is None
        select('water.xyz')
        draw();window.get_pixbuf().savev('/tmp/p4vasp-gas-phase.png','png',[],[])
        page.preview_button.clicked()
        assert view.get_mapped()
        window.destroy()
    print('PASS: XYZ library, invalid rows, metadata, refresh preservation, embedded preview and charged export/cancel',flush=True)

if __name__=='__main__':
    try:main()
    except BaseException:
        import traceback
        traceback.print_exc();os._exit(1)
    os._exit(0)
