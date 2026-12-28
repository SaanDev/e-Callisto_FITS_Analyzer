"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Import a spectrum from an image.

The window finds the plot, its tick marks and its colours in a picture. The user
types what the labels say and compares the rebuilt spectrum with the picture.
**Convert and Open** writes a FITS file, which the main window opens like any
other. All of the work is done by ``src/backend/radio/image_spectrum.py``.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date
from functools import partial
from pathlib import Path
from typing import NamedTuple

import numpy as np
from matplotlib.ticker import FuncFormatter, LogLocator, MaxNLocator, MultipleLocator, NullFormatter
from PySide6.QtCore import QBuffer, QIODevice, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.backend.radio import image_spectrum as im
from src.ui.common.backend_texts import backend_text
from src.ui.common.gui_shared import MplCanvas, fit_window_to_screen
from src.ui.common.i18n import joined, tr
from src.ui.common.live_language import HINT, keep_text
from src.ui.common.mpl_style import style_axes
from src.ui.radio.image_import_canvas import (
    AXIS_BAR,
    AXIS_FREQUENCY,
    AXIS_TIME,
    COLOURS,
    KIND_BAND,
    KIND_BAR,
    KIND_EXCLUDED,
    MODE_DRAW,
    MODE_POINT,
    ImageCanvas,
    Marker,
    Region,
)
from src.ui.radio.image_layouts import delete_layout, load_layouts, save_layout
from src.ui.widgets.collapsible_sections import card_panel_qss, make_groups_collapsible, set_group_expanded
from src.ui.widgets.responsive import WrappedLabel, flow_row, labelled

IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.gif *.tif *.tiff *.bmp)"
FREQUENCY_UNITS = {"kHz": 1e-3, "MHz": 1.0, "GHz": 1e3}

# What a click or a drag in the image is for, besides the two axes.
DRAW_AREA, DRAW_BAND, DRAW_EXCLUDED, DRAW_BAR, BAR_POINT = "area", "band", "excluded", "bar", "bar point"

# Shares of the picture, in percent, above which the window warns.
_CLIPPED_WARNING = 0.2
_AMBIGUOUS_WARNING = 5.0
# Colour distance (CIELAB) above which the colours are not on the scale.
_DISTANCE_WARNING = 6.0
_PREVIEW_DELAY_MS = 350


# The parts that a conversion needs. "Convert and Open" leads to the first one that is missing.
_AREA, _COLOURS, _DATE = "area", "colours", "date"


class AxisPlace(NamedTuple):
    """A place on an axis and the text typed for it.

    ``edge`` is set for a place that stands for an edge of the data area
    instead of a tick mark, and moves with that edge.
    """

    pixel: float
    text: str = ""
    edge: str = ""


@dataclass
class _Band:
    """A plot area with its frequency labels as they were typed."""

    frame: im.Box
    box: im.Box
    ticks: im.Ticks = field(default_factory=im.Ticks)
    points: list[AxisPlace] = field(default_factory=list)
    scale: str = im.SCALE_LINEAR


class _Conversion(QThread):
    """One conversion for the preview."""

    def __init__(self, image, settings, parent=None):
        super().__init__(parent)
        self._image, self._settings = image, settings
        self.spectrum: im.ImageSpectrum | None = None
        self.error = ""

    def run(self) -> None:
        try:
            self.spectrum = im.convert_image(self._image, self._settings)
        except Exception as exc:  # shown in the window
            self.error = str(exc) or type(exc).__name__


class PointList(QWidget):
    """Points of an axis: a place in the picture and the value typed for it."""

    changed = Signal()

    def __init__(self, letter: str, colour, placeholder: str, parent=None):
        super().__init__(parent)
        self._letter, self._colour, self._placeholder = letter, colour.name(), placeholder
        self._pixels: list[float] = []
        self._edges: list[str] = []
        self._edits: list[QLineEdit] = []
        self._rows: list[QWidget] = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        for edit, edge in zip(self._edits, self._edges):
            edit.setPlaceholderText(self._hint(edge))

    def _hint(self, edge: str) -> str:
        return joined(": ", (_edge_name(edge), self._placeholder)) if edge else self._placeholder

    def points(self) -> list[AxisPlace]:
        return [
            AxisPlace(pixel, edit.text().strip(), edge)
            for pixel, edit, edge in zip(self._pixels, self._edits, self._edges)
        ]

    def open_field(self) -> QLineEdit | None:
        """The field to type in next: the first empty one, else the first one."""
        empty = [edit for edit in self._edits if not edit.text().strip()]
        return (empty or self._edits or [None])[0]

    def set_points(self, points) -> None:
        """Replace the points without a ``changed`` signal."""
        for row in self._rows:
            self._layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._pixels, self._edges, self._edits, self._rows = [], [], [], []
        for point in points:
            self._append(AxisPlace(*point))

    def add_point(self, pixel: float) -> None:
        self._append(AxisPlace(float(pixel)))
        self._edits[-1].setFocus()
        self.changed.emit()

    def _append(self, point: AxisPlace) -> None:
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        name = QLabel(f"{self._letter}{len(self._rows) + 1}", row)
        name.setMinimumWidth(26)
        name.setStyleSheet(f"font-weight: 600; border-left: 4px solid {self._colour}; padding-left: 4px;")
        keep_text(name)
        edit = QLineEdit(str(point.text), row)
        edit.setPlaceholderText(self._hint(point.edge))
        if point.edge:
            edit.setToolTip(_edge_name(point.edge))
        edit.setAccessibleName(name.text())
        edit.textChanged.connect(self.changed)
        remove = QToolButton(row)
        remove.setText("✕")
        remove.setAutoRaise(True)
        remove.setToolTip(tr("Remove this point"))
        remove.clicked.connect(partial(self._remove, row))
        layout.addWidget(name)
        layout.addWidget(edit, 1)
        layout.addWidget(remove)
        self._layout.addWidget(row)
        self._pixels.append(float(point.pixel))
        self._edges.append(point.edge)
        self._edits.append(edit)
        self._rows.append(row)

    def _remove(self, row: QWidget, _checked: bool = False) -> None:
        index = self._rows.index(row)
        points = self.points()
        points.pop(index)
        self.set_points(points)
        self.changed.emit()


