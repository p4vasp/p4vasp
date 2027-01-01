# 机器学习力场预优化 / Machine-learned force fields（p4v relax）

集群安装和提交脚本见 [Slurm 指南](cluster.md)。

`p4v relax` 用机器学习力场在本机快速优化结构，得到 VASP 的初始结构。无图形界面，可加 `--json` 供脚本和 AI 助手使用。

> 力场能量不是 VASP 能量：只用优化后的结构，不要把力场能量与 VASP 能量混在同一张能量图里。最终结果仍以 VASP 为准。

Windows 版安装 MACE 时，可在 **AI chat** 输入 `/help mace-windows`、询问“如何在 Windows 安装 MACE？”或粘贴包含 `P4VASP_MACE_PYTHON` 的原始报错。安装指南可离线查看，下载 Python 和模型包需要联网。

Windows 推荐使用 **x64 CPython 3.12** 并保留 **CPU only**。安装器会检查注册表、常用目录和 Conda 环境。若 Python 一栏为空，可浏览选择已安装的 `python.exe`，或复制安装窗口中的命令到 PowerShell 运行，完成后重启 p4vasp。

```powershell
winget install -e --id Python.Python.3.12 --architecture x64
```

若没有 winget，可自行安装完整的 Windows x64 Python 3.12（含 venv 和 pip）。请选择可写且路径较短的安装目录。Windows 版 MACE 的 **Check** 和 **Install / Update** 使用同一组经过验证的依赖版本。可用更新随 p4vasp 的兼容版本设置变化。

如果 MACE 在导入 e3nn 时提示 `torch.jit` 缺少 `script`，请使用已包含兼容性修复的 p4vasp，选择 **MLIP → MACE → Check**，检查失败后点击 **Install**。安装器会创建独立环境，验证通过后才切换。若自行设置了 `P4VASP_MACE_PYTHON`，请先移除该变量并重启 p4vasp，或将它指向兼容环境。无需更改系统 Python 或其他模型。

## 在 MLIP 页面选择输入结构

切换到未安装的模型后端时，模型管理器会自动展开。红色粗体的 **未安装** 表示缺少可用环境。点击绿色 **安装** 按钮开始设置。

**Structure** 下拉框列出已打开的体系。启动时的 **New structure** 是空体系名称。直接点击 **Open POSCAR** 选择 POSCAR 或 CONTCAR，也可以点击 **Choose folder** 选择计算目录。程序优先读取 POSCAR，仅在它不存在时读取 CONTCAR。请核对按钮下方的路径和右侧预览，再点击 **Start pre-relax**。

默认使用 BFGS、最大力 0.05 eV/Å、最多 500 步，固定晶胞，UMA 默认任务为 oc20。**Advanced** 中可调整帧、任务、设备、优化器、收敛条件和模型文件等。折叠面板会保留修改。切换模型时恢复默认计算参数，保留输入帧和各模型已记住的文件。安装窗口也可在 **Advanced** 中修改目录、Python 和 CPU 选项。

直接读取的是单帧快照，**Frame** 暂时禁用。文件更新后请重新选择。选择已打开的体系可恢复原来的帧选项。若上次结果尚未保存，右侧保留该结果供保存或备份。优化结果仍需另存到新目录。

## 查看计算输出

左侧设置计算参数，右上角预览输入结构。预优化过程中，预览每秒跟随最新完整帧。点击播放可按顺序查看每一个已记录的优化步，勾选 Loop 可循环回放。拖动滑块或点击前后步按钮可查看中间结构，回到末帧可继续跟随。预优化结束后仍能回放全部结构，包括超过 300 帧的轨迹。只有一帧时播放和循环按钮不可用。拖动分隔线可调整面板大小。右下角每秒刷新优化器输出，显示步数、能量和最大力，保留最近 64 KiB 日志。向上滚动可暂停跟随，回到底部恢复。单点计算直接显示结果，没有优化步。日志仅供查看，保存结果时仍输出原有的结构、轨迹和计算记录。

## 在 MLIP 页面重新计算

上次预优化结果尚未保存时，可以先另存到新目录，或在 **Advanced** 下勾选 **允许重启（先备份）** 再点击开始预优化。单点结果也可以这样备份。勾选仅本次有效。改变模型或参数会保留未保存的结果，关闭页面前仍需保存需要的结果。

