#!/usr/bin/env python3
"""Run p4v pp from a source checkout with plain Python."""
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
    from p4vasp.potcar_cli import main
    raise SystemExit(main())
