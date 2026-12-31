"""Selectable, automatically scrolling output for local calculations."""
from p4vasp.gtk3 import Gtk


class CalculationOutput(Gtk.ScrolledWindow):
    def __init__(self):
        super().__init__()
        self.last_output = None
        self.output_log = None
        self.pending = None
        self.output = Gtk.TextView(editable=False, cursor_visible=True)
        self.output.set_monospace(True)
        self.output.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.add(self.output)
        self.log_adjustment = self.get_vadjustment()
        self.follow_output = True
        self.log_adjustment.connect('changed', self.scroll_to_latest)
        self.log_adjustment.connect('value-changed', self.log_scrolled)

    def log_scrolled(self, adj):
        self.follow_output = adj.get_upper() - adj.get_page_size() - adj.get_value() <= 2

        if self.follow_output and self.pending is not None:
            self.update_output(*self.pending)

    def scroll_to_latest(self, adj):
        # GTK can increase the range several times while laying out wrapped lines.
        if self.follow_output:
            adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))

    def update_output(self, output, key):
        new_log = self.output_log != key
        # Hold the snapshot while reading, even when its lines have left the
        # rolling 64 KiB window. Keep only the latest pending snapshot.
        if not new_log and not self.follow_output:
            self.pending = (output, key)
            return
        self.pending = None
        if not new_log and output == self.last_output:
            return
        buf = self.output.get_buffer()
        if not new_log and self.last_output and output.startswith(self.last_output):
            buf.insert(buf.get_end_iter(), output[len(self.last_output):])
        else:
            buf.set_text(output)
        self.last_output = output
        self.output_log = key
        self.follow_output = True
        self.scroll_to_latest(self.log_adjustment)
