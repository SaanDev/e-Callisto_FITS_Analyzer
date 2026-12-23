"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QWidget

from src.ui.common.i18n import tr
from src.ui.common.live_language import keep_text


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
        self.label = QLabel(tr("Analysis session:"))
        self.combo = QComboBox()
        self.combo.setMinimumContentsLength(10)
        keep_text(self.combo)
        self.combo.setToolTip(tr("The named analysis session (lane) shown in this window. Manage sessions in the main window."))
        layout.addWidget(self.label)
        layout.addWidget(self.combo)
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


def ask_name(parent, title: str, label: str, *, text: str = "", placeholder: str = "") -> str | None:
    """A name the user types (any text); None when cancelled. OK stays off while the field is empty."""
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QVBoxLayout

    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(label))
    edit = QLineEdit(str(text or ""))
    edit.setPlaceholderText(placeholder or tr("e.g. A1f, B2 or Lane 1"))
    edit.setMaxLength(40)
    edit.selectAll()
    layout.addWidget(edit)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
    ok.setEnabled(bool(edit.text().strip()))
    edit.textChanged.connect(lambda value: ok.setEnabled(bool(str(value).strip())))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    name = " ".join(edit.text().split())
    return name or None
