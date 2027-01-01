"""Startup artwork with the p4vasp logo, daily quote and file-opening hint."""
import math
import re
from functools import lru_cache
from pathlib import Path

import cairo
from gi.repository import Pango, PangoCairo

from p4vasp.version import DISPLAY_VERSION

_CHRISTMAS = DISPLAY_VERSION.endswith('_CHRISTMAS')

ACCENT = (.16, .45, .78)       # "py3" badge and cell frame
INK = (.16, .18, .22)
MUTED = (.42, .45, .50)
COPPER = (.80, .50, .25)
BLUE = (.30, .55, .85)


def _sphere(cr, x, y, r, color):
    red, green, blue = color
    gradient = cairo.RadialGradient(x-r*.3, y-r*.3, r*.05, x, y, r)
    gradient.add_color_stop_rgb(0, min(1, red*.6+.4), min(1, green*.6+.4), min(1, blue*.6+.4))
    gradient.add_color_stop_rgb(.65, red, green, blue)
    gradient.add_color_stop_rgb(1, red*.45, green*.45, blue*.45)
    cr.set_source(gradient)
    cr.arc(x, y, r, 0, 2*math.pi)
    cr.fill()


def draw_crystal(cr, cx, cy, size):
    """Body-centred cubic cell in an oblique projection, back atoms first."""
    s, d = size*.62, size*.30  # front edge, depth offset
    corner = lambda i, j, k: (cx-s/2+i*s+k*d-d/2, cy+s/2-j*s-k*d+d/2)
    edges = [((0, 0, 0), (1, 0, 0)), ((0, 1, 0), (1, 1, 0)), ((0, 0, 1), (1, 0, 1)), ((0, 1, 1), (1, 1, 1)),
             ((0, 0, 0), (0, 1, 0)), ((1, 0, 0), (1, 1, 0)), ((0, 0, 1), (0, 1, 1)), ((1, 0, 1), (1, 1, 1)),
             ((0, 0, 0), (0, 0, 1)), ((1, 0, 0), (1, 0, 1)), ((0, 1, 0), (0, 1, 1)), ((1, 1, 0), (1, 1, 1))]
    cr.set_source_rgb(*ACCENT)
    cr.set_line_width(max(1., size*.018))
    for a, b in edges:
        cr.move_to(*corner(*a)); cr.line_to(*corner(*b))
    cr.stroke()
    radius = size*.085
    for k in (1, 0):  # back face, then centre atom, then front face
        for i in (0, 1):
            for j in (0, 1):
                _sphere(cr, *corner(i, j, k), radius, COPPER)
        if k == 1:
            _sphere(cr, *corner(.5, .5, .5), radius*1.25, BLUE)


