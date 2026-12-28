#!/usr/bin/env bash
# Optional machine-learned force fields for `p4v relax`, one environment per back end:
#   bash install/install-mlip.sh mace       -> .venv-mace      (MACE foundation models, MIT licence)
#   bash install/install-mlip.sh fairchem   -> .venv-fairchem  (Meta FAIR Chemistry UMA; gated weights)
# MACE and fairchem pin different e3nn/torch versions, so they cannot share one environment.
# Add --cpu to install the CPU-only PyTorch build (much smaller download; no NVIDIA GPU use).
# Several GB on disk with the default (CUDA) PyTorch. Legacy and science environments are untouched.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="${1:-}"
CPU="${2:-}"
EXAMPLE="$BACKEND"
case "$BACKEND" in
  mace) EXAMPLE=mace-mp-medium ;;
  fairchem) EXAMPLE='uma-s-1p1 --task oc20' ;;
  orb|orb-v3) BACKEND=orb; EXAMPLE=orb-v3 ;;
  sevennet|mattersim|chgnet|matris) ;;
  deepmd|dpa-3|dpa-4)
    if [[ "$BACKEND" == dpa-4 ]]; then EXAMPLE='dpa-4 --checkpoint frozen.pt2'
    else EXAMPLE='dpa-3 --checkpoint frozen.pth'; fi
    BACKEND=deepmd ;;
  alphanet) EXAMPLE='alphanet --checkpoint model.ckpt --config model.json' ;;
  *) echo "Usage: bash install/install-mlip.sh mace|fairchem|orb-v3|sevennet|mattersim|chgnet|dpa-4|dpa-3|deepmd|alphanet|matris [--cpu]" >&2; exit 2 ;;
esac
if [[ -n "$CPU" && "$CPU" != "--cpu" ]]; then
  echo "Unknown option: $CPU (only --cpu)" >&2; exit 2
fi
BOOTSTRAP_PYTHON="${PYTHON:-python3}"
# Prefer the existing science interpreter for the new models on systems whose
# default Python is too new for their wheels. Only use it to create the venv.
if [[ -z "${PYTHON:-}" && "$BACKEND" != mace && "$BACKEND" != fairchem && -f "$ROOT/.science-python" ]]; then
  science_python="$(cat "$ROOT/.science-python")"
  if [[ -x "$science_python" ]] && "$science_python" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'; then
    BOOTSTRAP_PYTHON="$science_python"
  fi
fi
"$BOOTSTRAP_PYTHON" -c 'import sys; sys.exit("MLIP environments require Python >=3.10. Set PYTHON=/path/to/python3.") if sys.version_info < (3, 10) else None'
if [[ "$BACKEND" == orb || "$BACKEND" == matris ]]; then
  "$BOOTSTRAP_PYTHON" -c 'import sys; sys.exit("Use PYTHON=python3.12 for this backend.") if sys.version_info < (3, 12) else None'
fi
"$BOOTSTRAP_PYTHON" -c 'import ensurepip' 2>/dev/null || {
  echo "$BOOTSTRAP_PYTHON cannot create virtual environments (no ensurepip)." >&2
  echo "Install python3-venv (sudo apt install python3-venv) or use another Python, e.g. PYTHON=~/anaconda3/bin/python3" >&2
  exit 1
}
# If pip finds no PyTorch wheel for this Python, rerun with an older one: PYTHON=python3.12 bash install/install-mlip.sh ...
VENV="$ROOT/.venv-$BACKEND"
"$BOOTSTRAP_PYTHON" -m venv "$VENV"
"$VENV/bin/python" -I "$ROOT/lib/p4vasp/mlip_packages.py" "$BACKEND" "$CPU"
"$VENV/bin/python" -m pip check || echo "Warning: pip check reported conflicts (see above)." >&2
"$VENV/bin/python" -I "$ROOT/bin/mlip_relax.py" --help > /dev/null
printf '\n%s environment ready: %s\n' "$BACKEND" "$VENV/bin/python"
if [[ "$BACKEND" == fairchem ]]; then
  printf 'UMA weights are gated: accept the licence at https://huggingface.co/facebook/UMA,\n'
  printf 'then log in once: %s/bin/hf auth login\n' "$VENV"
fi
printf 'Try: p4v relax POSCAR --model %s\n' "$EXAMPLE"
