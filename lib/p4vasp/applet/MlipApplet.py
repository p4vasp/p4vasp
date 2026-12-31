"""Sidebar MLIP: model management and machine-learned pre-relaxation."""
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3.relax import RelaxPage


class MlipApplet(Applet):
    menupath = None
    show_system_selection = False

    def __init__(self):
        super().__init__()
        self.name = 'MLIP'
        self.gladefile = 'models.glade'
        self.gladename = 'applet_frame'

    def initUI(self):
        self.page = RelaxPage()
        self.xml.get_widget('models_host').pack_start(self.page, True, True, 0)
        self.panel.show_all()

    def leave_page(self):
        self.page.viewer.stop()
        self.page.manager.token.set_text('')
