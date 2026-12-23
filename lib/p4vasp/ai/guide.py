"""Read-only p4vasp 1.x how-to skill shared by the assistant and offline guide.

Each topic is a heading and an ordered sequence of steps. Keep labels in sync
with the actual controls. No model, window or calculation folder is needed.
"""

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
        'Open a structure and click Show → Style beside the sphere control.',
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
