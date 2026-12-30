"""Exercise the actual GTK cell editors and reopen an updated SMILES entry."""
import tempfile
from pathlib import Path

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.gas_phase import GasPhasePage
from testSmilesGtk import pump_until


def edit(page, column, value):
    page.tree.set_cursor(Gtk.TreePath.new_from_string('0'), page.tree.get_column(column), True)
    pump_until(lambda: page.editor is not None)
    page.editor.set_text(value)


def main():
    assert Gtk.init_check()[0]
    with tempfile.TemporaryDirectory() as folder:
        page = GasPhasePage(folder)
        window = Gtk.OffscreenWindow()
        window.set_size_request(900, 600)
        window.add(page)
        window.show_all()
        assert not page.update_button.get_sensitive()
        page.smiles_entry.set_text('CCO')
        page.build_button.clicked()
        pump_until(lambda: page.task is None, 40)
        original = page.generated
        assert original and len(original.symbols) == 9, page.status.get_text()
        assert page.update_button.get_sensitive()
        page.cell[0].set_text('21')
        edit(page, 0, 'ethanol')
        page.editor.emit('activate')
        assert page.model[0][0] == 'ethanol'
        edit(page, 1, 'Ethanol 乙醇')
        page.update_button.clicked()
        assert page.generated is None, page.status.get_text()
        assert page.molecule.path == Path(folder)/'ethanol.xyz'
        assert len(page.model) == 1
        assert 'ethanol.xyz' in page.status.get_text()
        window.destroy()

        reopened = GasPhasePage(folder)
        reopened.tree.get_selection().select_path('0')
        assert reopened.molecule.name == 'Ethanol 乙醇'
        assert reopened.molecule.positions == original.positions
        assert reopened.molecule.provenance == original.provenance
        assert reopened.lengths()[0] == 21
        assert reopened.charge.get_text() == '0'
        assert reopened.multiplicity.get_text() == '1'
        reopened.destroy()
    print('Gas library edit, update and reopen passed')


if __name__ == '__main__':
    main()
