"""Exercise the real Local DOS control and plot without desktop windows."""
import os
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
        graph_menu, show, shortcut = plot.menubar.get_children()
        assert graph_menu.get_submenu() and show.get_label() == 'Show'
        assert shortcut.get_label() == 'Local DOS+bands control'
        assert shortcut.get_mapped() and shortcut.get_sensitive()
        bounds = shortcut.get_allocation()
        assert bounds.x >= show.get_allocation().x + show.get_allocated_width()
        assert bounds.x + bounds.width <= plot.menubar.get_allocated_width()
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
        for path in (folder / 'DOSCAR', xml):
            system = getSystem(path)
            plot.setSystem(system)
            control.setSystem(system)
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
            total.activate()
            drain()
            assert not total.get_active() and not plot.show_DOS
            assert len(graph) == 1 and graph.world_ymax == 15.
            assert graph[0].data == plot.lines[0].dos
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
        print('PASS: Local DOS add, density range, energy zoom, toggle and remove', flush=True)


if __name__ == '__main__':
    sys.excepthook = lambda *args: (traceback.print_exception(*args), os._exit(1))
    main()
    os._exit(0)
