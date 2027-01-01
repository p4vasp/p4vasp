"""Read-only p4vasp 1.x how-to skill shared by the assistant and offline guide.

Each topic is a heading and an ordered sequence of steps. Keep labels in sync
with the actual controls. No model, window or calculation folder is needed.
"""

import re

TOPICS = {
    'language': (
        'Change the interface language',
        'Open Settings → General from the main menu. Scroll to Appearance.',
        'Under Language choose a language, such as English or 简体中文, then click Save.',
        'Restart p4vasp. The menus will use the new language.'),
    'theme': (
        'Switch to dark or light mode',
        'Open Settings → General → Appearance.',
        'Set Theme to Light, Dark or Follow system.',
        'Click Save. Open windows change immediately.'),
    'icons': (
        'Change accent colors and icons',
        'Open Settings → General → Appearance. Choose an Accent color.',
        'For Icons, choose Modern or Classic (original p4vasp). Click Save.',
        'The sidebar changes immediately. Reopen a page to refresh its toolbar icons.'),
    'open': (
        'Open a structure or calculation',
        'Choose File → Open and select POSCAR, CONTCAR or vasprun.xml. You can also drop a file or folder onto Show.',
        'Click Show to see the structure. Drag with the left mouse button to rotate, the middle button to pan, or scroll to zoom.',
        'In File → Open, sort by name to see folders first. Folders have gold icons and bold names. Files have blue document icons.'),
    'style': (
        'Change the structure style',
        'Open a structure and click Show → Style (the ball-and-stick icon beside the sphere control).',
        'Choose Ball and Stick for bonds, Space Filling for packing or Wireframe for a lighter view. Classic restores the original look.',
        'Polyhedra highlights compatible tetrahedral and octahedral shells. Custom adjusts sphere size, bond width and finish. New views remember the style.'),
    'rotate': (
        'Rotate a structure by a set angle',
        'In Show, click Rotate and choose the X, Y or Z axis.',
        'Set Step (°), initially 15°. Click a curved arrow to rotate one step in that direction.'),
    'background': (
        'Change or reset the structure background',
        'In Show, click the palette to choose a background color. The ball-and-stick icon opens Style.',
        'Click Reset in the color dialog to restore the theme background and cell lines.'),
    'cell': (
        'Show or hide the cell and bonds',
        'In Show, click Hide Cell to hide the outline. Click the same button, now Show Cell, to restore it without moving the camera.',
        'Use the separate Show bonds or Hide bonds button to toggle bonds.'),
    'size': (
        'Resize atoms and cell lines',
        'For the open model, click the sphere button beside Style and adjust Sphere size.',
        'For future views, open Settings → General → Structure display and change Default sphere size.',
        'Adjust Cell line width (px) there and click Save. Line width also updates open views.'),
    'elements': (
        'Change an element’s color or radius',
        'Open Settings → Elements. Click the element in the periodic table.',
        'Edit its color or radius, click Save and restart p4vasp to apply the defaults to structures.'),
    'selection': (
        'Select atoms and inspect coordinates',
        'In Show, hold Shift and drag a box around atoms. Check the selected indices below the model. Numbering starts at 0.',
        'Open Build to inspect the initial structure and its coordinates. Build displays the initial frame even if you were viewing a later step.'),
    'png': (
        'Save a structure image',
        'In Show, rotate and zoom the model. For a white background without the legend, choose Style → Publication.',
        'Choose Style → Save view as PNG to capture the canvas, including any visible selection marks and polyhedra.',
        'For a separate high-resolution render, use the camera button and Export PNG+Script. Its model and material settings are independent.'),
    'dos': (
        'Plot total and local DOS',
        'Open DOSCAR or vasprun.xml and choose Analysis → DOS + bands. In the plot menu, Show → TDOS toggles the total curve.',
        'For Cu d orbitals, open Local DOS+bands control, enter Cu in Atom selection, click Deselect all, then Select d and then Add new line.',
        'Local curves require projected DOS data. If element names are missing, try the matching vasprun.xml.'),
    'dos-range': (
        'Set the DOS energy range and sync analysis',
        'Open DOSCAR or vasprun.xml in Analysis → DOS + bands. Beside the plot icons, enter the X (eV) limits, for example -5 and 2. Use Y (eV) when energy is vertical.',
        'Press Enter or ✓ to apply. Changing the energy range by zooming also updates Emin and Emax on the right. Click ↺ to restore the full grid.',
        'You can edit the right-hand limits independently. Click Analyze DOS to recalculate.'),
    'dos-export': (
        'Export visible DOS as PNG, CSV and a Python script',
        'In Analysis → DOS + bands, choose the curves and energy range. Show → TDOS toggles the total curve.',
        'Click the plot camera, choose a new filename such as dos.png, keep CSV and Python checked and click Export. For CSV alone choose Graph → Export → Visible DOS (.csv).',
        'Keep dos.csv beside dos.py. With Matplotlib installed, run python dos.py --save in that folder to create dos_replot.png. The right-hand Export CSV saves analysis results.'),
    'bands': (
        'View energy bands',
        'Open a vasprun.xml containing the band calculation. Choose Analysis → DOS + bands.',
        'In the plot menu choose Show → Bands. A DOSCAR by itself does not contain the band dispersion.'),
    'potcar': (
        'Set the POTCAR library folder',
        'Open Settings → General. In POTCAR, click Browse… next to Library folder and select your local library.',
        'Check the potential count. Click Save beside the path or press Enter. To restore automatic detection, click Auto and then Save.',
        'Alternatively, run this once in a terminal with your own library path. No POSCAR is required.\np4v pp --library ~/.qrob/potcars',
        'Use a folder containing files such as O/POTCAR. If several versions are listed, repeat with the desired subfolder. This saves the path for the GUI and p4v pp without creating POTCAR. For generation commands, type /help pp in chat.'),
    'pp': (
        'Generate POTCAR from the command line',
        'If needed, save your local library path once in a terminal. Replace the example path with your own.\np4v pp --library ~/.qrob/potcars',
        'List Cu variants (* marks the current choice)\np4v pp --list Cu',
        'Set defaults by exact folder name\np4v pp --default Cu O_h',
        'Compare your defaults with the VASP Wiki\np4v pp --defaults',
        'Restore the Wiki choice for Cu\np4v pp --default Cu_pv',
        'In the calculation folder containing POSCAR, run this to create POTCAR in the same species order. Existing files are protected.\np4v pp',
        'Alternatively, specify the species in POSCAR order, for example Cu then O. Use Cu_pv instead of Cu to request that variant.\np4v pp Cu O',
        'To generate with another library just once, replace PATH below. The saved default stays unchanged.\np4v pp --library PATH --poscar POSCAR'),
    'mace-windows': (
        'Install MACE on Windows',
        'The Windows package needs a separate Python environment for MACE and PyTorch. In MLIP select MACE, expand Model Manager and click Check. If it passes, skip installation.',
        'If Windows Python 3.12 is missing, run this in PowerShell, then restart p4vasp. A WSL installation cannot supply python.exe.\nwinget install -e --id Python.Python.3.12',
        'In MLIP select MACE again and click Install. If the Python 3.12 field is empty, click Browse and select its python.exe. Keep the installation folder outside p4vasp. For CPU use, select CPU only and click Install.',
        'After installation, click Check. If it passes, select your structure and click Start pre-relax. The installer saves the environment automatically.',
        'Only set P4VASP_MACE_PYTHON if you already have a working MACE environment. It must point to that environment’s python.exe. A stale override disables Install. Remove it and restart p4vasp to use the installer.'),
    'mlip-manager': (
        'Model Manager',
        'In MLIP select a model and expand Model Manager. Click Check to detect an installation and check for updates. Use Install when missing, or Update when a supported newer version is available.',
        'Settings → General → MLIP sets the default folder. Install lets you choose a different folder for one installation. Keep MLIPs outside p4vasp to protect them during updates.',
        'Check verifies imports and checks package versions online. Update uses a new environment and keeps the previous installation if checks fail.',
        'DPA and AlphaNet detect unique local files in DPA4, DPA3 and AlphaNet under the MLIP folder. For custom models open MLIP → Advanced, then Browse and Remember files. Forget files clears only the saved paths.',
        'For UMA request access and create a read token. After approval, paste the token into the MLIP token field and click Verify & Save. Hugging Face stores the token on this computer. Never paste it into chat. See /help uma.'),
    'mlip': (
        'Pre-relax a POSCAR with an MLIP',
        'Open POSCAR, then MLIP. Select your structure and model. Check the model’s training domain and license. EMT is for testing.',
        'On Linux or macOS run the matching installer from the checkout with Python 3.12. For CPU only, append --cpu. Windows needs an external model environment.\nbash install/install-mlip.sh chgnet',
        'Click Start pre-relax. Advanced lets you change the frame, task, device, force threshold and step limit. For slabs keep the cell fixed. Selective Dynamics F F F keeps an atom fixed. Save to a new folder… writes a relaxed POSCAR.',
        'In a terminal run one example per calculation folder. Use /help mlip-files for DPA and AlphaNet, /help uma for UMA and /help slurm for clusters.\np4v relax POSCAR --model chgnet',
        'MACE-MP medium is the default. Install with the mace argument.\np4v relax POSCAR --model mace-mp-medium',
        'Orb-v3 conservative OMAT uses the orb installer argument.\np4v relax POSCAR --model orb-v3',
        'SevenNet 7net-0 uses sevennet.\np4v relax POSCAR --model sevennet',
        'MatterSim 1M uses mattersim.\np4v relax POSCAR --model mattersim',
        'Install MatRIS 10M OAM with matris. Git is optional.\np4v relax POSCAR --model matris',
        'For playback and convergence checks see /help mlip-control. Confirm the final structure with VASP.'),
    'mlip-files': (
        'DPA and AlphaNet checkpoints',
        'For default DPA-3, AlphaNet or CPU DPA-4, click Start pre-relax. For custom files use MLIP → Advanced. Only load trusted files. Install deepmd for both DPA models or alphanet for AlphaNet. Replace example paths with your files.\nbash install/install-mlip.sh deepmd',
        'Choose DPA-3 and click Start pre-relax for automatic Omat24 setup (42 MB). Use Advanced for another branch. The CLI needs the frozen .pth path.\np4v relax POSCAR --model dpa-3 --checkpoint solid3.pth',
        'For surfaces and adsorbates choose DPA-4 on CPU and click Start pre-relax. Confirm Install if prompted. OC20M is prepared automatically. Allow 40+ minutes and install C++ build tools. Other branches need a .pt2 frozen for the target device and runtime. See doc/mlip-relax-zh.md for freezing commands.\np4v relax POSCAR --model dpa-4 --checkpoint solid4.pt2',
        'For bulk materials choose AlphaNet, open a structure and click Start pre-relax. Confirm Install if prompted. OMA setup is automatic. Manual models need one trusted .ckpt or .pt and matching JSON. No compilation is needed.\np4v relax POSCAR --model alphanet --checkpoint model.ckpt --config model.json'),
    'uma': (
        'UMA license, login and first run',
        'Sign in to Hugging Face in a browser. Review the FAIR Chemistry license and sharing terms. If you agree, complete the form accurately, check it before submission and wait for access.\nhttps://huggingface.co/facebook/UMA',
        'With the approved account, create a read token that can access facebook/UMA. Keep it out of chat, scripts and logs.\nhttps://huggingface.co/settings/tokens',
        'Install FAIR Chemistry from the p4vasp checkout on the machine that downloads the weights.\nbash install/install-mlip.sh fairchem',
        'Paste the token only at the private terminal prompt. On Windows use hf auth login inside the external FAIR Chemistry environment.\n.venv-fairchem/bin/hf auth login',
        'Check the account. For 401 or 403 errors also verify model approval and token permissions.\n.venv-fairchem/bin/hf auth whoami',
        'Test a bulk POSCAR while online. This single point caches the weights without moving atoms.\np4v relax POSCAR --model uma-s-1p1 --task omat --single',
        'In MLIP select UMA s-1p1 and set Task. Use omat for bulk, oc20 for surfaces with adsorbates, omol for molecules, odac for MOFs or omc for molecular crystals.\np4v relax POSCAR --model uma-s-1p1 --task omat',
        'For a surface with adsorbates keep the cell fixed.\np4v relax POSCAR --model uma-s-1p1 --task oc20'),
    'mlip-control': (
        'Replay MLIP results in Control',
        'Keep relax_p4v.traj and relax_p4v.json together. The trajectory can play alone. JSON needs its neighboring trajectory. Desktop exports use relax_mlip.traj and relax_mlip.json.\np4v relax_p4v.traj',
        'Open either file. In Control → Structure step choose MLIP trajectory. Step or play, then hover over the selector for the model, steps, convergence, final energy and maximum force.\np4v relax_p4v.json',
        'Check result.converged in the JSON and inspect the structure before copying CONTCAR_p4v to POSCAR in a new VASP directory. MLIP energies are separate from DFT results.'),
    'slurm': (
        'Run MLIP jobs on Slurm',
        'On a shared filesystem install the required models once from the checkout. This example uses Python 3.12. Use --models all for all backends.\nPYTHON=python3.12 bash install/install_cluster.sh --models chgnet,orb-v3',
        'Set the checkout path and adjust the account, partition and resources in bin/relax.slurm. Cache weights online before using offline nodes.\nexport P4VASP_ROOT="$PWD"',
        'Submit from a new folder containing POSCAR. Set model to another installed model as needed. UMA also requires TASK, DPA requires CHECKPOINT and AlphaNet requires CHECKPOINT and CONFIG.\nsbatch --export=ALL,model=chgnet "$P4VASP_ROOT/bin/relax.slurm"'),
    'assistant': (
        'Use AI chat or copy a summary',
        'Open AI chat → AI assistant. Choose a model and configure it in Settings… on that page. Use the main Settings menu for interface language and theme.',
        'Enable Use the AI assistant, enter a question and press Enter. Cloud services receive your question and the file content the assistant reads.',
        'For a local summary instead, open Copy summary, click Refresh and then Copy. The p4vasp guide also works with AI turned off.'),
    'updates': (
        'Check the version and update Windows',
        'Open About → About p4vasp to see the installed version.',
        'For the Windows package choose About → Check for updates… and follow the prompts.',
        'If GitHub is unavailable, the Baidu download link and extraction code are in About p4vasp. Check the version before downloading.'),
}


