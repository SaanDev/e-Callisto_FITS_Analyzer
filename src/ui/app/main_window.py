"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import os
import platform
import re
import sys
import math
import json
import weakref
from datetime import date, datetime, timedelta, timezone
from urllib.parse import unquote, urlparse

import matplotlib.colors as mcolors
import numpy as np
from astropy.io import fits
from matplotlib import colormaps
from matplotlib.figure import Figure
from matplotlib.path import Path
from matplotlib.ticker import FixedLocator, FuncFormatter, LogLocator, NullFormatter, ScalarFormatter
from matplotlib.widgets import LassoSelector, RectangleSelector
from mpl_toolkits.axes_grid1 import make_axes_locatable
from PySide6.QtCore import QT_TRANSLATE_NOOP, QByteArray, QBuffer, QEasingCurve, QIODevice, QPropertyAnimation, QSettings, QSize, QStandardPaths, Qt, QThread, QThreadPool, QTimer, QUrl, Slot
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QFontDatabase,
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QFormLayout,
    QGraphicsView,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QProgressBar,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QAbstractItemView,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QSplitter,
    QStackedLayout,
    QStatusBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.backend.common.figure_export import FIGURE_EXPORT_FILTERS, figure_png_bytes, origin_restyled_copy, save_figure
from src.backend.session.analysis_log import append_csv_log, append_txt_summary, build_log_row
from src.backend.session.analysis_session import (
    from_legacy_max_intensity,
    from_project_payload as analysis_session_from_project_payload,
    normalize_session as normalize_analysis_session,
    to_project_payload as analysis_session_to_project_payload,
    validate_session_for_source,
)
from src.backend.session import analysis_workspace
from src.ui.common.i18n import (
    LANGUAGES,
    active_language,
    filled,
    joined,
    made_again,
    plural,
    save_language,
    tr,
)
from src.ui.common.live_language import keep_text, switch_language
from src.ui.radio.dialogs.type_ii_model_card import speed_mode_text
from src.ui.radio.dialogs.session_header import ask_name, session_icon
from src.backend.session.annotations import (
    DEFAULT_ANNOTATION_COLOR,
    DEFAULT_TEXT_FONT_SIZE,
    make_annotation,
    normalize_annotations,
    toggle_all_visibility,
)
from src.backend.radio.artemis import db_scale_for_header, describe_artemis, suggested_display_range
from src.backend.radio.image_picks import ImagePicks
from src.backend.radio.image_spectrum import IMAGE_CMAP, RELATIVE_UNIT, describe_image_source, forget_clipping, image_colormap
from src.backend.radio.batch_processing import (
    BACKGROUND_METHOD_MEAN,
    BACKGROUND_METHOD_MEDIAN,
    BACKGROUND_METHOD_PLOTUTIL,
    PLOTUTIL_DB_SCALE,
    normalize_background_method,
    subtract_background,
)
from src.backend.radio.frequency_axis import (
    finite_data_limits,
    format_frequency_mhz,
    frequency_edges,
    frequency_gap_spans,
    invalid_row_mask,
    log_frequency_ticks_mhz,
    masked_display_data,
    matplotlib_extent,
    percentile_data_limits,
    pyqtgraph_extent,
    rows_for_image,
    transparent_bad_cmap,
)
from src.backend.radio.fits_io import build_combined_header, extract_ut_start_sec, load_callisto_fits
from src.backend.radio.learmonth_axis import CORRECTED_KEY as LEARMONTH_CORRECTED_KEY
from src.backend.radio.radio_figures import (
    GoesOverlay,
    GraphText,
    Measurement,
    SpectrumGraph,
    SpectrumImage,
    SwavesPanel,
    dynamic_spectrum_figure,
    fit_graph_figure,
    goes_flux_figure,
    power_law_label,
)
from src.backend.space_weather.goes_overlay import (
    GOES_OVERLAY_CHANNEL_LABELS,
    GOES_OVERLAY_CHANNEL_ORDER,
    GoesOverlayPayload,
    goes_class_ticks_for_limits,
    goes_flux_axis_limits,
    preferred_goes_satellite_numbers_for_time,
)
from src.backend.session.measurements import MeasurementPoint, MeasurementResult, calculate_two_point_measurement
from src.backend.radio.burst_processor import combine_compatible, combined_combine_options
from src.backend.radio.callisto_naming import station_from_name
from src.backend.radio.callisto_timeline import describe_timeline, trimmed_paths
from src.backend.radio.density_models import DEFAULT_DENSITY_MODEL, density_model_label, normalize_density_model
from src.ui.app.recent_files import (
    add_recent_fits,
    add_recent_project,
    classify_dropped_paths,
    clear_recent_fits,
    clear_recent_projects,
    fits_entry_label,
    recent_fits_entries,
    recent_projects,
    is_legacy_solar_session_path,
    remove_recent_fits,
    remove_recent_project,
)
from src.backend.session.presets import (
    PRESET_SCHEMA_VERSION,
    build_preset,
    delete_preset,
    dump_presets_json,
    parse_presets_json,
    upsert_preset,
)
from src.backend.session.project_session import (
    STORAGE_EMBED,
    STORAGE_LINK,
    ProjectFormatError,
    ProjectPayload,
    project_storage,
    read_project,
    write_project,
)
from src.backend.session.solar_session import SolarSessionError, import_legacy_solar_session
from src.ui.space_weather.geomagnetic_card import GeomagneticCard
from src.ui.app.event_context_strip import EventContextController
from src.ui.app.event_figure_composer import ComposerState
from src.backend.space_weather.event_catalogs import SOURCE_LABELS as EVENT_SOURCE_LABELS, SOURCES as EVENT_SOURCES
from src.backend.radio.radio_figures import draw_event_strip
from src.ui.space_weather.geomagnetic_controller import (
    SOURCE_DOWNLOADER,
    GeomagneticController,
    autofetch_preference,
    set_autofetch_preference,
)
from src.ui.app.project_parts import (
    ControllerPart,
    ProjectCoordinator,
    ProjectSaveListener,
    ProjectSaveWorker,
    describe_storage_choice,
    human_size,
    projects_cache_root,
)
from src.backend.session.project_report import (
    ProjectReportFigure,
    ProjectReportInput,
)
from src.backend.session.provenance import build_provenance_payload, write_provenance_files
from src.backend.session.type_ii_events import method_text, model_comparison, repeatability, speed_values
from src.backend.radio.swaves import (
    DEFAULT_PAD_SECONDS as SWAVES_DEFAULT_PAD_SECONDS,
    SwavesPayload,
    format_log_frequency,
    log_frequency_ticks,
)
from src.backend.session.recovery_manager import (
    DEFAULT_MAX_SNAPSHOTS,
    latest_snapshot_path,
    load_recovery_snapshot,
    save_recovery_snapshot,
)
from src.backend.radio.noise_reduction import rowwise_baseline
from src.backend.radio.rfi_filters import clean_rfi, config_dict as rfi_config_dict
from src.backend.services.update_checker import (
    GITHUB_REPO,
    PLATFORM_LINUX,
    PLATFORM_MACOS,
    PLATFORM_WINDOWS,
    PACKAGE_DEB,
    current_arch,
    installer_name,
    linux_package_format,
)
from src.backend.session.view_config import (
    build_display_range_preset,
    build_view_config,
    delete_display_range_preset,
    dump_display_range_presets_json,
    dump_view_config_json,
    normalize_display_range,
    normalize_view_config,
    parse_display_range_presets_json,
    parse_view_config_json,
    upsert_display_range_preset,
)
from src.ui.widgets.responsive import ToolbarFitter
from src.ui.widgets.accelerated_plot_widget import (
    AcceleratedPlotWidget,
)
from src.ui.downloads.callisto_downloader import CallistoDownloaderApp
from src.ui.radio.dialogs.analyze_dialog import AnalyzeDialog
from src.ui.radio.dialogs.annotation_text_dialog import TextAnnotationDialog
from src.ui.radio.dialogs.batch_processing_dialog import BatchProcessingDialog
from src.ui.help.bug_report_dialog import BugReportDialog
from src.ui.help.citation_dialog import CitationDialog
from src.ui.help.user_guide_dialog import UserGuideDialog
from src.ui.radio.dialogs.combine_dialogs import (
    CombineFitsDialog,
    CombineFrequencyDialog,
    CombineTimeDialog,
    FrequencyCombineOptionsDialog,
)
from src.ui.radio.dialogs.display_range_dialog import DisplayRangeDialog
from src.ui.radio.dialogs.light_curve_frequency_dialog import LightCurveFrequencyDialog
from src.ui.radio.dialogs.light_curve_settings_dialog import LightCurveSettingsDialog
from src.ui.radio.dialogs.image_import_dialog import ImageImportDialog
from src.ui.radio.dialogs.max_intensity_dialog import MaxIntensityPlotDialog
from src.ui.radio.image_notes import image_point_notes
from src.ui.radio.dialogs.multi_station_comparison_dialog import MultiStationComparisonDialog
from src.ui.radio.dialogs.rfi_control_dialog import RFIControlDialog
from src.ui.radio.dialogs.type_ii_band_splitting_dialog import TypeIIBandSplittingDialog
from src.ui.space_weather.dst_index_gui import MainWindow as DstIndexWindow
from src.ui.radio.fits_header_viewer import FitsHeaderViewerDialog
from src.ui.common.backend_texts import backend_text
from src.ui.common.font_utils import normalize_font_family
from src.ui.space_weather.goes_sgps_gui import MainWindow as SepProtonWindow
from src.ui.space_weather.goes_xrs_gui import MainWindow as GoesXrsWindow
from src.ui.space_weather.kp_index_gui import MainWindow as KpIndexWindow
from src.ui.downloads.learmonth_downloader import LearmonthDownloaderApp
from src.ui.widgets.measurement_readout import MeasurementReadout
from src.ui.common.gui_shared import (
    MplCanvas,
    _install_linux_msgbox_fixer,
    clamp_minimum_size_to_screen,
    export_default_name,
    pick_export_path,
    resolve_export_path,
    resource_path,
)
from src.ui.app.gui_workers import (
    DownloaderComparisonWorker,
    DownloaderImportWorker,
    GoesOverlayLoadWorker,
    ProjectReportWorker,
    TimelineExtendWorker,
    TimelineProbeWorker,
    UpdateCheckWorker,
    UpdateDownloadWorker,
)
from src.ui.app.update_install import UpdateInstaller
from src.ui.common.mpl_style import style_axes
from src.ui.common.url_opener import open_url_robust
from src.ui.cme.cme_helper_client import CMEHelperClient
from src.version import APP_NAME, APP_ORG, APP_SPONSOR_URL, APP_VERSION, APP_WEBSITE, SOLAR_OBSERVER_URL
from src.ui.widgets.collapsible_sections import make_groups_collapsible, set_state_key

SIDEBAR_SECTIONS_SETTINGS_KEY = "ui/sidebar_sections_main"
FREQ_AXIS_SETTINGS_KEY = "ui/frequency_axis_scale"
FREQ_AXIS_LINEAR = "linear"
FREQ_AXIS_LOG = "log"


def _make_settings() -> QSettings:
    """Return the persistent settings store.

    Wrapped in a module-level factory so tests can redirect it to an isolated
    location (the two-arg QSettings(org, app) constructor always uses the
    native backend, which cannot be redirected).
    """
    return QSettings(APP_ORG, APP_NAME)


GOES_OVERLAY_CHANNEL_COLORS = {
    "xrsa": "#67f2ff",
    "xrsb": "#ffffff",
}
GOES_OVERLAY_LINE_WIDTH = 3.0

class MainWindow(QMainWindow):
    #: Segment rows shown before the timeline list starts scrolling.
    TIMELINE_VISIBLE_ROWS = 5


    # Convert digit differences (e.g., Ihot - Icold) to dB.
    DB_SCALE = 2500.0 / 256.0 / 25.4
    NOISE_CLIP_MIN = -100.0
    NOISE_CLIP_MAX = 100.0
    NOISE_SLIDER_MAX = 4000
    NOISE_SLIDER_MIN = 0
    NOISE_SLIDER_MID = NOISE_SLIDER_MAX // 2
    NOISE_CLIP_SCALE_LINEAR = "linear"
    NOISE_CLIP_SCALE_SIGNED_LOG = "signed_log"
    #: Background subtraction methods offered in the sidebar, in menu order.
    #: Median (dB) is the Plotutil recipe, so its product is already in dB.
    BACKGROUND_METHODS = (
        (BACKGROUND_METHOD_MEAN, QT_TRANSLATE_NOOP("", "Mean")),
        (BACKGROUND_METHOD_MEDIAN, QT_TRANSLATE_NOOP("", "Median")),
        (BACKGROUND_METHOD_PLOTUTIL, QT_TRANSLATE_NOOP("", "Median (dB)")),
    )
    DEFAULT_BACKGROUND_METHOD = BACKGROUND_METHOD_MEAN
    RAW_FITS_PRESET_NAME = "Raw FITS Percentile (5-98%)"
    RAW_FITS_VMIN_PERCENTILE = 5.0
    RAW_FITS_VMAX_PERCENTILE = 98.0
    DEFAULT_PRESET_SETTINGS_KEY = "processing/default_preset_name"
    DISPLAY_RANGE_PRESETS_SETTINGS_KEY = "view/display_range_presets_json"
    HW_DEFAULT_TICK_FONT_PX = 14
    HW_DEFAULT_AXIS_FONT_PX = 16
    HW_DEFAULT_TITLE_FONT_PX = 22
    #: Resolution of the OriginPro-style graphs embedded in the project report.
    REPORT_FIGURE_DPI = 220
    LIGHT_CURVE_SETTINGS_KEY = "analysis/light_curve_settings_json"
    LIGHT_CURVE_SETTINGS_DEFAULTS = {
        "mode": "single",
        "line_color": "#00e5ff",
        "line_width": 2.0,
        "show_frequency_label": True,
        "vertical_scale": 1.0,
        "opacity": 0.95,
        "line_style": "solid",
    }
    LIGHT_CURVE_COLOR_PALETTE = (
        "#00e5ff",
        "#ffb000",
        "#7bd88f",
        "#ff66c4",
        "#ffffff",
        "#c6a4ff",
        "#f95d6a",
        "#00d084",
    )

    def __init__(self, theme=None, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.theme = QApplication.instance().property("theme_manager") if QApplication.instance() else None
        if self.theme and hasattr(self.theme, "themeChanged"):
            self.theme.themeChanged.connect(self._on_theme_changed)
        if self.theme and hasattr(self.theme, "viewModeChanged"):
            self.theme.viewModeChanged.connect(lambda _mode: self._on_view_mode_changed())
        self._ui_settings = _make_settings()
        self._max_auto_clean_isolated = bool(
            self._ui_settings.value("processing/max_auto_clean_isolated", True, type=bool)
        )
        self._view_mode = (
            self._normalize_view_mode(self.theme.view_mode())
            if (self.theme and hasattr(self.theme, "view_mode"))
            else self._normalize_view_mode(self._ui_settings.value("ui/view_mode", "modern"))
        )
        self._freq_axis_scale = self._normalize_freq_axis_scale(
            self._ui_settings.value(FREQ_AXIS_SETTINGS_KEY, FREQ_AXIS_LINEAR)
        )

        self._timeline_thread = None
        self._timeline_worker = None
        self._timeline_undo_state = None
        self._timeline_running = False
        self._timeline_probe_worker = None
        self._combined_options = {}
        self._cme_helper_client = CMEHelperClient(theme_manager=self.theme, parent=self)
        self._cme_viewer = None
        self._sunpy_window = None
        self._gcs_window = None
        self._solar_data_analysis_window = None
        self._goes_window = None
        self._sep_window = None
        self._dst_window = None
        self._kp_window = None
        self._goes_overlay_enabled = False
        self._goes_overlay_payload: GoesOverlayPayload | None = None
        self._goes_overlay_payload_key: str | None = None
        self._goes_overlay_active_request: dict | None = None
        self._goes_overlay_inflight_key: str | None = None
        self._goes_overlay_thread = None
        self._goes_overlay_worker = None
        self._goes_overlay_mpl_ax = None
        self._rect_zoom_restore_goes_overlay = False

        #Linux Messagebox Fix
        _install_linux_msgbox_fixer()

        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        # Designed minimum is 1000x700, but never larger than the screen —
        # laptop displays (e.g. MacBook Air, ~1280x832 logical) must keep the
        # window shrinkable and fully visible.
        clamp_minimum_size_to_screen(self, 1000, 700)

        self.use_utc = False
        self.ut_start_sec = None
        self.use_db = False  # False = Digits (default), True = dB
        # Set when the loaded file came from ARTEMIS-IV. It carries the receiver
        # and its counts-to-dB scale, which differ from CALLISTO's.
        self._artemis_profile = None
        #: Set for a file that was made from an image, which has no receiver behind it.
        self._image_source = None
        self._image_picks_cache = None
        self._cmap_before_image = "Custom"
        self._image_import_dialog = None

        # --- Undo / Redo ---
        self._undo_stack = []
        self._redo_stack = []
        # Limit only applies to full data-state snapshots (zoom/pan history is lightweight)
        self._max_undo = 30  # prevent memory blow-up
        self._max_history_entries = 5000  # guardrail for view-history spam

        # --- View (zoom/pan) "home" + history ---
        self._home_view = None
        self._pan_start_view = None

        # --- Graph Properties (non-colormap) ---
        self.graph_title_override = ""  # empty = use context-aware default title
        self.graph_font_family = ""  # empty = use Matplotlib default

        self.tick_font_px = 11
        self.axis_label_font_px = 12
        self.title_font_px = 14
        self._hw_default_font_sizes_active = True

        self._colorbar_label_text = ""

        self.current_cmap_name = "Custom"
        self.lasso_active = False

        self.noise_clip_low = 0.0
        self.noise_clip_high = 0.0
        self.noise_clip_scale = self.NOISE_CLIP_SCALE_LINEAR
        self.noise_clip_min = self.NOISE_CLIP_MIN
        self.noise_clip_max = self.NOISE_CLIP_MAX
        self.noise_vmin = None
        self.noise_vmax = None

        # The method picked in the sidebar, and the one behind the product on
        # screen (None while the raw data are shown). They differ until the
        # user clicks Subtract Background.
        self.background_method = self.DEFAULT_BACKGROUND_METHOD
        self._background_applied_method = None

        self.current_display_data = None
        self._current_plot_source_data = None

        # --- Graph Properties: style flags ---
        self.title_bold = False
        self.title_italic = False

        self.axis_bold = False
        self.axis_italic = False

        self.ticks_bold = False
        self.ticks_italic = False

        self.remove_titles = False

        self._build_toolbar()
        self._refresh_toolbar_icons()

        # Debounce timer for smooth slider updates
        self.noise_smooth_timer = QTimer()
        self.noise_smooth_timer.setInterval(12)
        self.noise_smooth_timer.setSingleShot(True)
        self.noise_smooth_timer.timeout.connect(self.update_noise_live)
        self.noise_commit_timer = QTimer()
        self.noise_commit_timer.setInterval(80)
        self.noise_commit_timer.setSingleShot(True)
        self.noise_commit_timer.timeout.connect(self._commit_noise_live_update)

        self._noise_undo_pending = False
        self._noise_slider_drag_active = False
        self._noise_preview_active = False
        self._noise_slider_sync_guard = False

        self._import_thread = None
        self._import_worker = None
        self._comparison_thread = None
        self._comparison_worker = None
        self._update_thread = None
        self._update_worker = None
        self._update_download_thread = None
        self._update_download_worker = None
        self._update_download_progress_dialog = None
        self._update_installer = UpdateInstaller(self)
        self._closing_for_update = False
        self._project_report_thread = None
        self._project_report_worker = None
        self._project_report_progress_dialog = None
        self._update_check_interactive = True
        self._import_progress_dialog = None
        self._batch_processing_dialog = None
        self._multi_station_comparison_dialog = None
        self._downloader_date_time_state = None
        self._bug_report_dialog = None
        self._citation_dialog = None
        self._user_guide_dialog = None

        # Processing audit + derived state
        self._processing_log = []
        self._last_time_sync_context = {}
        self._active_preset_snapshot = None

        # RFI state
        self._rfi_dialog = None
        self._rfi_config = rfi_config_dict(
            enabled=True,
            kernel_time=3,
            kernel_freq=3,
            channel_z_threshold=6.0,
            percentile_clip=99.5,
            masked_channel_indices=[],
            applied=False,
        )
        self._rfi_preview_data = None
        self._rfi_preview_masked = []

        # Annotation state
        self._annotations = []
        self._annotations_visible = True
        self._annotation_mode = None
        self._annotation_click_points = []
        self._annotation_pending_text = ""
        self._annotation_pending_text_style = {}
        self._annotation_target_index = None
        self._annotation_mpl_cid = None
        self._annotation_artists = []
        self._annotation_style_defaults = self._merge_annotation_style_defaults()

        # Transient ruler/measurement state
        self._measurement_result: MeasurementResult | None = None
        self._measurement_capture_points = []
        self._measurement_mpl_cid = None
        self._measurement_artists = []

        # Light-curve overlay state
        self._light_curve_frequency_mhz = None
        self._light_curve_records = []
        self._light_curve_mpl_artists = []
        self._light_curve_settings = self._load_light_curve_settings()
        self._light_curve_settings_dialog = None

        # Autosave / crash-recovery state
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(180000)
        self._autosave_timer.timeout.connect(self._perform_autosave)
        self._autosave_timer.start()
        self._previous_clean_exit = bool(self._ui_settings.value("runtime/clean_exit", True, type=bool))
        self._ui_settings.setValue("runtime/clean_exit", False)

        # Canvas
        self.canvas = MplCanvas(self, width=10, height=6)
        style_axes(self.canvas.ax)

        # Hardware-accelerated plotting canvas (full graph area when enabled)
        self.accel_canvas = AcceleratedPlotWidget(self)
        self.use_hw_live_preview = bool(self.accel_canvas.is_available)
        if self.accel_canvas.is_available:
            self.accel_canvas.mousePositionChanged.connect(self.on_accel_mouse_motion_status)
            self.accel_canvas.viewInteractionFinished.connect(self._on_accel_view_interaction_finished)
            self.accel_canvas.rectZoomFinished.connect(self._on_accel_rect_zoom_finished)
            self.accel_canvas.lassoFinished.connect(self._on_accel_lasso_finished)
            self.accel_canvas.driftPointAdded.connect(self._on_accel_drift_point_added)
            self.accel_canvas.driftCaptureFinished.connect(self._on_accel_drift_capture_finished)
            self.accel_canvas.measurementCaptureFinished.connect(self._on_accel_measurement_capture_finished)
            self.accel_canvas.annotationCaptureFinished.connect(self._on_accel_annotation_capture_finished)
            self.accel_canvas.annotationCaptureCancelled.connect(self._on_accel_annotation_capture_cancelled)
            self.accel_canvas.plotClicked.connect(self._on_accel_plot_clicked)

        self.canvas.mpl_connect("scroll_event", self.on_scroll_zoom)
        self._cid_press = self.canvas.mpl_connect("button_press_event", self.on_mouse_press)
        self._cid_release = self.canvas.mpl_connect("button_release_event", self.on_mouse_release)
        self._cid_motion = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
        self._cid_motion_status = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_motion_status)

        self._apply_mpl_theme()
        self._apply_accel_theme()

        self._panning = False
        self._last_pan_xy = None

        # --- Navigation state (pan/scroll lock + rectangle zoom) ---
        self.nav_locked = False  # False = normal pan + scroll zoom
        self.rect_zoom_active = False  # True only while RectangleSelector is active
        self._rect_selector = None  # RectangleSelector instance

        # Colorbar
        self.current_colorbar = None
        self.current_cax = None

        # --- STEREO/SWAVES companion panel ---
        self._swaves_payload = None
        self._swaves_visible = True
        self._swaves_pad_seconds = int(SWAVES_DEFAULT_PAD_SECONDS)
        self._swaves_dialog = None
        self._swaves_ax = None
        self._swaves_cax = None
        self._swaves_colorbar = None
        self._swaves_colorbar_label_text = ""

        # Statusbar
        self.setStatusBar(QStatusBar())
        self.update_status_label = QLabel(tr("Updates: not checked"))
        self.update_status_label.setStyleSheet("padding-right: 12px;")
        self.statusBar().addPermanentWidget(self.update_status_label)
        # Permanent label on right side for cursor coordinates
        self.cursor_label = QLabel("")
        self.cursor_label.setStyleSheet("padding-right: 8px;")
        self.statusBar().addPermanentWidget(self.cursor_label)

        # =========================
        # LEFT SIDEBAR (CROSS-PLATFORM SAFE)
        # Put this whole block where you currently build:
        #   slider_group, units_group_box, graph_group, main_layout, container
        #
        # Required imports (add if missing):
        #   from PySide6.QtWidgets import QScrollArea, QFrame
        # =========================

        # -------------------------
        # Noise clipping sliders
        # -------------------------
        self.lower_slider = QSlider(Qt.Horizontal)
        self.lower_slider.setRange(self.NOISE_SLIDER_MIN, self.NOISE_SLIDER_MAX)
        self.lower_slider.setSingleStep(1)
        self.lower_slider.setPageStep(50)
        self.lower_slider.setValue(self._noise_threshold_to_slider(self.noise_clip_low))

        self.upper_slider = QSlider(Qt.Horizontal)
        self.upper_slider.setRange(self.NOISE_SLIDER_MIN, self.NOISE_SLIDER_MAX)
        self.upper_slider.setSingleStep(1)
        self.upper_slider.setPageStep(50)
        self.upper_slider.setValue(self._noise_threshold_to_slider(self.noise_clip_high))
        for slider in (self.lower_slider, self.upper_slider):
            slider.setToolTip(
                tr("Sets the color-scale limits only. The data are never modified; "
                   "use Background Subtraction above to change them.")
            )

        slider_group = QGroupBox(tr("Noise Clipping Thresholds"))
        set_state_key(slider_group, "Noise Clipping Thresholds")
        self.slider_group = slider_group
        slider_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        slider_layout = QVBoxLayout(slider_group)
        slider_layout.setContentsMargins(12, 12, 12, 12)
        slider_layout.setSpacing(8)

        low_row = QHBoxLayout()
        low_row.setSpacing(8)
        lbl_low = QLabel(tr("Lower Threshold"))
        lbl_low.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lbl_low.setSizePolicy(QSizePolicy.MinimumExpanding, QSizePolicy.Preferred)
        low_value_card = QFrame()
        low_value_card.setObjectName("NoiseThresholdValueCard")
        low_value_layout = QVBoxLayout(low_value_card)
        low_value_layout.setContentsMargins(8, 5, 8, 5)
        low_value_layout.setSpacing(0)
        self.lower_value_label = QLabel("")
        self.lower_value_label.setObjectName("NoiseThresholdPrimary")
        self.lower_value_label.setAlignment(Qt.AlignRight | Qt.AlignBottom)
        self.lower_value_sub_label = QLabel("")
        self.lower_value_sub_label.setObjectName("NoiseThresholdSecondary")
        self.lower_value_sub_label.setAlignment(Qt.AlignRight | Qt.AlignTop)
        low_value_layout.addWidget(self.lower_value_label)
        low_value_layout.addWidget(self.lower_value_sub_label)
        low_value_card.setMinimumWidth(104)
        low_value_row = QHBoxLayout()
        low_value_row.setContentsMargins(0, 0, 0, 0)
        low_value_row.addStretch(1)
        low_value_row.addWidget(low_value_card, 0)
        low_row.addWidget(lbl_low)
        low_row.addLayout(low_value_row)
        slider_layout.addLayout(low_row)
        slider_layout.addWidget(self.lower_slider)

        high_row = QHBoxLayout()
        high_row.setSpacing(8)
        lbl_high = QLabel(tr("Upper Threshold"))
        lbl_high.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lbl_high.setSizePolicy(QSizePolicy.MinimumExpanding, QSizePolicy.Preferred)
        high_value_card = QFrame()
        high_value_card.setObjectName("NoiseThresholdValueCard")
        high_value_layout = QVBoxLayout(high_value_card)
        high_value_layout.setContentsMargins(8, 5, 8, 5)
        high_value_layout.setSpacing(0)
        self.upper_value_label = QLabel("")
        self.upper_value_label.setObjectName("NoiseThresholdPrimary")
        self.upper_value_label.setAlignment(Qt.AlignRight | Qt.AlignBottom)
        self.upper_value_sub_label = QLabel("")
        self.upper_value_sub_label.setObjectName("NoiseThresholdSecondary")
        self.upper_value_sub_label.setAlignment(Qt.AlignRight | Qt.AlignTop)
        high_value_layout.addWidget(self.upper_value_label)
        high_value_layout.addWidget(self.upper_value_sub_label)
        high_value_card.setMinimumWidth(104)
        high_value_row = QHBoxLayout()
        high_value_row.setContentsMargins(0, 0, 0, 0)
        high_value_row.addStretch(1)
        high_value_row.addWidget(high_value_card, 0)
        high_row.addWidget(lbl_high)
        high_row.addLayout(high_value_row)
        slider_layout.addLayout(high_row)
        slider_layout.addWidget(self.upper_slider)

        self.noise_log_scale_chk = QCheckBox(tr("Logarithmic Threshold Scale"))
        self.noise_log_scale_chk.setChecked(False)
        slider_layout.addWidget(self.noise_log_scale_chk)
        self._update_noise_clip_value_labels()

        # -------------------------
        # Units Group (Intensity + Time in one row)
        # -------------------------
        self.units_group_box = QGroupBox(tr("Units"))
        set_state_key(self.units_group_box, "Units")
        self.units_group_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        units_layout = QVBoxLayout(self.units_group_box)
        units_layout.setContentsMargins(12, 12, 12, 12)
        units_layout.setSpacing(10)

        # ---- Horizontal container for Intensity + Time ----
        units_row = QHBoxLayout()
        units_row.setSpacing(24)

        # ===== Intensity column =====
        intensity_col = QVBoxLayout()
        intensity_col.setSpacing(6)

        intensity_label = QLabel(tr("Intensity"))
        intensity_label.setProperty("section", True)

        self.units_digits_radio = QRadioButton(tr("Digits"))
        self.units_db_radio = QRadioButton("dB")
        self.units_digits_radio.setChecked(True)

        self.units_group = QButtonGroup(self)
        self.units_group.addButton(self.units_digits_radio)
        self.units_group.addButton(self.units_db_radio)

        intensity_col.addWidget(intensity_label)
        intensity_col.addWidget(self.units_digits_radio)
        intensity_col.addWidget(self.units_db_radio)
        intensity_col.addStretch(1)

        # ===== Time column =====
        time_col = QVBoxLayout()
        time_col.setSpacing(6)

        time_label = QLabel(tr("Time"))
        time_label.setProperty("section", True)

        self.time_sec_radio = QRadioButton(tr("Seconds"))
        self.time_ut_radio = QRadioButton("UT")
        self.time_sec_radio.setChecked(True)

        self.time_group = QButtonGroup(self)
        self.time_group.addButton(self.time_sec_radio)
        self.time_group.addButton(self.time_ut_radio)

        time_col.addWidget(time_label)
        time_col.addWidget(self.time_sec_radio)
        time_col.addWidget(self.time_ut_radio)
        time_col.addStretch(1)

        # ---- Add both columns to the row ----
        units_row.addLayout(intensity_col, 1)
        units_row.addLayout(time_col, 1)

        # ---- Add row to Units group ----
        units_layout.addLayout(units_row)
        units_layout.addStretch(1)

        self.axis_group_box = QGroupBox(tr("Axis"))
        set_state_key(self.axis_group_box, "Axis")
        self.axis_group_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        axis_layout = QVBoxLayout(self.axis_group_box)
        axis_layout.setContentsMargins(12, 12, 12, 12)
        axis_layout.setSpacing(6)

        axis_label = QLabel(tr("Frequency scale"))
        axis_label.setProperty("section", True)

        self.axis_linear_radio = QRadioButton(tr("Linear"))
        self.axis_log_radio = QRadioButton(tr("Log"))
        self.axis_linear_radio.setToolTip(tr("Frequency axis proportional to MHz"))
        self.axis_log_radio.setToolTip(tr("Frequency axis proportional to log10(MHz)"))
        self.axis_linear_radio.setChecked(self._freq_axis_scale != FREQ_AXIS_LOG)
        self.axis_log_radio.setChecked(self._freq_axis_scale == FREQ_AXIS_LOG)

        self.axis_scale_group = QButtonGroup(self)
        self.axis_scale_group.addButton(self.axis_linear_radio)
        self.axis_scale_group.addButton(self.axis_log_radio)
        self.axis_linear_radio.toggled.connect(self._on_freq_axis_scale_toggled)

        axis_layout.addWidget(axis_label)
        axis_layout.addWidget(self.axis_linear_radio)
        axis_layout.addWidget(self.axis_log_radio)

        # -------------------------
        # Graph Properties Group
        # -------------------------
        def _section_label(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setObjectName("SectionLabel")
            return lbl

        def _spin_row(label_text: str, spin: QSpinBox) -> QWidget:
            w = QWidget()
            row = QHBoxLayout(w)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            label = QLabel(label_text)
            label.setWordWrap(False)
            label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

            spin.setMinimumWidth(90)
            spin.setMaximumWidth(110)
            spin.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            row.addWidget(label, 1)
            row.addWidget(spin, 0, Qt.AlignRight)
            return w

        def _style_row(label_text: str, cb_bold: QCheckBox, cb_italic: QCheckBox) -> QWidget:
            w = QWidget()
            row = QHBoxLayout(w)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            label = QLabel(label_text)
            label.setWordWrap(False)
            label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

            row.addWidget(label, 1)
            row.addWidget(cb_bold, 0)
            row.addWidget(cb_italic, 0)
            return w

        self.graph_group = QGroupBox(tr("Graph Properties"))
        set_state_key(self.graph_group, "Graph Properties")
        self.graph_group.setEnabled(False)
        self.graph_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        graph_layout = QVBoxLayout(self.graph_group)
        graph_layout.setContentsMargins(12, 12, 12, 12)
        graph_layout.setSpacing(8)

        # Appearance
        graph_layout.addWidget(_section_label(tr("Appearance")))

        self.cmap_combo = QComboBox()
        self.cmap_combo.addItems([
            "Custom", "viridis", "plasma", "inferno", "magma",
            "cividis", "turbo", "RdYlBu", "jet", "cubehelix", "bone_r",
        ])
        keep_text(self.cmap_combo)
        graph_layout.addWidget(QLabel(tr("Colormap")))
        graph_layout.addWidget(self.cmap_combo)

        self.font_combo = QComboBox()
        self.font_combo.addItem("Default")
        for f in sorted(QFontDatabase.families()):
            self.font_combo.addItem(f)

        graph_layout.addWidget(QLabel(tr("Font family")))
        graph_layout.addWidget(self.font_combo)

        graph_layout.addSpacing(8)

        # Text
        graph_layout.addWidget(_section_label(tr("Text")))

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(tr("Custom title (leave empty for default)"))
        self.title_edit.setMinimumHeight(20)
        graph_layout.addWidget(QLabel(tr("Graph title")))
        graph_layout.addWidget(self.title_edit)

        self.remove_titles_chk = QCheckBox(tr("Remove Titles"))
        graph_layout.addWidget(self.remove_titles_chk)

        graph_layout.addSpacing(8)

        # Font sizes
        graph_layout.addWidget(_section_label(tr("Font sizes")))

        self.tick_font_spin = QSpinBox()
        self.tick_font_spin.setRange(6, 60)
        self.tick_font_spin.setValue(self.tick_font_px)
        graph_layout.addWidget(_spin_row(tr("Tick labels (px)"), self.tick_font_spin))

        self.axis_font_spin = QSpinBox()
        self.axis_font_spin.setRange(6, 60)
        self.axis_font_spin.setValue(self.axis_label_font_px)
        graph_layout.addWidget(_spin_row(tr("Axis labels (px)"), self.axis_font_spin))

        self.title_font_spin = QSpinBox()
        self.title_font_spin.setRange(6, 80)
        self.title_font_spin.setValue(self.title_font_px)
        graph_layout.addWidget(_spin_row(tr("Title (px)"), self.title_font_spin))

        graph_layout.addSpacing(8)

        # Text style
        graph_layout.addWidget(_section_label(tr("Text style")))

        self.title_bold_chk = QCheckBox(tr("Bold"))
        self.title_italic_chk = QCheckBox(tr("Italic"))
        graph_layout.addWidget(_style_row(tr("Title"), self.title_bold_chk, self.title_italic_chk))

        self.axis_bold_chk = QCheckBox(tr("Bold"))
        self.axis_italic_chk = QCheckBox(tr("Italic"))
        graph_layout.addWidget(_style_row(tr("Axis labels"), self.axis_bold_chk, self.axis_italic_chk))

        self.ticks_bold_chk = QCheckBox(tr("Bold"))
        self.ticks_italic_chk = QCheckBox(tr("Italic"))
        graph_layout.addWidget(_style_row(tr("Tick labels"), self.ticks_bold_chk, self.ticks_italic_chk))

        graph_layout.addStretch(1)

        self.analysis_summary_group = QGroupBox(tr("Analysis Sessions"))
        set_state_key(self.analysis_summary_group, "Analysis Sessions")
        self.analysis_summary_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        analysis_summary_layout = QVBoxLayout(self.analysis_summary_group)
        analysis_summary_layout.setContentsMargins(12, 12, 12, 12)
        analysis_summary_layout.setSpacing(6)
        # One named session per Type II lane (A1f, A1h, B1 ...): its own maxima and
        # Analyzer fit. The Maximum-Intensity and Analyzer windows show the one selected.
        self.analysis_session_list = QListWidget()
        keep_text(self.analysis_session_list)
        self.analysis_session_list.setMaximumHeight(110)
        self.analysis_session_list.setToolTip(
            tr("Named analysis sessions on this spectrum. Lasso a lane, then New makes a session from it. "
               "Select one to show it in the Maximum-Intensity and Analyzer windows; double-click opens it.")
        )
        self.analysis_session_list.currentRowChanged.connect(self._on_analysis_session_row_changed)
        self.analysis_session_list.itemDoubleClicked.connect(lambda _item: self._open_or_focus_max_dialog(self._analysis_session))
        analysis_summary_layout.addWidget(self.analysis_session_list)
        session_buttons = QGridLayout()
        session_buttons.setSpacing(4)
        self.new_analysis_session_btn = QPushButton(tr("New"))
        self.new_analysis_session_btn.setToolTip(tr("A new named session from the plot on show (lasso a lane first)."))
        self.new_analysis_session_btn.clicked.connect(lambda: self.new_analysis_session())
        self.rename_analysis_session_btn = QPushButton(tr("Rename"))
        self.rename_analysis_session_btn.clicked.connect(lambda: self.rename_analysis_session())
        self.duplicate_analysis_session_btn = QPushButton(tr("Copy"))
        self.duplicate_analysis_session_btn.setToolTip(tr("Duplicate the selected session."))
        self.duplicate_analysis_session_btn.clicked.connect(lambda: self.duplicate_analysis_session())
        self.delete_analysis_session_btn = QPushButton(tr("Delete"))
        self.delete_analysis_session_btn.clicked.connect(lambda: self.delete_analysis_session())
        self._session_buttons_layout = session_buttons
        self._arrange_session_buttons()
        analysis_summary_layout.addLayout(session_buttons)
        self.analysis_summary_label = QLabel(tr("No analysis session loaded."))
        self.analysis_summary_label.setWordWrap(True)
        analysis_summary_layout.addWidget(self.analysis_summary_label)

        self.timeline_group = self._build_timeline_section()
        self.background_group = self._build_background_section()

        self.measurement_readout = MeasurementReadout(tr("Ruler Measurement"), self)
        self.measurement_readout.clearRequested.connect(self.clear_ruler_measurement)

        # Geomagnetic response to the selected event: a summary card here and
        # a full window, both fed by one controller (never an automatic pop-up).
        self._geomagnetic = GeomagneticController(self)
        self._geomagnetic_window = None
        self.geomagnetic_card = GeomagneticCard(self._geomagnetic)
        self.geomagnetic_card.openWindowRequested.connect(self.open_geomagnetic_window)
        # Flares, CMEs, DONKI and bursts as lanes above the spectrum.
        self._event_context = EventContextController(self)
        # The event-figure composer's settings live here, so they are saved
        # with the project whether or not its window is open.
        self._composer_state = ComposerState(self)
        self._composer_window = None
        self._shock_cme_window = None
        self._event_strip_ax = None
        self._event_strip_hits = []
        self._event_strip_hover_cid = None
        self._event_strip_refresh_pending = False

        # -------------------------
        # Build the LEFT PANEL as a widget, then put it in a ScrollArea
        # This is the key fix for Windows (no overlaps, no clipping).
        # -------------------------
        side_panel_widget = QWidget()
        side_panel_layout = QVBoxLayout(side_panel_widget)
        side_panel_layout.setContentsMargins(10, 10, 10, 10)
        side_panel_layout.setSpacing(10)

        side_panel_layout.addWidget(self.timeline_group)
        side_panel_layout.addWidget(self.background_group)
        side_panel_layout.addWidget(slider_group)
        side_panel_layout.addWidget(self.units_group_box)
        side_panel_layout.addWidget(self.axis_group_box)
        side_panel_layout.addWidget(self.graph_group)
        side_panel_layout.addWidget(self.analysis_summary_group)
        side_panel_layout.addWidget(self.geomagnetic_card)
        side_panel_layout.addWidget(self.measurement_readout)
        side_panel_layout.addStretch(1)

        # Consistent width for all groups (better on Windows DPI scaling)
        SIDEBAR_W = 268
        self.timeline_group.setMaximumWidth(SIDEBAR_W)
        self.background_group.setMaximumWidth(SIDEBAR_W)
        slider_group.setMaximumWidth(SIDEBAR_W)
        self.units_group_box.setMaximumWidth(SIDEBAR_W)
        self.axis_group_box.setMaximumWidth(SIDEBAR_W)
        self.graph_group.setMaximumWidth(SIDEBAR_W)
        self.analysis_summary_group.setMaximumWidth(SIDEBAR_W)
        self.geomagnetic_card.setMaximumWidth(SIDEBAR_W)
        self.measurement_readout.setMaximumWidth(SIDEBAR_W)

        # Sidebar collapse/expand uses the same method as the Solar Image
        # Analysis window: a draggable splitter plus a full-height arrow handle
        # on the viewer's left edge, with an animated maximumWidth slide.
        self._sidebar_min_width = SIDEBAR_W + 16
        self._sidebar_max_width = self._sidebar_min_width + 40
        self._sidebar_animation = None
        self._sidebar_collapsed = False

        self.side_scroll = QScrollArea()
        self.side_scroll.setObjectName("SidebarScroll")
        self.side_scroll.setWidgetResizable(True)
        self.side_scroll.setFrameShape(QFrame.NoFrame)
        self.side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.side_scroll.setMinimumWidth(self._sidebar_min_width)
        self.side_scroll.setMaximumWidth(self._sidebar_max_width)
        self.side_scroll.setWidget(side_panel_widget)

        self.sidebar_toggle_btn = QToolButton()
        self.sidebar_toggle_btn.setObjectName("SidebarToggleButton")
        self.sidebar_toggle_btn.setArrowType(Qt.LeftArrow)
        self.sidebar_toggle_btn.setAutoRaise(True)
        self.sidebar_toggle_btn.setFixedWidth(18)
        self.sidebar_toggle_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.sidebar_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_toggle_btn.setFocusPolicy(Qt.NoFocus)
        self.sidebar_toggle_btn.setToolTip(tr("Hide the controls sidebar"))
        self.sidebar_toggle_btn.clicked.connect(self.toggle_left_sidebar)

        # -------------------------
        # Style (safe sizes, no tiny max-heights)
        # -------------------------
        if not (self.theme and hasattr(self.theme, "set_view_mode")):
            dark = self._is_dark_ui()
            self.side_scroll.setStyleSheet(
                self._sidebar_panel_qss(dark) + self._classic_sidebar_qss(dark)
            )

        # -------------------------
        # Main layout: draggable splitter (sidebar | viewer) with the
        # full-height collapse handle on the viewer's left edge.
        # -------------------------
        self.plot_stack_host = QWidget()
        self.plot_stack = QStackedLayout(self.plot_stack_host)
        self.plot_stack.setContentsMargins(0, 0, 0, 0)
        self.plot_stack.setSpacing(0)
        self.plot_stack.addWidget(self.canvas)
        self.plot_stack.addWidget(self.accel_canvas)
        self.plot_stack.setCurrentWidget(self.accel_canvas if self.use_hw_live_preview else self.canvas)

        viewer_panel = QWidget()
        viewer_layout = QHBoxLayout(viewer_panel)
        viewer_layout.setContentsMargins(3, 0, 0, 0)
        viewer_layout.setSpacing(5)
        viewer_layout.addWidget(self.sidebar_toggle_btn)
        viewer_layout.addWidget(self.plot_stack_host, 1)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.side_scroll)
        splitter.addWidget(viewer_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([self._sidebar_min_width, 1000])
        self.main_splitter = splitter

        container = QWidget()
        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(8, 8, 8, 8)
        container_layout.setSpacing(0)
        container_layout.addWidget(splitter)
        self.setCentralWidget(container)
        self._set_sidebar_collapsed(False, animate=False)

        self._normalize_sidebar_section_layouts()
        make_groups_collapsible(
            self.side_scroll.widget(),
            on_expand=self._reapply_sidebar_gating,
            settings=self._ui_settings,
            settings_key=SIDEBAR_SECTIONS_SETTINGS_KEY,
        )
        self._refresh_timeline_panel()
        # Building the sections showed every card's controls; hide the
        # conditional ones again (opening a section later does the same).
        self.geomagnetic_card.refresh_state()

        # ----- Menu Bar -----
        menubar = self.menuBar()

        # File Menu
        file_menu = menubar.addMenu(tr("File"))

        # --- Open ---
        self.open_action = QAction(tr("Open"), self)
        file_menu.addAction(self.open_action)

        self.recent_files_menu = QMenu(tr("Recent Files"), self)
        file_menu.addMenu(self.recent_files_menu)

        self.combine_fits_action = QAction(tr("Combine FITS Files..."), self)
        file_menu.addAction(self.combine_fits_action)

        self.import_image_action = QAction(tr("Import from Image..."), self)
        self.import_image_action.setToolTip(tr("Rebuild a spectrum from a picture of it, such as a PNG or a GIF."))
        file_menu.addAction(self.import_image_action)
        self.import_image_action.triggered.connect(self.open_image_import)

        file_menu.addSeparator()

        # --- Project (session) ---
        self.open_project_action = QAction(tr("Open Project..."), self)
        self.open_project_action.setShortcut("Ctrl+Shift+O")
        file_menu.addAction(self.open_project_action)

        self.recent_projects_menu = QMenu(tr("Recent Projects"), self)
        file_menu.addMenu(self.recent_projects_menu)
        self._rebuild_recent_menu()

        self.save_project_action = QAction(tr("Save Project"), self)
        self.save_project_action.setShortcut("Ctrl+S")
        file_menu.addAction(self.save_project_action)

        self.save_project_as_action = QAction(tr("Save Project As..."), self)
        self.save_project_as_action.setShortcut("Ctrl+Shift+S")
        file_menu.addAction(self.save_project_as_action)

        self.recover_last_session_action = QAction(tr("Recover Last Session..."), self)
        file_menu.addAction(self.recover_last_session_action)

        self.generate_project_report_action = QAction(tr("Generate Project Report..."), self)
        file_menu.addAction(self.generate_project_report_action)

        file_menu.addSeparator()

        # --- Save As (disabled for main window) ---
        self.save_action = QAction(tr("Save As"), self)
        self.save_action.setEnabled(False)
        file_menu.addAction(self.save_action)

        # --- Export As submenu ---
        export_menu = QMenu(tr("Export As"), self)
        file_menu.addMenu(export_menu)

        self.export_figure_action = QAction(tr("Export Figure"), self)
        export_menu.addAction(self.export_figure_action)
        self.export_figure_action.triggered.connect(self.export_figure)

        self.export_fits_action = QAction(tr("Export to FIT"), self)
        export_menu.addAction(self.export_fits_action)
        self.export_fits_action.triggered.connect(self.export_to_fits)

        self.export_provenance_action = QAction(tr("Export Provenance Report..."), self)
        export_menu.addAction(self.export_provenance_action)
        self.export_provenance_action.triggered.connect(self.export_provenance_report)

        self.export_analysis_log_action = QAction(tr("Export Analysis Log..."), self)
        export_menu.addAction(self.export_analysis_log_action)
        self.export_analysis_log_action.triggered.connect(self.export_analysis_log)

        export_menu.addSeparator()
        self.event_figure_action = QAction(tr("Event Figure…"), self)
        self.event_figure_action.setToolTip(
            tr("Compose one publication figure of the event: thumbnails, the spectrum, SWAVES, GOES, "
               "protons, the event catalogs and the geomagnetic response.")
        )
        self.event_figure_action.triggered.connect(self.open_event_figure_composer)
        export_menu.addAction(self.event_figure_action)

        # Edit Menu
        edit_menu = menubar.addMenu(tr("Edit"))

        self.undo_action = QAction(tr("Undo"), self)
        self.undo_action.setShortcut("Ctrl+Z")
        edit_menu.addAction(self.undo_action)

        self.redo_action = QAction(tr("Redo"), self)
        self.redo_action.setShortcut("Ctrl+Shift+Z")
        edit_menu.addAction(self.redo_action)

        edit_menu.addSeparator()

        self.timeline_prev_action = QAction(tr("Add Previous Observation"), self)
        self.timeline_prev_action.setShortcut("Ctrl+Shift+Left")
        self.timeline_prev_action.setEnabled(False)
        self.timeline_prev_action.triggered.connect(lambda: self.extend_timeline("previous"))
        edit_menu.addAction(self.timeline_prev_action)

        self.timeline_next_action = QAction(tr("Add Next Observation"), self)
        self.timeline_next_action.setShortcut("Ctrl+Shift+Right")
        self.timeline_next_action.setEnabled(False)
        self.timeline_next_action.triggered.connect(lambda: self.extend_timeline("next"))
        edit_menu.addAction(self.timeline_next_action)

        self.timeline_prefetch_action = QAction(tr("Prefetch Adjacent Observations"), self)
        self.timeline_prefetch_action.setCheckable(True)
        self.timeline_prefetch_action.setChecked(True)
        self.timeline_prefetch_action.setToolTip(
            tr("Download the neighbouring observations in the background so the next "
               "step is instant. Turn off to avoid unrequested archive traffic.")
        )
        edit_menu.addAction(self.timeline_prefetch_action)

        edit_menu.addSeparator()

        self.reset_to_raw_action = QAction(tr("Reset to Raw"), self)
        self.reset_to_raw_action.setEnabled(False)
        edit_menu.addAction(self.reset_to_raw_action)
        self.reset_to_raw_action.triggered.connect(self.reset_to_raw)

        edit_menu.addSeparator()

        reset_action = QAction(tr("Reset All"), self)
        edit_menu.addAction(reset_action)
        reset_action.triggered.connect(self.reset_all)

        self.undo_action.triggered.connect(self.undo)
        self.redo_action.triggered.connect(self.redo)

        # Download Menu
        download_menu = menubar.addMenu(tr("Download"))

        # --- Launch Downloader ---
        launch_downloader_action = QAction(tr("Launch FITS Downloader"), self)
        download_menu.addAction(launch_downloader_action)
        launch_downloader_action.triggered.connect(self.launch_downloader)

        # Solar Events Menu
        solar_events_menu = menubar.addMenu(tr("Solar Events"))

        # CMEs submenu
        cmes_submenu = solar_events_menu.addMenu(tr("CMEs"))
        soho_lasco_action = QAction(tr("SOHO/LASCO CME Catalog"), self)
        soho_lasco_action.triggered.connect(self.open_cme_viewer)
        cmes_submenu.addAction(soho_lasco_action)

        # Flares submenu
        flares_submenu = solar_events_menu.addMenu(tr("Flares"))
        goes_flux_action = QAction(tr("GOES X-Ray Flux"), self)
        goes_flux_action.triggered.connect(self.open_goes_xrs_window)
        flares_submenu.addAction(goes_flux_action)

        energetic_particles_submenu = solar_events_menu.addMenu(tr("Energetic Particles"))
        self.open_sep_action = QAction(tr("GOES SEP Proton Flux"), self)
        self.open_sep_action.triggered.connect(self.open_sep_window)
        energetic_particles_submenu.addAction(self.open_sep_action)

        # Geomagnetic submenu
        geomagnetic_submenu = solar_events_menu.addMenu(tr("Geomagnetic"))
        self.open_dst_action = QAction(tr("Kyoto Dst Index"), self)
        self.open_dst_action.triggered.connect(self.open_dst_window)
        geomagnetic_submenu.addAction(self.open_dst_action)
        self.open_kp_action = QAction(tr("GFZ Kp Index"), self)
        self.open_kp_action.triggered.connect(self.open_kp_window)
        geomagnetic_submenu.addAction(self.open_kp_action)
        geomagnetic_submenu.addSeparator()
        self.open_geomagnetic_action = QAction(tr("Geomagnetic Response…"), self)
        self.open_geomagnetic_action.setToolTip(
            tr("Dst, Kp, IMF, solar wind and SYM-H/AE from 1 day before to 7 days after the selected event.")
        )
        self.open_geomagnetic_action.triggered.connect(self.open_geomagnetic_window)
        geomagnetic_submenu.addAction(self.open_geomagnetic_action)

        # Archives submenu
        archives_submenu = solar_events_menu.addMenu(tr("Archives"))
        self.open_sunpy_action = QAction(tr("SunPy Multi-Mission Explorer"), self)
        self.open_sunpy_action.triggered.connect(self.open_sunpy_window)
        archives_submenu.addAction(self.open_sunpy_action)

        # Radio submenu
        radio_submenu = solar_events_menu.addMenu(tr("Radio Bursts"))
        radio_action = QAction("e-CALLISTO", self)
        radio_action.triggered.connect(self.launch_downloader)
        radio_submenu.addAction(radio_action)
        learmonth_action = QAction(tr("Learmonth"), self)
        learmonth_action.triggered.connect(self.launch_learmonth_downloader)
        radio_submenu.addAction(learmonth_action)
        swaves_action = QAction("SWAVES", self)
        swaves_action.triggered.connect(self.launch_swaves_downloader)
        radio_submenu.addAction(swaves_action)

        solar_events_menu.addSeparator()
        self.sync_time_window_action = QAction(tr("Sync Current Time Window"), self)
        self.sync_time_window_action.triggered.connect(self.sync_current_time_window_to_solar_events)
        solar_events_menu.addAction(self.sync_time_window_action)
        self.goes_overlay_menu = solar_events_menu.addMenu(tr("GOES Overlay"))
        self.goes_overlay_long_action = QAction(tr(GOES_OVERLAY_CHANNEL_LABELS["xrsa"]), self, checkable=True)
        self.goes_overlay_short_action = QAction(tr(GOES_OVERLAY_CHANNEL_LABELS["xrsb"]), self, checkable=True)
        self.goes_overlay_menu.addAction(self.goes_overlay_long_action)
        self.goes_overlay_menu.addAction(self.goes_overlay_short_action)
        self.swaves_panel_action = QAction(tr("SWAVES Panel"), self, checkable=True)
        self.swaves_panel_action.setChecked(True)
        self.swaves_panel_action.setEnabled(False)
        self.swaves_panel_action.toggled.connect(self._on_swaves_panel_toggled)
        solar_events_menu.addAction(self.swaves_panel_action)

        solar_events_menu.addSeparator()
        self.autofetch_action = QAction(tr("Fetch Event Context Automatically"), self, checkable=True)
        self.autofetch_action.setChecked(autofetch_preference())
        self.autofetch_action.setToolTip(
            tr("Load the geomagnetic response and the event catalogs on their own when data is loaded "
               "or an event is selected. Off, nothing is downloaded until you press Refresh or generate a report.")
        )
        self.autofetch_action.toggled.connect(self._on_autofetch_toggled)
        solar_events_menu.addAction(self.autofetch_action)

        # View Menu
        view_menu = menubar.addMenu(tr("View"))
        self.view_fits_header_action = QAction(tr("View FITS Header"), self)
        self.view_fits_header_action.setEnabled(False)
        view_menu.addAction(self.view_fits_header_action)
        self.view_fits_header_action.triggered.connect(self.open_fits_header_viewer)
        self.set_display_range_action = QAction(tr("Set Display Range..."), self)
        self.set_display_range_action.setEnabled(False)
        view_menu.addAction(self.set_display_range_action)
        self.set_display_range_action.triggered.connect(self.open_display_range_dialog)
        view_menu.addSeparator()
        self.save_display_range_preset_action = QAction(tr("Save Display Range Preset..."), self)
        self.save_display_range_preset_action.setEnabled(False)
        self.apply_display_range_preset_action = QAction(tr("Apply Display Range Preset..."), self)
        self.apply_display_range_preset_action.setEnabled(False)
        self.delete_display_range_preset_action = QAction(tr("Delete Display Range Preset..."), self)
        self.delete_display_range_preset_action.setEnabled(False)
        view_menu.addAction(self.save_display_range_preset_action)
        view_menu.addAction(self.apply_display_range_preset_action)
        view_menu.addAction(self.delete_display_range_preset_action)
        self.save_display_range_preset_action.triggered.connect(self.save_display_range_preset)
        self.apply_display_range_preset_action.triggered.connect(self.apply_display_range_preset)
        self.delete_display_range_preset_action.triggered.connect(self.delete_display_range_preset)
        view_menu.addSeparator()
        self.export_view_config_action = QAction(tr("Export View Config..."), self)
        self.export_view_config_action.setEnabled(False)
        self.import_view_config_action = QAction(tr("Import View Config..."), self)
        self.import_view_config_action.setEnabled(False)
        view_menu.addAction(self.export_view_config_action)
        view_menu.addAction(self.import_view_config_action)
        self.export_view_config_action.triggered.connect(self.export_view_config)
        self.import_view_config_action.triggered.connect(self.import_view_config)
        view_menu.addSeparator()
        self.multi_station_comparison_action = QAction(tr("Multi-Station Comparison..."), self)
        view_menu.addAction(self.multi_station_comparison_action)
        self.multi_station_comparison_action.triggered.connect(self.open_multi_station_comparison_dialog)
        view_menu.addSeparator()
        self.event_strip_action = QAction(tr("Event Context Strip"), self, checkable=True)
        self.event_strip_action.setChecked(self._event_context.enabled)
        self.event_strip_action.setToolTip(
            tr("Show GOES flares, CDAW CMEs, NASA DONKI events and e-CALLISTO bursts as lanes above the spectrum.")
        )
        self.event_strip_action.toggled.connect(self._event_context.set_enabled)
        view_menu.addAction(self.event_strip_action)
        self.event_strip_sources_menu = view_menu.addMenu(tr("Event Context Sources"))
        self.event_strip_source_actions = {}
        for source in EVENT_SOURCES:
            act = QAction(tr(EVENT_SOURCE_LABELS[source]), self, checkable=True)
            act.setChecked(source in self._event_context.sources)
            act.toggled.connect(self._on_event_strip_sources_changed)
            self.event_strip_sources_menu.addAction(act)
            self.event_strip_source_actions[source] = act
        self.event_strip_sources_menu.addSeparator()
        self.event_strip_refresh_action = QAction(tr("Refresh Event Context"), self)
        self.event_strip_refresh_action.triggered.connect(self._event_context.refresh)
        self.event_strip_sources_menu.addAction(self.event_strip_refresh_action)
        view_menu.addSeparator()
        theme_menu = view_menu.addMenu(tr("Theme"))
        mode_menu = view_menu.addMenu(tr("Mode"))

        self.theme_action_system = QAction(tr("System"), self, checkable=True)
        self.theme_action_light = QAction(tr("Light"), self, checkable=True)
        self.theme_action_dark = QAction(tr("Dark"), self, checkable=True)
        self.mode_action_classic = QAction(tr("Classic"), self, checkable=True)
        self.mode_action_modern = QAction(tr("Modern"), self, checkable=True)

        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        for a in (self.theme_action_system, self.theme_action_light, self.theme_action_dark):
            theme_group.addAction(a)
            theme_menu.addAction(a)
        view_mode_group = QActionGroup(self)
        view_mode_group.setExclusive(True)
        for a in (self.mode_action_classic, self.mode_action_modern):
            view_mode_group.addAction(a)
            mode_menu.addAction(a)

        self.language_menu = view_menu.addMenu(self._language_menu_title())
        self.language_actions = {}
        language_group = QActionGroup(self)
        language_group.setExclusive(True)
        for language in LANGUAGES:
            act = QAction(language.name, self, checkable=True)
            act.setChecked(language.code == active_language())
            act.setData(language.code)
            language_group.addAction(act)
            self.language_menu.addAction(act)
            self.language_actions[language.code] = act
        language_group.triggered.connect(self._on_language_chosen)
        self.language_menu.addSeparator()
        self.report_wording_action = QAction(tr("Report Wrong Wording…"), self)
        self.report_wording_action.setToolTip(tr("Tell us about a wrong or unclear translation."))
        self.report_wording_action.triggered.connect(self.report_wrong_wording)
        self.language_menu.addAction(self.report_wording_action)

        analysis_menu = menubar.addMenu(tr("Analysis"))
        self.open_solar_data_analysis_action = QAction(tr("Solar Image Analysis"), self)
        self.open_solar_data_analysis_action.triggered.connect(self.open_solar_data_analysis_window)
        analysis_menu.addAction(self.open_solar_data_analysis_action)
        # GCS fitting is fully standalone — it fetches its own three viewpoints —
        # so it is reachable straight from here without first opening the Solar
        # Image Analysis window or loading anything into it.
        self.open_gcs_fitting_action = QAction(tr("GCS CME Fitting…"), self)
        self.open_gcs_fitting_action.triggered.connect(self.open_gcs_fitting_window)
        analysis_menu.addAction(self.open_gcs_fitting_action)
        self.open_shock_cme_action = QAction(tr("Shock and CME Heights"), self)
        self.open_shock_cme_action.triggered.connect(self.open_shock_cme_window)
        analysis_menu.addAction(self.open_shock_cme_action)
        analysis_menu.addSeparator()
        self.maximum_intensities_menu = analysis_menu.addMenu(tr("Maximum Intensities"))
        self.open_maximum_intensities_action = QAction(tr("Open Maximum Intensities"), self)
        self.open_maximum_intensities_action.setEnabled(False)
        self.maximum_intensities_menu.addAction(self.open_maximum_intensities_action)
        self.type_ii_band_splitting_menu = analysis_menu.addMenu(tr("Type II Band-splitting"))
        self.open_type_ii_band_splitting_action = QAction(tr("Open Type II Band-splitting"), self)
        self.open_type_ii_band_splitting_action.setEnabled(False)
        self.type_ii_band_splitting_menu.addAction(self.open_type_ii_band_splitting_action)
        self.light_curves_menu = analysis_menu.addMenu(tr("Plot Light Curves"))
        self.enter_light_curve_frequency_action = QAction(tr("Enter frequency"), self)
        self.enter_light_curve_frequency_action.setEnabled(False)
        self.light_curves_menu.addAction(self.enter_light_curve_frequency_action)
        self.click_light_curve_frequency_action = QAction(tr("Click on a frequency"), self, checkable=True)
        self.click_light_curve_frequency_action.setEnabled(False)
        self.light_curves_menu.addAction(self.click_light_curve_frequency_action)
        self.light_curve_settings_action = QAction(tr("Settings..."), self)
        self.light_curves_menu.addAction(self.light_curve_settings_action)
        self.light_curves_menu.addSeparator()
        self.clear_light_curve_action = QAction(tr("Clear light curve(s)"), self)
        self.clear_light_curve_action.setEnabled(False)
        self.light_curves_menu.addAction(self.clear_light_curve_action)
        analysis_menu.addSeparator()
        self.ruler_measurement_action = QAction(tr("Ruler Measurement"), self)
        self.ruler_measurement_action.setEnabled(False)
        self.clear_ruler_measurement_action = QAction(tr("Clear Ruler Measurement"), self)
        self.clear_ruler_measurement_action.setEnabled(False)
        analysis_menu.addAction(self.ruler_measurement_action)
        analysis_menu.addAction(self.clear_ruler_measurement_action)

        processing_menu = menubar.addMenu(tr("Processing"))
        hw_menu = processing_menu.addMenu(tr("Hardware Acceleration"))
        self.hw_live_preview_action = QAction(tr("Enable"), self, checkable=True)
        self.hw_live_preview_action.setChecked(self.use_hw_live_preview)
        self.hw_live_preview_action.setEnabled(bool(self.accel_canvas.is_available))
        hw_menu.addAction(self.hw_live_preview_action)

        rfi_menu = processing_menu.addMenu(tr("RFI Cleaning"))
        self.rfi_open_action = QAction(tr("Open RFI Panel"), self)
        self.rfi_apply_action = QAction(tr("Apply RFI"), self)
        self.rfi_reset_action = QAction(tr("Reset RFI"), self)
        rfi_menu.addAction(self.rfi_open_action)
        rfi_menu.addAction(self.rfi_apply_action)
        rfi_menu.addAction(self.rfi_reset_action)

        ann_menu = processing_menu.addMenu(tr("Annotations"))
        self.ann_add_polygon_action = QAction(tr("Add Polygon"), self)
        self.ann_add_line_action = QAction(tr("Add Line"), self)
        self.ann_add_text_action = QAction(tr("Add Text"), self)
        self.ann_edit_text_action = QAction(tr("Edit Text Label..."), self)
        self.ann_move_text_action = QAction(tr("Move Text Label..."), self)
        self.ann_toggle_visibility_action = QAction(tr("Toggle Visibility"), self)
        self.ann_delete_last_action = QAction(tr("Delete Last"), self)
        self.ann_clear_action = QAction(tr("Clear All"), self)
        ann_menu.addAction(self.ann_add_polygon_action)
        ann_menu.addAction(self.ann_add_line_action)
        ann_menu.addAction(self.ann_add_text_action)
        ann_menu.addAction(self.ann_edit_text_action)
        ann_menu.addAction(self.ann_move_text_action)
        ann_menu.addSeparator()
        ann_menu.addAction(self.ann_toggle_visibility_action)
        ann_menu.addAction(self.ann_delete_last_action)
        ann_menu.addAction(self.ann_clear_action)

        presets_menu = processing_menu.addMenu(tr("Presets"))
        self.preset_raw_fits_percentile_action = QAction(self.RAW_FITS_PRESET_NAME, self)
        self.preset_raw_fits_percentile_action.setEnabled(False)
        self.preset_save_action = QAction(tr("Save Current as Preset..."), self)
        self.preset_apply_action = QAction(tr("Apply Preset..."), self)
        self.preset_set_default_action = QAction(tr("Set Default Preset..."), self)
        self.preset_clear_default_action = QAction(tr("Clear Default Preset"), self)
        self.preset_delete_action = QAction(tr("Delete Preset..."), self)
        presets_menu.addAction(self.preset_raw_fits_percentile_action)
        presets_menu.addSeparator()
        presets_menu.addAction(self.preset_save_action)
        presets_menu.addAction(self.preset_apply_action)
        presets_menu.addAction(self.preset_set_default_action)
        presets_menu.addAction(self.preset_clear_default_action)
        presets_menu.addAction(self.preset_delete_action)

        max_menu = processing_menu.addMenu(tr("Maximum Intensity"))
        self.max_auto_clean_isolated_action = QAction(tr("Auto-Clean Isolated Burst Outliers"), self, checkable=True)
        self.max_auto_clean_isolated_action.setChecked(bool(getattr(self, "_max_auto_clean_isolated", True)))
        max_menu.addAction(self.max_auto_clean_isolated_action)

        analysis_menu = processing_menu.addMenu(tr("Analysis Session"))
        self.open_restored_analysis_action = QAction(tr("Open Restored Analysis"), self)
        analysis_menu.addAction(self.open_restored_analysis_action)

        batch_menu = processing_menu.addMenu(tr("Batch Processing"))
        self.open_batch_processing_action = QAction(tr("Open Batch Processor"), self)
        batch_menu.addAction(self.open_batch_processing_action)

        # Set initial checks from saved mode
        if self.theme:
            m = self.theme.mode()
            self.theme_action_system.setChecked(m == "system")
            self.theme_action_light.setChecked(m == "light")
            self.theme_action_dark.setChecked(m == "dark")
        else:
            self.theme_action_system.setChecked(True)
            self.theme_action_light.setEnabled(False)
            self.theme_action_dark.setEnabled(False)
        self._sync_view_mode_actions()

        # Connect changes
        self.theme_action_system.triggered.connect(lambda: self.theme and self.theme.set_mode("system"))
        self.theme_action_light.triggered.connect(lambda: self.theme and self.theme.set_mode("light"))
        self.theme_action_dark.triggered.connect(lambda: self.theme and self.theme.set_mode("dark"))
        self.mode_action_classic.triggered.connect(lambda checked: checked and self.set_view_mode("classic"))
        self.mode_action_modern.triggered.connect(lambda checked: checked and self.set_view_mode("modern"))
        self.hw_live_preview_action.toggled.connect(self.set_hardware_live_preview_enabled)

        # About Menu
        about_menu = menubar.addMenu(tr("About"))
        self.check_updates_action = QAction(tr("Check for Updates..."), self)
        self.check_updates_action.setMenuRole(QAction.NoRole)
        about_menu.addAction(self.check_updates_action)
        self.report_bug_action = QAction(tr("Report a Bug..."), self)
        self.report_bug_action.setMenuRole(QAction.NoRole)
        about_menu.addAction(self.report_bug_action)
        self.donate_action = QAction(tr("Donate..."), self)
        self.donate_action.setMenuRole(QAction.NoRole)
        about_menu.addAction(self.donate_action)
        about_menu.addSeparator()
        about_action = QAction(tr("About"), self)
        about_action.setMenuRole(QAction.NoRole)
        about_menu.addAction(about_action)
        self.check_updates_action.triggered.connect(self.check_for_app_updates)
        self.report_bug_action.triggered.connect(self.open_bug_report_dialog)
        self.donate_action.triggered.connect(self.open_donate_page)
        about_action.triggered.connect(self.show_about_dialog)

        help_menu = menubar.addMenu(tr("Help"))
        self.user_guide_action = QAction(tr("User Guide"), self)
        self.user_guide_action.setMenuRole(QAction.NoRole)
        self.user_guide_action.setShortcut("F1")
        help_menu.addAction(self.user_guide_action)
        self.user_guide_action.triggered.connect(self.open_user_guide)
        self.official_website_action = QAction(tr("Official Website"), self)
        self.official_website_action.setMenuRole(QAction.NoRole)
        help_menu.addAction(self.official_website_action)
        self.official_website_action.triggered.connect(self.open_official_website)
        self.solar_observer_action = QAction(tr("Solar Observer (Live Spectra)"), self)
        self.solar_observer_action.setMenuRole(QAction.NoRole)
        help_menu.addAction(self.solar_observer_action)
        self.solar_observer_action.triggered.connect(self.open_solar_observer)

        # (OPTIONAL) Connect them later like:
        # open_action.triggered.connect(self.open_file)

        self.setCentralWidget(container)

        # Signals
        self.lower_slider.valueChanged.connect(self._on_noise_slider_value_changed)
        self.upper_slider.valueChanged.connect(self._on_noise_slider_value_changed)
        self.lower_slider.sliderPressed.connect(self._on_noise_slider_pressed)
        self.upper_slider.sliderPressed.connect(self._on_noise_slider_pressed)
        self.lower_slider.sliderReleased.connect(self._on_noise_slider_released)
        self.upper_slider.sliderReleased.connect(self._on_noise_slider_released)
        self.noise_log_scale_chk.toggled.connect(self._on_noise_scale_mode_toggled)
        self.background_method_combo.currentIndexChanged.connect(self._on_background_method_changed)
        self.background_subtract_btn.clicked.connect(self.apply_background_subtraction)
        self.cmap_combo.currentTextChanged.connect(self.change_cmap)
        self.open_action.triggered.connect(self.load_file)
        self.combine_fits_action.triggered.connect(self.open_combine_fits_window)
        self.open_project_action.triggered.connect(self.open_project)
        self.save_project_action.triggered.connect(self.save_project)
        self.save_project_as_action.triggered.connect(self.save_project_as)
        self.recover_last_session_action.triggered.connect(self.recover_last_session)
        self.generate_project_report_action.triggered.connect(self.generate_project_report)
        self.units_digits_radio.toggled.connect(
            lambda checked: checked and self.set_units_mode(False)
        )
        self.units_db_radio.toggled.connect(
            lambda checked: checked and self.set_units_mode(True)
        )

        self.time_sec_radio.toggled.connect(
            lambda checked: checked and self.set_axis_to_seconds()
        )
        self.time_ut_radio.toggled.connect(
            lambda checked: checked and self.set_axis_to_utc()
        )

        # Keep existing colormap live behavior
        self.cmap_combo.currentTextChanged.connect(self.change_cmap)

        self.rfi_open_action.triggered.connect(self.open_rfi_panel)
        self.rfi_apply_action.triggered.connect(self.apply_rfi_now)
        self.rfi_reset_action.triggered.connect(self.reset_rfi)
        self.goes_overlay_long_action.toggled.connect(self._on_goes_overlay_toggled)
        self.goes_overlay_short_action.toggled.connect(self._on_goes_overlay_toggled)

        self.ann_add_polygon_action.triggered.connect(self.start_annotation_polygon)
        self.ann_add_line_action.triggered.connect(self.start_annotation_line)
        self.ann_add_text_action.triggered.connect(self.start_annotation_text)
        self.ann_edit_text_action.triggered.connect(self.edit_text_label)
        self.ann_move_text_action.triggered.connect(self.move_text_label)
        self.ann_toggle_visibility_action.triggered.connect(self.toggle_annotations_visibility)
        self.ann_delete_last_action.triggered.connect(self.delete_last_annotation)
        self.ann_clear_action.triggered.connect(self.clear_annotations)

        self.preset_save_action.triggered.connect(self.save_current_preset)
        self.preset_raw_fits_percentile_action.triggered.connect(self.apply_raw_fits_percentile_preset)
        self.preset_apply_action.triggered.connect(self.apply_saved_preset)
        self.preset_set_default_action.triggered.connect(self.set_default_preset)
        self.preset_clear_default_action.triggered.connect(self.clear_default_preset)
        self.preset_delete_action.triggered.connect(self.delete_saved_preset)
        self.max_auto_clean_isolated_action.toggled.connect(self.set_max_auto_clean_isolated_enabled)
        self.open_maximum_intensities_action.triggered.connect(self.plot_max_intensities)
        self.open_type_ii_band_splitting_action.triggered.connect(self._open_or_focus_type_ii_dialog)
        self.enter_light_curve_frequency_action.triggered.connect(self.open_light_curve_frequency_dialog)
        self.click_light_curve_frequency_action.toggled.connect(self._on_light_curve_click_mode_toggled)
        self.light_curve_settings_action.triggered.connect(self._open_or_focus_light_curve_settings_dialog)
        self.clear_light_curve_action.triggered.connect(self.clear_light_curve)
        self.ruler_measurement_action.triggered.connect(self.activate_ruler_tool)
        self.clear_ruler_measurement_action.triggered.connect(self.clear_ruler_measurement)
        self.open_restored_analysis_action.triggered.connect(self.open_restored_analysis_windows)
        self.open_batch_processing_action.triggered.connect(self.open_batch_processing_window)

        # Real-time graph properties (non-colormap)
        self.title_edit.textChanged.connect(self.apply_graph_properties_live)
        self.font_combo.currentTextChanged.connect(self.apply_graph_properties_live)
        self.tick_font_spin.valueChanged.connect(self._on_tick_font_spin_changed)
        self.axis_font_spin.valueChanged.connect(self._on_axis_font_spin_changed)
        self.title_font_spin.valueChanged.connect(self._on_title_font_spin_changed)

        # Real-time style toggles
        self.remove_titles_chk.toggled.connect(self.apply_graph_properties_live)

        self.title_bold_chk.toggled.connect(self.apply_graph_properties_live)
        self.title_italic_chk.toggled.connect(self.apply_graph_properties_live)

        self.axis_bold_chk.toggled.connect(self.apply_graph_properties_live)
        self.axis_italic_chk.toggled.connect(self.apply_graph_properties_live)

        self.ticks_bold_chk.toggled.connect(self.apply_graph_properties_live)
        self.ticks_italic_chk.toggled.connect(self.apply_graph_properties_live)

        # Data placeholders
        self.raw_data = None
        self.freqs = None
        self.time = None
        self.filename = ""
        self.current_plot_type = "Raw"  # or "NoiseReduced" or "Isolated"

        # ----- Project/session save state -----
        self._project_path = None
        self._project_dirty = False
        self._loading_project = False
        # One project for every window: the coordinator gathers the radio,
        # solar, GCS (and later) parts into one .efaproj and restores them.
        self._project_storage = STORAGE_LINK
        self._project_save_thread = None
        self._project_save_worker = None
        self._project_coordinator = ProjectCoordinator(self)
        self._project_coordinator.projectModified.connect(self._mark_project_dirty)
        self._project_coordinator.register(
            ControllerPart(self._project_coordinator, "geomagnetic", "_geomagnetic")
        )
        self._geomagnetic.modified.connect(self._project_coordinator.notify_modified)
        self._project_coordinator.register(
            ControllerPart(self._project_coordinator, "event_context", "_event_context")
        )
        self._event_context.modified.connect(self._project_coordinator.notify_modified)
        self._project_coordinator.register(
            ControllerPart(self._project_coordinator, "composer", "_composer_state")
        )
        self._composer_state.modified.connect(self._project_coordinator.notify_modified)
        self._event_context.resultChanged.connect(self._on_event_context_result)
        self._event_context.enabledChanged.connect(self._on_event_context_enabled_changed)
        self._event_context.statusChanged.connect(self._on_event_context_status)
        self._max_intensity_state = None  # populated after Max-Intensity dialog closes
        self._analysis_session = None
        # Every named analysis session and the band-splitting events; _analysis_session
        # is the active one as a flat session, with the shared band-splitting block.
        self._analysis_workspace = analysis_workspace.empty_workspace()
        self._analysis_session_list_syncing = False
        self._max_intensity_dialog = None
        self._analyze_dialog = None
        self._type_ii_dialog = None
        self._analysis_sync_guard = False
        self._pending_analysis_restore = {"open_max": False, "open_analyzer": False, "open_type_ii": False, "warning": ""}

        # FITS export metadata
        self._fits_header0 = None  # primary header template
        self._fits_source_path = None  # original single-file path (if any)

        self._is_combined = False
        self._combined_mode = None  # "time", "frequency", or "time_frequency"
        self._combined_sources = []  # list of source files used to combine
        self._gap_row_mask = None
        self._frequency_step_mhz = None

        self.lasso = None
        self.lasso_mask = None
        self.noise_reduced_data = None

        self._apply_view_mode_styling()

        self.noise_reduced_original = None  # backup before lasso
        self.noise_reduced_original_plot_type = "Background Subtracted"

        # Ensure project actions reflect initial state
        self._sync_project_actions()
        self._sync_hardware_preview_action()
        self.set_hardware_live_preview_enabled(self.use_hw_live_preview)
        self._refresh_analysis_summary_panel()
        self._enable_file_drops()
        # A timer the window owns. QTimer.singleShot() makes one without a parent,
        # which stays connected to a window that is closed before it fires.
        self._recovery_prompt_timer = QTimer(self)
        self._recovery_prompt_timer.setSingleShot(True)
        self._recovery_prompt_timer.timeout.connect(self._prompt_recovery_if_needed)
        self._recovery_prompt_timer.start(300)
        # The update that the check at startup found, until its window has opened.
        self._startup_update = None
        self._startup_update_timer = QTimer(self)
        self._startup_update_timer.setInterval(300)
        self._startup_update_timer.timeout.connect(self._show_startup_update)

    # =========================
    # Drag and drop, recent files
    # =========================
    def _enable_file_drops(self) -> None:
        """Let FITS files and projects be dropped anywhere on the window.

        pyqtgraph's graphics views accept drops themselves and would swallow a
        file dropped on the hardware canvas, so they hand drops up to the window.
        """
        self.setAcceptDrops(True)
        for view in self.findChildren(QGraphicsView):
            view.setAcceptDrops(False)
            view.viewport().setAcceptDrops(False)

    @staticmethod
    def _local_paths_from_mime(mime) -> list[str]:
        if mime is None or not mime.hasUrls():
            return []
        paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
        return [path for path in paths if path]

    def dragEnterEvent(self, event):
        kind, _value = classify_dropped_paths(self._local_paths_from_mime(event.mimeData()))
        if kind is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        paths = self._local_paths_from_mime(event.mimeData())
        kind, _value = classify_dropped_paths(paths)
        if kind is None:
            event.ignore()
            return
        event.acceptProposedAction()
        # Opening may show dialogs; do it after the drop has finished.
        QTimer.singleShot(0, lambda: self.open_dropped_paths(paths))

    def open_dropped_paths(self, paths) -> bool:
        """Open dropped files: one project, or FITS files (several are combined)."""
        kind, value = classify_dropped_paths(paths)
        if kind is None:
            QMessageBox.information(self, tr("Open Files"), str(value))
            return False
        if kind == "image":
            # The present data stay until the spectrum is ready.
            self.open_image_import(path=str(value))
            return True
        if not self._maybe_prompt_save_dirty():
            return False
        if kind == "project":
            return self.open_project_path(value)
        return self._open_fits_paths_reporting_errors(value)

    def open_image_import(self, _checked: bool = False, *, path: str | None = None) -> None:
        """Rebuild a spectrum from a picture; the window writes a FITS file, which is opened here."""
        dialog = self._image_import_dialog
        if not self._dialog_alive(dialog):
            dialog = ImageImportDialog(parent=self)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileReady.connect(self._open_imported_image)
            dialog.finished.connect(self._forget_image_import)
            self._image_import_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        if path:
            dialog.open_path(path)

    def _forget_image_import(self, _code: int = 0) -> None:
        self._image_import_dialog = None

    def _open_imported_image(self, path: str) -> None:
        if self._maybe_prompt_save_dirty():
            self._open_fits_paths_reporting_errors([path])

    def _open_fits_paths_reporting_errors(self, paths) -> bool:
        try:
            return bool(self.open_fits_paths(paths))
        except Exception as exc:
            QMessageBox.critical(self, tr("Open FITS Failed"), tr("Could not open the FITS file(s):\n{error}").format(error=exc))
            return False

    def _rebuild_recent_menu(self) -> None:
        """Refill File > Recent Files and File > Recent Projects from the settings."""
        files_menu = getattr(self, "recent_files_menu", None)
        if files_menu is not None:
            files_menu.clear()
            fits_entries = recent_fits_entries(self._ui_settings)
            for paths in fits_entries:
                action = files_menu.addAction(fits_entry_label(paths))
                action.setToolTip("\n".join(paths))
                action.triggered.connect(lambda _checked=False, p=list(paths): self.open_recent_fits(p))
            if fits_entries:
                files_menu.addSeparator()
                files_menu.addAction(tr("Clear Recent Files")).triggered.connect(self.clear_recent_files)
            else:
                files_menu.addAction(tr("No Recent Files")).setEnabled(False)

        projects_menu = getattr(self, "recent_projects_menu", None)
        if projects_menu is not None:
            projects_menu.clear()
            projects = recent_projects(self._ui_settings)
            for path in projects:
                action = projects_menu.addAction(os.path.basename(path))
                action.setToolTip(path)
                action.triggered.connect(lambda _checked=False, p=path: self.open_recent_project(p))
            if projects:
                projects_menu.addSeparator()
                projects_menu.addAction(tr("Clear Recent Projects")).triggered.connect(self.clear_recent_projects)
            else:
                projects_menu.addAction(tr("No Recent Projects")).setEnabled(False)

    def _remember_recent_fits(self, paths) -> None:
        add_recent_fits(self._ui_settings, paths)
        self._rebuild_recent_menu()

    def _remember_recent_project(self, path) -> None:
        add_recent_project(self._ui_settings, path)
        self._rebuild_recent_menu()

    def open_recent_fits(self, paths) -> bool:
        missing = [path for path in paths if not os.path.isfile(path)]
        if missing:
            remove_recent_fits(self._ui_settings, paths)
            self._rebuild_recent_menu()
            QMessageBox.warning(
                self,
                tr("Open Recent"),
                tr("These files are no longer available and were removed from the recent list:\n{files}").format(
                    files="\n".join(missing)
                ),
            )
            return False
        if not self._maybe_prompt_save_dirty():
            return False
        return self._open_fits_paths_reporting_errors(paths)

    def open_recent_project(self, path) -> bool:
        if not os.path.isfile(path):
            remove_recent_project(self._ui_settings, path)
            self._rebuild_recent_menu()
            QMessageBox.warning(
                self,
                tr("Open Recent"),
                tr("This project is no longer available and was removed from the recent list:\n{path}").format(path=path),
            )
            return False
        if not self._maybe_prompt_save_dirty():
            return False
        return self.open_project_path(path)

    def clear_recent_files(self) -> None:
        clear_recent_fits(self._ui_settings)
        self._rebuild_recent_menu()

    def clear_recent_projects(self) -> None:
        clear_recent_projects(self._ui_settings)
        self._rebuild_recent_menu()

    # =========================
    # Frequency axis scale
    # =========================
    @staticmethod
    def _normalize_freq_axis_scale(value) -> str:
        return FREQ_AXIS_LOG if str(value or "").strip().lower() == FREQ_AXIS_LOG else FREQ_AXIS_LINEAR

    def frequency_axis_scale(self) -> str:
        return self._normalize_freq_axis_scale(getattr(self, "_freq_axis_scale", FREQ_AXIS_LINEAR))

    def _frequency_axis_is_log(self) -> bool:
        return self.frequency_axis_scale() == FREQ_AXIS_LOG

    def _frequency_axis_log_usable(self) -> bool:
        """A log scale needs a positive frequency span to map onto."""
        freqs = getattr(self, "freqs", None)
        if freqs is None:
            return False
        try:
            arr = np.asarray(freqs, dtype=float).ravel()
        except Exception:
            return False
        positive = arr[np.isfinite(arr) & (arr > 0.0)]
        return positive.size >= 2 and float(positive.max()) > float(positive.min())

    def _on_freq_axis_scale_toggled(self, _checked: bool) -> None:
        self.set_frequency_axis_scale(
            FREQ_AXIS_LINEAR if self.axis_linear_radio.isChecked() else FREQ_AXIS_LOG
        )

    def set_frequency_axis_scale(self, scale: str) -> None:
        """Switch the spectrogram's frequency axis between linear and log."""
        normalized = self._normalize_freq_axis_scale(scale)
        if normalized == self.frequency_axis_scale():
            return

        self._freq_axis_scale = normalized
        if getattr(self, "_ui_settings", None) is not None:
            self._ui_settings.setValue(FREQ_AXIS_SETTINGS_KEY, normalized)
        self._sync_freq_axis_controls()

        if self.raw_data is None:
            return

        if normalized == FREQ_AXIS_LOG and not self._frequency_axis_log_usable():
            self.statusBar().showMessage(
                tr("This dataset has no positive frequency range, so a log axis is not available."),
                6000,
            )
            return

        # The y range means something different in each scale, so start from the
        # full extent rather than carrying a linear zoom into log space.
        data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
        self.plot_data(data, title=self.current_plot_type)
        self._log_operation(f"Frequency axis set to {normalized}.")

    def _positive_frequency_bounds(self):
        """(low, high) MHz for a log axis: the channel edges, kept positive.

        Linear mode frames the band edge to edge, so log mode does too.  The
        bottom edge sits half a channel below the lowest frequency and can
        reach zero, which a log axis cannot show — the channel centres are the
        fallback for that case.
        """
        try:
            arr = np.asarray(self.freqs, dtype=float).ravel()
        except Exception:
            return None
        positive = arr[np.isfinite(arr) & (arr > 0.0)]
        if positive.size < 2:
            return None
        lo, hi = float(positive.min()), float(positive.max())
        if hi <= lo:
            return None

        try:
            edges = frequency_edges(arr, default_step=self._frequency_step_mhz)
            edge_lo, edge_hi = float(np.nanmin(edges)), float(np.nanmax(edges))
            if np.isfinite(edge_lo) and np.isfinite(edge_hi) and edge_lo > 0.0 and edge_hi > edge_lo:
                lo, hi = edge_lo, edge_hi
        except Exception:
            pass
        return (lo, hi)

    def _sync_freq_axis_controls(self) -> None:
        linear = getattr(self, "axis_linear_radio", None)
        log = getattr(self, "axis_log_radio", None)
        if linear is None or log is None:
            return
        is_log = self._frequency_axis_is_log()
        for button, wanted in ((linear, not is_log), (log, is_log)):
            blocked = button.blockSignals(True)
            button.setChecked(wanted)
            button.blockSignals(blocked)

    def _apply_frequency_axis_scale(self, ax) -> None:
        """Put a matplotlib axis on the requested frequency scale.

        matplotlib warps an AxesImage under a log axis correctly, so the data
        stays in MHz and every overlay keeps its coordinates.

        The ticks are placed explicitly.  matplotlib's own log locator only
        offers decades, and a CALLISTO band rarely contains one: 20-80 MHz has
        no decade inside it at all, which left the axis with no labels.
        """
        if ax is None:
            return
        want_log = self._frequency_axis_is_log() and self._frequency_axis_log_usable()
        try:
            # Both scales reinstate their own locators and formatters, so the
            # linear branch needs nothing beyond the switch itself.
            if not want_log:
                ax.set_yscale("linear")
                return

            ax.set_yscale("log")
            bounds = self._positive_frequency_bounds()
            if bounds is None:
                return
            ax.set_ylim(bounds)

            labelled, minor = log_frequency_ticks_mhz(*bounds)
            ax.yaxis.set_major_locator(FixedLocator(labelled))
            ax.yaxis.set_minor_locator(FixedLocator(minor))
            ax.yaxis.set_major_formatter(
                FuncFormatter(lambda value, _pos: format_frequency_mhz(value))
            )
            ax.yaxis.set_minor_formatter(NullFormatter())
        except Exception:
            pass

    def _normalize_view_mode(self, mode) -> str:
        text = str(mode or "").strip().lower()
        if text in {"classic", "modern"}:
            return text
        return "modern"

    def _on_view_mode_changed(self) -> None:
        self._sync_view_mode_actions()
        self._apply_view_mode_styling()

    def _sync_view_mode_actions(self):
        if self.theme and hasattr(self.theme, "view_mode"):
            self._view_mode = self._normalize_view_mode(self.theme.view_mode())
        classic = getattr(self, "mode_action_classic", None)
        modern = getattr(self, "mode_action_modern", None)
        if classic is not None:
            blocked = classic.blockSignals(True)
            classic.setChecked(self._view_mode == "classic")
            classic.blockSignals(blocked)
        if modern is not None:
            blocked = modern.blockSignals(True)
            modern.setChecked(self._view_mode == "modern")
            modern.blockSignals(blocked)

    def set_view_mode(self, mode: str):
        normalized = self._normalize_view_mode(mode)
        if self.theme and hasattr(self.theme, "set_view_mode"):
            self.theme.set_view_mode(normalized)
            self._view_mode = self._normalize_view_mode(self.theme.view_mode())
        else:
            if normalized == getattr(self, "_view_mode", "modern"):
                return
            self._view_mode = normalized
            if hasattr(self, "_ui_settings") and self._ui_settings is not None:
                self._ui_settings.setValue("ui/view_mode", self._view_mode)
            self._apply_view_mode_styling()
        self._sync_view_mode_actions()
        dialog = getattr(self, "_multi_station_comparison_dialog", None)
        if dialog is not None and hasattr(dialog, "schedule_redraw"):
            try:
                dialog.schedule_redraw()
            except Exception:
                pass

        status = self.statusBar()
        if status is not None:
            status.showMessage(tr("UI mode: Classic") if self._view_mode == "classic" else tr("UI mode: Modern"), 2500)

    def _apply_view_mode_styling(self):
        mode = getattr(self, "_view_mode", "modern")
        dark = self._is_dark_ui()
        if mode == "classic":
            main_qss = self._classic_main_qss()
            sidebar_qss = self._classic_sidebar_qss(dark)
        else:
            main_qss = self._modern_main_qss(dark)
            sidebar_qss = self._modern_sidebar_qss(dark)

        if not (self.theme and hasattr(self.theme, "set_view_mode")):
            # Without a theme manager nothing else styles the window.
            self.setStyleSheet(main_qss)
        side_scroll = getattr(self, "side_scroll", None)
        if side_scroll is not None:
            side_scroll.setStyleSheet(self._sidebar_panel_qss(dark) + sidebar_qss)

    def _classic_main_qss(self) -> str:
        return """
        QLabel {
            font-size: 13px;
        }
        QGroupBox {
            font-weight: bold;
            font-size: 14px;
        }
        QToolButton#SidebarToggleButton {
            border: 1px solid #b0b0b0;
            border-radius: 6px;
            background-color: #f0f0f0;
        }
        QToolButton#SidebarToggleButton:hover {
            background-color: #e0e0e0;
        }
        """

    def _sidebar_panel_qss(self, dark: bool) -> str:
        """The surface the section cards sit on, plus its scrollbar."""
        if dark:
            panel, track, handle, handle_hover = "#151b24", "transparent", "#39465a", "#4a5a72"
        else:
            panel, track, handle, handle_hover = "#eef2f7", "transparent", "#c6d0dd", "#adbaca"

        return f"""
        QScrollArea#SidebarScroll {{
            background-color: {panel};
            border: none;
        }}
        QScrollArea#SidebarScroll > QWidget > QWidget {{
            background-color: {panel};
        }}
        QScrollArea#SidebarScroll QScrollBar:vertical {{
            background: {track};
            width: 8px;
            margin: 4px 2px 4px 0px;
        }}
        QScrollArea#SidebarScroll QScrollBar::handle:vertical {{
            background: {handle};
            border-radius: 4px;
            min-height: 32px;
        }}
        QScrollArea#SidebarScroll QScrollBar::handle:vertical:hover {{
            background: {handle_hover};
        }}
        QScrollArea#SidebarScroll QScrollBar::add-line:vertical,
        QScrollArea#SidebarScroll QScrollBar::sub-line:vertical,
        QScrollArea#SidebarScroll QScrollBar::add-page:vertical,
        QScrollArea#SidebarScroll QScrollBar::sub-page:vertical {{
            height: 0px;
            background: none;
        }}
        """

    def _classic_sidebar_qss(self, dark: bool = False) -> str:
        """Flatter, lower-chrome variant of the sidebar cards.

        Takes the theme explicitly: the cards paint their own surface, so a
        hard-coded light palette would render white-on-white under a dark
        desktop theme.
        """
        if dark:
            card = "#232c38"
            card_collapsed = "#1e2632"
            card_hover = "#2a3442"
            hairline = "#37445a"
            field = "#171e28"
            field_alt = "#1f2833"
            text = "#e6ecf5"
            muted = "#94a3b8"
            accent = "#4d9fff"
            accent_soft = "#22344b"
            accent_text = "#bcd9ff"
            control = "#2a3442"
        else:
            card = "#ffffff"
            card_collapsed = "#fafbfd"
            card_hover = "#f0f4fa"
            hairline = "#d7dfea"
            field = "#fbfdff"
            field_alt = "#f1f5fa"
            text = "#1f2937"
            muted = "#5a6b82"
            accent = "#0b74d4"
            accent_soft = "#e8f1fd"
            accent_text = "#0b5aa6"
            control = "#f4f7fb"

        return f"""
        QWidget#CollapsibleSection {{
            background-color: {card};
            border: 1px solid {hairline};
            border-radius: 10px;
        }}
        QWidget#CollapsibleSection[collapsed="true"] {{
            background-color: {card_collapsed};
        }}
        QWidget#SectionBody {{
            background: transparent;
        }}
        QToolButton#SectionHeader {{
            background: transparent;
            border: none;
            border-radius: 10px;
            padding: 13px 14px;
            text-align: left;
            font-size: 15px;
            font-weight: bold;
            color: {text};
        }}
        QToolButton#SectionHeader:hover {{
            background-color: {card_hover};
        }}
        QToolButton#SectionHeader:focus {{
            background-color: {accent_soft};
        }}
        QGroupBox[sectionBody="true"] {{
            background: transparent;
            border: none;
            margin: 0px;
            padding: 0px;
            font-weight: normal;
            color: {text};
        }}
        QLabel {{
            font-size: 12px;
            font-weight: normal;
            color: {text};
            background: transparent;
        }}
        QLabel[section="true"], QLabel#SectionLabel {{
            font-size: 10px;
            font-weight: bold;
            color: {muted};
            margin-top: 8px;
        }}
        QLabel#TimelineStatusLabel, QLabel#BackgroundStatusLabel {{
            font-size: 11px;
            color: {muted};
        }}
        QLabel#NoiseThresholdPrimary {{
            font-size: 13px;
            font-weight: bold;
            color: {text};
        }}
        QLabel#NoiseThresholdSecondary {{
            font-size: 10px;
            color: {muted};
        }}
        QFrame#NoiseThresholdValueCard {{
            border: 1px solid {hairline};
            border-radius: 8px;
            background: {field};
        }}
        QPushButton {{
            min-height: 22px;
            padding: 4px 10px;
            border: 1px solid {hairline};
            border-radius: 8px;
            background-color: {control};
            color: {text};
            font-weight: normal;
        }}
        QPushButton:hover {{
            border-color: {accent};
        }}
        QPushButton:disabled {{
            background-color: transparent;
            color: {muted};
        }}
        QPushButton#TimelineStepButton, QPushButton#BackgroundSubtractButton {{
            background-color: {accent_soft};
            border-color: {accent_soft};
            color: {accent_text};
            font-weight: bold;
        }}
        QPushButton#TimelineStepButton:disabled, QPushButton#BackgroundSubtractButton:disabled {{
            background-color: transparent;
            border-color: {hairline};
            color: {muted};
        }}
        QLineEdit, QComboBox, QSpinBox {{
            min-height: 22px;
            border: 1px solid {hairline};
            border-radius: 8px;
            padding: 4px 8px;
            font-size: 12px;
            font-weight: normal;
            background: {field};
            color: {text};
        }}
        QSpinBox {{
            min-width: 90px;
        }}
        /* A compact chip showing the step multiplier. The native drop-down
           chrome cannot be restyled on macOS, so it is given no width and the
           value itself is the control. */
        QComboBox#TimelineStepCombo {{
            min-width: 44px;
            max-width: 52px;
            padding: 4px 6px;
        }}
        QComboBox#TimelineStepCombo::drop-down {{
            width: 0px;
        }}
        /* A partly-styled subcontrol falls back to the native drawing, which
           paints a light chrome block on the dark field, so these are fully
           specified: box, then arrow. */
        QSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            background: transparent;
            border: none;
            width: 15px;
            margin-right: 2px;
        }}
        QSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            background: transparent;
            border: none;
            width: 15px;
            margin-right: 2px;
        }}
        QSpinBox::up-arrow {{
            width: 0px;
            height: 0px;
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-bottom: 5px solid {muted};
        }}
        QSpinBox::down-arrow {{
            width: 0px;
            height: 0px;
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-top: 5px solid {muted};
        }}
        QListWidget {{
            border: 1px solid {hairline};
            border-radius: 8px;
            background: {field};
            padding: 3px;
            font-weight: normal;
            color: {text};
            outline: none;
        }}
        QListWidget::item {{
            padding: 5px 8px;
            border: none;
        }}
        QListWidget::item:alternate {{
            background-color: {field_alt};
        }}
        QCheckBox, QRadioButton {{
            spacing: 7px;
            font-size: 12px;
            font-weight: normal;
            color: {text};
            margin-top: 3px;
            margin-bottom: 3px;
        }}
        QSlider::groove:horizontal {{
            height: 5px;
            border-radius: 3px;
            background: {field_alt};
        }}
        QSlider::sub-page:horizontal {{
            height: 5px;
            border-radius: 3px;
            background: {accent};
        }}
        QSlider::handle:horizontal {{
            width: 15px;
            height: 15px;
            margin: -6px 0;
            border-radius: 8px;
            border: 2px solid {accent};
            background: {card};
        }}
        """

    def _modern_main_qss(self, dark: bool) -> str:
        if dark:
            window_bg = "#151b23"
            surface_bg = "#1d2631"
            border = "#334154"
            text = "#e8edf5"
            muted = "#a7b3c5"
            hover = "#2b384a"
            pressed = "#36485f"
            accent = "#58a6ff"
        else:
            window_bg = "#eef2f7"
            surface_bg = "#ffffff"
            border = "#d4dde9"
            text = "#1f2937"
            muted = "#6b7c93"
            hover = "#edf3ff"
            pressed = "#dde9ff"
            accent = "#0f7ae5"

        return f"""
        QMainWindow {{
            background-color: {window_bg};
        }}
        QMenuBar {{
            background-color: {surface_bg};
            border-bottom: 1px solid {border};
            padding: 2px 6px;
        }}
        QMenuBar::item {{
            color: {text};
            padding: 6px 10px;
            border-radius: 6px;
            background: transparent;
        }}
        QMenuBar::item:selected {{
            background: {hover};
        }}
        QMenu {{
            background-color: {surface_bg};
            color: {text};
            border: 1px solid {border};
            border-radius: 8px;
            padding: 6px;
        }}
        QMenu::item {{
            padding: 6px 16px 6px 10px;
            border-radius: 6px;
        }}
        QMenu::item:selected {{
            background: {hover};
        }}
        QMenu::separator {{
            height: 1px;
            background: {border};
            margin: 5px 8px;
        }}
        QToolBar {{
            background-color: {surface_bg};
            border: none;
            border-bottom: 1px solid {border};
            spacing: 5px;
            padding: 4px 6px;
        }}
        QToolButton {{
            border: 1px solid transparent;
            border-radius: 8px;
            padding: 4px;
            background: transparent;
        }}
        QToolButton:hover {{
            background: {hover};
            border-color: {border};
        }}
        QToolButton:pressed {{
            background: {pressed};
        }}
        QToolButton:disabled {{
            color: {muted};
        }}
        QToolBar QLabel {{
            color: {text};
            font-size: 11px;
        }}
        QToolBar QRadioButton {{
            color: {text};
            font-size: 11px;
            spacing: 3px;
            margin-right: 2px;
        }}
        QToolBar QSlider::groove:horizontal {{
            height: 5px;
            border-radius: 2px;
            background: {border};
        }}
        QToolBar QSlider::handle:horizontal {{
            width: 12px;
            margin: -4px 0;
            border-radius: 6px;
            background: {accent};
        }}
        QGroupBox#DisplayControlSection {{
            font-size: 11px;
            font-weight: 600;
            border: 1px solid {border};
            border-radius: 7px;
            margin-top: 9px;
            padding: 4px;
            background-color: {surface_bg};
            color: {text};
        }}
        QGroupBox#DisplayControlSection::title {{
            subcontrol-origin: margin;
            left: 7px;
            padding: 0 2px;
            color: {muted};
        }}
        QLabel#DisplayControlField {{
            color: {text};
            font-size: 11px;
        }}
        QLabel#DisplayControlSubsection {{
            color: {muted};
            font-size: 11px;
            font-weight: 600;
        }}
        QStatusBar {{
            background-color: {surface_bg};
            border-top: 1px solid {border};
        }}
        QStatusBar QLabel {{
            color: {muted};
        }}
        QProgressBar {{
            border: 1px solid {border};
            border-radius: 6px;
            background-color: {window_bg};
            text-align: center;
            min-height: 18px;
        }}
        QProgressBar::chunk {{
            background-color: {accent};
            border-radius: 5px;
        }}
        QToolButton#SidebarToggleButton {{
            border: 1px solid {border};
            border-radius: 6px;
            color: {text};
            background-color: {surface_bg};
        }}
        QToolButton#SidebarToggleButton:hover {{
            background-color: {hover};
            border-color: {accent};
        }}
        QToolButton#SidebarToggleButton:pressed {{
            background-color: {pressed};
        }}
        QSplitter::handle {{
            background: transparent;
        }}
        QSplitter::handle:hover {{
            background-color: {hover};
        }}
        """

    def _modern_sidebar_qss(self, dark: bool) -> str:
        """Sidebar styling: stacked cards with a clickable header row.

        Each section is a QGroupBox whose title is drawn *inside* the card
        (``subcontrol-origin: border``) rather than straddling its top edge, so
        it reads as a header rather than a notch in a frame.  The reserved
        header height comes from the card's top padding; collapsing flips the
        ``collapsed`` property, which drops the bottom padding so nothing is
        left but that header.
        """
        if dark:
            card = "#1e2733"
            card_collapsed = "#1a222c"
            hairline = "#2c3849"
            field = "#141b24"
            field_alt = "#1a222c"
            text = "#e6ecf5"
            heading = "#f2f6fb"
            muted = "#93a2b8"
            accent = "#4d9fff"
            accent_soft = "#22344b"
            accent_text = "#bcd9ff"
            control = "#26313f"
            control_hover = "#2f3c4d"
        else:
            card = "#ffffff"
            card_collapsed = "#fbfcfe"
            hairline = "#e3e9f1"
            field = "#f7f9fc"
            field_alt = "#eef2f8"
            text = "#1b2532"
            heading = "#0f1722"
            muted = "#64748b"
            accent = "#0b74d4"
            accent_soft = "#e8f1fd"
            accent_text = "#0b5aa6"
            control = "#f2f5f9"
            control_hover = "#e6ecf4"

        return f"""
        /* ---------- Section card ---------- */
        QWidget#CollapsibleSection {{
            background-color: {card};
            border: 1px solid {hairline};
            border-radius: 12px;
        }}
        QWidget#CollapsibleSection[collapsed="true"] {{
            background-color: {card_collapsed};
        }}
        QWidget#SectionBody {{
            background: transparent;
        }}
        /* The header row is the whole control: full width, click anywhere. */
        QToolButton#SectionHeader {{
            background: transparent;
            border: none;
            border-radius: 12px;
            padding: 13px 14px;
            text-align: left;
            font-size: 15px;
            font-weight: 600;
            color: {heading};
        }}
        QToolButton#SectionHeader:hover {{
            background-color: {control};
        }}
        QToolButton#SectionHeader:focus {{
            background-color: {accent_soft};
        }}
        /* The group box is now just the body container. */
        QGroupBox[sectionBody="true"] {{
            background: transparent;
            border: none;
            margin: 0px;
            padding: 0px;
            font-size: 12px;
            font-weight: 400;
            color: {text};
        }}

        /* ---------- Type ---------- */
        QLabel {{
            font-size: 12px;
            font-weight: 400;
            color: {text};
            background: transparent;
        }}
        QLabel[section="true"], QLabel#SectionLabel {{
            font-size: 10px;
            font-weight: 700;
            color: {muted};
            margin-top: 10px;
            margin-bottom: 2px;
        }}
        QLabel#TimelineStatusLabel, QLabel#BackgroundStatusLabel {{
            font-size: 11px;
            color: {muted};
            padding-top: 2px;
        }}
        QLabel#NoiseThresholdPrimary {{
            font-size: 13px;
            font-weight: 700;
            color: {text};
        }}
        QLabel#NoiseThresholdSecondary {{
            font-size: 10px;
            color: {muted};
        }}
        QFrame#NoiseThresholdValueCard {{
            border: 1px solid {hairline};
            border-radius: 8px;
            background-color: {field};
        }}

        /* ---------- Buttons ---------- */
        QPushButton {{
            min-height: 22px;
            padding: 4px 10px;
            border: 1px solid {hairline};
            border-radius: 8px;
            background-color: {control};
            color: {text};
            font-size: 12px;
            font-weight: 500;
        }}
        QPushButton:hover {{
            background-color: {control_hover};
            border-color: {accent};
        }}
        QPushButton:pressed {{
            background-color: {accent_soft};
        }}
        QPushButton:disabled {{
            background-color: transparent;
            border-color: {hairline};
            color: {muted};
        }}
        /* Stepping through the archive is this panel's primary action. */
        QPushButton#TimelineStepButton, QPushButton#BackgroundSubtractButton {{
            background-color: {accent_soft};
            border-color: {accent_soft};
            color: {accent_text};
            font-weight: 600;
        }}
        QPushButton#TimelineStepButton:hover, QPushButton#BackgroundSubtractButton:hover {{
            border-color: {accent};
        }}
        QPushButton#TimelineStepButton:disabled, QPushButton#BackgroundSubtractButton:disabled {{
            background-color: transparent;
            border-color: {hairline};
            color: {muted};
        }}

        /* ---------- Fields ---------- */
        QLineEdit, QComboBox, QSpinBox {{
            min-height: 22px;
            border: 1px solid {hairline};
            border-radius: 8px;
            padding: 4px 8px;
            font-size: 12px;
            font-weight: 400;
            background-color: {field};
            color: {text};
            selection-background-color: {accent};
        }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
            border-color: {accent};
        }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: center right;
            background: transparent;
            border: none;
            width: 18px;
        }}

        QComboBox QAbstractItemView {{
            border: 1px solid {hairline};
            border-radius: 8px;
            padding: 4px;
            background-color: {card};
            color: {text};
            selection-background-color: {accent};
        }}
        QSpinBox {{
            min-width: 90px;
        }}

        /* ---------- Segment list ---------- */
        QListWidget {{
            border: 1px solid {hairline};
            border-radius: 8px;
            background-color: {field};
            padding: 3px;
            font-size: 12px;
            font-weight: 400;
            color: {text};
            outline: none;
        }}
        QListWidget::item {{
            padding: 5px 8px;
            border: none;
            color: {text};
        }}
        QListWidget::item:alternate {{
            background-color: {field_alt};
        }}
        QListWidget::item:hover {{
            background-color: {accent_soft};
        }}
        QListWidget::item:selected {{
            background: transparent;
            color: {text};
        }}

        /* ---------- Toggles ---------- */
        QCheckBox, QRadioButton {{
            spacing: 7px;
            font-size: 12px;
            font-weight: 400;
            color: {text};
            margin-top: 3px;
            margin-bottom: 3px;
        }}
        QCheckBox::indicator {{
            width: 15px;
            height: 15px;
            border: 1px solid {hairline};
            border-radius: 4px;
            background-color: {field};
        }}
        QCheckBox::indicator:checked {{
            background-color: {accent};
            border-color: {accent};
        }}

        /* ---------- Sliders ---------- */
        QSlider::groove:horizontal {{
            height: 5px;
            border-radius: 3px;
            background: {field_alt};
        }}
        QSlider::sub-page:horizontal {{
            height: 5px;
            border-radius: 3px;
            background: {accent};
        }}
        QSlider::handle:horizontal {{
            width: 15px;
            height: 15px;
            margin: -6px 0;
            border-radius: 8px;
            border: 2px solid {accent};
            background: {card};
        }}
        QSlider::handle:horizontal:hover {{
            background: {accent_soft};
        }}
        """

    def _is_dark_ui(self) -> bool:
        # Prefer theme manager if available
        theme = getattr(self, "theme", None)
        if theme is not None:
            flag = getattr(theme, "is_dark", None)
            try:
                if callable(flag):
                    return bool(flag())
                return bool(flag)
            except Exception:
                pass

        # Fallback: infer from palette
        app = QApplication.instance()
        if not app:
            return False
        return app.palette().color(QPalette.Window).lightness() < 128

    def _icon(self, filename: str) -> QIcon:
        folder = "icons_dark" if self._is_dark_ui() else "icons"

        rels = [
            os.path.join("assets", folder, filename),
            os.path.join("assets", "icons", filename),  # fallback to light icons
        ]

        bases = []

        if getattr(sys, "frozen", False):
            bases.append(os.path.abspath(os.path.join(os.path.dirname(sys.executable), "..", "Resources")))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bases.append(os.path.abspath(meipass))

        bases.append(resource_path(""))

        seen = set()
        uniq_bases = []
        for b in bases:
            if b and b not in seen:
                seen.add(b)
                uniq_bases.append(b)

        for b in uniq_bases:
            for rel in rels:
                p = os.path.normpath(os.path.join(b, rel))
                if os.path.exists(p):
                    icon = self._load_icon_file(p)
                    if not icon.isNull():
                        return icon

        for rel in rels:
            try:
                p = resource_path(rel)
                if os.path.exists(p):
                    icon = self._load_icon_file(p)
                    if not icon.isNull():
                        return icon
            except Exception:
                pass

        # Avoid spamming the console with the same missing icon message
        if not hasattr(self, "_missing_icons"):
            self._missing_icons = set()
        if filename not in self._missing_icons:
            self._missing_icons.add(filename)
            print(f"⚠️ Icon not found: {filename}")

        return QIcon()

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
            w = max(48, int(size.width())) if size.isValid() else 64
            h = max(48, int(size.height())) if size.isValid() else 64

            pixmap = QPixmap(w, h)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()

            icon = QIcon(pixmap)
            return icon if not icon.isNull() else QIcon()
        except Exception:
            return QIcon()

    def _build_toolbar(self):
        tb = QToolBar(tr("Main Toolbar"), self)
        tb.setMovable(False)
        tb.setIconSize(QSize(36, 36))
        self.addToolBar(tb)
        self.main_toolbar = tb

        # --- Actions (toolbar) ---
        self.tb_open = QAction(self._icon("open.svg"), tr("Open / Load"), self)
        self.tb_open.setShortcut("Ctrl+O")
        self.tb_open.triggered.connect(self.load_file)
        tb.addAction(self.tb_open)

        self.tb_download = QAction(self._icon("download.svg"), tr("Download"), self)
        self.tb_download.triggered.connect(self.launch_downloader)
        tb.addAction(self.tb_download)

        self.tb_export = QAction(self._icon("export.svg"), tr("Export"), self)
        self.tb_export.setShortcut("Ctrl+E")
        self.tb_export.triggered.connect(self.export_figure)
        tb.addAction(self.tb_export)

        self.tb_export_fits = QAction(self._icon("export_fits.svg"), tr("Export as FITS"), self)
        self.tb_export_fits.setShortcut("Ctrl+F")
        self.tb_export_fits.triggered.connect(self.export_to_fits)
        tb.addAction(self.tb_export_fits)

        self.tb_save_project = QAction(self._icon("export_proj.svg"), tr("Save Project"), self)
        self.tb_save_project.triggered.connect(self.save_project)
        tb.addAction(self.tb_save_project)

        tb.addSeparator()

        self.tb_undo = QAction(self._icon("undo.svg"), tr("Undo"), self)
        self.tb_undo.triggered.connect(self.undo)
        tb.addAction(self.tb_undo)

        self.tb_redo = QAction(self._icon("redo.svg"), tr("Redo"), self)
        self.tb_redo.triggered.connect(self.redo)
        tb.addAction(self.tb_redo)

        tb.addSeparator()

        self.tb_drift = QAction(self._icon("drift.svg"), tr("Estimate Drift Rate"), self)
        self.tb_drift.triggered.connect(self.activate_drift_tool)
        tb.addAction(self.tb_drift)

        self.tb_isolate = QAction(self._icon("isolate.svg"), tr("Isolate Burst"), self)
        self.tb_isolate.triggered.connect(self.activate_lasso)
        tb.addAction(self.tb_isolate)

        self.tb_max = QAction(self._icon("max.svg"), tr("Plot Maximum Intensities"), self)
        self.tb_max.triggered.connect(self.plot_max_intensities)
        tb.addAction(self.tb_max)

        self.tb_zoom = QAction(self._icon("zoom.svg"), tr("Rectangular Zooming"), self)
        self.tb_zoom.triggered.connect(self.rectangular_zoom)
        tb.addAction(self.tb_zoom)

        self.tb_lock = QAction(self._icon("lock.svg"), tr("Lock zooming and panning"), self)
        self.tb_lock.triggered.connect(self.lock)
        tb.addAction(self.tb_lock)

        self.tb_unlock = QAction(self._icon("unlock.svg"), tr("Unlock zooming and panning"), self)
        self.tb_unlock.triggered.connect(self.unlock)
        tb.addAction(self.tb_unlock)

        tb.addSeparator()

        self.tb_reset_sel = QAction(self._icon("reset_selection.svg"), tr("Reset Selection"), self)
        self.tb_reset_sel.triggered.connect(self.reset_selection)
        tb.addAction(self.tb_reset_sel)

        self.tb_reset_to_raw = QAction(self._icon("reset_to_raw.svg"), tr("Reset to Raw"), self)
        self.tb_reset_to_raw.triggered.connect(self.reset_to_raw)
        tb.addAction(self.tb_reset_to_raw)

        self.tb_reset_all = QAction(self._icon("reset_all.svg"), tr("Reset All"), self)
        self.tb_reset_all.triggered.connect(self.reset_all)
        tb.addAction(self.tb_reset_all)

        toolbar_spacer = QWidget(tb)
        toolbar_spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(toolbar_spacer)
        self.toolbar_spacer = toolbar_spacer

        self.donate_button = QPushButton(tr("Donate"), tb)
        self.donate_button.setObjectName("ToolbarDonateButton")
        self.donate_button.setIcon(self._icon("heart.svg"))
        self.donate_button.setToolTip(tr("Support this software on GitHub Sponsors"))
        self.donate_button.clicked.connect(self.open_donate_page)
        tb.addWidget(self.donate_button)

        self.cite_software_button = QPushButton(tr("Cite this Software"), tb)
        self.cite_software_button.setObjectName("ToolbarCiteButton")
        self.cite_software_button.setToolTip(tr("Open the citation window for this software"))
        self.cite_software_button.clicked.connect(self.open_citation_dialog)
        tb.addWidget(self.cite_software_button)
        # Smaller icons on narrow windows, so no button hides behind the overflow arrow.
        tb.installEventFilter(ToolbarFitter(tb, sizes=(36, 32, 28, 24)))

        # Initial enable/disable states
        self._sync_toolbar_enabled_states()
        self._sync_nav_actions()

    def _sync_toolbar_enabled_states(self):
        has_file = getattr(self, "raw_data", None) is not None
        has_noise = getattr(self, "noise_reduced_data", None) is not None

        # Expanding a collapsed QGroupBox re-enables its children wholesale, so
        # the sidebar gating has to be re-derived here rather than set once.
        if getattr(self, "graph_group", None) is not None:
            self.graph_group.setEnabled(has_file)
        has_undo = len(getattr(self, "_undo_stack", [])) > 0
        has_redo = len(getattr(self, "_redo_stack", [])) > 0
        filename = getattr(self, "filename", "")

        can_reset_view = False
        try:
            cur_view = self._capture_view()
            home_view = getattr(self, "_home_view", None)
            if cur_view and home_view:
                can_reset_view = not self._views_close(cur_view, home_view)
        except Exception:
            can_reset_view = False

        # Always allowed
        self.tb_open.setEnabled(True)
        self.tb_download.setEnabled(True)

        # Needs a plot / filename
        self.tb_export.setEnabled(bool(filename))
        self.tb_export_fits.setEnabled(bool(filename))
        self.tb_save_project.setEnabled(self._project_has_content())

        # Undo/redo availability
        self.tb_undo.setEnabled(has_undo)
        self.tb_redo.setEnabled(has_redo)
        act = getattr(self, "undo_action", None)
        if act is not None:
            act.setEnabled(has_undo)
        act = getattr(self, "redo_action", None)
        if act is not None:
            act.setEnabled(has_redo)
        act = getattr(self, "reset_to_raw_action", None)
        if act is not None:
            act.setEnabled(has_file)
        act = getattr(self, "preset_raw_fits_percentile_action", None)
        if act is not None:
            act.setEnabled(has_file)

        # Tools that require processed data
        self.tb_drift.setEnabled(has_noise)
        self.tb_isolate.setEnabled(has_noise)
        self.tb_max.setEnabled(has_noise)
        self.tb_reset_sel.setEnabled(has_noise or can_reset_view)
        self.tb_reset_to_raw.setEnabled(has_file)
        self.tb_reset_all.setEnabled(has_file or self._project_has_content())
        self._sync_background_controls()
        self._sync_fits_view_actions()
        self._sync_analysis_menu_actions()
        self._sync_nav_actions()

    def _show_plot_canvas(self):
        stack = getattr(self, "plot_stack", None)
        if stack is not None:
            stack.setCurrentWidget(self.canvas)
        self._noise_preview_active = False

    def _hardware_mode_enabled(self) -> bool:
        return bool(
            getattr(self, "use_hw_live_preview", False)
            and getattr(self, "accel_canvas", None) is not None
            and self.accel_canvas.is_available
        )

    def _sync_hardware_preview_action(self):
        act = getattr(self, "hw_live_preview_action", None)
        accel_available = bool(getattr(self, "accel_canvas", None) and self.accel_canvas.is_available)
        if act is None:
            return
        act.setEnabled(accel_available)
        act.setToolTip("")
        act.setStatusTip("")

    def _update_frequency_axis_state(self):
        if self.freqs is not None and self._gap_row_mask is not None:
            try:
                gap_mask = np.asarray(self._gap_row_mask, dtype=bool).ravel()
                if gap_mask.shape[0] != len(self.freqs):
                    self._gap_row_mask = None
                else:
                    self._gap_row_mask = gap_mask.copy()
            except Exception:
                self._gap_row_mask = None
        self._sync_hardware_preview_action()

    def _show_accel_canvas(self):
        if not self._hardware_mode_enabled():
            return False
        accel = getattr(self, "accel_canvas", None)
        stack = getattr(self, "plot_stack", None)
        if accel is None or stack is None or not bool(accel.is_available):
            return False
        stack.setCurrentWidget(accel)
        self._noise_preview_active = True
        return True

    def _apply_accel_theme(self):
        accel = getattr(self, "accel_canvas", None)
        if accel is None or not bool(accel.is_available):
            return
        accel.set_dark(self._is_dark_ui())
        accel.set_time_mode(self.use_utc, self.ut_start_sec)

    def set_hardware_live_preview_enabled(self, enabled: bool):
        mpl_view = None
        try:
            ax = self.canvas.ax
            if ax is not None and ax.images is not None and len(ax.images) > 0:
                mpl_view = {"xlim": ax.get_xlim(), "ylim": ax.get_ylim()}
        except Exception:
            mpl_view = None

        accel_available = bool(getattr(self, "accel_canvas", None) and self.accel_canvas.is_available)
        self.use_hw_live_preview = bool(enabled) and accel_available

        act = getattr(self, "hw_live_preview_action", None)
        if act is not None and act.isChecked() != self.use_hw_live_preview:
            was_blocked = act.blockSignals(True)
            act.setChecked(self.use_hw_live_preview)
            act.blockSignals(was_blocked)

        if not self.use_hw_live_preview:
            self.noise_commit_timer.stop()
            self._noise_undo_pending = False
            self._noise_slider_drag_active = False
            self._sync_mpl_view_from_accel()
            self._show_plot_canvas()
            self.accel_canvas.stop_interaction_capture()
        else:
            self._apply_accel_theme()
            self.accel_canvas.set_navigation_locked(self.nav_locked)
            self._refresh_accel_plot(view=mpl_view, preserve_view=False)
            self._show_accel_canvas()
        self._sync_toolbar_enabled_states()

    def _sync_mpl_view_from_accel(self):
        if not self._hardware_mode_enabled():
            return
        try:
            view = self.accel_canvas.get_view()
            if not view:
                return
            self.canvas.ax.set_xlim(view["xlim"])
            self.canvas.ax.set_ylim(view["ylim"])
            self.canvas.draw_idle()
        except Exception:
            pass

    def _refresh_accel_plot(self, data=None, title=None, view=None, preserve_view=True):
        if not self._hardware_mode_enabled():
            return False
        if self.time is None or self.freqs is None or len(self.time) == 0 or len(self.freqs) == 0:
            return False

        if data is None:
            data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
        if data is None:
            return False

        if view is None and preserve_view:
            view = self.accel_canvas.get_view()

        display_data = self._intensity_for_display(data)
        self.current_display_data = display_data
        self._current_plot_source_data = np.asarray(data)

        plot_type = self._normalize_plot_type(title if title is not None else self.current_plot_type)
        if self.remove_titles:
            plot_title = ""
            x_label = ""
            y_label = ""
        else:
            plot_title = self.graph_title_override or self._default_graph_title(plot_type)
            x_label = "Time [UT]" if (self.use_utc and self.ut_start_sec is not None) else "Time [s]"
            y_label = "Frequency [MHz]"

        # Hardware canvas uses a Cartesian Y axis (increasing upward), so use
        # top-to-bottom frequency extent to keep the spectrum orientation
        # consistent with the previous display.
        extent = pyqtgraph_extent(
            self.freqs,
            self.time,
            default_step=self._frequency_step_mhz,
        )
        cbar_label = "" if self.remove_titles else f"Intensity [{self._intensity_unit_label()}]"
        tick_font_px = self.tick_font_px
        axis_label_font_px = self.axis_label_font_px
        title_font_px = self.title_font_px
        if getattr(self, "_hw_default_font_sizes_active", False):
            tick_font_px = self.HW_DEFAULT_TICK_FONT_PX
            axis_label_font_px = self.HW_DEFAULT_AXIS_FONT_PX
            title_font_px = self.HW_DEFAULT_TITLE_FONT_PX
        self.accel_canvas.set_text_style(
            font_family=self.graph_font_family,
            tick_font_px=tick_font_px,
            axis_label_font_px=axis_label_font_px,
            title_font_px=title_font_px,
            title_bold=self.title_bold,
            title_italic=self.title_italic,
            axis_bold=self.axis_bold,
            axis_italic=self.axis_italic,
            ticks_bold=self.ticks_bold,
            ticks_italic=self.ticks_italic,
        )
        self.accel_canvas.update_image(
            display_data,
            extent=extent,
            cmap=self.get_current_cmap(),
            gap_row_mask=self._current_gap_row_mask(),
            levels=self._display_levels(),
            title=plot_title,
            x_label=x_label,
            y_label=y_label,
            colorbar_label=cbar_label,
            view=view,
            freqs=self.freqs,
            log_freq=self._frequency_axis_is_log() and self._frequency_axis_log_usable(),
        )
        self.accel_canvas.set_time_mode(self.use_utc, self.ut_start_sec)
        self._refresh_accel_swaves_panel()
        try:
            self.accel_canvas.set_event_strip(self._event_strip_markers())
        except Exception:
            pass
        try:
            self.accel_canvas.set_goes_overlay(
                self._goes_overlay_payload if self._goes_overlay_enabled else None,
                visible_channels=self._selected_goes_overlay_channels(),
            )
        except Exception:
            pass
        self._render_light_curve_accel_overlay()
        return True

    def _refresh_accel_swaves_panel(self) -> None:
        """Mirror the SWAVES companion panel onto the hardware canvas."""
        accel = getattr(self, "accel_canvas", None)
        if accel is None or not accel.is_available:
            return

        payload = getattr(self, "_swaves_payload", None)
        if payload is None or not self._swaves_visible:
            if accel.has_swaves_panel:
                accel.clear_swaves_panel()
            return

        span = None
        if self.time is not None and len(self.time):
            try:
                span = (float(np.min(self.time)), float(np.max(self.time)))
            except Exception:
                span = None

        x_label = "Time [UT]" if (self.use_utc and self.ut_start_sec is not None) else "Time [s]"
        title = "" if self.remove_titles else f"STEREO/SWAVES — {payload.spacecraft_label}"
        cbar_label = "" if self.remove_titles else payload.units_label

        try:
            accel.set_swaves_panel(
                payload,
                self.get_current_cmap(),
                levels=self._swaves_clim(payload),
                span=span,
                title=title,
                x_label=x_label,
                colorbar_label=cbar_label,
                use_utc=self.use_utc,
                ut_start_sec=self.ut_start_sec,
            )
        except Exception:
            pass

    def _apply_mpl_theme(self):
        """
        Ensure Matplotlib canvas (figure, axes, and colorbar) matches the current Qt theme.
        Call this AFTER you finish setting titles/labels/ticks.
        """
        if not hasattr(self, "canvas"):
            return

        fig = getattr(self.canvas, "figure", None) or getattr(self.canvas, "fig", None)
        ax = getattr(self.canvas, "ax", None)
        if fig is None or ax is None:
            return

        # 1) Preferred: use your theme manager if available
        if self.theme and hasattr(self.theme, "apply_mpl"):
            try:
                self.theme.apply_mpl(fig, ax, getattr(self, "current_colorbar", None))
            except Exception:
                pass

        # 2) Fallback: enforce readable colors from Qt palette (covers white bg / black text issues)
        app = QApplication.instance()
        if app:
            pal = app.palette()
            win_bg = pal.color(QPalette.Window).name()
            base_bg = pal.color(QPalette.Base).name()
            fg = pal.color(QPalette.WindowText).name()
            mid = pal.color(QPalette.Mid).name()

            fig.set_facecolor(win_bg)
            ax.set_facecolor(base_bg)

            for spine in ax.spines.values():
                spine.set_color(fg)

            ax.tick_params(axis="both", colors=fg, which="both")
            ax.xaxis.label.set_color(fg)
            ax.yaxis.label.set_color(fg)
            ax.title.set_color(fg)

            # If you use grids elsewhere, keep their color readable without forcing grid on
            ax.grid(False)
            ax.set_axisbelow(True)

            cbar = getattr(self, "current_colorbar", None)
            if cbar is not None:
                cax = cbar.ax
                cax.set_facecolor(base_bg)
                cax.tick_params(colors=fg)
                cax.yaxis.label.set_color(fg)
                for spine in cax.spines.values():
                    spine.set_color(fg)
                try:
                    cbar.outline.set_edgecolor(mid)
                except Exception:
                    pass

        self._style_swaves_axis()
        self.canvas.draw_idle()

    def _refresh_toolbar_icons(self):
        # Only run after toolbar actions exist
        for attr, fname in (
                ("tb_open", "open.svg"),
                ("tb_export", "export.svg"),
                ("tb_export_fits","export_fits.svg"),
                ("tb_save_project", "export_proj.svg"),
                ("tb_undo", "undo.svg"),
                ("tb_redo", "redo.svg"),
                ("tb_download", "download.svg"),
                ("tb_drift", "drift.svg"),
                ("tb_isolate", "isolate.svg"),
                ("tb_max", "max.svg"),
                ("tb_zoom", "zoom.svg"),
                ("tb_lock", "lock.svg"),
                ("tb_unlock", "unlock.svg"),
                ("tb_reset_sel", "reset_selection.svg"),
                ("tb_reset_to_raw", "reset_to_raw.svg"),
                ("tb_reset_all", "reset_all.svg"),
        ):
            act = getattr(self, attr, None)
            if act is not None:
                act.setIcon(self._icon(fname))
        donate = getattr(self, "donate_button", None)
        if donate is not None:
            donate.setIcon(self._icon("heart.svg"))

    def _on_theme_changed(self, dark: bool):
        self._sync_view_mode_actions()
        self._apply_view_mode_styling()
        self._refresh_toolbar_icons()

        # If you already added MPL theme syncing earlier, keep it too:
        if hasattr(self, "_apply_mpl_theme"):
            self._apply_mpl_theme()
        self._apply_accel_theme()
        self._render_goes_overlay()

    def toggle_left_sidebar(self):
        self._set_sidebar_collapsed(not bool(getattr(self, "_sidebar_collapsed", False)))

    def _set_sidebar_collapsed(self, collapsed: bool, animate: bool = True):
        """Slide the controls sidebar away (or back) to maximise the plot area.

        Same method as the Solar Image Analysis window: animate the scroll
        area's maximumWidth, then pin the splitter panes so the collapse holds.
        """
        collapsed = bool(collapsed)
        self._sidebar_collapsed = collapsed
        if getattr(self, "side_scroll", None) is None or getattr(self, "sidebar_toggle_btn", None) is None:
            return

        self.sidebar_toggle_btn.setArrowType(Qt.RightArrow if collapsed else Qt.LeftArrow)
        self.sidebar_toggle_btn.setToolTip(
            tr("Show the controls sidebar") if collapsed else tr("Hide the controls sidebar")
        )
        if collapsed:
            self.side_scroll.setMinimumWidth(0)
        end_width = 0 if collapsed else self._sidebar_max_width

        splitter = getattr(self, "main_splitter", None)

        def _finish() -> None:
            # Belt-and-braces: pin the splitter panes so the collapse holds even
            # where max-width alone would not move the splitter.
            if splitter is None:
                return
            total = max(1, sum(splitter.sizes()))
            if collapsed:
                splitter.setSizes([0, total])
            else:
                self.side_scroll.setMinimumWidth(self._sidebar_min_width)
                self.side_scroll.setMaximumWidth(self._sidebar_max_width)
                open_width = self._sidebar_min_width
                splitter.setSizes([open_width, max(total - open_width, 1)])

        # Stop any in-flight animation so rapid toggles pick up cleanly.
        animation = getattr(self, "_sidebar_animation", None)
        if animation is not None:
            animation.stop()
            self._sidebar_animation = None

        if animate:
            animation = QPropertyAnimation(self.side_scroll, b"maximumWidth", self)
            animation.setDuration(220)
            animation.setStartValue(self.side_scroll.width())
            animation.setEndValue(end_width)
            animation.setEasingCurve(QEasingCurve.InOutCubic)
            animation.finished.connect(_finish)
            self._sidebar_animation = animation  # keep alive for the duration
            animation.start()
        else:
            self.side_scroll.setMaximumWidth(end_width)
            _finish()

    def _normalize_plot_type(self, title: str | None) -> str:
        txt = str(title or "").strip()
        if not txt:
            return "Raw"

        lowered = txt.lower()
        raw_aliases = {
            "raw",
            "raw data",
            "dynamic spectrum",
            "combined time",
            "combined time plot",
            "raw data (combined frequency)",
        }
        if lowered in raw_aliases:
            return "Raw"

        if lowered in {"background subtracted", "background-subtracted"}:
            return "Background Subtracted"

        return txt

    def set_max_auto_clean_isolated_enabled(self, enabled: bool):
        self._max_auto_clean_isolated = bool(enabled)
        try:
            self._ui_settings.setValue("processing/max_auto_clean_isolated", self._max_auto_clean_isolated)
        except Exception:
            pass
        self.statusBar().showMessage(
            tr("Isolated max-intensity auto-clean enabled.")
            if self._max_auto_clean_isolated
            else tr("Isolated max-intensity auto-clean disabled."),
            3000,
        )

    def _default_graph_title(self, plot_type: str | None = None) -> str:
        normalized = self._normalize_plot_type(plot_type if plot_type is not None else self.current_plot_type)
        base = str(getattr(self, "filename", "") or "").strip() or "Untitled"

        return f"{base}-{normalized}"

    def _current_graph_title_for_export(self) -> str:
        ax = getattr(getattr(self, "canvas", None), "ax", None)
        if ax is not None:
            try:
                live_title = str(ax.get_title() or "").strip()
                if live_title:
                    return live_title
            except Exception:
                pass

        override = str(getattr(self, "graph_title_override", "") or "").strip()
        if override:
            return override

        return self._default_graph_title(self.current_plot_type)

    def _sanitize_export_stem(self, text: str) -> str:
        stem = str(text or "").strip()
        if not stem:
            stem = "export"

        stem = re.sub(r"\s+", " ", stem)
        stem = re.sub(r"[\\\\/:*?\"<>|]+", "_", stem)
        stem = stem.strip(" .")
        return stem or "export"

    def apply_graph_properties_live(self, *_):
        """
        Apply graph styling changes (title, font family, font sizes, bold/italic flags)
        to the CURRENT plot without rebuilding the image.
        """

        ax = getattr(self.canvas, "ax", None)
        if ax is None:
            return

        # The standalone SWAVES view owns its own titles and tick formatting.
        if getattr(self, "_swaves_standalone", False):
            return

        # Must have an image already
        if not ax.images or len(ax.images) == 0:
            return

        # -----------------------------
        # 1) READ UI STATE FIRST
        # -----------------------------
        self.remove_titles = self.remove_titles_chk.isChecked()

        self.title_bold = self.title_bold_chk.isChecked()
        self.title_italic = self.title_italic_chk.isChecked()

        self.axis_bold = self.axis_bold_chk.isChecked()
        self.axis_italic = self.axis_italic_chk.isChecked()

        self.ticks_bold = self.ticks_bold_chk.isChecked()
        self.ticks_italic = self.ticks_italic_chk.isChecked()

        self.graph_title_override = self.title_edit.text().strip()

        font_choice = self.font_combo.currentText()
        self.graph_font_family = normalize_font_family("" if font_choice == "Default" else font_choice)

        self.tick_font_px = int(self.tick_font_spin.value())
        self.axis_label_font_px = int(self.axis_font_spin.value())
        self.title_font_px = int(self.title_font_spin.value())

        # Helpers
        def _weight(bold: bool) -> str:
            return "bold" if bold else "normal"

        def _style(italic: bool) -> str:
            return "italic" if italic else "normal"

        fontfam = normalize_font_family(self.graph_font_family) or None

        # -----------------------------
        # 2) APPLY TITLES / LABELS
        # -----------------------------
        if self.remove_titles:
            ax.set_title("")
            ax.set_xlabel("")
            ax.set_ylabel("")
        else:
            # Default title if custom is empty
            title_text = self.graph_title_override or self._default_graph_title(self.current_plot_type)

            ax.set_title(
                title_text,
                fontsize=self.title_font_px,
                fontfamily=fontfam,
                fontweight=_weight(self.title_bold),
                fontstyle=_style(self.title_italic),
            )

            # Always set axis labels explicitly so toggles apply immediately
            xlab = "Time [UT]" if (self.use_utc and self.ut_start_sec is not None) else "Time [s]"
            ylab = "Frequency [MHz]"

            ax.set_xlabel(
                xlab,
                fontsize=self.axis_label_font_px,
                fontfamily=fontfam,
                fontweight=_weight(self.axis_bold),
                fontstyle=_style(self.axis_italic),
            )
            ax.set_ylabel(
                ylab,
                fontsize=self.axis_label_font_px,
                fontfamily=fontfam,
                fontweight=_weight(self.axis_bold),
                fontstyle=_style(self.axis_italic),
            )

        # -----------------------------
        # 3) APPLY TICK LABEL STYLE
        # -----------------------------
        for lbl in ax.get_xticklabels():
            lbl.set_fontsize(self.tick_font_px)
            lbl.set_fontweight(_weight(self.ticks_bold))
            lbl.set_fontstyle(_style(self.ticks_italic))
            if fontfam:
                lbl.set_fontfamily(fontfam)

        for lbl in ax.get_yticklabels():
            lbl.set_fontsize(self.tick_font_px)
            lbl.set_fontweight(_weight(self.ticks_bold))
            lbl.set_fontstyle(_style(self.ticks_italic))
            if fontfam:
                lbl.set_fontfamily(fontfam)

        # Colorbar style (ticks + title)
        if self.current_colorbar is not None:
            try:
                cax = self.current_colorbar.ax
                fontfam = normalize_font_family(self.graph_font_family) or None

                # ---- ticks ----
                cax.tick_params(labelsize=self.tick_font_px)
                for lbl in cax.get_yticklabels():
                    lbl.set_fontsize(self.tick_font_px)
                    lbl.set_fontweight(_weight(self.ticks_bold))
                    lbl.set_fontstyle(_style(self.ticks_italic))
                    if fontfam:
                        lbl.set_fontfamily(fontfam)

                # ---- title/label ----
                if self.remove_titles:
                    # Hide the colorbar label, but DO NOT erase the stored text
                    self.current_colorbar.set_label("")
                    cax.set_ylabel("")  # extra safety for some backends
                    cax.yaxis.label.set_text("")
                else:
                    # Restore label text + style
                    label_text = getattr(self, "_colorbar_label_text", "")
                    if not label_text:
                        label_text = cax.get_ylabel()  # fallback

                    self.current_colorbar.set_label(
                        label_text,
                        fontsize=self.axis_label_font_px,
                        fontfamily=fontfam,
                        fontweight=_weight(self.axis_bold),
                        fontstyle=_style(self.axis_italic),
                    )

                    # Force styling on the underlying label object too
                    ylab = cax.yaxis.label
                    ylab.set_fontsize(self.axis_label_font_px)
                    ylab.set_fontweight(_weight(self.axis_bold))
                    ylab.set_fontstyle(_style(self.axis_italic))
                    if fontfam:
                        ylab.set_fontfamily(fontfam)

            except Exception:
                pass

        # -----------------------------
        # 4) UI: disable title inputs when Remove Titles is on
        # -----------------------------
        disable = self.remove_titles
        self.title_edit.setEnabled(not disable)
        self.title_bold_chk.setEnabled(not disable)
        self.title_italic_chk.setEnabled(not disable)
        self.axis_bold_chk.setEnabled(not disable)
        self.axis_italic_chk.setEnabled(not disable)

        self._style_swaves_axis()
        self._move_time_label_to_bottom_panel()
        self.canvas.draw_idle()
        self._refresh_accel_plot(preserve_view=True)
        self._render_goes_overlay()

    def _on_tick_font_spin_changed(self, _value):
        self._hw_default_font_sizes_active = False
        self.apply_graph_properties_live()

    def _on_axis_font_spin_changed(self, _value):
        self._hw_default_font_sizes_active = False
        self.apply_graph_properties_live()

    def _on_title_font_spin_changed(self, _value):
        self._hw_default_font_sizes_active = False
        self.apply_graph_properties_live()

    def _analysis_source_context(self) -> dict:
        shape = None
        if getattr(self, "raw_data", None) is not None:
            try:
                shape = [int(self.raw_data.shape[0]), int(self.raw_data.shape[1])]
            except Exception:
                shape = None
        return {
            "filename": str(getattr(self, "filename", "") or ""),
            "is_combined": bool(getattr(self, "_is_combined", False)),
            "combined_mode": getattr(self, "_combined_mode", None),
            "combined_sources": list(getattr(self, "_combined_sources", []) or []),
            "shape": shape,
        }

    def _session_to_legacy_max_state(self, session: dict | None) -> dict | None:
        normalized = normalize_analysis_session(session)
        if normalized is None:
            return None
        max_block = dict(normalized.get("max_intensity") or {})
        t = max_block.get("time_channels")
        ts = max_block.get("time_seconds")
        f = max_block.get("freqs")
        if t is None or f is None:
            return None
        analyzer = dict(normalized.get("analyzer") or {})
        return {
            "time_channels": np.asarray(t, dtype=float),
            "time_seconds": np.asarray(ts, dtype=float) if ts is not None else None,
            "freqs": np.asarray(f, dtype=float),
            "fundamental": bool(max_block.get("fundamental", True)),
            "harmonic": bool(max_block.get("harmonic", False)),
            "analyzer": analyzer,
            "source_filename": str((normalized.get("source") or {}).get("filename") or self.filename or ""),
        }

    def _dialog_alive(self, dialog) -> bool:
        if dialog is None:
            return False
        try:
            _ = dialog.windowTitle()
            return True
        except Exception:
            return False

    def _refresh_analysis_summary_panel(self):
        lbl = getattr(self, "analysis_summary_label", None)
        if lbl is None:
            return

        self._refresh_analysis_session_list()
        session = normalize_analysis_session(getattr(self, "_analysis_session", None))
        if session is None:
            lbl.setText(tr("No analysis session loaded."))
            return

        analyzer = dict(session.get("analyzer") or {})
        fit = dict(analyzer.get("fit_params") or {})
        shock = dict(analyzer.get("shock_summary") or {})
        fold = int(analyzer.get("fold", shock.get("fold", 1) or 1))
        type_ii = dict(session.get("type_ii") or {})
        type_ii_results = dict(type_ii.get("results") or {})

        active = analysis_workspace.active_entry(getattr(self, "_analysis_workspace", {}) or {})
        lines = [tr("Session {name} restored and synced.").format(name=active['name']) if active else tr("Session restored and synced.")]
        t0_s = float(analyzer.get("t0_s") or 0.0)
        if fit.get("a") is not None and fit.get("b") is not None:
            try:
                variable = "x" if t0_s == 0.0 else f"(x - {t0_s:.2f})"
                lines.append(f"Fit: f(x) = {float(fit['a']):.2f} * {variable}^-{abs(float(fit['b'])):.2f}")
            except Exception:
                pass
        if fit.get("r2") is not None:
            try:
                lines.append(f"R2: {float(fit['r2']):.4f}")
            except Exception:
                pass
        density_model = normalize_density_model(analyzer.get("density_model"))
        if density_model != DEFAULT_DENSITY_MODEL:
            lines.append(tr("Density model: {model}").format(model=tr(density_model_label(density_model))))
        lines.append(tr("Fold: {fold}").format(fold=fold))
        if shock.get("avg_shock_speed_km_s") is not None:
            try:
                lines.append(tr("Avg shock speed: {avg_shock_speed_km_s:.2f} km/s").format(avg_shock_speed_km_s=float(shock['avg_shock_speed_km_s'])))
            except Exception:
                pass
        if shock.get("avg_shock_height_rs") is not None:
            try:
                lines.append(tr("Avg shock height: {avg_shock_height_rs:.3f} Rs").format(avg_shock_height_rs=float(shock['avg_shock_height_rs'])))
            except Exception:
                pass
        if type_ii_results.get("compression_ratio") is not None:
            try:
                lines.append(tr("Type II X: {compression_ratio:.4f}").format(compression_ratio=float(type_ii_results['compression_ratio'])))
            except Exception:
                pass
        if type_ii_results.get("alfven_mach_number") is not None:
            try:
                lines.append(tr("Type II M_A: {alfven_mach_number:.4f}").format(alfven_mach_number=float(type_ii_results['alfven_mach_number'])))
            except Exception:
                pass
        by_speed = speed_values(type_ii_results, type_ii.get("analysis_inputs"))
        for mode, values in by_speed.items():
            if values["alfven_speed_km_s"] is not None:
                lines.append(filled("Type II V_A ({mode}): {value:.2f} km/s", mode=speed_mode_text(mode), value=values["alfven_speed_km_s"]))
        for mode, values in by_speed.items():
            if values["magnetic_field_g"] is not None:
                lines.append(filled("Type II B ({mode}): {value:.4f} G", mode=speed_mode_text(mode), value=values["magnetic_field_g"]))
        lbl.setText(joined("\n", lines))

    def _close_analysis_windows(self):
        if self._dialog_alive(getattr(self, "_type_ii_dialog", None)):
            try:
                self._type_ii_dialog.close()
            except Exception:
                pass
        self._type_ii_dialog = None

        if self._dialog_alive(getattr(self, "_analyze_dialog", None)):
            try:
                self._analyze_dialog.close()
            except Exception:
                pass
        self._analyze_dialog = None

        if self._dialog_alive(getattr(self, "_max_intensity_dialog", None)):
            try:
                self._max_intensity_dialog.close()
            except Exception:
                pass
        self._max_intensity_dialog = None

    def _clear_analysis_session_state(self, *, close_windows: bool = True):
        if close_windows:
            self._close_analysis_windows()
        self._analysis_session = None
        self._analysis_workspace = analysis_workspace.empty_workspace()
        self._max_intensity_state = None
        self._pending_analysis_restore = {"open_max": False, "open_analyzer": False, "open_type_ii": False, "warning": ""}
        self._refresh_analysis_summary_panel()

    def _current_dynamic_spectrum_source_data(self) -> np.ndarray | None:
        data = getattr(self, "_current_plot_source_data", None)
        if data is not None:
            arr = np.asarray(data)
            if arr.ndim == 2 and arr.shape[1] > 0:
                return arr

        if self.current_display_data is not None:
            try:
                arr = np.asarray(self.current_display_data, dtype=float)
                if arr.ndim == 2 and arr.shape[1] > 0:
                    if self._display_converts_to_db():
                        cold_digits, _ = self._db_hot_cold_digits()
                        return (arr / float(self._intensity_db_scale())) + cold_digits
                    return arr
            except Exception:
                pass

        if self.noise_reduced_data is not None:
            arr = np.asarray(self.noise_reduced_data)
            if arr.ndim == 2 and arr.shape[1] > 0:
                return arr

        if self.raw_data is not None:
            arr = np.asarray(self.raw_data)
            if arr.ndim == 2 and arr.shape[1] > 0:
                return arr

        return None

    def _is_isolated_burst_plot(self) -> bool:
        plot_type = self._normalize_plot_type(getattr(self, "current_plot_type", ""))
        txt = str(plot_type or "").strip().lower()
        return txt in {"isolated burst", "isolated"}

    def _auto_filter_isolated_maxima(
        self,
        time_channels: np.ndarray,
        max_freqs: np.ndarray,
        source_data: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, int]:
        vals = np.nanmax(np.asarray(source_data, dtype=float), axis=0)
        finite = np.isfinite(vals)
        positive = vals[finite & (vals > 0)]

        if positive.size > 0:
            base = float(np.nanpercentile(positive, 10))
            threshold = max(1e-12, base * 0.15)
            valid = finite & (vals > threshold)
            if int(np.count_nonzero(valid)) < 3:
                valid = finite & (vals > 0)
        else:
            valid = finite & (vals > 0)

        if int(np.count_nonzero(valid)) < 3:
            return time_channels, max_freqs, 0

        removed = int(time_channels.size - int(np.count_nonzero(valid)))
        return time_channels[valid], max_freqs[valid], max(0, removed)

    def _build_analysis_seed_from_current_data(self) -> dict | None:
        if self.freqs is None:
            return None
        data = self._current_dynamic_spectrum_source_data()
        if data is None:
            return None
        data = np.asarray(data)
        if data.ndim != 2 or data.shape[1] == 0:
            return None
        nx = int(data.shape[1])
        time_channels = np.arange(nx, dtype=float)
        time_seconds = np.asarray(self.time, dtype=float).reshape(-1) if self.time is not None else time_channels.copy()
        if time_seconds.shape[0] != nx:
            time_seconds = time_channels.copy()
        freqs = np.asarray(self.freqs, dtype=float)
        if freqs.ndim != 1 or len(freqs) == 0:
            return None
        finite = np.isfinite(data)
        valid_cols = np.any(finite, axis=0)
        if not np.any(valid_cols):
            return None
        peak_source = np.where(finite, data, -np.inf)
        peak_indices = np.argmax(peak_source, axis=0)
        max_freqs = freqs[peak_indices]
        auto_removed = 0
        auto_outlier_cleaned = False

        if not np.all(valid_cols):
            time_channels = time_channels[valid_cols]
            time_seconds = time_seconds[valid_cols]
            max_freqs = max_freqs[valid_cols]

        if self._is_isolated_burst_plot() and bool(getattr(self, "_max_auto_clean_isolated", True)):
            time_channels_before_filter = time_channels.copy()
            time_channels, max_freqs, auto_removed = self._auto_filter_isolated_maxima(
                time_channels,
                max_freqs,
                data,
            )
            if time_seconds.shape[0] == time_channels_before_filter.shape[0]:
                valid_idx = np.isin(time_channels_before_filter, time_channels)
                time_seconds = time_seconds[valid_idx]
            auto_outlier_cleaned = bool(auto_removed > 0)

        payload = {
            "source": self._analysis_source_context(),
            "max_intensity": {
                "time_channels": time_channels,
                "time_seconds": time_seconds,
                "freqs": max_freqs,
                "fundamental": True,
                "harmonic": False,
            },
            "analyzer": {"fold": 1},
            "ui": {
                "restore_max_window": True,
                "restore_analyzer_window": False,
                "auto_outlier_cleaned": bool(auto_outlier_cleaned),
                "auto_removed_count": int(auto_removed),
            },
        }
        return normalize_analysis_session(payload)

    def _analysis_session_with_context(self, payload: dict | None) -> dict | None:
        normalized = normalize_analysis_session(payload)
        if normalized is None:
            return None
        normalized["source"] = self._analysis_source_context()
        return normalize_analysis_session(normalized)

    def _merge_seed_with_existing_analysis(self, seed: dict | None, existing: dict | None) -> dict | None:
        seed_session = normalize_analysis_session(seed)
        existing_session = self._analysis_session_with_context(existing)
        if seed_session is None:
            return existing_session
        if existing_session is None:
            return seed_session

        merged_ui = dict(seed_session.get("ui") or {})
        existing_ui = dict(existing_session.get("ui") or {})
        for key in ("restore_analyzer_window", "restore_type_ii_window"):
            if key in existing_ui:
                merged_ui[key] = bool(existing_ui.get(key))

        merged = {
            "source": seed_session.get("source") or self._analysis_source_context(),
            "max_intensity": dict(seed_session.get("max_intensity") or {}),
            "analyzer": dict(existing_session.get("analyzer") or seed_session.get("analyzer") or {}),
            "type_ii": dict(existing_session.get("type_ii") or {}),
            "ui": merged_ui,
        }
        return normalize_analysis_session(merged)

    def _best_available_analysis_session(self) -> dict | None:
        session = self._analysis_session_with_context(getattr(self, "_analysis_session", None))
        if session is not None:
            return session

        legacy = getattr(self, "_max_intensity_state", None)
        if isinstance(legacy, dict):
            session = normalize_analysis_session(
                {
                    "source": self._analysis_source_context(),
                    "max_intensity": {
                        "time_channels": legacy.get("time_channels"),
                        "time_seconds": legacy.get("time_seconds"),
                        "freqs": legacy.get("freqs"),
                        "fundamental": bool(legacy.get("fundamental", True)),
                        "harmonic": bool(legacy.get("harmonic", False)),
                    },
                    "analyzer": dict(legacy.get("analyzer") or {}),
                    "ui": {
                        "restore_max_window": True,
                        "restore_analyzer_window": bool(legacy.get("analyzer")),
                        "restore_type_ii_window": False,
                    },
                }
            )
            if session is not None:
                return session
        return None

    def _open_or_focus_max_dialog(
        self,
        session: dict | None = None,
        auto_open_analyzer: bool = False,
        *,
        prefer_current_plot: bool = False,
    ):
        if not self._dialog_alive(getattr(self, "_max_intensity_dialog", None)):
            self._max_intensity_dialog = None
        if not self._dialog_alive(getattr(self, "_analyze_dialog", None)):
            self._analyze_dialog = None

        candidate = None
        if prefer_current_plot:
            candidate = self._build_analysis_seed_from_current_data()

        if candidate is None:
            candidate = self._analysis_session_with_context(session) or self._analysis_session_with_context(
                getattr(self, "_analysis_session", None)
            )
        if candidate is None:
            candidate = self._build_analysis_seed_from_current_data()

        if candidate is None:
            self.statusBar().showMessage(tr("Analysis window requires a plotted dynamic spectrum."), 4000)
            return None

        max_block = dict(candidate.get("max_intensity") or {})
        if max_block.get("time_channels") is None or max_block.get("freqs") is None:
            candidate = self._merge_seed_with_existing_analysis(self._build_analysis_seed_from_current_data(), candidate)
            if candidate is None:
                self.statusBar().showMessage(tr("Analysis window requires a plotted dynamic spectrum."), 4000)
                return None

        ui_block = dict(candidate.get("ui") or {})
        auto_outlier_mode = bool(
            (prefer_current_plot and self._is_isolated_burst_plot() and bool(getattr(self, "_max_auto_clean_isolated", True)))
            or ui_block.get("auto_outlier_cleaned", False)
        )

        max_block = dict(candidate.get("max_intensity") or {})
        time_channels = max_block.get("time_channels")
        freqs = max_block.get("freqs")
        if time_channels is None or freqs is None:
            self.statusBar().showMessage(tr("Analysis session has no max-intensity vectors."), 4000)
            return None

        if self._max_intensity_dialog is None:
            dialog = MaxIntensityPlotDialog(
                time_channels,
                freqs,
                self.filename,
                parent=self,
                session=candidate,
                auto_outlier_mode=auto_outlier_mode,
                time_seconds=max_block.get("time_seconds"),
            )
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.sessionChanged.connect(lambda payload: self._on_analysis_session_changed(payload, source="max"))
            dialog.sessionSwitchRequested.connect(self.switch_analysis_session)
            dialog.requestOpenAnalyzer.connect(lambda payload: self._open_or_focus_analyzer_dialog(payload))
            dialog.finished.connect(lambda _code: setattr(self, "_max_intensity_dialog", None))
            self._max_intensity_dialog = dialog
            dialog.show()
        else:
            try:
                self._max_intensity_dialog.set_auto_outlier_mode(auto_outlier_mode)
                self._max_intensity_dialog.restore_session(candidate, emit_change=False)
            except Exception:
                pass
            self._max_intensity_dialog.show()

        self._max_intensity_dialog.set_image_picks(self._image_picks())
        # Track Ridge follows the spectrum on show, the same one the maxima came from.
        try:
            self._max_intensity_dialog.set_ridge_source(
                self._current_dynamic_spectrum_source_data(), self.freqs, self.time
            )
        except Exception:
            pass
        self._max_intensity_dialog.raise_()
        self._max_intensity_dialog.activateWindow()
        self._on_analysis_session_changed(candidate, source="max", log_message=False, mark_dirty=False)
        self._push_analysis_session_choices()
        if auto_outlier_mode:
            removed = int((ui_block.get("auto_removed_count", 0) or 0))
            if removed > 0:
                self.statusBar().showMessage(
                    tr("Auto-cleaned isolated burst maxima: removed {removed} outlier columns.").format(removed=removed),
                    4500,
                )
            else:
                self.statusBar().showMessage(tr("Auto-cleaned isolated burst maxima."), 3000)

        if auto_open_analyzer:
            QTimer.singleShot(0, lambda: self._open_or_focus_analyzer_dialog(candidate))
        return self._max_intensity_dialog

    def _open_or_focus_analyzer_dialog(self, session: dict | None = None):
        if not self._dialog_alive(getattr(self, "_analyze_dialog", None)):
            self._analyze_dialog = None

        candidate = self._analysis_session_with_context(session) or self._analysis_session_with_context(
            getattr(self, "_analysis_session", None)
        )
        if candidate is None:
            candidate = self._build_analysis_seed_from_current_data()
        elif dict(candidate.get("max_intensity") or {}).get("time_channels") is None:
            candidate = self._merge_seed_with_existing_analysis(self._build_analysis_seed_from_current_data(), candidate)
        if candidate is None:
            self.statusBar().showMessage(tr("Analyzer requires max-intensity data first."), 4000)
            return None

        max_block = dict(candidate.get("max_intensity") or {})
        analyzer_state = dict(candidate.get("analyzer") or {})
        type_ii_state = dict(candidate.get("type_ii") or {})
        time_channels = max_block.get("time_channels")
        freqs = max_block.get("freqs")
        if time_channels is None or freqs is None:
            self.statusBar().showMessage(tr("Analyzer requires max-intensity vectors."), 4000)
            return None

        if self._analyze_dialog is None:
            dialog = AnalyzeDialog(
                time_channels,
                freqs,
                self.filename,
                fundamental=bool(max_block.get("fundamental", True)),
                harmonic=bool(max_block.get("harmonic", False)),
                parent=self,
                time_seconds=max_block.get("time_seconds"),
                session={"max_intensity": max_block, "analyzer": analyzer_state, "type_ii": type_ii_state},
            )
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.sessionChanged.connect(lambda payload: self._on_analysis_session_changed(payload, source="analyzer"))
            dialog.sessionSwitchRequested.connect(self.switch_analysis_session)
            dialog.finished.connect(lambda _code: setattr(self, "_analyze_dialog", None))
            self._analyze_dialog = dialog
            dialog.show()
        else:
            try:
                self._analyze_dialog.restore_session(
                    {"max_intensity": max_block, "analyzer": analyzer_state, "type_ii": type_ii_state},
                    emit_change=False,
                )
            except Exception:
                pass
            self._analyze_dialog.show()

        self._analyze_dialog.set_image_picks(self._image_picks())
        # Lets a custom power-law t0 be entered in UT.
        try:
            self._analyze_dialog.set_ut_start_sec(self.ut_start_sec)
        except Exception:
            pass
        self._push_analysis_session_choices()
        self._analyze_dialog.raise_()
        self._analyze_dialog.activateWindow()
        return self._analyze_dialog

    def _open_or_focus_type_ii_dialog(self, session: dict | None = None):
        if self.noise_reduced_data is None or self.time is None or self.freqs is None:
            self.statusBar().showMessage(tr("Type II band-splitting requires noise-reduced data."), 4000)
            return None

        if not self._dialog_alive(getattr(self, "_type_ii_dialog", None)):
            self._type_ii_dialog = None

        candidate = self._analysis_session_with_context(session) or self._analysis_session_with_context(
            getattr(self, "_analysis_session", None)
        )
        if candidate is None:
            candidate = {
                "source": self._analysis_source_context(),
                "max_intensity": {},
                "analyzer": {},
                "type_ii": {},
                "ui": {
                    "restore_max_window": False,
                    "restore_analyzer_window": False,
                    "restore_type_ii_window": True,
                },
            }

        spectrum = self._type_ii_spectrum_source()
        display_data = self._intensity_for_display(spectrum)
        display_unit = self._intensity_unit_label()
        cmap = self._plot_cmap()
        # The noise clipping thresholds are color-scale limits, not a change to
        # the data, so they travel with it for the spectrum to look noise-reduced.
        display_levels = self._display_levels()

        if self._type_ii_dialog is None:
            dialog = TypeIIBandSplittingDialog(
                spectrum,
                self.freqs,
                self.time,
                self.filename,
                parent=self,
                session=candidate,
                display_data=display_data,
                display_unit=display_unit,
                cmap=cmap,
                frequency_step_mhz=self._frequency_step_mhz,
                display_levels=display_levels,
                ut_start_sec=self.ut_start_sec,
            )
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.sessionChanged.connect(lambda payload: self._on_analysis_session_changed(payload, source="type_ii"))
            dialog.finished.connect(lambda _code: setattr(self, "_type_ii_dialog", None))
            self._type_ii_dialog = dialog
            dialog.show()
        else:
            try:
                self._type_ii_dialog.set_spectrum(
                    spectrum,
                    self.freqs,
                    self.time,
                    display_data=display_data,
                    display_unit=display_unit,
                    cmap=cmap,
                    frequency_step_mhz=self._frequency_step_mhz,
                    display_levels=display_levels,
                    ut_start_sec=self.ut_start_sec,
                )
                self._type_ii_dialog.restore_session(candidate, emit_change=False)
            except Exception:
                pass
            self._type_ii_dialog.show()
        self._type_ii_dialog.set_image_picks(self._image_picks())

        self._type_ii_dialog.raise_()
        self._type_ii_dialog.activateWindow()
        return self._type_ii_dialog

    def _type_ii_spectrum_source(self):
        """The spectrum band-splitting picks on: the whole noise-reduced one.

        A lasso replaces the plot with one isolated lane; band-splitting still
        needs every lane, so it takes the spectrum from before the lasso.
        """
        original = getattr(self, "noise_reduced_original", None)
        current = self.noise_reduced_data
        if original is not None and current is not None and self._is_isolated_burst_plot():
            try:
                if np.shape(original) == np.shape(current):
                    return original
            except Exception:
                pass
        return current

    # --- Named analysis sessions -------------------------------------------------

    def _workspace(self) -> dict:
        ws = getattr(self, "_analysis_workspace", None)
        if not isinstance(ws, dict):
            ws = analysis_workspace.empty_workspace()
            self._analysis_workspace = ws
        return ws

    def _set_analysis_workspace(self, ws: dict, *, push: bool = True, mark_dirty: bool = True) -> None:
        """Make ``ws`` current: the active flat session follows, and the open windows show it."""
        self._analysis_workspace = ws
        session = analysis_workspace.flat_session_for(ws, source=self._analysis_source_context())
        self._analysis_session = session
        self._max_intensity_state = self._session_to_legacy_max_state(session) if session else None
        self._refresh_analysis_summary_panel()
        if push:
            self._push_analysis_session_to_windows()
        if mark_dirty:
            self._mark_project_dirty()

    def _push_analysis_session_to_windows(self) -> None:
        session = self._analysis_session
        self._analysis_sync_guard = True
        try:
            for attr in ("_max_intensity_dialog", "_analyze_dialog", "_type_ii_dialog"):
                dialog = getattr(self, attr, None)
                if not self._dialog_alive(dialog) or session is None:
                    continue
                if attr == "_max_intensity_dialog" and (session.get("max_intensity") or {}).get("time_channels") is None:
                    continue
                try:
                    dialog.restore_session(session, emit_change=False)
                except Exception:
                    pass
        finally:
            self._analysis_sync_guard = False
        self._push_analysis_session_choices()

    def _push_analysis_session_choices(self) -> None:
        ws = self._workspace()
        entries = [(entry["id"], entry["name"], entry["color"]) for entry in ws.get("sessions") or []]
        active = str(ws.get("active_session_id") or "")
        for attr in ("_max_intensity_dialog", "_analyze_dialog"):
            dialog = getattr(self, attr, None)
            if self._dialog_alive(dialog) and hasattr(dialog, "set_session_choices"):
                try:
                    dialog.set_session_choices(entries, active)
                except Exception:
                    pass

    def _arrange_session_buttons(self) -> None:
        """The English names fit beside each other; longer ones take two rows."""
        buttons = (
            self.new_analysis_session_btn,
            self.rename_analysis_session_btn,
            self.duplicate_analysis_session_btn,
            self.delete_analysis_session_btn,
        )
        columns = 4 if sum(len(button.text()) for button in buttons) <= 20 else 2
        # Removed first: PySide 6.11 crashes later when a widget is added again to a
        # grid that got it before the grid was part of a window.
        for button in buttons:
            self._session_buttons_layout.removeWidget(button)
        for index, button in enumerate(buttons):
            self._session_buttons_layout.addWidget(button, index // columns, index % columns)

    def _refresh_analysis_session_list(self) -> None:
        widget = getattr(self, "analysis_session_list", None)
        if widget is None:
            return
        ws = self._workspace()
        self._analysis_session_list_syncing = True
        try:
            widget.clear()
            active_row = -1
            for row, entry in enumerate(ws.get("sessions") or []):
                flat = dict(entry.get("session") or {})
                shock = dict((flat.get("analyzer") or {}).get("shock_summary") or {})
                text = str(entry.get("name") or "")
                speed = shock.get("avg_shock_speed_km_s")
                if speed is not None:
                    try:
                        text += f"  ·  {float(speed):.0f} km/s"
                    except (TypeError, ValueError):
                        pass
                elif (flat.get("max_intensity") or {}).get("time_channels") is None:
                    text += "  ·  " + tr("no maxima")
                item = QListWidgetItem(session_icon(entry.get("color")), text)
                item.setData(Qt.ItemDataRole.UserRole, entry["id"])
                widget.addItem(item)
                if entry["id"] == ws.get("active_session_id"):
                    active_row = row
            widget.setCurrentRow(active_row)
        finally:
            self._analysis_session_list_syncing = False
        has = bool(ws.get("sessions"))
        for button in (
            getattr(self, "rename_analysis_session_btn", None),
            getattr(self, "duplicate_analysis_session_btn", None),
            getattr(self, "delete_analysis_session_btn", None),
        ):
            if button is not None:
                button.setEnabled(has)
        widget.setVisible(has)

    def _on_analysis_session_row_changed(self, row: int) -> None:
        if self._analysis_session_list_syncing or row < 0:
            return
        item = self.analysis_session_list.item(row)
        if item is not None:
            self.switch_analysis_session(str(item.data(Qt.ItemDataRole.UserRole) or ""))

    def switch_analysis_session(self, session_id: str) -> None:
        """Show another named session in the Maximum-Intensity and Analyzer windows."""
        ws = self._workspace()
        entry = analysis_workspace.entry_by_id(ws, session_id)
        if entry is None or session_id == ws.get("active_session_id"):
            self._push_analysis_session_choices()
            return
        self._set_analysis_workspace(analysis_workspace.set_active_session(ws, session_id), mark_dirty=False)
        self.statusBar().showMessage(tr("Analysis session {name}.").format(name=entry['name']), 3000)
        self._log_operation(f"Switched to analysis session {entry['name']}.")

    def _ask_session_name(self, title: str, current: str = "") -> str | None:
        """The name the user types for a session (any text); None when cancelled."""
        return ask_name(self, title, tr("Name of the analysis session (any text, for example A1f or B2):"), text=current)

    def new_analysis_session(self, name: str | None = None, *, open_window: bool = True) -> str:
        """A new named session from the plot on show (a lassoed lane); returns its id."""
        seed = self._build_analysis_seed_from_current_data()
        if seed is None:
            self.statusBar().showMessage(tr("Plot a dynamic spectrum (and lasso a lane) first."), 4000)
            return ""
        ws = self._workspace()
        if name is None:
            name = self._ask_session_name(tr("New Analysis Session"))
            if name is None:
                return ""
        ws, session_id = analysis_workspace.add_session(ws, seed, name=name)
        self._set_analysis_workspace(ws)
        entry = analysis_workspace.entry_by_id(ws, session_id) or {}
        self._log_operation(f"New analysis session {entry.get('name', '')}.")
        if open_window:
            # The plot on show is the new session's lane: cleaned as Max Intensities does.
            self._open_or_focus_max_dialog(auto_open_analyzer=False, prefer_current_plot=True)
        return session_id

    def rename_analysis_session(self, name: str | None = None) -> bool:
        ws = self._workspace()
        entry = analysis_workspace.active_entry(ws)
        if entry is None:
            return False
        if name is None:
            name = self._ask_session_name(tr("Rename Analysis Session"), str(entry.get("name") or ""))
            if name is None:
                return False
        self._set_analysis_workspace(analysis_workspace.rename_session(ws, entry["id"], name))
        return True

    def duplicate_analysis_session(self) -> str:
        ws = self._workspace()
        entry = analysis_workspace.active_entry(ws)
        if entry is None:
            return ""
        ws, session_id = analysis_workspace.duplicate_session(ws, entry["id"])
        self._set_analysis_workspace(ws)
        return session_id

    def delete_analysis_session(self, *, confirm: bool = True) -> bool:
        ws = self._workspace()
        entry = analysis_workspace.active_entry(ws)
        if entry is None:
            return False
        if confirm:
            used = analysis_workspace.events_using(ws, entry["id"])
            extra = (
                "\n\n" + tr("Band-splitting events using it lose that session, and V_A and B with it "
                            "unless the other band has one: {events}.").format(events=", ".join(used))
                if used
                else ""
            )
            answer = QMessageBox.question(
                self,
                tr("Delete Analysis Session"),
                tr("Delete the analysis session {name} with its maxima and Analyzer fit?{extra}").format(name=entry['name'], extra=extra),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        ws = analysis_workspace.delete_session(ws, entry["id"])
        self._set_analysis_workspace(ws)
        if not ws.get("sessions"):
            for attr in ("_max_intensity_dialog", "_analyze_dialog"):
                dialog = getattr(self, attr, None)
                if self._dialog_alive(dialog):
                    try:
                        dialog.close()
                    except Exception:
                        pass
        self._log_operation(f"Deleted analysis session {entry['name']}.")
        return True

    def _on_analysis_session_changed(
        self,
        payload: dict | None,
        *,
        source: str = "",
        log_message: bool = True,
        mark_dirty: bool = True,
    ):
        if self._analysis_sync_guard:
            return

        session = self._analysis_session_with_context(payload)
        if session is None:
            return
        # The band-splitting window owns the shared events; the other windows the
        # active named session (made now when there is none yet).
        ws = self._workspace()
        if source == "type_ii" and not ws.get("sessions") and (
            (session.get("max_intensity") or {}).get("time_channels") is not None
            or (session.get("analyzer") or {}).get("fit_params") is not None
        ):
            # Maxima or a fit from before named sessions: they become the first session.
            ws = analysis_workspace.absorb_flat_session(ws, session, source="analyzer")
        ws = analysis_workspace.absorb_flat_session(ws, session, source=source)
        self._analysis_workspace = ws
        session = analysis_workspace.flat_session_for(ws, source=self._analysis_source_context()) or session

        self._analysis_sync_guard = True
        try:
            self._analysis_session = session
            self._max_intensity_state = self._session_to_legacy_max_state(session)
            self._refresh_analysis_summary_panel()

            if source != "max" and self._dialog_alive(getattr(self, "_max_intensity_dialog", None)):
                try:
                    self._max_intensity_dialog.restore_session(session, emit_change=False)
                except Exception:
                    pass
            if source != "analyzer" and self._dialog_alive(getattr(self, "_analyze_dialog", None)):
                try:
                    self._analyze_dialog.restore_session(session, emit_change=False)
                except Exception:
                    pass
            if source != "type_ii" and self._dialog_alive(getattr(self, "_type_ii_dialog", None)):
                try:
                    self._type_ii_dialog.restore_session(session, emit_change=False)
                except Exception:
                    pass
        finally:
            self._analysis_sync_guard = False
        self._push_analysis_session_choices()

        if mark_dirty:
            self._mark_project_dirty()
        if log_message:
            source_tag = source or "session"
            self._log_operation(f"Updated analysis session ({source_tag}).")

    def _apply_pending_analysis_restore(self):
        pending = dict(getattr(self, "_pending_analysis_restore", {}) or {})
        warning = str(pending.get("warning", "") or "").strip()
        open_max = bool(pending.get("open_max", False))
        open_analyzer = bool(pending.get("open_analyzer", False))
        open_type_ii = bool(pending.get("open_type_ii", False))

        if warning:
            self.statusBar().showMessage(warning, 5500)
        if open_max:
            self._open_or_focus_max_dialog(self._analysis_session, auto_open_analyzer=open_analyzer)
        elif open_analyzer:
            self._open_or_focus_analyzer_dialog(self._analysis_session)
        if open_type_ii:
            self._open_or_focus_type_ii_dialog(self._analysis_session)

        self._pending_analysis_restore = {"open_max": False, "open_analyzer": False, "open_type_ii": False, "warning": ""}

    def open_restored_analysis_windows(self):
        session = self._best_available_analysis_session()
        if session is None:
            self.statusBar().showMessage(tr("No saved analysis session is available."), 4000)
            return
        ui_block = dict((session or {}).get("ui") or {})
        open_max = bool(ui_block.get("restore_max_window", False))
        open_analyzer = bool(ui_block.get("restore_analyzer_window", False))
        open_type_ii = bool(ui_block.get("restore_type_ii_window", False))

        if open_max:
            self._open_or_focus_max_dialog(session, auto_open_analyzer=open_analyzer)
        elif open_analyzer:
            self._open_or_focus_analyzer_dialog(session)
        if open_type_ii:
            self._open_or_focus_type_ii_dialog(session)

    def _reset_feature_state_for_new_data(self):
        self._clear_analysis_session_state(close_windows=True)
        self._reset_annotation_mode()
        self.clear_ruler_measurement(reset_readout=True)
        self._clear_light_curve_overlay(clear_frequency=True)
        self._set_light_curve_click_mode_checked(False)
        self._cancel_goes_overlay_request()
        self._clear_goes_overlay_payload()
        self._goes_overlay_active_request = None
        self._render_goes_overlay()
        self._rfi_preview_data = None
        self._rfi_preview_masked = []
        self._rfi_config = rfi_config_dict(
            enabled=True,
            kernel_time=3,
            kernel_freq=3,
            channel_z_threshold=6.0,
            percentile_clip=99.5,
            masked_channel_indices=[],
            applied=False,
        )
        if self._rfi_dialog is not None:
            try:
                self._rfi_dialog.set_masked_channels([])
            except Exception:
                pass

        self._annotations = []
        self._annotations_visible = True
        self._annotation_style_defaults = self._merge_annotation_style_defaults()
        self._active_preset_snapshot = None
        self._render_annotations()

    def _reset_runtime_state_for_loaded_data(self):
        self.noise_reduced_data = None
        self.noise_reduced_original = None
        self.noise_reduced_original_plot_type = "Background Subtracted"
        self.lasso_mask = None
        self.noise_vmin = None
        self.noise_vmax = None
        self._background_applied_method = None
        self.current_display_data = None
        self._current_plot_source_data = None
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._reset_feature_state_for_new_data()

    def _apply_loaded_dataset(
        self,
        *,
        data,
        freqs,
        time,
        filename: str,
        header0=None,
        source_path: str | None = None,
        ut_start_sec: float | None = None,
        combined_mode: str | None = None,
        combined_sources: list[str] | None = None,
        combined_options: dict | None = None,
        gap_row_mask=None,
        frequency_step_mhz: float | None = None,
        plot_title: str = "Raw",
        log_message: str | None = None,
    ):
        self._assign_dataset_arrays(
            data=data,
            freqs=freqs,
            time=time,
            filename=filename,
            header0=header0,
            source_path=source_path,
            ut_start_sec=ut_start_sec,
            combined_mode=combined_mode,
            combined_sources=combined_sources,
            combined_options=combined_options,
            gap_row_mask=gap_row_mask,
            frequency_step_mhz=frequency_step_mhz,
        )

        self._reset_runtime_state_for_loaded_data()
        self._reset_noise_controls_to_defaults()
        # The thresholds are display limits on whatever is shown, which starts
        # as the raw data — so the sliders have to reach its whole range.
        self._fit_noise_clip_bounds_to_data(self.raw_data)
        if self._image_source is not None:
            # A default preset has thresholds and colours for a receiver.
            self._show_picture_as_it_was()
        elif not self._apply_default_preset_for_loaded_data():
            self._prepare_artemis_display_defaults()
        plot_source = self.raw_data
        effective_plot_title = plot_title
        if self.noise_reduced_data is not None:
            plot_source = self.noise_reduced_data
            effective_plot_title = self.current_plot_type
        self.plot_data(plot_source, title=effective_plot_title)
        if self._selected_goes_overlay_channels():
            QTimer.singleShot(0, lambda: self._ensure_goes_overlay_for_current_data(force=True))
        self._update_geomagnetic_event()

        self._project_path = None
        self._mark_project_dirty()
        self._refresh_timeline_panel()
        if log_message:
            self._log_operation(str(log_message))
        self._announce_instrument_profile(
            background_subtracted=(effective_plot_title == "Background Subtracted")
        )

    def _assign_dataset_arrays(
        self,
        *,
        data,
        freqs,
        time,
        filename: str,
        header0=None,
        source_path: str | None = None,
        ut_start_sec: float | None = None,
        combined_mode: str | None = None,
        combined_sources: list[str] | None = None,
        combined_options: dict | None = None,
        gap_row_mask=None,
        frequency_step_mhz: float | None = None,
    ) -> None:
        """Point the window at a new dataset without touching feature state.

        Shared by the full load path and by in-place timeline extension so the
        two can never disagree about what describes "the current dataset".
        """
        self.raw_data = data
        self.freqs = freqs
        self.time = time
        self.filename = str(filename or "")

        self._fits_header0 = header0.copy() if header0 is not None else None
        self._fits_source_path = source_path

        # ARTEMIS-IV files are read through the same loader as CALLISTO, but the
        # receiver behind them has its own intensity scale and unit name.
        self._refresh_instrument_profile(freqs=freqs)

        self._is_combined = bool(combined_mode)
        self._combined_mode = combined_mode
        self._combined_sources = list(combined_sources or [])
        self._combined_options = dict(combined_options or {})
        self._gap_row_mask = None if gap_row_mask is None else np.asarray(gap_row_mask, dtype=bool).ravel()
        self._frequency_step_mhz = None if frequency_step_mhz is None else float(frequency_step_mhz)
        self._update_frequency_axis_state()

        if ut_start_sec is None and header0 is not None:
            ut_start_sec = extract_ut_start_sec(header0)
        self.ut_start_sec = ut_start_sec

    def _time_shift_for_new_axis(self, new_time, *, align: str) -> float:
        """How far the retained samples move on the relative time axis.

        Appending (or trimming the end) leaves the existing samples where they
        were.  Prepending (or trimming the start) re-bases the axis at the new
        first observation, so everything the user already marked moves by the
        difference between the two axes at the point where they overlap.
        """
        old_time = getattr(self, "time", None)
        if align != "end" or old_time is None or new_time is None:
            return 0.0
        old_len = int(np.asarray(old_time).size)
        new_len = int(np.asarray(new_time).size)
        overlap = min(old_len, new_len)
        if overlap <= 0:
            return 0.0
        return float(np.asarray(new_time)[new_len - overlap]) - float(
            np.asarray(old_time)[old_len - overlap]
        )

    def _apply_extended_dataset(self, combined, *, align: str = "start") -> None:
        """Swap in a re-combined dataset, keeping the user's work in place.

        Unlike :meth:`_apply_loaded_dataset` this preserves annotations, the
        ruler measurement and drift picks.  Adding an earlier observation moves
        every existing sample later on the relative time axis, so those
        coordinates are shifted by the same amount to stay on their features.
        """
        shift = self._time_shift_for_new_axis(combined.get("time", None), align=align)

        self._assign_dataset_arrays(
            data=combined["data"],
            freqs=combined["freqs"],
            time=combined["time"],
            filename=combined.get("filename", self.filename),
            header0=combined.get("header0", None),
            source_path=combined.get("source_path", None),
            ut_start_sec=combined.get("ut_start_sec", None),
            combined_mode=combined.get("combine_type", None),
            combined_sources=combined.get("sources", []),
            combined_options=combined_combine_options(combined),
            gap_row_mask=combined.get("gap_row_mask", None),
            frequency_step_mhz=combined.get("frequency_step_mhz", None),
        )

        if shift:
            self._shift_feature_time_coordinates(shift)

        # The array shape changed, so anything derived from it must be redone.
        self.current_display_data = None
        self._current_plot_source_data = None
        self.lasso_mask = None
        self._rfi_preview_data = None

        plot_source, title = self._reapply_processing_chain()

        # Rescale to the whole dataset.  Holding the previous window steady
        # left the observation the user had just asked for off the right-hand
        # edge, so the spectrum looked unchanged until they reset the view.
        self.plot_data(plot_source, title=title)
        self._render_annotations()
        self._mark_project_dirty()
        self._refresh_timeline_panel()
        self._sync_toolbar_enabled_states()
        self._update_geomagnetic_event()

    def _reapply_processing_chain(self):
        """Rebuild the displayed product for the current ``raw_data``.

        An extended dataset is the same observation with the same processing
        applied, just longer — so the background subtraction and RFI cleaning
        the user had active are re-derived over the new array instead of
        silently dropping the view back to Raw.  The thresholds are display
        limits and carry over unchanged.  Returns ``(data, title)``.

        The view the user was on decides how far the chain is rebuilt: someone
        looking at Raw stays on Raw rather than being flipped into the
        background-subtracted product.
        """
        wanted = self._normalize_plot_type(getattr(self, "current_plot_type", "Raw"))

        self.noise_reduced_data = None
        self.noise_reduced_original = None
        self.noise_reduced_original_plot_type = "Background Subtracted"

        rfi = dict(getattr(self, "_rfi_config", {}) or {})
        method = getattr(self, "_background_applied_method", None)
        self._background_applied_method = None

        data = self.raw_data
        title = "Raw"
        if wanted != "Raw" and method is not None and self._set_background_product(method):
            data = self.noise_reduced_data
            title = "Background Subtracted"
            self._fit_noise_clip_bounds_to_data(data)
        else:
            self._fit_noise_clip_bounds_to_data(self.raw_data)

        if wanted == "RFI Cleaned" and rfi.get("applied", False) and data is not None:
            try:
                result = clean_rfi(
                    data,
                    kernel_time=int(rfi.get("kernel_time", 3)),
                    kernel_freq=int(rfi.get("kernel_freq", 3)),
                    channel_z_threshold=float(rfi.get("channel_z_threshold", 6.0)),
                    percentile_clip=float(rfi.get("percentile_clip", 99.5)),
                    enabled=bool(rfi.get("enabled", True)),
                )
            except Exception:
                result = None
            if result is not None:
                # Keep the pre-RFI product so "Reset to Raw" and the undo of an
                # RFI apply still have something to fall back to.
                self.noise_reduced_original = np.asarray(data, dtype=np.float32).copy()
                self.noise_reduced_original_plot_type = title
                self.noise_reduced_data = np.asarray(result.data, dtype=np.float32).copy()
                self._rfi_preview_masked = list(result.masked_channel_indices)
                self._rfi_config["masked_channel_indices"] = list(result.masked_channel_indices)
                self.noise_vmin, self.noise_vmax = finite_data_limits(self.noise_reduced_data)
                data = self.noise_reduced_data
                title = "RFI Cleaned"

        self.current_plot_type = title
        return data, title

    def _shift_feature_time_coordinates(self, shift: float) -> None:
        """Move every time-based user marking by ``shift`` seconds."""
        shift = float(shift)

        shifted_annotations = []
        for ann in list(getattr(self, "_annotations", []) or []):
            item = dict(ann or {})
            points = item.get("points") or []
            item["points"] = [[float(p[0]) + shift, float(p[1])] for p in points if len(p) >= 2]
            shifted_annotations.append(item)
        self._annotations = normalize_annotations(shifted_annotations)

        result = getattr(self, "_measurement_result", None)
        if result is not None:
            try:
                self._measurement_result = calculate_two_point_measurement(
                    (result.point1.time_s + shift, result.point1.frequency_mhz),
                    (result.point2.time_s + shift, result.point2.frequency_mhz),
                )
            except Exception:
                self._measurement_result = None

        capture = list(getattr(self, "_measurement_capture_points", []) or [])
        if capture:
            self._measurement_capture_points = [
                (float(p[0]) + shift, float(p[1])) for p in capture if len(p) >= 2
            ]

        drift = list(getattr(self, "drift_points", []) or [])
        if drift:
            self.drift_points = [
                (float(p[0]) + shift, float(p[1])) for p in drift if len(p) >= 2
            ]

    # ---- undo integration for dataset-level edits
    def _capture_dataset_state(self) -> dict:
        """A normal undo state plus everything a timeline edit changes."""
        state = self._capture_state()
        state.update(
            {
                "is_combined": bool(getattr(self, "_is_combined", False)),
                "combined_mode": getattr(self, "_combined_mode", None),
                "combined_sources": list(getattr(self, "_combined_sources", []) or []),
                "combined_options": dict(getattr(self, "_combined_options", {}) or {}),
                "fits_header0": (
                    None if getattr(self, "_fits_header0", None) is None
                    else self._fits_header0.copy()
                ),
                "fits_source_path": getattr(self, "_fits_source_path", None),
                "ut_start_sec": getattr(self, "ut_start_sec", None),
                "annotations": normalize_annotations(getattr(self, "_annotations", [])),
                "measurement_result": getattr(self, "_measurement_result", None),
                "drift_points": list(getattr(self, "drift_points", []) or []),
            }
        )
        return state

    def _push_undo_entry(self, state) -> None:
        if state is None:
            return
        self._undo_stack.append(state)
        self._redo_stack.clear()
        self._trim_history()
        self._sync_toolbar_enabled_states()

    def load_file(self):
        if not self._maybe_prompt_save_dirty():
            return
        initial_dir = os.path.dirname(self.filename) if self.filename else ""
        dialog = QFileDialog(self)
        dialog.setFileMode(QFileDialog.ExistingFiles)
        dialog.setNameFilter("FITS files (*.fit *.fits *.fit.gz *.fits.gz *.FIT *.FITS *.FIT.gz *.FITS.gz)")
        dialog.setOption(QFileDialog.DontUseNativeDialog, True)

        if dialog.exec():
            file_paths = dialog.selectedFiles()
        else:
            return

        if not file_paths:
            return

        self.open_fits_paths(file_paths)

    def open_fits_paths(self, file_paths) -> bool:
        """Open FITS files as File > Open does: one is loaded, several are combined.

        Used by the Open dialog, by drops and by the recent-files menu, which
        ask about unsaved changes themselves first.
        """
        file_paths = [str(path) for path in list(file_paths or []) if str(path or "").strip()]
        if not file_paths:
            return False

        if len(file_paths) == 1:
            file_path = file_paths[0]
            res = load_callisto_fits(file_path, memmap=False)
            # The gaps between the bands of an image are empty rows in its file.
            empty = invalid_row_mask(res.data) if describe_image_source(res.header0) is not None else None
            self._apply_loaded_dataset(
                gap_row_mask=empty if empty is not None and np.any(empty) else None,
                data=res.data,
                freqs=res.freqs,
                time=res.time,
                filename=os.path.basename(file_path),
                header0=res.header0,
                source_path=file_path,
                ut_start_sec=extract_ut_start_sec(res.header0),
                combined_mode=None,
                combined_sources=[],
                plot_title="Raw",
                log_message=f"Loaded FITS file: {os.path.basename(file_path)}",
            )
            self._remember_recent_fits(file_paths)
            return True

        from src.backend.radio.burst_processor import combine_compatible, inspect_combination

        try:
            inspection = inspect_combination(file_paths)
            if not inspection.get("valid", False):
                error_msg = inspection.get("error") or tr("The selected FITS files cannot be combined.")
                QMessageBox.warning(
                    self,
                    tr("Invalid Combination Selection"),
                    tr("{error_msg}\n\nValid selections are consecutive time segments, distinct frequency bands at "
                       "one timestamp, or a complete consecutive timestamp × focus-code grid.").format(error_msg=error_msg),
                )
                return False

            combine_type = inspection.get("combine_type")
            options = {}
            if combine_type in {"frequency", "time_frequency"}:
                options = self._choose_frequency_combine_options(
                    file_paths,
                    relation=inspection.get("frequency_relation"),
                )
                if options is None:
                    return False
            combined = combine_compatible(file_paths, **options)

            self.load_combined_into_main(combined)
            self.statusBar().showMessage(tr("Loaded {count} files (combined)").format(count=len(file_paths)), 5000)
            self._log_operation(f"Loaded combined FITS set ({len(file_paths)} files).")
        except Exception as e:
            QMessageBox.critical(self, tr("Combine Error"), tr("An error occurred while combining files:\n{error}").format(error=e))
            return False
        self._remember_recent_fits(file_paths)
        return True

    def _choose_frequency_combine_options(self, file_paths, relation=None):
        try:
            return FrequencyCombineOptionsDialog.choose(self, file_paths, relation=relation)
        except Exception as exc:
            QMessageBox.critical(
                self,
                tr("Frequency Combine Options"),
                tr("Could not inspect frequency ranges before combining:\n{error}").format(error=exc),
            )
            return None

    def _noise_clip_bounds(self) -> tuple[float, float]:
        try:
            low = float(getattr(self, "noise_clip_min", self.NOISE_CLIP_MIN))
            high = float(getattr(self, "noise_clip_max", self.NOISE_CLIP_MAX))
        except Exception:
            return float(self.NOISE_CLIP_MIN), float(self.NOISE_CLIP_MAX)
        if not np.isfinite(low) or not np.isfinite(high) or high <= low:
            return float(self.NOISE_CLIP_MIN), float(self.NOISE_CLIP_MAX)
        return low, high

    def _reset_noise_clip_bounds(self) -> None:
        self.noise_clip_min = float(self.NOISE_CLIP_MIN)
        self.noise_clip_max = float(self.NOISE_CLIP_MAX)

    def _expand_noise_clip_bounds_for_values(self, *values) -> None:
        finite_values = []
        for value in values:
            if value is None:
                continue
            try:
                val = float(value)
            except Exception:
                continue
            if np.isfinite(val):
                finite_values.append(val)
        if not finite_values:
            return

        cur_min, cur_max = self._noise_clip_bounds()
        cur_abs = max(abs(cur_min), abs(cur_max), 1.0)
        required_abs = max(abs(v) for v in finite_values)
        if required_abs <= cur_abs:
            return
        max_abs = max(required_abs * 1.05, cur_abs)
        self.noise_clip_min = -float(max_abs)
        self.noise_clip_max = float(max_abs)

    def _clamp_noise_threshold(self, value) -> float:
        try:
            out = float(value)
        except Exception:
            out = 0.0
        clip_min, clip_max = self._noise_clip_bounds()
        return float(max(clip_min, min(clip_max, out)))

    def _normalize_noise_clip_scale(self, scale) -> str:
        return (
            self.NOISE_CLIP_SCALE_SIGNED_LOG
            if str(scale or "").strip().lower() == self.NOISE_CLIP_SCALE_SIGNED_LOG
            else self.NOISE_CLIP_SCALE_LINEAR
        )

    def _noise_clip_scale_is_log(self, scale: str | None = None) -> bool:
        return self._normalize_noise_clip_scale(scale if scale is not None else self.noise_clip_scale) == self.NOISE_CLIP_SCALE_SIGNED_LOG

    def _noise_threshold_to_slider(self, value, scale: str | None = None) -> int:
        val = self._clamp_noise_threshold(value)
        clip_min, clip_max = self._noise_clip_bounds()
        if self._noise_clip_scale_is_log(scale):
            max_abs = max(abs(clip_min), abs(clip_max))
            if abs(val) <= 1e-12:
                u = 0.0
            else:
                denom = math.log10(1.0 + float(max_abs))
                u = math.copysign(math.log10(1.0 + abs(val)) / denom, val) if denom > 0.0 else 0.0
            pos = self.NOISE_SLIDER_MID + int(round(u * self.NOISE_SLIDER_MID))
            return int(max(self.NOISE_SLIDER_MIN, min(self.NOISE_SLIDER_MAX, pos)))

        fraction = (val - clip_min) / (clip_max - clip_min)
        pos = self.NOISE_SLIDER_MIN + int(round(fraction * (self.NOISE_SLIDER_MAX - self.NOISE_SLIDER_MIN)))
        return int(max(self.NOISE_SLIDER_MIN, min(self.NOISE_SLIDER_MAX, pos)))

    def _noise_slider_to_threshold(self, slider_value, scale: str | None = None) -> float:
        try:
            raw = int(slider_value)
        except Exception:
            raw = self.NOISE_SLIDER_MID
        raw = int(max(self.NOISE_SLIDER_MIN, min(self.NOISE_SLIDER_MAX, raw)))

        clip_min, clip_max = self._noise_clip_bounds()

        if self._noise_clip_scale_is_log(scale):
            u = (raw - self.NOISE_SLIDER_MID) / float(self.NOISE_SLIDER_MID)
            u = max(-1.0, min(1.0, float(u)))
            max_abs = max(abs(clip_min), abs(clip_max))
            magnitude = (10.0 ** (abs(u) * math.log10(1.0 + float(max_abs)))) - 1.0
            return self._clamp_noise_threshold(math.copysign(magnitude, u))

        fraction = (raw - self.NOISE_SLIDER_MIN) / float(self.NOISE_SLIDER_MAX - self.NOISE_SLIDER_MIN)
        value = clip_min + (fraction * (clip_max - clip_min))
        return self._clamp_noise_threshold(value)

    def _legacy_noise_threshold_value(self, value) -> int:
        return int(round(self._clamp_noise_threshold(value)))

    def _noise_clip_thresholds_active(self) -> bool:
        return abs(float(self.noise_clip_low)) > 1e-9 or abs(float(self.noise_clip_high)) > 1e-9

    def _reset_noise_controls_to_defaults(self) -> None:
        self._reset_noise_clip_bounds()
        self._set_noise_clip_state(0.0, 0.0, scale=self.NOISE_CLIP_SCALE_LINEAR, sync_widgets=True)

    def _prepare_artemis_display_defaults(self) -> bool:
        """Give a freshly loaded ARTEMIS file a display it can be read in.

        Two things make the CALLISTO defaults unusable here. The clipping
        sliders span +/-100, which suits digits but not counts that reach into
        the thousands; and the raw plot is dominated by the receiver's own gain
        profile rather than by the Sun, because ARTEMIS channels differ in gain
        by more than an order of magnitude. Every published ARTEMIS dynamic
        spectrum is background subtracted for that reason, so that is the view a
        file opens in. **Edit -> Reset to Raw** still shows the stored counts.

        Returns whether the file was opened background subtracted.
        """
        if getattr(self, "_artemis_profile", None) is None:
            return False

        if not self._set_background_product(self.background_method):
            return False
        base = self.noise_reduced_data

        # Let the sliders reach the receiver's real extremes, not CALLISTO's.
        self._expand_noise_clip_bounds_for_values(*finite_data_limits(base))

        low, high = suggested_display_range(
            base,
            low_percentile=self.RAW_FITS_VMIN_PERCENTILE,
            high_percentile=self.RAW_FITS_VMAX_PERCENTILE,
        )
        if low is None or high is None:
            return False

        self._set_noise_clip_state(low, high, scale=self.noise_clip_scale, sync_widgets=True)
        return True

    def _set_noise_scale_checkbox(self, scale: str | None = None) -> None:
        act = getattr(self, "noise_log_scale_chk", None)
        if act is None:
            return
        blocked = act.blockSignals(True)
        act.setChecked(self._noise_clip_scale_is_log(scale))
        act.blockSignals(blocked)

    def _sync_noise_sliders_from_thresholds(self) -> None:
        if getattr(self, "lower_slider", None) is None or getattr(self, "upper_slider", None) is None:
            return
        self._noise_slider_sync_guard = True
        try:
            self.lower_slider.blockSignals(True)
            self.upper_slider.blockSignals(True)
            self.lower_slider.setValue(self._noise_threshold_to_slider(self.noise_clip_low))
            self.upper_slider.setValue(self._noise_threshold_to_slider(self.noise_clip_high))
        finally:
            self.lower_slider.blockSignals(False)
            self.upper_slider.blockSignals(False)
            self._noise_slider_sync_guard = False

    def _set_noise_clip_state(
        self,
        low=None,
        high=None,
        *,
        scale: str | None = None,
        sync_widgets: bool = True,
    ) -> None:
        self._expand_noise_clip_bounds_for_values(low, high)
        low_val = self.noise_clip_low if low is None else self._clamp_noise_threshold(low)
        high_val = self.noise_clip_high if high is None else self._clamp_noise_threshold(high)
        if low_val > high_val:
            low_val, high_val = high_val, low_val
        self.noise_clip_low = float(low_val)
        self.noise_clip_high = float(high_val)
        if scale is not None:
            self.noise_clip_scale = self._normalize_noise_clip_scale(scale)
        else:
            self.noise_clip_scale = self._normalize_noise_clip_scale(self.noise_clip_scale)
        if sync_widgets:
            self._set_noise_scale_checkbox(self.noise_clip_scale)
            self._sync_noise_sliders_from_thresholds()
        self._update_noise_clip_value_labels()

    def _noise_thresholds_from_mapping(self, mapping, *, default_low=0.0, default_high=0.0, default_scale=None) -> tuple[float, float, str]:
        source = dict(mapping or {})
        low = source.get("noise_clip_low", source.get("lower_slider", default_low))
        high = source.get("noise_clip_high", source.get("upper_slider", default_high))
        scale = source.get("noise_clip_scale", default_scale if default_scale is not None else self.noise_clip_scale)
        self._expand_noise_clip_bounds_for_values(low, high)
        low_val = self._clamp_noise_threshold(low)
        high_val = self._clamp_noise_threshold(high)
        if low_val > high_val:
            low_val, high_val = high_val, low_val
        return float(low_val), float(high_val), self._normalize_noise_clip_scale(scale)

    def _raw_fits_percentile_thresholds(self, data=None) -> tuple[float, float] | tuple[None, None]:
        # The thresholds are display limits on the data being shown, so take
        # the percentiles there — raw-data percentiles would saturate a
        # background-subtracted plot.
        source = self._current_product_data() if data is None else data
        if source is None:
            return None, None
        return percentile_data_limits(
            source,
            self.RAW_FITS_VMIN_PERCENTILE,
            self.RAW_FITS_VMAX_PERCENTILE,
        )

    def _apply_raw_fits_percentile_preset(
        self,
        *,
        data=None,
        announce: bool = False,
        push_undo: bool = False,
        mark_dirty: bool = False,
        replot: bool = False,
        reset_bounds: bool = False,
    ) -> bool:
        low, high = self._raw_fits_percentile_thresholds(data)
        if low is None or high is None:
            if announce:
                QMessageBox.warning(
                    self,
                    tr("Raw FITS Percentile Preset"),
                    tr("The loaded raw FITS data do not contain finite intensity values."),
                )
            return False

        if push_undo and self.raw_data is not None:
            self._push_undo_state()

        if reset_bounds:
            self._reset_noise_clip_bounds()
        self._set_noise_clip_state(low, high, scale=self.noise_clip_scale, sync_widgets=True)
        if reset_bounds and self.raw_data is not None:
            self._fit_noise_clip_bounds_to_data(self._current_product_data())
        try:
            self._active_preset_snapshot = build_preset(self.RAW_FITS_PRESET_NAME, self._preset_settings_payload())
        except Exception:
            self._active_preset_snapshot = None

        if replot and self.raw_data is not None:
            plot_data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(plot_data, title=self.current_plot_type, keep_view=True)

        if mark_dirty:
            self._mark_project_dirty()
        if announce:
            self.statusBar().showMessage(
                (
                    tr("Applied {preset}: {low:.2f} to {high:.2f} {unit}.").format(preset=self.RAW_FITS_PRESET_NAME, low=low, high=high, unit=self._intensity_linear_unit_text())
                ),
                4000,
            )
        return True

    def apply_raw_fits_percentile_preset(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Raw FITS Percentile Preset"), tr("Load a FITS file first."))
            return
        self._apply_raw_fits_percentile_preset(
            announce=True,
            push_undo=True,
            mark_dirty=True,
            replot=True,
            reset_bounds=True,
        )

    def _noise_clip_display_values(self) -> tuple[float, float, str]:
        low = float(self.noise_clip_low)
        high = float(self.noise_clip_high)
        if self._background_product_is_db():
            return low, high, "dB"
        if not self.use_db or not self._db_available():
            return low, high, self._intensity_linear_unit()
        cold_digits, _ = self._db_hot_cold_digits()
        scale = self._intensity_db_scale()
        return (low - cold_digits) * scale, (high - cold_digits) * scale, "dB"

    def _format_noise_clip_value(self, value: float, unit_label: str) -> str:
        return f"{float(value):.2f} {unit_label}"

    def _format_noise_clip_threshold_digits(self, value: float) -> str:
        return f"{float(value):.2f} {self._intensity_linear_unit()}"

    def _update_noise_clip_value_labels(self) -> None:
        low_label = getattr(self, "lower_value_label", None)
        high_label = getattr(self, "upper_value_label", None)
        low_sub_label = getattr(self, "lower_value_sub_label", None)
        high_sub_label = getattr(self, "upper_value_sub_label", None)
        if low_label is None or high_label is None:
            return
        low_disp, high_disp, unit_label = self._noise_clip_display_values()
        if unit_label == "dB" and self._display_converts_to_db():
            low_label.setText(self._format_noise_clip_threshold_digits(self.noise_clip_low))
            high_label.setText(self._format_noise_clip_threshold_digits(self.noise_clip_high))
            if low_sub_label is not None:
                low_sub_label.setText(self._format_noise_clip_value(low_disp, unit_label))
                low_sub_label.setVisible(True)
            if high_sub_label is not None:
                high_sub_label.setText(self._format_noise_clip_value(high_disp, unit_label))
                high_sub_label.setVisible(True)
            tooltip = tr(
                "Primary readout shows the color-scale limit in {unit}; "
                "secondary line shows the display value in dB ({reference})"
            ).format(unit=self._intensity_linear_unit_text(), reference=self._intensity_db_reference_text())
            low_label.setToolTip(tooltip)
            high_label.setToolTip(tooltip)
            if low_sub_label is not None:
                low_sub_label.setToolTip(tooltip)
            if high_sub_label is not None:
                high_sub_label.setToolTip(tooltip)
            return
        low_label.setText(self._format_noise_clip_value(low_disp, unit_label))
        high_label.setText(self._format_noise_clip_value(high_disp, unit_label))
        if low_sub_label is not None:
            low_sub_label.clear()
            low_sub_label.setToolTip("")
            low_sub_label.setVisible(False)
        if high_sub_label is not None:
            high_sub_label.clear()
            high_sub_label.setToolTip("")
            high_sub_label.setVisible(False)
        if self._background_product_is_db():
            tooltip = tr("Color-scale limit in dB above the per-channel median background")
        else:
            tooltip = tr("Color-scale limit in {unit}").format(unit=self._intensity_linear_unit_text())
        low_label.setToolTip(tooltip)
        high_label.setToolTip(tooltip)

    def _on_noise_slider_value_changed(self, _value: int) -> None:
        if self._noise_slider_sync_guard:
            return

        low = self._noise_slider_to_threshold(self.lower_slider.value())
        high = self._noise_slider_to_threshold(self.upper_slider.value())
        sender = self.sender()
        if low > high:
            if sender is self.lower_slider:
                low = high
            else:
                high = low
        self._set_noise_clip_state(low, high, scale=self.noise_clip_scale, sync_widgets=True)
        if self.raw_data is not None:
            self.schedule_noise_update()

    def _on_noise_scale_mode_toggled(self, checked: bool) -> None:
        scale = self.NOISE_CLIP_SCALE_SIGNED_LOG if checked else self.NOISE_CLIP_SCALE_LINEAR
        if self._normalize_noise_clip_scale(scale) == self.noise_clip_scale:
            self._update_noise_clip_value_labels()
            return
        self._set_noise_clip_state(self.noise_clip_low, self.noise_clip_high, scale=scale, sync_widgets=True)
        if self.raw_data is not None:
            self._mark_project_dirty()

    def _db_hot_cold_digits(self) -> tuple[float, float]:
        # For Y-factor style conversion use Icold=vmin and Ihot=vmax from clipping thresholds.
        cold = float(self.noise_clip_low)
        hot = float(self.noise_clip_high)
        if cold > hot:
            cold, hot = hot, cold
        return cold, hot

    # =========================
    # Intensity units: one scale per instrument
    # =========================
    def _intensity_linear_unit(self) -> str:
        """Name of the uncalibrated intensity unit for the loaded instrument.

        CALLISTO reports ADC digits; ARTEMIS-IV's ARTLOOK files declare
        ``BUNIT = COUNTS`` and are read straight off a 12-bit converter.
        """
        image = getattr(self, "_image_source", None)
        if image is not None:
            return image.unit
        return "Counts" if getattr(self, "_artemis_profile", None) is not None else "Digits"

    def _intensity_linear_unit_text(self) -> str:
        """The same unit in the language of the windows; graphs keep the English name."""
        image = getattr(self, "_image_source", None)
        if image is not None:
            return tr("Relative") if image.unit == RELATIVE_UNIT else image.unit
        return tr("Counts") if getattr(self, "_artemis_profile", None) is not None else tr("Digits")

    def _intensity_unit_label(self) -> str:
        """Unit shown on the colorbar and passed to the analysis dialogs."""
        return "dB" if self._display_is_db() else self._intensity_linear_unit()

    def _db_available(self) -> bool:
        """dB belongs to a receiver; an image has none behind it."""
        return getattr(self, "_image_source", None) is None

    def _display_is_db(self) -> bool:
        return (bool(self.use_db) and self._db_available()) or self._background_product_is_db()

    def _intensity_db_scale(self) -> float:
        """dB per raw intensity unit, for the receiver that wrote the file.

        The CALLISTO default describes a 2500 mV span over 256 digits against a
        25.4 mV/dB log detector. ARTEMIS-IV's ASG is a different chain — a 70 dB
        log detector digitised by a 12-bit ADC — so it gets its own scale rather
        than being off by a factor of six.
        """
        profile = getattr(self, "_artemis_profile", None)
        if profile is not None:
            return float(profile.calibration.db_per_count)
        return float(self.DB_SCALE)

    def _intensity_db_reference_text(self) -> str:
        """What the dB readout is measured *from*, in one phrase."""
        if getattr(self, "_artemis_profile", None) is not None:
            return tr("dB above the clipping threshold, per-channel background removed")
        return tr("Y-factor against the lower clipping threshold")

    def _refresh_instrument_profile(self, *, freqs=None) -> None:
        """Re-derive the loaded file's instrument from the retained header.

        Called from every path that sets ``_fits_header0`` — a fresh load, an
        undo, a reopened project — so the unit labels and the dB scale can never
        drift away from the data they describe.
        """
        header = getattr(self, "_fits_header0", None)
        axis = getattr(self, "freqs", None) if freqs is None else freqs
        try:
            self._artemis_profile = None if header is None else describe_artemis(header, freqs=axis)
        except Exception:
            self._artemis_profile = None
        self._image_source = describe_image_source(header)
        self._image_picks_cache = None
        title = f"{APP_NAME} {APP_VERSION}"
        if self._image_source is not None:
            title += " — " + tr("read from the image {name}").format(name=self._image_source.file_name)
            # Neither the switch nor a method chosen for an earlier file may give this one dB.
            self.use_db = False
            self._set_background_method_state(self.background_method)
        self._offer_picture_colours()
        self.setWindowTitle(title)
        self._sync_intensity_unit_labels()

    def _offer_picture_colours(self) -> None:
        """List the picture's own colours as a colormap while a file from an image is open."""
        colours = self._image_source.colours if self._image_source is not None else ()
        blocked = self.cmap_combo.blockSignals(True)
        try:
            index = self.cmap_combo.findText(IMAGE_CMAP)
            if colours:
                # By name, so that every window and report that looks it up finds it.
                if IMAGE_CMAP in colormaps:
                    colormaps.unregister(IMAGE_CMAP)
                colormaps.register(image_colormap(colours), name=IMAGE_CMAP)
                if index < 0:
                    self.cmap_combo.insertItem(0, IMAGE_CMAP)
            elif index >= 0:
                self.cmap_combo.removeItem(index)
            self.current_cmap_name = self._usable_cmap_name(self.current_cmap_name)
            self.cmap_combo.setCurrentText(self.current_cmap_name)
        finally:
            self.cmap_combo.blockSignals(blocked)

    def _usable_cmap_name(self, name) -> str:
        """A preset or view file may ask for the colours of a picture that is not open."""
        name = str(name or "Custom")
        if name == IMAGE_CMAP and self.cmap_combo.findText(IMAGE_CMAP) < 0:
            return self._cmap_before_image
        return name

    def _show_picture_as_it_was(self) -> None:
        """Start a file from an image with the colours of the picture."""
        if self.cmap_combo.findText(IMAGE_CMAP) < 0:
            return
        if self.current_cmap_name != IMAGE_CMAP:
            self._cmap_before_image = self.current_cmap_name
        self.current_cmap_name = IMAGE_CMAP
        blocked = self.cmap_combo.blockSignals(True)
        try:
            self.cmap_combo.setCurrentText(IMAGE_CMAP)
        finally:
            self.cmap_combo.blockSignals(blocked)

    def _display_levels(self) -> tuple[float, float] | None:
        """Limits of the colour scale: the thresholds, or the range of the picture the data came from.

        None means "fit the data".
        """
        levels = self._threshold_display_levels()
        source = getattr(self, "_image_source", None)
        if levels is None and source is not None and self.noise_reduced_data is None:
            levels = source.value_range
        return levels

    def _image_picks(self) -> ImagePicks | None:
        """For the analysis windows: where the image is clipped. None for receiver data."""
        source = getattr(self, "_image_source", None)
        if source is None or self.raw_data is None or self.freqs is None or self.time is None:
            return None
        if self._image_picks_cache is None:
            self._image_picks_cache = ImagePicks(source, self.raw_data, self.freqs, self.time)
        return self._image_picks_cache

    def _announce_instrument_profile(self, *, background_subtracted: bool = False) -> None:
        """Name the instrument and its intensity scale when the file is not CALLISTO.

        Silent for CALLISTO, which is the assumed case everywhere else in the
        window and needs no announcement.
        """
        image = getattr(self, "_image_source", None)
        if image is not None:
            self.statusBar().showMessage(
                tr("Read from an image: intensity unit {unit}, {seconds} s per column.").format(
                    unit=self._intensity_linear_unit_text(), seconds=f"{image.seconds_per_column:.3g}"
                ),
                8000,
            )
            self._log_operation(image.summary())
            for label, text in image.details():
                self._log_operation(f"{label}: {text}")
            return

        header = getattr(self, "_fits_header0", None)
        if header is not None and header.get(LEARMONTH_CORRECTED_KEY):
            self.statusBar().showMessage(tr("Learmonth frequencies corrected. The file itself is unchanged."), 8000)
            self._log_operation("Learmonth frequencies corrected on opening: the file gave both bands one even scale.")

        profile = getattr(self, "_artemis_profile", None)
        if profile is None:
            return

        summary = profile.summary()
        message = (
            tr("{instrument} — opened background subtracted").format(instrument=summary)
            if background_subtracted
            else summary
        )
        try:
            self.statusBar().showMessage(message, 8000)
        except Exception:
            pass

        cal = profile.calibration
        self._log_operation(f"Instrument: {summary}")
        self._log_operation(
            f"Intensity scale: {cal.counts_per_db:.3f} counts/dB "
            f"({cal.adc_full_scale_counts:g}-count ADC full scale over {cal.dynamic_range_db:g} dB), "
            "referenced to the per-channel background — ARTEMIS-IV is not flux calibrated."
        )
        for note in profile.notes:
            self._log_operation(f"Header note: {note}")

    def _sync_intensity_unit_labels(self) -> None:
        """Relabel the Units section for the loaded instrument."""
        radio = getattr(self, "units_digits_radio", None)
        if radio is None:
            return
        radio.setText(self._intensity_linear_unit_text())
        profile = getattr(self, "_artemis_profile", None)
        if not self._db_available():
            if self._image_source.calibrated:
                # The bar's own unit is often dB, which is not the dB of the switch.
                radio.setText(tr("{unit} (image)").format(unit=self._image_source.unit))
            radio.setToolTip(tr("Intensity read from the colours of an image"))
            db_tip = tr("dB is off because this file was read from an image. The conversion belongs to a receiver.")
        elif profile is None:
            radio.setToolTip(tr("Raw CALLISTO ADC digits, as stored in the file"))
            db_tip = tr("Y-factor conversion of digits to dB against the lower clipping threshold")
        else:
            cal = profile.calibration
            radio.setToolTip(
                tr("Raw ADC counts from {instrument_label} (12-bit converter, as stored in the file)").format(instrument_label=profile.instrument_label)
            )
            db_tip = (
                tr("{counts_per_db:.2f} counts/dB — {adc_full_scale_counts:g}-count ADC full scale over the "
                   "receiver's {dynamic_range_db:g} dB dynamic range. Relative to the per-channel background; "
                   "ARTEMIS-IV is not flux calibrated.").format(counts_per_db=cal.counts_per_db, adc_full_scale_counts=cal.adc_full_scale_counts, dynamic_range_db=cal.dynamic_range_db)
            )
        db_radio = getattr(self, "units_db_radio", None)
        if db_radio is not None:
            db_radio.setToolTip(db_tip)
        combo = getattr(self, "background_method_combo", None)
        if combo is not None:
            entry = combo.model().item(combo.findData(BACKGROUND_METHOD_PLOTUTIL))
            if entry is not None:
                entry.setEnabled(self._db_available())
        self._update_noise_clip_value_labels()

    def _reset_sidebar_controls_to_defaults(self) -> None:
        self._reset_noise_controls_to_defaults()
        self._set_background_method_state(self.DEFAULT_BACKGROUND_METHOD)
        self.set_units_mode(False)
        self.set_axis_to_seconds()

        self.current_cmap_name = self._cmap_before_image = "Custom"
        try:
            self.cmap_combo.blockSignals(True)
            self.cmap_combo.setCurrentText("Custom")
        finally:
            self.cmap_combo.blockSignals(False)

        self.graph_title_override = ""
        self.graph_font_family = ""
        self.tick_font_px = 11
        self.axis_label_font_px = 12
        self.title_font_px = 14
        self.title_bold = False
        self.title_italic = False
        self.axis_bold = False
        self.axis_italic = False
        self.ticks_bold = False
        self.ticks_italic = False
        self.remove_titles = False
        self._hw_default_font_sizes_active = True

        try:
            self.remove_titles_chk.blockSignals(True)
            self.title_bold_chk.blockSignals(True)
            self.title_italic_chk.blockSignals(True)
            self.axis_bold_chk.blockSignals(True)
            self.axis_italic_chk.blockSignals(True)
            self.ticks_bold_chk.blockSignals(True)
            self.ticks_italic_chk.blockSignals(True)
            self.title_edit.blockSignals(True)
            self.font_combo.blockSignals(True)
            self.tick_font_spin.blockSignals(True)
            self.axis_font_spin.blockSignals(True)
            self.title_font_spin.blockSignals(True)

            self.remove_titles_chk.setChecked(False)
            self.title_bold_chk.setChecked(False)
            self.title_italic_chk.setChecked(False)
            self.axis_bold_chk.setChecked(False)
            self.axis_italic_chk.setChecked(False)
            self.ticks_bold_chk.setChecked(False)
            self.ticks_italic_chk.setChecked(False)
            self.title_edit.setText("")
            self.font_combo.setCurrentText("Default")
            self.tick_font_spin.setValue(11)
            self.axis_font_spin.setValue(12)
            self.title_font_spin.setValue(14)
        finally:
            self.remove_titles_chk.blockSignals(False)
            self.title_bold_chk.blockSignals(False)
            self.title_italic_chk.blockSignals(False)
            self.axis_bold_chk.blockSignals(False)
            self.axis_italic_chk.blockSignals(False)
            self.ticks_bold_chk.blockSignals(False)
            self.ticks_italic_chk.blockSignals(False)
            self.title_edit.blockSignals(False)
            self.font_combo.blockSignals(False)
            self.tick_font_spin.blockSignals(False)
            self.axis_font_spin.blockSignals(False)
            self.title_font_spin.blockSignals(False)

        self.title_edit.setEnabled(True)
        self.title_bold_chk.setEnabled(True)
        self.title_italic_chk.setEnabled(True)
        self.axis_bold_chk.setEnabled(True)
        self.axis_italic_chk.setEnabled(True)

    def _intensity_for_display(self, data):
        if data is None:
            return None
        if not self._display_converts_to_db():
            return data
        cold_digits, _ = self._db_hot_cold_digits()
        arr = np.asarray(data)
        # Keep float32 inputs in float32. The live preview runs this on every
        # slider move, and promoting to float64 there doubles the memory
        # traffic without adding precision — the spectrogram is float32 already.
        dtype = np.float32 if arr.dtype == np.float32 else np.float64
        arr = np.asarray(arr, dtype=dtype)
        return (arr - dtype(cold_digits)) * dtype(self._intensity_db_scale())

    def _intensity_range_for_display(self, vmin, vmax):
        if vmin is None or vmax is None:
            return vmin, vmax
        if not self._display_converts_to_db():
            return vmin, vmax
        cold_digits, _ = self._db_hot_cold_digits()
        scale = self._intensity_db_scale()
        return ((vmin - cold_digits) * scale, (vmax - cold_digits) * scale)

    def _current_gap_row_mask(self) -> np.ndarray | None:
        if self.freqs is None or self._gap_row_mask is None:
            return None
        try:
            mask = np.asarray(self._gap_row_mask, dtype=bool).ravel()
        except Exception:
            return None
        return mask if mask.shape[0] == len(self.freqs) else None

    def _draw_frequency_gap_hatches(self, ax) -> None:
        gap_mask = self._current_gap_row_mask()
        if ax is None or gap_mask is None or self.freqs is None:
            return

        try:
            default_step = float(self._frequency_step_mhz) if self._frequency_step_mhz else 1.0
            spans = frequency_gap_spans(self.freqs, gap_mask, default_step=default_step)
        except Exception:
            return

        for lo, hi in spans:
            ax.axhspan(
                lo,
                hi,
                facecolor="#b8b8b8",
                edgecolor="#555555",
                alpha=0.35,
                hatch="///",
                linewidth=0.0,
                zorder=3,
            )

    def _plot_cmap(self):
        if self.current_cmap_name == "Custom":
            colors = [(0.0, "blue"), (0.5, "red"), (1.0, "yellow")]
            cmap = mcolors.LinearSegmentedColormap.from_list("custom_RdYlBu", colors)
        else:
            cmap = colormaps.get_cmap(self.current_cmap_name)
        return transparent_bad_cmap(cmap)

    def _has_light_curve_dataset(self) -> bool:
        if getattr(self, "raw_data", None) is None or self.freqs is None or self.time is None:
            return False
        try:
            return len(self.freqs) > 0 and len(self.time) > 0
        except Exception:
            return False

    def _light_curve_click_mode_checked(self) -> bool:
        act = getattr(self, "click_light_curve_frequency_action", None)
        return bool(act is not None and act.isChecked())

    def _set_light_curve_click_mode_checked(self, checked: bool) -> None:
        act = getattr(self, "click_light_curve_frequency_action", None)
        if act is None:
            return
        blocked = act.blockSignals(True)
        try:
            act.setChecked(bool(checked))
        finally:
            act.blockSignals(blocked)

    def _disable_light_curve_click_mode(self) -> None:
        self._set_light_curve_click_mode_checked(False)

    def _default_light_curve_settings(self) -> dict:
        return dict(self.LIGHT_CURVE_SETTINGS_DEFAULTS)

    def _normalize_light_curve_settings(self, settings: dict | None) -> dict:
        normalized = self._default_light_curve_settings()
        if isinstance(settings, dict):
            normalized.update(settings)

        normalized["mode"] = "multiple" if str(normalized.get("mode", "")).lower() == "multiple" else "single"

        color = QColor(str(normalized.get("line_color") or ""))
        normalized["line_color"] = color.name().lower() if color.isValid() else "#00e5ff"

        try:
            normalized["line_width"] = min(max(float(normalized.get("line_width", 2.0)), 0.5), 12.0)
        except Exception:
            normalized["line_width"] = 2.0

        try:
            normalized["vertical_scale"] = min(max(float(normalized.get("vertical_scale", 1.0)), 0.1), 5.0)
        except Exception:
            normalized["vertical_scale"] = 1.0

        try:
            normalized["opacity"] = min(max(float(normalized.get("opacity", 0.95)), 0.1), 1.0)
        except Exception:
            normalized["opacity"] = 0.95

        style = str(normalized.get("line_style") or "solid").lower()
        normalized["line_style"] = style if style in {"solid", "dashed", "dotted"} else "solid"
        normalized["show_frequency_label"] = bool(normalized.get("show_frequency_label", True))
        return normalized

    def _load_light_curve_settings(self) -> dict:
        payload = None
        try:
            text = self._ui_settings.value(self.LIGHT_CURVE_SETTINGS_KEY, "", type=str)
            if text:
                payload = json.loads(text)
        except Exception:
            payload = None
        return self._normalize_light_curve_settings(payload if isinstance(payload, dict) else None)

    def _save_light_curve_settings(self) -> None:
        try:
            self._ui_settings.setValue(
                self.LIGHT_CURVE_SETTINGS_KEY,
                json.dumps(self._normalize_light_curve_settings(getattr(self, "_light_curve_settings", None))),
            )
        except Exception:
            pass

    def _light_curve_settings_payload(self) -> dict:
        return self._normalize_light_curve_settings(getattr(self, "_light_curve_settings", None))

    def _normalize_light_curve_record(self, record) -> dict | None:
        if isinstance(record, dict):
            frequency = record.get("frequency_mhz", record.get("frequency", None))
            requested = record.get("requested_mhz", frequency)
        else:
            frequency = record
            requested = record
        try:
            frequency = float(frequency)
            requested = float(requested)
        except Exception:
            return None
        if not math.isfinite(frequency):
            return None
        if not math.isfinite(requested):
            requested = frequency
        return {"frequency_mhz": frequency, "requested_mhz": requested}

    def _normalize_light_curve_records(self, records=None, *, legacy_frequency=None) -> list[dict]:
        normalized = []
        if isinstance(records, dict):
            records = [records]
        if isinstance(records, (list, tuple)):
            for record in records:
                item = self._normalize_light_curve_record(record)
                if item is not None:
                    normalized.append(item)
        if not normalized and legacy_frequency is not None:
            item = self._normalize_light_curve_record(legacy_frequency)
            if item is not None:
                normalized.append(item)
        if self._light_curve_settings_payload().get("mode") != "multiple" and len(normalized) > 1:
            normalized = normalized[-1:]
        return normalized

    def _store_light_curve_records(self, records: list[dict]) -> None:
        normalized = self._normalize_light_curve_records(records)
        self._light_curve_records = normalized
        self._light_curve_frequency_mhz = normalized[-1]["frequency_mhz"] if normalized else None

    def _light_curve_records_payload(self) -> list[dict]:
        return [dict(record) for record in self._normalize_light_curve_records(
            getattr(self, "_light_curve_records", []),
            legacy_frequency=getattr(self, "_light_curve_frequency_mhz", None),
        )]

    def _set_light_curve_records(self, records=None, *, legacy_frequency=None, render: bool = False) -> None:
        self._store_light_curve_records(self._normalize_light_curve_records(records, legacy_frequency=legacy_frequency))
        if render:
            self._render_light_curve_overlay()
        else:
            self._sync_analysis_menu_actions()

    def _light_curve_color_for_index(self, index: int) -> str:
        settings = self._light_curve_settings_payload()
        selected = settings.get("line_color", "#00e5ff")
        palette = [selected]
        palette.extend(color for color in self.LIGHT_CURVE_COLOR_PALETTE if color.lower() != selected.lower())
        if not palette:
            return "#00e5ff"
        try:
            return palette[int(index) % len(palette)]
        except Exception:
            return selected

    def _set_light_curve_settings(
        self,
        settings: dict | None,
        *,
        persist: bool = True,
        sync_dialog: bool = False,
        render: bool = True,
    ) -> None:
        previous_mode = self._light_curve_settings_payload().get("mode")
        self._light_curve_settings = self._normalize_light_curve_settings(settings)
        if previous_mode != "single" and self._light_curve_settings["mode"] == "single":
            records = self._light_curve_records_payload()
            if len(records) > 1:
                self._store_light_curve_records(records[-1:])
        if persist:
            self._save_light_curve_settings()
        if sync_dialog and self._dialog_alive(getattr(self, "_light_curve_settings_dialog", None)):
            try:
                self._light_curve_settings_dialog.load_settings(self._light_curve_settings)
            except Exception:
                pass
        if render and self._light_curve_records_payload():
            self._render_light_curve_overlay()
        else:
            self._sync_analysis_menu_actions()

    def _on_light_curve_settings_changed(self, settings: dict) -> None:
        self._set_light_curve_settings(settings, persist=True, sync_dialog=False, render=True)

    def _open_or_focus_light_curve_settings_dialog(self):
        if not self._dialog_alive(getattr(self, "_light_curve_settings_dialog", None)):
            dialog = LightCurveSettingsDialog(
                initial_settings=self._light_curve_settings_payload(),
                defaults=self._default_light_curve_settings(),
                parent=self,
            )
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.settingsChanged.connect(self._on_light_curve_settings_changed)
            dialog.destroyed.connect(lambda *_args: setattr(self, "_light_curve_settings_dialog", None))
            self._light_curve_settings_dialog = dialog
        else:
            try:
                self._light_curve_settings_dialog.load_settings(self._light_curve_settings_payload())
            except Exception:
                pass
        self._light_curve_settings_dialog.show()
        self._light_curve_settings_dialog.raise_()
        self._light_curve_settings_dialog.activateWindow()
        return self._light_curve_settings_dialog

    def _light_curve_frequency_limits(self) -> tuple[float, float] | None:
        if self.freqs is None:
            return None
        try:
            freqs = np.asarray(self.freqs, dtype=float).reshape(-1)
        except Exception:
            return None
        finite = freqs[np.isfinite(freqs)]
        if finite.size == 0:
            return None
        return float(np.nanmin(finite)), float(np.nanmax(finite))

    def _current_light_curve_source_data(self):
        if self.freqs is None or self.time is None:
            return None
        try:
            expected_shape = (int(len(self.freqs)), int(len(self.time)))
        except Exception:
            return None

        candidates = [
            getattr(self, "_current_plot_source_data", None),
            getattr(self, "noise_reduced_data", None),
            getattr(self, "raw_data", None),
        ]
        for candidate in candidates:
            if candidate is None:
                continue
            try:
                arr = np.asarray(candidate)
            except Exception:
                continue
            if arr.ndim == 2 and arr.shape == expected_shape:
                return arr
        return None

    def _nearest_light_curve_frequency(self, requested_mhz: float) -> tuple[int, float] | None:
        if self.freqs is None:
            return None
        try:
            requested = float(requested_mhz)
            freqs = np.asarray(self.freqs, dtype=float).reshape(-1)
        except Exception:
            return None
        if not math.isfinite(requested) or freqs.size == 0:
            return None
        finite_mask = np.isfinite(freqs)
        if not np.any(finite_mask):
            return None
        finite_indices = np.flatnonzero(finite_mask)
        nearest_local = int(np.argmin(np.abs(freqs[finite_mask] - requested)))
        row_index = int(finite_indices[nearest_local])
        return row_index, float(freqs[row_index])

    def _light_curve_visual_scale(self) -> float:
        limits = self._light_curve_frequency_limits()
        if limits is None:
            return 1.0
        lo, hi = limits
        span = abs(float(hi) - float(lo))
        if not math.isfinite(span) or span <= 0.0:
            span = 1.0

        step = None
        try:
            freqs = np.asarray(self.freqs, dtype=float).reshape(-1)
            finite = np.unique(freqs[np.isfinite(freqs)])
            diffs = np.diff(np.sort(finite))
            diffs = diffs[np.isfinite(diffs) & (diffs > 0.0)]
            if diffs.size:
                step = float(np.nanmedian(diffs))
        except Exception:
            step = None

        scale = span * 0.08
        if step is not None and math.isfinite(step) and step > 0.0:
            scale = max(scale, min(step * 1.5, span * 0.2))
        return float(scale if math.isfinite(scale) and scale > 0.0 else 1.0)

    def _build_light_curve_overlay(self, requested_mhz: float, *, curve_index: int = 0):
        source = self._current_light_curve_source_data()
        if source is None:
            return None, tr("Load a FITS file before plotting a light curve.")
        nearest = self._nearest_light_curve_frequency(requested_mhz)
        if nearest is None:
            return None, tr("No valid frequency axis is available.")

        row_index, actual_mhz = nearest
        try:
            display_data = np.asarray(self._intensity_for_display(source), dtype=float)
        except Exception:
            return None, tr("Could not prepare intensity data for the light curve.")
        if display_data.ndim != 2 or row_index < 0 or row_index >= display_data.shape[0]:
            return None, tr("Light-curve data does not match the frequency axis.")

        try:
            time_arr = np.asarray(self.time, dtype=float).reshape(-1)
            series = np.asarray(display_data[row_index, :], dtype=float).reshape(-1)
        except Exception:
            return None, tr("Could not extract the selected frequency row.")

        n = min(time_arr.size, series.size)
        if n == 0:
            return None, tr("The current plot has no time samples.")
        time_arr = time_arr[:n]
        series = series[:n]

        finite_series = np.isfinite(series)
        if not np.any(finite_series):
            return None, tr("No finite intensity values at {actual_mhz:.3f} MHz.").format(actual_mhz=actual_mhz)

        first_value = float(series[np.flatnonzero(finite_series)[0]])
        delta = series - first_value
        finite_delta = delta[np.isfinite(delta)]
        if finite_delta.size == 0:
            normalized = np.zeros_like(series, dtype=float)
        else:
            amplitude = float(np.nanpercentile(np.abs(finite_delta), 95.0))
            if not math.isfinite(amplitude) or amplitude <= 1e-12:
                amplitude = float(np.nanmax(np.abs(finite_delta)))
            if not math.isfinite(amplitude) or amplitude <= 1e-12:
                normalized = np.zeros_like(series, dtype=float)
            else:
                normalized = np.clip(delta / amplitude, -1.5, 1.5)

        settings = self._light_curve_settings_payload()
        try:
            vertical_scale = float(settings.get("vertical_scale", 1.0))
        except Exception:
            vertical_scale = 1.0
        base_scale = self._light_curve_visual_scale()
        y_values = actual_mhz + normalized * base_scale * vertical_scale
        invalid = (~np.isfinite(time_arr)) | (~np.isfinite(series))
        if np.any(invalid):
            y_values = np.asarray(y_values, dtype=float).copy()
            y_values[invalid] = np.nan

        finite_plot = np.isfinite(time_arr) & np.isfinite(y_values)
        first_plot_index = int(np.flatnonzero(finite_plot)[0]) if np.any(finite_plot) else 0
        label_offset = max(base_scale * 0.14, 0.05)

        return {
            "frequency_mhz": actual_mhz,
            "requested_mhz": float(requested_mhz),
            "row_index": row_index,
            "time": time_arr,
            "y": np.asarray(y_values, dtype=float),
            "color": self._light_curve_color_for_index(curve_index),
            "line_width": float(settings.get("line_width", 2.0)),
            "opacity": float(settings.get("opacity", 0.95)),
            "line_style": str(settings.get("line_style", "solid")),
            "show_label": bool(settings.get("show_frequency_label", True)),
            "label": f"{actual_mhz:.3f} MHz",
            "label_x": float(time_arr[first_plot_index]) if time_arr.size else 0.0,
            "label_y": float(y_values[first_plot_index] + label_offset) if y_values.size else float(actual_mhz),
        }, ""

    def _clear_mpl_light_curve_overlay(self) -> None:
        for artist in list(getattr(self, "_light_curve_mpl_artists", []) or []):
            try:
                artist.remove()
            except Exception:
                pass
        self._light_curve_mpl_artists = []

    def _clear_accel_light_curve_overlay(self) -> None:
        accel = getattr(self, "accel_canvas", None)
        if accel is None:
            return
        try:
            accel.clear_light_curve_overlay()
        except Exception:
            pass

    def _clear_light_curve_overlay(self, *, clear_frequency: bool = False) -> None:
        self._clear_mpl_light_curve_overlay()
        self._clear_accel_light_curve_overlay()
        if clear_frequency:
            self._light_curve_records = []
            self._light_curve_frequency_mhz = None
        try:
            self.canvas.draw_idle()
        except Exception:
            pass
        self._sync_analysis_menu_actions()

    def clear_light_curve(self) -> None:
        had_curve = bool(self._light_curve_records_payload())
        self._clear_light_curve_overlay(clear_frequency=True)
        if had_curve:
            self.statusBar().showMessage(tr("Light curve(s) cleared."), 2500)
        else:
            self.statusBar().showMessage(tr("No light curve to clear."), 2500)

    def _mpl_light_curve_linestyle(self, line_style: str) -> str:
        style = str(line_style or "solid").lower()
        if style == "dashed":
            return "--"
        if style == "dotted":
            return ":"
        return "-"

    def _draw_mpl_light_curve_overlay(self, overlay: dict) -> None:
        self._draw_mpl_light_curve_overlays([overlay])

    def _draw_mpl_light_curve_overlays(self, overlays: list[dict]) -> None:
        self._clear_mpl_light_curve_overlay()
        artists = []
        try:
            for overlay in list(overlays or []):
                line = self.canvas.ax.plot(
                    overlay["time"],
                    overlay["y"],
                    color=str(overlay.get("color") or "#00e5ff"),
                    linewidth=float(overlay.get("line_width", 2.0)),
                    alpha=float(overlay.get("opacity", 0.95)),
                    linestyle=self._mpl_light_curve_linestyle(overlay.get("line_style", "solid")),
                    zorder=8,
                )[0]
                artists.append(line)
                if bool(overlay.get("show_label", False)):
                    label = str(overlay.get("label") or "").strip()
                    if label:
                        text = self.canvas.ax.text(
                            float(overlay.get("label_x", 0.0)),
                            float(overlay.get("label_y", overlay.get("frequency_mhz", 0.0))),
                            label,
                            color=str(overlay.get("color") or "#00e5ff"),
                            fontsize=9,
                            ha="left",
                            va="bottom",
                            zorder=9,
                        )
                        artists.append(text)
            self._light_curve_mpl_artists = artists
            self.canvas.draw_idle()
        except Exception:
            self._light_curve_mpl_artists = []

    def _draw_accel_light_curve_overlay(self, overlay: dict) -> None:
        self._draw_accel_light_curve_overlays([overlay])

    def _draw_accel_light_curve_overlays(self, overlays: list[dict]) -> None:
        accel = getattr(self, "accel_canvas", None)
        if accel is None:
            return
        try:
            if hasattr(accel, "set_light_curve_overlays"):
                accel.set_light_curve_overlays(overlays)
            elif overlays:
                overlay = overlays[0]
                accel.set_light_curve_overlay(overlay["time"], overlay["y"], color=overlay.get("color", "#00e5ff"))
            else:
                accel.clear_light_curve_overlay()
        except Exception:
            pass

    def _build_active_light_curve_overlays(self) -> tuple[list[dict], list[dict], str]:
        overlays = []
        valid_records = []
        first_reason = ""
        for index, record in enumerate(self._light_curve_records_payload()):
            requested = record.get("requested_mhz", record.get("frequency_mhz"))
            overlay, reason = self._build_light_curve_overlay(requested, curve_index=index)
            if overlay is None:
                if not first_reason:
                    first_reason = reason or ""
                continue
            overlays.append(overlay)
            valid_records.append(
                {
                    "frequency_mhz": float(overlay["frequency_mhz"]),
                    "requested_mhz": float(record.get("requested_mhz", overlay["requested_mhz"])),
                }
            )
        return overlays, valid_records, first_reason

    def _render_light_curve_accel_overlay(self) -> bool:
        if not self._light_curve_records_payload():
            self._clear_accel_light_curve_overlay()
            return False
        overlays, valid_records, _reason = self._build_active_light_curve_overlays()
        if not overlays:
            self._store_light_curve_records([])
            self._clear_accel_light_curve_overlay()
            return False
        self._store_light_curve_records(valid_records)
        self._draw_accel_light_curve_overlays(overlays)
        self._sync_analysis_menu_actions()
        return True

    def _render_light_curve_overlay(self) -> bool:
        if not self._light_curve_records_payload():
            self._clear_light_curve_overlay(clear_frequency=False)
            return False
        overlays, valid_records, _reason = self._build_active_light_curve_overlays()
        if not overlays:
            self._store_light_curve_records([])
            self._clear_light_curve_overlay(clear_frequency=True)
            return False
        self._store_light_curve_records(valid_records)
        self._draw_mpl_light_curve_overlays(overlays)
        self._draw_accel_light_curve_overlays(overlays)
        self._sync_analysis_menu_actions()
        return True

    def plot_light_curve_at_frequency(self, frequency_mhz: float, *, show_errors: bool = True) -> bool:
        existing_records = self._light_curve_records_payload()
        multiple = self._light_curve_settings_payload().get("mode") == "multiple"
        curve_index = len(existing_records) if multiple else 0
        overlay, reason = self._build_light_curve_overlay(frequency_mhz, curve_index=curve_index)
        if overlay is None:
            if show_errors:
                QMessageBox.information(self, tr("Plot Light Curve"), reason or tr("Could not plot the light curve."))
            else:
                self.statusBar().showMessage(reason or tr("Could not plot the light curve."), 3000)
            return False

        record = {
            "frequency_mhz": float(overlay["frequency_mhz"]),
            "requested_mhz": float(overlay["requested_mhz"]),
        }
        if multiple:
            existing_records.append(record)
            self._store_light_curve_records(existing_records)
        else:
            self._store_light_curve_records([record])
        self._render_light_curve_overlay()

        requested = float(overlay["requested_mhz"])
        actual = float(overlay["frequency_mhz"])
        if abs(requested - actual) > 1e-6:
            msg = tr("Light curve plotted at nearest frequency: {actual:.3f} MHz.").format(actual=actual)
        else:
            msg = tr("Light curve plotted at {actual:.3f} MHz.").format(actual=actual)
        self.statusBar().showMessage(msg, 4000)
        return True

    def open_light_curve_frequency_dialog(self):
        limits = self._light_curve_frequency_limits()
        if limits is None or not self._has_light_curve_dataset():
            QMessageBox.information(self, tr("Plot Light Curve"), tr("Load a FITS file before plotting a light curve."))
            return
        initial = getattr(self, "_light_curve_frequency_mhz", None)
        if initial is not None:
            try:
                initial = float(initial)
                if not math.isfinite(initial):
                    initial = None
            except Exception:
                initial = None
        dlg = LightCurveFrequencyDialog(
            limits[0],
            limits[1],
            initial_frequency_mhz=initial,
            parent=self,
        )
        if dlg.exec() == QDialog.Accepted:
            self.plot_light_curve_at_frequency(dlg.frequency_mhz())

    def _on_light_curve_click_mode_toggled(self, checked: bool):
        if checked and not self._has_light_curve_dataset():
            self._set_light_curve_click_mode_checked(False)
            QMessageBox.information(self, tr("Plot Light Curve"), tr("Load a FITS file before selecting a frequency."))
            return
        if checked:
            self.statusBar().showMessage(tr("Click a frequency on the spectrogram to plot its light curve."), 5000)
        else:
            self.statusBar().showMessage(tr("Light-curve click mode disabled."), 2500)

    def _light_curve_click_blocked(self) -> bool:
        return bool(
            getattr(self, "lasso_active", False)
            or getattr(self, "rect_zoom_active", False)
            or getattr(self, "_annotation_mode", None)
        )

    def _handle_light_curve_click(self, x: float, y: float, *, inside: bool, button=None) -> bool:
        if not self._light_curve_click_mode_checked():
            return False
        if button not in (None, 1):
            return False
        if not inside or x is None or y is None:
            return False
        if self._light_curve_click_blocked():
            return False
        self.plot_light_curve_at_frequency(float(y), show_errors=False)
        return True

    def _on_accel_plot_clicked(self, x: float, y: float):
        self._handle_light_curve_click(float(x), float(y), inside=True, button=1)

    def _rowwise_baseline(self, data: np.ndarray, method: str = "mean") -> np.ndarray:
        return rowwise_baseline(
            data,
            method=method,
            gap_row_mask=self._current_gap_row_mask(),
        )

    def _set_gap_rows_nan(self, data: np.ndarray) -> np.ndarray:
        arr = np.asarray(data, dtype=np.float32)
        out = np.array(arr, copy=True)
        row_mask = invalid_row_mask(out, self._current_gap_row_mask())
        if np.any(row_mask):
            out[row_mask, :] = np.nan
        return out

    def update_units(self):
        self.set_units_mode(bool(self.units_db_radio.isChecked()))

    def _set_units_mode_state(self, use_db: bool):
        # Presets, view files and projects may ask for dB; an image cannot give it.
        self.use_db = bool(use_db) and self._db_available()
        self._set_checked_if_exists("units_db_radio", self.use_db)
        self._set_checked_if_exists("units_digits_radio", not self.use_db)
        self._update_noise_clip_value_labels()

    def set_units_mode(self, use_db: bool):
        self._set_units_mode_state(use_db)

        if self.raw_data is None:
            return

        self._mark_project_dirty()

        # Choose which data to replot
        data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data

        # Replot with new unit selection
        self.plot_data(data, title=self.current_plot_type, keep_view=True)

    def combine_frequency_files(self, file_paths):
        file_paths = sorted(file_paths)
        data_list = []
        freq_list = []
        time_array = None

        for path in file_paths:
            res = load_callisto_fits(path, memmap=False)
            data_list.append(res.data)
            freq_list.append(res.freqs)
            time_array = res.time

        combined_data = np.concatenate(data_list, axis=0)
        combined_freqs = np.concatenate(freq_list)
        combined_time = time_array

        return combined_data, combined_freqs, combined_time

    def combine_time_files(self, file_paths):
        file_paths = sorted(file_paths)
        data_list = []
        time_list = []
        freqs = None

        for path in file_paths:
            res = load_callisto_fits(path, memmap=False)
            data_list.append(res.data)
            time_list.append(res.time)
            freqs = res.freqs

        combined_data = np.concatenate(data_list, axis=1)

        fixed_time = []
        offset = 0

        for t in time_list:
            t = np.array(t)
            fixed_time.append(t + offset)
            offset += t[-1]

        combined_time = np.concatenate(fixed_time)

        combined_freqs = freqs
        return combined_data, combined_freqs, combined_time

    def load_fits_into_main(self, file_path):
        res = load_callisto_fits(file_path, memmap=False)
        filename = os.path.basename(file_path)
        self._apply_loaded_dataset(
            data=res.data,
            freqs=res.freqs,
            time=res.time,
            filename=filename,
            header0=res.header0,
            source_path=file_path,
            ut_start_sec=extract_ut_start_sec(res.header0),
            combined_mode=None,
            combined_sources=[],
            plot_title="Raw",
            log_message=f"Loaded FITS into main: {filename}",
        )

    def load_combined_into_main(self, combined):
        data = combined["data"]
        freqs = combined["freqs"]
        time = combined["time"]
        filename = combined.get("filename", "Combined")
        combine_type = combined.get("combine_type", None)
        sources = combined.get("sources", [])

        hdr0 = combined.get("header0", None)
        if hdr0 is None:
            hdr0 = build_combined_header(
                None,
                mode=combine_type or "combined",
                sources=sources,
                data_shape=getattr(data, "shape", (0, 0)),
                freqs=freqs,
                time=time,
            )
        self._apply_loaded_dataset(
            data=data,
            freqs=freqs,
            time=time,
            filename=filename,
            header0=hdr0,
            source_path=None,
            ut_start_sec=combined.get("ut_start_sec", None),
            combined_mode=combine_type,
            combined_sources=sources,
            combined_options=combined_combine_options(combined),
            gap_row_mask=combined.get("gap_row_mask", None),
            frequency_step_mhz=combined.get("frequency_step_mhz", None),
            plot_title="Raw",
            log_message="Loaded combined dataset into main window.",
        )

    # =========================
    # Timeline: walking the dataset through the archive
    # =========================
    def _reapply_sidebar_gating(self) -> None:
        """Re-derive every sidebar enable/visibility rule.

        Opening a section re-shows its children wholesale, so anything the
        window hides conditionally has to be hidden again here.
        """
        self._sync_toolbar_enabled_states()
        if hasattr(self, "timeline_list"):
            self._set_timeline_controls_visible(self._timeline_state() is not None)
            self._fit_timeline_list_height()
        self._update_noise_clip_value_labels()
        card = getattr(self, "geomagnetic_card", None)
        if card is not None:
            card.refresh_state()

    def _normalize_sidebar_section_layouts(self) -> None:
        """Give every sidebar card the same inner rhythm.

        The card's own QSS padding already insets the content, so each section's
        layout margins would otherwise double it — and each section was built
        with its own ad-hoc values. One 8 px rhythm, set in one place.
        """
        from src.ui.widgets.collapsible_sections import collapsible_groups

        for group in collapsible_groups(self.side_scroll.widget()):
            layout = group.layout()
            if layout is None:
                continue
            layout.setContentsMargins(0, 2, 0, 0)
            layout.setSpacing(8)

    def _build_timeline_section(self) -> QGroupBox:
        """Sidebar controls for extending and trimming the loaded observation."""
        group = QGroupBox(tr("Timeline"))
        set_state_key(group, "Timeline")
        group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        self.timeline_step_row = QWidget(group)
        step_row = QHBoxLayout(self.timeline_step_row)
        step_row.setContentsMargins(0, 0, 0, 0)
        step_row.setSpacing(4)
        self.timeline_prev_btn = QPushButton(tr("◀ Prev"))
        self.timeline_prev_btn.setObjectName("TimelineStepButton")
        self.timeline_prev_btn.setToolTip(tr("Add the preceding observation (Ctrl+Shift+Left)"))
        self.timeline_prev_btn.clicked.connect(lambda: self.extend_timeline("previous"))
        # A combo rather than a spin box: macOS draws native spin buttons that
        # ignore the sidebar stylesheet and read as a bright block on the card.
        self.timeline_step_combo = QComboBox()
        self.timeline_step_combo.setObjectName("TimelineStepCombo")
        for count in (1, 2, 4, 8):
            self.timeline_step_combo.addItem(f"\u00d7{count}", count)
        self.timeline_step_combo.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.timeline_step_combo.setToolTip(tr("How many observations to add per click"))
        self.timeline_next_btn = QPushButton(tr("Next ▶"))
        self.timeline_next_btn.setObjectName("TimelineStepButton")
        self.timeline_next_btn.setToolTip(tr("Add the following observation (Ctrl+Shift+Right)"))
        self.timeline_next_btn.clicked.connect(lambda: self.extend_timeline("next"))
        step_row.addWidget(self.timeline_prev_btn, 1)
        step_row.addWidget(self.timeline_step_combo, 0)
        step_row.addWidget(self.timeline_next_btn, 1)
        layout.addWidget(self.timeline_step_row)

        self.timeline_list = QListWidget()
        self.timeline_list.setObjectName("TimelineSegmentList")
        self.timeline_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.timeline_list.setFocusPolicy(Qt.NoFocus)
        self.timeline_list.setAlternatingRowColors(True)
        self.timeline_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.timeline_list.setUniformItemSizes(True)
        layout.addWidget(self.timeline_list)

        self.timeline_trim_row = QWidget(group)
        trim_row = QHBoxLayout(self.timeline_trim_row)
        trim_row.setContentsMargins(0, 0, 0, 0)
        trim_row.setSpacing(4)
        self.timeline_trim_start_btn = QPushButton(tr("Trim Start"))
        self.timeline_trim_start_btn.setToolTip(tr("Remove the earliest observation"))
        self.timeline_trim_start_btn.clicked.connect(lambda: self.trim_timeline("start"))
        self.timeline_trim_end_btn = QPushButton(tr("Trim End"))
        self.timeline_trim_end_btn.setToolTip(tr("Remove the latest observation"))
        self.timeline_trim_end_btn.clicked.connect(lambda: self.trim_timeline("end"))
        trim_row.addWidget(self.timeline_trim_start_btn)
        trim_row.addWidget(self.timeline_trim_end_btn)
        layout.addWidget(self.timeline_trim_row)

        self.timeline_status_label = QLabel(tr("No dataset loaded."))
        self.timeline_status_label.setObjectName("TimelineStatusLabel")
        self.timeline_status_label.setWordWrap(True)
        layout.addWidget(self.timeline_status_label)

        return group

    def _build_background_section(self) -> QGroupBox:
        """Sidebar controls for subtracting the per-channel background."""
        group = QGroupBox(tr("Background Subtraction"))
        set_state_key(group, "Background Subtraction")
        group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        layout.addWidget(QLabel(tr("Method")))
        self.background_method_combo = QComboBox()
        self.background_method_combo.setObjectName("BackgroundMethodCombo")
        for method, label in self.BACKGROUND_METHODS:
            self.background_method_combo.addItem(tr(label), method)
        self.background_method_combo.setToolTip(
            tr("Mean or Median: subtract each channel's mean or median, keeping the raw intensity unit.\n"
               "Median (dB): subtract each channel's median and convert to dB above "
               "that background (the Plotutil recipe).")
        )
        layout.addWidget(self.background_method_combo)

        self.background_subtract_btn = QPushButton(tr("Subtract Background"))
        self.background_subtract_btn.setObjectName("BackgroundSubtractButton")
        self.background_subtract_btn.setToolTip(
            tr("Subtract the background from the raw data with the selected method. "
               "Applying again replaces the result; it never stacks.")
        )
        layout.addWidget(self.background_subtract_btn)

        self.background_status_label = QLabel("")
        self.background_status_label.setObjectName("BackgroundStatusLabel")
        self.background_status_label.setWordWrap(True)
        layout.addWidget(self.background_status_label)

        self._set_background_method_state(self.background_method)
        return group

    def _timeline_step_count(self) -> int:
        combo = getattr(self, "timeline_step_combo", None)
        if combo is None:
            return 1
        try:
            return max(1, int(combo.currentData()))
        except (TypeError, ValueError):
            return 1

    def _timeline_source_paths(self) -> list[str]:
        """The on-disk files backing the current dataset, if they still exist."""
        if getattr(self, "raw_data", None) is None:
            return []
        sources = list(getattr(self, "_combined_sources", []) or [])
        if not sources:
            single = getattr(self, "_fits_source_path", None)
            sources = [single] if single else []
        return [path for path in sources if path and os.path.exists(path)]

    def _timeline_state(self):
        """Return the dataset's segment structure, or None when it has none."""
        if getattr(self, "_image_source", None) is not None:
            return None
        paths = self._timeline_source_paths()
        if not paths:
            return None
        try:
            return describe_timeline(paths)
        except ValueError:
            return None

    def _refresh_timeline_panel(self) -> None:
        if not hasattr(self, "timeline_list"):
            return

        state = self._timeline_state()
        self.timeline_list.clear()
        self._fit_timeline_list_height()
        self._set_timeline_controls_visible(state is not None)

        if state is None:
            self.timeline_group.setEnabled(True)
            if getattr(self, "raw_data", None) is None:
                message = tr("Load a CALLISTO file to step through the archive.")
            elif getattr(self, "_image_source", None) is not None:
                message = tr("Archive stepping is off because this spectrum was read from an image.")
            elif getattr(self, "_artemis_profile", None) is not None:
                # Stepping walks the e-CALLISTO archive's 15-minute files. ARTEMIS
                # publishes long single observations and has no such layout, so
                # say that rather than implying something went wrong.
                message = (
                    tr("Archive stepping is e-CALLISTO only — this ARTEMIS-IV observation "
                       "already covers its full time range.")
                )
            else:
                message = tr("This dataset's source files are not available for stepping.")
            self.timeline_status_label.setText(message)
            self._set_timeline_controls_enabled(False)
            return

        self.timeline_group.setEnabled(True)
        for segment in state.segments:
            label = f"{segment.observed_at:%H:%M}   " + " + ".join(segment.focus_codes)
            self.timeline_list.addItem(QListWidgetItem(label))

        self._fit_timeline_list_height()

        count = len(state.segments)
        observations = plural(count, tr("{count} observation"), tr("{count} observations")).format(count=count)
        self.timeline_status_label.setText(
            f"{state.station} · {state.start:%H:%M}–{state.stop:%H:%M} · " + observations
        )
        self._set_timeline_controls_enabled(True)
        self.timeline_trim_start_btn.setEnabled(count > 1)
        self.timeline_trim_end_btn.setEnabled(count > 1)
        self._start_timeline_probe(state)

    def _set_timeline_controls_visible(self, visible: bool) -> None:
        """Show the stepping controls only when there is something to step."""
        for widget in (
            getattr(self, "timeline_step_row", None),
            getattr(self, "timeline_trim_row", None),
            getattr(self, "timeline_list", None),
        ):
            if widget is not None:
                widget.setVisible(bool(visible))

    def _fit_timeline_list_height(self) -> None:
        """Size the segment list to its rows, up to a scrollable ceiling."""
        rows = self.timeline_list.count()
        if rows <= 0:
            self.timeline_list.setVisible(False)
            self.timeline_list.setFixedHeight(0)
            return
        self.timeline_list.setVisible(True)
        row_height = self.timeline_list.sizeHintForRow(0)
        if row_height <= 0:
            row_height = self.timeline_list.fontMetrics().height() + 10
        visible = min(rows, self.TIMELINE_VISIBLE_ROWS)
        self.timeline_list.setFixedHeight(visible * row_height + 8)

    def _set_timeline_controls_enabled(self, enabled: bool) -> None:
        busy = self._timeline_busy()
        value = bool(enabled) and not busy
        for widget in (
            getattr(self, "timeline_prev_btn", None),
            getattr(self, "timeline_next_btn", None),
            getattr(self, "timeline_step_combo", None),
            getattr(self, "timeline_trim_start_btn", None),
            getattr(self, "timeline_trim_end_btn", None),
        ):
            if widget is not None:
                widget.setEnabled(value)
        for action in (
            getattr(self, "timeline_prev_action", None),
            getattr(self, "timeline_next_action", None),
        ):
            if action is not None:
                action.setEnabled(value)

    def _timeline_busy(self) -> bool:
        """Whether an extend/trim is in flight.

        Tracked with an explicit flag rather than ``QThread.isRunning()``: the
        completion handler is delivered as a queued signal *before* the thread
        is asked to quit, so the thread still reports itself as running and the
        refresh that follows would disable the very controls it just finished
        with.
        """
        return bool(getattr(self, "_timeline_running", False))

    def _shutdown_timeline_threads(self, timeout_ms: int = 5000) -> None:
        """Stop timeline background work before the window goes away."""
        worker = getattr(self, "_timeline_probe_worker", None)
        if worker is not None:
            worker.cancel()
            self._timeline_probe_worker = None

        self._timeline_running = False
        thread = getattr(self, "_timeline_thread", None)
        if thread is not None:
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(timeout_ms)
            except RuntimeError:
                pass
            self._timeline_thread = None

    # ---- availability probing / prefetch
    def _start_timeline_probe(self, state) -> None:
        """Ask the archive (in the background) whether stepping is possible."""
        previous = getattr(self, "_timeline_probe_worker", None)
        if previous is not None:
            previous.cancel()
        if os.environ.get("E_CALLISTO_DISABLE_TIMELINE_PROBE", "").strip() == "1":
            return

        action = getattr(self, "timeline_prefetch_action", None)
        prefetch = bool(action is not None and action.isChecked())
        worker = TimelineProbeWorker(state, prefetch=prefetch)
        worker.finished.connect(self._on_timeline_probe_finished)
        self._timeline_probe_worker = worker
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_timeline_probe_finished(self, payload):
        if not hasattr(self, "timeline_next_btn") or self._timeline_busy():
            return
        if getattr(self, "raw_data", None) is None:
            return  # a probe that outlived Reset All: there is nothing to step
        payload = payload or {}
        for direction, button, action_name in (
            ("next", self.timeline_next_btn, "timeline_next_action"),
            ("previous", self.timeline_prev_btn, "timeline_prev_action"),
        ):
            available, reason = payload.get(direction, (True, ""))
            button.setEnabled(bool(available))
            button.setToolTip(reason if not available else button.toolTip().split("\n")[0])
            action = getattr(self, action_name, None)
            if action is not None:
                action.setEnabled(bool(available))

    # ---- extend / trim
    def extend_timeline(self, direction: str) -> None:
        """Add the adjacent observation(s) and re-combine in place."""
        state = self._timeline_state()
        if state is None:
            QMessageBox.information(
                self, tr("Timeline"),
                tr("This dataset has no CALLISTO source files to step from."),
            )
            return
        if self._timeline_busy():
            return

        steps = self._timeline_step_count()
        self._run_timeline_worker(
            TimelineExtendWorker(
                state,
                direction,
                steps=steps,
                combine_options=dict(getattr(self, "_combined_options", {}) or {}),
            ),
            busy_text=tr("Fetching {steps} observation(s)...").format(steps=steps),
        )

    def trim_timeline(self, edge: str) -> None:
        """Drop the earliest or latest observation and re-combine in place."""
        state = self._timeline_state()
        if state is None or self._timeline_busy():
            return
        try:
            remaining, _nominal_shift = trimmed_paths(state, edge)
        except ValueError as exc:
            QMessageBox.information(self, tr("Timeline"), str(exc))
            return

        undo_state = self._capture_dataset_state()
        try:
            if len(remaining) == 1 and len(describe_timeline(remaining).segments) == 1 and \
                    len(describe_timeline(remaining).focus_codes) == 1:
                res = load_callisto_fits(remaining[0], memmap=False)
                combined = {
                    "data": res.data,
                    "freqs": res.freqs,
                    "time": res.time,
                    "filename": os.path.basename(remaining[0]),
                    "header0": res.header0,
                    "ut_start_sec": extract_ut_start_sec(res.header0),
                    "sources": remaining,
                    "combine_type": None,
                    "source_path": remaining[0],
                }
            else:
                combined = combine_compatible(
                    remaining, **(dict(getattr(self, "_combined_options", {}) or {}))
                )
        except Exception as exc:
            QMessageBox.critical(self, tr("Timeline"), tr("Could not trim the dataset:\n{error}").format(error=exc))
            return

        self._push_undo_entry(undo_state)
        self._apply_extended_dataset(combined, align="end" if edge == "start" else "start")
        self._log_operation(f"Trimmed the {edge} of the timeline.")

    def _run_timeline_worker(self, worker, *, busy_text: str) -> None:
        self._timeline_thread = QThread(self)
        self._timeline_worker = worker
        self._timeline_undo_state = self._capture_dataset_state()
        self._timeline_running = True
        worker.moveToThread(self._timeline_thread)

        self.timeline_status_label.setText(busy_text)
        self._set_timeline_controls_enabled(False)

        worker.progress_text.connect(self._on_timeline_progress_text)
        worker.finished.connect(self._on_timeline_extend_finished)
        worker.failed.connect(self._on_timeline_extend_failed)
        worker.finished.connect(self._timeline_thread.quit)
        worker.failed.connect(self._timeline_thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)

        def _cleanup():
            if self._timeline_thread is not None:
                self._timeline_thread.deleteLater()
            self._timeline_thread = None
            self._timeline_worker = None

        self._timeline_thread.finished.connect(_cleanup)
        self._timeline_thread.started.connect(worker.run)
        self._timeline_thread.start()

    @Slot(object)
    def _on_timeline_extend_finished(self, payload):
        self._timeline_running = False
        payload = payload or {}
        combined = payload.get("combined", None)
        if combined is None:
            self._refresh_timeline_panel()
            return

        undo_state = getattr(self, "_timeline_undo_state", None)
        if undo_state is not None:
            self._push_undo_entry(undo_state)
            self._timeline_undo_state = None

        self._apply_extended_dataset(combined, align=str(payload.get("align", "start")))
        added = int(payload.get("added", 0))
        self._log_operation(
            f"Extended the timeline {payload.get('direction', '')} by {added} observation(s)."
        )

    @Slot(str)
    def _on_timeline_progress_text(self, text: str):
        self.timeline_status_label.setText(backend_text(text))

    @Slot(str)
    def _on_timeline_extend_failed(self, message: str):
        self._timeline_running = False
        self._timeline_undo_state = None
        self._refresh_timeline_panel()
        self.timeline_status_label.setText(backend_text(message))

    def schedule_noise_update(self):
        if self.raw_data is None:
            return
        self.noise_smooth_timer.start()

    def _on_noise_slider_pressed(self):
        self._noise_slider_drag_active = True

    def _on_noise_slider_released(self):
        self._noise_slider_drag_active = False
        if self.raw_data is None:
            return
        self.noise_smooth_timer.stop()
        self.update_noise_live()

    # =========================
    # Background subtraction (always computed from the raw data)
    # =========================
    def _normalize_sidebar_background_method(self, method) -> str:
        try:
            mode = normalize_background_method(method, strict=True)
        except ValueError:
            return self.DEFAULT_BACKGROUND_METHOD
        known = {key for key, _label in self.BACKGROUND_METHODS}
        if mode == BACKGROUND_METHOD_PLOTUTIL and not self._db_available():
            return BACKGROUND_METHOD_MEDIAN
        return mode if mode in known else self.DEFAULT_BACKGROUND_METHOD

    @staticmethod
    def _plot_type_text(plot_type: str) -> str:
        """A plot type in the language of the windows. Code and projects use the English name."""
        return {
            "Raw": tr("Raw"),
            "Background Subtracted": tr("Background Subtracted"),
            "RFI Cleaned": tr("RFI Cleaned"),
            "Isolated Burst": tr("Isolated Burst"),
        }.get(plot_type, plot_type)

    def _background_method_label(self, method) -> str:
        return dict(self.BACKGROUND_METHODS)[self._normalize_sidebar_background_method(method)]

    def _set_background_method_state(self, method) -> None:
        """Select ``method`` in the sidebar without applying it."""
        self.background_method = self._normalize_sidebar_background_method(method)
        combo = getattr(self, "background_method_combo", None)
        if combo is None:
            return
        index = combo.findData(self.background_method)
        if index >= 0 and index != combo.currentIndex():
            blocked = combo.blockSignals(True)
            try:
                combo.setCurrentIndex(index)
            finally:
                combo.blockSignals(blocked)

    def _on_background_method_changed(self, _index: int) -> None:
        self.background_method = self._normalize_sidebar_background_method(
            self.background_method_combo.currentData()
        )
        self._sync_background_controls()

    def _background_product_is_db(self) -> bool:
        """Whether the processed data are Median (dB) output, already in dB."""
        return (
            getattr(self, "_background_applied_method", None) == BACKGROUND_METHOD_PLOTUTIL
            and getattr(self, "noise_reduced_data", None) is not None
        )

    def _display_converts_to_db(self) -> bool:
        return bool(self.use_db) and self._db_available() and not self._background_product_is_db()

    def _background_db_scale(self) -> float:
        # The batch processor's constant, so the sidebar and a batch export of
        # the same file agree; ARTEMIS files get their own receiver's scale.
        return db_scale_for_header(getattr(self, "_fits_header0", None), PLOTUTIL_DB_SCALE)

    def _background_subtracted_from_raw(self, method) -> np.ndarray | None:
        if self.raw_data is None:
            return None
        return subtract_background(
            self.raw_data,
            method=self._normalize_sidebar_background_method(method),
            gap_row_mask=self._current_gap_row_mask(),
            db_scale=self._background_db_scale(),
        ).astype(np.float32, copy=False)

    def _set_background_product(self, method, data=None) -> bool:
        """Make the raw data minus its background the processed product.

        Always starts from ``raw_data``, so applying another method replaces
        the previous result instead of subtracting a second background from it.
        """
        mode = self._normalize_sidebar_background_method(method)
        if data is None:
            data = self._background_subtracted_from_raw(mode)
        if data is None:
            return False

        self.noise_reduced_data = data
        self.noise_reduced_original = data.copy()
        self.noise_reduced_original_plot_type = "Background Subtracted"
        self.noise_vmin, self.noise_vmax = finite_data_limits(data)
        self._background_applied_method = mode
        self.current_plot_type = "Background Subtracted"
        return True

    def _noise_threshold_space(self) -> str:
        """The intensity scale the thresholds are read on: raw, subtracted or dB."""
        method = getattr(self, "_background_applied_method", None)
        if method is None or getattr(self, "noise_reduced_data", None) is None:
            return "raw"
        return "db" if method == BACKGROUND_METHOD_PLOTUTIL else "subtracted"

    def _fit_noise_clip_bounds_to_data(self, data, *, reset: bool = False) -> None:
        """Let the threshold sliders reach the whole range of ``data``."""
        if reset:
            self._reset_noise_clip_bounds()
        if data is not None:
            self._expand_noise_clip_bounds_for_values(*finite_data_limits(data))
        self._set_noise_clip_state(
            self.noise_clip_low,
            self.noise_clip_high,
            scale=self.noise_clip_scale,
            sync_widgets=True,
        )

    def apply_background_subtraction(self, checked: bool = False, *, method=None) -> bool:
        """Subtract the selected background from the raw data and show it."""
        _ = checked
        if self.raw_data is None:
            QMessageBox.information(self, tr("Background Subtraction"), tr("Load a FITS file first."))
            return False

        mode = self._normalize_sidebar_background_method(self.background_method if method is None else method)
        self._set_background_method_state(mode)

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            data = self._background_subtracted_from_raw(mode)
        except Exception as exc:
            QMessageBox.warning(
                self,
                tr("Background Subtraction"),
                tr("Could not subtract the background:\n{error}").format(error=exc),
            )
            return False
        finally:
            QApplication.restoreOverrideCursor()
        if data is None:
            return False

        self.noise_smooth_timer.stop()
        self.noise_commit_timer.stop()
        self._noise_undo_pending = False
        self._push_undo_state()

        previous_space = self._noise_threshold_space()
        self._set_background_product(mode, data)

        # RFI cleaning and an isolated burst were derived from the old product.
        self.lasso_mask = None
        self._rfi_preview_data = None
        self._rfi_preview_masked = []
        if isinstance(self._rfi_config, dict):
            self._rfi_config["applied"] = False

        if self._noise_threshold_space() != previous_space:
            # Limits picked on another intensity scale would saturate this one.
            self._reset_noise_clip_bounds()
            self._set_noise_clip_state(0.0, 0.0, scale=self.noise_clip_scale, sync_widgets=True)
        self._fit_noise_clip_bounds_to_data(self.noise_reduced_data)

        self.plot_data(self.noise_reduced_data, title="Background Subtracted", keep_view=True)
        label = self._background_method_label(mode)
        self._log_operation(f"Subtracted the background from the raw data ({label}).")
        self.statusBar().showMessage(tr("Background subtracted ({label}).").format(label=tr(label)), 3000)
        self._sync_toolbar_enabled_states()
        return True

    def _sync_background_controls(self) -> None:
        button = getattr(self, "background_subtract_btn", None)
        if button is None:
            return
        has_data = getattr(self, "raw_data", None) is not None
        button.setEnabled(has_data)

        applied = getattr(self, "_background_applied_method", None)
        processed = getattr(self, "noise_reduced_data", None) is not None
        plot_type = self._normalize_plot_type(getattr(self, "current_plot_type", "Raw"))
        if not has_data:
            text = tr("Load a FITS file to subtract its background.")
        elif applied is not None and processed:
            text = tr("Applied: {method}").format(method=tr(self._background_method_label(applied)))
            if plot_type not in ("Raw", "Background Subtracted"):
                text += " · " + self._plot_type_text(plot_type)
        elif processed:
            text = tr("Not applied — showing {plot}.").format(plot=self._plot_type_text(plot_type))
        else:
            text = tr("Not applied — showing the raw data.")
        label = getattr(self, "background_status_label", None)
        if label is not None:
            label.setText(text)

        # Median (dB) output already carries its unit, so there is nothing for
        # the Digits/dB switch to convert until the user goes back to raw.
        is_db = self._background_product_is_db()
        digits_radio = getattr(self, "units_digits_radio", None)
        db_radio = getattr(self, "units_db_radio", None)
        if digits_radio is None or db_radio is None:
            return
        show_db = self._display_is_db()
        for radio, checked in ((db_radio, show_db), (digits_radio, not show_db)):
            blocked = radio.blockSignals(True)
            try:
                radio.setChecked(checked)
                radio.setEnabled(not is_db and self._db_available())
            finally:
                radio.blockSignals(blocked)

    def _threshold_display_levels(self) -> tuple[float, float] | None:
        """The noise clipping thresholds as color-scale limits, in display units.

        None when both thresholds are zero, which means "fit the data".
        """
        if not self._noise_clip_thresholds_active():
            return None
        low, high = sorted((float(self.noise_clip_low), float(self.noise_clip_high)))
        low, high = self._intensity_range_for_display(low, high)
        low, high = float(low), float(high)
        if not (math.isfinite(low) and math.isfinite(high)):
            return None
        if high <= low:
            # Both handles on one value: keep a hairline range rather than
            # letting the plot fall back to autoscaling under the user.
            high = low + max(abs(low) * 1e-6, 1e-6)
        return low, high

    def _current_product_data(self):
        return self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data

    def _update_live_preview_canvas(self, data, title=None):
        if not self._hardware_mode_enabled():
            return False
        ok = self._refresh_accel_plot(data=data, title=title, preserve_view=True)
        if ok:
            self._show_accel_canvas()
        return ok

    def _commit_noise_live_update(self):
        self.noise_commit_timer.stop()

        if self._noise_slider_drag_active:
            return

        if self.raw_data is None:
            self._noise_undo_pending = False
            if self._hardware_mode_enabled():
                self._show_accel_canvas()
            else:
                self._show_plot_canvas()
            return

        self.plot_data(self._current_product_data(), title=self.current_plot_type, keep_view=True)
        self._noise_undo_pending = False

    def update_noise_live(self):
        """Redraw with the thresholds as color-scale limits; the data are untouched."""
        if self.raw_data is None:
            return

        if not self._noise_undo_pending:
            self._push_undo_state()
            self._noise_undo_pending = True

        data = self._current_product_data()
        title = self.current_plot_type
        if self._update_live_preview_canvas(data, title):
            self.noise_commit_timer.start()
            if not self._noise_slider_drag_active:
                self._commit_noise_live_update()
        else:
            self.plot_data(data, title=title, keep_view=True)
            self._noise_undo_pending = False

        self._sync_toolbar_enabled_states()

    def plot_data(self, data, title="Raw", keep_view=False, restore_view=None):
        view = restore_view if restore_view is not None else (self._capture_view() if keep_view else None)
        QTimer.singleShot(0, lambda: self._plot_data_internal(data, title, view))

    def _capture_view(self):
        """Save current zoom/pan limits (only if a plot exists)."""
        if self._hardware_mode_enabled():
            try:
                return self.accel_canvas.get_view()
            except Exception:
                return None

        try:
            ax = self.canvas.ax
            if ax is None or ax.images is None or len(ax.images) == 0:
                return None
            return {
                "xlim": ax.get_xlim(),
                "ylim": ax.get_ylim(),
            }
        except Exception:
            return None

    def _restore_view(self, view):
        """Restore zoom/pan limits safely."""
        if not view:
            return

        if self._hardware_mode_enabled():
            try:
                self.accel_canvas.set_view(view)
            except Exception:
                pass
            return

        try:
            ax = self.canvas.ax
            ax.set_xlim(view["xlim"])
            ax.set_ylim(view["ylim"])
        except Exception:
            pass

    def _full_display_view(self) -> dict | None:
        if self.time is None or self.freqs is None:
            return None
        try:
            extent = matplotlib_extent(self.freqs, self.time, default_step=self._frequency_step_mhz)
            x0, x1, y0, y1 = (float(extent[0]), float(extent[1]), float(extent[2]), float(extent[3]))
            if not np.isfinite([x0, x1, y0, y1]).all():
                return None
            return {
                "xlim": (min(x0, x1), max(x0, x1)),
                "ylim": (min(y0, y1), max(y0, y1)),
            }
        except Exception:
            return None

    def _display_range_defaults(self) -> tuple[float, float, float, float] | None:
        full_view = self._full_display_view()
        if not full_view:
            return None
        view = self._capture_view() or full_view
        try:
            x0, x1 = view.get("xlim")
        except Exception:
            x0, x1 = full_view["xlim"]
        try:
            y0, y1 = view.get("ylim")
        except Exception:
            y0, y1 = full_view["ylim"]
        values = [x0, x1, y0, y1]
        try:
            values = [float(v) for v in values]
        except Exception:
            x0, x1 = full_view["xlim"]
            y0, y1 = full_view["ylim"]
            values = [x0, x1, y0, y1]
        if not np.isfinite(values).all():
            x0, x1 = full_view["xlim"]
            y0, y1 = full_view["ylim"]
            values = [x0, x1, y0, y1]
        return min(values[0], values[1]), max(values[0], values[1]), min(values[2], values[3]), max(values[2], values[3])

    @staticmethod
    def _clamp_to_range(value: float, lower: float, upper: float) -> float:
        return min(max(float(value), float(lower)), float(upper))

    def _ut_seconds_of_day_range_to_relative(
        self,
        start_seconds_of_day: float,
        stop_seconds_of_day: float,
        full_xlim: tuple[float, float] | None = None,
    ) -> tuple[float, float] | None:
        if self.ut_start_sec is None:
            return None
        try:
            start_sod = float(start_seconds_of_day)
            stop_sod = float(stop_seconds_of_day)
            ut_start = float(self.ut_start_sec)
        except Exception:
            return None
        if not np.isfinite([start_sod, stop_sod, ut_start]).all():
            return None
        if abs(stop_sod - start_sod) <= 1e-9:
            return None

        if full_xlim is None:
            full_view = self._full_display_view()
            if not full_view:
                return None
            full_xlim = full_view["xlim"]
        try:
            full_lo = float(min(full_xlim))
            full_hi = float(max(full_xlim))
        except Exception:
            return None
        if not np.isfinite([full_lo, full_hi]).all() or full_hi <= full_lo:
            return None

        nominal_duration = stop_sod - start_sod if stop_sod > start_sod else (stop_sod + 86400.0) - start_sod
        day_span = max(3, int(math.ceil((full_hi - full_lo) / 86400.0)) + 3)
        best: tuple[tuple[float, float, float], tuple[float, float]] | None = None
        for start_day in range(-1, day_span + 2):
            start_rel = start_sod - ut_start + start_day * 86400.0
            for stop_day in range(-1, day_span + 3):
                stop_rel = stop_sod - ut_start + stop_day * 86400.0
                if stop_rel <= start_rel:
                    continue
                clamped_start = self._clamp_to_range(start_rel, full_lo, full_hi)
                clamped_stop = self._clamp_to_range(stop_rel, full_lo, full_hi)
                if clamped_stop <= clamped_start:
                    continue
                outside_distance = abs(start_rel - clamped_start) + abs(stop_rel - clamped_stop)
                duration_distance = abs((stop_rel - start_rel) - nominal_duration)
                start_distance = abs(start_rel - full_lo)
                score = (outside_distance, duration_distance, start_distance)
                if best is None or score < best[0]:
                    best = (score, (start_rel, stop_rel))
        return None if best is None else best[1]

    def _show_display_range_warning(self, message: str, *, show_errors: bool) -> None:
        if show_errors:
            QMessageBox.warning(self, tr("Set Display Range"), message)
        else:
            self.statusBar().showMessage(message, 3000)

    def _apply_display_range(
        self,
        time_start_s: float,
        time_stop_s: float,
        freq_start_mhz: float,
        freq_stop_mhz: float,
        *,
        show_errors: bool = True,
    ) -> bool:
        full_view = self._full_display_view()
        if not full_view:
            self._show_display_range_warning(tr("Load a FITS file before setting the display range."), show_errors=show_errors)
            return False

        try:
            time_start = float(time_start_s)
            time_stop = float(time_stop_s)
            freq_start = float(freq_start_mhz)
            freq_stop = float(freq_stop_mhz)
        except Exception:
            self._show_display_range_warning(tr("Enter numeric time and frequency limits."), show_errors=show_errors)
            return False
        if not np.isfinite([time_start, time_stop, freq_start, freq_stop]).all():
            self._show_display_range_warning(tr("Enter finite time and frequency limits."), show_errors=show_errors)
            return False
        if time_stop <= time_start:
            self._show_display_range_warning(tr("Stop time must be later than start time."), show_errors=show_errors)
            return False
        if abs(freq_stop - freq_start) <= 1e-9:
            self._show_display_range_warning(tr("Frequency start and stop must be different."), show_errors=show_errors)
            return False

        full_x0, full_x1 = full_view["xlim"]
        full_y0, full_y1 = full_view["ylim"]
        x0 = self._clamp_to_range(time_start, full_x0, full_x1)
        x1 = self._clamp_to_range(time_stop, full_x0, full_x1)
        if x1 <= x0:
            self._show_display_range_warning(tr("Selected time range does not overlap the loaded data."), show_errors=show_errors)
            return False

        freq_lo, freq_hi = sorted((freq_start, freq_stop))
        y0 = self._clamp_to_range(freq_lo, full_y0, full_y1)
        y1 = self._clamp_to_range(freq_hi, full_y0, full_y1)
        if y1 <= y0:
            self._show_display_range_warning(tr("Selected frequency range does not overlap the loaded data."), show_errors=show_errors)
            return False

        new_view = {"xlim": (x0, x1), "ylim": (y0, y1)}
        prev_view = self._capture_view()
        if prev_view and not self._views_close(prev_view, new_view):
            self._push_undo_view(prev_view)
        self._restore_view(new_view)
        if not self._hardware_mode_enabled():
            self._render_goes_overlay()
        else:
            try:
                self.accel_canvas.set_goes_overlay(
                    self._goes_overlay_payload if self._goes_overlay_enabled else None,
                    visible_channels=self._selected_goes_overlay_channels(),
                )
            except Exception:
                pass
        try:
            self.canvas.draw_idle()
        except Exception:
            pass
        self.statusBar().showMessage(tr("Display range applied."), 2500)
        self._sync_toolbar_enabled_states()
        return True

    def open_display_range_dialog(self):
        full_view = self._full_display_view()
        defaults = self._display_range_defaults()
        if not full_view or not defaults:
            QMessageBox.information(self, tr("Set Display Range"), tr("Load a FITS file before setting the display range."))
            return
        time_start, time_stop, freq_start, freq_stop = defaults
        full_x0, full_x1 = full_view["xlim"]
        full_y0, full_y1 = full_view["ylim"]
        dlg = DisplayRangeDialog(
            time_min_s=full_x0,
            time_max_s=full_x1,
            freq_min_mhz=full_y0,
            freq_max_mhz=full_y1,
            initial_time_start_s=time_start,
            initial_time_stop_s=time_stop,
            initial_freq_start_mhz=freq_start,
            initial_freq_stop_mhz=freq_stop,
            ut_start_sec=self.ut_start_sec,
            initial_mode="ut" if (self.use_utc and self.ut_start_sec is not None) else "seconds",
            parent=self,
        )
        if dlg.exec() != QDialog.Accepted:
            return

        if dlg.uses_ut():
            ut_range = dlg.ut_seconds_of_day_range()
            relative = self._ut_seconds_of_day_range_to_relative(ut_range[0], ut_range[1], full_view["xlim"])
            if relative is None:
                QMessageBox.warning(self, tr("Set Display Range"), tr("Enter a valid UT start and stop time for this data range."))
                return
            time_start, time_stop = relative
        else:
            time_start, time_stop = dlg.seconds_range()
        freq_start, freq_stop = dlg.frequency_range()
        self._apply_display_range(time_start, time_stop, freq_start, freq_stop)

    def _current_display_range_payload(self) -> dict | None:
        defaults = self._display_range_defaults()
        if not defaults:
            return None
        time_start, time_stop, freq_start, freq_stop = defaults
        try:
            return normalize_display_range(
                {
                    "time_start_s": time_start,
                    "time_stop_s": time_stop,
                    "freq_min_mhz": freq_start,
                    "freq_max_mhz": freq_stop,
                }
            )
        except Exception:
            return None

    def _current_time_mode_label(self) -> str:
        return "ut" if bool(getattr(self, "use_utc", False)) else "seconds"

    def _load_display_range_presets(self) -> list[dict]:
        raw = self._ui_settings.value(self.DISPLAY_RANGE_PRESETS_SETTINGS_KEY, "", type=str)
        return parse_display_range_presets_json(raw)

    def _save_display_range_presets(self, presets: list[dict]) -> None:
        self._ui_settings.setValue(self.DISPLAY_RANGE_PRESETS_SETTINGS_KEY, dump_display_range_presets_json(presets))

    def _display_range_preset_name_key(self, name) -> str:
        return " ".join(str(name or "").split()).casefold()

    def _apply_display_range_payload(self, payload: dict, *, show_errors: bool = True) -> bool:
        try:
            normalized = normalize_display_range(payload)
        except Exception as exc:
            self._show_display_range_warning(str(exc), show_errors=show_errors)
            return False
        return self._apply_display_range(
            normalized["time_start_s"],
            normalized["time_stop_s"],
            normalized["freq_min_mhz"],
            normalized["freq_max_mhz"],
            show_errors=show_errors,
        )

    def save_display_range_preset(self):
        payload = self._current_display_range_payload()
        if not payload:
            QMessageBox.information(self, tr("Save Display Range Preset"), tr("Load a FITS file before saving a display range preset."))
            return
        name, ok = QInputDialog.getText(self, tr("Save Display Range Preset"), tr("Preset name:"))
        if not ok or not str(name).strip():
            return
        try:
            preset = build_display_range_preset(
                str(name).strip(),
                payload,
                time_mode=self._current_time_mode_label(),
            )
        except Exception as exc:
            QMessageBox.warning(self, tr("Save Display Range Preset"), str(exc))
            return
        presets = self._load_display_range_presets()
        merged, replaced = upsert_display_range_preset(presets, preset)
        self._save_display_range_presets(merged)
        text = tr("Updated display range preset '{name}'.") if replaced else tr("Saved display range preset '{name}'.")
        self.statusBar().showMessage(text.format(name=preset["name"]), 3000)

    def apply_display_range_preset(self):
        presets = self._load_display_range_presets()
        if not presets:
            QMessageBox.information(self, tr("Apply Display Range Preset"), tr("No display range presets have been saved yet."))
            return
        names = [p["name"] for p in presets]
        choice, ok = QInputDialog.getItem(self, tr("Apply Display Range Preset"), tr("Choose preset:"), names, 0, False)
        if not ok or not choice:
            return
        selected = next((p for p in presets if p["name"] == choice), None)
        if not selected:
            return
        if self._apply_display_range_payload(dict(selected.get("range") or {})):
            self.statusBar().showMessage(tr("Applied display range preset '{choice}'.").format(choice=choice), 3000)

    def delete_display_range_preset(self):
        presets = self._load_display_range_presets()
        if not presets:
            QMessageBox.information(self, tr("Delete Display Range Preset"), tr("No display range presets are available."))
            return
        names = [p["name"] for p in presets]
        choice, ok = QInputDialog.getItem(self, tr("Delete Display Range Preset"), tr("Choose preset:"), names, 0, False)
        if not ok or not choice:
            return
        updated, removed = delete_display_range_preset(presets, str(choice))
        if removed:
            self._save_display_range_presets(updated)
            self.statusBar().showMessage(tr("Deleted display range preset '{choice}'.").format(choice=choice), 2500)

    def _view_config_visual_payload(self) -> dict:
        settings = self._preset_settings_payload()
        return {
            "use_db": bool(settings.get("use_db", False)),
            "use_utc": bool(settings.get("use_utc", False)),
            "noise_clip_low": float(settings.get("noise_clip_low", 0.0)),
            "noise_clip_high": float(settings.get("noise_clip_high", 0.0)),
            "noise_clip_scale": str(settings.get("noise_clip_scale", self.NOISE_CLIP_SCALE_LINEAR)),
            "cmap": str(settings.get("cmap") or "Custom"),
            "graph": dict(settings.get("graph") or {}),
        }

    def _build_view_config_payload(self, *, include_range: bool = True, include_visual: bool = True) -> dict | None:
        display_range = self._current_display_range_payload() if include_range else None
        if include_range and display_range is None:
            return None
        visual = self._view_config_visual_payload() if include_visual else {}
        try:
            config = build_view_config(
                display_range=display_range,
                visual=visual,
                time_mode=self._current_time_mode_label(),
            )
            config["_include_visual"] = bool(include_visual)
            return config
        except Exception:
            return None

    def _apply_view_config_visual(self, visual: dict, *, replot: bool = True) -> bool:
        settings = dict(visual or {})
        low, high, scale = self._noise_thresholds_from_mapping(
            settings,
            default_low=self.noise_clip_low,
            default_high=self.noise_clip_high,
            default_scale=self.noise_clip_scale,
        )
        self._set_noise_clip_state(low, high, scale=scale, sync_widgets=True)
        self._set_units_mode_state(bool(settings.get("use_db", False)))
        self._set_time_axis_state(bool(settings.get("use_utc", False)))

        cmap = self._usable_cmap_name(settings.get("cmap"))
        self.current_cmap_name = cmap
        blocked = self.cmap_combo.blockSignals(True)
        try:
            self.cmap_combo.setCurrentText(cmap)
        finally:
            self.cmap_combo.blockSignals(blocked)

        graph = dict(settings.get("graph") or {})
        graph_widgets = (
            self.remove_titles_chk,
            self.title_bold_chk,
            self.title_italic_chk,
            self.axis_bold_chk,
            self.axis_italic_chk,
            self.ticks_bold_chk,
            self.ticks_italic_chk,
            self.title_edit,
            self.font_combo,
            self.tick_font_spin,
            self.axis_font_spin,
            self.title_font_spin,
        )
        graph_blocks = [(widget, widget.blockSignals(True)) for widget in graph_widgets]
        try:
            self.remove_titles_chk.setChecked(bool(graph.get("remove_titles", self.remove_titles_chk.isChecked())))
            self.title_bold_chk.setChecked(bool(graph.get("title_bold", self.title_bold_chk.isChecked())))
            self.title_italic_chk.setChecked(bool(graph.get("title_italic", self.title_italic_chk.isChecked())))
            self.axis_bold_chk.setChecked(bool(graph.get("axis_bold", self.axis_bold_chk.isChecked())))
            self.axis_italic_chk.setChecked(bool(graph.get("axis_italic", self.axis_italic_chk.isChecked())))
            self.ticks_bold_chk.setChecked(bool(graph.get("ticks_bold", self.ticks_bold_chk.isChecked())))
            self.ticks_italic_chk.setChecked(bool(graph.get("ticks_italic", self.ticks_italic_chk.isChecked())))
            self.title_edit.setText(str(graph.get("title_override", self.title_edit.text())))
            restored_font = normalize_font_family(str(graph.get("font_family", "")))
            self.font_combo.setCurrentText(restored_font if restored_font else "Default")
            self.tick_font_spin.setValue(int(graph.get("tick_font_px", self.tick_font_spin.value())))
            self.axis_font_spin.setValue(int(graph.get("axis_label_font_px", self.axis_font_spin.value())))
            self.title_font_spin.setValue(int(graph.get("title_font_px", self.title_font_spin.value())))
        finally:
            for widget, was_blocked in graph_blocks:
                widget.blockSignals(was_blocked)

        if replot and self.raw_data is not None:
            data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(data, title=self.current_plot_type, keep_view=True)
        self._mark_project_dirty()
        return True

    def _apply_view_config_payload(self, config: dict, *, show_errors: bool = True) -> bool:
        try:
            normalized = normalize_view_config(config)
        except Exception as exc:
            if show_errors:
                QMessageBox.warning(self, tr("Import View Config"), str(exc))
            return False

        self._apply_view_config_visual(dict(normalized.get("visual") or {}), replot=False)
        if self.raw_data is not None:
            self._plot_data_internal(self._current_product_data(), title=self.current_plot_type, view=None)
        range_payload = normalized.get("range")
        if isinstance(range_payload, dict):
            return self._apply_display_range_payload(range_payload, show_errors=show_errors)
        return True

    @staticmethod
    def _view_config_path_with_extension(path: str) -> str:
        text = str(path or "").strip()
        if not text:
            return ""
        if text.lower().endswith(".efaview.json"):
            return text
        if text.lower().endswith(".json"):
            return text
        return f"{text}.efaview.json"

    def export_view_config(self):
        config = self._build_view_config_payload(include_range=True, include_visual=True)
        if not config:
            QMessageBox.information(self, tr("Export View Config"), tr("Load a FITS file before exporting a view config."))
            return
        default_name = self._view_config_path_with_extension(self._sanitize_export_stem(self.filename or "view_config"))
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Export View Config"),
            default_name,
            "e-CALLISTO View Config (*.efaview.json);;JSON Files (*.json)",
        )
        path = self._view_config_path_with_extension(path)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(dump_view_config_json(config))
        except Exception as exc:
            QMessageBox.critical(self, tr("Export View Config Failed"), tr("Could not write view config:\n{error}").format(error=exc))
            return
        QMessageBox.information(self, tr("Export View Config"), tr("View config saved:\n{path}").format(path=path))

    def import_view_config(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Import View Config"),
            "",
            "e-CALLISTO View Config (*.efaview.json);;JSON Files (*.json)",
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                config = parse_view_config_json(handle.read())
        except Exception as exc:
            QMessageBox.warning(self, tr("Import View Config Failed"), tr("Could not read view config:\n{error}").format(error=exc))
            return
        if self._apply_view_config_payload(config):
            QMessageBox.information(self, tr("Import View Config"), tr("View config applied."))

    def _clear_current_colorbar_artists(self) -> None:
        self._clear_swaves_panel_artists()

        cbar = getattr(self, "current_colorbar", None)
        cax = getattr(self, "current_cax", None)
        self.current_colorbar = None
        self.current_cax = None

        figure_axes = list(getattr(self.canvas.figure, "axes", []))
        for artist in (cbar, cax):
            if artist is None:
                continue
            try:
                axis = getattr(artist, "ax", None)
                if axis is not None:
                    if axis in figure_axes:
                        artist.remove()
                    continue
                if artist in figure_axes:
                    artist.remove()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # STEREO/SWAVES companion panel
    # ------------------------------------------------------------------

    def _swaves_active(self) -> bool:
        return bool(getattr(self, "_swaves_payload", None) is not None and self._swaves_visible)

    def _clear_swaves_panel_artists(self) -> None:
        cbar = getattr(self, "_swaves_colorbar", None)
        cax = getattr(self, "_swaves_cax", None)
        self._swaves_colorbar = None
        self._swaves_cax = None
        self._swaves_ax = None

        figure_axes = list(getattr(self.canvas.figure, "axes", []))
        for artist in (cbar, cax):
            if artist is None:
                continue
            try:
                axis = getattr(artist, "ax", None)
                if axis is not None:
                    if axis in figure_axes:
                        artist.remove()
                    continue
                if artist in figure_axes:
                    artist.remove()
            except Exception:
                pass

    def _build_main_axes(self):
        """Create the plotting axes, splitting the figure when SWAVES is loaded.

        The figure is cleared on every redraw, so the companion panel has to be
        rebuilt here each time rather than created once at start-up.
        """
        figure = self.canvas.figure
        self._swaves_colorbar = None

        if self._swaves_active():
            grid = figure.add_gridspec(2, 1, height_ratios=[1, 1], hspace=0.14)
            main_ax = figure.add_subplot(grid[0, 0])
            swaves_ax = figure.add_subplot(grid[1, 0], sharex=main_ax)
            swaves_ax.set_navigate(False)
            self._swaves_ax = swaves_ax
            self._swaves_cax = make_axes_locatable(swaves_ax).append_axes("right", size="5%", pad=0.1)
        else:
            main_ax = figure.add_subplot(111)
            self._swaves_ax = None
            self._swaves_cax = None

        self.canvas.ax = main_ax
        # One divider for the colour bar and the event strip: two dividers on
        # one axes would each reset its locator.
        divider = make_axes_locatable(main_ax)
        self.current_cax = divider.append_axes("right", size="5%", pad=0.1)
        self._event_strip_ax = None
        markers = self._event_strip_markers()
        if markers is not None:
            size = f"{min(40, 7 * len(markers.lanes))}%"
            self._event_strip_ax = divider.append_axes("top", size=size, pad=0.45, sharex=main_ax)
        return main_ax, self._swaves_ax

    def _swaves_clim(self, payload) -> tuple[float, float] | tuple[None, None]:
        vmin, vmax = percentile_data_limits(payload.intensity_db, 5.0, 98.0)
        if vmin is None or vmax is None:
            return finite_data_limits(payload.intensity_db)
        return vmin, vmax

    def _draw_swaves_span_marker(self, ax) -> None:
        """Outline the CALLISTO interval inside the wider SWAVES context window."""
        if self.time is None or len(self.time) == 0:
            return
        try:
            t0 = float(np.min(self.time))
            t1 = float(np.max(self.time))
        except Exception:
            return
        if not np.isfinite(t0) or not np.isfinite(t1) or t1 <= t0:
            return

        edge = "#ffffff"
        try:
            if self.theme is not None and not bool(getattr(self.theme, "is_dark", True)):
                edge = "#202020"
        except Exception:
            pass
        try:
            ax.axvspan(
                t0,
                t1,
                facecolor="none",
                edgecolor=edge,
                linewidth=1.2,
                linestyle="--",
                zorder=5,
            )
        except Exception:
            pass

    def _render_swaves_panel(self) -> None:
        ax = getattr(self, "_swaves_ax", None)
        payload = getattr(self, "_swaves_payload", None)
        if ax is None or payload is None or not self._swaves_visible:
            return

        try:
            image = ax.imshow(
                masked_display_data(payload.intensity_db),
                aspect="auto",
                extent=payload.matplotlib_extent(),
                cmap=self._plot_cmap(),
            )
            vmin, vmax = self._swaves_clim(payload)
            if vmin is not None and vmax is not None:
                image.set_clim(vmin, vmax)

            if self._swaves_cax is not None:
                self._swaves_colorbar = self.canvas.figure.colorbar(image, cax=self._swaves_cax)
                self._swaves_colorbar_label_text = payload.units_label
                self._swaves_colorbar.set_label(payload.units_label)

            ticks = log_frequency_ticks(float(payload.log_freq_rows[-1]), float(payload.log_freq_rows[0]))
            if ticks:
                ax.yaxis.set_major_locator(FixedLocator(ticks))
            ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: format_log_frequency(value)))
            ax.set_ylabel("Frequency")
            if ax is not self.canvas.ax:
                # Split view only: standalone sets its own centred title.
                ax.set_title(f"STEREO/SWAVES — {payload.spacecraft_label}", loc="left", fontsize=10)
                self._draw_swaves_span_marker(ax)
            ax.set_navigate(False)
        except Exception:
            self._swaves_colorbar = None

    def _apply_shared_time_limits(self) -> None:
        """Widen the shared x axis to cover both instruments' time ranges."""
        ax = getattr(self, "_swaves_ax", None)
        payload = getattr(self, "_swaves_payload", None)
        if ax is None or payload is None or ax is self.canvas.ax:
            return
        try:
            x0, x1 = payload.time_bounds()
        except Exception:
            return
        if self.time is not None and len(self.time):
            try:
                x0 = min(x0, float(np.min(self.time)))
                x1 = max(x1, float(np.max(self.time)))
            except Exception:
                pass
        if np.isfinite(x0) and np.isfinite(x1) and x1 > x0:
            self.canvas.ax.set_xlim(x0, x1)

    def _move_time_label_to_bottom_panel(self) -> None:
        """In split view only the lower panel carries the time ticks and label."""
        ax = getattr(self, "_swaves_ax", None)
        if ax is None or ax is self.canvas.ax:
            return
        try:
            label = self.canvas.ax.get_xlabel()
            self.canvas.ax.set_xlabel("")
            self.canvas.ax.tick_params(axis="x", labelbottom=False)
            ax.set_xlabel(label)
            ax.tick_params(axis="x", labelbottom=True)
        except Exception:
            pass

    def _style_swaves_axis(self) -> None:
        """Match the companion panel to the active theme and font settings."""
        ax = getattr(self, "_swaves_ax", None)
        if ax is None or ax is self.canvas.ax:
            return

        app = QApplication.instance()
        if app:
            pal = app.palette()
            base_bg = pal.color(QPalette.Base).name()
            fg = pal.color(QPalette.WindowText).name()
            mid = pal.color(QPalette.Mid).name()

            ax.set_facecolor(base_bg)
            for spine in ax.spines.values():
                spine.set_color(fg)
            ax.tick_params(axis="both", colors=fg, which="both")
            ax.xaxis.label.set_color(fg)
            ax.yaxis.label.set_color(fg)
            ax.title.set_color(fg)
            ax.grid(False)

            cbar = getattr(self, "_swaves_colorbar", None)
            if cbar is not None:
                try:
                    cax = cbar.ax
                    cax.set_facecolor(base_bg)
                    cax.tick_params(colors=fg)
                    cax.yaxis.label.set_color(fg)
                    for spine in cax.spines.values():
                        spine.set_color(fg)
                    cbar.outline.set_edgecolor(mid)
                except Exception:
                    pass

        fontfam = normalize_font_family(self.graph_font_family) or None
        weight = "bold" if self.ticks_bold else "normal"
        style = "italic" if self.ticks_italic else "normal"
        for label in list(ax.get_xticklabels()) + list(ax.get_yticklabels()):
            label.set_fontsize(self.tick_font_px)
            label.set_fontweight(weight)
            label.set_fontstyle(style)
            if fontfam:
                label.set_fontfamily(fontfam)

        axis_weight = "bold" if self.axis_bold else "normal"
        axis_style = "italic" if self.axis_italic else "normal"
        if self.remove_titles:
            ax.set_title("", loc="left")
            ax.set_ylabel("")
        else:
            for label_obj in (ax.xaxis.label, ax.yaxis.label):
                label_obj.set_fontsize(self.axis_label_font_px)
                label_obj.set_fontweight(axis_weight)
                label_obj.set_fontstyle(axis_style)
                if fontfam:
                    label_obj.set_fontfamily(fontfam)

        cbar = getattr(self, "_swaves_colorbar", None)
        if cbar is not None:
            try:
                cax = cbar.ax
                cax.tick_params(labelsize=self.tick_font_px)
                for label in cax.get_yticklabels():
                    label.set_fontsize(self.tick_font_px)
                    if fontfam:
                        label.set_fontfamily(fontfam)
                if self.remove_titles:
                    cbar.set_label("")
                else:
                    cbar.set_label(
                        getattr(self, "_swaves_colorbar_label_text", "") or cax.get_ylabel(),
                        fontsize=self.axis_label_font_px,
                        fontfamily=fontfam,
                        fontweight=axis_weight,
                        fontstyle=axis_style,
                    )
            except Exception:
                pass

    def _plot_swaves_only(self) -> None:
        """Draw SWAVES full-area when no CALLISTO spectrum is loaded."""
        payload = getattr(self, "_swaves_payload", None)
        if payload is None or not self._swaves_visible:
            return
        if not hasattr(self.canvas, "ax") or self.canvas.ax is None:
            return

        self._stop_rect_zoom()
        self._clear_current_colorbar_artists()
        self._clear_swaves_panel_artists()
        self.canvas.figure.clf()

        ax = self.canvas.figure.add_subplot(111)
        self.canvas.ax = ax
        self._swaves_ax = ax
        self._swaves_standalone = True
        self._swaves_cax = make_axes_locatable(ax).append_axes("right", size="5%", pad=0.1)
        self.current_cax = None

        self._render_swaves_panel()

        base = payload.base_utc

        def format_utc(value, _pos):
            try:
                moment = base + timedelta(seconds=float(value))
            except (OverflowError, ValueError):
                return ""
            span = abs(float(np.subtract(*ax.get_xlim())))
            if span <= 5 * 60:
                return f"{moment:%H:%M:%S}"
            return f"{moment:%H:%M}"

        ax.xaxis.set_major_formatter(FuncFormatter(format_utc))
        ax.set_xlabel("Time [UT]")
        ax.set_title(
            f"STEREO/SWAVES — {payload.spacecraft_label}  {payload.start_utc:%Y-%m-%d}",
            fontsize=14,
        )

        try:
            x0, x1 = payload.time_bounds()
            ax.set_xlim(x0, x1)
        except Exception:
            pass
        self._home_view = {"xlim": ax.get_xlim(), "ylim": ax.get_ylim()}

        self._apply_mpl_theme()
        style_axes(ax)
        self._style_swaves_axis()
        self.canvas.draw_idle()
        self._show_plot_canvas()
        self.statusBar().showMessage(tr("Loaded SWAVES: {spacecraft_label}").format(spacecraft_label=payload.spacecraft_label), 5000)

    def _plot_data_internal(self, data, title="Raw", view=None):
        self._stop_rect_zoom()

        if self.time is None or self.freqs is None:
            print("Time or frequency data not loaded. Skipping plot.")
            return

        if not hasattr(self.canvas, 'ax') or self.canvas.ax is None:
            print("Canvas not ready yet")
            return

        self._clear_current_colorbar_artists()
        self.canvas.ax.clear()
        self.canvas.figure.clf()
        self._swaves_standalone = False
        self._build_main_axes()

        cmap = self._plot_cmap()
        cax = self.current_cax

        # Show image (convert units for display if needed)
        display_data = self._intensity_for_display(data)

        self.current_display_data = display_data
        self._current_plot_source_data = np.asarray(data)
        im = self.canvas.ax.imshow(
            masked_display_data(rows_for_image(display_data, self.freqs)),
            aspect="auto",
            extent=matplotlib_extent(self.freqs, self.time, default_step=self._frequency_step_mhz),
            cmap=cmap,
        )
        vmin, vmax = self._display_levels() or finite_data_limits(display_data)
        if vmin is not None and vmax is not None:
            im.set_clim(vmin, vmax)
        self._draw_frequency_gap_hatches(self.canvas.ax)

        self.current_colorbar = self.canvas.figure.colorbar(im, cax=cax)

        label = f"Intensity [{self._intensity_unit_label()}]"
        self.current_colorbar.set_label(label)

        # Store label string so apply_graph_properties_live can re-style it
        self._colorbar_label_text = label

        plot_type = self._normalize_plot_type(title)
        # Set before the graph properties below, which build the title from it.
        self.current_plot_type = plot_type
        self.canvas.ax.set_ylabel("Frequency [MHz]")
        self.canvas.ax.set_title(self._default_graph_title(plot_type), fontsize=14)

        # The SWAVES panel already works in log10 coordinates, so only the
        # CALLISTO axis is rescaled here.
        if not self._swaves_standalone:
            self._apply_frequency_axis_scale(self.canvas.ax)

        # Draw the companion panel before capturing the home view: the shared
        # x axis spans the union of both instruments' time ranges.
        self._render_swaves_panel()
        self._apply_shared_time_limits()
        self._render_event_strip_mpl()

        # Save full-extent limits as the "home" view (used for Reset Selection after zoom/pan)
        self._home_view = {
            "xlim": self.canvas.ax.get_xlim(),
            "ylim": self.canvas.ax.get_ylim(),
        }

        self.format_axes()  # Format x-axis based on user selection (seconds/UT)
        self._restore_view(view)

        # Apply graph properties (title/font/sizes) after plot rebuild
        self.apply_graph_properties_live()

        # Now force the MPL colors/background to match the theme (dark/light)
        self._apply_mpl_theme()
        style_axes(self.canvas.ax)

        self.graph_group.setEnabled(True)
        self.canvas.draw_idle()

        try:
            self._refresh_accel_plot(data=data, title=plot_type, view=view, preserve_view=(view is not None))
        except Exception:
            pass
        self._render_goes_overlay()
        self._render_annotations()
        self._render_light_curve_overlay()
        self._render_measurement_overlay()

        if self._hardware_mode_enabled():
            self._show_accel_canvas()
        else:
            self._show_plot_canvas()
        self._sync_toolbar_enabled_states()
        self.statusBar().showMessage(tr("Loaded: {filename}").format(filename=self.filename), 5000)

    def _update_cursor_label_from_swaves(self, x: float, y: float) -> bool:
        """Status-bar readout for the SWAVES panel (log10(kHz) y coordinate)."""
        payload = getattr(self, "_swaves_payload", None)
        if payload is None:
            return False
        try:
            x_arr = np.asarray(payload.x_seconds, dtype=float)
            rows = np.asarray(payload.log_freq_rows, dtype=float)
            if x_arr.size == 0 or rows.size == 0:
                return False

            idx_x = int(np.argmin(np.abs(x_arr - float(x))))
            idx_y = int(np.argmin(np.abs(rows - float(y))))
            intensity = float(payload.intensity_db[idx_y, idx_x])

            moment = payload.base_utc + timedelta(seconds=float(x_arr[idx_x]))
            freq_text = format_log_frequency(float(rows[idx_y]))
            value_text = "n/a" if not np.isfinite(intensity) else f"{intensity:.2f} dB>bgnd"
            self.cursor_label.setText(
                f"SWAVES   t = {moment:%H:%M:%S} UT   |   f = {freq_text}   |   I = {value_text}"
            )
            return True
        except Exception:
            return False

    def on_mouse_motion_status(self, event):
        """Show time, frequency and intensity under cursor in status bar."""
        swaves_ax = getattr(self, "_swaves_ax", None)
        if (
            swaves_ax is not None
            and swaves_ax is not self.canvas.ax
            and event.inaxes is swaves_ax
            and event.xdata is not None
            and event.ydata is not None
        ):
            if self._update_cursor_label_from_swaves(float(event.xdata), float(event.ydata)):
                return

        in_axes = event.inaxes == self.canvas.ax and event.xdata is not None and event.ydata is not None
        if in_axes:
            if getattr(self, "_swaves_standalone", False):
                self._update_cursor_label_from_swaves(float(event.xdata), float(event.ydata))
                return
            self._update_cursor_label_from_xy(float(event.xdata), float(event.ydata), True)
            return

        xy = self._event_data_in_main_axes(event)
        if xy is None:
            self._update_cursor_label_from_xy(0.0, 0.0, False)
            return
        self._update_cursor_label_from_xy(float(xy[0]), float(xy[1]), True)

    def on_accel_mouse_motion_status(self, x: float, y: float, inside: bool):
        self._update_cursor_label_from_xy(float(x), float(y), bool(inside))

    def _update_cursor_label_from_xy(self, x: float, y: float, inside: bool):
        if not inside:
            self.cursor_label.setText(self._append_goes_peak_status("t = 0.00   |   f = 0.00 MHz   |   I = 0.00"))
            return

        if self.current_display_data is None or self.time is None or self.freqs is None:
            return

        time_arr = np.array(self.time)
        freq_arr = np.array(self.freqs)
        if time_arr.size == 0 or freq_arr.size == 0:
            return

        idx_x = int(np.argmin(np.abs(time_arr - float(x))))
        idx_y = int(np.argmin(np.abs(freq_arr - float(y))))

        ny, nx = self.current_display_data.shape
        if idx_x < 0 or idx_x >= nx or idx_y < 0 or idx_y >= ny:
            return

        t_val = time_arr[idx_x]
        f_val = freq_arr[idx_y]
        intensity = self.current_display_data[idx_y, idx_x]

        if self.use_utc and self.ut_start_sec is not None:
            total_seconds = self.ut_start_sec + t_val
            hours = int(total_seconds // 3600) % 24
            minutes = int((total_seconds % 3600) // 60)
            seconds = int(total_seconds % 60)
            time_str = f"{hours:02d}:{minutes:02d}:{seconds:02d} UT"
        else:
            time_str = f"{t_val:.2f} s"

        unit_label = self._intensity_unit_label()
        msg = (
            f"t = {time_str}   |   "
            f"f = {f_val:.2f} MHz   |   "
            f"I = {intensity:.2f} {unit_label}"
        )
        self.cursor_label.setText(self._append_goes_peak_status(msg))

    def _format_measurement_time(self, value: float) -> str:
        t_val = float(value)
        if self.use_utc and self.ut_start_sec is not None:
            total_seconds = int(round(float(self.ut_start_sec) + t_val))
            hours = int(total_seconds // 3600) % 24
            minutes = int((total_seconds % 3600) // 60)
            seconds = int(total_seconds % 60)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d} UT ({t_val:.3f} s)"
        return f"{t_val:.3f} s"

    @staticmethod
    def _measurement_points_for_plot(result: MeasurementResult) -> list[tuple[float, float]]:
        return [
            (float(result.point1.time_s), float(result.point1.frequency_mhz)),
            (float(result.point2.time_s), float(result.point2.frequency_mhz)),
        ]

    @staticmethod
    def _measurement_overlay_label(result: MeasurementResult) -> str:
        return (
            f"dt={result.duration_s:.3f} s\n"
            f"df={result.frequency_delta_mhz:.3f} MHz\n"
            f"{result.slope_mhz_s:.6f} MHz/s"
        )

    def _disconnect_measurement_mpl(self, *, restore_navigation: bool = False) -> None:
        cid = getattr(self, "_measurement_mpl_cid", None)
        if cid is not None:
            try:
                self.canvas.mpl_disconnect(cid)
            except Exception:
                pass
            self._measurement_mpl_cid = None
        if restore_navigation and not self._hardware_mode_enabled():
            for name in ("_cid_press", "_cid_motion", "_cid_release"):
                cid_existing = getattr(self, name, None)
                if cid_existing is not None:
                    try:
                        self.canvas.mpl_disconnect(cid_existing)
                    except Exception:
                        pass
            self._cid_press = self.canvas.mpl_connect("button_press_event", self.on_mouse_press)
            self._cid_motion = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
            self._cid_release = self.canvas.mpl_connect("button_release_event", self.on_mouse_release)

    def _clear_measurement_artists(self) -> None:
        for artist in list(getattr(self, "_measurement_artists", []) or []):
            try:
                artist.remove()
            except Exception:
                pass
        self._measurement_artists = []

    def _render_measurement_overlay(self) -> None:
        self._clear_measurement_artists()
        result = getattr(self, "_measurement_result", None)
        capture_points = list(getattr(self, "_measurement_capture_points", []) or [])

        if getattr(self, "accel_canvas", None) is not None and self.accel_canvas.is_available:
            try:
                if result is not None:
                    self.accel_canvas.show_measurement(
                        self._measurement_points_for_plot(result),
                        self._measurement_overlay_label(result),
                    )
                elif capture_points:
                    self.accel_canvas.show_measurement(capture_points)
                else:
                    self.accel_canvas.clear_measurement()
            except Exception:
                pass

        if self.canvas.ax is None:
            return
        points = []
        label = ""
        if result is not None:
            points = self._measurement_points_for_plot(result)
            label = self._measurement_overlay_label(result)
        elif capture_points:
            points = [(float(x), float(y)) for x, y in capture_points]
        if not points:
            try:
                self.canvas.draw_idle()
            except Exception:
                pass
            return

        xs = [float(p[0]) for p in points]
        ys = [float(p[1]) for p in points]
        try:
            scatter = self.canvas.ax.scatter(
                xs,
                ys,
                marker="o",
                s=46,
                facecolors="white",
                edgecolors="#18b4ff",
                linewidths=1.5,
                zorder=20,
            )
            self._measurement_artists.append(scatter)
            if len(points) >= 2:
                line, = self.canvas.ax.plot(xs[:2], ys[:2], color="#18b4ff", linewidth=1.8, zorder=19)
                self._measurement_artists.append(line)
                if label:
                    text = self.canvas.ax.text(
                        xs[-1],
                        ys[-1],
                        label,
                        color="white",
                        fontsize=9,
                        ha="left",
                        va="bottom",
                        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#0f172a", "edgecolor": "#18b4ff", "alpha": 0.82},
                        zorder=21,
                    )
                    self._measurement_artists.append(text)
        except Exception:
            self._measurement_artists = []
        try:
            self.canvas.draw_idle()
        except Exception:
            pass

    def _set_measurement_result(self, result: MeasurementResult, *, title: str | None = None) -> None:
        self._measurement_result = result
        self._measurement_capture_points = []
        self.measurement_readout.set_measurement(
            result,
            title=title,
            time_formatter=self._format_measurement_time,
        )
        self._render_measurement_overlay()
        self.statusBar().showMessage(
            tr("Measurement: dt={duration_s:.3f} s, df={frequency_delta_mhz:.3f} MHz, slope={slope_mhz_s:.6f} "
               "MHz/s").format(duration_s=result.duration_s, frequency_delta_mhz=result.frequency_delta_mhz, slope_mhz_s=result.slope_mhz_s),
            0,
        )
        self._sync_toolbar_enabled_states()

    def clear_ruler_measurement(self, *_, reset_readout: bool = True) -> None:
        self._disconnect_measurement_mpl(restore_navigation=True)
        self._measurement_result = None
        self._measurement_capture_points = []
        self._clear_measurement_artists()
        try:
            self.accel_canvas.clear_measurement()
            self.accel_canvas.stop_interaction_capture()
        except Exception:
            pass
        if reset_readout:
            self.measurement_readout.set_empty()
            self.statusBar().showMessage(tr("Ruler measurement cleared."), 2500)
        self._sync_toolbar_enabled_states()
        try:
            self.canvas.draw_idle()
        except Exception:
            pass

    def activate_ruler_tool(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Ruler Measurement"), tr("Load a FITS file first."))
            return
        self._disable_light_curve_click_mode()
        self._reset_annotation_mode()
        self._disconnect_measurement_mpl(restore_navigation=False)
        self._measurement_result = None
        self._measurement_capture_points = []
        self._clear_measurement_artists()
        try:
            self.accel_canvas.clear_measurement()
        except Exception:
            pass
        self.measurement_readout.set_pending(tr("Click the first point on the spectrum."))

        if self._hardware_mode_enabled():
            self._show_accel_canvas()
            self.accel_canvas.begin_measurement_capture()
            self.statusBar().showMessage(tr("Click two points to measure duration, frequency drift, and slope."), 6000)
            self._sync_toolbar_enabled_states()
            return

        self._show_plot_canvas()
        for name in ("_cid_press", "_cid_motion", "_cid_release"):
            cid_existing = getattr(self, name, None)
            if cid_existing is not None:
                try:
                    self.canvas.mpl_disconnect(cid_existing)
                except Exception:
                    pass
        self._measurement_mpl_cid = self.canvas.mpl_connect("button_press_event", self._on_measurement_mpl_click)
        self.statusBar().showMessage(tr("Click two points to measure duration, frequency drift, and slope."), 6000)
        self._sync_toolbar_enabled_states()

    def _on_measurement_mpl_click(self, event) -> None:
        if event.inaxes != self.canvas.ax:
            return
        if event.button == 3:
            self.clear_ruler_measurement()
            return
        if event.button not in (None, 1):
            return
        if event.xdata is None or event.ydata is None:
            return

        point = (float(event.xdata), float(event.ydata))
        if not self._measurement_capture_points:
            self._measurement_result = None
            self._measurement_capture_points = [point]
            self.measurement_readout.set_pending(tr("Click the second point on the same spectrum."))
            self._render_measurement_overlay()
            return

        points = [self._measurement_capture_points[0], point]
        try:
            result = calculate_two_point_measurement(points[0], points[1])
        except ValueError as exc:
            self._measurement_capture_points = []
            self._measurement_result = None
            self._render_measurement_overlay()
            self.measurement_readout.set_error(str(exc))
            self.statusBar().showMessage(str(exc), 4000)
            self._disconnect_measurement_mpl(restore_navigation=True)
            self._sync_toolbar_enabled_states()
            return

        self._disconnect_measurement_mpl(restore_navigation=True)
        self._set_measurement_result(result)

    def change_cmap(self, name):
        self._push_undo_state()
        self.current_cmap_name = name
        if self.raw_data is None:
            return
        data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
        self.plot_data(data, title=self.current_plot_type, keep_view=True)

    def get_current_cmap(self):
        if self.current_cmap_name == "Custom":
            colors = [(0.0, 'blue'), (0.5, 'red'), (1.0, 'yellow')]
            return mcolors.LinearSegmentedColormap.from_list('custom_RdYlBu', colors)
        else:
            return colormaps.get_cmap(self.current_cmap_name)

    def _on_accel_view_interaction_finished(self, prev_view, new_view):
        if not self._hardware_mode_enabled():
            return
        if prev_view and new_view and (not self._views_close(prev_view, new_view)):
            self._push_undo_view(prev_view)
        self._sync_toolbar_enabled_states()

    def _on_accel_rect_zoom_finished(self, prev_view, new_view):
        if not self._hardware_mode_enabled():
            return
        self.rect_zoom_active = False
        if prev_view and new_view and (not self._views_close(prev_view, new_view)):
            self._push_undo_view(prev_view)
        self.statusBar().showMessage(tr("Zoomed to selected region (still locked)."), 2500)
        self._sync_toolbar_enabled_states()

    def _on_accel_lasso_finished(self, verts):
        if not self._hardware_mode_enabled():
            return
        if self._annotation_mode == "polygon":
            self._on_annotation_polygon_finished(list(verts or []))
            self.lasso_active = False
            return
        if not self.lasso_active:
            return
        self.on_lasso_select(list(verts))

    def _commit_line_annotation(self, points):
        pts = [[float(x), float(y)] for x, y in list(points or [])[:2]]
        if len(pts) < 2:
            self._reset_annotation_mode()
            return
        ann = make_annotation(
            kind="line",
            points=pts,
            color=self._annotation_style_defaults["color"],
            line_width=self._annotation_style_defaults["line_width"],
            visible=self._annotations_visible,
        )
        self._add_annotation(ann)
        self._reset_annotation_mode()

    def _commit_text_annotation(self, point):
        try:
            x, y = point
        except Exception:
            self._reset_annotation_mode()
            return
        style = dict(self._annotation_pending_text_style or self._text_annotation_style_defaults())
        self._remember_text_annotation_style(style)
        ann = make_annotation(
            kind="text",
            points=[[float(x), float(y)]],
            text=self._annotation_pending_text,
            color=style["color"],
            line_width=self._annotation_style_defaults["line_width"],
            font_family=style["font_family"],
            font_size=style["font_size"],
            font_bold=style["font_bold"],
            font_italic=style["font_italic"],
            visible=self._annotations_visible,
        )
        self._add_annotation(ann)
        self._reset_annotation_mode()

    def _on_accel_annotation_capture_finished(self, kind: str, payload):
        if not self._hardware_mode_enabled():
            return

        kind_norm = str(kind or "").strip().lower()
        if self._annotation_mode == "move_text":
            if kind_norm == "text":
                self._move_selected_text_annotation_to(payload)
            else:
                self._reset_annotation_mode()
            return
        if kind_norm != str(self._annotation_mode or "").strip().lower():
            self._reset_annotation_mode()
            return

        if kind_norm == "polygon":
            self._on_annotation_polygon_finished(list(payload or []))
            return
        if kind_norm == "line":
            self._commit_line_annotation(payload)
            return
        if kind_norm == "text":
            self._commit_text_annotation(payload)
            return

        self._reset_annotation_mode()

    def _on_accel_annotation_capture_cancelled(self, kind: str):
        kind_norm = str(kind or "").strip().lower()
        active_mode = str(self._annotation_mode or "").strip().lower()
        if active_mode == "move_text" and kind_norm == "text":
            self._reset_annotation_mode()
            self.statusBar().showMessage(tr("Cancelled text label move."), 2500)
            return
        if kind_norm != active_mode:
            return
        self._reset_annotation_mode()
        self.statusBar().showMessage(
            {
                "polygon": tr("Cancelled polygon annotation."),
                "line": tr("Cancelled line annotation."),
                "text": tr("Cancelled text annotation."),
            }.get(kind_norm, tr("Cancelled annotation.")),
            2500,
        )

    def _on_accel_drift_point_added(self, x: float, y: float):
        self.drift_points.append((float(x), float(y)))
        self.accel_canvas.show_drift_points(self.drift_points, with_segments=False)

    def _on_accel_drift_capture_finished(self, points):
        self.drift_points = [(float(x), float(y)) for (x, y) in (points or [])]
        self.finish_drift_estimation()

    def _on_accel_measurement_capture_finished(self, points):
        if not self._hardware_mode_enabled():
            return
        pts = [(float(x), float(y)) for (x, y) in (points or [])]
        if len(pts) < 2:
            return
        try:
            result = calculate_two_point_measurement(pts[0], pts[1])
        except ValueError as exc:
            self._measurement_result = None
            self._measurement_capture_points = []
            try:
                self.accel_canvas.clear_measurement()
            except Exception:
                pass
            self.measurement_readout.set_error(str(exc))
            self.statusBar().showMessage(str(exc), 4000)
            self._sync_toolbar_enabled_states()
            return
        self._set_measurement_result(result)

    def on_scroll_zoom(self, event):
        """Smooth zoom using mouse scroll wheel."""
        if self._hardware_mode_enabled():
            return

        if self.lasso_active:
            return

        if getattr(self, "nav_locked", False) or getattr(self, "rect_zoom_active", False):
            return

        ax = self.canvas.ax

        # Mouse pointer must be inside the plot
        if event.inaxes != ax:
            return
        if event.xdata is None or event.ydata is None:
            return

        prev_view = self._capture_view()

        # Zoom factor
        base_scale = 1.15  # smooth and gentle zoom

        # Zoom IN
        if event.button == "up":
            scale_factor = 1 / base_scale
        # Zoom OUT
        elif event.button == "down":
            scale_factor = base_scale
        else:
            return

        # Current axis limits
        x_min, x_max = ax.get_xlim()
        y_min, y_max = ax.get_ylim()

        x_range = (x_max - x_min)
        y_range = (y_max - y_min)

        # Mouse location in data coords
        xdata = event.xdata
        ydata = event.ydata

        # Compute new ranges
        new_x_range = x_range * scale_factor
        new_y_range = y_range * scale_factor

        # Shift around mouse cursor
        x_shift = (xdata - x_min) * (1 - scale_factor)
        y_shift = (ydata - y_min) * (1 - scale_factor)

        new_x_min = x_min + x_shift
        new_x_max = new_x_min + new_x_range

        new_y_min = y_min + y_shift
        new_y_max = new_y_min + new_y_range

        # Apply limits
        ax.set_xlim(new_x_min, new_x_max)
        ax.set_ylim(new_y_min, new_y_max)

        if prev_view:
            self._push_undo_view(prev_view)

        self.canvas.draw_idle()
        self._sync_toolbar_enabled_states()

    def on_mouse_press(self, event):
        """
        Start panning with LEFT mouse button inside the main axes.
        (No modifier keys needed.)
        """
        if self._hardware_mode_enabled():
            return

        if self._handle_light_curve_click(
            event.xdata,
            event.ydata,
            inside=(event.inaxes == self.canvas.ax),
            button=event.button,
        ):
            return

        if getattr(self, "nav_locked", False) or getattr(self, "rect_zoom_active", False):
            return

        if self.lasso_active:
            return

        # Only react if we click inside the image axes
        if event.inaxes != self.canvas.ax:
            return

        # Left button = start pan
        if event.button == 1 and event.xdata is not None and event.ydata is not None:
            self._panning = True
            self._last_pan_xy = (event.xdata, event.ydata)
            self._pan_start_view = self._capture_view()

    def on_mouse_move(self, event):
        """
        Perform the pan movement while the left mouse button is held.
        """
        if self._hardware_mode_enabled():
            return

        if getattr(self, "nav_locked", False) or getattr(self, "rect_zoom_active", False):
            return

        if self.lasso_active:
            return

        # Only act if we are in panning mode and pointer is on data
        if not self._panning or event.xdata is None or event.ydata is None:
            return

        ax = self.canvas.ax

        # Previous mouse position in data coordinates
        x_prev, y_prev = self._last_pan_xy

        # Current mouse position
        x_curr, y_curr = event.xdata, event.ydata

        # Difference
        dx = x_prev - x_curr
        dy = y_prev - y_curr

        # Current limits
        x_min, x_max = ax.get_xlim()
        y_min, y_max = ax.get_ylim()

        # Shift both axes
        ax.set_xlim(x_min + dx, x_max + dx)
        ax.set_ylim(y_min + dy, y_max + dy)

        self.canvas.draw_idle()

        # Update last mouse position
        self._last_pan_xy = (x_curr, y_curr)

    def on_mouse_release(self, event):
        """
        Stop panning when the mouse button is released.
        """
        if self._hardware_mode_enabled():
            return

        self._panning = False
        self._last_pan_xy = None
        if getattr(self, "_pan_start_view", None):
            try:
                cur_view = self._capture_view()
                if cur_view and (not self._views_close(cur_view, self._pan_start_view)):
                    self._push_undo_view(self._pan_start_view)
            except Exception:
                pass
            finally:
                self._pan_start_view = None
                self._sync_toolbar_enabled_states()


    def activate_drift_tool(self):
        self._disable_light_curve_click_mode()
        self.statusBar().showMessage(tr("Click multiple points along the burst. Right-click or double-click to finish."),
                                     8000)
        self.drift_points = []
        if self._hardware_mode_enabled():
            self.accel_canvas.begin_drift_capture()
            self.accel_canvas.show_drift_points([], with_segments=False)
            return
        self.drift_click_cid = self.canvas.mpl_connect("button_press_event", self.on_drift_point_click)

    def on_drift_point_click(self, event):
        if not event.inaxes:
            return

        # Right-click or double-click to finish
        if event.button == 3 or event.dblclick:
            self.finish_drift_estimation()
            return

        self.drift_points.append((event.xdata, event.ydata))
        self.canvas.ax.plot(event.xdata, event.ydata, 'w*')
        self.canvas.draw()

    @staticmethod
    def _drift_summary(points):
        arr = np.asarray(points, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != 2:
            return None
        finite = np.isfinite(arr[:, 0]) & np.isfinite(arr[:, 1])
        arr = arr[finite]
        if arr.shape[0] < 2:
            return None

        order = np.argsort(arr[:, 0], kind="mergesort")
        arr = arr[order]
        dx = np.diff(arr[:, 0])
        dy = np.diff(arr[:, 1])
        valid = np.abs(dx) >= 1e-12
        if not np.any(valid):
            return None

        drift_rates = dy[valid] / dx[valid]
        segment_indices = np.flatnonzero(valid)
        start_idx = int(segment_indices[0])
        end_idx = int(segment_indices[-1] + 1)
        return {
            "points": arr,
            "avg_drift_mhz_s": float(np.mean(drift_rates)),
            "start_frequency_mhz": float(arr[start_idx, 1]),
            "end_frequency_mhz": float(arr[end_idx, 1]),
            "duration_s": float(arr[end_idx, 0] - arr[start_idx, 0]),
        }

    def finish_drift_estimation(self):
        if self._hardware_mode_enabled():
            self.accel_canvas.stop_interaction_capture()
        else:
            self.canvas.mpl_disconnect(self.drift_click_cid)

        if len(self.drift_points) < 2:
            self.statusBar().showMessage(tr("Need at least two points to estimate drift."), 4000)
            return

        summary = self._drift_summary(self.drift_points)
        if summary is None:
            self.statusBar().showMessage(tr("Need points with different time values to estimate drift."), 4000)
            return

        points = np.asarray(summary["points"], dtype=float)
        for i in range(len(points) - 1):
            x1, y1 = points[i]
            x2, y2 = points[i + 1]
            if abs(x2 - x1) < 1e-12:
                continue
            # Draw line between points
            if not self._hardware_mode_enabled():
                self.canvas.ax.plot([x1, x2], [y1, y2], linestyle='--', color='lime')

        if self._hardware_mode_enabled():
            self.accel_canvas.show_drift_points(points.tolist(), with_segments=True)
        else:
            self.canvas.ax.legend(["Drift Segments"])
            self.canvas.draw()

        self.statusBar().showMessage(
            tr("Average Drift Rate: {avg_drift_mhz_s:.4f} MHz/s, Start Frequency: {start_frequency_mhz:.3f}, "
               "End Frequency: {end_frequency_mhz:.3f}, Duration: {duration_s:.3f} s").format(avg_drift_mhz_s=summary['avg_drift_mhz_s'], start_frequency_mhz=summary['start_frequency_mhz'], end_frequency_mhz=summary['end_frequency_mhz'], duration_s=summary['duration_s']),
            0)
        notes = image_point_notes(self._image_picks(), [(points[:, 0], points[:, 1])])
        if notes:
            QMessageBox.information(self, tr("Estimate Drift Rate"), joined("\n\n", notes))

    def activate_lasso(self):
        if self.noise_reduced_data is None:
            QMessageBox.warning(self, tr("Error"), tr("Please apply background substraction before isolating a burst."))
            return

        self._disable_light_curve_click_mode()
        if self._hardware_mode_enabled():
            self.lasso_active = True
            self.accel_canvas.begin_lasso_capture()
            self.statusBar().showMessage(tr("Press, drag around the burst, and release to isolate."), 5000)
            return

        self.canvas.mpl_disconnect(self._cid_press)
        self.canvas.mpl_disconnect(self._cid_motion)
        self.canvas.mpl_disconnect(self._cid_release)

        self.lasso_active = True

        # Disconnect old lasso
        if self.lasso:
            try:
                self.lasso.disconnect_events()
            except Exception:
                pass
            self.lasso = None

        self.canvas.ax.set_title("Draw around the burst")
        self.canvas.draw()

        self.lasso = LassoSelector(self.canvas.ax, onselect=self.on_lasso_select)

    @staticmethod
    def _rendered_axis_centers(start, stop, count: int) -> np.ndarray:
        count = int(count)
        if count <= 0:
            return np.empty(0, dtype=float)
        step = (float(stop) - float(start)) / float(count)
        return float(start) + (np.arange(count, dtype=float) + 0.5) * step

    def _lasso_mask_coordinates(self, ny: int, nx: int) -> tuple[np.ndarray, np.ndarray]:
        # Match the mask grid to the rendered image, not the raw axis arrays.
        extent = matplotlib_extent(
            self.freqs,
            self.time,
            default_step=self._frequency_step_mhz,
        )
        x0, x1, y0, y1 = (float(extent[0]), float(extent[1]), float(extent[2]), float(extent[3]))
        x = self._rendered_axis_centers(x0, x1, nx)
        # Every channel is drawn at its own frequency.
        y = np.asarray(self.freqs, dtype=float).ravel()
        if y.size != ny:
            # imshow uses origin="upper" by default, so row 0 is rendered at the top edge.
            y = self._rendered_axis_centers(y1, y0, ny)
        return x, y

    def on_lasso_select(self, verts):

        if self.noise_reduced_data is None:
            print("Lasso used before data was prepared. Ignoring.")
            return

        verts_arr = np.asarray(verts, dtype=float)
        if verts_arr.ndim != 2 or verts_arr.shape[0] < 3 or verts_arr.shape[1] != 2:
            print("Invalid lasso selection. Ignoring.")
            return
        if not np.allclose(verts_arr[0], verts_arr[-1]):
            verts_arr = np.vstack([verts_arr, verts_arr[0]])

        path = Path(verts_arr, closed=True)

        ny, nx = self.noise_reduced_data.shape
        x, y = self._lasso_mask_coordinates(ny, nx)
        X, Y = np.meshgrid(x, y)

        coords = np.column_stack((X.flatten(), Y.flatten()))
        mask = path.contains_points(coords).reshape(ny, nx)

        self.lasso_mask = mask  # store for use later

        # Safely disconnect the lasso tool
        if self.lasso:
            try:
                self.lasso.disconnect_events()
            except Exception:
                pass
            self.lasso = None

        if not self._hardware_mode_enabled():
            self._cid_press = self.canvas.mpl_connect("button_press_event", self.on_mouse_press)
            self._cid_motion = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
            self._cid_release = self.canvas.mpl_connect("button_release_event", self.on_mouse_release)
        self.lasso_active = False
        # Defer drawing to avoid crash during event handling
        QTimer.singleShot(0, lambda: self._plot_isolated_burst(mask))

    def _plot_isolated_burst(self, mask):
        self._push_undo_state()
        self.noise_reduced_original = np.asarray(self.noise_reduced_data, dtype=np.float32).copy()
        self.noise_reduced_original_plot_type = self._normalize_plot_type(
            getattr(self, "current_plot_type", "Background Subtracted")
        )
        # Build isolated data array
        burst_isolated = np.zeros_like(self.noise_reduced_data, dtype=np.float32)
        burst_isolated[mask] = self.noise_reduced_data[mask]
        gap_rows = invalid_row_mask(self.noise_reduced_data, self._current_gap_row_mask())
        if np.any(gap_rows):
            burst_isolated[gap_rows, :] = np.nan

        self._clear_current_colorbar_artists()

        # Clear figure
        self.canvas.ax.clear()
        self.canvas.figure.clf()
        self.canvas.ax = self.canvas.figure.add_subplot(111)
        style_axes(self.canvas.ax)

        cmap = self._plot_cmap()

        # === CREATE COLORBAR AXIS HERE (must exist before colorbar) ===
        divider = make_axes_locatable(self.canvas.ax)
        cax = divider.append_axes("right", size="5%", pad=0.1)
        self.current_cax = cax

        # Keep the colors of the plot the burst was cut from: the threshold
        # limits when set, otherwise the full range of the processed data.
        display_burst = self._intensity_for_display(burst_isolated)
        vmin, vmax = self._threshold_display_levels() or self._intensity_range_for_display(
            self.noise_vmin, self.noise_vmax
        )

        im = self.canvas.ax.imshow(
            masked_display_data(rows_for_image(display_burst, self.freqs)),
            aspect="auto",
            extent=matplotlib_extent(self.freqs, self.time, default_step=self._frequency_step_mhz),
            cmap=cmap,
            vmin=vmin,
            vmax=vmax,
        )
        self._draw_frequency_gap_hatches(self.canvas.ax)

        self.current_display_data = display_burst
        self._current_plot_source_data = np.asarray(burst_isolated)

        # Create new colorbar
        self.current_colorbar = self.canvas.figure.colorbar(im, cax=cax)
        self._colorbar_label_text = f"Intensity [{self._intensity_unit_label()}]"
        self.current_colorbar.set_label(self._colorbar_label_text)

        # Labels
        self.canvas.ax.set_title("Isolated Burst")
        self.canvas.ax.set_ylabel("Frequency [MHz]")

        # Save full-extent limits as the "home" view (used for Reset Selection after zoom/pan)
        self._home_view = {
            "xlim": self.canvas.ax.get_xlim(),
            "ylim": self.canvas.ax.get_ylim(),
        }

        self.format_axes()

        # Keep graph styling consistent (fonts) then apply theme colors
        self.apply_graph_properties_live()
        self._apply_mpl_theme()

        self.canvas.draw_idle()
        self._refresh_accel_plot(data=burst_isolated, title="Isolated Burst", preserve_view=False)
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
        else:
            self._show_plot_canvas()

        # Replace display data with isolated data
        self.noise_reduced_data = burst_isolated
        self.current_plot_type = "Isolated Burst"

        self.statusBar().showMessage(tr("Burst isolated using lasso"), 4000)

    def plot_max_intensities(self):
        # Ensure any active lasso from the main plot is fully disconnected
        if getattr(self, "lasso", None):
            try:
                self.lasso.disconnect_events()
            except Exception:
                pass
            self.lasso = None

        ws = self._workspace()
        active = analysis_workspace.active_entry(ws)
        if active is None and not getattr(self, "_max_replace_without_asking", False):
            # The first lane: the user names its session before it is made.
            self.new_analysis_session()
            return
        has_maxima = bool(active and ((active.get("session") or {}).get("max_intensity") or {}).get("time_channels") is not None)
        if has_maxima and not getattr(self, "_max_replace_without_asking", False):
            choice = self._ask_new_or_replace_session(str(active.get("name") or ""))
            if choice == "new":
                self.new_analysis_session()
                return
            if choice != "replace":
                return
        self._open_or_focus_max_dialog(auto_open_analyzer=False, prefer_current_plot=True)

    def _ask_new_or_replace_session(self, name: str) -> str:
        """"new", "replace" or "" (cancelled), when Max Intensities would overwrite a session."""
        box = QMessageBox(self)
        box.setWindowTitle(tr("Maximum Intensities"))
        box.setText(
            tr("The analysis session {name} already has maximum intensities.\n\n"
               "Start a new named session from the plot on show (another lane), or replace them in {name}?").format(name=name)
        )
        new_button = box.addButton(tr("New Session…"), QMessageBox.ButtonRole.AcceptRole)
        replace_button = box.addButton(tr("Replace in {name}").format(name=name), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(new_button)
        box.exec()
        clicked = box.clickedButton()
        if clicked is new_button:
            return "new"
        if clicked is replace_button:
            return "replace"
        return ""

    def _pixmap_to_rgba_array(self, pixmap: QPixmap) -> np.ndarray:
        image = pixmap.toImage().convertToFormat(QImage.Format_RGBA8888)
        return self._qimage_to_rgba_array(image)

    def _qimage_to_rgba_array(self, image: QImage) -> np.ndarray:
        width = image.width()
        height = image.height()
        ptr = image.bits()
        size = int(image.sizeInBytes())
        if hasattr(ptr, "setsize"):
            ptr.setsize(size)
        arr = np.frombuffer(ptr, dtype=np.uint8, count=size).reshape((height, image.bytesPerLine()))
        return arr[:, : width * 4].reshape((height, width, 4)).copy()

    def _pick_export_path_for_figure(self, caption: str, default_name: str, filters: str, default_filter: str = None):
        """
        Linux keeps using the shared helper because it preserves the selected
        name filter reliably in the save dialog.
        """
        if self._hardware_mode_enabled() and not sys.platform.startswith("linux"):
            path, chosen_filter = QFileDialog.getSaveFileName(
                self,
                caption,
                export_default_name(default_name, filters, default_filter),
                filters,
                default_filter or "",
            )
            if not path:
                return "", ""
            # A suffix the filters offer, else the selected filter's (a title's
            # ".fit-Background Subtracted" is no format).
            return resolve_export_path(path, chosen_filter, filters)

        return pick_export_path(
            self,
            caption,
            default_name,
            filters,
            default_filter=default_filter,
        )

    # ------------------------------------------------------------------
    # OriginPro-style figures for Export Figure and the project report
    # ------------------------------------------------------------------

    def _origin_graph_text(self) -> GraphText:
        """The Graph Properties font, sizes and emphasis, for an Origin-style figure."""
        return GraphText(
            font_family=normalize_font_family(self.graph_font_family) or "",
            tick_size=float(self.tick_font_px),
            label_size=float(self.axis_label_font_px),
            title_size=float(self.title_font_px),
            title_bold=bool(self.title_bold),
            title_italic=bool(self.title_italic),
            axis_bold=bool(self.axis_bold),
            axis_italic=bool(self.axis_italic),
            ticks_bold=bool(self.ticks_bold),
            ticks_italic=bool(self.ticks_italic),
        )

    def _origin_goes_overlay(self) -> GoesOverlay | None:
        selected = self._selected_goes_overlay_channels()
        payload = self._goes_overlay_payload if (self._goes_overlay_enabled and selected) else None
        if payload is None:
            return None
        series = []
        for key, item in self._goes_overlay_visible_series(payload, selected_channels=selected):
            try:
                xs = np.asarray(self._goes_payload_field(item, "x_seconds", []), dtype=float)
                flux = np.asarray(self._goes_payload_field(item, "flux_wm2", []), dtype=float)
            except Exception:
                continue
            width = GOES_OVERLAY_LINE_WIDTH + (0.2 if key == "xrsb" else 0.0)
            series.append((xs, flux, GOES_OVERLAY_CHANNEL_COLORS.get(key, "#ffffff"), width))
        return GoesOverlay(series) if series else None

    def _origin_swaves_panel(self) -> SwavesPanel | None:
        payload = getattr(self, "_swaves_payload", None)
        if payload is None:
            return None
        vmin, vmax = self._swaves_clim(payload)
        span = None
        if self.time is not None and len(self.time):
            try:
                span = (float(np.min(self.time)), float(np.max(self.time)))
            except Exception:
                span = None
        titles = not self.remove_titles
        return SwavesPanel(
            image=SpectrumImage(
                payload.intensity_db,
                payload.matplotlib_extent(),
                self._plot_cmap(),
                (vmin, vmax) if vmin is not None and vmax is not None else None,
                payload.units_label if titles else "",
            ),
            title=f"STEREO/SWAVES — {payload.spacecraft_label}" if titles else "",
            y_label="Frequency" if titles else "",
            time_bounds=payload.time_bounds(),
            callisto_span=span,
        )

    def _origin_annotations(self) -> list[dict]:
        if not getattr(self, "_annotations_visible", True):
            return []
        annotations = []
        for ann in list(getattr(self, "_annotations", []) or []):
            if not isinstance(ann, dict):
                continue
            if ann.get("kind") == "text":
                annotations.append({**ann, **self._annotation_text_style(ann)})
            else:
                annotations.append(dict(ann))
        return annotations

    def _origin_measurement(self) -> Measurement | None:
        result = getattr(self, "_measurement_result", None)
        if result is not None:
            return Measurement(self._measurement_points_for_plot(result), self._measurement_overlay_label(result))
        points = [(float(x), float(y)) for x, y in list(getattr(self, "_measurement_capture_points", []) or [])]
        return Measurement(points) if points else None

    def _origin_spectrum_graph(
        self,
        data,
        *,
        plot_type: str | None = None,
        view=None,
        levels: tuple[float, float] | None = None,
        light_curves: list[dict] | None = None,
        annotations: list[dict] | None = None,
        measurement: Measurement | None = None,
        include_goes: bool = True,
        include_swaves: bool = False,
    ) -> SpectrumGraph | None:
        """The loaded spectrum and the chosen overlays, as the Origin-style figure draws them."""
        if data is None or self.freqs is None or self.time is None:
            return None
        try:
            arr = np.asarray(data)
            if arr.ndim != 2 or arr.size == 0:
                return None
            display = np.asarray(self._intensity_for_display(arr), dtype=float)
            extent = matplotlib_extent(self.freqs, self.time, default_step=self._frequency_step_mhz)
        except Exception:
            return None

        data_low, data_high = finite_data_limits(display)
        if levels is not None and data_low is not None:
            if min(float(levels[1]), data_high) < max(float(levels[0]), data_low):
                levels = None  # left over from another spectrum: they miss this one entirely
        if levels is None:
            levels = self._display_levels() or (data_low, data_high)
        if levels[0] is None or levels[1] is None:
            levels = None

        utc = bool(self.use_utc and self.ut_start_sec is not None)
        if self.remove_titles:
            title = x_label = y_label = colorbar_label = ""
        else:
            title = self.graph_title_override or self._default_graph_title(self._normalize_plot_type(plot_type))
            x_label = "Time [UT]" if utc else "Time [s]"
            y_label = "Frequency [MHz]"
            colorbar_label = f"Intensity [{self._intensity_unit_label()}]"

        gap_spans = []
        gap_mask = self._current_gap_row_mask()
        if gap_mask is not None:
            try:
                default_step = float(self._frequency_step_mhz) if self._frequency_step_mhz else 1.0
                gap_spans = frequency_gap_spans(self.freqs, gap_mask, default_step=default_step)
            except Exception:
                gap_spans = []

        log_bounds = None
        if self._frequency_axis_is_log() and self._frequency_axis_log_usable():
            log_bounds = self._positive_frequency_bounds()

        return SpectrumGraph(
            image=SpectrumImage(
                rows_for_image(display, self.freqs), extent, self._plot_cmap(), levels, colorbar_label
            ),
            title=title,
            x_label=x_label,
            y_label=y_label,
            ut_start_sec=float(self.ut_start_sec) if utc else None,
            # A view that misses the spectrum is a stale default, not a zoom.
            view=self._dynamic_spectrum_view_for_extent(view, extent),
            log_frequency_bounds=log_bounds,
            gap_spans=gap_spans,
            light_curves=list(light_curves or []),
            annotations=list(annotations or []),
            goes=self._origin_goes_overlay() if include_goes else None,
            measurement=measurement,
            swaves=self._origin_swaves_panel() if include_swaves else None,
            events=self._event_strip_markers(),
            text=self._origin_graph_text(),
        )

    def _build_origin_export_figure(self) -> Figure | None:
        """What the main plot shows, overlays and zoom included, as an OriginPro graph."""
        data = self._current_dynamic_spectrum_source_data()
        light_curves = []
        if self._light_curve_records_payload():
            light_curves, _valid, _reason = self._build_active_light_curve_overlays()
        graph = self._origin_spectrum_graph(
            data,
            plot_type=self.current_plot_type,
            view=self._capture_view(),
            levels=self._current_dynamic_spectrum_levels(),
            light_curves=light_curves,
            annotations=self._origin_annotations(),
            measurement=self._origin_measurement(),
            include_goes=True,
            include_swaves=self._swaves_active(),
        )
        return dynamic_spectrum_figure(graph) if graph is not None else None

    def export_figure(self):
        """Save the main plot as an OriginPro-style graph; the screen keeps its own look."""
        if not self.filename:
            QMessageBox.warning(self, tr("No File Loaded"), tr("Load a FITS file before exporting."))
            return

        if self._hardware_mode_enabled():
            base_title = str(self.graph_title_override or self._default_graph_title(self.current_plot_type)).strip()
            default_name = self._sanitize_export_stem(base_title)
        else:
            default_name = self._sanitize_export_stem(self._current_graph_title_for_export())

        file_path, ext = self._pick_export_path_for_figure(
            tr("Export Figure"),
            default_name,
            FIGURE_EXPORT_FILTERS,
            default_filter="PNG (*.png)",
        )

        if not file_path:
            return

        if sys.platform.startswith("win") and file_path.lower().startswith("c:\\program files"):
            QMessageBox.warning(
                self,
                tr("Permission Denied"),
                tr("Windows does not allow saving files inside Program Files.\n"
                   "Please choose another folder such as Documents or Desktop.")
            )
            return

        try:
            # `ext` is the picker's format, or a filter's text from older callers.
            chosen = str(ext or "")
            if chosen and "*." not in chosen:
                chosen = f"*.{chosen.strip().lstrip('.').lower()}"
            file_path, _ = resolve_export_path(file_path, chosen, FIGURE_EXPORT_FILTERS)
            fig = self._build_origin_export_figure()
            if fig is None:
                raise RuntimeError("There is no dynamic spectrum to export.")
            save_figure(fig, file_path, tight=True)
            QMessageBox.information(self, tr("Export Complete"), tr("Figure saved:\n{file_path}").format(file_path=file_path))
        except Exception as e:
            QMessageBox.critical(self, tr("Export Failed"), tr("An error occurred:\n{error}").format(error=e))

    def _recommend_bitpix_for_export(self, data: np.ndarray) -> int:
        """
        Recommend a FITS BITPIX (8/16/32, or -32 for decimals) based on the data.

        CALLISTO raw files are typically 8-bit, but combined/processed data can exceed that.
        Whole numbers cannot hold decimals (3.7 dB) or empty samples, so those stay floats.
        JavaViewer cannot read BITPIX=-64, so we avoid float64 exports.
        """
        try:
            arr = np.asarray(data)
            if arr.size == 0:
                return 16
            finite = np.isfinite(arr)
            if not np.any(finite):
                return 16
            if not np.all(finite) or np.any(arr != np.rint(arr)):
                return -32
            mn = float(np.nanmin(arr))
            mx = float(np.nanmax(arr))
        except Exception:
            return 16

        if 0.0 <= mn and mx <= 255.0:
            return 8
        if -32768.0 <= mn and mx <= 32767.0:
            return 16
        return 32

    def _cast_data_for_bitpix(self, data: np.ndarray, bitpix: int) -> np.ndarray:
        arr = np.asarray(data)
        if int(bitpix) == -32:
            return arr.astype(np.float32)
        arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)

        if int(bitpix) == 8:
            out = np.rint(arr)
            out = np.clip(out, 0, 255)
            return out.astype(np.uint8, copy=False)

        if int(bitpix) == 16:
            info = np.iinfo(np.int16)
            out = np.rint(arr)
            out = np.clip(out, info.min, info.max)
            return out.astype(np.int16, copy=False)

        if int(bitpix) == 32:
            info = np.iinfo(np.int32)
            out = np.rint(arr)
            out = np.clip(out, info.min, info.max)
            return out.astype(np.int32, copy=False)

        raise ValueError(f"Unsupported BITPIX: {bitpix}")

    def _sanitize_primary_header_for_export(self, hdr: fits.Header) -> fits.Header:
        # Structural/scaling keywords are determined from the data by Astropy.
        for key in ("SIMPLE", "BITPIX", "NAXIS", "NAXIS1", "NAXIS2", "EXTEND", "BSCALE", "BZERO", "BLANK"):
            try:
                hdr.remove(key, ignore_missing=True, remove_all=True)
            except Exception:
                pass
        return hdr

    def _axis_kind_from_name(self, name: str) -> str | None:
        n = str(name or "").strip().lower()
        if n in ("freq", "frequency", "freqs", "frequency_mhz", "freq_mhz"):
            return "freq"
        if n in ("time", "times", "time_s", "time_sec", "seconds", "sec"):
            return "time"
        if "freq" in n:
            return "freq"
        if n.startswith("time"):
            return "time"
        return None

    def _update_axis_table_hdu(self, hdu, freqs: np.ndarray, times: np.ndarray) -> bool:
        data = getattr(hdu, "data", None)
        if data is None:
            return False
        dtype = getattr(data, "dtype", None)
        names = list(getattr(dtype, "names", []) or [])
        if not names:
            return False

        axis_map: dict[str, np.ndarray] = {}
        for name in names:
            kind = self._axis_kind_from_name(name)
            if kind == "freq":
                axis_map[name] = freqs
            elif kind == "time":
                axis_map[name] = times

        if not axis_map:
            extname = str(hdu.header.get("EXTNAME", "")).lower()
            if "freq" in extname and len(names) == 1:
                axis_map[names[0]] = freqs
            elif "time" in extname and len(names) == 1:
                axis_map[names[0]] = times

        if not axis_map:
            return False

        old_rows = int(data.shape[0]) if hasattr(data, "shape") and len(data.shape) > 0 else 0
        row_lengths = []
        for name, axis in axis_map.items():
            field_dtype = dtype.fields[name][0]
            if field_dtype.shape == ():
                row_lengths.append(len(axis))

        if row_lengths:
            nrows = row_lengths[0]
            for length in row_lengths[1:]:
                if length != nrows:
                    nrows = max(row_lengths)
                    break
        else:
            nrows = old_rows if old_rows > 0 else 1

        new_descr = []
        for name in names:
            field_dtype = dtype.fields[name][0]
            base = field_dtype.base
            if name in axis_map:
                if field_dtype.shape == ():
                    new_descr.append((name, base))
                else:
                    new_descr.append((name, base, (len(axis_map[name]),)))
            else:
                if field_dtype.shape == ():
                    new_descr.append((name, field_dtype))
                else:
                    new_descr.append((name, base, field_dtype.shape))

        new_dtype = np.dtype(new_descr)
        new_data = np.zeros(nrows, dtype=new_dtype)

        for name, axis in axis_map.items():
            axis_arr = np.asarray(axis)
            target = new_data[name]
            if target.ndim == 1:
                axis_cast = axis_arr.astype(target.dtype, copy=False)
                if axis_cast.shape[0] < nrows:
                    pad = np.zeros(nrows, dtype=target.dtype)
                    pad[:axis_cast.shape[0]] = axis_cast
                    axis_cast = pad
                elif axis_cast.shape[0] > nrows:
                    axis_cast = axis_cast[:nrows]
                new_data[name] = axis_cast
            else:
                vec_len = target.shape[1]
                axis_cast = axis_arr.astype(target.dtype, copy=False)
                if axis_cast.shape[0] < vec_len:
                    pad = np.zeros(vec_len, dtype=target.dtype)
                    pad[:axis_cast.shape[0]] = axis_cast
                    axis_cast = pad
                elif axis_cast.shape[0] > vec_len:
                    axis_cast = axis_cast[:vec_len]
                new_data[name][:] = axis_cast

        for name in names:
            if name in axis_map:
                continue
            try:
                old_col = data[name]
                if old_col.shape == new_data[name].shape:
                    new_data[name] = old_col
                else:
                    if old_col.size > 0:
                        new_data[name][0] = old_col[0]
                        if new_data[name].shape[0] > 1:
                            new_data[name][1:] = new_data[name][0]
            except Exception:
                pass

        hdu.data = new_data
        try:
            hdu.update_header()
        except Exception:
            pass
        return True

    def _build_export_hdul_from_template(
        self,
        template_hdul: fits.HDUList,
        primary: fits.PrimaryHDU,
        freqs: np.ndarray,
        times: np.ndarray,
    ) -> tuple[fits.HDUList, bool]:
        new_hdus = [primary]
        updated_any = False
        for hdu in template_hdul[1:]:
            new_hdu = hdu.copy()
            if isinstance(new_hdu, (fits.BinTableHDU, fits.TableHDU)):
                if self._update_axis_table_hdu(new_hdu, freqs, times):
                    updated_any = True
            new_hdus.append(new_hdu)
        return fits.HDUList(new_hdus), updated_any

    def export_to_fits(self):
        if self.raw_data is None or self.freqs is None or self.time is None:
            QMessageBox.warning(self, tr("No Data"), tr("Load a FITS file before exporting."))
            return

        # Pick exactly what is currently shown
        data_to_save = getattr(self, "current_display_data", None)
        if data_to_save is None:
            data_to_save = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data

        # Choose BITPIX for compatibility (JavaViewer does not support BITPIX=-64)
        from_image = getattr(self, "_image_source", None) is not None
        rec_bitpix = -32 if from_image else self._recommend_bitpix_for_export(data_to_save)
        bitpix_items = [
            tr("Auto (Recommended: {rec_bitpix})").format(rec_bitpix=rec_bitpix),
            tr("-32 (32-bit float)"),
            tr("8 (unsigned byte)"),
            tr("16 (signed int16)"),
            tr("32 (signed int32)"),
        ]
        chosen, ok = QInputDialog.getItem(
            self,
            tr("Export FITS - BITPIX"),
            tr("Choose BITPIX for the exported FITS:"),
            bitpix_items,
            0,
            False,
        )
        if not ok:
            return

        bitpix = rec_bitpix
        try:
            if isinstance(chosen, str) and chosen.strip().startswith("8"):
                bitpix = 8
            elif isinstance(chosen, str) and chosen.strip().startswith("16"):
                bitpix = 16
            elif isinstance(chosen, str) and chosen.strip().startswith("32"):
                bitpix = 32
            elif isinstance(chosen, str) and chosen.strip().startswith("-32"):
                bitpix = -32
        except Exception:
            bitpix = rec_bitpix

        try:
            export_data = self._cast_data_for_bitpix(data_to_save, bitpix)
        except Exception as e:
            QMessageBox.critical(self, tr("Export Failed"), tr("Could not convert data for BITPIX={bitpix}:\n{error}").format(bitpix=bitpix, error=e))
            return

        default_name = f"{self._sanitize_export_stem(self._current_graph_title_for_export())}.fit"

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Export to FITS"),
            default_name,
            "FITS files (*.fit *.fits *.fit.gz *.fits.gz)"
        )
        if not save_path:
            return

        # Ensure extension
        lower = save_path.lower()
        if not (lower.endswith(".fit") or lower.endswith(".fits") or lower.endswith(".fit.gz") or lower.endswith(
                ".fits.gz")):
            save_path += ".fit"

        # Header template
        if self._fits_header0 is not None:
            hdr0 = self._fits_header0.copy()
        else:
            hdr0 = fits.Header()

        hdr0 = self._sanitize_primary_header_for_export(hdr0)
        if from_image and self._normalize_plot_type(self.current_plot_type) != "Raw":
            forget_clipping(hdr0)

        # Mark what this file is
        hdr0["HISTORY"] = "Exported by e-CALLISTO FITS Analyzer"
        hdr0["HISTORY"] = f"Export plot type: {self.current_plot_type}"
        hdr0["HISTORY"] = f"Units shown: {self._intensity_unit_label()}"

        if self._is_combined:
            hdr0["COMBINED"] = True
            if self._combined_mode:
                hdr0["COMBMETH"] = str(self._combined_mode)
            hdr0["NFILES"] = len(self._combined_sources) if self._combined_sources else 0
            if self._combined_sources:
                hdr0["HISTORY"] = f"First source: {os.path.basename(self._combined_sources[0])}"
                hdr0["HISTORY"] = f"Last source: {os.path.basename(self._combined_sources[-1])}"
        else:
            hdr0["COMBINED"] = False
            if self._fits_source_path:
                hdr0["HISTORY"] = f"Source: {os.path.basename(self._fits_source_path)}"

        # Save BUNIT if you want the file to be self-describing
        hdr0["BUNIT"] = self._intensity_unit_label()

        primary = fits.PrimaryHDU(data=export_data, header=hdr0)
        try:
            primary.header["BSCALE"] = 1
            primary.header["BZERO"] = 0
        except Exception:
            pass
        try:
            primary.header["DATAMIN"] = float(np.nanmin(export_data))
            primary.header["DATAMAX"] = float(np.nanmax(export_data))
        except Exception:
            pass

        freqs = np.asarray(self.freqs, dtype=np.float32)
        times = np.asarray(self.time, dtype=np.float32)

        hdul = None
        updated_any = False
        template_path = self._fits_source_path
        if not template_path and self._combined_sources:
            template_path = self._combined_sources[0]
        if template_path and os.path.exists(template_path):
            try:
                with fits.open(template_path, memmap=False) as tmpl:
                    hdul, updated_any = self._build_export_hdul_from_template(tmpl, primary, freqs, times)
            except Exception:
                hdul = None
                updated_any = False

        if hdul is not None and self._is_combined and not updated_any:
            hdul = None

        if hdul is None:
            try:
                cols = fits.ColDefs([
                    fits.Column(name="FREQUENCY", format=f"{freqs.size}E", array=[freqs]),
                    fits.Column(name="TIME", format=f"{times.size}E", array=[times]),
                ])
                axis_hdu = fits.BinTableHDU.from_columns(cols)
                axis_hdu.header["EXTNAME"] = "AXIS"
                hdul = fits.HDUList([primary, axis_hdu])
            except Exception:
                hdul = fits.HDUList([primary])

        try:
            hdul[0].header["EXTEND"] = True if len(hdul) > 1 else False
        except Exception:
            pass

        try:
            hdul.writeto(save_path, overwrite=True, output_verify="silentfix")
        except Exception as e:
            QMessageBox.critical(self, tr("Export Failed"), tr("Could not write FITS file:\n{error}").format(error=e))
            return

        self.statusBar().showMessage(tr("Exported FITS (BITPIX={bitpix}): {file_name}").format(bitpix=bitpix, file_name=os.path.basename(save_path)), 5000)

    def reset_all(self):
        """Return the main window to the state it has right after start-up.

        Everything the loaded data produced goes: the plot (both canvases,
        title, labels, colour bar, SWAVES panel, event strip), the sidebar's
        per-file readouts (timeline, geomagnetic card, analysis summary), undo
        history, the analysis, Geomagnetic Response and Event Figure windows,
        and the event context and composer settings. The Solar Image Analysis
        and GCS windows are cleared and closed too. Unsaved changes get the
        same Save / Discard / Cancel prompt as Open and Close; a saved project
        whose Solar or GCS windows hold work gets a Yes / No confirmation.
        Preferences that a fresh start reads from the settings (theme, view
        mode, the View-menu choices) stay, and so does the download cache.
        """
        if self._solar_operation_blocks_reset():
            return
        if getattr(self, "_project_dirty", False):
            # Save first, discard, or keep everything as it is.
            if not self._maybe_prompt_save_dirty():
                return
        elif not self._confirm_reset_of_solar_and_gcs():
            return

        # Background work first, so nothing lands on the window after the reset.
        self.noise_smooth_timer.stop()
        self.noise_commit_timer.stop()
        self._noise_undo_pending = False
        self._noise_slider_drag_active = False
        self._cancel_goes_overlay_request()
        probe = getattr(self, "_timeline_probe_worker", None)
        if probe is not None:
            probe.cancel()
            self._timeline_probe_worker = None
        self._geomagnetic.reset()
        self._event_context.reset()
        self._close_event_tool_windows()
        self._close_solar_and_gcs_windows()

        # The per-dataset state a new file also resets: undo history, the
        # analysis windows, annotations, ruler, light curve, GOES, RFI.
        self._reset_runtime_state_for_loaded_data()
        self._reset_interaction_modes()
        self._goes_overlay_active_request = None
        self._goes_overlay_enabled = False
        self._set_goes_overlay_checked(False)

        # Data
        self.raw_data = None
        self.freqs = None
        self.time = None
        self.filename = ""
        self.current_plot_type = "Raw"
        self._annotation_artists = []
        self._swaves_payload = None
        self._swaves_standalone = False
        self._swaves_visible = True
        swaves_action = getattr(self, "swaves_panel_action", None)
        if swaves_action is not None:
            swaves_action.blockSignals(True)
            swaves_action.setChecked(True)
            swaves_action.blockSignals(False)
            swaves_action.setEnabled(False)
        self._colorbar_label_text = ""
        self._swaves_colorbar_label_text = ""

        # FITS metadata / provenance
        self._fits_header0 = None
        self._fits_source_path = None
        self._refresh_instrument_profile()
        self._is_combined = False
        self._combined_mode = None
        self._combined_sources = []
        self._combined_options = {}
        self._timeline_undo_state = None
        self.ut_start_sec = None
        self._home_view = None
        self._pan_start_view = None
        self._processing_log = []
        self._last_time_sync_context = {}
        self._downloader_date_time_state = None
        self._active_preset_snapshot = None

        # The plot: an empty figure and an empty hardware plot, as at start-up.
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
        else:
            self._show_plot_canvas()
        try:
            self.accel_canvas.clear()
        except Exception:
            pass
        self._reset_mpl_canvas()

        # Sidebar and menus
        self._reset_sidebar_controls_to_defaults()
        self._refresh_timeline_panel()
        self._composer_state.project_clear()
        self.graph_group.setEnabled(False)
        self._sync_toolbar_enabled_states()
        self._sync_nav_actions()

        # A new, untitled project. Nothing should be left in it; if a window
        # still holds work, the project stays unsaved so closing still asks.
        self._project_coordinator.new_project()
        self._project_storage = STORAGE_LINK
        self._set_project_clean(None)
        if self._project_has_content():
            self._project_dirty = True
            self._sync_project_actions()
        elif getattr(self, "_autosave_timer", None) is not None:
            self._autosave_timer.stop()

        self.statusBar().showMessage(tr("All reset"), 4000)
        print("Application reset to initial state.")

    def _solar_operation_blocks_reset(self) -> bool:
        """True (and the user is told) while Solar Image Analysis is downloading or computing.

        Stopping it under a running worker is what its own Reset All refuses too.
        """
        solar = self._solar_data_analysis_window
        solar = solar if self._dialog_alive(solar) else None
        if solar is not None and (bool(getattr(solar, "_busy", False)) or solar.is_operation_running()):
            QMessageBox.information(
                self, tr("Reset All"),
                tr("Solar Image Analysis is still working. Wait for it to finish, or stop it, before resetting."),
            )
            return True
        return False

    def _confirm_reset_of_solar_and_gcs(self) -> bool:
        """Ask before Reset All closes Solar Image Analysis or GCS work; False if declined."""
        solar = self._solar_data_analysis_window
        solar = solar if self._dialog_alive(solar) else None
        gcs = self._gcs_window if self._dialog_alive(self._gcs_window) else None
        work = []
        if solar is not None and solar.project_has_content():
            work.append(tr("Solar Image Analysis: the loaded images and measurements"))
        if gcs is not None and gcs.project_has_content():
            work.append(tr("GCS CME Fitting: the images, points and fits"))
        if not work:
            return True
        reply = QMessageBox.question(
            self,
            tr("Reset All"),
            tr("Reset All also clears and closes:\n\n{work}\n\n"
               "Work not saved in a project file is lost. The download cache is kept.\n\n"
               "Reset everything?").format(work="\n".join(f"\u2022 {item}" for item in work)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def _close_solar_and_gcs_windows(self) -> None:
        """Clear, close and delete the Solar Image Analysis and GCS windows.

        Opening either again starts it fresh, as after start-up. The GCS window
        cancels and joins its fetch threads on close; the solar window is only
        reached here when no operation is running (see the confirmation).
        """
        for name, clear in (("_gcs_window", "clear_project_state"), ("_solar_data_analysis_window", "clear_for_project")):
            window = getattr(self, name, None)
            setattr(self, name, None)
            if not self._dialog_alive(window):
                continue
            try:
                getattr(window, clear)()
            except Exception:
                pass
            try:
                window.close()
                window.deleteLater()
            except RuntimeError:
                pass  # already deleted by Qt

    def _reset_mpl_canvas(self) -> None:
        """An empty figure with one styled axes, exactly as the window starts."""
        self._clear_current_colorbar_artists()
        cid = getattr(self, "_event_strip_hover_cid", None)
        if cid is not None:
            try:
                self.canvas.mpl_disconnect(cid)
            except Exception:
                pass
            self._event_strip_hover_cid = None
        self._event_strip_ax = None
        self._event_strip_hits = []
        self._goes_overlay_mpl_ax = None
        self.canvas.figure.clear()
        self.canvas.ax = self.canvas.figure.add_subplot(111)
        style_axes(self.canvas.ax)
        self._apply_mpl_theme()
        self.canvas.draw_idle()

    def _reset_interaction_modes(self) -> None:
        """Leave lasso, rectangle zoom and navigation lock, as Reset All needs."""
        self._stop_rect_zoom()
        if getattr(self, "lasso", None):
            try:
                self.lasso.disconnect_events()
            except Exception:
                pass
            self.lasso = None
        self.lasso_active = False
        self.nav_locked = False
        self._panning = False
        self._last_pan_xy = None
        try:
            self.accel_canvas.stop_interaction_capture()
            self.accel_canvas.clear_overlays()
            self.accel_canvas.set_navigation_locked(False)
        except Exception:
            pass

    def _close_event_tool_windows(self) -> None:
        """Close the Geomagnetic Response, Event Figure, Shock and CME Heights and image import windows for good.

        The next open builds them afresh from the next data set, as after start-up.
        """
        for name in ("_geomagnetic_window", "_composer_window", "_shock_cme_window", "_image_import_dialog"):
            window = getattr(self, name, None)
            setattr(self, name, None)
            if window is None:
                continue
            try:
                window.close()
                window.deleteLater()
            except RuntimeError:
                pass  # already deleted by Qt

    def reset_to_raw(self):
        if self.raw_data is None:
            QMessageBox.warning(self, tr("No Data"), tr("Load a FITS file first."))
            return

        had_processed = (
            self.noise_reduced_data is not None
            or self.noise_reduced_original is not None
            or self.lasso_mask is not None
            or self.lasso_active
            or bool(getattr(self, "lasso", None))
            or self._noise_clip_thresholds_active()
            or self._background_applied_method is not None
        )
        if had_processed:
            self._push_undo_state()

        self.noise_smooth_timer.stop()
        self.noise_commit_timer.stop()
        self._noise_undo_pending = False
        self._noise_slider_drag_active = False
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
        else:
            self._show_plot_canvas()

        if getattr(self, "lasso", None):
            try:
                self.lasso.disconnect_events()
            except Exception:
                pass
            self.lasso = None
        self.lasso_active = False
        try:
            self.accel_canvas.stop_interaction_capture()
            self.accel_canvas.clear_overlays()
        except Exception:
            pass
        self._clear_light_curve_overlay(clear_frequency=True)
        self._set_light_curve_click_mode_checked(False)

        # Ensure pan handlers are restored if lasso activation had disconnected them.
        try:
            self.canvas.mpl_disconnect(self._cid_press)
        except Exception:
            pass
        try:
            self.canvas.mpl_disconnect(self._cid_motion)
        except Exception:
            pass
        try:
            self.canvas.mpl_disconnect(self._cid_release)
        except Exception:
            pass
        self._cid_press = self.canvas.mpl_connect("button_press_event", self.on_mouse_press)
        self._cid_motion = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
        self._cid_release = self.canvas.mpl_connect("button_release_event", self.on_mouse_release)

        self.noise_reduced_data = None
        self.noise_reduced_original = None
        self.noise_reduced_original_plot_type = "Background Subtracted"
        self.lasso_mask = None
        self.noise_vmin = None
        self.noise_vmax = None
        self._rfi_preview_data = None
        self._rfi_preview_masked = []
        if isinstance(self._rfi_config, dict):
            self._rfi_config["applied"] = False
        self._background_applied_method = None

        self._reset_noise_clip_bounds()
        self._set_noise_clip_state(0.0, 0.0, scale=self.noise_clip_scale, sync_widgets=True)
        self._fit_noise_clip_bounds_to_data(self.raw_data)

        self.plot_data(self.raw_data, title="Raw")
        if had_processed:
            self._mark_project_dirty()
        self.statusBar().showMessage(tr("Reset to raw"), 3000)
        self._sync_toolbar_enabled_states()

    def _clear_drift_overlays(self, keep_view: bool = True) -> bool:
        had_drift_points = bool(getattr(self, "drift_points", []))
        self.drift_points = []

        if self._hardware_mode_enabled():
            try:
                self.accel_canvas.stop_interaction_capture()
            except Exception:
                pass
            try:
                self.accel_canvas.show_drift_points([], with_segments=False)
            except Exception:
                pass
            return had_drift_points

        # Matplotlib path
        cid = getattr(self, "drift_click_cid", None)
        if cid is not None:
            try:
                self.canvas.mpl_disconnect(cid)
            except Exception:
                pass
            self.drift_click_cid = None

        if had_drift_points and self.raw_data is not None:
            data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(data, title=self.current_plot_type, keep_view=keep_view)
            return True

        try:
            legend = self.canvas.ax.get_legend()
            if legend is not None:
                legend.remove()
                self.canvas.draw_idle()
        except Exception:
            pass
        return had_drift_points

    def _set_update_status_label(self, text: str, *, tooltip: str | None = None):
        label = getattr(self, "update_status_label", None)
        if label is None:
            return
        content = str(text or "").strip()
        label.setText(content)
        label.setToolTip(str(tooltip or content or "").strip())

    def check_for_startup_updates(self):
        self._update_installer.report_last_update()
        self.check_for_app_updates(interactive=False)

    def check_for_app_updates(self, checked: bool = False, *, interactive: bool = True):
        _ = checked
        if self._update_thread is not None:
            self.statusBar().showMessage(tr("Update check is already running..."), 3000)
            return

        if interactive:
            self._startup_update = None
        self._update_check_interactive = bool(interactive)
        self._set_update_status_label(tr("Updates: checking..."), tooltip=tr("Checking GitHub releases for updates."))
        self.statusBar().showMessage(tr("Checking for updates..."), 0)
        if hasattr(self, "check_updates_action"):
            self.check_updates_action.setEnabled(False)

        self._update_thread = QThread(self)
        self._update_worker = UpdateCheckWorker(APP_VERSION)
        self._update_worker.moveToThread(self._update_thread)

        self._update_thread.started.connect(self._update_worker.run)
        self._update_worker.finished.connect(self._on_update_check_finished)
        self._update_worker.finished.connect(self._update_thread.quit)
        self._update_thread.finished.connect(self._on_update_check_thread_finished)
        self._update_thread.finished.connect(self._update_worker.deleteLater)
        self._update_thread.finished.connect(self._update_thread.deleteLater)
        self._update_thread.start()

    def _on_update_check_thread_finished(self):
        self._update_worker = None
        self._update_thread = None
        self._update_check_interactive = True
        if hasattr(self, "check_updates_action"):
            self.check_updates_action.setEnabled(True)

    def _release_notes_preview(self, notes: str, limit: int = 1400) -> str:
        raw = re.sub(r"\r\n?", "\n", str(notes or "")).strip()
        if not raw:
            return ""

        section = self._extract_whats_new_section(raw)
        clean = self._markdown_to_plain_text(section)
        if len(clean) <= limit:
            return clean
        return f"{clean[:limit].rstrip()}..."

    def _extract_whats_new_section(self, markdown_text: str) -> str:
        """
        Return the "What's New" section (if present) from markdown release notes.
        Fallback: return the original markdown text.
        """
        text = re.sub(r"\r\n?", "\n", str(markdown_text or "")).strip()
        if not text:
            return ""

        lines = text.split("\n")
        start = None
        start_level = None

        for i, line in enumerate(lines):
            m = re.match(r"^\s*(#{1,6})\s*(.+?)\s*$", line)
            if not m:
                continue
            heading_text = m.group(2).strip().lower()
            heading_text = re.sub(r"[^a-z0-9 ]+", " ", heading_text)
            heading_text = re.sub(r"\s+", " ", heading_text).strip()
            if "what s new" in heading_text or "whats new" in heading_text:
                start = i
                start_level = len(m.group(1))
                break

        if start is None:
            return text

        end = len(lines)
        for j in range(start + 1, len(lines)):
            m = re.match(r"^\s*(#{1,6})\s+(.+?)\s*$", lines[j])
            if not m:
                continue
            level = len(m.group(1))
            if level <= int(start_level or 6):
                end = j
                break

        return "\n".join(lines[start:end]).strip()

    def _markdown_to_plain_text(self, markdown_text: str) -> str:
        """
        Convert common markdown patterns into readable plain text.
        """
        text = re.sub(r"\r\n?", "\n", str(markdown_text or ""))
        if not text:
            return ""

        # Remove fenced code blocks fully.
        text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        # Inline code.
        text = re.sub(r"`([^`]*)`", r"\1", text)
        # Images.
        text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", "", text)
        # Links -> keep link text only.
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        # Headings.
        text = re.sub(r"^\s*#{1,6}\s*", "", text, flags=re.MULTILINE)
        # Emphasis / strong.
        text = re.sub(r"(\*\*|__)(.*?)\1", r"\2", text)
        text = re.sub(r"(\*|_)(.*?)\1", r"\2", text)
        # Block quotes.
        text = re.sub(r"^\s*>\s?", "", text, flags=re.MULTILINE)
        # Horizontal rules.
        text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
        # Normalize bullets.
        text = re.sub(r"^\s*[-*+]\s+", "- ", text, flags=re.MULTILINE)

        # Collapse extra blank lines and trim.
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _format_bytes(self, n_bytes: int) -> str:
        value = float(max(0, int(n_bytes)))
        units = ["B", "KB", "MB", "GB", "TB"]
        unit_index = 0
        while value >= 1024.0 and unit_index < (len(units) - 1):
            value /= 1024.0
            unit_index += 1
        if unit_index == 0:
            return f"{int(value)} {units[unit_index]}"
        return f"{value:.1f} {units[unit_index]}"

    def _suggest_update_filename(self, url: str, latest_version: str | None = None) -> str:
        try:
            parsed = urlparse(str(url or "").strip())
            basename = unquote(os.path.basename(parsed.path))
            if basename and basename not in {".", "/"}:
                return basename
        except Exception:
            pass

        version = (str(latest_version or APP_VERSION).strip() or APP_VERSION).lstrip("vV")
        # The release installer's name, for this build's CPU on Windows and Linux.
        if sys.platform.startswith("win"):
            family = PLATFORM_WINDOWS
        elif sys.platform == "darwin":
            family = PLATFORM_MACOS
        elif sys.platform.startswith("linux"):
            family = PLATFORM_LINUX
        else:
            family = ""
        package = linux_package_format() if family == PLATFORM_LINUX else PACKAGE_DEB
        name = installer_name(version, family, current_arch(), package=package) if family else None
        return name or f"e-CALLISTO_FITS_Analyzer_v{version}.bin"

    def _default_download_dir(self) -> str:
        candidates = [
            QStandardPaths.writableLocation(QStandardPaths.DownloadLocation),
            os.path.expanduser("~/Downloads"),
            os.path.expanduser("~"),
            os.getcwd(),
        ]
        for path in candidates:
            p = str(path or "").strip()
            if p and os.path.isdir(p):
                return p
        return os.getcwd()

    def _open_update_url(self, url: str) -> None:
        text = str(url or "").strip()
        if not text:
            return
        if not QDesktopServices.openUrl(QUrl(text)):
            QMessageBox.warning(self, tr("Open URL Failed"), tr("Could not open URL:\n{text}").format(text=text))

    def _show_update_download_progress_dialog(self):
        self._close_update_download_progress_dialog()
        dlg = QProgressDialog(tr("Downloading update..."), tr("Cancel"), 0, 0, self)
        dlg.setWindowTitle(tr("Downloading Update"))
        dlg.setWindowModality(Qt.ApplicationModal)
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setValue(0)
        dlg.canceled.connect(self._cancel_update_download)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        self._update_download_progress_dialog = dlg

    def _close_update_download_progress_dialog(self):
        dlg = getattr(self, "_update_download_progress_dialog", None)
        if dlg is None:
            return
        try:
            dlg.close()
            dlg.deleteLater()
        except Exception:
            pass
        self._update_download_progress_dialog = None

    def _cancel_update_download(self):
        worker = getattr(self, "_update_download_worker", None)
        if worker is None:
            return
        try:
            worker.request_cancel()
        except Exception:
            pass

    @Slot(int, int)
    def _on_update_download_progress(self, downloaded_bytes: int, total_bytes: int):
        dlg = getattr(self, "_update_download_progress_dialog", None)
        if dlg is None:
            return

        downloaded = max(0, int(downloaded_bytes))
        total = max(0, int(total_bytes))
        if total > 0:
            if dlg.minimum() != 0 or dlg.maximum() != total:
                dlg.setRange(0, total)
            dlg.setValue(min(downloaded, total))
            percent = (100.0 * downloaded / total) if total > 0 else 0.0
            dlg.setLabelText(
                tr("Downloading update... {percent:.1f}% ({done} / {total})").format(percent=percent, done=self._format_bytes(downloaded), total=self._format_bytes(total))
            )
        else:
            dlg.setRange(0, 0)
            if downloaded > 0:
                dlg.setLabelText(tr("Downloading update... {done}").format(done=self._format_bytes(downloaded)))
            else:
                dlg.setLabelText(tr("Downloading update..."))

    @Slot(str)
    def _on_update_download_finished(self, path: str):
        self._close_update_download_progress_dialog()
        out_path = str(path or "").strip()
        if out_path.lower().endswith(".appimage"):
            # An AppImage runs once it is executable.
            try:
                os.chmod(out_path, os.stat(out_path).st_mode | 0o755)
            except OSError:
                pass
        self.statusBar().showMessage(tr("Update downloaded successfully."), 5000)

        msg = QMessageBox(self)
        msg.setWindowTitle(tr("Update Downloaded"))
        msg.setIcon(QMessageBox.Information)
        msg.setText(tr("The update was downloaded successfully."))
        msg.setInformativeText(
            tr("Saved to:\n{out_path}\n\nClose the app and run this installer/package to complete the update.").format(out_path=out_path)
        )
        open_file_btn = msg.addButton(tr("Open File"), QMessageBox.ActionRole)
        open_folder_btn = msg.addButton(tr("Open Folder"), QMessageBox.ActionRole)
        msg.addButton(QMessageBox.Ok)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == open_file_btn and out_path:
            url = QUrl.fromLocalFile(out_path)
            if not QDesktopServices.openUrl(url):
                QMessageBox.warning(self, tr("Open File Failed"), tr("Could not open file:\n{out_path}").format(out_path=out_path))
        elif clicked == open_folder_btn and out_path:
            folder = os.path.dirname(out_path) or out_path
            url = QUrl.fromLocalFile(folder)
            if not QDesktopServices.openUrl(url):
                QMessageBox.warning(self, tr("Open Folder Failed"), tr("Could not open folder:\n{folder}").format(folder=folder))

    @Slot(str)
    def _on_update_download_failed(self, message: str):
        self._close_update_download_progress_dialog()
        self.statusBar().showMessage(tr("Update download failed."), 5000)
        QMessageBox.critical(
            self,
            tr("Update Download Failed"),
            tr("Could not download the update.\n\n{error}").format(error=message or tr("Unknown error.")),
        )

    @Slot()
    def _on_update_download_cancelled(self):
        self._close_update_download_progress_dialog()
        self.statusBar().showMessage(tr("Update download cancelled."), 5000)

    def _on_update_download_thread_finished(self):
        self._update_download_worker = None
        self._update_download_thread = None

    def _start_update_download(self, result):
        if self._update_download_thread is not None:
            QMessageBox.information(self, tr("Update Download"), tr("An update download is already in progress."))
            return

        download_url = str(getattr(result, "download_url", "") or "").strip()
        if not download_url:
            QMessageBox.warning(self, tr("Update Download"), tr("No download URL is available for this update."))
            return

        default_name = self._suggest_update_filename(
            download_url,
            latest_version=getattr(result, "latest_version", None),
        )
        default_path = os.path.join(self._default_download_dir(), default_name)

        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Save Update Installer"),
            default_path,
            "Installer files (*.exe *.msi *.dmg *.pkg *.deb *.rpm *.appimage *.AppImage *.zip *.tar.gz);;All files (*)",
        )
        if not path:
            return

        save_path = str(path).strip()
        if not save_path:
            return
        if os.path.isdir(save_path):
            QMessageBox.warning(self, tr("Invalid Path"), tr("Please choose a file path, not a folder."))
            return

        self._show_update_download_progress_dialog()
        self._update_download_thread = QThread(self)
        self._update_download_worker = UpdateDownloadWorker(download_url, save_path)
        self._update_download_worker.moveToThread(self._update_download_thread)

        self._update_download_thread.started.connect(self._update_download_worker.run)
        self._update_download_worker.progress.connect(self._on_update_download_progress)
        self._update_download_worker.finished.connect(self._on_update_download_finished)
        self._update_download_worker.failed.connect(self._on_update_download_failed)
        self._update_download_worker.cancelled.connect(self._on_update_download_cancelled)

        self._update_download_worker.finished.connect(self._update_download_thread.quit)
        self._update_download_worker.failed.connect(self._update_download_thread.quit)
        self._update_download_worker.cancelled.connect(self._update_download_thread.quit)
        self._update_download_thread.finished.connect(self._on_update_download_thread_finished)
        self._update_download_thread.finished.connect(self._update_download_worker.deleteLater)
        self._update_download_thread.finished.connect(self._update_download_thread.deleteLater)
        self._update_download_thread.start()

    def _show_update_available_dialog(self, result):
        lines = [
            tr("Current version: v{current_version}").format(current_version=result.current_version),
            tr("Latest version: v{latest_version}").format(latest_version=result.latest_version),
        ]
        if result.published_at:
            lines.append(tr("Published: {published_at}").format(published_at=result.published_at[:10]))

        notes_preview = self._release_notes_preview(result.notes)

        # Not for a copy run from source, for example: that one can only download.
        can_install = self._update_installer.plan_for(result) is not None
        if can_install:
            lines += ["", tr("Update and Restart installs the new version and opens the app again. "
                             "You can save an open project first.")]

        msg = QMessageBox(self)
        msg.setWindowTitle(tr("Update Available"))
        msg.setIcon(QMessageBox.Information)
        msg.setText(tr("A newer version of {app} is available.").format(app=APP_NAME))
        msg.setInformativeText("\n".join(lines))
        if notes_preview:
            msg.setDetailedText(notes_preview)

        install_btn = None
        if can_install:
            install_btn = msg.addButton(tr("Update and Restart"), QMessageBox.AcceptRole)
            msg.setDefaultButton(install_btn)
        download_btn = msg.addButton(
            tr("Download"), QMessageBox.ActionRole if can_install else QMessageBox.AcceptRole
        )
        notes_btn = None
        if result.release_url and result.release_url != result.download_url:
            notes_btn = msg.addButton(tr("Release Page"), QMessageBox.ActionRole)
        msg.addButton(QMessageBox.Close)

        msg.exec()
        clicked = msg.clickedButton()
        if install_btn is not None and clicked == install_btn:
            self._update_installer.start(result)
        elif clicked == download_btn and result.download_url:
            self._start_update_download(result)
        elif notes_btn is not None and clicked == notes_btn and result.release_url:
            self._open_update_url(result.release_url)

    def _show_startup_update(self):
        """Offer the update that the check at startup found, once nothing else needs an answer."""
        if self._startup_update is None or not self.isVisible():
            self._startup_update_timer.stop()
            return
        if (
            QApplication.activeModalWidget() is not None
            or QApplication.activePopupWidget() is not None
            or QApplication.mouseButtons() != Qt.NoButton
            or self.isMinimized()
        ):
            return
        self._startup_update_timer.stop()
        result, self._startup_update = self._startup_update, None
        self._show_update_available_dialog(result)

    def _on_update_check_finished(self, result):
        interactive = bool(getattr(self, "_update_check_interactive", True))
        now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._ui_settings.setValue("updates/last_checked_at", now_utc)

        if getattr(result, "is_error", False):
            detail = str(result.error or tr("Unknown error.")).strip()
            self._set_update_status_label(tr("Updates: check failed"), tooltip=detail or tr("Update check failed."))
            self.statusBar().showMessage(tr("Update check failed."), 5000 if interactive else 0)
            if interactive:
                QMessageBox.warning(
                    self,
                    tr("Update Check Failed"),
                    tr("Could not check for updates.\n\n{error}").format(error=detail or tr("Unknown error.")),
                )
            return

        if getattr(result, "update_available", False):
            self._ui_settings.setValue("updates/last_seen_version", result.latest_version or "")
            latest_version = str(result.latest_version or "").strip() or "new version"
            self._set_update_status_label(
                tr("Updates: v{latest_version} available").format(latest_version=latest_version),
                tooltip=tr("Update available: v{latest_version}").format(latest_version=latest_version),
            )
            self.statusBar().showMessage(
                tr("Update available: v{latest_version}").format(latest_version=latest_version),
                5000 if interactive else 0,
            )
            # An update that was put off stays, so it does not download twice.
            self._update_installer.clear_downloads(keep=getattr(result, "asset_name", None) or "")
            if interactive:
                self._show_update_available_dialog(result)
            else:
                self._startup_update = result
                self._startup_update_timer.start()
            return

        self._set_update_status_label(
            tr("Updates: up to date"),
            tooltip=tr("You are already using the latest version (v{version}).").format(version=APP_VERSION),
        )
        self._update_installer.clear_downloads()
        updated_to = self._update_installer.take_updated_to()
        self.statusBar().showMessage(
            tr("Updated to v{version}.").format(version=updated_to) if updated_to
            else tr("You are already using the latest version."),
            5000 if interactive else 0,
        )
        if interactive:
            QMessageBox.information(
                self,
                tr("Up to Date"),
                tr("You are using the latest version.\n\nCurrent: v{version}").format(version=APP_VERSION),
            )

    def show_about_dialog(self):
        QMessageBox.information(
            self,
            tr("About {app}").format(app=APP_NAME),
            tr("{app} version {version}.\n\nDeveloped by Sahan S Liyanage\n\n"
               "Astronomical and Space Science Unit\nUniversity of Colombo, Sri Lanka\n\nWebsite: {website}\n\n"
               "2026©Copyright, All Rights Reserved.").format(app=APP_NAME, version=APP_VERSION, website=APP_WEBSITE.rstrip('/'))
        )

    def open_official_website(self, *_):
        """Help → Official Website: ecallistoanalyzer.org in the browser."""
        self._open_website(APP_WEBSITE)

    def open_solar_observer(self, *_):
        """Help → Solar Observer: live e-CALLISTO spectra at solarobserver.org, in the browser."""
        self._open_website(SOLAR_OBSERVER_URL)

    def _open_website(self, url: str) -> None:
        result = open_url_robust(url)
        if result.opened:
            return
        QMessageBox.warning(
            self,
            tr("Open URL Failed"),
            tr("Could not open the website automatically.\n\nURL:\n{url}\n\n{error}").format(url=url, error=result.error),
        )

    def open_donate_page(self, *_):
        """Toolbar Donate / About → Donate...: GitHub Sponsors in the browser."""
        result = open_url_robust(APP_SPONSOR_URL)
        if result.opened:
            return
        QMessageBox.warning(
            self,
            tr("Open URL Failed"),
            tr("Could not open the donation page automatically.\n\nURL:\n{app_sponsor_url}\n\n{error}").format(app_sponsor_url=APP_SPONSOR_URL, error=result.error),
        )

    def _bug_report_default_dir(self) -> str:
        candidates = [
            QStandardPaths.writableLocation(QStandardPaths.DownloadLocation),
            os.path.expanduser("~/Downloads"),
            os.path.expanduser("~"),
            os.getcwd(),
        ]
        for path in candidates:
            p = str(path or "").strip()
            if p and os.path.isdir(p):
                return p
        return os.getcwd()

    def _build_bug_report_context(self) -> dict:
        env = {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "qt_binding": "PySide6",
            "language": active_language(),
        }
        summary = {
            "filename": str(getattr(self, "filename", "") or ""),
            "plot_type": str(getattr(self, "current_plot_type", "") or ""),
            "cmap": str(getattr(self, "current_cmap_name", "") or ""),
            "use_db": bool(getattr(self, "use_db", False)),
            "use_utc": bool(getattr(self, "use_utc", False)),
        }
        session = {
            "is_combined": bool(getattr(self, "_is_combined", False)),
            "combined_mode": getattr(self, "_combined_mode", None),
            "source_path": str(getattr(self, "_fits_source_path", "") or ""),
            "project_path": str(getattr(self, "_project_path", "") or ""),
        }

        return {
            "summary": summary,
            "environment": env,
            "session": session,
            "operation_log": list(getattr(self, "_processing_log", []) or []),
            "processing": dict((self._build_provenance_context() or {}).get("processing") or {}),
            "rfi": dict(getattr(self, "_rfi_config", {}) or {}),
        }

    def _on_bug_report_dialog_destroyed(self, *_):
        self._bug_report_dialog = None

    def _on_citation_dialog_destroyed(self, *_):
        self._citation_dialog = None

    def _on_user_guide_dialog_destroyed(self, *_):
        self._user_guide_dialog = None

    @staticmethod
    def _language_menu_title() -> str:
        """The English word stays beside the translated one, to find the way back from a wrong choice."""
        title = tr("Language")
        return title if active_language() == "en" else title + " (Language)"

    def _on_language_chosen(self, action):
        """Show every open window in the chosen language, now and at the next start."""
        code = str(action.data())
        save_language(code)
        if code == active_language():
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            switch_language(QApplication.instance(), code)
            client = getattr(self, "_cme_helper_client", None)
            if client is not None:
                client.apply_language(code)
        finally:
            QApplication.restoreOverrideCursor()

    def language_changed(self) -> None:
        """Called by ``switch_language()`` once the texts have changed."""
        self.language_menu.setTitle(self._language_menu_title())
        self.language_actions[active_language()].setChecked(True)
        self._refresh_analysis_session_list()
        self._arrange_session_buttons()

    def report_wrong_wording(self):
        """Open the bug report with the questions that a translation fix needs."""
        self.open_bug_report_dialog()
        self._bug_report_dialog.suggest_text(
            f"Wrong wording ({active_language()}): ",
            tr("Window or menu:\nWording now:\nBetter wording:"),
        )

    def open_bug_report_dialog(self):
        try:
            alive = self._bug_report_dialog is not None
            if alive:
                _ = self._bug_report_dialog.windowTitle()
        except Exception:
            alive = False

        if not alive:
            self._bug_report_dialog = BugReportDialog(
                repo=GITHUB_REPO,
                context_provider=self._build_bug_report_context,
                provenance_provider=lambda: build_provenance_payload(self._build_provenance_context()),
                default_dir_provider=self._bug_report_default_dir,
                parent=self,
            )
            self._bug_report_dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            self._bug_report_dialog.destroyed.connect(self._on_bug_report_dialog_destroyed)

        self._bug_report_dialog.show()
        self._bug_report_dialog.raise_()
        self._bug_report_dialog.activateWindow()

    def open_citation_dialog(self):
        try:
            alive = self._citation_dialog is not None
            if alive:
                _ = self._citation_dialog.windowTitle()
        except Exception:
            alive = False

        if not alive:
            self._citation_dialog = CitationDialog(parent=self)
            self._citation_dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            self._citation_dialog.destroyed.connect(self._on_citation_dialog_destroyed)

        self._citation_dialog.show()
        self._citation_dialog.raise_()
        self._citation_dialog.activateWindow()

    def open_user_guide(self):
        try:
            alive = self._user_guide_dialog is not None
            if alive:
                _ = self._user_guide_dialog.windowTitle()
        except Exception:
            alive = False

        if not alive:
            self._user_guide_dialog = UserGuideDialog(parent=self)
            self._user_guide_dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            self._user_guide_dialog.destroyed.connect(self._on_user_guide_dialog_destroyed)

        self._user_guide_dialog.show()
        self._user_guide_dialog.raise_()
        self._user_guide_dialog.activateWindow()

    def reset_selection(self):
        had_drift_points = self._clear_drift_overlays(keep_view=True)

        if self.noise_reduced_original is not None:
            self._push_undo_state()
            self.noise_reduced_data = self.noise_reduced_original.copy()
            restore_title = self._normalize_plot_type(
                getattr(self, "noise_reduced_original_plot_type", "Background Subtracted")
            )
            self.noise_reduced_original_plot_type = restore_title
            self.current_plot_type = restore_title
            if self.time is not None and self.freqs is not None:
                self.plot_data(self.noise_reduced_data, title=restore_title)
            self.lasso_mask = None
            self.lasso = None
            if isinstance(self._rfi_config, dict):
                if restore_title == "RFI Cleaned":
                    self._rfi_config["applied"] = True
                else:
                    self._rfi_config["applied"] = False
                    self._rfi_config["masked_channel_indices"] = []
                    self._rfi_preview_data = None
                    self._rfi_preview_masked = []
                    if self._rfi_dialog is not None:
                        try:
                            self._rfi_dialog.set_masked_channels([])
                        except Exception:
                            pass
            if had_drift_points:
                self.statusBar().showMessage(tr("Selection reset (drift markers cleared)"), 4000)
            else:
                self.statusBar().showMessage(tr("Selection Reset"), 4000)
            print("Lasso selection reset. Original noise-reduced data restored.")
            self._sync_toolbar_enabled_states()
        else:
            # If no selection exists, treat this as a "reset view" (home) action after zoom/pan.
            view_reset = False
            try:
                cur_view = self._capture_view()
                home_view = getattr(self, "_home_view", None)
                if cur_view and home_view and (not self._views_close(cur_view, home_view)):
                    self._push_undo_view(cur_view)
                    self._restore_view(home_view)
                    if self._hardware_mode_enabled():
                        self._show_accel_canvas()
                    else:
                        self.canvas.draw_idle()
                    view_reset = True
                    if had_drift_points:
                        self.statusBar().showMessage(tr("View reset (drift markers cleared)"), 2500)
                    else:
                        self.statusBar().showMessage(tr("View reset"), 2500)
                elif had_drift_points:
                    self.statusBar().showMessage(tr("Drift markers reset"), 2500)
                else:
                    print("No noise-reduced backup found. Reset skipped.")
            finally:
                self._sync_toolbar_enabled_states()

    def open_combine_freq_window(self):
        dialog = CombineFrequencyDialog(self)
        dialog.exec()

    def open_combine_time_window(self):
        dialog = CombineTimeDialog(self)
        dialog.exec()

    def open_combine_fits_window(self):
        dialog = CombineFitsDialog(self, parent=self)
        dialog.exec()

    def _on_batch_processing_dialog_destroyed(self, *_):
        self._batch_processing_dialog = None

    def _on_multi_station_comparison_dialog_destroyed(self, *_):
        self._multi_station_comparison_dialog = None

    def open_batch_processing_window(self):
        try:
            alive = self._batch_processing_dialog is not None
            if alive:
                _ = self._batch_processing_dialog.windowTitle()
        except Exception:
            alive = False

        if not alive:
            self._batch_processing_dialog = BatchProcessingDialog(
                cmap_name_provider=lambda: str(self.current_cmap_name or "Custom"),
                cold_digits_provider=lambda: float(self._db_hot_cold_digits()[0]),
                view_config_provider=lambda **kwargs: self._build_view_config_payload(
                    include_range=bool(kwargs.get("include_range", False)),
                    include_visual=bool(kwargs.get("include_visual", False)),
                ),
                parent=self,
            )
            self._batch_processing_dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            self._batch_processing_dialog.destroyed.connect(self._on_batch_processing_dialog_destroyed)

        self._batch_processing_dialog.show()
        self._batch_processing_dialog.raise_()
        self._batch_processing_dialog.activateWindow()

    def open_multi_station_comparison_dialog(self, initial_paths=None):
        if isinstance(initial_paths, bool):
            initial_paths = None
        elif isinstance(initial_paths, (str, os.PathLike)):
            initial_paths = [initial_paths]
        requested_paths = [
            str(path)
            for path in (initial_paths or [])
            if str(path or "").strip() and os.path.exists(str(path))
        ]
        try:
            alive = self._multi_station_comparison_dialog is not None
            if alive:
                _ = self._multi_station_comparison_dialog.windowTitle()
        except Exception:
            alive = False

        if not alive:
            dialog_paths = list(requested_paths)
            if not dialog_paths:
                source_path = str(getattr(self, "_fits_source_path", "") or "")
                if source_path and os.path.exists(source_path):
                    dialog_paths.append(source_path)
                elif getattr(self, "_combined_sources", None):
                    dialog_paths.extend(
                        str(path)
                        for path in getattr(self, "_combined_sources", [])
                        if str(path or "").strip() and os.path.exists(str(path))
                    )
            self._multi_station_comparison_dialog = MultiStationComparisonDialog(
                initial_paths=dialog_paths,
                view_config_provider=lambda **kwargs: self._build_view_config_payload(
                    include_range=bool(kwargs.get("include_range", False)),
                    include_visual=bool(kwargs.get("include_visual", False)),
                ),
                plot_mode_provider=lambda: getattr(self, "_view_mode", "modern"),
                dark_mode_provider=self._is_dark_ui,
                parent=self,
            )
            self._multi_station_comparison_dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            self._multi_station_comparison_dialog.destroyed.connect(self._on_multi_station_comparison_dialog_destroyed)
        elif requested_paths:
            self._multi_station_comparison_dialog.add_files(
                [
                    str(path)
                    for path in requested_paths
                    if str(path or "").strip() and os.path.exists(str(path))
                ]
            )

        self._multi_station_comparison_dialog.show()
        self._multi_station_comparison_dialog.raise_()
        self._multi_station_comparison_dialog.activateWindow()

    def _set_checked_if_exists(self, attr_name: str, checked: bool):
        obj = getattr(self, attr_name, None)
        if obj is None:
            return
        try:
            was_blocked = obj.blockSignals(True)
            obj.setChecked(checked)
        except Exception:
            pass
        finally:
            try:
                obj.blockSignals(was_blocked)
            except Exception:
                pass

    def _set_time_axis_state(self, use_utc: bool):
        self.use_utc = bool(use_utc)

        self._set_checked_if_exists("xaxis_sec_action", not self.use_utc)
        self._set_checked_if_exists("xaxis_ut_action", self.use_utc)
        self._set_checked_if_exists("xaxis_sec_radio", not self.use_utc)
        self._set_checked_if_exists("xaxis_ut_radio", self.use_utc)
        self._set_checked_if_exists("time_sec_radio", not self.use_utc)
        self._set_checked_if_exists("time_ut_radio", self.use_utc)

    def set_axis_to_seconds(self):
        self._set_time_axis_state(False)

        if self.raw_data is not None:
            self._mark_project_dirty()
            data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(data, title=self.current_plot_type, keep_view=True)

    def set_axis_to_utc(self):
        self._set_time_axis_state(True)

        if self.raw_data is not None:
            self._mark_project_dirty()
            data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(data, title=self.current_plot_type, keep_view=True)

    def format_axes(self):
        if self.use_utc and self.ut_start_sec is not None:
            # The window owns the axis that keeps this formatter. A formatter that
            # held the window would keep it alive after it is closed.
            window_ref = weakref.ref(self)

            def format_func(x, pos):
                window = window_ref()
                if window is None:
                    return ""
                # Show seconds when viewing a short span (e.g. short files or zoomed-in region)
                try:
                    x0, x1 = window.canvas.ax.get_xlim()
                    span = abs(float(x1) - float(x0))
                except Exception:
                    span = None

                show_seconds = (span is not None) and (span <= 5 * 60)

                total_seconds = float(window.ut_start_sec) + float(x)
                total_seconds_i = int(round(total_seconds))

                hours = int(total_seconds_i // 3600) % 24
                minutes = int((total_seconds_i % 3600) // 60)
                seconds = int(total_seconds_i % 60)

                if show_seconds:
                    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
                return f"{hours:02d}:{minutes:02d}"

            self.canvas.ax.xaxis.set_major_formatter(FuncFormatter(format_func))
            self.canvas.ax.set_xlabel("Time [UT]")
            if self._swaves_ax is not None and self._swaves_ax is not self.canvas.ax:
                self._swaves_ax.xaxis.set_major_formatter(FuncFormatter(format_func))
        else:
            self.canvas.ax.xaxis.set_major_formatter(ScalarFormatter())
            self.canvas.ax.set_xlabel("Time [s]")
            if self._swaves_ax is not None and self._swaves_ax is not self.canvas.ax:
                self._swaves_ax.xaxis.set_major_formatter(ScalarFormatter())

        self._move_time_label_to_bottom_panel()
        self.canvas.ax.figure.canvas.draw()
        if getattr(self, "accel_canvas", None) is not None and self.accel_canvas.is_available:
            self.accel_canvas.set_time_mode(self.use_utc, self.ut_start_sec)

    def _active_import_dialog(self):
        for attr_name in ("learmonth_downloader_dialog", "downloader_dialog"):
            dlg = getattr(self, attr_name, None)
            if dlg is None:
                continue
            try:
                if dlg.isVisible():
                    return dlg
            except Exception:
                continue
        return None

    def _show_import_progress_dialog(self, total_steps: int, *, label_text: str):
        self._close_import_progress_dialog()

        parent = self
        downloader = self._active_import_dialog()
        if downloader is not None:
            parent = downloader

        dlg = QProgressDialog(str(label_text or tr("Importing FITS files...")), "", 0, max(1, int(total_steps)), parent)
        dlg.setWindowTitle(tr("Importing FITS Files"))
        dlg.setWindowModality(Qt.ApplicationModal)
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dlg.setCancelButton(None)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setValue(0)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

        self._import_progress_dialog = dlg

    def _close_import_progress_dialog(self):
        dlg = getattr(self, "_import_progress_dialog", None)
        if dlg is None:
            return
        try:
            dlg.close()
            dlg.deleteLater()
        except Exception:
            pass
        self._import_progress_dialog = None

    @Slot(str)
    def _on_import_progress_text(self, text: str):
        dlg = getattr(self, "_import_progress_dialog", None)
        if dlg is None:
            return
        dlg.setLabelText(backend_text(text) or tr("Importing FITS files..."))

    @Slot(int, int)
    def _on_import_progress_range(self, minimum: int, maximum: int):
        dlg = getattr(self, "_import_progress_dialog", None)
        if dlg is None:
            return
        mn = int(minimum)
        mx = max(int(maximum), mn)
        dlg.setRange(mn, mx)
        if dlg.value() < mn:
            dlg.setValue(mn)

    @Slot(int)
    def _on_import_progress_value(self, value: int):
        dlg = getattr(self, "_import_progress_dialog", None)
        if dlg is None:
            return
        v = int(value)
        if v > dlg.maximum():
            dlg.setMaximum(v)
        dlg.setValue(v)

    def _cleanup_import_worker(self):
        thread = getattr(self, "_import_thread", None)
        if thread is not None:
            try:
                thread.deleteLater()
            except Exception:
                pass
        self._import_thread = None
        self._import_worker = None

    def _cleanup_comparison_worker(self):
        thread = getattr(self, "_comparison_thread", None)
        if thread is not None:
            try:
                thread.deleteLater()
            except Exception:
                pass
        self._comparison_thread = None
        self._comparison_worker = None

    def _emit_downloader_import_success(self):
        dlg = self._active_import_dialog()
        if dlg is None:
            return
        try:
            dlg.import_success.emit()
        except Exception:
            pass

    def _load_single_import_payload(self, payload: dict):
        data = payload.get("data", None)
        freqs = payload.get("freqs", None)
        time = payload.get("time", None)
        if data is None or freqs is None or time is None:
            raise ValueError("Imported FITS payload is incomplete.")

        hdr0 = payload.get("header0", None)
        self._apply_loaded_dataset(
            data=data,
            freqs=freqs,
            time=time,
            filename=str(payload.get("filename", "") or "Imported"),
            header0=hdr0,
            source_path=payload.get("source_path", None),
            ut_start_sec=payload.get("ut_start_sec", None),
            combined_mode=None,
            combined_sources=[],
            plot_title="Raw",
        )

    @Slot(object)
    def _on_downloader_import_finished(self, payload):
        self._close_import_progress_dialog()

        try:
            kind = payload.get("kind", "") if isinstance(payload, dict) else ""

            if kind == "single":
                self._load_single_import_payload(payload)
                self._emit_downloader_import_success()
                return

            if kind == "combined":
                combined = payload.get("combined", None) if isinstance(payload, dict) else None
                if combined is None:
                    QMessageBox.critical(self, tr("Import Failed"), tr("Combined FITS payload is missing."))
                    return
                self.load_combined_into_main(combined)
                self._emit_downloader_import_success()
                return

            if kind == "frequency_options_required":
                file_paths = list(payload.get("files", []) if isinstance(payload, dict) else [])
                if not file_paths:
                    QMessageBox.critical(self, tr("Import Failed"), tr("Frequency-combine file list is missing."))
                    return

                options = self._choose_frequency_combine_options(
                    file_paths,
                    relation=payload.get("relation", None) if isinstance(payload, dict) else None,
                )
                if options is None:
                    return

                from src.backend.radio.burst_processor import combine_compatible

                try:
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    combined = combine_compatible(file_paths, **options)
                finally:
                    QApplication.restoreOverrideCursor()

                self.load_combined_into_main(combined)
                self._emit_downloader_import_success()
                return

            if kind == "invalid":
                detail = str(payload.get("error", "") or "") if isinstance(payload, dict) else ""
                QMessageBox.warning(
                    self,
                    tr("Invalid Selection"),
                    (detail + "\n\n" if detail else "")
                    + tr("Select consecutive time segments, matching frequency bands, or a complete "
                       "timestamp × focus-code grid.")
                )
                return

            QMessageBox.critical(self, tr("Import Failed"), tr("Unexpected import result from downloader."))
        except Exception as e:
            QMessageBox.critical(self, tr("Import Failed"), tr("Could not import downloaded files:\n{error}").format(error=e))

    @Slot(str)
    def _on_downloader_import_failed(self, message: str):
        self._close_import_progress_dialog()
        QMessageBox.critical(self, tr("Import Failed"), str(message or tr("Import failed.")))

    @Slot(object)
    def _on_downloader_comparison_finished(self, paths):
        self._close_import_progress_dialog()
        local_paths = list(paths or [])
        if not local_paths:
            QMessageBox.warning(self, tr("Comparison"), tr("No FITS files were prepared for comparison."))
            return
        self.open_multi_station_comparison_dialog(local_paths)

    @Slot(str)
    def _on_downloader_comparison_failed(self, message: str):
        self._close_import_progress_dialog()
        QMessageBox.critical(self, tr("Comparison Failed"), str(message or tr("Could not prepare FITS files for comparison.")))

    def process_comparison_sources(self, sources):
        if not sources:
            QMessageBox.warning(self, tr("No Files"), tr("No files were received for comparison."))
            return

        if self._comparison_thread is not None and self._comparison_thread.isRunning():
            QMessageBox.information(self, tr("Comparison In Progress"), tr("Another comparison preparation is already running."))
            return

        source_list = list(sources or [])
        remote_count = sum(
            1 for source in source_list
            if str(source or "").strip().lower().startswith(("http://", "https://"))
        )
        if remote_count == 0:
            label_text = tr("Opening selected FITS files for comparison...")
        else:
            label_text = tr("Preparing selected FITS files for comparison...")

        self._show_import_progress_dialog(len(source_list), label_text=label_text)

        self._comparison_thread = QThread(self)
        self._comparison_worker = DownloaderComparisonWorker(source_list)
        self._comparison_worker.moveToThread(self._comparison_thread)

        self._comparison_thread.started.connect(self._comparison_worker.run)
        self._comparison_worker.progress_text.connect(self._on_import_progress_text)
        self._comparison_worker.progress_range.connect(self._on_import_progress_range)
        self._comparison_worker.progress_value.connect(self._on_import_progress_value)
        self._comparison_worker.finished.connect(self._on_downloader_comparison_finished)
        self._comparison_worker.failed.connect(self._on_downloader_comparison_failed)

        self._comparison_worker.finished.connect(self._comparison_thread.quit)
        self._comparison_worker.failed.connect(self._comparison_thread.quit)
        self._comparison_worker.finished.connect(self._comparison_worker.deleteLater)
        self._comparison_worker.failed.connect(self._comparison_worker.deleteLater)
        self._comparison_thread.finished.connect(self._cleanup_comparison_worker)

        self._comparison_thread.start()

    def process_imported_files(self, sources):
        if not sources:
            QMessageBox.warning(self, tr("No Files"), tr("No files were received from the downloader."))
            return

        if not self._maybe_prompt_save_dirty():
            return

        if self._import_thread is not None and self._import_thread.isRunning():
            QMessageBox.information(self, tr("Import In Progress"), tr("Another FITS import is already running."))
            return

        source_list = list(sources or [])
        remote_count = sum(
            1 for source in source_list
            if str(source or "").strip().lower().startswith(("http://", "https://"))
        )
        if remote_count == len(source_list):
            label_text = tr("Downloading selected FITS files...")
        elif remote_count == 0:
            label_text = tr("Preparing selected FITS files...")
        else:
            label_text = tr("Downloading and preparing selected FITS files...")

        self._show_import_progress_dialog(len(source_list), label_text=label_text)

        self._import_thread = QThread(self)
        self._import_worker = DownloaderImportWorker(source_list)
        self._import_worker.moveToThread(self._import_thread)

        self._import_thread.started.connect(self._import_worker.run)
        self._import_worker.progress_text.connect(self._on_import_progress_text)
        self._import_worker.progress_range.connect(self._on_import_progress_range)
        self._import_worker.progress_value.connect(self._on_import_progress_value)
        self._import_worker.finished.connect(self._on_downloader_import_finished)
        self._import_worker.failed.connect(self._on_downloader_import_failed)

        self._import_worker.finished.connect(self._import_thread.quit)
        self._import_worker.failed.connect(self._import_thread.quit)
        self._import_worker.finished.connect(self._import_worker.deleteLater)
        self._import_worker.failed.connect(self._import_worker.deleteLater)
        self._import_thread.finished.connect(self._cleanup_import_worker)

        self._import_thread.start()

    def _stop_rect_zoom(self):
        """Remove rectangle zoom selector safely (if active)."""
        sel = getattr(self, "_rect_selector", None)
        if sel is not None:
            try:
                sel.set_active(False)
                sel.disconnect_events()
            except Exception:
                pass
            self._rect_selector = None
        self.rect_zoom_active = False
        if self._hardware_mode_enabled():
            try:
                self.accel_canvas.cancel_rect_zoom()
                self.accel_canvas.set_navigation_locked(self.nav_locked)
            except Exception:
                pass
            return

        if getattr(self, "_rect_zoom_restore_goes_overlay", False):
            self._rect_zoom_restore_goes_overlay = False
            try:
                self._render_goes_overlay()
            except Exception:
                pass

    def _suspend_goes_overlay_for_rect_zoom(self) -> None:
        if self._hardware_mode_enabled():
            return
        if getattr(self, "_goes_overlay_mpl_ax", None) is None:
            self._rect_zoom_restore_goes_overlay = False
            return
        self._rect_zoom_restore_goes_overlay = True
        self._remove_goes_overlay_mpl_axis()
        try:
            self.canvas.draw_idle()
        except Exception:
            pass

    def _on_rect_zoom_select(self, eclick, erelease):
        """Callback when the user finishes drawing the rectangle."""
        start = self._event_data_in_main_axes(eclick)
        end = self._event_data_in_main_axes(erelease)
        if start is None or end is None:
            self._stop_rect_zoom()
            return

        x0, y0 = start
        x1, y1 = end

        xmin, xmax = sorted([x0, x1])
        ymin, ymax = sorted([y0, y1])

        # Ignore tiny rectangles (prevents accidental clicks)
        if abs(xmax - xmin) < 1e-6 or abs(ymax - ymin) < 1e-6:
            self._stop_rect_zoom()
            return

        ax = self.canvas.ax
        prev_view = self._capture_view()
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        if prev_view:
            self._push_undo_view(prev_view)
        self.canvas.draw_idle()

        self._stop_rect_zoom()
        self.statusBar().showMessage(tr("Zoomed to selected region (still locked)."), 2500)
        self._sync_toolbar_enabled_states()

    def _sync_nav_actions(self):
        """Enable/disable Lock/Unlock/Zoom actions to match current state."""
        locked = bool(getattr(self, "nav_locked", False))
        has_plot = getattr(self, "raw_data", None) is not None

        # Zoom rectangle allowed only when locked AND a plot exists
        self.tb_zoom.setEnabled(locked and has_plot)

        # Lock and unlock behave like mutually exclusive buttons
        self.tb_lock.setEnabled((not locked) and has_plot)
        self.tb_unlock.setEnabled(locked and has_plot)

    def lock(self):
        """Disable scroll zoom + panning. Rectangle zoom becomes available."""
        if getattr(self, "raw_data", None) is None:
            self.statusBar().showMessage(tr("Load a FITS file first."), 2500)
            return

        self.nav_locked = True
        self._panning = False
        self._last_pan_xy = None
        self._stop_rect_zoom()
        if self._hardware_mode_enabled():
            self.accel_canvas.set_navigation_locked(True)

        self._sync_nav_actions()
        self.statusBar().showMessage(tr("Navigation locked. Use Rectangle Zoom if needed."), 3000)

    def unlock(self):
        """Enable scroll zoom + panning again."""
        if getattr(self, "raw_data", None) is None:
            self.statusBar().showMessage(tr("Load a FITS file first."), 2500)
            return

        self.nav_locked = False
        self._panning = False
        self._last_pan_xy = None
        self._stop_rect_zoom()
        if self._hardware_mode_enabled():
            self.accel_canvas.set_navigation_locked(False)

        self._sync_nav_actions()
        self.statusBar().showMessage(tr("Navigation unlocked. Pan and scroll zoom enabled."), 3000)

    def rectangular_zoom(self):
        """
        Start rectangle zoom tool.
        Requirement: only allowed when lock is active.
        """
        if getattr(self, "raw_data", None) is None:
            self.statusBar().showMessage(tr("Load a FITS file first."), 2500)
            return

        if not getattr(self, "nav_locked", False):
            self.statusBar().showMessage(tr("Click Lock first to enable Rectangle Zoom."), 3500)
            return

        # Do not conflict with lasso
        if getattr(self, "lasso_active", False):
            self.statusBar().showMessage(tr("Finish the lasso tool first."), 3000)
            return

        self._disable_light_curve_click_mode()

        # Stop any existing rectangle selector
        self._stop_rect_zoom()

        if self._hardware_mode_enabled():
            self.rect_zoom_active = True
            self.accel_canvas.start_rect_zoom_once()
            self.statusBar().showMessage(tr("Drag a rectangle on the plot to zoom."), 4000)
            return

        ax = self.canvas.ax
        self.rect_zoom_active = True
        self._suspend_goes_overlay_for_rect_zoom()

        # Create rectangle selector
        self._rect_selector = RectangleSelector(
            ax,
            self._on_rect_zoom_select,
            useblit=True,
            button=[1],  # left mouse only
            interactive=False
        )

        self.statusBar().showMessage(tr("Drag a rectangle on the plot to zoom."), 4000)

    def launch_downloader(self):
        previous_date_time_state = getattr(self, "_downloader_date_time_state", None)
        self.downloader_dialog = CallistoDownloaderApp()
        self.downloader_dialog.restore_date_time_state(previous_date_time_state)
        self.downloader_dialog.import_request.connect(self.process_imported_files)
        self.downloader_dialog.comparison_request.connect(self.process_comparison_sources)
        # Day, file and burst-list selections retarget the geomagnetic card
        # while the (modal) downloader is still open.
        self.downloader_dialog.event_time_selected.connect(self._on_external_event_selected)

        self.import_success_signal = lambda: self.downloader_dialog.accept()
        self.downloader_dialog.import_success.connect(self.import_success_signal)

        try:
            self.downloader_dialog.exec()
        finally:
            self._downloader_date_time_state = self.downloader_dialog.date_time_state()

    def _swaves_base_utc(self) -> datetime | None:
        """UTC instant of x=0 on the CALLISTO time axis."""
        if self.ut_start_sec is None:
            return None
        obs_date = self._extract_observation_date()
        if obs_date is None:
            return None
        return datetime(
            obs_date.year,
            obs_date.month,
            obs_date.day,
            tzinfo=timezone.utc,
        ) + timedelta(seconds=float(self.ut_start_sec))

    def launch_swaves_downloader(self):
        from src.ui.downloads.swaves_downloader import SwavesDownloaderApp

        base_utc = self._swaves_base_utc()
        window = self._current_time_window_utc()

        dialog = getattr(self, "_swaves_dialog", None)
        alive = False
        if dialog is not None:
            try:
                dialog.windowTitle()
                alive = True
            except RuntimeError:
                alive = False

        if not alive:
            dialog = SwavesDownloaderApp(
                self,
                callisto_window=window,
                callisto_base_utc=base_utc,
            )
            dialog.swaves_ready.connect(self._on_swaves_payload_ready)
            self._swaves_dialog = dialog
        else:
            dialog.set_callisto_context(window, base_utc)

        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    @Slot(object)
    def _on_swaves_payload_ready(self, payload):
        if payload is None:
            return

        base_utc = self._swaves_base_utc()
        if base_utc is not None:
            try:
                payload = payload.rebase(base_utc)
            except Exception:
                pass

        self._swaves_payload = payload
        self._swaves_visible = True
        self._swaves_standalone = False

        action = getattr(self, "swaves_panel_action", None)
        if action is not None:
            action.setEnabled(True)
            action.blockSignals(True)
            action.setChecked(True)
            action.blockSignals(False)

        self._log_operation(
            f"Loaded STEREO/SWAVES {payload.spacecraft_label}: "
            f"{payload.start_utc:%Y-%m-%d %H:%M} to {payload.end_utc:%H:%M} UTC."
        )
        self._mark_project_dirty()
        self._redraw_with_swaves()

    def _redraw_with_swaves(self) -> None:
        if self.raw_data is None:
            self._plot_swaves_only()
            return
        data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
        self.plot_data(data, title=self.current_plot_type)

    def _on_swaves_panel_toggled(self, checked: bool):
        self._swaves_visible = bool(checked)
        if getattr(self, "_swaves_payload", None) is None:
            return
        if self.raw_data is None:
            if self._swaves_visible:
                self._plot_swaves_only()
            else:
                self._clear_current_colorbar_artists()
                self.canvas.figure.clf()
                self.canvas.ax = self.canvas.figure.add_subplot(111)
                self._swaves_standalone = False
                style_axes(self.canvas.ax)
                self._apply_mpl_theme()
                self.canvas.draw_idle()
            return
        self._redraw_with_swaves()

    def clear_swaves_panel(self) -> None:
        """Drop the loaded SWAVES data and return to the single-panel view."""
        if getattr(self, "_swaves_payload", None) is None:
            return
        self._swaves_payload = None
        self._swaves_standalone = False
        action = getattr(self, "swaves_panel_action", None)
        if action is not None:
            action.setEnabled(False)
            action.blockSignals(True)
            action.setChecked(True)
            action.blockSignals(False)
        self._swaves_visible = True
        if self.raw_data is not None:
            self._redraw_with_swaves()

    def launch_learmonth_downloader(self):
        self.learmonth_downloader_dialog = LearmonthDownloaderApp()
        self.learmonth_downloader_dialog.import_request.connect(self.process_imported_files)

        self.learmonth_import_success_signal = lambda: self.learmonth_downloader_dialog.accept()
        self.learmonth_downloader_dialog.import_success.connect(self.learmonth_import_success_signal)

        self.learmonth_downloader_dialog.exec()

    def open_goes_xrs_window(self):
        try:
            alive = self._goes_window is not None
            if alive:
                _ = self._goes_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._goes_window = GoesXrsWindow()
        self._goes_window.show()
        self._goes_window.raise_()
        self._goes_window.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._goes_window, "set_time_window"):
            try:
                self._goes_window.set_time_window(window[0], window[1], auto_plot=True)
            except Exception:
                pass

    def open_sep_window(self):
        try:
            alive = self._sep_window is not None
            if alive:
                _ = self._sep_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._sep_window = SepProtonWindow()
        self._sep_window.show()
        self._sep_window.raise_()
        self._sep_window.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._sep_window, "set_time_window"):
            try:
                self._sep_window.set_time_window(window[0], window[1], auto_plot=True)
            except Exception:
                pass

    def open_dst_window(self):
        try:
            alive = self._dst_window is not None
            if alive:
                _ = self._dst_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._dst_window = DstIndexWindow()
        self._dst_window.show()
        self._dst_window.raise_()
        self._dst_window.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._dst_window, "set_time_window"):
            try:
                self._dst_window.set_time_window(window[0], window[1], auto_plot=True)
            except Exception:
                pass

    def open_kp_window(self):
        try:
            alive = self._kp_window is not None
            if alive:
                _ = self._kp_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._kp_window = KpIndexWindow()
        self._kp_window.show()
        self._kp_window.raise_()
        self._kp_window.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._kp_window, "set_time_window"):
            try:
                self._kp_window.set_time_window(window[0], window[1], auto_plot=True)
            except Exception:
                pass

    def open_soho_lasco_window(self):
        self.open_cme_viewer()

    def open_sunpy_window(self):
        from src.ui.solar.sunpy_solar_viewer import SunPySolarViewer  # import here, not at top
        try:
            alive = self._sunpy_window is not None
            if alive:
                _ = self._sunpy_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._sunpy_window = SunPySolarViewer(parent=self)
        self._sunpy_window.show()
        self._sunpy_window.raise_()
        self._sunpy_window.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._sunpy_window, "set_time_window"):
            try:
                self._sunpy_window.set_time_window(window[0], window[1], auto_query=False)
            except Exception:
                pass

    def open_event_figure_composer(self):
        """Open the event-figure composer (File → Export As → Event Figure…)."""
        from src.ui.app.event_figure_composer import EventFigureComposer

        try:
            alive = self._composer_window is not None
            if alive:
                _ = self._composer_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._composer_window = EventFigureComposer(self, self._composer_state, self)
        self._composer_window.show()
        self._composer_window.raise_()
        self._composer_window.activateWindow()
        return self._composer_window

    def open_shock_cme_window(self):
        """Open the radio shock and CME height graph (Analysis → Shock and CME Heights)."""
        from src.ui.app.shock_cme_window import ShockCMEWindow

        try:
            alive = self._shock_cme_window is not None
            if alive:
                _ = self._shock_cme_window.windowTitle()
        except Exception:
            alive = False
        if alive:
            self._shock_cme_window.refresh()
        else:
            self._shock_cme_window = ShockCMEWindow(self, self)
        self._shock_cme_window.show()
        self._shock_cme_window.raise_()
        self._shock_cme_window.activateWindow()
        return self._shock_cme_window

    def open_geomagnetic_window(self):
        """Open the Geomagnetic Response window (it shows the controller's data)."""
        from src.ui.space_weather.geomagnetic_response_window import GeomagneticResponseWindow

        try:
            alive = self._geomagnetic_window is not None
            if alive:
                _ = self._geomagnetic_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._geomagnetic_window = GeomagneticResponseWindow(self._geomagnetic, self)
        self._geomagnetic_window.show()
        self._geomagnetic_window.raise_()
        self._geomagnetic_window.activateWindow()
        if self._geomagnetic.context is None and self._geomagnetic.current_choice() is not None:
            self._geomagnetic.refresh()
        return self._geomagnetic_window

    # -----------------------------
    # Event-context strip
    # -----------------------------
    def _event_strip_x_range(self) -> tuple[float, float] | None:
        """The plot's time range in axis seconds: the data, widened by SWAVES."""
        if self.time is None or len(self.time) == 0:
            return None
        try:
            x0 = float(np.nanmin(self.time))
            x1 = float(np.nanmax(self.time))
        except Exception:
            return None
        payload = getattr(self, "_swaves_payload", None)
        if payload is not None and self._swaves_active():
            try:
                s0, s1 = payload.time_bounds()
                x0, x1 = min(x0, float(s0)), max(x1, float(s1))
            except Exception:
                pass
        return (x0, x1) if np.isfinite(x0) and np.isfinite(x1) and x1 > x0 else None

    def _event_strip_markers(self):
        """The strip's lanes for the current data, or None when it is off or empty."""
        controller = getattr(self, "_event_context", None)
        if controller is None or not controller.enabled or getattr(self, "raw_data", None) is None:
            return None
        base = self._swaves_base_utc()
        bounds = self._event_strip_x_range()
        if base is None or bounds is None:
            return None
        return controller.markers(base, bounds[0], bounds[1])

    def _render_event_strip_mpl(self) -> None:
        ax = getattr(self, "_event_strip_ax", None)
        if ax is None:
            return
        markers = self._event_strip_markers()
        ax.clear()
        if markers is None:
            return
        try:
            self._event_strip_hits = draw_event_strip(ax, markers, origin=False)
            theme = getattr(self, "theme", None)
            if theme is not None and hasattr(theme, "apply_mpl"):
                theme.apply_mpl(self.canvas.figure, ax)
            style_axes(ax)
            ax.tick_params(axis="x", which="both", labelbottom=False)
            ax.set_xlabel("")
        except Exception:
            self._event_strip_hits = []
        if self._event_strip_hover_cid is None:
            try:
                self._event_strip_hover_cid = self.canvas.mpl_connect("motion_notify_event", self._on_event_strip_hover)
            except Exception:
                self._event_strip_hover_cid = None

    def _on_event_strip_hover(self, event) -> None:
        ax = getattr(self, "_event_strip_ax", None)
        if ax is None or event.inaxes is not ax or event.xdata is None or event.ydata is None:
            return
        try:
            x0, x1 = ax.get_xlim()
            slack = abs(x1 - x0) * 0.006
        except Exception:
            slack = 0.0
        for left, right, bottom, top, tip in self._event_strip_hits:
            if left - slack <= event.xdata <= right + slack and bottom <= event.ydata <= top:
                from PySide6.QtGui import QCursor
                from PySide6.QtWidgets import QToolTip

                QToolTip.showText(QCursor.pos(), str(tip), self.canvas)
                return

    def _refresh_event_strip(self) -> None:
        """New catalog results or settings: redraw the strip on both canvases.

        Deferred and coalesced: a project open queues its own replot, and the
        strip check must see that plot (and its restored zoom), not the old one.
        """
        if getattr(self, "_event_strip_refresh_pending", False):
            return
        self._event_strip_refresh_pending = True
        QTimer.singleShot(0, self._apply_event_strip_refresh)

    def _apply_event_strip_refresh(self) -> None:
        self._event_strip_refresh_pending = False
        if getattr(self, "raw_data", None) is None:
            return
        markers = self._event_strip_markers()
        try:
            self.accel_canvas.set_event_strip(markers)
        except Exception:
            pass
        has_strip = getattr(self, "_event_strip_ax", None) is not None
        if (markers is not None) != has_strip:
            # The strip is part of the axes layout: adding or removing it rebuilds the plot.
            data = self._current_dynamic_spectrum_source_data()
            if data is not None:
                self.plot_data(data, title=self.current_plot_type, keep_view=True)
            return
        if has_strip:
            self._render_event_strip_mpl()
            try:
                self.canvas.draw_idle()
            except Exception:
                pass

    def _on_event_context_result(self, _result=None) -> None:
        # An opened project, or Reset All, may have changed the sources; keep the menu honest.
        for source, act in getattr(self, "event_strip_source_actions", {}).items():
            wanted = source in self._event_context.sources
            if act.isChecked() != wanted:
                was = act.blockSignals(True)
                act.setChecked(wanted)
                act.blockSignals(was)
        self._refresh_event_strip()

    def _on_autofetch_toggled(self, enabled: bool) -> None:
        """Fetch Event Context Automatically: remembered, and what is now due is fetched."""
        set_autofetch_preference(bool(enabled))
        self._geomagnetic.autofetch_changed()
        self._event_context.autofetch_changed()

    def _on_event_context_status(self, text) -> None:
        self.statusBar().showMessage(str(text), 5000)

    def _on_event_context_enabled_changed(self, enabled: bool) -> None:
        action = getattr(self, "event_strip_action", None)
        if action is not None and action.isChecked() != bool(enabled):
            was = action.blockSignals(True)
            action.setChecked(bool(enabled))
            action.blockSignals(was)
        if enabled and self._event_context.result is None and self._event_context.range is not None:
            self._event_context.refresh()
        self._refresh_event_strip()

    def _on_event_strip_sources_changed(self, _checked: bool = False) -> None:
        chosen = [source for source, act in self.event_strip_source_actions.items() if act.isChecked()]
        self._event_context.set_sources(chosen)
        self._refresh_event_strip()

    def _update_geomagnetic_event(self) -> None:
        """Point the geomagnetic response at the loaded data's observation start."""
        try:
            ctx = self._goes_overlay_request_context()
        except Exception:
            ctx = None
        if not ctx:
            return
        label = f"FITS: {os.path.basename(str(getattr(self, 'filename', '') or 'loaded data'))}"
        self._geomagnetic.set_loaded_event(ctx["start_utc"], label, radio_interval=(ctx["start_utc"], ctx["end_utc"]))
        self._event_context.set_range(ctx["start_utc"], ctx["end_utc"])

    def _target_events_after_restore(self) -> None:
        """After a project or snapshot opens, point what it did not restore at the spectrum.

        A restored geomagnetic response or event strip keeps its own event (an
        override from the burst list included); one the file did not hold gets
        the restored spectrum's event, exactly as loading the FITS file would.
        """
        try:
            ctx = self._goes_overlay_request_context()
        except Exception:
            ctx = None
        if not ctx:
            return
        if self._geomagnetic.current_choice() is None:
            label = f"FITS: {os.path.basename(str(getattr(self, 'filename', '') or 'loaded data'))}"
            self._geomagnetic.set_loaded_event(ctx["start_utc"], label, radio_interval=(ctx["start_utc"], ctx["end_utc"]))
        if self._event_context.range is None:
            self._event_context.set_range(ctx["start_utc"], ctx["end_utc"])

    def _on_external_event_selected(self, when, label: str, source: str = SOURCE_DOWNLOADER) -> None:
        """A burst-list or downloader selection overrides the loaded data's event."""
        if when is None:
            return
        kind = str(source or SOURCE_DOWNLOADER)
        self._geomagnetic.select_event(when, str(label), kind)

    def open_gcs_fitting_window(self, target_time=None, *, cache_dir=None):
        """Open the one three-viewpoint GCS CME fitting window.

        The Solar Image Analysis window opens it through here too, handing over
        the moment it is looking at (``target_time``), so there is only ever
        one GCS window and it belongs to the one project.
        """
        from src.ui.gcs.gcs_fitting_window import GCSFittingWindow  # import here, not at top

        # The menu action's triggered signal passes a bool (checked); only a
        # real time is a target.
        if not isinstance(target_time, datetime):
            target_time = None
        event_range = None if target_time is not None else self._current_time_window_utc()
        try:
            alive = self._gcs_window is not None
            if alive:
                _ = self._gcs_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            # Only what is known is passed on: the window has its own defaults.
            options = {"event_range": event_range}
            for name, value in (("target_time", target_time), ("cache_dir", cache_dir),
                                ("theme", getattr(self, "theme", None))):
                if value is not None:
                    options[name] = value
            self._gcs_window = GCSFittingWindow(self, **options)
            coordinator = getattr(self, "_project_coordinator", None)
            if coordinator is not None:
                coordinator.connect_window(self._gcs_window)
        elif target_time is not None:
            self._gcs_window.set_target_time(target_time)
        elif event_range:
            self._gcs_window.set_time_window(*event_range)
        self._gcs_window.show()
        self._gcs_window.raise_()
        self._gcs_window.activateWindow()
        return self._gcs_window

    def open_solar_data_analysis_window(self):
        try:
            from src.ui.solar.solar_data_analysis_window import SolarDataAnalysisWindow  # import here, not at top
        except Exception as exc:
            # A failure here is almost always a stale source checkout (e.g. one
            # machine pulled new UI code that imports backend symbols another
            # machine has not synced yet). Show an actionable message instead of
            # crashing with a raw traceback.
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(
                self,
                tr("Solar Image Analysis"),
                tr("The Solar Image Analysis window could not be loaded.\n\n{name}: {error}\n\n"
                   "This usually means the source code on this computer is out of date. Update it (git pull) and "
                   "restart the application.").format(name=type(exc).__name__, error=exc),
            )
            return
        try:
            alive = self._solar_data_analysis_window is not None
            if alive:
                _ = self._solar_data_analysis_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._solar_data_analysis_window = SolarDataAnalysisWindow(parent=self)
            self._project_coordinator.connect_window(self._solar_data_analysis_window)
        self._solar_data_analysis_window.show()
        self._solar_data_analysis_window.raise_()
        self._solar_data_analysis_window.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._solar_data_analysis_window, "set_time_window"):
            try:
                self._solar_data_analysis_window.set_time_window(window[0], window[1], auto_query=False)
            except Exception:
                pass

    def _capture_state(self):
        """Capture the current application state for Undo/Redo."""
        state = {
            "raw_data": None if self.raw_data is None else self.raw_data.copy(),
            "noise_reduced_data": None if self.noise_reduced_data is None else self.noise_reduced_data.copy(),
            "noise_reduced_original": None if self.noise_reduced_original is None else self.noise_reduced_original.copy(),
            "noise_reduced_original_plot_type": str(
                getattr(self, "noise_reduced_original_plot_type", "Background Subtracted")
            ),
            "lasso_mask": None if self.lasso_mask is None else self.lasso_mask.copy(),
            "gap_row_mask": None if self._gap_row_mask is None else np.asarray(self._gap_row_mask, dtype=bool).copy(),
            "freqs": None if self.freqs is None else self.freqs.copy(),
            "time": None if self.time is None else self.time.copy(),
            "filename": self.filename,
            "current_plot_type": self.current_plot_type,
            "lower_slider": self._legacy_noise_threshold_value(self.noise_clip_low),
            "upper_slider": self._legacy_noise_threshold_value(self.noise_clip_high),
            "noise_clip_low": float(self.noise_clip_low),
            "noise_clip_high": float(self.noise_clip_high),
            "noise_clip_scale": str(self.noise_clip_scale),
            "background_method": str(self.background_method),
            "background_applied_method": self._background_applied_method,
            "use_db": self.use_db,
            "use_utc": self.use_utc,
            "cmap": self.current_cmap_name,
            "frequency_step_mhz": self._frequency_step_mhz,
            "view": self._capture_view(),
            "light_curve_frequency_mhz": getattr(self, "_light_curve_frequency_mhz", None),
            "light_curve_records": self._light_curve_records_payload(),
            "light_curve_settings": self._light_curve_settings_payload(),
            "light_curve_click_mode": self._light_curve_click_mode_checked(),
        }
        return state

    def _entry_kind(self, entry) -> str:
        if isinstance(entry, dict) and entry.get("kind") in ("state", "view"):
            return entry["kind"]
        return "state"

    def _entry_state(self, entry):
        if self._entry_kind(entry) != "state":
            return None
        if isinstance(entry, dict) and "state" in entry:
            return entry["state"]
        return entry

    def _entry_view(self, entry):
        kind = self._entry_kind(entry)
        if kind == "view":
            return entry.get("view") if isinstance(entry, dict) else None
        st = self._entry_state(entry)
        if isinstance(st, dict):
            return st.get("view")
        return None

    def _count_state_entries(self, stack) -> int:
        n = 0
        for e in stack:
            if self._entry_kind(e) == "state":
                n += 1
        return n

    def _trim_history(self):
        # Enforce limit on heavy (state) snapshots by dropping the oldest state entry,
        # along with any older view entries before it.
        while self._count_state_entries(self._undo_stack) > self._max_undo:
            drop_to = None
            for i, e in enumerate(self._undo_stack):
                if self._entry_kind(e) == "state":
                    drop_to = i
                    break
            if drop_to is None:
                break
            del self._undo_stack[: drop_to + 1]

        # Guardrail to prevent unbounded growth from view-history spam
        if len(self._undo_stack) > self._max_history_entries:
            extra = len(self._undo_stack) - self._max_history_entries
            del self._undo_stack[:extra]

        if len(self._redo_stack) > self._max_history_entries:
            extra = len(self._redo_stack) - self._max_history_entries
            del self._redo_stack[:extra]

    def _views_close(self, a, b, tol: float = 1e-6) -> bool:
        if not a or not b:
            return False
        for key in ("xlim", "ylim"):
            try:
                a0, a1 = a.get(key)
                b0, b1 = b.get(key)
            except Exception:
                return False
            try:
                a0 = float(a0)
                a1 = float(a1)
                b0 = float(b0)
                b1 = float(b1)
            except Exception:
                return False
            if abs(a0 - b0) > tol or abs(a1 - b1) > tol:
                return False
        return True

    def _push_undo_view(self, view):
        if not view:
            return
        # Avoid pushing duplicate consecutive view entries
        if self._undo_stack and self._entry_kind(self._undo_stack[-1]) == "view":
            last_view = self._entry_view(self._undo_stack[-1])
            if last_view and self._views_close(last_view, view):
                return

        self._undo_stack.append({"kind": "view", "view": view})
        self._redo_stack.clear()
        self._trim_history()

    def _push_undo_state(self):
        self._undo_stack.append({"kind": "state", "state": self._capture_state()})
        self._redo_stack.clear()
        self._trim_history()
        self._mark_project_dirty()

    def _restore_state(self, state):
        """Restore a previously captured application state."""
        self.raw_data = state["raw_data"]
        self.noise_reduced_data = state["noise_reduced_data"]
        self.noise_reduced_original = state["noise_reduced_original"]
        self.noise_reduced_original_plot_type = self._normalize_plot_type(
            state.get("noise_reduced_original_plot_type", "Background Subtracted")
        )
        self.lasso_mask = state["lasso_mask"]
        self._gap_row_mask = state.get("gap_row_mask", None)
        self.freqs = state["freqs"]
        self.time = state["time"]
        self.filename = state["filename"]
        self.current_plot_type = state["current_plot_type"]
        self.use_db = state["use_db"]
        self.use_utc = state["use_utc"]
        self.current_cmap_name = state["cmap"]
        self._frequency_step_mhz = state.get("frequency_step_mhz", None)
        self._set_light_curve_settings(
            state.get("light_curve_settings", self._light_curve_settings_payload()),
            persist=False,
            sync_dialog=True,
            render=False,
        )
        self._set_light_curve_records(
            state.get("light_curve_records", None),
            legacy_frequency=state.get("light_curve_frequency_mhz", None),
            render=False,
        )
        self._set_light_curve_click_mode_checked(bool(state.get("light_curve_click_mode", False)))
        self._update_frequency_axis_state()
        low, high, scale = self._noise_thresholds_from_mapping(
            state,
            default_low=self.noise_clip_low,
            default_high=self.noise_clip_high,
            default_scale=self.noise_clip_scale,
        )
        self._restore_background_state(state)
        self._set_noise_clip_state(low, high, scale=scale, sync_widgets=True)
        if self.raw_data is not None:
            self._fit_noise_clip_bounds_to_data(self._current_product_data())
        self._update_noise_clip_value_labels()
        self._restore_dataset_state_extras(state)

        if self.raw_data is not None:
            data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(data, title=self.current_plot_type, restore_view=state.get("view"))

    def _restore_background_state(self, mapping) -> None:
        """Restore the sidebar method and the method behind the processed data.

        Snapshots written before the Background Subtraction section existed
        carry neither key, so the processed data they hold are left unlabelled.
        """
        source = dict(mapping or {})
        self._set_background_method_state(source.get("background_method", self.background_method))
        applied = source.get("background_applied_method", None)
        if applied is None or self.noise_reduced_data is None:
            self._background_applied_method = None
        else:
            self._background_applied_method = self._normalize_sidebar_background_method(applied)

    def _restore_dataset_state_extras(self, state) -> None:
        """Restore the keys only a timeline edit records.

        Entries pushed by ordinary operations do not carry them, so undo
        behaviour everywhere else is unchanged.
        """
        if "combined_sources" not in state:
            return

        self._is_combined = bool(state.get("is_combined", False))
        self._combined_mode = state.get("combined_mode", None)
        self._combined_sources = list(state.get("combined_sources", []) or [])
        self._combined_options = dict(state.get("combined_options", {}) or {})
        header0 = state.get("fits_header0", None)
        self._fits_header0 = None if header0 is None else header0.copy()
        self._refresh_instrument_profile()
        self._fits_source_path = state.get("fits_source_path", None)
        self.ut_start_sec = state.get("ut_start_sec", None)
        self._annotations = normalize_annotations(state.get("annotations", []))
        self._measurement_result = state.get("measurement_result", None)
        self._measurement_capture_points = []
        self.drift_points = list(state.get("drift_points", []) or [])
        self._render_annotations()
        self._refresh_timeline_panel()

    def undo(self):
        if not self._undo_stack:
            self.statusBar().showMessage(tr("Nothing to undo"), 2000)
            return
        entry = self._undo_stack.pop()
        kind = self._entry_kind(entry)

        if kind == "view":
            cur_view = self._capture_view()
            if cur_view:
                self._redo_stack.append({"kind": "view", "view": cur_view})
                self._trim_history()

            view = self._entry_view(entry)
            if view:
                self._restore_view(view)
                self.canvas.draw_idle()
        else:
            current = {"kind": "state", "state": self._capture_state()}
            self._redo_stack.append(current)
            self._trim_history()

            state = self._entry_state(entry)
            if state:
                self._restore_state(state)

        self.statusBar().showMessage(tr("Undo"), 2000)
        self._sync_toolbar_enabled_states()

    def redo(self):
        if not self._redo_stack:
            self.statusBar().showMessage(tr("Nothing to redo"), 2000)
            return
        entry = self._redo_stack.pop()
        kind = self._entry_kind(entry)

        if kind == "view":
            cur_view = self._capture_view()
            if cur_view:
                self._undo_stack.append({"kind": "view", "view": cur_view})
                self._trim_history()

            view = self._entry_view(entry)
            if view:
                self._restore_view(view)
                self.canvas.draw_idle()
        else:
            current = {"kind": "state", "state": self._capture_state()}
            self._undo_stack.append(current)
            self._trim_history()

            state = self._entry_state(entry)
            if state:
                self._restore_state(state)

        self.statusBar().showMessage(tr("Redo"), 2000)
        self._sync_toolbar_enabled_states()

    # -----------------------------
    # Project/session Save + Load
    # -----------------------------

    def _log_operation(self, message: str) -> None:
        msg = str(message or "").strip()
        if not msg:
            return
        self._processing_log.append(
            {
                "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "msg": msg,
            }
        )
        if len(self._processing_log) > 500:
            self._processing_log = self._processing_log[-500:]

    def _perform_autosave(self):
        if not self._project_has_content():
            return
        if not getattr(self, "_project_dirty", False):
            return

        try:
            # Always link mode: autosave must stay fast and small.
            meta, arrays, _files = self._project_coordinator.capture(STORAGE_LINK)
            save_recovery_snapshot(
                meta=meta,
                arrays=arrays,
                source_project_path=getattr(self, "_project_path", None),
                reason="timer",
                max_snapshots=DEFAULT_MAX_SNAPSHOTS,
            )
            self.statusBar().showMessage(tr("Autosaved recovery snapshot."), 2500)
        except Exception as e:
            self.statusBar().showMessage(tr("Autosave failed: {error}").format(error=e), 4000)

    def _load_snapshot_path(self, path: str, *, mark_dirty: bool = True) -> bool:
        if not path:
            return False
        try:
            payload = load_recovery_snapshot(path)
        except Exception as e:
            QMessageBox.warning(self, tr("Recovery Failed"), tr("Could not open recovery snapshot:\n{error}").format(error=e))
            return False

        self._project_coordinator.apply(payload)
        self._target_events_after_restore()
        self._set_project_clean(None)
        if mark_dirty:
            self._mark_project_dirty()
        self.statusBar().showMessage(tr("Recovered session from {file_name}").format(file_name=os.path.basename(path)), 5000)
        self._report_unrestored_parts(tr("Recover Session"))
        self._log_operation(f"Recovered snapshot: {os.path.basename(path)}")
        return True

    def _prompt_recovery_if_needed(self):
        # Prevent blocking recovery prompts in automated/headless runs.
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return
        if os.environ.get("E_CALLISTO_DISABLE_RECOVERY_PROMPT", "").strip() == "1":
            return
        clean_exit = bool(getattr(self, "_previous_clean_exit", True))
        if clean_exit:
            return

        path = latest_snapshot_path()
        if not path:
            return

        resp = QMessageBox.question(
            self,
            tr("Recover Last Session"),
            tr("An unclean exit was detected. Recover the latest autosave snapshot?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if resp == QMessageBox.StandardButton.Yes:
            self._load_snapshot_path(path, mark_dirty=True)

    def recover_last_session(self):
        path = latest_snapshot_path()
        if not path:
            QMessageBox.information(self, tr("Recover Last Session"), tr("No recovery snapshot was found."))
            return
        self._load_snapshot_path(path, mark_dirty=True)

    def _ensure_rfi_dialog(self):
        if self._rfi_dialog is not None:
            return self._rfi_dialog
        self._rfi_dialog = RFIControlDialog(initial=self._rfi_config, parent=self)
        self._rfi_dialog.previewRequested.connect(self._preview_rfi_from_dialog)
        self._rfi_dialog.applyRequested.connect(self._apply_rfi_from_dialog)
        self._rfi_dialog.resetRequested.connect(self.reset_rfi)
        return self._rfi_dialog

    def _rfi_source_data(self):
        if self.noise_reduced_data is not None:
            return self.noise_reduced_data
        return self.raw_data

    def _preview_rfi_from_dialog(self, cfg: dict):
        self._rfi_config.update(dict(cfg or {}))
        src = self._rfi_source_data()
        if src is None:
            QMessageBox.information(self, tr("RFI Cleaning"), tr("Load a FITS file first."))
            return

        try:
            result = clean_rfi(
                src,
                kernel_time=int(self._rfi_config.get("kernel_time", 3)),
                kernel_freq=int(self._rfi_config.get("kernel_freq", 3)),
                channel_z_threshold=float(self._rfi_config.get("channel_z_threshold", 6.0)),
                percentile_clip=float(self._rfi_config.get("percentile_clip", 99.5)),
                enabled=bool(self._rfi_config.get("enabled", True)),
            )
            self._rfi_preview_data = result.data
            self._rfi_preview_masked = list(result.masked_channel_indices)
            self._rfi_config = rfi_config_dict(
                enabled=bool(self._rfi_config.get("enabled", True)),
                kernel_time=int(self._rfi_config.get("kernel_time", 3)),
                kernel_freq=int(self._rfi_config.get("kernel_freq", 3)),
                channel_z_threshold=float(self._rfi_config.get("channel_z_threshold", 6.0)),
                percentile_clip=float(self._rfi_config.get("percentile_clip", 99.5)),
                masked_channel_indices=self._rfi_preview_masked,
                applied=False,
            )
            if self._rfi_dialog is not None:
                self._rfi_dialog.set_masked_channels(self._rfi_preview_masked)

            self.plot_data(self._rfi_preview_data, title=self.current_plot_type, keep_view=True)
            self.statusBar().showMessage(tr("RFI preview updated."), 3000)
        except Exception as e:
            QMessageBox.warning(self, tr("RFI Preview Failed"), str(e))

    def _apply_rfi_from_dialog(self, cfg: dict):
        self._rfi_config.update(dict(cfg or {}))
        self.apply_rfi_now()

    def open_rfi_panel(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("RFI Cleaning"), tr("Load a FITS file first."))
            return
        dlg = self._ensure_rfi_dialog()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def apply_rfi_now(self):
        src = self._rfi_source_data()
        if src is None:
            QMessageBox.information(self, tr("Apply RFI"), tr("Load a FITS file first."))
            return

        cfg = dict(self._rfi_config or {})
        if self._rfi_preview_data is None:
            self._preview_rfi_from_dialog(cfg)
        if self._rfi_preview_data is None:
            return

        backup_before_rfi = np.asarray(src, dtype=np.float32).copy()
        backup_plot_type = self._normalize_plot_type(
            getattr(self, "current_plot_type", "Background Subtracted")
        )
        self._push_undo_state()
        self.noise_reduced_data = np.asarray(self._rfi_preview_data, dtype=np.float32).copy()
        self.noise_reduced_original = backup_before_rfi
        self.noise_reduced_original_plot_type = backup_plot_type
        self.current_plot_type = "RFI Cleaned"
        self._rfi_config = rfi_config_dict(
            enabled=bool(cfg.get("enabled", True)),
            kernel_time=int(cfg.get("kernel_time", 3)),
            kernel_freq=int(cfg.get("kernel_freq", 3)),
            channel_z_threshold=float(cfg.get("channel_z_threshold", 6.0)),
            percentile_clip=float(cfg.get("percentile_clip", 99.5)),
            masked_channel_indices=list(self._rfi_preview_masked),
            applied=True,
        )
        if self._rfi_dialog is not None:
            self._rfi_dialog.set_masked_channels(self._rfi_preview_masked)

        self.plot_data(self.noise_reduced_data, title="RFI Cleaned", keep_view=True)
        self._mark_project_dirty()
        self._log_operation(
            f"Applied RFI cleaning (kT={self._rfi_config['kernel_time']}, "
            f"kF={self._rfi_config['kernel_freq']}, "
            f"z>{self._rfi_config['channel_z_threshold']}, "
            f"pct={self._rfi_config['percentile_clip']})."
        )

    def reset_rfi(self):
        self._rfi_preview_data = None
        self._rfi_preview_masked = []
        self._rfi_config = rfi_config_dict(
            enabled=True,
            kernel_time=3,
            kernel_freq=3,
            channel_z_threshold=6.0,
            percentile_clip=99.5,
            masked_channel_indices=[],
            applied=False,
        )
        if self._rfi_dialog is not None:
            try:
                self._rfi_dialog.enabled_chk.setChecked(True)
                self._rfi_dialog.kernel_time_spin.setValue(3)
                self._rfi_dialog.kernel_freq_spin.setValue(3)
                self._rfi_dialog.z_thresh_spin.setValue(6.0)
                self._rfi_dialog.percentile_spin.setValue(99.5)
                self._rfi_dialog.set_masked_channels([])
            except Exception:
                pass
        if self.raw_data is not None:
            base = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            self.plot_data(base, title=self.current_plot_type, keep_view=True)
        self.statusBar().showMessage(tr("RFI settings reset."), 2500)

    def _annotation_disconnect_mpl(self):
        if self._annotation_mpl_cid is not None:
            try:
                self.canvas.mpl_disconnect(self._annotation_mpl_cid)
            except Exception:
                pass
            self._annotation_mpl_cid = None

    def _default_annotation_style_defaults(self) -> dict:
        return {
            "color": DEFAULT_ANNOTATION_COLOR,
            "line_width": 1.5,
            "text_color": DEFAULT_ANNOTATION_COLOR,
            "text_font_family": "",
            "text_font_size": DEFAULT_TEXT_FONT_SIZE,
            "text_bold": False,
            "text_italic": False,
        }

    def _merge_annotation_style_defaults(self, payload: dict | None = None) -> dict:
        defaults = self._default_annotation_style_defaults()
        raw = dict(payload or {})

        out = dict(defaults)
        out["color"] = str(raw.get("color") or defaults["color"])
        try:
            out["line_width"] = max(0.5, float(raw.get("line_width", defaults["line_width"])))
        except Exception:
            out["line_width"] = float(defaults["line_width"])
        out["text_color"] = str(raw.get("text_color") or out["color"] or defaults["text_color"])
        out["text_font_family"] = str(raw.get("text_font_family") or defaults["text_font_family"])
        try:
            out["text_font_size"] = max(6, int(raw.get("text_font_size", defaults["text_font_size"])))
        except Exception:
            out["text_font_size"] = int(defaults["text_font_size"])
        out["text_bold"] = bool(raw.get("text_bold", defaults["text_bold"]))
        out["text_italic"] = bool(raw.get("text_italic", defaults["text_italic"]))
        return out

    def _text_annotation_style_defaults(self) -> dict:
        merged = self._merge_annotation_style_defaults(self._annotation_style_defaults)
        return {
            "color": str(merged.get("text_color") or merged.get("color") or DEFAULT_ANNOTATION_COLOR),
            "font_family": str(merged.get("text_font_family") or ""),
            "font_size": int(merged.get("text_font_size", DEFAULT_TEXT_FONT_SIZE)),
            "font_bold": bool(merged.get("text_bold", False)),
            "font_italic": bool(merged.get("text_italic", False)),
        }

    def _annotation_text_style(self, ann: dict | None = None) -> dict:
        style = self._text_annotation_style_defaults()
        if not isinstance(ann, dict):
            return style
        style["color"] = str(ann.get("color") or style["color"])
        style["font_family"] = str(ann.get("font_family") or style["font_family"])
        try:
            style["font_size"] = max(6, int(ann.get("font_size", style["font_size"])))
        except Exception:
            pass
        style["font_bold"] = bool(ann.get("font_bold", style["font_bold"]))
        style["font_italic"] = bool(ann.get("font_italic", style["font_italic"]))
        return style

    def _remember_text_annotation_style(self, style: dict | None) -> None:
        merged = self._merge_annotation_style_defaults(self._annotation_style_defaults)
        raw = dict(style or {})
        merged["text_color"] = str(raw.get("color") or merged["text_color"])
        merged["text_font_family"] = str(raw.get("font_family") or merged["text_font_family"])
        try:
            merged["text_font_size"] = max(6, int(raw.get("font_size", merged["text_font_size"])))
        except Exception:
            pass
        merged["text_bold"] = bool(raw.get("font_bold", merged["text_bold"]))
        merged["text_italic"] = bool(raw.get("font_italic", merged["text_italic"]))
        self._annotation_style_defaults = merged

    def _text_annotation_label(self, index: int, ann: dict) -> str:
        points = ann.get("points") or []
        x, y = (points[0] if points else [0.0, 0.0])
        text = str(ann.get("text") or "").replace("\n", " ").strip()
        if len(text) > 32:
            text = f"{text[:29]}..."
        if not text:
            text = "<blank>"
        return f"#{index + 1} {text} @ ({float(x):.2f}, {float(y):.2f})"

    def _text_annotations_with_indices(self) -> list[tuple[int, dict, str]]:
        out: list[tuple[int, dict, str]] = []
        for index, ann in enumerate(list(self._annotations or [])):
            if str((ann or {}).get("kind", "")).strip().lower() != "text":
                continue
            out.append((index, ann, self._text_annotation_label(index, ann)))
        return out

    def _choose_text_annotation_index(self, *, title: str, prompt: str) -> int | None:
        rows = self._text_annotations_with_indices()
        if not rows:
            QMessageBox.information(self, title, tr("There are no text labels available."))
            return None
        if len(rows) == 1:
            return int(rows[0][0])

        labels = [label for _, _, label in rows]
        choice, ok = QInputDialog.getItem(self, title, prompt, labels, 0, False)
        if not ok or not choice:
            return None
        for index, _ann, label in rows:
            if label == choice:
                return int(index)
        return None

    def _open_text_annotation_dialog(self, *, title: str, text: str = "", style: dict | None = None) -> dict | None:
        dlg = TextAnnotationDialog(
            title=title,
            initial_text=text,
            initial_style=style or self._text_annotation_style_defaults(),
            parent=self,
        )
        if dlg.exec() != QDialog.Accepted:
            return None
        return dlg.payload()

    def _replace_annotation(self, index: int, updated: dict, *, status_message: str, log_message: str) -> bool:
        if index < 0 or index >= len(self._annotations):
            return False
        normalized = normalize_annotations([updated])
        if not normalized:
            return False
        self._annotations[index] = normalized[0]
        self._render_annotations()
        self._mark_project_dirty()
        self.statusBar().showMessage(status_message, 3000)
        self._log_operation(log_message)
        return True

    def _move_selected_text_annotation_to(self, point) -> None:
        index = self._annotation_target_index
        if index is None or index < 0 or index >= len(self._annotations):
            self._reset_annotation_mode()
            return
        ann = dict(self._annotations[index] or {})
        if str(ann.get("kind", "")).strip().lower() != "text":
            self._reset_annotation_mode()
            return
        try:
            x, y = point
            ann["points"] = [[float(x), float(y)]]
        except Exception:
            self._reset_annotation_mode()
            return

        label = self._text_annotation_label(index, ann)
        self._replace_annotation(
            index,
            ann,
            status_message=tr("Moved text label."),
            log_message=f"Moved text label: {label}",
        )
        self._reset_annotation_mode()

    def _reset_annotation_mode(self):
        self._annotation_mode = None
        self._annotation_click_points = []
        self._annotation_pending_text = ""
        self._annotation_pending_text_style = {}
        self._annotation_target_index = None
        self.lasso_active = False
        self._annotation_disconnect_mpl()
        if self._hardware_mode_enabled():
            try:
                self.accel_canvas.stop_interaction_capture()
            except Exception:
                pass
        else:
            try:
                self.canvas.mpl_disconnect(self._cid_press)
            except Exception:
                pass
            try:
                self.canvas.mpl_disconnect(self._cid_motion)
            except Exception:
                pass
            try:
                self.canvas.mpl_disconnect(self._cid_release)
            except Exception:
                pass
            self._cid_press = self.canvas.mpl_connect("button_press_event", self.on_mouse_press)
            self._cid_motion = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
            self._cid_release = self.canvas.mpl_connect("button_release_event", self.on_mouse_release)

    def _render_annotations(self):
        # Matplotlib overlay
        try:
            ax = self.canvas.ax
            stale = getattr(self, "_annotation_artists", None) or []
            for artist in stale:
                try:
                    artist.remove()
                except Exception:
                    pass
            artists = []
            for ann in self._annotations:
                if not ann.get("visible", True):
                    continue
                kind = ann.get("kind")
                pts = ann.get("points") or []
                color = ann.get("color", "#00d4ff")
                lw = float(ann.get("line_width", 1.5))
                if kind in {"polygon", "line"} and len(pts) >= 2:
                    xs = [float(p[0]) for p in pts]
                    ys = [float(p[1]) for p in pts]
                    if kind == "polygon":
                        xs.append(xs[0]); ys.append(ys[0])
                    line = ax.plot(xs, ys, color=color, linewidth=lw, alpha=0.95)[0]
                    artists.append(line)
                elif kind == "text" and len(pts) >= 1:
                    x, y = pts[0]
                    text_style = self._annotation_text_style(ann)
                    text_kwargs = {}
                    if text_style["font_family"]:
                        text_kwargs["fontfamily"] = text_style["font_family"]
                    text_artist = ax.text(
                        float(x),
                        float(y),
                        str(ann.get("text", "")),
                        color=text_style["color"],
                        fontsize=text_style["font_size"],
                        fontweight="bold" if text_style["font_bold"] else "normal",
                        fontstyle="italic" if text_style["font_italic"] else "normal",
                        ha="left",
                        va="bottom",
                        **text_kwargs,
                    )
                    artists.append(text_artist)
            self._annotation_artists = artists
            self.canvas.draw_idle()
        except Exception:
            pass

        # Hardware overlay
        try:
            self.accel_canvas.set_annotations(self._annotations if self._annotations_visible else [])
        except Exception:
            pass

    def _add_annotation(self, ann: dict):
        self._annotations.append(ann)
        self._render_annotations()
        self._mark_project_dirty()
        self._log_operation(f"Added annotation: {ann.get('kind')}")

    def start_annotation_polygon(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Annotations"), tr("Load a FITS file first."))
            return
        self._disable_light_curve_click_mode()
        self._reset_annotation_mode()
        self._annotation_mode = "polygon"
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
            self.accel_canvas.begin_annotation_capture("polygon")
            self.statusBar().showMessage(
                tr("Left-click to add polygon vertices. Double-click or right-click to finish."),
                5000,
            )
            return

        try:
            self.canvas.mpl_disconnect(self._cid_press)
            self.canvas.mpl_disconnect(self._cid_motion)
            self.canvas.mpl_disconnect(self._cid_release)
        except Exception:
            pass
        self._annotation_mpl_cid = self.canvas.mpl_connect("button_press_event", self._on_annotation_mpl_click)
        self.statusBar().showMessage(
            tr("Click points for polygon. Right-click to finish."), 5000
        )

    def start_annotation_line(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Annotations"), tr("Load a FITS file first."))
            return
        self._disable_light_curve_click_mode()
        self._reset_annotation_mode()
        self._annotation_mode = "line"
        self._annotation_click_points = []
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
            self.accel_canvas.begin_annotation_capture("line")
            self.statusBar().showMessage(tr("Click the start point, then the end point for the line."), 5000)
            return
        try:
            self.canvas.mpl_disconnect(self._cid_press)
            self.canvas.mpl_disconnect(self._cid_motion)
            self.canvas.mpl_disconnect(self._cid_release)
        except Exception:
            pass
        self._annotation_mpl_cid = self.canvas.mpl_connect("button_press_event", self._on_annotation_mpl_click)
        self.statusBar().showMessage(tr("Click start and end points for line annotation."), 5000)

    def start_annotation_text(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Annotations"), tr("Load a FITS file first."))
            return
        payload = self._open_text_annotation_dialog(
            title=tr("Add Text Annotation"),
            style=self._text_annotation_style_defaults(),
        )
        if not payload:
            return
        self._disable_light_curve_click_mode()
        self._reset_annotation_mode()
        self._annotation_mode = "text"
        self._annotation_pending_text = str(payload.get("text") or "").strip()
        self._annotation_pending_text_style = dict(payload)
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
            self.accel_canvas.begin_annotation_capture("text")
            self.statusBar().showMessage(tr("Click where to place the text annotation."), 5000)
            return
        try:
            self.canvas.mpl_disconnect(self._cid_press)
            self.canvas.mpl_disconnect(self._cid_motion)
            self.canvas.mpl_disconnect(self._cid_release)
        except Exception:
            pass
        self._annotation_mpl_cid = self.canvas.mpl_connect("button_press_event", self._on_annotation_mpl_click)
        self.statusBar().showMessage(tr("Click where to place text annotation."), 5000)

    def _on_annotation_mpl_click(self, event):
        if event.inaxes != self.canvas.ax:
            return
        if event.xdata is None or event.ydata is None:
            return

        x = float(event.xdata)
        y = float(event.ydata)

        if self._annotation_mode == "line":
            self._annotation_click_points.append([x, y])
            if len(self._annotation_click_points) >= 2:
                self._commit_line_annotation(self._annotation_click_points[:2])
            return

        if self._annotation_mode == "text":
            self._commit_text_annotation((x, y))
            return

        if self._annotation_mode == "move_text":
            if event.button == 3:
                self._reset_annotation_mode()
                self.statusBar().showMessage(tr("Cancelled text label move."), 2500)
                return
            self._move_selected_text_annotation_to((x, y))
            return

        if self._annotation_mode == "polygon":
            if event.button == 3 and len(self._annotation_click_points) >= 3:
                self._on_annotation_polygon_finished(self._annotation_click_points)
                return
            self._annotation_click_points.append([x, y])

    def _on_annotation_polygon_finished(self, verts):
        if self._annotation_mode != "polygon":
            return
        if not verts or len(verts) < 3:
            self._reset_annotation_mode()
            return
        ann = make_annotation(
            kind="polygon",
            points=verts,
            color=self._annotation_style_defaults["color"],
            line_width=self._annotation_style_defaults["line_width"],
            visible=self._annotations_visible,
        )
        self._add_annotation(ann)
        self._reset_annotation_mode()

    def edit_text_label(self):
        index = self._choose_text_annotation_index(
            title=tr("Edit Text Label"),
            prompt=tr("Choose label:"),
        )
        if index is None:
            return
        ann = dict(self._annotations[index] or {})
        payload = self._open_text_annotation_dialog(
            title=tr("Edit Text Label"),
            text=str(ann.get("text") or ""),
            style=self._annotation_text_style(ann),
        )
        if not payload:
            return

        ann["text"] = str(payload.get("text") or "").strip()
        ann["color"] = str(payload.get("color") or ann.get("color") or DEFAULT_ANNOTATION_COLOR)
        ann["font_family"] = str(payload.get("font_family") or "")
        ann["font_size"] = int(payload.get("font_size", DEFAULT_TEXT_FONT_SIZE) or DEFAULT_TEXT_FONT_SIZE)
        ann["font_bold"] = bool(payload.get("font_bold", False))
        ann["font_italic"] = bool(payload.get("font_italic", False))
        self._remember_text_annotation_style(payload)
        self._replace_annotation(
            index,
            ann,
            status_message=tr("Updated text label style."),
            log_message=f"Edited text label: {self._text_annotation_label(index, ann)}",
        )

    def move_text_label(self):
        index = self._choose_text_annotation_index(
            title=tr("Move Text Label"),
            prompt=tr("Choose label:"),
        )
        if index is None:
            return

        self._reset_annotation_mode()
        self._annotation_mode = "move_text"
        self._annotation_target_index = int(index)
        if self._hardware_mode_enabled():
            self._show_accel_canvas()
            self.accel_canvas.begin_annotation_capture("text")
        else:
            self._show_plot_canvas()
            try:
                self.canvas.mpl_disconnect(self._cid_press)
                self.canvas.mpl_disconnect(self._cid_motion)
                self.canvas.mpl_disconnect(self._cid_release)
            except Exception:
                pass
            self._annotation_mpl_cid = self.canvas.mpl_connect("button_press_event", self._on_annotation_mpl_click)
        self.statusBar().showMessage(tr("Click the new location for the selected text label."), 5000)

    def toggle_annotations_visibility(self):
        self._annotations_visible = not bool(self._annotations_visible)
        self._annotations = toggle_all_visibility(self._annotations, self._annotations_visible)
        self._render_annotations()
        self._mark_project_dirty()
        self.statusBar().showMessage(
            tr("Annotations shown.") if self._annotations_visible else tr("Annotations hidden."), 2500
        )

    def delete_last_annotation(self):
        if not self._annotations:
            self.statusBar().showMessage(tr("No annotations to delete."), 2500)
            return
        self._annotations.pop()
        self._render_annotations()
        self._mark_project_dirty()
        self.statusBar().showMessage(tr("Deleted last annotation."), 2500)

    def clear_annotations(self):
        self._annotations = []
        self._render_annotations()
        self._mark_project_dirty()
        self.statusBar().showMessage(tr("Cleared annotations."), 2500)

    def _preset_settings_payload(self) -> dict:
        return {
            "lower_slider": self._legacy_noise_threshold_value(self.noise_clip_low),
            "upper_slider": self._legacy_noise_threshold_value(self.noise_clip_high),
            "noise_clip_low": float(self.noise_clip_low),
            "noise_clip_high": float(self.noise_clip_high),
            "noise_clip_scale": str(self.noise_clip_scale),
            "background_method": str(
                self._background_applied_method
                if self._background_applied_method is not None
                else self.background_method
            ),
            "background_subtracted": self._background_applied_method is not None,
            "use_db": bool(self.use_db),
            "use_utc": bool(self.use_utc),
            "cmap": str(self.current_cmap_name or "Custom"),
            "graph": {
                "remove_titles": bool(getattr(self, "remove_titles", False)),
                "title_bold": bool(getattr(self, "title_bold", False)),
                "title_italic": bool(getattr(self, "title_italic", False)),
                "axis_bold": bool(getattr(self, "axis_bold", False)),
                "axis_italic": bool(getattr(self, "axis_italic", False)),
                "ticks_bold": bool(getattr(self, "ticks_bold", False)),
                "ticks_italic": bool(getattr(self, "ticks_italic", False)),
                "title_override": str(getattr(self, "graph_title_override", "")),
                "font_family": str(getattr(self, "graph_font_family", "")),
                "tick_font_px": int(getattr(self, "tick_font_px", 11)),
                "axis_label_font_px": int(getattr(self, "axis_label_font_px", 12)),
                "title_font_px": int(getattr(self, "title_font_px", 14)),
            },
            "rfi": dict(self._rfi_config or {}),
            "annotation_style_defaults": dict(self._annotation_style_defaults or {}),
        }

    def _load_global_presets(self) -> list[dict]:
        raw = self._ui_settings.value("processing/presets_json", "", type=str)
        return parse_presets_json(raw)

    def _save_global_presets(self, presets: list[dict]):
        self._ui_settings.setValue("processing/presets_json", dump_presets_json(presets))

    def _preset_name_key(self, name) -> str:
        return " ".join(str(name or "").split()).casefold()

    def _default_preset_name(self) -> str:
        return " ".join(
            str(self._ui_settings.value(self.DEFAULT_PRESET_SETTINGS_KEY, "", type=str) or "").split()
        ).strip()

    def _set_default_preset_name(self, name: str | None):
        normalized = " ".join(str(name or "").split()).strip()
        if normalized:
            self._ui_settings.setValue(self.DEFAULT_PRESET_SETTINGS_KEY, normalized)
        else:
            self._ui_settings.remove(self.DEFAULT_PRESET_SETTINGS_KEY)

    def _find_preset_by_name(self, name: str, presets: list[dict] | None = None) -> dict | None:
        key = self._preset_name_key(name)
        if not key:
            return None
        for preset in presets if presets is not None else self._load_global_presets():
            try:
                if self._preset_name_key(preset.get("name", "")) == key:
                    return preset
            except Exception:
                continue
        return None

    def _default_preset_payload(self) -> dict | None:
        default_name = self._default_preset_name()
        if not default_name:
            return None
        preset = self._find_preset_by_name(default_name)
        if preset is None:
            self._set_default_preset_name(None)
        return preset

    def _apply_default_preset_for_loaded_data(self) -> bool:
        preset = self._default_preset_payload()
        if preset is None:
            return False
        return self._apply_preset_payload(
            preset,
            replot=False,
            mark_dirty=False,
            log_operation=False,
            block_live_updates=True,
        )

    def save_current_preset(self):
        name, ok = QInputDialog.getText(self, tr("Save Preset"), tr("Preset name:"))
        if not ok or not str(name).strip():
            return
        preset = build_preset(str(name).strip(), self._preset_settings_payload())
        presets = self._load_global_presets()
        merged, replaced = upsert_preset(presets, preset)
        self._save_global_presets(merged)
        self._active_preset_snapshot = preset
        self._mark_project_dirty()
        text = tr("Updated preset '{name}'.") if replaced else tr("Saved preset '{name}'.")
        self.statusBar().showMessage(text.format(name=preset["name"]), 3000)

    def _apply_preset_payload(
        self,
        preset: dict,
        *,
        replot: bool = True,
        mark_dirty: bool = True,
        log_operation: bool = True,
        block_live_updates: bool = False,
    ) -> bool:
        try:
            version = int((preset or {}).get("version", PRESET_SCHEMA_VERSION))
        except Exception:
            version = PRESET_SCHEMA_VERSION
        if version != PRESET_SCHEMA_VERSION:
            QMessageBox.warning(
                self,
                tr("Preset Version Unsupported"),
                tr("Preset version {version} is not supported by this build.").format(version=version),
            )
            return False

        settings = dict((preset or {}).get("settings") or {})
        self._active_preset_snapshot = dict(preset)
        background_changed = self._apply_preset_background(settings, push_undo=replot)
        low, high, scale = self._noise_thresholds_from_mapping(
            settings,
            default_low=self.noise_clip_low,
            default_high=self.noise_clip_high,
            default_scale=self.noise_clip_scale,
        )
        self._set_noise_clip_state(low, high, scale=scale, sync_widgets=True)

        self._set_units_mode_state(bool(settings.get("use_db", False)))
        self._set_time_axis_state(bool(settings.get("use_utc", False)))

        cmap = self._usable_cmap_name(settings.get("cmap"))
        self.current_cmap_name = cmap
        blocked = self.cmap_combo.blockSignals(True) if block_live_updates else None
        try:
            self.cmap_combo.setCurrentText(cmap)
        finally:
            if block_live_updates:
                self.cmap_combo.blockSignals(blocked)

        self._rfi_config = dict(settings.get("rfi") or self._rfi_config)
        self._annotation_style_defaults = self._merge_annotation_style_defaults(
            settings.get("annotation_style_defaults") or self._annotation_style_defaults
        )

        graph = dict(settings.get("graph") or {})
        graph_widgets = (
            self.remove_titles_chk,
            self.title_bold_chk,
            self.title_italic_chk,
            self.axis_bold_chk,
            self.axis_italic_chk,
            self.ticks_bold_chk,
            self.ticks_italic_chk,
            self.title_edit,
            self.font_combo,
            self.tick_font_spin,
            self.axis_font_spin,
            self.title_font_spin,
        )
        graph_blocks = []
        if block_live_updates:
            for widget in graph_widgets:
                graph_blocks.append((widget, widget.blockSignals(True)))
        try:
            self.remove_titles_chk.setChecked(bool(graph.get("remove_titles", self.remove_titles_chk.isChecked())))
            self.title_bold_chk.setChecked(bool(graph.get("title_bold", self.title_bold_chk.isChecked())))
            self.title_italic_chk.setChecked(bool(graph.get("title_italic", self.title_italic_chk.isChecked())))
            self.axis_bold_chk.setChecked(bool(graph.get("axis_bold", self.axis_bold_chk.isChecked())))
            self.axis_italic_chk.setChecked(bool(graph.get("axis_italic", self.axis_italic_chk.isChecked())))
            self.ticks_bold_chk.setChecked(bool(graph.get("ticks_bold", self.ticks_bold_chk.isChecked())))
            self.ticks_italic_chk.setChecked(bool(graph.get("ticks_italic", self.ticks_italic_chk.isChecked())))
            self.title_edit.setText(str(graph.get("title_override", self.title_edit.text())))
            restored_font = normalize_font_family(str(graph.get("font_family", "")))
            self.font_combo.setCurrentText(restored_font if restored_font else "Default")
            self.tick_font_spin.setValue(int(graph.get("tick_font_px", self.tick_font_spin.value())))
            self.axis_font_spin.setValue(int(graph.get("axis_label_font_px", self.axis_font_spin.value())))
            self.title_font_spin.setValue(int(graph.get("title_font_px", self.title_font_spin.value())))
        finally:
            for widget, was_blocked in graph_blocks:
                widget.blockSignals(was_blocked)

        if self.raw_data is not None:
            self._fit_noise_clip_bounds_to_data(self._current_product_data())
        if replot and self.raw_data is not None:
            self.plot_data(self._current_product_data(), title=self.current_plot_type, keep_view=True)
        if background_changed:
            self._sync_toolbar_enabled_states()

        if mark_dirty:
            self._mark_project_dirty()
        if log_operation:
            self._log_operation(f"Applied preset: {preset.get('name', 'Unnamed')}")
        return True

    def _apply_preset_background(self, settings: dict, *, push_undo: bool) -> bool:
        """Bring the processed data in line with a preset's background setting.

        Returns whether the data changed. Presets saved before the Background
        Subtraction section existed record only thresholds, and back then any
        non-zero threshold meant a background-subtracted view — so those still
        open subtracted, with the method selected in the sidebar.
        """
        method = self._normalize_sidebar_background_method(
            settings.get("background_method", self.background_method)
        )
        self._set_background_method_state(method)
        if "background_subtracted" in settings:
            wanted = bool(settings.get("background_subtracted"))
        else:
            wanted = any(
                abs(float(settings.get(key, 0.0) or 0.0)) > 1e-9
                for key in ("noise_clip_low", "noise_clip_high")
            )
        if self.raw_data is None:
            return False

        applied = self._background_applied_method
        if wanted and applied == method and self.noise_reduced_data is not None:
            return False
        if not wanted and (applied is None or self.noise_reduced_data is None):
            return False

        if wanted:
            data = self._background_subtracted_from_raw(method)
            if data is None:
                return False
            if push_undo:
                self._push_undo_state()
            self._set_background_product(method, data)
        else:
            if push_undo:
                self._push_undo_state()
            self.noise_reduced_data = None
            self.noise_reduced_original = None
            self.noise_reduced_original_plot_type = "Background Subtracted"
            self.noise_vmin = None
            self.noise_vmax = None
            self._background_applied_method = None
            self.current_plot_type = "Raw"
        self.lasso_mask = None
        self._rfi_preview_data = None
        self._rfi_preview_masked = []
        if isinstance(self._rfi_config, dict):
            self._rfi_config["applied"] = False
        return True

    def apply_saved_preset(self):
        presets = self._load_global_presets()
        if not presets:
            QMessageBox.information(self, tr("Apply Preset"), tr("No presets have been saved yet."))
            return
        names = [p["name"] for p in presets]
        choice, ok = QInputDialog.getItem(self, tr("Apply Preset"), tr("Choose preset:"), names, 0, False)
        if not ok or not choice:
            return
        selected = next((p for p in presets if p["name"] == choice), None)
        if not selected:
            return
        self._apply_preset_payload(selected)

    def set_default_preset(self):
        presets = self._load_global_presets()
        if not presets:
            QMessageBox.information(self, tr("Set Default Preset"), tr("No presets have been saved yet."))
            return
        names = [p["name"] for p in presets]
        current_name = self._default_preset_name()
        current_index = next(
            (i for i, name in enumerate(names) if self._preset_name_key(name) == self._preset_name_key(current_name)),
            0,
        )
        choice, ok = QInputDialog.getItem(
            self,
            tr("Set Default Preset"),
            tr("Apply on FITS load:"),
            names,
            current_index,
            False,
        )
        if not ok or not choice:
            return
        self._set_default_preset_name(str(choice))
        self.statusBar().showMessage(tr("Default FITS-load preset set to '{choice}'.").format(choice=choice), 3000)

    def clear_default_preset(self):
        old_name = self._default_preset_name()
        self._set_default_preset_name(None)
        if old_name:
            self.statusBar().showMessage(tr("Default FITS-load preset cleared."), 2500)
        else:
            QMessageBox.information(self, tr("Clear Default Preset"), tr("No default preset is set."))

    def delete_saved_preset(self):
        presets = self._load_global_presets()
        if not presets:
            QMessageBox.information(self, tr("Delete Preset"), tr("No presets are available."))
            return
        names = [p["name"] for p in presets]
        choice, ok = QInputDialog.getItem(self, tr("Delete Preset"), tr("Choose preset:"), names, 0, False)
        if not ok or not choice:
            return
        updated, removed = delete_preset(presets, str(choice))
        if removed:
            self._save_global_presets(updated)
            if self._preset_name_key(self._default_preset_name()) == self._preset_name_key(choice):
                self._set_default_preset_name(None)
            self.statusBar().showMessage(tr("Deleted preset '{choice}'.").format(choice=choice), 2500)

    def _extract_observation_date(self) -> date | None:
        hdr = getattr(self, "_fits_header0", None)
        for key in ("DATE-OBS", "DATEOBS"):
            try:
                raw = str(hdr.get(key, "")).strip()
            except Exception:
                raw = ""
            if raw:
                try:
                    return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
                except Exception:
                    try:
                        return datetime.strptime(raw[:10], "%Y-%m-%d").date()
                    except Exception:
                        pass

        # Fallback: parse YYYYMMDD from filename
        m = re.search(r"(\d{8})", str(getattr(self, "filename", "")))
        if m:
            try:
                return datetime.strptime(m.group(1), "%Y%m%d").date()
            except Exception:
                pass
        return None

    def _current_time_window_utc(self) -> tuple[datetime, datetime] | None:
        if self.time is None:
            return None
        if self.ut_start_sec is None:
            return None
        obs_date = self._extract_observation_date()
        if obs_date is None:
            return None

        view = self._capture_view() or {}
        xlim = view.get("xlim")
        if not xlim:
            return None
        x0 = float(min(xlim[0], xlim[1]))
        x1 = float(max(xlim[0], xlim[1]))
        if x1 <= x0:
            return None

        base = datetime(
            obs_date.year,
            obs_date.month,
            obs_date.day,
            tzinfo=timezone.utc,
        )
        start_dt = base + timedelta(seconds=float(self.ut_start_sec) + x0)
        end_dt = base + timedelta(seconds=float(self.ut_start_sec) + x1)
        return start_dt, end_dt

    def _goes_overlay_channel_actions(self) -> dict[str, QAction]:
        return {
            "xrsa": getattr(self, "goes_overlay_long_action", None),
            "xrsb": getattr(self, "goes_overlay_short_action", None),
        }

    def _selected_goes_overlay_channels(self) -> tuple[str, ...]:
        selected: list[str] = []
        for key in GOES_OVERLAY_CHANNEL_ORDER:
            action = self._goes_overlay_channel_actions().get(key)
            if action is not None and action.isChecked():
                selected.append(key)
        return tuple(selected)

    def _set_goes_overlay_checked(self, checked) -> None:
        if isinstance(checked, bool):
            selected = set(GOES_OVERLAY_CHANNEL_ORDER if checked else ())
        else:
            selected = {str(key).strip().lower() for key in list(checked or [])}
        for key, action in self._goes_overlay_channel_actions().items():
            if action is None:
                continue
            blocked = action.blockSignals(True)
            action.setChecked(key in selected)
            action.blockSignals(blocked)

    def _goes_payload_field(self, payload, name: str, default=None):
        if payload is None:
            return default
        if isinstance(payload, dict):
            return payload.get(name, default)
        return getattr(payload, name, default)

    def _goes_overlay_visible_series(self, payload, selected_channels=None) -> list[tuple[str, object]]:
        if payload is None:
            return []
        try:
            series_map = self._goes_payload_field(payload, "series", {}) or {}
        except Exception:
            series_map = {}
        if not series_map:
            return []
        selected = tuple(selected_channels or self._selected_goes_overlay_channels())
        if not selected:
            return []
        out: list[tuple[str, object]] = []
        for key in GOES_OVERLAY_CHANNEL_ORDER:
            if key in selected and key in series_map:
                out.append((key, series_map[key]))
        for key, series in series_map.items():
            if key in selected and key not in {item[0] for item in out}:
                out.append((key, series))
        return out

    def _goes_overlay_status_series(self, payload=None, selected_channels=None) -> tuple[str | None, object | None]:
        payload = self._goes_overlay_payload if payload is None else payload
        if not self._goes_overlay_enabled or payload is None:
            return None, None

        visible_series = self._goes_overlay_visible_series(payload, selected_channels=selected_channels)
        if not visible_series:
            return None, None

        series_map = {key: series for key, series in visible_series}
        for key in ("xrsb", "xrsa"):
            if key in series_map:
                return key, series_map[key]
        return visible_series[0]

    def _coerce_goes_overlay_datetime(self, value) -> datetime | None:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)

        text = str(value or "").strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except Exception:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _goes_overlay_peak_status_text(self) -> str:
        key, series = self._goes_overlay_status_series()
        if key is None or series is None:
            return ""

        try:
            xs = np.asarray(self._goes_payload_field(series, "x_seconds", []), dtype=float)
            flux = np.asarray(self._goes_payload_field(series, "flux_wm2", []), dtype=float)
        except Exception:
            return ""
        if xs.size == 0 or flux.size == 0 or xs.size != flux.size:
            return ""

        mask = np.isfinite(xs) & np.isfinite(flux) & (flux > 0.0)
        if not np.any(mask):
            return ""

        xs = np.asarray(xs[mask], dtype=float)
        flux = np.asarray(flux[mask], dtype=float)
        peak_idx = int(np.nanargmax(flux))
        peak_seconds = float(xs[peak_idx])
        display_label = str(
            self._goes_payload_field(series, "display_label", GOES_OVERLAY_CHANNEL_LABELS.get(key, key.upper()))
        )

        base_utc = self._coerce_goes_overlay_datetime(self._goes_payload_field(self._goes_overlay_payload, "base_utc", None))
        if base_utc is None:
            return tr("{display_label} peak = {peak_seconds:.2f} s").format(display_label=display_label, peak_seconds=peak_seconds)

        peak_time_utc = base_utc + timedelta(seconds=peak_seconds)
        return tr("{display_label} peak = {peak_time_utc:%H:%M:%S} UT ({peak_seconds:.2f} s)").format(display_label=display_label, peak_time_utc=peak_time_utc, peak_seconds=peak_seconds)

    def _append_goes_peak_status(self, message: str) -> str:
        peak_text = self._goes_overlay_peak_status_text()
        if not peak_text:
            return message
        return message + "   |   " + peak_text

    def _goes_overlay_used_satellites(self, payload) -> tuple[int, ...]:
        values = self._goes_payload_field(payload, "satellite_numbers", ()) or ()
        out: list[int] = []
        for item in values:
            try:
                sat = int(item)
            except Exception:
                continue
            if sat not in out:
                out.append(sat)
        if out:
            return tuple(out)
        try:
            sat = int(self._goes_payload_field(payload, "satellite_number", 0) or 0)
        except Exception:
            sat = 0
        return (sat,) if sat > 0 else ()

    def _goes_overlay_missing_selected_channels(self, payload, selected_channels=None) -> list[str]:
        selected = tuple(selected_channels or self._selected_goes_overlay_channels())
        series_map = self._goes_payload_field(payload, "series", {}) or {}
        return [GOES_OVERLAY_CHANNEL_LABELS.get(key, key.upper()) for key in selected if key not in series_map]

    def _remove_goes_overlay_mpl_axis(self) -> None:
        ax = getattr(self, "_goes_overlay_mpl_ax", None)
        if ax is None:
            return
        try:
            ax.remove()
        except Exception:
            pass
        self._goes_overlay_mpl_ax = None

    def _make_goes_overlay_axis_passive(self, ax) -> None:
        if ax is None:
            return
        try:
            ax.set_navigate(False)
        except Exception:
            pass
        patch = getattr(ax, "patch", None)
        if patch is None:
            return
        try:
            patch.set_visible(False)
        except Exception:
            pass
        try:
            patch.contains = lambda *args, **kwargs: (False, {})
        except Exception:
            pass
        try:
            patch.contains_point = lambda *args, **kwargs: False
        except Exception:
            pass

    def _event_data_in_main_axes(self, event) -> tuple[float, float] | None:
        ax = getattr(getattr(self, "canvas", None), "ax", None)
        if ax is None or event is None:
            return None
        try:
            x = float(getattr(event, "x"))
            y = float(getattr(event, "y"))
        except Exception:
            return None
        try:
            if not ax.bbox.contains(x, y):
                return None
        except Exception:
            pass
        try:
            xdata, ydata = ax.transData.inverted().transform((x, y))
        except Exception:
            return None
        if not np.isfinite([xdata, ydata]).all():
            return None
        return float(xdata), float(ydata)

    def _clear_goes_overlay_render(self) -> None:
        self._remove_goes_overlay_mpl_axis()
        try:
            self.accel_canvas.clear_goes_overlay()
        except Exception:
            pass

    def _clear_goes_overlay_payload(self) -> None:
        self._goes_overlay_payload = None
        self._goes_overlay_payload_key = None

    def _goes_overlay_request_context(self) -> dict | None:
        if self.time is None or self.ut_start_sec is None:
            return None
        obs_date = self._extract_observation_date()
        if obs_date is None:
            return None

        arr = np.asarray(self.time, dtype=float)
        finite = arr[np.isfinite(arr)]
        if finite.size == 0:
            return None

        time_min = float(np.nanmin(finite))
        time_max = float(np.nanmax(finite))
        if time_max <= time_min:
            return None

        base_utc = datetime(
            obs_date.year,
            obs_date.month,
            obs_date.day,
            tzinfo=timezone.utc,
        ) + timedelta(seconds=float(self.ut_start_sec))
        start_utc = base_utc + timedelta(seconds=time_min)
        end_utc = base_utc + timedelta(seconds=time_max)
        satellite_numbers = preferred_goes_satellite_numbers_for_time(obs_date)
        request_key = "|".join(
            (
                "sats=" + ",".join(str(x) for x in satellite_numbers),
                base_utc.isoformat(timespec="seconds"),
                start_utc.isoformat(timespec="seconds"),
                end_utc.isoformat(timespec="seconds"),
            )
        )
        return {
            "request_key": request_key,
            "satellite_numbers": satellite_numbers,
            "base_utc": base_utc,
            "start_utc": start_utc,
            "end_utc": end_utc,
        }

    def _goes_overlay_fg_color(self) -> str:
        try:
            app = QApplication.instance()
            if app is not None:
                return app.palette().color(QPalette.WindowText).name()
        except Exception:
            pass
        return "#101010"

    def _apply_goes_overlay_axis_style(self, ax) -> None:
        if ax is None:
            return
        fg = self._goes_overlay_fg_color()
        fontfam = normalize_font_family(self.graph_font_family) or None
        weight = "bold" if self.axis_bold else "normal"
        style = "italic" if self.axis_italic else "normal"
        tick_weight = "bold" if self.ticks_bold else "normal"
        tick_style = "italic" if self.ticks_italic else "normal"
        label = "GOES X-Ray Class"

        ax.patch.set_visible(False)
        ax.grid(False)
        ax.spines["right"].set_color(fg)
        ax.spines["right"].set_linewidth(1.15)
        for spine_name in ("top", "left", "bottom"):
            try:
                ax.spines[spine_name].set_visible(False)
            except Exception:
                pass
        ax.tick_params(axis="y", which="major", colors=fg, labelsize=self.tick_font_px, length=8, width=1.25, direction="out")
        ax.tick_params(axis="y", which="minor", colors=fg, length=5, width=1.0, direction="out")
        for lbl in ax.get_yticklabels():
            lbl.set_fontsize(self.tick_font_px)
            lbl.set_fontweight(tick_weight)
            lbl.set_fontstyle(tick_style)
            if fontfam:
                lbl.set_fontfamily(fontfam)
        ax.set_ylabel(
            label,
            color=fg,
            fontsize=self.axis_label_font_px,
            fontweight=weight,
            fontstyle=style,
            fontfamily=fontfam,
        )

    def _render_goes_overlay(self) -> None:
        self._clear_goes_overlay_render()

        selected_channels = self._selected_goes_overlay_channels()
        payload = self._goes_overlay_payload if (self._goes_overlay_enabled and selected_channels) else None
        if payload is None:
            try:
                self.canvas.draw_idle()
            except Exception:
                pass
            return

        visible_series = self._goes_overlay_visible_series(payload, selected_channels=selected_channels)
        if not visible_series:
            try:
                self.accel_canvas.clear_goes_overlay()
            except Exception:
                pass
            try:
                self.canvas.draw_idle()
            except Exception:
                pass
            return

        flux_arrays: list[np.ndarray] = []
        plot_series: list[tuple[str, np.ndarray, np.ndarray]] = []
        for key, series in visible_series:
            try:
                xs = np.asarray(self._goes_payload_field(series, "x_seconds", []), dtype=float)
                flux = np.asarray(self._goes_payload_field(series, "flux_wm2", []), dtype=float)
            except Exception:
                continue
            mask = np.isfinite(xs) & np.isfinite(flux) & (flux > 0.0)
            if not np.any(mask):
                continue
            xs = np.asarray(xs[mask], dtype=float)
            flux = np.asarray(flux[mask], dtype=float)
            if xs.size == 0 or flux.size == 0:
                continue
            flux_arrays.append(flux)
            plot_series.append((key, xs, flux))
        if not plot_series or not flux_arrays:
            return

        limits = goes_flux_axis_limits(np.concatenate(flux_arrays))
        if limits is None:
            return
        class_ticks = goes_class_ticks_for_limits(limits[0], limits[1])

        try:
            overlay_ax = self.canvas.ax.twinx()
            overlay_ax.set_zorder(self.canvas.ax.get_zorder() + 0.2)
            self._make_goes_overlay_axis_passive(overlay_ax)
            overlay_ax.set_yscale("log")
            overlay_ax.set_ylim(limits)
            overlay_ax.set_xlim(self.canvas.ax.get_xlim())
            overlay_ax.yaxis.set_major_locator(LogLocator(base=10.0, subs=(1.0,), numticks=12))
            overlay_ax.yaxis.set_minor_locator(LogLocator(base=10.0, subs=np.arange(2.0, 10.0), numticks=120))
            overlay_ax.yaxis.set_minor_formatter(NullFormatter())
            for idx, (key, xs, flux) in enumerate(plot_series, start=1):
                overlay_ax.plot(
                    xs,
                    flux,
                    color=GOES_OVERLAY_CHANNEL_COLORS.get(key, "#ffffff"),
                    linewidth=GOES_OVERLAY_LINE_WIDTH + (0.2 if key == "xrsb" else 0.0),
                    alpha=0.98,
                    solid_capstyle="round",
                    zorder=6 + idx,
                )
            overlay_ax.set_yticks([value for value, _label in class_ticks])
            overlay_ax.set_yticklabels([label for _value, label in class_ticks])
            self._apply_goes_overlay_axis_style(overlay_ax)
            self._goes_overlay_mpl_ax = overlay_ax
        except Exception:
            self._goes_overlay_mpl_ax = None

        try:
            self.accel_canvas.set_goes_overlay(payload, visible_channels=selected_channels)
        except Exception:
            pass

        try:
            self.canvas.draw_idle()
        except Exception:
            pass

    def _start_goes_overlay_request(self, ctx: dict) -> None:
        if self._goes_overlay_thread is not None or not ctx:
            return

        request_key = str(ctx["request_key"])
        self._goes_overlay_inflight_key = request_key
        self.statusBar().showMessage(tr("Loading GOES overlay..."), 0)

        self._goes_overlay_thread = QThread(self)
        self._goes_overlay_worker = GoesOverlayLoadWorker(
            request_key,
            start_utc=ctx["start_utc"],
            end_utc=ctx["end_utc"],
            base_utc=ctx["base_utc"],
            satellite_numbers=tuple(ctx["satellite_numbers"]),
        )
        self._goes_overlay_worker.moveToThread(self._goes_overlay_thread)

        self._goes_overlay_thread.started.connect(self._goes_overlay_worker.run)
        self._goes_overlay_worker.progress.connect(self._on_goes_overlay_progress)
        self._goes_overlay_worker.finished.connect(self._on_goes_overlay_finished)
        self._goes_overlay_worker.failed.connect(self._on_goes_overlay_failed)
        self._goes_overlay_worker.cancelled.connect(self._on_goes_overlay_cancelled)

        self._goes_overlay_worker.finished.connect(self._goes_overlay_thread.quit)
        self._goes_overlay_worker.failed.connect(self._goes_overlay_thread.quit)
        self._goes_overlay_worker.cancelled.connect(self._goes_overlay_thread.quit)
        self._goes_overlay_thread.finished.connect(self._on_goes_overlay_thread_finished)
        self._goes_overlay_thread.finished.connect(self._goes_overlay_worker.deleteLater)
        self._goes_overlay_thread.finished.connect(self._goes_overlay_thread.deleteLater)
        self._goes_overlay_thread.start()

    def _ensure_goes_overlay_for_current_data(self, *, force: bool = False) -> bool:
        selected_channels = self._selected_goes_overlay_channels()
        if not selected_channels:
            self._goes_overlay_enabled = False
            self._goes_overlay_active_request = None
            self._render_goes_overlay()
            return False

        ctx = self._goes_overlay_request_context()
        if ctx is None:
            self._goes_overlay_enabled = False
            self._goes_overlay_active_request = None
            self._set_goes_overlay_checked(False)
            self.statusBar().showMessage(tr("GOES overlay is unavailable until a FITS file with UTC context is loaded."), 4500)
            self._render_goes_overlay()
            return False

        self._goes_overlay_enabled = True
        self._goes_overlay_active_request = dict(ctx)

        if (
            not force
            and self._goes_overlay_payload is not None
            and self._goes_overlay_payload_key == str(ctx["request_key"])
        ):
            self._render_goes_overlay()
            missing = self._goes_overlay_missing_selected_channels(self._goes_overlay_payload, selected_channels)
            message = tr("GOES overlay ready.")
            if missing:
                message = tr("GOES overlay ready; missing {channels}.").format(channels=", ".join(missing))
            self.statusBar().showMessage(message, 3000)
            return True

        if self._goes_overlay_thread is not None:
            self.statusBar().showMessage(tr("Loading GOES overlay..."), 0)
            return True

        self._start_goes_overlay_request(ctx)
        return True

    def _on_goes_overlay_toggled(self, checked: bool) -> None:
        selected_channels = self._selected_goes_overlay_channels()
        self._goes_overlay_enabled = bool(selected_channels)
        if not selected_channels:
            self._goes_overlay_active_request = None
            self._render_goes_overlay()
            self.statusBar().showMessage(tr("GOES overlay hidden."), 2500)
            return
        self._ensure_goes_overlay_for_current_data(force=False)

    def _on_goes_overlay_progress(self, value, text) -> None:
        message = backend_text(str(text or "").strip()) or tr("Loading GOES overlay...")
        self.statusBar().showMessage(message, 0)

    def _on_goes_overlay_finished(self, request_key: str, payload: GoesOverlayPayload) -> None:
        request_key = str(request_key or "").strip()
        current = dict(self._goes_overlay_active_request or {})
        if not self._goes_overlay_enabled or not current:
            return
        current_key = str(current.get("request_key") or "")
        if current_key != request_key:
            return
        self._goes_overlay_payload = payload
        self._goes_overlay_payload_key = request_key
        self._render_goes_overlay()
        used_satellites = self._goes_overlay_used_satellites(payload)
        source_text = ", ".join(f"GOES-{sat}" for sat in used_satellites) or f"GOES-{int(payload.satellite_number)}"
        missing = self._goes_overlay_missing_selected_channels(payload)
        detail = tr("GOES overlay loaded from {source_text}.").format(source_text=source_text)
        if missing:
            detail = tr("GOES overlay loaded from {source_text}; missing {channels}.").format(
                source_text=source_text, channels=", ".join(missing)
            )
        self.statusBar().showMessage(detail, 4000)

    def _on_goes_overlay_failed(self, request_key: str, message: str) -> None:
        request_key = str(request_key or "").strip()
        current = dict(self._goes_overlay_active_request or {})
        current_key = str(current.get("request_key") or "")
        if current_key and current_key != request_key:
            return
        self._goes_overlay_enabled = False
        self._goes_overlay_active_request = None
        self._clear_goes_overlay_payload()
        self._set_goes_overlay_checked(False)
        self._render_goes_overlay()
        lines = [line.strip() for line in str(message or tr("Could not load GOES XRS data.")).splitlines() if str(line).strip()]
        detail = lines[0] if lines else tr("Could not load GOES XRS data.")
        if detail.startswith("No usable GOES/XRS overlay channels could be loaded") and "Details:" in lines:
            idx = lines.index("Details:")
            for candidate in lines[idx + 1:]:
                if candidate and not candidate.startswith("...and"):
                    detail = candidate
                    break
        self.statusBar().showMessage(tr("GOES overlay failed: {detail}").format(detail=detail), 6000)

    def _on_goes_overlay_cancelled(self, _request_key: str) -> None:
        if self._goes_overlay_enabled:
            self.statusBar().showMessage(tr("GOES overlay request cancelled."), 2500)

    def _on_goes_overlay_thread_finished(self) -> None:
        self._goes_overlay_worker = None
        self._goes_overlay_thread = None
        finished_key = str(self._goes_overlay_inflight_key or "")
        self._goes_overlay_inflight_key = None

        current = dict(self._goes_overlay_active_request or {})
        current_key = str(current.get("request_key") or "")
        if self._goes_overlay_enabled and current_key and current_key != finished_key:
            self._start_goes_overlay_request(current)

    def _cancel_goes_overlay_request(self) -> None:
        try:
            if self._goes_overlay_worker is not None:
                self._goes_overlay_worker.request_cancel()
        except Exception:
            pass
        try:
            if self._goes_overlay_thread is not None:
                self._goes_overlay_thread.quit()
                self._goes_overlay_thread.wait(800)
        except Exception:
            pass

    def _sync_window_to_goes(self, start_dt: datetime, end_dt: datetime, *, auto_plot: bool = True) -> bool:
        if self._goes_window is None:
            return False
        if not hasattr(self._goes_window, "set_time_window"):
            return False
        try:
            return bool(self._goes_window.set_time_window(start_dt, end_dt, auto_plot=auto_plot))
        except Exception:
            return False

    def _sync_window_to_cme(self, target_dt: datetime, *, auto_search: bool = True) -> bool:
        if self._cme_viewer is None:
            return False
        if not hasattr(self._cme_viewer, "set_target_datetime"):
            return False
        try:
            self._cme_viewer.set_target_datetime(
                target_dt,
                auto_search=auto_search,
                auto_select_nearest=True,
            )
            return True
        except Exception:
            return False

    def _sync_window_to_sunpy(self, start_dt: datetime, end_dt: datetime, *, auto_query: bool = False) -> bool:
        if self._sunpy_window is None:
            return False
        if not hasattr(self._sunpy_window, "set_time_window"):
            return False
        try:
            return bool(self._sunpy_window.set_time_window(start_dt, end_dt, auto_query=auto_query))
        except Exception:
            return False

    def _sync_window_to_dst(self, start_dt: datetime, end_dt: datetime, *, auto_plot: bool = True) -> bool:
        if self._dst_window is None:
            return False
        if not hasattr(self._dst_window, "set_time_window"):
            return False
        try:
            return bool(self._dst_window.set_time_window(start_dt, end_dt, auto_plot=auto_plot))
        except Exception:
            return False

    def _sync_window_to_sep(self, start_dt: datetime, end_dt: datetime, *, auto_plot: bool = True) -> bool:
        if self._sep_window is None:
            return False
        if not hasattr(self._sep_window, "set_time_window"):
            return False
        try:
            return bool(self._sep_window.set_time_window(start_dt, end_dt, auto_plot=auto_plot))
        except Exception:
            return False

    def _sync_window_to_kp(self, start_dt: datetime, end_dt: datetime, *, auto_plot: bool = True) -> bool:
        if self._kp_window is None:
            return False
        if not hasattr(self._kp_window, "set_time_window"):
            return False
        try:
            return bool(self._kp_window.set_time_window(start_dt, end_dt, auto_plot=auto_plot))
        except Exception:
            return False

    def _sync_window_to_swaves(self, start_dt: datetime, end_dt: datetime) -> bool:
        """Push the current CALLISTO window (plus padding) into the SWAVES dialog."""
        dialog = getattr(self, "_swaves_dialog", None)
        if dialog is None:
            return False
        try:
            dialog.windowTitle()
        except RuntimeError:
            self._swaves_dialog = None
            return False
        if not hasattr(dialog, "set_callisto_context"):
            return False
        try:
            dialog.set_callisto_context((start_dt, end_dt), self._swaves_base_utc())
            dialog.use_callisto_window()
            return True
        except Exception:
            return False

    def sync_current_time_window_to_solar_events(self):
        window = self._current_time_window_utc()
        if not window:
            self.statusBar().showMessage(tr("Time sync skipped: current UTC context is unavailable."), 4000)
            return
        start_dt, end_dt = window
        mid_dt = start_dt + (end_dt - start_dt) / 2

        goes_ok = self._sync_window_to_goes(start_dt, end_dt, auto_plot=True)
        cme_ok = self._sync_window_to_cme(mid_dt, auto_search=True)
        sunpy_ok = self._sync_window_to_sunpy(start_dt, end_dt, auto_query=False)
        sep_ok = self._sync_window_to_sep(start_dt, end_dt, auto_plot=True)
        dst_ok = self._sync_window_to_dst(start_dt, end_dt, auto_plot=True)
        kp_ok = self._sync_window_to_kp(start_dt, end_dt, auto_plot=True)
        swaves_ok = self._sync_window_to_swaves(start_dt, end_dt)

        self._last_time_sync_context = {
            "start_utc": start_dt.isoformat(timespec="seconds"),
            "end_utc": end_dt.isoformat(timespec="seconds"),
            "target_utc": mid_dt.isoformat(timespec="seconds"),
            "goes_synced": bool(goes_ok),
            "cme_synced": bool(cme_ok),
            "sunpy_synced": bool(sunpy_ok),
            "sep_synced": bool(sep_ok),
            "dst_synced": bool(dst_ok),
            "kp_synced": bool(kp_ok),
            "swaves_synced": bool(swaves_ok),
        }
        self._log_operation("Synced current time window to Solar Events panels.")
        if not any((goes_ok, cme_ok, sunpy_ok, sep_ok, dst_ok, kp_ok, swaves_ok)):
            self.statusBar().showMessage(tr("No open Solar Events windows to sync."), 4000)
        else:
            self.statusBar().showMessage(tr("Synced current time window to Solar Events."), 4000)

    def _build_provenance_context(self) -> dict:
        shape = None
        if self.raw_data is not None:
            try:
                shape = [int(self.raw_data.shape[0]), int(self.raw_data.shape[1])]
            except Exception:
                shape = None
        freq_range = None
        if self.freqs is not None and len(self.freqs) > 0:
            freq_range = [float(np.nanmin(self.freqs)), float(np.nanmax(self.freqs))]
        time_range = None
        if self.time is not None and len(self.time) > 0:
            time_range = [float(np.nanmin(self.time)), float(np.nanmax(self.time))]

        context = {
            "app": {
                "name": APP_NAME,
                "version": APP_VERSION,
                "platform": platform.platform(),
            },
            "data_source": {
                "filename": self.filename,
                "is_combined": bool(self._is_combined),
                "combined_mode": self._combined_mode,
                "shape": shape,
                "freq_range_mhz": freq_range,
                "time_range_s": time_range,
                "sources": list(self._combined_sources or ([self._fits_source_path] if self._fits_source_path else [])),
                "image": dict(self._image_source.details()) if self._image_source is not None else {},
            },
            "processing": {
                "plot_type": self.current_plot_type,
                "use_db": bool(self.use_db),
                "use_utc": bool(self.use_utc),
                "slider_low": self._legacy_noise_threshold_value(self.noise_clip_low),
                "slider_high": self._legacy_noise_threshold_value(self.noise_clip_high),
                "noise_clip_low": float(self.noise_clip_low),
                "noise_clip_high": float(self.noise_clip_high),
                "noise_clip_scale": str(self.noise_clip_scale),
                "background_method": self._background_applied_method,
                "cmap": self.current_cmap_name,
                "graph": self._preset_settings_payload().get("graph", {}),
                "active_preset": dict(self._active_preset_snapshot or {}),
            },
            "rfi": dict(self._rfi_config or {}),
            "annotations": normalize_annotations(self._annotations),
            "max_intensity": self._max_intensity_state,
            "time_sync": dict(self._last_time_sync_context or {}),
            "operation_log": list(self._processing_log or []),
        }
        return context

    def export_provenance_report(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Export Provenance"), tr("Load a FITS file first."))
            return
        default_stem = self._sanitize_export_stem(self._current_graph_title_for_export())
        default_name = f"{default_stem}_provenance"
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Export Provenance Report"),
            default_name,
            "Provenance JSON (*.json);;Markdown (*.md);;All Files (*)",
        )
        if not path:
            return
        stem = os.path.splitext(path)[0]
        payload = build_provenance_payload(self._build_provenance_context())
        try:
            json_path, md_path = write_provenance_files(stem, payload)
            self.statusBar().showMessage(
                tr("Provenance exported: {first}, {second}").format(first=os.path.basename(json_path), second=os.path.basename(md_path)),
                5000,
            )
            self._log_operation("Exported provenance report (JSON + Markdown).")
        except Exception as e:
            QMessageBox.critical(self, tr("Export Provenance Failed"), str(e))

    def _analysis_station_name(self) -> str:
        return station_from_name(str(getattr(self, "filename", "") or ""))

    def _analysis_date_obs(self) -> str:
        obs_date = self._extract_observation_date()
        if obs_date is None:
            return ""
        return obs_date.isoformat()

    def export_analysis_log(self):
        if self.raw_data is None:
            QMessageBox.information(self, tr("Export Analysis Log"), tr("Load a FITS file first."))
            return

        default_dir = ""
        if getattr(self, "_project_path", None):
            default_dir = os.path.dirname(self._project_path)
        elif getattr(self, "_fits_source_path", None):
            default_dir = os.path.dirname(self._fits_source_path)

        stem = self._sanitize_export_stem(self._current_graph_title_for_export())
        default_name = f"{stem}"
        if default_dir:
            default_name = os.path.join(default_dir, default_name)

        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Export Analysis Log"),
            default_name,
            "CSV (*.csv);;Text (*.txt);;All Files (*)",
        )
        if not path:
            return

        stem_path = os.path.splitext(path)[0]
        csv_path = f"{stem_path}_analysis_log.csv"
        txt_path = f"{stem_path}_analysis_log.txt"

        session = self._analysis_session_with_context(getattr(self, "_analysis_session", None))
        if session is None and isinstance(getattr(self, "_max_intensity_state", None), dict):
            session = normalize_analysis_session(
                {
                    "source": self._analysis_source_context(),
                    "max_intensity": {
                        "time_channels": self._max_intensity_state.get("time_channels"),
                        "time_seconds": self._max_intensity_state.get("time_seconds"),
                        "freqs": self._max_intensity_state.get("freqs"),
                        "fundamental": bool(self._max_intensity_state.get("fundamental", True)),
                        "harmonic": bool(self._max_intensity_state.get("harmonic", False)),
                    },
                    "analyzer": dict(self._max_intensity_state.get("analyzer") or {}),
                }
            )

        fits_sources = list(getattr(self, "_combined_sources", []) or [])
        if not fits_sources and getattr(self, "_fits_source_path", None):
            fits_sources = [self._fits_source_path]

        row = build_log_row(
            project_path=getattr(self, "_project_path", None),
            fits_primary=getattr(self, "_fits_source_path", None) or getattr(self, "filename", ""),
            fits_sources=fits_sources,
            combined_mode=getattr(self, "_combined_mode", None),
            station=self._analysis_station_name(),
            date_obs=self._analysis_date_obs(),
            session=session,
        )

        try:
            append_csv_log(csv_path, row)
            append_txt_summary(txt_path, row)
        except Exception as e:
            QMessageBox.critical(self, tr("Export Analysis Log Failed"), str(e))
            return

        analyzer = dict((session or {}).get("analyzer") or {})
        fit = dict(analyzer.get("fit_params") or {})
        if not fit:
            self.statusBar().showMessage(
                tr("Analysis log exported, but analyzer fit state was missing (blank fields written)."),
                5000,
            )
        else:
            self.statusBar().showMessage(
                tr("Analysis log exported: {first}, {second}").format(first=os.path.basename(csv_path), second=os.path.basename(txt_path)),
                5000,
            )
        self._log_operation("Exported analysis log (CSV + TXT).")

    @staticmethod
    def _qimage_to_png_bytes(image: QImage) -> bytes:
        if image is None or image.isNull():
            return b""
        payload = QByteArray()
        buffer = QBuffer(payload)
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
            return b""
        try:
            if not image.save(buffer, "PNG"):
                return b""
            return bytes(payload)
        finally:
            buffer.close()

    def _qwidget_to_png_bytes(self, widget: QWidget | None) -> bytes:
        if widget is None:
            return b""
        try:
            QApplication.processEvents()
            pixmap = widget.grab()
            if pixmap is None or pixmap.isNull():
                return b""
            return self._qimage_to_png_bytes(pixmap.toImage())
        except Exception:
            return b""

    def _project_report_source_paths(self) -> list[str]:
        sources = [str(item) for item in list(getattr(self, "_combined_sources", []) or []) if str(item or "").strip()]
        if not sources and getattr(self, "_fits_source_path", None):
            sources = [str(self._fits_source_path)]
        if not sources and getattr(self, "filename", ""):
            sources = [str(self.filename)]
        return sources

    def _project_report_source_label(self) -> str:
        names = [os.path.basename(path) for path in self._project_report_source_paths()]
        return ", ".join(name for name in names if name) or str(getattr(self, "filename", "") or "")

    def _project_report_default_stem(self) -> str:
        sources = self._project_report_source_paths()
        stems = [
            os.path.splitext(os.path.basename(path))[0]
            for path in sources
            if os.path.splitext(os.path.basename(path))[0]
        ]
        if not stems and getattr(self, "_project_path", None):
            stems = [os.path.splitext(os.path.basename(self._project_path))[0] or "project"]
        if not stems:
            stems = ["project"]

        if len(stems) == 1:
            stem = stems[0]
        elif len(stems) <= 3:
            stem = "_".join(stems)
        else:
            stem = f"{stems[0]}_to_{stems[-1]}_{len(stems)}files"
        stem = self._sanitize_export_stem(stem) or "project"
        if len(stem) > 120:
            stem = stem[:120].rstrip("._-") or "project"
        return stem

    def _project_report_figure(
        self,
        title: str,
        png: bytes | None,
        *,
        caption: str = "",
        source_filename: str | None = None,
        unavailable: str = "Not available",
    ) -> ProjectReportFigure:
        return ProjectReportFigure(
            title=title,
            source_filename=source_filename if source_filename is not None else self._project_report_source_label(),
            caption=caption,
            png_bytes=png or None,
            availability_note="" if png else unavailable,
        )

    def _png_is_blank_or_black(self, png: bytes | None) -> bool:
        if not png:
            return True
        image = QImage()
        if not image.loadFromData(png, "PNG") or image.isNull():
            return True
        try:
            rgba = self._qimage_to_rgba_array(image.convertToFormat(QImage.Format_RGBA8888))
            if rgba.size == 0:
                return True
            alpha = rgba[..., 3]
            visible = alpha > 4
            if not np.any(visible):
                return True
            rgb = rgba[..., :3][visible]
            if rgb.size == 0:
                return True
            mean = float(np.mean(rgb))
            spread = float(np.std(rgb))
            max_value = int(np.max(rgb))
            if max_value <= 12:
                return True
            if spread < 1.0 and (mean <= 12.0 or mean >= 243.0):
                return True
        except Exception:
            return True
        return False

    def _report_lasso_mask(self, shape=None) -> np.ndarray | None:
        mask = getattr(self, "lasso_mask", None)
        if mask is None:
            return None
        try:
            arr = np.asarray(mask, dtype=bool)
        except Exception:
            return None
        if shape is not None and tuple(arr.shape) != tuple(shape):
            return None
        return arr if np.any(arr) else None

    def _background_subtracted_report_data(self):
        original = getattr(self, "noise_reduced_original", None)
        if original is not None:
            return original
        return getattr(self, "noise_reduced_data", None)

    @staticmethod
    def _data_matches_lasso_isolated_state(data, mask) -> bool:
        if data is None or mask is None:
            return False
        try:
            arr = np.asarray(data)
            mask_arr = np.asarray(mask, dtype=bool)
        except Exception:
            return False
        if arr.ndim != 2 or mask_arr.shape != arr.shape or not np.any(mask_arr):
            return False

        outside = np.asarray(arr[~mask_arr], dtype=float)
        if outside.size == 0:
            return False
        finite_outside = outside[np.isfinite(outside)]
        return bool(finite_outside.size == 0 or np.allclose(finite_outside, 0.0, atol=1e-7))

    def _burst_isolated_report_data(self):
        data = getattr(self, "noise_reduced_data", None)
        original = getattr(self, "noise_reduced_original", None)
        if data is None and original is None:
            return None

        mask = self._report_lasso_mask(getattr(data, "shape", None) if data is not None else None)
        if data is not None:
            current_plot_type = self._normalize_plot_type(getattr(self, "current_plot_type", ""))
            if current_plot_type == "Isolated Burst" or self._data_matches_lasso_isolated_state(data, mask):
                return data

        base = original if original is not None else data
        try:
            base_arr = np.asarray(base, dtype=np.float32)
        except Exception:
            return data

        mask = self._report_lasso_mask(base_arr.shape)
        if mask is not None:
            isolated = np.zeros_like(base_arr, dtype=np.float32)
            isolated[mask] = base_arr[mask]
            gap_rows = invalid_row_mask(base_arr, self._current_gap_row_mask())
            if np.any(gap_rows):
                isolated[gap_rows, :] = np.nan
            return isolated

        if original is not None and data is not None and self._arrays_distinct_for_report(original, data):
            return data
        return None

    def _dynamic_report_title_to_plot_type(self, title: str | None) -> str:
        lowered = str(title or "").strip().lower()
        mapping = {
            "raw dynamic spectrum": "Raw",
            "background subtracted dynamic spectrum": "Background Subtracted",
            "background-subtracted dynamic spectrum": "Background Subtracted",
            "burst isolated dynamic spectrum": "Isolated Burst",
            "isolated burst dynamic spectrum": "Isolated Burst",
        }
        if lowered == "light curves with dynamic spectrum":
            return self._normalize_plot_type(getattr(self, "current_plot_type", "Raw"))
        return mapping.get(lowered, self._normalize_plot_type(title))

    def _dynamic_spectrum_view_for_extent(self, view, extent):
        if not view:
            return None
        try:
            vx0, vx1 = view.get("xlim")
            vy0, vy1 = view.get("ylim")
            xlim = (float(vx0), float(vx1))
            ylim = (float(vy0), float(vy1))
            full_x = (min(float(extent[0]), float(extent[1])), max(float(extent[0]), float(extent[1])))
            full_y = (min(float(extent[2]), float(extent[3])), max(float(extent[2]), float(extent[3])))
            view_x = (min(xlim), max(xlim))
            view_y = (min(ylim), max(ylim))
            x_overlap = min(view_x[1], full_x[1]) - max(view_x[0], full_x[0])
            y_overlap = min(view_y[1], full_y[1]) - max(view_y[0], full_y[0])
            if x_overlap > 0.0 and y_overlap > 0.0:
                return {"xlim": xlim, "ylim": ylim}
        except Exception:
            pass
        return None

    @staticmethod
    def _valid_report_display_levels(levels, display_data=None) -> tuple[float, float] | None:
        if levels is None:
            return None
        try:
            low, high = float(levels[0]), float(levels[1])
        except Exception:
            return None
        if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
            return None
        if display_data is None:
            return low, high

        try:
            data_min, data_max = finite_data_limits(np.asarray(display_data, dtype=float))
        except Exception:
            return low, high
        if data_min is None or data_max is None:
            return low, high
        try:
            data_min = float(data_min)
            data_max = float(data_max)
        except Exception:
            return low, high
        if not (math.isfinite(data_min) and math.isfinite(data_max)) or data_max <= data_min:
            return low, high

        overlap = min(high, data_max) - max(low, data_min)
        if overlap <= 0.0:
            return None
        data_span = data_max - data_min
        if (high - low) < max(data_span * 0.005, 1e-9):
            return None
        return low, high

    @staticmethod
    def _robust_report_display_levels(display_data) -> tuple[float, float] | None:
        try:
            arr = np.asarray(display_data, dtype=float)
            finite = arr[np.isfinite(arr)]
        except Exception:
            return None
        if finite.size == 0:
            return None

        data_min = float(np.nanmin(finite))
        data_max = float(np.nanmax(finite))
        if not (math.isfinite(data_min) and math.isfinite(data_max)) or data_max <= data_min:
            return None

        full_span = data_max - data_min
        for low_pct, high_pct in ((2.0, 99.5), (1.0, 99.9), (0.0, 100.0)):
            try:
                low, high = np.nanpercentile(finite, [low_pct, high_pct])
                low = float(low)
                high = float(high)
            except Exception:
                continue
            if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
                continue
            if (high - low) < max(full_span * 0.002, 1e-9) and high_pct < 100.0:
                continue
            return low, high
        return data_min, data_max

    @staticmethod
    def _report_arrays_match(first, second) -> bool:
        if first is None or second is None:
            return False
        try:
            a = np.asarray(first)
            b = np.asarray(second)
        except Exception:
            return False
        if a.shape != b.shape:
            return False
        try:
            return bool(np.array_equal(a, b, equal_nan=True))
        except TypeError:
            try:
                return bool(np.array_equal(a, b))
            except Exception:
                return False

    def _current_dynamic_spectrum_levels(self) -> tuple[float, float] | None:
        accel = getattr(self, "accel_canvas", None)
        if accel is not None and bool(getattr(accel, "is_available", False)):
            image_item = getattr(accel, "_image", None)
            if image_item is not None:
                for getter in ("getLevels",):
                    try:
                        levels = getattr(image_item, getter)()
                        valid = self._valid_report_display_levels(levels)
                        if valid is not None:
                            return valid
                    except Exception:
                        pass

        ax = getattr(getattr(self, "canvas", None), "ax", None)
        try:
            images = list(getattr(ax, "images", []) or [])
            if images:
                return self._valid_report_display_levels(images[-1].get_clim())
        except Exception:
            pass
        return None

    def _current_levels_for_report_data(self, data, display_data) -> tuple[float, float] | None:
        source = self._current_dynamic_spectrum_source_data()
        if not self._report_arrays_match(source, data):
            return None
        return self._valid_report_display_levels(self._current_dynamic_spectrum_levels(), display_data)

    def _report_levels_for_spectrum_data(
        self,
        data,
        display_data,
        *,
        plot_type: str | None = None,
    ) -> tuple[float, float] | None:
        if self._normalize_plot_type(plot_type) == "Isolated Burst":
            try:
                workflow_levels = finite_data_limits(np.asarray(display_data, dtype=float))
            except Exception:
                workflow_levels = None
            valid = self._valid_report_display_levels(workflow_levels, display_data)
            if valid is not None:
                return valid
        current_levels = self._current_levels_for_report_data(data, display_data)
        if current_levels is not None:
            return current_levels
        return self._robust_report_display_levels(display_data)

    def _render_original_dynamic_spectrum_export_png(
        self,
        data,
        *,
        plot_type: str | None = None,
        overlays: list[dict] | None = None,
        view=None,
    ) -> bytes:
        """One report spectrum as an OriginPro graph, light mode whatever the theme."""
        if data is None or self.freqs is None or self.time is None:
            return b""
        try:
            arr = np.asarray(data)
            if arr.ndim != 2 or arr.size == 0:
                return b""
            display_data = np.asarray(self._intensity_for_display(arr), dtype=np.float32)
            normalized_plot_type = self._normalize_plot_type(plot_type)
            graph = self._origin_spectrum_graph(
                arr,
                plot_type=normalized_plot_type,
                view=view,
                levels=self._report_levels_for_spectrum_data(arr, display_data, plot_type=normalized_plot_type),
                light_curves=overlays,
                include_goes=True,
            )
            if graph is None:
                return b""
            png = figure_png_bytes(dynamic_spectrum_figure(graph), dpi=self.REPORT_FIGURE_DPI, tight=True)
        except Exception:
            return b""
        return b"" if self._png_is_blank_or_black(png) else png

    def _matplotlib_canvas_to_png_bytes(self, canvas) -> bytes:
        """A window's matplotlib plot for the report, restyled as an OriginPro graph.

        The restyle works on a copy, so the window keeps its own look; a figure
        that cannot be copied is rendered as it stands.
        """
        fig = getattr(canvas, "fig", None) or getattr(canvas, "figure", None)
        if fig is None:
            return b""
        try:
            origin = origin_restyled_copy(fig)
            return figure_png_bytes(origin if origin is not None else fig, dpi=self.REPORT_FIGURE_DPI, tight=True)
        except Exception:
            return self._qwidget_to_png_bytes(canvas)

    def _project_report_header_fields(self) -> tuple[dict, str]:
        hdr = getattr(self, "_fits_header0", None)
        if hdr is None:
            return {}, ""

        keys = (
            "SIMPLE",
            "BITPIX",
            "NAXIS",
            "DATE-OBS",
            "TIME-OBS",
            "DATE",
            "INSTRUME",
            "TELESCOP",
            "OBSERVAT",
            "OBJECT",
            "ORIGIN",
            "CONTENT",
            "BZERO",
            "BSCALE",
            "DATAMIN",
            "DATAMAX",
        )
        selected = {}
        for key in keys:
            try:
                if key in hdr:
                    selected[key] = hdr.get(key)
            except Exception:
                pass

        full_header = ""
        try:
            full_header = hdr.tostring(sep="\n", endcard=True, padding=False)
        except Exception:
            try:
                full_header = str(hdr)
            except Exception:
                full_header = ""
        return selected, full_header

    def _project_report_default_path(self) -> str:
        start_dir = ""
        if getattr(self, "_project_path", None):
            start_dir = os.path.dirname(self._project_path)
        elif getattr(self, "_fits_source_path", None):
            start_dir = os.path.dirname(self._fits_source_path)
        stem = self._project_report_default_stem()
        filename = f"{stem}_project_report.pdf"
        return os.path.join(start_dir, filename) if start_dir else filename

    def _pick_project_report_path(self) -> str:
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Generate Project Report"),
            self._project_report_default_path(),
            "PDF (*.pdf)",
        )
        if not path:
            return ""
        root, ext = os.path.splitext(path)
        if not ext:
            return f"{path}.pdf"
        if ext.lower() != ".pdf":
            return f"{root}.pdf"
        return path

    def _project_report_analysis_session(self) -> dict | None:
        return self._best_available_analysis_session()

    def _arrays_distinct_for_report(self, first, second) -> bool:
        if first is None or second is None:
            return False
        try:
            a = np.asarray(first)
            b = np.asarray(second)
            if a.shape != b.shape:
                return True
            return not bool(np.array_equal(a, b, equal_nan=True))
        except Exception:
            return True

    def _capture_report_spectrum_figure(
        self,
        title: str,
        data,
        unavailable: str,
        *,
        plot_type: str | None = None,
        overlays: list[dict] | None = None,
        view=None,
    ) -> ProjectReportFigure:
        png = b""
        if data is not None:
            png = self._render_original_dynamic_spectrum_export_png(
                data,
                plot_type=plot_type or self._dynamic_report_title_to_plot_type(title),
                overlays=overlays,
                view=view,
            )
        return self._project_report_figure(
            title=title,
            png=png,
            caption="",
            unavailable=unavailable,
        )

    def _capture_max_intensity_fit_report_figure(
        self, session: dict | None, title: str = "Maximum Intensity Fit"
    ) -> ProjectReportFigure:
        sess = dict(session or {})
        max_block = dict(sess.get("max_intensity") or {})
        analyzer = dict(sess.get("analyzer") or {})
        fit = dict(analyzer.get("fit_params") or {})
        times = max_block.get("time_seconds")
        x_label = "Time [s]"
        if times is None:
            times = max_block.get("time_channels")
            x_label = "Time channel"
        freqs = max_block.get("freqs")
        try:
            x = np.asarray(times, dtype=float).reshape(-1)
            y = np.asarray(freqs, dtype=float).reshape(-1)
        except Exception:
            return self._project_report_figure(
                title,
                None,
                unavailable="Maximum-intensity analysis is not available.",
            )
        n = min(x.size, y.size)
        if n == 0:
            return self._project_report_figure(
                title,
                None,
                unavailable="Maximum-intensity analysis is not available.",
            )
        x = x[:n]
        y = y[:n]
        caption_parts = []
        png = b""
        try:
            x_fit = y_fit = None
            fit_label = ""
            try:
                a = float(fit.get("a"))
                b = abs(float(fit.get("b")))
                mask = np.isfinite(x) & np.isfinite(y) & (x > 0.0) & (y > 0.0)
                if np.count_nonzero(mask) >= 2:
                    x_fit = np.linspace(float(np.nanmin(x[mask])), float(np.nanmax(x[mask])), 400)
                    y_fit = a * np.power(x_fit, -b)
                    fit_label = power_law_label(a, b, digits=3)
                    caption_parts.append(f"Fit: f = {a:.5g} * x^-{b:.5g}")
            except Exception:
                pass
            fig = fit_graph_figure(
                x,
                y,
                fit_x=x_fit,
                fit_y=y_fit,
                data_label="Maximum intensity",
                fit_label=fit_label,
                title=title,
                x_label=x_label,
                y_label="Frequency [MHz]",
                text=self._origin_graph_text(),
            )
            png = figure_png_bytes(fig, dpi=self.REPORT_FIGURE_DPI, tight=True)
        except Exception:
            png = b""
        if fit.get("r2") is not None:
            caption_parts.append(f"R2: {float(fit.get('r2')):.4g}")
        if fit.get("rmse") is not None:
            caption_parts.append(f"RMSE: {float(fit.get('rmse')):.4g}")

        return self._project_report_figure(
            title,
            png,
            caption=", ".join(caption_parts) if caption_parts else "Maximum-intensity trace.",
            unavailable="Maximum-intensity fit could not be rendered.",
        )

    @staticmethod
    def _type_ii_report_has_points(type_ii: dict) -> bool:
        def _has_band_points(block) -> bool:
            try:
                block = dict(block or {})
                if block.get("time_seconds") is None or block.get("freqs") is None:
                    return False
                times = np.asarray(block.get("time_seconds"), dtype=float).reshape(-1)
                freqs = np.asarray(block.get("freqs"), dtype=float).reshape(-1)
            except Exception:
                return False
            return bool(min(np.count_nonzero(np.isfinite(times)), np.count_nonzero(np.isfinite(freqs))) > 0)

        candidates = [type_ii] + [dict(event) for event in (type_ii.get("events") or []) if isinstance(event, dict)]
        return any(_has_band_points(item.get("upper")) or _has_band_points(item.get("lower")) for item in candidates)

    def _capture_type_ii_report_figure(
        self,
        session: dict | None,
        *,
        scope: str = "active",
        event_id: str | None = None,
        mode: str | None = None,
        title: str = "Type II Band Splitting",
    ) -> ProjectReportFigure:
        return self._capture_type_ii_report_figures(session, [(title, scope, event_id, mode)])[0]

    def _capture_type_ii_report_figures(self, session: dict | None, specs) -> list[ProjectReportFigure]:
        """Band-splitting figures, each ``(title, scope, event_id, mode)``, from one dialog."""
        specs = list(specs or [])
        sess = dict(session or {})
        type_ii = dict(sess.get("type_ii") or {})

        def _unavailable(note: str) -> list[ProjectReportFigure]:
            return [self._project_report_figure(spec[0], None, unavailable=note) for spec in specs]

        if not self._type_ii_report_has_points(type_ii):
            return _unavailable("Type II band-splitting analysis is not available.")

        dialog = getattr(self, "_type_ii_dialog", None) if self._dialog_alive(getattr(self, "_type_ii_dialog", None)) else None
        created_dialog = False
        if dialog is None:
            spectrum = self._type_ii_spectrum_source()
            if spectrum is None:
                spectrum = self.raw_data
            if spectrum is None or self.freqs is None or self.time is None:
                return _unavailable("Type II band-splitting plot data is not available.")
            try:
                dialog = TypeIIBandSplittingDialog(
                    spectrum,
                    self.freqs,
                    self.time,
                    self._project_report_source_label() or self.filename,
                    parent=self,
                    session=sess,
                    display_data=self._intensity_for_display(spectrum),
                    display_unit=self._intensity_unit_label(),
                    cmap=self.get_current_cmap(),
                    frequency_step_mhz=self._frequency_step_mhz,
                    display_levels=self._display_levels(),
                    ut_start_sec=self.ut_start_sec,
                )
                created_dialog = True
            except Exception:
                dialog = None
        # Results from an earlier method have no B-versus-R curve until they are updated.
        earlier = {
            str(event.get("id"))
            for event in type_ii.get("events") or []
            if not dict(event.get("results") or {}).get("method_version")
        }
        figures = []
        try:
            for title, scope, event_id, mode in specs:
                png = b""
                skip = mode == "bvr" and event_id in earlier
                if dialog is not None and not skip:
                    try:
                        png = figure_png_bytes(
                            dialog.origin_figure(scope, event_id=event_id, mode=mode),
                            dpi=self.REPORT_FIGURE_DPI,
                            tight=True,
                        )
                        if self._png_is_blank_or_black(png):
                            png = b""
                    except Exception:
                        png = b""
                caption = (
                    "Magnetic field against shock height, from the band-splitting fits."
                    if mode == "bvr"
                    else "Drawn from the Type II band-splitting view, with its annotations."
                )
                figures.append(
                    self._project_report_figure(
                        title,
                        png,
                        caption=caption,
                        unavailable=(
                            "This event's results were made with an earlier method. Press Calculate in the "
                            "Type II band-splitting window to draw its curve."
                            if skip
                            else "Type II band-splitting plot could not be drawn."
                        ),
                    )
                )
        finally:
            if created_dialog and dialog is not None:
                try:
                    dialog.close()
                    dialog.deleteLater()
                except Exception:
                    pass
        return figures

    def _capture_goes_payload_report_figure(self) -> ProjectReportFigure:
        payload = getattr(self, "_goes_overlay_payload", None)
        selected = self._selected_goes_overlay_channels()
        visible = self._goes_overlay_visible_series(payload, selected_channels=selected)
        if not visible:
            return self._project_report_figure(
                "GOES X-Ray Data",
                None,
                unavailable="Separate GOES X-Ray data is not available.",
            )

        series = []
        for key, item in visible:
            try:
                xs = np.asarray(self._goes_payload_field(item, "x_seconds", []), dtype=float).reshape(-1)
                flux = np.asarray(self._goes_payload_field(item, "flux_wm2", []), dtype=float).reshape(-1)
            except Exception:
                continue
            label = self._goes_payload_field(item, "display_label", GOES_OVERLAY_CHANNEL_LABELS.get(key, key.upper()))
            series.append((str(label), xs, flux))

        png = b""
        try:
            utc = bool(self.use_utc and self.ut_start_sec is not None)
            fig = goes_flux_figure(
                series,
                x_label="Time [UT]" if utc else "Time [s]",
                ut_start_sec=float(self.ut_start_sec) if utc else None,
                text=self._origin_graph_text(),
            )
            png = figure_png_bytes(fig, dpi=self.REPORT_FIGURE_DPI, tight=True)
        except Exception:
            png = b""
        return self._project_report_figure(
            "GOES X-Ray Data",
            png,
            caption="Rendered from already loaded GOES overlay data with Matplotlib.",
            unavailable="Separate GOES X-Ray data is not available.",
        )

    def _solar_window_has_plot(self, window, kind: str) -> bool:
        if not self._dialog_alive(window):
            return False
        canvas = getattr(window, "canvas", None)
        if canvas is None:
            return False
        try:
            if kind in {"goes", "sgps"}:
                times = getattr(canvas, "_times", None)
                return times is not None and len(times) > 0
            if kind == "dst":
                values = getattr(canvas, "_values", None)
                return values is not None and len(values) > 0
            if kind == "kp":
                values = getattr(canvas, "_values", None)
                return values is not None and len(values) > 0
        except Exception:
            return False
        return False

    def _capture_solar_window_report_figure(self, attr_name: str, title: str, kind: str, unavailable: str) -> ProjectReportFigure:
        window = getattr(self, attr_name, None)
        if not self._solar_window_has_plot(window, kind):
            return self._project_report_figure(title, None, unavailable=unavailable)
        canvas = getattr(window, "canvas", None)
        png = self._matplotlib_canvas_to_png_bytes(canvas)
        return self._project_report_figure(
            title,
            png,
            caption="Rendered from the already loaded Matplotlib Solar Events window.",
            unavailable=f"{title} window was loaded, but its plot could not be captured.",
        )

    def _capture_swaves_report_figure(self, *, view=None) -> ProjectReportFigure:
        """Render the CALLISTO/SWAVES split view into the PDF report."""
        payload = getattr(self, "_swaves_payload", None)
        title = "CALLISTO and STEREO/SWAVES Dynamic Spectra"
        if payload is None:
            return self._project_report_figure(
                title,
                None,
                unavailable="STEREO/SWAVES data are not loaded.",
            )

        png = b""
        try:
            callisto = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
            graph = None
            if callisto is not None:
                graph = self._origin_spectrum_graph(
                    callisto,
                    plot_type=self.current_plot_type,
                    include_goes=False,
                    include_swaves=True,
                )
            if graph is None:
                # No CALLISTO spectrum: the SWAVES window alone, timed from its own start.
                base = payload.base_utc
                graph = SpectrumGraph(
                    image=None,
                    swaves=self._origin_swaves_panel(),
                    x_label="" if self.remove_titles else f"Time [UT]  {payload.start_utc:%Y-%m-%d}",
                    ut_start_sec=base.hour * 3600.0 + base.minute * 60.0 + base.second + base.microsecond / 1e6,
                    text=self._origin_graph_text(),
                )
            png = figure_png_bytes(dynamic_spectrum_figure(graph), dpi=self.REPORT_FIGURE_DPI, tight=True)
        except Exception:
            png = b""

        return self._project_report_figure(
            title,
            png,
            unavailable="STEREO/SWAVES figure could not be rendered.",
        )

    def _build_project_report_figures(self, session: dict | None, *, radio: bool = True) -> list[ProjectReportFigure]:
        """The report's figures; ``radio=False`` leaves out the spectrum and its analyses."""
        figures: list[ProjectReportFigure] = []
        report_view = self._capture_view()
        if radio:
            figures.extend(self._build_radio_report_figures(session, report_view))
            try:
                from src.ui.app.shock_cme_window import shock_cme_report_figures

                figures.extend(shock_cme_report_figures(self, dpi=self.REPORT_FIGURE_DPI))
            except Exception as exc:
                figures.append(ProjectReportFigure("Shock and CME Heights", availability_note=f"Could not be drawn: {exc}"))
        if getattr(self, "_swaves_payload", None) is not None:
            figures.append(self._capture_swaves_report_figure(view=report_view))
        figures.extend(self._build_space_weather_report_figures())
        return figures

    def _build_radio_report_figures(self, session: dict | None, report_view) -> list[ProjectReportFigure]:
        figures: list[ProjectReportFigure] = []
        raw_data = getattr(self, "raw_data", None)
        figures.append(
            self._capture_report_spectrum_figure(
                "Raw Dynamic Spectrum",
                raw_data,
                "Raw dynamic spectrum data is not available.",
                plot_type="Raw",
                view=report_view,
            )
        )

        background_data = self._background_subtracted_report_data()
        figures.append(
            self._capture_report_spectrum_figure(
                "Background Subtracted Dynamic Spectrum",
                background_data,
                "Background-subtracted dynamic spectrum is not available.",
                plot_type="Background Subtracted",
                view=report_view,
            )
        )

        records = self._light_curve_records_payload()
        if records:
            source = self._current_light_curve_source_data()
            overlays, _valid_records, _reason = self._build_active_light_curve_overlays()
            figures.append(
                self._capture_report_spectrum_figure(
                    "Light Curves With Dynamic Spectrum",
                    source if overlays else None,
                    "Light-curve graph is not available.",
                    plot_type=self.current_plot_type,
                    overlays=overlays,
                    view=report_view,
                )
            )
        else:
            figures.append(
                self._project_report_figure(
                    "Light Curves With Dynamic Spectrum",
                    None,
                    unavailable="Light-curve graph is not available.",
                )
            )

        sessions = list(self._workspace().get("sessions") or [])
        if len(sessions) > 1:
            for entry in sessions:
                figures.append(
                    self._capture_max_intensity_fit_report_figure(
                        entry.get("session"), f"Maximum Intensity Fit — {entry.get('name') or ''}"
                    )
                )
        else:
            figures.append(self._capture_max_intensity_fit_report_figure(session))

        type_ii = dict((session or {}).get("type_ii") or {})
        events = [
            dict(event)
            for event in (type_ii.get("events") or [])
            if isinstance(event, dict) and self._type_ii_report_has_points({"upper": event.get("upper"), "lower": event.get("lower")})
        ]
        if len(events) > 1:
            specs = [("Type II Band Splitting — All Events", "all", None, "spectrum")]
            for event in events:
                name = str(event.get("name") or "")
                specs.append((f"Type II Band Splitting — {name}", "active", str(event.get("id")), "spectrum"))
                if dict(event.get("results") or {}).get("magnetic_field_g") is not None:
                    specs.append((f"Magnetic Field vs Shock Height — {name}", "active", str(event.get("id")), "bvr"))
            figures.extend(self._capture_type_ii_report_figures(session, specs))
        else:
            figures.append(self._capture_type_ii_report_figure(session))
        return figures

    def _report_named_analysis(self, session: dict | None) -> tuple[list[dict], list[dict]]:
        """The named sessions and band-splitting events, for the report's overview."""
        ws = self._workspace()
        sessions = [
            {"name": str(entry.get("name") or ""), "session": dict(entry.get("session") or {})}
            for entry in ws.get("sessions") or []
        ]
        names = {str(entry.get("id")): str(entry.get("name") or "") for entry in ws.get("sessions") or []}
        type_ii = dict((session or {}).get("type_ii") or ws.get("type_ii") or {})
        events = []
        for event in type_ii.get("events") or []:
            if not isinstance(event, dict):
                continue
            assignment = dict(event.get("analyzer_assignment") or {})
            results = dict(event.get("results") or {})
            band = str(event.get("analyzer_source_band") or "upper")
            has_results = any(results.get(key) is not None for key in ("compression_ratio", "magnetic_field_g"))
            if not has_results and not self._type_ii_report_has_points({"upper": event.get("upper"), "lower": event.get("lower")}):
                continue
            events.append(
                {
                    "name": str(event.get("name") or ""),
                    "upper_session": names.get(str(assignment.get("upper") or ""), ""),
                    "lower_session": names.get(str(assignment.get("lower") or ""), ""),
                    "source_session": str(results.get("source_session_name") or names.get(str(assignment.get(band) or ""), "")),
                    "results": results,
                    "analysis_inputs": dict(event.get("analysis_inputs") or {}),
                    "method": method_text(event, type_ii.get("sessions") or ()),
                    "models": model_comparison(event, type_ii.get("sessions") or ()),
                    "repeats": repeatability(event, type_ii.get("sessions") or ()),
                }
            )
        if len(sessions) <= 1 and len(events) <= 1:
            # One session and one event read as before named sessions.
            return [], []
        return sessions, events

    def _build_space_weather_report_figures(self) -> list[ProjectReportFigure]:
        figures: list[ProjectReportFigure] = []
        goes_window_fig = self._capture_solar_window_report_figure(
            "_goes_window",
            "GOES X-Ray Data",
            "goes",
            "GOES X-Ray data is not available in the loaded app state.",
        )
        if goes_window_fig.png_bytes:
            figures.append(goes_window_fig)
        else:
            figures.append(self._capture_goes_payload_report_figure())

        figures.append(
            self._capture_solar_window_report_figure(
                "_sep_window",
                "GOES SGPS Proton Flux",
                "sgps",
                "GOES SGPS proton flux data is not available in the loaded app state.",
            )
        )
        figures.append(
            self._capture_solar_window_report_figure(
                "_dst_window",
                "DST Index",
                "dst",
                "DST index data is not available in the loaded app state.",
            )
        )
        figures.append(
            self._capture_solar_window_report_figure(
                "_kp_window",
                "Kp Index",
                "kp",
                "Kp index data is not available in the loaded app state.",
            )
        )
        return figures

    def _capture_geomagnetic_report_figure(self) -> ProjectReportFigure:
        """The geomagnetic response, drawn from the data by the backend renderer."""
        from src.ui.app.report_story import geomagnetic_report_figure

        controller = self._geomagnetic
        return geomagnetic_report_figure(
            controller.context, controller.all_markers(), controller.radio_interval, dpi=self.REPORT_FIGURE_DPI
        )

    def _build_project_report_input(self, story_request=None, story_fetched=None) -> ProjectReportInput:
        """Everything the report shows, captured on the GUI thread.

        ``story_request`` / ``story_fetched`` are the event story's inputs (see
        :mod:`src.ui.app.report_story`); without them the story is told from
        what the window already holds.
        """
        from src.ui.app.report_story import story_request as build_story_request
        from src.ui.app.report_story import story_section

        context = self._build_provenance_context()
        data_source = dict(context.get("data_source") or {})
        processing = dict(context.get("processing") or {})
        selected_header, full_header = self._project_report_header_fields()
        session = self._project_report_analysis_session()
        named_sessions, named_events = self._report_named_analysis(session)

        fits_sources = list(getattr(self, "_combined_sources", []) or [])
        if not fits_sources and getattr(self, "_fits_source_path", None):
            fits_sources = [self._fits_source_path]
        fits_primary = getattr(self, "_fits_source_path", None) or getattr(self, "filename", "")
        source_label = self._project_report_source_label()
        if source_label:
            data_source["filename"] = source_label
        data_source["sources"] = self._project_report_source_paths()

        analysis_row = build_log_row(
            project_path=getattr(self, "_project_path", None),
            fits_primary=fits_primary,
            fits_sources=fits_sources,
            combined_mode=getattr(self, "_combined_mode", None),
            station=self._analysis_station_name(),
            date_obs=self._analysis_date_obs(),
            session=session,
        )

        base_title = self._project_report_default_stem()
        title = f"{base_title} Project Report"
        if story_request is None:
            try:
                story_request = build_story_request(self, session)
            except Exception:
                story_request = None
        try:
            event_story, story_figures, story_notes = story_section(
                self, story_request, story_fetched, dpi=self.REPORT_FIGURE_DPI
            )
        except Exception as exc:
            event_story, story_figures, story_notes = None, [], [f"The event story could not be told: {exc}"]

        has_radio = getattr(self, "raw_data", None) is not None
        figures = self._build_project_report_figures(session, radio=has_radio)
        if not has_radio:
            # Without a spectrum only the space-weather figures that were drawn are worth a place.
            figures = [figure for figure in figures if figure.png_bytes]

        return ProjectReportInput(
            title=title,
            app=dict(context.get("app") or {}),
            data_source=data_source,
            processing=processing,
            rfi=dict(context.get("rfi") or {}),
            annotations=list(context.get("annotations") or []),
            light_curve={
                "records": self._light_curve_records_payload(),
                "settings": self._light_curve_settings_payload(),
            },
            analysis_session=session,
            analysis_row=analysis_row,
            analysis_sessions=named_sessions,
            type_ii_events=named_events,
            project_path=str(getattr(self, "_project_path", "") or ""),
            fits_primary=str(fits_primary or ""),
            station=self._analysis_station_name(),
            date_obs=self._analysis_date_obs(),
            selected_header=selected_header,
            full_header=full_header,
            figures=figures,
            event_story=event_story,
            story_figures=story_figures,
            story_notes=story_notes,
            has_radio=has_radio,
            sections=self._project_report_window_sections(),
        )

    def _project_report_window_sections(self) -> list:
        """The Solar Image Analysis and GCS sections, for the windows that hold work."""
        from src.backend.session.project_report import ProjectReportSection

        sections = []
        for name, title in (("_solar_data_analysis_window", "Solar Image Analysis"), ("_gcs_window", "GCS CME Fitting")):
            window = getattr(self, name, None)
            if not self._dialog_alive(window) or not hasattr(window, "report_section"):
                continue
            try:
                section = window.report_section()
            except Exception as exc:
                section = ProjectReportSection(title, notes=[f"This section could not be added: {exc}"])
            if section is not None:
                sections.append(section)
        return sections

    def _show_project_report_progress_dialog(self):
        self._close_project_report_progress_dialog()
        dlg = QProgressDialog(tr("Generating project report..."), tr("Cancel"), 0, 100, self)
        dlg.setWindowTitle(tr("Generate Project Report"))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setValue(0)
        dlg.canceled.connect(self._cancel_project_report_generation)
        self._project_report_progress_dialog = dlg
        dlg.show()

    def _close_project_report_progress_dialog(self):
        dlg = getattr(self, "_project_report_progress_dialog", None)
        self._project_report_progress_dialog = None
        if dlg is not None:
            try:
                dlg.close()
                dlg.deleteLater()
            except Exception:
                pass

    def _cancel_project_report_generation(self):
        worker = getattr(self, "_project_report_worker", None)
        if worker is not None:
            worker.request_cancel()
            self.statusBar().showMessage(tr("Cancelling project report generation..."), 3000)

    def _on_project_report_progress(self, value: int, text: str):
        dlg = getattr(self, "_project_report_progress_dialog", None)
        if dlg is not None:
            try:
                dlg.setValue(max(0, min(100, int(value))))
                if text:
                    dlg.setLabelText(backend_text(text))
            except Exception:
                pass
        if text:
            self.statusBar().showMessage(backend_text(text), 2500)

    def _on_project_report_finished(self, result):
        self._close_project_report_progress_dialog()
        path = str(getattr(result, "path", "") or "")
        self.statusBar().showMessage(tr("Project report generated: {file_name}").format(file_name=os.path.basename(path)), 5000)
        self._log_operation(f"Generated project report: {os.path.basename(path)}")
        QMessageBox.information(self, tr("Project Report Complete"), tr("Report saved:\n{path}").format(path=path))

    def _on_project_report_failed(self, message: str):
        self._close_project_report_progress_dialog()
        QMessageBox.critical(self, tr("Generate Project Report Failed"), str(message or tr("Unknown error.")))

    def _on_project_report_cancelled(self):
        self._close_project_report_progress_dialog()
        self.statusBar().showMessage(tr("Project report generation cancelled."), 4000)

    def _cleanup_project_report_worker(self):
        self._project_report_worker = None
        self._project_report_thread = None
        self._sync_project_actions()

    def generate_project_report(self):
        if not self._project_has_content():
            QMessageBox.information(
                self, tr("Generate Project Report"), tr("Load a FITS file, solar images or a GCS event first.")
            )
            return
        if getattr(self, "_project_report_worker", None) is not None:
            QMessageBox.information(self, tr("Generate Project Report"), tr("A project report is already being generated."))
            return

        path = self._pick_project_report_path()
        if not path:
            return
        if sys.platform.startswith("win") and path.lower().startswith("c:\\program files"):
            QMessageBox.warning(
                self,
                tr("Permission Denied"),
                tr("Windows does not allow saving files inside Program Files.\n"
                   "Please choose another folder such as Documents or Desktop.")
            )
            return

        from src.ui.app.report_story import story_request as build_story_request

        try:
            request = build_story_request(self, self._project_report_analysis_session())
        except Exception:
            request = None
        if request is not None and request.needs_fetch():
            self._start_story_fetch(path, request)
            return
        self._start_project_report_worker(path, request, None)

    def _start_story_fetch(self, path: str, request) -> None:
        """Fetch what the event story is missing (catalogs, geomagnetic response), then write the report."""
        from src.ui.app.report_story import EventStoryFetchWorker

        self._show_project_report_progress_dialog()
        thread = QThread()  # never parented to a widget (thread-teardown rule)
        worker = EventStoryFetchWorker(request)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_project_report_progress)
        worker.finished.connect(self._on_story_fetch_finished)
        worker.cancelled.connect(self._on_story_fetch_cancelled)
        self._project_report_thread = thread
        self._project_report_worker = worker
        self._story_fetch_pending = (path, request)
        self._sync_project_actions()
        thread.start()

    def _release_story_fetch(self):
        """Join the fetch thread, then let go of it and its worker (on the GUI thread)."""
        thread = self._project_report_thread
        pending = getattr(self, "_story_fetch_pending", None)
        if thread is not None:
            thread.quit()
            thread.wait()
        self._project_report_thread = None
        self._project_report_worker = None
        self._story_fetch_pending = None
        self._sync_project_actions()
        return pending

    @Slot(object)
    def _on_story_fetch_finished(self, fetched) -> None:
        pending = self._release_story_fetch()
        # What the report fetched for this event is kept, so the card and strip
        # show it, the project saves it and the next report does not fetch again.
        try:
            self._geomagnetic.adopt_context(getattr(fetched, "geomagnetic", None))
            self._event_context.adopt_result(getattr(fetched, "catalog", None))
        except Exception:
            pass
        if pending is not None:
            path, request = pending
            self._start_project_report_worker(path, request, fetched)

    @Slot()
    def _on_story_fetch_cancelled(self) -> None:
        self._release_story_fetch()
        self._on_project_report_cancelled()

    def _start_project_report_worker(self, path: str, story_request, story_fetched) -> None:
        try:
            report_input = self._build_project_report_input(story_request, story_fetched)
        except Exception as e:
            self._close_project_report_progress_dialog()
            QMessageBox.critical(self, tr("Generate Project Report Failed"), tr("Could not prepare report data:\n{error}").format(error=e))
            return

        self._show_project_report_progress_dialog()
        self._project_report_thread = QThread(self)
        self._project_report_worker = ProjectReportWorker(path, report_input)
        self._project_report_worker.moveToThread(self._project_report_thread)

        self._project_report_thread.started.connect(self._project_report_worker.run)
        self._project_report_worker.progress.connect(self._on_project_report_progress)
        self._project_report_worker.finished.connect(self._on_project_report_finished)
        self._project_report_worker.failed.connect(self._on_project_report_failed)
        self._project_report_worker.cancelled.connect(self._on_project_report_cancelled)
        self._project_report_worker.finished.connect(self._project_report_thread.quit)
        self._project_report_worker.failed.connect(self._project_report_thread.quit)
        self._project_report_worker.cancelled.connect(self._project_report_thread.quit)
        self._project_report_thread.finished.connect(self._project_report_worker.deleteLater)
        self._project_report_thread.finished.connect(self._cleanup_project_report_worker)
        self._sync_project_actions()
        self._project_report_thread.start()

    def _project_has_content(self) -> bool:
        """Whether any part of the project (radio, solar, GCS, ...) holds something."""
        coordinator = getattr(self, "_project_coordinator", None)
        if coordinator is None:
            return getattr(self, "raw_data", None) is not None
        return coordinator.has_content()

    def _mark_project_dirty(self):
        if getattr(self, "_loading_project", False):
            return
        coordinator = getattr(self, "_project_coordinator", None)
        if coordinator is not None and coordinator.restoring:
            return
        if not self._project_has_content():
            return
        self._project_dirty = True
        if getattr(self, "_autosave_timer", None) is not None and not self._autosave_timer.isActive():
            self._autosave_timer.start()
        self._sync_project_actions()

    def _set_project_clean(self, path: str | None):
        self._project_path = path
        self._project_dirty = False
        self._sync_project_actions()

    def _sync_project_actions(self):
        has_data = getattr(self, "raw_data", None) is not None
        has_project = self._project_has_content()
        saving = getattr(self, "_project_save_thread", None) is not None

        for name, enabled in (
            ("save_project_action", has_project and not saving),
            ("save_project_as_action", has_project and not saving),
            ("generate_project_report_action", has_project and getattr(self, "_project_report_worker", None) is None),
        ):
            act = getattr(self, name, None)
            if act is not None:
                act.setEnabled(bool(enabled))
        act = getattr(self, "tb_save_project", None)
        if act is not None:
            act.setEnabled(bool(has_project and not saving))
        act = getattr(self, "tb_reset_all", None)
        if act is not None:
            act.setEnabled(bool(has_data or has_project))

    def _sync_fits_view_actions(self):
        has_data = getattr(self, "raw_data", None) is not None
        for name in (
            "view_fits_header_action",
            "set_display_range_action",
            "save_display_range_preset_action",
            "apply_display_range_preset_action",
            "delete_display_range_preset_action",
            "export_view_config_action",
            "import_view_config_action",
        ):
            act = getattr(self, name, None)
            if act is not None:
                act.setEnabled(bool(has_data))

    def _sync_analysis_menu_actions(self):
        has_data = getattr(self, "raw_data", None) is not None
        has_noise = getattr(self, "noise_reduced_data", None) is not None
        has_light_curve_data = self._has_light_curve_dataset()
        has_light_curve = bool(self._light_curve_records_payload())
        for name in ("open_maximum_intensities_action", "open_type_ii_band_splitting_action"):
            act = getattr(self, name, None)
            if act is not None:
                act.setEnabled(bool(has_noise))
        for name in ("enter_light_curve_frequency_action", "click_light_curve_frequency_action"):
            act = getattr(self, name, None)
            if act is not None:
                act.setEnabled(bool(has_light_curve_data))
        act = getattr(self, "clear_light_curve_action", None)
        if act is not None:
            act.setEnabled(bool(has_light_curve_data and has_light_curve))
        act = getattr(self, "light_curve_settings_action", None)
        if act is not None:
            act.setEnabled(True)
        act = getattr(self, "ruler_measurement_action", None)
        if act is not None:
            act.setEnabled(bool(has_data))
        act = getattr(self, "clear_ruler_measurement_action", None)
        if act is not None:
            act.setEnabled(bool(getattr(self, "_measurement_result", None) or getattr(self, "_measurement_capture_points", [])))
        if not has_light_curve_data:
            self._set_light_curve_click_mode_checked(False)

    def _maybe_prompt_save_dirty(self) -> bool:
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return True
        if os.environ.get("E_CALLISTO_DISABLE_SAVE_PROMPT", "").strip() == "1":
            return True
        if not getattr(self, "_project_dirty", False):
            return True

        resp = QMessageBox.question(
            self,
            tr("Unsaved Project"),
            tr("You have unsaved project changes.\n\nSave before continuing?"),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if resp == QMessageBox.StandardButton.Save:
            return bool(self.save_project())
        if resp == QMessageBox.StandardButton.Discard:
            return True
        return False

    def _project_default_filename(self) -> str:
        base = "project"
        if getattr(self, "filename", ""):
            base = os.path.splitext(os.path.basename(self.filename))[0] or base
        else:
            solar = getattr(self, "_solar_data_analysis_window", None)
            try:
                if solar is not None and solar.project_has_content():
                    base = os.path.splitext(solar._default_session_name())[0] or base
            except Exception:
                pass
        return f"{base}.efaproj"

    def _capture_project_payload(self):
        state = self._capture_state()

        arrays = {
            "raw_data": state["raw_data"],
            "noise_reduced_data": state["noise_reduced_data"],
            "noise_reduced_original": state["noise_reduced_original"],
            "lasso_mask": state["lasso_mask"],
            "gap_row_mask": state["gap_row_mask"],
            "freqs": state["freqs"],
            "time": state["time"],
        }

        swaves_meta = None
        swaves_payload = getattr(self, "_swaves_payload", None)
        if swaves_payload is not None:
            try:
                swaves_meta = swaves_payload.to_meta()
                swaves_meta["visible"] = bool(self._swaves_visible)
                swaves_meta["pad_seconds"] = int(getattr(self, "_swaves_pad_seconds", SWAVES_DEFAULT_PAD_SECONDS))
                arrays.update(swaves_payload.to_arrays())
            except Exception:
                swaves_meta = None

        header_txt = None
        try:
            if getattr(self, "_fits_header0", None) is not None:
                header_txt = self._fits_header0.tostring(sep="\n", endcard=True, padding=False)
        except Exception:
            header_txt = None

        graph = {
            "remove_titles": bool(getattr(self, "remove_titles", False)),
            "title_bold": bool(getattr(self, "title_bold", False)),
            "title_italic": bool(getattr(self, "title_italic", False)),
            "axis_bold": bool(getattr(self, "axis_bold", False)),
            "axis_italic": bool(getattr(self, "axis_italic", False)),
            "ticks_bold": bool(getattr(self, "ticks_bold", False)),
            "ticks_italic": bool(getattr(self, "ticks_italic", False)),
            "title_override": str(getattr(self, "graph_title_override", "")),
            "font_family": str(getattr(self, "graph_font_family", "")),
            "tick_font_px": int(getattr(self, "tick_font_px", 11)),
            "axis_label_font_px": int(getattr(self, "axis_label_font_px", 12)),
            "title_font_px": int(getattr(self, "title_font_px", 14)),
        }

        meta = {
            "filename": state["filename"],
            "current_plot_type": state["current_plot_type"],
            "lower_slider": int(state["lower_slider"]),
            "upper_slider": int(state["upper_slider"]),
            "noise_clip_low": float(state.get("noise_clip_low", self.noise_clip_low)),
            "noise_clip_high": float(state.get("noise_clip_high", self.noise_clip_high)),
            "noise_clip_scale": str(state.get("noise_clip_scale", self.noise_clip_scale)),
            "background_method": str(state.get("background_method", self.background_method)),
            "background_applied_method": state.get("background_applied_method", None),
            "use_db": bool(state["use_db"]),
            "use_utc": bool(state["use_utc"]),
            "ut_start_sec": self.ut_start_sec,
            "cmap": state["cmap"],
            "frequency_step_mhz": state.get("frequency_step_mhz", None),
            "view": state["view"],
            "noise_vmin": self.noise_vmin,
            "noise_vmax": self.noise_vmax,
            "noise_reduced_original_plot_type": state["noise_reduced_original_plot_type"],
            "fits_header": header_txt,
            "fits_source_path": getattr(self, "_fits_source_path", None),
            "is_combined": bool(getattr(self, "_is_combined", False)),
            "combined_mode": getattr(self, "_combined_mode", None),
            "combined_sources": list(getattr(self, "_combined_sources", []) or []),
            "combined_options": dict(getattr(self, "_combined_options", {}) or {}),
            "graph": graph,
            "rfi": dict(getattr(self, "_rfi_config", {}) or {}),
            "annotations": normalize_annotations(getattr(self, "_annotations", [])),
            "annotation_style_defaults": dict(self._annotation_style_defaults or {}),
            "light_curve": {
                "frequency_mhz": getattr(self, "_light_curve_frequency_mhz", None),
                "records": self._light_curve_records_payload(),
                "settings": self._light_curve_settings_payload(),
                "click_mode": self._light_curve_click_mode_checked(),
            },
            "active_preset": dict(getattr(self, "_active_preset_snapshot", {}) or {}),
            "processing_log": list(getattr(self, "_processing_log", []) or []),
            "time_sync": dict(getattr(self, "_last_time_sync_context", {}) or {}),
            "swaves": swaves_meta,
        }

        # Canonical analysis session (v2.6.0)
        session = self._analysis_session_with_context(getattr(self, "_analysis_session", None))
        if session is None:
            session = normalize_analysis_session(
                {
                    "source": self._analysis_source_context(),
                    "max_intensity": {
                        "time_channels": (getattr(self, "_max_intensity_state", {}) or {}).get("time_channels"),
                        "time_seconds": (getattr(self, "_max_intensity_state", {}) or {}).get("time_seconds"),
                        "freqs": (getattr(self, "_max_intensity_state", {}) or {}).get("freqs"),
                        "fundamental": bool((getattr(self, "_max_intensity_state", {}) or {}).get("fundamental", True)),
                        "harmonic": bool((getattr(self, "_max_intensity_state", {}) or {}).get("harmonic", False)),
                    },
                    "analyzer": dict((getattr(self, "_max_intensity_state", {}) or {}).get("analyzer") or {}),
                    "ui": {"restore_max_window": True, "restore_analyzer_window": True},
                }
            )

        if session is not None:
            # The active named session, for older versions and Lite: they read one session.
            session_meta, session_arrays = analysis_session_to_project_payload(session)
            if session_meta is not None:
                meta["analysis_session"] = session_meta
            arrays.update(session_arrays)
            # Every named session and band-splitting event.
            ws = self._workspace()
            if analysis_workspace.is_empty(ws):
                ws = analysis_workspace.workspace_from_flat_session(session)
            ws_meta, ws_arrays = analysis_workspace.workspace_to_project_payload(ws)
            if ws_meta is not None:
                meta["analysis_workspace"] = ws_meta
                arrays.update(ws_arrays)

            # Legacy compatibility payload retained for older builds.
            legacy = self._session_to_legacy_max_state(session)
            if legacy is not None:
                meta["max_intensity"] = {
                    "present": True,
                    "fundamental": bool(legacy.get("fundamental", True)),
                    "harmonic": bool(legacy.get("harmonic", False)),
                    "analyzer": legacy.get("analyzer"),
                }
                arrays.update({
                    "max_time_channels": legacy.get("time_channels"),
                    "max_time_seconds": legacy.get("time_seconds"),
                    "max_freqs": legacy.get("freqs"),
                })

        return meta, arrays

    def _restore_swaves_from_project(self, meta: dict, arrays: dict) -> None:
        """Rebuild the SWAVES panel from the project file without re-downloading."""
        swaves_meta = meta.get("swaves") or None
        action = getattr(self, "swaves_panel_action", None)

        payload = None
        if isinstance(swaves_meta, dict):
            payload = SwavesPayload.from_project(swaves_meta, arrays)

        self._swaves_payload = payload
        self._swaves_standalone = False
        if payload is None:
            self._swaves_visible = True
            if action is not None:
                action.setEnabled(False)
                action.blockSignals(True)
                action.setChecked(True)
                action.blockSignals(False)
            return

        self._swaves_visible = bool(swaves_meta.get("visible", True))
        try:
            self._swaves_pad_seconds = int(swaves_meta.get("pad_seconds", SWAVES_DEFAULT_PAD_SECONDS))
        except (TypeError, ValueError):
            self._swaves_pad_seconds = int(SWAVES_DEFAULT_PAD_SECONDS)

        if action is not None:
            action.setEnabled(True)
            action.blockSignals(True)
            action.setChecked(self._swaves_visible)
            action.blockSignals(False)

    def _apply_project_payload(self, meta: dict, arrays: dict):
        self._loading_project = True
        try:
            # Clear undo/redo stacks on project load
            self._undo_stack.clear()
            self._redo_stack.clear()
            self._close_analysis_windows()

            self.raw_data = arrays.get("raw_data", None)
            self.noise_reduced_data = arrays.get("noise_reduced_data", None)
            self.noise_reduced_original = arrays.get("noise_reduced_original", None)
            self.noise_reduced_original_plot_type = self._normalize_plot_type(
                meta.get("noise_reduced_original_plot_type", "Background Subtracted")
            )
            self.lasso_mask = arrays.get("lasso_mask", None)
            self._gap_row_mask = arrays.get("gap_row_mask", None)
            self.freqs = arrays.get("freqs", None)
            self.time = arrays.get("time", None)

            # Copies avoid read-only arrays from np.load
            for name in ("raw_data", "noise_reduced_data", "noise_reduced_original", "lasso_mask", "freqs", "time"):
                val = getattr(self, name, None)
                if val is not None:
                    try:
                        setattr(self, name, val.copy())
                    except Exception:
                        pass
            if self._gap_row_mask is not None:
                try:
                    self._gap_row_mask = self._gap_row_mask.copy()
                except Exception:
                    pass

            self._restore_swaves_from_project(meta, arrays)

            self.filename = meta.get("filename", "") or ""
            self.current_plot_type = self._normalize_plot_type(meta.get("current_plot_type", "Raw"))

            # Before the units and the background: the instrument decides which of them exist.
            header_txt = meta.get("fits_header", None)
            self._fits_header0 = None
            if header_txt:
                try:
                    self._fits_header0 = fits.Header.fromstring(header_txt, sep="\n")
                except Exception:
                    self._fits_header0 = None
            self._refresh_instrument_profile()

            self.use_db = bool(meta.get("use_db", False)) and self._db_available()
            self.use_utc = bool(meta.get("use_utc", False))
            self.ut_start_sec = meta.get("ut_start_sec", None)
            self.current_cmap_name = self._usable_cmap_name(meta.get("cmap"))
            self._frequency_step_mhz = meta.get("frequency_step_mhz", None)

            self.noise_vmin = meta.get("noise_vmin", None)
            self.noise_vmax = meta.get("noise_vmax", None)
            self._restore_background_state(meta)
            low, high, scale = self._noise_thresholds_from_mapping(
                meta,
                default_low=self.noise_clip_low,
                default_high=self.noise_clip_high,
                default_scale=self.noise_clip_scale,
            )
            self._set_noise_clip_state(low, high, scale=scale, sync_widgets=True)
            if self.raw_data is not None:
                self._fit_noise_clip_bounds_to_data(self._current_product_data())

            self._fits_source_path = meta.get("fits_source_path", None)
            self._is_combined = bool(meta.get("is_combined", False))
            self._combined_mode = meta.get("combined_mode", None)
            self._combined_sources = list(meta.get("combined_sources", []) or [])
            self._combined_options = dict(meta.get("combined_options", {}) or {})
            self._update_frequency_axis_state()
            self._rfi_config = dict(meta.get("rfi") or self._rfi_config)
            self._annotations = normalize_annotations(meta.get("annotations", []))
            self._annotation_style_defaults = self._merge_annotation_style_defaults(
                meta.get("annotation_style_defaults") or self._annotation_style_defaults
            )
            light_curve = dict(meta.get("light_curve") or {})
            self._set_light_curve_settings(
                light_curve.get("settings", self._light_curve_settings_payload()),
                persist=False,
                sync_dialog=True,
                render=False,
            )
            self._set_light_curve_records(
                light_curve.get("records", None),
                legacy_frequency=light_curve.get("frequency_mhz", None),
                render=False,
            )
            self._set_light_curve_click_mode_checked(bool(light_curve.get("click_mode", False)))
            self._active_preset_snapshot = dict(meta.get("active_preset") or {})
            self._processing_log = list(meta.get("processing_log") or [])
            self._last_time_sync_context = dict(meta.get("time_sync") or {})

            # Units radios
            try:
                self.units_digits_radio.blockSignals(True)
                self.units_db_radio.blockSignals(True)
                self.units_db_radio.setChecked(bool(self.use_db))
                self.units_digits_radio.setChecked(not bool(self.use_db))
            finally:
                self.units_digits_radio.blockSignals(False)
                self.units_db_radio.blockSignals(False)
            self._update_noise_clip_value_labels()

            # Time-axis radios
            try:
                self.time_sec_radio.blockSignals(True)
                self.time_ut_radio.blockSignals(True)
                self.time_ut_radio.setChecked(bool(self.use_utc))
                self.time_sec_radio.setChecked(not bool(self.use_utc))
            finally:
                self.time_sec_radio.blockSignals(False)
                self.time_ut_radio.blockSignals(False)

            # Colormap combo
            try:
                self.cmap_combo.blockSignals(True)
                if self.current_cmap_name:
                    self.cmap_combo.setCurrentText(self.current_cmap_name)
            finally:
                self.cmap_combo.blockSignals(False)

            # Graph properties
            graph = meta.get("graph", {}) or {}
            self._hw_default_font_sizes_active = False
            try:
                self.remove_titles_chk.blockSignals(True)
                self.title_bold_chk.blockSignals(True)
                self.title_italic_chk.blockSignals(True)
                self.axis_bold_chk.blockSignals(True)
                self.axis_italic_chk.blockSignals(True)
                self.ticks_bold_chk.blockSignals(True)
                self.ticks_italic_chk.blockSignals(True)
                self.title_edit.blockSignals(True)
                self.font_combo.blockSignals(True)
                self.tick_font_spin.blockSignals(True)
                self.axis_font_spin.blockSignals(True)
                self.title_font_spin.blockSignals(True)

                self.remove_titles_chk.setChecked(bool(graph.get("remove_titles", False)))
                self.title_bold_chk.setChecked(bool(graph.get("title_bold", False)))
                self.title_italic_chk.setChecked(bool(graph.get("title_italic", False)))
                self.axis_bold_chk.setChecked(bool(graph.get("axis_bold", False)))
                self.axis_italic_chk.setChecked(bool(graph.get("axis_italic", False)))
                self.ticks_bold_chk.setChecked(bool(graph.get("ticks_bold", False)))
                self.ticks_italic_chk.setChecked(bool(graph.get("ticks_italic", False)))

                self.title_edit.setText(str(graph.get("title_override", "")) or "")

                font_family = normalize_font_family(str(graph.get("font_family", "")))
                self.font_combo.setCurrentText(font_family if font_family else "Default")

                self.tick_font_spin.setValue(int(graph.get("tick_font_px", self.tick_font_spin.value())))
                self.axis_font_spin.setValue(int(graph.get("axis_label_font_px", self.axis_font_spin.value())))
                self.title_font_spin.setValue(int(graph.get("title_font_px", self.title_font_spin.value())))
            finally:
                self.remove_titles_chk.blockSignals(False)
                self.title_bold_chk.blockSignals(False)
                self.title_italic_chk.blockSignals(False)
                self.axis_bold_chk.blockSignals(False)
                self.axis_italic_chk.blockSignals(False)
                self.ticks_bold_chk.blockSignals(False)
                self.ticks_italic_chk.blockSignals(False)
                self.title_edit.blockSignals(False)
                self.font_combo.blockSignals(False)
                self.tick_font_spin.blockSignals(False)
                self.axis_font_spin.blockSignals(False)
                self.title_font_spin.blockSignals(False)

            # Analysis session restore (workspace, then one session, then legacy)
            self._analysis_session = None
            self._analysis_workspace = analysis_workspace.empty_workspace()
            self._max_intensity_state = None
            pending_open_max = False
            pending_open_analyzer = False
            pending_open_type_ii = False
            pending_warning = ""

            loaded_session = None
            loaded_ws = analysis_workspace.workspace_from_project_payload(meta.get("analysis_workspace"), arrays)
            if loaded_ws is None:
                loaded_session = analysis_session_from_project_payload(meta.get("analysis_session"), arrays)
                if loaded_session is None:
                    loaded_session = from_legacy_max_intensity(meta, arrays)
                if loaded_session is not None:
                    # A project from before named sessions: its session becomes A1.
                    loaded_ws = analysis_workspace.workspace_from_flat_session(loaded_session)
            if loaded_ws is not None and not analysis_workspace.is_empty(loaded_ws):
                self._analysis_workspace = loaded_ws
                loaded_session = analysis_workspace.flat_session_for(loaded_ws) or loaded_session

            if loaded_session is not None:
                current_shape = None
                if self.raw_data is not None:
                    try:
                        current_shape = (int(self.raw_data.shape[0]), int(self.raw_data.shape[1]))
                    except Exception:
                        current_shape = None

                ok, reason = validate_session_for_source(loaded_session, current_shape=current_shape)
                loaded_session = self._analysis_session_with_context(loaded_session)
                self._analysis_session = loaded_session
                self._max_intensity_state = self._session_to_legacy_max_state(loaded_session)

                if ok:
                    ui_block = dict((loaded_session or {}).get("ui") or {})
                    pending_open_max = bool(ui_block.get("restore_max_window", True))
                    pending_open_analyzer = bool(ui_block.get("restore_analyzer_window", False))
                    pending_open_type_ii = bool(ui_block.get("restore_type_ii_window", False))
                else:
                    pending_warning = tr("Analysis restore loaded with warning: {reason}").format(
                        reason=backend_text(reason)
                    )

            self._pending_analysis_restore = {
                "open_max": bool(pending_open_max),
                "open_analyzer": bool(pending_open_analyzer),
                "open_type_ii": bool(pending_open_type_ii),
                "warning": str(pending_warning or ""),
            }
            self._refresh_analysis_summary_panel()

            if self._rfi_dialog is not None:
                try:
                    self._rfi_dialog.enabled_chk.setChecked(bool(self._rfi_config.get("enabled", True)))
                    self._rfi_dialog.kernel_time_spin.setValue(int(self._rfi_config.get("kernel_time", 3)))
                    self._rfi_dialog.kernel_freq_spin.setValue(int(self._rfi_config.get("kernel_freq", 3)))
                    self._rfi_dialog.z_thresh_spin.setValue(float(self._rfi_config.get("channel_z_threshold", 6.0)))
                    self._rfi_dialog.percentile_spin.setValue(float(self._rfi_config.get("percentile_clip", 99.5)))
                    self._rfi_dialog.set_masked_channels(self._rfi_config.get("masked_channel_indices", []))
                except Exception:
                    pass

            # Redraw
            if self.raw_data is not None:
                data = self.noise_reduced_data if self.noise_reduced_data is not None else self.raw_data
                self.plot_data(data, title=self.current_plot_type, restore_view=meta.get("view"))
                self.graph_group.setEnabled(True)
                self._sync_toolbar_enabled_states()
                QTimer.singleShot(0, self._render_annotations)
                QTimer.singleShot(0, self._apply_pending_analysis_restore)
        finally:
            self._loading_project = False
            self._sync_project_actions()

    def save_project(self) -> bool:
        """Save every window's work to the current project (Ctrl+S anywhere)."""
        if not self._project_has_content():
            QMessageBox.information(
                self,
                tr("Save Project"),
                tr("There is nothing to save yet: load a FITS file, solar images or a GCS event first."),
            )
            return False

        if not getattr(self, "_project_path", None):
            return bool(self.save_project_as())
        return self._write_project_to(self._project_path, self._project_storage)

    def save_project_as(self) -> bool:
        if not self._project_has_content():
            QMessageBox.information(
                self,
                tr("Save Project"),
                tr("There is nothing to save yet: load a FITS file, solar images or a GCS event first."),
            )
            return False

        start_dir = ""
        if getattr(self, "_project_path", None):
            start_dir = os.path.dirname(self._project_path)
        elif getattr(self, "_fits_source_path", None):
            start_dir = os.path.dirname(self._fits_source_path)

        default_name = os.path.join(start_dir, self._project_default_filename()) if start_dir else self._project_default_filename()

        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Save Project As"),
            default_name,
            "e-CALLISTO Project (*.efaproj)",
        )
        if not path:
            return False
        if not path.lower().endswith(".efaproj"):
            path += ".efaproj"

        storage = self._project_storage
        if self._project_coordinator.has_images():
            choice = self._ask_project_storage(storage)
            if choice is None:
                return False
            storage = choice
        current = os.path.normcase(os.path.abspath(self._project_path)) if self._project_path else ""
        if os.path.normcase(os.path.abspath(path)) != current:
            # A copy gets its own identity, so the two never share an unpack folder.
            self._project_coordinator.new_project()
        return self._write_project_to(path, storage)

    def _ask_project_storage(self, current: str) -> str | None:
        """Link or Embed, with the embedded size; ``None`` when cancelled.

        Only asked by Save As, and only when the project holds solar or GCS
        images; the answer is stored in the file so Ctrl+S never asks again.
        """
        embed_bytes = self._project_coordinator.estimated_embed_bytes()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("Save Project As"))
        box.setText(tr("How should the project keep its images?"))
        box.setInformativeText(describe_storage_choice(0, embed_bytes))
        link_btn = box.addButton(tr("Link data (small)"), QMessageBox.AcceptRole)
        embed_btn = box.addButton(tr("Embed data (portable, ~{human_size})").format(human_size=human_size(embed_bytes)), QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(embed_btn if current == STORAGE_EMBED else link_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is link_btn:
            return STORAGE_LINK
        if clicked is embed_btn:
            return STORAGE_EMBED
        return None

    def _write_project_to(self, path: str, storage: str) -> bool:
        try:
            meta, arrays, files = self._project_coordinator.capture(storage)
        except Exception as e:
            QMessageBox.critical(self, tr("Save Project Failed"), tr("Could not save project:\n{error}").format(error=e))
            return False

        if files:
            ok = self._write_project_in_background(path, meta, arrays, files)
        else:
            # Link and radio-only saves are small: write them synchronously.
            try:
                write_project(path, meta=meta, arrays=arrays)
                ok = True
            except Exception as e:
                QMessageBox.critical(self, tr("Save Project Failed"), tr("Could not save project:\n{error}").format(error=e))
                ok = False
        if not ok:
            return False

        self._project_storage = storage
        self._set_project_clean(path)
        self.statusBar().showMessage(tr("Project saved: {file_name}").format(file_name=os.path.basename(path)), 5000)
        self._log_operation(f"Saved project: {os.path.basename(path)}")
        self._remember_recent_project(path)
        return True

    def _write_project_in_background(self, path: str, meta: dict, arrays: dict, files: dict) -> bool:
        """Stream embedded images into the project on a worker thread.

        A local event loop keeps the window responsive behind a progress dialog
        while the caller still gets a plain True/False: the close and
        "save before continuing?" prompts need to know whether it worked.
        """
        from PySide6.QtCore import QEventLoop

        dlg = QProgressDialog(tr("Embedding images in the project..."), tr("Cancel"), 0, 1000, self)
        dlg.setWindowTitle(tr("Save Project"))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setValue(0)

        loop = QEventLoop(self)
        listener = ProjectSaveListener(dlg, loop)  # lives on this (GUI) thread
        thread = QThread()  # never parented to a widget (thread-teardown rule)
        worker = ProjectSaveWorker(path, meta, arrays, files)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(listener.on_progress)
        worker.finished.connect(listener.on_finished)
        worker.failed.connect(listener.on_failed)
        worker.cancelled.connect(listener.on_cancelled)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.cancelled.connect(thread.quit)
        dlg.canceled.connect(worker.request_cancel)

        self._project_save_thread = thread
        self._project_save_worker = worker
        self._sync_project_actions()
        thread.start()
        dlg.show()
        if not listener.done():
            loop.exec()

        # Join before freeing the worker here; never deleteLater it on its thread.
        thread.quit()
        thread.wait()
        self._project_save_worker = None
        self._project_save_thread = None
        worker = None
        thread.deleteLater()
        dlg.close()
        self._sync_project_actions()

        if listener.cancelled:
            self.statusBar().showMessage(tr("Project save cancelled; the previous file was kept."), 5000)
            return False
        if not listener.ok:
            QMessageBox.critical(self, tr("Save Project Failed"), tr("Could not save project:\n{error}").format(error=listener.error))
            return False
        return True

    def open_project(self):
        if not self._maybe_prompt_save_dirty():
            return

        start_dir = ""
        if getattr(self, "_project_path", None):
            start_dir = os.path.dirname(self._project_path)
        elif getattr(self, "_fits_source_path", None):
            start_dir = os.path.dirname(self._fits_source_path)

        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Open Project"),
            start_dir,
            "e-CALLISTO Project (*.efaproj *.ecsolar);;e-CALLISTO Project (*.efaproj);;"
            "Legacy solar session (*.ecsolar)",
        )
        if not path:
            return

        self.open_project_path(path)

    def open_project_path(self, path) -> bool:
        """Load a project file; callers have already asked about unsaved changes.

        A legacy ``.ecsolar`` session is imported instead: it becomes an
        untitled, unsaved project holding only the solar part.
        """
        if is_legacy_solar_session_path(path):
            return self.import_legacy_solar_session_path(path)
        coordinator = self._project_coordinator
        try:
            payload = read_project(path, extract_dir=coordinator.extract_dir_for)
        except ProjectFormatError as e:
            QMessageBox.critical(self, tr("Open Project Failed"), str(e))
            return False
        except Exception as e:
            QMessageBox.critical(self, tr("Open Project Failed"), tr("Could not open project:\n{error}").format(error=e))
            return False

        restored = coordinator.apply(payload)
        self._target_events_after_restore()
        self._project_storage = project_storage(payload.meta)
        self._set_project_clean(path)
        self._report_unrestored_parts(tr("Open Project"))
        detail = ", ".join(restored) if restored else "empty"
        self.statusBar().showMessage(tr("Project loaded: {file_name} ({detail})").format(file_name=os.path.basename(path), detail=detail), 5000)
        self._log_operation(f"Loaded project: {os.path.basename(path)}")
        self._remember_recent_project(path)
        return True

    def _report_unrestored_parts(self, title: str) -> None:
        """Say which parts of the project just applied could not be read."""
        report = self._project_coordinator.failure_report()
        if not report:
            return
        QMessageBox.warning(
            self,
            title,
            tr("These parts could not be read and were left empty:\n\n{report}\n\nEverything else was restored.").format(report=report),
        )

    def import_legacy_solar_session_path(self, path) -> bool:
        """Import a v3.1 ``.ecsolar`` as an untitled project with only the solar part."""
        coordinator = self._project_coordinator
        coordinator.new_project()
        extract_dir = projects_cache_root() / coordinator.project_id / "legacy"
        try:
            result = import_legacy_solar_session(str(path), extract_dir=str(extract_dir))
        except SolarSessionError as e:
            QMessageBox.critical(self, tr("Import Solar Session Failed"), str(e))
            return False
        except Exception as e:
            QMessageBox.critical(self, tr("Import Solar Session Failed"), tr("Could not import the session:\n{error}").format(error=e))
            return False

        meta = dict(result.meta)
        meta["frame_paths"] = list(result.frame_paths)
        meta["storage"] = STORAGE_LINK
        payload = ProjectPayload(
            meta={
                "parts": {"radio": False, "solar": True},
                "project_id": coordinator.project_id,
                "solar": meta,
            },
            arrays={},
            files={},
        )
        coordinator.apply(payload)
        self._project_storage = STORAGE_LINK
        self._set_project_clean(None)
        # Untitled and dirty: the user is asked to save it as a project.
        self._project_dirty = True
        self._sync_project_actions()
        self.statusBar().showMessage(
            tr("Imported legacy solar session {file_name}; save it as a project (.efaproj).").format(file_name=os.path.basename(str(path))),
            8000,
        )
        self._log_operation(f"Imported legacy solar session: {os.path.basename(str(path))}")
        return True

    def _clear_radio_for_project(self) -> None:
        """Reset the main window to an empty spectrum for a project without radio data."""
        if getattr(self, "raw_data", None) is None and not getattr(self, "filename", ""):
            return
        self._apply_project_payload({}, {})
        self.raw_data = None
        self.noise_reduced_data = None
        try:
            self.canvas.figure.clear()
            self.canvas.draw_idle()
        except Exception:
            pass
        try:
            self.accel_canvas.clear()
        except Exception:
            pass
        try:
            self._sync_toolbar_enabled_states()
        except Exception:
            pass

    def _ensure_solar_window(self):
        """The Solar Image Analysis window, created and shown if needed (no time sync)."""
        try:
            alive = self._solar_data_analysis_window is not None
            if alive:
                _ = self._solar_data_analysis_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            try:
                from src.ui.solar.solar_data_analysis_window import SolarDataAnalysisWindow  # import here, not at top
            except Exception as exc:
                QMessageBox.critical(self, tr("Open Project"), tr("The Solar Image Analysis window could not be loaded:\n{error}").format(error=exc))
                return None
            self._solar_data_analysis_window = SolarDataAnalysisWindow(parent=self)
            self._project_coordinator.connect_window(self._solar_data_analysis_window)
        self._solar_data_analysis_window.show()
        self._solar_data_analysis_window.raise_()
        return self._solar_data_analysis_window

    def _ensure_gcs_window(self):
        """The one GCS fitting window, created and shown if needed."""
        from src.ui.gcs.gcs_fitting_window import GCSFittingWindow  # import here, not at top

        try:
            alive = self._gcs_window is not None
            if alive:
                _ = self._gcs_window.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._gcs_window = GCSFittingWindow(self, theme=self.theme)
            self._project_coordinator.connect_window(self._gcs_window)
        self._gcs_window.show()
        self._gcs_window.raise_()
        return self._gcs_window

    def open_fits_header_viewer(self):
        if getattr(self, "raw_data", None) is None:
            QMessageBox.information(self, tr("FITS Header"), tr("Load a FITS file first."))
            return

        hdr = getattr(self, "_fits_header0", None)
        if hdr is None:
            hdr = fits.Header()

        base = "fits"
        if getattr(self, "filename", ""):
            base = os.path.splitext(os.path.basename(self.filename))[0] or base
        default_name = f"{base}_header.txt"

        title = tr("FITS Header")
        if getattr(self, "filename", ""):
            title = tr("FITS Header — {filename}").format(filename=self.filename)

        self._fits_header_viewer = FitsHeaderViewerDialog(
            hdr,
            title=title,
            default_name=default_name,
            parent=self,
        )
        self._fits_header_viewer.show()

    def _confirm_close_during_update_download(self) -> bool:
        """Ask before closing stops an update download; True when closing may go on."""
        thread = getattr(self, "_update_download_thread", None)
        try:
            running = thread is not None and thread.isRunning()
        except RuntimeError:  # the thread object is already deleted
            running = False
        if not running:
            return True
        reply = QMessageBox.question(
            self,
            tr("Update Download"),
            tr("An update is still downloading.\n\n"
               "Closing the app stops the download and deletes the partial file.\n\n"
               "Stop the download and close?"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def closeEvent(self, event):
        # Before the save prompt, so keeping the download leaves nothing half done.
        if not self._confirm_close_during_update_download():
            event.ignore()
            return
        # An update asked about the project before it was started.
        if not self._closing_for_update and not self._maybe_prompt_save_dirty():
            event.ignore()
            return
        # Qt aborts the process if a QThread is destroyed while still running,
        # and the timeline probe runs unattended in the background.
        self._shutdown_timeline_threads()
        try:
            if self._sunpy_window is not None and hasattr(self._sunpy_window, "is_operation_running"):
                if bool(self._sunpy_window.is_operation_running()):
                    self.statusBar().showMessage(
                        tr("SunPy download is still running. Wait for completion before closing the app."),
                        6000,
                    )
                    event.ignore()
                    return
        except Exception:
            pass
        try:
            if self._solar_data_analysis_window is not None and hasattr(
                self._solar_data_analysis_window,
                "is_operation_running",
            ):
                if bool(self._solar_data_analysis_window.is_operation_running()):
                    self.statusBar().showMessage(
                        tr("Solar Image Analysis is still running. Wait for completion before closing the app."),
                        6000,
                    )
                    event.ignore()
                    return
        except Exception:
            pass
        running_threads = self._request_background_thread_shutdown()
        if running_threads:
            names = ", ".join(tr(name) for name in running_threads)
            self.statusBar().showMessage(
                tr("Waiting for background work to finish before closing: {names}.").format(names=names),
                6000,
            )
            event.ignore()
            return
        try:
            self.noise_smooth_timer.stop()
            self.noise_commit_timer.stop()
        except Exception:
            pass
        try:
            self._close_project_report_progress_dialog()
        except Exception:
            pass
        try:
            self._cancel_goes_overlay_request()
        except Exception:
            pass
        try:
            self._geomagnetic.shutdown()
            if self._geomagnetic_window is not None:
                self._geomagnetic_window.close()
        except Exception:
            pass
        try:
            self._event_context.shutdown()
        except Exception:
            pass
        try:
            if self._composer_window is not None:
                self._composer_window.close()
        except Exception:
            pass
        try:
            if self._shock_cme_window is not None:
                self._shock_cme_window.close()
        except Exception:
            pass
        try:
            # Its conversion thread is joined when it closes.
            if self._dialog_alive(self._image_import_dialog):
                self._image_import_dialog.close()
        except Exception:
            pass
        try:
            if self._cme_helper_client is not None:
                self._cme_helper_client.shutdown()
        except Exception:
            pass
        try:
            if self._batch_processing_dialog is not None:
                self._batch_processing_dialog.force_shutdown(timeout_ms=2000)
                self._batch_processing_dialog.close()
        except Exception:
            pass
        try:
            if self._multi_station_comparison_dialog is not None:
                self._multi_station_comparison_dialog.close()
        except Exception:
            pass
        try:
            if self._bug_report_dialog is not None:
                self._bug_report_dialog.close()
        except Exception:
            pass
        try:
            if self._citation_dialog is not None:
                self._citation_dialog.close()
        except Exception:
            pass
        try:
            if self._autosave_timer is not None:
                self._autosave_timer.stop()
        except Exception:
            pass
        try:
            self._close_analysis_windows()
        except Exception:
            pass
        try:
            if self._sunpy_window is not None:
                closed = bool(self._sunpy_window.close())
                if not closed:
                    self.statusBar().showMessage(
                        tr("SunPy window is busy and cannot be closed yet."),
                        6000,
                    )
                    event.ignore()
                    return
                self._sunpy_window.deleteLater()
                self._sunpy_window = None
        except Exception:
            pass
        try:
            if self._solar_data_analysis_window is not None:
                closed = bool(self._solar_data_analysis_window.close())
                if not closed:
                    self.statusBar().showMessage(
                        tr("Solar Image Analysis window is busy and cannot be closed yet."),
                        6000,
                    )
                    event.ignore()
                    return
                self._solar_data_analysis_window.deleteLater()
                self._solar_data_analysis_window = None
        except Exception:
            pass
        try:
            # The GCS window belongs to this project; its panels cancel and join
            # their downloads in its own closeEvent.
            if self._gcs_window is not None:
                self._gcs_window.close()
                self._gcs_window.deleteLater()
                self._gcs_window = None
        except Exception:
            pass
        try:
            self._ui_settings.setValue("runtime/clean_exit", True)
        except Exception:
            pass
        self._close_update_download_progress_dialog()
        super().closeEvent(event)

    def _request_background_thread_shutdown(self) -> list[str]:
        """Request worker cancellation and report threads that are still active."""
        for worker_name in (
            "_update_download_worker",
            "_project_report_worker",
            "_goes_overlay_worker",
        ):
            worker = getattr(self, worker_name, None)
            if worker is None or not hasattr(worker, "request_cancel"):
                continue
            try:
                worker.request_cancel()
            except Exception:
                pass

        active: list[str] = []
        for label, thread_name in (
            (QT_TRANSLATE_NOOP("", "update check"), "_update_thread"),
            (QT_TRANSLATE_NOOP("", "update download"), "_update_download_thread"),
            (QT_TRANSLATE_NOOP("", "project report"), "_project_report_thread"),
            (QT_TRANSLATE_NOOP("", "FITS import"), "_import_thread"),
            (QT_TRANSLATE_NOOP("", "comparison preparation"), "_comparison_thread"),
            (QT_TRANSLATE_NOOP("", "GOES overlay"), "_goes_overlay_thread"),
        ):
            thread = getattr(self, thread_name, None)
            if thread is None:
                continue
            try:
                thread.quit()
                if thread.isRunning() and not thread.wait(1000):
                    active.append(label)
            except RuntimeError:
                continue
            except Exception:
                active.append(label)
        return active

    def open_cme_viewer(self):
        from src.ui.cme.soho_lasco_viewer import CMEViewer  # import here, not at top
        try:
            alive = self._cme_viewer is not None
            if alive:
                _ = self._cme_viewer.windowTitle()
        except Exception:
            alive = False
        if not alive:
            self._cme_viewer = CMEViewer(parent=self, helper_client=self._cme_helper_client)
        self._cme_viewer.show()
        self._cme_viewer.raise_()
        self._cme_viewer.activateWindow()

        window = self._current_time_window_utc()
        if window and hasattr(self._cme_viewer, "set_target_datetime"):
            try:
                mid = window[0] + (window[1] - window[0]) / 2
                self._cme_viewer.set_target_datetime(mid, auto_search=True, auto_select_nearest=True)
            except Exception:
                pass
