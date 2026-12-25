"""Local XML opening through the same native reader used by File/Open and drops."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dos_projected_fixtures import projected_calculation
from p4vasp import ODPdom
from p4vasp.SystemPM import getSystem
from p4vasp.dropped_paths import uri_to_path


class XmlOpen(unittest.TestCase):
    def test_unicode_paths_and_binary_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src = projected_calculation(root/'fixture', xml=True)/'vasprun.xml'
            for folder, newline in [('plain', b'\n'), ('中文 计算', b'\r\n'), ('Δ 测试 #1', b'\n')]:
                with self.subTest(folder=folder):
                    path = root/folder/'vasprun.xml'
                    path.parent.mkdir()
                    path.write_bytes(src.read_bytes().replace(b'><', b'>'+newline+b'<'))
                    self.assertEqual(Path(uri_to_path(path.as_uri())), path)
                    doc = ODPdom.parseFile(str(path))
                    self.assertEqual(len(doc.getElementsByTagName('structure')), 2)
                    system = getSystem(path)
                    self.assertEqual(system.NAME, 'Synthetic projected DOS')
                    self.assertEqual(len(system.INITIAL_STRUCTURE), 2)
                    self.assertEqual(system.E_FERMI, 2.)

    def test_missing_file_raises_instead_of_aborting(self):
        # An older native module can abort on this input. Isolate it from the test runner.
        with tempfile.TemporaryDirectory() as tmp:
            code = '''import sys
from p4vasp import ODPdom
try:
    ODPdom.parseFile(sys.argv[1])
except Exception as error:
    assert 'Cannot open XML file' in str(error), error
else:
    raise AssertionError('reader accepted missing XML')
'''
            result = subprocess.run([sys.executable, '-c', code, str(Path(tmp)/'不存在.xml')],
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
