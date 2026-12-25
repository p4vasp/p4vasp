"""DOS-only view controls and additions to the existing Graph export dialog."""
from pathlib import Path

from p4vasp.GraphCanvas import Export
from p4vasp.dos_plot import curves, energy_limits, energy_window, fit_density, grid_limits, save_plot
from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.suggestion_marks import badge
from p4vasp.i18n import tr


class DosRange(Gtk.Box):
    def __init__(self, applet):
        super().__init__(spacing=3, margin_start=4, margin_end=4, valign=Gtk.Align.CENTER)
        self.applet = applet
        self.last = None
        self.axis = Gtk.Label()
        self.pack_start(self.axis, False, False, 0)
        self.credit = badge('dos_range')
        if self.credit is not None:
            self.credit.set_valign(Gtk.Align.CENTER)
            self.pack_start(self.credit, False, False, 0)
        self.lower, self.upper = Gtk.Entry(), Gtk.Entry()
        for entry, label in ((self.lower, 'Min'), (self.upper, 'Max')):
            entry.set_width_chars(5)
            entry.set_max_width_chars(5)
            entry.set_placeholder_text(tr(label))
            entry.get_accessible().set_name(tr(label))
            entry.connect('changed', self.update_tooltip)
            self.update_tooltip(entry)
            entry.connect('activate', self.apply)
            entry.connect('changed', self.clear_error)
            if entry is self.upper:
                self.pack_start(Gtk.Label(label='–'), False, False, 0)
            self.pack_start(entry, False, False, 0)
        self.apply_button = self.add_action('✓', 'Apply', self.apply)
        self.reset = self.add_action('↺', 'Reset', self.restore)
        self.show_all()
        self.set_no_show_all(True)

    def compact_buttons(self, toolbar):
        style = Gtk.CssProvider()
        style.load_from_data(b'button {min-width: 18px; padding: 2px 1px;} entry {padding: 2px;}')
        buttons = [item.get_child() for item in toolbar if isinstance(item, Gtk.ToolButton)]
        for widget in buttons + [self.apply_button, self.reset, self.lower, self.upper]:
            widget.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

    def add_action(self, icon, label, callback):
        button = Gtk.Button(label=icon)
        button.get_style_context().add_class('image-button')
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_tooltip_text(tr(label))
        button.get_accessible().set_name(tr(label))
        button.connect('clicked', callback)
        self.pack_start(button, False, False, 0)
        return button

    def update_tooltip(self, entry):
        hint = tr('Energy relative to EF (eV). Blank uses the full grid limit.')
        entry.set_tooltip_text((entry.get_text() + ' eV\n' if entry.get_text() else '') + hint)

    def clear_error(self, *_):
        self.lower.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, None)

    def sync(self, *_, force=False):
        plot = self.applet
        graph = plot.displayed_dos()
        self.set_visible(graph is not None)
        if graph is None:
            self.last = None
            return
        vertical = plot.vertical_energy()
        limits = energy_limits(graph, vertical)
        key = (id(graph), vertical, limits)
        previous = self.last
        if force or key != previous:
            self.last = key
            self.axis.set_text('Y (eV)' if vertical else 'X (eV)')
            for entry, value in zip((self.lower, self.upper), limits):
                entry.set_text(format(value, '.15g'))
            self.clear_error()
            # Redraws and changes to the density axis must preserve manual analysis edits.
            if force or (previous and previous[:2] == key[:2] and previous[2] != limits):
                lines = curves(graph)
                if not lines or (not force and limits == grid_limits(lines, vertical)):
                    plot.dos_analysis.set_plot_range()
                else:
                    plot.dos_analysis.set_plot_range(self.lower.get_text(), self.upper.get_text())

    def restore(self, *_):
        self.last = None
        self.applet.viewAll()
        self.applet.dos_analysis.set_plot_range()
        self.sync()

    def apply(self, *_):
        plot = self.applet
        graph = plot.displayed_dos()
        if graph is None:
            return
        vertical = plot.vertical_energy()
        try:
            lo, hi = energy_window(graph, vertical, self.lower.get_text(), self.upper.get_text())
        except ValueError as error:
            self.lower.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, 'dialog-warning-symbolic')
            self.lower.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, tr(str(error)))
            return
        for panel in plot.world:
            if vertical:
                panel.world_ymin, panel.world_ymax = lo, hi
            else:
                panel.world_xmin, panel.world_xmax = lo, hi
        fit_density(graph, vertical)
        if plot.showtype == plot.SHOW_DOS_BANDS:
            plot.updateKlines(plot.world[0])
        self.sync(force=True)
        plot.update()