def instructions(topic, translate=str):
    title, *steps = TOPICS[topic]
    result = [translate(title)]
    for number, step in enumerate(steps, 1):
        # Keep shell commands on separate, untranslated lines for copying.
        text, _, command = step.partition('\n')
        result.append(f'{number}. {translate(text)}')
        if command:
            result.append(command)
    return '\n'.join(result)


# Keep direct replies narrow when a model is enabled. Scientific questions
# and action requests still belong to the provider and its confirmation flow.
_TERMS = {
    'language': r'\blanguages?\b|\b(?:switch|change|set).*\b(?:chinese|english)\b|语言|語言|中文|英文',
    'theme': r'\bthemes?\b|\b(?:dark|light) (?:mode|theme)\b|主题|主題|深色|浅色|淺色|暗色|夜间|夜間',
    'icons': r'\b(?:icons?|accent colou?r)\b|图标|圖示|强调色|強調色',
    'rotate': r'\b(?:rotate|rotation|rotating)\b|旋转|旋轉',
    'background': r'\bbackground\b|背景',
    'cell': r'\b(?:hide|show|toggle|display).*\b(?:cell|bonds?)\b|(?:显示|顯示|隐藏|隱藏|切换|切換).*(?:晶胞|化学键|化學鍵)',
    'png': r'\b(?:png|screenshot)\b|\b(?:export|save).*\b(?:image|picture)\b|截图|截圖|导出图片|匯出圖片',
    'style': r'\b(?:style|polyhedra|wireframe|ball.and.stick|space.filling)\b|样式|樣式|球棍|多面体|多面體|线框|線框',
    'size': r'\b(?:sphere|atom) size\b|\bcell line width\b|球大小|原子大小|晶胞线宽|晶胞線寬',
    'elements': r'\b(?:element|atom).*\b(?:colou?r|radius)\b|元素颜色|元素顏色|原子颜色|原子顏色|元素半径|元素半徑',
    'selection': r'\bselect.*\batoms?\b|\bcoordinates\b|选择原子|選擇原子|选中原子|選中原子|坐标|座標',
    'bands': r'\b(?:bands|band structure)\b|能带|能帶',
    'assistant': r'\b(?:ai chat|ai assistant|copy summary)\b|AI\s*(?:助手|对话|對話)|复制摘要|複製摘要',
    'updates': r'\b(?:update|version)\b|版本|软件更新|軟體更新',
    'open': r'\b(?:open|load|zoom|pan|folders?)\b|打开文件|開啟檔案|文件夹|資料夾|缩放|縮放',
}


