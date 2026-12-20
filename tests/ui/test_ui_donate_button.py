"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")
pytest.importorskip("astropy")

from PySide6.QtWidgets import QApplication, QToolBar

from src.ui.app.main_window import MainWindow
from src.ui.common.url_opener import OpenResult
from src.version import APP_SPONSOR_URL


def _app():
    return QApplication.instance() or QApplication([])


def _record_opened_urls(monkeypatch, opened: bool = True):
    calls = []

    def fake_open(url):
        calls.append(url)
        if opened:
            return OpenResult(opened=True, method="test")
        return OpenResult(opened=False, method="none", error="no browser")

    monkeypatch.setattr("src.ui.app.main_window.open_url_robust", fake_open)
    return calls


def test_sponsor_url_is_github_sponsors():
    assert APP_SPONSOR_URL == "https://github.com/sponsors/SaanDev/"


def test_donate_button_sits_left_of_cite_and_opens_sponsor_page(monkeypatch):
    _app()
    calls = _record_opened_urls(monkeypatch)
    win = MainWindow(theme=None)
    win.show()
    QApplication.processEvents()

    toolbars = win.findChildren(QToolBar)
    assert len(toolbars) == 1
    tb = toolbars[0]
    assert win.donate_button.text() == "Donate"
    assert win.donate_button.parent() is tb
    assert not win.donate_button.icon().isNull()

    widgets = [tb.widgetForAction(a) for a in tb.actions()]
    donate_at = widgets.index(win.donate_button)
    assert widgets[donate_at + 1] is win.cite_software_button
    assert widgets.index(win.cite_software_button) == len(widgets) - 1

    win.donate_button.click()
    QApplication.processEvents()
    assert calls == [APP_SPONSOR_URL]

    win.close()


def test_about_menu_donate_opens_sponsor_page(monkeypatch):
    _app()
    calls = _record_opened_urls(monkeypatch)
    win = MainWindow(theme=None)

    about = next(a.menu() for a in win.menuBar().actions() if a.text() == "About")
    labels = [a.text() for a in about.actions() if not a.isSeparator()]
    assert labels == ["Check for Updates...", "Report a Bug...", "Donate...", "About"]

    win.donate_action.trigger()
    QApplication.processEvents()
    assert calls == [APP_SPONSOR_URL]

    win.close()


def test_donate_shows_link_when_browser_cannot_open(monkeypatch):
    _app()
    _record_opened_urls(monkeypatch, opened=False)
    warnings = []
    monkeypatch.setattr(
        "src.ui.app.main_window.QMessageBox.warning",
        lambda _parent, title, text, *_a, **_k: warnings.append((title, text)) or 0,
    )
    win = MainWindow(theme=None)

    win.open_donate_page()

    assert len(warnings) == 1
    title, text = warnings[0]
    assert title == "Open URL Failed"
    assert APP_SPONSOR_URL in text

    win.close()
