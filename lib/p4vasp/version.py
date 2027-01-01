"""p4vasp-py3 release version: the single source of the version number.

Semantic Versioning (MAJOR.MINOR.PATCH); every published update bumps it and
adds a section to CHANGELOG.md at the repository root (rules there and in
AGENTS.md). 1.0.0 is the first numbered release (2026-12-11).
"""
VERSION = '1.39.2'
RELEASE_DATE = '2027-01-01'
RELEASE_NAME = 'p4vasp_2027.01.01' if VERSION == '1.39.2' else ''


# Credit applies only to this release. Tags and Windows VERSION.txt must
# keep the plain version token for existing one-click updaters.
DISPLAY_VERSION = VERSION + {'1.18.5': '_king', '1.26.2': '_CHRISTMAS', '1.26.3': '_CHRISTMAS', '1.26.4': '_CHRISTMAS', '1.26.5': '_CHRISTMAS'}.get(VERSION, '')


def version_text(*, display=False):
    number = DISPLAY_VERSION if display else VERSION
    if display and RELEASE_NAME:
        return 'p4vasp %s (%s)' % (number, RELEASE_NAME)
    return 'p4vasp %s (%s)' % (number, RELEASE_DATE or 'pre-release')
