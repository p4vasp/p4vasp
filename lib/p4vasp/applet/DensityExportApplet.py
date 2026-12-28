"""Analysis menu and sidebar entry for VASP grid export."""
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3.analysis_hub import system_folder
from p4vasp.gtk3.density_export import ExportPage
from p4vasp.gtk3.wave_explorer import Explorer
from p4vasp.gtk3 import Gtk


class DensityExportApplet(Applet):
    menupath = ['Analysis', 'Electronic density export']

    def __init__(self):
        super().__init__()
        self.name = self.menupath[1]
        self.gladefile = 'analysis.glade'
        self.gladename = 'applet_frame'
        self.page = None

    def initUI(self):
        self.page = ExportPage()
        self.explorer = Explorer()
        self.tabs = Gtk.Notebook()
        self.tabs.append_page(self.page, Gtk.Label(label='Density'))
        viewport = Gtk.ScrolledWindow()
        viewport.add(self.explorer)
        self.tabs.append_page(viewport, Gtk.Label(label='Wavefunction Explorer'))
        self.xml.get_widget('analysis_host').pack_start(self.tabs, True, True, 0)
        self.panel.show_all()
        self.updateSystem()

    def updateSystem(self, *_):
        if self.page is not None:
            folder = system_folder(self.system)
            self.page.set_folder(folder)
            self.explorer.set_folder(folder)
