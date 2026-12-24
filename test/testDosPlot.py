"""Plot exports use the visible, signed data independently of DOS analysis."""
import csv
from pathlib import Path
import tempfile
import unittest

from p4vasp.dos_plot import energy_window, fit_density, save_plot
from p4vasp.graph import Graph, Set, World


class DosPlotTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / 'plot.png'
        world = World()
        world.append(Graph())
        self.graph = g = world[0]
        g.world_xmin, g.world_xmax = -1.5, 1.5
        g.world_ymin, g.world_ymax = -2., 0.
        g.append(Set(data=[(-2., 0.), (-1., -1.), (0., -3.), (1., -1.), (2., 0.)]))
        g[0].legend = 'Cu (d) ↓'
        g.append(Set(data=[(-3., -1.), (3., -1.)]))
        g[1].hidden = True

    def test_limits(self):
        self.assertEqual(energy_window(self.graph, False, '', '1'), (-2., 1.))
        for low, high in [('2','1'), ('0','0'), ('-inf','1'), ('nan','1'), ('x','1'), ('3','4')]:
            with self.assertRaises(ValueError):
                energy_window(self.graph, False, low, high)

    def test_clipped_spin_and_rotated(self):
        for vertical in (False, True):
            g = self.graph
            if vertical:
                g.world_xmin, g.world_ymin = g.world_ymin, g.world_xmin
                g.world_xmax, g.world_ymax = g.world_ymax, g.world_xmax
                g[0].data = [(y, x) for x, y in g[0]]
            data, script = save_plot(self.target.with_name(str(vertical)+'.csv'), g, vertical)
            compile(script.read_text(encoding='utf-8'), str(script), 'exec')
            with data.open(encoding='utf-8-sig') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual({r['label'] for r in rows}, {'Cu (d) ↓'})
            self.assertEqual([r['segment'] for r in rows], list('111222'))
            self.assertEqual([r['interpolated'] for r in rows], list('101101'))
            self.assertEqual([float(r['energy_eV']) for r in rows], [-1.5,-1,-.5,.5,1,1.5])
            self.assertEqual([float(r['dos_states_per_eV']) for r in rows], [-.5,-1,-2,-2,-1,-.5])

    def test_between_grid_samples(self):
        g = self.graph
        g.world_xmin, g.world_xmax = .25, .75
        fit_density(g, False)
        self.assertEqual((g.world_ymin, g.world_ymax), (-2.5, -1.5))

    def test_rollback(self):
        def fail(stream):
            stream.write(b'partial')
            raise OSError('failed')
        with self.assertRaises(OSError):
            save_plot(self.target, self.graph, False, png_writer=fail)
        self.assertFalse(list(self.target.parent.iterdir()))
        self.target.write_text('existing')
        with self.assertRaises(FileExistsError):
            save_plot(self.target, self.graph, False, png_writer=fail)
        self.assertEqual(self.target.read_text(), 'existing')
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_empty_view(self):
        self.graph.world_ymin = 1.
        self.graph.world_ymax = 2.
        with self.assertRaises(ValueError):
            save_plot(self.target, self.graph, False)
        self.assertFalse(list(self.target.parent.iterdir()))
