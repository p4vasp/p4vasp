"""Local, independent snapshots taken before launching a replacement calculation."""
from datetime import datetime
from pathlib import Path
import os
import shutil
import tempfile


def snapshot(root, kind, files, texts=None):
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink():
        raise OSError('Backup directory cannot be a symbolic link: ' + str(root))
    prefix = datetime.now().strftime(kind + '-%Y%m%d-%H%M%S-')
    stage = Path(tempfile.mkdtemp(dir=root, prefix='.pending-' + prefix))
    try:
        for source, name in files:
            if source.is_dir():
                continue
            if not source.is_file():
                raise OSError('Cannot back up ' + str(source))
            target = stage/name
            target.parent.mkdir(parents=True, exist_ok=True)
            before = source.stat()
            shutil.copy2(source, target)
            after = source.stat()
            if (before.st_size != target.stat().st_size or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or not os.path.samestat(before, after)):
                raise OSError('File changed during backup: ' + str(source))
        for name, text in (texts or {}).items():
            (stage/name).write_text(text, encoding='utf-8')
        return stage.rename(root/stage.name[len('.pending-'):])
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def backup_vasp(folder):
    return snapshot(folder/'p4vasp_backups', 'vasp', ((p, p.name) for p in folder.iterdir()))


def backup_mlip(poscar, previous, source):
    files = []
    texts = {'POSCAR': poscar}
    if previous:
        files.extend((p, Path('previous')/p.name) for p in Path(previous['folder']).iterdir())
        if previous['mode'] == 'single point':
            import json
            texts['single-point.json'] = json.dumps(previous, ensure_ascii=False, indent=2)
    if source is None or not source.is_dir():
        raise OSError('Calculation folder does not exist.')
    names = ('relax_mlip.json', 'relax_mlip.traj', 'relax_p4v.json', 'relax_p4v.traj',
             'POSCAR_mlip', 'CONTCAR_p4v', 'POSCAR_initial', 'POSCAR')
    files.extend((p, Path('source')/p.name) for p in source.iterdir() if p.name in names)
    return snapshot(source/'p4vasp_backups', 'mlip', files, texts)
