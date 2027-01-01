"""Desktop save panels and compact fallback file and folder browsers."""
from pathlib import Path
import os

from p4vasp.gtk3 import Gtk, Gdk
from p4vasp.i18n import tr
from gi.repository import GObject, Pango


def workarea(parent):
    display = Gdk.Display.get_default()
    monitor = display.get_monitor_at_window(parent.get_window()) if parent and parent.get_window() else None
    monitor = monitor or display.get_primary_monitor() or display.get_monitor(0)
    return monitor.get_workarea()


def fit_dialog(dialog, parent, width, height):
    area = workarea(parent)
    dialog.set_default_size(min(width, max(240, area.width-48)),
                            min(height, max(160, area.height-80)))
    dialog.set_position(Gtk.WindowPosition.CENTER_ON_PARENT if parent else Gtk.WindowPosition.CENTER)


def entry(text):
    widget = Gtk.Entry()
    widget.set_width_chars(1)
    widget.set_hexpand(True)
    widget.set_text(str(text))
    return widget


def error_label():
    label = Gtk.Label(xalign=0)
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_max_width_chars(42)
    return label


def hidden_toggle():
    return Gtk.CheckButton(label=tr('Show hidden files and folders'))


def add_hidden_toggle(chooser):
    """Use the chooser property so Ctrl+H and the context menu stay in sync."""
    row = Gtk.Box(spacing=8)
    toggle = hidden_toggle()
    row.pack_start(toggle, False, False, 0)
    row.show_all()
    chooser.set_extra_widget(row)
    toggle.bind_property('active', chooser, 'show-hidden',
                         GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
    # GTK can restore the last chooser's setting while mapping the dialog.
    if isinstance(chooser, Gtk.Widget):
        chooser.connect_after('map', lambda dialog: dialog.set_show_hidden(False))
    return row


class FolderDialog:
    def __init__(self, parent, directory, *, dialog=None):
        self.dialog = dialog or Gtk.Dialog(
            title='Choose export folder', transient_for=parent, modal=True, use_header_bar=False)
        self.dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Select folder', Gtk.ResponseType.OK)
        fit_dialog(self.dialog, parent, 540, 360)
        box = self.dialog.get_content_area()
        box.set_border_width(12)
        box.set_spacing(8)
        navigation = Gtk.Box(spacing=6)
        self.up = Gtk.Button(label='Up')
        self.home = Gtk.Button(label='Home')
        self.location = entry(directory)
        navigation.pack_start(self.up, False, False, 0)
        navigation.pack_start(self.home, False, False, 0)
        navigation.pack_start(self.location, True, True, 0)
        box.pack_start(navigation, False, False, 0)
        if getattr(self, 'saving', True):
            self.new_folder = Gtk.ToggleButton(label='New folder')
            navigation.pack_end(self.new_folder, False, False, 0)
            self.folder_row = Gtk.Box(spacing=6)
            self.folder_name = entry('')
            self.create_button = Gtk.Button(label='Create')
            self.folder_row.pack_start(Gtk.Label(label='Folder name:'), False, False, 0)
            self.folder_row.pack_start(self.folder_name, True, True, 0)
            self.folder_row.pack_start(self.create_button, False, False, 0)
            self.folder_row.show_all()
            self.folder_row.hide()
            self.folder_row.set_no_show_all(True)
            box.pack_start(self.folder_row, False, False, 0)
            self.new_folder.connect('toggled', self.toggle_folder)
            self.folder_name.connect('activate', self.create_folder)
            self.create_button.connect('clicked', self.create_folder)
        self.model = Gtk.ListStore(str, str, bool)
        self.tree = Gtk.TreeView(model=self.model)
        renderer = Gtk.CellRendererText()
        renderer.set_property('ellipsize', Pango.EllipsizeMode.END)
        from .file_rows import style_rows
        column = Gtk.TreeViewColumn('Folders (double-click to open)')
        icon = Gtk.CellRendererPixbuf()
        column.pack_start(icon, False)
        column.pack_start(renderer, True)
        column.add_attribute(renderer, 'text', 0)
        style_rows(column, icon, renderer, 2)
        self.tree.append_column(column)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.tree)
        box.pack_start(scroll, True, True, 0)
        self.show_hidden = hidden_toggle()
        self.show_hidden.connect('toggled', self.refresh_visibility)
        box.pack_start(self.show_hidden, False, False, 0)
        self.error = error_label()
        box.pack_start(self.error, False, False, 0)
        self.current = Path.cwd()
        self.up.connect('clicked', lambda *_: self.navigate(self.current.parent))
        self.home.connect('clicked', lambda *_: self.navigate(Path.home()))
        self.location.connect('activate', lambda *_: self.navigate(self.location.get_text()))
        self.tree.connect('row-activated', lambda view, path, column: self.navigate(self.model[path][1]))
        self.navigate(directory)

    def entries(self, path):
        show = self.show_hidden.get_active()
        return (p for p in path.iterdir() if show or not p.name.startswith('.'))

    def refresh_visibility(self, *_):
        selection = self.tree.get_selection()
        model, it = selection.get_selected()
        selected = model[it][1] if it is not None else None
        location = self.location.get_text()
        filename = getattr(self, 'filename', None)
        name = filename.get_text() if filename is not None else ''
        if not self.navigate(self.current):
            return
        self.location.set_text(location)
        if selected:
            for row in self.model:
                if row[1] == selected:
                    selection.select_iter(row.iter)
                    break
            else:
                if not getattr(self, 'saving', True) and name == Path(selected).name:
                    name = ''
        if filename is not None:
            filename.set_text(name)

    def toggle_folder(self, button):
        active = button.get_active()
        self.dialog.set_response_sensitive(Gtk.ResponseType.OK, not active)
        self.folder_row.set_visible(active)
        self.error.set_text('')
        if active:
            self.folder_name.grab_focus()
        else:
            self.folder_name.set_text('')

    def create_folder(self, *_):
        from p4vasp.single_atom_inputs import destination
        try:
            path = destination(self.location.get_text().strip(), self.folder_name.get_text())
            path.mkdir()
        except (OSError, ValueError) as error:
            self.error.set_text(str(error))
            return
        if self.navigate(path):
            self.new_folder.set_active(False)

    def navigate(self, directory):
        try:
            path = Path(directory).expanduser().absolute()
            folders = sorted((p for p in self.entries(path) if p.is_dir()), key=lambda p: p.name.casefold())
        except (OSError, ValueError) as exc:
            self.error.set_text('Could not open folder: '+str(exc))
            return False
        self.current = path
        self.location.set_text(str(path))
        self.model.clear()
        for folder in folders:
            self.model.append([folder.name, str(folder), True])
        self.up.set_sensitive(path.parent != path)
        self.error.set_text('')
        return True

    def run(self):
        self.dialog.show_all()
        try:
            while self.dialog.run() == Gtk.ResponseType.OK:
                text = self.location.get_text().strip()
                if not text:
                    self.error.set_text('Enter a folder path.')
                    continue
                if Path(text).expanduser().absolute() != self.current:
                    if not self.navigate(text):
                        continue
                model, selected = self.tree.get_selection().get_selected()
                path = Path(model[selected][1]) if selected is not None else self.current
                if path.is_dir():
                    return str(path)
                self.error.set_text('This folder is no longer available.')
            return None
        finally:
            self.dialog.destroy()


