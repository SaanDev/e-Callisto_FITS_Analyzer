"""
Changing the language changes every open window at once, and nothing but the words.
"""

from __future__ import annotations

import json
import re
import time
from collections import Counter

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtWidgets import QLabel, QMessageBox, QPlainTextEdit, QTableWidget, QTextBrowser, QTextEdit, QWidget

from src.ui.app.main_window import MainWindow
from src.ui.cme.cme_movie_helper import CMEMovieHelperWindow
from src.ui.common import i18n
from src.ui.common.live_language import switch_language
from src.ui.help.citation_dialog import CitationDialog
from tests.helpers.ui_language import TRANSLATED, WINDOWS, close_window, fits_file, flush, qt_app, window_texts, without_dates


def _shown(window) -> Counter:
    """How often each text is in a window, with the hints drawn in empty plots, without the time of day.

    Read once nothing changes any more: some windows start to load when they open.
    """

    def read() -> Counter:
        texts = list(window_texts(window))
        for widget in window.findChildren(QWidget):
            if hasattr(widget, "draw_idle"):
                texts += [("drawn", text.get_text()) for axes in widget.figure.axes for text in axes.texts]
            if isinstance(widget, (QPlainTextEdit, QTextEdit)) and widget.isReadOnly():
                texts.append(("document", "" if isinstance(widget, QTextBrowser) else widget.toPlainText()))
        clock = re.compile(r"\d{4}-\d\d-\d\d|\d\d:\d\d(:\d\d)?")
        return Counter((kind, clock.sub("#", text)) for kind, text in texts if text)

    last, same = None, 0
    for _ in range(200):
        flush()
        time.sleep(0.02)
        now = read()
        same = same + 1 if now == last else 0
        if same == 5:
            break
        last = now
    return now


@pytest.mark.parametrize("name", WINDOWS)
def test_an_open_window_changes_with_the_language(language, monkeypatch, name):
    """After a switch it reads like a window opened in that language, and it can always go back."""
    monkeypatch.setattr("src.ui.downloads.archive_stations.LOOKUP_DELAY_MS", 0)
    language("en")
    window = WINDOWS[name]()
    english = _shown(window)
    for code in TRANSLATED:
        assert switch_language(qt_app(), code) == code
        switched = _shown(window)
        fresh_window = WINDOWS[name]()
        fresh = _shown(fresh_window)
        assert dict(switched - fresh) == {}  # not translated, or not the right word
        assert dict(fresh - switched) == {}
        close_window(fresh_window)
    switch_language(qt_app(), "en")
    back = _shown(window)
    for texts in (english, back):  # a message in the status bar may have reached its time limit
        for key in [key for key in texts if key[0] == "status bar"]:
            del texts[key]
    assert back == english
    close_window(window)


def test_the_language_menu_changes_every_open_window_at_once(language, monkeypatch):
    language("en")
    messages, sent = [], []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: messages.append(a[2])))
    window = MainWindow(theme=None)
    monkeypatch.setattr(window._cme_helper_client, "apply_language", sent.append)
    other = CitationDialog(window)
    try:
        assert [a.isChecked() for a in window.language_actions.values()] == [True, False, False]
        assert [a.text() for a in window.language_actions.values()] == ["English", "Español (beta)", "Deutsch (beta)"]
        assert window.language_menu.title() == "Language"
        title = other.windowTitle()

        window.language_actions["de"].trigger()
        assert i18n.saved_language() == i18n.active_language() == "de"
        assert window.language_menu.title() == "Sprache (Language)"
        assert window.language_actions["de"].isChecked()
        assert window.menuBar().actions()[0].text() == "Datei"
        assert other.windowTitle() == i18n.tr(title) != title

        window.language_actions["en"].trigger()
        assert i18n.saved_language() == i18n.active_language() == "en"
        assert window.language_menu.title() == "Language"
        assert window.menuBar().actions()[0].text() == "File"
        assert other.windowTitle() == title
        assert sent == ["de", "en"]
        assert messages == []
    finally:
        other.close()
        window.close()


