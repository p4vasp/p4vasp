#!/usr/bin/env bash
# No sudo, display, shell startup changes or job submission.
set -euo pipefail
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
    echo 'Run bash install/install_cluster.sh instead of sourcing it.' >&2
    return 2
fi
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
usage() {
    cat <<'EOF'
Usage: bash install/install_cluster.sh [--full | --models LIST | --science] [--cpu] [--check | --dry-run]
  No arguments   Install p4v and pp.py and check the private POTCAR archive as before.
  --science      Install the headless ASE, RDKit and pymatgen environment.
  --models LIST  Add comma-separated models or "all" to --science. Example: chgnet,orb-v3
  --full         Linux Conda native/GTK build + science + cloud SDK + all model backends.
  --cpu          Request CPU-only PyTorch for the ML environments.
  --check        Validate the selected setup without installing or downloading weights.
  --dry-run      Print the selected setup without changing anything.
For --models use Python 3.12 (PYTHON=/path/to/python3.12). --full provisions its own.
Weights, gated licenses, credentials, and a display for interactive use are separate.
EOF
}
science=0 full=0 check=0 dry=0 cpu=0 models=''
while (($#)); do
    case "$1" in
        -h|--help) usage; exit 0 ;;
        --full) full=1; science=1 ;;
        --science) science=1 ;;
        --models) [[ $# -gt 1 && -n "$2" ]] || { usage >&2; exit 2; }
                  models="$2"; science=1; shift ;;
        --cpu) cpu=1 ;;
        --check) check=1 ;;
        --dry-run) dry=1 ;;
        *) echo "Unknown cluster installer argument: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done
if ((full)); then
    [[ -z "$models" ]] || { echo '--full already includes every model.' >&2; exit 2; }
    models=all
fi
if ((cpu)) && [[ -z "$models" ]]; then echo '--cpu requires --models or --full.' >&2; exit 2; fi
export P4VASP_HOME="$root" PYTHONPATH="$root/lib" PYTHONNOUSERSITE=1
unset PYTHONHOME
prefix="$root/.venv-cluster"
python="${PYTHON:-python3}"
if [[ -z "${PYTHON:-}" ]] && command -v python3.12 >/dev/null; then python=python3.12; fi
if ((check && science)) && [[ -x "$root/.venv-science/bin/python" ]]; then
    python="$root/.venv-science/bin/python"
fi
if ((full && !dry)); then
    [[ "$(uname -s)" == Linux ]] || { echo 'Use --full on Linux. Use --models all for headless Python on other systems.' >&2; exit 2; }
    if ((!check)); then
        conda="$(bash "$root/install/install-science-conda.sh" --find)" || {
            echo 'Load a Conda or Miniforge module for --full, or use --models all.' >&2; exit 1; }
        action=create
        if [[ -d "$prefix/conda-meta" ]]; then action=install; fi
        "$conda" "$action" -y -p "$prefix" --override-channels -c conda-forge --file "$root/install/cluster-linux.txt"
    fi
    python="$prefix/bin/python"
fi
backends=''
if [[ -n "$models" ]]; then
    # --dry-run doesn't require a Conda environment to exist yet.
    backends="$("$python" "$root/install/cluster_check.py" --resolve "$models")"
fi
echo "Cluster root: $root"
echo "Science: $science  Linux native + GTK + AI SDK: $full  CPU-only requested: $cpu"
echo "Model environments: ${backends:-none}"
if ((dry)); then exit 0; fi

export PYTHON="$python"
if ((science && !check)); then
    if [[ -n "$backends" ]]; then
        "$python" -c 'import sys; sys.exit("Set PYTHON to Python 3.12 for the tested cluster model environments.") if sys.version_info[:2] != (3, 12) else None'
    fi
    if ((full)); then
        export PATH="$prefix/bin:$PATH"
        "$conda" run --no-capture-output -p "$prefix" env PYTHON="$python" PYTHON_CONFIG="$prefix/bin/python3-config" \
            FLTK_CONFIG="$prefix/bin/fltk-config" CPATH="$prefix/include${CPATH:+:$CPATH}" \
            LIBRARY_PATH="$prefix/lib${LIBRARY_PATH:+:$LIBRARY_PATH}" bash "$root/install/build-unix-py3.sh"
        bash "$root/install/install-ai.sh"
        touch "$prefix/.p4vasp-built"
    fi
    bash "$root/install/install-science.sh"
    failed=""
    for backend in $backends; do
        args=("$backend")
        if ((cpu)); then args+=(--cpu); fi
        if ! bash "$root/install/install-mlip.sh" "${args[@]}"; then
            failed="$failed $backend"
            echo "Installation failed for $backend. Continuing with remaining environments." >&2
        fi
    done
    if [[ -n "$failed" ]]; then
        echo "Failed installs:$failed. Retry each with --models BACKEND and the same CPU setting." >&2
    fi
fi

if ((!check)); then
    "$python" "$root/install/cluster_potcars.py" "$root/cluster/files/potcars.tar.gz"
    mkdir -p "$HOME/.local/bin" "$root/.cluster/bin"
    # Use a checkout-specific command in batch jobs, even with an older p4v on PATH.
    wrapper="$(mktemp "$root/.cluster/bin/p4v.XXXXXX")"
    printf '#!/usr/bin/env bash\nexec bash %q "$@"\n' "$root/bin/p4v-cluster.sh" > "$wrapper"
    chmod 755 "$wrapper"
    mv -f "$wrapper" "$root/.cluster/bin/p4v"
    launcher="$HOME/.local/bin/p4v"
    if [[ ! -e "$launcher" && ! -L "$launcher" ]]; then
        (set -C; printf '#!/usr/bin/env bash\nexec bash %q "$@"\n' "$root/bin/p4v-cluster.sh" > "$launcher")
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
fi
if [[ ! -x "$root/.cluster/bin/p4v" ]]; then echo "Install this checkout before --check." >&2; exit 1; fi
"$root/.cluster/bin/p4v" --version
"$root/.cluster/bin/p4v" pp --help >/dev/null
if ((science)); then
    "$root/.venv-science/bin/python" -I -m pip check
    "$root/.venv-science/bin/python" -I "$root/install/check-science.py"
    "$python" "$root/install/cluster_check.py" --verify "$full" "$cpu" $backends
fi
if [[ -n "${failed:-}" ]]; then exit 1; fi
printf 'Cluster checks passed. For this checkout run: export PATH=%q:"$PATH"\n' "$root/.cluster/bin"
