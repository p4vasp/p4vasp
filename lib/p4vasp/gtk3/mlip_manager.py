"""Model setup for the selected AI pre-relax model."""
import os
import threading

from p4vasp import mlip_manager as manager
from p4vasp.gtk3 import Gtk, GLib
from p4vasp.gtk3.file_dialogs import error_label
from p4vasp.i18n import active, tr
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
        self.backend = None
        self.heading = Gtk.Label()
        self.state_label = Gtk.Label()
        header = line(self.heading, self.state_label)
        self.set_label_widget(header)
        header.show_all()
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
        self.results = {}
        self.base_python = manager.bootstrap_python()
        self.cpu_only = True
        self.path = Gtk.Entry(editable=False, width_chars=12)
        self.check = button('Check', lambda: self.start('check'))
        self.install = button('Install', lambda: self.start('install'))
        self.current = line(self.path, self.check, self.install)
        self.controls.add(self.current)

        self.files = Gtk.Expander(label=tr('Advanced · Model files'))
        advanced = Gtk.Grid(column_spacing=6, row_spacing=6)
        for index, (label, field) in enumerate(page.file_rows.values()):
            field.set_hexpand(True)
            advanced.attach(label, 0, index, 1, 1)
            advanced.attach(field, 1, index, 1, 1)
        buttons = line(button('Remember files', lambda: self.remember(True)),
                       button('Forget files', lambda: self.remember(False)))
        advanced.attach(buttons, 0, 2, 2, 1)
        self.prepare = button('', lambda: self.start('prepare'))
        advanced.attach(self.prepare, 0, 3, 2, 1)
        self.files.add(advanced)
        # Nested expanders can remap their child when the parent is shown again.
        advanced.show_all()
        advanced.set_no_show_all(True)
        advanced.hide()
        self.files.connect('notify::expanded', lambda w, *_: advanced.set_visible(w.get_expanded()))
        self.controls.add(self.files)

        self.uma = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for url, title in (
            ('https://huggingface.co/facebook/UMA', 'Step 1. Request UMA access'),
            ('https://huggingface.co/settings/tokens', 'Step 2. Create a token'),
        ):
            link = Gtk.LinkButton.new_with_label(url, tr(title))
            link.set_halign(Gtk.Align.START)
            self.uma.add(link)
        self.uma.add(note('Use the approved account. Under Token type, select Read (middle tab). Skip Presets. Name the token p4v, then create and copy it.'))
        self.uma.add(note('Step 3. Paste your token below'))
        self.token = Gtk.Entry(visibility=False, width_chars=12)
        self.token.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.token.set_placeholder_text(tr('Paste your Hugging Face token here'))
        self.login = button(tr('Verify & Save'), lambda: self.start('login'))
        self.access = button('Check access', lambda: self.start('auth'))
        self.uma.add(line(self.token, self.login))
        self.uma.add(self.access)
        self.controls.add(self.uma)
        for section in (self.current, self.files, self.prepare, self.uma):
            section.show_all()
            section.set_no_show_all(True)

    def on_expand(self, *_):
        if not self.get_expanded():
            self.token.set_text('')

    def set_status(self, text, verified=False):
        style = self.status.get_style_context()
        if verified:
            style.add_class('uma-verified')
        else:
            style.remove_class('uma-verified')
        self.status.set_text(text)

    def refresh(self):
        self.token.set_text('')
        changed_model = getattr(self, 'model', None) != self.page.model.get_active_id()
        self.model = self.page.model.get_active_id()
        if changed_model:
            self.files.set_expanded(False)
        previous_backend = self.backend
        self.backend = backend_of(self.model)
        if self.backend == 'emt':
            self.page.install_model.hide()
            self.hide()
            return
        self.show()
        self.install.show()
        self.override = ENVIRONMENTS[self.backend][0]
        overridden = bool(os.environ.get(self.override))
        python = find_python(self.backend)
        result = self.results.get((self.backend, python), {})
        installed = bool(python) and result.get('installed', True)
        self.installed = installed
        self.update_version = result.get('update') if installed else None
        self.install.set_label(tr('Update') if installed else tr('Install'))
        self.install.set_sensitive(not overridden and (not installed or bool(self.update_version)))
        self.path.set_text(python or '')
        self.path.set_tooltip_text(python)
        self.current.show()
        self.heading.set_text(tr('Model Manager') + ' · ' + self.backend + ' ·')
        state_style = self.state_label.get_style_context()
        install_style = self.install.get_style_context()
        if installed:
            self.state_label.set_text(tr('Environment found'))
            state_style.remove_class('mlip-missing')
            install_style.remove_class('mlip-install')
        else:
            self.state_label.set_text(tr('Not installed') if active() else 'Not Installed')
            state_style.add_class('mlip-missing')
            install_style.add_class('mlip-install')
            if previous_backend != self.backend:
                self.set_expanded(True)
        self.set_status(self.override if overridden else result.get('message',
            tr('Click Check to detect the environment and check for updates.')))
        self.files.set_visible(self.model in CHECKPOINTS)
        supported = self.model in ('dpa-4', 'alphanet')
        if self.model == 'alphanet':
            self.prepare.set_label(tr('Prepare AlphaNet OMA'))
            self.prepare.set_tooltip_text(tr('Bulk materials. Download and test the OMA checkpoint and JSON (19 MB).'))
        elif self.model == 'dpa-4':
            self.prepare.set_label(tr('Prepare OC20M (CPU)'))
            self.prepare.set_tooltip_text(tr('Surfaces and adsorbates. Verify local OC20M or download and compile (62 MB, C++ required, 40+ min).'))
        self.prepare.set_visible(supported and installed)
        if self.model in CHECKPOINTS:
            paths = self.page.file_entries
            ready = paths['checkpoint'].get_text() and (self.model != 'alphanet' or paths['config'].get_text())
            if installed and ready:
                if changed_model:
                    self.set_expanded(False)
            elif installed:
                self.set_expanded(True)
                if supported:
                    self.state_label.set_text(tr('First use'))
                    self.set_status(tr('Start pre-relax will set up OMA for bulk materials (19 MB).')
                                    if self.model == 'alphanet' else
                                    tr('Start pre-relax will prepare OC20M for CPU (62 MB, C++ required, 40+ min).'))
                else:
                    self.set_status(tr('DPA-3 needs a trusted model file. Choose it once under Advanced.'))
            else:
                self.set_expanded(True)
                self.set_status(tr('Click Install to set up this model.'))
        self.uma.set_visible(self.backend == 'fairchem')
        for widget in (self.token, self.login, self.access):
            widget.set_sensitive(bool(python))

    def remember(self, save):
        entries = self.page.file_entries
        try:
            paths = manager.save_files(self.model, {key: entry.get_text().strip()
                                       for key, entry in entries.items()} if save else None)
        except (ValueError, OSError) as error:
            self.set_status(str(error))
            return
        for key, entry in entries.items():
            entry.set_text(paths.get(key, ''))
        self.refresh()
        self.set_status(tr('Saved') if save else tr('File paths cleared.'))

    def start(self, action, on_ready=None):
        if self.job or self.page.task is not None:
            return
        python = find_python(self.backend)
        selected = self.base_python
        cpu = self.cpu_only
        version = self.update_version
        root = None
        prepare = action == 'prepare'
        if action == 'install':
            from p4vasp.gtk3.mlip_folder import install_dialog
            choice = install_dialog(self.page.parent_window(), self.model, selected, cpu,
                                    action='Update' if version else 'Install')
            if choice is None:
                return
            root, selected, cpu = choice[:3]
            prepare = len(choice) == 4 and choice[3]
            self.set_expanded(True)
            self.base_python = selected
            self.cpu_only = cpu
        token = self.token.get_text().strip() if action == 'login' else ''
        self.token.set_text('')
        if action == 'login':
            self.token.set_placeholder_text(tr('Paste your Hugging Face token here'))
        if action == 'login' and not token:
            self.set_status(tr('Enter a Hugging Face read token.'))
            return
        backend = self.backend
        job = manager.Operation(lambda text: GLib.idle_add(self.progress, job, text))
        setup = job.prepare_oma if self.model == 'alphanet' else job.prepare_oc20m
        self.job = job
        self.on_ready = on_ready
        self.set_expanded(True)
        self.controls.set_sensitive(False)
        for _, row in self.page.file_rows.values():
            row.set_sensitive(False)
        self.stop.show()
        self.spinner.show()
        self.spinner.start()
        self.page.set_busy(False)
        self.set_status(tr('Working…'))

        def worker():
            try:
                if action == 'prepare':
                    result = setup(python)
                elif action == 'install':
                    result = job.install(backend, selected, cpu, root=root, version=version)
                    if prepare:
                        result = setup(find_python(backend), root)
                elif action == 'check':
                    result = job.check(backend, python)
                else:
                    result = job.auth(python, token)
            except Exception as error:
                GLib.idle_add(self.finish, job, str(error), False)
            else:
                GLib.idle_add(self.finish, job, result, True, 'prepare' if prepare else action)
        threading.Thread(target=worker, daemon=True).start()

    def progress(self, job, text):
        if self.page.alive and self.job is job:
            self.set_status(tr(text))
        return False

    def finish(self, job, text, success, action=None):
        if not self.page.alive or self.job is not job:
            return False
        self.job = None
        on_ready, self.on_ready = self.on_ready, None
        self.controls.set_sensitive(True)
        for _, row in self.page.file_rows.values():
            row.set_sensitive(True)
        if success and self.model in CHECKPOINTS and (action == 'prepare' or
                not self.page.file_entries['checkpoint'].get_text()):
            files = manager.discover_files(self.model, find_python(self.backend))
            if files:
                self.page.apply_files(self.model, files)
        self.stop.hide()
        self.spinner.stop()
        self.spinner.hide()
        if success and action == 'login':
            self.token.set_placeholder_text(tr('Token saved on this computer.'))
        if success and isinstance(text, dict):
            self.results[(self.backend, find_python(self.backend))] = text
            text = text['message']
        elif success:
            self.results.pop((self.backend, find_python(self.backend)), None)
        self.refresh()
        if job.cancelled.is_set() and not success:
            self.set_status(tr('Canceled.'))
        else:
            message = tr(text, log=False)
            self.set_status(message if success else tr('Failed') + ' · ' + message,
                            verified=success and action in ('login', 'auth'))
        if success:
            self.page.install_box.hide()
        self.page.set_busy(False)
        if (success and action in ('prepare', 'install') and self.model in CHECKPOINTS
                and self.page.file_entries['checkpoint'].get_text() and not job.cancelled.is_set()):
            self.set_expanded(False)
            if on_ready:
                on_ready()
        return False

    def cancel(self):
        if self.job:
            self.job.cancel()
