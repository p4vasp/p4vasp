"""Export the displayed DOS curves, without rereading or renormalizing a calculation."""
import csv
from contextlib import ExitStack
import math
from pathlib import Path


def energy_limits(graph, vertical):
    if vertical:
        return graph.world_ymin, graph.world_ymax
    return graph.world_xmin, graph.world_xmax


def curves(graph):
    return [curve for curve in graph if not curve.hidden and curve.line and len(curve)]


def grid_limits(lines, vertical):
    index = int(vertical)
    return min(line[0][index] for line in lines), max(line[-1][index] for line in lines)


def energy_window(graph, vertical, lower, upper):
    """Validate both limits before the caller changes any axes."""
    lines = curves(graph)
    if not lines:
        raise ValueError('No DOS curves to display.')
    first, last = grid_limits(lines, vertical)
    try:
        lo = float(lower) if lower.strip() else first
        hi = float(upper) if upper.strip() else last
    except ValueError:
        raise ValueError('Enter numeric energy limits.') from None
    if not (math.isfinite(hi-lo) and hi-lo > 1e-10 and lo < last and hi > first):
        raise ValueError('Choose increasing limits that overlap the DOS grid.')
    return lo, hi


def fit_density(graph, vertical):
    """Include the two energy boundaries even in a window between grid samples."""
    values = [density for curve in curves(graph)
              for _, _, density in _segments(graph, curve, vertical, clip_density=False)]
    if not values:
        return
    low, high = min(values), max(values)
    if low == high:
        low, high = low - 1, high + 1
    if vertical:
        graph.world_xmin, graph.world_xmax = low, high
    else:
        graph.world_ymin, graph.world_ymax = low, high


def _segments(graph, curve, vertical, clip_density=True):
    """Use the renderer's line clipping, breaking paths where they leave the view."""
    lo, hi = energy_limits(graph, vertical)
    bottom, top = energy_limits(graph, not vertical) if clip_density else (-math.inf, math.inf)
    points = [(p[1], p[0]) for p in curve] if vertical else curve.data
    lines = graph.world.clipPolyline(lo, bottom, hi, top, points)
    segment = 0
    previous = None
    for x, y, end_x, end_y in lines:
        if (x, y) == (end_x, end_y):
            continue
        if previous != (x, y):
            segment += 1
            yield segment, x, y
        yield segment, end_x, end_y
        previous = (end_x, end_y)


def _write_csv(stream, graph, vertical):
    writer = csv.writer(stream)
    writer.writerow(('curve_id', 'label', 'segment', 'energy_eV', 'dos_states_per_eV', 'interpolated'))
    styles = {}
    for index, curve in enumerate(curves(graph), 1):
        label = str(curve.legend or '')
        # A user-supplied legend should remain text when opened in a spreadsheet.
        safe_label = "'" + label if label.lstrip().startswith(('=', '+', '-', '@')) else label
        samples = {p[int(vertical)] for p in curve}
        for segment, energy, density in _segments(graph, curve, vertical):
            if index not in styles:
                color = graph.resolveColor(curve.line_color)
                styles[index] = (label, (color.red, color.green, color.blue), curve.line_width)
            writer.writerow((index, safe_label, segment, energy, density, int(energy not in samples)))
    if not styles:
        raise ValueError('No DOS curves in the current view.')
    return styles


def _script(graph, vertical, styles):
    # Serialize all user text as Python literals, never as source fragments.
    settings = dict(vertical=vertical, styles=styles, legend=bool(graph.legend),
                    title=graph.title or '', subtitle=graph.subtitle or '',
                    xlim=tuple(map(float, energy_limits(graph, False))),
                    ylim=tuple(map(float, energy_limits(graph, True))),
                    xlabel=graph.xaxis.label or '', ylabel=graph.yaxis.label or '')
    return '''"""Plot the adjacent DOS CSV with Python 3 and Matplotlib. Run with --save to write a new PNG."""
import csv
from pathlib import Path
import sys

import matplotlib.pyplot as plt

settings = ''' + repr(settings) + '''

source = Path(__file__).with_suffix(".csv")
segments = {}
with source.open(encoding="utf-8-sig", newline="") as stream:
    for row in csv.DictReader(stream):
        key = int(row["curve_id"]), int(row["segment"])
        point = float(row["energy_eV"]), float(row["dos_states_per_eV"])
        segments.setdefault(key, []).append(point[::-1] if settings["vertical"] else point)

fig, ax = plt.subplots(figsize=(8, 6), constrained_layout=True)
for (curve, segment), points in segments.items():
    label, color, width = settings["styles"][curve]
    ax.plot(*zip(*points), color=color, linewidth=width,
            label=label if segment == 1 and label else "_nolegend_")
ax.set(xlim=settings["xlim"], ylim=settings["ylim"],
       xlabel=settings["xlabel"], ylabel=settings["ylabel"])
ax.set_title("\\n".join(filter(None, (settings["title"], settings["subtitle"]))))
if settings["legend"] and ax.get_legend_handles_labels()[0]:
    ax.legend()
if "--save" in sys.argv:
    with source.with_name(source.stem + "_replot.png").open("xb") as output:
        fig.savefig(output, format="png", dpi=150)
else:
    plt.show()
'''


def save_plot(path, graph, vertical, *, python=True, png_writer=None):
    """Exclusively create companion files and roll back a partial export."""
    target = Path(path).expanduser().absolute()
    created = []
    with ExitStack() as cleanup:
        def create(file, mode='x', **kwargs):
            stream = file.open(mode, **kwargs)
            cleanup.callback(file.unlink, missing_ok=True)
            created.append(file)
            return stream

        with create(target.with_suffix('.csv'), encoding='utf-8-sig', newline='') as stream:
            styles = _write_csv(stream, graph, vertical)
        if python:
            with create(target.with_suffix('.py'), encoding='utf-8') as stream:
                stream.write(_script(graph, vertical, styles))
        if png_writer:
            with create(target, 'xb') as stream:
                png_writer(stream)
        cleanup.pop_all()
    return created
