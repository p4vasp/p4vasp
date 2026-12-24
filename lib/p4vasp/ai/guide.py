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
        'Click Show to see the structure. Drag with the left mouse button to rotate, the middle button to pan, or scroll to zoom.'),
    'style': (
        'Change the structure style',
        'Open a structure and click Show → Style (the ball-and-stick icon beside the sphere control).',
        'Choose Ball and Stick for bonds, Space Filling for packing or Wireframe for a lighter view. Classic restores the original look.',
        'Polyhedra highlights compatible tetrahedral and octahedral shells. Custom adjusts sphere size, bond width and finish. New views remember the style.'),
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
    'bands': (
        'View energy bands',
        'Open a vasprun.xml containing the band calculation. Choose Analysis → DOS + bands.',
        'In the plot menu choose Show → Bands. A DOSCAR by itself does not contain the band dispersion.'),
    'potcar': (
        'Set the POTCAR library folder',
        'Open Settings → General. In POTCAR, click Browse… next to Library folder and select your local library.',
        'Check the detected library and potential count. Click Save. Auto restores automatic detection under database/.'),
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
    return '\n'.join([translate(title)] + [
        f'{number}. {translate(step)}' for number, step in enumerate(steps, 1)])


# Keep direct replies narrow when a model is enabled. Scientific questions
# and action requests still belong to the provider and its confirmation flow.
_TERMS = {
    'language': r'\blanguages?\b|\b(?:switch|change|set).*\b(?:chinese|english)\b|语言|語言|中文|英文',
    'theme': r'\bthemes?\b|\b(?:dark|light) (?:mode|theme)\b|主题|主題|深色|浅色|淺色|暗色|夜间|夜間',
    'icons': r'\b(?:icons?|accent colou?r)\b|图标|圖示|强调色|強調色',
    'png': r'\b(?:png|screenshot)\b|\b(?:export|save).*\b(?:image|picture)\b|截图|截圖|导出图片|匯出圖片',
    'style': r'\b(?:style|polyhedra|wireframe|ball.and.stick|space.filling)\b|样式|樣式|球棍|多面体|多面體|线框|線框',
    'size': r'\b(?:sphere|atom) size\b|\bcell line width\b|球大小|原子大小|晶胞线宽|晶胞線寬',
    'elements': r'\b(?:element|atom).*\b(?:colou?r|radius)\b|元素颜色|元素顏色|原子颜色|原子顏色|元素半径|元素半徑',
    'selection': r'\bselect.*\batoms?\b|\bcoordinates\b|选择原子|選擇原子|选中原子|選中原子|坐标|座標',
    'dos': r'\b(?:[ptl]?dos|density of states)\b|态密度|態密度',
    'bands': r'\b(?:bands|band structure)\b|能带|能帶',
    'potcar': r'\bpotcar\b.*(?:library|folder|path|directory|库|庫|路径|路徑)|赝势库|贗勢庫',
    'assistant': r'\b(?:ai chat|ai assistant|copy summary)\b|AI\s*(?:助手|对话|對話)|复制摘要|複製摘要',
    'updates': r'\b(?:update|version)\b|版本|软件更新|軟體更新',
    'open': r'\b(?:open|load|rotate|zoom|pan)\b|打开文件|開啟檔案|旋转|旋轉|缩放|縮放',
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
    if not (offline or explicit):
        if not re.search(r'^(?:please |can you (?:tell|show) me )?(?:how (?:do i|can i|to|do we)|where (?:is|can i|do i))\b|如何|怎么|怎麼|在哪', text):
            return []
        # Avoid intercepting analysis, file edits and requests about VASP itself.
        if re.search(r'\b(?:calculate|compute|analy[sz]e|converge|integrate|incar|kpoints|band gap|fermi|write|generate)\b|计算|計算|分析|生成|收敛|收斂|费米|費米', text):
            return []
    if text in TOPICS:
        return [text]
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
    translate = str
    if re.search('[一-鿿]', question) and not re.search('[ぁ-ヿ]', question):
        code = 'zh_TW' if i18n.language() == 'zh_TW' or re.search('[語體麼題顯變設]', question) else 'zh_CN'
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
