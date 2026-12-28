"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from copy import deepcopy
import html
import os
import sys
from typing import Any

from matplotlib import colormaps
import numpy as np
from PySide6.QtCore import Signal, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.backend.session.analysis_session import (
    TYPE_II_ANNOTATION_DEFAULTS,
    TYPE_II_EVENT_LIMIT,
    TYPE_II_PLOT_STYLE_ANNOTATION_FIELDS,
    TYPE_II_PLOT_STYLE_BOOLEAN_FIELDS,
    TYPE_II_PLOT_STYLE_COLOR_FIELDS,
    TYPE_II_PLOT_STYLE_DEFAULTS,
    TYPE_II_PLOT_STYLE_NUMERIC_FIELDS,
    TYPE_II_PLOT_STYLE_TEXT_FIELDS,
    TYPE_II_REPEAT_LIMIT,
    empty_type_ii_event,
    next_default_name,
    normalize_cmap_name,
    normalize_type_ii_density_band,
    normalize_type_ii_fit_mode,
    type_ii_event_inputs,
    type_ii_session_summary,
    unique_name,
)
from src.backend.session.type_ii_events import (
    CURRENT,
    EARLIER_METHOD,
    MIN_ATTEMPTS,
    NO_RESULTS,
    OUTDATED,
    SPEED_MODES,
    evaluate_event,
    has_results,
    matching_session,
    model_comparison,
    refresh_event,
    repeatability,
    results_state,
    source_session,
    speed_values,
    value_with_error,
)
from src.backend.common.figure_export import FIGURE_EXPORT_FILTERS, save_figure
from src.backend.radio.frequency_axis import axis_edges, finite_data_limits, frequency_edges, transparent_bad_cmap
from src.backend.radio.radio_figures import (
    BandTrace,
    BvrSeries,
    GraphText,
    SpectrumImage,
    TypeIIAnnotations,
    TypeIIEvent,
    power_law_label,
    type_ii_bvr_figure,
    type_ii_spectrum_figure,
)
from src.backend.radio.station_names import station_from_filename
from src.backend.radio.ridge_tracking import nearest_peak
from src.backend.radio.type_ii_band_splitting import fit_frequency, power_law
from src.ui.common.backend_texts import backend_sentences, backend_text
from src.ui.common.i18n import filled, joined, made_again, plural, tr
from src.ui.common.live_language import keep_text
from src.ui.radio.dialogs.session_header import ask_name
from src.ui.radio.image_notes import image_point_notes
from src.version import APP_NAME, APP_ORG
from src.backend.common.table_export import DATA_EXPORT_FILTERS, DATA_EXPORT_OPEN_FILTER, path_with_extension
from src.backend.radio.type_ii_export import date_from_filename, format_ut_clock, write_type_ii_export
from src.ui.widgets.accelerated_plot_widget import SpectrumImageItem, _mpl_cmap_to_lookup, _rgba_image_from_cmap, pg

if pg is not None:
    from src.ui.widgets.accelerated_plot_widget import _TimeAxisItem
else:  # pragma: no cover - the dialog refuses to open without PyQtGraph
    _TimeAxisItem = None
from src.ui.radio.dialogs.type_ii_export_dialog import TypeIIExportDialog
from src.ui.radio.dialogs.type_ii_graph_settings_dialog import TypeIIGraphSettingsDialog
from src.ui.radio.dialogs.type_ii_model_card import ModelComparisonPanel, speed_mode_text
from src.ui.radio.dialogs.type_ii_repeat_card import RepeatPicksPanel
from src.ui.common.font_utils import normalize_font_family
from src.ui.common.gui_shared import fit_window_to_screen, pick_export_path, resource_path
from src.ui.widgets.collapsible_sections import card_panel_qss, is_group_expanded, make_groups_collapsible, set_group_expanded
from src.ui.widgets.responsive import fit_plot_title, flow_row


#: Colormaps offered by the band-splitting window, as in the main window's list.
COLORMAP_CHOICES = (
    "viridis",
    "plasma",
    "inferno",
    "magma",
    "cividis",
    "turbo",
    "RdYlBu",
    "jet",
    "cubehelix",
    "bone_r",
    "gray",
    "hot",
)


#: The user's choice of automatic or manual fitting, kept between projects.
FIT_MODE_SETTING = "type_ii/fit_mode"


def _make_settings() -> QSettings:
    """Factory kept separate so tests can redirect the settings store."""
    return QSettings(APP_ORG, APP_NAME)


#: Undo steps kept per event.
UNDO_LIMIT = 100
#: A right click deletes the nearest picked point within this many screen pixels.
DELETE_RADIUS_PX = 12.0


if pg is not None:

    class _PickedPoints(pg.ScatterPlotItem):
        """A band's picked points; while ``movable`` a point can be dragged."""

        dragStarted = Signal()
        pointDragged = Signal(int, float, float)
        dragFinished = Signal()

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.movable = False
            self._drag_index: int | None = None
            self._drag_offset = None

        def mouseDragEvent(self, ev) -> None:
            if ev.button() != Qt.MouseButton.LeftButton:
                ev.ignore()
                return
            if ev.isStart():
                hits = self.pointsAt(ev.buttonDownPos()) if self.movable else []
                if len(hits) == 0:
                    self._drag_index = None
                    ev.ignore()
                    return
                self._drag_index = int(hits[0].index())
                self._drag_offset = hits[0].pos() - ev.buttonDownPos()
                self.dragStarted.emit()
            elif self._drag_index is None:
                ev.ignore()
                return
            ev.accept()
            pos = ev.pos() + self._drag_offset
            self.pointDragged.emit(self._drag_index, float(pos.x()), float(pos.y()))
            if ev.isFinish():
                self._drag_index = None
                self.dragFinished.emit()


