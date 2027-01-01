# p4vasp on Linux clusters

Install once in a separate checkout on a writable shared filesystem visible at
the same path on compute nodes. Use a build node where downloads and compilation
are permitted. Avoid spaces in the build path. Do not copy virtual environments
or binaries from a laptop. Keep enough quota for nine separate PyTorch environments,
model caches and temporary downloads. CUDA packages can take tens of GB.

## Full installation

Load your site's Conda or Miniforge module first. No sudo or display is needed.
From the checkout run

```bash
bash install/install_cluster.sh --full --dry-run
bash install/install_cluster.sh --full
export P4VASP_ROOT="$PWD"
export PATH="$P4VASP_ROOT/bin:$PATH"
p4v relax --help
```

`bash install/install.sh --cluster --full` is equivalent. Plain `install.sh`
is the desktop installer. Plain `install_cluster.sh` keeps the lightweight
[POTCAR setup](../install/install.md#cluster-potcar).

The full installer uses [Conda dependencies](../install/cluster-linux.txt)
for Python 3.12, the native build and GTK3, builds the extension, then runs
the AI SDK, science and model installers. For CPU-only nodes add `--cpu`.
If Conda reports `fltk==1.3` on an older checkout, use the explicit patch
ranges in [cluster-linux.txt](../install/cluster-linux.txt) and retry.
To check package resolution alone, run
`conda create --dry-run -p "$PWD/.cluster-check" --override-channels -c conda-forge --file install/cluster-linux.txt`.
The installer's own `--dry-run` only prints the installation plan.
Choose the CPU or GPU setup before installation. Use separate checkouts for
different builds. The installer preserves existing commands in ~/.local/bin.
Use the checkout-specific PATH above in fresh shells and jobs. You can also
run `"$P4VASP_ROOT/bin/p4v" relax POSCAR --model chgnet` directly without
changing PATH.

On a compute node repeat the selected mode with `--check`, for example

```bash
bash install/install_cluster.sh --full --check
```

Checks cover launcher dispatch, science calculations, an ASE EMT single point,
model package consistency and calculator imports. Full mode also checks native,
graphics and SDK imports. This does not validate model weights, GPU drivers,
display forwarding or scheduler settings. Interactive windows still need a display
and working OpenGL. Supply your own POTCAR library, cloud credentials and any
external services you use. The installer does not install Slurm, GPU drivers or VASP.

## Headless alternatives

For relaxation alone, load Python 3.12 with venv and pip, with network access to GitHub for the MatRIS archive.
Choose one installation command from the checkout, then set the same two exports above.

```bash
PYTHON=python3.12 bash install/install_cluster.sh --models all
# Or start small on CPU
PYTHON=python3.12 bash install/install_cluster.sh --models chgnet,orb-v3 --cpu
# Or just science tools and the EMT test calculator
bash install/install_cluster.sh --science
```

Use `--models chgnet,orb-v3 --cpu --check` to recheck that subset.
Model choices include mace, fairchem, orb-v3, sevennet, mattersim, chgnet,
dpa-3, dpa-4, alphanet and matris. The two DPA models share DeepMD.
If a backend fails, check its pip log and retry with `--models NAME` and
the same Python and CPU setting. The full installation needs every backend to pass.

## Submit from a fresh calculation directory containing POSCAR

Use an internet-enabled allocation to prepare any required weights first.
Use the same home and cache locations as the job. Run a real single point
for each selected model, for example

```bash
model=chgnet
p4v relax POSCAR --model "$model" --single --device cpu
sbatch --export=ALL,model="$model" "$P4VASP_ROOT/bin/relax.slurm"
```

The [job template](../bin/relax.slurm) uses one task and reads POSCAR from
the submission directory. Adjust account, partition, time, modules and GPU
requests for your site. To require a GPU, request one and export DEVICE=cuda.
The CLI uses SLURM_CPUS_PER_TASK for OpenMP and MKL. Inside your own batch
script, the minimal command after setting PATH is

```bash
model='chgnet'
p4v relax POSCAR --model "$model"
```

Use lower-case model names in the template. Export CHECKPOINT for dpa-3
(.pth) or dpa-4 (.pt2 prepared for the target runtime), CHECKPOINT and
CONFIG for alphanet, or TASK for FAIR Chemistry models such as uma-s-1p1.
Accept gated licenses and authenticate before submitting. See the
[model guide](mlip-relax-zh.md) for model-specific options and limitations.

Keep each run in its own directory. Inspect `result.converged` in
`relax_p4v.json` even if Slurm reports success. Review `relax_p4v.traj`
and `CONTCAR_p4v` before using the structure for VASP. Model energies are
pre-optimization estimates and should be kept separate from DFT results.

For a VASP calculation, copy the checked `CONTCAR_p4v` to `POSCAR` in a new
directory. This is a structure for starting a calculation. It contains no
VASP electronic state or molecular dynamics restart history. Older scripts
can use `-o POSCAR_mlip` to retain all three previous filenames.

## Replay on a workstation

Copy `relax_p4v.traj` and `relax_p4v.json` into the same directory. Open
either file with File → Open, then select Control → Structure step → MLIP trajectory.
Use the step buttons or Play and Stop. Hover over the sequence selector to see
the model, optimizer, convergence, final energy and maximum force.

The trajectory alone supports playback. JSON alone has no coordinates. The
reader uses the neighboring file even when the recorded path is on the cluster.
The same applies to `relax_mlip.traj` and `relax_mlip.json`. Keep the default
filenames for automatic detection. The desktop requires the ASE worker and
does not need model weights. Playback imports up to 1,000,000 atom positions
(atoms × frames) with a 60-second worker timeout.
