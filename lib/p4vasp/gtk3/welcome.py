"""Welcome screen for the empty startup structure view: p4vasp-py3 logo, the daily quote
and, under it, the community QR codes (QQ群, 公众号, 大师兄科研群, 百度网盘下载).

Logo and text are drawn with Cairo and Pango, so they stay sharp at any HiDPI scale; the QR
codes are the user's images from figures/, scaled for the device pixels.
"""
import math
from functools import lru_cache
from pathlib import Path

import cairo
from gi.repository import Pango, PangoCairo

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


def _qr_source(qr, size):
    """The QR pixbuf at size device pixels, cached; smooth filter so the modules stay scannable."""
    from p4vasp.gtk3 import GdkPixbuf
    cache = qr.setdefault('scaled', {})
    if size not in cache:
        cache.clear()
        cache[size] = qr['pixbuf'].scale_simple(size, size, GdkPixbuf.InterpType.HYPER)
    return cache[size]


@lru_cache(maxsize=1)
def _artwork():
    from gi.repository import GLib
    from p4vasp import p4vasp_home
    from p4vasp.gtk3 import GdkPixbuf
    try:
        return GdkPixbuf.Pixbuf.new_from_file(str(Path(p4vasp_home)/'data/images/welcome.jpg'))
    except GLib.Error:
        return None  # Leave the viewer gradient intact on incomplete installations.


def _background(cr, width, height, header, footer):
    from p4vasp.gtk3 import Gdk
    image = _artwork()
    if image is None:
        return
    iw, ih = image.get_width(), image.get_height()
    # Preserve both rows of faces. Fade the edges into the page on wide displays.
    scale = min(width/iw, (height-header-footer)/(.72*ih))
    if scale <= 0:
        return
    w, h = iw*scale, ih*scale
    x, y = (width-w)/2, header + (height-header-footer)/2 - .445*h
    cr.save()
    cr.set_source_rgb(1.,.91,.84)
    cr.paint()
    cr.translate(x,y)
    cr.scale(scale,scale)
    Gdk.cairo_set_source_pixbuf(cr,image,0,0)
    cr.get_source().set_filter(cairo.FILTER_BEST)
    edge = cairo.LinearGradient(0,0,iw,0)
    fade = min(.115,x/w)
    for offset,alpha in ((0,0),(fade,1),(1-fade,1),(1,0)):
        edge.add_color_stop_rgba(offset,1,1,1,alpha)
    cr.mask(edge)
    cr.restore()
    wash = cairo.LinearGradient(0,0,0,height)
    start, end = max(header,y), min(height-footer,y+h)
    feather = min(24., (end-start)*.12)
    for offset,alpha in ((0,.98),(start,1 if y >= header else .91),(start+feather,0),
                         (end-feather,0),(end,1 if y+h <= height-footer else .93),(height,1)):
        wash.add_color_stop_rgba(max(0,min(1,offset/height)),1.,.976,.95,alpha)
    cr.set_source(wash)
    cr.paint()


def draw_welcome(widget, cr, quote_body='', quote_source='',
                 hint='Open a structure: File › Open, drag files here, or run p4v POSCAR', qr_codes=(),
                 quote_mark=False):
    """Frame the startup artwork with a heading and QR row. Return the logo box.

    qr_codes: dicts with 'pixbuf' (square QR image) and 'label'.  Their on-screen boxes are kept
    in widget.welcome_qr_boxes as (x, y, width, height, index) for click handling.
    quote_mark: draw a ⓘ after the quote's source (developed from a user's suggestion); its box is
    widget.welcome_mark_box (x, y, width, height) or None, for the tooltip.
    """
    width, height = widget.get_allocated_width(), widget.get_allocated_height()
    scale = max(.55, min(1.35, max(width/700.,.84), width/490., height/490.))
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
    left = 20*scale
    text_left = left+mark_width+22*scale
    text_width = max(60, width-text_left-24*scale)
    quote = _layout(widget, quote_body, 14*scale, italic=True, width=text_width) if quote_body else None
    source = _layout(widget, quote_source, 12*scale, width=text_width) if quote_source else None
    quote_height = sum(_size(t)[1]+4*scale for t in (quote,source) if t)
    logo_height = mark_height+_size(subtitle)[1]
    header = max(logo_height,quote_height)+16*scale
    top = (header-logo_height)/2

    tip = _layout(widget, tr(hint), 12*scale, width=width-20*scale)
    count = len(qr_codes)
    slot = min(188*scale, (width-16*scale)/max(1,count))
    horizontal = slot >= 145*scale
    qr_size = max(1,round(min(69*scale,slot*.48 if horizontal else slot*.76)))
    label_width = slot-qr_size-12*scale if horizontal else slot
    qr_labels = [_layout(widget, qr['label'], 11*scale, width=label_width) for qr in qr_codes]
    label_height = max((_size(label)[1] for label in qr_labels),default=0)
    row = max(label_height,qr_size) if horizontal else qr_size+6*scale+label_height
    footer = (row+16*scale if count else 0)+_size(tip)[1]+12*scale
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
    y = (header-quote_height)/2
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
    widget.welcome_qr_boxes = []
    if qr_codes:
        y = height-footer+8*scale
        start = (width-slot*count)/2
        factor = max(1, widget.get_scale_factor())
        from p4vasp.gtk3 import Gdk
        for index, (qr, label) in enumerate(zip(qr_codes, qr_labels)):
            origin = start+slot*index
            x = origin+(6*scale if horizontal else (slot-qr_size)/2)
            cr.save()
            cr.set_source_rgb(1, 1, 1)  # quiet zone stays white in dark mode too
            cr.rectangle(x-4*scale, y-4*scale, qr_size+8*scale, qr_size+8*scale); cr.fill()
            cr.translate(x, y); cr.scale(1/factor, 1/factor)
            Gdk.cairo_set_source_pixbuf(cr, _qr_source(qr, qr_size*factor), 0, 0)
            cr.paint()
            cr.restore()
            cr.set_source_rgb(*INK)
            if horizontal:
                cr.move_to(x+qr_size+6*scale,y+(qr_size-_size(label)[1])/2)
            else:
                cr.move_to(origin,y+qr_size+6*scale)
            PangoCairo.show_layout(cr, label)
            widget.welcome_qr_boxes.append((x, y, qr_size, qr_size, index))
    cr.set_source_rgb(*INK)
    cr.move_to(10*scale,height-_size(tip)[1]-6*scale)
    PangoCairo.show_layout(cr, tip)
    return logo