class TypeIIBandSplittingDialog(QDialog):
    sessionChanged = Signal(dict)
    _ICON_SIZE = QSize(28, 28)
    _ICON_BUTTON_MIN_WIDTH = 58

    def __init__(
        self,
        spectrum_data,
        freqs,
        time_seconds,
        filename,
        *,
        parent=None,
        session=None,
        display_data=None,
        display_unit: str = "Digits",
        cmap=None,
        frequency_step_mhz=None,
        display_levels=None,
        ut_start_sec=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(tr("Type II Band-splitting"))
        fit_window_to_screen(self, 1280, 760, grow_fraction=0.7)

        self.display_data = np.asarray(display_data if display_data is not None else spectrum_data, dtype=float).copy()
        self.freqs = np.asarray(freqs, dtype=float).reshape(-1)
        self.time_seconds = np.asarray(time_seconds, dtype=float).reshape(-1)
        self.filename = os.path.splitext(os.path.basename(str(filename or "dynamic_spectrum")))[0]
        self.display_unit = str(display_unit or "Digits")
        self._image_picks = None
        self.cmap = cmap if cmap is not None else colormaps.get_cmap("viridis")
        self.frequency_step_mhz = frequency_step_mhz
        # The main window's noise clipping thresholds, in display units. They are
        # color-scale limits there, so the spectrum here needs them to look the
        # same as the noise-reduced plot it was opened from.
        self.display_levels = self._normalize_display_levels(display_levels)
        # UT of time zero (seconds of the day); None when the file has no UT start.
        self.ut_start_sec = self._normalize_ut_start(ut_start_sec)
        # "" follows the default (UT when known), else "ut" or "seconds".
        self._time_axis_mode = ""
        # The named sessions offered (their Analyzer results), the active event's
        # choice of session per band, and which band's session gives the shock speed.
        self._run_registry: dict[str, Any] = {
            "sessions": [],
            "analyzer_assignment": {"upper": None, "lower": None},
            "analyzer_source_band": "upper",
        }
        self._active_session_id = ""
        # Every band-splitting event. The active one's working state is held in
        # the fields below (points, fits, results) and stored back on a switch.
        self._events: list[dict[str, Any]] = []
        self._active_event_id = ""
        self._syncing_events = False
        self._save_scope = "all"
        # Faded lanes of the other events, lane names and interval lines on the spectrum.
        self._overlay_items: dict[tuple, tuple[Any, Any]] = {}
        # What the image shows, so it is drawn again only when that changes.
        self._data_version = 0
        self._image_key: tuple | None = None
        # The spectrum zoom: None with auto range, else {"xlim": [...], "ylim": [...]}.
        self._view_range: dict[str, list[float]] | None = None
        self._view_auto = True
        self._restore_view_pending = False
        self._session_context = dict(session or {})
        self._suppress_emit = False
        self._using_pyqtgraph = pg is not None
        self.theme = QApplication.instance().property("theme_manager") if QApplication.instance() else None
        if self.theme and hasattr(self.theme, "themeChanged"):
            self.theme.themeChanged.connect(self._on_theme_changed)

        self._upper_points: list[tuple[float, float]] = []
        self._lower_points: list[tuple[float, float]] = []
        self._upper_fit: dict[str, Any] | None = None
        self._lower_fit: dict[str, Any] | None = None
        self._results: dict[str, Any] = {}
        self._profile: dict[str, Any] | None = None
        # What still stands in the way of the results, in the user's words.
        self._message = ""
        self._state = NO_RESULTS
        # "auto": fits and results follow the points; "manual": they wait for Fit and Calculate.
        self._fit_mode = normalize_type_ii_fit_mode(_make_settings().value(FIT_MODE_SETTING))
        # The points the fits and results on show belong to (manual fitting drops those when they change).
        self._fitted_points: dict[str, list[tuple[float, float]]] = {}
        # A repeated attempt being picked: the event as saved and its Undo steps, put back at the end.
        self._attempt: dict[str, Any] | None = None
        # Earlier points of each event, for Undo.
        self._undo: dict[str, list[dict[str, list[tuple[float, float]]]]] = {}
        # (event id, band) whose session the user has chosen or cleared by hand.
        self._session_choice_made: set[tuple[str, str]] = set()
        self._preselect_timer = QTimer(self)
        self._preselect_timer.setSingleShot(True)
        self._preselect_timer.timeout.connect(self._emit_session_changed)
        self._plot_mode = "spectrum"
        self._clock_axis_state: tuple | None = None
        self._plot_title = ""
        self._x_axis_label = "Time (s)"
        self._y_axis_label = "Frequency (MHz)"
        self._plot_style = self._default_plot_style()
        self._current_plot_style = dict(self._plot_style)
        self._settings_dialog: TypeIIGraphSettingsDialog | None = None

        self.plot_widget = None
        self.plot_item = None
        self.image_item = None
        self.upper_scatter_item = None
        self.lower_scatter_item = None
        self.upper_curve_item = None
        self.lower_curve_item = None
        self.bvr_scatter_item = None
        self.bvr_curve_item = None
        self.color_bar = None

        if not self._using_pyqtgraph:
            raise RuntimeError("PyQtGraph is required for the Type II band-splitting analyzer.")

        self.plot_widget = pg.GraphicsLayoutWidget()
        self.plot_item = self.plot_widget.addPlot(axisItems={"bottom": _TimeAxisItem("bottom")})
        fit_plot_title(self.plot_item)
        self.plot_item.hideButtons()
        self.plot_item.setMenuEnabled(False)
        self.plot_item.invertY(False)
        self.plot_item.setLabel("bottom", "Time (s)")
        self.plot_item.setLabel("left", "Frequency (MHz)")
        self.plot_item.showGrid(x=True, y=True, alpha=0.25)
        self.image_item = SpectrumImageItem(axisOrder="row-major")
        self.plot_item.addItem(self.image_item)

        self.upper_scatter_item = _PickedPoints(
            size=9,
            pen=pg.mkPen("#ff5a1f", width=1.3),
            brush=pg.mkBrush("#ff8c42"),
            pxMode=True,
        )
        self.lower_scatter_item = _PickedPoints(
            size=9,
            pen=pg.mkPen("#0ea5e9", width=1.3),
            brush=pg.mkBrush("#38bdf8"),
            pxMode=True,
        )
        self.upper_curve_item = pg.PlotCurveItem(pen=pg.mkPen("#ff5a1f", width=2.0), antialias=True)
        self.lower_curve_item = pg.PlotCurveItem(pen=pg.mkPen("#0ea5e9", width=2.0), antialias=True)
        self.bvr_scatter_item = pg.ScatterPlotItem(
            size=8,
            pen=pg.mkPen("#10b981", width=1.3),
            brush=pg.mkBrush("#34d399"),
            pxMode=True,
        )
        self.bvr_curve_item = pg.PlotCurveItem(pen=pg.mkPen("#f59e0b", width=2.2), antialias=True)
        self.plot_item.addItem(self.upper_curve_item)
        self.plot_item.addItem(self.lower_curve_item)
        self.plot_item.addItem(self.upper_scatter_item)
        self.plot_item.addItem(self.lower_scatter_item)
        self.plot_item.addItem(self.bvr_curve_item)
        self.plot_item.addItem(self.bvr_scatter_item)
        self.upper_scatter_item.hide()
        self.lower_scatter_item.hide()
        self.upper_curve_item.hide()
        self.lower_curve_item.hide()
        self.bvr_scatter_item.hide()
        self.bvr_curve_item.hide()

        try:
            sample = np.linspace(0.0, 1.0, 256)
            color_map, _lut = _mpl_cmap_to_lookup(self._effective_cmap())
            if color_map is None:
                rgba = np.asarray(self._effective_cmap()(sample), dtype=float)
                rgba = np.clip(rgba, 0.0, 1.0)
                rgba = (rgba * 255.0).astype(np.ubyte)
                colors = [tuple(int(v) for v in row[:4]) for row in rgba]
                color_map = pg.ColorMap(sample, colors)
            self.color_bar = pg.ColorBarItem(values=(0.0, 1.0), colorMap=color_map, interactive=False)
            self.color_bar.setImageItem(self.image_item, insert_in=self.plot_item)
        except Exception:
            self.color_bar = None

        for band, item in (("upper", self.upper_scatter_item), ("lower", self.lower_scatter_item)):
            item.dragStarted.connect(self._push_undo)
            item.pointDragged.connect(lambda index, x, y, band=band: self._on_point_dragged(band, index, x, y))
            item.dragFinished.connect(self._on_drag_finished)
        self.plot_widget.scene().sigMouseClicked.connect(self._on_plot_clicked)
        self.plot_item.vb.sigRangeChangedManually.connect(self._on_view_changed_manually)
        self.plot_item.vb.sigRangeChanged.connect(self._place_lane_names)

        self.upper_band_button = QPushButton(tr("Upper band"))
        self.lower_band_button = QPushButton(tr("Lower band"))
        self.band_group = QButtonGroup(self)
        self.band_group.setExclusive(True)
        for button in (self.upper_band_button, self.lower_band_button):
            button.setCheckable(True)
            self.band_group.addButton(button)
        self.upper_band_button.setToolTip(tr("Clicks on the spectrum add points to the upper band."))
        self.lower_band_button.setToolTip(tr("Clicks on the spectrum add points to the lower band."))
        self.upper_band_button.setChecked(True)
        self.band_group.buttonToggled.connect(self._on_active_band_changed)

        self.snap_check = QCheckBox(tr("Snap to peak"))
        self.snap_check.setToolTip(
            tr("Move each new point to the intensity maximum near the click. "
               "Leave it off where the two lanes are only a few channels apart.")
        )

        self.add_points_button = self._build_icon_button(
            tr("Points"),
            tr("Click to add a point to the chosen band, drag a point to move it, right-click one to delete it. "
               "The wheel zooms. Press again, or Esc, to stop."),
            "add_points.svg",
            checkable=True,
        )
        self.add_points_button.toggled.connect(self._on_add_points_toggled)
        # The group keeps a mode pressed, so a second press is told apart here.
        self._picking_when_pressed = False
        self.add_points_button.pressed.connect(self._note_picking)
        self.add_points_button.clicked.connect(self._on_add_points_clicked)
        self.pick_button = QPushButton(tr("Start Picking"))
        self.pick_button.setAutoDefault(False)
        self.pick_button.clicked.connect(self._toggle_picking)
        self._stop_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._stop_shortcut.activated.connect(self._stop_picking)
        # Only while picking: otherwise Esc closes the window, as in every dialog.
        self._stop_shortcut.setEnabled(False)

        self.fit_mode_label = QLabel(tr("Fitting:"))
        self.fit_mode_combo = QComboBox()
        self.fit_mode_combo.addItem(tr("Automatic"), "auto")
        self.fit_mode_combo.addItem(tr("Manual"), "manual")
        self.fit_mode_combo.setCurrentIndex(1 if self._fit_mode == "manual" else 0)
        self.fit_mode_combo.setToolTip(
            tr("Automatic: the fits and results follow every change to the points. "
               "Manual: they wait until you press Fit and Calculate. Your choice is remembered.")
        )
        self.fit_mode_combo.currentIndexChanged.connect(self._on_fit_mode_changed)
        self.fit_button = QPushButton(tr("Fit"))
        self.fit_button.setAutoDefault(False)
        self.fit_button.setToolTip(tr("Fit a power law to each band with at least two points."))
        self.fit_button.clicked.connect(self._fit_now)
        self.calculate_button = QPushButton(tr("Calculate"))
        self.calculate_button.setAutoDefault(False)
        self.calculate_button.setToolTip(tr("Fit both bands and calculate X, M_A, V_A and B from the points as they are now."))
        self.calculate_button.clicked.connect(self._calculate)

        self.zoom_box_button = self._build_icon_button(
            tr("Zoom Box"),
            tr("Drag a rectangle to zoom in (the wheel zooms too)"),
            "zoom_box.svg",
            checkable=True,
        )
        self.pan_button = self._build_icon_button(
            tr("Pan"),
            tr("Drag to move the view (the wheel zooms)"),
            "pan.svg",
            checkable=True,
        )
        self.pan_button.setChecked(True)
        self.mouse_mode_group = QButtonGroup(self)
        self.mouse_mode_group.setExclusive(True)
        for button in (self.add_points_button, self.zoom_box_button, self.pan_button):
            self.mouse_mode_group.addButton(button)
        self.mouse_mode_group.buttonToggled.connect(self._on_mouse_mode_toggled)

        self.reset_view_button = self._build_icon_button(tr("Reset"), tr("Show the whole spectrum"), "reset_view.svg")
        self.reset_view_button.clicked.connect(self._reset_view)

        self.undo_button = self._build_icon_button(
            tr("Undo"), tr("Undo the last change to the picked points (Ctrl+Z)"), "undo_last_point.svg"
        )
        self.undo_button.clicked.connect(self._undo_last_point)
        self._undo_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Undo), self)
        self._undo_shortcut.activated.connect(self._undo_last_point)

        self.clear_button = self._build_icon_button(
            tr("Clear"), tr("Remove every point of the chosen band"), "clear_active_band.svg"
        )
        self.clear_button.clicked.connect(self._clear_active_band)

        self.save_plot_button = self._build_icon_button(tr("Save Plot"), tr("Save the graph as a figure"), "save_plot.svg")
        self.save_plot_button.clicked.connect(lambda: self._save_plot())

        self.export_button = self._build_icon_button(
            tr("Export"),
            tr("Export X, M_A, V_A, B, the fits and the picked points (Excel, CSV, TXT or JSON)"),
            "export_xlsx.svg",
        )
        self.export_button.clicked.connect(lambda: self._export_results())

        self.bvr_button = self._build_icon_button(
            tr("B vs R"), tr("Show the magnetic field against shock height"), "plot_BvR.svg", checkable=True
        )
        self.bvr_button.toggled.connect(self._on_bvr_toggled)

        self.settings_button = self._build_icon_button(
            tr("Settings"), tr("Colours, fonts, labels and annotations of the graph"), "settings.svg"
        )
        self.settings_button.clicked.connect(self._open_or_focus_settings_dialog)

        self.speed_mode_combo = QComboBox()
        self.speed_mode_combo.addItem(tr("Initial shock speed"), "initial")
        self.speed_mode_combo.addItem(tr("Average shock speed"), "average")
        self.speed_mode_combo.setToolTip(
            tr("The shock speed behind the B-versus-R graph and the report's event story. "
               "The results always show V_A and B for both.")
        )
        self.speed_mode_combo.currentIndexChanged.connect(self._on_option_changed)

        self.density_band_label = QLabel(tr("Density for B from:"))
        self.density_band_combo = QComboBox()
        self.density_band_combo.addItem(tr("Lower band (ahead of the shock)"), "lower")
        self.density_band_combo.addItem(tr("Upper band (behind the shock)"), "upper")
        self.density_band_combo.setToolTip(
            tr("The magnetic field formula needs the plasma ahead of the shock, which the lower band "
               "shows in the usual interpretation. The upper band gives a field √X times higher.")
        )
        self.density_band_combo.currentIndexChanged.connect(self._on_option_changed)

        self.time_axis_label = QLabel(tr("Time axis:"))
        self.time_axis_combo = QComboBox()
        self.time_axis_combo.addItem("UT", "ut")
        self.time_axis_combo.addItem(tr("Seconds"), "seconds")
        self.time_axis_combo.currentIndexChanged.connect(self._on_time_axis_changed)

        self.cmap_label = QLabel(tr("Colormap:"))
        self.cmap_combo = QComboBox()
        self.cmap_combo.addItem(tr("Same as main window"), "")
        for name in COLORMAP_CHOICES:
            self.cmap_combo.addItem(name, name)
        self.cmap_combo.setToolTip(tr("The colormap of this window's spectrum and of its saved figures."))
        self.cmap_combo.currentIndexChanged.connect(self._on_cmap_changed)

        self.event_combo = QComboBox()
        keep_text(self.event_combo)
        self.event_combo.setToolTip(tr("The band-splitting event being picked and calculated; the others are drawn faintly."))
        self.event_combo.currentIndexChanged.connect(self._on_event_combo_changed)
        self.new_event_button = QPushButton(tr("New", "event"))
        self.new_event_button.setToolTip(tr("Start another band-splitting event on this spectrum."))
        self.new_event_button.clicked.connect(lambda: self._new_event())
        self.rename_event_button = QPushButton(tr("Rename"))
        self.rename_event_button.clicked.connect(lambda: self._rename_event())
        self.delete_event_button = QPushButton(tr("Delete"))
        self.delete_event_button.clicked.connect(lambda: self._delete_event())
        event_buttons = QWidget()
        event_buttons_layout = QHBoxLayout(event_buttons)
        event_buttons_layout.setContentsMargins(0, 0, 0, 0)
        event_buttons_layout.setSpacing(6)
        for button in (self.new_event_button, self.rename_event_button, self.delete_event_button):
            button.setAutoDefault(False)
            event_buttons_layout.addWidget(button)
        self.event_buttons = event_buttons

        self.upper_run_label = QLabel(tr("Upper band:"))
        self.upper_run_combo = QComboBox()
        self.lower_run_label = QLabel(tr("Lower band:"))
        self.lower_run_combo = QComboBox()
        self.source_band_label = QLabel(tr("Shock speed from:"))
        self.source_band_combo = QComboBox()
        self.source_band_combo.addItem(tr("Upper band session"), "upper")
        self.source_band_combo.addItem(tr("Lower band session"), "lower")
        for combo in (
            self.event_combo,
            self.upper_run_combo,
            self.lower_run_combo,
            self.source_band_combo,
            self.speed_mode_combo,
            self.density_band_combo,
            self.time_axis_combo,
            self.cmap_combo,
        ):
            # Long names are cut in the box, never widening the panel.
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        for combo in (self.upper_run_combo, self.lower_run_combo):
            combo.currentIndexChanged.connect(self._on_run_choice_changed)
        self.source_band_combo.currentIndexChanged.connect(self._on_run_choice_changed)

        groups = (
            (self.add_points_button, self.undo_button, self.clear_button),
            (self.zoom_box_button, self.pan_button, self.reset_view_button, self.bvr_button),
            (self.save_plot_button, self.export_button, self.settings_button),
        )
        self.toolbar_lines: list[QFrame] = []
        group_widgets = []
        for index, buttons in enumerate(groups):
            group = QWidget()
            group_layout = QHBoxLayout(group)
            group_layout.setContentsMargins(0, 0, 0, 0)
            group_layout.setSpacing(4)
            if index:
                line = QFrame()
                line.setFixedWidth(1)
                self.toolbar_lines.append(line)
                group_layout.addWidget(line)
            for button in buttons:
                group_layout.addWidget(button)
            group_widgets.append(group)
        # A narrow window moves whole groups to a second line.
        controls = flow_row(*group_widgets, spacing=4)

        left_layout = QVBoxLayout()
        left_layout.addWidget(controls)
        left_layout.addWidget(self.plot_widget)

        self.upper_fit_label = QLabel("")
        self.upper_stats_label = QLabel("")
        self.lower_fit_label = QLabel("")
        self.lower_stats_label = QLabel("")
        self.speed_mode_label = QLabel(tr("Shock speed for B vs R:"))
        self.analyzer_fold_label = QLabel("")
        self.analyzer_start_freq_label = QLabel("")
        self.analyzer_avg_drift_label = QLabel("")
        self.analyzer_initial_speed_label = QLabel("")
        self.analyzer_avg_speed_label = QLabel("")
        self.analyzer_initial_height_label = QLabel("")
        self.analyzer_avg_height_label = QLabel("")
        self.analyzer_status_label = QLabel("")
        self.analyzer_source_label = QLabel("")
        self.interval_label = QLabel("")
        self.start_freq_label = QLabel("")
        self.avg_freqs_label = QLabel("")
        self.bandwidth_label = QLabel("")
        self.upper_drift_label = QLabel("")
        self.compression_label = QLabel("")
        self.mach_label = QLabel("")
        self.alfven_speed_labels = {mode: QLabel("") for mode in SPEED_MODES}
        self.magnetic_field_labels = {mode: QLabel("") for mode in SPEED_MODES}
        self.warning_label = QLabel("")
        self.message_label = QLabel("")
        self.method_label = QLabel("")

        for label in (
            self.upper_fit_label,
            self.upper_stats_label,
            self.lower_fit_label,
            self.lower_stats_label,
            self.analyzer_fold_label,
            self.analyzer_start_freq_label,
            self.analyzer_avg_drift_label,
            self.analyzer_initial_speed_label,
            self.analyzer_avg_speed_label,
            self.analyzer_initial_height_label,
            self.analyzer_avg_height_label,
            self.analyzer_status_label,
            self.analyzer_source_label,
            self.interval_label,
            self.start_freq_label,
            self.avg_freqs_label,
            self.bandwidth_label,
            self.upper_drift_label,
            self.compression_label,
            self.mach_label,
            *self.alfven_speed_labels.values(),
            *self.magnetic_field_labels.values(),
            self.warning_label,
            self.message_label,
            self.method_label,
        ):
            self._configure_detail_label(label)

        event_panel = self.event_panel = self._make_section_box(tr("Event"), (self.event_combo, self.event_buttons))
        event_panel.setToolTip(tr("Each event has its own picked bands, sessions and results."))

        self.results_panel = QGroupBox(tr("Results"))
        results_layout = QGridLayout(self.results_panel)
        results_layout.setContentsMargins(10, 10, 10, 10)
        results_layout.setHorizontalSpacing(14)
        results_layout.setVerticalSpacing(4)
        error_note = (
            " "
            + tr("The error comes from the scatter of the picked points and the Analyzer's shock-speed error; "
               "the uncertainty of the density model itself is not included.")
        )
        for row, (symbol, label, tip) in enumerate(
            (
                ("X", self.compression_label, tr("Compression ratio, (⟨f upper⟩ / ⟨f lower⟩)².")),
                ("M<sub>A</sub>", self.mach_label, tr("Alfvén Mach number, for a perpendicular shock in a low-beta plasma.")),
                *(
                    (
                        filled("V<sub>A</sub></b> ({mode})<b>", mode=speed_mode_text(mode)),
                        self.alfven_speed_labels[mode],
                        tr("Alfvén speed, the {mode} shock speed divided by the Mach number.").format(mode=speed_mode_text(mode)),
                    )
                    for mode in SPEED_MODES
                ),
                *(
                    (
                        filled("B</b> ({mode})<b>", mode=speed_mode_text(mode)),
                        self.magnetic_field_labels[mode],
                        tr("Magnetic field at the start of the averaging interval, with the {mode} shock speed.").format(mode=speed_mode_text(mode)),
                    )
                    for mode in SPEED_MODES
                ),
            )
        ):
            name = QLabel(filled("<b>{symbol}</b>", symbol=symbol))
            for widget in (name, label):
                widget.setToolTip(tip + error_note)
            results_layout.addWidget(name, row, 0)
            results_layout.addWidget(label, row, 1)
        results_layout.setColumnStretch(1, 1)
        for widget in (self.message_label, self.warning_label, self.method_label, self.calculate_button):
            results_layout.addWidget(widget, results_layout.rowCount(), 0, 1, 2)

        band_buttons = QWidget()
        band_buttons_layout = QHBoxLayout(band_buttons)
        band_buttons_layout.setContentsMargins(0, 0, 0, 0)
        band_buttons_layout.setSpacing(6)
        for button in (self.upper_band_button, self.lower_band_button):
            button.setAutoDefault(False)
            band_buttons_layout.addWidget(button)
        fit_row = QWidget()
        fit_row_layout = QHBoxLayout(fit_row)
        fit_row_layout.setContentsMargins(0, 0, 0, 0)
        fit_row_layout.setSpacing(6)
        fit_row_layout.addWidget(self.fit_mode_label)
        fit_row_layout.addWidget(self.fit_mode_combo, 1)
        fit_row_layout.addWidget(self.fit_button)
        points_panel = self._make_section_box(
            tr("Points and Fitting"), (band_buttons, self.pick_button, self.snap_check, fit_row)
        )

        self.repeat_panel = RepeatPicksPanel()
        self.repeat_panel.startRequested.connect(self._start_attempt)
        self.repeat_panel.saveRequested.connect(self._save_attempt)
        self.repeat_panel.cancelRequested.connect(self._cancel_attempt)
        self.repeat_panel.removeRequested.connect(self._remove_attempt)
        self.repeat_box = self._make_section_box(tr("Repeat Picks"), (self.repeat_panel,))
        self.repeat_box.setToolTip(tr("Pick the same lanes several times to see how far the results move."))

        sessions_panel = self.sessions_panel = self._make_section_box(
            tr("Sessions"),
            (
                self.upper_run_label,
                self.upper_run_combo,
                self.lower_run_label,
                self.lower_run_combo,
                self.source_band_label,
                self.source_band_combo,
            ),
        )
        sessions_panel.setToolTip(
            tr("The named analysis session (A1f, B2 ...) measured on each band. "
               "It supplies the shock speed for V_A and B.")
        )

        self.details_panel = self._make_section_box(
            tr("Details"),
            (
                self.upper_fit_label,
                self.upper_stats_label,
                self.lower_fit_label,
                self.lower_stats_label,
                self.interval_label,
                self.start_freq_label,
                self.avg_freqs_label,
                self.bandwidth_label,
                self.upper_drift_label,
                self.analyzer_status_label,
                self.analyzer_source_label,
                self.analyzer_fold_label,
                self.analyzer_start_freq_label,
                self.analyzer_avg_drift_label,
                self.analyzer_initial_speed_label,
                self.analyzer_avg_speed_label,
                self.analyzer_initial_height_label,
                self.analyzer_avg_height_label,
            ),
        )
        self.model_panel = ModelComparisonPanel()
        self.models_box = self._make_section_box(tr("Compare Models"), (self.model_panel,))
        self.models_box.setToolTip(tr("The same event with each of the five density models."))
        self.options_panel = self._make_section_box(
            tr("Options"),
            (
                self.speed_mode_label,
                self.speed_mode_combo,
                self.density_band_label,
                self.density_band_combo,
                self.time_axis_label,
                self.time_axis_combo,
                self.cmap_label,
                self.cmap_combo,
            ),
        )

        right_inner = QVBoxLayout()
        right_inner.setContentsMargins(8, 8, 8, 8)
        right_inner.setSpacing(8)
        for widget in (
            event_panel,
            self.results_panel,
            points_panel,
            self.repeat_box,
            sessions_panel,
            self.models_box,
            self.details_panel,
            self.options_panel,
        ):
            right_inner.addWidget(widget)
        right_inner.addStretch(1)

        right_widget = QWidget()
        right_widget.setLayout(right_inner)
        # Opening a section shows all its controls, so the hidden ones are hidden again.
        make_groups_collapsible(right_widget, on_expand=self._sync_controls)
        set_group_expanded(self.repeat_box, False)
        set_group_expanded(self.models_box, False)
        set_group_expanded(self.details_panel, False)
        set_group_expanded(self.options_panel, False)
        right_widget.setObjectName("TypeIISideContent")
        self.side_panel = right_scroll = QScrollArea()
        right_scroll.setObjectName("TypeIISidePanel")
        right_scroll.setWidget(right_widget)
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setMinimumWidth(340)

        content = QHBoxLayout()
        content.addLayout(left_layout, stretch=3)
        content.addWidget(right_scroll, stretch=1)

        self.status = QStatusBar()
        self.status.showMessage(
            tr("Zoom in on the lanes, press Points, and click along the upper band, then along the lower band. "
               "Press Points again to stop.")
        )

        root = QVBoxLayout()
        root.addLayout(content)
        root.addWidget(self.status)
        self.setLayout(root)
        self._apply_panel_style()
        self._apply_toolbar_icons()
        self._apply_plot_theme()

        self._sync_time_axis_combo()
        if isinstance(session, dict):
            self.restore_session(session, emit_change=False)
        else:
            self._ensure_event()
            self._show_event()

    def _active_band_key(self) -> str:
        return "lower" if self.lower_band_button.isChecked() else "upper"

    def _set_active_band(self, band: str) -> None:
        (self.lower_band_button if band == "lower" else self.upper_band_button).setChecked(True)

    def _band_points(self, band: str) -> list[tuple[float, float]]:
        return self._upper_points if band == "upper" else self._lower_points

    def _band_fit(self, band: str) -> dict[str, Any] | None:
        return self._upper_fit if band == "upper" else self._lower_fit

    def _is_dark_ui(self) -> bool:
        theme = getattr(self, "theme", None)
        if theme is not None:
            flag = getattr(theme, "is_dark", None)
            try:
                if callable(flag):
                    return bool(flag())
                return bool(flag)
            except Exception:
                pass

        app = QApplication.instance()
        if not app:
            return False
        return app.palette().color(QPalette.Window).lightness() < 128

    def _load_icon_file(self, path: str) -> QIcon:
        icon = QIcon(path)
        if not icon.isNull():
            return icon

        if not str(path).lower().endswith(".svg"):
            return QIcon()

        try:
            from PySide6.QtSvg import QSvgRenderer
        except Exception:
            return QIcon()

        try:
            renderer = QSvgRenderer(path)
            if not renderer.isValid():
                return QIcon()

            size = renderer.defaultSize()
            width = max(32, int(size.width())) if size.isValid() else 48
            height = max(32, int(size.height())) if size.isValid() else 48

            from PySide6.QtGui import QPainter, QPixmap

            pixmap = QPixmap(width, height)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            return QIcon(pixmap)
        except Exception:
            return QIcon()

    def _band_splitting_icon(self, filename: str) -> QIcon:
        folder = "dark" if self._is_dark_ui() else "light"
        rels = [
            os.path.join("assets", "band_splitting_icons", folder, filename),
            os.path.join("assets", "band_splitting_icons", "light", filename),
        ]

        bases = []
        if getattr(sys, "frozen", False):
            bases.append(os.path.abspath(os.path.join(os.path.dirname(sys.executable), "..", "Resources")))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bases.append(os.path.abspath(meipass))

        bases.append(resource_path(""))

        seen = set()
        for base in bases:
            if not base or base in seen:
                continue
            seen.add(base)
            for rel in rels:
                path = os.path.normpath(os.path.join(base, rel))
                if os.path.exists(path):
                    icon = self._load_icon_file(path)
                    if not icon.isNull():
                        return icon

        for rel in rels:
            try:
                path = resource_path(rel)
                if os.path.exists(path):
                    icon = self._load_icon_file(path)
                    if not icon.isNull():
                        return icon
            except Exception:
                pass
        return QIcon()

    def _build_icon_button(
        self, label: str, description: str, icon_filename: str, *, checkable: bool = False
    ) -> QToolButton:
        button = QToolButton(self)
        button.setText(label)
        button.setCheckable(checkable)
        button.setAutoRaise(False)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setIconSize(self._ICON_SIZE)
        button.setToolTip(description)
        button.setStatusTip(description)
        button.setAccessibleName(label)
        button.setAccessibleDescription(description)
        button.setProperty("band_icon_filename", icon_filename)
        button.setMinimumWidth(self._ICON_BUTTON_MIN_WIDTH)
        return button

    @staticmethod
    def _configure_detail_label(label: QLabel) -> None:
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setMargin(2)

    @staticmethod
    def _make_section_box(title: str, widgets: tuple[QWidget, ...]) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        for widget in widgets:
            layout.addWidget(widget)
        return box

    @staticmethod
    def _detail_block(title: str, value_html: str, *, muted: bool = False) -> str:
        color = "#7a7a7a" if muted else "#5f7693"
        return (
            f"<div style='margin-bottom:6px;'>"
            f"<span style='font-size:11px; color:{color};'><b>{title}</b></span><br>"
            f"<span style='font-size:13px;'><b>{value_html}</b></span>"
            f"</div>"
        )

    @staticmethod
    def _default_plot_style() -> dict[str, Any]:
        return dict(TYPE_II_PLOT_STYLE_DEFAULTS)

    @staticmethod
    def _safe_color(value: Any, default: str) -> str:
        text = str(value or "").strip()
        if text.startswith("#") and len(text) in {4, 7}:
            return text.lower()
        return str(default).lower()

    @classmethod
    def _normalize_plot_style(cls, raw: dict[str, Any] | None) -> dict[str, Any]:
        src = dict(raw or {})
        out: dict[str, Any] = {"font_family": normalize_font_family(src.get("font_family") or TYPE_II_PLOT_STYLE_DEFAULTS["font_family"])}
        for key in TYPE_II_PLOT_STYLE_NUMERIC_FIELDS:
            default = int(TYPE_II_PLOT_STYLE_DEFAULTS[key])
            try:
                value = int(src.get(key, default))
            except Exception:
                value = default
            out[key] = max(1, value)
        for key in TYPE_II_PLOT_STYLE_BOOLEAN_FIELDS:
            out[key] = bool(src.get(key, TYPE_II_PLOT_STYLE_DEFAULTS[key]))
        for key in TYPE_II_PLOT_STYLE_COLOR_FIELDS:
            out[key] = cls._safe_color(src.get(key), TYPE_II_PLOT_STYLE_DEFAULTS[key])
        for key in TYPE_II_PLOT_STYLE_TEXT_FIELDS:
            out[key] = " ".join(str(src.get(key) or "").split())[:200]
        for key in TYPE_II_PLOT_STYLE_ANNOTATION_FIELDS:
            out[key] = bool(src.get(key, TYPE_II_ANNOTATION_DEFAULTS[key]))
        out["cmap"] = normalize_cmap_name(src.get("cmap"))
        return out

    def _build_font(self, px: int, bold: bool, italic: bool, font_family: str) -> QFont:
        font = QFont()
        if font_family:
            font.setFamily(str(font_family))
        font.setPixelSize(max(1, int(px)))
        font.setBold(bool(bold))
        font.setItalic(bool(italic))
        return font

    def _axis_label_style(self, style: dict[str, Any], fg: str) -> dict[str, str]:
        label_style = {
            "color": fg,
            "font-size": f"{int(style['axis_label_font_px'])}px",
            "font-weight": "bold" if style.get("axis_bold") else "normal",
            "font-style": "italic" if style.get("axis_italic") else "normal",
        }
        if style.get("font_family"):
            label_style["font-family"] = str(style["font_family"])
        return label_style

    @staticmethod
    def _title_style(style: dict[str, Any], fg: str) -> dict[str, str]:
        return {
            "color": fg,
            "size": f"{int(style['title_font_px'])}px",
        }

    def _marker_pen(self, color: str):
        return pg.mkPen(color, width=1.3) if pg is not None else color

    def _series_pen(self, color: str, width: int | float):
        return pg.mkPen(color, width=float(width)) if pg is not None else color

    @staticmethod
    def _finite_xy(x_values, y_values) -> tuple[np.ndarray, np.ndarray]:
        x_arr = np.asarray(x_values if x_values is not None else [], dtype=float).reshape(-1)
        y_arr = np.asarray(y_values if y_values is not None else [], dtype=float).reshape(-1)
        if x_arr.size == 0 or y_arr.size == 0 or x_arr.size != y_arr.size:
            return np.array([], dtype=float), np.array([], dtype=float)
        mask = np.isfinite(x_arr) & np.isfinite(y_arr)
        if not np.any(mask):
            return np.array([], dtype=float), np.array([], dtype=float)
        return np.asarray(x_arr[mask], dtype=float), np.asarray(y_arr[mask], dtype=float)

    def _set_scatter_item_data(self, item, x_values, y_values) -> None:
        xs, ys = self._finite_xy(x_values, y_values)
        if xs.size == 0:
            item.hide()
            item.setData(pos=np.empty((0, 2), dtype=float))
            return
        item.setData(x=xs, y=ys)
        item.show()

    def _set_curve_item_data(self, item, x_values, y_values) -> None:
        xs, ys = self._finite_xy(x_values, y_values)
        if xs.size == 0:
            item.hide()
            item.setData([], [])
            return
        item.setData(xs, ys)
        item.show()

    def _apply_toolbar_icons(self) -> None:
        for button in (
            getattr(self, "add_points_button", None),
            getattr(self, "zoom_box_button", None),
            getattr(self, "pan_button", None),
            getattr(self, "reset_view_button", None),
            getattr(self, "export_button", None),
            getattr(self, "undo_button", None),
            getattr(self, "clear_button", None),
            getattr(self, "save_plot_button", None),
            getattr(self, "bvr_button", None),
            getattr(self, "settings_button", None),
        ):
            if button is None:
                continue
            filename = str(button.property("band_icon_filename") or "")
            if not filename:
                continue
            button.setIcon(self._band_splitting_icon(filename))

    def _plot_theme_colors(self) -> tuple[str, str]:
        if self._is_dark_ui():
            return "#111111", "#f2f2f2"
        return "#ffffff", "#101010"

    def _apply_plot_theme(self) -> None:
        self._apply_plot_style(self._current_plot_style, persist=False, emit_session=False)

    def _apply_panel_style(self) -> None:
        """The section cards of the side panel, as in the main window but tighter."""
        self.side_panel.setStyleSheet(card_panel_qss(self._is_dark_ui(), "TypeIISidePanel", "TypeIISideContent"))
        line = "#2a3646" if self._is_dark_ui() else "#e3e9f1"
        # The pressed mode (Points, Zoom Box, Pan, B vs R) has to stand out.
        pressed, edge = ("#1f3a5f", "#4d8fdb") if self._is_dark_ui() else ("#d6e6fb", "#3b7dd8")
        for button in (self.add_points_button, self.zoom_box_button, self.pan_button, self.bvr_button):
            button.setStyleSheet(
                f"QToolButton:checked {{ background: {pressed}; border: 1px solid {edge}; border-radius: 6px; }}"
            )
        for separator in self.toolbar_lines:
            separator.setStyleSheet(f"background: {line}; border: none;")

    def _on_theme_changed(self, _dark: bool) -> None:
        self._apply_panel_style()
        self._apply_toolbar_icons()
        self._apply_plot_theme()

    def _open_or_focus_settings_dialog(self) -> TypeIIGraphSettingsDialog:
        if self._settings_dialog is None:
            dialog = TypeIIGraphSettingsDialog(
                initial_style=self._plot_style,
                defaults=self._default_plot_style(),
                label_defaults=self._label_defaults_for_settings(),
                parent=self,
            )
            dialog.previewStyleChanged.connect(lambda style: self._apply_plot_style(style, persist=False, emit_session=False))
            dialog.styleApplied.connect(self._on_settings_style_applied)
            dialog.finished.connect(lambda _code: setattr(self, "_settings_dialog", None))
            self._settings_dialog = dialog

        self._settings_dialog.set_label_defaults(self._label_defaults_for_settings())
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()
        return self._settings_dialog

    def _on_settings_style_applied(self, style: dict[str, Any]) -> None:
        self._apply_plot_style(style, persist=True, emit_session=True)
        if self._settings_dialog is not None:
            self._settings_dialog.load_applied_style(self._plot_style)
        self.status.showMessage(tr("Type II graph style updated."), 2500)

    def _apply_plot_style(
        self,
        style: dict[str, Any] | None,
        *,
        persist: bool,
        emit_session: bool = False,
    ) -> None:
        if self.plot_widget is None or self.plot_item is None or pg is None:
            return

        normalized = self._normalize_plot_style(style)
        self._current_plot_style = dict(normalized)
        if persist:
            self._plot_style = dict(normalized)
        bg, fg = self._plot_theme_colors()
        self.plot_widget.setBackground(bg)
        try:
            view_box = self.plot_item.getViewBox()
            if view_box is not None and hasattr(view_box, "setBackgroundColor"):
                view_box.setBackgroundColor(bg)
        except Exception:
            pass

        axis_pen = pg.mkPen(fg, width=1.0)
        tick_font = self._build_font(
            int(normalized["tick_font_px"]),
            bool(normalized["ticks_bold"]),
            bool(normalized["ticks_italic"]),
            normalize_font_family(normalized.get("font_family") or ""),
        )
        for axis_name in ("bottom", "left"):
            try:
                axis = self.plot_item.getAxis(axis_name)
                if axis is None:
                    continue
                axis.setPen(axis_pen)
                axis.setTextPen(axis_pen)
                axis.setStyle(tickFont=tick_font)
            except Exception:
                pass

        if self.color_bar is not None:
            try:
                self.color_bar.axis.setPen(axis_pen)
                self.color_bar.axis.setTextPen(axis_pen)
                self.color_bar.axis.setStyle(tickFont=tick_font)
            except Exception:
                pass

        self._refresh_labels(force=True)

        self.upper_curve_item.setPen(self._series_pen(normalized["upper_line_color"], normalized["upper_line_width"]))
        self.lower_curve_item.setPen(self._series_pen(normalized["lower_line_color"], normalized["lower_line_width"]))
        self.upper_scatter_item.setPen(self._marker_pen(normalized["upper_marker_color"]))
        self.upper_scatter_item.setBrush(pg.mkBrush(normalized["upper_marker_color"]))
        self.upper_scatter_item.setSize(int(normalized["upper_marker_size"]))
        self.lower_scatter_item.setPen(self._marker_pen(normalized["lower_marker_color"]))
        self.lower_scatter_item.setBrush(pg.mkBrush(normalized["lower_marker_color"]))
        self.lower_scatter_item.setSize(int(normalized["lower_marker_size"]))
        self.bvr_curve_item.setPen(self._series_pen(normalized["bvr_line_color"], normalized["bvr_line_width"]))
        self.bvr_scatter_item.setPen(self._marker_pen(normalized["bvr_marker_color"]))
        self.bvr_scatter_item.setBrush(pg.mkBrush(normalized["bvr_marker_color"]))
        self.bvr_scatter_item.setSize(int(normalized["bvr_marker_size"]))
        for band, button in (("upper", self.upper_band_button), ("lower", self.lower_band_button)):
            color = QColor(normalized[f"{band}_marker_color"])
            text = "#101010" if color.lightness() > 110 else "#ffffff"
            button.setStyleSheet(
                f"QPushButton {{ border: 2px solid {color.name()}; border-radius: 4px; padding: 5px 8px; }}"
                f"QPushButton:checked {{ background: {color.name()}; color: {text}; font-weight: bold; }}"
            )
        # The settings can carry another colormap; the image is redrawn only then.
        if self._plot_mode == "spectrum" and self._image_key is not None:
            self._refresh_image()
        self._draw_event_overlays()

        if emit_session:
            self._emit_session_changed()

    def _set_bvr_button_checked(self, checked: bool) -> None:
        if self.bvr_button is None:
            return
        blocked = self.bvr_button.blockSignals(True)
        try:
            self.bvr_button.setChecked(bool(checked))
        finally:
            self.bvr_button.blockSignals(blocked)

    def _refresh_labels(self, *, force: bool = False) -> None:
        """The title and axis labels; set only when they changed (the title follows the picked points)."""
        style = self._current_plot_style
        labels = self._screen_labels(self._plot_mode, style)
        if not force and labels == (self._plot_title, self._x_axis_label, self._y_axis_label):
            return
        self._plot_title, self._x_axis_label, self._y_axis_label = labels
        _bg, fg = self._plot_theme_colors()
        label_style = self._axis_label_style(style, fg)
        for axis_name, label in (("bottom", self._x_axis_label), ("left", self._y_axis_label)):
            self.plot_item.getAxis(axis_name).setLabel(label, **label_style)
        if self.color_bar is not None:
            self.color_bar.axis.setLabel(f"Intensity [{self.display_unit}]", **label_style)

        self.plot_item.setTitle(self._plot_title, **self._title_style(style, fg))
        try:
            title_font = self._build_font(
                int(style["title_font_px"]),
                bool(style["title_bold"]),
                bool(style["title_italic"]),
                normalize_font_family(style.get("font_family") or ""),
            )
            self.plot_item.titleLabel.item.setFont(title_font)
            self.plot_item.titleLabel.item.setDefaultTextColor(QColor(fg))
        except Exception:
            pass

    def _on_bvr_toggled(self, checked: bool) -> None:
        if checked and not self._profile:
            self._set_bvr_button_checked(False)
            self.status.showMessage(
                tr("B versus R needs calculated results from both bands and a session with an Analyzer fit."), 4000
            )
            return
        if checked:
            self._view_range = self._current_view()
            self._plot_mode = "bvr"
            self.pan_button.setChecked(True)
            self.status.showMessage(tr("Showing magnetic field versus shock height."), 3000)
        else:
            self._plot_mode = "spectrum"
            self._restore_view_pending = not self._view_auto
            self.status.showMessage(tr("Returned to the Type II dynamic spectrum."), 3000)
        self._refresh_plot()
        self._sync_controls()

    @staticmethod
    def _normalize_export_extension(ext_value: str) -> str:
        if not ext_value:
            return "png"
        value = str(ext_value).strip().lower()
        if value.startswith("."):
            value = value[1:]
        if "(*." in value:
            try:
                value = value.split("(*.", 1)[1].split(")", 1)[0].split()[0].strip()
            except Exception:
                pass
        return value or "png"

    def _default_export_name(self) -> str:
        return f"{self.filename}_Type_II_Band_Splitting"

    def _time_step_seconds(self) -> float:
        arr = np.asarray(self.time_seconds, dtype=float).reshape(-1)
        if arr.size < 2:
            return 1.0
        diffs = np.diff(arr)
        diffs = np.abs(diffs[np.isfinite(diffs)])
        diffs = diffs[diffs > 1e-9]
        if diffs.size == 0:
            return 1.0
        return float(np.nanmedian(diffs))

    @staticmethod
    def _normalize_display_levels(levels) -> tuple[float, float] | None:
        if levels is None:
            return None
        try:
            low, high = sorted((float(levels[0]), float(levels[1])))
        except (TypeError, ValueError, IndexError):
            return None
        if not (np.isfinite(low) and np.isfinite(high)) or high <= low:
            return None
        return low, high

    def _display_limits(self, arr) -> tuple[float | None, float | None]:
        """The color-scale limits: the noise clipping thresholds when set, else the data range."""
        if self.display_levels is not None:
            return self.display_levels
        return finite_data_limits(arr)

    # --- Time axis -------------------------------------------------------------

    @staticmethod
    def _normalize_ut_start(value) -> float | None:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if np.isfinite(number) else None

    def _uses_ut_axis(self) -> bool:
        return self.ut_start_sec is not None and self._time_axis_mode != "seconds"

    def _sync_time_axis_combo(self) -> None:
        has_ut = self.ut_start_sec is not None
        blocked = self.time_axis_combo.blockSignals(True)
        try:
            self.time_axis_combo.setCurrentIndex(0 if self._uses_ut_axis() else 1)
        finally:
            self.time_axis_combo.blockSignals(blocked)
        self.time_axis_combo.setEnabled(has_ut)
        self.time_axis_combo.setToolTip("" if has_ut else tr("This file has no UT start time, so the axis is in seconds."))
        self._sync_clock_axis()

    def _sync_clock_axis(self) -> None:
        """Clock times on the bottom axis of the spectrum; plain numbers for heights and seconds."""
        axis = self.plot_item.getAxis("bottom") if self.plot_item is not None else None
        if axis is None or not hasattr(axis, "set_time_mode"):
            return
        state = (self._plot_mode == "spectrum" and self._uses_ut_axis(), self.ut_start_sec)
        if state != self._clock_axis_state:
            self._clock_axis_state = state
            axis.set_time_mode(*state)

    def _on_time_axis_changed(self, _index: int) -> None:
        self._time_axis_mode = str(self.time_axis_combo.currentData() or "")
        self._sync_time_axis_combo()
        self._refresh_plot()
        self._update_result_labels()
        self._emit_session_changed()

    def _ut_clock(self, seconds) -> str:
        return format_ut_clock(self.ut_start_sec, seconds)

    def _format_time(self, seconds) -> str:
        """A time on the axis, as UT with the seconds in brackets, or as seconds."""
        value = self._safe_float_value(seconds)
        if value is None or not np.isfinite(value):
            return "—"
        if self._uses_ut_axis():
            return f"{self._ut_clock(value)} UT ({value:.1f} s)"
        return f"{value:.4f} s"

    # --- Titles and axis labels ------------------------------------------------

    def _points_time_span(self) -> tuple[float, float] | None:
        """The time span of the active event's picked points."""
        times = [
            float(t)
            for t, _f in list(self._upper_points) + list(self._lower_points)
            if t is not None and np.isfinite(float(t))
        ]
        if not times:
            return None
        return min(times), max(times)

    def _default_labels(
        self,
        mode: str,
        *,
        for_figure: bool,
        span: tuple[float, float] | None = None,
    ) -> tuple[str, str, str]:
        if mode == "bvr":
            x_label = "Shock Height (Rₛ)" if for_figure else "Shock Height (R<sub>s</sub>)"
            return f"{self.filename}_Magnetic_Field_vs_Shock_Height", x_label, "Magnetic Field (G)"
        title = f"{self.filename}_Type_II_Band_Splitting"
        span = span if span is not None else self._points_time_span()
        if span is not None and self._uses_ut_axis():
            title = f"{self.filename} Type II band-splitting {self._ut_clock(span[0])}–{self._ut_clock(span[1])} UT"
        x_label = "Time [UT]" if self._uses_ut_axis() else "Time (s)"
        return title, x_label, "Frequency (MHz)"

    def _resolved_labels(
        self,
        mode: str,
        *,
        for_figure: bool = False,
        style: dict[str, Any] | None = None,
        span: tuple[float, float] | None = None,
    ) -> tuple[str, str, str]:
        """Title, x label and y label: the custom text from the settings, else the default."""
        src = style if style is not None else self._current_plot_style
        prefix = "bvr" if mode == "bvr" else "spectrum"
        defaults = self._default_labels(mode, for_figure=for_figure, span=span)
        keys = (f"{prefix}_title", f"{prefix}_x_label", f"{prefix}_y_label")
        return tuple(str((src or {}).get(key) or "").strip() or default for key, default in zip(keys, defaults))

    def _screen_labels(self, mode: str, style: dict[str, Any] | None = None) -> tuple[str, str, str]:
        """The labels as the plot shows them: custom text is escaped, the defaults may hold markup."""
        src = style if style is not None else self._current_plot_style
        prefix = "bvr" if mode == "bvr" else "spectrum"
        defaults = self._default_labels(mode, for_figure=False)
        keys = (f"{prefix}_title", f"{prefix}_x_label", f"{prefix}_y_label")
        out = []
        for key, default in zip(keys, defaults):
            custom = str((src or {}).get(key) or "").strip()
            out.append(html.escape(custom) if custom else default)
        return tuple(out)

    def _label_defaults_for_settings(self) -> dict[str, str]:
        spectrum = self._default_labels("spectrum", for_figure=True)
        bvr = self._default_labels("bvr", for_figure=True)
        return dict(zip(TYPE_II_PLOT_STYLE_TEXT_FIELDS, (*spectrum, *bvr)))

    # --- Zoom ------------------------------------------------------------------

    @staticmethod
    def _normalize_view(raw) -> dict[str, list[float]] | None:
        if not isinstance(raw, dict):
            return None
        try:
            xlim = [float(v) for v in raw.get("xlim")]
            ylim = [float(v) for v in raw.get("ylim")]
        except (TypeError, ValueError):
            return None
        if len(xlim) != 2 or len(ylim) != 2 or not np.all(np.isfinite(xlim + ylim)):
            return None
        if xlim[0] == xlim[1] or ylim[0] == ylim[1]:
            return None
        return {"xlim": sorted(xlim), "ylim": sorted(ylim)}

    def _on_view_changed_manually(self, *_args) -> None:
        if self._plot_mode != "spectrum":
            return
        self._view_auto = False
        self._restore_view_pending = False

    def _current_view(self) -> dict[str, list[float]] | None:
        """The spectrum zoom to keep, or None when the whole spectrum is shown."""
        if self._view_auto:
            return None
        if self._plot_mode == "spectrum" and self.plot_item is not None and not self._restore_view_pending:
            try:
                (x0, x1), (y0, y1) = self.plot_item.vb.viewRange()
                return self._normalize_view({"xlim": [x0, x1], "ylim": [y0, y1]}) or self._view_range
            except Exception:
                return self._view_range
        return self._view_range

    def _apply_view_after_refresh(self) -> None:
        if self.plot_item is None:
            return
        if self._plot_mode == "bvr" or self._view_auto:
            self.plot_item.enableAutoRange()
            return
        if self._restore_view_pending and self._view_range:
            self.plot_item.vb.setRange(
                xRange=self._view_range["xlim"],
                yRange=self._view_range["ylim"],
                padding=0.0,
            )
            self._restore_view_pending = False
        # Otherwise the user's zoom stays as it is while points are added.

    def _reset_view(self) -> None:
        self._view_auto = True
        self._view_range = None
        self._restore_view_pending = False
        if self.plot_item is not None:
            self.plot_item.enableAutoRange()
            self.plot_item.autoRange()
        self.status.showMessage(tr("Showing the whole spectrum."), 2500)

    def _on_mouse_mode_toggled(self, button, checked: bool) -> None:
        if not checked or self.plot_item is None:
            return
        view_box = self.plot_item.vb
        for item in (self.upper_scatter_item, self.lower_scatter_item):
            item.movable = button is self.add_points_button
        if button is self.zoom_box_button:
            view_box.setMouseMode(pg.ViewBox.RectMode)
            self.status.showMessage(tr("Drag a rectangle around the bands to zoom in. Reset View shows the whole spectrum."))
        else:
            view_box.setMouseMode(pg.ViewBox.PanMode)
            if button is self.pan_button:
                self.status.showMessage(tr("Drag to move the view; the wheel zooms."), 3000)

    # --- Named sessions ---------------------------------------------------------

    def _run_label(self, run: dict[str, Any]) -> str:
        """``A1f · f₀ 121.4 MHz · 1080 km/s · fold 2``"""
        parts = [str(run.get("name") or tr("Session"))]
        shock = dict(run.get("shock_summary") or {})
        start_freq = self._safe_float_value(shock.get("start_freq_mhz"))
        if start_freq is not None:
            parts.append(f"f₀ {start_freq:.1f} MHz")
        speed = self._safe_float_value(shock.get("avg_shock_speed_km_s"))
        if speed is not None:
            parts.append(f"{speed:.0f} km/s")
        parts.append(tr("fold {fold}").format(fold=int(run.get("fold", 1) or 1)))
        return joined(" · ", parts)

    def _named_sessions(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._run_registry.get("sessions") or []]

    def _session_name(self, session_id: Any) -> str:
        for item in self._named_sessions():
            if str(item.get("id")) == str(session_id or ""):
                return str(item.get("name") or "")
        return ""

    def _selected_run(self) -> dict[str, Any] | None:
        """The session that supplies the shock speed."""
        return source_session(self._run_registry, self._named_sessions())

    def _selected_run_id(self) -> str:
        run = self._selected_run()
        return str(run.get("id")) if run else ""

    def _refresh_run_combos(self) -> None:
        sessions = self._named_sessions()
        assignment = dict(self._run_registry.get("analyzer_assignment") or {})
        self._syncing_runs = True
        try:
            for band, combo in (("upper", self.upper_run_combo), ("lower", self.lower_run_combo)):
                combo.clear()
                combo.addItem(tr("(none)"), "")
                for item in sessions:
                    combo.addItem(self._run_label(item), str(item.get("id")))
                chosen = str(assignment.get(band) or "")
                index = combo.findData(chosen)
                if chosen and index < 0:
                    # The session is still there but has no complete Analyzer result now.
                    combo.addItem(tr("(a session without an Analyzer result)"), chosen)
                    index = combo.count() - 1
                combo.setCurrentIndex(index if index >= 0 else 0)
                combo.setEnabled(bool(sessions) or bool(chosen))
                combo.setToolTip(
                    combo.currentText() if sessions else tr("Run the Analyzer on a named analysis session first.")
                )
            source = str(self._run_registry.get("analyzer_source_band") or "upper")
            self.source_band_combo.setCurrentIndex(1 if source == "lower" else 0)
            self.source_band_combo.setEnabled(bool(sessions))
        finally:
            self._syncing_runs = False

    def _on_run_choice_changed(self, _index: int) -> None:
        if getattr(self, "_syncing_runs", False):
            return
        before = self._selected_run_id()
        old = dict(self._run_registry.get("analyzer_assignment") or {})
        new = {
            "upper": str(self.upper_run_combo.currentData() or "") or None,
            "lower": str(self.lower_run_combo.currentData() or "") or None,
        }
        self._run_registry["analyzer_assignment"] = new
        self._run_registry["analyzer_source_band"] = str(self.source_band_combo.currentData() or "upper")
        self._session_choice_made |= {(self._active_event_id, band) for band in new if new[band] != old.get(band)}
        for combo in (self.upper_run_combo, self.lower_run_combo):
            combo.setToolTip(combo.currentText())
        # A choice that only names a lane leaves results from an earlier method alone.
        if self._selected_run_id() != before or self._state not in (EARLIER_METHOD, OUTDATED):
            self._follow_inputs()
        self._show_results()
        self._emit_session_changed()

    def _take_sessions(self, type_ii: dict[str, Any]) -> None:
        """The named sessions offered by the main window, with their current Analyzer results."""
        self._run_registry["sessions"] = [dict(item) for item in (type_ii.get("sessions") or []) if isinstance(item, dict)]
        self._active_session_id = str(type_ii.get("active_session_id") or "")

    def _preselect_sessions(self) -> list[str]:
        """Choose the session of a band when only one fits its points; the user's own choice stands."""
        event = self._working_event_state()
        assignment = dict(self._run_registry.get("analyzer_assignment") or {})
        sessions = self._named_sessions()
        chosen = []
        for band in ("upper", "lower"):
            if assignment.get(band) or (self._active_event_id, band) in self._session_choice_made:
                continue
            match = matching_session(event, band, sessions)
            if match and match not in assignment.values():
                assignment[band] = match
                text = tr("{name} for the upper band") if band == "upper" else tr("{name} for the lower band")
                chosen.append(text.format(name=self._session_name(match)))
        if chosen:
            self._run_registry["analyzer_assignment"] = assignment
            self._refresh_run_combos()
        return chosen

    # --- Events -----------------------------------------------------------------

    def _event_index(self, event_id: str) -> int | None:
        for index, event in enumerate(self._events):
            if str(event.get("id")) == str(event_id or ""):
                return index
        return None

    def _active_event(self) -> dict[str, Any] | None:
        index = self._event_index(self._active_event_id)
        return self._events[index] if index is not None else None

    def _active_event_name(self) -> str:
        event = self._active_event()
        return str((event or {}).get("name") or "")

    def _event_names(self) -> list[str]:
        return [str(event.get("name") or "") for event in self._events]

    def _working_event_state(self) -> dict[str, Any]:
        """The active event as held in the window's working fields."""
        event = dict(self._active_event() or {})
        upper_t, upper_f = self._points_to_arrays(self._upper_points)
        lower_t, lower_f = self._points_to_arrays(self._lower_points)
        event.update(
            {
                "id": self._active_event_id,
                "upper": {"time_seconds": upper_t, "freqs": upper_f},
                "lower": {"time_seconds": lower_t, "freqs": lower_f},
                "upper_fit": self._compact_fit_state(self._upper_fit) or None,
                "lower_fit": self._compact_fit_state(self._lower_fit) or None,
                "results": dict(self._results or {}),
                "analyzer_assignment": dict(self._run_registry.get("analyzer_assignment") or {}),
                "analyzer_source_band": str(self._run_registry.get("analyzer_source_band") or "upper"),
                "density_band": normalize_type_ii_density_band(self.density_band_combo.currentData()),
            }
        )
        inputs = self._analysis_inputs_from_context()
        event["analysis_inputs"] = inputs
        event["fold"] = int(inputs.get("fold", 1) or 1)
        return event

    def _store_active_event(self) -> None:
        if self._attempt is not None:
            return  # The points on show are an attempt; the event is already stored.
        index = self._event_index(self._active_event_id)
        if index is not None:
            self._events[index] = self._working_event_state()

    def _all_events(self) -> list[dict[str, Any]]:
        """Every event, the active one as on show."""
        self._store_active_event()
        return [deepcopy(event) for event in self._events]

    @staticmethod
    def _event_points(event: dict[str, Any], band: str) -> list[tuple[float, float]]:
        block = dict(event.get(band) or {})
        times = np.asarray(block.get("time_seconds") if block.get("time_seconds") is not None else [], dtype=float).reshape(-1)
        freqs = np.asarray(block.get("freqs") if block.get("freqs") is not None else [], dtype=float).reshape(-1)
        if times.size != freqs.size:
            return []
        return list(zip(times.tolist(), freqs.tolist()))

    def _load_event(self, event: dict[str, Any] | None) -> None:
        """Make ``event`` the one being worked on."""
        event = dict(event or {})
        self._active_event_id = str(event.get("id") or "")
        self._upper_points = self._event_points(event, "upper")
        self._lower_points = self._event_points(event, "lower")
        self._upper_fit = self._compact_fit_state(event.get("upper_fit")) or None
        self._lower_fit = self._compact_fit_state(event.get("lower_fit")) or None
        assignment = dict(event.get("analyzer_assignment") or {})
        self._run_registry["analyzer_assignment"] = {
            "upper": str(assignment.get("upper") or "") or None,
            "lower": str(assignment.get("lower") or "") or None,
        }
        self._run_registry["analyzer_source_band"] = (
            "lower" if str(event.get("analyzer_source_band") or "upper") == "lower" else "upper"
        )
        speed_mode = self._normalize_speed_mode((event.get("analysis_inputs") or {}).get("speed_mode"))
        for combo, index in (
            (self.speed_mode_combo, 1 if speed_mode == "average" else 0),
            (self.density_band_combo, 1 if event.get("density_band") == "upper" else 0),
        ):
            blocked = combo.blockSignals(True)
            try:
                combo.setCurrentIndex(index)
            finally:
                combo.blockSignals(blocked)
        self._results = dict(event.get("results") or {})
        self._profile = None
        self._message = ""
        self._fitted_points = {band: list(self._band_points(band)) for band in ("upper", "lower")}
        self._state = results_state(self._working_event_state(), self._named_sessions())
        if self._state in (EARLIER_METHOD, OUTDATED):
            # Shown as saved; the user decides when to recalculate.
            return
        if self._preselect_sessions():
            # Tell the main window once it listens again.
            self._preselect_timer.start(0)
        self._follow_inputs()

    # --- Results ----------------------------------------------------------------

    def _is_manual(self) -> bool:
        return self._fit_mode == "manual"

    def _waiting_message(self) -> str:
        """With manual fitting: the next step before there are results."""
        missing = [band for band in ("upper", "lower") if len(self._band_points(band)) < 2]
        if missing:
            return {
                ("upper",): tr("Pick at least two points on the upper band."),
                ("lower",): tr("Pick at least two points on the lower band."),
            }.get(tuple(missing), tr("Pick at least two points on the upper and the lower band."))
        if self._upper_fit and self._lower_fit:
            return tr("Press Calculate to get the results.")
        return tr("Press Fit to fit the bands, or Calculate to fit them and get the results.")

    def _fit_bands(self, bands) -> list[str]:
        """Fit only, without results; the bands that were fitted."""
        out = evaluate_event(self._working_event_state(), self._named_sessions())
        done = []
        for band in bands:
            fit = out[f"{band}_fit"]
            setattr(self, f"_{band}_fit", fit)
            if fit:
                done.append(band)
                self._fitted_points[band] = list(self._band_points(band))
        if not has_results(self._results):
            failed = [band for band in bands if band not in done]
            self._message = backend_text(out["message"]) if failed else self._waiting_message()
        return done

    def _follow_points(self) -> None:
        """The points changed. With manual fitting, what no longer belongs to them is dropped."""
        if not self._is_manual():
            self._recalculate()
            return
        stale = [band for band in ("upper", "lower") if self._fitted_points.get(band, []) != self._band_points(band)]
        for band in stale:
            setattr(self, f"_{band}_fit", None)
        if stale or not has_results(self._results):
            self._results, self._profile, self._state = {}, None, NO_RESULTS
            self._message = self._waiting_message()

    def _follow_inputs(self) -> None:
        """The session or an option changed. Results already asked for follow; none are made unasked."""
        if not self._is_manual() or has_results(self._results):
            self._recalculate()
            return
        self._profile = None
        self._message = self._waiting_message()
        # The time origin of the fits comes from the session.
        fitted = [band for band in ("upper", "lower") if self._band_fit(band)]
        if fitted:
            self._fit_bands(fitted)

    @staticmethod
    def _chosen_sessions_text(chosen: list[str]) -> str:
        return tr("Chose session {sessions}; change it under Sessions.").format(sessions=tr(" and ").join(chosen))

    def _fit_now(self) -> None:
        bands = [band for band in ("upper", "lower") if len(self._band_points(band)) >= 2]
        if not bands:
            self.status.showMessage(tr("Pick at least two points on a band first."), 4000)
            return
        done = self._fit_bands(bands)
        self._show_results()
        fitted = {
            ("upper",): tr("Fitted the upper band."),
            ("lower",): tr("Fitted the lower band."),
            ("upper", "lower"): tr("Fitted the upper and the lower band."),
        }
        self.status.showMessage(fitted.get(tuple(done), self._message), 4000)
        self._emit_session_changed()

    def _calculate(self) -> None:
        """Fits and results from the points as they are; also redoes results of an earlier method."""
        chosen = self._preselect_sessions()
        self._recalculate()
        self._show_results()
        if has_results(self._results):
            text = tr("Calculated {name}.").format(name=self._active_event_name())
            if chosen:
                text += " " + self._chosen_sessions_text(chosen)
            self.status.showMessage(text, 5000)
        else:
            self.status.showMessage(self._message, 5000)
        self._emit_session_changed()

    def _fit_waiting_events(self) -> None:
        """Automatic fitting: also the events not on show that were still waiting for Calculate."""
        sessions = self._named_sessions()
        self._events = [
            event if str(event.get("id")) == self._active_event_id else refresh_event(event, sessions)
            for event in self._events
        ]

    def _on_fit_mode_changed(self, _index: int) -> None:
        self._fit_mode = normalize_type_ii_fit_mode(self.fit_mode_combo.currentData())
        _make_settings().setValue(FIT_MODE_SETTING, self._fit_mode)
        if self._is_manual():
            self.status.showMessage(tr("Manual fitting: press Fit and Calculate when the points are ready."), 5000)
        else:
            self._fit_waiting_events()
            if self._state not in (EARLIER_METHOD, OUTDATED):
                self._recalculate()
            self.status.showMessage(tr("Automatic fitting: the results follow the points."), 5000)
        self._show_results()
        self._emit_session_changed()

    def _recalculate(self) -> None:
        """Fits, results and the B-versus-R profile of the event being worked on."""
        out = evaluate_event(self._working_event_state(), self._named_sessions())
        self._upper_fit = out["upper_fit"]
        self._lower_fit = out["lower_fit"]
        self._results = out["results"]
        self._profile = out["profile"]
        self._message = backend_text(out["message"])
        if has_results(self._results) and self._message and not self._named_sessions():
            self._message = tr("Run the Analyzer on one of the bands to get V_A and B.")
        self._state = CURRENT if has_results(self._results) else NO_RESULTS
        self._fitted_points = {band: list(self._band_points(band)) for band in ("upper", "lower")}

    def _show_results(self) -> None:
        """Bring the graph and the panel up to date with the current results."""
        self._refresh_plot()
        self._update_fit_labels()
        self._update_analysis_input_labels()
        self._update_result_labels()
        self._sync_controls()

    def _show_event(self) -> None:
        """Show the event being worked on, in every control."""
        self._refresh_event_combo()
        self._refresh_run_combos()
        self._show_results()

    def _on_option_changed(self, _index: int) -> None:
        """Another shock speed or density band: the results follow."""
        self._follow_inputs()
        self._show_results()
        self._emit_session_changed()

    def _ensure_event(self) -> None:
        if self._events:
            if self._event_index(self._active_event_id) is None:
                self._active_event_id = str(self._events[0].get("id"))
            return
        event = empty_type_ii_event(name="Event 1", index=0)
        self._events = [event]
        self._load_event(event)

    def _refresh_event_combo(self) -> None:
        self._syncing_events = True
        try:
            self.event_combo.clear()
            for event in self._events:
                self.event_combo.addItem(str(event.get("name") or "Event"), str(event.get("id")))
            index = self.event_combo.findData(self._active_event_id)
            self.event_combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self._syncing_events = False
        self.delete_event_button.setEnabled(bool(self._events))
        self.new_event_button.setEnabled(len(self._events) < TYPE_II_EVENT_LIMIT)
        name = self._active_event_name()
        self.setWindowTitle(tr("Type II Band-splitting — {name}").format(name=name) if name else tr("Type II Band-splitting"))

    def _after_event_change(self, message: str) -> None:
        self._show_event()
        if message:
            self.status.showMessage(message, 3500)
        self._emit_session_changed()

    def _switch_event(self, event_id: str) -> None:
        if not event_id or event_id == self._active_event_id:
            return
        index = self._event_index(event_id)
        if index is None:
            return
        self._store_active_event()
        self._load_event(self._events[index])
        self._after_event_change(tr("Working on {active_event_name}.").format(active_event_name=self._active_event_name()))

    def _on_event_combo_changed(self, _index: int) -> None:
        if self._syncing_events:
            return
        self._switch_event(str(self.event_combo.currentData() or ""))

    def _new_event(self, name: str | None = None) -> bool:
        if len(self._events) >= TYPE_II_EVENT_LIMIT:
            return False
        default = next_default_name(self._event_names(), prefix="Event ")
        if name is None:
            name = ask_name(self, tr("New Event"), tr("Name of the band-splitting event (any text, for example B1/B2):"))
            if name is None:
                return False
        self._store_active_event()
        event = empty_type_ii_event(name=unique_name(name, self._event_names(), default=default), index=len(self._events))
        self._events.append(event)
        self._results = {}
        self._load_event(event)
        self._after_event_change(tr("Started {name}. Choose its sessions and pick its lanes.").format(name=event['name']))
        return True

    def _rename_event(self, name: str | None = None) -> bool:
        event = self._active_event()
        if event is None:
            return False
        if name is None:
            name = ask_name(self, tr("Rename Event"), tr("New name of the event:"), text=str(event.get("name") or ""))
            if name is None:
                return False
        others = [str(item.get("name") or "") for item in self._events if item is not event]
        event["name"] = unique_name(name, others, default=str(event.get("name") or "Event"))
        self._after_event_change(tr("Renamed the event to {name}.").format(name=event['name']))
        return True

    def _delete_event(self, *, confirm: bool = True) -> bool:
        index = self._event_index(self._active_event_id)
        if index is None:
            return False
        name = self._active_event_name()
        if confirm:
            answer = QMessageBox.question(
                self,
                tr("Delete Event"),
                tr("Delete {name} with its picked points, fits and results?").format(name=name),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        self._undo.pop(str(self._active_event_id), None)
        self._events.pop(index)
        if not self._events:
            self._ensure_event()
        else:
            self._load_event(self._events[min(index, len(self._events) - 1)])
        self._after_event_change(tr("Deleted {name}.").format(name=name))
        return True

    def _lane_label(self, event: dict[str, Any], band: str) -> str:
        """A lane's name on the graph: its event and band, as "A1-Upper Band"."""
        return f"{event.get('name') or 'Event'}-{band.capitalize()} Band"

    def _events_with_results(self) -> list[dict[str, Any]]:
        """The events to export; results whose session has changed since are left out."""
        sessions = self._named_sessions()
        return [event for event in self._all_events() if results_state(event, sessions) in (CURRENT, EARLIER_METHOD)]

    def _events_with_points(self) -> list[dict[str, Any]]:
        return [
            event
            for event in self._all_events()
            if self._event_points(event, "upper") or self._event_points(event, "lower")
        ]

    # --- Colormap ---------------------------------------------------------------

    def _effective_cmap(self):
        """This window's colormap: its own choice, else the main window's."""
        name = normalize_cmap_name((getattr(self, "_current_plot_style", None) or {}).get("cmap"))
        if name:
            try:
                return colormaps.get_cmap(name)
            except Exception:
                pass
        return self.cmap

    def _sync_cmap_combo(self) -> None:
        name = normalize_cmap_name(self._plot_style.get("cmap"))
        blocked = self.cmap_combo.blockSignals(True)
        try:
            index = self.cmap_combo.findData(name)
            if index < 0 and name:
                self.cmap_combo.addItem(name, name)
                index = self.cmap_combo.count() - 1
            self.cmap_combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self.cmap_combo.blockSignals(blocked)

    def _on_cmap_changed(self, _index: int) -> None:
        name = normalize_cmap_name(self.cmap_combo.currentData())
        self._plot_style["cmap"] = name
        self._current_plot_style["cmap"] = name
        if self._settings_dialog is not None:
            self._settings_dialog.load_applied_style(self._plot_style)
        self._refresh_plot()
        self.status.showMessage(tr("Colormap: {name}.").format(name=name or tr("same as the main window")), 2500)
        self._emit_session_changed()

    # --- Lanes of the other events, names and intervals on the spectrum ---------

    def _clear_event_overlays(self) -> None:
        for _signature, item in self._overlay_items.values():
            self.plot_item.removeItem(item)
        self._overlay_items = {}

    def _draw_event_overlays(self) -> None:
        """The other events' lanes (faded), lane names and interval lines, as the annotations ask.

        Items are kept between calls and changed only when what they show did:
        adding a point redraws one label, not every event.
        """
        if self.plot_item is None or pg is None:
            return
        if self._plot_mode != "spectrum" or self._attempt is not None:
            self._clear_event_overlays()
            return
        style = self._current_plot_style
        show_names = bool(style.get("annotate_names", True))
        show_fits = bool(style.get("annotate_fits", True))
        show_intervals = bool(style.get("annotate_intervals", False))
        wanted: set[tuple] = set()

        def _show(key: tuple, signature: tuple, create, update) -> None:
            wanted.add(key)
            known = self._overlay_items.get(key)
            if known is not None and known[0] == signature:
                return
            item = known[1] if known is not None else create()
            update(item)
            if known is None:
                self.plot_item.addItem(item)
            self._overlay_items[key] = (signature, item)

        self._store_active_event()
        for event in self._events:
            event_id = str(event.get("id"))
            active = event_id == self._active_event_id
            color = QColor(str(event.get("color") or "#ffffff"))
            faded = QColor(color)
            faded.setAlpha(110)
            for band in ("upper", "lower"):
                points = self._event_points(event, band)
                if not points:
                    continue
                if not active and show_fits:
                    lane = (tuple(points), color.name())

                    def _update_points(item, points=points, color=color, faded=faded):
                        arr = np.asarray(points, dtype=float)
                        item.setData(x=arr[:, 0], y=arr[:, 1], pen=pg.mkPen(color, width=1.0), brush=pg.mkBrush(faded))

                    _show((event_id, band, "points"), lane, lambda: pg.ScatterPlotItem(size=6, pxMode=True), _update_points)
                    fit = dict(event.get(f"{band}_fit") or {})
                    curve = self._fit_samples(points, fit)
                    if curve is not None:
                        pen = pg.mkPen(faded, width=1.6, style=Qt.PenStyle.DashLine)
                        _show(
                            (event_id, band, "fit"),
                            (*lane, fit.get("a"), fit.get("b"), fit.get("t0_s")),
                            lambda: pg.PlotCurveItem(antialias=True),
                            lambda item, curve=curve, pen=pen: item.setData(curve[0], curve[1], pen=pen),
                        )
                if show_names:
                    first = min(points, key=lambda point: point[0])
                    label_color = QColor(style.get(f"{band}_line_color", "#ffffff") if active else color)
                    if not active:
                        label_color.setAlpha(190)
                    text = self._lane_label(event, band)

                    def _update_name(item, text=text, label_color=label_color, first=first):
                        item.setText(text, color=label_color)
                        item.setPos(float(first[0]), float(first[1]))

                    _show(
                        (event_id, band, "name"),
                        (text, label_color.rgba(), first),
                        lambda: pg.TextItem(anchor=(1.05, 0.5), fill=pg.mkBrush(12, 16, 24, 170)),
                        _update_name,
                    )
            if show_intervals:
                results = dict(event.get("results") or {})
                for key in ("start_time_s", "end_time_s"):
                    value = self._safe_float_value(results.get(key))
                    if value is None or not np.isfinite(value):
                        continue
                    pen = pg.mkPen(color, width=1.2, style=Qt.PenStyle.DashLine)
                    _show(
                        (event_id, key),
                        (value, color.name()),
                        lambda pen=pen: pg.InfiniteLine(angle=90, pen=pen),
                        lambda item, value=value, pen=pen: (item.setPos(value), item.setPen(pen)),
                    )
        for key in [key for key in self._overlay_items if key not in wanted]:
            self.plot_item.removeItem(self._overlay_items.pop(key)[1])
        self._place_lane_names()

    def _place_lane_names(self, *_args) -> None:
        """Names go left of their lane; where the view has no room for them there, above or below its start."""
        if self.plot_item is None or self._plot_mode != "spectrum":
            return
        box = self.plot_item.vb
        left = box.viewRange()[0][0]
        per_pixel = abs(box.viewPixelSize()[0])
        for key, (_signature, item) in self._overlay_items.items():
            if key[-1] != "name":
                continue
            fits = item.pos().x() - left >= (item.boundingRect().width() + 8.0) * per_pixel
            anchor = (1.05, 0.5) if fits else (0.0, 1.35 if key[1] == "upper" else -0.35)
            if (item.anchor.x(), item.anchor.y()) != anchor:
                item.setAnchor(anchor)

    @staticmethod
    def _fit_samples(points: list[tuple[float, float]], fit: dict[str, Any] | None) -> tuple[np.ndarray, np.ndarray] | None:
        if not fit or not points:
            return None
        times = np.asarray([point[0] for point in points], dtype=float)
        t0 = float(fit.get("t0_s") or 0.0)
        valid = times[np.isfinite(times) & (times > t0)]
        if valid.size < 2:
            return None
        xs = np.linspace(float(np.min(valid)), float(np.max(valid)), 400)
        return xs, np.asarray(fit_frequency(fit, xs), dtype=float)

    # --- Export ---------------------------------------------------------------

    def _bvr_profile_for(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """B versus R of an event; None for results from an earlier method until they are updated."""
        if str(event.get("id")) == self._active_event_id:
            return self._profile
        sessions = self._named_sessions()
        if results_state(event, sessions) != CURRENT:
            return None
        return evaluate_event(event, sessions)["profile"]

    # --- The same lanes picked again ------------------------------------------------

    def _repeat_count(self) -> int:
        """The repeated attempts saved with the event on show."""
        return len((self._active_event() or {}).get("repeat_picks") or [])

    def _start_attempt(self) -> None:
        """Hide the event's points and results, and pick both bands again."""
        if self._attempt is not None or self._state != CURRENT:
            return
        if self._plot_mode != "spectrum":
            self.bvr_button.setChecked(False)
        self._store_active_event()
        self._attempt = {"undo": self._undo.pop(self._active_event_id, [])}
        self._clear_attempt_points()
        self._set_active_band("upper")
        self.add_points_button.setChecked(True)
        self._show_results()

    def _clear_attempt_points(self) -> None:
        self._undo.pop(self._active_event_id, None)
        self._upper_points, self._lower_points = [], []
        self._upper_fit = self._lower_fit = None
        self._results, self._profile, self._state = {}, None, NO_RESULTS
        self._fitted_points = {}
        self._message = ""

    def _save_attempt(self) -> None:
        if self._attempt is None:
            return
        state = self._working_event_state()
        out = evaluate_event(state, self._named_sessions())
        if not has_results(out["results"]):
            self._attempt["reason"] = backend_text(out["message"]) or tr("These points give no result yet.")
            self._sync_controls()
            return
        event = self._active_event()
        picks = list(event.get("repeat_picks") or [])
        picks.append({band: {key: np.asarray(state[band][key], dtype=float).tolist() for key in ("time_seconds", "freqs")}
                      for band in ("upper", "lower")})
        event["repeat_picks"] = picks[:TYPE_II_REPEAT_LIMIT]
        done = len(event["repeat_picks"]) + 1
        if done < MIN_ATTEMPTS:
            # The next one starts at once; its picks must not see this one either.
            self._attempt.pop("reason", None)
            self._clear_attempt_points()
            self._set_active_band("upper")
            self.add_points_button.setChecked(True)
            self._show_results()
            self.status.showMessage(tr("Saved attempt {done}. Pick both bands once more.").format(done=done), 6000)
        else:
            self._end_attempt()
            self._show_results()
            self.status.showMessage(tr("Saved attempt {done}. The spread is under Repeat Picks.").format(done=done), 6000)
        self._emit_session_changed()

    def _cancel_attempt(self) -> None:
        if self._attempt is None:
            return
        self._end_attempt()
        self._show_results()
        self.status.showMessage(tr("Dropped the attempt; your points and results are back."), 5000)

    def _end_attempt(self) -> None:
        """Bring the event's own points and results back."""
        attempt, self._attempt = self._attempt, None
        self.pan_button.setChecked(True)
        self._load_event(self._active_event())
        self._undo[self._active_event_id] = list((attempt or {}).get("undo") or [])

    def _remove_attempt(self) -> None:
        event = self._active_event()
        picks = list((event or {}).get("repeat_picks") or [])
        if self._attempt is not None or not picks:
            return
        picks.pop()
        event["repeat_picks"] = picks
        self._show_results()
        self.status.showMessage(tr("Removed the last repeated attempt."), 4000)
        self._emit_session_changed()

    def _update_repeat_panel(self) -> None:
        """Repeat Picks, filled in only while it is open."""
        if not is_group_expanded(self.repeat_box):
            return
        if self._attempt is not None:
            ready = all(len(self._band_points(band)) >= 2 for band in ("upper", "lower"))
            self.repeat_panel.show_attempt(
                self._repeat_count() + 2, can_save=ready, reason=str(self._attempt.pop("reason", ""))
            )
            return
        saved = self._repeat_count()
        repeats = repeatability(self._working_event_state(), self._named_sessions()) if saved else {}
        self.repeat_panel.show_idle(
            repeats, saved, ready=self._state == CURRENT, full=saved >= TYPE_II_REPEAT_LIMIT
        )

    def _sync_attempt_lock(self) -> None:
        """What would change or show the event stays out of reach while an attempt is being picked."""
        free = self._attempt is None
        for box in (self.event_panel, self.sessions_panel, self.options_panel):
            box.setEnabled(free)
        self.calculate_button.setEnabled(free)
        if not free:
            for button in (self.bvr_button, self.export_button):
                button.setEnabled(False)
        self.save_plot_button.setEnabled(free)

    def _model_comparison_for(self, event: dict[str, Any]) -> dict[str, Any]:
        """The event with every density model; {} without results or a session fit."""
        sessions = self._named_sessions()
        shown = None
        if not sessions:
            shown = type_ii_session_summary(self._session_context, session_id="shown", name="", color="")
        return model_comparison(event, sessions, session=shown)

    def _event_export_payload(self, event: dict[str, Any]) -> dict[str, Any]:
        assignment = dict(event.get("analyzer_assignment") or {})
        source = source_session(event, self._named_sessions())
        results = dict(event.get("results") or {})
        inputs = dict(event.get("analysis_inputs") or {})
        return {
            "event_name": str(event.get("name") or ""),
            "upper_session": self._session_name(assignment.get("upper")),
            "lower_session": self._session_name(assignment.get("lower")),
            "source_session": str(results.get("source_session_name") or (source or {}).get("name") or ""),
            "results": results,
            "analysis_inputs": inputs,
            "density_model": inputs.get("density_model"),
            "upper_fit": dict(self._compact_fit_state(event.get("upper_fit"))),
            "lower_fit": dict(self._compact_fit_state(event.get("lower_fit"))),
            "upper_points": self._event_points(event, "upper"),
            "lower_points": self._event_points(event, "lower"),
            "bvr_profile": self._bvr_profile_for(event),
            "model_comparison": self._model_comparison_for(event),
            "repeatability": repeatability(event, self._named_sessions()),
        }

    def export_payload(self, scope: str = "all") -> dict[str, Any]:
        """Everything the Excel export writes, as plain data: one entry per event with results."""
        source_name = str((self._session_context.get("source") or {}).get("filename") or "")
        date = date_from_filename(self.filename)
        if date == "UNKNOWN" and source_name:
            date = date_from_filename(source_name)
        station = station_from_filename(self.filename)
        if station == "UNKNOWN" and source_name:
            station = station_from_filename(source_name)
        events = self._events_with_results()
        if scope == "active":
            events = [event for event in events if str(event.get("id")) == self._active_event_id]
        return {
            "filename": self.filename,
            "date": date,
            "station": station,
            "ut_start_sec": self.ut_start_sec,
            "events": [self._event_export_payload(event) for event in events],
        }

    def _ask_scope(self, title: str, text: str, *, default: str = "all") -> str:
        """"all" or "active", or "" when cancelled."""
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        all_button = box.addButton(tr("All Events"), QMessageBox.ButtonRole.AcceptRole)
        active_button = box.addButton(tr("Active Event ({active_event_name})").format(active_event_name=self._active_event_name()), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(active_button if default == "active" else all_button)
        box.exec()
        clicked = box.clickedButton()
        if clicked is all_button:
            return "all"
        if clicked is active_button:
            return "active"
        return ""

    def _ask_export_path(self, append: bool) -> str:
        if append:
            path, _ = QFileDialog.getOpenFileName(self, tr("Add to File"), "", DATA_EXPORT_OPEN_FILTER)
            return str(path or "")
        path, selected = QFileDialog.getSaveFileName(
            self,
            tr("Export Results"),
            f"{self.filename}_Type_II_Band_Splitting.xlsx",
            DATA_EXPORT_FILTERS,
        )
        return path_with_extension(str(path or ""), selected)

    def _export_results(self, path: str | None = None, *, append: bool = False, scope: str | None = None) -> bool:
        with_results = self._events_with_results()
        if not with_results:
            self.status.showMessage(tr("There are no results to export yet."), 4000)
            return False
        if path is None:
            ready = {str(event.get("id")) for event in with_results}
            skipped = [
                str(event.get("name") or "")
                for event in self._events
                if str(event.get("id")) not in ready and has_results(event.get("results"))
            ]
            dialog = TypeIIExportDialog(
                self,
                event_count=len(with_results),
                active_name=self._active_event_name(),
                active_ready=self._active_event_id in ready,
                note=tr("Left out because their session has changed: {skipped}. Press Calculate on them first.").format(skipped=', '.join(skipped)) if skipped else "",
            )
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            scope, append = dialog.scope(), dialog.append()
            path = self._ask_export_path(append)
        if not path:
            return False
        payload = self.export_payload(scope or "all")
        if not payload["events"]:
            self.status.showMessage(tr("The active event has no results to export."), 4000)
            return False
        try:
            written = write_type_ii_export(path, payload, append=append)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Failed"), tr("Could not write the results:\n{error}").format(error=exc))
            self.status.showMessage(tr("Export failed!"), 3000)
            return False
        count = len(payload["events"])
        names = ", ".join(os.path.basename(item) for item in written) or os.path.basename(path)
        text = (
            plural(count, tr("Results of {count} event appended to {names}"), tr("Results of {count} events appended to {names}"))
            if append
            else plural(count, tr("Results of {count} event saved to {names}"), tr("Results of {count} events saved to {names}"))
        )
        self.status.showMessage(text.format(count=count, names=names), 4000)
        return True

    def set_spectrum(
        self,
        spectrum_data,
        freqs,
        time_seconds,
        *,
        display_data=None,
        display_unit: str | None = None,
        cmap=None,
        frequency_step_mhz=None,
        display_levels=None,
        ut_start_sec=None,
    ) -> None:
        """Replace the dynamic spectrum on show, keeping the picked points and fits."""
        self.display_data = np.asarray(display_data if display_data is not None else spectrum_data, dtype=float).copy()
        self.freqs = np.asarray(freqs, dtype=float).reshape(-1)
        self.time_seconds = np.asarray(time_seconds, dtype=float).reshape(-1)
        if display_unit is not None:
            self.display_unit = str(display_unit or "Digits")
        if cmap is not None:
            self.cmap = cmap
        self.frequency_step_mhz = frequency_step_mhz
        self.display_levels = self._normalize_display_levels(display_levels)
        if ut_start_sec is not None:
            self.ut_start_sec = self._normalize_ut_start(ut_start_sec)
        self._data_version += 1
        self._sync_time_axis_combo()
        self._refresh_labels(force=True)
        self._refresh_plot()
        self._update_result_labels()

    def _graph_text(self, style: dict[str, Any]) -> GraphText:
        return GraphText(
            font_family=normalize_font_family(style.get("font_family") or ""),
            tick_size=float(style["tick_font_px"]),
            label_size=float(style["axis_label_font_px"]),
            title_size=float(style["title_font_px"]),
            title_bold=bool(style["title_bold"]),
            title_italic=bool(style["title_italic"]),
            axis_bold=bool(style["axis_bold"]),
            axis_italic=bool(style["axis_italic"]),
            ticks_bold=bool(style["ticks_bold"]),
            ticks_italic=bool(style["ticks_italic"]),
        )

    def _figure_events(self, scope: str, event_id: str | None) -> list[dict[str, Any]]:
        events = self._all_events()
        if event_id:
            return [event for event in events if str(event.get("id")) == str(event_id)]
        if scope == "all":
            drawn = [
                event
                for event in events
                if self._event_points(event, "upper") or self._event_points(event, "lower")
            ]
            return drawn or [event for event in events if str(event.get("id")) == self._active_event_id]
        return [event for event in events if str(event.get("id")) == self._active_event_id]

    @staticmethod
    def _span_of(events: list[dict[str, Any]]) -> tuple[float, float] | None:
        times = []
        for event in events:
            for band in ("upper", "lower"):
                for t, _f in TypeIIBandSplittingDialog._event_points(event, band):
                    if t is not None and np.isfinite(float(t)):
                        times.append(float(t))
        return (min(times), max(times)) if times else None

    def _annotations(self, style: dict[str, Any]) -> TypeIIAnnotations:
        return TypeIIAnnotations(
            names=bool(style.get("annotate_names", True)),
            fits=bool(style.get("annotate_fits", True)),
            results=bool(style.get("annotate_results", False)),
            intervals=bool(style.get("annotate_intervals", False)),
        )

    def origin_figure(self, scope: str | None = None, *, event_id: str | None = None, mode: str | None = None):
        """The graph on show, drawn with matplotlib as an OriginPro graph (Save Plot, project report).

        ``scope`` is "active" (the event being worked on, the default) or "all"
        (every event with picked points, each in its colour); ``event_id``
        draws that one event. ``mode`` is "spectrum" or "bvr" (default: the
        view on show). Keeps the lane colours, fonts, labels and annotations of
        the graph settings; the page, frame, ticks and legend are Origin's.
        Raises ValueError when the B versus R view has no valid profile.
        """
        scope = "all" if scope == "all" else "active"
        mode = mode or self._plot_mode
        style = self._normalize_plot_style(self._current_plot_style)
        text = self._graph_text(style)
        events = self._figure_events(scope, event_id)
        several = len(events) > 1
        annotations = self._annotations(style)

        if mode == "bvr":
            series = []
            for index, event in enumerate(events):
                profile = self._bvr_profile_for(event)
                if not profile:
                    continue
                heights = np.asarray(profile.get("heights_rs", []), dtype=float).reshape(-1)
                magnetic = np.asarray(profile.get("magnetic_field_g", []), dtype=float).reshape(-1)
                fit = dict(profile.get("fit") or {})
                if heights.size < 2 or magnetic.size < 2 or not fit:
                    continue
                a, b = float(fit["a"]), float(fit["b"])
                xs = np.linspace(float(np.min(heights)), float(np.max(heights)), 400)
                name = str(event.get("name") or "")
                color = str(event.get("color") or style["bvr_marker_color"])
                series.append(
                    BvrSeries(
                        name=name if several else "Magnetic field",
                        heights=heights,
                        magnetic=magnetic,
                        fit_x=xs,
                        fit_y=np.asarray(power_law(xs, a, b), dtype=float),
                        fit_label=power_law_label(a, b, prefix=f"{name} fit" if several else "Fit", symbol="B", variable="R"),
                        marker_color=color if several else style["bvr_marker_color"],
                        line_color=color if several else style["bvr_line_color"],
                        marker_size=0.75 * float(style["bvr_marker_size"]) if not several else 6.0,
                        line_width=0.75 * float(style["bvr_line_width"]),
                    )
                )
            if not series:
                raise ValueError("B versus R plotting requires a valid magnetic-field profile.")
            title, x_label, y_label = self._resolved_labels("bvr", for_figure=True, style=style)
            return type_ii_bvr_figure(
                series,
                names=annotations.names,
                fits=annotations.fits,
                title=title,
                x_label=x_label,
                y_label=y_label,
                text=text,
            )

        arr = np.asarray(self.display_data, dtype=float)
        freq_edges = frequency_edges(self.freqs, default_step=self.frequency_step_mhz or 1.0)
        time_edges = axis_edges(self.time_seconds, default_step=self._time_step_seconds())
        vmin, vmax = self._display_limits(arr)
        image = SpectrumImage(
            arr,
            (float(time_edges[0]), float(time_edges[-1]), float(freq_edges[-1]), float(freq_edges[0])),
            transparent_bad_cmap(self._effective_cmap()),
            (vmin, vmax) if vmin is not None and vmax is not None else None,
            f"Intensity [{self.display_unit}]",
        )
        figure_events = []
        for event in events:
            event_color = str(event.get("color") or "#000000")
            bands = []
            for band in ("upper", "lower"):
                points = self._event_points(event, band)
                bands.append(
                    BandTrace(
                        self._lane_label(event, band),
                        points,
                        self._fit_samples(points, event.get(f"{band}_fit")),
                        # One event keeps the lane colours of the settings; several
                        # are told apart by their own colour.
                        marker_color=event_color if several else style[f"{band}_marker_color"],
                        line_color=event_color if several else style[f"{band}_line_color"],
                        # The settings are screen pixels; matplotlib sizes are points.
                        marker_size=0.75 * float(style[f"{band}_marker_size"]),
                        line_width=0.75 * float(style[f"{band}_line_width"]),
                    )
                )
            results = dict(event.get("results") or {})
            results["by_speed"] = speed_values(results, event.get("analysis_inputs"))
            start = self._safe_float_value(results.get("start_time_s"))
            end = self._safe_float_value(results.get("end_time_s"))
            figure_events.append(
                TypeIIEvent(
                    str(event.get("name") or ""),
                    tuple(bands),
                    color=event_color if several else style["upper_line_color"],
                    results=results,
                    interval=(start, end) if start is not None and end is not None else None,
                )
            )
        title, x_label, y_label = self._resolved_labels(
            "spectrum", for_figure=True, style=style, span=self._span_of(events)
        )
        return type_ii_spectrum_figure(
            image,
            title=title,
            x_label=x_label,
            y_label=y_label,
            text=text,
            ut_start_sec=self.ut_start_sec if self._uses_ut_axis() else None,
            view=self._current_view(),
            events=figure_events,
            annotations=annotations,
            # One event keeps the legend it had before events; several are named beside their lanes.
            legend=not several,
        )

    def _save_plot(self, file_path: str | None = None, *, scope: str | None = None) -> bool:
        """Save the graph on show as an OriginPro-style figure; the window keeps its look."""
        if scope is None:
            scope = "active"
            if len(self._events_with_points()) > 1:
                scope = self._ask_scope(
                    tr("Save Plot"),
                    tr("Save the active event only, or every event on one graph?"),
                    default=self._save_scope,
                )
                if not scope:
                    return False
        if scope != self._save_scope:
            self._save_scope = scope
            self._emit_session_changed()
        ext = ""
        if file_path is None:
            name = self._default_export_name()
            if scope == "active" and len(self._events) > 1 and self._active_event_name():
                safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in self._active_event_name())
                name = f"{name}_{safe}"
            file_path, ext = pick_export_path(
                self,
                tr("Export Figure"),
                name,
                FIGURE_EXPORT_FILTERS,
                default_filter="PNG (*.png)",
            )
        if not file_path:
            return False

        if sys.platform.startswith("win") and file_path.lower().startswith("c:\\program files"):
            QMessageBox.warning(
                self,
                tr("Permission Denied"),
                tr("Windows does not allow saving files inside Program Files.\n"
                   "Please choose another folder such as Documents or Desktop.")
            )
            return False

        try:
            if not os.path.splitext(file_path)[1]:
                file_path = f"{file_path}.{self._normalize_export_extension(ext)}"
            save_figure(self.origin_figure(scope), file_path, tight=True)
            QMessageBox.information(self, tr("Export Complete"), tr("Plot saved:\n{file_path}").format(file_path=file_path))
            self.status.showMessage(tr("Export successful!"), 3000)
            return True
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Failed"), tr("Could not save file:\n{error}").format(error=exc))
            self.status.showMessage(tr("Export failed!"), 3000)
            return False

    @staticmethod
    def _safe_float_value(value) -> float | None:
        try:
            if value is None:
                return None
            return float(value)
        except Exception:
            return None

    @staticmethod
    def _normalize_speed_mode(value: Any) -> str:
        mode = str(value or "initial").strip().lower()
        return mode if mode in {"initial", "average"} else "initial"

    def _selected_speed_mode(self) -> str:
        return self._normalize_speed_mode(self.speed_mode_combo.currentData())

    def _analysis_inputs_from_context(self) -> dict[str, Any]:
        """The active event's Analyzer inputs: its chosen named session's result.

        Without named sessions (an older project, or the window opened on its
        own) they come from the Analyzer result on show.
        """
        context = dict(self._session_context or {})
        event = dict(self._active_event() or {})
        saved = dict(event.get("analysis_inputs") or (context.get("type_ii") or {}).get("analysis_inputs") or {})
        event.update(self._run_registry, analysis_inputs=dict(saved, speed_mode=self._selected_speed_mode()))
        analyzer = dict(context.get("analyzer") or {})
        shock = dict(analyzer.get("shock_summary") or {})
        return type_ii_event_inputs(
            event,
            sessions=self._named_sessions(),
            fallback_shock=dict(shock, density_model=analyzer.get("density_model"), t0_s=analyzer.get("t0_s")),
            fallback_fold=int(analyzer.get("fold") or shock.get("fold") or 1),
        )

    @staticmethod
    def _compact_fit_state(fit: dict[str, Any] | None) -> dict[str, Any]:
        src = dict(fit or {})
        if not src:
            return {}
        return {
            "a": float(src.get("a")),
            "b": float(src.get("b")),
            "std_errs": [
                float(v) if v is not None and np.isfinite(v) else None
                for v in list(src.get("std_errs") or [None, None])[:2]
            ],
            "r2": float(src.get("r2")) if src.get("r2") is not None else None,
            "rmse": float(src.get("rmse")) if src.get("rmse") is not None else None,
            "point_count": int(src.get("point_count", 0) or 0) or None,
            "cov": src.get("cov"),
            "t0_s": float(src.get("t0_s") or 0.0),
        }

    @staticmethod
    def _points_to_arrays(points: list[tuple[float, float]]) -> tuple[np.ndarray, np.ndarray]:
        if not points:
            return np.array([], dtype=float), np.array([], dtype=float)
        arr = np.asarray(points, dtype=float)
        return arr[:, 0].reshape(-1), arr[:, 1].reshape(-1)

    @staticmethod
    def _format_value(value, digits: int = 4, suffix: str = "") -> str:
        if value is None:
            return ""
        try:
            return f"{float(value):.{digits}f}{suffix}"
        except Exception:
            return ""

    @classmethod
    def _format_pm(cls, value, error, digits: int = 4, suffix: str = "") -> str:
        base = cls._format_value(value, digits)
        if not base:
            return "—"
        err = cls._format_value(error, digits)
        if err:
            return f"{base} ± {err}{suffix}"
        return f"{base}{suffix}"

    def _emit_session_changed(self) -> None:
        if self._suppress_emit:
            return
        try:
            self.sessionChanged.emit(self.session_state())
        except Exception:
            pass

    def session_state(self) -> dict:
        base = dict(self._session_context or {})
        events = self._all_events()
        # While an attempt is being picked, the event as it was stored.
        active = self._working_event_state() if self._attempt is None else dict(self._active_event() or {})
        ui_block = dict(base.get("ui") or {})
        return {
            "source": dict(base.get("source") or {}),
            "max_intensity": dict(base.get("max_intensity") or {}),
            "analyzer": dict(base.get("analyzer") or {}),
            "type_ii": {
                # The active event, for readers from before events.
                "upper": active["upper"],
                "lower": active["lower"],
                "upper_fit": active["upper_fit"] or {},
                "lower_fit": active["lower_fit"] or {},
                "analysis_inputs": active["analysis_inputs"],
                "fold": active["fold"],
                "results": active["results"],
                "analyzer_assignment": active["analyzer_assignment"],
                "analyzer_source_band": active["analyzer_source_band"],
                "density_band": active["density_band"],
                "events": events,
                "active_event_id": self._active_event_id,
                "sessions": self._named_sessions(),
                "active_session_id": self._active_session_id,
                "plot_style": dict(self._plot_style),
                "view_range": self._current_view(),
                "time_axis": self._time_axis_mode,
                "save_scope": self._save_scope,
                "fit_mode": self._fit_mode,
            },
            "ui": {
                "restore_max_window": bool(ui_block.get("restore_max_window", bool(base.get("max_intensity")))),
                "restore_analyzer_window": bool(ui_block.get("restore_analyzer_window", bool(base.get("analyzer")))),
                "restore_type_ii_window": True,
                "auto_outlier_cleaned": bool(ui_block.get("auto_outlier_cleaned", False)),
                "auto_removed_count": int(ui_block.get("auto_removed_count", 0) or 0),
            },
        }

    def restore_session(self, session: dict, *, emit_change: bool = True) -> None:
        if self._attempt is not None:
            self._end_attempt()
            self.status.showMessage(tr("The analysis changed, so the attempt being picked was dropped."), 6000)
        self._suppress_emit = True
        try:
            self._session_context = dict(session or {})
            type_ii = dict((session or {}).get("type_ii") or {})
            self._take_sessions(type_ii)
            events = [dict(event) for event in (type_ii.get("events") or []) if isinstance(event, dict)]
            if not events and self._has_legacy_points(type_ii):
                # A session normalized before events: its one analysis is the event.
                event = empty_type_ii_event(name="Event 1", index=0)
                for key in (
                    "upper", "lower", "upper_fit", "lower_fit", "analysis_inputs", "fold",
                    "results", "analyzer_assignment", "analyzer_source_band", "density_band",
                ):
                    if type_ii.get(key) is not None:
                        event[key] = type_ii.get(key)
                events = [event]
            self._events = events
            wanted = str(type_ii.get("active_event_id") or "")
            if self._event_index(wanted) is None:
                wanted = str(events[0].get("id")) if events else ""
            self._active_event_id = wanted
            self._ensure_event()
            if not self._is_manual() and normalize_type_ii_fit_mode(type_ii.get("fit_mode")) == "manual":
                # Saved with manual fitting, opened by a user who fits automatically.
                self._fit_waiting_events()
            self._load_event(self._active_event())
            if not getattr(self, "_ui_state_restored", False):
                # The zoom, time axis and save choice come from the saved session once,
                # when the window opens; later syncs from the other windows leave them alone.
                self._ui_state_restored = True
                mode = str(type_ii.get("time_axis") or "").strip().lower()
                self._time_axis_mode = mode if mode in {"ut", "seconds"} else ""
                self._sync_time_axis_combo()
                view = self._normalize_view(type_ii.get("view_range"))
                if view is not None:
                    self._view_range = view
                    self._view_auto = False
                    self._restore_view_pending = True
                self._save_scope = "active" if str(type_ii.get("save_scope") or "") == "active" else "all"
            self._plot_style = self._normalize_plot_style(type_ii.get("plot_style"))
            self._current_plot_style = dict(self._plot_style)
            self._sync_cmap_combo()
            if self._settings_dialog is not None:
                self._settings_dialog.load_applied_style(self._plot_style)

            self._apply_plot_theme()
            self._show_event()
        finally:
            self._suppress_emit = False
        if emit_change:
            self._emit_session_changed()

    @staticmethod
    def _has_legacy_points(type_ii: dict[str, Any]) -> bool:
        for band in ("upper", "lower"):
            block = dict(type_ii.get(band) or {})
            times = block.get("time_seconds")
            if times is not None and np.asarray(times).size > 0:
                return True
        return bool(type_ii.get("upper_fit") or type_ii.get("lower_fit"))

    def _on_active_band_changed(self, *_args) -> None:
        self._sync_controls()

    def _on_add_points_toggled(self, checked: bool) -> None:
        self.pick_button.setText(tr("Stop Picking") if checked else tr("Start Picking"))
        self.pick_button.setToolTip(
            tr("Stop adding points; clicks and drags then move the view (Esc).")
            if checked
            else tr("Click along the chosen band to add points.")
        )
        self._stop_shortcut.setEnabled(bool(checked))
        if checked:
            self.plot_widget.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self.status.showMessage(
                tr("Click along the upper band. Drag a point to move it; right-click one to delete "
                   "it. Press Stop Picking or Esc when you are done.")
                if self._active_band_key() == "upper"
                else tr("Click along the lower band. Drag a point to move it; right-click one to delete "
                        "it. Press Stop Picking or Esc when you are done.")
            )
        else:
            self.plot_widget.viewport().unsetCursor()

    def _note_picking(self) -> None:
        self._picking_when_pressed = self.add_points_button.isChecked()

    def _on_add_points_clicked(self, _checked: bool = False) -> None:
        if self._picking_when_pressed:
            self._stop_picking()

    def _toggle_picking(self, _checked: bool = False) -> None:
        if self.add_points_button.isChecked():
            self._stop_picking()
        else:
            self.add_points_button.setChecked(True)

    def _stop_picking(self) -> None:
        """Back to moving the view; the points stay."""
        self.pan_button.setChecked(True)
        self.status.showMessage(tr("Stopped picking. Drag to move the view; press Points to go on."), 4000)

    def _set_points(self, band: str, points) -> None:
        """Replace the points of a band, as one step that can be undone."""
        self._push_undo()
        self._band_points(band)[:] = [(float(t), float(f)) for t, f in points]
        self._points_changed()

    def _points_changed(self, message: str = "") -> None:
        """The points were changed by the user: the fits and results follow, unless fitting is manual."""
        chosen = self._preselect_sessions() if self._attempt is None else []
        self._follow_points()
        self._show_results()
        if chosen:
            message = (message + " " + self._chosen_sessions_text(chosen)).strip()
        if message:
            self.status.showMessage(message, 6000 if chosen else 2500)
        self._emit_session_changed()

    def _push_undo(self) -> None:
        stack = self._undo.setdefault(self._active_event_id, [])
        stack.append({"upper": list(self._upper_points), "lower": list(self._lower_points)})
        del stack[:-UNDO_LIMIT]

    def _on_plot_clicked(self, event) -> None:
        if self._plot_mode != "spectrum" or self.plot_item is None or event is None:
            return
        if not self.add_points_button.isChecked():
            return
        pos = event.scenePos()
        if not self.plot_item.sceneBoundingRect().contains(pos):
            return
        if event.button() == Qt.MouseButton.RightButton:
            self._delete_point_near(pos)
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        mapped = self.plot_item.vb.mapSceneToView(pos)
        x = float(mapped.x())
        y = float(mapped.y())
        if not (np.isfinite(x) and np.isfinite(y)):
            return
        clipped = False
        if self.snap_check.isChecked():
            if self._image_picks is None:
                x, y = nearest_peak(self.display_data, self.freqs, self.time_seconds, x, y)
            else:
                x, y, clipped = self._image_picks.snap(self.display_data, x, y)

        band = self._active_band_key()
        self._push_undo()
        self._band_points(band).append((x, y))
        if clipped:
            self._points_changed(
                tr("Added a point where you clicked. The image is clipped here, so there is no peak to move it to.")
            )
            return
        self._points_changed(
            tr("Added a point to the upper band.") if band == "upper" else tr("Added a point to the lower band.")
        )

    def _delete_point_near(self, scene_pos) -> bool:
        """Delete the picked point of this event nearest to a click, when one is close."""
        nearest = None
        for band in ("upper", "lower"):
            for index, (t, freq) in enumerate(self._band_points(band)):
                at = self.plot_item.vb.mapViewToScene(pg.Point(t, freq))
                distance = float(np.hypot(at.x() - scene_pos.x(), at.y() - scene_pos.y()))
                if distance <= DELETE_RADIUS_PX and (nearest is None or distance < nearest[0]):
                    nearest = (distance, band, index)
        if nearest is None:
            self.status.showMessage(tr("Right-click a picked point to delete it."), 2500)
            return False
        _distance, band, index = nearest
        self._push_undo()
        self._band_points(band).pop(index)
        self._points_changed(
            tr("Deleted a point of the upper band.") if band == "upper" else tr("Deleted a point of the lower band.")
        )
        return True

    def _on_point_dragged(self, band: str, index: int, x: float, y: float) -> None:
        points = self._band_points(band)
        if not (0 <= index < len(points)) or not (np.isfinite(x) and np.isfinite(y)):
            return
        points[index] = (x, y)
        # Only what the point changes; the main window hears about it on release.
        self._follow_points()
        self._refresh_lanes()
        self._update_result_labels()

    def _on_drag_finished(self) -> None:
        self._points_changed(tr("Moved a point."))

    def _undo_last_point(self) -> None:
        stack = self._undo.get(self._active_event_id) or []
        if not stack or self._plot_mode != "spectrum":
            return
        previous = stack.pop()
        self._upper_points = list(previous["upper"])
        self._lower_points = list(previous["lower"])
        self._points_changed(tr("Undid the last change to the points."))

    def _clear_active_band(self) -> None:
        band = self._active_band_key()
        if not self._band_points(band):
            return
        self._push_undo()
        self._band_points(band).clear()
        self._points_changed(
            tr("Removed every point of the upper band. Undo brings them back.")
            if band == "upper"
            else tr("Removed every point of the lower band. Undo brings them back.")
        )

    def _fit_curve_samples(self, band: str) -> tuple[np.ndarray, np.ndarray] | None:
        return self._fit_samples(self._band_points(band), self._band_fit(band))

    def _show_spectrum_items(self) -> None:
        self.image_item.show()
        self.bvr_scatter_item.hide()
        self.bvr_curve_item.hide()
        if self.color_bar is not None:
            self.color_bar.show()

    def _show_bvr_items(self) -> None:
        self.image_item.hide()
        self.upper_scatter_item.hide()
        self.lower_scatter_item.hide()
        self.upper_curve_item.hide()
        self.lower_curve_item.hide()
        self.bvr_scatter_item.show()
        self.bvr_curve_item.show()
        if self.color_bar is not None:
            self.color_bar.hide()

    def _refresh_image(self) -> None:
        """Draw the spectrum again, only when its data, colormap or limits have changed."""
        cmap = self._effective_cmap()
        key = (self._data_version, getattr(cmap, "name", id(cmap)), self.display_levels)
        if key == self._image_key:
            return
        self._image_key = key
        arr = np.ascontiguousarray(np.asarray(self.display_data, dtype=np.float32))
        freq_edges = frequency_edges(self.freqs, default_step=self.frequency_step_mhz or 1.0)
        time_edges = axis_edges(self.time_seconds, default_step=self._time_step_seconds())
        x0 = float(time_edges[0])
        x1 = float(time_edges[-1])
        y0 = float(freq_edges[0])
        y1 = float(freq_edges[-1])

        vmin, vmax = self._display_limits(arr)
        if vmin is None or vmax is None:
            self.image_item.clear()
        else:
            has_invalid = bool(np.any(~np.isfinite(arr)))
            if has_invalid:
                rgba = _rgba_image_from_cmap(arr, cmap, vmin=vmin, vmax=vmax)
                try:
                    self.image_item.setLookupTable(None, update=False)
                except Exception:
                    pass
                self.image_item.setImage(rgba, autoLevels=False)
            else:
                _color_map, lut = _mpl_cmap_to_lookup(cmap)
                if lut is not None:
                    self.image_item.setLookupTable(lut, update=False)
                self.image_item.setImage(arr, autoLevels=False, levels=(vmin, vmax))

            self.image_item.setRect(x0, y0, x1 - x0, y1 - y0)

            if self.color_bar is not None:
                try:
                    self.color_bar.setLevels((vmin, vmax))
                    color_map, _lut = _mpl_cmap_to_lookup(cmap)
                    if color_map is not None:
                        self.color_bar.setColorMap(color_map)
                except Exception:
                    pass

    def _refresh_lanes(self) -> None:
        """The picked points and fit lines of the event being worked on."""
        for band, scatter, curve_item in (
            ("upper", self.upper_scatter_item, self.upper_curve_item),
            ("lower", self.lower_scatter_item, self.lower_curve_item),
        ):
            times, freqs = self._points_to_arrays(self._band_points(band))
            self._set_scatter_item_data(scatter, times, freqs)
            curve = self._fit_curve_samples(band)
            self._set_curve_item_data(curve_item, *(curve if curve is not None else ([], [])))

    def _refresh_bvr_plot(self) -> None:
        profile = dict(self._profile or {})
        heights = np.asarray(profile.get("heights_rs", []), dtype=float).reshape(-1)
        magnetic = np.asarray(profile.get("magnetic_field_g", []), dtype=float).reshape(-1)
        fit = dict(profile.get("fit") or {})
        if heights.size < 2 or magnetic.size < 2 or not fit:
            raise ValueError("B versus R plotting requires a valid magnetic-field profile.")

        self._show_bvr_items()
        self._set_scatter_item_data(self.bvr_scatter_item, heights, magnetic)
        xs = np.linspace(float(np.min(heights)), float(np.max(heights)), 400)
        ys = np.asarray(power_law(xs, float(fit["a"]), float(fit["b"])), dtype=float)
        self._set_curve_item_data(self.bvr_curve_item, xs, ys)

    def _refresh_plot(self) -> None:
        if self.plot_item is None or self.image_item is None:
            return
        if self._plot_mode == "bvr" and not self._profile:
            # Nothing to plot any more (another event or session): back to the spectrum.
            self._plot_mode = "spectrum"
            self._restore_view_pending = not self._view_auto
            self._set_bvr_button_checked(False)
        if self._plot_mode == "bvr":
            self._refresh_bvr_plot()
        else:
            self._show_spectrum_items()
            self._refresh_image()
            self._refresh_lanes()
        self._sync_clock_axis()
        self._refresh_labels()
        self._draw_event_overlays()
        self._apply_view_after_refresh()

    def _update_fit_labels(self) -> None:
        def _set_for(band_fit: dict[str, Any] | None, eq_label: QLabel, stats_label: QLabel, band: str) -> None:
            band_symbol = "u" if band == "upper" else "l"
            band_name = tr("Upper Fit") if band == "upper" else tr("Lower Fit")
            if not band_fit:
                eq_label.setText(self._detail_block(
                    f"{band_name}",
                    tr("f<sub>{band_symbol}</sub>(t) not fitted").format(band_symbol=band_symbol),
                    muted=True,
                ))
                stats_label.setText(self._detail_block(
                    tr("Selected points"),
                    str(len(self._band_points(band))),
                ))
                return
            t0 = float(band_fit.get("t0_s") or 0.0)
            variable = "t" if t0 == 0.0 else f"(t − {t0:.1f})"
            eq_label.setText(self._detail_block(
                f"{band_name}",
                f"f<sub>{band_symbol}</sub>(t) = {float(band_fit['a']):.4g} {variable}<sup>-{float(band_fit['b']):.2f}</sup>",
            ))
            stats_label.setText(
                self._detail_block("R<sup>2</sup>", self._format_value(band_fit.get('r2'), 4) or "—")
                + self._detail_block("RMSE", self._format_value(band_fit.get('rmse'), 4) or "—")
                + self._detail_block(tr("Selected points"), str(int(band_fit.get('point_count', 0) or 0)))
            )

        _set_for(self._upper_fit, self.upper_fit_label, self.upper_stats_label, "upper")
        _set_for(self._lower_fit, self.lower_fit_label, self.lower_stats_label, "lower")

    def _update_analysis_input_labels(self) -> None:
        inputs = self._analysis_inputs_from_context()
        self.analyzer_fold_label.setText(self._detail_block(tr("Newkirk model"), tr("{fold}-fold").format(fold=int(inputs.get("fold", 1) or 1))))
        self.analyzer_start_freq_label.setText(self._detail_block(
            "f<sub>start</sub>",
            self._format_value(inputs.get('start_freq_mhz'), 4, ' MHz') or "—",
        ))
        self.analyzer_avg_drift_label.setText(
            self._detail_block(
                "⟨df/dt⟩",
                self._format_pm(inputs.get('avg_drift_mhz_s'), inputs.get('avg_drift_err_mhz_s'), 4, ' MHz/s'),
            )
        )
        self.analyzer_initial_speed_label.setText(self._detail_block(
            "V<sub>s,0</sub>",
            self._format_value(inputs.get('initial_shock_speed_km_s'), 2, ' km/s') or "—",
        ))
        self.analyzer_avg_speed_label.setText(self._detail_block(
            "⟨V<sub>s</sub>⟩",
            self._format_value(inputs.get('avg_shock_speed_km_s'), 2, ' km/s') or "—",
        ))
        self.analyzer_initial_height_label.setText(self._detail_block(
            "R<sub>p,0</sub>",
            self._format_value(inputs.get('initial_shock_height_rs'), 4, ' R<sub>s</sub>') or "—",
        ))
        self.analyzer_avg_height_label.setText(self._detail_block(
            "⟨R<sub>p</sub>⟩",
            self._format_value(inputs.get('avg_shock_height_rs'), 4, ' R<sub>s</sub>') or "—",
        ))

        run = self._selected_run()
        if run is not None:
            self.analyzer_source_label.setText(self._detail_block(tr("Session"), html.escape(self._run_label(run))))
        elif not self._named_sessions() and inputs.get("initial_shock_speed_km_s") is not None:
            self.analyzer_source_label.setText(self._detail_block(tr("Session"), tr("the current Analyzer result")))
        else:
            self.analyzer_source_label.setText(self._detail_block(tr("Session"), tr("none chosen"), muted=True))
        self.analyzer_status_label.setText(tr("<b>From the Analyzer</b>"))

    def _update_model_panel(self) -> None:
        """Compare Models, filled in only while it is open."""
        if not is_group_expanded(self.models_box):
            return
        if self._attempt is not None:
            self.model_panel.set_comparison({}, tr("Hidden while you repeat the picks."))
            return
        comparison = {} if self._state == OUTDATED else self._model_comparison_for(self._working_event_state())
        reason = ""
        if not comparison and has_results(self._results):
            if speed_values(self._results, self._analysis_inputs_from_context())["initial"]["alfven_speed_km_s"] is None:
                reason = tr("Choose a session under Sessions to compare the models.")
            else:
                reason = tr("The session's fit cannot be repeated from its points. Press Best Fit in the Analyzer again.")
        self.model_panel.set_comparison(comparison, reason)

    def set_image_picks(self, picks) -> None:
        """For a spectrum read from an image: how far its points can be trusted. None for any other."""
        self._image_picks = picks
        self._update_result_labels()

    def _image_notes(self) -> list[str]:
        lanes = [zip(*points) for points in (self._upper_points, self._lower_points) if points]
        return image_point_notes(self._image_picks, [tuple(map(list, lane)) for lane in lanes])

    def _update_result_labels(self) -> None:
        """The Results box, and the averages in Details."""
        # An attempt's results stay hidden, so they do not steer the picking.
        picking = self._attempt is not None
        result = {} if picking else dict(self._results or {})
        by_speed = speed_values(result, self._analysis_inputs_from_context())
        for label, source, key, error_key, unit, digits in (
            (self.compression_label, result, "compression_ratio", "compression_ratio_err", "", 3),
            (self.mach_label, result, "alfven_mach_number", "alfven_mach_number_err", "", 3),
            *(
                (self.alfven_speed_labels[mode], values, "alfven_speed_km_s", "alfven_speed_err_km_s", " km/s", 0)
                for mode, values in by_speed.items()
            ),
            *(
                (self.magnetic_field_labels[mode], values, "magnetic_field_g", "magnetic_field_err_g", " G", 3)
                for mode, values in by_speed.items()
            ),
        ):
            text = value_with_error(source.get(key), source.get(error_key), digits=digits)
            text += unit if text != "—" else ""
            label.setText(f"<span style='font-size:15px;'><b>{text}</b></span>")
        message = tr("Hidden while you repeat the picks.") if picking else self._message
        self.message_label.setText(html.escape(message))
        self.message_label.setVisible(bool(message))
        notes = [backend_sentences(str(result.get("warning") or "").strip()), *self._image_notes()]
        warning = joined(" ", [note for note in notes if note])
        self.warning_label.setText(
            tr("<span style='color:#b26a00;'><b>Note:</b> {warning}</span>").format(warning=html.escape(warning)) if warning else ""
        )
        self.warning_label.setVisible(bool(warning))
        self.method_label.setText(
            {
                EARLIER_METHOD: tr("Made with an earlier method. Calculate redoes it; B can change."),
                OUTDATED: tr("<span style='color:#b26a00;'><b>Out of date:</b> the session has changed since. "
                   "It is not exported until you press Calculate.</span>"),
            }.get(self._state, "")
        )
        earlier = self._state in (EARLIER_METHOD, OUTDATED)
        self.method_label.setVisible(earlier)

        start, end = (self._format_time(result.get(key)) for key in ("start_time_s", "end_time_s"))
        self.interval_label.setText(self._detail_block(tr("Averaging interval"), f"[{start}, {end}]" if result else "—"))
        self.start_freq_label.setText(
            self._detail_block(
                "f<sub>u</sub>(t<sub>start</sub>)",
                self._format_value(result.get('upper_start_freq_mhz'), 4, ' MHz') or "—",
            )
            + self._detail_block(
                "f<sub>l</sub>(t<sub>start</sub>)",
                self._format_value(result.get('lower_start_freq_mhz'), 4, ' MHz') or "—",
            )
        )
        self.avg_freqs_label.setText(
            self._detail_block(
                "⟨f<sub>u</sub>⟩",
                self._format_value(result.get('avg_upper_freq_mhz'), 4, ' MHz') or "—",
            )
            + self._detail_block(
                "⟨f<sub>l</sub>⟩",
                self._format_value(result.get('avg_lower_freq_mhz'), 4, ' MHz') or "—",
            )
        )
        self.bandwidth_label.setText(self._detail_block(
            "⟨Δf⟩ = ⟨f<sub>u</sub> - f<sub>l</sub>⟩",
            self._format_value(result.get('bandwidth_mhz'), 4, ' MHz') or "—",
        ))
        self.upper_drift_label.setText(self._detail_block(
            "⟨df<sub>u</sub>/dt⟩",
            self._format_value(result.get('upper_avg_drift_mhz_s'), 4, ' MHz/s') or "—",
        ))
    def language_changed(self) -> None:
        """The labels made from the results; nothing is calculated again."""
        self._message = made_again(self._message)
        self._show_results()

    def _sync_controls(self) -> None:
        spectrum_mode = self._plot_mode == "spectrum"
        self.add_points_button.setEnabled(spectrum_mode)
        self.pick_button.setEnabled(spectrum_mode)
        self.fit_button.setVisible(self._is_manual())
        self.fit_button.setEnabled(any(len(self._band_points(band)) >= 2 for band in ("upper", "lower")))
        self.undo_button.setEnabled(spectrum_mode and bool(self._undo.get(self._active_event_id)))
        self.clear_button.setEnabled(spectrum_mode and bool(self._band_points(self._active_band_key())))
        self.bvr_button.setEnabled(bool(self._profile))
        self.export_button.setEnabled(bool(self._events_with_results()))
        for button in (self.zoom_box_button, self.pan_button, self.reset_view_button):
            button.setEnabled(spectrum_mode)
        for band, button in (("upper", self.upper_band_button), ("lower", self.lower_band_button)):
            count = len(self._band_points(band))
            text = tr("Upper band") if band == "upper" else tr("Lower band")
            button.setText(text + f" ({count})" if count else text)
        # Only a question when both bands have a session.
        assignment = dict(self._run_registry.get("analyzer_assignment") or {})
        both = bool(assignment.get("upper") and assignment.get("lower"))
        self.source_band_label.setVisible(both)
        self.source_band_combo.setVisible(both)
        # Opening a section shows everything in it, so what does not apply is hidden again.
        self.message_label.setVisible(bool(self.message_label.text()))
        self.warning_label.setVisible(bool(self.warning_label.text()))
        earlier = self._state in (EARLIER_METHOD, OUTDATED)
        self.method_label.setVisible(earlier)
        self._update_model_panel()
        self._update_repeat_panel()
        self._sync_attempt_lock()

    def closeEvent(self, event) -> None:
        if self._attempt is not None:
            self._end_attempt()
        try:
            self._emit_session_changed()
        except Exception:
            pass
        event.accept()
