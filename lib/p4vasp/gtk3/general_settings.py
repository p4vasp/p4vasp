"""Settings › General: POTCAR library, default sphere size, Materials Project key, appearance and icon style."""
import json
from pathlib import Path

from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.file_dialogs import entry, error_label, CompactFileDialog
from p4vasp.gtk3.mlip_folder import WARNING, browse_folder
from p4vasp import mlip_manager, vasp_run
from p4vasp.i18n import tr
from p4vasp.resource_data import SPHERE_SIZE_RANGE
from p4vasp.general_settings import CELL_LINE_WIDTH_RANGE


class GeneralSettings(Gtk.Box):
    def __init__(self, store, parent_window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.set_border_width(12)
        self.store, self.parent_window = store, parent_window
        grid = Gtk.Grid(column_spacing=10, row_spacing=8)

        grid.attach(self.heading('POTCAR'), 0, 1, 1, 2)
        self.library = entry('')
        self.library.set_placeholder_text('Auto')
        self.library.connect('changed', lambda *_: self.describe_library())
        self.library_save = Gtk.Button(label='Save')
        self.library_save.connect('clicked', self.save_library)
        self.library.connect('activate', self.save_library)
        browse = Gtk.Button(label='Browse…'); browse.connect('clicked', self.browse)
        auto = Gtk.Button(label='Auto'); auto.set_tooltip_text('QROB_POTCAR_DIR → ~/.qrob/potcars → database/')
        auto.connect('clicked', lambda *_: self.library.set_text(''))
        grid.attach(Gtk.Label(label='Library folder', xalign=0), 1, 1, 1, 1)
        grid.attach(self.library, 2, 1, 1, 1)
        buttons = Gtk.Box(spacing=6)
        for button in (self.library_save, browse, auto):
            buttons.pack_start(button, False, False, 0)
        grid.attach(buttons, 3, 1, 1, 1)
        self.library_info = Gtk.Label(xalign=0); self.library_info.set_line_wrap(True); self.library_info.set_selectable(True)
        from gi.repository import Pango
        self.library_info.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.library_info.set_max_width_chars(60)
        grid.attach(self.library_info, 2, 2, 2, 1)

        grid.attach(self.heading('Structure display'), 0, 4, 1, 3)
        low, high = SPHERE_SIZE_RANGE
        self.sphere = Gtk.SpinButton.new_with_range(low, high, .1)
        self.sphere.set_digits(1)
        grid.attach(Gtk.Label(label='Default sphere size (×)', xalign=0), 1, 4, 1, 1)
        grid.attach(self.sphere, 2, 4, 1, 1)
        # Cell edges drawn thicker by default so periodic images stay distinguishable (user request 2026-12-15).
        self.cell_width = Gtk.SpinButton.new_with_range(*CELL_LINE_WIDTH_RANGE, .5)
        self.cell_width.set_digits(1)
        self.cell_width.set_tooltip_text('Thickness of the unit-cell lines in structure views. Open views redraw when you save.')
        grid.attach(Gtk.Label(label='Cell line width (px)', xalign=0), 1, 5, 1, 1)
        grid.attach(self.cell_width, 2, 5, 1, 1)
        note = Gtk.Label(xalign=0, label='Used when a structure view opens (preview, Show, Control). '
                                           'The Sphere slider still changes the open view.')
        note.set_line_wrap(True)
        grid.attach(note, 2, 6, 2, 1)
        self.appearance = Gtk.ComboBoxText()
        for value, text in (('light', 'Light'), ('dark', 'Dark'), ('system', 'Follow system')):
            self.appearance.append(value, text)
        self.appearance.set_tooltip_text('Colors of the whole p4vasp window and of the structure views.')
        grid.attach(self.heading('Appearance'), 0, 11, 1, 5)
        grid.attach(Gtk.Label(label='Theme', xalign=0), 1, 11, 1, 1)
        grid.attach(self.appearance, 2, 11, 1, 1)
        self.accent = AccentPicker()
        grid.attach(Gtk.Label(label='Accent color', xalign=0), 1, 12, 1, 1)
        grid.attach(self.accent, 2, 12, 2, 1)
        self.icon_style = Gtk.ComboBoxText()
        for value, text in (('modern', 'Modern'), ('classic', 'Classic (original p4vasp)')):
            self.icon_style.append(value, text)
        self.icon_style.set_tooltip_text('Modern: the current icons. Classic: the original p4vasp pictures. The sidebar '
                                         'changes when you save; toolbars when their page or window opens again.')
        from p4vasp.gtk3.suggestion_marks import with_badge
        grid.attach(with_badge(Gtk.Label(label='Icons', xalign=0), 'classic_icons'), 1, 13, 1, 1)
        grid.attach(self.icon_style, 2, 13, 1, 1)
        from p4vasp.i18n import LANGUAGES
        self.language = Gtk.ComboBoxText()
        for code, name in LANGUAGES:
            self.language.append(code, name)
        self.language.set_tooltip_text('Language of menus, panels and messages. Applies when p4vasp starts again.')
        grid.attach(with_badge(Gtk.Label(label='Language', xalign=0), 'language'), 1, 14, 1, 1)
        grid.attach(self.language, 2, 14, 1, 1)
        self.language_note = Gtk.Label(xalign=0, label='Restart p4vasp to apply the language.')
        self.language_note.get_style_context().add_class('dim-label')
        grid.attach(self.language_note, 3, 14, 1, 1)
        # ⓘ next to functions developed from users' suggestions (p4vasp.suggestions)
        self.suggestion_marks = Gtk.CheckButton(label='Show ⓘ on functions developed from users\' suggestions')
        self.suggestion_marks.set_tooltip_text('Rest the mouse on a ⓘ to see who suggested the function and what they asked for.')
        grid.attach(Gtk.Label(label='Suggestion marks', xalign=0), 1, 15, 1, 1)
        grid.attach(self.suggestion_marks, 2, 15, 2, 1)

        grid.attach(self.heading('Materials Project'), 0, 8, 1, 2)
        self.mp_key = entry('')
        self.mp_key.set_visibility(False)
        self.mp_key.set_placeholder_text('API key for Models › bulk › Materials Project')
        self.mp_key.connect('changed', lambda *_: self.describe_mp_key())
        self.mp_show = Gtk.CheckButton(label='Show')
        self.mp_show.connect('toggled', lambda button: self.mp_key.set_visibility(button.get_active()))
        grid.attach(Gtk.Label(label='API key', xalign=0), 1, 8, 1, 1)
        grid.attach(self.mp_key, 2, 8, 1, 1)
        grid.attach(self.mp_show, 3, 8, 1, 1)
        self.mp_info = Gtk.Label(xalign=0); self.mp_info.set_line_wrap(True); self.mp_info.set_selectable(True)
        grid.attach(self.mp_info, 2, 9, 2, 1)
        for row in (3, 7, 10):   # a line between sections, like a table
            grid.attach(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), 0, row, 4, 1)
        # Insert after POTCAR without changing the layout of its save controls.
        for _ in range(3):
            grid.insert_row(4)
        grid.attach(self.heading('MLIP'), 0, 4, 1, 2)
        grid.attach(Gtk.Label(label='Installation folder', xalign=0), 1, 4, 1, 1)
        self.mlip_folder = entry('')
        self.mlip_folder.connect('activate', self.save_mlip)
        self.mlip_folder.connect('changed', lambda w: w.set_tooltip_text(w.get_text()))
        grid.attach(self.mlip_folder, 2, 4, 1, 1)
        self.mlip_save = Gtk.Button(label='Save')
        self.mlip_save.connect('clicked', self.save_mlip)
        browse = Gtk.Button(label='Browse…')
        browse.connect('clicked', lambda *_: browse_folder(self.parent_window(), self.mlip_folder))
        self.mlip_auto = Gtk.Button(label='Auto')
        self.mlip_auto.connect('clicked', lambda *_: self.mlip_folder.set_text(str(mlip_manager.default_root())))
        buttons = Gtk.Box(spacing=6)
        for button in (self.mlip_save, browse, self.mlip_auto):
            buttons.add(button)
        grid.attach(buttons, 3, 4, 1, 1)
        self.mlip_info = Gtk.Label(xalign=0)
        self.mlip_info.set_line_wrap(True)
        self.mlip_info.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.mlip_info.set_max_width_chars(60)
        grid.attach(self.mlip_info, 2, 5, 2, 1)
        grid.attach(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), 0, 6, 4, 1)
        for _ in range(4):
            grid.insert_row(7)
        grid.attach(self.heading('VASP'), 0, 7, 1, 3)
        self.program = self.launcher_row(grid, 7, 'VASP executable', vasp_run.detect_program)
        self.mpi = self.launcher_row(grid, 8, 'MPI executable', vasp_run.detect_mpi)
        self.launcher_save = Gtk.Button(label='Save')
        self.launcher_save.connect('clicked', self.save_launchers)
        self.launcher_save.set_halign(Gtk.Align.START)
        self.launcher_info = error_label()
        grid.attach(self.launcher_info, 2, 9, 1, 1)
        grid.attach(self.launcher_save, 3, 9, 1, 1)
        grid.attach(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), 0, 10, 4, 1)
        self.pack_start(grid, False, False, 0)

        actions = Gtk.Box(spacing=6)
        self.save_button = Gtk.Button(label='Save'); self.save_button.connect('clicked', self.save)
        self.reload_button = Gtk.Button(label='Reload'); self.reload_button.connect('clicked', lambda *_: self.load())
        actions.pack_start(self.save_button, False, False, 0); actions.pack_start(self.reload_button, False, False, 0)
        self.pack_start(actions, False, False, 0)
        self.status = Gtk.Label(xalign=0); self.status.set_line_wrap(True); self.status.set_selectable(True)
        self.pack_start(self.status, False, False, 0)
        self.load()

    @staticmethod
    def apply_appearance():
        """Re-theme every open window now (the general settings cache was cleared by save)."""
        from p4vasp.gtk3 import theme
        try:
            theme.apply()
        except Exception:
            return
        for window in Gtk.Window.list_toplevels():
            window.queue_draw()

    @staticmethod
    def apply_icon_style():
        """Switch the main sidebar now; open toolbars follow when their page or window opens again."""
        try:
            from p4vasp.applet import getAppletFrame
            from p4vasp.gtk3.icons import style_sidebar
            toolbar = getattr(getAppletFrame(), 'toolbar', None)
            if toolbar is not None:
                style_sidebar(toolbar)
        except Exception:
            return

    @staticmethod
    def heading(text):
        """Section name in the left column of the table, spanning the section's rows (user request 2026-12-15)."""
        label = Gtk.Label(xalign=0, yalign=0); label.set_markup('<b>%s</b>' % text)
        label.set_valign(Gtk.Align.START); label.set_margin_end(12); label.set_margin_top(8)   # level with the first row's label
        label.get_style_context().add_class('settings-section')
        return label

    # Values ---------------------------------------------------------------------
    def launcher_row(self, grid, row, label, detect):
        field = entry('')
        field.set_placeholder_text(tr('Auto'))
        field.connect('changed', lambda w: w.set_tooltip_text(w.get_text()))
        field.connect('activate', self.save_launchers)

        def browse(*_):
            path = Path(field.get_text()).expanduser()
            start = path.parent if path.is_file() else Path.home()
            selected = CompactFileDialog(self.parent_window(), start, tr(label)).run()
            if selected:
                field.set_text(selected)

        def auto(*_):
            found = detect()
            if found:
                field.set_text(found)
                self.launcher_info.set_text(tr('Click Save to keep the detected path.'))
            else:
                self.launcher_info.set_text(tr('Not found. Browse to select the executable.'))

        buttons = Gtk.Box(spacing=6)
        for title, callback in (('Browse…', browse), ('Auto', auto)):
            button = Gtk.Button(label=title)
            button.connect('clicked', callback)
            buttons.add(button)
        grid.attach(Gtk.Label(label=label, xalign=0), 1, row, 1, 1)
        grid.attach(field, 2, row, 1, 1)
        grid.attach(buttons, 3, row, 1, 1)
        return field

    def load_launchers(self):
        saved = vasp_run.load_settings()
        self.launcher_original = {key: saved[key] for key in ('program', 'mpi')}
        for key, value in self.launcher_original.items():
            getattr(self, key).set_text(value)
        self.launcher_info.set_text(tr('Check that MPI matches your VASP installation.'))

    def store_launchers(self):
        changes = {}
        for key, original in self.launcher_original.items():
            value = getattr(self, key).get_text().strip()
            if value != original:
                changes[key] = str(vasp_run.executable(value, key)) if value else ''
        if not changes:
            return False
        vasp_run.save_settings({**vasp_run.load_settings(), **changes})
        self.load_launchers()
        # A still-open VASP page must use the new paths on its next run.
        from p4vasp.applet import getAppletFrame
        from p4vasp.applet.VaspRunApplet import VaspRunApplet
        active = getattr(getAppletFrame(), 'embedded_applet', None)
        if isinstance(active, VaspRunApplet):
            for key, value in changes.items():
                getattr(active.page, key).set_text(value)
        return True

    def save_launchers(self, *_):
        try:
            changed = self.store_launchers()
            self.launcher_info.set_text(tr('Saved' if changed else 'No changes to save.'))
        except (OSError, ValueError, RuntimeError) as error:
            self.launcher_info.set_text(str(error))

    def load_mlip(self):
        self.mlip_original = str(mlip_manager.install_root())
        self.mlip_folder.set_text(self.mlip_original)
        self.mlip_info.set_text(tr(WARNING))

    def store_mlip(self):
        text = self.mlip_folder.get_text().strip()
        if text == self.mlip_original:
            return False
        mlip_manager.set_install_root(text)
        self.load_mlip()
        return True

    def save_mlip(self, *_):
        try:
            changed = self.store_mlip()
            self.mlip_info.set_text(tr('Saved' if changed else 'No changes to save.') + '  ' + tr(WARNING))
        except (OSError, ValueError, RuntimeError) as error:
            self.mlip_info.set_text(tr(str(error), log=False))

    def load(self):
        self.load_launchers()
        self.load_mlip()
        from p4vasp.general_settings import load
        try:
            self.potcar_text, self.potcar_original = self.store.read('potcar')
            self.library.set_text(json.loads(self.potcar_text)['library'])
            self.sphere.set_value(float(load(self.store)['sphere_size']))
            from p4vasp.general_settings import cell_line_width
            self.cell_width.set_value(cell_line_width(load(self.store)))
            self.appearance.set_active_id(load(self.store).get('appearance', 'light'))
            self.accent.set_active_id(load(self.store).get('accent', 'blue'))
            self.icon_style.set_active_id(load(self.store).get('icon_style', 'modern'))
            self.language.set_active_id(load(self.store).get('language', 'en'))
            self.suggestion_marks.set_active(bool(load(self.store).get('suggestion_marks', True)))
            from p4vasp import mp_key
            self.mp_saved = mp_key.saved_key()
            self.mp_key.set_text(self.mp_saved)
            self.status.set_text('Personal settings are stored in ~/.p4vasp/resources and survive Git updates.')
        except Exception as error:
            self.status.set_text('Cannot load settings: %s' % error)
        self.describe_library()
        self.describe_mp_key()

    def library_config(self):
        config = json.loads(self.potcar_text)
        value = self.library.get_text().strip()
        config['library'] = str(Path(value).expanduser().resolve()) if value else ''
        return config

    def describe_library(self):
        from p4vasp.potcar import choose_library, library_label, potentials
        try:
            config = self.library_config()
            folder = choose_library(config, allow_repository=bool(config['library']))
            self.library_info.set_text('Using %s — %s, %d potentials.' % (
                folder, library_label(folder), len(potentials(folder))))
            return folder
        except Exception as error:
            self.library_info.set_text('Not usable: %s' % error)
            return None

    def describe_mp_key(self):
        from p4vasp import mp_key
        text = self.mp_key.get_text().strip()
        if text:
            try: mp_key.validate(text)
            except ValueError as error:
                self.mp_info.set_text(str(error)); return
            where = 'saved' if text == getattr(self, 'mp_saved', '') else 'not saved yet'
            self.mp_info.set_text('Key %s (%s). Stored only in %s, readable by you alone; '
                                  'never in Git, backups or saved folders.' % (mp_key.masked(text), where, mp_key.key_path()))
            return
        key, source = mp_key.load()
        if source.startswith(('MP_', 'PMG_')):
            self.mp_info.set_text('No saved key; using the %s environment variable (%s).' % (source, mp_key.masked(key)))
        else:
            self.mp_info.set_text('No key. Get one from your account at materialsproject.org (Dashboard / API), '
                                  'paste it here and click Save.')

    def browse(self, *_):
        from p4vasp.gtk3.file_dialogs import FolderDialog
        from p4vasp.potcar import library_root
        start = self.library.get_text().strip() or str(library_root())
        path = FolderDialog(self.parent_window(), start).run()
        if path: self.library.set_text(path)

    def store_library(self):
        config = self.library_config()
        if config['library']:
            from p4vasp.potcar import choose_library
            folder = choose_library(config, allow_repository=True)
            config['library'] = str(folder)
        if config['library'] == json.loads(self.potcar_text)['library']:
            return False
        self.store.save('potcar', json.dumps(config, ensure_ascii=False, indent=2)+'\n', self.potcar_original)
        self.potcar_text, self.potcar_original = self.store.read('potcar')
        self.library.set_text(config['library'])
        return True

    def save_library(self, *_):
        """Save just the path, keeping pending edits in the rest of General."""
        from p4vasp import i18n
        try:
            changed = self.store_library()
        except (OSError, ValueError) as error:
            self.library_info.set_text('Not saved: %s' % error)
            return False
        self.describe_library()
        message = i18n.tr('Saved' if changed else 'No changes to save.')
        self.library_info.set_text(message + '  ' + self.library_info.get_text())
        return True

    def save(self, *_):
        from p4vasp import general_settings, mp_key
        key = self.mp_key.get_text().strip()
        try:
            if key: mp_key.validate(key)
            saved = []
            if self.store_launchers():
                saved.append('VASP / MPI')
            if self.store_mlip():
                saved.append('MLIP installation folder')
            if self.store_library():
                saved.append('POTCAR library')
            size = round(self.sphere.get_value(), 1)
            if size != float(general_settings.load(self.store)['sphere_size']):
                general_settings.save(self.store, dict(sphere_size=size))
                saved.append('sphere size %.1f×' % size)
            width = round(self.cell_width.get_value(), 1)
            if width != general_settings.cell_line_width(general_settings.load(self.store)):
                general_settings.save(self.store, dict(cell_line_width=width))
                saved.append('cell line width %.1f px' % width)
                self.apply_appearance()   # open structure views redraw with the new width
            appearance = self.appearance.get_active_id() or 'light'
            if appearance != general_settings.load(self.store).get('appearance', 'light'):
                general_settings.save(self.store, dict(appearance=appearance))
                saved.append('appearance (%s)' % appearance)
                self.apply_appearance()
            accent = self.accent.get_active_id() or 'blue'
            if accent != general_settings.load(self.store).get('accent', 'blue'):
                general_settings.save(self.store, dict(accent=accent))
                saved.append('accent color (%s)' % accent)
                self.apply_appearance()
            icons = self.icon_style.get_active_id() or 'modern'
            if icons != general_settings.load(self.store).get('icon_style', 'modern'):
                general_settings.save(self.store, dict(icon_style=icons))
                saved.append('icons (%s)' % icons)
                self.apply_icon_style()
            language = self.language.get_active_id() or 'en'
            if language != general_settings.load(self.store).get('language', 'en'):
                general_settings.save(self.store, dict(language=language))
                saved.append('language (restart p4vasp to apply)')
            marks = self.suggestion_marks.get_active()
            if marks != bool(general_settings.load(self.store).get('suggestion_marks', True)):
                general_settings.save(self.store, dict(suggestion_marks=marks))
                saved.append('suggestion marks')
                self.apply_appearance()   # redraws the startup screen; other windows follow when they open again
            if key != getattr(self, 'mp_saved', ''):
                mp_key.save(key)
                saved.append('Materials Project key' if key else 'removal of the Materials Project key')
        except Exception as error:
            self.status.set_text('Not saved: %s' % error)
            return False
        self.load()
        note = ' New structure views use the new sphere size.' if any(s.startswith('sphere') for s in saved) else ''
        from p4vasp import i18n
        # Each item is translated alone, so the joined list reads right in every language.
        joined = i18n.list_separator().join(i18n.tr(item) for item in saved)
        self.status.set_text(('Saved %s.%s' % (joined, note)) if saved else 'No changes to save.')
        return True


