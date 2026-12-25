"""Install only local, regular POTCAR files from a user-provided archive."""
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile
import tempfile

from p4vasp.potcar import check_name, cluster_library, libraries, settings


def install(archive, destination):
    if (destination.exists() or destination.is_symlink() or settings()['library']
            or cluster_library() is not None or libraries()):
        print('Keeping existing POTCAR library or configuration.')
        return
    if not archive.is_file():
        print('No private archive supplied. Use p4v pp --library PATH to select your library.')
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        stage = Path(temporary)
        with tarfile.open(archive, 'r:gz') as source:
            for entry in source:
                path = PurePosixPath(entry.name)
                if entry.isdir() or path.name != 'POTCAR':
                    continue
                parts = path.parts
                if parts[:1] == ('potcars',):
                    parts = parts[1:]
                if not entry.isfile() or len(parts) != 2:
                    raise ValueError('Expected regular files at [potcars/]NAME/POTCAR')
                check_name(parts[0])
                folder = stage / parts[0]
                folder.mkdir()
                with source.extractfile(entry) as src, (folder/'POTCAR').open('xb') as out:
                    shutil.copyfileobj(src, out)
        if not any(stage.iterdir()):
            raise ValueError('No potentials in the supplied archive.')
        destination.mkdir(mode=0o700)
        for folder in stage.iterdir():
            folder.rename(destination / folder.name)
        print('Installed private POTCAR library in', destination)


if __name__ == '__main__':
    try:
        install(Path(sys.argv[1]), Path.home()/'.qrob'/'potcars')
    except (ValueError, OSError, tarfile.TarError) as error:
        sys.exit('POTCAR installation failed: ' + str(error))
