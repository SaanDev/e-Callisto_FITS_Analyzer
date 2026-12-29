"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The window that offers an update after the app has opened. No test asks GitHub.
"""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")
pytest.importorskip("astropy")
pytest.importorskip("openpyxl")
pytest.importorskip("requests")

from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import src.ui.app.main_window as main_window
from src.backend.services.update_checker import UpdateCheckResult
from src.ui.gui_main import MainWindow

UPDATE = UpdateCheckResult(status="update_available", current_version="2.6.0", latest_version="2.7.0")
UP_TO_DATE = UpdateCheckResult(status="up_to_date", current_version="2.7.0", latest_version="2.7.0")
NO_NETWORK = UpdateCheckResult(status="error", current_version="2.7.0", error="no network")


def wait_for(done, timeout=5000):
    """Run the event loop until ``done()``; False when it takes too long."""
    for _ in range(timeout // 20):
        if done():
            return True
        QTest.qWait(20)
    return bool(done())


class Check(QObject):
    """The update check without GitHub."""

    finished = Signal(object)
    result = UPDATE

    def __init__(self, _version):
        super().__init__()

    def run(self):
        self.finished.emit(self.result)


@pytest.fixture
def startup(monkeypatch):
    """The open main window, and the updates it offers."""
    QApplication.instance() or QApplication([])
    window = MainWindow(theme=None)
    offered = []
    monkeypatch.setattr(window, "_show_update_available_dialog", offered.append)
    monkeypatch.setattr(main_window, "UpdateCheckWorker", Check)
    monkeypatch.setattr(Check, "result", UPDATE)
    window.show()
    yield window, offered
    wait_for(lambda: window._update_thread is None)
    window.close()


def test_an_update_opens_its_window_once(startup):
    window, offered = startup
    window.check_for_startup_updates()
    assert wait_for(lambda: offered == [UPDATE])
    assert window.update_status_label.text() == "Updates: v2.7.0 available"
    assert window.statusBar().currentMessage() == "Update available: v2.7.0"
    QTest.qWait(700)
    assert offered == [UPDATE] and not window._startup_update_timer.isActive()


@pytest.mark.parametrize("result, label", [(UP_TO_DATE, "Updates: up to date"), (NO_NETWORK, "Updates: check failed")])
def test_without_an_update_nothing_opens(startup, monkeypatch, result, label):
    window, offered = startup
    monkeypatch.setattr(Check, "result", result)
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda *_a, **_k: pytest.fail("a window at startup"))
    window.check_for_startup_updates()
    assert wait_for(lambda: window.update_status_label.text() == label)
    QTest.qWait(400)
    assert offered == [] and not window._startup_update_timer.isActive()


def test_it_waits_for_another_question(startup):
    window, offered = startup
    question = QMessageBox(QMessageBox.Question, "Recover Last Session", "Recover?", QMessageBox.Yes, window)
    question.open()
    window.check_for_startup_updates()
    QTest.qWait(1000)
    assert offered == [] and window._startup_update is UPDATE
    question.done(0)
    assert wait_for(lambda: offered == [UPDATE])


def test_it_does_not_open_once_the_app_was_closed(startup):
    window, offered = startup
    window.check_for_startup_updates()
    assert wait_for(lambda: window._startup_update is UPDATE and window._update_thread is None)
    window.close()
    QTest.qWait(700)
    assert offered == [] and not window._startup_update_timer.isActive()


def test_a_check_by_hand_shows_the_update_only_once(startup):
    window, offered = startup
    window._update_check_interactive = False
    window._on_update_check_finished(UPDATE)
    window.check_for_app_updates()
    assert wait_for(lambda: offered == [UPDATE])
    QTest.qWait(700)
    assert offered == [UPDATE]


def test_the_window_offers_to_update(monkeypatch):
    """The real window, from the check to its buttons."""
    QApplication.instance() or QApplication([])
    window = MainWindow(theme=None)
    shown = []

    def answer(box):
        shown.append((box.windowTitle(), box.informativeText(), [button.text() for button in box.buttons()]))
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    monkeypatch.setattr(main_window, "UpdateCheckWorker", Check)
    monkeypatch.setattr(window._update_installer, "plan_for", lambda _result: object())
    window.show()
    window.check_for_startup_updates()
    assert wait_for(lambda: shown and window._update_thread is None)
    window.close()
    title, text, buttons = shown[0]
    assert title == "Update Available" and "v2.7.0" in text
    assert "Update and Restart" in buttons and "Close" in buttons
