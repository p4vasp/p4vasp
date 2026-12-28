"""Analysis menu and sidebar entry for VASP grid export."""
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3.analysis_hub import system_folder
from p4vasp.gtk3.density_export import ExportPage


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
        self.xml.get_widget('analysis_host').pack_start(self.page, True, True, 0)
        self.panel.show_all()
        self.updateSystem()

    def updateSystem(self, *_):
        if self.page is not None:
            self.page.set_folder(system_folder(self.system))