def direct_topics(question, *, offline=False):
    """Match requests for instructions, without treating commands as questions."""
    text = ' '.join(question.casefold().split()).strip(' ?？.!。')
    explicit = text.startswith('/help ')
    if explicit:
        text = text[6:].strip()
    if text in ('/help', 'help', '帮助', '幫助'):
        return ['help']
    if text.replace(' ', '') in ('howtousep4vasp', 'howdoiusep4vasp', 'howcaniusep4vasp',
                                 '怎么用p4vasp', '怎麼用p4vasp', '如何使用p4vasp'):
        return ['open', 'style']
    if explicit and text in ('models', 'manager', 'model manager'):
        return ['mlip-manager']
    if text in ('uma license', 'uma licence', 'uma login', 'uma 401', 'uma 403', 'uma授权', 'uma授權'):
        return ['uma']
    if text in TOPICS and (offline or explicit):
        return [text]
    # A pasted Windows launcher error is also a direct request for setup help.
    if text == 'p4vasp_mace_python' or 'set p4vasp_mace_python to its python.exe' in text:
        return ['mace-windows']
    if not (offline or explicit):
        if not re.search(r'^(?:please |can you (?:tell|show) me )?(?:how (?:do i|can i|to|do we|can we)|where (?:is|can i|do i))\b|^(?:what|which) (?:terminal |shell |cli )?command\b|如何|怎么|怎麼|怎样|怎樣|在哪|什么命令|什麼指令', text):
            return []
        # Leave scientific questions and mixed calculation requests to the model.
        if re.search(r'\b(?:calculate|compute|analy[sz]e|converge|integrate|incar|kpoints|band gap|fermi)\b|计算(?!目录)|計算(?!目錄)|收敛|收斂|费米|費米|积分|積分', text):
            return []

    if ('slurm' not in text and re.search(r'(?a:\bmace\b)', text)
            and re.search(r'windows|win(?:10|11|32|64)|powershell|python\.exe', text)
            and re.search(r'install|setup|set up|configure|安装|安裝|配置|設定', text)):
        return ['mace-windows']
    if re.search(r'model manager|模型管理|(?:install|安装|安裝|配置).*(?:mlip|chgnet|mace|orb-v3|sevennet|mattersim|matris|alphanet|dpa|机器学习势|機器學習勢)', text) and 'slurm' not in text:
        return ['mlip-manager']
    if re.search(r'relax_(?:p4v|mlip)\.(?:json|traj)|contcar_p4v|(?:mlip|预优化|預優化).*(?:play|trajectory|回放|轨迹|軌跡)', text):
        return ['mlip-control']
    if re.search(r'(?a:\b(?:slurm|sbatch)\b).*(?:relax|mlip|job|提交|预优化)|(?:mlip|relax|submit|预优化|提交).*(?:slurm|sbatch)|(?:集群|叢集).*(?:mlip|预优化|預最佳化)', text):
        return ['slurm']
    if re.search(r'(?a:\b(?:uma|fairchem)\b)|facebook/uma|hugging ?face.*uma', text):
        return ['uma']
    if re.search(r'(?a:\b(?:dpa[ -]?[34]|deepmd|alphanet)\b)', text):
        return ['mlip-files']
    if re.search(r'(?a:\b(?:mlips?|p4v relax|pre[ -]?relax(?:ation)?|chgnet|mace|orb[ -]?v3|sevennet|mattersim|matris)\b)|预优化|預優化|預最佳化|机器学习势|機器學習勢|(?:ai models?|ai模型).*(?:poscar|结构|結構)|(?:poscar|结构|結構).*ai models?', text):
        return ['mlip']

    # ASCII boundaries allow terms next to Chinese text, e.g. 如何生成POTCAR.
    if re.search(r'(?a:\bpotcars?\b|\bp4v\s+(?:pp|potcar)\b)|赝势库|贗勢庫', text):
        setup = re.search(r'library|folder|path|directory|repository|库|庫|路径|路徑', text)
        generate = re.search(r'generate|create|assemble|write|make|生成|产生|產生|创建|建立', text)
        if re.search(r'--list|defaults?|默认|預設', text) and not setup:
            return ['pp']
        if setup and not generate:
            return ['potcar']
        if generate or re.search(r'p4v (?:pp|potcar)|command|命令|指令', text) or offline or explicit:
            return ['pp']

    dos = re.search(r'(?a:\b(?:[ptl]?dos|doscar|density of states)\b)|态密度|態密度', text)
    if dos:
        if not (offline or explicit) and re.search(r'分析(?!面板|范围|範圍|区|區)', text):
            return []
        export = re.search(r'export|save|csv|python|png|script|导出|匯出|脚本|指令碼', text)
        limits = re.search(r'range|limits?|zoom|[xy][ -]?axis|emin|emax|sync|范围|範圍|缩放|縮放|同步|上下限|横轴|橫軸', text)
        if export or limits:
            return (['dos-export'] if export else []) + (['dos-range'] if limits else [])

    if not (offline or explicit) and re.search(r'\b(?:write|generate)\b|计算|計算|分析|生成', text):
        return []
    if dos:
        return ['dos']
    hits = [key for key, pattern in _TERMS.items() if re.search(pattern, text, re.I)]
    if len(hits) > 1 and 'open' in hits:
        hits.remove('open')
    return hits[:2]


def direct_reply(question, *, offline=False):
    """Return local steps in the question's language, or None for a model turn."""
    from p4vasp import i18n
    topics = direct_topics(question, offline=offline)
    if not topics:
        return None
    translate = i18n.tr if question.strip().casefold().startswith('/help') else str
    if re.search('[一-鿿]', question) and not re.search('[ぁ-ヿ]', question):
        code = 'zh_TW' if i18n.language() == 'zh_TW' or re.search('[語體麼題顯變設匯圖檔圍贗庫徑產轉權優軌證]', question) else 'zh_CN'
        if code == i18n.language():
            translate = i18n.tr
        else:
            import json
            try:
                strings = json.loads(i18n.catalog_path(code).read_text(encoding='utf-8'))['strings']
            except (OSError, ValueError, KeyError):
                strings = {}
            translate = lambda text: strings.get(text, text)
    if topics == ['help']:
        return '\n'.join(f'/help {key} — {translate(steps[0])}' for key, steps in TOPICS.items())
    return '\n\n'.join(instructions(topic, translate) for topic in topics)
