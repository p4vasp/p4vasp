"""Prepare DPA4-Beta for local CPU inference in the selected DeePMD environment."""
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

SOURCE = ('https://huggingface.co/deepmodelingcommunity/DPA4-Beta/resolve/'
          'e3434102da523053344fb2d604ce0122a983b6ce/DPA4-Beta.pt')
SHA256 = '1efef767d397b4f6f3a356b9af21fba8c1cb80e76e26f6288a86659983f4c8f8'
SIZE = 61978615
NAME = 'OC20M.pt2'


def weights(job, directory, scratch):
    target = directory/'DPA4-Beta.pt'
    cached = target.is_file()
    job.progress('Checking DPA4-Beta.pt…' if cached else 'Downloading DPA4-Beta.pt (62 MB)…')
    digest = hashlib.sha256()
    size = 0
    source = target.open('rb') if cached else urlopen(SOURCE, timeout=45)
    with source as stream, scratch.open('wb') as out:
        while chunk := stream.read(1024 * 1024):
            job.check_cancelled()
            size += len(chunk)
            if size > SIZE:
                break
            digest.update(chunk)
            if not cached:
                out.write(chunk)
    if size != SIZE or digest.hexdigest() != SHA256:
        raise ValueError('DPA4-Beta.pt checksum mismatch. Check the download or move the existing file aside.')
    if not cached:
        scratch.replace(target)
    return target


# Run in the external interpreter. Keep compiler settings out of the GTK process.
COMPILER = r'''
import os, shutil, subprocess, sys
from pathlib import Path
os.environ['DEVICE'] = 'cpu'
if sys.platform == 'win32':
    if not (shutil.which('cl.exe') and os.environ.get('INCLUDE') and os.environ.get('LIB')):
        vswhere = Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe'
        if vswhere.is_file():
            paths = subprocess.check_output([str(vswhere), '-latest', '-products', '*',
                '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
                '-property', 'installationPath', '-utf8'], encoding='utf-8').strip()
            if paths:
                batch = Path(paths)/'VC/Auxiliary/Build/vcvars64.bat'
                env = subprocess.check_output('call "' + str(batch) + '" >nul && set',
                    shell=True, encoding='mbcs', errors='replace')
                for item in env.splitlines():
                    key, sep, value = item.partition('=')
                    if sep and key:
                        os.environ[key] = value
    if not shutil.which('cl.exe') or not os.environ.get('LIB'):
        sys.exit('Install Visual Studio Build Tools with Desktop development with C++ and Windows SDK, then retry Prepare OC20M.')
elif not shutil.which(os.environ.get('CXX', 'c++')):
    sys.exit('Install a C++ compiler and development headers, then retry Prepare OC20M.')
'''

FREEZE = COMPILER + '''
os.chdir(sys.argv.pop(1))
from deepmd.main import main
main()
'''

PROBE = '''
import os, sys, math
os.environ['DEVICE'] = 'cpu'
from deepmd.calculator import DP
from ase.build import fcc111, add_adsorbate
atoms = fcc111('Cu', size=(2,2,3), vacuum=7.5, periodic=True)
add_adsorbate(atoms, 'O', 1.6, 'fcc')
atoms.calc = DP(sys.argv[1])
if not math.isfinite(atoms.get_potential_energy()) or not all(map(math.isfinite, atoms.get_forces().flat)):
    sys.exit('Nonfinite OC20M energy or forces.')
print('OC20M ready')
'''


def prepare(job, python, root):
    job.check_cancelled()
    directory = root/'DPA4'
    directory.mkdir(parents=True, exist_ok=True)
    target = directory/NAME

    def verify(path):
        job.progress('Testing OC20M energy and forces on CPU…')
        if not job.run(python, ['-c', PROBE, str(path)], timeout=300).endswith('OC20M ready'):
            raise RuntimeError('OC20M CPU test failed.')

    if target.is_file():
        try:
            verify(target)
            return target
        except (ValueError, RuntimeError) as error:
            job.check_cancelled()
            raise RuntimeError(f'CPU test failed. Move {target} aside and retry Prepare OC20M. {error}') from error

    job.progress('Checking the C++ compiler…')
    job.run(python, ['-c', COMPILER])
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        source = weights(job, directory, Path(tmp)/'download')
        job.progress('Compiling OC20M for this CPU. This can take 40 minutes or more…')
        job.run(python, ['-c', FREEZE, tmp, '--pt', 'freeze', '-c', str(source),
                         '-o', 'OC20M', '--model-branch', 'OC20M'], timeout=14400)
        result = Path(tmp)/NAME
        verify(result)
        job.check_cancelled()
        if target.exists():
            raise FileExistsError(str(target))
        result.rename(target)
    return target
