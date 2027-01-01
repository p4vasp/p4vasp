"""Authorship roles, retained original notice and escaped About metadata."""
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET
from p4vasp.about import about_markup, ORIGINAL_NOTICE

class Credits(unittest.TestCase):
    def test_development_roles_and_original_notice(self):
        markup=about_markup(SimpleNamespace(p4vasp_home='/tmp/p4vasp'))
        text=''.join(ET.fromstring('<root>'+markup+'</root>').itertext())
        self.assertIn(ORIGINAL_NOTICE,text)
        self.assertIn('Primary contributors: Bigbrosci and Whitehare2023',text)
        self.assertIn('Maintained and further developed by Bigbrosci',text)
        self.assertIn('Copyright (C) 2026 Bigbrosci, for new contributions.',text)
        from p4vasp.version import VERSION, RELEASE_DATE
        self.assertIn('p4vasp '+VERSION,text)
        self.assertIn('Released: '+RELEASE_DATE if RELEASE_DATE else 'Pre-release',text)
        self.assertNotIn('development version',text)
        self.assertIn('About › License agreement',text)
        self.assertIn('Homepage: https://p4vasp.github.io',text)
        self.assertIn('Source code: https://github.com/p4vasp/p4vasp',text)
        self.assertNotIn('bigbrosci/p4vasp',markup)
        self.assertIn('Original project website: http://www.p4vasp.at',text)

    def test_baidu_download(self):
        root=ET.fromstring('<root>'+about_markup(SimpleNamespace(p4vasp_home='test'))+'</root>')
        url='https://pan.baidu.com/s/1pgtQw10znTamrgE56Pk3pg?pwd=p4v3'
        self.assertIn((url,url), [(a.get('href'),a.text) for a in root.findall('a')])
        self.assertIn('p4vasp百度网盘\n链接: '+url+'\n提取码: p4v3',''.join(root.itertext()))

    def test_display_credit_keeps_windows_version_token(self):
        from p4vasp.version import VERSION, DISPLAY_VERSION, version_text
        if VERSION == '1.18.5':
            self.assertEqual(DISPLAY_VERSION, '1.18.5_king')
        if VERSION in ('1.26.2', '1.26.3', '1.26.4', '1.26.5'):
            self.assertEqual(DISPLAY_VERSION, VERSION + '_CHRISTMAS')
        self.assertIn('p4vasp '+DISPLAY_VERSION+'<', about_markup(SimpleNamespace(p4vasp_home='test')))
        self.assertEqual(version_text(display=True).split()[1], DISPLAY_VERSION)
        self.assertEqual(version_text().split()[1], VERSION)
        if VERSION == '1.39.2':
            self.assertIn('p4vasp_2027.01.01', version_text(display=True))
            self.assertIn('p4vasp_2027.01.01', about_markup(SimpleNamespace(p4vasp_home='test')))

    def test_version_and_path_markup_escape(self):
        markup=about_markup(SimpleNamespace(name='Fork <A&B>',version='3',release='1',build_date='2026-11-01',p4vasp_home='/tmp/A&B/<fork>'))
        text=''.join(ET.fromstring('<root>'+markup+'</root>').itertext())
        self.assertIn('Fork <A&B> v3r1',text)
        self.assertIn('/tmp/A&B/<fork>',text)
        self.assertNotIn('development version',text)

    def test_version_is_semantic_and_listed_in_changelog(self):
        import re
        from pathlib import Path
        from p4vasp.version import VERSION, RELEASE_DATE, version_text
        self.assertRegex(VERSION,r'^\d+\.\d+\.\d+(-dev)?$')
        changelog=(Path(__file__).resolve().parents[1]/'CHANGELOG.md').read_text(encoding='utf-8')
        first=re.search(r'^## \[([^\]]+)\](?: - (\S+))?',changelog,re.M)
        if VERSION.endswith('-dev'):
            # Unreleased: no date, changes collect under [Unreleased] at the top.
            self.assertIsNone(RELEASE_DATE)
            self.assertEqual(version_text(),'p4vasp %s (pre-release)'%VERSION)
            self.assertEqual(first.group(1),'Unreleased')
        else:
            # Released: the newest heading must match lib/p4vasp/version.py.
            self.assertRegex(RELEASE_DATE,r'^\d{4}-\d{2}-\d{2}$')
            self.assertEqual(version_text(),'p4vasp %s (%s)'%(VERSION,RELEASE_DATE))
            self.assertEqual(first.groups(),(VERSION,RELEASE_DATE))

if __name__=='__main__':unittest.main()
