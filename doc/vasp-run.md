# Local VASP calculations / 本地 VASP 计算

Open **VASP** in the left sidebar, between **MLIP** and **AI chat**. This runs an external VASP installation on this computer. It does not install, update or distribute VASP or its potentials. MLIP remains a separate pre-relaxation tool.

点击左侧 **VASP**，位置在 **MLIP** 与 **AI chat** 之间。此页调用本机已有 VASP，进行真正的电子结构计算；不会安装、升级或打包 VASP／赝势。机器学习预优化仍使用独立的 MLIP 页。

## Automatic setup / 自动设置

The desktop and cluster installers fill missing VASP and MPI paths in `~/.p4vasp/vasp-run.json`. The portable Windows app does this on first GUI launch if the settings file is absent. Existing paths, calculation folder, variant, rank count and thread count survive reinstall. No calculation is started. Missing tools leave the corresponding paths empty.

Open **Settings → General → VASP** to review both paths. **Auto** searches again and **Browse…** selects a file. Click **Save** to share the paths with the VASP sidebar. A detected MPI may belong to a different software environment. Check compatibility with the build of VASP you plan to use. The Windows wrapper uses its own MPI.

- For a custom installation, set `VASP_EXE` and `MPIEXEC` to absolute executable paths before installing. These take priority during detection. They take file paths only, without arguments.
- The search then checks PATH, installation roots (`VASP_HOME`, `VASP_ROOT`, `MPI_HOME`, `I_MPI_ROOT`, `MPI_ROOT`), and common locations such as `~/opt/vasp.6.5.1/bin`, Homebrew, Microsoft MPI and Intel oneAPI. Windows also checks `MSMPI_BIN`. On a cluster, load the VASP and MPI modules first. Load the same runtime modules again for the calculation.

桌面版和集群版安装时会自动查找 VASP 和 MPI，并将缺失的路径保存到 `~/.p4vasp/vasp-run.json`。Windows 便携版首次启动时若没有该配置文件，也会自动检测。已有路径、计算目录、版本类型、进程数和线程数会保留。未找到的程序留空，不影响安装。打开 **设置 → 常规 → VASP**，点击 **自动** 重新检测或 **浏览** 手动选择，再点击 **保存**。请确认 MPI 与 VASP 的编译环境兼容。在集群上请先加载对应模块。

## Linux VASP in WSL / WSL 中运行 Linux 版 VASP

For an executable Bash launcher named `run-vasp` or `run-vasp.sh` that accepts a variant and a process count, select the script itself in **VASP executable**. Choose the variant and number of processes, then click **Check inputs**. For example, Gamma only and four processes produce `/path/to/run-vasp gam 4`. The launcher must set up its own MPI and run in the selected calculation folder. p4vasp sets one OpenMP and MKL thread per process, hides the separate MPI and thread controls, and passes no additional MPI prefix. Select the script explicitly. p4vasp does not run scripts just because they appear in a calculation folder.

For direct Linux executable launches with Intel MPI under `/opt/intel/oneapi/mpi`, p4vasp initializes the child using `/opt/intel/oneapi/setvars.sh --force` when available and the Intel environment is incomplete. This also applies to serial builds with `intel` in the path. For other Intel layouts the launcher looks for existing runtime directories under MKLROOT, I_MPI_ROOT and oneAPI roots. Existing library paths take priority in this fallback.

