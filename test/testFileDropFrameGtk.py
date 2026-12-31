"""Dropping files/folders on the real main window opens them in Structures.

Shows the main window: run on a headless display (Xvfb/Broadway) or with consent.
Real OS drags from Finder/Explorer/file managers still need a manual check.
"""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from p4vasp import scheduler
from p4vasp.applet import getAppletFrame
from p4vasp.SystemPM import getCurrentSystemPM, systemlist
from p4vasp.gtk3 import Gdk, GLib, Gtk
from p4vasp.gtk3.system_list import display_name

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "test"))


def poscar(path, comment, n=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("%s\n1\n7 0 0\n0 7 0\n0 0 7\nO H\n1 %d\nDirect\n.5 .5 .5\n%s" % (
        comment, n, "".join(".%d .5 .5\n" % (6+k) for k in range(n))))


def pump(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        next(scheduler())
        for _ in range(25):
            if not Gtk.events_pending():
                break
            Gtk.main_iteration_do(False)
        time.sleep(0.004)


def labels(panel):
    return [row.get_child().get_text() for row in panel.listbox.get_children()]


assert Gtk.init_check()[0]
with tempfile.TemporaryDirectory() as directory:
    os.chdir(directory)
    top = Path(directory).resolve()
    poscar(top / "start/POSCAR", "start")
    for i in range(3):
        poscar(top / "neb" / ("%02d" % i) / "POSCAR", "image%d" % i, i+1)
    poscar(top / "single/CONTCAR", "relaxed", 2)
    poscar(top / "loose.vasp", "loose", 3)
    (top / "notes.txt").write_text("not a structure\n")
    (top / "empty").mkdir()

    sys.argv = ["p4v.py", "start/POSCAR"]
    source = ROOT / "p4v.py"
    namespace = {"__name__": "file_drop_regression"}
    exec(compile(source.read_text().split("\nschedule(init())")[0], str(source), "exec"), namespace)
    if os.environ.get('GDK_BACKEND') == 'broadway':
        # This test uses the GTK/Cairo model, without an X display for FLTK.
        namespace["Frame"].init3d = lambda self: None
    namespace["schedule"](namespace["init"]())
    pump(1.5)
    frame = getAppletFrame()
    window = frame.root_window
    for icons in (window.get_icon_list(), Gtk.Window.get_default_icon_list()):
        assert {icon.get_width() for icon in icons} == {16, 24, 32, 48, 64, 128, 256}
        assert all(icon.get_has_alpha() and icon.get_height() == icon.get_width() for icon in icons)
    panel = frame.system_list_panel
    targets = window.drag_dest_get_target_list()
    assert targets is not None and targets.find(Gdk.Atom.intern("text/uri-list", False))[0]
    assert len(systemlist()) == 1
    assert frame.xml.get_widget('button1') is None
    show_button = frame.xml.get_widget('astart p4vasp.applet.StructureWindowApplet.StructureWindowApplet')
    assert show_button.drag_dest_get_target_list().find(Gdk.Atom.intern("text/uri-list", False))[0]
    with patch.dict(namespace, getCurrentSystemPM=lambda: None), patch.object(
            frame, 'show_load_system_fileselection') as chooser:
        show_button.emit('clicked')
        chooser.assert_called_once_with(show=True)
    show_button.emit('clicked')
    pump(.5)
    assert frame.embedded_applet is frame.model_owner and frame.model_owner._cairo_window.view.get_mapped()

    opened = frame.openDroppedPaths([str(top / "neb"), str(top / "single"), str(top / "loose.vasp")])
    pump(0.8)
    assert len(opened) == 5, opened
    assert len(systemlist()) == 6, [s.URL for s in systemlist()]
    assert getCurrentSystemPM().INITIAL_STRUCTURE.comment.strip() == "loose"
    assert panel.widget.get_mapped() and len(labels(panel)) == 6, labels(panel)
    assert frame.system_options.get_active() >= 0
    assert frame.system_item_targets[frame.system_options.get_active()] is getCurrentSystemPM()

    # Dropping an open item again activates it rather than duplicating it.
    frame.openDroppedPaths([str(top / "neb" / "01")])
    pump(0.5)
    assert len(systemlist()) == 6
    assert getCurrentSystemPM().INITIAL_STRUCTURE.comment.strip() == "image1"
    assert labels(panel)[panel.listbox.get_selected_row().get_index()] == display_name(getCurrentSystemPM())

    # Unusable drops report an error and leave the open systems unchanged.
    assert frame.openDroppedPaths([str(top / "notes.txt"), str(top / "empty")]) == []
    pump(0.3)
    assert len(systemlist()) == 6
    assert getCurrentSystemPM().INITIAL_STRUCTURE.comment.strip() == "image1"

    # A calculation folder lists its structures first. DOSCAR gives a
    # DOSCAR system whose structure comes from POSCAR; vasprun.xml wins.
    from dos_projected_fixtures import projected_calculation
    from p4vasp.SystemPM import DoscarSystemPM, XMLSystemPM
    dos_folder = projected_calculation(top / "dos calc")
    poscar(dos_folder / "CONTCAR", "relaxed FeNi")
    xml_folder = projected_calculation(top / "xml calc", xml=True)
    assert frame.openDroppedPaths([str(xml_folder), str(dos_folder)]) == [
        str(xml_folder / "POSCAR"), str(xml_folder / "vasprun.xml"),
        str(dos_folder / "CONTCAR"), str(dos_folder / "POSCAR"), str(dos_folder / "DOSCAR")]
    pump(0.8)
    assert len(systemlist()) == 11
    xml_system = [s for s in systemlist() if isinstance(s, XMLSystemPM)]
    assert len(xml_system) == 1
    current = getCurrentSystemPM()
    assert isinstance(current, DoscarSystemPM), type(current)
    assert current.INITIAL_STRUCTURE.comment.strip() == "FeNi test"
    assert current.TOTAL_DOS is not None and current.PARTIAL_DOS is not None
    assert abs(float(current.E_FERMI)) >= 0
    # Opening the DOS panel reads the dropped folder's DOSCAR.
    buttons = {item.get_name().rsplit(".", 1)[-1]: item for item in frame.toolbar.get_children()}
    buttons["AnalysisApplet"].emit("clicked")
    pump(1.5)
    frame.embedded_applet.hub.card("DOS + bands").clicked()
    pump(1.5)
    assert frame.embedded_applet.system is current, frame.embedded_applet

    # Emit the real Show drop signal with plain-text URI selection data.
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    drop_file = top / "show_drop" / "POSCAR"
    poscar(drop_file, "Show drop")
    before_drop = len(systemlist())
    clipboard.set_text(drop_file.as_uri(), -1)
    data = clipboard.wait_for_contents(Gdk.Atom.intern('UTF8_STRING', False))
    show_button.emit('drag-data-received', Gdk.DragContext(), 0, 0, data, 2, 0)
    pump(.8)
    assert frame.embedded_applet is frame.model_owner
    assert getCurrentSystemPM().INITIAL_STRUCTURE.comment.strip() == "Show drop"
    assert len(systemlist()) == before_drop + 1

    # A Windows-style CRLF XML in a Unicode folder. Select the actual menu
    # and playback widgets, including after switching between sibling files.
    job = projected_calculation(top / '计算 job', xml=True)
    xml = job/'vasprun.xml'
    text = xml.read_text()
    cell = text.split('<structure name="initialpos">')[1].split('</structure>')[0]
    steps = ''.join('<calculation><structure>'+cell.replace('<v>0 0 0</v>', f'<v>{x} 0 0</v>')+
                    '</structure></calculation>' for x in (0, .1, .2))
    xml.write_bytes((text.split('<calculation>')[0]+steps+'</modeling>').replace('><', '>\r\n<').encode())
    (job/'CONTCAR').write_bytes((job/'POSCAR').read_bytes())
    (job/'XDATCAR').write_text((job/'POSCAR').read_text().split('Direct')[0]+
        ''.join(f'Direct configuration= {i+1}\n{x} 0 0\n.5 .5 .5\n' for i,x in enumerate((0,.1,.2))))
    before = len(systemlist())
    for _ in range(2):
        clipboard.set_text(job.as_uri(), -1)
        data = clipboard.wait_for_contents(Gdk.Atom.intern('UTF8_STRING', False))
        window.emit('drag-data-received', Gdk.DragContext(), 0, 0, data, 2, 0)
        pump(.6)
        assert len(systemlist()) == before + 4, labels(panel)
        assert isinstance(getCurrentSystemPM(), XMLSystemPM)
    def job_rows():
        return [r for r in panel.rows if r.job_folder == str(job)]
    assert [r.get_child().get_text() for r in job_rows()] == ['POSCAR', 'CONTCAR', 'XDATCAR', 'vasprun.xml']
    assert job_rows()[0].get_header().get_text() == str(job)
    assert all(r.get_mapped() and not r.get_child().get_layout().is_ellipsized() for r in job_rows())
    buttons['StructureWindowControlApplet'].emit('clicked')
    pump(.5)
    owner = frame.model_owner
    control = frame.embedded_applet
    get = control.xml.get_widget
    menu = get('structuremenu')
    choices = [r[0] for r in menu.get_model()]
    assert 'vasprun.xml' in choices
    menu.set_active(choices.index('vasprun.xml'))
    assert owner.sequencetype == owner.UNDEFINED_SEQUENCE
    menu.set_active(0)
    assert owner.sequencetype == owner.INITIAL_SEQUENCE
    get('play').clicked()
    deadline = time.monotonic() + 2
    while owner.index == 0 and time.monotonic() < deadline:
        pump(.02)
    get('stop').clicked()
    assert owner.index == 1 and abs(owner.swin.structure[0][0]-.1) < 1e-6, owner.index
    get('seq_last').clicked()
    assert owner.index == 2
    get('play').clicked()
    assert owner.index == 0
    pump(.75)
    assert owner.index == 2 and not control.play_flag
    menu.set_active(0)
    get('seq_forward').clicked()
    assert owner.index == 1
    for name in ('POSCAR', 'XDATCAR', 'CONTCAR', 'vasprun.xml'):
        panel.listbox.select_row(next(r for r in job_rows() if r.get_child().get_text() == name))
        pump(.25)
        assert owner.swin.structure is not None
        if name in ('XDATCAR', 'vasprun.xml'):
            get('seq_last').clicked()
            assert owner.index == 2, name
    print('PASS folder structures, duplicate drop and Control XML/XDATCAR playback')

    # Direct XML opens offer the same three choices, loaded only on selection.
    import shutil
    job = Path(shutil.copytree(job, top/'another calculation with a long name'))
    before = len(systemlist())
    frame.openDroppedPaths([str(job/'vasprun.xml')])
    pump(.4)
    assert len(systemlist()) == before+1
    assert [r.get_child().get_text() for r in job_rows()] == ['POSCAR', 'CONTCAR', 'XDATCAR', 'vasprun.xml']
    for i, name in enumerate(('POSCAR', 'CONTCAR', 'XDATCAR')):
        panel.listbox.select_row(job_rows()[i])
        pump(.3)
        assert len(systemlist()) == before+i+2
        assert panel.listbox.get_selected_row() == job_rows()[i]
        assert job_rows()[i].get_child().get_text() == name
        assert len(job_rows()) == 4
    print('PASS direct XML sibling rows and click-to-load')

    shot = os.environ.get("P4VASP_FILE_DROP_SHOT")
    if shot:
        gdk_window = window.get_window()
        Gdk.pixbuf_get_from_window(gdk_window, 0, 0, gdk_window.get_width(),
                                   gdk_window.get_height()).savev(shot, "png", [], [])
    print("file drop frame: OK", flush=True)
    os._exit(0)
