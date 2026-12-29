"""Model setup for the selected AI pre-relax model."""
import os
import threading

from p4vasp import mlip_manager as manager
from p4vasp.gtk3 import Gtk, GLib
from p4vasp.gtk3.file_dialogs import error_label
from p4vasp.i18n import tr
from p4vasp.mlip_launcher import backend_of, find_python, ENVIRONMENTS
from p4vasp.mlip_models import CHECKPOINTS


def button(label, action):
    widget = Gtk.Button(label=label)
    widget.connect('clicked', lambda *_: action())
    return widget


def line(*children):
    box = Gtk.Box(spacing=6)
    for widget in children:
        stretch = isinstance(widget, (Gtk.Entry, Gtk.Label))
        box.pack_start(widget, stretch, stretch, 0)
    return box


def note(text):
    label = error_label()
    label.set_text(tr(text))
    return label


class ModelManager(Gtk.Expander):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.job = None
        self.connect('notify::expanded', self.on_expand)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        body.set_border_width(6)
        self.add(body)
        self.status = error_label()
        self.status.set_selectable(True)
        self.stop = button('Cancel', self.cancel)
        self.stop.set_no_show_all(True)
        self.spinner = Gtk.Spinner()
        self.spinner.set_no_show_all(True)
        body.add(line(self.spinner, self.status, self.stop))
        self.controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        body.add(self.controls)
        self.path = Gtk.Entry(editable=False, width_chars=12)
        self.check = button('Check', lambda: self.start('verify'))
        self.forget = button('Reset', self.reset)
        self.forget.set_tooltip_text('Clear the saved interpreter without deleting files')
        self.current = line(self.path, self.check, self.forget)
        self.controls.add(self.current)

        self.setup = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.python = Gtk.Entry(width_chars=12)
        self.python.set_placeholder_text('Python 3.12')
        self.setup.add(note('Select a trusted Python 3.12 for installation or an existing model Python.'))
        self.setup.add(line(self.python, button('Browse…', lambda: page.choose_file(None, self.python, 'Python'))))
        self.cpu = Gtk.CheckButton(label='CPU only')
        self.cpu.set_active(True)
        self.install = button('Install', lambda: self.start('install'))
        self.install.set_no_show_all(True)
        self.use = button('Use existing', lambda: self.start('connect'))
        self.use.set_no_show_all(True)
        self.setup.add(line(self.cpu, self.install, self.use))
        self.setup.add(note('Install downloads packages into a new private environment. Allow several GB.'))
        self.controls.add(self.setup)

        self.files = line(button('Remember files', lambda: self.remember(True)),
                          button('Forget files', lambda: self.remember(False)))
        self.controls.add(self.files)

        self.uma = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.uma.add(Gtk.LinkButton.new_with_label('https://huggingface.co/facebook/UMA', tr('Request UMA access')))
        self.uma.add(Gtk.LinkButton.new_with_label('https://huggingface.co/settings/tokens', tr('Create read token')))
        self.uma.add(note('Review the license and wait for approval. Sign in stores the token in the Hugging Face cache.'))
        self.token = Gtk.Entry(visibility=False, width_chars=12)
        self.token.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.token.set_placeholder_text('Hugging Face token')
        self.login = button('Sign in', lambda: self.start('login'))
        self.access = button('Check access', lambda: self.start('auth'))
        self.uma.add(line(self.token, self.login))
        self.uma.add(self.access)
        self.controls.add(self.uma)
        for section in (self.current, self.setup, self.files, self.uma):
            section.show_all()
            section.set_no_show_all(True)
        self.python.set_text(manager.bootstrap_python())

    def on_expand(self, *_):
        if not self.get_expanded():
            self.token.set_text('')

    def refresh(self):
        self.token.set_text('')
        self.model = self.page.model.get_active_id()
        self.backend = backend_of(self.model)
        if self.backend == 'emt':
            self.page.install_model.hide()
            self.hide()
            return
        self.show()
        self.override = ENVIRONMENTS[self.backend][0]
        overridden = bool(os.environ.get(self.override))
        python = find_python(self.backend)
        needs_setup = not python and not overridden
        self.page.install_model.set_visible(needs_setup)
        self.install.set_visible(needs_setup)
        self.use.set_visible(needs_setup)
        self.path.set_text(python or '')
        self.path.set_tooltip_text(python)
        self.current.set_visible(bool(python))
        state = tr('Environment found') if python else tr('Not installed')
        self.set_label(tr('Model Manager') + ' · ' + self.backend + ' · ' + state)
        self.status.set_text(self.override if overridden else (
            tr('Check verifies imports without downloading weights.') if python else tr('Choose Install or Use existing.')))
        self.setup.set_visible(needs_setup)
        self.files.set_visible(self.model in CHECKPOINTS)
        self.uma.set_visible(self.backend == 'fairchem')
        self.forget.set_sensitive(not overridden and bool(manager.selected_python(self.backend)))
        for widget in (self.token, self.login, self.access):
            widget.set_sensitive(bool(python))

    def reset(self):
        try:
            manager.forget_python(self.backend)
        except (OSError, ValueError) as error:
            self.status.set_text(str(error))
            return
        self.refresh()

    def remember(self, save):
        entries = self.page.file_entries
        try:
            paths = manager.save_files(self.model, {key: entry.get_text().strip()
                                       for key, entry in entries.items()} if save else None)
        except (ValueError, OSError) as error:
            self.status.set_text(str(error))
            return
        for key, entry in entries.items():
            entry.set_text(paths.get(key, ''))
        self.status.set_text(tr('Saved') if save else tr('File paths cleared.'))

    def start(self, action):
        if self.job or self.page.task is not None:
            return
        python = self.path.get_text()
        selected = self.python.get_text().strip()
        cpu = self.cpu.get_active()
        root = None
        if action == 'install':
            from p4vasp.gtk3.mlip_folder import install_dialog
            choice = install_dialog(self.page.parent_window(), self.model, selected, cpu)
            if choice is None:
                return
            root, selected, cpu = choice
            self.set_expanded(True)
            self.python.set_text(selected)
            self.cpu.set_active(cpu)
        token = self.token.get_text().strip() if action == 'login' else ''
        self.token.set_text('')
        if action == 'login' and not token:
            self.status.set_text(tr('Enter a Hugging Face read token.'))
            return
        backend = self.backend
        job = manager.Operation(lambda text: GLib.idle_add(self.progress, job, text))
        self.job = job
        self.controls.set_sensitive(False)
        self.stop.show()
        self.spinner.show()
        self.spinner.start()
        self.page.set_busy(False)
        self.status.set_text(tr('Working…'))

        def worker():
            try:
                if action == 'install':
                    result = job.install(backend, selected, cpu, root=root)
                elif action == 'connect':
                    result = job.connect(backend, selected)
                elif action == 'verify':
                    result = job.verify(backend, python)
                else:
                    result = job.auth(python, token)
            except Exception as error:
                GLib.idle_add(self.finish, job, str(error), False)
            else:
                GLib.idle_add(self.finish, job, result, True)
        threading.Thread(target=worker, daemon=True).start()

    def progress(self, job, text):
        if self.page.alive and self.job is job:
            self.status.set_text(tr(text))
        return False

    def finish(self, job, text, success):
        if not self.page.alive or self.job is not job:
            return False
        self.job = None
        self.controls.set_sensitive(True)
        self.stop.hide()
        self.spinner.stop()
        self.spinner.hide()
        self.refresh()
        if job.cancelled.is_set() and not success:
            self.status.set_text(tr('Canceled.'))
        else:
            self.status.set_text(tr(text, log=False) if success else tr('Failed') + ' · ' + tr(text, log=False))
        if success:
            self.page.install_box.hide()
        self.page.set_busy(False)
        return False

    def cancel(self):
        if self.job:
            self.job.cancel()
