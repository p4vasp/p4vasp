"""VASP sidebar entry for a locally installed VASP executable."""
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3.vasp_run import VaspRunPage


class VaspRunApplet(Applet):
    menupath = None
    show_system_selection = False

    def __init__(self):
        super().__init__()
        self.name = 'VASP'
        self.gladefile = 'models.glade'
        self.gladename = 'applet_frame'

    def initUI(self):
        self.page = VaspRunPage()
        self.xml.get_widget('models_host').pack_start(self.page, True, True, 0)
        self.panel.show_all()

    def leave_page(self):
        self.page.viewer.stop()

    def return_to_page(self):
        self.page.refresh()
