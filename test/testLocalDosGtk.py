"""Exercise the real Local DOS control and plot without desktop windows."""
import csv
import os
from unittest.mock import patch
from pathlib import Path
import sys
import tempfile
import traceback

from dos_projected_fixtures import projected_calculation


def main():
    from p4vasp import scheduler, setMessageDriver
    from p4vasp.message import MessageDriver
    from p4vasp.SystemPM import getSystem
    from p4vasp.applet import applets, appletfactory
    from p4vasp.applet.ElectronicApplet import ElectronicApplet
    from p4vasp.applet.ElectronicControlApplet import ElectronicControlApplet
    from p4vasp.gtk3 import Gtk

    assert Gtk.init_check()[0]
    setMessageDriver(MessageDriver(printing=0))

    def drain():
        for _ in range(500):
            if len(scheduler()):
                next(scheduler())
            elif Gtk.events_pending():
                Gtk.main_iteration()
            else:
                return
        raise AssertionError("Local DOS did not finish")

    with tempfile.TemporaryDirectory() as tmp:
        folder = projected_calculation(Path(tmp), spin=False, xml=True)
        xml = folder / 'vasprun.xml'
        xml.write_text(xml.read_text().replace('<field>dx2</field>', '<field>x2-y2</field>'))
        appletfactory().registerApplets()
        windows = []

        def host(repo, applet):
            if applet.applet_ready:
                return
            applet.applet_ready = True
            window = Gtk.OffscreenWindow()
            windows.append(window)
            window.set_default_size(1100, 700)
            window.add(applet.createPanel())
            applet.initUI()
            applet.show()
            window.show_all()

        applets().notify_on_append.append(host)
        plot = applets().getActive(ElectronicApplet)
        drain()
        graph_menu, show, shortcut, density = plot.menubar.get_children()
        assert graph_menu.get_submenu() and show.get_label() == 'Show'
        assert shortcut.get_label() == 'Local DOS+bands control'
        assert shortcut.get_mapped() and shortcut.get_sensitive()
        bounds = shortcut.get_allocation()
        assert bounds.x >= show.get_allocation().x + show.get_allocated_width()
        assert bounds.x + bounds.width <= plot.menubar.get_allocated_width()
        assert density.get_label() == 'Density' and density.get_mapped()
        box = density.get_allocation()
        assert bounds.x + bounds.width <= box.x
        assert box.x + box.width <= plot.menubar.get_allocated_width()
        with patch('p4vasp.applet.getAppletFrame') as frame:
            density.activate()
            item = frame.return_value.getMenuItem
            item.assert_called_once_with(['Analysis', 'Electronic density export'])
            item.return_value.activate.assert_called_once()
        shortcut.activate()
        drain()
        control = applets().findActive(ElectronicControlApplet)
        assert control.getEApplet() is plot
        shortcut.activate()
        drain()
        assert len(windows) == 2 and applets().findActive(ElectronicControlApplet) is control
        widget = control.xml.get_widget
        show_menu = show.get_submenu()
        total = show_menu.get_children()[0]
        from p4vasp import suggestions
        assert total.get_child().get_text() == ('TDOS ⓘ' if suggestions.marked('tdos') else 'TDOS')
        if suggestions.marked('tdos'):
            assert 'king' in total.get_tooltip_text()
            assert suggestions.for_feature('tdos')[0]['qq'] not in total.get_tooltip_text()
        credit = suggestions.for_feature('dos_range')[0]
        assert (credit['who'], credit['qq']) == ('小王', '2672685091')
        mark = plot.dos_range.credit
        if suggestions.marked('dos_range'):
            assert mark is not None
            assert '小王' in mark.get_tooltip_text()
            assert credit['qq'] not in mark.get_tooltip_text()
        else:
            assert mark is None
        for path in (folder / 'DOSCAR', xml):
            system = getSystem(path)
            plot.setSystem(system)
            control.setSystem(system)
            drain()
            if path == xml:
                assert plot.dos_analysis.source.set_active_id('vasprun.xml')
                drain()
            graph = plot.world[0]
            assert plot.area.get_mapped() and widget('add_line').get_mapped()
            assert len(graph) == 1 and total.get_active()
            assert graph[0].legend == 'TDOS'
            # Simulate a total DOS scale much smaller than the local peak.
            graph.world_xmin, graph.world_xmax = -3., 2.
            graph.world_ymax = 1.
            widget('atom_selection').set_text('Fe')
            widget('deselect_all_button').clicked()
            widget('select_d_button').clicked()
            widget('add_line').clicked()
            # The GTK canvas can redraw on any idle cycle during projection.
            while len(scheduler()):
                next(scheduler())
                assert total.get_active() and plot.show_DOS
                assert len(graph) and graph[0].data == plot.total_dos[0]
                assert graph[0].legend == 'TDOS'
            drain()
            assert len(graph) == 2 and graph[1].legend == 'Fe (d)'
            assert graph[1].data[180] == (-1., 15.)
            assert graph.world_ymax >= 15.
            assert (graph.world_xmin, graph.world_xmax) == (-3., 2.)
            limits, panel = plot.dos_range, plot.dos_analysis
            assert limits.axis.get_text() == 'X (eV)'
            assert mark is None or mark.get_mapped()
            toolbar = plot.xml.get_widget('toolbar1')
            assert limits.get_mapped() and toolbar.get_parent() is limits.get_parent()
            assert toolbar.get_allocation().x + toolbar.get_allocated_width() <= limits.get_allocation().x
            def analysis_range():
                return panel.emin.get_text(), panel.emax.get_text()

            limits.lower.set_text('-2')
            limits.upper.set_text('1')
            limits.apply_button.clicked()
            drain()
            assert (graph.world_xmin, graph.world_xmax) == (-2., 1.)
            assert analysis_range() == ('-2', '1') and panel.job is None
            panel.emin.set_text('-1.8')
            plot.update()
            drain()
            assert analysis_range() == ('-1.8', '1') and graph.world_xmin == -2.
            limits.lower.set_text('2')
            limits.upper.emit('activate')
            assert graph.world_xmin == -2. and panel.emin.get_text() == '-1.8'
            with patch.object(Gtk.Window, 'show', lambda w: None):
                plot.xml.get_widget('quick_export_button').emit('clicked')
                export = plot.export
                assert export.csv.get_active() and export.script.get_active()
                target = folder / (path.name + '.png')
                export.file_entry.set_text(str(target))
                export.xml.get_widget('export_button').clicked()
                assert target.read_bytes().startswith(b'\x89PNG'), export.status.get_text()
                compile(target.with_suffix('.py').read_text(), 'plot.py', 'exec')
                with target.with_suffix('.csv').open(encoding='utf-8-sig') as stream:
                    rows = list(csv.DictReader(stream))
                assert {row['label'] for row in rows} == {'TDOS', 'Fe (d)'}
                assert all(-2 <= float(row['energy_eV']) <= 1 for row in rows)
                export.destroy()
            plot.adjustGraphs(graph, -1.5, .5, 0, 15)
            plot.update()
            drain()
            assert analysis_range() == ('-1.5', '0.5') and panel.job is None
            limits.reset.clicked()
            drain()
            assert analysis_range() == ('', '')
            limits.lower.set_text('-3')
            limits.upper.set_text('2')
            limits.upper.emit('activate')
            total.activate()
            drain()
            assert not total.get_active() and not plot.show_DOS
            assert len(graph) == 1 and graph.world_ymax == 15.
            assert graph[0].data == plot.lines[0].dos
            with patch.object(Gtk.Window, 'show', lambda w: None):
                plot.show_export_handler()
                export = plot.export
                target = folder / (path.name + '-local.csv')
                export.file_entry.set_text(str(target))
                export.xml.get_widget('export_button').clicked()
                assert target.exists() and not target.with_suffix('.py').exists()
                with target.open(encoding='utf-8-sig') as stream:
                    assert {row['label'] for row in csv.DictReader(stream)} == {'Fe (d)'}
                export.destroy()
            widget('atom_selection').set_text('Ni')
            widget('add_line').clicked()
            drain()
            assert not total.get_active() and not plot.show_DOS
            assert [curve.data for curve in graph] == [line.dos for line in plot.lines]
            widget('remove_line').clicked()
            drain()
            assert len(graph) == 1 and not total.get_active()
            total.activate()
            drain()
            assert total.get_active() and plot.show_DOS
            assert len(graph) == 2 and graph[0].data == plot.total_dos[0]
            widget('remove_line').clicked()
            drain()
            assert len(graph) == 1 and not plot.lines
        spin = getSystem(projected_calculation(folder / 'spin') / 'DOSCAR')
        plot.setSystem(spin)
        drain()
        assert [curve.legend for curve in plot.world[0]] == ['TDOS ↑', 'TDOS ↓']
        assert [curve.data for curve in plot.world[0]] == plot.total_dos
        plot.setShowType(plot.SHOW_DOS_X)
        drain()
        assert limits.axis.get_text() == 'Y (eV)'
        limits.lower.set_text('-2')
        limits.upper.set_text('1')
        limits.apply_button.clicked()
        drain()
        assert (plot.world[0].world_ymin, plot.world[0].world_ymax) == (-2., 1.)
        assert analysis_range() == ('-2', '1')
        print('PASS: Local DOS add, density range, energy zoom, toggle and remove', flush=True)


if __name__ == '__main__':
    sys.excepthook = lambda *args: (traceback.print_exception(*args), os._exit(1))
    main()
    os._exit(0)
