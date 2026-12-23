"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import csv
import shutil
import threading
import traceback
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import QT_TRANSLATE_NOOP, QDateTime, QObject, QSettings, QStandardPaths, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDateTimeEdit,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSpinBox,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.backend.solar.data_products import (
    ARCHIVE_HELIOVIEWER_JP2,
    DEFAULT_JP2_MAX_PX,
    is_direct_archive,
    normalize_jp2_max_px,
)
from src.backend.solar.direct_archives import fetch_direct, find_latest_direct, load_jp2_frames, search_direct
from src.backend.solar.sunpy_analysis import summarize_map_roi, summarize_xrs_interval
from src.backend.solar.sunpy_archive import (
    DATA_KIND_MAP,
    DATA_KIND_TIMESERIES,
    SunPyFetchResult,
    SunPyLoadResult,
    SunPyQuerySpec,
    SunPySearchResult,
    configure_fetch_logging,
    fetch,
    fetch_via_jsoc,
    find_latest_search,
    get_fetch_log_path,
    load_downloaded,
    registry_detectors_for,
    registry_instruments_for,
    registry_lookup,
    registry_spacecraft_list,
    search,
)
from src.ui.common.gui_shared import fit_window_to_screen, pick_export_path
from src.ui.common.backend_texts import backend_text
from src.ui.common.i18n import joined, tr
from src.ui.solar.sunpy_plot_window import SunPyPlotWindow
from src.ui.widgets.responsive import flow_row
from src.version import APP_NAME, APP_ORG


def _get_theme():
    app = QApplication.instance()
    if not app:
        return None
    return app.property("theme_manager")


def _make_settings() -> QSettings:
    """Return the persistent settings store for the viewer.

    Wrapped in a module-level factory so tests can redirect it to an isolated
    location (the two-arg QSettings(org, app) constructor always uses the
    native backend, e.g. the Windows registry, which cannot be redirected).
    """
    return QSettings(APP_ORG, APP_NAME)


def _default_cache_dir() -> Path:
    app_data = str(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or "").strip()
    if not app_data:
        app_data = str(Path.home() / ".local" / "share" / "e-callisto-fits-analyzer")
    out = Path(app_data) / "sunpy_cache"
    out.mkdir(parents=True, exist_ok=True)
    return out


class SunPyWorker(QObject):
    progress = Signal(object, object)
    byte_progress = Signal(object)
    search_finished = Signal(object)
    load_finished = Signal(object, object)
    partial_warning = Signal(str)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(
        self,
        mode: str,
        *,
        query_spec: SunPyQuerySpec | None = None,
        search_result: SunPySearchResult | None = None,
        selected_rows: list[int] | None = None,
        cache_dir: str | Path | None = None,
        jsoc_email: str | None = None,
        prefer_jsoc: bool = False,
        jsoc_process: dict | None = None,
        jp2_max_px: int | None = None,
    ):
        super().__init__()
        self.mode = str(mode or "").strip().lower()
        self.query_spec = query_spec
        self.search_result = search_result
        self.selected_rows = list(selected_rows or [])
        self.cache_dir = Path(cache_dir).expanduser().resolve() if cache_dir else _default_cache_dir()
        self.jsoc_email = str(jsoc_email or "").strip()
        self.prefer_jsoc = bool(prefer_jsoc)
        self.jsoc_process = jsoc_process or None
        # Largest side JP2 frames are decoded to (None: the default size).
        self.jp2_max_px = jp2_max_px
        self._cancel_event = threading.Event()

    def cancel(self):
        self._cancel_event.set()

    @Slot()
    def run(self):
        try:
            if self.mode == "search":
                if self.query_spec is None:
                    raise ValueError("Search mode requires a query spec.")
                if is_direct_archive(getattr(self.query_spec, "archive", None)):
                    self.progress.emit(None, tr("Listing files..."))
                    result = search_direct(
                        self.query_spec,
                        progress_cb=self.progress.emit,
                        cancel_cb=self._cancel_event.is_set,
                    )
                else:
                    self.progress.emit(None, tr("Searching SunPy archives..."))
                    # For lagging archives (the SOHO instruments) an empty selected
                    # window falls back to the nearest available data, not nothing.
                    result = search(
                        self.query_spec,
                        allow_time_fallback=True,
                        progress_cb=self.progress.emit,
                        cancel_cb=self._cancel_event.is_set,
                    )
                if self._cancel_event.is_set():
                    self.cancelled.emit()
                    return
                self.progress.emit(100, tr("Found {count} candidate files.").format(count=len(result.rows)))
                self.search_finished.emit(result)
                return

            if self.mode == "find_latest":
                if self.query_spec is None:
                    raise ValueError("Find-latest mode requires a query spec.")
                self.progress.emit(None, tr("Scanning the archive for the latest available data..."))
                finder = (
                    find_latest_direct
                    if is_direct_archive(getattr(self.query_spec, "archive", None))
                    else find_latest_search
                )
                result = finder(
                    self.query_spec,
                    progress_cb=self.progress.emit,
                    cancel_cb=self._cancel_event.is_set,
                )
                if self._cancel_event.is_set():
                    self.cancelled.emit()
                    return
                if result is None or not result.rows:
                    self.failed.emit(
                        tr("No records were found in the archive within the look-back horizon.\n"
                           "The archive latency may exceed the search window, or this target has no data.")
                    )
                    return
                self.progress.emit(100, tr("Latest data located: {count} record(s).").format(count=len(result.rows)))
                self.search_finished.emit(result)
                return

            if self.mode == "fetch_load":
                if self.search_result is None:
                    raise ValueError("Fetch/load mode requires a search result.")
                self.progress.emit(2, tr("Preparing download session..."))
                fetch_result = self._run_fetch_load()
                if getattr(fetch_result, "cancelled", False) and not fetch_result.paths:
                    self.cancelled.emit()
                    return
                if getattr(fetch_result, "cancelled", False) and fetch_result.paths:
                    self.partial_warning.emit(
                        tr("Download was cancelled. Already downloaded files were kept in the cache and will be loaded.")
                    )
                if fetch_result.failed_count > 0:
                    details = "\n".join(fetch_result.errors[:8])
                    more = "" if fetch_result.failed_count <= 8 else "\n" + tr("...and {count} more.").format(count=fetch_result.failed_count - 8)
                    self.partial_warning.emit(
                        tr("Some downloads failed, but at least one file was retrieved.\n{details}{more}").format(details=details, more=more)
                    )
                if not fetch_result.paths:
                    details = "\n".join(fetch_result.errors[:6])
                    more = "" if fetch_result.failed_count <= 6 else "\n" + tr("...and {count} more.").format(count=fetch_result.failed_count - 6)
                    hint = tr(
                        "Try selecting fewer rows or increasing sample cadence for SDO/AIA "
                        "(for example 120s or 300s)."
                    )
                    raise RuntimeError(
                        "No files could be downloaded from the selected records.\n"
                        f"{hint}\n\nDownload errors:\n{details or '(No downloader details were returned.)'}{more}"
                    )

                load_result = self._load_fetched(list(fetch_result.paths))
                # Not 100%: the window still has to draw the frames. It
                # finishes the bar itself once they are on screen.
                self.progress.emit(97, tr("Preparing the display..."))
                self.load_finished.emit(fetch_result, load_result)
                return

            raise ValueError(f"Unknown worker mode '{self.mode}'.")
        except Exception:
            self.failed.emit(traceback.format_exc())

    # Bar bands of a download: search/prepare below 5, transfer 5-85, loading
    # the files 86-96, drawing them (done by the window) 97-100.
    LOAD_BAND = (86, 96)

    def _load_fetched(self, paths: list[str]) -> SunPyLoadResult:
        """Read the downloaded files, reporting each one inside the load band."""
        low, high = self.LOAD_BAND
        total = len(paths)
        self.progress.emit(low, tr("Loading {total} downloaded file(s)...").format(total=total))

        def _loading(done: int, count: int) -> None:
            value = low + int(round((high - low) * done / max(1, count)))
            self.progress.emit(value, tr("Loading frame {done} of {count}...").format(done=done, count=count))

        spec = self.search_result.spec
        if getattr(spec, "archive", None) == ARCHIVE_HELIOVIEWER_JP2:
            max_px = DEFAULT_JP2_MAX_PX if self.jp2_max_px is None else self.jp2_max_px
            return load_jp2_frames(paths, max_px=normalize_jp2_max_px(max_px), progress_cb=_loading)
        return load_downloaded(
            paths,
            data_kind=self.search_result.data_kind,
            instrument=spec.instrument,
            level=spec.level,
            progress_cb=_loading if self.search_result.data_kind == DATA_KIND_MAP else None,
        )

    def _run_fetch_load(self) -> SunPyFetchResult:
        """Download the selection, preferring the JSOC fast path with an
        automatic VSO fallback (fastest-source-first / racing)."""

        def _coarse(value, text):
            if value is None:
                self.progress.emit(None, text)
                return
            self.progress.emit(5 + int(max(0, min(100, int(value))) * 0.80), text)

        if is_direct_archive(getattr(self.search_result.spec, "archive", None)):
            return fetch_direct(
                self.search_result,
                self.cache_dir,
                selected_rows=self.selected_rows,
                progress_cb=_coarse,
                byte_progress_cb=self.byte_progress.emit,
                cancel_cb=self._cancel_event.is_set,
            )

        if self._should_try_jsoc():
            from src.backend.solar.jsoc_client import JsocError

            try:
                result = fetch_via_jsoc(
                    self.search_result,
                    self.cache_dir,
                    selected_rows=self.selected_rows,
                    email=self.jsoc_email,
                    process=self.jsoc_process,
                    progress_cb=_coarse,
                    byte_progress_cb=self.byte_progress.emit,
                    cancel_cb=self._cancel_event.is_set,
                    status_cb=lambda text: self.progress.emit(None, text),
                )
                if result.paths or getattr(result, "cancelled", False):
                    return result
                self.progress.emit(5, tr("JSOC returned no files; falling back to VSO..."))
            except JsocError as exc:
                self.progress.emit(5, tr("JSOC fast path unavailable ({error}); using VSO...").format(error=exc))
            except Exception as exc:  # noqa: BLE001 - never strand the user on JSOC
                self.progress.emit(5, tr("JSOC fast path failed ({error}); using VSO...").format(error=exc))

        # VSO path: per-file percentages through progress_cb, and the bytes in
        # flight (direct URLs chunk by chunk, Fido by watching the cache folder)
        # through byte_progress.
        return fetch(
            self.search_result,
            self.cache_dir,
            selected_rows=self.selected_rows,
            progress_cb=_coarse,
            byte_progress_cb=self.byte_progress.emit,
            cancel_cb=self._cancel_event.is_set,
        )

    def _should_try_jsoc(self) -> bool:
        if not (self.prefer_jsoc and self.jsoc_email):
            return False
        spec = getattr(self.search_result, "spec", None)
        if spec is None or getattr(self.search_result, "data_kind", "") != DATA_KIND_MAP:
            return False
        return str(getattr(spec, "spacecraft", "")).upper() == "SDO" and str(
            getattr(spec, "instrument", "")
        ).upper() in ("AIA", "HMI")