def confirm_files(parent, paths, *, delete=False):
    question = tr('Permanently delete the selected file?') if delete else tr('Replace existing files?')
    prompt = Gtk.MessageDialog(transient_for=parent, modal=True, use_header_bar=False,
                               message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.NONE,
                               text=question)
    prompt.format_secondary_text('\n'.join(map(str, paths)))
    prompt.add_buttons(tr('Cancel'), Gtk.ResponseType.CANCEL,
                       tr('Delete') if delete else tr('Replace'), Gtk.ResponseType.OK)
    prompt.set_default_response(Gtk.ResponseType.CANCEL)
    try:
        return prompt.run() == Gtk.ResponseType.OK
    finally:
        prompt.destroy()


class CompactFileDialog(FolderDialog):
    """File navigation using the bounded folder browser, without GtkFileChooser.

    Only model exports opt into file management and confirm replacement in the writer.
    Short entry requests and an expanding scroll area keep actions on screen.
    """
    def __init__(self, parent, directory, title, save_name=None, *, manage_files=False, dialog=None):
        self.manage_files = manage_files and save_name is not None
        self.saving=save_name is not None
        super().__init__(parent,directory,dialog=dialog)
        self.dialog.set_title(title)
        self.dialog.get_widget_for_response(Gtk.ResponseType.OK).set_label('Save' if self.saving else 'Open')
        self.dialog.set_default_response(Gtk.ResponseType.OK)
        fit_dialog(self.dialog,parent,580,390)
        self.tree.get_column(0).set_title('Folders and files (double-click to open)')
        self.filename=entry(save_name or '')
        self.filename.set_activates_default(True)
        row=Gtk.Box(spacing=8)
        row.pack_start(Gtk.Label(label='Filename:'),False,False,0)
        row.pack_start(self.filename,True,True,0)
        if self.manage_files:
            self.delete_button = Gtk.Button(label='Delete')
            self.delete_button.set_sensitive(False)
            self.delete_button.connect('clicked', self.delete_selected)
            row.pack_end(self.delete_button, False, False, 0)
        box=self.dialog.get_content_area()
        box.pack_start(row,False,False,0);box.reorder_child(row,1)
        self.tree.get_selection().connect('changed',self.selected)
        self.error.set_lines(3)
        self.error.set_ellipsize(Pango.EllipsizeMode.END)

    def navigate(self,directory):
        try:
            path=Path(directory).expanduser().absolute()
            if path.is_file() and hasattr(self,'filename'):
                self.navigate(path.parent)
                self.filename.set_text(path.name)
                self.dialog.get_widget_for_response(Gtk.ResponseType.OK).clicked()
                return True
            children = [(child, child.is_dir()) for child in self.entries(path)]
            children.sort(key=lambda item: (not item[1], item[0].name.casefold()))
        except (OSError,ValueError) as error:
            self.error.set_text('Could not open folder: '+str(error))
            return False
        self.current=path;self.location.set_text(str(path));self.model.clear()
        if hasattr(self,'filename') and not self.saving:self.filename.set_text('')
        for child, is_folder in children:
            self.model.append([child.name, str(child), is_folder])
        self.up.set_sensitive(path.parent!=path);self.error.set_text('')
        return True

    def selected_file(self):
        model, iterator = self.tree.get_selection().get_selected()
        if iterator is not None:
            path = Path(model[iterator][1])
            if path.is_file() and not path.is_symlink():
                return path

    def delete_selected(self, *_):
        path = self.selected_file()
        if path is None:
            return
        try:
            before = path.stat()
            if not confirm_files(self.dialog, [path], delete=True):
                return
            if path != self.selected_file() or path.stat() != before:
                self.navigate(self.current)
                return
            path.unlink()
            if self.filename.get_text() == path.name:
                self.filename.set_text('')
            self.navigate(self.current)
        except OSError as error:
            self.error.set_text(str(error))

    def selected(self,selection):
        if self.manage_files:
            self.delete_button.set_sensitive(self.selected_file() is not None)
        model,iterator=selection.get_selected()
        if iterator is None:return
        path=Path(model[iterator][1])
        if path.is_file():self.filename.set_text(path.name)
        elif not self.saving:self.filename.set_text('')

    def select_file(self,path):
        path=Path(path).expanduser().absolute()
        if self.navigate(path.parent):self.filename.set_text(path.name)

    def destination(self):
        location=self.location.get_text()
        if not location:raise ValueError('Enter a folder path.')
        directory=Path(location).expanduser().absolute()
        if not directory.is_dir():raise ValueError('Choose an existing folder, or paste a file path and press Enter.')
        name=self.filename.get_text()
        if not name:
            model,iterator=self.tree.get_selection().get_selected()
            if iterator is not None:
                path=Path(model[iterator][1])
                if path.is_dir():self.navigate(path);return None
            raise ValueError('Select a file or enter its filename.')
        path=(directory/Path(name).expanduser()).absolute()
        if path.is_dir():self.navigate(path);return None
        if self.saving:
            if not path.parent.is_dir():raise ValueError('Choose an existing destination folder.')
            if not self.manage_files and path.exists():raise ValueError('Choose a new filename; existing files are not overwritten.')
        elif not path.is_file():raise ValueError('The selected file does not exist.')
        return path

    def run(self):
        self.dialog.show_all()
        (self.filename if self.saving else self.tree).grab_focus()
        try:
            while self.dialog.run()==Gtk.ResponseType.OK:
                try:path=self.destination()
                except (ValueError,OSError) as error:
                    self.error.set_text(str(error));continue
                if path is not None:return str(path)
            return None
        finally:self.dialog.destroy()


