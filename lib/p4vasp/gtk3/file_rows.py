"""Distinct folder and file rows for GTK3 open dialogs."""
from functools import lru_cache

import cairo
from gi.repository import GLib, Pango
from p4vasp.gtk3 import Gtk


@lru_cache(maxsize=2)
def _icon(folder):
    # GTK's fallback theme can return the same generic page for both kinds.
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 22, 22)
    cr = cairo.Context(surface)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    def polygon(points, fill, edge):
        cr.move_to(*points[0])
        for point in points[1:]:
            cr.line_to(*point)
        cr.close_path()
        cr.set_source_rgb(*fill)
        cr.fill_preserve()
        cr.set_source_rgb(*edge)
        cr.set_line_width(1)
        cr.stroke()

    if folder:
        edge = (.73, .44, .06)
        polygon([(1.5,4.5),(8,4.5),(10.5,7),(19.5,7),(19.5,18.5),(1.5,18.5)],
                (.96,.66,.16), edge)
        polygon([(1.5,9.5),(20.5,9.5),(19.5,18.5),(2.5,18.5)], (1,.82,.35), edge)
    else:
        edge = (.23,.43,.68)
        polygon([(4.5,2.5),(13,2.5),(17.5,7),(17.5,19.5),(4.5,19.5)], (.91,.96,1), edge)
        polygon([(13,2.5),(13,7),(17.5,7)], (.61,.78,.96), edge)
        for y, end in ((10.5,15),(13.5,15),(16.5,12)):
            cr.move_to(7,y)
            cr.line_to(end,y)
            cr.stroke()
    return surface


def style_rows(column, icon, name, folder_column):
    def render_icon(column, cell, model, iterator, data):
        cell.props.surface = _icon(model.get_value(iterator, folder_column))

    def render_name(column, cell, model, iterator, data):
        folder = model.get_value(iterator, folder_column)
        cell.props.weight = Pango.Weight.BOLD if folder else Pango.Weight.NORMAL

    icon.set_fixed_size(34, 28)
    name.set_padding(3, 4)
    column.set_cell_data_func(icon, render_icon)
    column.set_cell_data_func(name, render_name)


@lru_cache(maxsize=2048)
def _name_key(name):
    # Collation keys are bytes, including non-UTF8 sequences for some locales.
    return GLib.utf8_collate_key_for_filename(name or '', -1).encode('utf-8', 'surrogateescape')


def _compare_names(model, left, right, data):
    a, b = model.get_value(left, 6), model.get_value(right, 6)
    if a != b:
        descending = model.get_sort_column_id()[1] == Gtk.SortType.DESCENDING
        return -1 if a != descending else 1
    first = _name_key(model.get_value(left, 0))
    second = _name_key(model.get_value(right, 0))
    return (first > second) - (first < second)


def _style_model(tree, *args):
    model = tree.get_model()
    # GTK3 has no public file-row API. Check its schema before using the
    # cached directory flag, without making filesystem calls while drawing.
    if (model is None or model.__gtype__.name != 'GtkFileSystemModel'
            or model.get_n_columns() < 9
            or [model.get_column_type(i).name for i in (0, 4, 5, 6, 8)]
            != ['gchararray', 'GFile', 'gchararray', 'gboolean', 'CairoSurface']):
        return
    column = tree.get_column(0)
    cells = column.get_cells()
    if (len(cells) != 2 or not isinstance(cells[0], Gtk.CellRendererPixbuf)
            or not isinstance(cells[1], Gtk.CellRendererText)):
        return
    style_rows(column, *cells, 6)
    model.set_sort_func(0, _compare_names)


def style_chooser(widget):
    if isinstance(widget, Gtk.TreeView):
        widget.connect('notify::model', _style_model)
        _style_model(widget)
    elif isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            style_chooser(child)
