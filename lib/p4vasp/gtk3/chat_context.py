"""AI chat page: preview and copy a local summary; no chat service or upload."""
from p4vasp.gtk3 import Gtk, Gdk
from p4vasp.chat_context import format_context


class ChatContextPage(Gtk.Box):
    """Summary text of the current model with a Copy button (main-window page)."""

    def __init__(self, refresh_source=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_border_width(12)
        self.refresh_source = refresh_source
        self.structure, self.source, self.incar_loader = None, 'No active system', None
        self._incar = None; self.text = ''
        title = Gtk.Label(xalign=0); title.set_markup('<b>AI chat</b>')
        self.pack_start(title, False, False, 0)
        help_text = Gtk.Label(label='Copy this summary of the current model, paste it into ChatGPT, Claude or '
                              'another chat, then add your question. Default: compact summary without atomic '
                              'coordinates; full POSCAR uses more tokens. Nothing is uploaded by p4vasp.', xalign=0)
        help_text.set_line_wrap(True); help_text.get_style_context().add_class('dim-label')
        self.pack_start(help_text, False, False, 0)
        options = Gtk.Box(spacing=12)
        self.full = Gtk.CheckButton(label='Include full POSCAR')
        self.incar = Gtk.CheckButton(label='Include INCAR')
        for widget in (self.full, self.incar):
            options.pack_start(widget, False, False, 0)
            widget.connect('toggled', self.refresh)
        self.pack_start(options, False, False, 0)
        scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_shadow_type(Gtk.ShadowType.IN)
        self.preview = Gtk.TextView(); self.preview.set_editable(False); self.preview.set_monospace(True)
        self.preview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        for side in ('left', 'right', 'top', 'bottom'):
            getattr(self.preview, 'set_%s_margin' % side)(8)
        scroll.add(self.preview); self.pack_start(scroll, True, True, 0)
        bottom = Gtk.Box(spacing=8)
        self.status = Gtk.Label(xalign=0); self.status.set_line_wrap(True)
        bottom.pack_start(self.status, True, True, 0)
        self.reload_button = Gtk.Button(label='Refresh')
        self.reload_button.set_tooltip_text('Read the current system and Show frame again')
        self.reload_button.connect('clicked', self.reload)
        self.copy_button = Gtk.Button(label='Copy')
        self.copy_button.get_style_context().add_class('suggested-action')
        self.copy_button.connect('clicked', self.copy)
        bottom.pack_end(self.copy_button, False, False, 0); bottom.pack_end(self.reload_button, False, False, 0)
        self.pack_start(bottom, False, False, 0)
        self.refresh()

    def load(self, structure, source, incar_loader=None):
        """Snapshot to summarize; INCAR is read only when its box is ticked."""
        self.structure, self.source, self.incar_loader = structure, source, incar_loader
        self._incar = None
        self.full.set_sensitive(structure is not None)
        self.incar.set_sensitive(incar_loader is not None)
        if incar_loader is None:
            self.incar.set_active(False)
        self.refresh()

    def reload(self, *args):
        if self.refresh_source is not None:
            self.refresh_source()

    def refresh(self, *args):
        try:
            if self.incar.get_active() and self._incar is None and self.incar_loader is not None:
                self._incar = str(self.incar_loader())
            self.text = format_context(self.structure, self.source, self.full.get_active() and self.structure is not None,
                                       self._incar if self.incar.get_active() else None)
            self.preview.get_buffer().set_text(self.text)
            self.copy_button.set_sensitive(True)
            self.status.set_text('%d characters. Token count depends on the model.' % len(self.text))
        except Exception as error:
            self.text = ''
            self.preview.get_buffer().set_text('')
            self.copy_button.set_sensitive(False)
            self.status.set_text('Cannot prepare the summary: %s' % error)

    def copy(self, *args):
        if self.text:
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(self.text, -1); clipboard.store()
            self.status.set_text('Copied. Paste into your chat and add your question.')


class GuidePage(Gtk.Box):
    """Local help stays available before the user configures a model."""

    def __init__(self):
        from gi.repository import GLib
        from p4vasp.ai.guide import TOPICS, instructions
        from p4vasp.i18n import tr

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=12)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(tr('Search the guide by task or menu name'))
        self.pack_start(self.search, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_end=12)
        self.scroll.add(content)
        self.pack_start(self.scroll, True, True, 0)
        self.rows = {}
        for key in TOPICS:
            title, steps = instructions(key, tr).split('\n', 1)
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
            heading = Gtk.Label(xalign=0)
            heading.set_markup('<b>%s</b>' % GLib.markup_escape_text(title))
            body = Gtk.Label(label=steps, xalign=0, selectable=True)
            for label in (heading, body):
                label.set_line_wrap(True)
                label.set_max_width_chars(74)
                row.pack_start(label, False, False, 0)
            content.pack_start(row, False, False, 0)
            # English menu names remain searchable in translated editions.
            self.rows[key] = row, ' '.join((key, title, steps, instructions(key))).casefold()
        self.empty = Gtk.Label(label=tr('No matching topics. Try another keyword.'), xalign=0)
        self.empty.set_no_show_all(True)
        content.pack_start(self.empty, False, False, 0)
        self.search.connect('changed', self.filter_topics)

    def filter_topics(self, entry):
        words = entry.get_text().casefold().strip(' ?？').split()
        filler = {'how', 'can', 'i', 'do', 'to', 'the', 'a', 'in', 'p4vasp', 'set', 'change'}
        words = [word for word in words if word not in filler] or words
        found = False
        for row, text in self.rows.values():
            visible = all(word in text for word in words)
            row.set_no_show_all(not visible)
            row.set_visible(visible)
            found |= visible
        self.empty.set_visible(not found)
        self.scroll.get_vadjustment().set_value(0)
