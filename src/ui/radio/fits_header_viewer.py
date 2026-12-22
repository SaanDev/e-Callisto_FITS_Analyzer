"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import os

from astropy.io import fits
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
)

from src.backend.radio.artemis import artemis_header_report
from src.ui.common.gui_shared import fit_window_to_screen
from src.ui.common.i18n import tr


class FitsHeaderViewerDialog(QDialog):
    def __init__(self, header: fits.Header, *, title: str = "FITS Header", default_name: str = "fits_header.txt", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        fit_window_to_screen(self, 900, 650)

        self._header = header if header is not None else fits.Header()
        self._default_name = default_name or "fits_header.txt"

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.setPlainText(self._header_text())

        self.save_btn = QPushButton(tr("Save as .txt"))
        self.save_btn.clicked.connect(self.save_as_txt)

        self.close_btn = QPushButton(tr("Close"))
        self.close_btn.clicked.connect(self.close)

        btns = QHBoxLayout()
        btns.addStretch()
        btns.addWidget(self.save_btn)
        btns.addWidget(self.close_btn)

        layout = QVBoxLayout()
        layout.addWidget(self.text)
        layout.addLayout(btns)
        self.setLayout(layout)

        self.setWindowModality(Qt.WindowModality.ApplicationModal)

    def _header_text(self) -> str:
        """The raw cards, preceded by an instrument preamble where one applies.

        ARTLOOK headers describe ARTEMIS-IV correctly but tersely, and two of
        their keywords need reading instructions (a time axis in hours, a
        creation date with day and month exchanged). The preamble says so; the
        cards below are still verbatim, and both are saved together.
        """
        try:
            cards = self._header.tostring(sep="\n", endcard=True, padding=False)
        except Exception:
            cards = ""
        try:
            preamble = artemis_header_report(self._header)
        except Exception:
            preamble = ""
        return f"{preamble}{cards}" if preamble else cards

    def save_as_txt(self):
        start = self._default_name
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Save FITS Header"),
            start,
            "Text files (*.txt)",
        )
        if not path:
            return
        if not path.lower().endswith(".txt"):
            path += ".txt"

        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.text.toPlainText())
        except Exception as e:
            QMessageBox.critical(self, tr("Save Failed"), tr("Could not save header:\n{error}").format(error=e))
            return

        QMessageBox.information(self, tr("Saved"), tr("Header saved:\n{path}").format(path=path))

