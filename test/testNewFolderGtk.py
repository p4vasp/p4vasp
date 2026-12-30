"""Exercise the real folder controls without mapping a desktop dialog."""
from pathlib import Path
import tempfile
import unittest

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog
from p4vasp.gtk3.single_atom import InputFolderDialog


@unittest.skipUnless(Gtk.init_check()[0], 'Requires GTK')
class NewFolderTest(unittest.TestCase):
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
