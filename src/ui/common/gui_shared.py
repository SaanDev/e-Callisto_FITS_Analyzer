"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import os
import re
import sys

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QLayout,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

IS_LINUX = sys.platform.startswith("linux")

_linux_msgbox_fixer = None

class _LinuxMessageBoxFixer(QObject):
    def eventFilter(self, obj, event):
        if IS_LINUX and event.type() == QEvent.Show and isinstance(obj, QMessageBox):
            # Make the main text label wrap and give it room
            label = obj.findChild(QLabel, "qt_msgbox_label")
            if label:
                label.setWordWrap(True)
                label.setTextInteractionFlags(Qt.TextSelectableByMouse)
                label.setMinimumWidth(520)

            # Allow the dialog to grow to its content
            obj.setSizeGripEnabled(True)
            obj.setMinimumWidth(560)

            lay = obj.layout()
            if lay:
                lay.setSizeConstraint(QLayout.SetMinimumSize)

            QTimer.singleShot(0, obj.adjustSize)

        return super().eventFilter(obj, event)


def _install_linux_msgbox_fixer():
    global _linux_msgbox_fixer
    if not IS_LINUX:
        return
    app = QApplication.instance()
    if app is None or _linux_msgbox_fixer is not None:
        return
    _linux_msgbox_fixer = _LinuxMessageBoxFixer(app)
    app.installEventFilter(_linux_msgbox_fixer)


def start_combine(self):
    QTimer.singleShot(100, self.combine_files)  # delays execution and avoids UI freeze


def screen_for_widget(widget=None):
    """The QScreen *widget* is (or will be) shown on, without poisoning Qt.

    Never call ``QWidget.screen()`` or ``QWindow.screen()``: PySide6 registers
    the returned ``QScreen`` as a Shiboken child of the widget, so when the
    widget is destroyed Shiboken deletes the C++ ``QScreen`` too — even though
    Qt owns it and keeps it in ``QGuiApplication.screens()``. Qt is then left
    holding a dangling screen, and the next internal screen query (DPI lookups
    during painting, window placement) reads freed memory and takes the process
    down with an access violation. It does not bite in a normal app run, where
    windows outlive the session, but a test suite that lets windows be garbage
    collected crashes a few paints later, far from the real cause.

    ``screenAt()``, ``screens()`` and ``primaryScreen()`` hand back the same
    screen without that parenting, so resolve through them instead.
    """
    if widget is not None:
        try:
            # screenAt() takes global coordinates, and frameGeometry() is only
            # global for a top-level widget, so resolve through the window.
            top_level = widget.window() or widget
            point = top_level.frameGeometry().center()
        except Exception:
            point = None
        if point is not None:
            try:
                screen = QGuiApplication.screenAt(point)
            except Exception:
                screen = None
            if screen is not None:
                return screen
    return QGuiApplication.primaryScreen()


def screen_available_geometry(widget=None):
    """Available geometry of the screen the widget is (or will be) shown on."""
    screen = screen_for_widget(widget)
    return screen.availableGeometry() if screen is not None else None


def clamp_minimum_size_to_screen(window, min_width: int, min_height: int, *, fraction: float = 0.90) -> None:
    """Apply a minimum size that never exceeds the current screen.

    Tool windows were designed against large desktop monitors; on laptop
    displays (a MacBook Air is ~1280x832 logical) the designed minimums can be
    bigger than the screen itself, leaving windows that cannot be shrunk or
    even fully seen. Cap the minimum at a fraction of the available screen so
    the user always keeps control of the window.
    """
    avail = screen_available_geometry(window)
    if avail is not None:
        min_width = min(int(min_width), max(320, int(avail.width() * fraction)))
        min_height = min(int(min_height), max(240, int(avail.height() * fraction)))
    window.setMinimumSize(int(min_width), int(min_height))


