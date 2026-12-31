"""Top-menu Tips: how to use p4vasp, shown in the main window.

Mouse and keyboard in the structure views, the main buttons, and the p4v
command-line tools and scripts.  The text is kept here as data (SECTIONS),
so a test can check it against the code; commands have a Copy button.
"""
from p4vasp.gtk3 import Gtk, Gdk
from p4vasp.ai.guide import TOPICS
from p4vasp.gtk3.community import WEBSITES
from p4vasp.i18n import tr
from gi.repository import Pango

GETTING_STARTED_INTRO = (
    "Open a VASP folder or file with File › Load system, or drop it on Show or the main window. "
    "The left buttons then work on the current system, shown at the top."
)
GETTING_STARTED_SETTINGS = (
    "Settings › General: POTCAR library, default sphere size, theme and accent color.  "
    "Settings › Elements: element colors, radii and POTCAR defaults."
)

# (title, kind, rows): keys, overview and commands use two columns.
# Text sections contain standalone paragraphs.
SECTIONS = [
    ("Website", "links", WEBSITES),
    ("Getting started", "overview", [
        ("Show", "3D structure."),
        ("Control", "View, repeats, sphere size, XDATCAR playback."),
        ("Build", "Edit atoms, lattice and selective dynamics."),
        ("INCAR", "Make an INCAR."),
        ("Analysis", "DOS, convergence, vibrations, STM and the other tools."),
        ("Models", "Build bulk, surfaces, molecules, adsorption and NEB images."),
        ("MLIP", "Pre-relax structures with machine-learned force fields."),
        ("VASP", "Run a local VASP calculation with prepared input files."),
        ("AI chat", "A summary to paste into a chat."),
    ]),
    ("Mouse in the structure view", "keys", [
        ("Left drag", "Rotate"),
        ("Ctrl + left drag", "Move the selected atoms (Show, Build); spin the view when nothing is selected"),
        ("Middle drag", "Pan"),
        ("Right drag  /  scroll wheel", "Zoom"),
        ("Shift + left drag", "Select or deselect the atoms in a box"),
        ("Drop files or folders on the window", "Open them (POSCAR, CONTCAR, vasprun.xml, OUTCAR, DOSCAR, XDATCAR, ...)"),
    ]),
    ("Keyboard in the structure view", "keys", [
        ("Space", "Select or deselect the atom under the pointer"),
        ("Esc", "Clear the selection; cancel a box or a drag"),
        ("Delete", "Remove the selected atoms (Show, Build)"),
        ("← → ↑ ↓", "Move the selected atoms in the screen plane (Show, Build)"),
        ("Shift + ← → ↑ ↓", "Rotate the selected atoms about their center of mass (Show, Build)"),
        ("× on an atom", "The atom has at least one fixed coordinate (selective dynamics F)"),
    ]),
    ("Plots (DOS, convergence, ...)", "keys", [
        ("Toolbar above the plot", "Fit all, fit x or y, zoom to a box, move, pick a point, save an image"),
        ("Analysis › Local DOS+bands control", "Choose atoms, orbitals and spin for the local DOS"),
    ]),
    ("Open files from the terminal", "commands", [
        ("p4v", "Open the main window (reads vasprun.xml or DOSCAR in the current folder if present)"),
        ("p4v POSCAR", "Open a structure (also CONTCAR, *.vasp, and *.xyz, *.cif through ASE)"),
        ("p4v vasprun.xml", "Open a calculation: structure, energies, DOS, bands"),
        ("p4v XDATCAR", "Open a trajectory; play it with Control"),
        ("p4v OUTCAR", "Open a frequency calculation; then Analysis › Vibrations"),
        ("p4v --version", "Print the p4vasp version"),
    ]),
    ("Command-line tools (no window)", "commands", [
        ("p4v tools", "List all tools; add --help to any of them"),
        ("p4v energy", "Energy / force table of every calculation below this folder (--csv e.csv)"),
        ("p4v structure .", "Last ionic step as POSCAR_final (--step initial, --step 10, --xyz)"),
        ("p4v minforce .", "Ionic step with the lowest maximal force as POSCAR_minforce"),
        ("p4v extract .", "Rebuild POSCAR, INCAR and KPOINTS from vasprun.xml"),
        ("p4v supercell CONTCAR 2 2 1", "Repeat a structure, keeping species blocks and F flags"),
        ("p4v unselect CONTCAR", "Remove selective dynamics"),
        ("p4v sortz CONTCAR", "Sort atoms by z within each element"),
        ("p4v pp --help", "Show POTCAR options. See the p4v pp examples below"),
        ("p4v DOSCAR 1-4 d both -6 0 out.csv", "d-band analysis without the window (p4v --dos-analysis --help)"),
        ("p4v bulk Cu fcc cubic --a 3.615 -o POSCAR", "Build a bulk cell (p4v bulk --help)"),
        ("p4v relax --help", "Show pre-relax models and checkpoint options"),
        ("p4v relax POSCAR", "Pre-relax with a machine-learned force field (MACE; --model, --task)"),
        ("p4v POSCAR -o top.png --view top", "Save a picture of the structure without opening the window"),
        ("p4v energy . --json", "Any tool with --json prints one JSON object for scripts and AI agents"),
        ("p4v.exe energy", "Windows exe: the command is p4v.exe (plain p4v in cmd when the p4vasp folder is on PATH)"),
    ]),
    ("MLIP · AI pre-relax", "guide", ["mlip-manager", "mlip", "mlip-files", "uma", "mlip-control", "slurm"]),
    ("p4v pp — POTCAR commands", "commands", [
        ("p4v pp --library ~/.qrob/potcars", "Save your library path for the desktop and CLI"),
        ("p4v pp --list Cu", "List Cu variants (* marks the current choice)"),
        ("p4v pp --default Cu", "Use plain Cu by default in this library"),
        ("p4v pp --default Cu O_h", "Set defaults by exact folder name"),
        ("p4v pp --defaults", "Compare your defaults with the VASP Wiki"),
        ("p4v pp --defaults --json", "Print saved choices and Wiki recommendations as JSON"),
        ("p4v pp --default Cu_pv", "Restore the Wiki choice for Cu"),
        ("p4v pp", "Write POTCAR in POSCAR order without overwriting an existing file"),
        ("p4v pp Cu O H", "Write POTCAR (without names: from POSCAR and your saved defaults)"),
        ("p4v pp Cu_pv O", "Use Cu_pv followed by the default O potential for this run"),
        ("p4v pp Cu=Cu O", "Use plain Cu once without changing the saved default"),
        ("p4v pp --library PATH --poscar POSCAR", "Use another library once"),
        ("p4v pp -o POTCAR.test", "Write to POTCAR.test and keep the original POTCAR"),
        ("p4v pp -o POTCAR.test --force", "Replace POTCAR.test if it exists. Check the filename first"),
        ("python3 bin/pp.py --help", "Show all options from a source checkout"),
        ("pp.py --list Cu", "List Cu variants with the p4vasp cluster launcher on PATH"),
    ]),
    ("Scripts in the p4vasp folder", "commands", [
        ("bin/p4v.sh", "Launcher used by the p4v command on macOS and Linux"),
        ("bin/p4v-windows.cmd", "Launcher on Windows"),
        ("bin/vasp_tools.py", "The p4v tools commands (energy, structure, ...), run with the science Python"),
        ("bin/mlip_relax.py", "The p4v relax command, run with the force-field environment"),
        ("install/install.sh", "Install or update p4vasp (see install/install.md)"),
    ]),
    ("More", "text", [
        "doc/usage_commands.md: all commands with examples.  doc/interface-guide-zh.md: the full interface guide.  "
        "About › About p4vasp: version and credits.  Website: https://p4vasp.github.io  Source: https://github.com/p4vasp/p4vasp",
    ]),
]