class SunPySolarViewer(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("SunPy Multi-Mission Solar Explorer v1.0"))
        fit_window_to_screen(self, 1220, 900)

        self.theme = _get_theme()
        if self.theme and hasattr(self.theme, "themeChanged"):
            self.theme.themeChanged.connect(self._on_theme_changed)

        self.cache_dir = _default_cache_dir()
        # Diagnostics log lives next to the cache root (<app_data>/sunpy_fetch.log).
        configure_fetch_logging(self.cache_dir.parent)
        self.settings = _make_settings()

        self._search_result: SunPySearchResult | None = None
        self._last_query_spec: SunPyQuerySpec | None = None
        self._loaded_result: SunPyLoadResult | None = None
        self._loaded_paths: list[str] = []
        self._failed_rows: list[int] = []
        self._map_frames: list[Any] = []
        self._current_map_data: np.ndarray | None = None
        self._map_roi_bounds: tuple[int, int, int, int] | None = None
        self._analysis_payload: dict[str, Any] = {}

        self._plot_window: SunPyPlotWindow | None = None
        self._active_thread: QThread | None = None
        self._active_worker: SunPyWorker | None = None
        self._busy = False
        self._close_blocked_notice_active = False
        self._progress_target = 0
        self._progress_value = 0
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(24)
        self._progress_timer.timeout.connect(self._tick_progress)

        self._build_ui()
        self._connect_signals()
        self._on_spacecraft_changed()
        self._restore_settings()
        self._update_cache_size_label()
        self.use_analyzer_btn.setEnabled(self._analyzer_main_window() is not None)

    def _build_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        query_group = QGroupBox(tr("Archive Query"))
        qlayout = QGridLayout(query_group)
        root.addWidget(query_group)

        self.spacecraft_combo = QComboBox()
        for item in registry_spacecraft_list():
            self.spacecraft_combo.addItem(item)

        self.instrument_combo = QComboBox()

        self.detector_label = QLabel(tr("Detector"))
        self.detector_combo = QComboBox()

        self.wavelength_label = QLabel(tr("Wavelength (A)"))
        self.wavelength_combo = QComboBox()
        self.wavelength_combo.setEditable(True)

        self.satellite_label = QLabel(tr("GOES Satellite"))
        self.satellite_combo = QComboBox()
        # sunpy 7.1's GOES dataretriever clients register satellites up to 18;
        # GOES-18 is the operational choice for current dates (16 retired 2025).
        for sat in (13, 14, 15, 16, 17, 18):
            self.satellite_combo.addItem(str(sat), userData=sat)
        self.satellite_combo.setCurrentText("18")

        # Processing level (currently GOES/SUVI only: L1b raw vs L2 composites).
        self.level_label = QLabel(tr("Level"))
        self.level_combo = QComboBox()
        self.level_combo.setToolTip(
            tr("GOES/SUVI processing level: '1b' (raw, full cadence) or '2' (science-ready composites).")
        )

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        start_default = now - timedelta(hours=2)
        self.start_dt_edit = QDateTimeEdit(QDateTime(start_default))
        self.end_dt_edit = QDateTimeEdit(QDateTime(now))
        for edit in (self.start_dt_edit, self.end_dt_edit):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")

        self.sample_seconds_spin = QSpinBox()
        self.sample_seconds_spin.setRange(0, 3600)
        self.sample_seconds_spin.setValue(60)
        self.sample_seconds_spin.setToolTip(tr("Sample cadence in seconds (0 = full archive cadence, slower)."))

        self.max_records_spin = QSpinBox()
        self.max_records_spin.setRange(1, 5000)
        self.max_records_spin.setValue(100)

        self.search_btn = QPushButton(tr("Search Archives"))
        self.retry_btn = QPushButton(tr("Retry Last Query"))
        self.retry_btn.setEnabled(False)
        self.open_cache_btn = QPushButton(tr("Open Cache Folder"))
        self.clear_cache_btn = QPushButton(tr("Clear Cache"))
        self.cache_size_label = QLabel(tr("Cache: 0 B"))
        self.cache_size_label.setToolTip(tr("Total size of downloaded files kept in the cache folder."))
        self.use_analyzer_btn = QPushButton(tr("Use Analyzer Time Window"))
        self.use_analyzer_btn.setToolTip(
            tr("Set the query time range from the spectrogram currently open in the main analyzer and search.")
        )

        row = 0
        qlayout.addWidget(QLabel(tr("Spacecraft")), row, 0)
        qlayout.addWidget(self.spacecraft_combo, row, 1)
        qlayout.addWidget(QLabel(tr("Instrument")), row, 2)
        qlayout.addWidget(self.instrument_combo, row, 3)
        qlayout.addWidget(self.detector_label, row, 4)
        qlayout.addWidget(self.detector_combo, row, 5)
        qlayout.addWidget(self.level_label, row, 6)
        qlayout.addWidget(self.level_combo, row, 7)

        row += 1
        qlayout.addWidget(self.wavelength_label, row, 0)
        qlayout.addWidget(self.wavelength_combo, row, 1)
        qlayout.addWidget(self.satellite_label, row, 2)
        qlayout.addWidget(self.satellite_combo, row, 3)
        qlayout.addWidget(QLabel(tr("Sample (s)")), row, 4)
        qlayout.addWidget(self.sample_seconds_spin, row, 5)

        row += 1
        qlayout.addWidget(QLabel(tr("Start (UTC)")), row, 0)
        qlayout.addWidget(self.start_dt_edit, row, 1)
        qlayout.addWidget(QLabel(tr("End (UTC)")), row, 2)
        qlayout.addWidget(self.end_dt_edit, row, 3)
        qlayout.addWidget(QLabel(tr("Max Records")), row, 4)
        qlayout.addWidget(self.max_records_spin, row, 5)
        for column in (1, 3, 5):
            qlayout.setColumnStretch(column, 1)

        row += 1
        self.search_btn.setProperty("primary", True)
        actions_row = flow_row(
            self.search_btn,
            self.retry_btn,
            self.use_analyzer_btn,
            self.open_cache_btn,
            self.clear_cache_btn,
            self.cache_size_label,
        )
        qlayout.addWidget(actions_row, row, 0, 1, 8)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        results_group = QGroupBox(tr("Search Results"))
        results_layout = QVBoxLayout(results_group)
        root.addWidget(results_group)

        self.results_table = QTableWidget(0, 8)
        self.results_table.setHorizontalHeaderLabels(
            [tr("Use"), tr("Start", "of a range"), tr("End"), tr("Source"), tr("Instrument"), tr("Provider"), tr("File ID"), tr("Size")]
        )
        self.results_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.results_table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.results_table.setColumnWidth(0, 44)
        self.results_table.setColumnWidth(1, 145)
        self.results_table.setColumnWidth(2, 145)
        self.results_table.setColumnWidth(3, 96)
        self.results_table.setColumnWidth(4, 96)
        self.results_table.setColumnWidth(5, 120)
        self.results_table.setColumnWidth(6, 460)
        self.results_table.setColumnWidth(7, 90)
        results_layout.addWidget(self.results_table)

        results_actions = QHBoxLayout()
        self.select_all_btn = QPushButton(tr("Select All"))
        self.clear_selection_btn = QPushButton(tr("Clear Selection"))
        self.retry_failed_btn = QPushButton(tr("Retry Failed"))
        self.retry_failed_btn.setEnabled(False)
        self.retry_failed_btn.setToolTip(tr("Re-download only the rows that failed in the last download."))
        self.stop_btn = QPushButton(tr("Stop", "button"))
        self.stop_btn.setEnabled(False)
        self.stop_btn.setToolTip(tr("Cancel the running search or download."))
        self.download_load_btn = QPushButton(tr("Download && Load Selected"))
        self.download_load_btn.setEnabled(False)
        results_actions.addWidget(self.select_all_btn)
        results_actions.addWidget(self.clear_selection_btn)
        results_actions.addWidget(self.retry_failed_btn)
        results_actions.addStretch(1)
        results_actions.addWidget(self.stop_btn)
        results_actions.addWidget(self.download_load_btn)
        results_layout.addLayout(results_actions)

        analysis_group = QGroupBox(tr("Analysis and Export"))
        analysis_layout = QVBoxLayout(analysis_group)
        root.addWidget(analysis_group, 1)

        actions_row = QHBoxLayout()
        self.open_plot_btn = QPushButton(tr("Open Plot Window"))
        self.open_plot_btn.setEnabled(False)
        self.save_files_btn = QPushButton(tr("Save Files As..."))
        self.save_files_btn.setEnabled(False)
        self.save_files_btn.setToolTip(tr("Copy the downloaded data files to a folder of your choice."))
        self.export_plot_btn = QPushButton(tr("Export Plot"))
        self.export_plot_btn.setEnabled(False)
        self.export_analysis_btn = QPushButton(tr("Export Analysis CSV"))
        self.export_analysis_btn.setEnabled(False)
        actions_row.addWidget(self.open_plot_btn)
        actions_row.addWidget(self.save_files_btn)
        actions_row.addStretch(1)
        actions_row.addWidget(self.export_plot_btn)
        actions_row.addWidget(self.export_analysis_btn)
        analysis_layout.addLayout(actions_row)

        self.analysis_text = QTextEdit()
        self.analysis_text.setReadOnly(True)
        analysis_layout.addWidget(self.analysis_text, 1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(tr("Ready."))

    def _connect_signals(self):
        self.spacecraft_combo.currentTextChanged.connect(self._on_spacecraft_changed)
        self.instrument_combo.currentTextChanged.connect(self._on_instrument_changed)
        self.detector_combo.currentTextChanged.connect(self._update_capability_widgets)
        self.search_btn.clicked.connect(self.search_archives)
        self.retry_btn.clicked.connect(self.retry_last_query)
        self.open_cache_btn.clicked.connect(self.open_cache_folder)
        self.clear_cache_btn.clicked.connect(self.clear_cache)
        self.use_analyzer_btn.clicked.connect(self.use_analyzer_time_window)
        self.select_all_btn.clicked.connect(self.select_all_rows)
        self.clear_selection_btn.clicked.connect(self.clear_all_rows)
        self.retry_failed_btn.clicked.connect(self.retry_failed_rows)
        self.stop_btn.clicked.connect(self.stop_active_operation)
        self.download_load_btn.clicked.connect(self.download_and_load_selected)
        self.open_plot_btn.clicked.connect(self.open_plot_window)
        self.save_files_btn.clicked.connect(self.save_files_as)
        self.export_plot_btn.clicked.connect(self.export_plot)
        self.export_analysis_btn.clicked.connect(self.export_analysis_csv)

    def _on_theme_changed(self, _dark: bool):
        if self._plot_window is not None:
            self._plot_window.theme = self.theme
            self._plot_window.apply_theme()

    def _set_busy(self, busy: bool, text: str = ""):
        self._busy = bool(busy)
        self.search_btn.setEnabled(not busy)
        self.download_load_btn.setEnabled((not busy) and bool(self._search_result and self._search_result.rows))
        self.retry_btn.setEnabled((not busy) and self._last_query_spec is not None)
        self.retry_failed_btn.setEnabled((not busy) and bool(self._failed_rows))
        self.clear_cache_btn.setEnabled(not busy)
        self.stop_btn.setEnabled(bool(busy))
        self.progress.setVisible(bool(busy))
        if busy:
            self.progress.setRange(0, 100)
            self._progress_value = 0
            self._progress_target = 0
            self.progress.setValue(0)
            if text:
                self.statusBar().showMessage(text)
        else:
            self._progress_timer.stop()

    def _tick_progress(self):
        if self.progress.maximum() <= 0:
            return
        target = int(max(0, min(100, self._progress_target)))
        current = int(max(0, min(100, self._progress_value)))
        if current >= target:
            self._progress_timer.stop()
            return

        delta = target - current
        step = max(1, min(10, int(round(delta * 0.35))))
        current = min(target, current + step)
        self._progress_value = current
        self.progress.setValue(current)

    def _on_spacecraft_changed(self):
        spacecraft = self.spacecraft_combo.currentText().strip().upper()
        self.instrument_combo.blockSignals(True)
        self.instrument_combo.clear()
        for instrument in registry_instruments_for(spacecraft):
            self.instrument_combo.addItem(instrument)
        self.instrument_combo.blockSignals(False)
        self._on_instrument_changed()

    def _set_wavelength_values(self, values: list[int], default_value: int):
        self.wavelength_combo.clear()
        for value in values:
            self.wavelength_combo.addItem(str(value))
        self.wavelength_combo.setCurrentText(str(default_value))

    def _on_instrument_changed(self):
        spacecraft = self.spacecraft_combo.currentText().strip().upper()
        instrument = self.instrument_combo.currentText().strip().upper()

        detectors = registry_detectors_for(spacecraft, instrument)
        prev_detector = self.detector_combo.currentText().strip().upper()
        self.detector_combo.blockSignals(True)
        self.detector_combo.clear()
        for detector in detectors:
            self.detector_combo.addItem(detector)
        if detectors:
            if prev_detector in detectors:
                self.detector_combo.setCurrentText(prev_detector)
            else:
                self.detector_combo.setCurrentIndex(0)
        self.detector_combo.blockSignals(False)

        self.detector_label.setVisible(bool(detectors))
        self.detector_combo.setVisible(bool(detectors))
        # Wavelength/level/satellite capabilities can differ per detector (e.g.
        # STEREO/SECCHI EUVI has passbands but COR1/COR2 do not), so resolve them
        # from the selected detector here and whenever the detector changes.
        self._update_capability_widgets()

    def _update_capability_widgets(self):
        """Show/populate the wavelength, satellite and level controls for the
        currently selected spacecraft/instrument/detector."""
        spacecraft = self.spacecraft_combo.currentText().strip().upper()
        instrument = self.instrument_combo.currentText().strip().upper()
        current_detector = (
            self.detector_combo.currentText().strip().upper()
            if self.detector_combo.count() > 0
            else None
        )
        entry = registry_lookup(spacecraft, instrument, current_detector)

        has_wavelength = bool(entry and entry.supports_wavelength)
        has_satellite = bool(entry and entry.supports_satellite)
        has_level = bool(entry and entry.supports_level)

        self.wavelength_label.setVisible(has_wavelength)
        self.wavelength_combo.setVisible(has_wavelength)
        self.satellite_label.setVisible(has_satellite)
        self.satellite_combo.setVisible(has_satellite)
        self.level_label.setVisible(has_level)
        self.level_combo.setVisible(has_level)

        if has_wavelength and entry is not None:
            values = [int(w) for w in entry.wavelengths]
            default = int(entry.default_wavelength) if entry.default_wavelength else (values[0] if values else 0)
            self._set_wavelength_values(values, default)
        if has_satellite and entry is not None and entry.default_satellite:
            self.satellite_combo.setCurrentText(str(int(entry.default_satellite)))
        if has_level and entry is not None:
            self.level_combo.blockSignals(True)
            self.level_combo.clear()
            for lvl in entry.levels:
                self.level_combo.addItem(str(lvl))
            if entry.default_level:
                self.level_combo.setCurrentText(str(entry.default_level))
            self.level_combo.blockSignals(False)

    def _build_query_spec(self) -> SunPyQuerySpec:
        start_dt = self.start_dt_edit.dateTime().toPython().replace(tzinfo=None)
        end_dt = self.end_dt_edit.dateTime().toPython().replace(tzinfo=None)

        spacecraft = self.spacecraft_combo.currentText().strip().upper()
        instrument = self.instrument_combo.currentText().strip().upper()

        detector = None
        wavelength = None
        satellite_number = None
        level = None

        if self.detector_combo.isVisible():
            detector = self.detector_combo.currentText().strip().upper()
        if self.wavelength_combo.isVisible():
            text = self.wavelength_combo.currentText().strip()
            wavelength = float(text) if text else None
        if self.satellite_combo.isVisible():
            satellite_number = int(self.satellite_combo.currentData())
        if self.level_combo.isVisible():
            level = self.level_combo.currentText().strip() or None

        sample_seconds = int(self.sample_seconds_spin.value() or 0)
        sample_value = sample_seconds if sample_seconds > 0 else None

        return SunPyQuerySpec(
            start_dt=start_dt,
            end_dt=end_dt,
            spacecraft=spacecraft,
            instrument=instrument,
            wavelength_angstrom=wavelength,
            detector=detector,
            satellite_number=satellite_number,
            sample_seconds=sample_value,
            max_records=int(self.max_records_spin.value()),
            level=level,
        )

    def _start_worker(self, worker: SunPyWorker):
        if self._active_thread is not None:
            QMessageBox.information(self, tr("SunPy"), tr("Another SunPy operation is still running."))
            return

        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_worker_progress)
        worker.failed.connect(self._on_worker_failed)
        worker.partial_warning.connect(self._on_partial_warning)
        worker.cancelled.connect(self._on_worker_cancelled)
        worker.search_finished.connect(self._on_search_finished)
        worker.load_finished.connect(self._on_load_finished)

        worker.failed.connect(thread.quit)
        worker.cancelled.connect(thread.quit)
        worker.search_finished.connect(thread.quit)
        worker.load_finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_worker_stopped)

        self._active_thread = thread
        self._active_worker = worker
        thread.start()

    def _on_worker_stopped(self):
        self._active_thread = None
        self._active_worker = None
        self._close_blocked_notice_active = False
        self._set_busy(False)

    def is_operation_running(self) -> bool:
        thread = self._active_thread
        if thread is None:
            return False
        try:
            return bool(thread.isRunning())
        except Exception:
            return True

    @Slot(object, object)
    def _on_worker_progress(self, value, text):
        if value is None:
            self.progress.setRange(0, 0)
            self._progress_timer.stop()
        else:
            if self.progress.maximum() <= 0:
                self.progress.setRange(0, 100)
                self.progress.setValue(max(0, min(100, int(self._progress_value))))
            self._progress_target = max(0, min(100, int(value)))
            if not self._progress_timer.isActive():
                self._progress_timer.start()
        if text:
            self.statusBar().showMessage(backend_text(text))

    @Slot(str)
    def _on_worker_failed(self, tb_text: str):
        self.statusBar().showMessage(tr("SunPy operation failed."), 5000)
        short = str(tb_text).strip().splitlines()[-1] if tb_text else tr("Unknown error")
        log_path = get_fetch_log_path()
        log_hint = "\n\n" + tr("Diagnostics log: {path}").format(path=log_path) if log_path else ""
        self.analysis_text.setPlainText(tr("Operation failed.") + "\n\n" + short + log_hint)
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle(tr("SunPy Error"))
        msg.setText(short)
        msg.setDetailedText((tb_text or "") + log_hint)
        msg.exec()

    @Slot(str)
    def _on_partial_warning(self, message: str):
        QMessageBox.warning(self, tr("Partial Download"), backend_text(message))

    @Slot()
    def _on_worker_cancelled(self):
        self.statusBar().showMessage(tr("Operation cancelled."), 5000)
        self.analysis_text.setPlainText(tr("Operation cancelled by user."))

    @Slot(object)
    def _on_search_finished(self, result_obj: object):
        result = result_obj if isinstance(result_obj, SunPySearchResult) else None
        if result is None:
            self._on_worker_failed(tr("Search worker returned an unexpected payload."))
            return

        self._search_result = result
        self._failed_rows = []
        self.retry_failed_btn.setEnabled(False)
        self._populate_results_table(result)
        self.download_load_btn.setEnabled(bool(result.rows))
        self.export_plot_btn.setEnabled(False)
        self.export_analysis_btn.setEnabled(False)

        if not result.rows:
            self.analysis_text.setPlainText(tr("No results found.\nTry a different time range or instrument setup."))
            self.statusBar().showMessage(tr("No archive matches found."), 5000)
            return

        notice = getattr(result, "notice", None)
        if notice:
            # The selected date was empty; nearest available data was substituted.
            self.statusBar().showMessage(notice, 8000)
            self.analysis_text.setPlainText(
                tr("{notice}\n\nSelect rows and click 'Download & Load Selected'.").format(notice=notice)
            )
        else:
            self.statusBar().showMessage(tr("Found {count} records.").format(count=len(result.rows)), 5000)
            self.analysis_text.setPlainText(tr("Search complete. Select rows and click 'Download & Load Selected'."))

    @Slot(object, object)
    def _on_load_finished(self, fetch_obj: object, load_obj: object):
        try:
            fetch_result = fetch_obj if isinstance(fetch_obj, SunPyFetchResult) else None
            load_result = load_obj if isinstance(load_obj, SunPyLoadResult) else None
            if fetch_result is None or load_result is None:
                self._on_worker_failed(tr("Fetch/load worker returned an unexpected payload."))
                return

            self._loaded_result = load_result
            self._loaded_paths = list(fetch_result.paths)
            self._failed_rows = list(getattr(fetch_result, "failed_rows", []))
            if load_result.data_kind == DATA_KIND_MAP:
                self._apply_loaded_map_result(load_result)
            elif load_result.data_kind == DATA_KIND_TIMESERIES:
                self._apply_loaded_timeseries_result(load_result)
            else:
                self._on_worker_failed(tr("Unsupported loaded data kind: {data_kind}").format(data_kind=load_result.data_kind))
                return

            msg = (
                tr("Loaded {count} file(s).")
                if fetch_result.failed_count == 0
                else tr("Loaded {count} file(s), with {failed} failures.")
            ).format(count=len(fetch_result.paths), failed=fetch_result.failed_count)
            self.statusBar().showMessage(msg, 6000)
            self.open_plot_btn.setEnabled(True)
            self.save_files_btn.setEnabled(bool(self._loaded_paths))
            self.export_plot_btn.setEnabled(True)
            self.export_analysis_btn.setEnabled(bool(self._analysis_payload))
            self.retry_failed_btn.setEnabled(bool(self._failed_rows))
            self._update_cache_size_label()
            self.open_plot_window()
        except Exception:
            self._on_worker_failed(traceback.format_exc())

    def _populate_results_table(self, result: SunPySearchResult):
        rows = result.rows
        self.results_table.setUpdatesEnabled(False)
        try:
            self.results_table.setRowCount(len(rows))
            for row_index, row in enumerate(rows):
                select_item = QTableWidgetItem("")
                select_item.setFlags(select_item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                select_item.setCheckState(Qt.Checked if row.selected else Qt.Unchecked)
                self.results_table.setItem(row_index, 0, select_item)

                self.results_table.setItem(row_index, 1, QTableWidgetItem(row.start.strftime("%Y-%m-%d %H:%M:%S")))
                self.results_table.setItem(row_index, 2, QTableWidgetItem(row.end.strftime("%Y-%m-%d %H:%M:%S")))
                self.results_table.setItem(row_index, 3, QTableWidgetItem(row.source))
                self.results_table.setItem(row_index, 4, QTableWidgetItem(row.instrument))
                self.results_table.setItem(row_index, 5, QTableWidgetItem(row.provider))
                self.results_table.setItem(row_index, 6, QTableWidgetItem(row.fileid))
                self.results_table.setItem(row_index, 7, QTableWidgetItem(row.size))
        finally:
            self.results_table.setUpdatesEnabled(True)

    def select_all_rows(self):
        for i in range(self.results_table.rowCount()):
            item = self.results_table.item(i, 0)
            if item is not None:
                item.setCheckState(Qt.Checked)

    def clear_all_rows(self):
        for i in range(self.results_table.rowCount()):
            item = self.results_table.item(i, 0)
            if item is not None:
                item.setCheckState(Qt.Unchecked)

    def _checked_rows(self) -> list[int]:
        checked: list[int] = []
        for i in range(self.results_table.rowCount()):
            item = self.results_table.item(i, 0)
            if item is not None and item.checkState() == Qt.Checked:
                checked.append(i)
        return checked

    def search_archives(self):
        try:
            spec = self._build_query_spec()
        except Exception as exc:
            QMessageBox.warning(self, tr("SunPy Query"), tr("Invalid query inputs: {error}").format(error=exc))
            return

        self._last_query_spec = spec
        self.retry_btn.setEnabled(True)
        self._set_busy(True, tr("Searching SunPy archives..."))
        self._start_worker(SunPyWorker("search", query_spec=spec))

    def retry_last_query(self):
        if self._last_query_spec is None:
            QMessageBox.information(self, tr("SunPy"), tr("No previous query is available."))
            return
        self._set_busy(True, tr("Retrying last query..."))
        self._start_worker(SunPyWorker("search", query_spec=self._last_query_spec))

    def download_and_load_selected(self):
        if self._search_result is None:
            QMessageBox.information(self, tr("SunPy"), tr("Run a search first."))
            return

        selected_rows = self._checked_rows()
        if not selected_rows:
            QMessageBox.information(self, tr("SunPy"), tr("Select at least one result row."))
            return

        self._set_busy(True, tr("Downloading selected rows..."))
        self._start_worker(
            SunPyWorker(
                "fetch_load",
                search_result=self._search_result,
                selected_rows=selected_rows,
                cache_dir=self.cache_dir,
            )
        )

    def retry_failed_rows(self):
        if self._search_result is None or not self._failed_rows:
            QMessageBox.information(self, tr("SunPy"), tr("There are no failed rows to retry."))
            return
        rows = [r for r in self._failed_rows if 0 <= r < len(self._search_result.rows)]
        if not rows:
            QMessageBox.information(self, tr("SunPy"), tr("There are no failed rows to retry."))
            return
        self._set_busy(True, tr("Retrying {count} failed row(s)...").format(count=len(rows)))
        self._start_worker(
            SunPyWorker(
                "fetch_load",
                search_result=self._search_result,
                selected_rows=rows,
                cache_dir=self.cache_dir,
            )
        )

    def stop_active_operation(self):
        worker = self._active_worker
        if worker is None or not self.is_operation_running():
            return
        try:
            worker.cancel()
        except Exception:
            return
        self.stop_btn.setEnabled(False)
        self.statusBar().showMessage(tr("Cancelling... (finishing the current item)"), 5000)

    def _ensure_plot_window(self) -> SunPyPlotWindow:
        if self._plot_window is None:
            self._plot_window = SunPyPlotWindow(theme=self.theme)
            self._plot_window.mapFrameChanged.connect(self._on_plot_frame_changed)
            self._plot_window.mapRoiChanged.connect(self._on_plot_roi_changed)
        return self._plot_window

    def open_plot_window(self):
        if self._plot_window is None:
            QMessageBox.information(self, tr("SunPy"), tr("No data loaded yet. Load data first."))
            return
        self._plot_window.show()
        self._plot_window.raise_()
        self._plot_window.activateWindow()

    def _apply_loaded_map_result(self, load_result: SunPyLoadResult):
        self._map_frames = self._extract_map_frames(load_result.maps_or_timeseries)
        if not self._map_frames:
            raise RuntimeError("No map frames were loaded from downloaded files.")

        self._map_roi_bounds = None
        self._current_map_data = None
        first = self._map_frames[0]
        query_spec = self._search_result.spec if self._search_result is not None else None
        metadata = {
            "observatory": self._safe_meta_text(getattr(first, "observatory", None)),
            "instrument": self._safe_meta_text(getattr(first, "instrument", None)),
            "detector": self._safe_meta_text(getattr(first, "detector", None)),
            "wavelength": self._safe_meta_text(getattr(first, "wavelength", None)),
            "date": self._safe_meta_text(getattr(first, "date", None)),
            "query_spacecraft": self._safe_meta_text(getattr(query_spec, "spacecraft", None)),
            "query_instrument": self._safe_meta_text(getattr(query_spec, "instrument", None)),
            "query_detector": self._safe_meta_text(getattr(query_spec, "detector", None)),
        }
        metadata.update({k: self._safe_meta_text(v) for k, v in (load_result.metadata or {}).items()})

        plot_window = self._ensure_plot_window()
        plot_window.set_map_frames(self._map_frames, metadata=metadata)
        self._sync_map_analysis_from_plot()

    def _extract_map_frames(self, loaded_obj: Any) -> list[Any]:
        maps_attr = getattr(loaded_obj, "maps", None)
        if maps_attr is not None:
            try:
                return list(maps_attr)
            except Exception:
                pass
        if isinstance(loaded_obj, (list, tuple)):
            return list(loaded_obj)
        return [loaded_obj]

    def _safe_meta_text(self, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, np.ndarray):
            if value.ndim == 0:
                try:
                    return str(value.item()).strip()
                except Exception:
                    return str(value).strip()
            return f"array(shape={value.shape})"
        if isinstance(value, (list, tuple, set)):
            preview = [self._safe_meta_text(v) for v in list(value)[:4]]
            preview = [x for x in preview if x]
            if not preview:
                return ""
            suffix = "..." if len(value) > 4 else ""
            return ", ".join(preview) + suffix
        try:
            return str(value).strip()
        except Exception:
            return repr(value)

    @Slot(int)
    def _on_plot_frame_changed(self, _frame_idx: int):
        self._sync_map_analysis_from_plot()

    @Slot(object)
    def _on_plot_roi_changed(self, bounds_obj: object):
        bounds = bounds_obj if isinstance(bounds_obj, tuple) else None
        self._map_roi_bounds = bounds
        if self._plot_window is not None and self._plot_window.current_map_data() is not None:
            self._current_map_data = self._plot_window.current_map_data()
        self._update_map_analysis()

    def _sync_map_analysis_from_plot(self):
        if self._plot_window is None:
            return
        current = self._plot_window.current_map_data()
        if current is None:
            return
        self._current_map_data = current
        self._map_roi_bounds = self._plot_window.current_roi_bounds()
        self._update_map_analysis()

    def _update_map_analysis(self):
        if self._current_map_data is None:
            return
        summary = summarize_map_roi(self._current_map_data, roi_bounds=self._map_roi_bounds)

        roi_text = QT_TRANSLATE_NOOP("", "Full frame")  # exported with the analysis
        if self._map_roi_bounds is not None:
            x0, x1, y0, y1 = self._map_roi_bounds
            roi_text = f"x=[{x0},{x1}], y=[{y0},{y1}]"

        lines = [
            tr("Map Analysis"),
            tr("ROI: {region}").format(region=tr(roi_text)),
            tr("Pixels: {count}").format(count=summary.n_pixels),
            tr("Min: {value:.6g}").format(value=summary.min),
            tr("Max: {value:.6g}").format(value=summary.max),
            tr("Mean: {value:.6g}").format(value=summary.mean),
            tr("Median: {value:.6g}").format(value=summary.median),
            tr("Std: {value:.6g}").format(value=summary.std),
            f"P95: {summary.p95:.6g}",
            f"P99: {summary.p99:.6g}",
        ]
        self.analysis_text.setPlainText(joined("\n", lines))
        self._analysis_payload = {
            "kind": "map",
            "roi": roi_text,
            **asdict(summary),
        }

    def _apply_loaded_timeseries_result(self, load_result: SunPyLoadResult):
        self._map_frames = []
        self._map_roi_bounds = None
        self._current_map_data = None

        ts = load_result.maps_or_timeseries
        to_dataframe = getattr(ts, "to_dataframe", None)
        if not callable(to_dataframe):
            raise RuntimeError("Loaded TimeSeries object does not provide to_dataframe().")
        frame = to_dataframe()
        if frame is None or len(frame) == 0:
            raise RuntimeError("Loaded TimeSeries object has no data.")

        numeric_cols = [str(c) for c in frame.columns if np.issubdtype(frame[c].dtype, np.number)]
        if not numeric_cols:
            raise RuntimeError("GOES/XRS TimeSeries has no numeric columns to plot.")

        short_col = self._pick_column(numeric_cols, preferred=("xrsa", "short", "0.5"))
        long_col = self._pick_column(numeric_cols, preferred=("xrsb", "long", "1.0", "8.0"))
        if short_col is None and long_col is None:
            short_col = numeric_cols[0]
        if short_col is None:
            short_col = long_col
        if long_col is None and len(numeric_cols) > 1:
            long_col = numeric_cols[1]

        times = list(frame.index.to_pydatetime())
        short_flux = np.asarray(frame[short_col], dtype=float) if short_col else None
        long_flux = np.asarray(frame[long_col], dtype=float) if long_col else None

        analysis_flux = long_flux if long_flux is not None else short_flux
        if analysis_flux is None:
            raise RuntimeError("No XRS flux channel is available for analysis.")
        summary = summarize_xrs_interval(analysis_flux, times=times)
        peak_time = summary.peak_time.strftime("%Y-%m-%d %H:%M:%S") if summary.peak_time else "N/A"
        lines = [
            tr("XRS Analysis"),
            tr("Samples: {count}").format(count=len(times)),
            tr("Short channel: {name}").format(name=short_col or "N/A"),
            tr("Long channel: {name}").format(name=long_col or "N/A"),
            tr("Peak flux: {value:.6e} W/m^2").format(value=summary.peak_flux),
            tr("Peak time: {time} UTC").format(time=peak_time),
            tr("Median flux: {value:.6e} W/m^2").format(value=summary.median_flux),
            tr("Rise time: {seconds:.1f} s").format(seconds=summary.rise_seconds),
            tr("Decay time: {seconds:.1f} s").format(seconds=summary.decay_seconds),
            tr("Flare class: {name}").format(name=summary.flare_class),
        ]
        self.analysis_text.setPlainText(joined("\n", lines))
        self._analysis_payload = {
            "kind": "timeseries",
            "samples": len(times),
            "short_channel": short_col or "",
            "long_channel": long_col or "",
            **asdict(summary),
            "peak_time": peak_time,
        }

        plot_window = self._ensure_plot_window()
        plot_window.set_timeseries(
            times,
            channels={"short": short_flux, "long": long_flux},
            metadata={
                "short_label": short_col or "",
                "long_label": long_col or "",
                "n_samples": len(times),
            },
        )

    def _pick_column(self, columns: list[str], preferred: tuple[str, ...]) -> str | None:
        for col in columns:
            lower = col.lower()
            if any(token in lower for token in preferred):
                return col
        return None

    def export_plot(self):
        if self._plot_window is None or not self._plot_window.has_plot_content():
            QMessageBox.information(self, tr("Export Plot"), tr("No plot is available yet."))
            return

        path, _ = pick_export_path(
            self,
            tr("Export Plot"),
            "sunpy_plot.png",
            "PNG (*.png);;PDF (*.pdf);;SVG (*.svg);;TIFF (*.tiff *.tif);;JPG (*.jpg *.jpeg)",
        )
        if not path:
            return
        try:
            self._plot_window.save_current_plot(path)
            self.statusBar().showMessage(tr("Plot saved: {path}").format(path=path), 5000)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Plot"), str(exc))

    def export_analysis_csv(self):
        if not self._analysis_payload:
            QMessageBox.information(self, tr("Export Analysis"), tr("No analysis is available yet."))
            return
        path, _ = pick_export_path(
            self,
            tr("Export Analysis"),
            "sunpy_analysis.csv",
            "CSV (*.csv)",
        )
        if not path:
            return
        try:
            keys = list(self._analysis_payload.keys())
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=keys)
                writer.writeheader()
                writer.writerow(self._analysis_payload)
            self.statusBar().showMessage(tr("Analysis saved: {path}").format(path=path), 5000)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Analysis"), str(exc))

    def open_cache_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.cache_dir)))

    def _cache_size_bytes(self) -> int:
        total = 0
        try:
            for path in Path(self.cache_dir).rglob("*"):
                if path.is_file():
                    try:
                        total += path.stat().st_size
                    except OSError:
                        continue
        except Exception:
            return 0
        return total

    @staticmethod
    def _format_size(num_bytes: int) -> str:
        size = float(max(0, int(num_bytes)))
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024.0 or unit == "TB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

    def _update_cache_size_label(self):
        self.cache_size_label.setText(tr("Cache: {format_size}").format(format_size=self._format_size(self._cache_size_bytes())))

    def clear_cache(self):
        if self._busy:
            QMessageBox.information(self, tr("SunPy"), tr("Cannot clear the cache while an operation is running."))
            return
        size_text = self._format_size(self._cache_size_bytes())
        reply = QMessageBox.question(
            self,
            tr("Clear Cache"),
            tr("Delete all downloaded files in the cache folder?\n\n{cache_dir}\n({size_text})").format(cache_dir=self.cache_dir, size_text=size_text),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        cache_path = Path(self.cache_dir)
        removed_errors = 0
        try:
            for child in cache_path.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
                except Exception:
                    removed_errors += 1
        except Exception:
            pass
        cache_path.mkdir(parents=True, exist_ok=True)
        self._update_cache_size_label()
        if removed_errors:
            self.statusBar().showMessage(
                tr("Cache cleared with {removed_errors} item(s) skipped (in use).").format(removed_errors=removed_errors), 6000
            )
        else:
            self.statusBar().showMessage(tr("Cache cleared."), 4000)

    def save_files_as(self):
        if not self._loaded_paths:
            QMessageBox.information(self, tr("Save Files"), tr("No downloaded files are available yet."))
            return
        target_dir = QFileDialog.getExistingDirectory(self, tr("Save Downloaded Files To Folder"))
        if not target_dir:
            return
        target = Path(target_dir)
        copied = 0
        errors = 0
        for src in self._loaded_paths:
            try:
                src_path = Path(src)
                if not src_path.is_file():
                    continue
                shutil.copy2(src_path, target / src_path.name)
                copied += 1
            except Exception:
                errors += 1
        if errors:
            self.statusBar().showMessage(tr("Copied {copied} file(s); {errors} failed.").format(copied=copied, errors=errors), 6000)
        else:
            self.statusBar().showMessage(tr("Copied {copied} file(s) to {target_dir}").format(copied=copied, target_dir=target_dir), 6000)

    def _save_settings(self):
        s = self.settings
        try:
            s.setValue("sunpy/spacecraft", self.spacecraft_combo.currentText())
            s.setValue("sunpy/instrument", self.instrument_combo.currentText())
            s.setValue("sunpy/detector", self.detector_combo.currentText())
            s.setValue("sunpy/wavelength", self.wavelength_combo.currentText())
            s.setValue("sunpy/satellite", self.satellite_combo.currentText())
            s.setValue("sunpy/sample_seconds", int(self.sample_seconds_spin.value()))
            s.setValue("sunpy/max_records", int(self.max_records_spin.value()))
            s.setValue("sunpy/geometry", self.saveGeometry())
        except Exception:
            pass

    def _restore_settings(self):
        s = self.settings
        try:
            spacecraft = s.value("sunpy/spacecraft", "")
            if spacecraft:
                idx = self.spacecraft_combo.findText(str(spacecraft))
                if idx >= 0:
                    self.spacecraft_combo.setCurrentIndex(idx)  # fires _on_spacecraft_changed
            instrument = s.value("sunpy/instrument", "")
            if instrument:
                idx = self.instrument_combo.findText(str(instrument))
                if idx >= 0:
                    self.instrument_combo.setCurrentIndex(idx)  # fires _on_instrument_changed
            detector = s.value("sunpy/detector", "")
            if detector:
                di = self.detector_combo.findText(str(detector))
                if di >= 0:
                    self.detector_combo.setCurrentIndex(di)
            wavelength = s.value("sunpy/wavelength", "")
            if wavelength:
                self.wavelength_combo.setCurrentText(str(wavelength))
            satellite = s.value("sunpy/satellite", "")
            if satellite:
                si = self.satellite_combo.findText(str(satellite))
                if si >= 0:
                    self.satellite_combo.setCurrentIndex(si)
            sample = s.value("sunpy/sample_seconds", None)
            if sample is not None:
                self.sample_seconds_spin.setValue(int(sample))
            maxrec = s.value("sunpy/max_records", None)
            if maxrec is not None:
                self.max_records_spin.setValue(int(maxrec))
            geometry = s.value("sunpy/geometry", None)
            if geometry is not None:
                self.restoreGeometry(geometry)
        except Exception:
            pass

    def _analyzer_main_window(self):
        """Return the parent analyzer window if it can supply a time window."""
        candidate = self.parent()
        if candidate is not None and hasattr(candidate, "_current_time_window_utc"):
            return candidate
        return None

    def use_analyzer_time_window(self):
        main_window = self._analyzer_main_window()
        if main_window is None:
            QMessageBox.information(
                self,
                tr("SunPy"),
                tr("Open this window from the main analyzer to use its time window."),
            )
            return
        try:
            window = main_window._current_time_window_utc()
        except Exception:
            window = None
        if not window:
            QMessageBox.information(
                self,
                tr("SunPy"),
                tr("No spectrogram time range is available. Load a file in the main analyzer first."),
            )
            return
        self.set_time_window(window[0], window[1], auto_query=True)

    def set_time_window(self, start_dt: datetime, end_dt: datetime, auto_query: bool = True) -> bool:
        try:
            if end_dt <= start_dt:
                self.statusBar().showMessage(tr("Sync skipped: End time must be after start time."), 4000)
                return False
            self.start_dt_edit.setDateTime(QDateTime(start_dt.replace(tzinfo=None)))
            self.end_dt_edit.setDateTime(QDateTime(end_dt.replace(tzinfo=None)))
            self.statusBar().showMessage(
                tr("Synced time window: {start_dt:%Y-%m-%d %H:%M:%S} - {end_dt:%Y-%m-%d %H:%M:%S} UTC").format(start_dt=start_dt, end_dt=end_dt),
                5000,
            )
            if auto_query:
                self.search_archives()
            return True
        except Exception as exc:
            self.statusBar().showMessage(tr("Sync failed: {error}").format(error=exc), 5000)
            return False

    def closeEvent(self, event):
        if self.is_operation_running():
            try:
                if self._active_thread is not None:
                    self._active_thread.quit()
                    self._active_thread.wait(250)
            except Exception:
                pass
            if self.is_operation_running():
                self.statusBar().showMessage(
                    tr("SunPy operation still running. Please wait for it to finish before closing."),
                    5000,
                )
                self._close_blocked_notice_active = True
                event.ignore()
                return
        try:
            if self._plot_window is not None:
                self._plot_window.close()
                self._plot_window.deleteLater()
                self._plot_window = None
        except Exception:
            pass
        # Cache is intentionally preserved between sessions; use "Clear Cache"
        # to remove downloaded files on demand.
        self._save_settings()
        super().closeEvent(event)
