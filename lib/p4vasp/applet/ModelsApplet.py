"""Lazy single-atom, molecular, bulk, surface, adsorption and NEB pages."""
from p4vasp.applet.Applet import Applet
from p4vasp.gtk3 import Gtk
from p4vasp.gtk3.single_atom import SingleAtomPage
from p4vasp.gtk3.gas_phase import GasPhasePage
from p4vasp.gtk3.bulk import BulkPage
from p4vasp.gtk3.surface import SurfacePage


# Tab titles (English ids, also used by the AI assistant's window functions) and search words.
TABS = (('single atom', 'atom isolated'), ('gas phase', 'molecule SMILES'), ('bulk', 'crystal prototype lattice'),
        ('surface', 'slab cleave Miller hkl layers vacuum'), ('adsorption', 'adsorbate site'),
        ('NEB', 'transition path images'))


class ModelsApplet(Applet):
    menupath = None
    show_system_selection = False

    def __init__(self):
        super().__init__()
        self.name = 'Models'
        self.gladefile = 'models.glade'
        self.gladename = 'applet_frame'

    def initUI(self):
        self.notebook = Gtk.Notebook(scrollable=True)
        self._page_contents = {}
        self._page_hosts = {}
        for index, (title, _words) in enumerate(TABS):
            if index == 0:
                page = SingleAtomPage()
                self.single_atom_page = page
                self._page_contents[index] = page
            elif index in (1, 2, 3):
                page = Gtk.ScrolledWindow()
                page.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            else:
                page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self._page_hosts[index] = page
            self.notebook.append_page(page, Gtk.Label(label=title))
        self.xml.get_widget('models_host').pack_start(self.notebook, True, True, 0)
        self.notebook.connect('switch-page', self.switch_page)
        self.panel.show_all()

    def suspend_models(self):
        """Keep the notebook and built results while stopping background activity."""
        for page in self._page_contents.values():
            task = getattr(page, 'task', None)
            if task is not None:
                task.cancel()
        if hasattr(self, 'neb_page'):
            self.neb_page.viewer.stop()

    def save_model(self):
        from p4vasp.gtk3.model_poscar import save_poscar
        return save_poscar(self._page_contents[self.notebook.get_current_page()])

    def activate_model(self):
        from p4vasp.gtk3.model_poscar import activate_model
        return activate_model(self._page_contents[self.notebook.get_current_page()])

    def switch_page(self, notebook, page, index):
        if index in self._page_contents:
            if index == 1:
                self._page_contents[index].refresh()
            return
        # Keep every page for this applet's lifetime so edits and running jobs
        # survive tab switches. GasPhasePage already refreshes on construction.
        if index == 1:
            content = GasPhasePage()
            self.gas_phase_page = content
        elif index == 2:
            content = BulkPage()
            self.bulk_page = content
        elif index == 3:
            content = SurfacePage(lambda: getattr(self._page_contents.get(2), 'result', None))
            self.surface_page = content
        elif index == 4:
            from p4vasp.gtk3.adsorption import AdsorptionPage
            content = AdsorptionPage(
                lambda: getattr(self._page_contents.get(1), 'molecule', None),
                lambda: getattr(self._page_contents.get(3), 'result', None))
            self.adsorption_page = content
        elif index == 5:
            from p4vasp.gtk3.neb import NebPage
            content = NebPage()
            self.neb_page = content
        else:
            return
        host = self._page_hosts[index]
        if index in (1, 2, 3):
            host.add(content)
        else:
            host.pack_start(content, True, True, 0)
        self._page_contents[index] = content
        host.show_all()