def _layout(widget, text, size, *, bold=False, italic=False, width=None, center=True):
    layout = widget.create_pango_layout(text)
    from p4vasp.windows_text import ui_family
    font = Pango.FontDescription(ui_family('Sans'))
    font.set_absolute_size(size*Pango.SCALE)
    if bold: font.set_weight(Pango.Weight.BOLD)
    if italic: font.set_style(Pango.Style.ITALIC)
    layout.set_font_description(font)
    if width is not None:
        layout.set_width(int(width*Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    if center: layout.set_alignment(Pango.Alignment.CENTER)
    return layout


def _size(layout):
    w, h = layout.get_pixel_size()
    return w, h


@lru_cache(maxsize=1)
def _artwork():
    from gi.repository import GLib
    from p4vasp import p4vasp_home
    from p4vasp.gtk3 import GdkPixbuf
    image = 'welcome-christmas.png' if _CHRISTMAS else 'welcome-2027-wide.png'
    try:
        return GdkPixbuf.Pixbuf.new_from_file(str(Path(p4vasp_home)/'data/images'/image))
    except GLib.Error:
        return None


@lru_cache(maxsize=1)
def _ambient(image):
    from p4vasp.gtk3 import GdkPixbuf
    return image.scale_simple(12, 9, GdkPixbuf.InterpType.BILINEAR)


def _background(cr, width, height, header, footer):
    from p4vasp.gtk3 import Gdk
    cr.save()
    cr.set_operator(cairo.OPERATOR_OVER)
    paper = cairo.LinearGradient(0, 0, 0, height)
    for offset in (0, 1):
        paper.add_color_stop_rgb(offset, 1., .976, .95)
    paper.add_color_stop_rgb(.5, 1., .91, .84)
    cr.set_source(paper)
    cr.paint()
    image = _artwork()
    available = height - header - footer
    if image is None or available <= 0 or width <= 0:
        cr.restore()
        return
    iw, ih = image.get_width(), image.get_height()
    # The panorama has scenery at both ends. Keep its central 80% (all
    # characters and balloons) visible even in a narrow window.
    safe_width = .8*iw if iw > 2*ih else iw
    scale = min(width/safe_width, available/ih)
    w, h = iw*scale, ih*scale
    x, y = (width-w)/2, header + (available-h)/2
    if iw > 2*ih and x > 0 and width >= 10:
        # Use up to 5% of the foreground rug before widening the scenery.
        # Anchor the top so the balloons stay intact.
        scale = min(width/iw, available/(.95*ih))
        w = iw*scale
        cr.rectangle(0, header, width, available)
        cr.clip()
        cr.translate(0, header)
        Gdk.cairo_set_source_pixbuf(cr, image, 0, 0)
        pattern = cr.get_source()
        pattern.set_filter(cairo.FILTER_BEST)
        pattern.set_extend(cairo.EXTEND_REFLECT)
        # Keep the central 76% at uniform scale. Join on whole pixels to
        # avoid hairline seams. Cap distortion on exceptionally wide panels.
        join = round((width-.76*w)/2)
        edge_scale = min(1.5*scale, join/((w-width)/2+join))
        for start, end, sx, anchor in ((0, join, edge_scale, join),
                                       (join, width-join, scale, width/2),
                                       (width-join, width, edge_scale, width-join)):
            source_x = iw/2 + (anchor-width/2)/scale
            pattern.set_matrix(cairo.Matrix(xx=1/sx, yy=1/scale, x0=source_x-anchor/sx))
            cr.rectangle(start, 0, end-start, available)
            cr.fill()
        cr.restore()
        return
    if x > 0.5 or h < available-1:
        # Extend soft colours into the margins, fading to paper at both labels.
        ambient = _ambient(image)
        cr.save()
        cr.translate(0, header)
        cr.scale(width/ambient.get_width(), available/ambient.get_height())
        Gdk.cairo_set_source_pixbuf(cr, ambient, 0, 0)
        cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR)
        fade = cairo.LinearGradient(0, 0, 0, ambient.get_height())
        for stop, alpha in ((0, 0), (.18, .36), (.82, .36), (1, 0)):
            fade.add_color_stop_rgba(stop, 1, 1, 1, alpha)
        cr.mask(fade)
        cr.restore()
    cr.rectangle(x, y, w, h)
    cr.clip()
    cr.translate(x,y)
    cr.scale(scale,scale)
    Gdk.cairo_set_source_pixbuf(cr,image,0,0)
    cr.get_source().set_extend(cairo.EXTEND_PAD)
    cr.get_source().set_filter(cairo.FILTER_BEST)
    cr.paint()
    cr.restore()


def _hint_layout(widget, text, scale, width, *, stacked=False):
    if stacked:
        text = re.sub(r'([:：,，、،])\s*', r'\1\n', text)
    layout = _layout(widget, text, 13*scale, bold=True, width=max(1, width-20*scale))
    # Keep the translated sentence intact. Pango indexes UTF-8 bytes.
    attrs = Pango.AttrList()
    def highlight(start, end, rgb):
        attr = Pango.attr_foreground_new(*(channel*257 for channel in rgb))
        attr.start_index = len(text[:start].encode())
        attr.end_index = len(text[:end].encode())
        attrs.insert(attr)

    menu = re.search(r'[:：]\s*([^,，、،]+›[^,，、،]+)[,，、،]', text)
    command = text.find('p4v POSCAR')
    if menu:
        highlight(*menu.span(1), (25, 82, 170))
        if command > menu.end():
            highlight(menu.end(), command, (0, 106, 94))
    if command >= 0:
        highlight(command, command+len('p4v POSCAR'), (165, 40, 84))
    layout.set_attributes(attrs)
    return layout


def draw_welcome(widget, cr, quote_body='', quote_source='',
                 hint='Open a structure: File › Open, drag files here, or run p4v POSCAR',
                 quote_mark=False):
    """Frame the startup artwork with a heading and file hint. Return the logo box.

    quote_mark: draw a ⓘ after the quote's source (developed from a user's suggestion); its box is
    widget.welcome_mark_box (x, y, width, height) or None, for the tooltip.
    """
    width, height = widget.get_allocated_width(), widget.get_allocated_height()
    scale = max(.55, min(1.35, max(width/700.,.84), width/490., height/490.))
    image = _artwork()
    wide = (image is not None and width >= 600 and
            width >= 1.08*height*image.get_width()/image.get_height())
    if wide:
        scale = min(scale, max(.88, width/960.))
    from p4vasp.i18n import tr
    title = _layout(widget, 'p4vasp', 26*scale, bold=True, center=False)
    badge = _layout(widget, 'py3', 13*scale, bold=True, center=False)
    crystal = 41*scale
    tw, th = _size(title); bw, bh = _size(badge)
    pad_x, pad_y = 6*scale, 2*scale
    mark_width = crystal + 8*scale + tw + 6*scale + bw + 2*pad_x
    mark_height = max(crystal, th)
    subtitle = _layout(widget, tr('VASP visualization and analysis · Python 3'),
                       10*scale, width=mark_width+20*scale)
    logo_height = mark_height+_size(subtitle)[1]
    # Use the horizontal space beside a full-height illustration for the text.
    # Fall back to stacked rows if the translated copy needs more room.
    rail = 0
    if wide:
        spare = width-height*image.get_width()/image.get_height()
        rail = max(mark_width+44*scale, min(.40*width, spare))
    while True:
        left = (rail-mark_width)/2 if rail else 20*scale
        text_left = 24*scale if rail else left+mark_width+22*scale
        text_width = max(60, (rail or width)-text_left-24*scale)
        quote = _layout(widget, quote_body, 14*scale, italic=True, width=text_width) if quote_body else None
        source = _layout(widget, quote_source, 12*scale, width=text_width) if quote_source else None
        quote_height = sum(_size(t)[1]+4*scale for t in (quote,source) if t)
        tip = _hint_layout(widget, tr(hint), scale, rail or width, stacked=bool(rail))
        if rail:
            tip.set_spacing(int(5*scale*Pango.SCALE))
        footer = _size(tip)[1]+12*scale
        if not rail or logo_height+quote_height+footer+64*scale <= height:
            break
        rail = 0

    if rail:
        gap = (height-logo_height-quote_height-footer)/4
        top = gap
        y = top+logo_height+gap
        tip_y = y+quote_height+gap+6*scale
        cr.save()
        paper = cairo.LinearGradient(0, 0, rail, height)
        paper.add_color_stop_rgb(0, 1, .975, .94)
        paper.add_color_stop_rgb(1, 1, .89, .84)
        cr.set_source(paper)
        cr.paint()
        cr.rectangle(rail, 0, width-rail, height)
        cr.clip()
        cr.translate(rail, 0)
        _background(cr, width-rail, height, 0, 0)
        cr.restore()
    else:
        header = max(logo_height,quote_height)+10*scale
        top = (header-logo_height)/2
        y = (header-quote_height)/2
        tip_y = height-footer+6*scale
        _background(cr,width,height,header,footer)

    # Logo: crystal + wordmark + badge on one line.
    draw_crystal(cr, left+crystal/2, top+mark_height/2, crystal)
    x = left+crystal+8*scale
    cr.set_source_rgb(*INK)
    cr.move_to(x, top+(mark_height-th)/2)
    PangoCairo.show_layout(cr, title)
    bx, by = x+tw+6*scale, top+(mark_height-th)/2+th*.62-bh/2-pad_y
    w_badge, h_badge, r = bw+2*pad_x, bh+2*pad_y, (bh+2*pad_y)/2
    cr.new_sub_path()
    cr.arc(bx+w_badge-r, by+r, r, -math.pi/2, math.pi/2)
    cr.arc(bx+r, by+r, r, math.pi/2, 3*math.pi/2)
    cr.close_path()
    cr.set_source_rgb(*ACCENT); cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.move_to(bx+pad_x, by+pad_y)
    PangoCairo.show_layout(cr, badge)
    logo = (left, top, mark_width, mark_height)

    cr.set_source_rgb(*INK)
    cr.move_to(left-10*scale,top+mark_height)
    PangoCairo.show_layout(cr,subtitle)
    widget.welcome_mark_box = None
    last = source or quote
    for layout, color, gap in ((quote, INK, 0), (source, MUTED, 4*scale)):
        if layout is None: continue
        y += gap
        cr.set_source_rgb(*color)
        cr.move_to(text_left, y)
        PangoCairo.show_layout(cr, layout)
        if quote_mark and layout is last:
            # Small circled i, superscript-like, right after the last line of the source.
            it = layout.get_iter()
            while it.next_line(): pass
            line = it.get_line_extents()[1]   # last line, layout coordinates (Pango units)
            r = 7*scale
            cx = text_left+(line.x+line.width)/Pango.SCALE+r+3*scale
            cy = y+line.y/Pango.SCALE+r*.75   # raised like a superscript
            cr.save()
            cr.new_path()
            cr.set_source_rgb(*ACCENT); cr.set_line_width(max(1., 1.3*scale))
            cr.arc(cx, cy, r, 0, 2*math.pi); cr.stroke()
            mark = _layout(widget, 'i', 11*scale, bold=True, center=False)
            mw, mh = _size(mark)
            cr.move_to(cx-mw/2, cy-mh/2); PangoCairo.show_layout(cr, mark)
            cr.restore()
            widget.welcome_mark_box = (cx-r-3, cy-r-3, 2*r+6, 2*r+6)
        y += _size(layout)[1]
    cr.set_source_rgb(*INK)
    cr.move_to(10*scale,tip_y)
    PangoCairo.show_layout(cr, tip)
    return logo
