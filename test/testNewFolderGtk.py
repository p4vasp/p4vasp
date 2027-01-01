"""Exercise the real folder controls without mapping a desktop dialog."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog
from p4vasp.gtk3.single_atom import InputFolderDialog


@unittest.skipUnless(Gtk.init_check()[0], 'Requires GTK')
class NewFolderTest(unittest.TestCase):
    def test_desktop_chooser_configuration(self):
        from p4vasp.gtk3 import file_dialogs
        self.assertTrue(file_dialogs.use_native_save())
        for name, action in [(None, Gtk.FileChooserAction.SELECT_FOLDER),
                             ('POSCAR', Gtk.FileChooserAction.SAVE)]:
            dialog = file_dialogs.native_save_dialog(None, Path.cwd(), 'Save POSCAR', name)
            try:
                self.assertEqual(dialog.get_action(), action)
                self.assertTrue(dialog.get_create_folders())
                self.assertTrue(dialog.get_local_only())
                if name:
                    self.assertEqual(dialog.get_current_name(), name)
            finally:
                dialog.destroy()

    @patch('p4vasp.gtk3.file_dialogs.use_native_save', return_value=True)
    def test_desktop_responses(self, use_native):
        from p4vasp.gtk3 import file_dialogs
        with tempfile.TemporaryDirectory() as tmp, patch.object(file_dialogs, 'native_save_dialog') as factory:
            chooser = factory.return_value
            chooser.run.return_value = Gtk.ResponseType.CANCEL
            self.assertIsNone(file_dialogs.choose_output_folder(None, tmp, 'Save'))
            chooser.destroy.assert_called_once()
            chooser.run.return_value = Gtk.ResponseType.ACCEPT
            chooser.get_filename.return_value = tmp
            self.assertEqual(file_dialogs.choose_output_folder(None, tmp, 'Save'), tmp)
            chooser.get_filename.return_value = str(Path(tmp)/'POSCAR')
            self.assertEqual(file_dialogs.choose_save_file(None, tmp, 'Save', 'POSCAR', kind='model'),
                             str(Path(tmp)/'POSCAR'))
            chooser.get_filename.return_value = str(Path(tmp)/'image')
            self.assertEqual(file_dialogs.choose_save_file(None, tmp, 'Save', 'image.png', kind='png'),
                             str(Path(tmp)/'image.png'))
            (Path(tmp)/'image.png').write_bytes(b'original')
            chooser.run.side_effect = [Gtk.ResponseType.ACCEPT, Gtk.ResponseType.CANCEL]
            with patch.object(file_dialogs, 'confirm_files', return_value=False) as confirm:
                self.assertIsNone(file_dialogs.choose_save_file(None, tmp, 'Save', 'image.png', kind='png'))
                confirm.assert_called_once()

    def test_compact_folder_response(self):
        from p4vasp.gtk3 import file_dialogs
        with patch.object(file_dialogs, 'use_native_save', return_value=False), \
             patch.object(FolderDialog, 'run', autospec=True, return_value='chosen') as run:
            self.assertEqual(file_dialogs.choose_output_folder(None, Path.cwd(), 'Choose'), 'chosen')
            folder = run.call_args.args[0]
            self.addCleanup(folder.dialog.destroy)
            self.assertFalse(folder.show_hidden.get_active())

    def test_manage_selected_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root/'POSCAR'
            target.write_text('original')
            (root/'folder').mkdir()
            picker = CompactFileDialog(None, root, 'Save POSCAR', 'POSCAR', manage_files=True)
            host = Gtk.OffscreenWindow()
            content = picker.dialog.get_content_area()
            picker.dialog.remove(content)
            host.add(content)
            host.show_all()
            try:
                selection = picker.tree.get_selection()
                self.assertTrue(picker.delete_button.get_mapped())
                selection.select_path('0')
                self.assertFalse(picker.delete_button.get_sensitive())
                selection.select_path('1')
                self.assertTrue(picker.delete_button.get_sensitive())
                self.assertEqual(picker.destination(), target)
                with patch('p4vasp.gtk3.file_dialogs.confirm_files', side_effect=[False, True]):
                    picker.delete_button.clicked()
                    self.assertEqual(target.read_text(), 'original')
                    picker.filename.set_text('different')
                    picker.delete_button.clicked()
                self.assertFalse(target.exists())
                self.assertTrue((root/'folder').is_dir())
                self.assertFalse(picker.delete_button.get_sensitive())
                self.assertEqual(len(picker.model), 1)
            finally:
                host.destroy()
                picker.dialog.destroy()

    def test_changed_during_confirmation(self):
        from p4vasp.gtk3.model_poscar import write_model_files
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'POSCAR'
            source.write_text('geometry')
            (root/'INCAR').write_text('original')
            def change(*_):
                source.write_text('changed')
                return True
            with patch('p4vasp.gtk3.model_poscar.confirm_files', side_effect=change):
                with self.assertRaises(OSError):
                    write_model_files(None, root, {'INCAR':'new'}, source=(source, 'geometry'))
            self.assertEqual((root/'INCAR').read_text(), 'original')

    def test_rollback(self):
        from p4vasp.gtk3.model_poscar import write_model_files
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {'INCAR': 'new', 'KPOINTS': 'new'}
            for name in files:
                (root/name).write_text('old')
            replace = Path.replace
            def fail_second(source, target):
                if source.name == '1':
                    raise OSError('disk full')
                return replace(source, target)
            with patch('p4vasp.gtk3.model_poscar.confirm_files', return_value=True), patch.object(Path, 'replace', fail_second):
                with self.assertRaisesRegex(OSError, 'disk full'):
                    write_model_files(None, root, files)
            self.assertEqual({p.name: p.read_text() for p in root.iterdir()}, {'INCAR': 'old', 'KPOINTS': 'old'})

    def test_create_and_enter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'existing').mkdir()
            for picker, name in [(FolderDialog(None, root), 'project 氢'),
                                 (CompactFileDialog(None, root, 'Save', 'POSCAR'), 'slabs')]:
                with self.subTest(name=name):
                    host = Gtk.OffscreenWindow()
                    content = picker.dialog.get_content_area()
                    picker.dialog.remove(content)
                    host.add(content)
                    host.set_default_size(540, 360)
                    host.show_all()
                    try:
                        assert picker.new_folder.get_mapped() and not picker.folder_row.get_visible()
                        picker.new_folder.clicked()
                        assert picker.create_button.get_mapped()
                        for invalid in ('', '../outside', 'existing', 'CON'):
                            picker.folder_name.set_text(invalid)
                            picker.create_button.clicked()
                            assert picker.error.get_text() and picker.current == root
                        picker.folder_name.set_text(name)
                        picker.folder_name.emit('activate')
                        assert picker.current == root/name and picker.current.is_dir()
                        assert not picker.folder_row.get_visible() and not picker.error.get_text()
                        if isinstance(picker, CompactFileDialog):
                            assert picker.destination() == root/name/'POSCAR'
                        else:
                            export = InputFolderDialog(None, 'Cu', picker.current)
                            try:
                                output = export.create()
                                assert (output/'POSCAR').is_file() and output.parent == root/name
                            finally:
                                export.dialog.destroy()
                    finally:
                        host.destroy()
                        picker.dialog.destroy()


if __name__ == '__main__':
    unittest.main()
