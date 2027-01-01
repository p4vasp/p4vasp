"""Sidebar MLIP: relax a structure with a machine-learned force field (`p4v relax`).

Same as V2 建模 · 预优化 (since 1.3.0): the structure of an open system (the frame
shown in Show, its initial or its final structure) is relaxed in the background by
bin/mlip_relax.py with the model's own environment (shared `p4vasp.mlip_task`); the
steps play in the viewer on the right, “Save to a new folder…” writes the relaxed
POSCAR, POSCAR_initial and the relax record, and “Open in p4vasp” adds the saved
POSCAR to the Structures list. Force-field energies are not VASP energies.
"""
from io import StringIO
from pathlib import Path
import re
import shlex
import shutil
import sys
import time
from types import SimpleNamespace

from p4vasp.gtk3 import Gtk, GLib
from gi.repository import Pango
from p4vasp.gtk3.calculation_output import CalculationOutput
from p4vasp.gtk3.neb import NebViewer, parse_poscar
from p4vasp.i18n import tr
from p4vasp.mlip_models import CHECKPOINTS, PRESETS
from p4vasp.mlip_task import DEVICES, MODELS, OPTIMIZERS, TASKS, StepGeometry

MISSING = re.compile(r'install-mlip|no (mace|fairchem) installation|environment', re.I)
FRAMES = (('shown', 'Shown in Show'), ('initial', 'Initial structure'), ('final', 'Final structure'))


def safe_name(text):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', text).strip('._') or 'structure'


def shown_structure(system):
    """The structure the Show window displays for system, or None."""
    from p4vasp.applet import applets
    from p4vasp.applet.StructureWindowApplet import StructureWindowApplet
    for applet in applets():
        if isinstance(applet, StructureWindowApplet) and applet.system is system:
            try:
                sequence = applet.getSequence()
                if sequence:
                    return sequence[max(0, min(int(applet.index), len(sequence)-1))]
            except Exception:
                continue
    return None


def structure_of(system, which):
    """(Structure, description) of an open system: Show's frame, initial or final."""
    if which == 'shown':
        structure = shown_structure(system)
        if structure is not None:
            return structure, tr(dict(FRAMES)['shown'])
        which = 'initial'
    structure = system.FINAL_STRUCTURE if which == 'final' else None
    if structure is None or not len(structure):
        structure, which = system.INITIAL_STRUCTURE, 'initial'
    if structure is None or not len(structure):
        raise ValueError(tr('%s has no structure.') % system.NAME)
    return structure, tr(dict(FRAMES)[which])


class StepPreview:
    """Read one optimizer step on demand, sharing the initial atom styles."""

    def __init__(self, geometry, style, finished):
        self.geometry = geometry
        self.style = style
        self.finished = finished
        self.cached = None

    def __len__(self):
        return len(self.geometry)

    def __getitem__(self, index):
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        if self.cached is not None and self.cached[0] == index:
            return self.cached[1]
        cell, positions = self.geometry[index]
        label = tr('Step %d') % index
        if index == 0:
            label = tr('Before relaxation')
        elif self.finished and index == len(self)-1:
            label = '%s · %s' % (tr('After relaxation'), label)
        frame = (label, dict(self.style, cell=cell, positions=positions))
        self.cached = (index, frame)
        return frame


