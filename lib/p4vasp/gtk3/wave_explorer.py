"""Lightweight electronic-state browser. Only preview/export starts the FFT worker."""
from pathlib import Path
import tempfile
import threading

from p4vasp import wave_states as states
from p4vasp.density_launcher import run
from p4vasp.gtk3 import Gtk, Gdk, GLib, GdkPixbuf
from p4vasp.gtk3.file_dialogs import entry, CompactFileDialog
from p4vasp.i18n import tr

PAGE = 300


def button(label, action):
    widget = Gtk.Button(label=label)
    widget.connect('clicked', lambda *_: action())
    return widget


def field(text, width=6):
    widget = entry(text)
    widget.set_width_chars(width)
    widget.set_hexpand(False)
    return widget


class Explorer(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_border_width(12)
        self.spec = self.selected = None
        self.rows = []
        self.busy = False
        self.generation = 0
        self.folder = Path.cwd()
        self.path = entry('')
        self.path.set_placeholder_text('EIGENVAL')
        self.path.connect('changed', self.reset)
        self.path.connect('activate', lambda *_: self.search('list'))
        self.options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add(self.options)
        self.row(Gtk.Label(label='EIGENVAL'), self.path, button('Browse…', self.browse),
                 button('Load', lambda: self.search('list')))
        self.spin = Gtk.ComboBoxText()
        for value in ('All', '1', '2'):
            self.spin.append(value, tr(value, log=False))
        self.spin.set_active(0)
        self.fermi = field('', 8)
        self.fermi.set_placeholder_text('Auto')
        self.low, self.high = field('-1'), field('1')
        self.row(Gtk.Label(label='Spin'), self.spin, Gtk.Label(label='Ef (eV)'), self.fermi,
                 Gtk.Label(label='E−Ef'), self.low, Gtk.Label(label='…'), self.high,
                 button('Near Ef', lambda: self.search('near')))
        self.element, self.orbital, self.percent = field(''), field(''), field('0', 4)
        self.element.set_placeholder_text('Cu')
        self.orbital.set_placeholder_text('d')
        self.row(Gtk.Label(label='PROCAR'), Gtk.Label(label='Element'), self.element,
                 Gtk.Label(label='Orbital'), self.orbital, Gtk.Label(label='≥ %'), self.percent)
        self.script = button('Save script', self.save_script)
        self.script.set_tooltip_text(tr('All filtered states'))
        self.row(*[button(name, lambda a=key: self.search(a)) for name,key in
                   [('All','list'),('VBM','vbm'),('CBM','cbm'),('HOMO','homo'),('LUMO','lumo')]], self.script)
        self.summary = Gtk.Label(xalign=0)
        self.summary.set_line_wrap(True)
        self.summary.set_max_width_chars(66)
        self.add(self.summary)
        self.store = Gtk.ListStore(*([str]*len(states.COLUMNS)), int)
        self.table = Gtk.TreeView(model=self.store)
        for col, title in enumerate(states.COLUMNS):
            self.table.append_column(Gtk.TreeViewColumn(tr(title, log=False), Gtk.CellRendererText(), text=col))
        self.table.get_selection().connect('changed', self.choose)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.table)
        scroll.set_min_content_height(105)
        body = Gtk.Box(spacing=6)
        body.pack_start(scroll, True, True, 0)
        self.image = Gtk.Image()
        self.image.set_tooltip_text(tr('Mean |ψ|² along c · fractional a/b · square root scale'))
        body.add(self.image)
        self.pack_start(body, True, True, 0)
        self.prev = button('‹', lambda: self.show_page(self.offset-PAGE))
        self.next = button('›', lambda: self.show_page(self.offset+PAGE))
        self.counter = Gtk.Label()
        self.csv = button('Export CSV', self.save_csv)
        self.copy = button('Copy command', self.copy_command)
        self.preview = button('Preview', lambda: self.extract(True))
        self.export = button('Export |ψ|²', lambda: self.extract(False))
        self.half = Gtk.ComboBoxText()
        for axis in ('x','z'):
            self.half.append(axis, 'Γ '+axis.upper())
        self.half.set_active(0)
        self.half.connect('changed', self.choose)
        self.actions = Gtk.Box(spacing=5)
        for w in (self.prev, self.counter, self.next, self.csv, self.copy, self.half, self.preview, self.export):
            self.actions.add(w)
        self.add(self.actions)
        for widget in (self.spin, self.fermi, self.low, self.high, self.element, self.orbital, self.percent):
            widget.connect('changed', self.reset)
        self.status = Gtk.Label(xalign=0, selectable=True)
        self.status.set_max_width_chars(65)
        self.status.set_line_wrap(True)
        self.add(self.status)
        self.reset()

    def row(self, *widgets):
        box = Gtk.Box(spacing=7)
        for widget in widgets:
            box.pack_start(widget, widget.get_hexpand(), True, 0)
        self.options.add(box)

    def reset(self, *_):
        self.generation += 1
        self.spec = self.selected = None
        self.rows = []
        self.store.clear()
        self.actions.set_sensitive(False)
        self.script.set_sensitive(False)
        self.image.clear()
        self.counter.set_text('')
        self.summary.set_text('')
        self.status.set_text(tr('Load EIGENVAL to browse states without WAVECAR.'))

    def set_folder(self, folder):
        if folder and Path(folder) != getattr(self, 'current', None):
            self.current = self.folder = Path(folder)
            path = self.folder/'EIGENVAL'
            if not path.exists() and (self.folder/'EIGENVAL.gz').is_file():
                path = self.folder/'EIGENVAL.gz'
            self.path.set_text(str(path))
            self.fermi.set_text('')

    def browse(self):
        chosen = CompactFileDialog(self.get_toplevel(), self.folder, 'EIGENVAL').run()
        if chosen:
            self.path.set_text(chosen)
            self.fermi.set_text('')
            self.search('list')

    def task(self, work, finish):
        token = self.generation
        self.busy = True
        self.options.set_sensitive(False)
        self.actions.set_sensitive(False)
        self.table.set_sensitive(False)
        self.status.set_text('…')

        def done(result, error):
            self.busy = False
            self.options.set_sensitive(True)
            self.table.set_sensitive(True)
            if token == self.generation:
                if error:
                    self.status.set_text(tr(error, log=False))
                else:
                    finish(result)
            self.actions.set_sensitive(bool(self.rows))
            self.script.set_sensitive(bool(self.rows))

        def worker():
            try:
                result = work()
            except Exception as exc:
                GLib.idle_add(done, None, str(exc) or type(exc).__name__)
            else:
                GLib.idle_add(done, result, None)

        threading.Thread(target=worker, daemon=True).start()

    def search(self, action):
        if self.busy:
            return
        self.reset()
        path = self.path.get_text().strip()
        ef, lo, hi, symbol, orb, minimum = [w.get_text().strip() for w in
            (self.fermi,self.low,self.high,self.element,self.orbital,self.percent)]
        spin = self.spin.get_active()

        def work():
            if not path:
                raise ValueError('Choose EIGENVAL')
            spec = states.load(path, float(ef) if ef else None)
            limits = (float(lo), float(hi)) if action == 'near' else (None, None)
            return spec, states.select(spec, action, *limits, spin, symbol, orb, float(minimum or 0))

        def show(result):
            self.spec, (self.rows, self.scores, note) = result
            self.folder = self.spec.path.parent
            self.summary.set_text(states.summary(self.spec, note, len(self.rows), tr))
            self.status.set_text('')
            self.show_page(0)

        self.task(work, show)

    def show_page(self, offset):
        self.offset = offset
        self.store.clear()
        end = min(offset+PAGE, len(self.rows))
        for index in range(offset, end):
            self.store.append((*states.display(self.spec, self.rows[index], self.scores), index))
        self.prev.set_sensitive(offset > 0)
        self.next.set_sensitive(end < len(self.rows))
        self.counter.set_text(f'{offset+1}–{end}' if end else '0')
        if end:
            self.table.get_selection().select_path(Gtk.TreePath.new_first())

    def choose(self, *_):
        model, it = self.table.get_selection().get_selected()
        self.selected = self.rows[model[it][len(states.COLUMNS)]] if it is not None else None
        self.image.clear()
        self.copy.set_sensitive(self.selected is not None)
        self.status.set_text('')
        for w in (self.preview, self.export):
            w.set_sensitive(self.selected is not None and (self.folder/'WAVECAR').is_file())
        if self.selected and not self.preview.get_sensitive():
            self.status.set_text(tr('No local WAVECAR. Copy the command for the cluster.'))

    def copy_command(self):
        cmd = self.spec.command(self.selected) + ' --gamma-half ' + self.half.get_active_id()
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(cmd, -1)
        self.status.set_text(cmd)

    def save_script(self):
        name = CompactFileDialog(self.get_toplevel(), self.folder, 'Save script', 'extract_states.sh').run()
        if name:
            spec, rows, half = self.spec, self.rows, self.half.get_active_id()
            self.task(lambda: states.save_script(name, spec, rows, half), lambda _: self.status.set_text(name))

    def save_csv(self):
        name = CompactFileDialog(self.get_toplevel(), self.folder, 'Export CSV', 'states.csv').run()
        if name:
            spec, rows, scores = self.spec, self.rows, self.scores
            self.task(lambda: states.save_csv(name, spec, rows, scores), lambda _: self.status.set_text(name))

    def extract(self, preview):
        state = self.selected
        expected = self.spec.expected(state)
        wave = str(self.folder/'WAVECAR')
        b, k, s = map(str, state[:3])
        half = self.half.get_active_id()
        if not preview:
            filename = f'wave_b{b}_k{k}_s{s}.cube'
            output = CompactFileDialog(self.get_toplevel(), self.folder, 'Export |ψ|²', filename).run()
            if not output:
                return

        def work():
            with tempfile.TemporaryDirectory() as folder:
                image = Path(folder)/'preview.ppm'
                if preview:
                    args = ['wave-preview',wave,b,k,s,expected,half,str(image)]
                else:
                    args = ['wave',wave,'--band',b,'--kpoint',k,'--spin',s,'--gamma-half',half,
                            '--expect-state',expected,'-o',output]
                result = run(args, capture=True)
                if result.returncode:
                    raise ValueError(result.stderr.strip() or f'Exit {result.returncode}')
                return image.read_bytes() if preview else result.stdout.strip()

        def show(result):
            if preview:
                _, size, _, data = result.split(b'\n', 3)
                width, height = map(int, size.split())
                pix = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data), GdkPixbuf.Colorspace.RGB,
                                                      False, 8, width, height, width*3)
                pix = pix.scale_simple(160, 160, GdkPixbuf.InterpType.BILINEAR)
                self.image.set_from_pixbuf(pix)
                self.status.set_text(self.image.get_tooltip_text())
            else:
                self.status.set_text(result)

        self.task(work, show)
