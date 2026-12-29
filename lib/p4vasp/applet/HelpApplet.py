"""Top-menu Tips: tutorials, mouse, keyboard, command-line tools and scripts."""
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3.help_page import HelpPage


class HelpApplet(Applet):
    menupath=None   # Frame creates the top-level Tips shortcut after Community.

    def __init__(self):
        super().__init__()
        self.name='Tips';self.gladefile='help.glade';self.gladename='applet_frame'
        self.page=None

    def initUI(self):
        self.page=HelpPage()
        self.xml.get_widget('help_host').pack_start(self.page,True,True,0)
        self.panel.show_all()