class PngSaveDialog:
    def __init__(self, parent, directory=None):
        self.dialog = Gtk.Dialog(title='Export PNG', transient_for=parent,
                                 modal=True, use_header_bar=False)
        self.dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Export', Gtk.ResponseType.OK)
        self.dialog.set_default_response(Gtk.ResponseType.OK)
        fit_dialog(self.dialog, parent, 520, 210)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        grid.set_border_width(12)
        self.filename = entry('structure.png')
        self.folder = entry(directory or Path.cwd())
        self.filename.set_activates_default(True)
        self.folder.set_activates_default(True)
        self.browse = Gtk.Button(label='Browse…')
        self.browse.connect('clicked', self.on_browse)
        grid.attach(Gtk.Label(label='Filename:', xalign=0), 0, 0, 1, 1)
        grid.attach(self.filename, 1, 0, 2, 1)
        grid.attach(Gtk.Label(label='Folder:', xalign=0), 0, 1, 1, 1)
        grid.attach(self.folder, 1, 1, 1, 1)
        grid.attach(self.browse, 2, 1, 1, 1)
        self.error = error_label()
        grid.attach(self.error, 0, 2, 3, 1)
        self.dialog.get_content_area().add(grid)

    def on_browse(self, *_):
        directory = self.folder.get_text().strip()
        if not Path(directory).expanduser().is_dir():
            directory = str(Path.home())
        chosen = FolderDialog(self.dialog, directory).run()
        if chosen:
            self.folder.set_text(chosen)

    def destination(self):
        name = self.filename.get_text().strip()
        if not name or name in ('.', '..') or Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('Enter a filename. Put the directory in Folder.')
        suffix = Path(name).suffix
        if not suffix:
            name += '.png'
        elif suffix.lower() != '.png':
            raise ValueError('Use a PNG filename ending in .png.')
        directory = self.folder.get_text().strip()
        if not directory or not Path(directory).expanduser().is_dir():
            raise ValueError('Choose an existing folder.')
        path = Path(directory).expanduser().absolute()/name
        if path.is_dir():
            raise ValueError('The destination is a folder. Choose another filename.')
        return path

    def confirm_replace(self):
        confirm = Gtk.MessageDialog(transient_for=self.dialog, modal=True, use_header_bar=False,
                                    message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
                                    text='Replace the existing PNG?')
        confirm.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Replace', Gtk.ResponseType.OK)
        try:
            return confirm.run() == Gtk.ResponseType.OK
        finally:
            confirm.destroy()

    def run(self):
        self.dialog.show_all()
        self.filename.grab_focus()
        self.filename.select_region(0, -1)
        try:
            while self.dialog.run() == Gtk.ResponseType.OK:
                try:
                    path = self.destination()
                except (ValueError, OSError) as exc:
                    self.error.set_text(str(exc))
                    continue
                if path.exists() and not self.confirm_replace():
                    continue
                return str(path)
            return None
        finally:
            self.dialog.destroy()


