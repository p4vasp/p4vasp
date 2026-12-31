"""Exercise the actual AI chat notebook with no credentials, provider or calculation."""
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from p4vasp.gtk3 import Gtk
from p4vasp.applet.ChatContextApplet import ChatContextApplet


def pump():
    end = time.monotonic() + .12
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.005)


with tempfile.TemporaryDirectory() as directory, patch.object(Path, 'home', return_value=Path(directory)), \
        patch('p4vasp.ai.assistant.make_provider', side_effect=AssertionError('unexpected model')):
    host = Gtk.OffscreenWindow()
    host.set_size_request(830, 510)
    applet = ChatContextApplet()
    host.add(applet.createPanel())
    applet.initUI()
    host.show_all()
    pump()
    assert not applet.assistant.enabled.get_active()
    assert applet.notebook.get_current_page() == 0
    chat = applet.assistant
    assert chat.entry.get_sensitive()
    for text, expected in [('How do I change the language?', 'Restart p4vasp'),
                           ('How to install MACE on Windows?', 'winget install -e --id Python.Python.3.12'),
                           ('怎么切换深色主题？', '深色'),
                           ('How can I export my DOS as PNG and CSV?', 'python dos.py --save'),
                           ('怎么设置POTCAR路径？', 'p4v pp --library ~/.qrob/potcars'),
                           ('如何申请UMA授权？', 'https://huggingface.co/facebook/UMA'),
                           ('How do I use Orb-v3?', 'p4v relax POSCAR --model orb-v3'),
                           ('How do I generate POTCAR from POSCAR?', 'p4v pp Cu O')]:
        chat.entry.set_text(text)
        assert chat.send_button.get_sensitive()
        chat.entry.emit('activate')
        pump()
        assert chat.conversation.entries[-2] == ('user', text)
        kind, answer = chat.conversation.entries[-1]
        assert kind == 'guide' and expected in answer, answer
        assert not chat.entry.get_text() and chat.conversation.assistant is None
        assert chat.transcript.get_children()[-1].get_mapped()
    chat.entry.set_text('/help pp')
    chat.send_button.clicked()
    pump()
    from p4vasp.i18n import tr
    answer = chat.conversation.entries[-1][1]
    assert tr('Generate POTCAR from the command line') in answer
    assert '\np4v pp --library ~/.qrob/potcars\n' in answer
    assert chat.transcript.get_children()[-1].get_mapped()
    scroll = chat.scroller.get_vadjustment()
    assert scroll.get_value()+scroll.get_page_size() >= scroll.get_upper()-1
    if os.environ.get('CHAT_SCREENSHOT'):
        host.get_pixbuf().savev(os.environ['CHAT_SCREENSHOT'], 'png', [], [])
    chat.entry.set_text('unrecognized message')
    chat.send_button.clicked()
    assert chat.conversation.entries[-1][0] == 'guide'
    assert not chat.enabled.get_active()
    # Even with a model configured, clear how-to questions stay local.
    from p4vasp.ai.settings import AISettings
    chat.folder_source = lambda: directory
    with patch('p4vasp.gtk3.ai_assistant.load_settings', return_value=AISettings(enabled=True, provider='ollama')):
        chat.refresh()
        for text, expected in [('How do I plot Cu d DOS?', 'Select d'),
                               ('如何在 Windows 安装 MACE？', 'P4VASP_MACE_PYTHON'),
                               ('如何将DOS范围同步到分析面板？', 'Emin'),
                               ('How do I set the POTCAR repository?', 'p4v pp --library'),
                               ('How do I get the UMA license?', '.venv-fairchem/bin/hf auth login'),
                               ('How to generate POTCAR?', 'p4v pp Cu O')]:
            chat.entry.set_text(text)
            chat.send_button.clicked()
            pump()
            assert expected in chat.conversation.entries[-1][1]
            assert chat.conversation.assistant is None
    applet.notebook.set_current_page(2)
    pump()
    page = applet.guide
    assert page.search.get_mapped() and page.rows['language'][0].get_mapped()
    assert page.scroll.get_vadjustment().get_upper() > page.scroll.get_allocated_height()
    if os.environ.get('GUIDE_SCREENSHOT'):
        host.get_pixbuf().savev(os.environ['GUIDE_SCREENSHOT'], 'png', [], [])
    for query, key in [('How do I change the theme?', 'theme'), ('restart', 'language'), ('dark', 'theme'), ('TDOS','dos'), ('PNG','png'),
                       ('--library','potcar'), ('p4v pp Cu O','pp'), ('Emin','dos-range'), ('dos.py','dos-export')]:
        page.search.set_text(query)
        pump()
        assert page.rows[key][0].get_mapped() and not page.empty.get_visible()
    if os.environ.get('P4VASP_LANGUAGE', '').startswith('zh'):
        page.search.set_text('深色')
        pump()
        assert page.rows['theme'][0].get_mapped() and not page.empty.get_visible()
    page.search.set_text('nonexistent-topic')
    pump()
    assert page.empty.get_mapped() and not any(row.get_mapped() for row,_ in page.rows.values())
    page.search.set_text('')
    pump()
    assert all(row.get_visible() for row,_ in page.rows.values())
    applet.notebook.set_current_page(1)
    pump()
    assert applet.page.get_mapped()
    host.destroy()
print('AI guide offscreen OK')
