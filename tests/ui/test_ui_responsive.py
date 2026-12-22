"""Layouts that adapt to the window (src/ui/widgets/responsive.py) and the windows using them."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

import pyqtgraph as pg
from PySide6.QtCore import QRect, QSize
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QTableWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src.ui.common import gui_shared
from src.ui.common.theme_manager import AppTheme
# Imported here, not in the test: conftest keeps only modules already loaded off the network and the real settings.
from src.ui.downloads.callisto_downloader import CallistoDownloaderApp
from src.ui.solar.solar_data_analysis_window import SolarDataAnalysisWindow
from src.ui.widgets.collapsible_sections import CollapsibleSection
from src.ui.widgets.responsive import ResponsiveRow, ToolbarFitter, WrappedLabel, fit_plot_title, flow_row


def _app():
    return QApplication.instance() or QApplication([])


def _fixed(width: int, height: int = 20) -> QWidget:
    widget = QWidget()
    widget.setFixedSize(width, height)
    return widget


def test_flow_row_wraps_and_needs_only_its_widest_item():
    _app()
    items = [_fixed(100), _fixed(150), _fixed(80)]
    row = flow_row(*items, spacing=10)
    assert row.minimumSizeHint().width() == 150
    assert row.layout().heightForWidth(400) == 20
    assert row.layout().heightForWidth(270) == 50

    row.resize(270, 50)
    row.show()
    QApplication.processEvents()
    assert [item.y() for item in items] == [0, 0, 30]
    items[0].hide()  # a hidden control leaves no gap
    QApplication.processEvents()
    assert [item.y() for item in items[1:]] == [0, 0]
    row.close()


def test_responsive_row_stacks_when_narrow_and_returns():
    _app()
    row = ResponsiveRow([(_fixed(200), 1), (_fixed(200), 0)], spacing=4)
    row.show()
    for width, stacked in ((500, False), (300, True), (500, False)):
        row.resize(width, 60)
        QApplication.processEvents()
        assert row.is_stacked() is stacked
    row.close()


def test_wrapped_text_keeps_its_last_line_in_a_narrow_section():
    """Longer Spanish and German text wraps more often than its size hint expects."""
    _app()
    texts = QWidget()
    column = QVBoxLayout(texts)
    long_text = "Noch keine CME-Höhen: Zeichnen Sie die CME-Front in der Sonnenbildanalyse auf. " * 4
    plain, wrapped = QLabel(long_text), WrappedLabel(long_text)
    plain.setWordWrap(True)
    column.addWidget(plain)
    column.addWidget(wrapped)
    section = CollapsibleSection("Ergebnis")
    section.setContentWidget(texts)
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.addWidget(section)
    layout.addStretch(1)
    page.show()
    for width in (700, 220, 420):
        page.resize(width, 1400)
        for _ in range(4):
            QApplication.processEvents()
        for label in (plain, wrapped):
            assert label.height() >= label.heightForWidth(label.width()), width
    wrapped.setText(long_text * 2)
    for _ in range(4):
        QApplication.processEvents()
    assert wrapped.height() >= wrapped.heightForWidth(wrapped.width())
    page.close()


def test_long_plot_title_does_not_widen_the_plot():
    _app()
    view = pg.GraphicsLayoutWidget()
    plot = view.addPlot()
    fit_plot_title(plot)
    view.resize(400, 300)
    view.show()
    plot.setTitle("A_very_long_station_file_name_20261007_041500_02.fit.gz-Background Subtracted " * 2)
    QApplication.processEvents()
    assert plot.sceneBoundingRect().width() <= 401
    assert plot.titleLabel.item.scale() < 1.0
    plot.setTitle("Short")
    QApplication.processEvents()
    assert plot.titleLabel.item.scale() == 1.0
    view.close()


def test_toolbar_keeps_every_button_in_view():
    _app()
    window = QMainWindow()
    toolbar = QToolBar(window)
    toolbar.setIconSize(QSize(36, 36))
    window.addToolBar(toolbar)
    pixmap = QPixmap(36, 36)
    pixmap.fill()
    for _ in range(12):
        toolbar.addAction(QAction(QIcon(pixmap), "x", toolbar))
    last = QPushButton("Last")
    toolbar.addWidget(last)
    wide = toolbar.sizeHint().width()
    toolbar.installEventFilter(ToolbarFitter(toolbar, sizes=(36, 32, 28, 24)))
    window.show()
    window.resize(wide - 60, 200)
    for _ in range(3):
        QApplication.processEvents()
    assert toolbar.iconSize().width() < 36
    assert last.isVisible() and last.geometry().right() <= toolbar.width()
    window.resize(wide + 60, 200)
    for _ in range(3):
        QApplication.processEvents()
    assert toolbar.iconSize().width() == 36
    window.close()


@pytest.mark.parametrize("dark", [False, True])
def test_theme_keeps_the_heights_set_in_code(dark):
    app = _app()
    old = app.styleSheet()
    theme = AppTheme(app)
    try:
        theme.set_view_mode("modern")
        theme.set_mode("dark" if dark else "light")
        table = QTableWidget(2, 2)
        table.setMinimumHeight(140)
        table.show()
        QApplication.processEvents()
        assert table.minimumHeight() == 140
        table.close()
    finally:
        app.setStyleSheet(old)


@pytest.mark.parametrize("screen, expected", [((1280, 672), 900), ((2560, 1392), 1536)])
def test_plot_windows_open_larger_on_large_screens(monkeypatch, screen, expected):
    _app()
    monkeypatch.setattr(gui_shared, "screen_available_geometry", lambda *_a, **_k: QRect(0, 0, *screen))
    widget = QWidget()
    gui_shared.fit_window_to_screen(widget, 900, 600, grow_fraction=0.6)
    assert widget.width() == expected
    assert widget.height() <= screen[1]


def test_analysis_and_download_windows_fit_a_small_laptop(monkeypatch):
    """1280 x 720 with a taskbar and a title bar leaves about 1264 x 640."""
    _app()
    for make in (CallistoDownloaderApp, SolarDataAnalysisWindow):
        window = make()
        window.show()
        QApplication.processEvents()
        hint = window.minimumSizeHint()
        assert hint.width() <= 1264, make.__name__
        assert hint.height() <= 640, make.__name__
        window.close()


def test_geomagnetic_notes_stay_short():
    from src.ui.space_weather.geomagnetic_response_window import shorten_note

    assert shorten_note("Kp unavailable: offline") == "Kp unavailable: offline"
    long = "Dst unavailable: " + "HTTPSConnectionPool retries exceeded " * 10
    assert len(shorten_note(long)) <= 111 and shorten_note(long).endswith("…")