备份保存在当前选中结构的计算目录下，与 VASP 共用 `p4vasp_backups/`。每次重启新建 `mlip-<时间>-<编号>/`，界面会显示完整路径。结构没有可用的计算目录时，程序会请你选择目录。取消选择或写入失败时不会启动计算。顶层 POSCAR 是本次选中的输入，`previous/` 保存上一轮临时文件，单点结果另存为 `single-point.json`。`source/` 收集源目录现有的 POSCAR 和已识别的 MLIP 结构、轨迹及记录文件。备份失败时不启动新计算，仍可保存上次预优化结果。请自行清理旧备份。

新计算从当前选中的结构和帧开始。要接着上次优化后的结构计算，先另存并打开它，再选作输入。不会恢复优化器状态，已有输入和结果文件保持原样。命令行 `p4v relax` 的行为不变。

## 1. 安装（可选）

### 在应用内管理模型

安装或更新模型时可以切换页面，返回 **MLIP** 即可查看进度或结果。点击模型管理器的 **Cancel** 或退出 p4vasp 会停止安装。

1. 在 **MLIP** 选择模型，展开 **Model Manager（模型管理器）**。管理器保留 **Check** 和 **Install/Update** 两个环境操作按钮。EMT 使用 ASE 测试势，无需管理器。
2. **Check** 检测当前模型环境并验证导入；未找到已保存或源码环境时，也检查科学环境与检测到的基础 Python，导入成功才记住路径。随后在线读取 PyPI 包版本，显示已安装版本及受支持的更新。网络不可用时明确显示未完成在线检查，不代表已经是最新版。该检查不下载权重，不运行优化。对于固定版本的后端，仅允许更新到安装器支持的版本；若上游版本更高，单独提示。固定源码的 MatRIS 随 p4vasp 发布更新。环境变量指定的解释器可检查，但不会从界面替换。
3. **Install / Update**：缺少环境时显示 Install；已检测到环境时显示 Update，在 Check 找到受支持的新版本后启用。点击后选择安装目录、可信的 Python 3.12（需要 venv/ensurepip、pip）和 CPU only。默认在与 p4vasp 同级的 `p4vasp_mlips/environments` 中新建独立环境；更新也不直接修改旧环境，通过 pip check 与模型导入检查后才切换，失败保留原环境。**设置 → 常规 → MLIP** 可修改默认目录。请使用程序文件夹之外的可写位置，并保留基础 Python。安装器检测常见及已登记的 Conda Python 3.12，科学环境版本不符时跳过。Windows 需要独立的 64 位 Python 及上游兼容软件包。需要网络和数 GB 空间；首次预优化可能另需下载权重。新版本不保证上游依赖可在本机安装，失败时查看状态信息。
4. DPA 和 AlphaNet 优先读取已保存的有效路径，否则在 MLIP 安装目录的 DPA4、DPA3、AlphaNet 子目录中分别查找唯一的 .pt2、.pth 或一份 .ckpt/.pt 与一份 .json。如需自定义模型，展开 **MLIP → Advanced**，用 **Browse…** 指定可信文件，再点击 **Remember files**。DPA-3 与 DPA-4 共用 deepmd 环境，分别保存权重路径。**Forget files** 只清除路径。命令行仍须显式指定权重。
5. 对 UMA，在管理器中点击 **Step 1. Request UMA access**，核对许可与表单后提交。获批后点击 **Step 2. Create a token**，使用同一账号，在顶部 **Token type** 中点击中间的 **Read**，跳过 **Presets**，无需选择 **Read-Only**。令牌可命名为 `p4v`，创建后复制。回到 **Step 3. Paste your token below** 下方的输入框粘贴令牌，点击 **Verify & Save**。成功后，输入框会显示 **Token saved on this computer.**，无需再次粘贴。已有登录可直接检查。Hugging Face 会缓存登录凭证，p4vasp 配置只保存文件路径。请勿在共享账号中保存个人令牌。
6. 本机 GUI 和 `p4v relax` 优先使用显式设置的 `P4VASP_<后端>_PYTHON`，其次使用 `~/.p4vasp/mlip.json` 保存的环境，最后查找源码目录的 `.venv-<后端>`。设置环境变量时管理器会显示变量名称，请取消该变量后重启以更换环境。更改默认目录不会移动或删除已安装的环境。

