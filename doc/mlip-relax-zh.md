# 机器学习力场预优化 / Machine-learned force fields（p4v relax）

集群安装和提交脚本见 [Slurm 指南](cluster.md)。

`p4v relax` 用机器学习力场在本机快速优化结构，得到 VASP 的初始结构。无图形界面，可加 `--json` 供脚本和 AI 助手使用。

> 力场能量不是 VASP 能量：只用优化后的结构，不要把力场能量与 VASP 能量混在同一张能量图里。最终结果仍以 VASP 为准。

## 1. 安装（可选）

### 在应用内管理模型

1. 在 **MLIP** 选择模型，展开 **Model Manager（模型管理器）**。EMT 使用 ASE 测试势，无需管理器。点击 **Check** 可测试环境能否导入所需模块，并查看版本和 CUDA 可用性。该检查不会下载权重。
2. **安装新环境**。选择未安装的模型，点击旁边的 **Install**。默认在与 p4vasp 同级的 `p4vasp_mlips/environments` 中创建环境。弹窗中可单独修改本次安装路径。要修改全局默认路径，请在 **设置 → 常规 → MLIP** 中选择目录并保存。点击 **Auto** 后保存可恢复默认。请使用 p4vasp 目录以外的可写位置，避免更新时被删除。保留独立安装的基础 Python。选择可信的 Python 3.12 可执行文件，需要 venv 和 pip。Windows 可选择独立安装的 64 位 Python 3.12 的 `python.exe`。默认选择 CPU only。取消勾选使用上游默认软件包，CUDA 还取决于显卡、驱动和所选软件包。点击 **Install**，下载和检查在后台执行，可取消。需要网络和数 GB 空间，MatRIS 还需要 Git。具体模型在 Windows 上是否可用取决于上游提供的软件包。
   安装器会检测 Python 3.12、venv/ensurepip 及基础解释器位置，并查找常见或已登记的 Conda 环境。科学环境可能使用其他 Python 版本，不能直接用来安装模型；找不到兼容解释器时留空，请手动选择。
3. **使用已安装环境**。尚未检测到环境时，选择对应环境的 `bin/python` 或 `Scripts/python.exe`，点击 **Use existing**。验证通过才会切换。只有安装包与模块通过检查后才会启用新安装。首次预优化可能还需要下载权重。检测到环境或安装／连接成功后，自动隐藏 Install、Use existing 及安装输入区域，保留路径、Check、Reset 和所需的模型文件／UMA 控件。Reset 清除保存路径；若无其他自动检测环境，安装控件会重新出现。
4. 对 DPA 和 AlphaNet，在上方选择可信文件后点击 **Remember files** 保存路径。DPA-3 与 DPA-4 共用 deepmd 环境，分别保存权重路径。**Forget files** 只清除路径。命令行仍须显式指定权重。
5. 对 UMA，在管理器中点击 **Request UMA access**，核对许可与表单后提交。获批后点击 **Create read token**，用同一账号创建可访问 facebook/UMA 的只读令牌。在管理器的密码框中输入令牌，点击 **Sign in**，随后点击 **Check access**。已有登录可直接检查。Hugging Face 会缓存登录凭证，p4vasp 配置只保存文件路径。请勿在共享账号中保存个人令牌。
6. 本机 GUI 和 `p4v relax` 优先使用显式设置的 `P4VASP_<后端>_PYTHON`，其次使用 `~/.p4vasp/mlip.json` 保存的环境，最后查找源码目录的 `.venv-<后端>`。设置环境变量时管理器会显示变量名称，请取消该变量后重启以更换环境。**Reset** 取消保存的解释器路径。更改默认目录不会移动或删除已安装的环境。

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
| `matris` | `matris` | [MatRIS](https://github.com/HPC-AI-Team/MatRIS) matris_10m_oam，efsm，torch 模式，安装需要 Git |
| `dpa-3` | `deepmd` | [DPA-3.3-1M](https://huggingface.co/deepmodelingcommunity/DPA-3.3-1M) 选定分支后冻结的 .pth |
| `dpa-4` | `deepmd` | [DPA4-Beta](https://huggingface.co/deepmodelingcommunity/DPA4-Beta) 在目标设备上冻结的 .pt2 |
| `alphanet` | `alphanet` | [AlphaNet](https://github.com/zmyybc/AlphaNet/tree/jax_and_zbl/pretrained/MATPES) 的 .ckpt 或 .pt 及配套 JSON，需有匹配 PyTorch 的 torch-scatter 安装包 |

下面用两个不同的材料分支演示冻结步骤。先下载对应模型卡中的权重。分支名区分大小写，需按物理体系和训练数据选择。DPA-4 需本机编译工具链，设备或 PyTorch 版本改变后需重新冻结。以下为 CPU 示例，GPU 用户应使用与冻结时相同的设备。每次运行使用独立的计算目录，或指定不同的输出名。

```bash
DEVICE=cpu .venv-deepmd/bin/dp --pt freeze -c DPA-3.3-1M.pt -o solid3.pth --model-branch Omat24
DEVICE=cpu .venv-deepmd/bin/dp --pt freeze -c DPA4-Beta.pt -o solid4 --model-branch MPTrj
p4v relax POSCAR --model dpa-3 --checkpoint solid3.pth --device cpu -o POSCAR_dpa3
p4v relax POSCAR --model dpa-4 --checkpoint solid4.pt2 --device cpu -o POSCAR_dpa4
p4v relax POSCAR --model alphanet --checkpoint r2scan_1021.ckpt --config matpes.json -o POSCAR_alpha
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
