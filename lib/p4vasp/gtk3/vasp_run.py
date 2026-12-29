"""VASP sidebar: local settings, input checks, process output and structure preview."""
from pathlib import Path
import shlex

from p4vasp import vasp_run as runner
from p4vasp.gtk3 import Gtk, GLib
from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog, entry, error_label
from p4vasp.gtk3.neb import NebViewer, parse_poscar


class VaspRunPage(Gtk.Paned):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.alive = True
        self.preview_stamp = None
        self.reported_exit = None
        self.last_output = None
        self.session = runner.SESSION
        saved = runner.load_settings()
        if self.session.folder:
            saved['folder'] = str(self.session.folder)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_border_width(10)
        intro = error_label()
        intro.set_text('Run a local VASP calculation using your installed executable and prepared input files.')
        left.add(intro)
        self.fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.add(self.fields)
        self.folder = self.path_row('Calculation folder', saved['folder'], self.browse_folder)
        current = Gtk.Button(label='Use current structure folder')
        current.connect('clicked', self.use_current)
        self.fields.add(current)
        self.program = self.path_row('VASP executable / Run-VASP.cmd', saved['program'] or runner.detect_program(), self.browse_program)
        detect = Gtk.Button(label='Detect VASP')
        detect.connect('clicked', lambda *_: self.program.set_text(runner.detect_program()))
        self.fields.add(detect)
        self.variant = Gtk.ComboBoxText()
        for key, text in (('std', 'Standard (std)'), ('gam', 'Gamma only (gam)'), ('ncl', 'Noncollinear / SOC (ncl)')):
            self.variant.append(key, text)
        self.variant.set_active_id(saved['variant'])
        self.add_field('Variant', self.variant)
        self.ranks = Gtk.SpinButton.new_with_range(1, 4096, 1)
        self.ranks.set_value(saved['ranks'])
        self.add_field('MPI processes', self.ranks)
        self.threads = Gtk.SpinButton.new_with_range(1, 256, 1)
        self.threads.set_value(saved['threads'])
        self.add_field('Threads per process', self.threads)
        self.mpi = self.path_row('MPI executable (native runs with >1 process)', saved['mpi'], self.browse_mpi)
        hint = error_label()
        hint.set_text('Run-VASP.cmd configures bundled Intel MPI and uses one thread per process; the MPI path above is ignored for this launcher.')
        self.fields.add(hint)
        self.restart = Gtk.CheckButton(label='Allow restart here (existing results may be replaced)')
        self.fields.add(self.restart)
        self.actions = Gtk.Box(spacing=6)
        self.check = self.action('Check inputs', self.check_inputs)
        self.run_button = self.action('Run', self.run)
        self.save_button = self.action('Save settings', self.save)
        left.add(self.actions)
        self.stop_button = Gtk.Button(label='Stop after ionic step')
        self.stop_button.connect('clicked', self.stop)
        left.add(self.stop_button)
        self.open_button = Gtk.Button(label='Open results in p4vasp')
        self.open_button.connect('clicked', self.open_results)
        left.add(self.open_button)
        self.status = error_label()
        self.status.set_selectable(True)
        left.add(self.status)
        self.summary = error_label()
        self.summary.set_selectable(True)
        left.add(self.summary)
        note = error_label()
        note.set_text('Jobs continue when changing pages. Stop writes STOPCAR; VASP stops at the next ionic step. Output and a launch record remain in the calculation folder. VASP is not bundled.')
        left.add(note)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(left)
        self.pack1(scroll, resize=False, shrink=True)
        self.set_position(400)

        right = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.viewer = NebViewer()
        right.pack1(self.viewer, resize=True, shrink=True)
        logs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        logs.add(Gtk.Label(label='VASP output (last 64 KiB)', xalign=0))
        self.output = Gtk.TextView(editable=False, cursor_visible=True)
        self.output.set_monospace(True)
        self.output.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        log_scroll = Gtk.ScrolledWindow()
        log_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        log_scroll.add(self.output)
        logs.pack_start(log_scroll, True, True, 0)
        right.pack2(logs, resize=True, shrink=True)
        right.set_position(370)
        self.pack2(right, resize=True, shrink=True)
        self.connect('destroy', self.destroyed)
        self.refresh()
        self.timer = GLib.timeout_add(1000, self.refresh)

    def action(self, label, callback):
        button = Gtk.Button(label=label)
        button.connect('clicked', callback)
        self.actions.add(button)
        return button

    def add_field(self, title, widget):
        self.fields.add(Gtk.Label(label=title, xalign=0))
        self.fields.add(widget)

    def path_row(self, title, text, callback):
        row = Gtk.Box(spacing=4)
        field = entry(text)
        row.pack_start(field, True, True, 0)
        browse = Gtk.Button(label='Browse…')
        browse.connect('clicked', callback)
        row.add(browse)
        self.add_field(title, row)
        return field

    def parent_window(self):
        top = self.get_toplevel()
        return top if isinstance(top, Gtk.Window) else None

    def browse_folder(self, *_):
        try:
            start = runner.local_path(self.folder.get_text())
        except (ValueError, OSError):
            start = Path.home()
        selected = FolderDialog(self.parent_window(), start).run()
        if selected:
            self.folder.set_text(str(selected))
            self.preview_stamp = None
            self.refresh()

    def browse(self, field):
        selected = CompactFileDialog(self.parent_window(), Path.home(), 'Choose executable').run()
        if selected:
            field.set_text(str(selected))

    def browse_program(self, *_): self.browse(self.program)
    def browse_mpi(self, *_): self.browse(self.mpi)

    def use_current(self, *_):
        from p4vasp.SystemPM import getCurrentSystemPM
        system = getCurrentSystemPM()
        if system is not None and system.PATH:
            self.folder.set_text(str(system.PATH))
            self.preview_stamp = None
            self.refresh()

    def settings(self):
        return dict(program=self.program.get_text().strip(), mpi=self.mpi.get_text().strip(),
                    folder=self.folder.get_text().strip(), variant=self.variant.get_active_id(),
                    ranks=self.ranks.get_value_as_int(), threads=self.threads.get_value_as_int())

    def save(self, *_):
        try:
            runner.save_settings(self.settings())
            self.status.set_text('Settings saved for this user.')
        except (ValueError, OSError) as error:
            self.status.set_text(str(error))

    def check_inputs(self, *_):
        try:
            folder, argv, _env = runner.preflight(self.folder.get_text(), self.settings(), self.restart.get_active())
            command = shlex.join(argv) if '-EncodedCommand' not in argv else (
                self.program.get_text() + ' ' + self.variant.get_active_id() + ' ' + str(self.ranks.get_value_as_int()) + ' (Windows launcher)')
            self.status.set_text('Input files and launcher found. Numerical settings have not been validated.\n' + command)
            self.preview(folder)
        except (ValueError, OSError, RuntimeError) as error:
            self.status.set_text(str(error))

    def run(self, *_):
        try:
            runner.save_settings(self.settings())
            self.session.start(self.folder.get_text(), self.settings(), self.restart.get_active())
            self.status.set_text('VASP started. A zero exit code alone does not establish convergence.')
            self.refresh()
        except (ValueError, OSError, RuntimeError) as error:
            self.status.set_text(str(error))

    def stop(self, *_):
        try:
            self.session.stop()
            self.status.set_text('STOPCAR written. Waiting for VASP to finish the ionic step.')
        except (ValueError, OSError) as error:
            self.status.set_text(str(error))

    def preview(self, folder):
        for name in ('CONTCAR', 'POSCAR'):
            path = folder/name
            try:
                stat = path.stat()
                if not 0 < stat.st_size < 8*1024*1024:
                    continue
                stamp = (str(path), stat.st_mtime_ns, stat.st_size)
                if stamp == self.preview_stamp:
                    return
                structure = parse_poscar(path.read_text(encoding='utf-8'))
                if not len(structure):
                    continue
                self.viewer.set_frames([(name, structure)], keep_camera=bool(self.preview_stamp))
                self.preview_stamp = stamp
                return
            except (OSError, ValueError, IndexError, KeyError, TypeError):
                continue  # VASP may still be writing CONTCAR; retain the last valid view.

    def refresh(self):
        if not self.alive:
            return False
        code = self.session.poll()
        running = self.session.process is not None and code is None
        self.fields.set_sensitive(not running)
        self.run_button.set_sensitive(not running)
        self.check.set_sensitive(not running)
        self.stop_button.set_sensitive(running and 'stop_requested' not in self.session.details)
        self.open_button.set_sensitive(self.session.folder is not None and not running)
        try:
            folder = self.session.folder if running else runner.local_path(self.folder.get_text())
            self.preview(folder)
            if self.session.process is not None:
                self.summary.set_text(('Running' if running else 'Finished · exit code ' + str(code)) +
                                      '\n' + str(self.session.folder) + '\nLog: ' + str(self.session.log))
                output = self.session.tail()
                if output != self.last_output:
                    self.output.get_buffer().set_text(output)
                    self.last_output = output
                ended = (str(self.session.log), code)
                if not running and self.reported_exit != ended:
                    self.reported_exit = ended
                    self.status.set_text('VASP process finished. Inspect convergence in OUTCAR/OSZICAR.' if code == 0
                                         else 'VASP exited with code ' + str(code) + '. See the output log.')
        except (OSError, ValueError):
            pass
        return True

    def open_results(self, *_):
        from p4vasp.applet import getAppletFrame
        folder = self.session.folder
        for name in ('vasprun.xml', 'CONTCAR', 'OUTCAR'):
            if folder and (folder/name).is_file() and (folder/name).stat().st_size:
                frame = getAppletFrame()
                if frame:
                    frame.openDroppedPaths([str(folder/name)])
                return
        self.status.set_text('No nonempty result file is available.')

    def destroyed(self, *_):
        self.alive = False
        GLib.source_remove(self.timer)
        self.viewer.stop()