def use_native_save(*, folder=False):
    """Shift-click keeps the compact file manager available for model deletion."""
    if folder and os.name == 'nt':
        # GIO on Windows does not flag names starting with a dot as hidden.
        return False
    event = Gtk.get_current_event()
    return (hasattr(Gtk, 'FileChooserNative') and
            not (event and getattr(event, 'state', 0) & Gdk.ModifierType.SHIFT_MASK))


def native_save_dialog(parent, directory, title, name=None, *, overwrite=False):
    """Keep native save panels for files. Folder pickers also offer visibility control."""
    action = Gtk.FileChooserAction.SELECT_FOLDER if name is None else Gtk.FileChooserAction.SAVE
    dialog = Gtk.FileChooserNative.new(tr(title), parent, action, None, None)
    dialog.set_modal(True)
    dialog.set_local_only(True)
    if name is None:
        add_hidden_toggle(dialog)
    dialog.set_create_folders(True)
    dialog.set_do_overwrite_confirmation(overwrite)
    folder = Path(directory or Path.cwd()).expanduser().absolute()
    if folder.is_file():
        folder = folder.parent
    dialog.set_current_folder(str(folder if folder.is_dir() else Path.home()))
    if name is not None:
        dialog.set_current_name(name)
    return dialog


def choose_output_folder(parent, directory, title):
    """The selected folder itself is the destination, including a newly created one."""
    if not use_native_save(folder=True):
        browser = FolderDialog(parent, directory or Path.cwd())
        browser.dialog.set_title(tr(title))
        return browser.run()
    dialog = native_save_dialog(parent, directory, title)
    try:
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            return dialog.get_filename()
    finally:
        dialog.destroy()


def choose_save_file(parent, directory, title, name, *, kind):
    """Use the desktop Save panel, preserving each writer's replacement rules."""
    png = kind == 'png'
    if kind != 'system' and not use_native_save():
        if png:
            return PngSaveDialog(parent, directory).run()
        return CompactFileDialog(parent, directory, title, name, manage_files=True).run()

    # Model files are confirmed by write_model_files after checking the target.
    dialog = native_save_dialog(parent, directory, title, name, overwrite=kind != 'model')
    try:
        while dialog.run() == Gtk.ResponseType.ACCEPT:
            selected = dialog.get_filename()
            if not selected:
                return None
            path = Path(selected)
            if png and not path.suffix:
                path = path.with_name(path.name + '.png')
                # The OS only checked the unsuffixed name.
                if path.is_file() and not confirm_files(parent, [path]):
                    continue
            if path.is_symlink() or (path.exists() and not path.is_file()):
                error = tr('Choose a regular file: %s') % path
            elif png and path.suffix.lower() != '.png':
                error = tr('Use a PNG filename ending in .png.')
            else:
                return str(path)
            warning = Gtk.MessageDialog(transient_for=parent, modal=True,
                                        message_type=Gtk.MessageType.WARNING,
                                        buttons=Gtk.ButtonsType.OK, text=error)
            try:
                warning.run()
            finally:
                warning.destroy()
        return None
    finally:
        dialog.destroy()
