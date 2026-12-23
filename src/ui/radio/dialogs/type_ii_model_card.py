"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

# The "Compare Models" part of the Type II band-splitting window: the event's
# shock speed, V_A and B with each density model, for both shock speeds. The
# numbers come from src/backend/session/type_ii_events.py:model_comparison().

import html
from typing import Any, Mapping

from PySide6.QtCore import QT_TRANSLATE_NOOP, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.backend.radio.density_models import DENSITY_MODEL_ORDER, density_model_label
from src.backend.session.type_ii_events import SPEED_MODES, model_range_text, value_with_error
from src.ui.common.i18n import joined, tr

_COLUMNS = (
    ("shock_speed_km_s", "shock_speed_err_km_s", "Vₛ\nkm/s", QT_TRANSLATE_NOOP("", "Shock speed"), 0),
    ("alfven_speed_km_s", "alfven_speed_err_km_s", "Vᴀ\nkm/s", QT_TRANSLATE_NOOP("", "Alfvén speed"), 0),
    ("magnetic_field_g", "magnetic_field_err_g", "B\nG", QT_TRANSLATE_NOOP("", "Magnetic field"), 3),
)
_OUTSIDE = QT_TRANSLATE_NOOP("", "This frequency range lies outside the model (below the photosphere or beyond 1 AU).")


def speed_mode_text(mode: str) -> str:
    """"initial" or "average" in the language of the windows."""
    return {"initial": tr("initial"), "average": tr("average")}.get(mode, mode)


def _speed_heading(mode: str, fold: int) -> str:
    text = tr("Initial shock speed ({fold}-fold)") if mode == "initial" else tr("Average shock speed ({fold}-fold)")
    return text.format(fold=fold)


class ModelComparisonPanel(QWidget):
    """Shock speed, V_A and B with every density model, and the range they span."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # One section per shock speed: a heading row, then the five models.
        self._first_row = {mode: index * (len(DENSITY_MODEL_ORDER) + 1) for index, mode in enumerate(SPEED_MODES)}
        self.table = QTableWidget(len(SPEED_MODES) * (len(DENSITY_MODEL_ORDER) + 1), len(_COLUMNS) + 1)
        self.table.setHorizontalHeaderLabels([tr("Model"), *(header for _k, _e, header, _tip, _d in _COLUMNS)])
        for column, (_key, _err, _header, tip, _digits) in enumerate(_COLUMNS, start=1):
            self.table.horizontalHeaderItem(column).setToolTip(tr(tip))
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
        for mode, first in self._first_row.items():
            self.table.setSpan(first, 0, 1, len(_COLUMNS) + 1)

        self.range_label = QLabel("")
        self.note_label = QLabel(
            tr("X and M<sub>A</sub> do not depend on the density model. B changes only through the shock speed.")
        )
        self.empty_label = QLabel("")
        for label in (self.empty_label, self.range_label, self.note_label):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)
        self.range_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        for widget in (self.empty_label, self.table, self.range_label, self.note_label):
            layout.addWidget(widget)
        self._comparison: dict[str, Any] = {}
        self.set_comparison({}, "")

    def set_comparison(self, comparison: Mapping[str, Any], reason: str = "") -> None:
        """Show a comparison, or why there is none."""
        self._comparison = dict(comparison or {})
        rows = list(self._comparison.get("rows") or [])
        self.empty_label.setText(html.escape(reason or tr("Shown once there are results.")))
        if rows:
            used = self._comparison.get("density_model")
            fold = int(self._comparison.get("fold") or 1)
            for mode, first in self._first_row.items():
                self._put(first, 0, _speed_heading(mode, fold), bold=True, left=True)
                for offset, row in enumerate(rows, start=1):
                    bold = row["density_model"] == used
                    tip = tr("The model the results above use.") if bold else ""
                    self._put(first + offset, 0, tr(density_model_label(row["density_model"])), bold=bold, left=True, tip=tip)
                    for column, (key, err_key, _header, name, digits) in enumerate(_COLUMNS, start=1):
                        value = row[mode].get(key)
                        text = "—" if value is None else f"{value:.{digits}f}"
                        full = value_with_error(value, row[mode].get(err_key), digits=digits)
                        self._put(
                            first + offset, column, text, bold=bold, tip=tr(_OUTSIDE) if value is None else tr(name) + f": {full}"
                        )
            self.range_label.setText(
                "<b>" + tr("Range between the models") + "</b><br>"
                + joined("<br>", (
                    speed_mode_text(mode).capitalize() + ": " + html.escape(text).replace("V_A", "V<sub>A</sub>")
                    for mode, text in ((mode, model_range_text(self._comparison, mode)) for mode in SPEED_MODES)
                    if text
                ))
            )
            self._fit_height()
        self.sync()

    def sync(self) -> None:
        """Show what applies; opening the section shows every control in it."""
        shown = bool(self._comparison.get("rows"))
        self.empty_label.setVisible(not shown)
        for widget in (self.table, self.range_label, self.note_label):
            widget.setVisible(shown)

    def _put(self, row: int, column: int, text: str, *, bold: bool = False, left: bool = False, tip: str = "") -> None:
        item = self.table.item(row, column)
        if item is None:
            item = QTableWidgetItem()
            side = Qt.AlignmentFlag.AlignLeft if left else Qt.AlignmentFlag.AlignRight
            item.setTextAlignment(side | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, column, item)
        if item.text() != text:
            item.setText(text)
        if item.toolTip() != tip:
            item.setToolTip(tip)
        if item.font().bold() != bold:
            font = QFont(item.font())
            font.setBold(bold)
            item.setFont(font)

    def _fit_height(self) -> None:
        """The whole table, without a scroll bar of its own."""
        self.table.resizeRowsToContents()
        rows = sum(self.table.rowHeight(row) for row in range(self.table.rowCount()))
        header = self.table.horizontalHeader().sizeHint().height()
        self.table.setFixedHeight(header + rows + 2 * self.table.frameWidth() + 2)
