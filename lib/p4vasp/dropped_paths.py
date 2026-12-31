"""Turn files/folders dropped on the main window into paths getSystem() can open.

Pure Python (no GTK), so URI parsing and folder rules are testable on any OS.
"""
import os
import sys
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

# Folders holding more calculations than this are not expanded (avoid slow scans).
MAX_SUBFOLDERS = 64
STRUCTURE_SUFFIXES = ('.vasp', '.poscar', '.contcar')


def uri_to_path(uri):
    """Local path for a file:// URI or a plain path; None for other schemes."""
    uri = uri.strip().strip('\x00')
    if not uri or uri.startswith('#'):
        return None
    if '://' not in uri and not uri.lower().startswith('file:'):
        return uri
    parsed = urlparse(uri)
    if parsed.scheme.lower() != 'file':
        return None
    host = parsed.netloc
    if host and host.lower() != 'localhost':
        if sys.platform.startswith('win'):
            return url2pathname('//' + host + parsed.path)
        return None
    return url2pathname(parsed.path) if sys.platform.startswith('win') else unquote(parsed.path)


def uris_to_paths(uris):
    paths = []
    for uri in uris:
        path = uri_to_path(uri)
        if path and path not in paths:
            paths.append(path)
    return paths


def _ase_suffixes():
    from p4vasp.ase_import import FORMATS
    return tuple(FORMATS)


def folder_target(folder, *, names=None):
    """Preferred result, keeping the directory form for POSCAR-only NEB images."""
    entries = {name.upper(): name for name in (os.listdir(folder) if names is None else names)}
    for name in ('VASPRUN.XML', 'DOSCAR', 'POSCAR', 'CONTCAR', 'XDATCAR'):
        if name not in entries:
            continue
        path = os.path.join(folder, entries[name])
        if os.path.isfile(path) and os.path.getsize(path):
            return folder if name == 'POSCAR' and names is None else path
    return None


def calculation_targets(folder, entries, primary):
    """Open sibling structures before activating the preferred analysis file."""
    suffixes = STRUCTURE_SUFFIXES + _ase_suffixes()
    targets = []
    for name in entries:
        if name.startswith('.') or not (name.upper() in ('POSCAR', 'CONTCAR', 'XDATCAR')
                                       or name.lower().endswith(suffixes)):
            continue
        path = os.path.join(folder, name)
        if path != primary and os.path.isfile(path) and os.path.getsize(path):
            targets.append(path)
    return targets + [primary]


def resolve(path):
    """Paths to open for one dropped item, and a message if nothing applies.

    A file is opened as it is. A calculation folder also opens sibling structures. A
    folder of calculations (e.g. NEB 00..07) opens each direct subfolder that
    is a calculation, then any loose structure files, in name order.
    """
    path = os.path.abspath(path)
    if os.path.isfile(path):
        return [path], None
    if not os.path.isdir(path):
        return [], 'Not found: %s' % path
    try:
        entries = sorted(os.listdir(path))
        target = folder_target(path, names=entries)
        if target is not None:
            return calculation_targets(path, entries, target), None
    except OSError as error:
        return [], 'Cannot read %s: %s' % (path, error)
    suffixes = _ase_suffixes() + STRUCTURE_SUFFIXES
    found = []
    folders = [os.path.join(path, name) for name in entries
               if not name.startswith('.') and os.path.isdir(os.path.join(path, name))]
    if len(folders) > MAX_SUBFOLDERS:
        return [], 'Too many subfolders (%d) in %s; drop the calculation folders themselves.' % (len(folders), path)
    for folder in folders:
        try:
            target = folder_target(folder)
        except OSError:
            continue
        if target is not None:
            found.append(target)
    for name in entries:
        full = os.path.join(path, name)
        if os.path.isfile(full) and name.lower().endswith(suffixes):
            found.append(full)
    if not found:
        return [], 'No VASP calculation or structure file found in %s' % path
    return found, None


def same_path(a, b):
    def norm(p):
        return os.path.normcase(os.path.realpath(os.fspath(p).rstrip('/\\') or os.sep))
    try:
        return norm(a) == norm(b)
    except (TypeError, ValueError):
        return False
