"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import html
import os
import sys
from typing import Any

from matplotlib import colormaps
import numpy as np
from PySide6.QtCore import Signal, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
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
    TYPE_II_PLOT_STYLE_BOOLEAN_FIELDS,
    TYPE_II_PLOT_STYLE_COLOR_FIELDS,
    TYPE_II_PLOT_STYLE_DEFAULTS,
    TYPE_II_PLOT_STYLE_NUMERIC_FIELDS,
    TYPE_II_PLOT_STYLE_TEXT_FIELDS,
    merge_type_ii_run_registries,
    register_analyzer_run,
    selected_type_ii_analyzer_run,
    type_ii_run_registry,
)
from src.backend.common.figure_export import FIGURE_EXPORT_FILTERS, save_figure
from src.backend.radio.frequency_axis import axis_edges, finite_data_limits, frequency_edges, transparent_bad_cmap
from src.backend.radio.radio_figures import (
    BandTrace,
    GraphText,
    SpectrumImage,
    fit_graph_figure,
    power_law_label,
    type_ii_spectrum_figure,
)
from src.backend.radio.station_names import station_from_filename
from src.backend.radio.type_ii_band_splitting import calculate_b_vs_r_profile, calculate_type_ii_parameters, fit_power_law, power_law
from src.backend.radio.type_ii_export import date_from_filename, format_ut_clock, write_type_ii_workbook
from src.ui.widgets.accelerated_plot_widget import _mpl_cmap_to_lookup, _rgba_image_from_cmap, pg

if pg is not None:
    from src.ui.widgets.accelerated_plot_widget import _TimeAxisItem
else:  # pragma: no cover - the dialog refuses to open without PyQtGraph
    _TimeAxisItem = None
from src.ui.radio.dialogs.type_ii_graph_settings_dialog import TypeIIGraphSettingsDialog
from src.ui.common.font_utils import normalize_font_family
from src.ui.common.gui_shared import fit_window_to_screen, pick_export_path, resource_path