class AccentPicker(Gtk.Box):
    """Row of color swatches (one choice); same get/set_active_id as a combo box."""

    def __init__(self):
        super().__init__(spacing=6)
        from p4vasp.general_settings import ACCENTS
        from p4vasp.gtk3.theme import COLORS, ACCENT_COLORS
        self.buttons = {}
        group = None
        for name in ACCENTS:
            color = ACCENT_COLORS[name]['light'].get('accent', COLORS['light']['accent'])
            button = Gtk.RadioButton.new_from_widget(group)
            group = group or button
            button.set_mode(False)  # look like a toggle button, not a radio dot
            button.set_tooltip_text(name.capitalize())
            box = Gtk.Box(spacing=5)
            box.pack_start(self.swatch(color), False, False, 0)
            box.pack_start(Gtk.Label(label=name.capitalize()), False, False, 0)
            button.add(box)
            self.buttons[name] = button
            self.pack_start(button, False, False, 0)

    @staticmethod
    def swatch(color):
        from p4vasp.gtk3 import Gdk
        rgba = Gdk.RGBA(); rgba.parse(color)
        area = Gtk.DrawingArea(); area.set_size_request(14, 14)

        def draw(widget, cr):
            import math
            cr.arc(7, 7, 6, 0, 2 * math.pi)
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 1); cr.fill()
        area.connect('draw', draw)
        return area

    def get_active_id(self):
        return next((name for name, button in self.buttons.items() if button.get_active()), None)

    def set_active_id(self, name):
        button = self.buttons.get(name) or self.buttons['blue']
        button.set_active(True)