If the log says `libmkl_intel_lp64.so.3: cannot open shared object file`, close p4vasp and try the following in the WSL shell. See [Intel oneMKL environment setup](https://www.intel.com/content/www/us/en/docs/onemkl/developer-guide-linux/2026-2/setting-environment-variables.html).

```bash
source /opt/intel/oneapi/setvars.sh --force && p4v
```

If the error persists, check the required shared libraries for your trusted executable with `ldd /path/to/vasp_gam | grep 'not found'`. Load or install the runtime matching that build. A different library version may be incompatible.

在 WSL 中使用 Linux 版 VASP 时，如果已有接受版本和进程数的 `run-vasp` 或 `run-vasp.sh` 可执行脚本，请在 **VASP 可执行文件** 一栏直接选择该脚本。选择 Gamma 和 4 个进程后，点击 **检查输入** 应看到 `run-vasp gam 4`。脚本负责加载 oneAPI 和启动 MPI。程序隐藏单独的 MPI 和线程设置，避免重复启动 MPI。若缺少 MKL 库，请在同一 WSL 终端加载匹配的 oneAPI 环境后启动 p4v。

## Windows launcher / Windows 启动器

1. Select your installed **Run-VASP.cmd**, or click **Detect VASP**. Detection checks PATH and the common `VASP-build/VASP-*-Win64` folder under the current user's Local AppData. Browse to another installation if detection fails.
2. Select a prepared calculation folder containing **INCAR, POSCAR, POTCAR and KPOINTS**. KPOINTS may be omitted when INCAR specifies KSPACING. The files must already be saved to disk: editing an unsaved structure in Show does not prepare this folder.
3. Choose **std** for standard calculations, **gam** for a single Gamma point, or **ncl** for SOC/noncollinear inputs. Set the **MPI processes**. The launcher configures its own Intel MPI and DLL search path. p4vasp hides the MPI executable and thread controls and uses **one thread per process**. Your native settings return when you switch back.
4. Click **Save settings**, **Check inputs**, then **Run**. Check inputs only checks files, launcher and a few variant constraints; it does not validate numerical settings or establish scientific correctness.

1. 选择已安装的 **Run-VASP.cmd**，也可点击 **Detect VASP**。自动检测 PATH 和当前用户 Local AppData 下的常见安装目录；找不到时通过 Browse 选择。
2. 选择已备好 **INCAR、POSCAR、POTCAR、KPOINTS** 的计算文件夹。INCAR 设置 KSPACING 时可不提供 KPOINTS。输入必须已经保存；Show 中尚未保存的编辑不会自动写入这里。
3. std 为标准版，gam 只接受单 Gamma 点，ncl 用于非共线／SOC。设置 MPI 进程数。启动器自带 Intel MPI 与 DLL 路径设置。界面自动隐藏 MPI 启动程序与线程数，按每进程 1 个线程运行。切回原生程序时恢复原设置。
4. 依次点击 **Save settings → Check inputs → Run**。输入检查仅检查文件与部分启动条件，不能代替计算参数、收敛性和结果检查。

Windows batch launch uses built-in Windows PowerShell with an encoded command to preserve paths containing spaces or Chinese characters. It does not change execution policy or system PATH. The external launcher receives exactly `std|gam|ncl` and the MPI process count. The three executable variants must belong to your installation.

Windows 批处理通过系统自带 PowerShell 的编码命令调用，保留空格／中文路径，不改变执行策略或系统 PATH。外部启动器仍接收 `std|gam|ncl` 和进程数，三个版本须由用户自己的安装提供。

### Running Windows VASP from WSL / WSL 调用 Windows VASP

Choose the launcher via its `/mnt/c/.../Run-VASP.cmd` path and use a calculation folder on a Windows drive, such as `/mnt/c/.../job`. Windows-style `C:\...` entries are also converted when WSL's wslpath is available. The WSL filesystem under `/home/...` is not supported for this Windows-launcher route. Native Windows p4vasp uses ordinary Windows paths. Linux/macOS executables use native local folders instead.

WSL 下请选择 `/mnt/c/.../Run-VASP.cmd`，并把输入放在 Windows 磁盘文件夹（例如 `/mnt/c/.../job`）。有 wslpath 时也能转换输入的 `C:\...` 路径。此 Windows 启动方式不支持 `/home/...` 内的计算目录；Windows 原生版直接使用 Windows 路径。Linux/macOS 原生 VASP 则使用对应平台的本地目录。

## Native executables / 原生可执行文件

Choose `vasp_std`, `vasp_gam`, `vasp_ncl` or the matching `.exe`. For these names, the selected variant resolves the corresponding sibling executable. With one process VASP runs directly and the MPI path is hidden. For multiple processes, a manual MPI path takes priority. Otherwise p4vasp uses automatic detection as described above. Check the detected path and expand **MPI executable** to override it. Clear the field to return to automatic detection. If neither is found, the field opens for selection. Configure required runtime libraries before launching p4vasp. An MPI from a different implementation is not interchangeable. On WSL, native Windows `.exe` files must use the supplied Run-VASP.cmd route so its runtime is configured.

直接选择对应 VASP 可执行文件时，单进程直接运行并隐藏 MPI 路径。多进程优先使用手动设置的 MPI 启动程序，否则依次搜索 PATH 中的 `mpiexec` 和 `mpirun`。请核对自动检测的路径，可展开 **MPI 启动程序** 手动修改，清空后恢复自动检测。找不到时自动展开供选择。标准命名的文件会按所选变体查找同目录的对应版本。MPI 与运行库必须匹配自己的 VASP 构建；不是任意 MPI 都可互换。WSL 下的 Windows VASP 请使用 Run-VASP.cmd，而非直接调用 exe。

## Monitor, stop and results / 查看、停止与结果

- The right side previews POSCAR, then the latest readable CONTCAR, and shows the last 64 KiB of stdout/stderr. The output panel follows new lines automatically. Scroll up to hold the current text while the job keeps running. Scroll back to the bottom to catch up on the next refresh. Reopening the VASP page starts at the latest output. A partially written structure leaves the last valid preview visible. After the job exits, the viewer loads ionic steps from XDATCAR, falling back to vasprun.xml. It opens at the last step. Click **Play** to start from the beginning, or drag the slider to inspect a step. **Loop** repeats playback. Long runs are sampled for display, retaining the first and last steps. With no usable trajectory, only distinct POSCAR and CONTCAR endpoints are shown. Playback requires at least two frames.
- **Stop after ionic step** writes `LSTOP = .TRUE.` to STOPCAR and waits; it does not kill MPI processes immediately. Remove STOPCAR yourself before restarting.
- Existing OUTCAR/CONTCAR and other recognized results block a fresh run. For one restart, select **Allow restart (back up first)** and click **Run**. Checking inputs alone creates no backup. Before launch, p4vasp copies all top-level files in the calculation folder to a new `p4vasp_backups/vasp-<timestamp>-<id>/` there. MLIP shares this backup directory and uses a separate `mlip-` prefix. Subfolders are excluded from VASP copies. Keep enough free space for large files such as WAVECAR, and keep backups containing POTCAR private. Stop other writers first. If copying fails, VASP does not start.
- The panel and run record show the backup path. VASP still runs in the original directory and may overwrite files there. To start from CONTCAR, prepare POSCAR yourself. Check ISTART and ICHARG before running. Manage older backups manually.
- **Open results in p4vasp** opens a nonempty vasprun.xml, otherwise CONTCAR or OUTCAR, after the process exits. Exit code 0 means the process returned normally, not that energy/forces or SCF converged.
- Each launch writes a unique `p4vasp-vasp-*.log` and `.json` record beside the input files. The record includes launch paths/arguments, process counts, PID and observed completion status, not potential contents.
- One active calculation is allowed per p4vasp process. Switching pages keeps the job running; returning to VASP reconnects to that session. Closing the application does not forcibly terminate the launched process. Automatic reattachment after restarting p4vasp, force-kill/process-tree management, cluster submission and multi-image NEB are not implemented. After closing p4vasp, inspect the folder/log and request a graceful stop by writing STOPCAR there if needed. Final exit metadata is recorded only while the application observes completion.
- Saved settings belong to the current user in `~/.p4vasp/vasp-run.json` and survive git updates. They are independent of other scientific environments.

- 右侧优先显示最新可读的 CONTCAR，未生成时显示 POSCAR；下方显示标准输出／错误末尾 64 KiB，默认自动跟随最新内容。向上滚动可暂停显示更新，计算和日志写入继续。滚回底部后，下次刷新会显示最新内容。重新打开 VASP 页面也会定位到末尾。计算结束后自动读取 XDATCAR 的离子步，无法读取多帧时尝试 vasprun.xml。默认显示最后一步，点击播放从头开始，拖动滑块可逐步查看，勾选 Loop 可循环播放。长轨迹抽样显示，保留首尾。缺少轨迹时仅显示有差异的 POSCAR 和 CONTCAR 两个端点。至少有两帧才能播放。
- 停止按钮只写 STOPCAR，等当前离子步结束，不强杀 MPI。再次运行前自行删除 STOPCAR。
- 默认保护已有结果。勾选 **允许重启（先备份）** 后点击运行，仅本次有效。程序将计算目录顶层文件复制到该目录下独立的 `p4vasp_backups/vasp-<时间>-<编号>/`，不含子目录。备份失败则不启动。请预留足够空间，妥善保管含 POTCAR 的备份。不会自动把 CONTCAR 换成 POSCAR，也不会修改 ISTART／ICHARG。
- 退出后可打开结果；退出码零不代表科学收敛。日志及 JSON 启动记录保存在计算目录，不包含赝势正文。
- 一个 p4vasp 进程同时运行一个任务，切换页面不终止；关闭程序也不强杀计算。本版没有跨应用重启自动接管、强杀、集群提交或多图像 NEB 功能。关闭后仍可在计算目录查看日志或手动写 STOPCAR。结束状态只在应用实际观察到退出时记录。
- 设置保存在当前用户配置目录，git 更新不会覆盖。

## Verification scope / 验证范围

2026-12-28: Linux/WSL fake-executable tests cover launch, stdout logging, STOPCAR, result preview, settings and sidebar navigation. A Windows stand-in Run-VASP.cmd passed the complete WSL/PowerShell route with spaces and Chinese paths. The user's real launcher was detected and its contract read, but **no real VASP calculation was launched by this update**. The separate build project's numerical checks are user-project history, not validation of this new p4vasp runner. Native Windows GUI packaging, macOS execution, real MPI jobs and the scientific correctness of the experimental Windows build remain to be verified.

2026-12-28：本次通过 Linux/WSL 合成程序及完整 Windows 启动器替身测试（含空格／中文路径），没有启动真实 VASP。用户构建项目已有的数值验证是历史记录，不等于新界面已完成真实 VASP 验收；Windows 打包 GUI、macOS、真实 MPI 任务及实验 Windows 构建的科学可靠性仍待验证。
