"""VASP sidebar: local settings, input checks, process output and structure preview."""
from pathlib import Path, PureWindowsPath
import os
import shlex
import threading

from p4vasp import vasp_run as runner, vasp_playback
from p4vasp.i18n import tr
from p4vasp.gtk3 import Gtk, GLib
from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog, entry, error_label
from p4vasp.gtk3.calculation_output import CalculationOutput
from p4vasp.gtk3.neb import NebViewer, parse_poscar


class VaspRunPage(Gtk.Paned):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.alive = True
        self.preview_stamp = None
        self.reported_exit = None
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
        label = 'VASP executable / Run-VASP.cmd' if runner.WINDOWS else 'VASP executable / run-vasp'
        self.program = self.path_row(label, saved['program'] or runner.detect_program(), self.browse_program)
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
        self.thread_fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.thread_fields.add(Gtk.Label(label='Threads per process', xalign=0))
        self.thread_fields.add(self.threads)
        self.fields.add(self.thread_fields)
        self.mpi_options = Gtk.Expander()
        row, self.mpi = self.path_controls(saved['mpi'], self.browse_mpi)
        self.mpi_options.add(row)
        self.fields.add(self.mpi_options)
        self.launch_hint = error_label()
        self.fields.add(self.launch_hint)
        for widget in (self.thread_fields, self.mpi_options, self.launch_hint):
            widget.show_all()
            widget.set_no_show_all(True)
        self.mpi.connect('changed', self.update_mpi_hint)
        self.program.connect('changed', self.update_launcher)
        self.ranks.connect('value-changed', self.update_launcher)
        self.update_launcher()
        self.restart = Gtk.CheckButton(label='Allow restart (back up first)')
        self.restart.get_child().set_line_wrap(True)
        self.restart.get_child().set_max_width_chars(36)
        self.fields.add(self.restart)
        self.folder.connect('changed', lambda *_: self.restart.set_active(False))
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
        # A shrinking first pane moves the form left of its viewport in GTK3.
        # Respect both panes' minimum widths, as in the MLIP and NEB pages.
        self.pack1(scroll, resize=False, shrink=False)
        self.set_position(400)

        right = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.viewer = NebViewer()
        self.viewer.loop.set_sensitive(False)
        right.pack1(self.viewer, resize=True, shrink=True)
        logs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        logs.add(Gtk.Label(label='VASP output (last 64 KiB)', xalign=0))
        self.log_scroll = CalculationOutput()
        self.output = self.log_scroll.output
        logs.pack_start(self.log_scroll, True, True, 0)
        right.pack2(logs, resize=True, shrink=True)
        right.set_position(370)
        self.pack2(right, resize=True, shrink=False)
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

    def path_controls(self, text, callback):
        row = Gtk.Box(spacing=4)
        field = entry(text)
        field.set_tooltip_text(text or None)
        field.connect('changed', lambda w: w.set_tooltip_text(w.get_text() or None))
        row.pack_start(field, True, True, 0)
        browse = Gtk.Button(label='Browse…')
        browse.connect('clicked', callback)
        row.add(browse)
        return row, field

    def path_row(self, title, text, callback):
        row, field = self.path_controls(text, callback)
        self.add_field(title, row)
        return field

    def wrapped(self):
        program = self.program.get_text().strip()
        return runner.linux_wrapper(program) or PureWindowsPath(program).name.casefold() == 'run-vasp.cmd'

    def update_launcher(self, *_):
        wrapped = self.wrapped()
        parallel = not wrapped and self.ranks.get_value_as_int() > 1
        self.thread_fields.set_visible(not wrapped)
        self.mpi_options.set_visible(parallel)
        self.launch_hint.set_visible(wrapped or parallel)
        if runner.linux_wrapper(self.program.get_text().strip()):
            self.launch_hint.set_text(tr('run-vasp sets up MPI and uses one thread per process.'))
        elif wrapped:
            self.launch_hint.set_text(tr('Run-VASP.cmd uses its own Intel MPI and one thread per process.'))
        elif parallel:
            detected = runner.detect_mpi()
            self.mpi.set_placeholder_text(detected)
            self.mpi_options.set_label(tr('MPI executable'))
            self.mpi_options.set_expanded(bool(self.mpi.get_text().strip()) or not detected)
            self.mpi_options.set_tooltip_text(detected or None)
            self.update_mpi_hint()

    def update_mpi_hint(self, *_):
        if not self.mpi_options.get_visible():
            return
        manual = self.mpi.get_text().strip()
        detected = self.mpi.get_placeholder_text()
        if manual:
            self.launch_hint.set_text(tr('Selected MPI: %s') % manual)
        elif detected:
            self.launch_hint.set_text(tr('Automatic MPI: %s') % detected)
        else:
            self.launch_hint.set_text(tr('Choose a compatible MPI executable or use one MPI process.'))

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

    def preferences(self):
        return dict(program=self.program.get_text().strip(), mpi=self.mpi.get_text().strip(),
                    folder=self.folder.get_text().strip(), variant=self.variant.get_active_id(),
                    ranks=self.ranks.get_value_as_int(), threads=self.threads.get_value_as_int())

    def settings(self):
        # Match the actual launch, without discarding saved native preferences.
        settings = self.preferences()
        if self.wrapped():
            settings.update(threads=1, mpi='')
        elif settings['ranks'] == 1:
            settings['mpi'] = ''
        elif not settings['mpi']:
            settings['mpi'] = runner.detect_mpi()
        return settings

    def save(self, *_):
        try:
            runner.save_settings(self.preferences())
            self.status.set_text('Settings saved for this user.')
        except (ValueError, OSError) as error:
            self.status.set_text(str(error))

    def check_inputs(self, *_):
        try:
            folder, argv, env = runner.preflight(self.folder.get_text(), self.settings(), self.restart.get_active())
            command = shlex.join(argv) if '-EncodedCommand' not in argv else (
                self.program.get_text() + ' ' + self.variant.get_active_id() + ' ' + str(self.ranks.get_value_as_int()) + ' (Windows launcher)')
            if argv[:2] == ['/bin/bash', '-c']:
                command = 'source ' + shlex.quote(argv[4]) + ' --force && ' + shlex.join(argv[5:])
            if env.get('LD_LIBRARY_PATH') != os.environ.get('LD_LIBRARY_PATH'):
                command += '\nLD_LIBRARY_PATH=' + env['LD_LIBRARY_PATH']
            self.status.set_text('Input files and launcher found. Numerical settings have not been validated.\n' + command)
            self.preview(folder)
        except (ValueError, OSError, RuntimeError) as error:
            self.status.set_text(str(error))

    def run(self, *_):
        if self.session.preparing or self.session.running():
            return
        try:
            runner.save_settings(self.preferences())
            folder, settings = self.folder.get_text(), self.settings()
            if self.restart.get_active():
                self.session.preparing = True
                self.restart.set_active(False)
                self.refresh()
                try:
                    threading.Thread(target=self.restart_worker, args=(folder, settings), daemon=True).start()
                except RuntimeError as error:
                    self.restart_finished(str(error))
                return
            self.session.start(folder, settings)
            self.status.set_text('VASP started. A zero exit code alone does not establish convergence.')
            self.refresh()
        except (ValueError, OSError, RuntimeError) as error:
            self.status.set_text(str(error))

    def restart_worker(self, folder, settings):
        error = None
        try:
            self.session.start(folder, settings, restart=True)
        except Exception as exc:
            error = str(exc)
        GLib.idle_add(self.restart_finished, error)

    def restart_finished(self, error):
        self.session.preparing = False
        self.session.restart_message = error or ''
        self.refresh()

    def stop(self, *_):
        try:
            self.session.stop()
            self.status.set_text('STOPCAR written. Waiting for VASP to finish the ionic step.')
        except (ValueError, OSError) as error:
            self.status.set_text(str(error))

    def preview(self, folder):
        running = self.session.running()
        files = runner.preview_files(folder)
        if folder == self.session.folder:
            # Do not play stale results left behind by a restart.
            for name, old in self.session.previous_files.items():
                if name != 'POSCAR' and files.get(name) == old:
                    del files[name]
        if running:
            files.pop('XDATCAR', None)
            files.pop('vasprun.xml', None)
        stamp = (folder, running, files)
        if stamp == self.preview_stamp:
            return
        same_folder = self.preview_stamp is not None and self.preview_stamp[0] == folder
        self.preview_stamp = stamp
        endpoints = []
        for name in ('POSCAR', 'CONTCAR'):
            if name not in files or files[name][1] >= 8*1024*1024:
                continue
            try:
                structure = parse_poscar((folder/name).read_text(encoding='utf-8'))
                data = vasp_playback.geometry(structure)
            except vasp_playback.READ_ERRORS:
                continue
            if endpoints and (running or data == endpoints[0][2] or len(structure) != len(endpoints[0][1])):
                endpoints.clear()
            endpoints.append((name, structure, data))
        if not endpoints:
            if not same_folder:
                self.viewer.set_frames([])
                self.viewer.loop.set_sensitive(False)
                self.viewer.label.set_text(tr('No structure loaded.'))
            return
        self.viewer.set_frames([(name, structure) for name, structure, _ in endpoints],
                               index=len(endpoints)-1, keep_camera=same_folder)
        self.viewer.loop.set_sensitive(len(endpoints) > 1)
        paths = {name: folder/name for name in ('XDATCAR', 'vasprun.xml') if name in files}
        if paths:
            threading.Thread(target=self.load_steps, args=(stamp, paths, endpoints[0][1]),
                             daemon=True).start()

    def load_steps(self, stamp, paths, template):
        steps = vasp_playback.trajectory(paths, template)
        if steps:
            GLib.idle_add(self.display_steps, stamp, steps)

    def display_steps(self, stamp, steps):
        if not self.alive or self.preview_stamp is not stamp or self.session.running():
            return False
        style = self.viewer.frames[0][1]
        frames = [(label, dict(style, positions=positions, cell=cell))
                  for label, (positions, cell) in steps]
        self.viewer.set_frame_data(frames, index=len(frames)-1, keep_camera=True)
        self.viewer.loop.set_sensitive(True)
        return False

    def refresh(self):
        if not self.alive:
            return False
        if self.session.preparing:
            for widget in (self.fields, self.run_button, self.check, self.stop_button, self.open_button):
                widget.set_sensitive(False)
            self.status.set_text(tr('Backing up before restart…'))
            return True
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
                                      '\n' + str(self.session.folder) + '\nLog: ' + str(self.session.log) +
                                      ('\n' + tr('Backup: %s') % self.session.details['backup']
                                       if self.session.details.get('backup') else ''))
                output = self.session.tail()
                self.log_scroll.update_output(output, self.session.log)
                ended = (str(self.session.log), code)
                if not running and self.reported_exit != ended:
                    self.reported_exit = ended
                    missing = runner.missing_runtime(output) if code else None
                    if missing and missing.startswith(('libmkl', 'libifcore', 'libiomp', 'libimf')):
                        self.status.set_text(tr('Cannot load %s. Check the matching Intel runtime and start p4v from a oneAPI shell.') % missing)
                    elif missing:
                        self.status.set_text(tr('Cannot load %s. Check LD_LIBRARY_PATH before starting p4v.') % missing)
                    else:
                        self.status.set_text('VASP process finished. Inspect convergence in OUTCAR/OSZICAR.' if code == 0
                                             else 'VASP exited with code ' + str(code) + '. See the output log.')
        except (OSError, ValueError):
            pass
        if self.session.restart_message is not None:
            if self.session.restart_message:
                self.status.set_text(self.session.restart_message)
            elif running:
                self.status.set_text('VASP started. A zero exit code alone does not establish convergence.')
            self.session.restart_message = None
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