### 终端安装

每种力场单独一个环境（MACE 与 fairchem 依赖的 e3nn／PyTorch 版本冲突），不影响主程序和科学环境：

```bash
PYTHON=python3.12 bash install/install-mlip.sh chgnet --cpu
bash install/install-mlip.sh mace --cpu       # → .venv-mace；--cpu 安装 CPU 版 PyTorch（体积小很多）
bash install/install-mlip.sh fairchem --cpu   # → .venv-fairchem（Meta UMA）
```

- 不加 `--cpu` 时 pip 安装默认 PyTorch（Linux 上为 CUDA 版，数 GB），有 NVIDIA GPU 时用。
- 若当前 Python 没有可用的 PyTorch 包，指定较旧版本：`PYTHON=python3.12 bash install/install-mlip.sh mace --cpu`。
- 模型首次使用时自动下载：MACE 存于 `~/.cache/mace`；UMA 存于 Hugging Face 缓存。
- 在 AI 聊天输入 `/help mlip` 或 `/help uma`。也可展开 Tips → MLIP · AI pre-relax，点击 Copy 复制网址或命令。无需启用聊天模型。
- 源码版使用 Linux／WSL／macOS。新模型推荐 Python 3.12。把上例中的 chgnet 换成下表的安装参数，仅安装要用的后端。安装脚本优先使用显式指定的 PYTHON，再尝试已有的 .science-python 中的 Python 3.12，最后使用 python3。每个后端可能占用数 GB。
- Windows 打包版内置 EMT，机器学习模型另需包含 ASE、PyTorch 和对应包的外部 Python。启动应用前设置环境变量（例如 PowerShell 中 `$env:P4VASP_CHGNET_PYTHON = 'C:\venvs\chgnet\Scripts\python.exe'`）。名称为 P4VASP_安装参数大写_PYTHON。外部 Python 支持取决于上游平台和可用的安装包。

### UMA 访问授权与首次下载

若出现 `inference_settings is required`，请更新 p4vasp。新版 FAIR Chemistry 要求选择推理模式时，p4vasp 会自动使用 `single_point` 计算每一步的能量和力。ASE 仍按优化设置迭代。只有命令行加上 `--single` 才会只做单点计算。表面吸附任务继续选择 `oc20`。

