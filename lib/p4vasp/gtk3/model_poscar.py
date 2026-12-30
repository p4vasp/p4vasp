"""Bridge the current builder geometry to POSCAR export and the Structures list."""
from io import StringIO
from pathlib import Path

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.file_dialogs import CompactFileDialog
from p4vasp.i18n import tr


def current_text(page):
    if getattr(page, 'task', None) is not None:
        raise ValueError(tr('Wait for the model to finish building.'))
    return page.model_poscar()


def save_poscar(page, *, parent=None, text=None):
    """Save geometry alone, without requiring any electronic settings."""
    try:
        if text is None:
            text = current_text(page)
        if not text:
            raise ValueError(tr('Select or build a structure first.'))
        if parent is None:
            parent = page.get_toplevel()
            if not isinstance(parent, Gtk.Window):
                parent = None
        path = CompactFileDialog(parent, page.directory or Path.cwd(), 'Save POSCAR', 'POSCAR').run()
        if not path:
            return None
        path = Path(path)
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(text)
        page.poscar_path = path
        page.directory = path.parent
        page.status.show()
        page.status.set_text(tr('Saved in %s: %s') % (path.parent, path.name))
        return path
    except (OSError, ValueError, OverflowError) as error:
        page.status.show()
        page.status.set_text(str(error))
        return None


def activate_model(page):
    """Promote only on toolbar navigation, never while browsing the library."""
    from p4vasp.SystemPM import PoscarSystemPM, SetupPM, systemlist
    from p4vasp.util import ParseException
    try:
        text = current_text(page)
        if not text:
            return True  # No model on this tab. Keep the loaded system.
        path = getattr(page, 'poscar_path', None)
        if path is not None:
            try:
                if path.read_text(encoding='utf-8') != text:
                    path = None
            except (OSError, UnicodeError):
                path = None
        if path is not None:
            system = PoscarSystemPM(str(path))
        else:
            system = SetupPM()
            system.INITIAL_STRUCTURE.read(StringIO(text))
            system.INCAR['SYSTEM'] = system.INITIAL_STRUCTURE.comment.strip() or 'POSCAR'
        if not system.INITIAL_STRUCTURE:
            raise ValueError(tr('Select or build a structure first.'))
    except (OSError, ValueError, OverflowError, IndexError, ParseException) as error:
        page.status.show()
        page.status.set_text(str(error))
        return False
    systemlist().activate(system)
    return True
