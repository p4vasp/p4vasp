#!/usr/bin/env bash
#SBATCH --job-name=p4v-relax
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --time=01:00:00
#SBATCH --output=p4v-%j.log
set -euo pipefail
# Submit from the calculation directory. Add site-specific module loads here.
# sbatch --export=ALL,model=chgnet /path/to/p4vasp/bin/relax.slurm
root="${P4VASP_ROOT:-$HOME/opt/p4vasp}"
model="${model:-chgnet}"
cd "${SLURM_SUBMIT_DIR:-$PWD}"
export PATH="$root/.cluster/bin:$PATH"
[[ -x "$root/.cluster/bin/p4v" ]] || { echo "Run bash install/install_cluster.sh --models $model in $root first." >&2; exit 1; }
extra=(--device "${DEVICE:-auto}")
case "$model" in
    dpa-3|dpa-4) extra+=(--checkpoint "${CHECKPOINT:?Set CHECKPOINT to your frozen model}") ;;
    alphanet) extra+=(--checkpoint "${CHECKPOINT:?Set CHECKPOINT}" --config "${CONFIG:?Set CONFIG}") ;;
    uma-*|esen-*|eqv2-*) extra+=(--task "${TASK:?Set TASK for the selected FAIR Chemistry model}") ;;
esac
# Use a separate folder per run. p4v protects existing outputs by default.
p4v relax POSCAR --model "$model" "${extra[@]}"