class TypeIIBandSplittingDialog(QDialog):
    sessionChanged = Signal(dict)
    _ICON_SIZE = QSize(40, 40)
    _ICON_BUTTON_SIZE = QSize(52, 52)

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
        self.setWindowTitle("Type II Band-splitting")
        fit_window_to_screen(self, 1280, 760)

        self.spectrum_data = np.asarray(spectrum_data, dtype=float).copy()
        self.display_data = np.asarray(display_data if display_data is not None else spectrum_data, dtype=float).copy()
        self.freqs = np.asarray(freqs, dtype=float).reshape(-1)
        self.time_seconds = np.asarray(time_seconds, dtype=float).reshape(-1)
        self.filename = os.path.splitext(os.path.basename(str(filename or "dynamic_spectrum")))[0]
        self.display_unit = str(display_unit or "Digits")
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
        # The Analyzer runs remembered for each band, and which band's run feeds Calculate.
        self._run_registry: dict[str, Any] = type_ii_run_registry(None)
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
        self._plot_mode = "spectrum"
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
        self.plot_item.hideButtons()
        self.plot_item.setMenuEnabled(False)
        self.plot_item.invertY(False)
        self.plot_item.setLabel("bottom", "Time (s)")
        self.plot_item.setLabel("left", "Frequency (MHz)")
        self.plot_item.showGrid(x=True, y=True, alpha=0.25)
        self.image_item = pg.ImageItem(axisOrder="row-major")
        self.plot_item.addItem(self.image_item)

        self.upper_scatter_item = pg.ScatterPlotItem(
            size=9,
            pen=pg.mkPen("#ff5a1f", width=1.3),
            brush=pg.mkBrush("#ff8c42"),
            pxMode=True,
        )
        self.lower_scatter_item = pg.ScatterPlotItem(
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
            color_map, _lut = _mpl_cmap_to_lookup(self.cmap)
            if color_map is None:
                rgba = np.asarray(self.cmap(sample), dtype=float)
                rgba = np.clip(rgba, 0.0, 1.0)
                rgba = (rgba * 255.0).astype(np.ubyte)
                colors = [tuple(int(v) for v in row[:4]) for row in rgba]
                color_map = pg.ColorMap(sample, colors)
            self.color_bar = pg.ColorBarItem(values=(0.0, 1.0), colorMap=color_map, interactive=False)
            self.color_bar.setImageItem(self.image_item, insert_in=self.plot_item)
        except Exception:
            self.color_bar = None

        self.plot_widget.scene().sigMouseClicked.connect(self._on_plot_clicked)
        self.plot_item.vb.sigRangeChangedManually.connect(self._on_view_changed_manually)

        self.band_combo = QComboBox()
        self.band_combo.addItem("Upper Band", "upper")
        self.band_combo.addItem("Lower Band", "lower")
        self.band_combo.currentIndexChanged.connect(self._on_active_band_changed)

        self.add_points_button = self._build_icon_button(
            "Add Points: click along the active band (drag pans, the wheel zooms)",
            "add_points.svg",
            checkable=True,
        )
        self.add_points_button.toggled.connect(self._on_add_points_toggled)

        self.zoom_box_button = self._build_icon_button(
            "Zoom Box: drag a rectangle to zoom in (the wheel zooms too)",
            "zoom_box.svg",
            checkable=True,
        )
        self.pan_button = self._build_icon_button(
            "Pan: drag to move the view (the wheel zooms)",
            "pan.svg",
            checkable=True,
        )
        self.pan_button.setChecked(True)
        self.mouse_mode_group = QButtonGroup(self)
        self.mouse_mode_group.setExclusive(True)
        for button in (self.add_points_button, self.zoom_box_button, self.pan_button):
            self.mouse_mode_group.addButton(button)
        self.mouse_mode_group.buttonToggled.connect(self._on_mouse_mode_toggled)

        self.reset_view_button = self._build_icon_button("Reset View: show the whole spectrum", "reset_view.svg")
        self.reset_view_button.clicked.connect(self._reset_view)

        self.undo_button = self._build_icon_button("Undo Last Point", "undo_last_point.svg")
        self.undo_button.clicked.connect(self._undo_last_point)

        self.clear_button = self._build_icon_button("Clear Active Band", "clear_active_band.svg")
        self.clear_button.clicked.connect(self._clear_active_band)

        self.fit_active_button = self._build_icon_button("Fit Active Band", "fit_active_band.svg")
        self.fit_active_button.clicked.connect(self._fit_active_band)

        self.fit_both_button = self._build_icon_button("Fit Both Bands", "fit_both_bands.svg")
        self.fit_both_button.clicked.connect(self._fit_both_bands)

        self.save_plot_button = self._build_icon_button("Save Plot", "save_plot.svg")
        self.save_plot_button.clicked.connect(self._save_plot)

        self.export_button = self._build_icon_button(
            "Export Results: X, M_A, V_A, B, the fits and the picked points to Excel",
            "export_xlsx.svg",
        )
        self.export_button.clicked.connect(lambda: self._export_results())

        self.bvr_button = self._build_icon_button("BvR", "plot_BvR.svg", checkable=True)
        self.bvr_button.toggled.connect(self._on_bvr_toggled)

        self.settings_button = self._build_icon_button("Settings", "settings.svg")
        self.settings_button.clicked.connect(self._open_or_focus_settings_dialog)

        self.speed_mode_combo = QComboBox()
        self.speed_mode_combo.addItem("Initial Shock Speed", "initial")
        self.speed_mode_combo.addItem("Average Shock Speed", "average")
        self.speed_mode_combo.currentIndexChanged.connect(self._on_speed_mode_changed)

        self.time_axis_label = QLabel("Time Axis:")
        self.time_axis_combo = QComboBox()
        self.time_axis_combo.addItem("UT", "ut")
        self.time_axis_combo.addItem("Seconds", "seconds")
        self.time_axis_combo.currentIndexChanged.connect(self._on_time_axis_changed)

        self.upper_run_label = QLabel("Upper band run:")
        self.upper_run_combo = QComboBox()
        self.lower_run_label = QLabel("Lower band run:")
        self.lower_run_combo = QComboBox()
        self.source_band_label = QLabel("Use for Calculate:")
        self.source_band_combo = QComboBox()
        self.source_band_combo.addItem("Upper band run", "upper")
        self.source_band_combo.addItem("Lower band run", "lower")
        for combo in (self.upper_run_combo, self.lower_run_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(18)
            combo.currentIndexChanged.connect(self._on_run_choice_changed)
        self.source_band_combo.currentIndexChanged.connect(self._on_run_choice_changed)

        self.calculate_button = QPushButton("Calculate")
        self.calculate_button.clicked.connect(self._calculate_parameters)

        controls = QHBoxLayout()
        controls.addWidget(self.add_points_button)
        controls.addWidget(self.zoom_box_button)
        controls.addWidget(self.pan_button)
        controls.addWidget(self.reset_view_button)
        controls.addWidget(self.undo_button)
        controls.addWidget(self.clear_button)
        controls.addWidget(self.fit_active_button)
        controls.addWidget(self.fit_both_button)
        controls.addWidget(self.save_plot_button)
        controls.addWidget(self.export_button)
        controls.addWidget(self.bvr_button)
        controls.addWidget(self.settings_button)
        controls.addStretch(1)

        left_layout = QVBoxLayout()
        left_layout.addLayout(controls)
        left_layout.addWidget(self.plot_widget)

        self.upper_fit_label = QLabel("")
        self.upper_stats_label = QLabel("")
        self.lower_fit_label = QLabel("")
        self.lower_stats_label = QLabel("")
        self.active_band_label = QLabel("Active Band:")
        self.speed_mode_label = QLabel("Shock Speed:")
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
        self.start_time_label = QLabel("")
        self.start_freq_label = QLabel("")
        self.avg_freqs_label = QLabel("")
        self.bandwidth_label = QLabel("")
        self.upper_drift_label = QLabel("")
        self.compression_label = QLabel("")
        self.mach_label = QLabel("")
        self.alfven_speed_label = QLabel("")
        self.magnetic_field_label = QLabel("")
        self.warning_label = QLabel("")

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
            self.start_time_label,
            self.start_freq_label,
            self.avg_freqs_label,
            self.bandwidth_label,
            self.upper_drift_label,
            self.compression_label,
            self.mach_label,
            self.alfven_speed_label,
            self.magnetic_field_label,
            self.warning_label,
        ):
            self._configure_detail_label(label)

        controls_panel = QGroupBox("Controls")
        controls_panel_layout = QVBoxLayout(controls_panel)
        controls_panel_layout.setContentsMargins(0, 0, 0, 0)
        controls_panel_layout.setSpacing(8)
        controls_panel_layout.addWidget(self.active_band_label)
        controls_panel_layout.addWidget(self.band_combo)
        controls_panel_layout.addWidget(self.speed_mode_label)
        controls_panel_layout.addWidget(self.speed_mode_combo)
        controls_panel_layout.addWidget(self.time_axis_label)
        controls_panel_layout.addWidget(self.time_axis_combo)
        controls_panel_layout.addWidget(self.calculate_button)

        runs_panel = self._make_section_box(
            "Analyzer Runs",
            (
                self.upper_run_label,
                self.upper_run_combo,
                self.lower_run_label,
                self.lower_run_combo,
                self.source_band_label,
                self.source_band_combo,
            ),
        )
        runs_panel.setToolTip(
            "Each Analyzer run is remembered. Pick the run made on each band, and which one "
            "supplies the shock speed and starting frequency for Calculate."
        )

        analyzer_panel = self._make_section_box(
            "Analyzer Reference",
            (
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
        fit_panel = self._make_section_box(
            "Fitted Bands",
            (
                self.upper_fit_label,
                self.upper_stats_label,
                self.lower_fit_label,
                self.lower_stats_label,
            ),
        )
        averaging_panel = self._make_section_box(
            "Averaged Band-Splitting Quantities",
            (
                self.interval_label,
                self.start_time_label,
                self.start_freq_label,
                self.avg_freqs_label,
                self.bandwidth_label,
                self.upper_drift_label,
                self.warning_label,
            ),
        )
        plasma_panel = self._make_section_box(
            "Plasma Parameters",
            (
                self.compression_label,
                self.mach_label,
                self.alfven_speed_label,
                self.magnetic_field_label,
            ),
        )

        right_inner = QVBoxLayout()
        for widget in (
            controls_panel,
            runs_panel,
            analyzer_panel,
            fit_panel,
            averaging_panel,
            plasma_panel,
        ):
            right_inner.addWidget(widget)
        right_inner.addStretch(1)

        right_widget = QWidget()
        right_widget.setLayout(right_inner)
        right_scroll = QScrollArea()
        right_scroll.setWidget(right_widget)
        right_scroll.setWidgetResizable(True)
        right_scroll.setMinimumWidth(340)

        content = QHBoxLayout()
        content.addLayout(left_layout, stretch=3)
        content.addWidget(right_scroll, stretch=1)

        self.status = QStatusBar()
        self.status.showMessage(
            "Zoom in with the wheel or the Zoom Box, select an active band, enable 'Add Points', "
            "and click along the split lanes."
        )

        root = QVBoxLayout()
        root.addLayout(content)
        root.addWidget(self.status)
        self.setLayout(root)
        self._apply_toolbar_icons()
        self._apply_plot_theme()

        self._sync_time_axis_combo()
        if isinstance(session, dict):
            self.restore_session(session, emit_change=False)
        else:
            self._refresh_run_combos()
            self._refresh_plot()
            self._update_fit_labels()
            self._update_analysis_input_labels()
            self._update_result_labels()
            self._sync_controls()

    def _active_band_key(self) -> str:
        return str(self.band_combo.currentData() or "upper")

    def _band_points(self, band: str) -> list[tuple[float, float]]:
        return self._upper_points if band == "upper" else self._lower_points

    def _band_fit(self, band: str) -> dict[str, Any] | None:
        return self._upper_fit if band == "upper" else self._lower_fit

    def _set_band_fit(self, band: str, fit: dict[str, Any] | None) -> None:
        if band == "upper":
            self._upper_fit = fit
        else:
            self._lower_fit = fit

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

    def _build_icon_button(self, label: str, icon_filename: str, *, checkable: bool = False) -> QToolButton:
        button = QToolButton(self)
        button.setText("")
        button.setCheckable(checkable)
        button.setAutoRaise(False)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIconSize(self._ICON_SIZE)
        button.setToolTip(label)
        button.setStatusTip(label)
        button.setAccessibleName(label)
        button.setProperty("band_icon_filename", icon_filename)
        button.setMinimumSize(self._ICON_BUTTON_SIZE)
        button.setMaximumSize(self._ICON_BUTTON_SIZE)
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
            getattr(self, "fit_active_button", None),
            getattr(self, "fit_both_button", None),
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

    def _on_theme_changed(self, _dark: bool) -> None:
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
        self.status.showMessage("Type II graph style updated.", 2500)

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
        self._plot_title, self._x_axis_label, self._y_axis_label = self._screen_labels(self._plot_mode, normalized)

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
        label_style = self._axis_label_style(normalized, fg)
        for axis_name, label in (("bottom", self._x_axis_label), ("left", self._y_axis_label)):
            try:
                axis = self.plot_item.getAxis(axis_name)
                if axis is None:
                    continue
                axis.setPen(axis_pen)
                axis.setTextPen(axis_pen)
                axis.setStyle(tickFont=tick_font)
                axis.setLabel(label, **label_style)
            except Exception:
                pass

        if self.color_bar is not None:
            try:
                self.color_bar.axis.setPen(axis_pen)
                self.color_bar.axis.setTextPen(axis_pen)
                self.color_bar.axis.setStyle(tickFont=tick_font)
                self.color_bar.axis.setLabel(f"Intensity [{self.display_unit}]", **label_style)
            except Exception:
                pass

        self.plot_item.setTitle(self._plot_title, **self._title_style(normalized, fg))
        try:
            title_font = self._build_font(
                int(normalized["title_font_px"]),
                bool(normalized["title_bold"]),
                bool(normalized["title_italic"]),
                normalize_font_family(normalized.get("font_family") or ""),
            )
            self.plot_item.titleLabel.item.setFont(title_font)
            self.plot_item.titleLabel.item.setDefaultTextColor(QColor(fg))
        except Exception:
            pass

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

    def _build_bvr_profile(self) -> dict[str, Any]:
        if self._upper_fit is None or self._lower_fit is None:
            raise ValueError("Fit both bands before plotting B versus R.")

        analysis_inputs = self._analysis_inputs_from_context()
        if not self._analysis_inputs_ready(analysis_inputs):
            raise ValueError(
                "Run the usual Analyzer window first so the shock-speed and height references are available."
            )

        selected_shock_speed = self._selected_analysis_shock_speed(analysis_inputs)
        if selected_shock_speed is None:
            raise ValueError("The selected analyzer shock speed is unavailable.")

        upper_t, upper_f = self._points_to_arrays(self._upper_points)
        lower_t, lower_f = self._points_to_arrays(self._lower_points)
        return calculate_b_vs_r_profile(
            upper_time_seconds=upper_t,
            upper_freqs_mhz=upper_f,
            lower_time_seconds=lower_t,
            lower_freqs_mhz=lower_f,
            upper_fit=self._upper_fit,
            lower_fit=self._lower_fit,
            analysis_shock_speed_km_s=float(selected_shock_speed),
            fold=int(analysis_inputs.get("fold", 1) or 1),
            available_time_seconds=self.time_seconds,
        )

    def _on_bvr_toggled(self, checked: bool) -> None:
        if checked:
            try:
                self._build_bvr_profile()
            except ValueError as exc:
                QMessageBox.information(self, "Type II Band-splitting", str(exc))
                self.status.showMessage(str(exc), 4000)
                self._set_bvr_button_checked(False)
                return
            self._view_range = self._current_view()
            self._plot_mode = "bvr"
            self.pan_button.setChecked(True)
            self.status.showMessage("Showing magnetic field versus shock height.", 3000)
        else:
            self._plot_mode = "spectrum"
            self._restore_view_pending = not self._view_auto
            self.status.showMessage("Returned to the Type II dynamic spectrum.", 3000)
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
        self.time_axis_combo.setToolTip("" if has_ut else "This file has no UT start time, so the axis is in seconds.")
        axis = self.plot_item.getAxis("bottom") if self.plot_item is not None else None
        if axis is not None and hasattr(axis, "set_time_mode"):
            axis.set_time_mode(self._uses_ut_axis(), self.ut_start_sec)

    def _on_time_axis_changed(self, _index: int) -> None:
        self._time_axis_mode = str(self.time_axis_combo.currentData() or "")
        self._sync_time_axis_combo()
        self._refresh_plot()
        self._update_result_labels()
        self._refresh_run_combos()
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
        times = [
            float(t)
            for t, _f in list(self._upper_points) + list(self._lower_points)
            if t is not None and np.isfinite(float(t))
        ]
        if not times:
            return None
        return min(times), max(times)

    def _default_labels(self, mode: str, *, for_figure: bool) -> tuple[str, str, str]:
        if mode == "bvr":
            x_label = "Shock Height (Rₛ)" if for_figure else "Shock Height (R<sub>s</sub>)"
            return f"{self.filename}_Magnetic_Field_vs_Shock_Height", x_label, "Magnetic Field (G)"
        title = f"{self.filename}_Type_II_Band_Splitting"
        span = self._points_time_span()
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
    ) -> tuple[str, str, str]:
        """Title, x label and y label: the custom text from the settings, else the default."""
        src = style if style is not None else self._current_plot_style
        prefix = "bvr" if mode == "bvr" else "spectrum"
        defaults = self._default_labels(mode, for_figure=for_figure)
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
        self.status.showMessage("Showing the whole spectrum.", 2500)

    def _on_mouse_mode_toggled(self, button, checked: bool) -> None:
        if not checked or self.plot_item is None:
            return
        view_box = self.plot_item.vb
        if button is self.zoom_box_button:
            view_box.setMouseMode(pg.ViewBox.RectMode)
            self.status.showMessage("Drag a rectangle around the bands to zoom in. Reset View shows the whole spectrum.")
        else:
            view_box.setMouseMode(pg.ViewBox.PanMode)
            if button is self.pan_button:
                self.status.showMessage("Drag to move the view; the wheel zooms.", 3000)

    # --- Analyzer runs ---------------------------------------------------------

    def _run_label(self, run: dict[str, Any]) -> str:
        parts = [f"Run {int(run.get('number', 0) or 0)}"]
        time_range = run.get("time_range_s")
        if time_range:
            if self.ut_start_sec is not None:
                parts.append(f"{self._ut_clock(time_range[0])}–{self._ut_clock(time_range[1])} UT")
            else:
                parts.append(f"{float(time_range[0]):.0f}–{float(time_range[1]):.0f} s")
        start_freq = self._safe_float_value((run.get("shock_summary") or {}).get("start_freq_mhz"))
        if start_freq is not None:
            parts.append(f"f₀ {start_freq:.1f} MHz")
        parts.append(f"fold {int(run.get('fold', 1) or 1)}")
        return " · ".join(parts)

    def _selected_run(self) -> dict[str, Any] | None:
        return selected_type_ii_analyzer_run(self._run_registry)

    def _selected_run_id(self) -> str:
        run = self._selected_run()
        return str(run.get("id")) if run else ""

    def _refresh_run_combos(self) -> None:
        runs = list(self._run_registry.get("analyzer_runs") or [])
        assignment = dict(self._run_registry.get("analyzer_assignment") or {})
        self._syncing_runs = True
        try:
            for band, combo in (("upper", self.upper_run_combo), ("lower", self.lower_run_combo)):
                combo.clear()
                combo.addItem("(none)", "")
                for run in reversed(runs):
                    combo.addItem(self._run_label(run), str(run.get("id")))
                index = combo.findData(str(assignment.get(band) or ""))
                combo.setCurrentIndex(index if index >= 0 else 0)
                combo.setEnabled(bool(runs))
                combo.setToolTip(combo.currentText() if runs else "Run the Analyzer on this band first.")
            source = str(self._run_registry.get("analyzer_source_band") or "upper")
            self.source_band_combo.setCurrentIndex(1 if source == "lower" else 0)
            self.source_band_combo.setEnabled(bool(runs))
        finally:
            self._syncing_runs = False

    def _on_run_choice_changed(self, _index: int) -> None:
        if getattr(self, "_syncing_runs", False):
            return
        before = self._selected_run_id()
        self._run_registry["analyzer_assignment"] = {
            "upper": str(self.upper_run_combo.currentData() or "") or None,
            "lower": str(self.lower_run_combo.currentData() or "") or None,
        }
        self._run_registry["analyzer_source_band"] = str(self.source_band_combo.currentData() or "upper")
        for combo in (self.upper_run_combo, self.lower_run_combo):
            combo.setToolTip(combo.currentText())
        if self._selected_run_id() != before and self._results:
            self._invalidate_results()
            self._update_result_labels()
            self.status.showMessage("Analyzer input changed. Recalculate the plasma parameters.", 3500)
        self._update_analysis_input_labels()
        if self._plot_mode == "bvr":
            self._refresh_plot()
        self._sync_controls()
        self._emit_session_changed()

    def _take_run_registry(self, session: dict) -> None:
        """Merge the session's remembered runs, and remember its current Analyzer result."""
        previous_ids = {str(run.get("id")) for run in self._run_registry.get("analyzer_runs") or []}
        type_ii = dict((session or {}).get("type_ii") or {})
        incoming = type_ii_run_registry(type_ii)
        if incoming["analyzer_runs"]:
            registry = merge_type_ii_run_registries(incoming, self._run_registry)
        else:
            registry = merge_type_ii_run_registries(self._run_registry, incoming)
        registry, _run, _band = register_analyzer_run(registry, session, preferred_band=self._active_band_key())
        self._run_registry = registry
        runs_by_id = {str(run.get("id")): run for run in registry.get("analyzer_runs") or []}
        for band, run_id in (registry.get("analyzer_assignment") or {}).items():
            if run_id and run_id not in previous_ids and run_id in runs_by_id:
                number = int(runs_by_id[run_id].get("number", 0) or 0)
                self.status.showMessage(f"Analyzer run {number} assigned to the {band} band.", 5000)

    # --- Excel export ----------------------------------------------------------

    def export_payload(self) -> dict[str, Any]:
        """Everything the Excel export writes, as plain data."""
        run = self._selected_run()
        try:
            bvr_profile = self._build_bvr_profile()
        except Exception:
            bvr_profile = None
        source_name = str((self._session_context.get("source") or {}).get("filename") or "")
        date = date_from_filename(self.filename)
        if date == "UNKNOWN" and source_name:
            date = date_from_filename(source_name)
        station = station_from_filename(self.filename)
        if station == "UNKNOWN" and source_name:
            station = station_from_filename(source_name)
        density = run.get("density_model") if run else (self._session_context.get("analyzer") or {}).get("density_model")
        return {
            "filename": self.filename,
            "date": date,
            "station": station,
            "ut_start_sec": self.ut_start_sec,
            "results": dict(self._results or {}),
            "analysis_inputs": dict(self._analysis_inputs_from_context()),
            "density_model": density,
            "analyzer_run_label": self._run_label(run) if run else str((self._results or {}).get("analyzer_run_label") or ""),
            "upper_fit": dict(self._upper_fit or {}),
            "lower_fit": dict(self._lower_fit or {}),
            "upper_points": list(self._upper_points),
            "lower_points": list(self._lower_points),
            "bvr_profile": bvr_profile,
        }

    def _ask_export_target(self) -> tuple[str, bool]:
        box = QMessageBox(self)
        box.setWindowTitle("Export Results")
        box.setText("Write the band-splitting results to a new Excel workbook, or add them to one made earlier?")
        new_button = box.addButton("New Workbook…", QMessageBox.ButtonRole.AcceptRole)
        append_button = box.addButton("Append to Existing…", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is append_button:
            path, _ = QFileDialog.getOpenFileName(self, "Append to Workbook", "", "Excel Files (*.xlsx)")
            return str(path or ""), True
        if clicked is new_button:
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Export Results",
                f"{self.filename}_Type_II_Band_Splitting.xlsx",
                "Excel Files (*.xlsx)",
            )
            path = str(path or "")
            if path and not path.lower().endswith(".xlsx"):
                path = f"{path}.xlsx"
            return path, False
        return "", False

    def _export_results(self, path: str | None = None, *, append: bool = False) -> bool:
        if not self._results:
            QMessageBox.information(self, "Type II Band-splitting", "Calculate the plasma parameters before exporting.")
            return False
        if path is None:
            path, append = self._ask_export_target()
        if not path:
            return False
        try:
            write_type_ii_workbook(path, self.export_payload(), append=append)
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", f"Could not write the workbook:\n{exc}")
            self.status.showMessage("Export failed!", 3000)
            return False
        self.status.showMessage(f"Results {'appended to' if append else 'saved to'} {os.path.basename(path)}", 4000)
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
        self.spectrum_data = np.asarray(spectrum_data, dtype=float).copy()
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
        self._sync_time_axis_combo()
        self._refresh_plot()
        self._update_result_labels()
        self._refresh_run_combos()

    def origin_figure(self):
        """The graph on show, drawn with matplotlib as an OriginPro graph (Save Plot, project report).

        Keeps the lane colours and the fonts of the graph settings; the page,
        frame, ticks and legend are Origin's. Raises ValueError when the B
        versus R view has no valid profile.
        """
        style = self._normalize_plot_style(self._current_plot_style)
        text = GraphText(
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
        if self._plot_mode == "bvr":
            profile = self._build_bvr_profile()
            heights = np.asarray(profile.get("heights_rs", []), dtype=float).reshape(-1)
            magnetic = np.asarray(profile.get("magnetic_field_g", []), dtype=float).reshape(-1)
            fit = dict(profile.get("fit") or {})
            if heights.size < 2 or magnetic.size < 2 or not fit:
                raise ValueError("B versus R plotting requires a valid magnetic-field profile.")
            a, b = float(fit["a"]), float(fit["b"])
            xs = np.linspace(float(np.min(heights)), float(np.max(heights)), 400)
            title, x_label, y_label = self._resolved_labels("bvr", for_figure=True, style=style)
            return fit_graph_figure(
                heights,
                magnetic,
                fit_x=xs,
                fit_y=np.asarray(power_law(xs, a, b), dtype=float),
                data_label="Magnetic field",
                fit_label=power_law_label(a, b, prefix="Fit", symbol="B", variable="R"),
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
            transparent_bad_cmap(self.cmap),
            (vmin, vmax) if vmin is not None and vmax is not None else None,
            f"Intensity [{self.display_unit}]",
        )
        bands = [
            BandTrace(
                label,
                list(self._band_points(band)),
                self._fit_curve_samples(band),
                marker_color=style[f"{band}_marker_color"],
                line_color=style[f"{band}_line_color"],
                # The settings are screen pixels; matplotlib sizes are points.
                marker_size=0.75 * float(style[f"{band}_marker_size"]),
                line_width=0.75 * float(style[f"{band}_line_width"]),
            )
            for band, label in (("upper", "Upper band"), ("lower", "Lower band"))
        ]
        title, x_label, y_label = self._resolved_labels("spectrum", for_figure=True, style=style)
        return type_ii_spectrum_figure(
            image,
            bands,
            title=title,
            x_label=x_label,
            y_label=y_label,
            text=text,
            ut_start_sec=self.ut_start_sec if self._uses_ut_axis() else None,
            view=self._current_view(),
        )

    def _save_plot(self) -> None:
        """Save the graph on show as an OriginPro-style figure; the window keeps its look."""
        file_path, ext = pick_export_path(
            self,
            "Export Figure",
            self._default_export_name(),
            FIGURE_EXPORT_FILTERS,
            default_filter="PNG (*.png)",
        )
        if not file_path:
            return

        if sys.platform.startswith("win") and file_path.lower().startswith("c:\\program files"):
            QMessageBox.warning(
                self,
                "Permission Denied",
                "Windows does not allow saving files inside Program Files.\n"
                "Please choose another folder such as Documents or Desktop."
            )
            return

        try:
            if not os.path.splitext(file_path)[1]:
                file_path = f"{file_path}.{self._normalize_export_extension(ext)}"
            save_figure(self.origin_figure(), file_path, tight=True)
            QMessageBox.information(self, "Export Complete", f"Plot saved:\n{file_path}")
            self.status.showMessage("Export successful!", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", f"Could not save file:\n{exc}")
            self.status.showMessage("Export failed!", 3000)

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
        type_ii = dict((self._session_context or {}).get("type_ii") or {})
        saved = dict(type_ii.get("analysis_inputs") or {})
        analyzer = dict((self._session_context or {}).get("analyzer") or {})
        shock = dict(analyzer.get("shock_summary") or {})
        run = self._selected_run()
        if run is not None:
            # The chosen Analyzer run, not whichever run the Analyzer window holds now.
            shock = dict(run.get("shock_summary") or {})
            analyzer = {"fold": run.get("fold", shock.get("fold", 1))}
            saved = {}

        def _pick_numeric(key: str) -> float | None:
            value = self._safe_float_value(shock.get(key))
            if value is None:
                value = self._safe_float_value(saved.get(key))
            return value

        fold_value = analyzer.get("fold", shock.get("fold", saved.get("fold", type_ii.get("fold", 1))))
        try:
            fold = max(1, min(4, int(fold_value)))
        except Exception:
            fold = 1

        return {
            "initial_shock_speed_km_s": _pick_numeric("initial_shock_speed_km_s"),
            "avg_shock_speed_km_s": _pick_numeric("avg_shock_speed_km_s"),
            "initial_shock_height_rs": _pick_numeric("initial_shock_height_rs"),
            "avg_shock_height_rs": _pick_numeric("avg_shock_height_rs"),
            "start_freq_mhz": _pick_numeric("start_freq_mhz"),
            "avg_drift_mhz_s": _pick_numeric("avg_drift_mhz_s"),
            "avg_drift_err_mhz_s": _pick_numeric("avg_drift_err_mhz_s"),
            "fold": fold,
            "speed_mode": self._selected_speed_mode(),
        }

    def _analysis_inputs_ready(self, inputs: dict[str, Any] | None = None) -> bool:
        data = dict(inputs or self._analysis_inputs_from_context())
        required = (
            "initial_shock_speed_km_s",
            "avg_shock_speed_km_s",
            "initial_shock_height_rs",
            "avg_shock_height_rs",
            "start_freq_mhz",
        )
        for key in required:
            value = self._safe_float_value(data.get(key))
            if value is None or not np.isfinite(value):
                return False
        return True

    def _selected_analysis_shock_speed(self, inputs: dict[str, Any] | None = None) -> float | None:
        data = dict(inputs or self._analysis_inputs_from_context())
        key = "avg_shock_speed_km_s" if self._selected_speed_mode() == "average" else "initial_shock_speed_km_s"
        value = self._safe_float_value(data.get(key))
        if value is None or not np.isfinite(value) or value <= 0.0:
            return None
        return value

    def _analysis_inputs_match_saved(self, saved: dict[str, Any], current: dict[str, Any]) -> bool:
        if self._normalize_speed_mode(saved.get("speed_mode")) != self._normalize_speed_mode(current.get("speed_mode")):
            return False
        try:
            if int(saved.get("fold")) != int(current.get("fold")):
                return False
        except Exception:
            return False
        for key in (
            "initial_shock_speed_km_s",
            "avg_shock_speed_km_s",
            "initial_shock_height_rs",
            "avg_shock_height_rs",
            "start_freq_mhz",
        ):
            saved_value = self._safe_float_value(saved.get(key))
            current_value = self._safe_float_value(current.get(key))
            if saved_value is None or current_value is None:
                return False
            if not np.isclose(saved_value, current_value, rtol=0.0, atol=1e-9):
                return False
        return True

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
        upper_t, upper_f = self._points_to_arrays(self._upper_points)
        lower_t, lower_f = self._points_to_arrays(self._lower_points)
        ui_block = dict(base.get("ui") or {})
        analysis_inputs = dict(self._analysis_inputs_from_context())
        return {
            "source": dict(base.get("source") or {}),
            "max_intensity": dict(base.get("max_intensity") or {}),
            "analyzer": dict(base.get("analyzer") or {}),
            "type_ii": {
                "upper": {
                    "time_seconds": upper_t,
                    "freqs": upper_f,
                },
                "lower": {
                    "time_seconds": lower_t,
                    "freqs": lower_f,
                },
                "upper_fit": self._compact_fit_state(self._upper_fit),
                "lower_fit": self._compact_fit_state(self._lower_fit),
                "analysis_inputs": analysis_inputs,
                "fold": int(analysis_inputs.get("fold", 1) or 1),
                "results": dict(self._results or {}),
                "plot_style": dict(self._plot_style),
                "analyzer_runs": [dict(run) for run in self._run_registry.get("analyzer_runs") or []],
                "analyzer_assignment": dict(self._run_registry.get("analyzer_assignment") or {}),
                "analyzer_source_band": str(self._run_registry.get("analyzer_source_band") or "upper"),
                "view_range": self._current_view(),
                "time_axis": self._time_axis_mode,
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
        self._suppress_emit = True
        try:
            self._session_context = dict(session or {})
            type_ii = dict((session or {}).get("type_ii") or {})
            upper = dict(type_ii.get("upper") or {})
            lower = dict(type_ii.get("lower") or {})
            upper_times = np.asarray(upper.get("time_seconds", []), dtype=float).reshape(-1)
            upper_freqs = np.asarray(upper.get("freqs", []), dtype=float).reshape(-1)
            lower_times = np.asarray(lower.get("time_seconds", []), dtype=float).reshape(-1)
            lower_freqs = np.asarray(lower.get("freqs", []), dtype=float).reshape(-1)

            self._upper_points = list(zip(upper_times.tolist(), upper_freqs.tolist())) if upper_times.size == upper_freqs.size else []
            self._lower_points = list(zip(lower_times.tolist(), lower_freqs.tolist())) if lower_times.size == lower_freqs.size else []
            self._upper_fit = self._compact_fit_state(type_ii.get("upper_fit")) or None
            self._lower_fit = self._compact_fit_state(type_ii.get("lower_fit")) or None
            self._results = dict(type_ii.get("results") or {})
            self._take_run_registry(session or {})
            if not getattr(self, "_ui_state_restored", False):
                # The zoom and time-axis choice come from the saved session once, when the
                # window opens; later syncs from the other analysis windows leave them alone.
                self._ui_state_restored = True
                mode = str(type_ii.get("time_axis") or "").strip().lower()
                self._time_axis_mode = mode if mode in {"ut", "seconds"} else ""
                self._sync_time_axis_combo()
                view = self._normalize_view(type_ii.get("view_range"))
                if view is not None:
                    self._view_range = view
                    self._view_auto = False
                    self._restore_view_pending = True
            self._plot_style = self._normalize_plot_style(type_ii.get("plot_style"))
            self._current_plot_style = dict(self._plot_style)
            if self._settings_dialog is not None:
                self._settings_dialog.load_applied_style(self._plot_style)

            analysis_inputs = dict(type_ii.get("analysis_inputs") or {})
            speed_mode = self._normalize_speed_mode(analysis_inputs.get("speed_mode"))
            self.speed_mode_combo.setCurrentIndex(1 if speed_mode == "average" else 0)
            current_inputs = self._analysis_inputs_from_context()
            if self._results and not self._analysis_inputs_match_saved(analysis_inputs, current_inputs):
                self._results = {}
            saved_run_id = str((self._results or {}).get("analyzer_run_id") or "")
            if self._results and saved_run_id and saved_run_id != self._selected_run_id():
                self._results = {}
            self._refresh_run_combos()

            self._refresh_plot()
            self._update_fit_labels()
            self._update_analysis_input_labels()
            self._update_result_labels()
            self._sync_controls()
        finally:
            self._suppress_emit = False
        if emit_change:
            self._emit_session_changed()

    def _invalidate_results(self) -> None:
        self._results = {}

    def _invalidate_band_state(self, band: str) -> None:
        self._set_band_fit(band, None)
        self._invalidate_results()
        self._update_fit_labels()
        self._update_result_labels()
        self._sync_controls()

    def _on_active_band_changed(self, _index: int) -> None:
        self._sync_controls()

    def _on_add_points_toggled(self, checked: bool) -> None:
        if checked:
            self.status.showMessage(f"Click along the {self.band_combo.currentText().lower()} on the dynamic spectrum.")
        else:
            self.status.showMessage("Point capture paused.")

    def _on_speed_mode_changed(self, _index: int) -> None:
        if self._results:
            self._invalidate_results()
            self._update_result_labels()
            self.status.showMessage("Shock speed source changed. Recalculate plasma parameters.", 3000)
            self._emit_session_changed()
        if self._plot_mode == "bvr":
            self._refresh_plot()
        self._sync_controls()

    def _on_plot_clicked(self, event) -> None:
        if self._plot_mode != "spectrum":
            return
        if not self.add_points_button.isChecked() or event is None:
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.plot_item is None:
            return
        pos = event.scenePos()
        if not self.plot_item.sceneBoundingRect().contains(pos):
            return
        mapped = self.plot_item.vb.mapSceneToView(pos)
        x = float(mapped.x())
        y = float(mapped.y())
        if not (np.isfinite(x) and np.isfinite(y)):
            return

        band = self._active_band_key()
        self._band_points(band).append((x, y))
        self._invalidate_band_state(band)
        self._refresh_plot()
        self.status.showMessage(f"Added point to the {self.band_combo.currentText().lower()}.", 2500)
        self._emit_session_changed()

    def _undo_last_point(self) -> None:
        band = self._active_band_key()
        points = self._band_points(band)
        if not points:
            self.status.showMessage("No points to undo for the active band.", 2500)
            return
        points.pop()
        self._invalidate_band_state(band)
        self._refresh_plot()
        self.status.showMessage(f"Removed last point from the {self.band_combo.currentText().lower()}.", 2500)
        self._emit_session_changed()

    def _clear_active_band(self) -> None:
        band = self._active_band_key()
        points = self._band_points(band)
        if not points:
            self.status.showMessage("The active band has no points to clear.", 2500)
            return
        points.clear()
        self._invalidate_band_state(band)
        self._refresh_plot()
        self.status.showMessage(f"Cleared all points from the {self.band_combo.currentText().lower()}.", 2500)
        self._emit_session_changed()

    def _fit_band(self, band: str) -> None:
        times, freqs = self._points_to_arrays(self._band_points(band))
        fit = fit_power_law(times, freqs)
        self._set_band_fit(band, self._compact_fit_state(fit))
        self._invalidate_results()

    def _fit_active_band(self) -> None:
        band = self._active_band_key()
        try:
            self._fit_band(band)
        except ValueError as exc:
            QMessageBox.warning(self, "Type II Band-splitting", str(exc))
            self.status.showMessage(str(exc), 3500)
            return
        self._refresh_plot()
        self._update_fit_labels()
        self._update_result_labels()
        self._sync_controls()
        self.status.showMessage(f"Fitted the {self.band_combo.currentText().lower()}.", 2500)
        self._emit_session_changed()

    def _fit_both_bands(self) -> None:
        try:
            self._fit_band("upper")
            self._fit_band("lower")
        except ValueError as exc:
            QMessageBox.warning(self, "Type II Band-splitting", str(exc))
            self.status.showMessage(str(exc), 3500)
            return
        self._refresh_plot()
        self._update_fit_labels()
        self._update_result_labels()
        self._sync_controls()
        self.status.showMessage("Fitted both split bands.", 2500)
        self._emit_session_changed()

    def _calculate_parameters(self) -> None:
        if self._upper_fit is None or self._lower_fit is None:
            QMessageBox.information(self, "Type II Band-splitting", "Fit both bands before calculating.")
            return

        analysis_inputs = self._analysis_inputs_from_context()
        if not self._analysis_inputs_ready(analysis_inputs):
            message = (
                "Run the usual analysis window first so the initial/average shock speeds, "
                "shock heights, and starting frequency are available."
            )
            QMessageBox.information(self, "Type II Band-splitting", message)
            self.status.showMessage(message, 5000)
            return

        selected_shock_speed = self._selected_analysis_shock_speed(analysis_inputs)
        if selected_shock_speed is None:
            message = "The selected analyzer shock speed is unavailable."
            QMessageBox.information(self, "Type II Band-splitting", message)
            self.status.showMessage(message, 4000)
            return

        upper_t, upper_f = self._points_to_arrays(self._upper_points)
        lower_t, lower_f = self._points_to_arrays(self._lower_points)
        try:
            self._results = calculate_type_ii_parameters(
                upper_time_seconds=upper_t,
                upper_freqs_mhz=upper_f,
                lower_time_seconds=lower_t,
                lower_freqs_mhz=lower_f,
                upper_fit=self._upper_fit,
                lower_fit=self._lower_fit,
                analysis_start_freq_mhz=float(analysis_inputs["start_freq_mhz"]),
                analysis_shock_speed_km_s=float(selected_shock_speed),
                available_time_seconds=self.time_seconds,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Type II Band-splitting", str(exc))
            self.status.showMessage(str(exc), 3500)
            return
        run = self._selected_run()
        self._results["analyzer_run_id"] = str(run.get("id")) if run else ""
        self._results["analyzer_run_label"] = self._run_label(run) if run else ""

        self._update_result_labels()
        self._sync_controls()
        warning = str(self._results.get("warning") or "")
        if warning:
            self.status.showMessage(warning, 5000)
        else:
            self.status.showMessage("Calculated Type II band-splitting parameters.", 3000)
        self._emit_session_changed()

    def _fit_curve_samples(self, band: str) -> tuple[np.ndarray, np.ndarray] | None:
        fit = self._band_fit(band)
        points = self._band_points(band)
        if not fit or not points:
            return None
        times, _freqs = self._points_to_arrays(points)
        valid_times = times[np.isfinite(times) & (times > 0.0)]
        if valid_times.size < 2:
            return None
        xs = np.linspace(float(np.min(valid_times)), float(np.max(valid_times)), 400)
        ys = np.asarray(power_law(xs, float(fit["a"]), float(fit["b"])), dtype=float)
        return xs, ys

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

    def _refresh_spectrum_plot(self) -> None:
        arr = np.ascontiguousarray(np.asarray(self.display_data, dtype=np.float32))
        freq_edges = frequency_edges(self.freqs, default_step=self.frequency_step_mhz or 1.0)
        time_edges = axis_edges(self.time_seconds, default_step=self._time_step_seconds())
        x0 = float(time_edges[0])
        x1 = float(time_edges[-1])
        y0 = float(freq_edges[0])
        y1 = float(freq_edges[-1])

        self._show_spectrum_items()

        vmin, vmax = self._display_limits(arr)
        if vmin is None or vmax is None:
            self.image_item.clear()
        else:
            has_invalid = bool(np.any(~np.isfinite(arr)))
            if has_invalid:
                rgba = _rgba_image_from_cmap(arr, self.cmap, vmin=vmin, vmax=vmax)
                try:
                    self.image_item.setLookupTable(None, update=False)
                except Exception:
                    pass
                self.image_item.setImage(rgba, autoLevels=False)
            else:
                self.image_item.setImage(arr, autoLevels=False)
                self.image_item.setLevels((vmin, vmax))
                _color_map, lut = _mpl_cmap_to_lookup(self.cmap)
                if lut is not None:
                    self.image_item.setLookupTable(lut, update=False)

            self.image_item.setRect(x0, y0, x1 - x0, y1 - y0)

            if self.color_bar is not None:
                try:
                    self.color_bar.setLevels((vmin, vmax))
                    color_map, _lut = _mpl_cmap_to_lookup(self.cmap)
                    if color_map is not None:
                        self.color_bar.setColorMap(color_map)
                except Exception:
                    pass

        if self._upper_points:
            upper = np.asarray(self._upper_points, dtype=float)
            self._set_scatter_item_data(self.upper_scatter_item, upper[:, 0], upper[:, 1])
        else:
            self._set_scatter_item_data(self.upper_scatter_item, [], [])
        if self._lower_points:
            lower = np.asarray(self._lower_points, dtype=float)
            self._set_scatter_item_data(self.lower_scatter_item, lower[:, 0], lower[:, 1])
        else:
            self._set_scatter_item_data(self.lower_scatter_item, [], [])

        upper_curve = self._fit_curve_samples("upper")
        if upper_curve is not None:
            self._set_curve_item_data(self.upper_curve_item, upper_curve[0], upper_curve[1])
        else:
            self._set_curve_item_data(self.upper_curve_item, [], [])
        lower_curve = self._fit_curve_samples("lower")
        if lower_curve is not None:
            self._set_curve_item_data(self.lower_curve_item, lower_curve[0], lower_curve[1])
        else:
            self._set_curve_item_data(self.lower_curve_item, [], [])

    def _refresh_bvr_plot(self) -> None:
        profile = self._build_bvr_profile()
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
        if self._plot_mode == "bvr":
            try:
                self._refresh_bvr_plot()
            except ValueError as exc:
                self._plot_mode = "spectrum"
                self._set_bvr_button_checked(False)
                self._show_spectrum_items()
                self.status.showMessage(str(exc), 4000)
                self._refresh_spectrum_plot()
        else:
            self._refresh_spectrum_plot()

        self._apply_plot_theme()
        self._apply_view_after_refresh()

    def _update_fit_labels(self) -> None:
        def _set_for(band_fit: dict[str, Any] | None, eq_label: QLabel, stats_label: QLabel, band_name: str) -> None:
            band_symbol = "u" if "Upper" in band_name else "l"
            if not band_fit:
                eq_label.setText(self._detail_block(
                    f"{band_name}",
                    f"f<sub>{band_symbol}</sub>(t) not fitted",
                    muted=True,
                ))
                stats_label.setText(self._detail_block(
                    "Selected points",
                    str(len(self._band_points('upper' if 'Upper' in band_name else 'lower'))),
                ))
                return
            eq_label.setText(self._detail_block(
                f"{band_name}",
                f"f<sub>{band_symbol}</sub>(t) = {float(band_fit['a']):.2f} t<sup>-{float(band_fit['b']):.2f}</sup>",
            ))
            stats_label.setText(
                self._detail_block("R<sup>2</sup>", self._format_value(band_fit.get('r2'), 4) or "—")
                + self._detail_block("RMSE", self._format_value(band_fit.get('rmse'), 4) or "—")
                + self._detail_block("Selected points", str(int(band_fit.get('point_count', 0) or 0)))
            )

        _set_for(self._upper_fit, self.upper_fit_label, self.upper_stats_label, "Upper Fit")
        _set_for(self._lower_fit, self.lower_fit_label, self.lower_stats_label, "Lower Fit")

    def _update_analysis_input_labels(self) -> None:
        inputs = self._analysis_inputs_from_context()
        self.analyzer_fold_label.setText(self._detail_block("Newkirk model", f"{int(inputs.get('fold', 1) or 1)}-fold"))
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
            band = str(self._run_registry.get("analyzer_source_band") or "upper")
            self.analyzer_source_label.setText(
                self._detail_block("Source", f"{html.escape(self._run_label(run))} ({band} band run)")
            )
        elif self._analysis_inputs_ready(inputs):
            self.analyzer_source_label.setText(self._detail_block("Source", "the current Analyzer result"))
        else:
            self.analyzer_source_label.setText("")

        if self._analysis_inputs_ready(inputs):
            self.analyzer_status_label.setText(
                "<span style='color:#2e7d32;'><b>Analyzer reference data loaded.</b></span>"
            )
        else:
            self.analyzer_status_label.setText(
                "<span style='color:#b26a00;'><b>Analyzer input missing.</b></span><br>"
                "Run the usual Analyzer window first to populate the shock speeds, shock heights, and starting frequency."
            )

    def _update_result_labels(self) -> None:
        if not self._results:
            self.interval_label.setText(self._detail_block("Averaging interval", "—"))
            self.start_time_label.setText(self._detail_block("t<sub>start</sub>", "—"))
            self.start_freq_label.setText(
                self._detail_block("f<sub>u</sub>(t<sub>start</sub>)", "—")
                + self._detail_block("f<sub>l</sub>(t<sub>start</sub>)", "—")
            )
            self.avg_freqs_label.setText(
                self._detail_block("⟨f<sub>u</sub>⟩", "—")
                + self._detail_block("⟨f<sub>l</sub>⟩", "—")
            )
            self.bandwidth_label.setText(self._detail_block("⟨Δf⟩ = ⟨f<sub>u</sub> - f<sub>l</sub>⟩", "—"))
            self.upper_drift_label.setText(self._detail_block("⟨df<sub>u</sub>/dt⟩", "—"))
            self.compression_label.setText(self._detail_block("X = (⟨f<sub>u</sub>⟩ / ⟨f<sub>l</sub>⟩)<sup>2</sup>", "—"))
            self.mach_label.setText(self._detail_block("M<sub>A</sub>", "—"))
            self.alfven_speed_label.setText(self._detail_block("V<sub>A</sub>", "—"))
            self.magnetic_field_label.setText(self._detail_block("B", "—"))
            self.warning_label.setText("")
            return

        result = dict(self._results)
        self.interval_label.setText(self._detail_block(
            "Averaging interval",
            f"[{self._format_time(result.get('start_time_s'))}, {self._format_time(result.get('end_time_s'))}]",
        ))
        self.start_time_label.setText(self._detail_block(
            "t<sub>start</sub>",
            self._format_time(result.get('start_time_s')),
        ))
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
        self.compression_label.setText(self._detail_block(
            "X = (⟨f<sub>u</sub>⟩ / ⟨f<sub>l</sub>⟩)<sup>2</sup>",
            self._format_value(result.get('compression_ratio'), 4) or "—",
        ))
        self.mach_label.setText(self._detail_block(
            "M<sub>A</sub>",
            self._format_value(result.get('alfven_mach_number'), 4) or "—",
        ))
        self.alfven_speed_label.setText(self._detail_block(
            "V<sub>A</sub>",
            self._format_value(result.get('alfven_speed_km_s'), 2, ' km/s') or "—",
        ))
        self.magnetic_field_label.setText(self._detail_block(
            "B",
            self._format_value(result.get('magnetic_field_g'), 4, ' G') or "—",
        ))
        warning = str(result.get("warning") or "").strip()
        self.warning_label.setText(
            f"<span style='color:#b26a00;'><b>Warning:</b> {warning}</span>" if warning else ""
        )

    def _sync_controls(self) -> None:
        active_points = len(self._band_points(self._active_band_key()))
        spectrum_mode = self._plot_mode == "spectrum"
        self.add_points_button.setEnabled(spectrum_mode)
        self.undo_button.setEnabled(spectrum_mode and active_points > 0)
        self.clear_button.setEnabled(spectrum_mode and active_points > 0)
        self.fit_active_button.setEnabled(spectrum_mode and active_points >= 2)
        self.fit_both_button.setEnabled(spectrum_mode and len(self._upper_points) >= 2 and len(self._lower_points) >= 2)
        self.bvr_button.setEnabled(self._upper_fit is not None and self._lower_fit is not None and self._analysis_inputs_ready())
        inputs_ready = self._analysis_inputs_ready()
        self.speed_mode_combo.setEnabled(inputs_ready)
        self.calculate_button.setEnabled(self._upper_fit is not None and self._lower_fit is not None and inputs_ready)
        self.export_button.setEnabled(bool(self._results))
        for button in (self.zoom_box_button, self.pan_button, self.reset_view_button):
            button.setEnabled(spectrum_mode)

    def closeEvent(self, event) -> None:
        try:
            self._emit_session_changed()
        except Exception:
            pass
        event.accept()
