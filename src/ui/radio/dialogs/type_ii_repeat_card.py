"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

# The "Repeat Picks" part of the Type II band-splitting window: the same lanes
# picked again, without sight of the earlier attempts, and how far the results
# move. The numbers come from src/backend/session/type_ii_events.py:repeatability().

import html
from typing import Any, Mapping

from PySide6.QtCore import QT_TRANSLATE_NOOP, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.backend.session.type_ii_events import MIN_ATTEMPTS, repeat_texts
from src.ui.common.i18n import plural, tr

_INTRO = (
    QT_TRANSLATE_NOOP("", "Pick the same lanes again to see how much the results depend on where you click. "
       "Your earlier points and results are hidden while you pick.")
)
_NOTE = (
    QT_TRANSLATE_NOOP("", "The shock speed is the same in every attempt, so the spread covers the band picking only. "
       "It is not part of the error of the results.")
)
_SYMBOLS = {"M_A": "Mᴀ", "V_A": "Vᴀ"}
_SPEEDS = {"initial": QT_TRANSLATE_NOOP("", "init."), "average": QT_TRANSLATE_NOOP("", "avg.")}


class RepeatPicksPanel(QWidget):
    """Starts and saves the attempts, and shows their mean and spread."""

    startRequested = Signal()
    saveRequested = Signal()
    cancelRequested = Signal()
    removeRequested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.text_label = QLabel(tr(_INTRO))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Value"), tr("Mean"), tr("Spread"), tr("Error")])
        for column, tip in (
            (1, tr("Mean of the attempts, the event's own points included.")),
            (2, tr("Standard deviation of the attempts.")),
            (3, tr("The error shown under Results: the fits and, for V_A and B, the shock speed.")),
        ):
            self.table.horizontalHeaderItem(column).setToolTip(tip)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(30)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.values_label = QLabel("")
        self.values_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note_label = QLabel(tr(_NOTE))
        for label in (self.text_label, self.values_label, self.note_label):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)

        self.start_button = QPushButton(tr("Repeat Picks"))
        self.save_button = QPushButton(tr("Save Attempt"))
        self.save_button.setProperty("primary", True)
        self.cancel_button = QPushButton(tr("Cancel"))
        self.remove_button = QPushButton(tr("Remove Last"))
        self.remove_button.setToolTip(tr("Delete the last repeated attempt. The event's own points stay."))
        buttons = QWidget()
        row = QHBoxLayout(buttons)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for button, signal in (
            (self.start_button, self.startRequested),
            (self.save_button, self.saveRequested),
            (self.cancel_button, self.cancelRequested),
            (self.remove_button, self.removeRequested),
        ):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, signal=signal: signal.emit())
            row.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for widget in (self.text_label, buttons, self.table, self.values_label, self.note_label):
            layout.addWidget(widget)
        self.show_idle({}, 0, ready=False)

    def show_attempt(self, number: int, *, can_save: bool, reason: str = "") -> None:
        """While an attempt is being picked."""
        self._show_buttons(picking=True)
        text = (
            tr("<b>Attempt {number} of at least {least}.</b> Pick the upper band, then the lower band, and press Save Attempt.")
            if number <= MIN_ATTEMPTS
            else tr("<b>Attempt {number}.</b> Pick the upper band, then the lower band, and press Save Attempt.")
        ).format(number=number, least=MIN_ATTEMPTS)
        if reason:
            text += f"<br><span style='color:#b26a00;'>{html.escape(reason)}</span>"
        self.text_label.setText(text)
        self.save_button.setEnabled(can_save)
        for widget in (self.table, self.values_label, self.note_label):
            widget.hide()

    def show_idle(self, repeats: Mapping[str, Any], saved: int, *, ready: bool, full: bool = False) -> None:
        """Between attempts: the spread, or how many attempts are still needed."""
        self._show_buttons(picking=False)
        self.start_button.setEnabled(ready and not full)
        self.start_button.setText(tr("Repeat Again") if saved else tr("Repeat Picks"))
        self.remove_button.setVisible(saved > 0)
        rows = [row for row in (repeats.get("rows") or []) if row["spread"] is not None]
        for widget in (self.table, self.note_label):
            widget.setVisible(bool(rows))
        ratio = next((row for row in (repeats.get("rows") or []) if row["name"] == "X"), None)
        self.values_label.setVisible(bool(ratio))
        if ratio:
            listed = ", ".join(f"{value:.3f}" for value in ratio["values"])
            self.values_label.setText(tr("X in each attempt: {listed}").format(listed=listed))
        done = int(repeats.get("attempts") or (saved + 1 if saved else 0))
        if not ready:
            text = tr("Pick both bands and get the results first.") if not saved else (
                plural(
                    saved,
                    tr("{count} repeated attempt is kept with this event. They are compared once it has current results."),
                    tr("{count} repeated attempts are kept with this event. They are compared once it has current results."),
                ).format(count=saved)
            )
        elif rows:
            text = tr("<b>{count} attempts</b>, the event's own points included.").format(count=done)
        elif saved:
            text = tr("<b>{done} of at least {min_attempts} attempts.</b> The spread is shown after the next.").format(done=done, min_attempts=MIN_ATTEMPTS)
        else:
            text = tr(_INTRO)
        failed = int(repeats.get("failed") or 0)
        if failed:
            text += " " + plural(
                failed,
                tr("{count} gave no result and is left out."),
                tr("{count} gave no result and are left out."),
            ).format(count=failed)
        if full:
            text += " " + tr("No more attempts can be added.")
        self.text_label.setText(text)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            name = _SYMBOLS.get(row["name"], row["name"]) + (" " + tr(_SPEEDS[row["speed_mode"]]) if row["speed_mode"] else "")
            name += f" ({row['unit']})" if row["unit"] else ""
            for column, cell in enumerate((name, *repeat_texts(row))):
                item = QTableWidgetItem(cell)
                side = Qt.AlignmentFlag.AlignRight if column else Qt.AlignmentFlag.AlignLeft
                item.setTextAlignment(side | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(index, column, item)
        if rows:
            self.table.resizeRowsToContents()
            height = sum(self.table.rowHeight(row) for row in range(self.table.rowCount()))
            header = self.table.horizontalHeader().sizeHint().height()
            self.table.setFixedHeight(header + height + 2 * self.table.frameWidth() + 2)

    def _show_buttons(self, *, picking: bool) -> None:
        for button in (self.save_button, self.cancel_button):
            button.setVisible(picking)
        for button in (self.start_button, self.remove_button):
            button.setVisible(not picking)
