"""Review local inputs and start a user-supplied VASP executable."""
from io import StringIO
from pathlib import Path
import sys

from p4vasp import general_settings, vasp_run
from p4vasp.applet import getAppletFrame
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3 import Gtk, GLib
from p4vasp.gtk3.analysis_hub import system_folder
from p4vasp.gtk3.file_dialogs import CompactFileDialog, FolderDialog, entry, error_label
from p4vasp.gtk3.structure_view import StructureView, structure_data
from p4vasp.i18n import tr
from p4vasp.Selection import Selection
from p4vasp.Structure import Structure


class RunApplet(Applet):
    menupath = None
    showmode = Applet.EMBEDDED_ONLY_MODE

    def __init__(self):
        super().__init__()
        self.name = 'Run'
        self.gladefile = 'run.glade'
        self.gladename = 'applet_frame'
        self.page = None

    def initUI(self):
        frame = getAppletFrame()
        if not hasattr(frame, 'run_session'):
            frame.run_session = vasp_run.RunSession()
        self.page = RunPage(frame.run_session)
        self.xml.get_widget('run_host').pack_start(self.page, True, True, 0)
        self.panel.show_all()
        self.page.refresh()

    def reload_run_settings(self):
        self.page.load_settings()


class RunPage(Gtk.Box):
    def __init__(self, session):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.set_border_width(12)
        self.session = session
        self.folder = session.folder
        self.selected = None
        self.files = {}
        top = Gtk.Box(spacing=8)
        self.pack_start(top, False, False, 0)
        heading = Gtk.Label()
        heading.set_markup('<b>'+tr('Run VASP')+'</b>')
        top.pack_start(heading, False, False, 0)
        self.path = entry(self.folder or '')
        self.path.set_editable(False)
        self.path.set_placeholder_text('Choose a calculation folder')
        top.pack_start(self.path, True, True, 0)
        self.choose = Gtk.Button(label='Choose folder…')
        self.choose.connect('clicked', self.browse)
        top.pack_start(self.choose, False, False, 0)
        reload_button = Gtk.Button(label='Refresh')
        reload_button.connect('clicked', self.refresh)
        top.pack_start(reload_button, False, False, 0)

        body = Gtk.Box(spacing=12)
        self.pack_start(body, True, True, 0)
        left = Gtk.ScrolledWindow()
        left.set_size_request(150, -1)
        left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.program = Gtk.Button(label='VASP path…')
        self.program.connect('clicked', self.choose_program)
        self.program_path = Gtk.Label(xalign=0)
        self.program_path.set_ellipsize(2)  # Keep both the beginning and the filename.
        self.program_path.set_max_width_chars(16)
        self.program_path.set_selectable(True)
        self.program_path.get_style_context().add_class('dim-label')
        left.add(self.buttons)
        body.pack_start(left, False, False, 0)
        preview = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        body.pack_start(preview, True, True, 0)
        self.view = StructureView(self, editable=False, selected=Selection())
        self.view.default_zoom = 1.0
        self.view.set_no_show_all(True)
        preview.pack1(self.view, True, True)
        self.text = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
                                 left_margin=10, right_margin=10, top_margin=8)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.text)
        preview.pack2(scroll, True, True)
        preview.set_position(220)

        self.notice = error_label()
        self.notice.set_selectable(True)
        self.pack_start(self.notice, False, False, 0)
        help_text, url = vasp_run.mpi_help(sys.platform)
        self.help = Gtk.Box(spacing=8)
        label = error_label()
        label.set_text(' '.join((tr('Use the MPI runtime matching your VASP build.'), tr(help_text),
                                 tr('Or choose 1 core for a standalone executable.'))))
        label.set_selectable(True)
        self.help.pack_start(label, True, True, 0)
        self.help.pack_start(Gtk.LinkButton.new_with_label(url, 'MPI installation'), False, False, 0)
        self.help.show_all()
        self.help.set_no_show_all(True)
        self.pack_start(self.help, False, False, 0)

        actions = Gtk.Box(spacing=8)
        self.pack_start(actions, False, False, 0)
        settings = Gtk.Button(label='Run settings…')
        settings.connect('clicked', self.settings)
        actions.pack_start(settings, False, False, 0)
        self.start = Gtk.Button(label='Start')
        self.start.get_style_context().add_class('suggested-action')
        self.start.set_size_request(100, -1)
        self.start.connect('clicked', self.launch)
        actions.pack_end(self.start, False, False, 0)
        self.cores = Gtk.SpinButton.new_with_range(1, vasp_run.MAX_CORES, 1)
        self.cores.set_tooltip_text('MPI processes, one thread each')
        actions.pack_end(self.cores, False, False, 0)
        actions.pack_end(Gtk.Label(label='Cores'), False, False, 0)
        self.cores.connect('value-changed', self.check)
        self.timer = None
        self.connect('destroy', self.cleanup)
        self.load_settings()

    def choose_program(self, *_):
        from p4vasp.resource_data import ResourceStore
        previous = self.config.get('vasp_executable', '')
        folder = Path(previous).parent
        path = CompactFileDialog(self.get_toplevel(), folder if folder.is_absolute() and folder.is_dir()
                                 else Path.home(), 'Choose VASP.exe').run()
        if not path:
            return
        try:
            path = vasp_run.executable(path, 'VASP.exe')
            if path != previous:
                general_settings.save(ResourceStore(), {'vasp_executable': path})
        except Exception as error:
            self.notice.set_text(str(error))
            return
        dialog = getattr(getAppletFrame(), '_settings_dialog', None)
        if dialog is not None:
            dialog.general.executables['vasp_executable'].set_text(path)
        self.config = general_settings.load()
        self.check()

    def settings(self, *_):
        dialog = getAppletFrame().show_settings(page='general')
        dialog.general.vasp_cores.grab_focus()

    def load_settings(self):
        self.config = general_settings.load()
        self.cores.set_value(self.session.cores if self.session.running() else
                             self.config.get('vasp_cores', vasp_run.DEFAULT_CORES))
        self.check()

    def browse(self, *_):
        initial = self.folder or system_folder(getattr(getAppletFrame().embedded_applet, 'system', None))
        if not initial or not Path(initial).is_dir():
            initial = Path.home()
        chooser = FolderDialog(self.get_toplevel(), str(initial))
        chooser.dialog.set_title('Choose calculation folder')
        folder = chooser.run()
        if folder:
            self.set_folder(Path(folder))

    def set_folder(self, folder):
        if self.session.running():
            return
        self.session.folder = self.folder = folder
        self.session.log = self.session.process = None
        self.path.set_text(str(folder))
        self.path.set_tooltip_text(str(folder))
        self.selected = None
        self.refresh()

    def refresh(self, *_):
        for child in self.files.values():
            child.destroy()
        self.files.clear()
        names = list(vasp_run.INPUTS)
        if self.folder:
            try:
                names.extend(sorted(p.name for p in self.folder.iterdir()
                                    if p.is_file() and p.name not in vasp_run.INPUTS and not p.name.startswith('.')))
            except OSError as error:
                self.notice.set_text(str(error))
                self.start.set_sensitive(False)
                self.view.hide()
                self.text.get_buffer().set_text('')
                return
        for name in names:
            button = Gtk.ToggleButton()
            label = Gtk.Label(label=name)
            label.set_max_width_chars(16)
            label.set_ellipsize(3)
            button.add(label)
            button.set_tooltip_text(name)
            button.set_sensitive(bool(self.folder and (self.folder/name).is_file()))
            button.connect('clicked', self.inspect, name)
            self.buttons.pack_start(button, False, False, 0)
            self.files[name] = button
            if name == 'POTCAR':
                for widget in (self.program, self.program_path):
                    if widget.get_parent() is not None:
                        self.buttons.remove(widget)
                    self.buttons.pack_start(widget, False, False, 0)
        self.buttons.show_all()
        first = next((n for n, b in self.files.items() if b.get_sensitive()), None)
        if first:
            self.inspect(None, self.selected if self.selected in names and self.files[self.selected].get_sensitive() else first)
        else:
            self.view.hide()
            self.text.get_buffer().set_text('Choose a folder containing VASP inputs.' if not self.folder else 'No files found.')
        self.check()

    def inspect(self, button, name):
        if getattr(self, '_selecting', False):
            return
        self._selecting = True
        for key, item in self.files.items():
            item.set_active(key == name)
        self._selecting = False
        self.selected = name
        self.view.hide()
        text = ''
        try:
            text = vasp_run.preview(self.folder/name)
            if name in ('POSCAR', 'CONTCAR'):
                structure = Structure()
                structure.read(StringIO(text))
                self.view.selected.setSelection([])
                self.view.set_data(structure_data(structure))
                self.view.show()
        except Exception as error:
            text = 'Preview unavailable: %s\n\n%s' % (error, text)
        self.text.get_buffer().set_text(text)

    def editable_source(self):
        return None

    def notifyAtomSelection(self, *_):
        self.view.queue_draw()

    def check(self, *_):
        running = self.session.running()
        self.program.set_sensitive(not running)
        try:
            path = vasp_run.executable(self.config.get('vasp_executable'), 'VASP.exe')
        except ValueError:
            path = self.config.get('vasp_executable') or tr('Not set')
        self.program_path.set_text(path)
        self.program_path.set_tooltip_text(path)
        self.program.set_tooltip_text(path)
        self.choose.set_sensitive(not running)
        self.cores.set_sensitive(not running)
        self.start.set_sensitive(False)
        self.help.hide()
        if running:
            self.notice.set_text('Running · PID %d · Output: %s' % (self.session.process.pid, self.session.log.name))
            if self.timer is None:
                self.timer = GLib.timeout_add(750, self.poll)
            return
        cores = self.cores.get_value_as_int()
        issues = []
        if not self.folder:
            issues.append(tr('Choose a calculation folder.'))
        else:
            try:
                missing = vasp_run.missing_inputs(self.folder)
                if missing:
                    issues.append(tr('Missing, empty or unreadable: ')+', '.join(missing))
            except (OSError, ValueError) as error:
                issues.append(tr(str(error)))
        for key, name in [('vasp_executable', 'VASP.exe'), ('mpi_executable', 'mpiexec')]:
            if key == 'mpi_executable' and cores == 1:
                continue
            try:
                vasp_run.executable(self.config.get(key), name)
            except ValueError as error:
                issues.append(tr(str(error)))
                if key == 'mpi_executable':
                    self.help.show()
        self.start.set_sensitive(not issues)
        note = ' '.join(issues) or 'Ready · '+ ' '.join(vasp_run.command(self.config, cores))
        if self.session.process:
            note = 'Exit code %d · Output: %s\n%s' % (self.session.process.returncode, self.session.log.name, note)
        self.notice.set_text(note)

    def launch(self, *_):
        self.check()
        if not self.start.get_sensitive():
            return
        if any((self.folder/name).exists() for name in vasp_run.RESULTS):
            dialog = Gtk.MessageDialog(transient_for=self.get_toplevel(), modal=True,
                                       message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.OK_CANCEL,
                                       text='VASP may overwrite existing calculation results.')
            dialog.format_secondary_text(str(self.folder))
            dialog.set_default_response(Gtk.ResponseType.CANCEL)
            response = dialog.run()
            dialog.destroy()
            if response != Gtk.ResponseType.OK:
                return
        try:
            self.session.start(self.folder, self.config, self.cores.get_value_as_int())
        except (OSError, ValueError) as error:
            self.notice.set_text('Could not start VASP: '+str(error))
            return
        self.refresh()

    def poll(self):
        if self.session.running():
            return True
        self.timer = None
        self.refresh()
        return False

    def cleanup(self, *_):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None