class RelaxPage(Gtk.Paned):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.result = None
        self.task = None
        self.alive = True
        self.saved = None
        self.directory = None
        self.timer = None
        self.systems = []
        self.local_input = None
        controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        controls.set_border_width(8)
        intro = Gtk.Label(xalign=0, label='Quickly pre-relax a structure on this computer with a machine-learning force field to get a starting structure for VASP (same as the p4v relax command). Force-field energies are not VASP energies; only the relaxed structure is used, and VASP has the final word.')
        intro.set_line_wrap(True); intro.set_max_width_chars(60)
        controls.pack_start(intro, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        self.source = Gtk.ComboBoxText()
        self.source.set_hexpand(True)
        self.source_handler = self.source.connect('changed', self.source_changed)
        refresh = Gtk.Button(label='Refresh')
        refresh.set_tooltip_text('Read the list of open systems again')
        refresh.connect('clicked', lambda *_: self.refresh_systems())
        self.frame = Gtk.ComboBoxText()
        for key, label in FRAMES:
            self.frame.append(key, label)
        self.frame.set_active_id('shown')
        self.frame_handler = self.frame.connect('changed', self.preview_input)
        self.model = Gtk.ComboBoxText()
        for key, label in MODELS:
            self.model.append(key, label)
        self.model.set_active_id(MODELS[0][0])
        self.model.set_tooltip_text(tr('AlphaNet OMA for bulk materials. DPA-4 OC20M for surfaces and adsorbates.'))
        self.model.connect('changed', self.model_changed)
        self.task_choice = Gtk.ComboBoxText()
        for key, label in TASKS:
            self.task_choice.append(key, label)
        self.task_choice.set_tooltip_text('Required for UMA: oc20 for surfaces + adsorbates, omat for bulk')
        self.task_choice.connect('changed', self.changed)
        self.device = Gtk.ComboBoxText()
        for key, label in zip(DEVICES, ('Auto', 'CPU', 'CUDA (NVIDIA GPU)')):
            self.device.append(key, label)
        self.device.connect('changed', self.changed)
        self.fmax = Gtk.Entry(width_chars=6)
        self.fmax.set_tooltip_text('Only movable atoms are counted')
        self.steps = Gtk.Entry(width_chars=6)
        self.optimizer = Gtk.ComboBoxText()
        for name in OPTIMIZERS:
            self.optimizer.append(name, name)
        self.cell = Gtk.CheckButton(label='Also relax the cell')
        self.cell.set_tooltip_text('For bulk only (FrechetCellFilter)')
        self.single = Gtk.CheckButton(label='Single point only')
        self.single.set_tooltip_text('Gives only the energy and maximum force; no optimization, no new tab')
        for widget in (self.fmax, self.steps):
            widget.connect('changed', self.changed)
        for widget in (self.cell, self.single):
            widget.connect('toggled', self.changed)
        self.optimizer.connect('changed', self.changed)
        source_row = Gtk.Box(spacing=6)
        source_row.pack_start(self.source, True, True, 0)
        source_row.pack_start(refresh, False, False, 0)
        inputs = Gtk.Box(spacing=6)
        self.open_poscar = Gtk.Button(label=tr('Open POSCAR'))
        self.open_folder = Gtk.Button(label=tr('Choose folder'))
        for button in (self.open_poscar, self.open_folder):
            button.connect('clicked', self.choose_structure)
            inputs.pack_start(button, True, True, 0)
        self.input_info = Gtk.Label(xalign=0)
        self.input_info.set_line_wrap(True)
        self.input_info.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.input_info.set_max_width_chars(36)
        self.input_info.set_no_show_all(True)
        source_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for widget in (source_row, inputs, self.input_info):
            source_box.pack_start(widget, False, False, 0)
        self.task_label = Gtk.Label(label='Task', xalign=0)
        for widget in (self.task_label, self.task_choice):
            widget.set_no_show_all(True)  # shown only for UMA (model_changed)
        self.file_rows = {}
        self.file_entries = {}
        for key, title in [('checkpoint', 'Checkpoint'), ('config', 'AlphaNet JSON')]:
            label = Gtk.Label(label=title, xalign=0)
            row_box = Gtk.Box(spacing=6)
            entry = Gtk.Entry(width_chars=12)
            entry.set_tooltip_text('Models with local files require trusted checkpoints.')
            entry.connect('changed', self.changed)
            browse = Gtk.Button(label='Browse…')
            browse.connect('clicked', self.choose_file, entry, title)
            row_box.pack_start(entry, True, True, 0)
            row_box.pack_start(browse, False, False, 0)
            row_box.show_all()
            for widget in (label, row_box):
                widget.set_no_show_all(True)
            self.file_entries[key] = entry
            self.file_rows[key] = (label, row_box)
        from p4vasp.gtk3.mlip_manager import ModelManager
        self.manager = ModelManager(self)
        self.manager.show_all()
        self.manager.set_no_show_all(True)
        self.install_model = self.manager.install
        for row, (label, widget) in enumerate((('Structure', source_box), ('Model', self.model))):
            grid.attach(Gtk.Label(label=tr(label), xalign=0), 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
        grid.attach(self.manager, 0, 2, 2, 1)

        self.advanced = Gtk.Expander(label=tr('Advanced'))
        options = Gtk.Grid(column_spacing=10, row_spacing=8)
        rows = (('Frame', self.frame), (self.task_label, self.task_choice),
                ('Device', self.device), ('fmax (eV/Å)', self.fmax),
                ('Maximum steps', self.steps), ('Optimizer', self.optimizer))
        for row, (label, widget) in enumerate(rows):
            if isinstance(label, str):
                label = Gtk.Label(label=tr(label), xalign=0)
            options.attach(label, 0, row, 1, 1)
            widget.set_hexpand(True)
            options.attach(widget, 1, row, 1, 1)
        self.restart = Gtk.CheckButton(label='Allow restart (back up first)')
        self.restart.get_child().set_line_wrap(True)
        self.restart.get_child().set_max_width_chars(36)
        for row, widget in enumerate((self.cell, self.single, self.restart, self.manager.files), len(rows)):
            options.attach(widget, 0, row, 2, 1)
        self.advanced.add(options)
        options.show_all()
        options.set_no_show_all(True)
        options.hide()
        self.advanced.connect('notify::expanded', lambda w, *_: options.set_visible(w.get_expanded()))
        grid.attach(self.advanced, 0, 3, 2, 1)
        self.settings = grid
        controls.pack_start(grid, False, False, 0)

        actions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8, row_spacing=6,
                              max_children_per_line=4, homogeneous=False)
        self.build_button = Gtk.Button(label='Start pre-relax')
        self.cancel_button = Gtk.Button(label='Cancel')
        self.save_button = Gtk.Button(label='Save to a new folder…')
        self.save_button.set_tooltip_text('Creates a folder with the relaxed POSCAR, the original POSCAR_initial, the trajectory relax_mlip.traj and the record relax_mlip.json')
        self.open_button = Gtk.Button(label='Open in p4vasp')
        self.open_button.set_tooltip_text('Add the saved relaxed POSCAR to the Structures list.')
        for button in (self.build_button, self.cancel_button, self.save_button, self.open_button):
            actions.add(button)
        controls.pack_start(actions, False, False, 0)

        logs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        logs.set_border_width(6)
        logs.pack_start(Gtk.Label(label=tr('MLIP output (last 64 KiB)'), xalign=0), False, False, 0)
        self.log_scroll = CalculationOutput()
        self.output = self.log_scroll.output
        self.log_scroll.update_output(tr('No result yet.'), None)
        logs.pack_start(self.log_scroll, True, True, 0)
        self.status = Gtk.Label(xalign=0, label='Uses the frame currently shown in this tab; atoms fixed in the POSCAR (F F F) stay in place.')
        self.status.set_line_wrap(True); self.status.set_max_width_chars(60)
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status.set_selectable(True)
        logs.pack_start(self.status, False, False, 0)
        self.install_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.install_caption = Gtk.Label(xalign=0)
        self.install_caption.set_line_wrap(True); self.install_caption.set_max_width_chars(60)
        self.install_command = Gtk.Entry(editable=False)
        self.install_box.pack_start(self.install_caption, False, False, 0)
        self.install_box.pack_start(self.install_command, False, False, 0)
        self.install_box.set_no_show_all(True)
        controls.pack_end(self.install_box, False, False, 0)

        left = Gtk.ScrolledWindow()
        left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        left.set_size_request(320, -1)
        left.add(controls)
        self.viewer = NebViewer()
        self.viewer.set_border_width(6)
        self.pack1(left, resize=False, shrink=False)
        right = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        right.pack1(self.viewer, resize=True, shrink=True)
        right.pack2(logs, resize=True, shrink=True)
        right.set_position(370)
        self.pack2(right, resize=True, shrink=False)
        self.set_position(420)

        self.build_button.connect('clicked', self.build)
        self.cancel_button.connect('clicked', self.cancel)
        self.save_button.connect('clicked', self.save)
        self.open_button.connect('clicked', self.open_saved)
        self.connect('map', lambda *_: self.refresh_systems())
        self.connect('destroy', self.destroyed)
        self.refresh_systems()
        self.model_changed()
        self.set_busy(False)

    # Inputs -----------------------------------------------------------------
    def refresh_systems(self, *, select_local=False):
        """Offer the open systems; keep the chosen one, else choose the current one."""
        from p4vasp.SystemPM import systemlist, getCurrentSystemPM
        previous = self.chosen_system()
        chosen = self.local_input if select_local else previous
        systems = list(systemlist())
        if self.local_input is not None:
            systems.append(self.local_input)
        if chosen not in systems:
            chosen = getCurrentSystemPM()
        if not select_local and systems == self.systems and chosen is previous:
            return
        self.systems = systems
        with self.source.handler_block(self.source_handler):
            self.source.remove_all()
            for system in systems:
                self.source.append_text(system.file.name if system is self.local_input else str(system.NAME))
            if chosen in systems:
                self.source.set_active(systems.index(chosen))

        # A reordered Structures list is not a change to the optimization input.
        if select_local or chosen is not previous:
            self.source_changed()

    def source_changed(self, *_):
        local = self.local_input is not None and self.chosen_system() is self.local_input
        if local and self.frame.get_sensitive():
            self.previous_frame = self.frame.get_active_id()
            with self.frame.handler_block(self.frame_handler):
                self.frame.set_active_id('initial')
        elif not local and not self.frame.get_sensitive():
            with self.frame.handler_block(self.frame_handler):
                self.frame.set_active_id(self.previous_frame)
        self.frame.set_sensitive(not local)
        self.input_info.set_text(str(self.local_input.file) if local else '')
        self.input_info.set_visible(local)
        self.preview_input()

    def preview_input(self, *_):
        self.changed()
        # Preserve the trajectory until it is saved or backed up.
        if self.result is not None or self.task is not None:
            return
        system = self.chosen_system()
        if system is not None:
            try:
                structure, label = structure_of(system, self.frame.get_active_id())
                self.viewer.set_frames([(label, structure)])
                return
            except ValueError:
                pass  # empty startup system
        self.viewer.set_frames([])
        self.viewer.label.set_text(tr('Open POSCAR'))

    def choose_structure(self, button):
        from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog
        from p4vasp.util import ParseException
        start = self.local_input.file.parent if self.local_input else Path.cwd()
        if button is self.open_folder:
            dialog = FolderDialog(self.parent_window(), start)
            dialog.dialog.set_title(tr('Calculation folder'))
            selected = dialog.run()
            if not selected:
                return
            path = Path(selected) / 'POSCAR'
            if not path.exists() and path.with_name('CONTCAR').is_file():
                path = path.with_name('CONTCAR')
        else:
            selected = CompactFileDialog(self.parent_window(), start, tr('Open POSCAR')).run()
            if not selected:
                return
            path = Path(selected)
        try:
            structure = parse_poscar(path.read_text(encoding='utf-8'))
            if not len(structure):
                raise ValueError(tr('No structure loaded.'))
        except (OSError, ParseException, ValueError, IndexError) as error:
            self.input_info.set_text(tr('Could not open %s. %s') % (path, error))
            self.input_info.show()
            return
        self.local_input = SimpleNamespace(file=path, NAME=structure.comment.strip() or path.name,
                                           PATH=str(path.parent),
                                           INITIAL_STRUCTURE=structure, FINAL_STRUCTURE=None)
        self.refresh_systems(select_local=True)

    def chosen_system(self):
        index = self.source.get_active()
        return self.systems[index] if 0 <= index < len(self.systems) else None

    def choose_file(self, button, entry, title):
        from p4vasp.gtk3.file_dialogs import CompactFileDialog
        directory = Path(entry.get_text()).expanduser().parent if entry.get_text() else Path.home()
        path = CompactFileDialog(self.get_toplevel(), directory, tr(title)).run()
        if path:
            entry.set_text(path)

    def apply_files(self, model, files):
        for key, field in self.file_entries.items():
            field.set_text(files.get(key, ''))
        if model == 'dpa-4' and Path(files.get('checkpoint', '')).name == 'OC20M.pt2':
            self.device.set_active_id('cpu')

    def model_changed(self, *_):
        from p4vasp.mlip_launcher import backend_of, find_python
        model = self.model.get_active_id()
        backend = backend_of(model)
        fairchem = backend == 'fairchem'
        self.install_box.hide()
        # A hidden single-point, restart or cell choice must not carry over to another model.
        self.advanced.set_expanded(False)
        self.task_choice.set_active_id('oc20')
        self.device.set_active_id('auto')
        self.optimizer.set_active_id('BFGS')
        self.fmax.set_text('0.05')
        self.steps.set_text('500')
        for toggle in (self.cell, self.single, self.restart):
            toggle.set_active(False)
        from p4vasp.mlip_manager import discover_files
        files = discover_files(model, find_python(backend)) if model in CHECKPOINTS else {}
        self.apply_files(model, files)
        self.manager.refresh()
        for key, row in self.file_rows.items():
            visible = model in CHECKPOINTS if key == 'checkpoint' else model == 'alphanet'
            for widget in row:
                widget.set_visible(visible)
        if model in CHECKPOINTS:
            self.file_entries['checkpoint'].set_placeholder_text(' / '.join(CHECKPOINTS[model]))
        self.task_label.set_visible(fairchem)
        self.task_choice.set_visible(fairchem)
        self.changed()

    def changed(self, *_):
        if self.result is not None and self.saved is None:
            self.status.set_text(tr('Save the previous result or enable restart under Advanced.')
                                 if 'frames' in self.result else tr('Enable restart under Advanced to back up the previous result.'))
        elif self.result is not None:
            if isinstance(self.viewer.frames, StepPreview):
                self.viewer.set_frame_data([self.viewer.frames[self.viewer.index]], keep_camera=True)
            self.discard()
            self.result = None
            self.saved = None
            self.log_scroll.update_output(tr('Please pre-relax again.'), None)
        self.set_busy(self.task is not None)

    def structure_input(self):
        from p4vasp.Structure import Structure
        system = self.chosen_system()
        if system is None:
            raise ValueError('Open a structure first, then choose it.')
        structure, description = structure_of(system, self.frame.get_active_id())
        stream = StringIO()
        Structure(structure).write(stream, newformat=1)
        return stream.getvalue(), system, description

    def request(self):
        from p4vasp.mlip_task import options
        inputs = self.structure_input()
        request = options(self.model.get_active_id(), self.task_choice.get_active_id(), self.fmax.get_text(),
                          self.steps.get_text(), self.optimizer.get_active_id(), self.cell.get_active(),
                          self.single.get_active(), self.device.get_active_id(),
                          **{key: entry.get_text().strip() for key, entry in self.file_entries.items()})
        return request, *inputs

    def prepare_first_run(self):
        """Only resume the requested calculation if its input is still current."""
        manager = self.manager
        if not manager.installed and not manager.install.get_sensitive():
            manager.set_expanded(True)
            return
        if manager.installed and (manager.model == 'dpa-3' or
                                  any(e.get_text().strip() for e in self.file_entries.values())):
            manager.set_expanded(True)
            self.advanced.set_expanded(True)
            self.status.set_text(tr('Check the custom model files under Advanced.'))
            return
        if manager.model == 'dpa-4' and self.device.get_active_id() == 'cuda':
            manager.set_expanded(True)
            self.advanced.set_expanded(True)
            self.status.set_text(tr('Select CPU for automatic OC20M setup or choose a CUDA model under Advanced.'))
            return
        poscar, system, _ = self.structure_input()
        def settings():
            return (self.restart.get_active(), self.cell.get_active(), self.single.get_active(),
                    self.fmax.get_text(), self.steps.get_text(), self.optimizer.get_active_id(),
                    self.frame.get_active_id())

        initial = settings()

        def resume():
            try:
                current, selected, _ = self.structure_input()
            except ValueError as error:
                self.status.set_text(str(error))
                return
            if selected is not system or current != poscar or initial != settings():
                self.status.set_text(tr('Input changed during setup. Review it and start pre-relax again.'))
            elif self.file_entries['checkpoint'].get_text():
                self.build()

        manager.start('prepare' if manager.installed else 'install', on_ready=resume)

    # Worker -------------------------------------------------------------------
    def set_busy(self, busy):
        relaxed = self.result is not None and 'frames' in self.result
        self.settings.set_sensitive(not busy)
        self.model.set_sensitive(self.manager.job is None)
        busy = busy or self.manager.job is not None
        self.build_button.set_sensitive(not busy)
        self.cancel_button.set_sensitive(self.task is not None)
        self.save_button.set_sensitive(not busy and relaxed)
        self.open_button.set_sensitive(not busy and self.saved is not None)

    def show_install(self, backend):
        from p4vasp.mlip_task import install_target
        import p4vasp
        target = install_target(backend)
        script = Path(p4vasp.p4vasp_home).resolve()/'install'/'install-mlip.sh'
        if sys.platform != 'win32' and not getattr(sys, 'frozen', False) and script.is_file():
            self.install_caption.set_text(tr('%s missing? Copy this command and run it in your Linux/macOS terminal:') % (
                dict(MODELS).get(self.model.get_active_id(), target)))
            command = 'bash %s %s --cpu' % (shlex.quote(str(script)), target)
            if self.model.get_active_id() in PRESETS and shutil.which('python3.12'):
                command = 'PYTHON=python3.12 ' + command
            self.install_command.set_text(command)
            self.install_command.show()
        else:
            from p4vasp.mlip_launcher import missing_message
            self.install_caption.set_text(missing_message(target))
            self.install_command.hide()
        self.install_caption.show()
        self.install_box.show()

    def build(self, *_):
        from p4vasp.mlip_task import RelaxTask
        if self.task is not None or self.manager.job is not None:
            return None
        if self.result is not None and self.saved is None and not self.restart.get_active():
            self.changed()
            return None
        model = self.model.get_active_id()
        try:
            if model in CHECKPOINTS:
                required = ('checkpoint', 'config') if model == 'alphanet' else ('checkpoint',)
                if not self.manager.installed or not all(self.file_entries[k].get_text().strip() for k in required):
                    return self.prepare_first_run()
            request, poscar, system, description = self.request()
        except ValueError as error:
            self.status.set_text(str(error))
            return None
        self.install_box.hide()
        source_name = str(system.NAME)
        try:
            path = system.PATH
            source_folder = Path(path).absolute() if path else None
        except Exception:
            source_folder = None
        restart = None
        if self.restart.get_active():
            if source_folder is None or not source_folder.is_dir():
                from p4vasp.gtk3.file_dialogs import FolderDialog
                dialog = FolderDialog(self.parent_window(), self.directory or Path.home())
                dialog.dialog.set_title(tr('Calculation folder'))
                selected = dialog.run()
                if not selected:
                    return None
                source_folder = Path(selected)
            restart = (self.result, source_folder)
        self.backend = request['backend']
        self.restart.set_active(False)
        task = RelaxTask(poscar, request, lambda result, error: GLib.idle_add(
            self.finished, task, result, error, source_name, source_folder), restart=restart, live=True)
        self.task = task
        self.started = time.monotonic()
        mode = tr('Single point') if request['single'] else tr('Pre-relax')
        text = tr('Running %s: %s (%s)…') % (request['model'], mode, '%s · %s' % (source_name, description))
        self.log_scroll.update_output(text, None)
        self.previous_view = (self.viewer.frames, self.viewer.index)
        self.viewer.set_frames([(description, parse_poscar(poscar))], keep_camera=True)
        self.input_style = self.viewer.frames[0][1]
        self.status.set_text(tr('Backing up before restart…') if restart else text)
        self.timer = GLib.timeout_add_seconds(1, self.tick, text)
        self.set_busy(True)
        task.start()
        return task

    def show_steps(self, geometry, *, finished=False):
        current = self.viewer.frames
        if not geometry or (not finished and len(geometry) <= len(current)):
            return
        # Follow the growing trajectory unless the user is inspecting an earlier step.
        follow = self.viewer.index == len(current)-1 and not self.viewer.playing
        index = len(geometry)-1 if follow else self.viewer.index
        frames = StepPreview(geometry, self.input_style, finished)
        self.viewer.set_frame_data(frames, index=index, keep_camera=True, growing=True)

    def tick(self, text):
        if self.task is None or not self.alive:
            self.timer = None
            return False
        if self.task.live and self.task.folder:
            try:
                self.show_steps(StepGeometry(self.task.folder, len(self.input_style['positions'])))
            except OSError:
                pass  # worker starting or cancelled
        progress = self.task.progress()
        if progress:
            self.log_scroll.update_output(progress, self.task.folder)
        if self.task.restart and self.task.backup is None:
            text = tr('Backing up before restart…')
        self.status.set_text(tr('%s · %d s') % (text, time.monotonic()-self.started))
        return True

    def finished(self, task, result, error, source_name, source_folder):
        if not self.alive or self.task is not task:
            task.discard()
            if not self.alive:
                self.discard()
            return False
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None
        self.task = None
        previous_view, self.previous_view = self.previous_view, None
        backup = '\n' + tr('Backup: %s') % task.backup if task.backup else ''
        if error:
            self.viewer.set_frame_data(*previous_view, keep_camera=True)
            task.discard()
            previous = self.describe(self.result) + '\n' if self.result else ''
            self.log_scroll.update_output(previous + error + backup, task.folder)
            self.status.set_text(error + backup)
            if MISSING.search(error):
                self.show_install(self.backend)
            self.set_busy(False)
            return False
        self.discard()
        self.saved = None
        self.source_name, self.source_folder = source_name, source_folder
        self.result = result
        progress = task.progress()
        self.log_scroll.update_output(progress + self.describe(result) + backup, task.folder)
        if result['mode'] == 'single point':
            self.viewer.set_frames([(source_name, parse_poscar(result['input_text']))])
            self.status.set_text(tr('Single point done (no files written, no tab opened).'))
        else:
            self.show_steps(result['frames'], finished=True)
            state = tr('Converged') if result['converged'] else \
                tr('Did not converge within %d steps; the structure was written anyway') % result['steps']
            self.status.set_text('%s. %s' % (state, tr('Step or play the relaxation on the right, then save the relaxed POSCAR to a new folder.')))
        self.set_busy(False)
        return False

    def describe(self, result):
        lines = [tr('%s · %d atoms (%d fixed) · %s (%s %s, %s) · %.1f s') % (
            result['formula'], result['natoms'], result['fixed_atoms'], result['model'], result['backend'],
            result.get('backend_version') or '', result['device'], result['seconds'])]
        if result['mode'] == 'single point':
            lines.append(tr('Single point: E = %.6f eV, max force %.4f eV/Å') % (result['e_eV'], result['fmax_eV_per_A']))
            lines.append(tr('Force-field energies are not VASP energies.'))
            return '\n'.join(lines)
        state = tr('Converged') if result['converged'] else tr('Not converged')
        lines.append(tr('%s: %d steps, E %.6f → %.6f eV, max force %.4f → %.4f eV/Å (target %g)') % (
            state, result['steps'], result['e_initial_eV'], result['e_final_eV'], result['fmax_initial_eV_per_A'],
            result['fmax_final_eV_per_A'], result['fmax_target_eV_per_A']))
        if result.get('cell_relaxed') and result.get('volume_A3'):
            lines.append(tr('The cell was relaxed too; volume %.2f Å³') % result['volume_A3'])
        lines.append(tr('Force-field energies are not VASP energies; use only the relaxed structure.'))
        return '\n'.join(lines)

    def cancel(self, *_):
        if self.task is not None:
            self.task.cancel()
            self.cancel_button.set_sensitive(False)
            self.status.set_text('Cancelling the pre-relaxation…')

    def discard(self):
        """Remove the scratch folder of the previous result."""
        if self.result and self.result.get('folder'):
            shutil.rmtree(self.result['folder'], ignore_errors=True)

    # Output -------------------------------------------------------------------
    def save(self, *_):
        from p4vasp.ase_neb import write_folders
        from p4vasp.gtk3.single_atom import InputFolderDialog
        from p4vasp.mlip_task import save_contents
        if self.result is None or 'frames' not in self.result:
            return None
        try:
            contents = save_contents(self.result)
        except OSError as error:
            self.status.set_text(tr('The temporary result is gone: %s Please pre-relax again.') % (error.strerror or error))
            return None
        parent = self.directory or self.source_folder or Path.home()
        output = InputFolderDialog(self.parent_window(), 'relax', parent, title=tr('Save pre-relax result'),
                                   folder_name='%s_mlip' % safe_name(self.source_name),
                                   summary=tr('Creates a folder with the relaxed POSCAR, the original POSCAR_initial, the trajectory and the record (%s).') % self.result['model'],
                                   writer=lambda folder, name: write_folders(contents, folder, name),
                                   action_label='Save').run()
        if output is not None:
            self.saved = Path(output)
            self.directory = self.saved.parent
            self.status.set_text(tr('Wrote POSCAR (relaxed), POSCAR_initial, relax_mlip.traj and relax_mlip.json in %s. Add INCAR, KPOINTS and POTCAR, then continue relaxing with VASP.') % output)
            self.set_busy(False)
        return output

    def open_saved(self, *_):
        if self.saved is None:
            return
        from p4vasp.applet import getAppletFrame
        frame = getAppletFrame()
        if frame is None or not hasattr(frame, 'openDroppedPaths'):
            self.status.set_text('Open %s with File › Open.' % (self.saved/'POSCAR'))
            return
        frame.openDroppedPaths([str(self.saved/'POSCAR')])
        self.status.set_text('Opened %s in the Structures list.' % (self.saved/'POSCAR'))

    def parent_window(self):
        window = self.get_toplevel()
        return window if isinstance(window, Gtk.Window) else None

    def destroyed(self, *_):
        self.alive = False
        self.manager.cancel()
        self.viewer.stop()
        if self.task is not None:
            self.task.cancel()
        else:
            self.discard()
