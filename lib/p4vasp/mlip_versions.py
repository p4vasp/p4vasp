"""Isolated model-worker query; pip supplies the PEP 440 parser, not GTK."""

CHECK_CODE = r'''
import json, re, sys
from importlib.metadata import version
from urllib.request import urlopen
from pip._vendor.packaging.version import Version
from pip._vendor.packaging.specifiers import SpecifierSet

spec = sys.argv[1]
name = re.match(r'[\w.-]+', spec).group()
current = version(name)
result = dict(current=current, update=None)
if ' @ ' in spec:
    result['message'] = 'Pinned source revision; updates follow p4vasp releases.'
else:
    try:
        def fetch(suffix):
            with urlopen('https://pypi.org/pypi/' + name + suffix + '/json', timeout=10) as response:
                return json.load(response)['info']
        latest_info = fetch('')
        latest = latest_info['version']
        pin = re.search(r'==([^,; ]+)', spec)
        target = pin.group(1) if pin else latest
        info = fetch('/' + target) if target != latest else latest_info
        candidate = Version(target)
        supported = (not info.get('yanked') and not candidate.is_prerelease
                     and not candidate.is_devrelease
                     and SpecifierSet(info.get('requires_python') or '').contains('3.12.0'))
        if supported and candidate > Version(current):
            result['update'] = target
            result['message'] = 'Installed: ' + current + ' · Update available: ' + target
        else:
            result['message'] = 'Installed: ' + current + ' · No supported update available.'
        result['latest'] = latest
        if latest != target:
            result['message'] += ' Latest upstream: ' + latest + '; p4vasp installer supports ' + target + '.'
    except Exception:
        result['message'] = 'Installed: ' + current + ' · Online version check unavailable; try Check again.'
print(json.dumps(result))
'''
