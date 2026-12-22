"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QRadioButton,
    QVBoxLayout,
)

from src.ui.common.i18n import tr


class TypeIIExportDialog(QDialog):
    """What to export and where to: every event or the active one, a new file or an earlier one."""

    def __init__(self, parent=None, *, event_count: int = 1, active_name: str = "", active_ready: bool = True, note: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("Export Results"))
        layout = QVBoxLayout(self)

        self.all_radio = QRadioButton(tr("All events with results ({event_count})").format(event_count=event_count))
        self.active_radio = QRadioButton(tr("Only {name}").format(name=active_name or tr("the active event")))
        self.all_radio.setChecked(True)
        self.active_radio.setEnabled(active_ready)
        events_box = QGroupBox(tr("Events"))
        events_layout = QVBoxLayout(events_box)
        events_layout.addWidget(self.all_radio)
        events_layout.addWidget(self.active_radio)
        # With one event there is nothing to choose.
        events_box.setVisible(event_count > 1)
        layout.addWidget(events_box)

        self.new_radio = QRadioButton(tr("New file (Excel, CSV, TXT or JSON)"))
        self.append_radio = QRadioButton(tr("Add rows to a file exported earlier"))
        self.new_radio.setChecked(True)
        file_box = QGroupBox(tr("File"))
        file_layout = QVBoxLayout(file_box)
        file_layout.addWidget(self.new_radio)
        file_layout.addWidget(self.append_radio)
        layout.addWidget(file_box)

        self._groups = []
        for buttons in ((self.all_radio, self.active_radio), (self.new_radio, self.append_radio)):
            group = QButtonGroup(self)
            for button in buttons:
                group.addButton(button)
            self._groups.append(group)

        if note:
            label = QLabel(note)
            label.setWordWrap(True)
            layout.addWidget(label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Choose File…"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def scope(self) -> str:
        return "active" if self.active_radio.isChecked() else "all"

    def append(self) -> bool:
        return self.append_radio.isChecked()
