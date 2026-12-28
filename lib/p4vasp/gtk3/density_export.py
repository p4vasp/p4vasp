"""GTK controls only. A separate science process handles potentially large files."""
from pathlib import Path
import threading

from p4vasp.gtk3 import Gtk, GLib
from gi.repository import Pango
from p4vasp.gtk3.file_dialogs import CompactFileDialog, entry
from p4vasp.density_launcher import run
from p4vasp.i18n import tr


class ExportPage(Gtk.ScrolledWindow):
    def __init__(self):
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.folder = Path.cwd()
        self.last_source = ''
        self.grid = grid = Gtk.Grid(column_spacing=10, row_spacing=12)
        grid.set_border_width(18)
        self.add(grid)
        self.diff = Gtk.CheckButton(label='Charge density difference (AB − A − B)')
        grid.attach(self.diff, 0, 0, 3, 1)
        self.source = self.path_row(1, 'Source')
        self.a = self.path_row(2, 'Fragment A')
        self.b = self.path_row(3, 'Fragment B')
        self.kind = self.combo(4, 'Input type', [('auto', 'Auto')] +
                               [(v.lower(), v) for v in ('CHGCAR','CHG','PARCHG','ELFCAR','LOCPOT')])
        self.component = self.combo(5, 'Component', [('total', 'First grid / total'),
                                    ('up', 'Spin up'), ('down', 'Spin down'),
                                    ('magnetization', 'Magnetization')])
        self.format = self.combo(6, 'Format', [('cube', 'Gaussian Cube (.cube)'),
                                 ('xsf', 'XCrySDen (.xsf)'), ('npz', 'NumPy (.npz)'),
                                 ('h5', 'HDF5 (.h5)')])
        self.destination = self.path_row(7, 'Output file', True)
        self.export = Gtk.Button(label='Export')
        self.export.get_style_context().add_class('suggested-action')
        grid.attach(self.export, 2, 8, 1, 1)
        self.status = Gtk.Label(xalign=0, selectable=True)
        self.status.set_line_wrap(True)
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status.set_max_width_chars(50)
        grid.attach(self.status, 0, 9, 3, 1)
        self.diff.connect('toggled', self.mode)
        self.format.connect('changed', self.extension)
        self.export.connect('clicked', self.start)
        self.mode()

    def mode(self, *_):
        difference = self.diff.get_active()
        for row in (2, 3):
            for col in range(3):
                widget = self.grid.get_child_at(col, row)
                widget.set_no_show_all(True)
                widget.set_visible(difference)
        self.grid.get_child_at(0, 1).set_text('AB' if difference else tr('Source'))

    def combo(self, row, title, items):
        self.grid.attach(Gtk.Label(label=title, xalign=0), 0, row, 1, 1)
        widget = Gtk.ComboBoxText()
        for key, label in items:
            widget.append(key, tr(label, log=False))
        widget.set_active(0)
        self.grid.attach(widget, 1, row, 2, 1)
        return widget

    def path_row(self, row, title, save=False):
        self.grid.attach(Gtk.Label(label=title, xalign=0), 0, row, 1, 1)
        field = entry('')
        field.set_hexpand(True)
        self.grid.attach(field, 1, row, 1, 1)
        button = Gtk.Button(label='Browse…')
        button.connect('clicked', self.choose, field, title, save)
        self.grid.attach(button, 2, row, 1, 1)
        return field

    def choose(self, _, field, title, save):
        path = Path(field.get_text()).expanduser()
        directory = path.parent if path.is_absolute() and path.parent.is_dir() else self.folder
        name = None
        if save:
            stem = 'difference' if self.diff.get_active() else Path(self.source.get_text()).stem
            name = path.name or (stem or 'grid') + '.' + self.format.get_active_id()
        selected = CompactFileDialog(self.get_toplevel(), directory, tr(title), name).run()
        if selected:
            field.set_text(selected)
            if save:
                self.extension()

    def extension(self, *_):
        text = self.destination.get_text().strip()
        if text and Path(text).name:
            suffix = '.' + self.format.get_active_id()
            path = Path(text).expanduser()
            if path.suffix.lower() in ('.cube', '.xsf', '.h5', '.hdf5', '.npz'):
                path = path.with_suffix(suffix)
            else:
                path = Path(str(path) + suffix)
            self.destination.set_text(str(path))

    def set_folder(self, folder):
        if folder and Path(folder).is_dir() and Path(folder) != getattr(self, 'system_path', None):
            self.folder = self.system_path = Path(folder)
            if self.source.get_text() != self.last_source:
                return
            self.last_source = ''
            for name in ('CHGCAR', 'PARCHG', 'CHG', 'ELFCAR', 'LOCPOT'):
                if (self.folder/name).is_file():
                    self.last_source = str(self.folder/name)
                    break
            self.source.set_text(self.last_source)
            for field in (self.a, self.b, self.destination):
                field.set_text('')

    def start(self, *_):
        difference = self.diff.get_active()
        fields = [self.source, self.a, self.b] if difference else [self.source]
        if any(not f.get_text().strip() for f in fields + [self.destination]):
            self.status.set_text(tr('Choose all input files and an output file.'))
            return
        if Path(self.destination.get_text().strip()).expanduser().is_dir():
            self.status.set_text(tr('Choose all input files and an output file.'))
            return
        self.extension()
        args = ['chgdiff' if difference else 'convert', *[str(Path(f.get_text().strip()).expanduser()) for f in fields],
                '--kind', self.kind.get_active_id(), '--component', self.component.get_active_id(),
                '-o', self.destination.get_text()]
        self.grid.set_sensitive(False)
        self.status.set_text(tr('Exporting…'))
        threading.Thread(target=self.worker, args=(args,), daemon=True).start()

    def worker(self, args):
        try:
            result = run(args, capture=True)
            text = (result.stderr if result.returncode else result.stdout).strip()
            if not text:
                text = f'Worker exit code {result.returncode}'
        except (ValueError, OSError) as error:
            text = str(error)
        GLib.idle_add(self.finish, text)

    def finish(self, text):
        self.status.set_text(text)
        self.grid.set_sensitive(True)
