"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QWidget


def session_icon(color: str, size: int = 12) -> QIcon:
    """A small square in a named session's colour."""
    pixmap = QPixmap(size, size)
    colour = QColor(str(color or "#808080"))
    pixmap.fill(colour if colour.isValid() else QColor("#808080"))
    return QIcon(pixmap)


class SessionHeader(QWidget):
    """"Session: [A1f ▾]" at the top of the Maximum-Intensity and Analyzer windows.

    Picking another session asks the main window (which owns the sessions) to
    switch; the windows then show that session.
    """

    sessionChosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.label = QLabel("Analysis session:")
        self.combo = QComboBox()
        self.combo.setMinimumContentsLength(10)
        self.combo.setToolTip("The named analysis session (lane) shown in this window. Manage sessions in the main window.")
        layout.addWidget(self.label)
        layout.addWidget(self.combo)
        layout.addStretch(1)
        self._syncing = False
        self.combo.currentIndexChanged.connect(self._on_changed)
        self.setVisible(False)

    def set_sessions(self, entries: Sequence[tuple[str, str, str]], active_id: str) -> None:
        """``entries`` are ``(id, name, colour)``; the header hides when there are none."""
        self._syncing = True
        try:
            self.combo.clear()
            for session_id, name, color in entries:
                self.combo.addItem(session_icon(color), str(name), str(session_id))
            index = self.combo.findData(str(active_id or ""))
            self.combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self._syncing = False
        self.setVisible(bool(entries))

    def active_name(self) -> str:
        return str(self.combo.currentText() or "") if self.combo.count() else ""

    def _on_changed(self, _index: int) -> None:
        if self._syncing:
            return
        session_id = str(self.combo.currentData() or "")
        if session_id:
            self.sessionChosen.emit(session_id)