1. 在浏览器登录 [Hugging Face 的 UMA 模型页](https://huggingface.co/facebook/UMA)，阅读 FAIR Chemistry 许可和信息共享条款。确认适用并同意后，按要求填写申请。提交后无法修改表单，请先核对，等待账号获得访问权限。
2. 用同一账号打开 [Access Tokens](https://huggingface.co/settings/tokens)，创建可读取 facebook/UMA 的令牌。请勿把令牌放进聊天、脚本、命令行参数或日志。
3. 安装 fairchem 后，从 p4vasp 源码目录运行以下命令。只在登录的隐藏提示中粘贴令牌。Windows 用户在已激活的外部 FAIR Chemistry 环境中直接使用 `hf auth login` 和 `hf auth whoami`。

```bash
.venv-fairchem/bin/hf auth login
.venv-fairchem/bin/hf auth whoami
```

4. 在含体相 POSCAR 的目录联网测试 `p4v relax POSCAR --model uma-s-1p1 --task omat --single`。表面吸附体系改用 `--task oc20`。集群的下载与作业需使用相同的用户和缓存目录。
5. 若遇到 401 或 403，先用 [hf auth whoami](https://huggingface.co/docs/huggingface_hub/en/guides/cli#hf-auth-whoami) 核对账号，再检查模型申请状态和令牌读取权限。登录成功后仍需模型访问授权。

### 模型和文件

在 **MLIP** 选择 Model。默认仍为 MACE-MP medium。下表列出新增选项。带文件的模型可点击 Browse… 或输入完整路径。仅加载可信来源的模型文件，部分权重和编译文件可能执行代码。权重不随 p4vasp 发布，使用前请查看各模型的许可、适用元素和训练数据。

| --model | 安装参数 | 使用的模型或所需文件 |
|---|---|---|
| `orb-v3` | `orb` | [Orb-v3](https://github.com/orbital-materials/orb-models) conservative inf OMAT |
| `sevennet` | `sevennet` | [SevenNet](https://sevennet.readthedocs.io/en/stable/user_guide/ase_calculator.html) 7net-0 |
| `mattersim` | `mattersim` | [MatterSim](https://github.com/microsoft/mattersim) v1.0.0 1M |
| `chgnet` | `chgnet` | [CHGNet](https://github.com/CederGroupHub/chgnet) 自带预训练模型 |
| `matris` | `matris` | [MatRIS](https://github.com/HPC-AI-Team/MatRIS) matris_10m_oam，efsm，torch 模式，自动下载并校验固定版本的源码压缩包，无需安装 Git |
| `dpa-3` | `deepmd` | [DPA-3.3-1M](https://huggingface.co/deepmodelingcommunity/DPA-3.3-1M) 选定分支后冻结的 .pth |
| `dpa-4` | `deepmd` | [DPA4-Beta](https://huggingface.co/deepmodelingcommunity/DPA4-Beta) 在目标设备上冻结的 .pt2 |
| `alphanet` | `alphanet` | [AlphaNet](https://github.com/zmyybc/AlphaNet/tree/v0.1.2/pretrained/OMA) 的 .ckpt 或 .pt 及配套 JSON，需有匹配 PyTorch 的 torch-scatter 安装包 |

### AlphaNet 体相材料

选择 **MLIP → AlphaNet**，打开结构，点击 **Start pre-relax**。首次使用若提示安装，确认 **Install** 即可。默认使用 OMA，无需选文件。准备期间如更换结构或修改优化参数，请核对后重新启动。程序下载或校验 MLIP 目录下的 `AlphaNet/oma.ckpt` 和 `AlphaNet/oma.json`（约 19 MB），测试能量与力后自动保存两个路径，无需编译。使用其他模型时只需一份可信的 .ckpt 或 .pt 和配套 JSON。用户已记住的文件优先，主动准备 OMA 成功后会切换到 OMA。

### DPA-3 通用材料

选择 **MLIP → DPA-3**，打开结构并点击 **Start pre-relax**，若提示安装请确认。已有 DeePMD 环境时直接复用。首次运行自动下载并校验 DPA-3.3-1M（约 42 MB），冻结 Omat24 分支并验证 CPU 能量和力。成功后自动保存并复用 MLIP 目录下的 `DPA3/DPA-3.3-1M-Omat24.pth`，无需手动选择文件或安装 C++ 编译器。自定义模型优先；如需恢复默认分支，点击 **Advanced → Prepare DPA-3 Omat24**。命令行仍需指定 --checkpoint。

### DPA-4 表面与吸附体系的 CPU 安装

选择 **MLIP → DPA-4 → Install**，首次安装使用默认设置。已有 DeePMD 环境时，打开结构，点击 **Start pre-relax** 即可自动准备缺少的 CPU 模型。只在可信目录操作。已有 DPA4/OC20M.pt2 时会测试能量和力。缺少时会校验或下载 DPA4-Beta.pt（约 62 MB），在本机编译，测试通过后保存路径。无需再次浏览。保持程序运行，编译可能超过 40 分钟。

Windows 需安装 Visual Studio Build Tools，选择使用 C++ 的桌面开发和 Windows SDK。Linux 需要 C++ 编译器和开发头文件。编译失败后保留已安装的 DeePMD 环境，补齐工具后再次点击 Start pre-relax。更换设备或 PyTorch 之后如测试失败，请先移走旧 OC20M.pt2，再重新准备。其他分支或 GPU 请按模型卡手动冻结。加载前请确认模型适合目标体系。

### 手动冻结

下面用两个不同的材料分支演示冻结步骤。先下载对应模型卡中的权重。分支名区分大小写，需按物理体系和训练数据选择。DPA-4 需本机编译工具链，设备或 PyTorch 版本改变后需重新冻结。以下为 CPU 示例，GPU 用户应使用与冻结时相同的设备。每次运行使用独立的计算目录，或指定不同的输出名。

```bash
DEVICE=cpu .venv-deepmd/bin/dp --pt freeze -c DPA-3.3-1M.pt -o solid3.pth --model-branch Omat24
DEVICE=cpu .venv-deepmd/bin/dp --pt freeze -c DPA4-Beta.pt -o solid4 --model-branch MPTrj
p4v relax POSCAR --model dpa-3 --checkpoint solid3.pth --device cpu -o POSCAR_dpa3
p4v relax POSCAR --model dpa-4 --checkpoint solid4.pt2 --device cpu -o POSCAR_dpa4
p4v relax POSCAR --model alphanet --checkpoint oma.ckpt --config oma.json -o POSCAR_alpha
```

保存原始权重、配置、分支名、冻结命令和设备信息以便重现。JSON 记录文件路径或预设名称以及实际后端版本，未复制权重。

## 2. 用法

```bash
p4v relax POSCAR --model chgnet --device cpu --single
p4v relax POSCAR --model orb-v3 --steps 100 --json
p4v relax POSCAR                                    # 默认 mace-mp-medium，fmax 0.05 eV/Å
p4v relax CONTCAR --model mace-mp-medium-mpa-0 --fmax 0.03
p4v relax POSCAR --model uma-s-1p1 --task oc20      # 表面＋吸附物
p4v relax POSCAR --model uma-s-1p1 --task omat --cell   # 体相，同时优化晶胞
p4v relax POSCAR --model mace-mp-medium --single    # 只算能量和力，不写文件
p4v relax POSCAR --json                             # 一个 JSON 对象（schema p4vasp-cli/1）
p4v relax --help
```

| 模型 | 后端 | 说明 |
|---|---|---|
| `mace-mp-<名称>` | MACE | 传给 `mace_mp(model=<名称>)`，如 `mace-mp-small`、`mace-mp-medium`、`mace-mp-medium-mpa-0`、`mace-mp-medium-omat-0` |
| `mace-file:<路径>` | MACE | 本地 `.model` 文件 |
| `uma-*`、`esen-*` | fairchem | 必须给 `--task`：`oc20` 表面吸附（RPBE）、`omat` 体相（PBE/PBE+U）、`omol` 分子、`odac` MOF、`omc` 分子晶体 |
| `emt` | ASE | EMT 测试势（Cu、Ag、Au、Ni、Pd、Pt、Al、H、C、N、O），只用于测试 |

模型名称随上游版本变化，以各项目文档为准。

其他参数：`--optimizer BFGS|LBFGS|FIRE`（默认 BFGS）、`--steps`（默认 500）、`--device auto|cpu|cuda`、`--cell`（FrechetCellFilter，仅用于体相）、`-o` 输出路径、`--force` 覆盖。

## 3. 输出

默认写在输入文件所在目录，已存在时不覆盖（加 `--force`）：

- `CONTCAR_p4v`：检查收敛后可复制为新计算目录中的 `POSCAR`。旧脚本可用 `-o POSCAR_mlip` 保留原来的三个文件名。
  文件包含优化后的结构（Direct 坐标，元素顺序不变，selective dynamics 中固定的原子保持固定）。
- `relax_p4v.traj`：ASE 轨迹，可用 `ase gui relax_p4v.traj` 查看。
- `relax_p4v.json`：记录模型、task、后端版本、设备、步数、是否收敛、初末能量及 fmax。

文件名中的 POSCAR／CONTCAR 在轨迹和记录文件名中替换为 relax，因为 ASE 会把含 POSCAR 的文件名当作 VASP 格式读取。`fmax` 只统计可移动原子。未在步数内收敛时仍写出结构，并给出提示（JSON 中为 `converged: false` 和 `warnings`）。

### 在 Control 回放预优化

将 `relax_p4v.traj` 和 `relax_p4v.json` 放在同一目录，用 File → Open 打开任一文件，再进入 Control → Structure step → MLIP trajectory。可以逐帧查看、播放和停止。鼠标悬停在轨迹选择框上可查看模型、优化器、步数、收敛状态、最终能量和最大力。
单独的轨迹也可播放。JSON 不含各帧坐标，需配套轨迹。也支持 `relax_mlip.traj` 与 `relax_mlip.json`。请保留默认文件名。导入上限为原子数乘帧数 100 万，超时 60 秒。

## 4. 注意

- `oc20` 的训练数据为 RPBE、无色散校正；MACE-MP 默认也无色散。弱吸附（如烷烃物理吸附）的几何和能量不可靠。
- 力场只用来缩短 VASP 优化，不能替代 VASP；不同模型或 task 之间的能量也不能直接比较。
- 中断（Ctrl-C）时已写出的轨迹保留。
