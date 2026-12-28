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
        self.probe_id = 0
        self.grid = grid = Gtk.Grid(column_spacing=10, row_spacing=12)
        grid.set_border_width(18)
        self.add(grid)
        self.diff = Gtk.CheckButton(label='Charge density difference (AB − A − B)')
        grid.attach(self.diff, 0, 0, 3, 1)
        self.source = self.path_row(1, 'Source')
        self.a = self.path_row(2, 'Fragment A')
        self.b = self.path_row(3, 'Fragment B')
        self.kind = self.combo(4, 'Input type', [('auto', 'Auto')] +
                               [(v.lower(), v) for v in ('CHGCAR','CHG','PARCHG','ELFCAR','LOCPOT','WAVECAR')])
        self.component = self.combo(5, 'Component', [('total', 'First grid / total'),
                                    ('up', 'Spin up'), ('down', 'Spin down'),
                                    ('magnetization', 'Magnetization')])
        self.structure = self.path_row(6, 'Structure')
        self.state = Gtk.Box(spacing=6)
        self.band = self.index('Band', 1000000)
        self.kpoint = self.index('k-point', 1000000)
        self.spin = self.index('Spin', 2)
        grid.attach(self.state, 0, 7, 3, 1)
        self.part = self.combo(8, 'Wavefunction', [('density', '|ψ|²'), ('real', 'Re(ψ)'), ('imag', 'Im(ψ)')])
        self.spinor = self.combo(9, 'Spinor', [('auto', 'Auto'), ('1', '1'), ('2', '2')])
        self.half = self.combo(10, 'Γ half', [('x', 'X'), ('z', 'Z')])
        self.format = self.combo(11, 'Format', [('cube', 'Gaussian Cube (.cube)'),
                                 ('xsf', 'XCrySDen (.xsf)'), ('npz', 'NumPy (.npz)'),
                                 ('h5', 'HDF5 (.h5)')])
        self.destination = self.path_row(12, 'Output file', True)
        self.export = Gtk.Button(label='Export')
        self.export.get_style_context().add_class('suggested-action')
        grid.attach(self.export, 2, 13, 1, 1)
        self.status = Gtk.Label(xalign=0, selectable=True)
        self.status.set_line_wrap(True)
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status.set_max_width_chars(50)
        grid.attach(self.status, 0, 14, 3, 1)
        self.kind.connect('changed', self.mode)
        self.source.connect('changed', self.mode)
        self.diff.connect('toggled', self.mode)
        self.format.connect('changed', self.extension)
        self.export.connect('clicked', self.start)
        self.mode()

    def index(self, title, limit):
        self.state.add(Gtk.Label(label=title))
        field = Gtk.SpinButton.new_with_range(1, limit, 1)
        field.set_numeric(True)
        field.set_width_chars(4 if limit > 2 else 1)
        self.state.pack_start(field, True, True, 0)
        return field

    def mode(self, sender=None):
        path = Path(self.source.get_text().strip())
        kind = self.kind.get_active_id()
        self.wave = kind == 'wavecar' or (kind == 'auto' and path.name.upper().startswith('WAVECAR'))
        if sender in (self.source, self.kind):
            self.status.set_text('')
            self.probe_id += 1
            if self.wave:
                self.structure.set_text(str(path.parent/'POSCAR'))
                for field, limit in ((self.band, 1000000), (self.kpoint, 1000000), (self.spin, 2)):
                    field.set_range(1, limit)
                    field.set_sensitive(True)
                    field.set_tooltip_text(None)
                GLib.timeout_add(160, self.probe, self.probe_id, path)
        self.diff.set_sensitive(not self.wave)
        difference = self.diff.get_active() and not self.wave
        for row in (2, 3, 5, 6, 7, 8, 9, 10):
            visible = difference if row < 5 else (not self.wave if row == 5 else self.wave)
            for col in range(3):
                widget = self.grid.get_child_at(col, row)
                if widget:
                    if widget is self.state:
                        for child in widget.get_children():
                            child.show()
                    widget.set_no_show_all(True)
                    widget.set_visible(visible)
        self.grid.get_child_at(0, 1).set_text('AB' if difference else tr('Source'))

    def probe(self, token, path):
        if token != self.probe_id:
            return False

        def read():
            from p4vasp.wave_header import header
            try:
                path_expanded = path.expanduser()
                if not path_expanded.is_file():
                    return
                with path_expanded.open('rb') as stream:
                    h = header(stream)
            except (OSError, ValueError, RuntimeError):
                return  # The export worker reports the full error on submission.
            GLib.idle_add(self.set_limits, token, h)

        threading.Thread(target=read, daemon=True).start()
        return False

    def set_limits(self, token, h):
        if token == self.probe_id:
            for field, count in ((self.band, h.nb), (self.kpoint, h.nk), (self.spin, h.spins)):
                field.set_range(1, count)
                field.set_tooltip_text(f'1 – {count}')
                field.set_sensitive(count > 1)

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
            if self.wave:
                stem = f'wave_{self.part.get_active_id()}_b{self.band.get_value_as_int()}_k{self.kpoint.get_value_as_int()}_s{self.spin.get_value_as_int()}'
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
            for name in ('CHGCAR', 'PARCHG', 'CHG', 'ELFCAR', 'LOCPOT', 'WAVECAR'):
                if (self.folder/name).is_file():
                    self.last_source = str(self.folder/name)
                    break
            self.source.set_text(self.last_source)
            for field in (self.a, self.b, self.destination):
                field.set_text('')

    def start(self, *_):
        difference = self.diff.get_active() and not self.wave
        fields = [self.source, self.a, self.b] if difference else [self.source]
        if self.wave:
            fields.append(self.structure)
        if any(not f.get_text().strip() for f in fields + [self.destination]):
            self.status.set_text(tr('Choose all input files and an output file.'))
            return
        if Path(self.destination.get_text().strip()).expanduser().is_dir():
            self.status.set_text(tr('Choose all input files and an output file.'))
            return
        self.extension()
        paths = [str(Path(f.get_text().strip()).expanduser()) for f in fields]
        if self.wave:
            args = ['wave', paths[0], '--structure', paths[1], '--'+self.part.get_active_id(),
                    '--gamma-half', self.half.get_active_id()]
            for name, field in [('band', self.band), ('kpoint', self.kpoint), ('spin', self.spin)]:
                field.update()
                args.extend(['--'+name, str(field.get_value_as_int())])
            if self.spinor.get_active_id() != 'auto':
                args.extend(['--spinor', self.spinor.get_active_id()])
        else:
            args = ['chgdiff' if difference else 'convert', *paths, '--kind', self.kind.get_active_id(),
                    '--component', self.component.get_active_id()]
        args.extend(['-o', self.destination.get_text()])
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
