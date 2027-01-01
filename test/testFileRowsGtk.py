"""Exercise mixed file/folder lists offscreen without showing desktop dialogs."""
from pathlib import Path
import sys
import tempfile
import time
import unittest

from p4vasp.gtk3 import Gtk, CompactSelection
from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog
from p4vasp.util import loadGlade
from gi.repository import Pango


def descendants(widget):
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield child
            yield from descendants(child)


def wait_for(condition):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if condition():
            return
        time.sleep(.01)
    raise AssertionError('GTK file list did not finish loading')


class FileRows(unittest.TestCase):
    def setUp(self):
        errors = []
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(setattr, sys, 'excepthook', sys.excepthook)
        sys.excepthook = lambda kind, error, trace: errors.append(error)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for name in ('Relaxation', '计算结果', 'Structure.vasp'):
            (self.root/name).mkdir()
        for name in ('DOSCAR', 'INCAR', 'POSCAR', 'vasprun.xml', 'Zn2', 'Zn10'):
            (self.root/name).touch()
        (self.root/'Relaxation'/'CONTCAR').touch()
        (self.root/'.job').mkdir()
        (self.root/'.config').touch()

    def check_styles(self, tree):
        column = tree.get_column(0)
        icon, text = column.get_cells()
        model = tree.get_model()
        pixels = []
        for index, weight in ((0, Pango.Weight.BOLD), (3, Pango.Weight.NORMAL)):
            column.cell_set_cell_data(model, model.get_iter(index), False, False)
            self.assertEqual(text.props.weight, weight)
            pixels.append(bytes(icon.props.surface.get_data()))
        self.assertNotEqual(*pixels)

    def test_chooser(self):
        # Keep the real dialog hidden. GTK Quartz cannot safely destroy the
        # complete native places sidebar inside an offscreen window.
        xml = loadGlade('frame.glade', 'load_system_fileselection')
        chooser = xml.get_widget('load_system_fileselection')
        self.addCleanup(chooser.destroy)
        if isinstance(chooser, CompactSelection):
            self.check_compact_selection(chooser)
            return
        self.assertEqual(chooser.get_action(), Gtk.FileChooserAction.OPEN)
        self.assertFalse(chooser.get_visible())
        self.assertIs(chooser.ok_button, xml.get_widget('ok_button1'))
        self.assertIs(chooser.cancel_button, xml.get_widget('cancel_button1'))
        chooser.set_current_folder(str(self.root))

        def tree():
            return next((x for x in descendants(chooser) if isinstance(x, Gtk.TreeView)
                         and x.get_model() is not None
                         and x.get_model().__gtype__.name == 'GtkFileSystemModel'), None)

        wait_for(lambda: tree() is not None and len(tree().get_model()) == 9)
        toggle, = chooser.get_extra_widget().get_children()
        self.assertTrue(toggle.get_visible())
        self.assertFalse(toggle.get_active())
        toggle.clicked()
        wait_for(lambda: {'.job', '.config'} <= {r[0] for r in tree().get_model()})
        chooser.set_show_hidden(False)
        wait_for(lambda: not toggle.get_active() and len(tree().get_model()) == 9)
        view = tree()
        model = view.get_model()
        model.set_sort_column_id(0, Gtk.SortType.ASCENDING)
        names = [r[0] for r in model]
        self.assertEqual(set(names[:3]), {'Relaxation', '计算结果', 'Structure.vasp'})
        self.assertLess(names.index('Zn2'), names.index('Zn10'))
        self.check_styles(view)
        model.set_sort_column_id(0, Gtk.SortType.DESCENDING)
        self.assertEqual([r[0] for r in model], names[:3][::-1]+names[3:][::-1])
        chooser.set_filename(str(self.root/'DOSCAR'))
        wait_for(lambda: chooser.get_filename() == str(self.root/'DOSCAR'))
        chooser.set_current_folder(str(self.root/'Relaxation'))
        wait_for(lambda: view.get_model() is not None and len(view.get_model()) == 1 and view.get_model()[0][0] == 'CONTCAR')

        column = view.get_column(0)
        model = view.get_model()
        column.cell_set_cell_data(model, model.get_iter_first(), False, False)
        self.assertEqual(column.get_cells()[1].props.weight, Pango.Weight.NORMAL)

    def test_windows_selection(self):
        chooser = CompactSelection('Load system')
        self.addCleanup(chooser.destroy)
        self.check_compact_selection(chooser)

    def check_compact_selection(self, chooser):
        opened = []
        chooser.ok_button.connect('clicked', lambda *_: opened.append(chooser.get_filename()))
        chooser.set_filename(str(self.root/'POSCAR'))
        self.assertEqual(chooser.get_filename(), str(self.root/'POSCAR'))
        self.assertEqual(len(chooser.browser.model), 9)
        chooser.browser.show_hidden.clicked()
        self.assertEqual(len(chooser.browser.model), 11)
        chooser.ok_button.clicked()
        self.assertEqual(opened, [str(self.root/'POSCAR')])
        chooser.browser.navigate(self.root/'.config')
        self.assertEqual(opened, [str(self.root/'POSCAR'), str(self.root/'.config')])
        chooser.browser.filename.set_text('')
        chooser.ok_button.clicked()
        self.assertEqual(len(opened), 2)

    def test_compact_visibility(self):
        for dialog in (FolderDialog(None, self.root), CompactFileDialog(None, self.root, 'Open'),
                       CompactFileDialog(None, self.root, 'Save', 'custom.xyz')):
            self.addCleanup(dialog.dialog.destroy)
            names = lambda: [r[0] for r in dialog.model]
            self.assertFalse(dialog.show_hidden.get_active())
            self.assertNotIn('.job', names())
            self.assertNotIn('.config', names())
            dialog.show_hidden.clicked()
            self.assertIn('.job', names())
            if isinstance(dialog, CompactFileDialog):
                self.assertIn('.config', names())
                if not dialog.saving:
                    dialog.tree.get_selection().select_path(str(names().index('.config')))
                    self.assertEqual(dialog.filename.get_text(), '.config')
            dialog.show_hidden.clicked()
            self.assertNotIn('.job', names())
            self.assertNotIn('.config', names())
            if isinstance(dialog, CompactFileDialog):
                self.assertEqual(dialog.filename.get_text(), 'custom.xyz' if dialog.saving else '')

    def test_compact(self):
        dialog = CompactFileDialog(None, self.root, 'Open POSCAR')
        self.addCleanup(dialog.dialog.destroy)
        host = Gtk.OffscreenWindow()
        self.addCleanup(host.destroy)
        dialog.tree.get_parent().remove(dialog.tree)
        host.add(dialog.tree)
        host.set_default_size(470, 350)
        host.show_all()
        wait_for(dialog.tree.get_mapped)
        self.assertGreaterEqual(dialog.tree.get_background_area(
            Gtk.TreePath.new_first(), dialog.tree.get_column(0)).height, 28)
        self.check_styles(dialog.tree)
        dialog.tree.set_cursor(3)
        self.assertEqual(dialog.destination(), self.root/'DOSCAR')
        dialog.tree.set_cursor(0)
        self.assertIsNone(dialog.destination())
        self.assertEqual(dialog.current, self.root/'Relaxation')