def copy_text(text):
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text(text, -1); clipboard.store()


class HelpPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_border_width(12)
        title = Gtk.Label(xalign=0); title.set_markup('<b>How to use p4vasp</b>')
        self.pack_start(title, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        body.set_margin_end(12)
        def add_paragraph(paragraph):
            text = Gtk.Label(label=paragraph, xalign=0)
            text.set_line_wrap(True)
            text.set_selectable(True)
            body.pack_start(text, False, False, 2)

        self.copy_buttons = {}
        self.guide_sections = {}

        def copy_button(text):
            button = Gtk.Button(label='Copy')
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_tooltip_text('Copy this command')
            button.connect('clicked', lambda _b: copy_text(text))
            self.copy_buttons[text] = button
            return button

        for heading, kind, rows in SECTIONS:
            label = Gtk.Label(xalign=0); label.set_markup('<b>%s</b>' % heading)
            label.get_style_context().add_class('analysis-heading')
            body.pack_start(label, False, False, 0)
            if kind == 'links':
                self.website_links = []
                websites = Gtk.Grid(column_spacing=6)
                compact = Gtk.CssProvider()
                compact.load_from_data(b'button { min-height: 0; padding: 1px 4px; margin: 0; }')
                for i, (url, text) in enumerate(rows):
                    link = Gtk.LinkButton.new_with_label(url, text)
                    link.set_halign(Gtk.Align.START)
                    link.set_hexpand(True)
                    self.website_links.append(link)
                    copy = copy_button(url)
                    copy.set_tooltip_text(url)
                    for column, widget in enumerate((link, copy)):
                        widget.get_style_context().add_provider(compact, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
                        websites.attach(widget, column, i, 1, 1)
                body.pack_start(websites, False, False, 0)
                continue
            if kind == 'guide':
                for topic in rows:
                    title, *steps = TOPICS[topic]
                    section = Gtk.Expander(label=f'{tr(title)}   /help {topic}')
                    self.guide_sections[topic] = section
                    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                    content.set_margin_start(18)
                    for number, step in enumerate(steps, 1):
                        text, _, command = step.partition('\n')
                        label = Gtk.Label(label=f'{number}. {tr(text)}', xalign=0)
                        label.set_line_wrap(True)
                        label.set_selectable(True)
                        content.pack_start(label, False, False, 2)
                        if command:
                            row = Gtk.Box(spacing=6)
                            code = Gtk.Label(label=command, xalign=0, selectable=True)
                            code.set_line_wrap(True)
                            code.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                            code.get_style_context().add_class('monospace')
                            row.pack_start(code, True, True, 0)
                            row.pack_end(copy_button(command), False, False, 0)
                            content.pack_start(row, False, False, 0)
                    section.add(content)
                    body.pack_start(section, False, False, 2)
                continue
            if kind == 'text':
                for paragraph in rows:
                    add_paragraph(paragraph)
                continue
            if kind == 'overview':
                add_paragraph(GETTING_STARTED_INTRO)
            grid = Gtk.Grid(column_spacing=16, row_spacing=4)
            grid.get_style_context().add_class('help-table')
            if kind == 'overview':
                self.getting_started_grid = grid
            for row, (left, right) in enumerate(rows):
                key = Gtk.Label(xalign=0); key.set_selectable(True)
                if kind == 'commands':
                    key.set_markup('<tt>%s</tt>' % left.replace('&', '&amp;').replace('<', '&lt;'))
                    grid.attach(copy_button(left), 2, row, 1, 1)
                else:
                    key.set_markup('<b>%s</b>' % left.replace('&', '&amp;'))
                if kind != 'overview':
                    key.set_size_request(300, -1)
                what = Gtk.Label(label=right, xalign=0); what.set_line_wrap(True); what.set_hexpand(True)
                if kind != 'overview':
                    what.get_style_context().add_class('dim-label')
                grid.attach(key, 0, row, 1, 1); grid.attach(what, 1, row, 1, 1)
            body.pack_start(grid, False, False, 2)
            if kind == 'overview':
                add_paragraph(GETTING_STARTED_SETTINGS)
        scroll.add(body)
        self.pack_start(scroll, True, True, 0)