class ImageImportDialog(QDialog):
    # A FITS file was written and should be opened.
    fileReady = Signal(str)

    def __init__(self, path: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Import from Image"))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        fit_window_to_screen(self, 1280, 800, grow_fraction=0.7)
        self.setAcceptDrops(True)

        self._image: im.SourceImage | None = None
        self._background = None
        self._areas: list[im.PlotArea] = []
        self._bands: list[_Band] = []
        self._current = 0
        self._time_ticks = im.Ticks()
        self._excluded: list[im.Box] = []
        self._bar: im.ColourBar | None = None
        self._bar_ticks = im.Ticks()
        self._palette: im.ColourScale | None = None
        self._matches: list[im.ColormapMatch] = []
        self._guessed = False
        self._mode = ""
        self._filling = False
        self._name_edited = False
        self._spectrum: im.ImageSpectrum | None = None
        self._problem = ""
        self._thread: _Conversion | None = None
        self._again = False
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(_PREVIEW_DELAY_MS)
        self._delay.timeout.connect(self._start_preview)
        self._show_field = QTimer(self)
        self._show_field.setSingleShot(True)
        self._show_field.timeout.connect(self._show_focused_field)

        self._build()
        self._refresh_layouts()
        self.theme = QApplication.instance().property("theme_manager") if QApplication.instance() else None
        if self.theme is not None and hasattr(self.theme, "themeChanged"):
            self.theme.themeChanged.connect(self._apply_theme)
        self._apply_theme()
        self._sync()
        if path:
            self.open_path(path)

    # --- Building -------------------------------------------------------------

    def _button(self, text: str, tip: str, slot, *, checkable: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setToolTip(tip)
        button.setAutoDefault(False)
        button.setCheckable(checkable)
        button.clicked.connect(slot)
        return button

    def _build(self) -> None:
        self.open_button = self._button(tr("Open Image..."), tr("Choose a PNG, JPG, GIF, TIFF or BMP file."), self._choose_image)
        self.paste_button = self._button(tr("Paste"), tr("Use the image on the clipboard (Ctrl+V)."), self.paste)
        QShortcut(QKeySequence.StandardKey.Paste, self, activated=self._paste_shortcut)
        self.layout_combo = QComboBox()
        self.layout_combo.setMinimumWidth(170)
        self.layout_combo.setToolTip(tr("Fill in everything but the times and the date from an earlier image of the same kind."))
        self.layout_combo.activated.connect(self._layout_chosen)
        self.save_layout_button = self._button(
            tr("Save Layout..."), tr("Keep the areas, frequency labels and colours for the next image of this kind."),
            self._save_layout,
        )
        self.delete_layout_button = self._button(tr("Delete Layout"), tr("Delete the layout that is chosen."), self._delete_layout)
        top = flow_row(
            self.open_button, self.paste_button, labelled(tr("Layout", "of an image"), self.layout_combo),
            self.save_layout_button, self.delete_layout_button, spacing=8,
        )

        self.canvas = ImageCanvas()
        self.canvas.set_hint(tr("Open an image, paste one, or drop it here."))
        self.canvas.setAccessibleName(tr("Image"))
        self.canvas.boxEdited.connect(self._box_edited)
        self.canvas.boxDrawn.connect(self._box_drawn)
        self.canvas.pointPicked.connect(self._point_picked)
        self.canvas.cancelled.connect(self._end_mode)
        self.hint_label = WrappedLabel()
        self.result_label = WrappedLabel()
        self.warning_label = WrappedLabel()
        self.preview = MplCanvas(self, width=8, height=3)
        self._draw_preview()

        self.left_splitter = QSplitter(Qt.Orientation.Vertical)
        self.left_splitter.setChildrenCollapsible(False)
        self.left_splitter.addWidget(self.canvas)
        self.left_splitter.addWidget(self.preview)
        self.left_splitter.setStretchFactor(0, 3)
        self.left_splitter.setStretchFactor(1, 2)
        self.left_splitter.setSizes([600, 400])
        self.canvas.setMinimumHeight(140)
        self.preview.setMinimumHeight(120)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(4)
        left_layout.addWidget(self.left_splitter, 1)
        left_layout.addWidget(self.hint_label)
        left_layout.addWidget(self.result_label)
        left_layout.addWidget(self.warning_label)

        content = QWidget()
        content.setObjectName("ImageImportSideContent")
        panel = QVBoxLayout(content)
        panel.setContentsMargins(8, 8, 8, 8)
        panel.setSpacing(8)
        for box in (self._area_box(), self._axes_box(), self._colour_box(), self._observation_box()):
            panel.addWidget(box)
        panel.addStretch(1)
        make_groups_collapsible(content, on_expand=self._sync)
        self.side_panel = QScrollArea()
        self.side_panel.setObjectName("ImageImportSidePanel")
        self.side_panel.setWidget(content)
        self.side_panel.setWidgetResizable(True)
        self.side_panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.side_panel.setMinimumWidth(350)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(left)
        self.splitter.addWidget(self.side_panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([max(400, self.width() - 390), 380])

        self.convert_button = self._button(
            tr("Convert and Open"), tr("Write the FITS file and open it in the main window."), self.convert_and_open
        )
        self.convert_button.setProperty("primary", True)
        self.close_button = self._button(tr("Close"), "", self.reject)
        self.need_label = WrappedLabel()
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(self.need_label, 1)
        bottom.addWidget(self.close_button)
        bottom.addWidget(self.convert_button)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        root.addWidget(top)
        root.addWidget(self.splitter, 1)
        root.addLayout(bottom)

    @staticmethod
    def _box(title: str, *widgets: QWidget) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        for widget in widgets:
            layout.addWidget(widget)
        return box

    def _area_box(self) -> QGroupBox:
        self.plot_combo = QComboBox()
        self.plot_combo.activated.connect(self._plot_chosen)
        self.plot_row = labelled(tr("Plot in the image"), self.plot_combo)
        self.band_combo = QComboBox()
        self.band_combo.activated.connect(self._band_chosen)
        self.band_row = labelled(tr("Frequency band"), self.band_combo)
        self.area_label = WrappedLabel()
        self.detect_button = self._button(tr("Detect Again"), tr("Look for the plot, ticks and colours again."), self.detect)
        self.draw_area_button = self._button(
            tr("Draw Area"), tr("Drag a box over the data, without axes and labels."),
            partial(self._begin, DRAW_AREA), checkable=True,
        )
        self.add_band_button = self._button(
            tr("Add Band"), tr("Join another frequency band that is drawn above or below this one."),
            self._add_band, checkable=True,
        )
        self.remove_band_button = self._button(tr("Remove Band"), tr("Remove the band that is chosen."), self._remove_band)
        self.exclude_button = self._button(
            tr("Exclude Area"), tr("Drag a box over a label or an inset. The data under it stay empty."),
            partial(self._begin, DRAW_EXCLUDED), checkable=True,
        )
        self.clear_excluded_button = self._button(tr("Clear Exclusions"), tr("Use the excluded areas again."), self._clear_excluded)
        return self._box(
            tr("1. Plot Area"), self.plot_row, self.band_row, self.area_label,
            flow_row(self.detect_button, self.draw_area_button, self.add_band_button, self.remove_band_button,
                     self.exclude_button, self.clear_excluded_button),
        )

    def _axes_box(self) -> QGroupBox:
        self.time_kind_combo = QComboBox()
        self.time_kind_combo.addItem(tr("Clock time (UT)"), True)
        self.time_kind_combo.addItem(tr("Seconds"), False)
        self.time_kind_combo.currentIndexChanged.connect(self._time_kind_changed)
        self.time_points = PointList("T", COLOURS[AXIS_TIME], "HH:MM:SS")
        self.time_points.changed.connect(self._changed)
        self.add_time_button = self._button(
            tr("Add Time Point"), tr("Click a labelled time tick in the image, then type its time."),
            partial(self._begin, AXIS_TIME), checkable=True,
        )
        self.frequency_unit_combo = QComboBox()
        for unit in FREQUENCY_UNITS:
            self.frequency_unit_combo.addItem(unit, unit)
        self.frequency_unit_combo.setCurrentText("MHz")
        self.frequency_unit_combo.currentIndexChanged.connect(self._frequency_unit_changed)
        self.scale_combo = QComboBox()
        self.scale_combo.addItem(tr("Linear"), im.SCALE_LINEAR)
        self.scale_combo.addItem(tr("Logarithmic"), im.SCALE_LOG)
        self.scale_combo.currentIndexChanged.connect(self._scale_changed)
        self.frequency_points = PointList("F", COLOURS[AXIS_FREQUENCY], "MHz")
        self.frequency_points.changed.connect(self._frequency_points_changed)
        self.add_frequency_button = self._button(
            tr("Add Frequency Point"), tr("Click a labelled frequency tick in the image, then type its frequency."),
            partial(self._begin, AXIS_FREQUENCY), checkable=True,
        )
        self.axes_label = WrappedLabel()
        return self._box(
            tr("2. Axes"),
            labelled(tr("Time labels"), self.time_kind_combo), self.time_points, self.add_time_button,
            flow_row(labelled(tr("Frequency labels"), self.frequency_unit_combo), self.scale_combo),
            self.frequency_points, self.add_frequency_button, self.axes_label,
        )

    def _colour_box(self) -> QGroupBox:
        self.colour_combo = QComboBox()
        self.colour_combo.activated.connect(self._colours_chosen)
        self.map_combo = QComboBox()
        keep_text(self.map_combo)
        self.map_combo.activated.connect(self._changed)
        self.map_row = labelled(tr("Colormap"), self.map_combo)
        self.draw_bar_button = self._button(
            tr("Draw Colour Bar"), tr("Drag a box over the colours of the bar, without its frame and labels."),
            partial(self._begin, DRAW_BAR), checkable=True,
        )
        self.bar_points = PointList("C", COLOURS[KIND_BAR], tr("optional"))
        self.bar_points.changed.connect(self._changed)
        self.add_bar_button = self._button(
            tr("Add Colour Bar Point"), tr("Click a labelled tick of the colour bar, then type its value."),
            partial(self._begin, BAR_POINT), checkable=True,
        )
        self.unit_edit = QLineEdit()
        self.unit_edit.setPlaceholderText("dB")
        self.unit_edit.textChanged.connect(self._changed)
        self.unit_row = labelled(tr("Unit"), self.unit_edit)
        self.bar_note = WrappedLabel(tr("Without two values the intensity is relative, from 0 to 255."))
        self.reverse_check = QCheckBox(tr("Turn the scale round"))
        self.reverse_check.setToolTip(tr("Use it when dark, or the other end of the colours, stands for a strong signal."))
        self.reverse_check.toggled.connect(self._changed)
        self.colour_label = WrappedLabel()
        return self._box(
            tr("3. Intensity"), labelled(tr("Read from"), self.colour_combo), self.map_row, self.draw_bar_button,
            self.bar_points, self.add_bar_button, self.unit_row, self.bar_note, self.reverse_check, self.colour_label,
        )

    def _observation_box(self) -> QGroupBox:
        self.station_edit = QLineEdit()
        self.station_edit.textChanged.connect(self._observation_changed)
        self.date_edit = QLineEdit()
        self.date_edit.setPlaceholderText(tr("YYYY-MM-DD"))
        self.date_edit.setToolTip(
            tr("Date of the first column. It may stay empty; the GOES, CME and other event tools then stay off.")
        )
        self.date_edit.textChanged.connect(self._observation_changed)
        self.name_edit = QLineEdit()
        self.name_edit.textEdited.connect(self._name_was_edited)
        self.folder_edit = QLineEdit()
        self.folder_button = self._button(tr("Change..."), tr("Choose the folder of the FITS file."), self._choose_folder)
        folder = QWidget()
        folder_layout = QHBoxLayout(folder)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(6)
        folder_layout.addWidget(self.folder_edit, 1)
        folder_layout.addWidget(self.folder_button)
        return self._box(
            tr("4. Observation"), labelled(tr("Station"), self.station_edit), labelled(tr("Date"), self.date_edit),
            labelled(tr("File name"), self.name_edit), labelled(tr("Folder"), folder),
        )

    def _apply_theme(self, _dark: bool = False) -> None:
        flag = getattr(self.theme, "is_dark", False)
        dark = bool(flag() if callable(flag) else flag)
        self.side_panel.setStyleSheet(card_panel_qss(dark, "ImageImportSidePanel", "ImageImportSideContent"))
        for label in (self.warning_label, self.need_label):
            label.setStyleSheet(f"color: {'#f5b942' if dark else '#9a5b00'};")

    # --- Opening a picture ----------------------------------------------------

    def _choose_image(self, _checked: bool = False) -> None:
        folder = os.path.dirname(self._image.path) if self._image is not None and self._image.path else ""
        path, _filter = QFileDialog.getOpenFileName(self, tr("Open Image"), folder, IMAGE_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        """Open a picture and look for its plot."""
        try:
            image = im.load_image(path)
        except (OSError, im.ImageSpectrumError) as exc:
            QMessageBox.warning(self, tr("Open Image"), backend_text(str(exc)))
            return False
        self._set_image(image, os.path.dirname(os.path.abspath(path)))
        return True

    def _paste_shortcut(self) -> None:
        focus = QApplication.focusWidget()
        # Ctrl+V in a text field pastes text there.
        if isinstance(focus, QLineEdit) and QGuiApplication.clipboard().image().isNull():
            focus.paste()
            return
        self.paste()

    def paste(self, _checked: bool = False) -> bool:
        """Open the picture on the clipboard, or a picture file that was copied."""
        clipboard = QGuiApplication.clipboard()
        # An empty clipboard has no MIME data at all on some systems.
        contents = clipboard.mimeData()
        for url in contents.urls() if contents is not None and contents.hasUrls() else ():
            if url.isLocalFile() and im.is_image_path(url.toLocalFile()):
                return self.open_path(url.toLocalFile())
        picture = clipboard.image()
        if picture.isNull():
            QMessageBox.information(self, tr("Paste"), tr("There is no image on the clipboard."))
            return False
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        picture.save(buffer, "PNG")
        try:
            image = im.load_image(bytes(buffer.data()), name="pasted.png")
        except im.ImageSpectrumError as exc:
            QMessageBox.warning(self, tr("Paste"), backend_text(str(exc)))
            return False
        self._set_image(image, self.folder_edit.text() or _documents())
        return True

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if self._dropped_path(event) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        path = self._dropped_path(event)
        if path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        self.open_path(path)

    @staticmethod
    def _dropped_path(event) -> str | None:
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        return paths[0] if len(paths) == 1 and im.is_image_path(paths[0]) else None

    def _set_image(self, image: im.SourceImage, folder: str) -> None:
        self._image = image
        self._background = im.background_colour(image.rgb)
        self._excluded = []
        self._name_edited = False
        hints = im.hints_from_name(image.name)
        self._filling = True
        self.canvas.set_image(image.rgb)
        self.station_edit.setText(hints.station)
        self.date_edit.setText(hints.observed_on.isoformat() if hints.observed_on else "")
        self.folder_edit.setText(folder)
        self._filling = False
        self.setWindowTitle(joined(" — ", (tr("Import from Image"), image.name)))
        self.detect()
        layout = self.layout_combo.currentData()
        if layout:
            self._apply_layout(load_layouts().get(layout))

    # --- Detection ------------------------------------------------------------

    def detect(self, _checked: bool = False) -> None:
        """Find the plot, its ticks and its colours, and start over with them."""
        if self._image is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rgb = self._image.rgb
            self._areas = im.find_plot_areas(rgb, background=self._background)
            self._bar = im.find_colour_bar(rgb, self._areas, background=self._background)
            self._bar_ticks = self._ticks_of_bar()
            self._use_area(self._areas[0] if self._areas else None)
        finally:
            QApplication.restoreOverrideCursor()

    def _ticks_of_bar(self) -> im.Ticks:
        if self._bar is None:
            return im.Ticks()
        return im.find_bar_ticks(self._image.rgb, self._bar, background=self._background)

    def _band_of(self, frame: im.Box, box: im.Box) -> _Band:
        ticks = im.find_ticks(self._image.rgb, frame, AXIS_FREQUENCY, background=self._background)
        return _Band(frame, box, ticks, _places(ticks, box, AXIS_FREQUENCY))

    def _use_area(self, area: im.PlotArea | None) -> None:
        """One plot area with everything that is found around it."""
        self._end_mode()
        self._current = 0
        self._guessed = False
        self._bands = [] if area is None else [self._band_of(area.frame, area.data)]
        self._find_time_ticks()
        times, values = self._time_places(), _ends(self._bar_ticks)
        guess = None
        if area is not None:
            guess = im.guess_quicklook(self._image, area, self._time_ticks, self._bar_ticks)
        unit = ""
        if guess is not None:
            times = [point._replace(text=im.format_clock(value)) for point, value in zip(times, guess.times)]
            if guess.bar is not None:
                values = [point._replace(text=f"{value:g}") for point, value in zip(values, guess.bar)]
                unit = "dB"
            self._guessed = True
        self._filling = True
        self.time_kind_combo.setCurrentIndex(0)
        self.time_points.set_points(times)
        self.bar_points.set_points(values)
        self.unit_edit.setText(unit)
        self._filling = False
        self._find_colours()
        self._show_band()
        self._changed()

    def _lowest(self) -> _Band:
        """Stacked bands share the time axis under the lowest one."""
        return max(self._bands, key=lambda band: band.frame.y1)

    def _find_time_ticks(self) -> None:
        self._time_ticks = im.Ticks()
        if self._bands:
            frame = self._lowest().frame
            self._time_ticks = im.find_ticks(self._image.rgb, frame, AXIS_TIME, background=self._background)

    def _time_places(self) -> list[AxisPlace]:
        return _places(self._time_ticks, self._lowest().box, AXIS_TIME) if self._bands else []

    def _renew_time_places(self) -> None:
        """Look for the time axis again; times that are typed keep their places."""
        self._find_time_ticks()
        if not any(point.text for point in self.time_points.points()):
            self.time_points.set_points(self._time_places())

    def _set_band_box(self, band: _Band, box: im.Box) -> None:
        """Move the data area, and with it the points that stand for its edges."""
        if band is self._lowest():
            times = self.time_points.points()
            moved = _moved(times, band.box, box, AXIS_TIME)
            if moved != times:
                self.time_points.set_points(moved)
        band.points = _moved(band.points, band.box, box, AXIS_FREQUENCY)
        band.box = box

    def _find_colours(self) -> None:
        """What the colours can be read from, and the likeliest choice."""
        self._palette, self._matches = None, []
        if self._bands:
            box = self._bands[0].box
            self._palette = im.palette_scale(self._image, box)
            self._matches = im.match_colormaps(self._image, box)
        kinds = [(tr("Colour bar"), im.COLOURS_BAR)]
        if self._palette is not None:
            kinds.append((tr("Palette of the image"), im.COLOURS_PALETTE))
        kinds += [(tr("Known colormap"), im.COLOURS_MAP), (tr("Brightness"), im.COLOURS_BRIGHTNESS)]
        if self._bar is not None:
            chosen = im.COLOURS_BAR
        elif self._palette is not None:
            chosen = im.COLOURS_PALETTE
        elif self._matches and self._matches[0].share >= 0.9:
            chosen = im.COLOURS_MAP
        else:
            chosen = im.COLOURS_BRIGHTNESS
        self._filling = True
        self.colour_combo.clear()
        for text, kind in kinds:
            self.colour_combo.addItem(text, kind)
        self.colour_combo.setCurrentIndex(self.colour_combo.findData(chosen))
        self.map_combo.clear()
        for match in self._matches:
            self.map_combo.addItem(f"{match.name} ({100.0 * match.share:.0f}%)", match.name)
        self.reverse_check.setChecked(False)
        self._filling = False

    # --- Areas ----------------------------------------------------------------

    def _plot_chosen(self, index: int) -> None:
        if 0 <= index < len(self._areas):
            self._use_area(self._areas[index])

    def _band_chosen(self, index: int) -> None:
        if 0 <= index < len(self._bands):
            self._current = index
            self._show_band()
            self._sync()

    def _show_band(self) -> None:
        """The frequency points of the chosen band."""
        band = self._bands[self._current] if self._bands else None
        self._filling = True
        self.frequency_points.set_points(band.points if band else [])
        self.scale_combo.setCurrentIndex(self.scale_combo.findData(band.scale if band else im.SCALE_LINEAR))
        self._filling = False

    def _begin(self, mode: str, checked: bool = True) -> None:
        """Start drawing a box or picking a point in the image."""
        if not checked or self._image is None:
            self._end_mode()
            return
        self._mode = mode
        self.canvas.set_mode(MODE_POINT if mode in (AXIS_TIME, AXIS_FREQUENCY, BAR_POINT) else MODE_DRAW)
        self._sync_mode()

    def _end_mode(self) -> None:
        self._mode = ""
        self.canvas.set_mode("")
        self._sync_mode()

    def _sync_mode(self) -> None:
        for mode, button in self._mode_buttons().items():
            button.setChecked(mode == self._mode)
        hints = {
            "": tr("Wheel: zoom. Drag: move the image, or an edge of a box. Double click: show all."),
            DRAW_AREA: tr("Drag a box over the data, without axes and labels."),
            DRAW_BAND: tr("Drag a box over the other frequency band."),
            DRAW_EXCLUDED: tr("Drag a box over the part that is not data."),
            DRAW_BAR: tr("Drag a box over the colours of the bar, without its frame and labels."),
            AXIS_TIME: tr("Click a time tick whose label you can read."),
            AXIS_FREQUENCY: tr("Click a frequency tick whose label you can read."),
            BAR_POINT: tr("Click a tick of the colour bar whose label you can read."),
        }
        self.hint_label.setText(hints[self._mode])

    def _mode_buttons(self) -> dict[str, QPushButton]:
        return {
            DRAW_AREA: self.draw_area_button,
            DRAW_BAND: self.add_band_button,
            DRAW_EXCLUDED: self.exclude_button,
            DRAW_BAR: self.draw_bar_button,
            AXIS_TIME: self.add_time_button,
            AXIS_FREQUENCY: self.add_frequency_button,
            BAR_POINT: self.add_bar_button,
        }

    def _box_edited(self, kind: str, index: int, box: im.Box) -> None:
        if kind == KIND_BAND and index < len(self._bands):
            self._set_band_box(self._bands[index], box)
            self._current = index
            self._show_band()
        elif kind == KIND_EXCLUDED and index < len(self._excluded):
            self._excluded[index] = box
        elif kind == KIND_BAR and self._bar is not None:
            self._bar = im.ColourBar(box, self._bar.vertical)
        self._changed()

    def _box_drawn(self, box: im.Box) -> None:
        mode = self._mode
        self._end_mode()
        if mode == DRAW_AREA:
            found = self._detected_at(box)
            frame = found.frame if found is not None else box
            if self._bands:
                band = self._bands[self._current]
                self._set_band_box(band, box)
                band.frame = frame
                band.ticks = im.find_ticks(self._image.rgb, frame, AXIS_FREQUENCY, background=self._background)
                if not any(point.text for point in band.points):
                    band.points = _places(band.ticks, box, AXIS_FREQUENCY)
                self._renew_time_places()
                self._show_band()
            else:
                self._use_area(im.PlotArea(frame, box))
        elif mode == DRAW_BAND:
            found = self._detected_at(box)
            self._append_band(found if found is not None else im.PlotArea(box, box))
        elif mode == DRAW_EXCLUDED:
            self._excluded.append(box)
        elif mode == DRAW_BAR:
            self._bar = im.ColourBar(box, box.height >= box.width)
            self._bar_ticks = self._ticks_of_bar()
            self.bar_points.set_points(_ends(self._bar_ticks))
            self.colour_combo.setCurrentIndex(self.colour_combo.findData(im.COLOURS_BAR))
        self._changed()
        if mode == DRAW_AREA:
            # The values at the axes come next, and nothing else says so.
            self._go_to_missing()

    def _detected_at(self, box: im.Box) -> im.PlotArea | None:
        """The detected plot that a hand-drawn box means."""
        for area in self._areas:
            width = min(box.x1, area.frame.x1) - max(box.x0, area.frame.x0)
            height = min(box.y1, area.frame.y1) - max(box.y0, area.frame.y0)
            if max(0, width) * max(0, height) >= 0.7 * max(box.area, area.frame.area):
                return area
        return None

    def _add_band(self, checked: bool = True) -> None:
        """Join the next detected plot of the same width, or let the user draw one."""
        if not checked or not self._bands:
            self._end_mode()
            return
        used = [band.frame for band in self._bands]
        first = used[0]
        for area in self._areas:
            same = abs(area.frame.x0 - first.x0) <= 8 and abs(area.frame.x1 - first.x1) <= 8
            if same and area.frame not in used:
                self._append_band(area)
                self._changed()
                self._sync_mode()
                return
        self._begin(DRAW_BAND)

    def _append_band(self, area: im.PlotArea) -> None:
        band = self._band_of(area.frame, area.data)
        band.scale = self._bands[0].scale if self._bands else im.SCALE_LINEAR
        self._bands.append(band)
        self._current = len(self._bands) - 1
        self._renew_time_places()
        self._show_band()

    def _remove_band(self, _checked: bool = False) -> None:
        if len(self._bands) > 1:
            self._bands.pop(self._current)
            self._current = max(0, self._current - 1)
            self._renew_time_places()
            self._show_band()
            self._changed()

    def _clear_excluded(self, _checked: bool = False) -> None:
        self._excluded = []
        self._changed()

    # --- Points ---------------------------------------------------------------

    def _point_picked(self, x: float, y: float) -> None:
        mode = self._mode
        reach = 8.0 / max(0.05, self.canvas.transform().m11())
        if mode == AXIS_TIME:
            pixel, points = _nearest_tick(self._time_ticks, x, reach), self.time_points
        elif mode == AXIS_FREQUENCY and self._bands:
            pixel, points = _nearest_tick(self._bands[self._current].ticks, y, reach), self.frequency_points
        elif mode == BAR_POINT and self._bar is not None:
            pixel, points = _nearest_tick(self._bar_ticks, y if self._bar.vertical else x, reach), self.bar_points
        else:
            self._end_mode()
            return
        self._end_mode()
        points.add_point(pixel)

    def _frequency_points_changed(self) -> None:
        if self._bands and not self._filling:
            self._bands[self._current].points = self.frequency_points.points()
        self._changed()

    def _scale_changed(self, _index: int = 0) -> None:
        if self._bands and not self._filling:
            self._bands[self._current].scale = self.scale_combo.currentData()
        self._changed()

    def _time_kind_changed(self, _index: int = 0) -> None:
        self.time_points.set_placeholder("HH:MM:SS" if self.time_kind_combo.currentData() else "s")
        self._changed()

    def _frequency_unit_changed(self, _index: int = 0) -> None:
        self.frequency_points.set_placeholder(self.frequency_unit_combo.currentData())
        self._changed()

    def _colours_chosen(self, _index: int = 0) -> None:
        self._changed()

    def _time_axis_points(self) -> tuple[im.AxisPoint, ...]:
        clock = bool(self.time_kind_combo.currentData())
        points = []
        for pixel, text, _edge in self.time_points.points():
            if text:
                points.append(im.AxisPoint(pixel, im.parse_clock(text) if clock else _number(text)))
        if len(points) < 2:
            raise _Waiting(tr("Type the times of two time points."))
        return tuple(im.unwrap_times(points) if clock else points)

    def _frequency_axis_points(self, band: _Band) -> tuple[im.AxisPoint, ...]:
        factor = FREQUENCY_UNITS[self.frequency_unit_combo.currentData()]
        points = [im.AxisPoint(pixel, _number(text) * factor) for pixel, text, _edge in band.points if text]
        if len(points) < 2:
            if len(self._bands) > 1:
                raise _Waiting(
                    tr("Type the frequencies of two points for band {number}.").format(number=self._bands.index(band) + 1)
                )
            raise _Waiting(tr("Type the frequencies of two frequency points."))
        return tuple(points)

    # --- Settings -------------------------------------------------------------

    def _colour_scale(self) -> im.ColourScale:
        kind = self.colour_combo.currentData()
        reverse = self.reverse_check.isChecked()
        if kind == im.COLOURS_PALETTE and self._palette is not None:
            return im.replace(self._palette, reverse=reverse)
        if kind == im.COLOURS_MAP:
            name = str(self.map_combo.currentData() or im.known_colormaps()[0])
            return im.ColourScale(kind, name, im.colormap_colours(name), reverse=reverse)
        if kind == im.COLOURS_BRIGHTNESS:
            return im.ColourScale(kind, "Brightness", reverse=reverse)
        if self._bar is None:
            raise _Waiting(tr("Draw a box over the colour bar, or read the intensity from something else."))
        points = [im.AxisPoint(pixel, _number(text)) for pixel, text, _edge in self.bar_points.points() if text]
        low = high = None
        if len(points) >= 2:
            low, high = im.bar_end_values(self._bar, points)
        return im.colour_bar_scale(
            self._image, self._bar, low=low, high=high, unit=self.unit_edit.text().strip(), reverse=reverse
        )

    def _observed_on(self) -> date | None:
        text = self.date_edit.text().strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise _Waiting(tr("Give the date as YYYY-MM-DD, or leave it empty.")) from None

    def import_settings(self) -> im.ImageImportSettings:
        """The settings as they stand; raises with everything that is missing or wrong."""
        if self._image is None:
            raise _Waiting(tr("Open an image first."))
        if not self._bands:
            raise _Waiting(tr("No plot was found. Press Draw Area and drag a box over the data."), _AREA)
        texts, places = [], []

        def part(place, make):
            try:
                return make()
            except (_Waiting, im.ImageSpectrumError) as exc:
                text = _message(exc)
                if text not in texts:
                    texts.append(text)
                places.append(place)

        def axis(points, scale=im.SCALE_LINEAR):
            im.fit_axis(points, scale)
            return points

        times = part((AXIS_TIME, 0), lambda: axis(self._time_axis_points()))
        bands = tuple(
            im.FrequencyBand(
                band.box, part((AXIS_FREQUENCY, index), lambda: axis(self._frequency_axis_points(band), band.scale)), band.scale
            )
            for index, band in enumerate(self._bands)
        )
        colours = part((_COLOURS, 0), self._colour_scale)
        observed_on = part((_DATE, 0), self._observed_on)
        if places:
            raise _Waiting(joined(" ", texts), *places[0])
        return im.ImageImportSettings(
            bands=bands,
            time_points=times,
            colours=colours,
            excluded=tuple(self._excluded),
            clock_times=bool(self.time_kind_combo.currentData()),
            station=self.station_edit.text().strip(),
            focus_code=im.hints_from_name(self._image.name).focus_code,
            observed_on=observed_on,
        )

    def _go_to_missing(self) -> None:
        """Put the cursor where the next thing has to be typed or drawn."""
        try:
            self.import_settings()
            return
        except _Waiting as exc:
            place, band = exc.place, exc.band
        if place == AXIS_FREQUENCY and band != self._current:
            self._band_chosen(band)
        target = {
            _AREA: self.draw_area_button,
            AXIS_TIME: self.time_points.open_field() or self.add_time_button,
            AXIS_FREQUENCY: self.frequency_points.open_field() or self.add_frequency_button,
            _COLOURS: self.draw_bar_button,
            _DATE: self.date_edit,
        }.get(place)
        if target is not None:
            set_group_expanded(target, True)
            target.setFocus(Qt.FocusReason.OtherFocusReason)
            self._show_field.start()

    def _show_focused_field(self) -> None:
        # Later, when new rows and an opened section have their places.
        field_ = self.focusWidget()
        if field_ is not None and self.side_panel.widget().isAncestorOf(field_):
            self.side_panel.ensureWidgetVisible(field_)

    # --- Showing the state ----------------------------------------------------

    def _changed(self, *_args) -> None:
        """Something that the result depends on was changed."""
        if self._filling:
            return
        self._sync()
        self._delay.start()

    def _observation_changed(self, _text: str = "") -> None:
        # The pixels stay the same; only the header and the name change.
        if not self._filling:
            self._changed()

    def _sync(self, *_args) -> None:
        """Show what fits the present state. Also called when a section is opened."""
        there = self._image is not None
        kind = self.colour_combo.currentData()
        bar = kind == im.COLOURS_BAR
        self.plot_row.setVisible(len(self._areas) > 1)
        self.band_row.setVisible(len(self._bands) > 1)
        self.remove_band_button.setVisible(len(self._bands) > 1)
        self.clear_excluded_button.setVisible(bool(self._excluded))
        self.map_row.setVisible(kind == im.COLOURS_MAP)
        for widget in (self.draw_bar_button, self.bar_points, self.unit_row):
            widget.setVisible(there and bar)
        self.add_bar_button.setVisible(there and bar and self._bar is not None)
        values = sum(1 for point in self.bar_points.points() if point.text)
        self.bar_note.setVisible(there and bar and values < 2)
        self.reverse_check.setVisible(there and not (bar and values >= 2))
        for widget in (
            self.detect_button, self.draw_area_button, self.exclude_button, self.add_time_button,
            self.colour_combo, self.save_layout_button,
        ):
            widget.setEnabled(there)
        for widget in (self.add_band_button, self.add_frequency_button):
            widget.setEnabled(there and bool(self._bands))
        self.save_layout_button.setEnabled(bool(self._bands))
        self.delete_layout_button.setEnabled(bool(self.layout_combo.currentData()))

        self._fill_numbers(self.plot_combo, len(self._areas), tr("Plot {number}"), self._area_in_use())
        self._fill_numbers(self.band_combo, len(self._bands), tr("Band {number}"), self._current)
        if self._bands:
            box = self._bands[self._current].box
            self.area_label.setText(tr("Data area: {width} × {height} pixels").format(width=box.width, height=box.height))
        else:
            self.area_label.setText(tr("No plot area yet.") if there else "")
        self._show_axes()
        self._show_overlay()
        self._show_result()
        self._sync_mode()

    @staticmethod
    def _fill_numbers(combo: QComboBox, count: int, template: str, current: int) -> None:
        if combo.count() != count:
            combo.clear()
            for number in range(count):
                combo.addItem(template.format(number=number + 1), number)
        combo.setCurrentIndex(current)

    def _area_in_use(self) -> int:
        for index, area in enumerate(self._areas):
            if self._bands and area.frame == self._bands[0].frame:
                return index
        return -1

    def _fits(self) -> tuple[im.AxisFit | None, im.AxisFit | None]:
        """The time axis and the frequency axis of the chosen band, as far as they are typed."""
        time_fit = frequency_fit = None
        try:
            time_fit = im.fit_axis(self._time_axis_points())
        except (_Waiting, im.ImageSpectrumError):
            pass
        if self._bands:
            band = self._bands[self._current]
            try:
                frequency_fit = im.fit_axis(self._frequency_axis_points(band), band.scale)
            except (_Waiting, im.ImageSpectrumError):
                pass
        return time_fit, frequency_fit

    def _passes_midnight(self, time_fit: im.AxisFit) -> bool:
        if not self._bands or not self.time_kind_combo.currentData():
            return False
        box = self._bands[0].box
        days = np.floor(time_fit.values(np.array([box.x0, box.x1 - 1.0])) / 86400.0)
        return bool(days[0] != days[1])

    def _show_axes(self) -> None:
        lines = []
        time_fit, frequency_fit = self._fits()
        if self._guessed:
            lines.append(tr("Times filled in from the file name. Compare them with the image."))
        if time_fit is not None and self._passes_midnight(time_fit):
            lines.append(tr("The image passes midnight. The date is that of its left edge."))
        if time_fit is not None and time_fit.count >= 3:
            lines.append(tr("Time points: largest error {error} px.").format(error=f"{time_fit.error_px:.1f}"))
        if frequency_fit is not None and frequency_fit.count >= 3:
            lines.append(tr("Frequency points: largest error {error} px.").format(error=f"{frequency_fit.error_px:.1f}"))
        if self._bands:
            band = self._bands[self._current]
            try:
                better = im.better_scale(self._frequency_axis_points(band))
            except (_Waiting, im.ImageSpectrumError):
                better = None
            if better is not None and better != band.scale:
                lines.append(
                    tr("The frequency points fit a logarithmic axis better.") if better == im.SCALE_LOG
                    else tr("The frequency points fit a linear axis better.")
                )
        self.axes_label.setText(joined("\n", lines))
        self.axes_label.setVisible(bool(lines))

    def _show_overlay(self) -> None:
        """Boxes and ticks on the image. Every tick shows the value the axis gives it."""
        regions, markers = [], []
        time_fit, frequency_fit = self._fits()
        for index, band in enumerate(self._bands):
            label = str(index + 1) if len(self._bands) > 1 else ""
            regions.append(Region(KIND_BAND, index, band.box, label, index == self._current))
        regions += [Region(KIND_EXCLUDED, index, box, "", False) for index, box in enumerate(self._excluded)]
        if self._bands:
            lowest = max(self._bands, key=lambda band: band.frame.y1).frame
            named = self.time_points.points()
            clock = bool(self.time_kind_combo.currentData())
            width = 0.0 if time_fit is None else abs(float(time_fit.values(1.0)) - float(time_fit.values(0.0)))

            def time_text(pixel: float) -> str:
                if time_fit is None:
                    return ""
                value = float(time_fit.values(pixel))
                return _clock_text(value, 5.0 * width) if clock else _short(value, 4)

            markers += _markers(AXIS_TIME, "T", self._time_ticks, named, lowest, time_text)
            band = self._bands[self._current]
            factor = FREQUENCY_UNITS[self.frequency_unit_combo.currentData()]

            def frequency_text(pixel: float) -> str:
                return "" if frequency_fit is None else _short(float(frequency_fit.values(pixel)) / factor, 4)

            markers += _markers(AXIS_FREQUENCY, "F", band.ticks, band.points, band.frame, frequency_text)
        if self._bar is not None and self.colour_combo.currentData() == im.COLOURS_BAR:
            regions.append(Region(KIND_BAR, 0, self._bar.box, "", False))
            markers += _markers(
                AXIS_BAR, "C", im.Ticks(), self.bar_points.points(), self._bar.box, lambda _pixel: "",
                vertical_bar=self._bar.vertical,
            )
        self.canvas.set_overlay(regions, markers)

    # --- Preview --------------------------------------------------------------

    def _start_preview(self) -> None:
        if self._thread is not None:
            self._again = True
            return
        try:
            settings = self.import_settings()
        except (_Waiting, im.ImageSpectrumError) as exc:
            self._set_result(None, _message(exc))
            return
        if self._spectrum is not None and self._spectrum.settings == settings and not self._problem:
            return
        self._thread = _Conversion(self._image, settings, self)
        self._thread.finished.connect(self._preview_finished)
        self._thread.start()

    def _preview_finished(self) -> None:
        thread = self._thread
        if thread is None:
            return
        # Joined first: "finished" is sent while the thread is still ending.
        thread.wait()
        self._thread = None
        spectrum, error = thread.spectrum, thread.error
        thread.deleteLater()
        if self._again:
            self._again = False
            self._start_preview()
            return
        self._set_result(spectrum, backend_text(error) if error else "")

    def _set_result(self, spectrum: im.ImageSpectrum | None, problem: str) -> None:
        self._spectrum, self._problem = spectrum, problem
        self._draw_preview()
        self._show_result()

    def spectrum(self) -> im.ImageSpectrum | None:
        """The last result, or None while something is missing."""
        return self._spectrum

    def _draw_preview(self) -> None:
        figure = self.preview.figure
        figure.clf()
        axes = self.preview.ax = figure.add_subplot(111)
        style_axes(axes)
        spectrum = self._spectrum
        if spectrum is None:
            axes.set_axis_off()
            hint = self._problem or tr("The rebuilt spectrum appears here.")
            axes.text(0.5, 0.5, hint, ha="center", va="center", wrap=True, transform=axes.transAxes, gid=HINT)
            self.preview.draw_idle()
            return
        columns = max(1, spectrum.data.shape[1] // 1400)
        start = spectrum.start_seconds or 0.0
        half_time = 0.5 * spectrum.quality.seconds_per_column
        half_row = 0.5 * spectrum.quality.mhz_per_row
        low, high = float(spectrum.freqs[-1]) - half_row, float(spectrum.freqs[0]) + half_row
        # Drawn like the image, so that the two can be compared line by line.
        logarithmic = low > 0.0 and all(band.scale == im.SCALE_LOG for band in spectrum.settings.bands)
        count = min(700, spectrum.data.shape[0])
        edges = np.geomspace(high, low, count + 1) if logarithmic else np.linspace(high, low, count + 1)
        rows = np.abs(spectrum.freqs[:, None] - 0.5 * (edges[:-1] + edges[1:])).argmin(axis=0)
        times = start - half_time + np.arange(0, spectrum.data.shape[1] + columns, columns) * (2.0 * half_time)
        shown = np.ma.masked_invalid(spectrum.data[rows][:, ::columns])
        times = np.minimum(times[: shown.shape[1] + 1], start + float(spectrum.time[-1]) + half_time)
        axes.pcolormesh(times, edges, shown, cmap="inferno", rasterized=True)
        if logarithmic:
            axes.set_yscale("log")
            axes.yaxis.set_major_locator(LogLocator(subs=(1.0, 2.0, 5.0)))
            axes.yaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:g}"))
            axes.yaxis.set_minor_formatter(NullFormatter())
        axes.set_facecolor("#8a8f98")
        axes.set_xlabel("Time (s)")
        axes.xaxis.set_major_locator(MaxNLocator(7))
        if spectrum.start_seconds is not None:
            step = _clock_step(times[-1] - times[0])
            axes.xaxis.set_major_locator(MultipleLocator(step))
            axes.xaxis.set_major_formatter(FuncFormatter(lambda value, _position: _clock_text(value, step)))
            axes.set_xlabel("Time (UT)")
        axes.set_ylabel("Frequency (MHz)")
        axes.set_title("Result: bright is strong")
        try:
            figure.tight_layout()
        except Exception:
            pass  # a very small canvas has no room for the labels
        self.preview.draw_idle()

    def _show_result(self) -> None:
        spectrum = self._spectrum if not self._problem else None
        # Always active with an image: pressed too early, it leads to what is missing.
        self.convert_button.setEnabled(self._image is not None)
        self.need_label.setText(self._problem if self._image is not None else "")
        lines: list[str] = []
        warnings: list[str] = []
        self.colour_label.setText("")
        if spectrum is None:
            # What is missing stands in the empty preview.
            self.result_label.setText("")
            self.result_label.setVisible(False)
            self.warning_label.setText("")
            self.warning_label.setVisible(False)
            self.colour_label.setVisible(False)
            return
        quality = spectrum.quality
        lines.append(
            tr("One image column is {seconds} s, one row {mhz} MHz.").format(
                seconds=f"{quality.seconds_per_column:.3g}", mhz=f"{quality.mhz_per_row:.3g}"
            )
        )
        lines.append(tr("Intensity unit: {unit}.").format(unit=spectrum.unit))
        if quality.filled >= 0.005 or quality.empty >= 0.005:
            lines.append(
                tr("Covered by lines or text: {filled}% filled from their neighbours, {empty}% left empty.").format(
                    filled=_short(quality.filled, 2), empty=_short(quality.empty, 2)
                )
            )
        if quality.at_top >= _CLIPPED_WARNING:
            warnings.append(
                tr("{share}% of the image is at the top of its colour scale. The true peak is unknown there, and shock "
                   "speeds of a lane that runs through it can be 10% off or more.").format(share=f"{quality.at_top:.1f}")
            )
        warnings.append(tr("Drift rates of fast Type III bursts from an image are only approximate."))
        if quality.finer_step_mhz is not None:
            warnings.append(
                tr("At low frequencies the image is finer than the result ({fine} instead of {coarse} MHz). Import the "
                   "low frequencies on their own to keep this detail.").format(
                    fine=f"{quality.finer_step_mhz:.2g}", coarse=f"{quality.mhz_per_row:.2g}"
                )
            )
        notes = []
        if quality.colour_distance > _DISTANCE_WARNING:
            notes.append(tr("Many colours of the image are not on this scale. Try another one."))
        else:
            notes.append(tr("The colours of the image match this scale."))
        if quality.ambiguous > _AMBIGUOUS_WARNING:
            notes.append(
                tr("{share}% of the image has a colour that this scale uses twice.").format(share=f"{quality.ambiguous:.0f}")
            )
        if not spectrum.settings.colours.calibrated and im.strong_end_is_first(spectrum.data / im.RELATIVE_MAXIMUM):
            notes.append(tr("Most of the image counts as strong. Check whether the scale must be turned round."))
        self.colour_label.setText(joined("\n", notes))
        self.colour_label.setVisible(True)
        self.result_label.setText(joined(" ", lines))
        self.result_label.setVisible(True)
        self.warning_label.setText(joined("\n", warnings))
        self.warning_label.setVisible(bool(warnings))
        if not self._name_edited:
            self.name_edit.setText(im.suggested_fit_name(spectrum.settings, spectrum.start_seconds, spectrum.source_name))

    def language_changed(self) -> None:
        self._sync()

    # --- Layouts --------------------------------------------------------------

    def _refresh_layouts(self, chosen: str = "") -> None:
        self.layout_combo.clear()
        self.layout_combo.addItem(tr("None", "layout"), "")
        for name in sorted(load_layouts(), key=str.casefold):
            self.layout_combo.addItem(name, name)
        self.layout_combo.setCurrentIndex(max(0, self.layout_combo.findData(chosen)))

    def _layout_chosen(self, _index: int = 0) -> None:
        name = self.layout_combo.currentData()
        if name and self._image is not None:
            self._apply_layout(load_layouts().get(name))
        elif self._image is not None:
            self.detect()
        self._sync()

    def _ask_layout_name(self) -> str:
        suggestion = self.layout_combo.currentData() or self.station_edit.text().strip()
        name, accepted = QInputDialog.getText(
            self, tr("Save Layout"), tr("Name of the layout"), QLineEdit.EchoMode.Normal, str(suggestion or "")
        )
        return name.strip() if accepted else ""

    def _save_layout(self, _checked: bool = False) -> None:
        name = self._ask_layout_name()
        if not name:
            return
        save_layout(name, self.layout_state())
        self._refresh_layouts(name)
        self._sync()

    def _delete_layout(self, _checked: bool = False) -> None:
        name = self.layout_combo.currentData()
        if name:
            delete_layout(name)
            self._refresh_layouts()
            self._sync()

    def layout_state(self) -> dict:
        """What the next picture of this kind shares with this one."""
        width, height = float(self._image.width), float(self._image.height)

        def place(box: im.Box) -> list[float]:
            return [box.x0 / width, box.y0 / height, box.x1 / width, box.y1 / height]

        along = height if self._bar is None or self._bar.vertical else width
        return {
            "bands": [
                {
                    "frame": place(band.frame),
                    "box": place(band.box),
                    "scale": band.scale,
                    "points": [[(pixel + 0.5) / height, text, edge] for pixel, text, edge in band.points],
                }
                for band in self._bands
            ],
            "times": [(point.pixel + 0.5) / width for point in self.time_points.points()],
            "time_edges": [point.edge for point in self.time_points.points()],
            "clock": bool(self.time_kind_combo.currentData()),
            "frequency_unit": self.frequency_unit_combo.currentData(),
            "excluded": [place(box) for box in self._excluded],
            "colours": self.colour_combo.currentData(),
            "colormap": self.map_combo.currentData(),
            "reverse": self.reverse_check.isChecked(),
            "bar": None if self._bar is None else {
                "box": place(self._bar.box),
                "vertical": self._bar.vertical,
                "points": [[(point.pixel + 0.5) / along, point.text] for point in self.bar_points.points()],
            },
            "unit": self.unit_edit.text().strip(),
            "station": self.station_edit.text().strip(),
        }

    def _apply_layout(self, layout: dict | None) -> bool:
        """Fill in a saved layout; what it cannot supply stays as it was detected."""
        if not layout or self._image is None:
            return False
        width, height = self._image.width, self._image.height

        def box(values) -> im.Box:
            x0, y0, x1, y1 = (float(value) for value in values)
            return im.Box.from_list((x0 * width, y0 * height, x1 * width, y1 * height)).clipped(width, height)

        try:
            bands = []
            for raw in layout["bands"]:
                frame = box(raw["frame"])
                ticks = im.find_ticks(self._image.rgb, frame, AXIS_FREQUENCY, background=self._background)
                # Layouts saved before places could stand for an edge have no third entry.
                points = [
                    AxisPlace(float(where) * height - 0.5, str(text), str(edge[0]) if edge else "")
                    for where, text, *edge in raw["points"]
                ]
                scale = im.SCALE_LOG if raw.get("scale") == im.SCALE_LOG else im.SCALE_LINEAR
                area = box(raw["box"])
                bands.append(_Band(frame, area, ticks, _moved(points, area, area, AXIS_FREQUENCY), scale))
            edges = layout.get("time_edges") or [""] * len(layout["times"])
            times = [AxisPlace(float(where) * width - 0.5, "", str(edge)) for where, edge in zip(layout["times"], edges)]
            excluded = [box(values) for values in layout.get("excluded") or ()]
            bar, bar_points = None, []
            if layout.get("bar"):
                raw = layout["bar"]
                bar = im.ColourBar(box(raw["box"]), bool(raw["vertical"]))
                along = height if bar.vertical else width
                bar_points = [(float(where) * along - 0.5, str(text)) for where, text in raw["points"]]
        except (KeyError, TypeError, ValueError):
            QMessageBox.warning(self, tr("Layout", "of an image"), tr("This layout could not be read."))
            return False
        if not bands:
            return False

        # Times that were filled in from the file name stay when the ticks are the same.
        typed = self.time_points.points()
        same = len(typed) == len(times) and all(abs(a.pixel - b.pixel) <= 2.0 for a, b in zip(typed, times))
        self._bands, self._current, self._excluded = bands, 0, excluded
        times = _moved(times, self._lowest().box, self._lowest().box, AXIS_TIME)
        self._bar = bar
        self._bar_ticks = self._ticks_of_bar()
        self._find_time_ticks()
        self._find_colours()
        self._filling = True
        if not same:
            self.time_points.set_points(times)
            self._guessed = False
        self.time_kind_combo.setCurrentIndex(0 if layout.get("clock", True) else 1)
        self.frequency_unit_combo.setCurrentIndex(max(0, self.frequency_unit_combo.findData(layout.get("frequency_unit"))))
        self.bar_points.set_points(bar_points)
        self.unit_edit.setText(str(layout.get("unit") or ""))
        for combo, value in ((self.colour_combo, layout.get("colours")), (self.map_combo, layout.get("colormap"))):
            index = combo.findData(value)
            if index >= 0:
                combo.setCurrentIndex(index)
        self.reverse_check.setChecked(bool(layout.get("reverse")))
        if not self.station_edit.text().strip():
            self.station_edit.setText(str(layout.get("station") or ""))
        self._filling = False
        self._show_band()
        self._changed()
        return True

    # --- Writing the file -----------------------------------------------------

    def _name_was_edited(self, text: str) -> None:
        self._name_edited = bool(text.strip())

    def _choose_folder(self, _checked: bool = False) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Folder of the FITS file"), self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder)

    def output_path(self) -> str:
        name = self.name_edit.text().strip()
        # A slash would make a folder, and Windows refuses the other signs.
        if not Path(name).is_absolute():
            name = re.sub(r'[<>:"/\\|?*]', "_", name)
        if name and not name.lower().endswith((".fit", ".fits", ".fit.gz", ".fits.gz")):
            name += ".fit"
        return os.path.join(self.folder_edit.text().strip() or _documents(), name)

    def convert_now(self) -> im.ImageSpectrum | None:
        """Convert with the present settings and show the result, without the delay."""
        self._delay.stop()
        try:
            settings = self.import_settings()
            if self._spectrum is None or self._problem or self._spectrum.settings != settings:
                self._set_result(im.convert_image(self._image, settings), "")
        except Exception as exc:  # shown in the window, as in the preview
            self._set_result(None, _message(exc))
        return self._spectrum

    def convert_and_open(self, _checked: bool = False) -> bool:
        """Write the FITS file and hand it to the main window."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            spectrum = self.convert_now()
        finally:
            QApplication.restoreOverrideCursor()
        if spectrum is None:
            self._go_to_missing()
            return False
        path = self.output_path()
        if os.path.basename(path) != os.path.basename(path).strip(". ") or not os.path.basename(path):
            QMessageBox.warning(self, tr("Convert and Open"), tr("Give the FITS file a name."))
            return False
        if os.path.exists(path):
            answer = QMessageBox.question(
                self, tr("Convert and Open"), tr("{name} already exists. Replace it?").format(name=os.path.basename(path))
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        try:
            im.write_image_spectrum(spectrum, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(
                self, tr("Convert and Open"), tr("Could not write the FITS file:\n{error}").format(error=exc)
            )
            return False
        self.accept()
        self.fileReady.emit(path)
        return True

    # --- Closing --------------------------------------------------------------

    def _stop_preview(self) -> None:
        self._delay.stop()
        self._show_field.stop()
        self._again = False
        if self._thread is not None:
            thread, self._thread = self._thread, None
            thread.wait()
            thread.deleteLater()

    def done(self, code: int) -> None:
        self._stop_preview()
        super().done(code)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        # Qt calls done() only for a window that is on screen.
        self._stop_preview()
        super().closeEvent(event)


class _Waiting(Exception):
    """Something still has to be typed or drawn; the text says what, and ``place`` where."""

    def __init__(self, text: str, place: str = "", band: int = 0):
        super().__init__(text)
        self.text, self.place, self.band = text, place, band

    def __str__(self) -> str:
        return self.text


def _message(exc: Exception) -> str:
    return str(exc) if isinstance(exc, _Waiting) else backend_text(str(exc) or type(exc).__name__)


def _documents() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or os.path.expanduser("~")


def _number(text: str) -> float:
    try:
        value = float(text.replace("−", "-").replace(",", "."))
    except ValueError:
        raise _Waiting(tr("“{text}” is not a number.").format(text=text)) from None
    if not np.isfinite(value):
        raise _Waiting(tr("“{text}” is not a number.").format(text=text))
    return value


def _short(value: float, digits: int) -> str:
    """A few digits, but never as a power of ten: 13825 and not 1.382e+04."""
    text = f"{value:.{digits}g}"
    return f"{value:.0f}" if "e+" in text else text


def _ends(ticks: im.Ticks) -> list[AxisPlace]:
    """The first and the last major tick, whose labels the user types."""
    return [AxisPlace(ticks.major[0]), AxisPlace(ticks.major[-1])] if len(ticks.major) >= 2 else []


def _edges(box: im.Box, axis: str) -> dict[str, float]:
    """Where the data begin and end along an axis. Pixel numbers mean the middle of a pixel."""
    if axis == AXIS_TIME:
        return {"left": box.x0 - 0.5, "right": box.x1 - 0.5}
    return {"top": box.y0 - 0.5, "bottom": box.y1 - 0.5}


def _edge_name(edge: str) -> str:
    return {
        "left": tr("Left edge"), "right": tr("Right edge"), "top": tr("Top edge"), "bottom": tr("Bottom edge"),
    }.get(edge, "")


def _places(ticks: im.Ticks, box: im.Box, axis: str) -> list[AxisPlace]:
    """Two places to type values for: ticks, or the edges of the data where no ticks were found."""
    return _ends(ticks) or [AxisPlace(pixel, "", edge) for edge, pixel in _edges(box, axis).items()]


def _moved(points, old: im.Box, new: im.Box, axis: str) -> list[AxisPlace]:
    """The points after the data area changed: those at its edges stay at its edges."""
    before, after = _edges(old, axis), _edges(new, axis)
    return [
        point._replace(pixel=after[point.edge]) if point.edge in after and abs(point.pixel - before[point.edge]) < 1.0
        else point
        for point in points
    ]


def _nearest_tick(ticks: im.Ticks, pixel: float, reach: float) -> float:
    places = np.array(ticks.major + ticks.minor, dtype=float)
    if places.size:
        nearest = float(places[int(np.argmin(np.abs(places - pixel)))])
        if abs(nearest - pixel) <= reach:
            return nearest
    return float(pixel)


def _markers(axis, letter, ticks, points, box, value_text, *, vertical_bar: bool = True) -> list[Marker]:
    """Ticks with their values, and the numbered points in place of the ticks under them."""
    named = [point.pixel for point in points]
    out = [
        Marker(axis, pixel, box, value_text(pixel), "", vertical_bar)
        for pixel in ticks.major
        if not any(abs(pixel - other) < 3.0 for other in named)
    ]
    out += [Marker(axis, point.pixel, box, point.text, f"{letter}{index + 1}", vertical_bar) for index, point in enumerate(points)]
    return out


def _clock_step(span: float) -> float:
    """A round distance between clock ticks, so that five to seven fit into this many seconds."""
    steps = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600)
    return float(next((step for step in steps if span / step <= 7.0), 43200))


def _clock_text(value: float, step: float) -> str:
    """HH:MM where seconds would say more than the image shows, else HH:MM:SS."""
    return im.format_clock(60.0 * round(value / 60.0))[:5] if step >= 60.0 else im.format_clock(value)
