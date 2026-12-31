"""Bridge the current builder geometry to POSCAR export and the Structures list."""
from io import StringIO
from pathlib import Path
import shutil
import tempfile
import weakref

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.file_dialogs import choose_output_folder, choose_save_file, confirm_files
from p4vasp.i18n import tr


def current_text(page):
    if getattr(page, 'task', None) is not None:
        raise ValueError(tr('Wait for the model to finish building.'))
    return page.model_poscar()


def write_model_files(parent, directory, files, *, source=None, validate=None):
    """Stage the complete export and restore earlier files if a later write fails."""
    targets = [directory/name for name in files]
    existing = {}
    for path in targets:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise OSError(tr('Choose a regular file: %s') % path)
        if path.exists():
            existing[path] = path.stat()
    if existing and not confirm_files(parent, existing):
        return False
    if validate:
        validate()
    if source is not None:
        path, expected = source
        if path.is_symlink() or path.read_text(encoding='utf-8') != expected:
            raise OSError(tr('File changed. Try again: %s') % path)

    stage = Path(tempfile.mkdtemp(prefix='.p4vasp-inputs-', dir=directory))
    replaced, created = {}, []
    try:
        for i, path in enumerate(targets):
            content = files[path.name]
            (stage/str(i)).write_bytes(content if isinstance(content, bytes) else content.encode('utf-8'))
        for i, path in enumerate(targets):
            if path in existing:
                if path.is_symlink() or path.stat() != existing[path]:
                    raise OSError(tr('File changed. Try again: %s') % path)
                backup = stage/('old-' + str(i))
                path.replace(backup)
                replaced[path] = backup
            else:
                path.touch(exist_ok=False)
                created.append(path)
            (stage/str(i)).replace(path)
    except Exception:
        # Leave the staging folder available for recovery if restoration itself fails.
        for path, backup in replaced.items():
            backup.replace(path)
        for path in created:
            path.unlink(missing_ok=True)
        shutil.rmtree(stage, ignore_errors=True)
        raise
    shutil.rmtree(stage, ignore_errors=True)
    return True


def matching_poscar(page, text):
    """Reuse a saved location only while it still contains this geometry."""
    path = getattr(page, 'poscar_path', None)
    if path is not None and path.is_file() and not path.is_symlink():
        try:
            if path.read_text(encoding='utf-8') == text:
                return path
        except (OSError, UnicodeError):
            pass
    return None


def generate_model_inputs(page, parent, title, files, *, validate=None):
    """Export either beside an unchanged POSCAR or into a chosen directory."""
    from p4vasp import potcar
    saved = matching_poscar(page, files['POSCAR'])
    inputs = dict(files)
    if saved is not None:
        del inputs['POSCAR']

    plan = None
    potcar_notice = tr('No POTCAR library configured.')
    try:
        config = potcar.settings()
        if config['library']:
            plan = potcar.prepare_for_poscar_text(files['POSCAR'], config=config)
            inputs['POTCAR'] = plan['payload']
    except (ValueError, OSError) as error:
        # POTCAR is optional. Keep the requested model inputs exportable even
        # when a saved library is unavailable on this computer.
        potcar_notice = str(error)

    if saved is not None:
        if saved.name.upper() in inputs:
            raise ValueError(tr('Choose a different POSCAR filename before generating inputs.'))
        directory = saved.parent
    else:
        selected = choose_output_folder(parent, page.directory, title)
        if not selected:
            return False
        directory = Path(selected)
    if plan and directory.resolve().is_relative_to(plan['library']):
        raise ValueError(tr('Choose a folder outside the POTCAR library.'))

    source = (saved, files['POSCAR']) if saved is not None else None
    if not write_model_files(parent, directory, inputs, source=source, validate=validate):
        return False
    page.directory = directory
    page.poscar_path = saved or directory/'POSCAR'
    message = tr('Saved in %s: %s') % (directory, ', '.join(inputs))
    if plan:
        message += ' (' + ', '.join(record['name'] for record in plan['records']) + ')'
    else:
        message += '\n' + tr('POTCAR not generated: %s') % potcar_notice
        if (directory/'POTCAR').exists():
            message += '\n' + tr('Existing POTCAR was left unchanged; check it before running.')
    if 'SET_AFTER_POTCAR' in inputs['INCAR']:
        message += '\n' + tr('Fill NELECT in INCAR using POTCAR before running.')
    page.status.set_text(message)
    page.status.show()
    return True


def save_model_folder(page, parent, title, files, *, validate=None):
    """Save a flat model bundle directly in the folder chosen by the user."""
    try:
        selected = choose_output_folder(parent, page.directory, title)
        if not selected:
            return None
        directory = Path(selected)
        if not write_model_files(parent, directory, files, validate=validate):
            return None
        page.directory = directory
        page.poscar_path = directory/'POSCAR'
        return directory
    except (ValueError, OSError) as error:
        page.status.set_text(str(error))
        page.status.show()
        return None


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
        path = choose_save_file(parent, page.directory or Path.cwd(), 'Save POSCAR', 'POSCAR',
                                kind='model')
        if not path:
            return None
        path = Path(path)
        if not write_model_files(parent, path.parent, {path.name: text}):
            return None
        page.poscar_path = path
        page.directory = path.parent
        page.status.show()
        page.status.set_text(tr('Saved in %s: %s') % (path.parent, path.name))
        return path
    except (OSError, ValueError, OverflowError) as error:
        page.status.show()
        page.status.set_text(str(error))
        return None


def _structure_text(system):
    output = StringIO()
    system.INITIAL_STRUCTURE.write(output)
    return output.getvalue()


def activate_model(page):
    """Promote only on toolbar navigation, never while browsing the library."""
    from p4vasp.SystemPM import PoscarSystemPM, SetupPM, getCurrentSystemPM, systemlist
    from p4vasp.util import ParseException
    try:
        text = current_text(page)
        if not text:
            return True  # No model on this tab. Keep the loaded system.
        path = matching_poscar(page, text)
        # Reuse only our own unchanged handoff. An edit in Build must survive
        # independently of the original model when the user opens it again.
        previous = getattr(page, '_model_handoff', None)
        active = getCurrentSystemPM()
        if previous and active is not None:
            reference, old_path, old_text, snapshot = previous
            if (reference() is active and old_path == path and old_text == text
                    and active.INITIAL_STRUCTURE and snapshot == _structure_text(active)):
                return True
        if path is not None:
            system = PoscarSystemPM(str(path))
        else:
            system = SetupPM()
            system.INITIAL_STRUCTURE.read(StringIO(text))
            system.INCAR['SYSTEM'] = system.INITIAL_STRUCTURE.comment.strip() or 'POSCAR'
        if not system.INITIAL_STRUCTURE:
            raise ValueError(tr('Select or build a structure first.'))
        page._model_handoff = (weakref.ref(system), path, text, _structure_text(system))
    except (OSError, ValueError, OverflowError, IndexError, ParseException) as error:
        page.status.show()
        page.status.set_text(str(error))
        return False
    systemlist().activate(system)
    return True
