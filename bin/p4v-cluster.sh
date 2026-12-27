#!/usr/bin/env bash
# Also usable directly from a batch script without shell aliases or conda activation.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export P4VASP_HOME="$root" PYTHONPATH="$root/lib" PYTHONNOUSERSITE=1
unset PYTHONHOME
prefix="$root/.venv-cluster"
if [[ -x "$prefix/bin/python" && -f "$prefix/.p4vasp-built" ]]; then
    python="$prefix/bin/python"
    export PATH="$prefix/bin:$PATH"
    export XDG_DATA_DIRS="$prefix/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
    export GI_TYPELIB_PATH="$prefix/lib/girepository-1.0${GI_TYPELIB_PATH:+:$GI_TYPELIB_PATH}"
elif [[ -x "$root/.venv-science/bin/python" ]]; then
    python="$root/.venv-science/bin/python"
else
    python="${PYTHON:-python3}"
fi
exec "$python" "$root/p4v.py" "$@"
