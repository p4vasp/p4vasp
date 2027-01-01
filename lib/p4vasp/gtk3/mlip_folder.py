"""Shared MLIP directory controls for General and the per-install dialog."""
from pathlib import Path
import sys

from p4vasp import mlip_manager as manager
from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.file_dialogs import FolderDialog, CompactFileDialog, entry, error_label, fit_dialog
from p4vasp.i18n import tr

WARNING = 'Keep MLIPs outside the p4vasp folder so updates do not delete them.'


def browse_folder(parent, field):
    try:
        start = Path(field.get_text().strip()).expanduser()
        if not start.is_absolute():
            start = manager.default_root()
        # The proposed folder may not exist until the first installation.
        start = next((p for p in (start, *start.parents) if p.is_dir()), Path.home())
    except (OSError, ValueError, RuntimeError):
        start = Path.home()
    chooser = FolderDialog(parent, start)
    chooser.dialog.set_title(tr('MLIP installation folder'))
    selected = chooser.run()
    if selected:
        field.set_text(str(selected))


class InstallForm(Gtk.Box):
    def __init__(self, parent, model, python, cpu):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.set_border_width(14)
        self.parent_window = parent
        self.add(Gtk.Label(label=model, xalign=0))
        self.advanced = Gtk.Expander(label=tr('Advanced'))
        self.options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.advanced.add(self.options)
        self.folder = self.path_row('MLIP installation folder', str(manager.install_root()),
                                    lambda *_: browse_folder(parent, self.folder))
        self.warning = error_label()
        self.warning.set_text(tr(WARNING) + ' ' + tr('This choice applies only to this installation.'))
        self.options.add(self.warning)
        self.python = self.path_row('Python 3.12', python, self.browse_python)
        if sys.platform == 'win32' and not python:
            hint = error_label()
            hint.set_text(tr('No x64 Python 3.12 detected. Browse or run this in PowerShell and restart p4vasp.'))
            self.options.add(hint)
            self.command = entry('winget install -e --id Python.Python.3.12 --architecture x64')
            self.command.set_editable(False)
            self.options.add(self.command)
        self.cpu = Gtk.CheckButton(label='CPU only')
        self.cpu.set_active(cpu)
        self.options.add(self.cpu)
        self.prepare = None
        self.auto_prepare = None
        if model in ('dpa-3', 'dpa-4', 'alphanet'):
            from p4vasp.mlip_launcher import backend_of, find_python
            files = manager.discover_files(model, find_python(backend_of(model)))
            hint = error_label()
            if model == 'dpa-3':
                self.auto_prepare = not files
                hint.set_text(tr('Includes DPA-3 Omat24 for general materials (42 MB).') if self.auto_prepare
                              else tr('Your existing DPA-3 model will be kept.'))
            elif model == 'alphanet':
                self.auto_prepare = not files
                hint.set_text(tr('Includes AlphaNet OMA for bulk materials (19 MB).') if self.auto_prepare
                              else tr('Your existing AlphaNet model will be kept.'))
            else:
                self.prepare = Gtk.CheckButton(label=tr('Prepare OC20M for CPU (surfaces and adsorbates)'))
                self.prepare.set_active(cpu and not files)
                self.cpu.connect('toggled', lambda w: self.prepare.set_active(w.get_active() and not files))
                hint.set_text(tr('First setup may download 62 MB and compile locally (C++ required, 40+ min).'))
                self.options.add(self.prepare)
            self.add(hint)
        self.options.show_all()
        self.options.set_no_show_all(True)
        self.options.hide()
        self.advanced.connect('notify::expanded', lambda w, *_: self.options.set_visible(w.get_expanded()))
        self.advanced.set_expanded(not python)
        self.add(self.advanced)
        self.error = error_label()
        self.add(self.error)

    def path_row(self, title, text, callback):
        self.options.add(Gtk.Label(label=title, xalign=0))
        row = Gtk.Box(spacing=6)
        field = entry(text)
        field.set_tooltip_text(text)
        field.connect('changed', lambda w: w.set_tooltip_text(w.get_text()))
        row.pack_start(field, True, True, 0)
        browse = Gtk.Button(label='Browse…')
        browse.connect('clicked', callback)
        row.add(browse)
        self.options.add(row)
        return field

    def browse_python(self, *_):
        directory = Path(self.python.get_text()).parent
        selected = CompactFileDialog(self.parent_window, directory if directory.is_dir() else Path.home(),
                                     'Python 3.12').run()
        if selected:
            self.python.set_text(str(selected))

    def selection(self):
        root = manager.validate_root(self.folder.get_text().strip())
        python = manager.external_python(self.python.get_text().strip())
        choice = root, python, self.cpu.get_active()
        if self.auto_prepare is not None:
            return (*choice, self.auto_prepare)
        if self.prepare is not None:
            return (*choice, self.prepare.get_active())
        return choice


def install_dialog(parent, model, python, cpu, action='Install'):
    dialog = Gtk.Dialog(title=tr(action) + ' · ' + model, transient_for=parent,
                        modal=True, destroy_with_parent=True, use_header_bar=False)
    dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, action, Gtk.ResponseType.OK)
    fit_dialog(dialog, parent, 560, 200 if python else 480)
    form = InstallForm(dialog, model, python, cpu)
    dialog.get_content_area().add(form)
    dialog.show_all()
    try:
        while dialog.run() == Gtk.ResponseType.OK:
            try:
                return form.selection()
            except (OSError, ValueError, RuntimeError) as error:
                form.advanced.set_expanded(True)
                form.error.set_text(tr(str(error), log=False))
    finally:
        dialog.destroy()