def fit_window_to_screen(
    window,
    width: int,
    height: int,
    *,
    min_width: int = 0,
    min_height: int = 0,
    width_fraction: float = 0.94,
    height_fraction: float = 0.90,
    grow_fraction: float = 0.0,
) -> None:
    """Open *window* at (width, height), clamped to its screen.

    The requested size is the design size for a large monitor; small displays
    get the largest size that still fits with a margin for the menu bar/dock.
    Optional minimums are clamped the same way so the window stays resizable.
    Plot windows pass ``grow_fraction``, the least share of a big screen they
    open at, so that they do not come up as a stamp on a 4K monitor.
    """
    avail = screen_available_geometry(window)
    if avail is not None:
        if grow_fraction > 0:
            width = max(int(width), int(avail.width() * grow_fraction))
            height = max(int(height), int(avail.height() * grow_fraction))
        width = min(int(width), max(320, int(avail.width() * width_fraction)))
        height = min(int(height), max(240, int(avail.height() * height_fraction)))
    if min_width or min_height:
        clamp_minimum_size_to_screen(
            window,
            min(int(min_width or width), int(width)),
            min(int(min_height or height), int(height)),
        )
    window.resize(int(width), int(height))


def resource_path(relative_path: str) -> str:
    from src.core.paths import project_base_path

    base_path = project_base_path(module_file=__file__)
    return os.path.join(base_path, relative_path)


def _ext_from_filter(name_filter: str) -> str:
    m = re.search(r"\*\.(\w+)", name_filter or "")
    return m.group(1).lower() if m else ""


def _filter_exts(filters: str) -> list[str]:
    """Every suffix a ``;;``-separated filter string offers, in order, lower case."""
    return [ext.lower() for ext in re.findall(r"\*\.(\w+)", filters or "")]


def resolve_export_path(path: str, chosen_filter: str, filters: str) -> tuple[str, str]:
    """A save dialog's answer as ``(path, ext)``, with a suffix the filters offer.

    The suffix typed is kept when the filters offer it. Otherwise the selected
    filter's suffix (else PNG) is added and the whole name kept: default names
    come from plot titles that hold file names, so
    ``SWISS-FM_…_02.fit-Background Subtracted`` "has" the suffix
    ``.fit-Background Subtracted``, which is no format, and is saved as
    ``….fit-Background Subtracted.png``. Dialogs on Linux, and often Windows,
    return the name as typed, without a suffix of their own.
    """
    offered = _filter_exts(filters)
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    if ext and (not offered or ext in offered):
        return path, ext
    ext = _ext_from_filter(chosen_filter)
    if not ext or (offered and ext not in offered):
        ext = "png" if not offered or "png" in offered else offered[0]
    return f"{path}.{ext}", ext


def export_default_name(default_name: str, filters: str, default_filter: str | None = None) -> str:
    """The name a save dialog offers: with the default filter's suffix unless it
    already ends in one the filters offer, so the dialog shows the format."""
    offered = _filter_exts(filters)
    ext = os.path.splitext(default_name or "")[1].lstrip(".").lower()
    if not default_name or not offered or ext in offered:
        return default_name
    suffix = _ext_from_filter(default_filter or "")
    if suffix not in offered:
        suffix = offered[0]
    return f"{default_name}.{suffix}"


def pick_export_path(parent, caption: str, default_name: str, filters: str, default_filter: str = None):
    """
    Returns (path, ext), the suffix one of those ``filters`` offer
    (``resolve_export_path``).
    Linux uses a QFileDialog instance (non-native) so selectedNameFilter is reliable.
    Windows/macOS keep using getSaveFileName.
    """
    name = export_default_name(default_name, filters, default_filter)
    if IS_LINUX:
        dlg = QFileDialog(parent, caption)
        dlg.setAcceptMode(QFileDialog.AcceptSave)
        dlg.setNameFilters(filters.split(";;"))
        if default_filter:
            dlg.selectNameFilter(default_filter)
        dlg.selectFile(name)

        # Important for Linux reliability
        dlg.setOption(QFileDialog.DontUseNativeDialog, True)

        if not dlg.exec():
            return "", ""
        path = dlg.selectedFiles()[0]
        chosen_filter = dlg.selectedNameFilter()
    else:
        path, chosen_filter = QFileDialog.getSaveFileName(parent, caption, name, filters, default_filter or "")
        if not path:
            return "", ""

    return resolve_export_path(path, chosen_filter, filters)


class MplCanvas(FigureCanvas):
    def __init__(self, parent=None, width=10, height=6, dpi=100):
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.updateGeometry()
