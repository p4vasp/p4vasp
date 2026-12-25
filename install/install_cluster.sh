#!/usr/bin/env bash
# Install the headless launcher and, if provided locally, a private PAW library.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export P4VASP_HOME="$root"
export PYTHONPATH="$root/lib"
python3 "$root/install/cluster_potcars.py" "$root/cluster/files/potcars.tar.gz"
mkdir -p "$HOME/.local/bin"
launcher="$HOME/.local/bin/p4v"
if [[ ! -e "$launcher" && ! -L "$launcher" ]]; then
    (set -C; printf '#!/usr/bin/env bash\nPYTHON=python3 exec bash %q "$@"\n' "$root/bin/p4v.sh" > "$launcher")
    chmod +x "$launcher"
else
    echo "Keeping existing $launcher"
fi
alias_path="$HOME/.local/bin/pp.py"
if [[ ! -e "$alias_path" && ! -L "$alias_path" ]]; then
    ln -s "$root/bin/pp.py" "$alias_path"
else
    echo "Keeping existing $alias_path"
fi
echo 'Include $HOME/.local/bin in PATH to run p4v pp or pp.py.'