def test_switching_keeps_the_work_and_the_names_that_were_typed(language, tmp_path):
    """Nothing is marked as changed, and names that are also words of the program stay."""
    from tests.ui.test_ui_shock_cme_window import _lane, _workspace

    language("en")
    assert i18n.tr("Harmonic") == "Harmonic"  # the word is known, so that only the mark protects the name
    window = MainWindow(theme=None)
    window.open_fits_paths([str(fits_file(tmp_path))])
    flush(20)
    window.apply_background_subtraction()
    flush()
    window._set_analysis_workspace(_workspace(_lane(), "Harmonic"), mark_dirty=False)
    window.cmap_combo.setCurrentText("Custom")
    flush()
    before = without_dates(window._capture_project_payload()[0])
    window._project_dirty = False
    window.statusBar().showMessage(i18n.tr("Ready"), 60_000)

    for code in ("de", "es"):
        switch_language(qt_app(), code)
        flush()
        assert window._project_dirty is False
        assert window.current_plot_type == "Background Subtracted"
        assert window.analysis_session_list.item(0).text().startswith("Harmonic")
        assert window.cmap_combo.currentText() == "Custom"
        assert window.statusBar().currentMessage() == i18n.tr("Ready")
    assert without_dates(window._capture_project_payload()[0]) == before
    window.close()


def test_typed_names_in_combo_boxes_and_tables_stay(language):
    from PySide6.QtWidgets import QTableWidgetItem

    from src.ui.common.live_language import keep_column
    from src.ui.radio.dialogs.session_header import SessionHeader

    language("en")
    header = SessionHeader()
    header.set_sessions([("1", str(i18n.tr("Harmonic")), "#ff0000")], "1")
    table = QTableWidget(1, 2)
    keep_column(table, 0)
    for column in range(2):
        table.setItem(0, column, QTableWidgetItem(i18n.tr("Harmonic")))
    switch_language(qt_app(), "de")
    german = i18n.tr("Harmonic")
    assert german != "Harmonic"
    assert header.active_name() == "Harmonic"
    assert [table.item(0, column).text() for column in range(2)] == ["Harmonic", german]


def test_text_put_together_follows_the_language(language):
    language("en")
    saved, open_ = i18n.tr("Save"), i18n.tr("Open")
    made = {
        "plus": "<" + saved + "> " + open_,
        "format": i18n.filled("<b>{word}</b>: {value:.1f}", word=saved, value=1.25),
        "joined": i18n.joined(" · ", [saved, "A1", open_]),
        "upper": saved.upper(),
        "line": i18n.joined("\n", [saved, open_]).splitlines()[1],
    }
    labels = {key: QLabel(text) for key, text in made.items()}
    english = {key: label.text() for key, label in labels.items()}
    assert english == {
        "plus": "<Save> Open", "format": "<b>Save</b>: 1.2", "joined": "Save · A1 · Open", "upper": "SAVE", "line": "Open"
    }
    switch_language(qt_app(), "de")
    word, other = str.__str__(i18n.tr("Save")), str.__str__(i18n.tr("Open"))
    assert {key: label.text() for key, label in labels.items()} == {
        "plus": f"<{word}> {other}", "format": f"<b>{word}</b>: 1.2", "joined": f"{word} · A1 · {other}",
        "upper": word.upper(), "line": other,
    }
    switch_language(qt_app(), "en")
    assert {key: label.text() for key, label in labels.items()} == english
    # A text that is saved or copied is an ordinary one.
    assert type(json.loads(json.dumps({"a": saved}))["a"]) is str


def test_the_movie_window_is_told_about_the_language(language):
    """It runs as a process of its own, so the main program sends it a message."""
    from src.ui.cme.cme_ipc_protocol import MESSAGE_TYPES
    from src.ui.cme.cme_movie_helper import CMEHelperIPCService

    language("en")
    window = CMEMovieHelperWindow()
    service = CMEHelperIPCService(qt_app(), window, "")
    answers = []
    service._send_message = lambda kind, payload=None, message_id=None: answers.append((kind, message_id))
    assert "apply_language" in MESSAGE_TYPES
    title = window.back_btn.text()
    service._handle_message({"id": "7", "type": "apply_language", "payload": {"language": "de"}})
    assert i18n.active_language() == "de"
    assert answers == [("ack", "7")]
    assert window.back_btn.text() == i18n.tr(title) != title
    window.allow_process_exit()
    window.close()