class DosExport(Export):
    """The camera and Graph menu both export from the live view at click time."""
    def __init__(self, applet):
        super().__init__()
        self.applet = applet
        self.csv_type = len(self.options)
        self.options.append(tr('Visible DOS (.csv)'))
        self.option_extensions['.csv'] = self.csv_type

    def show(self, camera=False):
        super().show()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=10, margin_end=10)
        self.csv = Gtk.CheckButton(label=tr('Include visible DOS data (.csv)'))
        self.script = Gtk.CheckButton(label=tr('Include Python plot (.py, requires CSV)'))
        self.status = Gtk.Label(xalign=0, selectable=True, wrap=True, max_width_chars=45)
        from gi.repository import Pango
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        for child in (self.csv, self.script, self.status):
            box.pack_start(child, False, False, 0)
        parent = self.xml.get_widget('vbox1')
        parent.pack_start(box, False, False, 0)
        parent.reorder_child(box, 1)
        box.show_all()
        self.csv.connect('toggled', self.sync_options)
        self.type_options.connect('changed', self.sync_options)
        self.type = 7 if camera else 0
        if camera:
            try:
                directory = self.applet.dos_analysis.path().parent
            except (OSError, ValueError):
                directory = Path.home()
            self.file_entry.set_text(str(directory/'dos.png'))
            self.csv.set_active(True)
            self.script.set_active(True)
        self.sync_options()

    def sync_options(self, *_):
        kind = self.type_options.get_history()
        self.csv.set_visible(kind == 7)
        self.script.set_visible(kind in (7, self.csv_type))
        self.script.set_sensitive(kind == self.csv_type or (kind == 7 and self.csv.get_active()))

    def _on_export(self, *_):
        try:
            self.world, self.data = self.applet.world, self.applet.graphdata
            self.file = self.file_entry.get_text()
            if not self.file.strip():
                raise ValueError(tr('Choose an output filename.'))
            self.type = self.type_options.get_history()
            if self.type in (7, self.csv_type):
                path = Path(self.file).expanduser()
                suffix = '.png' if self.type == 7 else '.csv'
                if path.suffix.lower() != suffix:
                    path = path.with_suffix(suffix)
                self.file_entry.set_text(str(path))
                if self.applet.displayed_dos() is None:
                    raise ValueError(tr('No DOS curves to display.'))
            if self.type == self.csv_type:
                self.write_files(self.applet.displayed_dos())
            else:
                self.export()
                if self.type != 7 or not self.csv.get_active():
                    self.status.set_text(tr('Saved') + ' ' + self.file)
        except FileExistsError as error:
            self.status.set_text(tr('File already exists. Choose another name.') + ' ' + str(error.filename))
        except (OSError, ValueError) as error:
            self.status.set_text(tr(str(error)))

    def write_files(self, graph, png_writer=None):
        paths = save_plot(self.file, graph, self.applet.vertical_energy(),
                          python=self.script.get_active(), png_writer=png_writer)
        self.status.set_text(tr('Saved') + ' ' + ', '.join(path.name for path in paths))

    def exportPNG(self, world, data=None):
        if not self.csv.get_active():
            return super().exportPNG(world, data)
        graph = world[self.applet.DOSGIL[self.applet.showtype]]
        def render(stream):
            Export.exportPNG(self, world, data, stream=stream)
        self.write_files(graph, render)
