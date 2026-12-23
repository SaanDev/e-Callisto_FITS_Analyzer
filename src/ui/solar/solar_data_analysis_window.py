"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import shutil
import threading
import traceback
from typing import Any, Mapping

import numpy as np
from matplotlib import colormaps as mpl_colormaps
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from PySide6.QtCore import QT_TRANSLATE_NOOP, QDateTime, QEasingCurve, QObject, QPropertyAnimation, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QSizePolicy,
    QWidget,
)

from src.backend.solar.solar_data_analysis import (
    AiaCompositeSpec,
    AiaMovieExportSpec,
    AiaRegion,
    CropBounds,
    apply_display_scale,
    finite_percentiles,
    subsample_for_statistics,
    crop_maps,
    detect_active_regions,
    export_movie,
    exposures_differ,
    extract_map_frames,
    extract_region_lightcurve,
    fetch_active_region_metadata,
    frame_exposure_time,
    frame_observation_time,
    label_regions_with_metadata,
    load_aia_maps_streaming,
    make_composite,
    make_magnetogram_composite,
    movie_frame_labels,
    movie_instrument_text,
    partition_frames_by_config,
    radio_euv_lag,
    write_cropped_fits,
)
from src.backend.solar.calibration_levels import (
    LevelOption,
    LevelResult,
    apply_level,
    detect_frame_level,
    find_level_option,
    levels_for_frame,
    requires_download,
)
from src.backend.solar.derotation import (
    MODE_LABELS as DEROTATION_MODE_LABELS,
    MODE_REPROJECT,
    MODE_TRACK,
    DerotationResult,
    DerotationSpec,
    derotate_region,
    supports_derotation,
)
from src.backend.services.download_manager import format_bytes, format_eta
from src.backend.solar.image_measure import ruler_measurement
from src.backend.session.project_session import STORAGE_EMBED, safe_member_name
from src.backend.session.solar_session import (
    deserialize_circle_fits,
    deserialize_circle_points,
    deserialize_picks,
    serialize_circle_fits,
    serialize_circle_points,
    serialize_picks,
    deserialize_pfss_state,
    serialize_pfss_state,
)
from src.backend.solar.surface_records import (
    deserialize_records,
    deserialize_shapes,
    serialize_records,
    serialize_shapes,
)
from src.backend.solar.solar_grid import (
    FRAME_DISPLAY_NAMES as SOLAR_FRAME_DISPLAY_NAMES,
    FRAME_KEYS as SOLAR_FRAME_KEYS,
    FRAME_LABELS as SOLAR_FRAME_LABELS,
    frame_key_from_display as solar_frame_key_from_display,
    graticule_arcsec,
    point_lonlat,
)
from src.backend.radio.instrument_profiles import (
    CORONAGRAPH,
    DISK_EUV,
    HELIOSPHERIC,
    MAGNETOGRAPH,
    UNKNOWN,
    classify_frame,
    classify_observable,
)
from src.backend.solar.hmi_vector_field import (
    VectorOverlayOptions,
    build_overlay_geometry,
    load_vector_frames,
    nearest_vector_frame,
    parse_trec_time,
    vector_display_frame,
)
from src.backend.solar.jsoc_client import (
    SIZE_BIN2,
    SIZE_BIN4,
    SIZE_CUTOUT,
    SIZE_FULL,
    JsocError,
    estimate_download,
    estimate_transfer_seconds,
    size_process,
)
from src.backend.solar.sunpy_archive import (
    DATA_KIND_MAP,
    SunPyFetchResult,
    SunPyLoadResult,
    SunPyQuerySpec,
    SunPySearchResult,
)
from src.backend.solar.data_products import (
    ARCHIVE_AIA_SYNOPTIC,
    ARCHIVE_HELIOVIEWER_JP2,
    ARCHIVE_SUNPY,
    DEFAULT_JP2_MAX_PX,
    JP2_MAX_PX_LABELS,
    JP2_MAX_PX_OPTIONS,
    JSOC_SIZES,
    PRODUCT_FITS_FULL,
    PRODUCT_FITS_REDUCED,
    PRODUCT_JP2,
    PRODUCT_LABELS,
    PRODUCTS,
    REDUCED_SIZES,
    SIZE_SYNOPTIC,
    archive_for,
    frame_bytes_estimate,
    is_direct_archive,
    normalize_jp2_max_px,
    products_for,
    reduced_sizes_for,
    unavailable_reason,
)
from src.backend.solar.helioviewer_jp2 import (
    NATIVE_SIZE_KEY,
    QUICKLOOK_NOTE,
    is_jp2_path,
    is_quicklook_frame,
    load_jp2_file,
)
from src.ui.downloads.download_queue_panel import DownloadProgressPanel
from src.ui.common.font_utils import preferred_monospace_font_family
from src.ui.common.gui_shared import fit_window_to_screen, pick_export_path, screen_available_geometry
from src.ui.common.backend_texts import backend_parts, backend_text
from src.ui.common.i18n import add_values, joined, select_value, tr
from src.ui.common.live_language import HINT
from src.ui.solar.sunpy_plot_window import SunPyPlotCanvas, _rgb_to_uint8
from src.ui.solar.sunpy_solar_viewer import SunPyWorker, _default_cache_dir, _get_theme
from src.ui.solar.solar_pfss_controls import PfssControlsMixin, PfssSolveWorker
from src.ui.widgets.collapsible_sections import (
    is_group_expanded,
    make_groups_collapsible,
    set_group_expanded,
)
from src.ui.widgets.responsive import FlowLayout, ResponsiveRow

SIDEBAR_SECTIONS_SETTINGS_KEY = "ui/sidebar_sections_solar"
#: What the movie and the viewer show. Projects save these English values.
MOVIE_CONTENTS = (
    QT_TRANSLATE_NOOP("", "Frames"),
    QT_TRANSLATE_NOOP("", "Running Difference"),
    QT_TRANSLATE_NOOP("", "Base Difference"),
)


# The solar image analysis window is a young, experimental feature; the title
# and About dialog flag it as a beta so users calibrate their expectations and
# know where to report problems.
SOLAR_WINDOW_VERSION = "v1.8"
_SOLAR_WINDOW_NAME = QT_TRANSLATE_NOOP("", "Solar Image Analysis (Experimental) {version}")
SOLAR_WINDOW_TITLE = _SOLAR_WINDOW_NAME.format(version=SOLAR_WINDOW_VERSION)
SOLAR_ISSUES_URL = "https://github.com/SaanDev/e-Callisto_FITS_Analyzer/issues"

AIA_WAVELENGTHS = (94, 131, 171, 193, 211, 304, 335, 1600, 1700)
AIA_COLORMAPS = tuple(f"sdoaia{value}" for value in AIA_WAVELENGTHS)
# Colormaps offered for the AIA 193 Sun layer: the AIA passband maps first.
AIA_SUN_COLORMAPS = (*AIA_COLORMAPS, "gray", "hot", "inferno", "magma", "plasma", "viridis", "cividis")
AIA_FULL_RESOLUTION = 1.0
AIA_HIGH_RES_WARN_ROWS = 8

# SDO/HMI line-of-sight observables, with the display colormap each one reads
# best in (magnetogram bipolar grey, continuum/Doppler in grey/diverging).
HMI_OBSERVABLES = (
    ("magnetogram", QT_TRANSLATE_NOOP("", "HMI Magnetogram")),
    ("continuum", QT_TRANSLATE_NOOP("", "HMI Continuum (Intensitygram)")),
    ("dopplergram", QT_TRANSLATE_NOOP("", "HMI Dopplergram")),
)
HMI_COLORMAPS = {"magnetogram": "hmimag", "continuum": "gray", "dopplergram": "RdBu_r"}
HMI_PRODUCT_CONTENT = {  # FITS CONTENT keyword -> product, to recolour loaded HMI frames
    "magnetogram": "magnetogram",
    "continuum intensity": "continuum",
    "continuum": "continuum",
    "dopplergram": "dopplergram",
}

# SOHO/EIT EUV disk imager. VSO-only (no JSOC fast path), selected per passband,
# and read best in SunPy's dedicated sohoeit* colormaps. The archive serves two
# products per observation (calibrated L1 and raw level-zero); the search layer
# collapses them to one frame each (see sunpy_archive._dedupe_eit_products).
EIT_WAVELENGTHS = (171, 195, 284, 304)

# SOHO/LASCO white-light coronagraphs. These are VSO-only (no JSOC fast path),
# have no EUV wavelength or HMI product, and read best in SunPy's dedicated
# soholasco2/3 colormaps. The detector string doubles as the observable value.
LASCO_DETECTORS = (
    ("C2", "SOHO/LASCO C2"),
    ("C3", "SOHO/LASCO C3"),
)
LASCO_COLORMAPS = {"C2": "soholasco2", "C3": "soholasco3"}

# The SOHO observables Helioviewer serves near-real-time quicklook browse imagery
# for. Both need it: LASCO's definitive FITS archive lags real time by months and
# EIT's calibrated Level 1 product by about a year.
HELIOVIEWER_OBSERVABLES = ("LASCO", "EIT")

# STEREO/SECCHI observables on both spacecraft (A still operating; B is historical,
# 2007-2014). Like LASCO these are VSO-only (no JSOC fast path). EUVI is an EUV
# disk imager selected per wavelength; COR1/COR2 are white-light coronagraphs and
# HI1/HI2 wide-field heliospheric imagers (no wavelength). The observable value is
# a (spacecraft, detector, wavelength_or_None) tuple.
STEREO_SPACECRAFT = (("STEREO_A", "STEREO-A"), ("STEREO_B", "STEREO-B"))
STEREO_EUVI_WAVELENGTHS = (171, 195, 284, 304)
STEREO_WHITE_LIGHT_DETECTORS = (("COR1", "COR1"), ("COR2", "COR2"), ("HI1", "HI1"), ("HI2", "HI2"))

# GOES/SUVI EUV passbands (GOES-16, Level 1b by default). Observable value is the
# wavelength; sunpy ships dedicated goes-rsuvi* colormaps.
SUVI_WAVELENGTHS = (94, 131, 171, 195, 284, 304)


def _secchi_colormap_name(detector: str | None, wavelength: Any | None) -> str:
    """Colormap for a STEREO/SECCHI detector (sunpy stereocor*/stereohi*/euvi*)."""
    det = str(detector or "").strip().upper()
    if det == "COR1":
        return "stereocor1"
    if det == "COR2":
        return "stereocor2"
    if det == "HI1":
        return "stereohi1"
    if det == "HI2":
        return "stereohi2"
    try:
        rounded = int(round(float(wavelength)))
    except (TypeError, ValueError):
        rounded = 195
    return f"euvi{rounded}" if rounded in STEREO_EUVI_WAVELENGTHS else "euvi195"


def _normalize_observable_data(data: Any) -> Any:
    """Comparable form of an observable-combo userData value.

    Sessions round-trip through JSON, which turns the userData tuples into lists
    (and SECCHI's is a *nested* tuple), so a saved selection can only be matched
    against the live combo once both sides are reduced to the same shape.
    Numbers are widened to float so 195 and 195.0 compare equal.
    """
    if isinstance(data, (tuple, list)):
        return [_normalize_observable_data(item) for item in data]
    if isinstance(data, bool) or data is None:
        return data
    if isinstance(data, (int, float)):
        return float(data)
    return data


def _eit_colormap_name(wavelength: Any | None) -> str:
    """Colormap for a SOHO/EIT passband (sunpy sohoeit*)."""
    try:
        rounded = int(round(float(wavelength)))
    except (TypeError, ValueError):
        rounded = 195
    return f"sohoeit{rounded}" if rounded in EIT_WAVELENGTHS else "sohoeit195"


def _suvi_colormap_name(wavelength: Any | None) -> str:
    """Colormap for a GOES/SUVI passband (sunpy goes-rsuvi*)."""
    try:
        rounded = int(round(float(wavelength)))
    except (TypeError, ValueError):
        rounded = 171
    return f"goes-rsuvi{rounded}" if rounded in SUVI_WAVELENGTHS else "goes-rsuvi171"


def populate_observable_combo(combo: Any) -> None:
    """Fill a QComboBox with every supported observable.

    userData is a tuple: ("AIA", wavelength_float), ("HMI", product_str),
    ("EIT", wavelength_float), ("LASCO", "C2"/"C3"),
    ("SECCHI", (spacecraft, detector, wavelength_or_None))
    or ("SUVI", wavelength_float). Shared by the main Data Source selector and
    the Compare Viewpoint dialog so both always offer the same missions.

    Sessions match the selection on this userData rather than on the combo
    position, so missions can be regrouped here without breaking saved files.
    """
    for value in AIA_WAVELENGTHS:
        combo.addItem(tr("AIA {value} A").format(value=value), userData=("AIA", float(value)))
    combo.insertSeparator(combo.count())
    for product, label in HMI_OBSERVABLES:
        combo.addItem(tr(label), userData=("HMI", product))
    combo.insertSeparator(combo.count())
    # SOHO: the EIT disk imager and the LASCO coronagraphs read together.
    for value in EIT_WAVELENGTHS:
        combo.addItem(tr("SOHO/EIT {value} A").format(value=value), userData=("EIT", float(value)))
    for detector, label in LASCO_DETECTORS:
        combo.addItem(label, userData=("LASCO", detector))
    combo.insertSeparator(combo.count())
    for sc_code, sc_label in STEREO_SPACECRAFT:
        for wl in STEREO_EUVI_WAVELENGTHS:
            combo.addItem(tr("{sc_label}/EUVI {wl} A").format(sc_label=sc_label, wl=wl), userData=("SECCHI", (sc_code, "EUVI", float(wl))))
        for det_code, det_label in STEREO_WHITE_LIGHT_DETECTORS:
            combo.addItem(f"{sc_label}/{det_label}", userData=("SECCHI", (sc_code, det_code, None)))
    combo.insertSeparator(combo.count())
    for wl in SUVI_WAVELENGTHS:
        combo.addItem(tr("GOES/SUVI {wl} A").format(wl=wl), userData=("SUVI", float(wl)))


def default_colormap_for_observable(instrument: str, value: Any) -> str:
    """The colormap an observable reads best in, for the same userData tuples
    :func:`populate_observable_combo` produces. Used to seed a new overlay layer
    so a stack looks right before the user touches anything."""
    key = str(instrument or "").strip().upper()
    if key == "AIA":
        try:
            rounded = int(round(float(value)))
        except (TypeError, ValueError):
            rounded = 193
        return f"sdoaia{rounded}" if rounded in AIA_WAVELENGTHS else "sdoaia193"
    if key == "HMI":
        return HMI_COLORMAPS.get(str(value), "gray")
    if key == "EIT":
        return _eit_colormap_name(value)
    if key == "LASCO":
        return LASCO_COLORMAPS.get(str(value).upper(), "soholasco2")
    if key == "SECCHI":
        detector, wavelength = None, None
        if isinstance(value, (tuple, list)) and len(value) >= 3:
            detector, wavelength = value[1], value[2]
        return _secchi_colormap_name(detector, wavelength)
    if key == "SUVI":
        return _suvi_colormap_name(value)
    return "inferno"


class SolarMetadataWorker(QObject):
    progress = Signal(object, object)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, start_dt: datetime, end_dt: datetime):
        super().__init__()
        self.start_dt = start_dt
        self.end_dt = end_dt

    @Slot()
    def run(self):
        try:
            self.progress.emit(None, tr("Fetching HEK/SRS active-region metadata..."))
            metadata = fetch_active_region_metadata(self.start_dt, self.end_dt)
            self.progress.emit(100, tr("Fetched {count} metadata region(s).").format(count=len(metadata)))
            self.finished.emit(metadata)
        except Exception:
            self.failed.emit(traceback.format_exc())


def _imageio_ffmpeg_available() -> bool:
    try:
        import imageio_ffmpeg  # noqa: F401

        return True
    except Exception:
        return False


class MovieExportWorker(QObject):
    """Renders and writes a movie off the UI thread, streaming one frame at a
    time so full-resolution exports stay responsive and memory-light."""

    export_progress = Signal(int, int)  # done, total
    finished = Signal(str)              # output path
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, frames: list[Any], spec: AiaMovieExportSpec):
        super().__init__()
        self._frames = list(frames)
        self._spec = spec
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    @Slot()
    def run(self):
        try:
            export_movie(
                self._frames,
                self._spec,
                progress_cb=lambda done, total: self.export_progress.emit(int(done), int(total)),
                cancel_cb=self._cancel.is_set,
            )
            if self._cancel.is_set():
                self.cancelled.emit()
            else:
                self.finished.emit(str(self._spec.path))
        except Exception:
            self.failed.emit(traceback.format_exc())


class _LazyRgbFrame:
    """A movie frame whose RGB pixels are produced when the exporter reads them.

    Composite movies are blended frame by frame inside the export worker rather
    than all at once on the UI thread. Carries the base frame's metadata so the
    exporter and the captions treat it like the frame it stands for.
    """

    def __init__(self, render: Any, index: int, source: Any):
        self._render = render
        self._index = int(index)
        self.meta = dict(getattr(source, "meta", None) or {})
        for attr in ("observatory", "instrument", "detector", "wavelength", "date", "nickname"):
            setattr(self, attr, getattr(source, attr, ""))

    @property
    def data(self) -> np.ndarray:
        return self._render(self._index)


class CompositeBuildWorker(QObject):
    """Downloads and reprojects overlay layers off the UI thread.

    The whole pipeline lives in one worker — search, fetch, load, reproject —
    because the stages are strictly sequential per layer and a single worker
    keeps cancellation and progress reporting in one place. Reprojection alone
    runs seconds per frame, so this must never touch the render path.

    Emits ``finished(stack, warnings)`` where ``stack`` is a
    :class:`LayerStack`: the layers as reprojected data for every base frame,
    blended when drawn so the view's colormap, clip, scale, filter and
    difference mode keep applying. Layers that fail (no archive data, unusable
    WCS) are dropped with a warning rather than aborting the build: a partial
    composite is still worth looking at.
    """

    progress = Signal(object, object)      # percent-or-None, status text
    build_progress = Signal(int, int)      # done, total
    finished = Signal(object, object)      # LayerStack, list[str]
    failed = Signal(str)
    cancelled = Signal()

    # Ceiling on how many files one layer may download and reproject. A full-disk
    # AIA frame is 4096x4096 (~67 MB as float32), so an uncapped series is
    # gigabytes; a composite only needs enough frames to follow the event, and
    # the selection is thinned evenly across the loaded time range.
    MAX_LAYER_FILES = 48

    # JP2 layers are decoded at most this size. Inside a LASCO C2 occulter the
    # Sun is ~160 px across, so 1024 px still oversamples it several times.
    JP2_LAYER_MAX_PX = 1024

    def __init__(
        self,
        base_frames: list[Any],
        layer_specs: list[Any],
        *,
        window_minutes: int = 30,
        cache_dir: Any = None,
    ):
        super().__init__()
        self._base_frames = list(base_frames)
        self._layer_specs = list(layer_specs)
        self._window_minutes = max(1, int(window_minutes))
        self._cache_dir = cache_dir
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _rows_for_times(rows: list[Any], targets: list[Any], *, limit: int = 48) -> list[int]:
        """Row indexes nearest each base time, de-duplicated and capped.

        Bounds the download to at most one file per base frame instead of the
        whole search result, which for a fast cadence would be hundreds. The
        ``limit`` then caps it again and thins the selection evenly across the
        time range: a full-disk AIA frame is ~67 MB, so an uncapped series is
        gigabytes of downloads and memory for a composite that only needs enough
        frames to follow the event.
        """
        picked: list[int] = []
        seen: set[int] = set()
        for when in targets:
            if not isinstance(when, datetime):
                continue
            best, best_gap = None, float("inf")
            for i, row in enumerate(rows):
                start = getattr(row, "start", None)
                if not isinstance(start, datetime):
                    continue
                gap = abs((start - when).total_seconds())
                if gap < best_gap:
                    best, best_gap = i, gap
            if best is not None and best not in seen:
                seen.add(best)
                picked.append(best)
        picked = picked or list(range(min(len(rows), 8)))
        if limit and len(picked) > int(limit):
            # Thin evenly so the kept frames still span the whole time range.
            step = len(picked) / float(limit)
            picked = [picked[int(i * step)] for i in range(int(limit))]
        return picked

    # Instrument operating ranges, so an overlay that could never have data is
    # explained rather than reported as a bare "no records found".
    _MISSION_SPAN = {
        "AIA": (datetime(2010, 5, 1), None, QT_TRANSLATE_NOOP("", "SDO launched February 2010")),
        "HMI": (datetime(2010, 5, 1), None, QT_TRANSLATE_NOOP("", "SDO launched February 2010")),
        "SUVI": (datetime(2017, 6, 1), None, QT_TRANSLATE_NOOP("", "GOES-16 SUVI became operational in 2017")),
        "SECCHI": (datetime(2006, 12, 1), None, QT_TRANSLATE_NOOP("", "STEREO launched October 2006")),
        "EIT": (datetime(1996, 1, 1), None, QT_TRANSLATE_NOOP("", "SOHO launched December 1995")),
        "LASCO": (datetime(1996, 1, 1), None, QT_TRANSLATE_NOOP("", "SOHO launched December 1995")),
    }

    def _no_records_message(self, spec: Any, dated: list[datetime]) -> str:
        """Explain an empty layer search in terms the user can act on."""
        first, last = min(dated), max(dated)
        span = self._MISSION_SPAN.get(str(spec.instrument or "").upper())
        if span is not None:
            start, end, note = span
            if start is not None and last < start:
                return tr(
                    "{label} has no data for {first:%Y-%m-%d}: {note}, so it was "
                    "not observing then.\nThe loaded frames are from "
                    "{first:%Y-%m-%d %H:%M} to {last:%H:%M} UT — pick an instrument that "
                    "was operating at that time."
                ).format(label=spec.label, first=first, last=last, note=tr(note))
            if end is not None and first > end:
                return tr("{label} stopped observing before {first:%Y-%m-%d} ({note}).").format(
                    label=spec.label, first=first, note=tr(note))
        detail = tr("STEREO-B has returned no data since 2014.") if (
            isinstance(spec.value, (tuple, list)) and "STEREO_B" in str(spec.value)
        ) else ""
        message = tr(
            "No {label} records within ±{minutes} min of the loaded frames "
            "({first:%Y-%m-%d %H:%M} to {last:%H:%M} UT).\n"
            "Widen the time-match window, or pick an instrument that was observing then."
        ).format(label=spec.label, minutes=self._window_minutes, first=first, last=last)
        return (message + " " + detail).strip()

    @staticmethod
    def _header_time(path: str) -> datetime | None:
        """Observation time straight from a FITS header, without loading pixels.

        Time-matching needs every candidate frame's timestamp, but building a
        sunpy Map for each one just to read its date would pull the whole series
        into memory — the pixels are only needed for the handful of frames that
        actually get matched.
        """
        from astropy.io import fits

        try:
            header = fits.getheader(path)
        except Exception:
            return None
        for key in ("date-obs", "date_obs", "t_obs", "date"):
            value = header.get(key)
            if not value:
                continue
            text = str(value).strip().replace("/", "-")
            # LASCO splits the timestamp across DATE-OBS and TIME-OBS.
            if len(text) <= 10 and header.get("time-obs"):
                text = f"{text}T{str(header.get('time-obs')).strip()}"
            try:
                return datetime.fromisoformat(text.replace("Z", ""))
            except ValueError:
                continue
        return None

    def _layer_sources(self, spec: Any, base_times: list[Any]) -> tuple[list[str], list[Any]]:
        """Search and download one layer, returning cached paths and their times.

        Deliberately does not load pixels. A full-disk AIA frame is 4096x4096
        (~67 MB as float32); materialising one per base frame exhausted memory
        and the OS killed the process. Only matched frames are loaded, one at a
        time, in :meth:`_run`.
        """
        from src.backend.solar.sunpy_archive import build_spec_for_observable, fetch, search

        dated = [t for t in base_times if isinstance(t, datetime)]
        if not dated:
            raise RuntimeError("The loaded frames carry no observation times to match against.")
        if str(getattr(spec, "source", "fits") or "fits") == "jp2":
            return self._jp2_layer_sources(spec, dated)
        margin = timedelta(minutes=self._window_minutes)
        query = build_spec_for_observable(
            spec.instrument, spec.value, min(dated) - margin, max(dated) + margin,
            max_records=max(24, min(self.MAX_LAYER_FILES * 3, len(dated) * 2)),
        )

        self.progress.emit(None, tr("Searching {label}…").format(label=spec.label))
        # allow_time_fallback is deliberately off. It exists so a LASCO search in
        # an empty window can jump to the nearest available data, which is right
        # for picking a series to look at but wrong for an overlay: a layer from
        # another date silently mis-registers against the base. Better to report
        # the gap than to composite unrelated images.
        result = search(query, allow_time_fallback=False, cancel_cb=self._cancel.is_set)
        rows = list(getattr(result, "rows", []) or [])
        if not rows:
            raise RuntimeError(self._no_records_message(spec, dated))

        selected = self._rows_for_times(rows, dated, limit=self.MAX_LAYER_FILES)
        self.progress.emit(
            None, tr("Downloading {label} ({count} of {count2} record(s))…").format(label=spec.label, count=len(selected), count2=len(rows))
        )
        fetched = fetch(
            result, self._cache_dir, selected_rows=selected, cancel_cb=self._cancel.is_set
        )
        paths = list(getattr(fetched, "paths", None) or [])
        if not paths:
            raise RuntimeError(tr("No {label} files could be downloaded.").format(label=spec.label))
        return paths, [self._header_time(p) for p in paths]

    def _jp2_layer_sources(self, spec: Any, dated: list[datetime]) -> tuple[list[str], list[Any]]:
        """A layer from Helioviewer's JP2 archive: list, pick one per base frame, download.

        The listing carries every frame's exact time, so nothing has to be
        opened to time-match.
        """
        from src.backend.solar.data_products import ARCHIVE_HELIOVIEWER_JP2
        from src.backend.solar.direct_archives import fetch_direct, search_jp2
        from src.backend.solar.sunpy_archive import build_spec_for_observable

        margin = timedelta(minutes=self._window_minutes)
        query = replace(
            build_spec_for_observable(
                spec.instrument, spec.value, min(dated) - margin, max(dated) + margin, max_records=100_000
            ),
            sample_seconds=None,
            archive=ARCHIVE_HELIOVIEWER_JP2,
        )
        self.progress.emit(None, tr("Listing {label} frames on Helioviewer…").format(label=spec.label))
        result = search_jp2(query, cancel_cb=self._cancel.is_set)
        rows = list(result.rows or [])
        if not rows:
            raise RuntimeError(self._no_records_message(spec, dated))
        selected = self._rows_for_times(rows, dated, limit=self.MAX_LAYER_FILES)
        self.progress.emit(
            None, tr("Downloading {label} ({count} JP2 frame(s) from Helioviewer)…").format(label=spec.label, count=len(selected))
        )
        fetched = fetch_direct(result, self._cache_dir, selected, cancel_cb=self._cancel.is_set)
        paths = list(fetched.paths or [])
        if not paths:
            detail = f" ({fetched.errors[0]})" if fetched.errors else ""
            raise RuntimeError(tr("No {label} JP2 frames could be downloaded{detail}.").format(label=spec.label, detail=detail))
        when_by_name = {item.filename: item.when for item in result.raw_response or []}
        return paths, [when_by_name.get(Path(path).name) for path in paths]

    def _load_one_layer_frame(self, path: str, spec: Any) -> Any:
        """Build a single sunpy Map for one layer file."""
        from src.backend.solar.solar_data_analysis import extract_map_frames
        from src.backend.solar.sunpy_archive import DATA_KIND_MAP, load_downloaded

        if is_jp2_path(path):
            return load_jp2_file(path, max_px=self.JP2_LAYER_MAX_PX)

        loaded = load_downloaded(
            [path], DATA_KIND_MAP, instrument=str(spec.instrument or "")
        )
        frames = extract_map_frames(getattr(loaded, "maps_or_timeseries", None))
        if not frames:
            raise RuntimeError(f"{Path(path).name} produced no loadable frame.")
        return frames[0]

    @staticmethod
    def _frame_geometry(frame: Any) -> tuple:
        """``(sun_centre_px, pixels_per_solar_radius)`` for one base frame.

        Per frame, not per series: a summed LASCO frame has half the plate scale
        of a full-resolution one, so a shared value would put every layer
        boundary at the wrong radius.
        """
        import numpy as _np

        from src.backend.solar.coronagraph import solar_center_from_meta
        from src.backend.solar.coronagraph_composite import rsun_pixels

        shape = _np.asarray(getattr(frame, "data")).shape
        return (
            solar_center_from_meta(getattr(frame, "meta", None), data_shape=shape),
            rsun_pixels(frame, shape),
        )

    @staticmethod
    def _geometry_key(frame: Any) -> tuple:
        """Identity of a frame's pixel grid and pointing.

        LASCO series routinely interleave full-resolution frames with on-board
        summed ones — 1024x1024 at 11.9"/px next to 512x512 at 23.8"/px on the
        same day. Those cannot share a reprojection target or a radial mask, so
        base frames are grouped by this key and each group is handled on its own
        grid.
        """
        import numpy as _np

        meta = getattr(frame, "meta", None) or {}

        def _get(*keys):
            for key in keys:
                try:
                    if key in meta:
                        return round(float(meta[key]), 4)
                except Exception:
                    continue
            return None

        shape = tuple(_np.asarray(getattr(frame, "data")).shape[:2])
        return (shape, _get("cdelt1", "CDELT1"), _get("crpix1", "CRPIX1"), _get("crpix2", "CRPIX2"))

    @classmethod
    def _reproject_layer(cls, source: Any, target: Any, spec: Any, screen: str) -> Any:
        """``source`` reprojected onto ``target``'s grid, as a :class:`LayerPlane`.

        Pixels beyond the layer's outer edge are discarded by the blend, so a
        layer that only reaches a few solar radii (the AIA Sun in a LASCO C2
        occulter spans ~360 of 1024 px) is reprojected onto just the box around
        that edge — reprojection cost follows the number of output pixels — and
        only that box is kept. Targets that cannot be cut (no world
        coordinates to cut by) are reprojected whole.
        """
        import astropy.units as u
        import numpy as _np

        from src.backend.solar.coronagraph_composite import LayerPlane
        from src.backend.solar.multiview import reproject_map_to

        shape = _np.asarray(getattr(target, "data")).shape[:2]
        box = None
        try:
            (cx, cy), rsun_px = cls._frame_geometry(target)
            _inner, outer = spec.resolved_fov()
            reach = (float(outer) + float(spec.feather_rsun)) * float(rsun_px) + 3.0
            x0, x1 = max(0, int(cx - reach)), min(shape[1], int(cx + reach) + 1)
            y0, y1 = max(0, int(cy - reach)), min(shape[0], int(cy + reach) + 1)
            if (x1 - x0) * (y1 - y0) < 0.6 * shape[0] * shape[1] and x1 > x0 and y1 > y0:
                box = (x0, x1, y0, y1)
        except Exception:
            box = None
        if box is not None and hasattr(target, "submap"):
            x0, x1, y0, y1 = box
            try:
                sub = target.submap([x0, y0] * u.pix, top_right=[x1 - 1, y1 - 1] * u.pix)
                part = _np.asarray(
                    getattr(reproject_map_to(source, sub, screen=screen), "data"), dtype=_np.float32
                )
                # Where the submap starts in the full grid: its reference pixel
                # moved by exactly the offset of its first pixel.
                dx = int(round(float(target.wcs.wcs.crpix[0]) - float(sub.wcs.wcs.crpix[0])))
                dy = int(round(float(target.wcs.wcs.crpix[1]) - float(sub.wcs.wcs.crpix[1])))
                h = max(0, min(part.shape[0], shape[0] - dy))
                w = max(0, min(part.shape[1], shape[1] - dx))
                return LayerPlane(_np.ascontiguousarray(part[:h, :w]), dy, dx)
            except (AttributeError, ValueError, TypeError):
                pass
        reprojected = reproject_map_to(source, target, screen=screen)
        return LayerPlane(_np.asarray(getattr(reprojected, "data"), dtype=_np.float32), 0, 0)

    @Slot()
    def run(self):
        from src.backend.solar.lasco_ingest import quiet_lasco_metadata_noise

        # LASCO headers carry no observer or solar-radius keywords, so sunpy
        # re-announces both on every reprojection. Reported once in the notes
        # below instead of once per frame per layer.
        with quiet_lasco_metadata_noise():
            self._run()

    def _run(self):
        try:
            import numpy as _np

            from src.backend.solar.coronagraph_composite import (
                LayerStack,
                default_fov_rsun,
                match_layer_frames,
                radial_alpha_mask,
            )
            from src.backend.solar.multiview import observer_separation_deg
            from src.backend.solar.solar_data_analysis import frame_observation_time

            base_frames = self._base_frames
            if not base_frames:
                raise RuntimeError("Load a coronagraph series before building a composite.")
            base_times = [frame_observation_time(f) for f in base_frames]
            warnings: list[str] = []

            # SOHO/LASCO level-0.5 headers carry no observer keywords, so every
            # reprojection makes sunpy re-announce that it is assuming an
            # Earth-based observer. Say it once, here, instead of once per frame
            # per layer: SOHO sits at L1 (~0.99 AU), so the assumption costs
            # about 1% in plate scale, which overlay registration tolerates.
            base_meta = getattr(base_frames[0], "meta", None) or {}
            if not any(k in base_meta for k in ("dsun_obs", "DSUN_OBS")):
                warnings.append(tr(
                    "The base frames carry no observer position (normal for SOHO/LASCO); "
                    "an Earth-based observer was assumed, which is accurate to about 1%."
                ))

            # Group base frames by pixel grid. A mixed series (full-resolution
            # and on-board summed LASCO frames together) needs one reprojection
            # target and one radial mask per grid, not one for the whole series.
            geometry: dict[tuple, list[int]] = {}
            for index, frame in enumerate(base_frames):
                geometry.setdefault(self._geometry_key(frame), []).append(index)
            geometry_of = {i: key for key, idxs in geometry.items() for i in idxs}
            representative = {key: idxs[0] for key, idxs in geometry.items()}
            if len(geometry) > 1:
                sizes = ", ".join(
                    f"{key[0][1]}x{key[0][0]}" for key in sorted(geometry, key=lambda k: -len(geometry[k]))
                )
                warnings.append(
                    tr("The loaded series mixes {count} image geometries ({sizes}); each is composited on its own grid.")
                    .format(count=len(geometry), sizes=sizes)
                )

            # --- per layer: download, time-match, reproject -------------------
            # Reprojection is keyed by (base geometry, layer frame) so a slower
            # layer cadence and a uniform base series both stay at one
            # reprojection per distinct pairing.
            built_specs: list[Any] = []
            built_planes: list[dict[tuple, Any]] = []
            built_keys: list[list[Any]] = []
            for spec in self._layer_specs:
                if not spec.enabled:
                    continue
                if self._cancel.is_set():
                    self.cancelled.emit()
                    return
                try:
                    paths, layer_times = self._layer_sources(spec, base_times)
                except Exception as exc:
                    warnings.append(f"{spec.label}: {exc}")
                    continue

                matches = match_layer_frames(
                    base_times, layer_times, max_gap_seconds=self._window_minutes * 60.0
                )
                if all(index is None for index in matches):
                    warnings.append(
                        tr("{label}: downloaded {count} frame(s), but none fell within "
                           "±{minutes} min of any loaded frame — widen the time-match window.")
                        .format(label=spec.label, count=len(paths), minutes=self._window_minutes)
                    )
                    continue

                screen = spec.resolved_screen()
                # Group the work by source frame so each file is read from disk
                # once, reprojected onto every base geometry that needs it, and
                # released before the next one is opened. Holding the whole layer
                # series in memory is what previously exhausted RAM.
                needed: dict[int, list[tuple]] = {}
                for i, index in enumerate(matches):
                    if index is not None:
                        needed.setdefault(index, [])
                        if geometry_of[i] not in needed[index]:
                            needed[index].append(geometry_of[i])
                planes: dict[tuple, Any] = {}
                for done, index in enumerate(sorted(needed), start=1):
                    if self._cancel.is_set():
                        self.cancelled.emit()
                        return
                    self.progress.emit(
                        None, tr("Reprojecting {label} ({done}/{count})…").format(label=spec.label, done=done, count=len(needed))
                    )
                    source = None
                    try:
                        source = self._load_one_layer_frame(paths[index], spec)
                        for geom in needed[index]:
                            target = base_frames[representative[geom]]
                            plane = self._reproject_layer(source, target, spec, screen)
                            if not _np.isfinite(plane.data).any():
                                warnings.append(
                                    tr("{label} frame {index}: no overlap with the base field of view.")
                                    .format(label=spec.label, index=index)
                                )
                                continue
                            planes[(geom, index)] = plane
                    except Exception as exc:
                        warnings.append(tr("{label} frame {index}: reprojection failed ({error}).").format(
                            label=spec.label, index=index, error=exc))
                    finally:
                        # Drop the full-resolution source before opening the next.
                        del source
                    self.build_progress.emit(done, len(needed))
                if not planes:
                    warnings.append(tr("{label}: no frame could be placed onto the base view.").format(label=spec.label))
                    continue

                # How much of this layer's own field of view actually carries
                # data once reprojected. A large observer separation means only
                # the part of the Sun both spacecraft can see survives, so the
                # layer shows up as a crescent rather than a full disk — correct,
                # but baffling unless it is stated.
                sample_geom, sample_index = next(iter(sorted(planes)))
                sample = planes[(sample_geom, sample_index)]
                (cx, cy), rsun_s = self._frame_geometry(base_frames[representative[sample_geom]])
                # Coverage of the instrument's own field of view: a layer may be
                # allowed to reach further (the AIA Sun reaches out to the
                # occulter), which says nothing about how much of it survived.
                inner, outer = spec.resolved_fov()
                own_outer = min(outer, default_fov_rsun(spec.instrument, spec.value)[1])
                band = radial_alpha_mask(
                    sample.data.shape[:2],
                    (cx - sample.x0, cy - sample.y0),
                    rsun_s,
                    inner_rsun=inner,
                    outer_rsun=own_outer,
                    feather_rsun=spec.feather_rsun,
                ) > 0
                if band.any():
                    coverage = float(_np.isfinite(sample.data[band]).mean())
                    if coverage < 0.6:
                        try:
                            separation = observer_separation_deg(
                                self._load_one_layer_frame(paths[sample_index], spec),
                                base_frames[0],
                            )
                            why = tr("The observers are {angle:.0f}° apart, and only the region both "
                                     "spacecraft can see survives the reprojection.").format(angle=separation)
                        except Exception:
                            why = tr("The observers are far apart, and only the region both "
                                     "spacecraft can see survives the reprojection.")
                        warnings.append(
                            tr("{label}: only {coverage:.0%} of its field of view overlaps the "
                               "base view, so it appears as a partial disk.").format(label=spec.label, coverage=coverage)
                            + " " + why
                        )
                built_specs.append(spec)
                built_planes.append(planes)
                built_keys.append(
                    [
                        (geometry_of[i], index) if index is not None and (geometry_of[i], index) in planes else None
                        for i, index in enumerate(matches)
                    ]
                )

            # Centre and solar radius are per frame: a summed frame has half the
            # pixel scale of a full-resolution one, so sharing a mask would put
            # every layer boundary at the wrong radius.
            geometry_cache = {
                key: self._frame_geometry(base_frames[idxs[0]])
                for key, idxs in geometry.items()
            }
            stack = LayerStack(
                specs=built_specs,
                planes=built_planes,
                keys=built_keys,
                centers=[tuple(geometry_cache[geometry_of[i]][0]) for i in range(len(base_frames))],
                rsun_px=[float(geometry_cache[geometry_of[i]][1]) for i in range(len(base_frames))],
                shapes=[tuple(_np.asarray(getattr(f, "data")).shape[:2]) for f in base_frames],
            )
            skipped = sum(1 for keys in built_keys for key in keys if key is None)
            if skipped:
                warnings.append(
                    tr("{count} frame-layer pairing(s) had no matching overlay image; "
                       "those frames show the base view alone.").format(count=skipped)
                )
            self.finished.emit(stack, warnings)
        except Exception:
            self.failed.emit(traceback.format_exc())


class MapLoadWorker(QObject):
    """Loads local AIA FITS off the UI thread, one file at a time, so uploading
    a large set of high-resolution frames does not freeze the window. JP2
    quicklooks are decoded at most ``jp2_max_px`` per side."""

    load_progress = Signal(int, int)            # done, total
    finished = Signal(object, object, object)   # frames, paths, metadata
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, paths: list[str], *, jp2_max_px: int | None = None):
        super().__init__()
        self._paths = list(paths)
        self._jp2_max_px = jp2_max_px
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    @Slot()
    def run(self):
        try:
            # The decode size only concerns JP2 files.
            extra = {}
            if any(is_jp2_path(path) for path in self._paths):
                extra["jp2_max_px"] = self._jp2_max_px
            frame_set = load_aia_maps_streaming(
                self._paths,
                progress_cb=lambda done, total: self.load_progress.emit(int(done), int(total)),
                cancel_cb=self._cancel.is_set,
                **extra,
            )
            if self._cancel.is_set():
                self.cancelled.emit()
            else:
                self.finished.emit(
                    list(frame_set.maps), list(frame_set.paths), dict(frame_set.metadata)
                )
        except Exception:
            self.failed.emit(traceback.format_exc())


def _has_world_coordinates(frame: Any) -> bool:
    """Whether ``frame`` is a real sunpy map rather than a derived array.

    Both features in this pipeline need one: aiapy's registration reads the WCS
    to build the level-1.5 grid, and derotation needs the observer and
    coordinate frame to compute where the region has turned to. The plain
    rectangle crop produces ``AiaArrayMap``, which has neither, so operations
    are refused with an explanation instead of failing halfway through.
    """
    return supports_derotation(frame)


class CalibrationLevelWorker(QObject):
    """Re-derives the loaded frames at a different processing level.

    Registration is not cheap — about 1.3 s per 4096x4096 AIA frame — so a
    sequence of any size would freeze the window if this ran inline. The
    pointing-table lookup it does first is a network call, which is the other
    reason this belongs off the UI thread.
    """

    progress = Signal(object, object)   # value 0-100 (or None), text
    finished = Signal(object)          # LevelResult
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, frames: list[Any], level: str, *, base_level: str | None = None):
        super().__init__()
        self._frames = list(frames)
        self._level = str(level)
        self._base_level = base_level
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    @Slot()
    def run(self):
        try:
            result = apply_level(
                self._frames,
                self._level,
                base_level=self._base_level,
                progress_cb=lambda done, total: self.progress.emit(
                    int(done * 100 / max(total, 1)),
                    tr("Applying level {level} to frame {done}/{total}...").format(level=self._level, done=done, total=total),
                ),
                cancel_cb=self._cancel.is_set,
            )
            if result.cancelled:
                self.cancelled.emit()
            else:
                self.finished.emit(result)
        except Exception:
            self.failed.emit(traceback.format_exc())


class DerotationWorker(QObject):
    """Cuts the selected region out of every frame, following solar rotation.

    Track mode is fast enough to run inline, but both modes go through the
    worker so there is one code path and a cancel button that always works.
    """

    progress = Signal(object, object)   # value 0-100 (or None), text
    finished = Signal(object)          # DerotationResult
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, frames: list[Any], spec: DerotationSpec):
        super().__init__()
        self._frames = list(frames)
        self._spec = spec
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    @Slot()
    def run(self):
        try:
            result = derotate_region(
                self._frames,
                self._spec,
                progress_cb=lambda done, total: self.progress.emit(
                    int(done * 100 / max(total, 1)),
                    tr("Derotating frame {done}/{total}...").format(done=done, total=total),
                ),
                cancel_cb=self._cancel.is_set,
            )
            if result.cancelled:
                self.cancelled.emit()
            else:
                self.finished.emit(result)
        except Exception:
            self.failed.emit(traceback.format_exc())


class VectorFieldLoadWorker(QObject):
    """Loads local hmi.B_720s segment FITS off the UI thread and assembles
    them into vector-field time steps."""

    progress = Signal(object, object)  # value 0-100 (or None), text
    finished = Signal(object)          # list[HmiVectorFrame]
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, paths: list[str]):
        super().__init__()
        self._paths = list(paths)
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    @Slot()
    def run(self):
        try:
            frames = load_vector_frames(
                self._paths,
                progress_cb=lambda done, total: self.progress.emit(
                    int(done * 100 / max(total, 1)),
                    tr("Loading vector segment {done}/{total}...").format(done=done, total=total),
                ),
                cancel_cb=self._cancel.is_set,
            )
            if self._cancel.is_set() or not frames:
                self.cancelled.emit()
            else:
                self.finished.emit(frames)
        except Exception:
            self.failed.emit(traceback.format_exc())


class VectorFieldDownloadWorker(QObject):
    """Downloads the hmi.B_720s vector segments via the JSOC fast path and
    loads them into vector-field frames, entirely off the UI thread."""

    progress = Signal(object, object)  # value 0-100 (or None), text
    byte_progress = Signal(object)     # DownloadManager aggregate
    finished = Signal(object)          # list[HmiVectorFrame]
    no_records = Signal(object)        # newest available T_REC text ('' if unknown)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        *,
        start_dt: datetime,
        end_dt: datetime,
        cadence_seconds: int,
        email: str,
        cache_dir: Path,
    ):
        super().__init__()
        self._start_dt = start_dt
        self._end_dt = end_dt
        self._cadence = int(cadence_seconds)
        self._email = str(email)
        self._cache_dir = Path(cache_dir)
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    @Slot()
    def run(self):
        try:
            from src.backend.services.download_manager import DownloadItem, DownloadManager
            from src.backend.solar.jsoc_client import JsocEmptyRecordSetError, export_hmi_vector_urls

            self.progress.emit(2, tr("Resolving hmi.B_720s vector segments via JSOC..."))
            try:
                export = export_hmi_vector_urls(
                    start=self._start_dt,
                    end=self._end_dt,
                    email=self._email,
                    cadence_seconds=self._cadence,
                )
            except JsocEmptyRecordSetError as exc:
                # Not a failure of the app: the window simply has no vector
                # records (yet). Let the UI offer the newest available data.
                self.no_records.emit(str(getattr(exc, "latest_trec", "") or ""))
                return
            if self._cancel.is_set():
                self.cancelled.emit()
                return

            self._cache_dir.mkdir(parents=True, exist_ok=True)
            # Every record exports one URL per segment, all with the same
            # record id — name local files record + segment so a full time
            # step never collides and the cache stays deterministic.
            items = []
            used_names: set[str] = set()
            for index, entry in enumerate(export.urls):
                segment_name = Path(str(entry.url).split("?", 1)[0]).name or str(entry.filename or "")
                record_part = re.sub(r"[^A-Za-z0-9._-]+", "_", str(entry.record or "")).strip("_.")
                name = f"{record_part}.{segment_name}" if record_part else segment_name
                if not name:
                    name = f"hmi_vector_{index:04d}.fits"
                candidate = name
                suffix = 1
                while candidate in used_names:
                    candidate = f"{suffix}_{name}"
                    suffix += 1
                used_names.add(candidate)
                items.append(
                    DownloadItem(
                        url=entry.url,
                        dest=self._cache_dir / candidate,
                        expected_size=entry.size,
                        record_id=entry.record,
                        label=segment_name,
                    )
                )

            manager = DownloadManager(max_concurrent=4, progress_interval=0.2)
            result = manager.download(
                items, progress_cb=self.byte_progress.emit, cancel_cb=self._cancel.is_set
            )
            if self._cancel.is_set() or result.cancelled:
                self.cancelled.emit()
                return
            if not result.paths:
                detail = f"\n{result.errors[0]}" if result.errors else ""
                raise RuntimeError("No hmi.B_720s segment files could be downloaded." + detail)

            self.progress.emit(86, tr("Assembling vector field time steps..."))
            frames = load_vector_frames(
                result.paths,
                progress_cb=lambda done, total: self.progress.emit(
                    86 + int(done * 13 / max(total, 1)),
                    tr("Reading vector segment {done}/{total}...").format(done=done, total=total),
                ),
                cancel_cb=self._cancel.is_set,
            )
            if self._cancel.is_set() or not frames:
                self.cancelled.emit()
            else:
                self.finished.emit(frames)
        except Exception:
            self.failed.emit(traceback.format_exc())


class SolarMatplotlibCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None, theme: Any | None = None):
        super().__init__(parent)
        self.theme = theme
        self._axis_transform = self._default_axis_transform()
        self._colormap_name = "inferno"
        self._colorbar_visible = True
        self._plot_signature = None
        self._display_pixel_limit: int | None = None
        self._image_artist = None
        self._colorbar_artist = None
        self._overlay_artists: list[Any] = []
        self._regions: list[Any] = []
        self._limb_x: np.ndarray | None = None
        self._limb_y: np.ndarray | None = None
        self._limb_visible = False
        self._vector_geometry: Any | None = None
        self._gcs_xy: tuple[np.ndarray, np.ndarray] | None = None
        self._pfss_overlay: Any | None = None
        self._graticule_polylines: list[tuple[np.ndarray, np.ndarray]] = []
        self._graticule_labels: list[tuple[str, float, float]] = []
        self._graticule_visible = False
        self._last_plot: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.figure = Figure(figsize=(7, 7), dpi=100)
        self.canvas = FigureCanvas(self.figure)
        layout.addWidget(self.canvas)
        self.ax = self.figure.add_subplot(111)
        self.apply_theme()

    def backend_name(self) -> str:
        return "matplotlib"

    def apply_theme(self) -> None:
        dark = self._is_dark_ui()
        bg = "#0c0c0c" if dark else "#ffffff"
        fg = "#e1e8f0" if dark else "#1e2a38"
        self.figure.patch.set_facecolor(bg)
        if getattr(self, "ax", None) is not None:
            self.ax.set_facecolor(bg)
            self.ax.tick_params(colors=fg)
            self.ax.xaxis.label.set_color(fg)
            self.ax.yaxis.label.set_color(fg)
            self.ax.title.set_color(fg)
            for spine in self.ax.spines.values():
                spine.set_color(fg)
        self.canvas.draw_idle()

    def _is_dark_ui(self) -> bool:
        theme = getattr(self, "theme", None)
        if theme is not None and hasattr(theme, "is_dark"):
            try:
                return bool(theme.is_dark())
            except Exception:
                pass
        return self.palette().color(self.backgroundRole()).lightness() < 128

    def set_colormap_name(self, name: str) -> None:
        self._colormap_name = str(name or "inferno").strip() or "inferno"
        if self._last_plot is not None:
            self.plot_map_data(**self._last_plot)

    def colormap_name(self) -> str:
        return self._colormap_name

    def set_colorbar_visible(self, visible: bool) -> None:
        self._colorbar_visible = bool(visible)
        if self._last_plot is not None:
            self.plot_map_data(**self._last_plot)

    def has_visible_colorbar(self) -> bool:
        return self._colorbar_artist is not None

    def reset_map_view(self) -> None:
        # Matplotlib re-applies set_xlim/set_ylim to the data extent on every
        # render, so the axes always match the current (cropped) range. Provided
        # for interface parity with the PyQtGraph canvas.
        return None

    def set_grid_visible(self, visible: bool) -> None:
        # The "Coordinate Grid" control now draws the curvilinear solar-coordinate
        # graticule (see set_solar_graticule); keep the plain rectilinear grid off
        # so the two do not overlap.
        if getattr(self, "ax", None) is not None:
            self.ax.grid(False)
            self.canvas.draw_idle()

    def clear_plot(self) -> None:
        self.figure.clear()
        self.ax = self.figure.add_subplot(111)
        self._image_artist = None
        self._plot_signature = None
        self._colorbar_artist = None
        self._overlay_artists = []
        self._vector_geometry = None
        self._last_plot = None
        self.apply_theme()

    def has_plot_content(self) -> bool:
        return self._image_artist is not None

    def set_map_title(self, title: str) -> None:
        """Set the graph title without a full re-render (used for the empty
        'No image data loaded.' state)."""
        if getattr(self, "ax", None) is None:
            return
        fg = "#e1e8f0" if self._is_dark_ui() else "#1e2a38"
        self.ax.set_title(str(title), color=fg)
        self.canvas.draw_idle()

    def set_display_pixel_limit(self, limit: int | None) -> None:
        """Cap the resolution handed to matplotlib, or ``None`` for full detail.

        Matplotlib resamples the whole array to the widget on every draw, so a
        4096x4096 frame costs an order of magnitude more than the ~900 px it can
        actually show. Used during playback; stepping and paused viewing stay at
        full resolution so zooming still reveals real detail.
        """
        value = int(limit) if limit else None
        if value == self._display_pixel_limit:
            return
        self._display_pixel_limit = value
        self._plot_signature = None

    def _decimate_for_display(self, arr: np.ndarray) -> tuple[np.ndarray, int]:
        limit = self._display_pixel_limit
        if not limit or arr.ndim < 2:
            return arr, 1
        longest = max(int(arr.shape[0]), int(arr.shape[1]))
        if longest <= limit:
            return arr, 1
        step = int(np.ceil(longest / float(limit)))
        if step <= 1:
            return arr, 1
        return np.ascontiguousarray(arr[::step, ::step]), step

    def _update_image_in_place(
        self,
        arr: np.ndarray,
        title: str,
        *,
        vmin: float | None,
        vmax: float | None,
        is_rgb: bool,
        dark: bool,
    ) -> bool:
        """Swap the data on the existing image artist. Returns False to rebuild.

        Only reached when the shape, extent, colormap, colorbar visibility and
        theme all match the previous frame, which is exactly the case during
        playback and while scrubbing the frame slider.
        """
        try:
            if is_rgb:
                self._image_artist.set_data(_rgb_to_uint8(arr))
            else:
                self._image_artist.set_data(
                    arr if arr.dtype == np.float32 else np.asarray(arr, dtype=float)
                )
                if vmin is None or vmax is None:
                    self._image_artist.autoscale()
                else:
                    self._image_artist.set_clim(float(vmin), float(vmax))

            fg = "#e1e8f0" if dark else "#1e2a38"
            self.ax.set_title(title, color=fg)
            self._draw_overlays()
            self.canvas.draw_idle()
            return True
        except Exception:
            # Fall through to the full rebuild; correctness beats the shortcut.
            self._image_artist = None
            self._plot_signature = None
            return False

    def plot_map_data(
        self,
        image_data: np.ndarray,
        title: str,
        *,
        vmin: float | None = None,
        vmax: float | None = None,
        axis_transform: dict[str, float] | None = None,
    ) -> None:
        self._last_plot = {
            "image_data": np.asarray(image_data),
            "title": title,
            "vmin": vmin,
            "vmax": vmax,
            "axis_transform": dict(axis_transform or self._default_axis_transform()),
        }
        self._axis_transform = dict(axis_transform or self._default_axis_transform())
        arr = np.asarray(image_data)
        is_rgb = bool(arr.ndim == 3 and arr.shape[-1] in (3, 4))
        # The extent must come from the full shape: a decimated image still
        # spans the same patch of sky.
        x0, y0, width, height = self._map_rect_from_transform(arr.shape)
        extent = (x0, x0 + width, y0, y0 + height)
        dark = self._is_dark_ui()
        arr, display_step = self._decimate_for_display(arr)

        # Rebuilding the figure, axes and colorbar for every frame costs far more
        # than the image itself and puts a hard ceiling on playback frame rate
        # (~1.6 fps at 4096x4096). When nothing structural has changed, update
        # the existing image artist in place instead.
        signature = (
            tuple(arr.shape),
            is_rgb,
            tuple(round(float(v), 6) for v in extent),
            str(self._colormap_name),
            bool(self._colorbar_visible),
            bool(dark),
            int(display_step),
        )
        if self._image_artist is not None and signature == getattr(self, "_plot_signature", None):
            if self._update_image_in_place(arr, title, vmin=vmin, vmax=vmax, is_rgb=is_rgb, dark=dark):
                return

        self.figure.clear()
        self.ax = self.figure.add_subplot(111)
        self._plot_signature = signature
        bg = "#0c0c0c" if dark else "#ffffff"
        fg = "#e1e8f0" if dark else "#1e2a38"
        self.figure.patch.set_facecolor(bg)
        self.ax.set_facecolor(bg)
        self.ax.set_box_aspect(1)

        if is_rgb:
            # Producers disagree on RGB convention (float 0-1 from
            # make_composite, uint8 0-255 from the overlay compositor), and
            # matplotlib silently clips a float array carrying 0-255 to solid
            # white. Normalise through the same helper the pyqtgraph canvas uses.
            arr = _rgb_to_uint8(arr)
            self._image_artist = self.ax.imshow(arr, origin="lower", extent=extent, interpolation="nearest")
            self._colorbar_artist = None
        else:
            cmap = self._matplotlib_colormap(self._colormap_name)
            self._image_artist = self.ax.imshow(
                # float32 is left alone: promoting a 4096x4096 frame to float64
                # allocates 134 MB per frame for no display benefit.
                arr if arr.dtype == np.float32 else np.asarray(arr, dtype=float),
                origin="lower",
                extent=extent,
                interpolation="nearest",
                cmap=cmap,
                vmin=vmin,
                vmax=vmax,
            )
            if self._colorbar_visible:
                self._colorbar_artist = self.figure.colorbar(self._image_artist, ax=self.ax, fraction=0.046, pad=0.035)
                self._colorbar_artist.set_label("Intensity", color=fg)
                self._colorbar_artist.ax.tick_params(colors=fg)
                self._colorbar_artist.outline.set_edgecolor(fg)
            else:
                self._colorbar_artist = None

        self.ax.set_title(title, color=fg)
        self.ax.set_xlabel("Solar X (arcsec)", color=fg)
        self.ax.set_ylabel("Solar Y (arcsec)", color=fg)
        self.ax.tick_params(colors=fg)
        for spine in self.ax.spines.values():
            spine.set_color(fg)
        # The rectilinear grid is replaced by the solar-coordinate graticule,
        # which is drawn (when enabled) as part of _draw_overlays below.
        self.ax.grid(False)
        # Square the view around the data centre so the equal-aspect image, the
        # square box and the axis limits all agree (otherwise matplotlib warns
        # and drops the y-limits to satisfy the fixed data aspect).
        ex0, ex1 = min(extent[0], extent[1]), max(extent[0], extent[1])
        ey0, ey1 = min(extent[2], extent[3]), max(extent[2], extent[3])
        half = (max(ex1 - ex0, ey1 - ey0) / 2.0) or 1.0
        cx = (ex0 + ex1) / 2.0
        cy = (ey0 + ey1) / 2.0
        self.ax.set_xlim(cx - half, cx + half)
        self.ax.set_ylim(cy - half, cy + half)
        self._draw_overlays()
        self.figure.subplots_adjust(left=0.10, right=0.88 if self._colorbar_artist else 0.94, bottom=0.10, top=0.92)
        self.canvas.draw_idle()

    def _matplotlib_colormap(self, name: str):
        text = str(name or "inferno").strip() or "inferno"
        try:
            import sunpy.visualization.colormaps  # noqa: F401
        except Exception:
            pass
        try:
            cmap = mpl_colormaps.get_cmap(text)
        except Exception:
            cmap = self._fallback_matplotlib_colormap(text)
        try:
            cmap = cmap.copy()
        except Exception:
            cmap = ListedColormap(cmap(np.linspace(0, 1, 256)))
        return cmap

    def _fallback_matplotlib_colormap(self, name: str):
        palettes = {
            "sdoaia94": ((0, 0, 0), (16, 91, 64), (64, 142, 128), (145, 196, 192), (255, 255, 255)),
            "sdoaia131": ((0, 0, 0), (0, 92, 92), (15, 185, 185), (136, 255, 255), (255, 255, 255)),
            "sdoaia171": ((0, 0, 0), (92, 64, 0), (185, 128, 0), (255, 192, 7), (255, 255, 255)),
            "sdoaia193": ((0, 0, 0), (128, 64, 16), (181, 128, 64), (221, 192, 145), (255, 255, 255)),
            "sdoaia211": ((0, 0, 0), (128, 64, 91), (181, 128, 142), (221, 192, 196), (255, 255, 255)),
            "sdoaia304": ((0, 0, 0), (70, 0, 18), (170, 28, 20), (255, 128, 34), (255, 244, 180)),
            "sdoaia335": ((0, 0, 0), (16, 64, 128), (64, 128, 181), (145, 192, 221), (255, 255, 255)),
            "sdoaia1600": ((0, 0, 0), (91, 91, 16), (142, 142, 64), (196, 196, 145), (255, 255, 255)),
            "sdoaia1700": ((0, 0, 0), (128, 64, 64), (181, 128, 128), (221, 192, 192), (255, 255, 255)),
            "soholasco2": ((0, 0, 0), (96, 0, 0), (192, 1, 0), (255, 129, 3), (255, 255, 255)),
            "soholasco3": ((0, 0, 0), (56, 56, 78), (112, 123, 144), (169, 200, 200), (255, 255, 255)),
        }
        colors = np.asarray(palettes.get(str(name or "").lower(), palettes["sdoaia193"]), dtype=float) / 255.0
        stops = np.linspace(0.0, 1.0, colors.shape[0])
        samples = np.linspace(0.0, 1.0, 256)
        rgb = np.column_stack([np.interp(samples, stops, colors[:, channel]) for channel in range(3)])
        return ListedColormap(rgb)

    def set_aia_limb_overlay(
        self,
        x_arcsec: np.ndarray | None,
        y_arcsec: np.ndarray | None,
        *,
        visible: bool,
    ) -> None:
        self._limb_x = None if x_arcsec is None else np.asarray(x_arcsec, dtype=float)
        self._limb_y = None if y_arcsec is None else np.asarray(y_arcsec, dtype=float)
        self._limb_visible = bool(visible)
        self._draw_overlays()
        self.canvas.draw_idle()

    def has_aia_limb_overlay(self) -> bool:
        return bool(self._limb_visible and self._limb_x is not None and self._limb_x.size >= 3)

    def set_region_overlays(self, regions: list[Any] | None, *, visible: bool = True) -> None:
        self._regions = list(regions or []) if visible else []
        self._draw_overlays()
        self.canvas.draw_idle()

    def region_overlay_count(self) -> int:
        return len(self._regions)

    def set_vector_field_overlay(self, geometry: Any | None) -> None:
        self._vector_geometry = geometry
        self._draw_overlays()
        self.canvas.draw_idle()

    def set_solar_graticule(
        self,
        polylines: Any | None,
        labels: Any | None = None,
        *,
        visible: bool = True,
    ) -> None:
        if visible and polylines:
            self._graticule_polylines = [
                (np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)) for xs, ys in polylines
            ]
            self._graticule_labels = list(labels or [])
            self._graticule_visible = True
        else:
            self._graticule_polylines = []
            self._graticule_labels = []
            self._graticule_visible = False
        self._draw_overlays()
        self.canvas.draw_idle()

    def set_gcs_overlay(self, x_arcsec, y_arcsec, *, visible: bool = True) -> None:
        """Draw the GCS wireframe on the publication renderer (read-only).

        The interactive handles are pyqtgraph-only — this canvas has no click or
        hover plumbing at all — but a committed fit should still be visible after
        a renderer switch, the way the graticule is.
        """
        x_arr = np.asarray(x_arcsec, dtype=float)
        y_arr = np.asarray(y_arcsec, dtype=float)
        if visible and x_arr.size >= 2 and x_arr.size == y_arr.size:
            self._gcs_xy = (x_arr, y_arr)
        else:
            self._gcs_xy = None
        self._draw_overlays()
        self.canvas.draw_idle()

    def clear_gcs_overlay(self) -> None:
        self._gcs_xy = None
        self._draw_overlays()
        self.canvas.draw_idle()

    def has_gcs_overlay(self) -> bool:
        return self._gcs_xy is not None

    #: Colour and width per PFSS class, matching SunPyPlotCanvas.PFSS_STYLES so a
    #: renderer switch does not change what the overlay means.
    PFSS_STYLES: dict[str, tuple[str, float, float]] = {
        "open_positive": ("#ff5f5f", 1.0, 0.95),
        "open_negative": ("#5f9bff", 1.0, 0.95),
        "closed": ("#cdcdcd", 0.7, 0.55),
        "open_boundaries": ("#96ff78", 1.6, 0.95),
    }

    def set_pfss_overlay(self, overlay: Any | None, *, visible: bool = True) -> None:
        """Draw a PFSS field-line overlay on the publication renderer.

        Stored and then drawn from ``_draw_overlays``, never plotted directly:
        that method clears every artist it owns and rebuilds, so an overlay
        painted outside it is wiped by the next frame render.
        """
        self._pfss_overlay = overlay if visible else None
        self._draw_overlays()
        self.canvas.draw_idle()

    def clear_pfss_overlay(self) -> None:
        self._pfss_overlay = None
        self._draw_overlays()
        self.canvas.draw_idle()

    def has_pfss_overlay(self) -> bool:
        return self._pfss_overlay is not None

    def has_solar_graticule(self) -> bool:
        return bool(self._graticule_visible and self._graticule_polylines)

    def has_vector_field_overlay(self) -> bool:
        geometry = self._vector_geometry
        if geometry is None:
            return False
        is_empty = getattr(geometry, "is_empty", None)
        if callable(is_empty):
            try:
                return not bool(is_empty())
            except Exception:
                return True
        return True

    def _draw_overlays(self) -> None:
        if getattr(self, "ax", None) is None:
            return
        for artist in list(self._overlay_artists):
            try:
                artist.remove()
            except Exception:
                pass
        self._overlay_artists = []
        if self._gcs_xy is not None:
            gcs_x, gcs_y = self._gcs_xy
            # NaN separators keep the mesh polylines from being bridged.
            (line,) = self.ax.plot(
                gcs_x, gcs_y, color="#ff824b", linewidth=0.9, alpha=0.95, zorder=4
            )
            self._overlay_artists.append(line)
        if self._pfss_overlay is not None:
            for name, (colour, width, alpha) in self.PFSS_STYLES.items():
                polyline = getattr(self._pfss_overlay, name, None)
                if polyline is None:
                    continue
                xs = np.asarray(polyline[0], dtype=float)
                ys = np.asarray(polyline[1], dtype=float)
                if xs.size < 2 or xs.size != ys.size:
                    continue
                if not np.any(np.isfinite(xs) & np.isfinite(ys)):
                    continue
                # NaN separators break the curve between field lines and where a
                # vertex is hidden behind the disk.
                (line,) = self.ax.plot(
                    xs, ys, color=colour, linewidth=width, alpha=alpha, zorder=3
                )
                self._overlay_artists.append(line)
        if self._graticule_visible and self._graticule_polylines:
            for xs, ys in self._graticule_polylines:
                if xs.size < 2 or xs.size != ys.size or not np.any(np.isfinite(xs) & np.isfinite(ys)):
                    continue
                # NaN gaps break the curve cleanly at the limb (near/far side).
                (line,) = self.ax.plot(xs, ys, color="#96c8ff", linewidth=0.8, linestyle=":", alpha=0.6, zorder=2)
                self._overlay_artists.append(line)
            for label in self._graticule_labels:
                try:
                    text, lx, ly = label
                    lx = float(lx)
                    ly = float(ly)
                except Exception:
                    continue
                if not (np.isfinite(lx) and np.isfinite(ly)):
                    continue
                item = self.ax.text(lx, ly, str(text), color="#aad2ff", fontsize=7, ha="center", va="center", zorder=2)
                self._overlay_artists.append(item)
        if self._limb_visible and self._limb_x is not None and self._limb_y is not None:
            (line,) = self.ax.plot(self._limb_x, self._limb_y, color="#45ff9a", linewidth=1.4)
            self._overlay_artists.append(line)
        geometry = self._vector_geometry
        if geometry is not None:
            rgba = getattr(geometry, "magnitude_rgba", None)
            rect = getattr(geometry, "magnitude_rect", None)
            if rgba is not None and rect is not None:
                x0, y0, width, height = [float(v) for v in rect]
                artist = self.ax.imshow(
                    np.asarray(rgba, dtype=np.uint8),
                    origin="lower",
                    extent=(x0, x0 + width, y0, y0 + height),
                    interpolation="nearest",
                    zorder=2,
                )
                self._overlay_artists.append(artist)
            # NaN-separated polylines: matplotlib breaks lines at NaN natively.
            for x_data, y_data, color, lw in (
                (getattr(geometry, "stream_x", None), getattr(geometry, "stream_y", None), "#ffd24d", 0.9),
                (getattr(geometry, "arrows_pos_x", None), getattr(geometry, "arrows_pos_y", None), "#ff5050", 1.1),
                (getattr(geometry, "arrows_neg_x", None), getattr(geometry, "arrows_neg_y", None), "#509aff", 1.1),
            ):
                if x_data is None or y_data is None:
                    continue
                x_arr = np.asarray(x_data, dtype=float)
                y_arr = np.asarray(y_data, dtype=float)
                if x_arr.size == 0 or x_arr.size != y_arr.size:
                    continue
                (line,) = self.ax.plot(x_arr, y_arr, color=color, linewidth=lw, zorder=3)
                self._overlay_artists.append(line)
        for region in self._regions:
            bbox = getattr(region, "bbox", None)
            if not bbox or len(bbox) != 4:
                continue
            try:
                x0, x1, y0, y1 = [float(v) for v in bbox]
            except Exception:
                continue
            ax0, ay0 = self.map_arcsec_from_pixel(x0, y0)
            ax1, ay1 = self.map_arcsec_from_pixel(x1, y1)
            x_low, x_high = sorted((ax0, ax1))
            y_low, y_high = sorted((ay0, ay1))
            rect = Rectangle((x_low, y_low), x_high - x_low, y_high - y_low, fill=False, edgecolor="#00dcff", linewidth=1.2)
            self.ax.add_patch(rect)
            self._overlay_artists.append(rect)
            label = str(getattr(region, "label", "") or f"R{getattr(region, 'region_id', '')}").strip()
            if label:
                text = self.ax.text(x_low, y_high, label, color="#00dcff", va="bottom", fontsize=8)
                self._overlay_artists.append(text)

    def map_axis_labels(self) -> tuple[str, str]:
        return ("Solar X (arcsec)", "Solar Y (arcsec)")

    def map_background_lightness(self) -> int:
        color = np.asarray(self.figure.get_facecolor()[:3], dtype=float)
        return int(round(float(np.mean(color) * 255.0)))

    def map_low_color_lightness(self) -> int:
        rgba = np.asarray(self._matplotlib_colormap(self._colormap_name)(0.0)[:3], dtype=float)
        return int(round(float(np.mean(rgba) * 255.0)))

    def map_viewbox_size(self) -> tuple[int, int]:
        try:
            bbox = self.ax.get_window_extent().transformed(self.figure.dpi_scale_trans.inverted())
            return int(round(bbox.width * self.figure.dpi)), int(round(bbox.height * self.figure.dpi))
        except Exception:
            return int(self.canvas.width()), int(self.canvas.height())

    def map_view_rect(self) -> tuple[float, float, float, float]:
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        return (float(min(x0, x1)), float(min(y0, y1)), float(abs(x1 - x0)), float(abs(y1 - y0)))

    def map_arcsec_from_pixel(self, x_pix: float, y_pix: float) -> tuple[float, float]:
        tx = self._axis_transform
        x_arc = tx["x_ref_arcsec"] + (float(x_pix) - tx["x_ref_pix"]) * tx["x_scale_arcsec_per_pix"]
        y_arc = tx["y_ref_arcsec"] + (float(y_pix) - tx["y_ref_pix"]) * tx["y_scale_arcsec_per_pix"]
        return float(x_arc), float(y_arc)

    def save_plot(self, path: str) -> None:
        self.figure.savefig(path, facecolor=self.figure.get_facecolor(), bbox_inches="tight")

    def _map_rect_from_transform(self, shape: tuple[int, ...]) -> tuple[float, float, float, float]:
        ny = int(shape[0]) if len(shape) >= 1 else 1
        nx = int(shape[1]) if len(shape) >= 2 else 1
        tx = self._axis_transform
        x_scale = float(tx.get("x_scale_arcsec_per_pix", 1.0))
        y_scale = float(tx.get("y_scale_arcsec_per_pix", 1.0))
        x_ref_pix = float(tx.get("x_ref_pix", 0.0))
        y_ref_pix = float(tx.get("y_ref_pix", 0.0))
        x_ref_arcsec = float(tx.get("x_ref_arcsec", 0.0))
        y_ref_arcsec = float(tx.get("y_ref_arcsec", 0.0))
        x0 = x_ref_arcsec - (x_ref_pix + 0.5) * x_scale
        y0 = y_ref_arcsec - (y_ref_pix + 0.5) * y_scale
        return float(x0), float(y0), float(nx) * x_scale, float(ny) * y_scale

    def _default_axis_transform(self) -> dict[str, float]:
        return {
            "x_ref_pix": 0.0,
            "y_ref_pix": 0.0,
            "x_scale_arcsec_per_pix": 1.0,
            "y_scale_arcsec_per_pix": 1.0,
            "x_ref_arcsec": 0.0,
            "y_ref_arcsec": 0.0,
        }


class PercentSlider(QWidget):
    """Horizontal slider for a 0–100% value with a live readout.

    A drop-in for the clip-percentile spin boxes: it exposes ``value()`` /
    ``setValue()`` in float percent and a ``valueChanged(float)`` signal, with
    0.1% resolution so image contrast can be tuned smoothly by dragging.
    """

    valueChanged = Signal(float)

    def __init__(self, value: float, *, minimum: float = 0.0, maximum: float = 100.0, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.slider = QSlider(Qt.Horizontal, self)
        self.slider.setRange(int(round(minimum * 10)), int(round(maximum * 10)))
        self.slider.setSingleStep(1)   # 0.1%
        self.slider.setPageStep(10)    # 1%
        self.readout = QLabel(self)
        self.readout.setMinimumWidth(46)
        self.readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.readout, 0)
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.setValue(value)

    def _on_slider_changed(self, raw: int) -> None:
        val = raw / 10.0
        self.readout.setText(f"{val:.1f}%")
        self.valueChanged.emit(val)

    def value(self) -> float:
        return self.slider.value() / 10.0

    def setValue(self, value: float) -> None:
        blocked = self.slider.blockSignals(True)
        self.slider.setValue(int(round(float(value) * 10)))
        self.slider.blockSignals(blocked)
        self.readout.setText(f"{self.value():.1f}%")

    def setRange(self, minimum: float, maximum: float) -> None:
        self.slider.setRange(int(round(minimum * 10)), int(round(maximum * 10)))


class RegionLightcurveDialog(QDialog):
    """Plots a region light curve (DN/s vs time) with optional radio overlay.

    This is the cross-instrument view: the intensity time profile over a
    region, with the e-Callisto radio burst window shaded so the timing of the
    EUV brightening relative to the radio burst onset can be read directly.
    """

    def __init__(
        self,
        lightcurve: Any,
        *,
        radio_window: tuple[datetime, datetime] | None = None,
        instrument_label: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(tr("Region Light Curve"))
        fit_window_to_screen(self, 760, 460)
        self._instrument_label = str(instrument_label or "").strip()
        layout = QVBoxLayout(self)
        self._figure = Figure(figsize=(6.5, 3.8))
        self.canvas = FigureCanvas(self._figure)
        layout.addWidget(self.canvas)
        self._plot(lightcurve, radio_window)

    def _plot(self, lc: Any, radio_window: tuple[datetime, datetime] | None) -> None:
        ax = self._figure.add_subplot(111)
        pairs = [
            (t, v)
            for t, v in zip(lc.times, np.asarray(lc.values, dtype=float))
            if t is not None and np.isfinite(v)
        ]
        if not pairs:
            ax.text(0.5, 0.5, tr("No time-stamped frames to plot."), ha="center", va="center",
                    transform=ax.transAxes, gid=HINT)
            self.canvas.draw_idle()
            return

        times = [p[0] for p in pairs]
        values = [p[1] for p in pairs]
        source = " ".join(
            part for part in (self._instrument_label or "AIA", str(lc.wavelength or "").strip()) if part
        ).strip()
        label = source + f" · {lc.statistic} {lc.unit}"
        ax.plot(times, values, marker="o", markersize=3, linewidth=1.3, color="#e8a33d", label=label)

        peak_time = lc.peak_time()
        title = f"{source} region light curve ({lc.unit})".replace("  ", " ").strip()
        if peak_time is not None and peak_time in times:
            peak_val = values[times.index(peak_time)]
            ax.axvline(peak_time, color="#d04545", linestyle="--", linewidth=1.0, alpha=0.8)
            ax.annotate("EUV peak", xy=(peak_time, peak_val), xytext=(4, 4),
                        textcoords="offset points", fontsize=8, color="#d04545")

        if radio_window:
            r_start, r_end = radio_window
            ax.axvspan(r_start, r_end, color="#5a8fd6", alpha=0.15, label="Radio burst window")
            ax.axvline(r_start, color="#5a8fd6", linewidth=1.0)
            lag = radio_euv_lag(r_start, peak_time)
            if lag is not None:
                title += f"  ·  EUV peak {lag:+.0f}s vs radio onset"

        ax.set_xlabel("Time (UTC)")
        ax.set_ylabel(lc.unit)
        ax.set_title(title, fontsize=10)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8, loc="best")
        try:
            self._figure.autofmt_xdate()
        except Exception:
            pass
        self._figure.tight_layout()
        self.canvas.draw_idle()


class SolarDataAnalysisWindow(PfssControlsMixin, QMainWindow):
    #: Something worth saving changed; the main window's one project goes dirty.
    projectModified = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr(_SOLAR_WINDOW_NAME).format(version=SOLAR_WINDOW_VERSION))
        fit_window_to_screen(self, 1440, 900)

        self.theme = _get_theme()
        self.cache_dir = _default_cache_dir()

        self._search_result: SunPySearchResult | None = None
        self._loaded_paths: list[str] = []
        # Project restore state. The solar analysis is one part of the main
        # window's .efaproj project; opening one loads the frames
        # asynchronously, so the restore payload is stashed here and applied
        # once _apply_loaded_frames lands. A linked project whose files are gone
        # re-runs its archive query first (_pending_session_fetch).
        self._pending_session_restore: dict[str, Any] | None = None
        self._pending_session_fetch: dict[str, Any] | None = None
        self._pending_session_download = False
        self._restoring_project = False
        self._last_restore_unmatched = 0
        # Whether the loaded frames are currently cropped, and the arcsec bounds
        # that were applied (frozen at Apply Crop time so a session restores the
        # exact crop even if the spin fields are edited afterwards).
        self._crop_applied = False
        self._applied_crop_arcsec: list[float] | None = None
        # The same crop in pixels of the uncropped frames, (x0, x1, y0, y1): a
        # composite is built on the uncropped frames and cut to match with it.
        self._applied_crop_pixels: tuple[int, int, int, int] | None = None
        # A reopened project's overlay composite, built once its frames are in
        # and no worker is running any more.
        self._pending_composite_rebuild = False
        self._original_frames: list[Any] = []
        # Frames at the currently selected processing level. The pipeline is
        # _original_frames -> (level) -> _leveled_frames -> (crop/derotation) ->
        # _map_frames, so changing any stage re-derives from the pristine set
        # rather than compounding on already-processed data.
        self._leveled_frames: list[Any] = []
        # The level the frames were downloaded at, and the one on screen.
        self._base_level: str | None = None
        self._current_level: str | None = None
        self._level_warnings: list[str] = []
        # Set for exactly one search when the level card asks for an archive
        # level that cannot be produced from the frames already loaded.
        self._requested_level: str | None = None
        # Derotation state, kept so a session can restore it and so the level
        # selector can re-apply it after re-deriving the frames.
        self._derotation_applied = False
        self._derotation_meta: dict[str, Any] = {}
        self._map_frames: list[Any] = []
        self._map_metadata: dict[str, Any] = {}
        self._regions: list[AiaRegion] = []
        self._metadata_regions: list[Any] = []
        self._current_frame_index = 0
        self._fast_preview_active = False
        self._current_map_data: np.ndarray | None = None
        self._current_axis_transform: dict[str, float] = self._default_axis_transform()
        # Observation-config bookkeeping for the loaded sequence (see
        # partition_frames_by_config / exposures_differ).
        self._loaded_config_key: tuple | None = None
        self._exposure_varies = False
        self._active_thread: QThread | None = None
        self._active_worker: QObject | None = None
        self._save_target_dir: str | None = None
        self._pending_latest = False
        self._helioviewer_dialog: Any | None = None
        self._overlay_magnetogram: Any | None = None
        self._vector_frames: list[Any] = []
        self._vector_geometry_cache: dict[Any, Any] = {}
        self._pending_vector_download = False
        # Overlay layers. Composites are kept parallel to _map_frames rather than
        # replacing them, so _current_map_data stays the 2-D base array that the
        # measure/stats tools require (region_stats rejects 3-D input).
        self._overlay_specs: list[Any] = []
        # Built overlay layers (coronagraph_composite.LayerStack), blended over
        # the processed base frame on every draw; None when there is none.
        self._composite_stack: Any = None
        self._composite_token: str = ""
        # Labels of the layers the current composite was actually built from.
        # The title reads from this, not from _overlay_specs, so editing or
        # clearing the stack afterwards can never make the title disagree with
        # the pixels on screen.
        self._composite_labels: list[str] = []
        self._busy = False
        self._progress_target = 0
        self._progress_value = 0
        self._byte_active = False
        self._byte_bar_value = 0
        self._pending_close = False
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(24)
        self._progress_timer.timeout.connect(self._tick_progress)

        self._play_timer = QTimer(self)
        self._play_timer.timeout.connect(self.next_frame)

        # Throttle live clip-slider re-renders to ~30 fps so dragging stays smooth.
        self._clip_render_pending = False
        self._clip_render_timer = QTimer(self)
        self._clip_render_timer.setInterval(33)
        self._clip_render_timer.timeout.connect(self._flush_clip_render)

        self._build_ui()
        self._build_menu_bar()
        # Click-driven measurement tools (ruler / profile / height-time / stats).
        from src.ui.solar.solar_measure_tools import MeasurementController

        self._measure = MeasurementController(self)
        self.pyqt_canvas.set_click_callback(self._on_plot_canvas_click)
        self._connect_signals()
        self._restore_jsoc_settings()
        self._restore_product_settings()
        self.jsoc_email_edit.editingFinished.connect(self._save_jsoc_settings)
        self.source_combo.currentIndexChanged.connect(lambda _i: self._save_jsoc_settings())
        if self.theme is not None and hasattr(self.theme, "themeChanged"):
            try:
                # A bound slot, not a lambda: the theme manager outlives this
                # window, which the main window's Reset All deletes.
                self.theme.themeChanged.connect(self._on_theme_changed)
            except Exception:
                pass
        self.use_analyzer_time_window(auto_query=False)
        self._set_loaded_state(False)
        self._apply_observable_download_gating()
        self._apply_instrument_visibility()
        self._update_size_estimate()
        # Restore the sidebar collapse choice from the previous session.
        try:
            collapsed = self._app_settings().value("solar_analysis/sidebar_collapsed", False)
            collapsed = str(collapsed).strip().lower() in ("true", "1", "yes")
        except Exception:
            collapsed = False
        if collapsed:
            self._set_sidebar_collapsed(True, animate=False)
        # Quick-start guidance in the details drawer until the first result
        # replaces it; mirrors the numbered sidebar workflow.
        self.analysis_text.setPlainText(
            tr("Welcome to Solar Image Analysis.\n"
               "  1. Data Source — pick an observable and time range, then Fetch Records\n"
               "     (or Upload FITS to load local files directly).\n"
               "  2. Archive Results — check the rows you want and click Load Selected.\n"
               "  3. Analysis — plot, difference, composite, measure and track CMEs;\n"
               "     use the playback bar under the image to step through the sequence.\n"
               "Tip: hover the image for solar coordinates (HCI lon/lat, R☉, position angle, pixel).")
        )
        self.statusBar().showMessage(tr("Ready."))

    def _build_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal, self)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter)

        # The sidebar was designed 520-680 px wide; on laptop screens that
        # starves the plot, so scale it down with the available width.
        avail = screen_available_geometry(self)
        if avail is not None and avail.width() < 1440:
            self._sidebar_min_width = max(360, int(avail.width() * 0.34))
        else:
            self._sidebar_min_width = 480
        self._sidebar_max_width = self._sidebar_min_width + 160
        self.controls_scroll = QScrollArea(self)
        self.controls_scroll.setObjectName("SolarControlsScroll")
        self.controls_scroll.setWidgetResizable(True)
        self.controls_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.controls_scroll.setMinimumWidth(self._sidebar_min_width)
        self.controls_scroll.setMaximumWidth(self._sidebar_max_width)
        controls_panel = QWidget()
        controls_panel.setObjectName("SolarControlsPanel")
        controls_panel.setMinimumWidth(max(340, self._sidebar_min_width - 20))
        self.controls_panel = controls_panel
        self.controls_scroll.setWidget(controls_panel)
        controls_layout = QVBoxLayout(controls_panel)
        controls_layout.setContentsMargins(10, 8, 10, 12)
        controls_layout.setSpacing(8)

        # The sidebar reads top-to-bottom as the workflow: get data, pick the
        # records, analyse — then per-topic display/export/instrument cards.
        self._build_data_source_group(controls_layout)
        self._build_archive_results_group(controls_layout)
        self._build_mode_group(controls_layout)
        self._build_calibration_group(controls_layout)
        self._build_plot_controls_group(controls_layout)
        self._build_derotation_group(controls_layout)
        self._build_movie_group(controls_layout)
        self._build_coronagraph_group(controls_layout)
        self._build_overlay_group(controls_layout)
        self._build_hi_group(controls_layout)
        self._build_vector_field_group(controls_layout)
        self._build_pfss_group(controls_layout)
        self._build_region_group(controls_layout)
        controls_layout.addStretch(1)

        # Viewer pane: header bar, measurement toolbar, canvas (+ tracking
        # panel), a video-player-style playback bar, and the details drawer.
        viewer_panel = QWidget()
        viewer_panel.setObjectName("SolarViewerPanel")
        # Left edge of the viewer: a full-height collapse handle for the
        # sidebar (VS Code style) — impossible to miss, one click either way.
        outer_layout = QHBoxLayout(viewer_panel)
        outer_layout.setContentsMargins(3, 8, 10, 8)
        outer_layout.setSpacing(5)
        self.sidebar_toggle_btn = QToolButton()
        self.sidebar_toggle_btn.setObjectName("SolarSidebarHandle")
        self.sidebar_toggle_btn.setArrowType(Qt.LeftArrow)
        self.sidebar_toggle_btn.setAutoRaise(True)
        self.sidebar_toggle_btn.setFixedWidth(18)
        self.sidebar_toggle_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.sidebar_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_toggle_btn.setToolTip(tr("Hide the controls sidebar"))
        self.sidebar_toggle_btn.clicked.connect(
            lambda: self._set_sidebar_collapsed(not getattr(self, "_sidebar_collapsed", False))
        )
        outer_layout.addWidget(self.sidebar_toggle_btn)
        plot_layout = QVBoxLayout()
        plot_layout.setSpacing(8)
        outer_layout.addLayout(plot_layout, 1)

        header_bar = QWidget()
        header_bar.setObjectName("SolarViewerHeader")
        top_row = QHBoxLayout(header_bar)
        top_row.setContentsMargins(12, 7, 10, 7)
        top_row.setSpacing(10)
        # The frame title (instrument/wavelength/time) is shown at the top of the
        # graph itself, so the header bar carries ONLY the live coordinate readout
        # — on small screens there isn't room for both, and the readout must stay
        # legible while the cursor moves. This label is kept (hidden) as the
        # canonical current-title store used elsewhere.
        self.plot_title_label = QLabel(tr("No image data loaded."), header_bar)
        self.plot_title_label.setObjectName("SolarPlotTitle")
        self.plot_title_label.hide()
        # Live cursor position: R☉ + position angle + pixel.
        self.coord_readout_label = QLabel("")
        self.coord_readout_label.setObjectName("SolarCoordReadout")
        self.coord_readout_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        # Shown while JP2 quicklook frames are loaded, so nobody mistakes their
        # display bytes for calibrated intensities.
        self.quicklook_badge = QLabel(tr("JP2 quicklook · not calibrated"), header_bar)
        self.quicklook_badge.setObjectName("SolarQuicklookBadge")
        self.quicklook_badge.setToolTip(
            tr("These frames are Helioviewer JPEG2000 quicklooks: 8-bit display values\n"
               "with the instrument's own scaling, not calibrated data. Viewing,\n"
               "differences, movies, geometry measurements and derotation work;\n"
               "processing levels, light curves, region statistics and active-region\n"
               "detection are disabled. Load FITS for photometry.")
        )
        self.quicklook_badge.setVisible(False)
        self.quick_mp4_btn = QPushButton(tr("Export MP4"))
        self.quick_mp4_btn.setEnabled(False)
        self.quick_mp4_btn.setToolTip(
            tr("One-click MP4 of the loaded sequence with the current display settings.")
        )
        top_row.addWidget(self.quicklook_badge)
        top_row.addWidget(self.coord_readout_label, 1)
        top_row.addWidget(self.quick_mp4_btn)
        plot_layout.addWidget(header_bar)

        # Measurement toolbar: click-driven tools on the displayed map.
        measure_bar = QWidget()
        measure_bar.setObjectName("SolarMeasureBar")
        # Ten controls: they wrap on a small screen, where one line of them made
        # the window wider than the screen.
        measure_row = FlowLayout(measure_bar, spacing=6)
        measure_row.setContentsMargins(2, 0, 2, 0)
        self.ruler_tool_btn = QPushButton(tr("Ruler"))
        self.ruler_tool_btn.setCheckable(True)
        self.ruler_tool_btn.setToolTip(
            tr("Click two points to measure the plane-of-sky distance (arcsec / Mm / R☉)\n"
               "and position angle (N→E).")
        )
        self.profile_tool_btn = QPushButton(tr("Profile"))
        self.profile_tool_btn.setCheckable(True)
        self.profile_tool_btn.setToolTip(
            tr("Click two points to plot the intensity along the cut (e.g. across a\n"
               "loop, filament or CME front).")
        )
        self.length_tool_btn = QPushButton(tr("Length"))
        self.length_tool_btn.setCheckable(True)
        self.length_tool_btn.setToolTip(
            tr("Click along a feature (a filament, a loop) to measure its length over the\n"
               "solar surface, corrected for foreshortening; double-click to finish.\n"
               "Any part beyond the limb is measured in the plane of the sky.")
        )
        self.area_tool_btn = QPushButton(tr("Area"))
        self.area_tool_btn.setCheckable(True)
        self.area_tool_btn.setToolTip(
            tr("Outline a region (polygon, lasso, ellipse or rectangle — chosen in the\n"
               "Surface tab) to measure its area in MSH and Mm², corrected for\n"
               "foreshortening. A threshold can pick out a sunspot's umbra and penumbra\n"
               "or a bright arcade inside the outline.")
        )
        self.stats_tool_btn = QPushButton(tr("Region Stats"))
        self.stats_tool_btn.setToolTip(
            tr("Summarise the crop rectangle: pixel count, mean/median/min/max/σ and\n"
               "the intensity-weighted centroid (arcsec). Enable Rectangle crop to\n"
               "choose the region first.")
        )
        self.height_time_btn = QPushButton(tr("Track CME"))
        self.height_time_btn.setCheckable(True)
        self.height_time_btn.setToolTip(
            tr("Continuous CME tracking: click the leading edge; the frame advances\n"
               "automatically and each pick lands in the tracking table with a live\n"
               "height–time fit. Works on any imager (EUVI/AIA/SUVI/COR/LASCO/HI).")
        )
        self.circle_tool_btn = QPushButton(tr("Circle Fit"))
        self.circle_tool_btn.setCheckable(True)
        self.circle_tool_btn.setToolTip(
            tr("CME circle fitting: click three or more points along the circular front\n"
               "(an on-disk dome, or a coronagraph loop) and the least-squares circle is\n"
               "drawn live. The CME is taken as a sphere resting on the surface, so\n"
               "Commit Circle records its height as 1 R☉ + the circle's diameter and the\n"
               "sequence builds a height–time plot with speed and acceleration.")
        )
        self.clear_measure_btn = QPushButton(tr("Clear"))
        self.clear_measure_btn.setToolTip(tr("Clear and reset all measurements: picks, table and overlays."))
        for btn in (
            self.ruler_tool_btn,
            self.profile_tool_btn,
            self.length_tool_btn,
            self.area_tool_btn,
            self.stats_tool_btn,
            self.height_time_btn,
            self.circle_tool_btn,
            self.clear_measure_btn,
        ):
            btn.setEnabled(False)
        # Master switch: the measurement tools and the CME tracking panel stay
        # unavailable until this is ticked (the panel is greyed out, not hidden).
        self.measurements_check = QCheckBox(tr("Measurements"))
        self.measurements_check.setToolTip(
            tr("Enable the measurement tools (ruler, profile, length, area, region stats, CME\n"
               "tracking) and make the CME tracking panel on the right available.")
        )
        self.measurements_check.toggled.connect(self._on_measurements_toggled)
        measure_row.addWidget(self.measurements_check)
        measure_row.addWidget(self.ruler_tool_btn)
        measure_row.addWidget(self.profile_tool_btn)
        measure_row.addWidget(self.length_tool_btn)
        measure_row.addWidget(self.area_tool_btn)
        measure_row.addWidget(self.stats_tool_btn)
        measure_row.addWidget(self.height_time_btn)
        measure_row.addWidget(self.circle_tool_btn)
        measure_row.addWidget(self.clear_measure_btn)
        # Interactive pan/zoom of the loaded image; the zoom is kept while the
        # movie plays so a sequence can be reviewed zoomed-in.
        self.pan_zoom_check = QCheckBox(tr("Pan / Zoom"))
        self.pan_zoom_check.setToolTip(
            tr("Drag to pan and scroll to zoom the loaded image. The zoom is kept as\n"
               "the movie plays; untick to snap back to the full frame.")
        )
        self.pan_zoom_check.setEnabled(False)
        self.pan_zoom_check.toggled.connect(self._on_pan_zoom_toggled)
        # The same setting as North Up in the display options, where it is easy
        # to miss: right above the image, beside the other view control.
        self.north_up_bar_check = QCheckBox(tr("North Up"))
        self.north_up_bar_check.setChecked(True)
        self.north_up_bar_check.setToolTip(
            tr("Show the image with solar north up and east left. Raw SDO/HMI frames are\n"
               "stored upside down; turning them makes NOAA labels, the grid and the\n"
               "coordinates point at the right spots. Same as North Up in the display options.")
        )
        measure_row.addWidget(self.north_up_bar_check)
        measure_row.addWidget(self.pan_zoom_check)
        plot_layout.addWidget(measure_bar)

        self.pyqt_canvas = SunPyPlotCanvas(theme=self.theme, enable_colorbar=True)
        self.pyqt_canvas.map_plot.showGrid(x=True, y=True, alpha=0.25)
        self.pyqt_canvas.set_roi_callback(self._on_crop_roi_selected)
        self.pyqt_canvas.set_hover_callback(self._on_canvas_hover)
        self.matplotlib_canvas = SolarMatplotlibCanvas(theme=self.theme)
        self.canvas = self.pyqt_canvas
        self.plot_canvas_stack = QStackedWidget()
        self.plot_canvas_stack.addWidget(self.pyqt_canvas)
        self.plot_canvas_stack.addWidget(self.matplotlib_canvas)
        # The side panel scrolls on a short window; the image must not shrink with it.
        self.plot_canvas_stack.setMinimumSize(200, 220)

        # Canvas | CME-tracking panel (table + live height-time plot). The panel
        # is always part of the layout so the viewer stays fully filled; it is
        # merely disabled (greyed out) until the Measurements switch is ticked.
        from src.ui.solar.solar_measure_tools import TrackingPanel

        self.tracking_panel = TrackingPanel(self, scrolling=True)
        self.tracking_panel.setEnabled(False)
        self.tracking_panel.table.setMinimumHeight(90)
        # Back-compat aliases: the fit/clear controls used to live in the
        # Coronagraph Tools group and are referenced by name elsewhere.
        self.ht_fit_btn = self.tracking_panel.fit_btn
        self.ht_clear_btn = self.tracking_panel.clear_btn
        # Length / area tools get their own tab beside the tracking panel; the
        # tab follows whichever kind of tool was picked up last.
        from src.ui.solar.solar_surface_tools import SurfaceMeasurePanel

        self.surface_panel = SurfaceMeasurePanel(self)
        self.surface_panel.setEnabled(False)
        self.measure_side_tabs = QTabWidget()
        self.measure_side_tabs.setObjectName("SolarMeasureSideTabs")
        self.measure_side_tabs.setDocumentMode(False)
        self.measure_side_tabs.tabBar().setDrawBase(False)
        self.measure_side_tabs.addTab(self.tracking_panel, tr("CME Tracking"))
        self.measure_side_tabs.addTab(self.surface_panel, tr("Surface"))
        self.plot_splitter = QSplitter(Qt.Horizontal)
        self.plot_splitter.addWidget(self.plot_canvas_stack)
        self.plot_splitter.addWidget(self.measure_side_tabs)
        # Both panes stretch with the window so no dead gutter is left on the
        # right; the map keeps the larger share.
        self.plot_splitter.setStretchFactor(0, 3)
        self.plot_splitter.setStretchFactor(1, 1)
        self.plot_splitter.setCollapsible(1, False)
        self.plot_splitter.setSizes([1000, 380])

        # Playback bar: transport controls live directly under the image like
        # a video player, so stepping through a sequence never means hunting
        # through the sidebar.
        playback_bar = self._build_playback_bar()

        canvas_area = QWidget()
        canvas_layout = QVBoxLayout(canvas_area)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(6)
        canvas_layout.addWidget(self.plot_splitter, 1)
        canvas_layout.addWidget(playback_bar)

        # Details drawer: an IDE-style output panel under the canvas. The header
        # is always visible; the body collapses with the arrow and its height is
        # drag-adjustable through the vertical splitter handle.
        details_container = QWidget()
        details_container.setObjectName("SolarDetailsPanel")
        details_layout = QVBoxLayout(details_container)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(2)
        self.details_toggle_btn = QToolButton()
        self.details_toggle_btn.setText(tr("Details"))
        self.details_toggle_btn.setCheckable(True)
        self.details_toggle_btn.setChecked(True)
        self.details_toggle_btn.setArrowType(Qt.DownArrow)
        self.details_toggle_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.details_toggle_btn.setAutoRaise(True)
        self.details_toggle_btn.setToolTip(
            tr("Operation results and warnings. Drag the divider above to resize; "
               "click to collapse.")
        )
        self.details_toggle_btn.toggled.connect(self._on_details_toggled)
        details_layout.addWidget(self.details_toggle_btn)
        self.analysis_text = QTextEdit()
        self.analysis_text.setReadOnly(True)
        # Never squeeze below ~4 readable lines while expanded; the splitter
        # handle adjusts anything above that and the header collapses the rest.
        self.analysis_text.setMinimumHeight(72)
        details_layout.addWidget(self.analysis_text, 1)
        self.details_container = details_container

        self.content_splitter = QSplitter(Qt.Vertical)
        self.content_splitter.addWidget(canvas_area)
        self.content_splitter.addWidget(details_container)
        self.content_splitter.setStretchFactor(0, 1)
        self.content_splitter.setStretchFactor(1, 0)
        self.content_splitter.setCollapsible(0, False)
        self.content_splitter.setSizes([760, 110])
        plot_layout.addWidget(self.content_splitter, 1)

        self.progress_panel = DownloadProgressPanel(self)
        self.progress_panel.setVisible(False)
        # Existing progress logic drives the bar directly; keep a reference for
        # back-compat while the panel adds the honest byte-level read-out.
        self.progress = self.progress_panel.bar
        plot_layout.addWidget(self.progress_panel)

        splitter.addWidget(self.controls_scroll)
        splitter.addWidget(viewer_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([560, 1040])
        self.main_splitter = splitter
        self._make_sidebar_groups_collapsible()
        # Wrapping a group in a card restores its saved expanded state through
        # setContentWidget, which shows every direct child and does not fire the
        # on_expand callback. A card that comes up already expanded therefore
        # needs its per-source widgets re-derived once, here.
        self._on_pfss_source_changed()
        self._sync_pfss_seed_modes()
        self._apply_sidebar_style()

    def _build_playback_bar(self) -> QWidget:
        """Transport bar under the canvas: step buttons, frame scrubber, FPS."""
        bar = QWidget()
        bar.setObjectName("SolarPlaybackBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(4)

        self.rewind_btn = QPushButton()
        self.prev_btn = QPushButton()
        self.play_btn = QPushButton()
        self.pause_btn = QPushButton()
        self.next_btn = QPushButton()
        transport = (
            (self.rewind_btn, QStyle.SP_MediaSkipBackward, tr("Rewind to the first frame")),
            (self.prev_btn, QStyle.SP_MediaSeekBackward, tr("Previous frame")),
            (self.play_btn, QStyle.SP_MediaPlay, tr("Play the sequence")),
            (self.pause_btn, QStyle.SP_MediaPause, tr("Pause")),
            (self.next_btn, QStyle.SP_MediaSeekForward, tr("Next frame")),
        )
        for btn, icon, tip in transport:
            btn.setIcon(self.style().standardIcon(icon))
            btn.setToolTip(tip)
            btn.setFixedWidth(40)
            btn.setCursor(Qt.PointingHandCursor)
            layout.addWidget(btn)

        layout.addSpacing(8)
        self.frame_slider = QSlider(Qt.Horizontal)
        self.frame_slider.setRange(0, 0)
        self.frame_slider.setEnabled(False)
        self.frame_slider.setToolTip(tr("Scrub through the loaded frame sequence."))
        layout.addWidget(self.frame_slider, 1)
        self.frame_label = QLabel(tr("Frame 0 / 0"))
        self.frame_label.setObjectName("SolarFrameLabel")
        self.frame_label.setMinimumWidth(96)
        self.frame_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.frame_label)

        layout.addSpacing(8)
        speed_label = QLabel(tr("Speed"))
        speed_label.setObjectName("SolarFieldLabel")
        layout.addWidget(speed_label)
        self.fps_spin = QDoubleSpinBox()
        self.fps_spin.setRange(1.0, 30.0)
        self.fps_spin.setDecimals(1)
        self.fps_spin.setSingleStep(1.0)
        self.fps_spin.setValue(8.0)
        self.fps_spin.setSuffix(" fps")
        self.fps_spin.setToolTip(
            tr("Frames per second — used for playback here and for exported movies.")
        )
        layout.addWidget(self.fps_spin)
        return bar

    def _make_sidebar_groups_collapsible(self) -> None:
        """Accordion behaviour: each sidebar group collapses to its title."""
        make_groups_collapsible(
            self.controls_panel,
            on_expand=self._reapply_gating,
            settings=self._app_settings(),
            settings_key=SIDEBAR_SECTIONS_SETTINGS_KEY,
        )

    @staticmethod
    def _set_group_title_arrow(group: QGroupBox, expanded: bool) -> None:
        set_group_expanded(group, expanded)

    def _on_sidebar_group_toggled(self, group: QGroupBox, expanded: bool) -> None:
        set_group_expanded(group, bool(expanded))
        if expanded:
            # Opening a card re-shows its children wholesale, so restore the
            # real gating/visibility state.
            self._reapply_gating()

    def _reapply_gating(self) -> None:
        """Re-derive every enable/visibility rule from the current state."""
        self._set_loaded_state(bool(self._map_frames))
        self._apply_observable_download_gating()
        self._apply_instrument_visibility()
        self._on_frame_size_changed()
        self._sync_nrgf_enabled()
        # Expanding a card re-shows its content's direct children, undoing the
        # source-specific hiding done when the PFSS card was built, so the
        # per-source widgets have to be re-derived here.
        self._on_pfss_source_changed()
        self._sync_pfss_seed_modes()

    def _set_sidebar_collapsed(self, collapsed: bool, *, animate: bool = True) -> None:
        """Slide the controls sidebar away (or back) to maximise the plot area."""
        collapsed = bool(collapsed)
        self._sidebar_collapsed = collapsed
        self.sidebar_toggle_btn.setArrowType(Qt.RightArrow if collapsed else Qt.LeftArrow)
        self.sidebar_toggle_btn.setToolTip(
            tr("Show the controls sidebar") if collapsed else tr("Hide the controls sidebar")
        )
        if collapsed:
            self.controls_scroll.setMinimumWidth(0)
        end_width = 0 if collapsed else self._sidebar_max_width

        def _finish() -> None:
            # Belt-and-braces: pin the splitter panes so the collapse holds even
            # where max-width alone would not move the splitter.
            total = max(1, sum(self.main_splitter.sizes()))
            if collapsed:
                self.main_splitter.setSizes([0, total])
            else:
                self.controls_scroll.setMinimumWidth(self._sidebar_min_width)
                self.controls_scroll.setMaximumWidth(self._sidebar_max_width)
                open_width = self._sidebar_min_width + 40
                self.main_splitter.setSizes([open_width, max(total - open_width, 1)])

        if animate:
            animation = QPropertyAnimation(self.controls_scroll, b"maximumWidth", self)
            animation.setDuration(220)
            animation.setStartValue(self.controls_scroll.width())
            animation.setEndValue(end_width)
            animation.setEasingCurve(QEasingCurve.InOutCubic)
            animation.finished.connect(_finish)
            self._sidebar_animation = animation  # keep alive for the duration
            animation.start()
        else:
            self.controls_scroll.setMaximumWidth(end_width)
            _finish()
        try:
            self._app_settings().setValue("solar_analysis/sidebar_collapsed", collapsed)
        except Exception:
            pass

    def _build_menu_bar(self) -> None:
        # The one project: these act on the main window's .efaproj, which holds
        # this window's analysis alongside the radio and GCS work.
        self.project_menu = self.menuBar().addMenu(tr("Project"))
        self.open_project_action = QAction(tr("Open Project…"), self)
        self.save_project_action = QAction(tr("Save Project"), self)
        self.save_project_action.setShortcut("Ctrl+S")
        self.save_project_as_action = QAction(tr("Save Project As…"), self)
        self.save_project_as_action.setShortcut("Ctrl+Shift+S")
        self.project_menu.addAction(self.open_project_action)
        self.project_menu.addSeparator()
        self.project_menu.addAction(self.save_project_action)
        self.project_menu.addAction(self.save_project_as_action)

        self.data_menu = self.menuBar().addMenu(tr("Data"))
        self.fetch_action = QAction(tr("Fetch Archive Records"), self)
        self.find_latest_action = QAction(tr("Find Latest Available"), self)
        self.live_preview_action = QAction(tr("SOHO Live Preview (Helioviewer)"), self)
        self.load_selected_action = QAction(tr("Load Selected (to cache)"), self)
        self.save_disk_action = QAction(tr("Save Selected to Disk…"), self)
        self.upload_action = QAction(tr("Upload FITS Files"), self)
        self.use_analyzer_action = QAction(tr("Use Analyzer Window"), self)
        self.stop_action = QAction(tr("Stop Download/Search"), self)
        self.reset_all_action = QAction(tr("Reset All (clear cache && defaults)"), self)
        for action in (
            self.fetch_action,
            self.find_latest_action,
            self.live_preview_action,
            self.load_selected_action,
            self.save_disk_action,
            self.upload_action,
            self.use_analyzer_action,
            self.stop_action,
        ):
            self.data_menu.addAction(action)
        self.data_menu.addSeparator()
        self.data_menu.addAction(self.reset_all_action)

        self.analysis_menu = self.menuBar().addMenu(tr("Analysis"))
        self.plot_action = QAction(tr("Plot Frames"), self)
        self.running_diff_action = QAction(tr("Running Difference"), self)
        self.composite_action = QAction(tr("Composite"), self)
        self.detect_regions_action = QAction(tr("Identify Active Regions"), self)
        self.labels_action = QAction(tr("Fetch NOAA/HEK Labels"), self)
        self.compare_viewpoint_action = QAction(tr("Compare Viewpoint…"), self)
        self.gcs_fitting_action = QAction(tr("GCS CME Fitting…"), self)
        self.reset_frames_action = QAction(tr("Reset Loaded Frames"), self)
        for action in (
            self.plot_action,
            self.running_diff_action,
            self.composite_action,
            self.detect_regions_action,
            self.labels_action,
            self.compare_viewpoint_action,
            self.gcs_fitting_action,
            self.reset_frames_action,
        ):
            self.analysis_menu.addAction(action)

        self.movie_menu = self.menuBar().addMenu(tr("Movie"))
        self.rewind_action = QAction(tr("Rewind"), self)
        self.previous_action = QAction(tr("Back"), self)
        self.play_action = QAction(tr("Play"), self)
        self.pause_action = QAction(tr("Pause"), self)
        self.next_action = QAction(tr("Forward"), self)
        self.build_movie_action = QAction(tr("Build Movie"), self)
        for action in (
            self.rewind_action,
            self.previous_action,
            self.play_action,
            self.pause_action,
            self.next_action,
            self.build_movie_action,
        ):
            self.movie_menu.addAction(action)

        self.export_menu = self.menuBar().addMenu(tr("Export"))
        self.export_plot_action = QAction(tr("Export Plot"), self)
        self.export_crop_action = QAction(tr("Export Cropped FITS"), self)
        self.export_regions_action = QAction(tr("Export Regions CSV"), self)
        self.quick_mp4_action = QAction(tr("Export MP4"), self)
        for action in (
            self.export_plot_action,
            self.export_crop_action,
            self.export_regions_action,
            self.quick_mp4_action,
        ):
            self.export_menu.addAction(action)

        # "About" is its own top-level menu, sitting to the right of Export.
        self.about_menu = self.menuBar().addMenu(tr("About"))
        self.about_action = QAction(tr("About Solar Image Analysis…"), self)
        # macOS auto-relocates actions whose text looks like "About…" into the
        # native application menu (the default TextHeuristicRole), which would
        # make this vanish from the window's own menu bar. NoRole keeps it here,
        # visibly under the About menu, on every platform.
        self.about_action.setMenuRole(QAction.MenuRole.NoRole)
        self.about_action.triggered.connect(self._show_about_dialog)
        self.about_menu.addAction(self.about_action)

        self._sync_menu_action_state(loaded=False)

    def _show_about_dialog(self) -> None:
        """Beta notice for the solar image analysis window with a link to report
        issues on GitHub."""
        box = QMessageBox(self)
        box.setWindowTitle(tr("About Solar Image Analysis"))
        box.setIcon(QMessageBox.Information)
        box.setTextFormat(Qt.RichText)
        box.setText(tr("<b>Solar Image Analysis</b><br>{solar_window_version} (Experimental)").format(solar_window_version=SOLAR_WINDOW_VERSION))
        box.setInformativeText(
            tr("<p>This window is an <b>experimental beta</b> feature. Some tools may be incomplete, change "
               "between releases, or behave unexpectedly &mdash; please double-check any results before "
               "relying on them for scientific work.</p><p>Found a bug or have a suggestion? Please submit it "
               "via GitHub issues at <a href=\"{solar_issues_url}\">{solar_issues_url}</a>. Including the "
               "steps to reproduce and, where possible, the data you were working with helps a great deal.</p>").format(solar_issues_url=SOLAR_ISSUES_URL)
        )
        # Make the issues link clickable and open in the user's browser.
        label = box.findChild(QLabel, "qt_msgbox_informativelabel")
        if label is not None:
            label.setOpenExternalLinks(True)
            label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    def _on_theme_changed(self, _dark: bool = False) -> None:
        self._apply_sidebar_style()
        # The side panels' graphs are pyqtgraph, which no stylesheet reaches.
        dark = self._is_dark_ui()
        for panel in (getattr(self, "tracking_panel", None), getattr(self, "surface_panel", None)):
            if panel is not None and hasattr(panel, "apply_theme"):
                panel.apply_theme(dark=dark)

    def _apply_sidebar_style(self) -> None:
        """Theme-aware stylesheet for the whole window (sidebar + viewer)."""
        central = self.centralWidget()
        if central is None:
            return
        dark = self._is_dark_ui()
        if dark:
            panel_bg = "#0f1522"
            viewer_bg = "#0b101a"
            card_bg = "#161f30"
            border = "#2c3a52"
            field_bg = "#0e1626"
            field_border = "#34435d"
            text = "#e7edf7"
            muted = "#9aa9c0"
            disabled_text = "#7c8ba1"
            disabled_bg = "#1b2434"
            accent = "#4f8ff7"
            accent_hover = "#3c7ce4"
            accent_soft = "#16365f"
            accent_muted = "#7ea6dd"
            hover = "#1e2940"
            warn_bg = "#3d3112"
            warn_border = "#7a5d1a"
            warn_text = "#f4d38a"
        else:
            panel_bg = "#eef2f8"
            viewer_bg = "#e7edf5"
            card_bg = "#ffffff"
            border = "#d3dce9"
            field_bg = "#f9fbfe"
            field_border = "#c3d0e2"
            text = "#1c2637"
            muted = "#5c6d85"
            disabled_text = "#8a97ab"
            disabled_bg = "#eef2f8"
            accent = "#0f62d8"
            accent_hover = "#0d55bb"
            accent_soft = "#e3eeff"
            accent_muted = "#7ba3dd"
            hover = "#f0f5fc"
            warn_bg = "#fff4dc"
            warn_border = "#efc777"
            warn_text = "#7a5200"
        mono_font = preferred_monospace_font_family()
        central.setStyleSheet(
            f"""
            QScrollArea#SolarControlsScroll {{
                background: {panel_bg};
                border: 0px;
                border-right: 1px solid {border};
            }}
            QWidget#SolarControlsPanel {{
                background: {panel_bg};
            }}
            QWidget#SolarViewerPanel {{
                background: {viewer_bg};
            }}
            QWidget#SolarViewerHeader,
            QWidget#SolarPlaybackBar {{
                background: {card_bg};
                border: 1px solid {border};
                border-radius: 8px;
            }}
            QWidget#SolarMeasureBar,
            QWidget#SolarDetailsPanel {{
                background: transparent;
            }}
            QWidget#CollapsibleSection {{
                background: {card_bg};
                border: 1px solid {border};
                border-radius: 12px;
            }}
            QWidget#SectionBody {{
                background: transparent;
            }}
            /* The header row is the whole control: click anywhere on it. */
            QToolButton#SectionHeader {{
                background: transparent;
                border: none;
                border-radius: 12px;
                padding: 9px 12px;
                text-align: left;
                font-size: 15px;
                font-weight: 600;
                color: {text};
            }}
            QToolButton#SectionHeader:hover {{
                background: {field_bg};
            }}
            QGroupBox[sectionBody="true"] {{
                background: transparent;
                border: none;
                margin: 0px;
                padding: 0px;
                font-weight: 400;
                color: {text};
            }}
            QLabel {{
                color: {text};
                background: transparent;
            }}
            QLabel#SolarPlotTitle {{
                font-weight: 600;
            }}
            QLabel#SolarCoordReadout {{
                color: {muted};
                font-family: "{mono_font}", monospace;
            }}
            QLabel#SolarQuicklookBadge {{
                color: {warn_text};
                background: {warn_bg};
                border: 1px solid {warn_border};
                border-radius: 6px;
                padding: 2px 8px;
                font-weight: 600;
            }}
            QLabel#SolarFrameLabel,
            QLabel#SolarLoadSummary,
            QLabel#SolarResultsStatus,
            QLabel#SolarHintLabel,
            QLabel#SizeEstimateLabel {{
                color: {muted};
            }}
            QLabel#SolarFieldLabel {{
                color: {muted};
                font-size: 11px;
                font-weight: 600;
            }}
            QLabel#SolarSubheading {{
                color: {muted};
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 1px;
                margin-top: 6px;
            }}
            QLineEdit,
            QComboBox,
            QDateTimeEdit,
            QSpinBox,
            QDoubleSpinBox {{
                min-height: 24px;
                padding: 2px 8px;
                border: 1px solid {field_border};
                border-radius: 7px;
                background: {field_bg};
                color: {text};
                selection-background-color: {accent};
                selection-color: #ffffff;
            }}
            QLineEdit:focus,
            QComboBox:focus,
            QDateTimeEdit:focus,
            QSpinBox:focus,
            QDoubleSpinBox:focus {{
                border-color: {accent};
            }}
            QLineEdit:disabled,
            QComboBox:disabled,
            QDateTimeEdit:disabled,
            QSpinBox:disabled,
            QDoubleSpinBox:disabled {{
                color: {disabled_text};
                background: {disabled_bg};
            }}
            QComboBox QAbstractItemView {{
                background: {card_bg};
                color: {text};
                border: 1px solid {border};
                selection-background-color: {accent_soft};
                selection-color: {text};
            }}
            QTableWidget {{
                border: 1px solid {border};
                border-radius: 8px;
                background: {field_bg};
                color: {text};
                gridline-color: {border};
                alternate-background-color: {card_bg};
                selection-background-color: {accent_soft};
                selection-color: {text};
            }}
            QHeaderView::section {{
                background: {disabled_bg};
                color: {muted};
                border: 0px;
                border-bottom: 1px solid {border};
                border-right: 1px solid {border};
                padding: 5px 6px;
                font-weight: 600;
            }}
            QTableCornerButton::section {{
                background: {disabled_bg};
                border: 0px;
            }}
            QPushButton {{
                min-height: 22px;
                padding: 3px 12px;
                border: 1px solid {field_border};
                border-radius: 7px;
                background: {card_bg};
                color: {text};
                font-weight: 500;
            }}
            QPushButton:hover {{
                background: {hover};
                border-color: {accent};
            }}
            QPushButton:pressed {{
                background: {accent_soft};
            }}
            QPushButton:checked {{
                background: {accent};
                border-color: {accent};
                color: #ffffff;
            }}
            QPushButton:disabled {{
                background: {disabled_bg};
                color: {disabled_text};
                border-color: {border};
            }}
            QPushButton#SolarPrimaryAction {{
                min-height: 26px;
                background: {accent};
                border-color: {accent};
                color: #ffffff;
                font-weight: 700;
            }}
            QPushButton#SolarPrimaryAction:hover {{
                background: {accent_hover};
            }}
            QPushButton#SolarPrimaryAction:disabled {{
                background: {accent_soft};
                color: {accent_muted};
                border-color: transparent;
            }}
            QWidget#SolarMeasureBar QPushButton {{
                min-height: 22px;
                padding: 2px 11px;
                border-radius: 12px;
            }}
            QWidget#SolarPlaybackBar QPushButton {{
                min-height: 26px;
                padding: 2px 6px;
                border-radius: 6px;
                background: transparent;
                border: 1px solid transparent;
            }}
            QWidget#SolarPlaybackBar QPushButton:hover {{
                background: {hover};
                border-color: {border};
            }}
            QWidget#SolarPlaybackBar QPushButton:disabled {{
                background: transparent;
                color: {disabled_text};
            }}
            QCheckBox {{
                color: {text};
                spacing: 7px;
                background: transparent;
            }}
            QCheckBox:disabled {{
                color: {disabled_text};
            }}
            QCheckBox::indicator {{
                width: 15px;
                height: 15px;
                border-radius: 4px;
                border: 1px solid {field_border};
                background: {field_bg};
            }}
            QCheckBox::indicator:hover {{
                border-color: {accent};
            }}
            QCheckBox::indicator:checked {{
                background: {accent};
                border-color: {accent};
            }}
            QCheckBox::indicator:checked:disabled {{
                background: {border};
                border-color: {border};
            }}
            QCheckBox::indicator:disabled {{
                background: {disabled_bg};
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                border-radius: 2px;
                background: {field_border};
            }}
            QSlider::sub-page:horizontal {{
                background: {accent};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
                background: {accent};
            }}
            QSlider::handle:horizontal:hover {{
                background: {accent_hover};
            }}
            QSlider::handle:horizontal:disabled {{
                background: {disabled_text};
            }}
            QSlider::sub-page:horizontal:disabled {{
                background: {border};
            }}
            QToolButton {{
                border: none;
                background: transparent;
                color: {text};
                padding: 2px 6px;
                border-radius: 6px;
                font-weight: 600;
            }}
            QToolButton:hover {{
                background: {hover};
            }}
            QToolButton#SolarSidebarHandle {{
                background: {card_bg};
                border: 1px solid {border};
                border-radius: 6px;
            }}
            QToolButton#SolarSidebarHandle:hover {{
                background: {hover};
                border-color: {accent};
            }}
            QTextEdit {{
                background: {field_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 4px;
            }}
            /* Side panel tabs (CME Tracking / Surface): the measure bar's pills. */
            QTabWidget#SolarMeasureSideTabs::pane {{
                border: 0px;
                background: transparent;
                top: 2px;
            }}
            QTabWidget#SolarMeasureSideTabs QTabBar::tab {{
                min-height: 22px;
                padding: 3px 14px;
                margin: 0px 6px 4px 6px;
                border: 1px solid {field_border};
                border-radius: 12px;
                background: {card_bg};
                color: {text};
                font-weight: 500;
            }}
            QTabWidget#SolarMeasureSideTabs QTabBar::tab:hover {{
                background: {hover};
                border-color: {accent};
            }}
            QTabWidget#SolarMeasureSideTabs QTabBar::tab:selected {{
                background: {accent};
                border-color: {accent};
                color: #ffffff;
            }}
            QTabWidget#SolarMeasureSideTabs QTabBar::tab:disabled {{
                background: {disabled_bg};
                color: {disabled_text};
                border-color: {border};
            }}
            QScrollArea#SolarSurfaceScroll,
            QWidget#SolarSurfaceContent {{
                background: transparent;
                border: 0px;
            }}
            QLabel#SolarSurfaceResult {{
                background: {card_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 6px 8px;
            }}
            QSplitter::handle {{
                background: transparent;
            }}
            QSplitter::handle:hover {{
                background: {accent_soft};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {field_border};
                border-radius: 5px;
                min-height: 30px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {muted};
            }}
            QScrollBar:horizontal {{
                background: transparent;
                height: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:horizontal {{
                background: {field_border};
                border-radius: 5px;
                min-width: 30px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: {muted};
            }}
            QScrollBar::add-line, QScrollBar::sub-line {{
                width: 0px;
                height: 0px;
            }}
            QScrollBar::add-page, QScrollBar::sub-page {{
                background: transparent;
            }}
            """
        )

    def _is_dark_ui(self) -> bool:
        theme = getattr(self, "theme", None)
        if theme is not None and hasattr(theme, "is_dark"):
            try:
                return bool(theme.is_dark())
            except Exception:
                pass
        return self.palette().color(self.backgroundRole()).lightness() < 128

    def _build_data_source_group(self, parent_layout: QVBoxLayout) -> None:
        group = QGroupBox(tr("Data Source"))
        self.data_source_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        parent_layout.addWidget(group)

        self.search_btn = QPushButton(tr("Fetch Records"))
        self.search_btn.setObjectName("SolarPrimaryAction")
        self.search_btn.setToolTip(
            tr("Search the archive for the selected observable and time range.\n"
               "Matching records appear below in Archive Results.")
        )
        self.find_latest_btn = QPushButton(tr("Find Latest"))
        self.find_latest_btn.setToolTip(
            tr("Jump to the newest data actually available in the archive for the selected observable.\n"
               "Especially useful for SOHO/LASCO, whose calibrated FITS archive can lag real time by many\n"
               "months. This scans the archive backwards and may take up to a minute or two.")
        )
        self.live_preview_btn = QPushButton(tr("Live Preview (Helioviewer)"))
        self.live_preview_btn.setToolTip(
            tr("Show the newest SOHO/LASCO C2/C3 or SOHO/EIT quicklook image from Helioviewer\n"
               "(updated within ~an hour). A near-real-time browse image for situational\n"
               "awareness — not analysis-grade FITS.")
        )
        self.load_local_btn = QPushButton(tr("Upload FITS…"))
        self.load_local_btn.setToolTip(tr("Load solar FITS files straight from disk — no archive search needed."))
        self.use_analyzer_btn = QPushButton(tr("Use Analyzer Time Window"))
        self.use_analyzer_btn.setToolTip(
            tr("Copy the start/end times from the main e-Callisto analyzer window, so the\n"
               "solar images match the radio burst you are looking at.")
        )
        self.stop_btn = QPushButton(tr("Stop", "button"))
        self.stop_btn.setEnabled(False)
        self.stop_btn.setToolTip(tr("Cancel the running search or download. Completed files stay in the cache."))

        # Observable selector: AIA EUV/UV channels, HMI line-of-sight products,
        # SOHO/LASCO coronagraph detectors, STEREO/SECCHI detectors and GOES/SUVI
        # passbands. userData is a tuple: ("AIA", wavelength_float),
        # ("HMI", product_str), ("LASCO", "C2"/"C3"),
        # ("SECCHI", (spacecraft, detector, wavelength_or_None)) or ("SUVI", wavelength_float).
        self.wavelength_combo = QComboBox()
        self.wavelength_combo.setToolTip(
            tr("Choose the observable: an SDO/AIA wavelength, an SDO/HMI product, a "
               "SOHO/LASCO coronagraph, a STEREO/SECCHI detector (EUVI/COR1/COR2/HI1/HI2) "
               "or a GOES/SUVI passband.")
        )
        populate_observable_combo(self.wavelength_combo)
        self.wavelength_combo.setCurrentIndex(self.wavelength_combo.findText(tr("AIA {value} A").format(value=193)))

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        start_default = now - timedelta(hours=2)
        self.start_dt_edit = QDateTimeEdit(QDateTime(start_default))
        self.end_dt_edit = QDateTimeEdit(QDateTime(now))
        for edit in (self.start_dt_edit, self.end_dt_edit):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")

        self.sample_seconds_spin = QSpinBox()
        self.sample_seconds_spin.setRange(0, 3600)
        self.sample_seconds_spin.setValue(120)
        self.sample_seconds_spin.setToolTip(tr("Temporal cadence in seconds. High resolution still uses this cadence to limit frame count."))
        self.max_records_spin = QSpinBox()
        self.max_records_spin.setRange(1, 5000)
        self.max_records_spin.setValue(120)
        self.high_resolution_check = QCheckBox(tr("High resolution AIA (best crop)"))
        self.high_resolution_check.setChecked(False)
        self.high_resolution_check.setToolTip(
            tr("Request SunPy/VSO full-resolution AIA products. Files are larger, but cropped views preserve more detail.")
        )

        # What to download: the archive's full FITS, a reduced FITS, or a
        # Helioviewer JP2 quicklook (see data_products). Items an observable
        # does not offer are greyed out with the reason as their tooltip.
        self.product_combo = QComboBox()
        for product in PRODUCTS:
            self.product_combo.addItem(tr(PRODUCT_LABELS[product]), userData=product)
        self.product_combo.setToolTip(
            tr("FITS · full resolution: the archive's own calibrated files (largest, slowest).\n"
               "FITS · reduced size: smaller SDO FITS — AIA synoptic 1024² frames (no e-mail)\n"
               "  or JSOC server-side binning/cutouts (needs the JSOC e-mail).\n"
               "JP2 · quicklook: Helioviewer JPEG2000 browse images — a few hundred KB each and\n"
               "  listed in seconds. Their pixels are 8-bit display values, so they are for\n"
               "  inspection; intensity-based tools are disabled for them.")
        )
        self.jp2_size_combo = QComboBox()
        for max_px in JP2_MAX_PX_OPTIONS:
            self.jp2_size_combo.addItem(tr(JP2_MAX_PX_LABELS[max_px]), userData=max_px)
        self.jp2_size_combo.setCurrentIndex(self.jp2_size_combo.findData(DEFAULT_JP2_MAX_PX))
        self.jp2_size_combo.setToolTip(
            tr("Largest side a JP2 frame is decoded to. JPEG2000 decodes at ½ or ¼ size\n"
               "almost for free, which keeps long AIA/HMI sequences (4096² natively) light.\n"
               "The download is the same either way; coordinates stay exact.")
        )
        # The product the user picked. The combo can show another one when the
        # observable does not offer it (SUVI has no JP2), and returns to this
        # as soon as the observable does.
        self._preferred_product = PRODUCT_FITS_FULL
        self._preferred_reduced_size = SIZE_SYNOPTIC
        self._syncing_product = False

        self.source_combo = QComboBox()
        self.source_combo.addItem(tr("Auto (JSOC → VSO)"), userData="auto")
        self.source_combo.addItem(tr("JSOC (fast)"), userData="jsoc")
        self.source_combo.addItem(tr("VSO (classic)"), userData="vso")
        self.source_combo.setToolTip(
            tr("JSOC returns direct, compressed AIA files and is usually much faster than VSO.\n"
               "Auto tries JSOC first and falls back to VSO automatically.\n"
               "JSOC requires a one-time registered notify e-mail (set at right).")
        )
        self.jsoc_email_edit = QLineEdit()
        self.jsoc_email_edit.setPlaceholderText(tr("you@example.org (register at JSOC)"))
        self.jsoc_email_edit.setToolTip(
            tr("Your JSOC export e-mail. Register once (free) at:\n"
               "https://jsoc.stanford.edu/ajax/register_email.html")
        )

        self.frame_size_combo = QComboBox()
        self.frame_size_combo.addItem(tr("Full disk (4096²)"), userData=SIZE_FULL)
        self.frame_size_combo.addItem(tr("Synoptic 1024² (no e-mail)"), userData=SIZE_SYNOPTIC)
        self.frame_size_combo.addItem(tr("Binned ½ (2048²)"), userData=SIZE_BIN2)
        self.frame_size_combo.addItem(tr("Binned ¼ (1024²)"), userData=SIZE_BIN4)
        self.frame_size_combo.addItem(tr("Cutout (region)"), userData=SIZE_CUTOUT)
        self.frame_size_combo.setToolTip(
            tr("Smaller frames download much faster.\n"
               "Synoptic: JSOC's 1024² level-1.5 AIA archive over plain HTTP, no e-mail\n"
               "  needed (2-min cadence; about a week behind real time, with a 3-min\n"
               "  near-real-time set covering the latest days).\n"
               "Binned and cutout frames are produced server-side by JSOC, so only the\n"
               "  reduced data is transferred (these need the JSOC e-mail).")
        )

        # Cutout centre/box (arcsec from disk centre), shown only for Cutout mode.
        self.cutout_widget = QWidget()
        cutout_layout = QGridLayout(self.cutout_widget)
        cutout_layout.setContentsMargins(0, 0, 0, 0)
        cutout_layout.setHorizontalSpacing(6)
        cutout_layout.setVerticalSpacing(4)
        self.cutout_x_spin = self._make_arcsec_spin(0.0)
        self.cutout_y_spin = self._make_arcsec_spin(0.0)
        self.cutout_w_spin = self._make_arcsec_spin(500.0)
        self.cutout_h_spin = self._make_arcsec_spin(500.0)
        for spin in (self.cutout_w_spin, self.cutout_h_spin):
            spin.setRange(20.0, 2400.0)
        cutout_layout.addWidget(QLabel(tr("Centre X″")), 0, 0)
        cutout_layout.addWidget(QLabel(tr("Centre Y″")), 0, 1)
        cutout_layout.addWidget(self.cutout_x_spin, 1, 0)
        cutout_layout.addWidget(self.cutout_y_spin, 1, 1)
        cutout_layout.addWidget(QLabel(tr("Width″")), 2, 0)
        cutout_layout.addWidget(QLabel(tr("Height″")), 2, 1)
        cutout_layout.addWidget(self.cutout_w_spin, 3, 0)
        cutout_layout.addWidget(self.cutout_h_spin, 3, 1)
        self.cutout_widget.setVisible(False)

        self.size_estimate_label = QLabel("")
        self.size_estimate_label.setWordWrap(True)
        self.size_estimate_label.setObjectName("SizeEstimateLabel")

        row = 0
        layout.addWidget(self._field_label(tr("Observable")), row, 0, 1, 2)
        row += 1
        layout.addWidget(self.wavelength_combo, row, 0, 1, 2)

        row += 1
        layout.addWidget(self._field_label(tr("Start (UTC)")), row, 0)
        layout.addWidget(self._field_label(tr("End (UTC)")), row, 1)
        row += 1
        layout.addWidget(self.start_dt_edit, row, 0)
        layout.addWidget(self.end_dt_edit, row, 1)

        row += 1
        layout.addWidget(self._field_label(tr("Cadence (s)")), row, 0)
        layout.addWidget(self._field_label(tr("Max records")), row, 1)
        row += 1
        layout.addWidget(self.sample_seconds_spin, row, 0)
        layout.addWidget(self.max_records_spin, row, 1)

        row += 1
        layout.addWidget(self.use_analyzer_btn, row, 0, 1, 2)

        row += 1
        layout.addWidget(self._subheading(tr("Download options")), row, 0, 1, 2)
        row += 1
        layout.addWidget(self._field_label(tr("Product")), row, 0, 1, 2)
        row += 1
        layout.addWidget(self.product_combo, row, 0, 1, 2)
        row += 1
        layout.addWidget(self._field_label(tr("Source")), row, 0)
        layout.addWidget(self._field_label(tr("JSOC notify e-mail")), row, 1)
        row += 1
        layout.addWidget(self.source_combo, row, 0)
        layout.addWidget(self.jsoc_email_edit, row, 1)

        row += 1
        layout.addWidget(self._field_label(tr("Frame size")), row, 0)
        # One cell, two combos: the FITS sizes, or the JP2 decode size.
        self.frame_size_stack = QStackedWidget()
        self.frame_size_stack.addWidget(self.frame_size_combo)
        self.frame_size_stack.addWidget(self.jp2_size_combo)
        self.frame_size_stack.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout.addWidget(self.frame_size_stack, row, 1)
        row += 1
        layout.addWidget(self.cutout_widget, row, 0, 1, 2)
        row += 1
        layout.addWidget(self.high_resolution_check, row, 0, 1, 2)
        row += 1
        layout.addWidget(self.size_estimate_label, row, 0, 1, 2)

        row += 1
        layout.addWidget(self.search_btn, row, 0)
        layout.addWidget(self.stop_btn, row, 1)
        row += 1
        layout.addWidget(self.find_latest_btn, row, 0)
        layout.addWidget(self.load_local_btn, row, 1)
        row += 1
        layout.addWidget(self.live_preview_btn, row, 0, 1, 2)

    def _build_archive_results_group(self, parent_layout: QVBoxLayout) -> None:
        self.archive_results_group = QGroupBox(tr("Archive Results"))
        self.archive_results_group.setMinimumHeight(300)
        self.archive_results_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout = QVBoxLayout(self.archive_results_group)
        layout.setContentsMargins(10, 16, 10, 10)
        layout.setSpacing(8)
        parent_layout.addWidget(self.archive_results_group)

        self.archive_results_status_label = QLabel(tr("Run Fetch to list matching archive files."))
        self.archive_results_status_label.setObjectName("SolarResultsStatus")
        self.archive_results_status_label.setWordWrap(True)
        layout.addWidget(self.archive_results_status_label)

        self.select_all_results_btn = QPushButton(tr("Select All"))
        self.deselect_all_results_btn = QPushButton(tr("Deselect All"))
        self.save_disk_btn = QPushButton(tr("Save to Disk…"))
        self.save_disk_btn.setToolTip(
            tr("Download the checked rows to a folder you choose (kept on disk).\n"
               "Use 'Load Selected' instead to download into the working cache.")
        )
        self.select_all_results_btn.setEnabled(False)
        self.deselect_all_results_btn.setEnabled(False)
        self.save_disk_btn.setEnabled(False)
        select_buttons = QWidget()
        select_row = QHBoxLayout(select_buttons)
        select_row.setContentsMargins(0, 0, 0, 0)
        select_row.addWidget(self.select_all_results_btn)
        select_row.addWidget(self.deselect_all_results_btn)
        select_row.addStretch(1)
        layout.addWidget(ResponsiveRow([(select_buttons, 1), (self.save_disk_btn, 0)]))

        self.results_table = QTableWidget(0, 5)
        self.results_table.setObjectName("SolarArchiveResultsTable")
        self.results_table.setHorizontalHeaderLabels([tr("Use"), tr("Start UTC"), tr("Source"), tr("Size"), tr("File ID")])
        self.results_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.results_table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.results_table.setMinimumHeight(225)
        self.results_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setWordWrap(False)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.verticalHeader().setDefaultSectionSize(26)
        self.results_table.setShowGrid(False)
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.results_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.results_table.horizontalHeader().setMinimumSectionSize(42)
        self.results_table.setColumnWidth(0, 46)
        self.results_table.setColumnWidth(1, 150)
        self.results_table.setColumnWidth(2, 72)
        self.results_table.setColumnWidth(3, 72)
        layout.addWidget(self.results_table)

        # The step-2 action sits right under the table it acts on.
        self.download_load_btn = QPushButton(tr("Load Selected"))
        self.download_load_btn.setObjectName("SolarPrimaryAction")
        self.download_load_btn.setEnabled(False)
        self.download_load_btn.setToolTip(
            tr("Download the checked rows into the working cache and load them for analysis.")
        )
        layout.addWidget(self.download_load_btn)

    def _build_mode_group(self, parent_layout: QVBoxLayout) -> None:
        group = QGroupBox(tr("Analysis"))
        self.mode_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        # What is actually in memory right now (instrument, frame count, config).
        self.load_summary_label = QLabel(tr("No data loaded."))
        self.load_summary_label.setObjectName("SolarLoadSummary")
        self.load_summary_label.setWordWrap(True)

        self.plot_mode_btn = QPushButton(tr("Plot Frames"))
        self.plot_mode_btn.setObjectName("SolarPrimaryAction")
        self.plot_mode_btn.setToolTip(tr("Render the loaded solar frame sequence in the embedded plot area."))
        self.difference_mode_btn = QPushButton(tr("Running Diff"))
        self.base_diff_btn = QPushButton(tr("Base Diff"))
        self.base_diff_btn.setToolTip(tr("Show each frame minus the first frame (eruptions, dimmings, EUV waves)."))
        self.composite_btn = QPushButton(tr("Composite"))
        self.composite_btn.setToolTip(
            tr("AIA RGB tri-colour from the first 3 frames — or, with a magnetogram overlay\n"
               "loaded, AIA with HMI polarity contours (red = +, blue = −).")
        )
        self.magnetogram_btn = QPushButton(tr("Mag Overlay…"))
        self.magnetogram_btn.setToolTip(
            tr("Load an HMI magnetogram FITS to overlay as ± polarity contours on the\n"
               "current AIA frame when you click Composite.")
        )
        self.mag_threshold_spin = QSpinBox()
        self.mag_threshold_spin.setRange(10, 2000)
        self.mag_threshold_spin.setSingleStep(10)
        self.mag_threshold_spin.setValue(100)
        self.mag_threshold_spin.setSuffix(" G")
        self.mag_threshold_spin.setToolTip(tr("Magnetogram contour level (Gauss)."))
        self.lightcurve_btn = QPushButton(tr("Light Curve"))
        self.lightcurve_btn.setToolTip(
            tr("Plot region intensity (DN/s) vs time, with the e-Callisto radio burst window overlaid\n"
               "so the EUV brightening can be timed against the radio burst.")
        )
        self.detect_regions_btn = QPushButton(tr("Active Regions"))
        self.fetch_labels_btn = QPushButton(tr("NOAA/HEK Labels"))
        self.compare_viewpoint_btn = QPushButton(tr("Compare Viewpoint…"))
        self.compare_viewpoint_btn.setToolTip(
            tr("Fetch a second observable near this frame's time (e.g. STEREO vs the\n"
               "Earth view), reproject it onto the current view and compare side-by-side\n"
               "with a blink toggle.")
        )
        self.reset_loaded_btn = QPushButton(tr("Reset Frames"))
        layout.addWidget(self.load_summary_label, 0, 0, 1, 2)
        layout.addWidget(self.plot_mode_btn, 1, 0, 1, 2)
        layout.addWidget(self.difference_mode_btn, 2, 0)
        layout.addWidget(self.base_diff_btn, 2, 1)
        layout.addWidget(self.composite_btn, 3, 0)
        layout.addWidget(self.lightcurve_btn, 3, 1)
        layout.addWidget(self.magnetogram_btn, 4, 0)
        layout.addWidget(self.mag_threshold_spin, 4, 1)
        layout.addWidget(self.detect_regions_btn, 5, 0)
        layout.addWidget(self.fetch_labels_btn, 5, 1)
        layout.addWidget(self.compare_viewpoint_btn, 6, 0, 1, 2)
        layout.addWidget(self.reset_loaded_btn, 7, 0, 1, 2)

    def _build_movie_group(self, parent_layout: QVBoxLayout) -> None:
        group = QGroupBox(tr("Movie Export"))
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.movie_content_combo = QComboBox()
        add_values(self.movie_content_combo, MOVIE_CONTENTS)
        self.movie_content_combo.setToolTip(
            tr("What the movie (and the viewer) shows: plain frames, frame-to-frame\n"
               "running differences, or differences against the first frame.")
        )
        self.movie_format_combo = QComboBox()
        self.movie_format_combo.addItems(["MP4", "GIF"])
        self.movie_labels_check = QCheckBox(tr("Frame labels (instrument, date, time)"))
        self.movie_labels_check.setChecked(True)
        self.movie_labels_check.setToolTip(
            tr("Print each frame's instrument and UTC observation date and time on a\n"
               "thin stripe along the bottom of the movie, so they play along with the\n"
               "frames. Difference movies also say which difference they show.\n"
               "Untick for a clean movie.")
        )
        self.export_movie_btn = QPushButton(tr("Build Movie…"))

        hint = QLabel(
            tr("Movies use the playback speed (fps) under the viewer and the current "
               "colormap, scale, clip and crop settings.")
        )
        hint.setObjectName("SolarHintLabel")
        hint.setWordWrap(True)

        layout.addWidget(self._field_label(tr("Content")), 0, 0)
        layout.addWidget(self.movie_content_combo, 0, 1)
        layout.addWidget(self._field_label(tr("Format")), 1, 0)
        layout.addWidget(self.movie_format_combo, 1, 1)
        layout.addWidget(self.movie_labels_check, 2, 0, 1, 2)
        layout.addWidget(self.export_movie_btn, 3, 0, 1, 2)
        layout.addWidget(hint, 4, 0, 1, 2)

    def _build_calibration_group(self, parent_layout: QVBoxLayout) -> None:
        """Processing-level selector.

        Downloads always fetch the archive's base product, so this is where the
        level actually visualised is chosen. The card hides itself for
        instruments that publish only one level (HMI, STEREO/SECCHI) rather than
        showing a combo with nothing to choose.
        """
        group = QGroupBox(tr("Processing Level"))
        self.calibration_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.level_combo = QComboBox()
        self.level_combo.setToolTip(
            tr("Processing level to visualise. Data is always downloaded at the\n"
               "archive's base level; higher levels are either computed here or\n"
               "re-downloaded, and each entry says which.")
        )
        self.level_status_label = QLabel(tr("Level: no data loaded"))
        self.level_status_label.setWordWrap(True)
        self.apply_level_btn = QPushButton(tr("Apply Level"))
        self.apply_level_btn.setToolTip(
            tr("Re-derive the loaded sequence at the selected level.\n"
               "Any crop or derotation is re-applied afterwards.")
        )

        row = 0
        layout.addWidget(self._field_label(tr("Level")), row, 0)
        layout.addWidget(self.level_combo, row, 1)
        row += 1
        layout.addWidget(self.level_status_label, row, 0, 1, 2)
        row += 1
        layout.addWidget(self.apply_level_btn, row, 0, 1, 2)
        group.setVisible(False)

    def _build_derotation_group(self, parent_layout: QVBoxLayout) -> None:
        """Solar-rotation compensation for the selected region.

        Sits directly under the crop card because it consumes the same arcsec
        rectangle: the crop fields say *where*, this says *how it should follow
        the Sun*.
        """
        group = QGroupBox(tr("Solar Derotation"))
        self.derotation_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.derotate_check = QCheckBox(tr("Derotate selected area"))
        self.derotate_check.setToolTip(
            tr("Follow solar differential rotation so the selected region stays on\n"
               "the same piece of the Sun for the whole sequence. Without it a fixed\n"
               "rectangle slowly drifts onto neighbouring surface.")
        )

        self.derotate_mode_combo = QComboBox()
        for mode in (MODE_TRACK, MODE_REPROJECT):
            self.derotate_mode_combo.addItem(tr(DEROTATION_MODE_LABELS[mode]), mode)
        self.derotate_mode_combo.setToolTip(
            tr("Track — move the window with the rotation and keep the original\n"
               "pixels. Nothing is resampled, so use it for photometry and light\n"
               "curves.\n"
               "Reproject — resample every frame onto the reference time's grid.\n"
               "Corrects foreshortening and gives every frame one shared WCS, at\n"
               "the cost of interpolating the data.")
        )

        self.derotate_ref_combo = QComboBox()
        self.derotate_ref_combo.addItem(tr("First frame"), "first")
        self.derotate_ref_combo.addItem(tr("Current frame"), "current")
        self.derotate_ref_combo.addItem(tr("Specific frame..."), "index")
        self.derotate_ref_combo.setToolTip(
            tr("The frame the region is read from, and the epoch every other frame\n"
               "is rotated to.")
        )

        self.derotate_ref_spin = QSpinBox()
        self.derotate_ref_spin.setRange(1, 1)
        self.derotate_ref_spin.setEnabled(False)
        self.derotate_ref_spin.setToolTip(tr("1-based index of the reference frame."))

        self.derotate_pad_spin = QDoubleSpinBox()
        self.derotate_pad_spin.setRange(0.0, 600.0)
        self.derotate_pad_spin.setDecimals(0)
        self.derotate_pad_spin.setValue(60.0)
        self.derotate_pad_spin.setSuffix(tr(" arcsec"))
        self.derotate_pad_spin.setToolTip(
            tr("Extra margin cut around the region before reprojecting, so the\n"
               "interpolation has data right up to the output edge. Reproject mode\n"
               "only.")
        )

        self.apply_derotation_btn = QPushButton(tr("Apply Derotation"))
        self.reset_derotation_btn = QPushButton(tr("Reset to Full Frames"))
        self.reset_derotation_btn.setToolTip(
            tr("Discard the derotated cut-out and restore the full frames at the\n"
               "current processing level.")
        )
        self.derotation_status_label = QLabel(tr("Derotation: off"))
        self.derotation_status_label.setWordWrap(True)

        row = 0
        layout.addWidget(self.derotate_check, row, 0, 1, 2)
        row += 1
        layout.addWidget(self._field_label(tr("Mode")), row, 0)
        layout.addWidget(self.derotate_mode_combo, row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Reference")), row, 0)
        layout.addWidget(self._two_widgets(self.derotate_ref_combo, self.derotate_ref_spin, left_stretch=1), row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Padding")), row, 0)
        layout.addWidget(self.derotate_pad_spin, row, 1)
        row += 1
        layout.addWidget(self.apply_derotation_btn, row, 0)
        layout.addWidget(self.reset_derotation_btn, row, 1)
        row += 1
        layout.addWidget(self.derotation_status_label, row, 0, 1, 2)

    def _build_plot_controls_group(self, parent_layout: QVBoxLayout) -> None:
        group = QGroupBox(tr("Display & Crop"))
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.colormap_combo = QComboBox()
        self.colormap_combo.addItems(
            [
                *AIA_COLORMAPS,
                "hmimag",
                *(f"sohoeit{wl}" for wl in EIT_WAVELENGTHS),
                "soholasco2",
                "soholasco3",
                "stereocor1",
                "stereocor2",
                "stereohi1",
                "stereohi2",
                *(f"euvi{wl}" for wl in STEREO_EUVI_WAVELENGTHS),
                *(f"goes-rsuvi{wl}" for wl in SUVI_WAVELENGTHS),
                "inferno",
                "magma",
                "plasma",
                "viridis",
                "cividis",
                "gray",
                "RdBu_r",
                "hot",
            ]
        )
        self.colormap_combo.setCurrentText("sdoaia193")
        self.renderer_combo = QComboBox()
        self.renderer_combo.addItems(["PyQtGraph", "Matplotlib"])
        self.scale_combo = QComboBox()
        add_values(self.scale_combo, (QT_TRANSLATE_NOOP("", "linear"), QT_TRANSLATE_NOOP("", "log")))
        self.clip_low_slider = PercentSlider(1.0, minimum=0.0, maximum=99.0)
        self.clip_low_slider.setToolTip(tr("Lower percentile clip for image contrast. Drag for a live preview."))
        self.clip_high_slider = PercentSlider(99.9, minimum=1.0, maximum=100.0)
        self.clip_high_slider.setToolTip(tr("Upper percentile clip for image contrast. Drag for a live preview."))

        self.crop_check = QCheckBox(tr("Rectangle crop"))
        self.crop_check.setToolTip(
            tr("Optional: show a draggable rectangle on the PyQtGraph image that fills in the\n"
               "X/Y arcsec boxes for you. You can also just type the bounds and click Apply Crop.")
        )
        self.crop_x0_spin = self._make_arcsec_spin(-1100.0)
        self.crop_x1_spin = self._make_arcsec_spin(1100.0)
        self.crop_y0_spin = self._make_arcsec_spin(-1100.0)
        self.crop_y1_spin = self._make_arcsec_spin(1100.0)
        self.apply_crop_btn = QPushButton(tr("Apply Crop"))
        self.apply_crop_btn.setToolTip(tr("Crop all loaded frames to the X/Y arcsec bounds above."))
        self.export_crop_btn = QPushButton(tr("Export Cropped FITS"))

        self.solar_limb_check = QCheckBox(tr("Solar Limb"))
        self.grid_check = QCheckBox(tr("Coordinate Grid"))
        self.grid_check.setChecked(True)
        self.grid_check.setToolTip(
            tr("Overlay a solar-coordinate graticule (meridians and parallels) on the\n"
               "disk, projected from the selected reference frame.")
        )
        self.grid_frame_combo = QComboBox()
        self.grid_frame_combo.addItems([SOLAR_FRAME_DISPLAY_NAMES[key] for key in SOLAR_FRAME_KEYS])
        self.grid_frame_combo.setCurrentText(SOLAR_FRAME_DISPLAY_NAMES["HCI"])
        self.grid_frame_combo.setToolTip(
            tr("Reference frame for the coordinate grid and the live hover readout:\n"
               "  • HCI  — Heliocentric Inertial (fixed in space)\n"
               "  • Stonyhurst / Carrington — heliographic longitude systems")
        )
        self.colorbar_check = QCheckBox(tr("Colorbar"))
        self.colorbar_check.setChecked(True)
        self.north_up_check = QCheckBox(tr("North Up"))
        self.north_up_check.setChecked(True)
        self.north_up_check.setToolTip(
            tr("Turn every frame so solar north is up and east is left, as it is seen.\n"
               "Raw SDO/HMI images are stored about 180 deg round; shown as stored, the\n"
               "Sun is upside down and NOAA labels, the coordinate grid, the cursor\n"
               "readout and position angles all land on the mirror image of the right\n"
               "spot. A half-turn is an exact pixel flip; other angles are resampled.\n"
               "Changing it reloads the frames.")
        )
        self.region_overlay_check = QCheckBox(tr("Region Overlays"))
        self.region_overlay_check.setChecked(True)

        self.export_plot_btn = QPushButton(tr("Export Plot"))
        self.export_regions_btn = QPushButton(tr("Export Regions CSV"))

        row = 0
        layout.addWidget(self._field_label(tr("Renderer")), row, 0)
        layout.addWidget(self.renderer_combo, row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Colormap")), row, 0)
        layout.addWidget(self.colormap_combo, row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Scale")), row, 0)
        layout.addWidget(self.scale_combo, row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Clip low")), row, 0)
        layout.addWidget(self.clip_low_slider, row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Clip high")), row, 0)
        layout.addWidget(self.clip_high_slider, row, 1)
        row += 1
        layout.addWidget(self.solar_limb_check, row, 0)
        layout.addWidget(self.grid_check, row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Grid frame")), row, 0)
        layout.addWidget(self.grid_frame_combo, row, 1)
        row += 1
        layout.addWidget(self.colorbar_check, row, 0)
        layout.addWidget(self.region_overlay_check, row, 1)
        row += 1
        layout.addWidget(self.north_up_check, row, 0, 1, 2)
        row += 1
        layout.addWidget(self._subheading(tr("Crop (arcsec)")), row, 0, 1, 2)
        row += 1
        layout.addWidget(self.crop_check, row, 0, 1, 2)
        row += 1
        layout.addWidget(self._field_label(tr("X min / max")), row, 0)
        layout.addWidget(self._two_widgets(self.crop_x0_spin, self.crop_x1_spin), row, 1)
        row += 1
        layout.addWidget(self._field_label(tr("Y min / max")), row, 0)
        layout.addWidget(self._two_widgets(self.crop_y0_spin, self.crop_y1_spin), row, 1)
        row += 1
        layout.addWidget(self.apply_crop_btn, row, 0)
        layout.addWidget(self.export_crop_btn, row, 1)
        row += 1
        layout.addWidget(self._subheading(tr("Export stills")), row, 0, 1, 2)
        row += 1
        layout.addWidget(self.export_plot_btn, row, 0)
        layout.addWidget(self.export_regions_btn, row, 1)

    def _build_coronagraph_group(self, parent_layout: QVBoxLayout) -> None:
        """White-light coronagraph tools (STEREO COR1/COR2, SOHO/LASCO).

        CME height-time tracking lives in the Measure toolbar (it applies to
        every imager); this group keeps the coronagraph-specific display tool.
        """
        group = QGroupBox(tr("Coronagraph Tools"))
        self.coronagraph_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.nrgf_check = QCheckBox(tr("NRGF radial filter"))
        self.nrgf_check.setToolTip(
            tr("Normalizing-Radial-Graded Filter: flattens the corona's steep radial\n"
               "brightness fall-off so faint CME fronts become visible at all heights.\n"
               "Applies to the plain frame view (differences already remove the background).")
        )
        self.nrgf_check.setEnabled(False)
        layout.addWidget(self.nrgf_check, 0, 0, 1, 2)

        self.aia_sun_check = QCheckBox(tr("AIA 193 Sun in the occulter"))
        self.aia_sun_check.setToolTip(
            tr("Fill the occulted centre of SOHO/LASCO C2/C3 frames with the SDO/AIA 193 Å\n"
               "image nearest each frame's time, so an eruption on the disk and the CME in\n"
               "the corona are seen together. The whole AIA image is kept, corona included,\n"
               "at true scale (small in C3). Frames come from Helioviewer's JP2 archive, and\n"
               "the layer appears in Overlay Layers, where it can be tuned or rebuilt.")
        )
        self.aia_sun_check.setEnabled(False)
        self._syncing_aia_sun = False
        layout.addWidget(self.aia_sun_check, 1, 0, 1, 2)

        self.aia_sun_cmap_combo = QComboBox()
        self.aia_sun_cmap_combo.addItems(list(AIA_SUN_COLORMAPS))
        self.aia_sun_cmap_combo.setCurrentText("sdoaia193")
        self.aia_sun_cmap_combo.setToolTip(
            tr("Colormap of the AIA Sun image. Applies at once, without rebuilding;\n"
               "the LASCO colormap is set under Display & Crop.")
        )
        self.aia_sun_cmap_combo.setEnabled(False)
        layout.addWidget(self._field_label(tr("AIA colormap")), 2, 0)
        layout.addWidget(self.aia_sun_cmap_combo, 2, 1)
        group.setVisible(False)

    def _build_overlay_group(self, parent_layout: QVBoxLayout) -> None:
        """Multi-instrument overlay stack for coronagraph views.

        A CME crosses several instruments' fields of view, each blind to the
        others because of its occulter. Layers added here are time-matched to the
        loaded series, reprojected onto its WCS and blended into it, giving one
        continuous image from the disk out to the outer corona.
        """
        group = QGroupBox(tr("Overlay Layers"))
        self.overlay_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.overlay_add_combo = QComboBox()
        populate_observable_combo(self.overlay_add_combo)
        self.overlay_add_combo.setToolTip(
            tr("Instrument to overlay on the loaded coronagraph series.\n"
               "Disk imagers (AIA, EUVI) fill the occulted centre; another\n"
               "coronagraph extends the field of view outward.")
        )
        self.overlay_add_btn = QPushButton(tr("Add"))
        self.overlay_add_btn.setToolTip(tr("Add this observable to the layer stack."))
        layout.addWidget(self.overlay_add_combo, 0, 0, 1, 2)
        layout.addWidget(self.overlay_add_btn, 0, 2)

        self.overlay_list = QListWidget()
        self.overlay_list.setToolTip(
            tr("Layers blended over the loaded series, painted widest field of view\n"
               "first. Un-tick a layer to leave it out without losing its settings.")
        )
        self.overlay_list.setMaximumHeight(110)
        layout.addWidget(self.overlay_list, 1, 0, 1, 3)

        self.overlay_remove_btn = QPushButton(tr("Remove"))
        self.overlay_remove_btn.setToolTip(tr("Remove the selected layer from the stack."))
        layout.addWidget(self.overlay_remove_btn, 2, 2)
        self.overlay_note_label = QLabel("")
        self.overlay_note_label.setWordWrap(True)
        layout.addWidget(self.overlay_note_label, 2, 0, 1, 2)

        # --- per-layer appearance, bound to the selected row -----------------
        self.overlay_colormap_combo = QComboBox()
        self.overlay_colormap_combo.setEditable(True)
        self.overlay_colormap_combo.addItems(
            sorted({*AIA_COLORMAPS, *LASCO_COLORMAPS.values(),
                    *(f"sohoeit{wl}" for wl in EIT_WAVELENGTHS),
                    "stereocor1", "stereocor2",
                    "euvi171", "euvi195", "euvi284", "euvi304", "gray", "inferno"})
        )
        self.overlay_scale_combo = QComboBox()
        add_values(self.overlay_scale_combo, (QT_TRANSLATE_NOOP("", "log"), QT_TRANSLATE_NOOP("", "linear")))
        self.overlay_opacity_slider = QSlider(Qt.Horizontal)
        self.overlay_opacity_slider.setRange(0, 100)
        self.overlay_opacity_slider.setValue(100)
        self.overlay_opacity_slider.setToolTip(tr("Blend strength of this layer over the ones beneath it."))
        self.overlay_gamma_slider = QSlider(Qt.Horizontal)
        self.overlay_gamma_slider.setRange(20, 200)   # gamma x100
        self.overlay_gamma_slider.setValue(50)
        self.overlay_gamma_slider.setToolTip(
            tr("Midtone stretch (gamma x100). Solar EUV and white-light data are\n"
               "bottom-heavy — the median pixel sits near 13% of its own range, so a\n"
               "straight mapping paints the disk almost black. Values below 100\n"
               "brighten the midtones; 50 is the usual choice for solar imagery.")
        )
        self.overlay_inner_spin = QDoubleSpinBox()
        self.overlay_inner_spin.setRange(0.0, 400.0)
        self.overlay_inner_spin.setDecimals(2)
        self.overlay_inner_spin.setSingleStep(0.1)
        self.overlay_inner_spin.setSuffix(" R☉")
        self.overlay_inner_spin.setToolTip(
            tr("Inner edge of this layer, in solar radii — normally the instrument's\n"
               "occulter. Pixels inside it stay transparent so the layer below shows.")
        )
        self.overlay_outer_spin = QDoubleSpinBox()
        self.overlay_outer_spin.setRange(0.1, 400.0)
        self.overlay_outer_spin.setDecimals(2)
        self.overlay_outer_spin.setSingleStep(0.1)
        self.overlay_outer_spin.setSuffix(" R☉")
        self.overlay_outer_spin.setToolTip(tr("Outer edge of this layer's usable field of view, in solar radii."))

        layout.addWidget(self._field_label(tr("Colormap")), 3, 0)
        layout.addWidget(self.overlay_colormap_combo, 3, 1, 1, 2)
        layout.addWidget(self._field_label(tr("Scale")), 4, 0)
        layout.addWidget(self.overlay_scale_combo, 4, 1, 1, 2)
        layout.addWidget(self._field_label(tr("Opacity")), 5, 0)
        layout.addWidget(self.overlay_opacity_slider, 5, 1, 1, 2)
        layout.addWidget(self._field_label(tr("Midtones")), 6, 0)
        layout.addWidget(self.overlay_gamma_slider, 6, 1, 1, 2)
        layout.addWidget(self._field_label(tr("Inner / outer")), 7, 0)
        layout.addWidget(self.overlay_inner_spin, 7, 1)
        layout.addWidget(self.overlay_outer_spin, 7, 2)

        self.overlay_window_spin = QSpinBox()
        self.overlay_window_spin.setRange(1, 720)
        self.overlay_window_spin.setValue(30)
        self.overlay_window_spin.setSuffix(" min")
        self.overlay_window_spin.setToolTip(
            tr("How far from each loaded frame's time an overlay frame may be taken.\n"
               "Widen it for instruments with a slow cadence or a patchy archive.")
        )
        layout.addWidget(self._field_label(tr("Time match")), 8, 0)
        layout.addWidget(self.overlay_window_spin, 8, 1, 1, 2)

        self.overlay_build_btn = QPushButton(tr("Build Composite"))
        self.overlay_build_btn.setEnabled(False)
        self.overlay_build_btn.setToolTip(
            tr("Download each layer's matching frames, reproject them onto the loaded\n"
               "series and blend. Runs in the background; the result replaces the view\n"
               "and works with the measure tools, PNG save and movie export.")
        )
        self.overlay_clear_btn = QPushButton(tr("Clear"))
        self.overlay_clear_btn.setEnabled(False)
        self.overlay_clear_btn.setToolTip(tr("Drop the composite and restore the originally loaded frames."))
        layout.addWidget(self.overlay_build_btn, 9, 0, 1, 2)
        layout.addWidget(self.overlay_clear_btn, 9, 2)

        self.overlay_progress = QProgressBar()
        self.overlay_progress.setRange(0, 100)
        self.overlay_progress.setValue(0)
        self.overlay_progress.setVisible(False)
        layout.addWidget(self.overlay_progress, 10, 0, 1, 3)

        self._overlay_set_editor_enabled(False)
        group.setVisible(False)

    def _build_hi_group(self, parent_layout: QVBoxLayout) -> None:
        """Heliospheric Imager tools (STEREO HI1/HI2): starfield/F-corona
        background subtraction and time-elongation J-maps. Shown only for HI."""
        group = QGroupBox(tr("Heliospheric Imager (J-map)"))
        self.hi_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.hi_background_combo = QComboBox()
        self.hi_background_combo.addItem(tr("Median background"), userData="median")
        self.hi_background_combo.addItem(tr("Previous frame"), userData="previous")
        self.hi_background_combo.setToolTip(
            tr("Background removal before the J-map: the per-pixel temporal median\n"
               "removes the static F-corona and star field; 'previous frame' is a\n"
               "plain running difference.")
        )
        self.hi_pa_spin = QSpinBox()
        self.hi_pa_spin.setRange(0, 359)
        self.hi_pa_spin.setValue(90)
        self.hi_pa_spin.setSuffix("°")
        self.hi_pa_spin.setToolTip(
            tr("Position angle of the J-map slit, counter-clockwise from image +x\n"
               "(90° points up). Track the CME direction.")
        )
        self.hi_jmap_btn = QPushButton(tr("Build J-map"))
        self.hi_jmap_btn.setEnabled(False)
        self.hi_jmap_btn.setToolTip(
            tr("Stack per-frame slit profiles into a time–elongation map; an outward-\n"
               "moving CME appears as a slanted bright track.")
        )
        layout.addWidget(self._field_label(tr("Background")), 0, 0)
        layout.addWidget(self.hi_background_combo, 0, 1)
        layout.addWidget(self._field_label(tr("Position angle")), 1, 0)
        layout.addWidget(self.hi_pa_spin, 1, 1)
        layout.addWidget(self.hi_jmap_btn, 2, 0, 1, 2)
        group.setVisible(False)

    def _build_vector_field_group(self, parent_layout: QVBoxLayout) -> None:
        group = QGroupBox(tr("Magnetic Vector Field (HMI)"))
        self.vector_group = group
        layout = QGridLayout(group)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)
        parent_layout.addWidget(group)

        self.vector_load_btn = QPushButton(tr("Load Vector FITS…"))
        self.vector_load_btn.setToolTip(
            tr("Load hmi.B_720s vector magnetogram segments from disk: the field,\n"
               "inclination and azimuth FITS of each time step (plus the optional\n"
               "disambig segment, applied automatically when present).")
        )
        self.vector_download_btn = QPushButton(tr("Download Vector (JSOC)"))
        self.vector_download_btn.setToolTip(
            tr("Download the true measured vector field (hmi.B_720s) for the query\n"
               "time window via the JSOC fast path. Needs the registered JSOC notify\n"
               "e-mail above. Each 720 s time step is 4 segments ≈ 50 MB.\n"
               "If no HMI image is loaded, the derived vertical-field (Bz) magnetogram\n"
               "is plotted automatically with the vectors overlaid.")
        )
        self.vector_show_check = QCheckBox(tr("Show vector field"))
        self.vector_show_check.setToolTip(
            tr("Overlay the magnetic vector field on the displayed HMI frame\n"
               "(magnetogram, continuum or Doppler). Arrows show the transverse\n"
               "component; red = vertical field toward the observer (+Bz), blue = away.")
        )
        self.vector_arrows_check = QCheckBox(tr("Arrows"))
        self.vector_arrows_check.setChecked(True)
        self.vector_arrows_check.setToolTip(tr("Quiver arrows of the transverse field (length ∝ strength)."))
        self.vector_stream_check = QCheckBox(tr("Streamlines"))
        self.vector_stream_check.setToolTip(tr("Field-direction streamlines traced through the transverse field."))
        self.vector_mag_check = QCheckBox(tr("|B| layer"))
        self.vector_mag_check.setToolTip(tr("Semi-transparent tint by total field strength |B|."))

        self.vector_spacing_spin = QSpinBox()
        self.vector_spacing_spin.setRange(16, 512)
        self.vector_spacing_spin.setSingleStep(8)
        self.vector_spacing_spin.setValue(64)
        self.vector_spacing_spin.setSuffix(" px")
        self.vector_spacing_spin.setToolTip(tr("Arrow grid spacing in detector pixels (smaller = denser)."))
        self.vector_threshold_spin = QSpinBox()
        self.vector_threshold_spin.setRange(50, 2000)
        self.vector_threshold_spin.setSingleStep(50)
        self.vector_threshold_spin.setValue(200)
        self.vector_threshold_spin.setSuffix(" G")
        self.vector_threshold_spin.setToolTip(
            tr("Minimum transverse field strength to draw. The hmi.B_720s transverse\n"
               "noise floor is ~100 G, so values below that mostly show noise.")
        )

        self.vector_status_label = QLabel(tr("No vector field data loaded."))
        self.vector_status_label.setWordWrap(True)

        layout.addWidget(self.vector_load_btn, 0, 0)
        layout.addWidget(self.vector_download_btn, 0, 1)
        layout.addWidget(self.vector_show_check, 1, 0, 1, 2)
        style_row = QHBoxLayout()
        style_row.setContentsMargins(0, 0, 0, 0)
        style_row.addWidget(self.vector_arrows_check)
        style_row.addWidget(self.vector_stream_check)
        style_row.addWidget(self.vector_mag_check)
        style_row.addStretch(1)
        style_widget = QWidget()
        style_widget.setLayout(style_row)
        layout.addWidget(style_widget, 2, 0, 1, 2)
        layout.addWidget(self._field_label(tr("Spacing / Min B⊥")), 3, 0)
        layout.addWidget(self._two_widgets(self.vector_spacing_spin, self.vector_threshold_spin), 3, 1)
        layout.addWidget(self.vector_status_label, 4, 0, 1, 2)

    def _build_region_group(self, parent_layout: QVBoxLayout) -> None:
        group = QGroupBox(tr("Active Regions"))
        self.region_group = group
        layout = QVBoxLayout(group)
        parent_layout.addWidget(group)

        settings = QHBoxLayout()
        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(50, 100)
        self.threshold_spin.setValue(98)
        self.min_area_spin = QSpinBox()
        self.min_area_spin.setRange(1, 100000)
        self.min_area_spin.setValue(12)
        self.metadata_status_label = QLabel(tr("Metadata: not loaded"))
        settings.addWidget(self._field_label(tr("Threshold")))
        settings.addWidget(self.threshold_spin)
        settings.addWidget(self._field_label(tr("Min px")))
        settings.addWidget(self.min_area_spin)
        layout.addLayout(settings)
        layout.addWidget(self.metadata_status_label)

        self.region_table = QTableWidget(0, 7)
        self.region_table.setHorizontalHeaderLabels([tr("ID"), tr("Label"), tr("NOAA"), tr("Centroid"), tr("Area"), tr("Peak"), tr("Source")])
        self.region_table.setMaximumHeight(190)
        self.region_table.setColumnWidth(1, 90)
        self.region_table.setColumnWidth(3, 100)
        layout.addWidget(self.region_table)

    def _make_arcsec_spin(self, value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(-10000.0, 10000.0)
        spin.setDecimals(1)
        spin.setSingleStep(10.0)
        spin.setSuffix('"')
        spin.setValue(float(value))
        return spin

    def _field_label(self, text: str) -> QLabel:
        """Small muted caption above/beside an input field."""
        label = QLabel(text)
        label.setObjectName("SolarFieldLabel")
        return label

    def _subheading(self, text: str) -> QLabel:
        """Uppercase section divider inside a sidebar card."""
        label = QLabel(str(text).upper())
        label.setObjectName("SolarSubheading")
        return label

    def _two_widgets(self, left: QWidget, right: QWidget, *, left_stretch: int = 0) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(left, left_stretch)
        layout.addWidget(right)
        return widget

    def _connect_signals(self):
        self.search_btn.clicked.connect(self.search_archives)
        self.download_load_btn.clicked.connect(self.download_and_load_selected)
        self.find_latest_btn.clicked.connect(self.find_latest_data)
        self.live_preview_btn.clicked.connect(self.open_helioviewer_preview)
        self.load_local_btn.clicked.connect(self.load_local_files)
        self.use_analyzer_btn.clicked.connect(lambda: self.use_analyzer_time_window(auto_query=False))
        self.stop_btn.clicked.connect(self.stop_active_operation)
        self.select_all_results_btn.clicked.connect(self.select_all_results)
        self.deselect_all_results_btn.clicked.connect(self.deselect_all_results)
        self.save_disk_btn.clicked.connect(self.save_selected_to_disk)
        self.wavelength_combo.currentIndexChanged.connect(self._on_query_wavelength_changed)
        self.frame_size_combo.currentIndexChanged.connect(self._on_frame_size_user_changed)
        self.product_combo.currentIndexChanged.connect(self._on_product_changed)
        self.jp2_size_combo.currentIndexChanged.connect(self._on_jp2_size_changed)
        for _spin in (self.cutout_w_spin, self.cutout_h_spin):
            _spin.valueChanged.connect(lambda _v: self._update_size_estimate())
        self.results_table.itemChanged.connect(lambda _item: self._update_size_estimate())
        self.plot_mode_btn.clicked.connect(lambda: self._set_difference_mode("raw"))
        self.difference_mode_btn.clicked.connect(lambda: self._set_difference_mode("running"))
        self.base_diff_btn.clicked.connect(lambda: self._set_difference_mode("base"))
        self.lightcurve_btn.clicked.connect(self.show_region_lightcurve)
        self.composite_btn.clicked.connect(self.show_composite_plot)
        self.magnetogram_btn.clicked.connect(self.load_magnetogram_overlay)
        self.detect_regions_btn.clicked.connect(self.detect_active_regions)
        self.fetch_labels_btn.clicked.connect(self.fetch_active_region_labels)
        self.compare_viewpoint_btn.clicked.connect(self.open_multiview_dialog)
        self.overlay_add_btn.clicked.connect(self.add_overlay_layer)
        self.overlay_remove_btn.clicked.connect(self.remove_overlay_layer)
        self.overlay_build_btn.clicked.connect(self.build_composite)
        self.overlay_clear_btn.clicked.connect(self.clear_composite)
        self.overlay_list.currentRowChanged.connect(lambda _row: self._sync_overlay_editor())
        self.overlay_list.itemChanged.connect(self._on_overlay_item_changed)
        for _combo in (self.overlay_colormap_combo, self.overlay_scale_combo):
            _combo.currentTextChanged.connect(lambda _t: self._on_overlay_style_changed())
        for _widget in (self.overlay_opacity_slider, self.overlay_gamma_slider,
                        self.overlay_inner_spin, self.overlay_outer_spin):
            _widget.valueChanged.connect(lambda _v: self._on_overlay_style_changed())
        self.reset_loaded_btn.clicked.connect(self.reset_loaded_frames)
        self.frame_slider.valueChanged.connect(self._on_frame_slider_changed)
        self.rewind_btn.clicked.connect(self.rewind_frames)
        self.prev_btn.clicked.connect(self.previous_frame)
        self.play_btn.clicked.connect(self.play_frames)
        self.pause_btn.clicked.connect(self.pause_frames)
        self.next_btn.clicked.connect(self.next_frame)
        self.fps_spin.valueChanged.connect(lambda _v: self._refresh_play_timer())
        self.movie_content_combo.currentTextChanged.connect(lambda _text: self._render_current_frame())
        self.renderer_combo.currentTextChanged.connect(self._on_renderer_changed)
        self.colormap_combo.currentTextChanged.connect(self._on_colormap_changed)
        self.scale_combo.currentTextChanged.connect(lambda _text: self._render_current_frame())
        self.clip_low_slider.valueChanged.connect(lambda _v: self._schedule_clip_render())
        self.clip_high_slider.valueChanged.connect(lambda _v: self._schedule_clip_render())
        self.crop_check.toggled.connect(self._on_crop_toggled)
        self.apply_crop_btn.clicked.connect(self.apply_axis_crop)
        self.apply_level_btn.clicked.connect(self.apply_calibration_level)
        self.derotate_check.toggled.connect(self._on_derotate_toggled)
        self.derotate_mode_combo.currentIndexChanged.connect(
            lambda _i: self._refresh_derotation_controls()
        )
        self.derotate_ref_combo.currentIndexChanged.connect(
            lambda _i: self._refresh_derotation_controls()
        )
        self.apply_derotation_btn.clicked.connect(self.apply_derotation)
        self.reset_derotation_btn.clicked.connect(self.reset_derotation)
        self.solar_limb_check.toggled.connect(lambda _checked: self._render_current_frame())
        self.north_up_check.toggled.connect(self._on_north_up_toggled)
        # Toolbar copy drives the display-options checkbox, which does the work.
        self.north_up_bar_check.toggled.connect(self.north_up_check.setChecked)
        self.north_up_check.toggled.connect(self._sync_north_up_bar)
        # Measurement tools (controller owns the click state machine).
        self.ruler_tool_btn.toggled.connect(lambda on: self._on_measure_tool_toggled("ruler", on))
        self.profile_tool_btn.toggled.connect(lambda on: self._on_measure_tool_toggled("profile", on))
        self.length_tool_btn.toggled.connect(lambda on: self._on_measure_tool_toggled("length", on))
        self.area_tool_btn.toggled.connect(lambda on: self._on_measure_tool_toggled("area", on))
        surface = self._measure.surface
        self.surface_panel.undo_btn.clicked.connect(surface.undo_point)
        self.surface_panel.finish_btn.clicked.connect(surface.finish)
        self.surface_panel.clear_shape_btn.clicked.connect(surface.clear_shape)
        self.surface_panel.record_btn.clicked.connect(surface.record)
        self.surface_panel.delete_row_action.triggered.connect(lambda: surface.delete_record())
        self.surface_panel.export_action.triggered.connect(lambda: surface.export_csv())
        self.surface_panel.export_json_action.triggered.connect(lambda: surface.export_json())
        self.surface_panel.clear_table_action.triggered.connect(self._confirm_clear_surface_table)
        self.surface_panel.recordSelected.connect(surface.select_record)
        self.surface_panel.recordRenamed.connect(surface.rename_record)
        self.surface_panel.track_btn.clicked.connect(lambda: surface.track_feature())
        self.surface_panel.shapeChanged.connect(lambda _shape: surface.shape_changed())
        self.surface_panel.thresholdChanged.connect(surface.threshold_changed)
        self.surface_panel.curvatureChanged.connect(surface.curvature_changed)
        self.surface_panel.areaSettingsChanged.connect(surface.area_settings_changed)
        self.stats_tool_btn.clicked.connect(self._report_region_stats)
        self.height_time_btn.toggled.connect(lambda on: self._on_measure_tool_toggled("height_time", on))
        self.circle_tool_btn.toggled.connect(lambda on: self._on_measure_tool_toggled("circle_fit", on))
        self.clear_measure_btn.clicked.connect(self.clear_all_measurements)
        # Fit/Clear act on whichever tracking store the panel is showing.
        self.ht_fit_btn.clicked.connect(lambda: self._measure.finish_active_fit())
        self.ht_clear_btn.clicked.connect(
            lambda: (self._measure.clear_active(), self._sync_tracking_panel_visibility())
        )
        self.tracking_panel.commit_btn.clicked.connect(lambda: self._measure.commit_circle())
        self.tracking_panel.lock_center_check.toggled.connect(
            lambda on: self._measure.set_lock_center(on)
        )
        self.nrgf_check.toggled.connect(lambda _checked: self._render_current_frame())
        self.movie_content_combo.currentTextChanged.connect(lambda _t: self._sync_nrgf_enabled())
        self.aia_sun_check.toggled.connect(self._on_aia_sun_toggled)
        self.aia_sun_cmap_combo.currentTextChanged.connect(self._on_aia_sun_colormap_changed)
        self.hi_jmap_btn.clicked.connect(self.build_hi_jmap)
        self.vector_load_btn.clicked.connect(self.load_vector_field_files)
        self.vector_download_btn.clicked.connect(self.download_vector_field)
        self.vector_show_check.toggled.connect(lambda _checked: self._refresh_vector_overlay())
        self.vector_arrows_check.toggled.connect(lambda _checked: self._refresh_vector_overlay())
        self.vector_stream_check.toggled.connect(lambda _checked: self._refresh_vector_overlay())
        self.vector_mag_check.toggled.connect(lambda _checked: self._refresh_vector_overlay())
        self.vector_spacing_spin.valueChanged.connect(lambda _value: self._refresh_vector_overlay())
        self.vector_threshold_spin.valueChanged.connect(lambda _value: self._refresh_vector_overlay())
        self.grid_check.toggled.connect(self._on_grid_toggled)
        self.grid_frame_combo.currentTextChanged.connect(lambda _text: self._refresh_graticule_overlay())
        self._connect_pfss_signals()
        self.colorbar_check.toggled.connect(self._on_colorbar_toggled)
        self.region_overlay_check.toggled.connect(self._refresh_region_overlays)
        self.export_plot_btn.clicked.connect(self.export_plot)
        self.export_crop_btn.clicked.connect(self.export_cropped_fits)
        self.export_regions_btn.clicked.connect(self.export_regions_csv)
        self.export_movie_btn.clicked.connect(self.export_movie)
        self.quick_mp4_btn.clicked.connect(lambda: self.export_movie(default_suffix=".mp4"))
        self.open_project_action.triggered.connect(self.open_project)
        self.save_project_action.triggered.connect(self.save_project)
        self.save_project_as_action.triggered.connect(self.save_project_as)
        self.fetch_action.triggered.connect(self.search_archives)
        self.find_latest_action.triggered.connect(self.find_latest_data)
        self.live_preview_action.triggered.connect(self.open_helioviewer_preview)
        self.load_selected_action.triggered.connect(self.download_and_load_selected)
        self.save_disk_action.triggered.connect(self.save_selected_to_disk)
        self.upload_action.triggered.connect(self.load_local_files)
        self.use_analyzer_action.triggered.connect(lambda: self.use_analyzer_time_window(auto_query=False))
        self.stop_action.triggered.connect(self.stop_active_operation)
        self.reset_all_action.triggered.connect(self.reset_all)
        self.plot_action.triggered.connect(lambda: self._set_difference_mode("raw"))
        self.running_diff_action.triggered.connect(lambda: self._set_difference_mode("running"))
        self.composite_action.triggered.connect(self.show_composite_plot)
        self.detect_regions_action.triggered.connect(self.detect_active_regions)
        self.labels_action.triggered.connect(self.fetch_active_region_labels)
        self.compare_viewpoint_action.triggered.connect(self.open_multiview_dialog)
        self.gcs_fitting_action.triggered.connect(self.open_gcs_fitting_window)
        self.reset_frames_action.triggered.connect(self.reset_loaded_frames)
        self.rewind_action.triggered.connect(self.rewind_frames)
        self.previous_action.triggered.connect(self.previous_frame)
        self.play_action.triggered.connect(self.play_frames)
        self.pause_action.triggered.connect(self.pause_frames)
        self.next_action.triggered.connect(self.next_frame)
        self.build_movie_action.triggered.connect(self.export_movie)
        self.export_plot_action.triggered.connect(self.export_plot)
        self.export_crop_action.triggered.connect(self.export_cropped_fits)
        self.export_regions_action.triggered.connect(self.export_regions_csv)
        self.quick_mp4_action.triggered.connect(lambda: self.export_movie(default_suffix=".mp4"))

    def _active_canvas(self):
        if hasattr(self, "renderer_combo") and self.renderer_combo.currentText().lower().startswith("matplotlib"):
            return self.matplotlib_canvas
        return self.pyqt_canvas

    def _pfss_widget_enabled(self, widget: Any) -> bool:
        """Keep PFSS widgets disabled when the optional stack is missing.

        _set_loaded_state enables its whole list once frames exist, which would
        otherwise undo the dependency gating.
        """
        pfss_widgets = (
            getattr(self, "pfss_compute_btn", None),
            getattr(self, "pfss_clear_btn", None),
            getattr(self, "pfss_diagnostics_btn", None),
            getattr(self, "pfss_seed_combo", None),
        )
        if widget in pfss_widgets:
            return bool(getattr(self, "_pfss_available", False))
        return True

    def _on_plot_canvas_click(self, x_arcsec: float, y_arcsec: float, button: str) -> None:
        """Fan a map click out to the measurement tools and to PFSS seeding.

        The measurement tools ignore clicks unless a tool is armed, and PFSS
        ignores them unless click-to-seed is the active mode, so the two never
        compete for the same click.
        """
        if hasattr(self, "_measure"):
            try:
                self._measure.on_canvas_click(x_arcsec, y_arcsec, button)
            except Exception:
                pass
        measuring = getattr(getattr(self, "_measure", None), "mode", None) is not None
        if measuring:
            self._notify_project_modified()
            return
        if button == "left":
            self._on_pfss_canvas_click(x_arcsec, y_arcsec)
        elif button == "right" and self._pfss_seed_mode() == "click":
            self._pfss_clicked = []
            self._sync_pfss_density_hint()
            self.pfss_status_label.setText(tr("Seed points cleared."))

    def _all_plot_canvases(self) -> tuple[Any, ...]:
        return (self.pyqt_canvas, self.matplotlib_canvas)

    def _on_renderer_changed(self, _text: str) -> None:
        active = self._active_canvas()
        self.plot_canvas_stack.setCurrentWidget(active)
        if active is not self.pyqt_canvas and self.crop_check.isChecked():
            self._set_crop_mode_checked(False)
        active.set_colorbar_visible(self.colorbar_check.isChecked())
        active.set_colormap_name(self._resolved_colormap_name())
        active.set_grid_visible(self.grid_check.isChecked()) if hasattr(active, "set_grid_visible") else None
        self._sync_pfss_seed_modes()
        self._render_current_frame()

    def _sdo_only_widgets(self) -> tuple[QWidget, ...]:
        """Controls that only make sense for SDO/EUV disk imagery (AIA RGB
        composite, HMI magnetogram overlay, disk active-region detection)."""
        return (
            self.composite_btn,
            self.magnetogram_btn,
            self.mag_threshold_spin,
            self.detect_regions_btn,
            self.fetch_labels_btn,
        )

    def _loaded_is_lasco(self) -> bool:
        """True when the loaded frame sequence is a SOHO/LASCO coronagraph, for
        which AIA/HMI composites and disk active-region tools do not apply."""
        if not self._map_frames:
            return False
        frame = self._map_frames[0]
        instrument = str(getattr(frame, "instrument", "") or "").upper()
        if "LASCO" in instrument:
            return True
        detector = str(getattr(frame, "detector", "") or "").upper()
        observatory = str(getattr(frame, "observatory", "") or "").upper()
        return "SOHO" in observatory and detector in ("C2", "C3")

    def _loaded_instrument_class(self) -> str:
        """Science class (disk_euv/coronagraph/heliospheric/magnetograph) of the
        loaded frames, or UNKNOWN when nothing is loaded."""
        if not self._map_frames:
            return UNKNOWN
        return classify_frame(self._map_frames[0])

    def _selected_observable_class(self) -> str:
        """Science class of the currently selected observable."""
        instrument, value = self._current_observable()
        return classify_observable(instrument, value)

    def _effective_instrument_class(self) -> str:
        """Class that should drive tool visibility: loaded data wins, otherwise
        the observable the user is about to fetch."""
        loaded = self._loaded_instrument_class()
        return loaded if loaded != UNKNOWN else self._selected_observable_class()

    def _set_loaded_state(self, loaded: bool):
        self.plot_mode_btn.setEnabled(True)
        for widget in (
            self.difference_mode_btn,
            self.base_diff_btn,
            self.composite_btn,
            self.magnetogram_btn,
            self.mag_threshold_spin,
            self.detect_regions_btn,
            self.fetch_labels_btn,
            self.compare_viewpoint_btn,
            self.reset_loaded_btn,
            self.frame_slider,
            self.rewind_btn,
            self.prev_btn,
            self.play_btn,
            self.pause_btn,
            self.next_btn,
            self.export_movie_btn,
            self.quick_mp4_btn,
            self.crop_check,
            self.crop_x0_spin,
            self.crop_x1_spin,
            self.crop_y0_spin,
            self.crop_y1_spin,
            self.apply_crop_btn,
            self.export_crop_btn,
            self.export_plot_btn,
            self.level_combo,
            self.apply_level_btn,
            self.pfss_compute_btn,
            self.pfss_clear_btn,
            self.pfss_diagnostics_btn,
            self.pfss_seed_combo,
        ):
            widget.setEnabled(bool(loaded) and self._pfss_widget_enabled(widget))
        if not loaded:
            self._set_crop_mode_checked(False)
            self.calibration_group.setVisible(False)
        self._refresh_derotation_controls()
        # A light curve is a time profile: it needs at least two frames.
        self.lightcurve_btn.setEnabled(bool(loaded) and len(self._map_frames) >= 2)
        # Measurement tools follow the loaded state AND the Measurements switch;
        # height-time additionally needs a time sequence, NRGF a raw-mode
        # coronagraph view.
        many_frames = bool(loaded) and len(self._map_frames) >= 2
        measure_on = bool(loaded) and self.measurements_check.isChecked()
        for widget in (
            self.ruler_tool_btn,
            self.profile_tool_btn,
            self.length_tool_btn,
            self.area_tool_btn,
            self.stats_tool_btn,
            self.clear_measure_btn,
        ):
            widget.setEnabled(measure_on)
        self.height_time_btn.setEnabled(measure_on and len(self._map_frames) >= 2)
        self.circle_tool_btn.setEnabled(measure_on and many_frames)
        self.hi_jmap_btn.setEnabled(many_frames)
        # Overlay layers can be assembled any time, but building needs frames and
        # a base that still carries the world coordinates reprojection targets.
        self.overlay_add_btn.setEnabled(bool(loaded))
        self.overlay_list.setEnabled(bool(loaded))
        self._refresh_overlay_note()
        # Pan/zoom is a view control, available whenever an image is loaded.
        self.pan_zoom_check.setEnabled(bool(loaded))
        if not loaded and self.pan_zoom_check.isChecked():
            self.pan_zoom_check.setChecked(False)
        self._sync_nrgf_enabled()
        self._sync_aia_sun_control()
        if not loaded and hasattr(self, "_measure"):
            for btn in self._measure_tool_buttons():
                if btn.isChecked():
                    btn.blockSignals(True)
                    btn.setChecked(False)
                    btn.blockSignals(False)
            self._measure.set_mode(None)
            self._measure.clear_height_time()
            self._measure.clear_circle_fits()
            self._sync_tracking_panel_visibility()
        # White-light coronagraph / heliospheric frames have no EUV RGB
        # composite, HMI overlay or disk active-region concept — keep those
        # disk-only tools disabled (LASCO, STEREO COR1/COR2, HI1/HI2).
        if not hasattr(self, "_sdo_only_tooltips"):
            self._sdo_only_tooltips = {w: w.toolTip() for w in self._sdo_only_widgets()}
        loaded_class = self._loaded_instrument_class()
        block_disk_tools = bool(loaded and loaded_class in (CORONAGRAPH, HELIOSPHERIC))
        for widget in self._sdo_only_widgets():
            if block_disk_tools:
                widget.setEnabled(False)
                widget.setToolTip(
                    tr("Not applicable to white-light coronagraph / heliospheric imagery "
                       "(solar-disk tool).")
                )
            else:
                widget.setToolTip(self._sdo_only_tooltips.get(widget, ""))
        self._apply_quicklook_gating()
        self.export_regions_btn.setEnabled(bool(self._regions))
        self._sync_menu_action_state(loaded=bool(loaded))

    # -- JP2 quicklook frames ------------------------------------------------
    QUICKLOOK_DISABLED_TIP = QT_TRANSLATE_NOOP(
        "",
        "Not available for JP2 quicklook frames: their pixels are 8-bit display "
        "values, not calibrated data. Load FITS for this tool.",
    )

    def _loaded_is_quicklook(self) -> bool:
        """Whether the loaded frames were decoded from Helioviewer JP2s."""
        frames = self._original_frames or self._map_frames
        return bool(frames) and is_quicklook_frame(frames[0])

    def _quicklook_gated_widgets(self) -> tuple[QWidget, ...]:
        """Tools that read pixel values as intensities."""
        return (
            self.lightcurve_btn,
            self.stats_tool_btn,
            self.detect_regions_btn,
            self.level_combo,
            self.apply_level_btn,
        )

    def _apply_quicklook_gating(self) -> None:
        if not hasattr(self, "_quicklook_tooltips"):
            self._quicklook_tooltips = {w: w.toolTip() for w in self._quicklook_gated_widgets()}
        quicklook = self._loaded_is_quicklook()
        for widget in self._quicklook_gated_widgets():
            if quicklook:
                widget.setEnabled(False)
                widget.setToolTip(tr(self.QUICKLOOK_DISABLED_TIP))
            else:
                widget.setToolTip(self._quicklook_tooltips.get(widget, ""))
        if quicklook and self.stats_tool_btn.isCheckable() and self.stats_tool_btn.isChecked():
            self.stats_tool_btn.setChecked(False)
        if hasattr(self, "surface_panel"):
            self.surface_panel.set_quicklook(quicklook)
        self.quicklook_badge.setVisible(quicklook)

    def _refuse_for_quicklook(self, title: str) -> bool:
        """Explain and return True when an intensity tool is asked of JP2 frames."""
        if not self._loaded_is_quicklook():
            return False
        QMessageBox.information(self, title, tr(self.QUICKLOOK_DISABLED_TIP))
        return True

    def _set_busy(self, busy: bool, text: str = ""):
        self._busy = bool(busy)
        self.search_btn.setEnabled(not busy)
        self.download_load_btn.setEnabled((not busy) and bool(self._search_result and self._search_result.rows))
        self.find_latest_btn.setEnabled(not busy)
        self.load_local_btn.setEnabled(not busy)
        self.vector_load_btn.setEnabled(not busy)
        self.vector_download_btn.setEnabled(not busy)
        pfss_ready = (not busy) and bool(getattr(self, '_pfss_available', False))
        self.pfss_compute_btn.setEnabled(pfss_ready and bool(self._map_frames))
        self.pfss_clear_btn.setEnabled(pfss_ready and bool(self._map_frames))
        # SDO-only download controls (source/e-mail/frame-size/cutout/high-res)
        # are gated by observable as well as busy state.
        self._apply_observable_download_gating()
        self.select_all_results_btn.setEnabled((not busy) and bool(self._search_result and self._search_result.rows))
        self.deselect_all_results_btn.setEnabled((not busy) and bool(self._search_result and self._search_result.rows))
        self.save_disk_btn.setEnabled((not busy) and bool(self._search_result and self._search_result.rows))
        self.stop_btn.setEnabled(bool(busy))
        self.progress_panel.setVisible(bool(busy))
        if busy:
            self.progress_panel.reset()
            self.progress.setRange(0, 100)
            self._progress_value = 0
            self._progress_target = 0
            self._byte_active = False
            self._byte_bar_value = 0
            self.progress.setValue(0)
            if text:
                self.statusBar().showMessage(text)
                self.progress_panel.set_phase(text)
        else:
            self._progress_timer.stop()
            self._byte_active = False
            self.progress_panel.reset()
        self._sync_aia_sun_control()
        self._sync_menu_action_state(loaded=bool(self._map_frames))

    def _sync_menu_action_state(self, *, loaded: bool) -> None:
        if not hasattr(self, "fetch_action"):
            return
        busy = bool(getattr(self, "_busy", False))
        has_results = bool(self._search_result and self._search_result.rows)
        has_regions = bool(self._regions)
        if hasattr(self, "open_project_action"):
            # Project actions belong to the main window's coordinator; a window
            # opened on its own (tests, embedding) has no project to act on.
            has_host = self._project_host() is not None
            self.open_project_action.setEnabled(has_host and not busy)
            self.save_project_action.setEnabled(has_host and not busy)
            self.save_project_as_action.setEnabled(has_host and not busy)
        for action in (self.fetch_action, self.find_latest_action, self.upload_action, self.use_analyzer_action):
            action.setEnabled(not busy)
        self.load_selected_action.setEnabled((not busy) and has_results)
        self.save_disk_action.setEnabled((not busy) and has_results)
        self.reset_all_action.setEnabled(not busy)
        self.stop_action.setEnabled(busy)
        for action in (
            self.running_diff_action,
            self.composite_action,
            self.detect_regions_action,
            self.labels_action,
            self.compare_viewpoint_action,
            self.reset_frames_action,
            self.rewind_action,
            self.previous_action,
            self.play_action,
            self.pause_action,
            self.next_action,
            self.build_movie_action,
            self.export_plot_action,
            self.export_crop_action,
            self.quick_mp4_action,
        ):
            action.setEnabled((not busy) and bool(loaded))
        # GCS fitting is deliberately never gated: it is a standalone window that
        # fetches all three viewpoints itself, on its own threads, so it needs
        # neither loaded frames here nor an idle analyzer. Frames loaded here are
        # only ever an optional seed for its first panel.
        self.gcs_fitting_action.setEnabled(True)
        # Disk-only analysis actions stay disabled for white-light coronagraph
        # and heliospheric frames (LASCO, STEREO COR1/COR2, HI1/HI2).
        if loaded and self._loaded_instrument_class() in (CORONAGRAPH, HELIOSPHERIC):
            for action in (self.composite_action, self.detect_regions_action, self.labels_action):
                action.setEnabled(False)
        if loaded and self._loaded_is_quicklook():
            self.detect_regions_action.setEnabled(False)
        self.plot_action.setEnabled(not busy)
        self.export_regions_action.setEnabled((not busy) and has_regions)

    def _tick_progress(self) -> None:
        """Ease the bar toward the last reported value, never past it.

        The bar only ever shows what a worker reported. Between reports it
        holds still; when nothing can be measured (a search, JSOC building
        files) the worker reports ``None`` and the bar turns into a busy
        indicator instead of creeping toward a made-up number.
        """
        if self.progress.maximum() <= 0:
            self._progress_timer.stop()
            return
        target = int(max(0, min(100, self._progress_target)))
        current = int(max(0, min(100, self._progress_value)))
        if current == target:
            self._progress_timer.stop()
            return
        if current > target:
            # A fallback (JSOC -> VSO) starts its transfer over.
            current = target
        else:
            step = max(1, min(10, int(round((target - current) * 0.35))))
            current = min(target, current + step)
        self._progress_value = current
        self.progress.setValue(current)

    def _show_progress_value(self, value: int, phase: str = "") -> None:
        """Put the bar straight at ``value`` with ``phase`` as its caption."""
        self._progress_timer.stop()
        if self.progress.maximum() <= 0:
            self.progress.setRange(0, 100)
        value = int(max(0, min(100, value)))
        self._progress_value = self._progress_target = value
        self.progress.setValue(value)
        if phase:
            self.progress_panel.set_phase(phase)

    def _begin_drawing_phase(self, frame_count: int) -> None:
        """Last step of a load: the frames are in memory, now they are drawn.

        Drawing runs on this thread, so the bar is painted once before it
        starts; otherwise it would sit at the worker's last value while the
        window looks frozen.
        """
        self._byte_active = False
        self._show_progress_value(98, tr("Drawing {frame_count} frame(s)…").format(frame_count=int(frame_count)))
        self.progress_panel.repaint()

    def _finish_progress(self) -> None:
        self._show_progress_value(100, tr("Done."))

    def _current_observable(self) -> tuple[str, Any]:
        """Return (instrument, value) for the selected observable.

        AIA -> ("AIA", wavelength_float); HMI -> ("HMI", product_str).
        """
        data = self.wavelength_combo.currentData()
        if isinstance(data, (tuple, list)) and len(data) == 2:
            return str(data[0]).upper(), data[1]
        return "AIA", 193.0

    def _build_query_spec(self) -> SunPyQuerySpec:
        """The search for the selected observable, window and product."""
        return replace(self._build_observable_spec(), archive=self._current_archive())

    def _build_observable_spec(self) -> SunPyQuerySpec:
        start_dt = self.start_dt_edit.dateTime().toPython().replace(tzinfo=None)
        end_dt = self.end_dt_edit.dateTime().toPython().replace(tzinfo=None)
        sample_seconds = int(self.sample_seconds_spin.value() or 0)
        instrument, value = self._current_observable()
        if instrument == "HMI":
            return SunPyQuerySpec(
                start_dt=start_dt,
                end_dt=end_dt,
                spacecraft="SDO",
                instrument="HMI",
                product=str(value),
                sample_seconds=sample_seconds if sample_seconds > 0 else None,
                max_records=int(self.max_records_spin.value()),
            )
        if instrument == "EIT":
            # SOHO/EIT EUV disk imager: VSO-only, selected per passband, no JSOC
            # resolution/cutout and no selectable archive level (the server
            # ignores a.Level for EIT, so the L1/level-zero choice is made when
            # the result rows are normalised).
            return SunPyQuerySpec(
                start_dt=start_dt,
                end_dt=end_dt,
                spacecraft="SOHO",
                instrument="EIT",
                wavelength_angstrom=float(value or 195.0),
                sample_seconds=sample_seconds if sample_seconds > 0 else None,
                max_records=int(self.max_records_spin.value()),
            )
        if instrument == "LASCO":
            # SOHO/LASCO coronagraph: VSO-only, selected by detector (C2/C3),
            # no EUV wavelength, no HMI product, no JSOC resolution/cutout.
            return SunPyQuerySpec(
                start_dt=start_dt,
                end_dt=end_dt,
                spacecraft="SOHO",
                instrument="LASCO",
                detector=str(value),
                sample_seconds=sample_seconds if sample_seconds > 0 else None,
                max_records=int(self.max_records_spin.value()),
            )
        if instrument == "SECCHI":
            # STEREO/SECCHI (VSO-only): value is (spacecraft, detector, wavelength).
            # EUVI carries a wavelength; COR1/COR2/HI1/HI2 do not.
            spacecraft, detector, wavelength = value
            return SunPyQuerySpec(
                start_dt=start_dt,
                end_dt=end_dt,
                spacecraft=str(spacecraft),
                instrument="SECCHI",
                detector=str(detector),
                wavelength_angstrom=float(wavelength) if wavelength else None,
                sample_seconds=sample_seconds if sample_seconds > 0 else None,
                max_records=int(self.max_records_spin.value()),
            )
        if instrument == "SUVI":
            # GOES/SUVI EUV imager (NOAA dataretriever). GOES-18 carries the
            # operational SUVI for current dates (16 retired to storage in 2025;
            # 19 is not registered in sunpy 7.1's SUVIClient).
            # Searches download the base level (L1b) unless the Processing Level
            # card explicitly asked for a different archive product, since L2 is
            # a separate set of files rather than something derivable locally.
            return SunPyQuerySpec(
                start_dt=start_dt,
                end_dt=end_dt,
                spacecraft="GOES",
                instrument="SUVI",
                wavelength_angstrom=float(value),
                satellite_number=18,
                level=self._level_for_query("SUVI"),
                max_records=int(self.max_records_spin.value()),
            )
        return SunPyQuerySpec(
            start_dt=start_dt,
            end_dt=end_dt,
            spacecraft="SDO",
            instrument="AIA",
            wavelength_angstrom=float(value or 193.0),
            sample_seconds=sample_seconds if sample_seconds > 0 else None,
            resolution=(
                AIA_FULL_RESOLUTION
                if self.high_resolution_check.isChecked() and self._current_product() == PRODUCT_FITS_FULL
                else None
            ),
            max_records=int(self.max_records_spin.value()),
        )

    # Level the archive is queried at when the user has not asked for another.
    # These are the base products every download starts from.
    BASE_QUERY_LEVELS = {"SUVI": "1b"}

    def _level_for_query(self, instrument: str) -> str | None:
        """Archive level for the next search.

        Normally the instrument's base product. The Processing Level card sets
        ``_requested_level`` for exactly one search when the user asks for a
        level that has to be downloaded rather than computed.
        """
        requested = getattr(self, "_requested_level", None)
        if requested:
            self._requested_level = None
            return str(requested)
        return self.BASE_QUERY_LEVELS.get(str(instrument).upper())

    def set_time_window(self, start_dt: datetime, end_dt: datetime, *, auto_query: bool = False) -> bool:
        if end_dt <= start_dt:
            return False
        self.start_dt_edit.setDateTime(QDateTime(start_dt.replace(tzinfo=None)))
        self.end_dt_edit.setDateTime(QDateTime(end_dt.replace(tzinfo=None)))
        if auto_query:
            self.search_archives()
        return True

    def use_analyzer_time_window(self, *, auto_query: bool = False):
        parent = self.parent()
        if parent is None or not hasattr(parent, "_current_time_window_utc"):
            return False
        try:
            window = parent._current_time_window_utc()
        except Exception:
            window = None
        if not window:
            return False
        return self.set_time_window(window[0], window[1], auto_query=auto_query)

    def search_archives(self):
        try:
            spec = self._build_query_spec()
        except Exception as exc:
            QMessageBox.warning(self, tr("Solar Image Analysis"), tr("Invalid query inputs: {error}").format(error=exc))
            return
        self._set_busy(True, tr("Searching solar image archives..."))
        self._start_worker(SunPyWorker("search", query_spec=spec))

    def find_latest_data(self):
        """Jump to the newest records actually available in the archive.

        Definitive VSO archives — notably SOHO/LASCO — can lag real time by many
        months, so a plain search over recent dates returns nothing. This walks
        back to the archive's data frontier, sets the query window to the newest
        available frames and lists them for download.
        """
        try:
            spec = self._build_query_spec()
        except Exception as exc:
            QMessageBox.warning(self, tr("Solar Image Analysis"), tr("Invalid query inputs: {error}").format(error=exc))
            return
        self._pending_latest = True
        self._set_busy(
            True,
            tr("Scanning the archive for the latest available data (this can take up to a minute)..."),
        )
        self._start_worker(SunPyWorker("find_latest", query_spec=spec))

    def open_helioviewer_preview(self):
        """Open the near-real-time SOHO quicklook preview (Helioviewer).

        These are browse images updated within ~an hour — the fresh view the
        calibrated VSO/SDAC FITS archive cannot provide. Both SOHO instruments
        in this window need it: LASCO's definitive archive lags real time by
        months, and EIT's calibrated Level 1 product lags it by even longer.
        """
        instrument, value = self._current_observable()
        if instrument not in HELIOVIEWER_OBSERVABLES:
            QMessageBox.information(
                self,
                tr("Live Preview"),
                tr("The near-real-time preview is available for SOHO/LASCO and SOHO/EIT. "
                   "Select a SOHO/LASCO C2 or C3, or SOHO/EIT observable first."),
            )
            return
        if instrument == "EIT":
            detector = f"{int(round(float(value or 195.0)))}"
        else:
            detector = str(value or "C2")
        try:
            from src.ui.solar.helioviewer_preview_dialog import HelioviewerPreviewDialog
        except Exception as exc:  # noqa: BLE001 - surface an import/runtime failure cleanly
            QMessageBox.critical(self, tr("Live Preview"), tr("The preview could not be opened:\n{error}").format(error=exc))
            return
        existing = self._helioviewer_dialog
        if existing is not None:
            try:
                existing.close()
            except Exception:
                pass
        dialog = HelioviewerPreviewDialog(self, detector=detector, instrument=instrument, theme=self.theme)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        self._helioviewer_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def save_selected_to_disk(self):
        """Download the selected rows into a user-chosen folder (kept on disk)."""
        if self._search_result is None:
            QMessageBox.information(self, tr("Solar Image Analysis"), tr("Run an archive search first."))
            return
        if not self._checked_rows():
            QMessageBox.information(self, tr("Solar Image Analysis"), tr("Select at least one result row to save."))
            return
        target_dir = QFileDialog.getExistingDirectory(self, tr("Save Selected FITS To Folder"))
        if not target_dir:
            return
        self.download_and_load_selected(target_dir=Path(target_dir))

    def download_and_load_selected(self, target_dir: Path | None = None):
        # Connected Qt signals (clicked/triggered) pass a bool; ignore it so the
        # download still defaults to the cache folder.
        if not isinstance(target_dir, (str, Path)):
            target_dir = None
        if self._search_result is None:
            QMessageBox.information(self, tr("Solar Image Analysis"), tr("Run an archive search first."))
            return
        selected_rows = self._checked_rows()
        if not selected_rows:
            QMessageBox.information(self, tr("Solar Image Analysis"), tr("Select at least one result row."))
            return
        if not self._confirm_high_resolution_download(selected_rows):
            return

        # JP2 quicklooks and AIA synoptic frames are plain URLs listed by the
        # search itself: no JSOC e-mail, export or frame-size processing.
        archive = str(getattr(self._search_result.spec, "archive", ARCHIVE_SUNPY) or ARCHIVE_SUNPY)
        if is_direct_archive(archive):
            effective_cache = Path(target_dir) if target_dir else self.cache_dir
            self._save_target_dir = str(effective_cache) if target_dir else None
            count = len(selected_rows)
            if target_dir:
                text = tr("Downloading {count} file(s) to {folder}...").format(count=count, folder=effective_cache)
            elif archive == ARCHIVE_HELIOVIEWER_JP2:
                text = tr("Downloading {count} JP2 quicklook frame(s) from Helioviewer...").format(count=count)
            else:
                text = tr("Downloading {count} AIA synoptic frame(s) from JSOC...").format(count=count)
            self._set_busy(True, text)
            self._start_worker(
                SunPyWorker(
                    "fetch_load",
                    search_result=self._search_result,
                    selected_rows=selected_rows,
                    cache_dir=effective_cache,
                    jp2_max_px=self._jp2_max_px(),
                )
            )
            return

        # SOHO/LASCO is VSO-only: no JSOC fast path, no server-side binning or
        # cutout, so bypass the JSOC e-mail / frame-size handling entirely.
        is_lasco = self._current_observable()[0] == "LASCO"
        if is_lasco:
            email, prefer_jsoc, process = "", False, None
        else:
            email, prefer_jsoc = self._jsoc_params()
            size_mode = self._frame_size_mode()
            needs_jsoc = size_mode in JSOC_SIZES

            if (str(self.source_combo.currentData() or "") == "jsoc" or needs_jsoc) and not email:
                reason = (
                    tr("The '{size}' frame size is produced server-side by JSOC, which needs a registered notify e-mail.")
                    .format(size=self.frame_size_combo.currentText())
                    if needs_jsoc
                    else tr("The JSOC source needs a registered notify e-mail.")
                )
                QMessageBox.information(
                    self,
                    tr("Solar Image Analysis"),
                    tr("{reason}\n"
                       "Enter it in the JSOC Notify E-mail field, switch Frame Size to Full disk, or switch the "
                       "source to VSO.\n\nRegister once (free) at https://jsoc.stanford.edu/ajax/register_email.html").format(reason=reason),
                )
                return

            # Binned/cutout require JSOC; force it on (with email present).
            if needs_jsoc:
                prefer_jsoc = True

            # Reference time for cutout tracking: the start of the selection.
            t_ref = None
            try:
                rows = self._search_result.rows
                t_ref = min(rows[i].start for i in selected_rows).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                t_ref = None
            try:
                process = self._frame_size_process(t_ref=t_ref) if prefer_jsoc else None
            except JsocError as exc:
                QMessageBox.warning(self, tr("Solar Image Analysis"), tr("Invalid cutout settings: {error}").format(error=exc))
                return

        effective_cache = Path(target_dir) if target_dir else self.cache_dir
        self._save_target_dir = str(effective_cache) if target_dir else None
        if target_dir:
            text = tr("Downloading selected files to {folder} ...").format(folder=effective_cache)
        elif process is not None:
            text = tr("Downloading reduced frames via JSOC...")
        elif prefer_jsoc:
            text = tr("Downloading frames via JSOC (fast path)...")
        elif self._search_result_is_high_resolution():
            text = tr("Downloading high-resolution sequence...")
        else:
            text = tr("Downloading selected files...")
        self._set_busy(True, text)
        self._start_worker(
            SunPyWorker(
                "fetch_load",
                search_result=self._search_result,
                selected_rows=selected_rows,
                cache_dir=effective_cache,
                jsoc_email=email,
                prefer_jsoc=prefer_jsoc,
                jsoc_process=process,
            )
        )

    def _jsoc_params(self) -> tuple[str, bool]:
        """Return (email, prefer_jsoc) from the Data Source controls."""
        source = str(self.source_combo.currentData() or "auto")
        email = str(self.jsoc_email_edit.text() or "").strip()
        prefer = source in ("auto", "jsoc") and bool(email)
        return email, prefer

    def _app_settings(self):
        # Reuse the viewer's QSettings factory; accessed through the module so
        # the test suite's settings isolation (conftest) takes effect.
        from src.ui.solar import sunpy_solar_viewer

        return sunpy_solar_viewer._make_settings()

    def _restore_jsoc_settings(self) -> None:
        try:
            settings = self._app_settings()
            email = str(settings.value("sdo/jsoc_email", "") or "")
            source = str(settings.value("sdo/source", "auto") or "auto")
        except Exception:
            return
        if email:
            self.jsoc_email_edit.setText(email)
        idx = self.source_combo.findData(source)
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)

    def _save_jsoc_settings(self) -> None:
        try:
            settings = self._app_settings()
            settings.setValue("sdo/jsoc_email", str(self.jsoc_email_edit.text() or "").strip())
            settings.setValue("sdo/source", str(self.source_combo.currentData() or "auto"))
        except Exception:
            pass

    # -- Download product -------------------------------------------------
    PRODUCT_SETTINGS_KEY = "solar/download_product"
    REDUCED_SIZE_SETTINGS_KEY = "solar/reduced_size"
    JP2_SIZE_SETTINGS_KEY = "solar/jp2_max_px"

    def _current_product(self) -> str:
        return str(self.product_combo.currentData() or PRODUCT_FITS_FULL)

    def _current_archive(self) -> str:
        """The archive the next search runs against (see data_products)."""
        return archive_for(self._current_product(), self._frame_size_mode())

    def _jp2_max_px(self) -> int:
        return normalize_jp2_max_px(self.jp2_size_combo.currentData())

    def _restore_product_settings(self) -> None:
        try:
            settings = self._app_settings()
            product = str(settings.value(self.PRODUCT_SETTINGS_KEY, PRODUCT_FITS_FULL) or "")
            reduced = str(settings.value(self.REDUCED_SIZE_SETTINGS_KEY, SIZE_SYNOPTIC) or "")
            jp2_px = settings.value(self.JP2_SIZE_SETTINGS_KEY, DEFAULT_JP2_MAX_PX)
        except Exception:
            return
        self._set_product(product, frame_size=reduced, jp2_max_px=jp2_px)

    def _save_product_settings(self) -> None:
        try:
            settings = self._app_settings()
            settings.setValue(self.PRODUCT_SETTINGS_KEY, self._preferred_product)
            settings.setValue(self.REDUCED_SIZE_SETTINGS_KEY, self._preferred_reduced_size)
            settings.setValue(self.JP2_SIZE_SETTINGS_KEY, int(self._jp2_max_px()))
        except Exception:
            pass

    def _set_product(self, product: str, *, frame_size: Any = None, jp2_max_px: Any = None) -> None:
        """Choose a product (and its sizes) without saving it as the user's default.

        Used when settings or a project restore the choice; the combos then
        follow the observable as if the user had picked it.
        """
        if product in PRODUCTS:
            self._preferred_product = str(product)
        if frame_size in REDUCED_SIZES:
            self._preferred_reduced_size = str(frame_size)
        if jp2_max_px is not None:
            index = self.jp2_size_combo.findData(normalize_jp2_max_px(jp2_max_px))
            if index >= 0:
                was = self.jp2_size_combo.blockSignals(True)
                self.jp2_size_combo.setCurrentIndex(index)
                self.jp2_size_combo.blockSignals(was)
        self._apply_observable_download_gating()
        self._on_frame_size_changed()

    def _on_product_changed(self, _index: int = -1) -> None:
        if self._syncing_product:
            return
        self._preferred_product = self._current_product()
        self._save_product_settings()
        self._after_download_choice_changed()

    def _on_frame_size_user_changed(self, _index: int = -1) -> None:
        # Picking a size picks the FITS tier it belongs to: full disk is
        # "FITS · full resolution", anything smaller "FITS · reduced size".
        if not self._syncing_product:
            mode = self._frame_size_mode()
            if mode == SIZE_FULL:
                self._preferred_product = PRODUCT_FITS_FULL
            else:
                self._preferred_product = PRODUCT_FITS_REDUCED
                self._preferred_reduced_size = mode
            self._save_product_settings()
            self._after_download_choice_changed()
        self._on_frame_size_changed()

    def _on_jp2_size_changed(self, _index: int = -1) -> None:
        if not self._syncing_product:
            self._save_product_settings()

    def _after_download_choice_changed(self) -> None:
        self._apply_observable_download_gating()
        self._on_frame_size_changed()
        self._drop_results_from_other_archive()

    def _drop_results_from_other_archive(self) -> None:
        """Forget listed rows that belong to another product's archive.

        Load Selected downloads what the rows describe, so rows listed as VSO
        FITS must not quietly stay on screen once JP2 is chosen; the user is
        asked to fetch again instead.
        """
        result = self._search_result
        if result is None:
            return
        listed = str(getattr(result.spec, "archive", ARCHIVE_SUNPY) or ARCHIVE_SUNPY)
        if listed == self._current_archive():
            return
        self._search_result = None
        self.results_table.setRowCount(0)
        self.download_load_btn.setEnabled(False)
        self._set_results_selection_controls_enabled(False)
        self.archive_results_status_label.setText(
            tr("Product changed to {currenttext}. Press Fetch Records to list its files.").format(currenttext=self.product_combo.currentText())
        )
        self._sync_menu_action_state(loaded=bool(self._map_frames))
        self._update_size_estimate()

    @staticmethod
    def _set_combo_item_enabled(combo: QComboBox, index: int, enabled: bool, reason: str = "") -> None:
        model = combo.model()
        item = model.item(index) if hasattr(model, "item") else None
        if item is not None:
            item.setEnabled(bool(enabled))
        combo.setItemData(index, reason or None, Qt.ToolTipRole)

    def _sync_product_controls(self) -> None:
        """Make the product and size combos agree with the selected observable.

        Products and sizes the observable does not offer are greyed out with the
        reason as tooltip. The shown product is the user's preferred one when
        offered, else full FITS; the frame-size combo shows the product's size
        and swaps for the JP2 decode-size combo when JP2 is chosen.
        """
        instrument, value = self._current_observable()
        offered = products_for(instrument, value)
        sizes = reduced_sizes_for(instrument, value)
        self._syncing_product = True
        try:
            for index in range(self.product_combo.count()):
                product = str(self.product_combo.itemData(index))
                self._set_combo_item_enabled(
                    self.product_combo, index, product in offered, unavailable_reason(product, instrument, value)
                )
            product = self._preferred_product if self._preferred_product in offered else PRODUCT_FITS_FULL
            index = self.product_combo.findData(product)
            if index >= 0 and self.product_combo.currentIndex() != index:
                self.product_combo.setCurrentIndex(index)

            for index in range(self.frame_size_combo.count()):
                mode = str(self.frame_size_combo.itemData(index))
                offered_size = mode == SIZE_FULL or mode in sizes
                self._set_combo_item_enabled(
                    self.frame_size_combo,
                    index,
                    offered_size,
                    "" if offered_size else tr("Not offered for this observable."),
                )
            if product == PRODUCT_FITS_REDUCED:
                if self._preferred_reduced_size in sizes:
                    mode = self._preferred_reduced_size
                else:
                    # e.g. synoptic preferred, but AIA 1700 has no synoptic set.
                    mode = self._frame_size_mode()
                    mode = mode if mode in sizes else sizes[0]
            else:
                mode = SIZE_FULL
            index = self.frame_size_combo.findData(mode)
            if index >= 0 and self.frame_size_combo.currentIndex() != index:
                self.frame_size_combo.setCurrentIndex(index)
            self.frame_size_stack.setCurrentWidget(
                self.jp2_size_combo if product == PRODUCT_JP2 else self.frame_size_combo
            )
        finally:
            self._syncing_product = False

    # -- Frame size (Phase 3) ---------------------------------------------
    def _frame_size_mode(self) -> str:
        return str(self.frame_size_combo.currentData() or SIZE_FULL)

    def _on_frame_size_changed(self) -> None:
        is_cutout = self._frame_size_mode() == SIZE_CUTOUT
        # Never re-show the cutout fields inside a collapsed accordion card.
        source_expanded = is_group_expanded(self.data_source_group)
        self.cutout_widget.setVisible(is_cutout and source_expanded)
        self._update_size_estimate()

    def _estimated_frame_count(self) -> int:
        try:
            return len(self._checked_rows())
        except Exception:
            return 0

    def _update_size_estimate(self) -> None:
        mode = self._frame_size_mode()
        product = self._current_product()
        n_frames = self._estimated_frame_count()
        if n_frames <= 0:
            self.size_estimate_label.setText(tr("Select frames to see a size estimate."))
            return
        instrument, value = self._current_observable()
        per_frame = frame_bytes_estimate(product, mode, instrument, value)
        if per_frame is None:
            total_bytes, seconds = estimate_download(n_frames, mode)
        else:
            total_bytes = n_frames * per_frame
            seconds = estimate_transfer_seconds(total_bytes)
        if product == PRODUCT_JP2:
            suffix = "  (" + tr("JP2 quicklook") + ")"
        elif mode == SIZE_SYNOPTIC:
            suffix = "  (" + tr("no e-mail needed") + ")"
        elif mode in JSOC_SIZES:
            suffix = "  (" + tr("JSOC only") + ")"
        else:
            suffix = ""
        self.size_estimate_label.setText(
            tr("≈ {n_frames} frame(s) · ~{format_bytes} · ~{format_eta}{suffix}").format(n_frames=n_frames, format_bytes=format_bytes(total_bytes), format_eta=format_eta(seconds), suffix=suffix)
        )

    def _frame_size_process(self, *, t_ref: str | None = None) -> dict | None:
        """Build the JSOC process dict for the chosen frame size (or None)."""
        mode = self._frame_size_mode()
        if mode not in JSOC_SIZES:
            return None
        if mode == SIZE_CUTOUT:
            cutout = (
                float(self.cutout_x_spin.value()),
                float(self.cutout_y_spin.value()),
                float(self.cutout_w_spin.value()),
                float(self.cutout_h_spin.value()),
            )
            return size_process(mode, cutout=cutout, t_ref=t_ref)
        return size_process(mode)

    def _confirm_high_resolution_download(self, selected_rows: list[int]) -> bool:
        if not self._search_result_is_high_resolution():
            return True
        if len(selected_rows) <= AIA_HIGH_RES_WARN_ROWS:
            return True
        response = QMessageBox.question(
            self,
            tr("High Resolution AIA Download"),
            (
                tr("You selected {count} high-resolution AIA frame(s).\n\n"
                   "This can be slow because full-resolution files are large. The downloader will prioritize the "
                   "request and update progress continuously. If you press Stop, files already downloaded will "
                   "stay in the cache and will be loaded if possible.\n\nContinue?").format(count=len(selected_rows))
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return response == QMessageBox.Yes

    def _search_result_is_high_resolution(self) -> bool:
        return bool(self._search_result is not None and getattr(self._search_result.spec, "resolution", None) is not None)

    def _start_worker(self, worker: QObject):
        if self._active_thread is not None:
            QMessageBox.information(self, tr("Solar Image Analysis"), tr("Another operation is still running."))
            return
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        if hasattr(worker, "progress"):
            worker.progress.connect(self._on_worker_progress)
        if isinstance(worker, SunPyWorker):
            worker.failed.connect(self._on_worker_failed)
            worker.byte_progress.connect(self._on_byte_progress)
            worker.partial_warning.connect(self._on_partial_warning)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.search_finished.connect(self._on_search_finished)
            worker.load_finished.connect(self._on_load_finished)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
            worker.search_finished.connect(thread.quit)
            worker.load_finished.connect(thread.quit)
        elif isinstance(worker, SolarMetadataWorker):
            worker.failed.connect(self._on_worker_failed)
            worker.finished.connect(self._on_metadata_finished)
            worker.failed.connect(thread.quit)
            worker.finished.connect(thread.quit)
        elif isinstance(worker, MovieExportWorker):
            worker.export_progress.connect(self._on_export_progress)
            worker.finished.connect(self._on_export_finished)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
        elif isinstance(worker, CompositeBuildWorker):
            worker.build_progress.connect(self._on_composite_progress)
            worker.finished.connect(self._on_composite_finished)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
        elif isinstance(worker, MapLoadWorker):
            worker.load_progress.connect(self._on_load_maps_progress)
            worker.finished.connect(self._on_local_maps_loaded)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
        elif isinstance(worker, CalibrationLevelWorker):
            worker.finished.connect(self._on_level_finished)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
        elif isinstance(worker, DerotationWorker):
            worker.finished.connect(self._on_derotation_finished)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
        elif isinstance(worker, (VectorFieldLoadWorker, VectorFieldDownloadWorker)):
            if hasattr(worker, "byte_progress"):
                worker.byte_progress.connect(self._on_byte_progress)
            worker.finished.connect(self._on_vector_frames_loaded)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
            if hasattr(worker, "no_records"):
                worker.no_records.connect(self._on_vector_no_records)
                worker.no_records.connect(thread.quit)
        elif isinstance(worker, PfssSolveWorker):
            worker.finished.connect(self._on_pfss_solved)
            # Before _on_worker_failed, whose dialog is modal: a broken PFSS
            # stack disables the card before the error is shown, not after.
            worker.failed.connect(self._on_pfss_failed)
            worker.failed.connect(self._on_worker_failed)
            worker.cancelled.connect(self._on_worker_cancelled)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_worker_stopped)
        self._active_thread = thread
        self._active_worker = worker
        thread.start()

    def _on_worker_stopped(self):
        self._active_thread = None
        self._active_worker = None
        # Clear the find-latest flag so a failed/cancelled scan never taints the
        # next ordinary search (it is consumed on success in _on_search_finished).
        self._pending_latest = False
        # The composite progress bar belongs to a build that is now over, however
        # it ended (finished, failed or cancelled).
        if hasattr(self, "overlay_progress"):
            self.overlay_progress.setVisible(False)
        self._set_busy(False)
        # A close requested mid-download was deferred until the worker stopped;
        # complete it now that nothing is running.
        if self._pending_close:
            self._pending_close = False
            self.close()
            return
        # A linked project whose frames had to be searched for again downloads
        # them once the search thread has fully stopped.
        if self._pending_session_download:
            self._pending_session_download = False
            self.download_and_load_selected()
            return
        # A reopened project's composite is built once its frames have loaded.
        if self._pending_composite_rebuild:
            self._start_pending_composite_rebuild()
            return
        # A vector re-download accepted while the previous worker was still
        # winding down starts once the thread has fully stopped.
        if self._pending_vector_download:
            self._pending_vector_download = False
            self.download_vector_field()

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
        # While real byte-level progress is driving the download window
        # (worker maps downloading to the 5..85 band), ignore the coarse
        # file-count ticks so the honest byte bar is not overwritten. Search
        # (<5) and the post-download loading phase (>85) still flow through.
        text = backend_text(text)
        if self._byte_active and value is not None and 5 <= int(value) <= 85:
            if text:
                self.statusBar().showMessage(str(text))
            return
        if value is not None and int(value) > 85:
            self._byte_active = False

        if value is None:
            # Nothing measurable is moving (a search, JSOC building files):
            # a busy bar, with the phase saying what is being waited for.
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
            self.statusBar().showMessage(str(text))
            if not self._byte_active:
                self.progress_panel.set_phase(str(text))

    @Slot(object)
    def _on_byte_progress(self, agg: object):
        """Render honest byte-level download progress from the fetch poller.

        Drives the bar within the worker's 5..85 download band (search and
        loading own the head/tail), stops the simulated creep timer, and feeds
        the detailed MB / MB·s / ETA read-out in the panel.
        """
        if agg is None:
            return
        self._byte_active = True
        self._progress_timer.stop()
        try:
            # The producer's own estimate when it has one (the VSO path, whose
            # total is worked out as files finish); otherwise finished files
            # plus the live fraction of each in flight, which stays smooth even
            # when the source doesn't report sizes upfront.
            hint = getattr(agg, "fraction_hint", None)
            getter = getattr(agg, "progress_fraction", None)
            if hint is not None:
                fraction = float(hint)
            elif callable(getter):
                fraction = float(getter())
            else:
                fraction = float(getattr(agg, "fraction", 0.0) or 0.0)
        except Exception:
            fraction = 0.0
        bar_value = 5 + int(round(max(0.0, min(1.0, fraction)) * 80))
        # Monotonic: never let a transient cache re-read drag the bar backwards.
        bar_value = max(self._byte_bar_value, bar_value)
        self._byte_bar_value = bar_value
        self._progress_value = bar_value
        if self.progress.maximum() <= 0:
            self.progress.setRange(0, 100)
        self.progress.setValue(max(0, min(100, bar_value)))
        try:
            self.progress_panel.update_aggregate(agg, drive_bar=False)
        except Exception:
            pass

    @Slot(str)
    def _on_worker_failed(self, tb_text: str):
        # A failed load must not leave a project restore pending for the next one.
        self._pending_session_restore = None
        self._pending_session_fetch = None
        self._pending_session_download = False
        short = str(tb_text).strip().splitlines()[-1] if tb_text else tr("Unknown error")
        self.statusBar().showMessage(tr("Solar data operation failed."), 5000)
        self.analysis_text.setPlainText(tr("Operation failed.") + "\n\n" + short)
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle(tr("Solar Image Analysis"))
        msg.setText(short)
        msg.setDetailedText(tb_text or "")
        msg.exec()

    @Slot(str)
    def _on_partial_warning(self, message: str):
        QMessageBox.warning(self, tr("Partial Download"), backend_text(message))

    @Slot()
    def _on_worker_cancelled(self):
        self._pending_session_restore = None
        self._pending_session_fetch = None
        self._pending_session_download = False
        self.statusBar().showMessage(tr("Operation cancelled."), 5000)
        self.analysis_text.setPlainText(tr("Operation cancelled by user."))

    @Slot(object)
    def _spec_target_label(self, spec: Any) -> str:
        """Human label for a query target, e.g. 'SDO/AIA 193 Å', 'SOHO/LASCO C2'."""
        sc = str(getattr(spec, "spacecraft", "") or "").upper()
        inst = str(getattr(spec, "instrument", "") or "").upper()
        det = str(getattr(spec, "detector", "") or "").upper()
        wl = getattr(spec, "wavelength_angstrom", None)
        prod = getattr(spec, "product", None)
        base = "/".join([x for x in (sc, inst) if x]) or "archive"
        if det:
            return f"{base} {det}"
        if wl:
            return f"{base} {int(round(float(wl)))} Å"
        if prod:
            return f"{base} {prod}"
        return base

    def _sync_time_fields_from_spec(self, spec: Any) -> None:
        try:
            self.start_dt_edit.setDateTime(QDateTime(spec.start_dt.replace(tzinfo=None)))
            self.end_dt_edit.setDateTime(QDateTime(spec.end_dt.replace(tzinfo=None)))
        except Exception:
            pass

    def _announce_latest(self, result: SunPySearchResult, target: str) -> None:
        latest = max((r.start for r in result.rows), default=None)
        oldest = min((r.start for r in result.rows), default=None)
        if latest is None:
            return
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        age_days = max(0, int((now - latest).total_seconds() // 86400))
        lines = [
            tr("Latest available {target} data in the VSO archive:").format(target=target),
            "  " + tr("Newest frame: {latest:%Y-%m-%d %H:%M:%S} UTC  (~{days} day(s) behind real time)").format(
                latest=latest, days=age_days),
            "  " + tr("Loaded window: {oldest:%Y-%m-%d %H:%M} → {latest:%Y-%m-%d %H:%M} UTC · {count} record(s).").format(
                oldest=oldest, latest=latest, count=len(result.rows)),
            tr("Select rows and click Load Selected to download and plot the newest frames."),
        ]
        if "LASCO" in target.upper():
            lines.append(tr(
                "Note: the calibrated SOHO/LASCO FITS archive lags real time by many months. "
                "For near-real-time coronagraph movies, use Solar Events → CMEs → SOHO/LASCO CME Catalog."
            ))
        self.analysis_text.setPlainText(joined("\n", lines))
        self.statusBar().showMessage(
            tr("Latest {target}: {latest:%Y-%m-%d %H:%M} UTC (~{age_days} day(s) behind).").format(target=target, latest=latest, age_days=age_days), 8000
        )

    def _on_search_finished(self, result_obj: object):
        result = result_obj if isinstance(result_obj, SunPySearchResult) else None
        if result is None:
            self._on_worker_failed(tr("Search worker returned an unexpected payload."))
            return
        latest_mode = bool(getattr(self, "_pending_latest", False))
        self._pending_latest = False
        self._search_result = result
        self._populate_results_table(result)
        self.download_load_btn.setEnabled(bool(result.rows))
        self._set_results_selection_controls_enabled(bool(result.rows))
        self._sync_menu_action_state(loaded=bool(self._map_frames))
        target = self._spec_target_label(result.spec)
        if self._pending_session_fetch is not None:
            self._select_rows_for_project_restore(result)
        archive = str(getattr(result.spec, "archive", ARCHIVE_SUNPY) or ARCHIVE_SUNPY)
        if not result.rows:
            self.archive_results_status_label.setText(tr("No {target} archive records found for this query.").format(target=target))
            if archive == ARCHIVE_HELIOVIEWER_JP2:
                hint = tr(
                    "Tip: Helioviewer holds no JP2 quicklooks for this window. Use "
                    "Data → Find Latest Available to jump to its newest frames."
                )
            elif archive == ARCHIVE_AIA_SYNOPTIC:
                hint = tr(
                    "Tip: the synoptic archive covers SDO/AIA from 2010 to about 20 minutes "
                    "ago; a gap in the window means AIA was not observing. Use "
                    "Data → Find Latest Available to jump to the newest frames."
                )
            elif archive == ARCHIVE_SUNPY and str(result.spec.instrument or "").upper() == "LASCO":
                hint = tr(
                    "Tip: the calibrated archives lag real time — SOHO/LASCO is often a year "
                    "or more behind — so recent windows can be empty even while the instrument "
                    "is observing. Use Data → Find Latest Available to jump to the newest records, "
                    "or switch the product to JP2 quicklook, which is close to real time, "
                    "or the Live Preview button for near-real-time Helioviewer quicklooks."
                )
            else:
                hint = tr(
                    "Tip: the calibrated archives lag real time — SOHO/LASCO is often a year "
                    "or more behind — so recent windows can be empty even while the instrument "
                    "is observing. Use Data → Find Latest Available to jump to the newest records, "
                    "or switch the product to JP2 quicklook, which is close to real time."
                )
            self.analysis_text.setPlainText(
                tr("No {target} records found for the selected time range.").format(target=target) + "\n" + hint
            )
            return
        notice = getattr(result, "notice", None)
        if latest_mode or notice:
            # Both the Find-Latest path and the empty-window fallback return data
            # for a different window than requested — reflect the real one.
            self._sync_time_fields_from_spec(result.spec)
        if archive == ARCHIVE_HELIOVIEWER_JP2:
            quality = tr("JP2 quicklook")
        elif archive == ARCHIVE_AIA_SYNOPTIC:
            quality = tr("synoptic 1024²")
        else:
            quality = tr("high-resolution") if result.spec.resolution is not None else ""
        self.archive_results_status_label.setText(
            (
                tr("{count} {quality} record(s) found. Checked rows will be downloaded with Load Selected.")
                if quality
                else tr("{count} record(s) found. Checked rows will be downloaded with Load Selected.")
            ).format(count=len(result.rows), quality=quality)
        )
        if latest_mode:
            self._announce_latest(result, target)
        elif notice:
            self.analysis_text.setPlainText(
                tr("{notice}\n\nChecked rows will be downloaded with Load Selected.").format(notice=backend_text(notice))
            )
        else:
            found = (tr("Found {count} {target} {quality} archive records.") if quality
                     else tr("Found {count} {target} archive records."))
            self.analysis_text.setPlainText(found.format(count=len(result.rows), target=target, quality=quality))
        self.statusBar().showMessage(
            backend_text(notice) if notice else tr("Found {count} {target} records.").format(count=len(result.rows), target=target),
            8000 if notice else 5000,
        )

    @Slot(object, object)
    def _on_load_finished(self, fetch_obj: object, load_obj: object):
        fetch_result = fetch_obj if isinstance(fetch_obj, SunPyFetchResult) else None
        load_result = load_obj if isinstance(load_obj, SunPyLoadResult) else None
        if fetch_result is None or load_result is None:
            self._on_worker_failed(tr("Download worker returned an unexpected payload."))
            return
        if load_result.data_kind != DATA_KIND_MAP:
            self._on_worker_failed(tr("Solar Data Analysis supports map products only."))
            return
        frames = extract_map_frames(load_result.maps_or_timeseries)
        metadata = dict(load_result.metadata or {})
        metadata["resolution_requested"] = getattr(self._search_result.spec, "resolution", None) is not None
        self._begin_drawing_phase(len(frames))
        self._apply_loaded_frames(frames, paths=list(fetch_result.paths), metadata=metadata)
        self._finish_progress()

    @Slot(object)
    def _on_metadata_finished(self, metadata_obj: object):
        self._metadata_regions = list(metadata_obj or [])
        self.metadata_status_label.setText(tr("Metadata: {count} region(s)").format(count=len(self._metadata_regions)))
        if self._regions:
            self._regions = label_regions_with_metadata(self._regions, self._metadata_regions)
            self._populate_region_table()
            self._refresh_region_overlays()
        self.statusBar().showMessage(tr("Active-region metadata updated."), 5000)

    def _populate_results_table(self, result: SunPySearchResult):
        self.results_table.setRowCount(len(result.rows))
        for row_index, row in enumerate(result.rows):
            select_item = QTableWidgetItem("")
            select_item.setFlags(select_item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            select_item.setCheckState(Qt.Checked if row.selected else Qt.Unchecked)
            select_item.setTextAlignment(Qt.AlignCenter)
            self.results_table.setItem(row_index, 0, select_item)
            values = [
                row.start.strftime("%Y-%m-%d %H:%M:%S"),
                str(row.source or row.instrument or ""),
                str(row.size or ""),
                str(row.fileid or ""),
            ]
            for col, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                item.setFlags(item.flags() | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.results_table.setItem(row_index, col, item)
        self.results_table.resizeRowsToContents()
        self._set_results_selection_controls_enabled(bool(result.rows))

    def _set_results_selection_controls_enabled(self, enabled: bool) -> None:
        self.select_all_results_btn.setEnabled(bool(enabled))
        self.deselect_all_results_btn.setEnabled(bool(enabled))
        self.save_disk_btn.setEnabled(bool(enabled))

    def select_all_results(self) -> None:
        self._set_all_result_check_states(Qt.Checked)

    def deselect_all_results(self) -> None:
        self._set_all_result_check_states(Qt.Unchecked)

    def _set_all_result_check_states(self, state: Qt.CheckState) -> None:
        for i in range(self.results_table.rowCount()):
            item = self.results_table.item(i, 0)
            if item is not None:
                item.setCheckState(state)

    def _checked_rows(self) -> list[int]:
        checked: list[int] = []
        for i in range(self.results_table.rowCount()):
            item = self.results_table.item(i, 0)
            if item is not None and item.checkState() == Qt.Checked:
                checked.append(i)
        return checked

    def load_local_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("Load Local Solar FITS"),
            "",
            "Solar images (*.fit *.fits *.fit.gz *.fits.gz *.fts *.jp2);;"
            "FITS files (*.fit *.fits *.fit.gz *.fits.gz *.fts);;"
            "Helioviewer JP2 quicklooks (*.jp2)",
        )
        if paths:
            self.load_local_paths(paths)

    def load_local_paths(self, paths: list[str], *, jp2_max_px: int | None = None) -> None:
        paths = [str(p) for p in (paths or []) if str(p).strip()]
        if not paths:
            return
        if self.is_operation_running():
            QMessageBox.information(self, tr("Load Local Solar FITS"), tr("Another operation is still running."))
            return
        self._save_target_dir = None
        self._set_busy(True, tr("Loading {count} file(s)…").format(count=len(paths)))
        self.progress_panel.set_phase(tr("Reading files…"))
        max_px = self._jp2_max_px() if jp2_max_px is None else normalize_jp2_max_px(jp2_max_px)
        self._start_worker(MapLoadWorker(paths, jp2_max_px=max_px))

    @Slot(int, int)
    def _on_load_maps_progress(self, done: int, total: int):
        total = max(1, int(total))
        # Reading the files fills the bar to 96%; drawing them takes the rest.
        pct = int(max(0, min(96, int(done) * 96 / total)))
        self._show_progress_value(pct, tr("Loading frame {done} of {total}…").format(done=int(done), total=total))
        self.statusBar().showMessage(tr("Loading FITS: frame {done}/{total}").format(done=int(done), total=total), 2000)

    @Slot(object, object, object)
    def _on_local_maps_loaded(self, frames: object, paths: object, metadata: object):
        try:
            frames = list(frames or [])
            self._begin_drawing_phase(len(frames))
            self._apply_loaded_frames(frames, paths=list(paths or []), metadata=dict(metadata or {}))
            self._finish_progress()
        except Exception as exc:
            self._on_worker_failed(str(exc))

    def _sort_frames_by_time(self, frames: list[Any]) -> list[Any]:
        """Return frames sorted by observation time (stable).

        Frames whose header carries no usable time keep their original relative
        order and are placed after the timed ones, so a missing timestamp never
        scrambles the rest.
        """
        timed: list[tuple[datetime, int, Any]] = []
        untimed: list[Any] = []
        for index, frame in enumerate(frames):
            when = None
            try:
                when = frame_observation_time(frame)
            except Exception:
                when = None
            if when is not None:
                timed.append((when, index, frame))
            else:
                untimed.append(frame)
        timed.sort(key=lambda item: (item[0], item[1]))
        return [frame for _, _, frame in timed] + untimed

    def _apply_loaded_frames(self, frames: list[Any], *, paths: list[str], metadata: dict[str, Any]):
        if not frames:
            QMessageBox.information(self, tr("Solar Image Analysis"), tr("No map frames were loaded."))
            return
        replaying_project = self._pending_session_restore is not None
        # Order frames chronologically so the time-lapse / movie plays in
        # observation order regardless of how the files were uploaded or the
        # order downloads completed.
        frames = self._sort_frames_by_time(list(frames))
        # Keep a single consistent observing configuration. Archive windows mix
        # frames that must never be differenced against each other: STEREO/SECCHI
        # COR sequences interleave polarizer triplets (POLAR=0/120/240) with
        # total-brightness frames (POLAR=1001) at the same image size, plus small
        # browse "double" frames; mixed uploads can span wavelengths. Keeping only
        # the science group prevents raw-looking frames sneaking into running/base
        # difference views and movies.
        partition = partition_frames_by_config(frames)
        dropped_note = ""
        self._loaded_config_key = partition.kept_key
        if partition.dropped and len(partition.kept) >= 2:
            frames = partition.kept
            dropped_note = "\n" + tr("Note: {text}").format(text=backend_text(partition.note))
        elif partition.dropped:
            # Too few compatible frames to auto-filter; keep everything but warn.
            dropped_note = "\n" + tr(
                "Warning: this sequence mixes observing configurations "
                "(polarizer states, wavelengths or image sizes); running/base "
                "differences may be unreliable."
            )
        # Keep the frames as stored so North Up can be switched later, then turn
        # them north-up before anything else sees them: levels, derotation,
        # crops, region detection, labels and measurements all then work in
        # true solar coordinates.
        # Check each frame's header against its pixels (4096² / 2048² / 1024²,
        # plate scale and limb) before anything is measured; a header left at
        # full resolution on binned pixels is corrected here.
        frames, pixel_note = self._pixel_checked_frames(frames)
        dropped_note += pixel_note
        self._stored_frames = list(frames)
        frames, turned = self._oriented_frames(frames)
        if turned:
            dropped_note += "\n" + tr("Turned {count} frame(s) north-up (North Up is on).").format(count=turned)
        # Differencing frames with unequal exposure times in raw DN creates
        # false signal, so remember whether normalisation to DN/s is needed.
        self._exposure_varies = exposures_differ(frames)
        self._crop_applied = False
        self._applied_crop_arcsec = None
        self._applied_crop_pixels = None
        self._loaded_paths = list(paths or [])
        self._original_frames = list(frames)
        self._leveled_frames = list(frames)
        self._map_frames = list(frames)
        # The frames arrive at whatever level the archive was queried at; that
        # becomes the baseline the level selector derives everything else from.
        self._reset_level_state(frames, dict(metadata or {}))
        self._reset_derotation_state()
        # A composite belongs to the series it was built from; a new load makes
        # both the pixels and the layers' time matching meaningless.
        self._composite_stack = None
        self._composite_token = ""
        self._composite_labels = []
        self._overlay_specs = []
        if hasattr(self, "overlay_list"):
            self._refresh_overlay_list()
        self._map_metadata = dict(metadata or {})
        self._regions = []
        self._metadata_regions = []
        self._current_frame_index = 0
        self.region_table.setRowCount(0)
        self.metadata_status_label.setText(tr("Metadata: not loaded"))
        self._set_crop_mode_checked(False)
        self._set_loaded_state(True)
        self.frame_slider.blockSignals(True)
        self.frame_slider.setRange(0, max(0, len(self._map_frames) - 1))
        self.frame_slider.setValue(0)
        self.frame_slider.setEnabled(len(self._map_frames) > 1)
        self.frame_slider.blockSignals(False)
        self._select_default_colormap_for_wavelength(self._map_frames[0])
        self._render_current_frame()
        status = self._loaded_frame_status_text("Loaded", self._map_frames)
        save_dir = getattr(self, "_save_target_dir", None)
        if save_dir:
            status += "\n" + tr("Saved {count} file(s) to {save_dir}.").format(count=len(self._loaded_paths), save_dir=save_dir)
            self.statusBar().showMessage(tr("Saved {count} file(s) to {save_dir}").format(count=len(self._loaded_paths), save_dir=save_dir), 7000)
        else:
            self.statusBar().showMessage(
                tr("Loaded {count} {loaded_instrument_label} frame(s).").format(count=len(self._map_frames), loaded_instrument_label=tr(self._loaded_instrument_label())), 5000
            )
        self._save_target_dir = None
        if self._loaded_is_quicklook():
            dropped_note += "\n" + tr(
                "{note}. Processing levels, light curves, region statistics "
                "and active-region detection are disabled; load FITS for photometry."
            ).format(note=tr(QUICKLOOK_NOTE))
        self.analysis_text.setPlainText(status + dropped_note)
        details_bar = self.analysis_text.verticalScrollBar()
        details_bar.setValue(details_bar.maximum())
        self._update_load_summary()
        self._apply_instrument_visibility()
        self._refresh_level_controls()
        self._refresh_derotation_controls()
        # If these frames were loaded to restore a saved session, replay the
        # saved display state and CME picks now that the sequence is in memory.
        if self._pending_session_restore is not None:
            pending, self._pending_session_restore = self._pending_session_restore, None
            try:
                self._apply_session_restore(pending)
            except Exception as exc:  # noqa: BLE001 - a bad project must not crash the load
                QMessageBox.warning(
                    self,
                    tr("Open Project"),
                    tr("Frames loaded, but the saved analysis state could not be fully restored:\n{error}").format(error=exc),
                )
        if not replaying_project:
            self._notify_project_modified()

    def _update_load_summary(self) -> None:
        """Refresh the always-visible 'what is loaded' line in the sidebar."""
        if not hasattr(self, "load_summary_label"):
            return
        if not self._map_frames:
            self.load_summary_label.setText(tr("No data loaded."))
            return
        parts = [
            tr("Loaded: {instrument}").format(instrument=tr(self._loaded_instrument_label())),
            tr("{count} frame(s)").format(count=len(self._map_frames)),
        ]
        key = self._loaded_config_key
        if key is not None and self._loaded_instrument_class() == CORONAGRAPH:
            polar_state = key[3]
            parts.append(
                tr("total-brightness") if polar_state == "total"
                else tr("polarizer {angle}°").format(angle=polar_state[3:])
            )
        if self._exposure_varies:
            parts.append(tr("differences in DN/s"))
        if self._loaded_is_quicklook():
            parts.append(tr("JP2 quicklook (not calibrated)"))
        self.load_summary_label.setText(joined(" · ", parts))

    def _loaded_instrument_label(self, frames: list[Any] | None = None) -> str:
        """Short instrument label for status text, e.g. 'AIA', 'HMI', 'LASCO C2',
        'STEREO-A COR2', 'SUVI 171'."""
        frames = frames if frames is not None else self._map_frames
        if not frames:
            return QT_TRANSLATE_NOOP("", "image")
        frame = frames[0]
        inst = str(getattr(frame, "instrument", "") or "").upper()
        det = str(getattr(frame, "detector", "") or "").strip().upper()
        obs = str(getattr(frame, "observatory", "") or "").strip().upper()
        if "LASCO" in inst:
            return f"LASCO {det}".strip()
        if "EIT" in inst or det == "EIT":
            wl = self._frame_wavelength_value(frame)
            return f"EIT {int(round(wl))}" if wl else "EIT"
        if "AIA" in inst:
            return "AIA"
        if "HMI" in inst:
            return "HMI"
        if "SECCHI" in inst or det in ("EUVI", "COR1", "COR2", "HI1", "HI2"):
            # "STEREO_A"/"STEREO A" -> "STEREO-A"
            craft = obs.replace("_", "-").replace(" ", "-") if "STEREO" in obs else "STEREO"
            return f"{craft} {det}".strip()
        if "SUVI" in inst or "SOLAR ULTRAVIOLET IMAGER" in inst:
            wl = self._frame_wavelength_value(frame)
            return f"SUVI {int(round(wl))}" if wl else "SUVI"
        return (inst or det or "image").strip() or "image"

    def _frames_word(self) -> str:
        """Instrument word for dialogs: the loaded label, else a neutral term."""
        label = self._loaded_instrument_label()
        return label if label != "image" else QT_TRANSLATE_NOOP("", "solar image")

    def _export_basename(self, stem: str) -> str:
        """Instrument-aware default export filename, e.g. 'stereo_a_cor2_movie'."""
        label = self._loaded_instrument_label()
        if label == "image":
            return f"solar_{stem}"
        slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
        return f"{slug}_{stem}" if slug else f"solar_{stem}"

    def _loaded_frame_status_text(self, action: str, frames: list[Any]) -> str:
        """``action`` is ``"Loaded"`` or ``"Restored"``."""
        label = self._loaded_instrument_label(frames)
        if "LASCO" in label.upper():
            tools = tr("Use the embedded timeline, crop, colormap, difference and movie tools in this window.")
        else:
            tools = tr("Use the embedded timeline, crop controls, colormap, and active-region tools in this window.")
        heading = (
            tr("Restored {count} {loaded_instrument_label} frame(s).") if action == "Restored"
            else tr("Loaded {count} {loaded_instrument_label} frame(s).")
        )
        return (
            heading.format(count=len(frames), loaded_instrument_label=tr(label))
            + "\n" + self._frame_resolution_status(frames) + "\n" + tools
        )

    def _frame_resolution_status(self, frames: list[Any]) -> str:
        if not frames:
            return tr("Resolution: no frame loaded.")
        shape = np.asarray(getattr(frames[0], "data", np.empty((0, 0)))).shape
        if len(shape) < 2:
            return tr("Resolution: unknown.")
        height = int(shape[0])
        width = int(shape[1])
        if self._loaded_is_quicklook():
            meta = getattr(frames[0], "meta", None) or {}
            try:
                native = int(meta.get(NATIVE_SIZE_KEY) or 0)
            except (TypeError, ValueError):
                native = 0
            if native > max(width, height):
                return tr("Resolution: {width} x {height} px (JP2 quicklook, decoded down from {native} px).").format(
                    width=width, height=height, native=native)
            return tr("Resolution: {width} x {height} px (JP2 quicklook at its native size).").format(
                width=width, height=height)
        requested = bool(self._map_metadata.get("resolution_requested"))
        quality = tr("full-resolution requested") if requested else tr("native archive/file resolution")
        if min(width, height) >= 3000:
            quality += ", " + tr("high-detail frame")
        elif max(width, height) <= 1200:
            quality += ", " + tr("reduced-size frame")
        return tr("Resolution: {width} x {height} px ({quality}).").format(width=width, height=height, quality=quality)

    def _radio_reference_window(self) -> tuple[datetime, datetime] | None:
        """The e-Callisto radio burst time window from the parent analyzer."""
        parent = self.parent()
        if parent is None or not hasattr(parent, "_current_time_window_utc"):
            return None
        try:
            window = parent._current_time_window_utc()
        except Exception:
            return None
        if not window or len(window) < 2:
            return None
        try:
            start = window[0].replace(tzinfo=None)
            end = window[1].replace(tzinfo=None)
        except Exception:
            return None
        return (start, end)

    def _report_region_stats(self) -> None:
        if self._refuse_for_quicklook(tr("Region Stats")):
            return
        self._measure.report_region_stats()

    def show_region_lightcurve(self) -> None:
        if self._refuse_for_quicklook(tr("Region Light Curve")):
            return
        if not self._map_frames:
            QMessageBox.information(
                self,
                tr("Region Light Curve"),
                tr("Load or upload {frames_word} frames first. The light curve needs the time sequence.").format(frames_word=tr(self._frames_word())),
            )
            return
        if len(self._map_frames) < 2:
            QMessageBox.information(
                self,
                tr("Region Light Curve"),
                tr("A light curve needs at least two frames over time. Download a longer sequence."),
            )
            return
        bounds = None
        if self.crop_check.isChecked() and self._current_map_data is not None:
            bounds = self._crop_bounds_from_axis_fields(self._current_map_data.shape)
        try:
            lightcurve = extract_region_lightcurve(self._map_frames, bounds, normalize=True)
        except Exception as exc:
            QMessageBox.critical(self, tr("Region Light Curve"), tr("Could not build the light curve:\n{error}").format(error=exc))
            return
        dialog = RegionLightcurveDialog(
            lightcurve,
            radio_window=self._radio_reference_window(),
            instrument_label=self._frames_word(),
            parent=self,
        )
        dialog.show()
        # Keep a reference so the non-modal dialog is not garbage collected.
        self._lightcurve_dialog = dialog

    def _set_difference_mode(self, mode: str) -> None:
        if not self._map_frames:
            QMessageBox.information(
                self,
                tr("Plot Solar Images"),
                tr("Load selected archive records or upload local FITS files before plotting."),
            )
            return
        if mode == "running":
            select_value(self.movie_content_combo, "Running Difference")
        elif mode == "base":
            select_value(self.movie_content_combo, "Base Difference")
        else:
            select_value(self.movie_content_combo, "Frames")
        self._render_current_frame()

    def _on_frame_slider_changed(self, value: int) -> None:
        self._current_frame_index = max(0, min(int(value), max(0, len(self._map_frames) - 1)))
        self._render_current_frame()

    # Playback only has to fill the on-screen widget; handing matplotlib a full
    # 4096x4096 frame for a ~900 px box costs an order of magnitude more per
    # frame. Full resolution comes back the moment playback stops.
    PLAYBACK_DISPLAY_PIXEL_LIMIT = 1024

    def _set_fast_preview(self, active: bool) -> bool:
        """Trade exactness for frame rate while the view is in motion.

        Applies while playing and while a clip slider is being dragged: display
        limits come from a subsample and the matplotlib canvas is fed a
        decimated image. Both are restored the moment the motion stops, and
        neither touches the arrays the analysis tools read.
        """
        active = bool(active)
        if active == self._fast_preview_active:
            return False
        self._fast_preview_active = active
        self._set_playback_display_quality(active)
        return True

    def _playback_display_pixel_limit(self) -> int:
        """Decimation target: never below the pixels the widget can show.

        Scaled by the device pixel ratio so the image does not go soft on a
        Retina or 4K display, and given headroom above the widget size so a
        modest zoom during playback still has detail behind it.
        """
        limit = self.PLAYBACK_DISPLAY_PIXEL_LIMIT
        try:
            canvas = self._active_canvas()
            ratio = float(canvas.devicePixelRatioF() or 1.0)
            widget_px = max(canvas.width(), canvas.height()) * ratio
            limit = max(limit, int(widget_px * 1.5))
        except Exception:
            pass
        return int(limit)

    def _set_playback_display_quality(self, playing: bool) -> bool:
        limit = self._playback_display_pixel_limit() if playing else None
        changed = False
        for canvas in self._all_plot_canvases():
            setter = getattr(canvas, "set_display_pixel_limit", None)
            if callable(setter):
                before = getattr(canvas, "_display_pixel_limit", None)
                setter(limit)
                changed = changed or before != getattr(canvas, "_display_pixel_limit", None)
        return changed

    def play_frames(self) -> None:
        if len(self._map_frames) <= 1:
            return
        if self._current_frame_index >= len(self._map_frames) - 1:
            self.rewind_frames()
        self._set_fast_preview(True)
        self._refresh_play_timer()
        self._play_timer.start()

    def pause_frames(self) -> None:
        self._play_timer.stop()
        if self._set_fast_preview(False) and self._map_frames:
            # Repaint the frame we stopped on at full resolution.
            self._render_current_frame()

    def _refresh_play_timer(self) -> None:
        if self._play_timer.isActive():
            fps = max(1.0, float(self.fps_spin.value() or 1.0))
            self._play_timer.setInterval(max(1, int(round(1000.0 / fps))))

    def rewind_frames(self) -> None:
        self.pause_frames()
        self._set_frame_index(0)

    def previous_frame(self) -> None:
        self.pause_frames()
        self._set_frame_index(self._current_frame_index - 1)

    def next_frame(self) -> None:
        if not self._map_frames:
            return
        if self._current_frame_index >= len(self._map_frames) - 1:
            self.pause_frames()
            return
        self._set_frame_index(self._current_frame_index + 1)

    def _set_frame_index(self, index: int) -> None:
        index = max(0, min(int(index), max(0, len(self._map_frames) - 1)))
        self._current_frame_index = index
        self.frame_slider.blockSignals(True)
        self.frame_slider.setValue(index)
        self.frame_slider.blockSignals(False)
        self._render_current_frame()

    def _schedule_clip_render(self) -> None:
        """Throttle live clip-slider re-renders (leading edge + ~30 fps).

        Renders immediately on the first change, then at most once per ~33 ms
        while the handle keeps moving, with a final render after the last
        change. Keeps dragging smooth without re-rendering on every 0.1% tick.
        """
        if self._clip_render_timer.isActive():
            self._clip_render_pending = True
            return
        # Dragging a clip slider re-renders the same frame over and over; the
        # exact percentile sort makes that unusable at full resolution.
        self._set_fast_preview(True)
        self._render_current_frame()
        self._clip_render_timer.start()

    def _flush_clip_render(self) -> None:
        if self._clip_render_pending:
            self._clip_render_pending = False
            self._render_current_frame()
            return
        self._clip_render_timer.stop()
        # The handle has settled: redraw once at full quality, unless playback
        # is running and still wants the fast path.
        if not self._play_timer.isActive() and self._set_fast_preview(False):
            self._render_current_frame()

    def _render_current_frame(self) -> None:
        if not self._map_frames:
            for canvas in self._all_plot_canvases():
                canvas.clear_plot()
                canvas.set_map_title(tr("No image data loaded."))
            self.frame_label.setText(tr("Frame 0 / 0"))
            self.plot_title_label.setText(tr("No image data loaded."))
            return

        idx = max(0, min(self._current_frame_index, len(self._map_frames) - 1))
        frame, current, title = self._processed_frame(idx, mode=self._movie_mode(), nrgf=self._nrgf_active())

        # A built composite blends its layers over the frame exactly as processed
        # above — this frame's difference, filter, colormap, clip and scale — so
        # every view control keeps working on it. `current` stays the 2-D base
        # array the measure and statistics tools work on.
        composite = None
        if self._has_live_composite():
            composite = self._composite_rgb(idx, current)
            labels = [s.label for s in self._live_layer_specs() if s is not None and s.enabled]
            title += " + " + (" + ".join(labels) if labels else "overlay composite")

        if composite is not None:
            display_data = composite
            vmin = vmax = None
        else:
            # Shared with the movie exporter so the preview and the exported video
            # use identical scaling.
            display_data = apply_display_scale(current, self.scale_combo.currentData())

            vmin = None
            vmax = None
            if display_data.size > 0:
                lo = min(float(self.clip_low_slider.value()), float(self.clip_high_slider.value()) - 0.1)
                hi = max(float(self.clip_high_slider.value()), lo + 0.1)
                # One pass for both bounds, with no compacted copy of the frame:
                # the old form allocated two full arrays and sorted twice, which
                # on a 4096x4096 frame cost more than everything else combined.
                # While playing, take them from a subsample — the difference is
                # far below one display level and the exact sort is the single
                # biggest per-frame cost at full resolution.
                sample = display_data
                if self._fast_preview_active:
                    sample = subsample_for_statistics(display_data)
                vmin, vmax = (float(v) for v in finite_percentiles(sample, (lo, hi)))
                if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
                    vmin = None
                    vmax = None

        self._current_map_data = current
        self._current_frame_index = idx
        self._current_axis_transform = self._axis_transform_for_arcsec(frame=frame, data_shape=current.shape)
        canvas = self._active_canvas()
        canvas.set_colorbar_visible(self.colorbar_check.isChecked() and composite is None)
        canvas.set_colormap_name(self._resolved_colormap_name())
        canvas.plot_map_data(display_data, title=title, vmin=vmin, vmax=vmax, axis_transform=self._current_axis_transform)
        self.frame_label.setText(tr("Frame {idx} / {count}").format(idx=idx + 1, count=len(self._map_frames)))
        self.plot_title_label.setText(title)
        self._refresh_limb_overlay()
        self._refresh_region_overlays()
        self._refresh_graticule_overlay()
        self._refresh_vector_overlay()
        self._refresh_pfss_overlay()
        if hasattr(self, "_measure"):
            self._measure.on_frame_changed()

    def _nrgf_active(self) -> bool:
        """Whether the NRGF filter applies to what is on screen."""
        return bool(
            self._movie_mode() == "raw"
            and getattr(self, "nrgf_check", None) is not None
            and self.nrgf_check.isChecked()
            and self._effective_instrument_class() == CORONAGRAPH
        )

    def _processed_frame(
        self, idx: int, *, mode: str, nrgf: bool, frames: list[Any] | None = None
    ) -> tuple[Any, np.ndarray, str]:
        """Frame ``idx`` as the view shows it: ``(frame, 2-D data, title)``.

        Differenced per ``mode`` and NRGF-filtered when ``nrgf`` is set. Reads no
        widget, so a movie export can call it from its worker thread with the
        settings captured when the export started.
        """
        frames = self._map_frames if frames is None else frames
        frame = frames[idx]
        current = self._prepare_map_array(getattr(frame, "data"), "current frame")
        title = self._frame_title(frame, idx)

        # Frames with unequal EXPTIME must be differenced in rate units (DN/s):
        # subtracting raw DN would show the exposure ratio as false brightening.
        normalize = bool(self._exposure_varies) and mode in ("base", "running")
        unit_suffix = ", DN/s" if normalize else ""

        def _diff_ready(source_frame: Any, arr: np.ndarray) -> np.ndarray:
            if not normalize:
                return arr
            exptime = frame_exposure_time(source_frame)
            return arr / exptime if exptime and exptime > 0 else arr

        if mode == "base" and len(frames) > 1:
            base = self._prepare_map_array(getattr(frames[0], "data"), "base frame")
            if base.shape == current.shape:
                current = _diff_ready(frame, current) - _diff_ready(frames[0], base)
                title += f" (Base Difference{unit_suffix})"
            else:
                title += " (raw — size differs from base frame)"
        elif mode == "running" and len(frames) > 1:
            # Difference against the neighbour only when it shares this frame's
            # size; never label a raw frame as a difference (see the load-time
            # config partitioning that normally prevents this).
            differenced = False
            if idx == 0:
                other = self._prepare_map_array(getattr(frames[1], "data"), "next frame")
                if other.shape == current.shape:
                    current = _diff_ready(frames[1], other) - _diff_ready(frame, current)
                    differenced = True
            else:
                prev_frame = frames[idx - 1]
                prev = self._prepare_map_array(getattr(prev_frame, "data"), "previous frame")
                if prev.shape == current.shape:
                    current = _diff_ready(frame, current) - _diff_ready(prev_frame, prev)
                    differenced = True
            title += (
                f" (Running Difference{unit_suffix})"
                if differenced
                else " (raw — no matching frame to difference)"
            )
        elif nrgf:
            # NRGF flattens the corona's radial fall-off on plain frames only;
            # difference modes already remove the static background.
            current = self._nrgf_filter_frame(frame, current)
            title += " (NRGF)"
        return frame, current, title

    # -- live overlay composites ------------------------------------------------
    def _live_layer_specs(self, stack: Any = None) -> list[Any]:
        """Each built layer's *current* styling from Overlay Layers.

        ``None`` for a layer since removed from the stack; a layer's enabled
        flag, colormap, scale, opacity and midtones apply without a rebuild.
        """
        from src.backend.solar.coronagraph_composite import layer_identity

        stack = self._composite_stack if stack is None else stack
        if stack is None:
            return []
        current = {layer_identity(spec): spec for spec in self._overlay_specs}
        return [current.get(layer_identity(spec)) for spec in stack.specs]

    def _has_live_composite(self) -> bool:
        stack = self._composite_stack
        return (
            stack is not None
            and len(stack) == len(self._map_frames)
            and any(spec is not None and spec.enabled for spec in self._live_layer_specs(stack))
        )

    def _composite_base_spec(self) -> Any:
        """The base frame's styling: the view's own colormap, scale and clip."""
        from src.backend.solar.coronagraph_composite import LayerSpec

        low = min(float(self.clip_low_slider.value()), float(self.clip_high_slider.value()) - 0.1)
        high = max(float(self.clip_high_slider.value()), low + 0.1)
        return LayerSpec(
            instrument="BASE",
            label=self._loaded_instrument_label(),
            colormap=self._resolved_colormap_name(),
            scale=self.scale_combo.currentData(),
            clip_low=low,
            clip_high=high,
            gamma=1.0,
        )

    def _composite_rgb(self, idx: int, current: np.ndarray) -> np.ndarray:
        from src.backend.solar.coronagraph_composite import blend_stack_frame

        return blend_stack_frame(
            current,
            self._composite_base_spec(),
            self._composite_stack,
            idx,
            mode=self._movie_mode(),
            specs=self._live_layer_specs(),
        )

    def _nrgf_filter_frame(self, frame: Any, current: np.ndarray) -> np.ndarray:
        """NRGF-filter a coronagraph frame; fall back to the raw array on error."""
        try:
            from src.backend.solar.coronagraph import nrgf, solar_center_from_meta

            center = solar_center_from_meta(getattr(frame, "meta", None), data_shape=current.shape)
            filtered = nrgf(current, center)
            if np.isfinite(filtered).any():
                return filtered
        except Exception:
            pass
        return current

    def _movie_mode(self) -> str:
        text = str(self.movie_content_combo.currentData()).lower()
        if "running" in text:
            return "running"
        if "base" in text:
            return "base"
        return "raw"

    def _resolved_colormap_name(self) -> str:
        text = self.colormap_combo.currentText().strip()
        return text or self._default_aia_colormap_name()

    def _apply_observable_download_gating(self) -> None:
        """Enable the download controls the selected observable and product use.

        The product combo offers what the observable has (see data_products).
        The JSOC source/e-mail, frame size, cutout and high-resolution controls
        are SDO-only: SOHO, STEREO and GOES are served full-disk by the VSO or
        NOAA with no JSOC fast path or server-side binning, so for them these
        are greyed out (and Frame Size forced to Full disk). The JSOC source and
        e-mail are also greyed out for the synoptic and JP2 archives, which are
        plain HTTP. Re-evaluated whenever the observable, the product or the
        busy state changes.
        """
        if not hasattr(self, "source_combo"):
            return
        self._sync_product_controls()
        instrument = self._current_observable()[0]
        is_sdo = instrument in ("AIA", "HMI")
        is_aia = instrument == "AIA"
        has_quicklook = instrument in HELIOVIEWER_OBSERVABLES
        busy = bool(getattr(self, "_busy", False))
        product = self._current_product()
        # The JSOC source and e-mail only matter for the Fido/JSOC archive; the
        # synoptic and JP2 archives are plain HTTP.
        uses_jsoc = is_sdo and archive_for(product, self._frame_size_mode()) == ARCHIVE_SUNPY
        for widget in (self.source_combo, self.jsoc_email_edit):
            widget.setEnabled(uses_jsoc and not busy)
        self.frame_size_combo.setEnabled(is_sdo and not busy)
        self.cutout_widget.setEnabled(is_sdo and not busy)
        self.product_combo.setEnabled(not busy)
        self.jp2_size_combo.setEnabled(not busy)
        # Helioviewer near-real-time preview only exists for the SOHO instruments.
        if hasattr(self, "live_preview_btn"):
            self.live_preview_btn.setEnabled(has_quicklook)
        if hasattr(self, "live_preview_action"):
            self.live_preview_action.setEnabled(has_quicklook)
        # High-resolution VSO is an AIA-only product (HMI/LASCO have none), and
        # only means something for the full-resolution FITS.
        self.high_resolution_check.setEnabled(is_aia and product == PRODUCT_FITS_FULL and not busy)
        if not is_aia:
            self.high_resolution_check.setChecked(False)
        if not is_sdo:
            # Force full-disk VSO so the "needs JSOC e-mail" prompt path (binned
            # or cutout frame sizes) can never trigger for LASCO.
            idx = self.frame_size_combo.findData(SIZE_FULL)
            if idx >= 0 and self.frame_size_combo.currentIndex() != idx:
                was = self.frame_size_combo.blockSignals(True)
                self.frame_size_combo.setCurrentIndex(idx)
                self.frame_size_combo.blockSignals(was)
            self.cutout_widget.setVisible(False)

    def _apply_instrument_visibility(self) -> None:
        """Show only the tool groups that apply to the effective instrument.

        The sidebar serves six missions; showing every group at once buries the
        relevant tools. Loaded data wins over the selected observable so the
        panel matches what is actually on screen.
        """
        if not hasattr(self, "coronagraph_group"):
            return
        cls = self._effective_instrument_class()
        self.vector_group.setVisible(cls == MAGNETOGRAPH)
        self.region_group.setVisible(cls in (DISK_EUV, MAGNETOGRAPH, UNKNOWN))
        # PFSS applies to disk imagers and magnetographs. UNKNOWN is included
        # deliberately: a synoptic magnetogram loaded from disk classifies as
        # UNKNOWN, and that is exactly where the model is wanted.
        self.pfss_group.setVisible(cls in (DISK_EUV, MAGNETOGRAPH, UNKNOWN))
        self.coronagraph_group.setVisible(cls == CORONAGRAPH)
        # Overlay layers nest other instruments into a coronagraph's occulted
        # field of view, so they only make sense for a coronagraph base.
        self.overlay_group.setVisible(cls == CORONAGRAPH)
        self.hi_group.setVisible(cls == HELIOSPHERIC)
        # Disk-only mode buttons vanish for coronagraph/heliospheric work
        # (they are also disabled — see _set_loaded_state — so tests that only
        # check enabled state keep passing). Never re-show a widget inside a
        # collapsed accordion group.
        mode_expanded = is_group_expanded(self.mode_group)
        disk_visible = cls in (DISK_EUV, MAGNETOGRAPH, UNKNOWN) and mode_expanded
        for widget in (
            self.composite_btn,
            self.magnetogram_btn,
            self.mag_threshold_spin,
            self.detect_regions_btn,
            self.fetch_labels_btn,
        ):
            widget.setVisible(disk_visible)
        # Helioviewer quicklook only exists for the SOHO instruments.
        source_expanded = is_group_expanded(self.data_source_group)
        has_quicklook = self._current_observable()[0] in HELIOVIEWER_OBSERVABLES
        self.live_preview_btn.setVisible(has_quicklook and source_expanded)

    def _on_canvas_hover(self, x_arcsec: float | None, y_arcsec: float | None) -> None:
        """Live solar coordinate readout as the cursor moves over the map.

        Shows the point's heliographic longitude/latitude in the selected frame
        (HCI by default) when it lands on the disk, alongside the distance from
        Sun centre in solar radii, the position angle (N→E) and the pixel
        position. The canvas plots in helioprojective view coordinates where disk
        centre is (0, 0), so radius and PA follow directly from the hover
        position; lon/lat comes from projecting the point onto the solar surface.
        """
        if x_arcsec is None or y_arcsec is None or self._current_map_data is None:
            self.coord_readout_label.setText("")
            return
        try:
            x_pix, y_pix = self.pyqt_canvas.map_pixel_from_arcsec(float(x_arcsec), float(y_arcsec))
        except Exception:
            self.coord_readout_label.setText("")
            return
        ny, nx = self._current_map_data.shape[:2]
        if not (0 <= x_pix < nx and 0 <= y_pix < ny):
            self.coord_readout_label.setText("")
            return
        frame = (
            self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
            if self._map_frames
            else None
        )
        rsun = self._solar_radius_arcsec(frame) if frame is not None else 960.0
        r_rsun = float(np.hypot(x_arcsec, y_arcsec)) / rsun if rsun > 0 else float("nan")
        pa_deg = ruler_measurement((0.0, 0.0), (x_arcsec, y_arcsec)).position_angle_deg
        lonlat_text = self._hover_lonlat_text(frame, float(x_arcsec), float(y_arcsec), int(x_pix), int(y_pix))
        self.coord_readout_label.setText(
            tr("{lonlat_text}r = {r_rsun:.2f} R☉  ·  PA {pa_deg:.1f}°  ·  x={x_pix} y={y_pix} px").format(lonlat_text=lonlat_text, r_rsun=r_rsun, pa_deg=pa_deg, x_pix=int(x_pix), y_pix=int(y_pix))
        )

    def _hover_lonlat_text(self, frame: Any, x_arcsec: float, y_arcsec: float, x_pix: int, y_pix: int) -> str:
        """Selected-frame lon/lat prefix for the hover readout ('' when off-disk).

        The heliographic transform is comparatively expensive, so its result is
        cached per (frame, frame key, integer pixel) — the readout only recomputes
        when the cursor actually crosses into a new pixel.
        """
        if frame is None:
            return ""
        frame_key = self._grid_frame_key()
        cache_key = (id(frame), frame_key, x_pix, y_pix)
        if getattr(self, "_hover_lonlat_key", None) == cache_key:
            return self._hover_lonlat_value
        try:
            lonlat = point_lonlat(x_arcsec, y_arcsec, frame, frame_key=frame_key)
        except Exception:
            lonlat = None
        if lonlat is None:
            text = ""
        else:
            lon, lat = lonlat
            text = f"{SOLAR_FRAME_LABELS.get(frame_key, frame_key)} lon={lon:.1f}° lat={lat:.1f}°  ·  "
        self._hover_lonlat_key = cache_key
        self._hover_lonlat_value = text
        return text

    def _on_measure_tool_toggled(self, mode: str, on: bool) -> None:
        """Keep the checkable measurement tools mutually exclusive (and exclusive
        with the crop-ROI drag, which also consumes canvas mouse input)."""
        buttons = dict(zip(self._MEASURE_TOOL_MODES, self._measure_tool_buttons()))
        if not on:
            if self._measure.mode == mode:
                self._measure.set_mode(None)
            if mode in ("height_time", "circle_fit"):
                self._sync_tracking_panel_visibility()
            return
        for other_mode, btn in buttons.items():
            if other_mode != mode and btn.isChecked():
                btn.blockSignals(True)
                btn.setChecked(False)
                btn.blockSignals(False)
        if self.crop_check.isChecked():
            self._set_crop_mode_checked(False)
        self._measure.set_mode(mode)
        self._sync_tracking_panel_visibility()
        hints = {
            "ruler": tr("Ruler: click the first point on the image."),
            "profile": tr("Profile: click the start of the cut."),
            "height_time": tr(
                "Tracking: click the CME leading edge — the frame auto-advances and "
                "each pick lands in the table."
            ),
            "circle_fit": tr(
                "Circle fit: click ≥3 points along the CME front, then Commit Circle "
                "(Ctrl+Return) to record this frame."
            ),
            "length": tr("Length: click along the feature, then double-click the last point."),
            "area": self.surface_panel.hint_label.text(),
        }
        self.statusBar().showMessage(hints[mode], 8000)

    #: Checkable measurement tools, in toolbar order (see _measure_tool_buttons).
    _MEASURE_TOOL_MODES = ("ruler", "profile", "length", "area", "height_time", "circle_fit")

    def _measure_tool_buttons(self) -> tuple[QPushButton, ...]:
        return (
            self.ruler_tool_btn,
            self.profile_tool_btn,
            self.length_tool_btn,
            self.area_tool_btn,
            self.height_time_btn,
            self.circle_tool_btn,
        )

    def _pixel_checked_frames(self, frames: list[Any]) -> tuple[list[Any], str]:
        """Run the pixel-geometry check on every frame; returns ``(frames, note for the load summary)``."""
        from src.backend.solar.image_check import apply_check, check_frame

        out: list[Any] = []
        checks = []
        for frame in frames:
            try:
                check = check_frame(frame)
                out.append(apply_check(frame, check))
                checks.append(check)
            except Exception:
                out.append(frame)
        if not checks:
            return out, ""
        note = "\n" + tr("Pixel check: {summary}").format(summary=backend_parts(checks[0].summary()))
        fixed = sum(1 for c in checks if c.binning_fix)
        errors = [c for c in checks if c.error]
        if len(checks) > 1:
            note += " " + tr("(first of {count} frames)").format(count=len(checks))
        if fixed:
            note += "\n" + tr("Corrected the header of {count} frame(s): pixels binned but CDELT/CRPIX left at "
                              "full resolution.").format(count=fixed)
        if errors:
            note += "\n⚠ " + tr("{count} frame(s) fail the pixel check and cannot be measured: {error}.").format(
                count=len(errors), error=backend_text(errors[0].error))
        return out, note

    def _oriented_frames(self, frames: list[Any]) -> tuple[list[Any], int]:
        """``frames`` turned north-up when North Up is on; returns ``(frames, how many turned)``."""
        if not getattr(self, "north_up_check", None) or not self.north_up_check.isChecked():
            return list(frames), 0
        from src.backend.solar.orientation import north_up

        out: list[Any] = []
        turned = 0
        for frame in frames:
            try:
                rotated = north_up(frame)
            except Exception:
                rotated = frame
            turned += rotated is not frame
            out.append(rotated)
        return out, turned

    def _has_any_measurement(self) -> bool:
        measure = getattr(self, "_measure", None)
        if measure is None:
            return False
        surface = getattr(measure, "surface", None)
        return bool(
            measure.picks
            or measure.circles
            or (surface is not None and (surface.records or surface.shapes))
        )

    def _on_north_up_toggled(self, checked: bool) -> None:
        """Reload the loaded frames in the new orientation.

        Measurements are positions on the image, so they belong to one
        orientation; they are cleared (after asking) rather than left pointing
        at the mirror image.
        """
        stored = list(getattr(self, "_stored_frames", None) or [])
        if not stored or not self._map_frames:
            return
        if self._has_any_measurement():
            reply = QMessageBox.question(
                self,
                tr("North Up"),
                tr("Changing the orientation reloads the frames and clears the measurements "
                   "(CME picks, circle fits and the Surface table). Continue?"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                self._set_north_up_silently(not checked)
                return
        frame_index = int(self._current_frame_index)
        self._measure.clear_all()
        self._apply_loaded_frames(stored, paths=list(self._loaded_paths), metadata=dict(self._map_metadata or {}))
        self._reset_canvas_views()
        if 0 <= frame_index < len(self._map_frames):
            self._set_frame_index(frame_index)
        self.statusBar().showMessage(
            tr("Frames shown north-up.") if checked else tr("Frames shown as stored (not rotated)."), 6000
        )
        self._notify_project_modified()

    def _set_north_up_silently(self, checked: bool) -> None:
        self.north_up_check.blockSignals(True)
        self.north_up_check.setChecked(bool(checked))
        self.north_up_check.blockSignals(False)
        self._sync_north_up_bar()

    def _sync_north_up_bar(self, *_args: Any) -> None:
        """Keep the toolbar North Up in step with the display-options one."""
        bar = getattr(self, "north_up_bar_check", None)
        if bar is not None and bar.isChecked() != self.north_up_check.isChecked():
            bar.blockSignals(True)
            bar.setChecked(self.north_up_check.isChecked())
            bar.blockSignals(False)

    def _confirm_clear_surface_table(self) -> None:
        surface = self._measure.surface
        if not surface.records:
            return
        reply = QMessageBox.question(
            self,
            tr("Clear Table"),
            tr("Remove all {count} recorded surface measurement(s)?").format(count=len(surface.records)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            surface.clear_records()

    def _sync_tracking_panel_visibility(self) -> None:
        """Bring forward the side tab of the active tool.

        Both panels are a permanent part of the layout, gated by the
        Measurements switch. Length/Area show the Surface tab, the CME tools the
        tracking tab; any other tool leaves whichever tab was last in front.
        """
        mode = getattr(getattr(self, "_measure", None), "mode", None)
        if mode in ("length", "area"):
            self.measure_side_tabs.setCurrentWidget(self.surface_panel)
        elif mode in ("height_time", "circle_fit"):
            self.measure_side_tabs.setCurrentWidget(self.tracking_panel)

    def _on_measurements_toggled(self, checked: bool) -> None:
        """Gate the measurement tools and the CME tracking panel behind one
        switch. The panel stays in the layout but is unavailable until this is
        ticked."""
        checked = bool(checked)
        self.tracking_panel.setEnabled(checked)
        self.surface_panel.setEnabled(checked)
        if not checked:
            # Leaving measurement mode: drop any active tool so stray canvas
            # clicks stop landing as picks/overlays.
            for btn in self._measure_tool_buttons():
                if btn.isChecked():
                    btn.blockSignals(True)
                    btn.setChecked(False)
                    btn.blockSignals(False)
            if hasattr(self, "_measure"):
                self._measure.set_mode(None)
        # Re-apply the enabled state of every tool button for the new switch.
        self._set_loaded_state(bool(self._map_frames))

    def _on_pan_zoom_toggled(self, checked: bool) -> None:
        """Enable interactive pan/zoom on the loaded image. The zoom persists
        across frames so a movie can play zoomed-in."""
        self.pyqt_canvas.set_pan_zoom_enabled(bool(checked))

    def _on_details_toggled(self, expanded: bool) -> None:
        expanded = bool(expanded)
        self.analysis_text.setVisible(expanded)
        self.details_toggle_btn.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        if expanded:
            # Free the drawer and give it back a sensible share of the height.
            self.details_container.setMaximumHeight(16777215)
            total = max(1, sum(self.content_splitter.sizes()))
            self.content_splitter.setSizes([max(total - 110, 1), 110])
        else:
            # Pin the drawer to its header so the canvas gets all the space.
            self.details_container.setMaximumHeight(self.details_toggle_btn.sizeHint().height() + 4)

    def clear_all_measurements(self) -> None:
        """Clear and reset every measurement (toolbar Clear button)."""
        for btn in self._measure_tool_buttons():
            if btn.isChecked():
                btn.blockSignals(True)
                btn.setChecked(False)
                btn.blockSignals(False)
        self._measure.set_mode(None)
        if self.tracking_panel.lock_center_check.isChecked():
            self.tracking_panel.lock_center_check.blockSignals(True)
            self.tracking_panel.lock_center_check.setChecked(False)
            self.tracking_panel.lock_center_check.blockSignals(False)
        self._measure.clear_all()
        self._sync_tracking_panel_visibility()
        self._notify_project_modified()

    def _sync_aia_sun_control(self) -> None:
        """Tick the AIA Sun box when its layer is active; enable it for LASCO frames.

        The box mirrors the layer stack rather than holding its own state, so
        removing or un-ticking the layer in Overlay Layers, or restoring a
        project, is reflected here.
        """
        if not hasattr(self, "aia_sun_check"):
            return
        from src.backend.solar.coronagraph_composite import is_aia_sun_layer

        base = (getattr(self, "_original_frames", None) or getattr(self, "_map_frames", None) or [None])[0]
        is_lasco = base is not None and self._frame_lasco_detector(base) is not None
        enabled = bool(is_lasco) and not getattr(self, "_busy", False)
        self.aia_sun_check.setEnabled(enabled)
        self.aia_sun_cmap_combo.setEnabled(enabled)
        specs = getattr(self, "_overlay_specs", None) or []
        sun = next((spec for spec in specs if is_aia_sun_layer(spec)), None)
        active = sun is not None and sun.enabled
        self._syncing_aia_sun = True
        try:
            if self.aia_sun_check.isChecked() != active:
                self.aia_sun_check.setChecked(active)
            if sun is not None and self.aia_sun_cmap_combo.currentText() != sun.colormap:
                self.aia_sun_cmap_combo.setCurrentText(sun.colormap)
        finally:
            self._syncing_aia_sun = False

    def _on_aia_sun_toggled(self, checked: bool) -> None:
        """Add the AIA 193 Sun layer and build, or remove it and restore the view."""
        if self._syncing_aia_sun:
            return
        from src.backend.solar.coronagraph_composite import aia_sun_layer, is_aia_sun_layer

        others = [spec for spec in self._overlay_specs if not is_aia_sun_layer(spec)]
        if checked:
            base = (self._original_frames or self._map_frames or [None])[0]
            detector = self._frame_lasco_detector(base) if base is not None else None
            if detector is None:
                self._sync_aia_sun_control()
                return
            layer = replace(
                aia_sun_layer("LASCO", detector),
                colormap=self.aia_sun_cmap_combo.currentText().strip() or "sdoaia193",
            )
            self._overlay_specs = [*others, layer]
            self._invalidate_composite()
            self._refresh_overlay_list()
            if not self.build_composite():
                # Refused (busy, declined, unusable frames): leave things as they were.
                self._overlay_specs = others
                self._refresh_overlay_list()
            return
        self._overlay_specs = others
        self._refresh_overlay_list()
        if self._has_live_composite():
            # The other layers are still built; just stop drawing this one.
            self._render_current_frame()
        else:
            self.clear_composite()

    def _on_aia_sun_colormap_changed(self, text: str) -> None:
        """Restyle the AIA Sun layer; drawn at once, nothing is rebuilt."""
        if self._syncing_aia_sun:
            return
        from src.backend.solar.coronagraph_composite import is_aia_sun_layer

        colormap = str(text or "").strip()
        index = next((i for i, spec in enumerate(self._overlay_specs) if is_aia_sun_layer(spec)), None)
        if not colormap or index is None:
            return  # remembered by the combo for the next tick
        self._overlay_specs[index] = replace(self._overlay_specs[index], colormap=colormap)
        if self._selected_overlay_index() == index:
            self._sync_overlay_editor()
        self._apply_layer_edit(self._overlay_specs[index])

    def _sync_nrgf_enabled(self) -> None:
        """NRGF applies to plain frames only — differences already remove the
        radial background, so the toggle greys out in difference modes."""
        is_raw = self._movie_mode() == "raw"
        is_coronagraph = self._effective_instrument_class() == CORONAGRAPH
        self.nrgf_check.setEnabled(bool(self._map_frames) and is_raw and is_coronagraph)
        if not is_raw and self.nrgf_check.isChecked():
            self.nrgf_check.blockSignals(True)
            self.nrgf_check.setChecked(False)
            self.nrgf_check.blockSignals(False)
            self._render_current_frame()

    def build_hi_jmap(self) -> None:
        """Background-subtract the HI sequence and show its time–elongation J-map."""
        from src.backend.solar.hi_jmap import build_jmap, subtract_background
        from src.backend.solar.coronagraph import solar_center_from_meta
        from src.ui.solar.solar_measure_tools import JMapDialog

        if len(self._map_frames) < 2:
            QMessageBox.information(self, tr("HI J-map"), tr("Load at least two HI frames first."))
            return
        try:
            arrays = [np.asarray(getattr(f, "data"), dtype=float) for f in self._map_frames]
            method = str(self.hi_background_combo.currentData() or "median")
            subtracted = subtract_background(arrays, method=method)
            frame0 = self._map_frames[0]
            try:
                center = solar_center_from_meta(getattr(frame0, "meta", None), data_shape=arrays[0].shape)
            except Exception:
                ny, nx = arrays[0].shape
                center = ((nx - 1) / 2.0, (ny - 1) / 2.0)
            jmap = build_jmap(subtracted, center, float(self.hi_pa_spin.value()), half_width=1)
            scale = abs(float(self._current_axis_transform.get("x_scale_arcsec_per_pix", 1.0))) or 1.0
            radii_arcsec = jmap.radii_pixels * scale
        except Exception as exc:
            QMessageBox.critical(self, tr("HI J-map"), tr("Could not build the J-map:\n{error}").format(error=exc))
            return
        title = f"{self._frames_word()}  ·  PA {int(self.hi_pa_spin.value())}°  ·  {method} background"
        dialog = JMapDialog(jmap.image, radii_arcsec, title=title, parent=self)
        self._jmap_dialog = dialog
        dialog.show()
        self.statusBar().showMessage(tr("J-map built from the loaded HI sequence."), 6000)

    # ----------------------------------------------------------- overlay layers
    def _overlay_set_editor_enabled(self, enabled: bool) -> None:
        """Enable the per-layer editors only while a layer row is selected."""
        for widget in (
            self.overlay_colormap_combo,
            self.overlay_scale_combo,
            self.overlay_opacity_slider,
            self.overlay_gamma_slider,
            self.overlay_inner_spin,
            self.overlay_outer_spin,
            self.overlay_remove_btn,
        ):
            widget.setEnabled(bool(enabled))

    def _selected_overlay_index(self) -> int:
        return int(self.overlay_list.currentRow())

    def _overlay_layer_label(self, spec: Any) -> str:
        """List text for a layer, flagging an approximate screen assumption."""
        suffix = "" if not spec.is_approximate() else "  ~"
        return f"{spec.label}{suffix}"

    def _refresh_overlay_list(self) -> None:
        """Rebuild the list widget from ``self._overlay_specs``."""
        blocked = self.overlay_list.blockSignals(True)
        current = self._selected_overlay_index()
        self.overlay_list.clear()
        for spec in self._overlay_specs:
            item = QListWidgetItem(self._overlay_layer_label(spec))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if spec.enabled else Qt.Unchecked)
            if spec.is_approximate():
                item.setToolTip(
                    tr("Reprojected with a spherical-screen assumption because this is\n"
                       "optically-thin coronal emission with no single line-of-sight depth.\n"
                       "Good for morphology and event identification, not for photometry.")
                )
            self.overlay_list.addItem(item)
        if 0 <= current < self.overlay_list.count():
            self.overlay_list.setCurrentRow(current)
        elif self.overlay_list.count():
            self.overlay_list.setCurrentRow(0)
        self.overlay_list.blockSignals(blocked)
        self._sync_overlay_editor()
        self._refresh_overlay_note()
        self._sync_aia_sun_control()

    def _refresh_overlay_note(self) -> None:
        """One-line summary under the list: layer count and the approximate flag."""
        specs = [s for s in self._overlay_specs if s.enabled]
        if not self._overlay_specs:
            self.overlay_note_label.setText(tr("No layers yet — pick an observable and Add."))
        elif any(s.is_approximate() for s in specs):
            self.overlay_note_label.setText(
                tr("{count} active. '~' marks an approximate cross-observer reprojection.").format(count=len(specs))
            )
        else:
            self.overlay_note_label.setText(tr("{count} active layer(s).").format(count=len(specs)))
        has_layers = bool(specs) and bool(self._map_frames)
        self.overlay_build_btn.setEnabled(has_layers and not self._busy)
        self.overlay_clear_btn.setEnabled(self._composite_stack is not None)

    def _sync_overlay_editor(self) -> None:
        """Load the selected layer's style into the editor widgets."""
        index = self._selected_overlay_index()
        if not (0 <= index < len(self._overlay_specs)):
            self._overlay_set_editor_enabled(False)
            return
        spec = self._overlay_specs[index]
        inner, outer = spec.resolved_fov()
        for widget, setter, value in (
            (self.overlay_colormap_combo, "setCurrentText", spec.colormap),
            (self.overlay_scale_combo, "setCurrentIndex", max(0, self.overlay_scale_combo.findData(spec.scale))),
            (self.overlay_opacity_slider, "setValue", int(round(spec.opacity * 100))),
            (self.overlay_gamma_slider, "setValue", int(round(spec.gamma * 100))),
            (self.overlay_inner_spin, "setValue", float(inner)),
            (self.overlay_outer_spin, "setValue", float(outer)),
        ):
            blocked = widget.blockSignals(True)
            getattr(widget, setter)(value)
            widget.blockSignals(blocked)
        self._overlay_set_editor_enabled(True)

    def _on_overlay_style_changed(self) -> None:
        """Write the editor values back into the selected layer's spec."""
        from dataclasses import replace as _replace

        index = self._selected_overlay_index()
        if not (0 <= index < len(self._overlay_specs)):
            return
        edited = _replace(
            self._overlay_specs[index],
            colormap=self.overlay_colormap_combo.currentText().strip() or "inferno",
            scale=self.overlay_scale_combo.currentData() or "log",
            opacity=float(self.overlay_opacity_slider.value()) / 100.0,
            gamma=max(0.05, float(self.overlay_gamma_slider.value()) / 100.0),
            inner_rsun=float(self.overlay_inner_spin.value()),
            outer_rsun=float(self.overlay_outer_spin.value()),
        )
        self._overlay_specs[index] = edited
        self._apply_layer_edit(edited)

    def _apply_layer_edit(self, edited: Any) -> None:
        """Redraw with an edited layer, or drop the composite if it must be rebuilt.

        Styling is applied at draw time. Only a layer that now reaches further
        than it was reprojected for — or one that was never built — needs the
        archive and reprojection again.
        """
        from src.backend.solar.coronagraph_composite import layer_identity

        stack = self._composite_stack
        built = None
        if stack is not None:
            built = next((s for s in stack.specs if layer_identity(s) == layer_identity(edited)), None)
        self._sync_aia_sun_control()
        if built is None or edited.resolved_fov()[1] > built.resolved_fov()[1] + 1e-6:
            self._invalidate_composite(tr("layer settings changed"))
            return
        self._refresh_overlay_note()
        self._render_current_frame()

    def _on_overlay_item_changed(self, item: Any) -> None:
        """Mirror a row's tick box into its spec's ``enabled`` flag."""
        from dataclasses import replace as _replace

        row = self.overlay_list.row(item)
        if not (0 <= row < len(self._overlay_specs)):
            return
        enabled = item.checkState() == Qt.Checked
        if enabled != self._overlay_specs[row].enabled:
            self._overlay_specs[row] = _replace(self._overlay_specs[row], enabled=enabled)
            self._apply_layer_edit(self._overlay_specs[row])
        self._refresh_overlay_note()
        self._sync_aia_sun_control()

    def add_overlay_layer(self) -> None:
        """Add the selected observable to the layer stack."""
        from src.backend.solar.coronagraph_composite import (
            LayerSpec,
            default_fov_rsun,
            default_gamma_for,
        )

        data = self.overlay_add_combo.currentData()
        if not (isinstance(data, (tuple, list)) and len(data) == 2):
            return
        # PySide6 hands back tuple userData as a list, while a session restore
        # yields a tuple. Normalise so the same layer hashes and compares equal
        # whichever way it arrived.
        instrument = str(data[0]).upper()
        value = tuple(data[1]) if isinstance(data[1], list) else data[1]
        label = self.overlay_add_combo.currentText()
        if any(s.instrument == instrument and s.value == value for s in self._overlay_specs):
            QMessageBox.information(self, tr("Overlay Layers"), tr("{label} is already in the stack.").format(label=label))
            return
        inner, outer = default_fov_rsun(instrument, value)
        self._overlay_specs.append(
            LayerSpec(
                instrument=instrument,
                value=value,
                label=label,
                colormap=default_colormap_for_observable(instrument, value),
                scale="log" if instrument in ("AIA", "SUVI", "SECCHI", "EIT") else "linear",
                gamma=default_gamma_for(instrument, value),
                inner_rsun=inner,
                outer_rsun=outer,
            )
        )
        self._invalidate_composite(tr("layer added"))
        self._refresh_overlay_list()
        self.overlay_list.setCurrentRow(len(self._overlay_specs) - 1)

    def remove_overlay_layer(self) -> None:
        index = self._selected_overlay_index()
        if not (0 <= index < len(self._overlay_specs)):
            return
        self._overlay_specs.pop(index)
        self._invalidate_composite(tr("layer removed"))
        self._refresh_overlay_list()

    def _invalidate_composite(self, reason: str = "") -> None:
        """Drop composited pixels whose inputs no longer apply."""
        if self._composite_stack is None:
            self._refresh_overlay_note()
            return
        self._composite_stack = None
        self._composite_token = ""
        self._composite_labels = []
        self._refresh_overlay_note()
        if reason:
            self.plot_title_label.setText(tr("Composite cleared — {reason}. Rebuild to apply.").format(reason=reason))
        self._render_current_frame()

    def clear_composite(self) -> None:
        """Return to the plain loaded frames, keeping the layer stack intact."""
        self._composite_stack = None
        self._composite_token = ""
        self._composite_labels = []
        self._refresh_overlay_note()
        self._render_current_frame()

    def build_composite(self) -> bool:
        """Download and reproject every enabled layer; they are blended when drawn.

        Returns whether the build started.
        """
        from src.backend.solar.coronagraph_composite import layer_config_hash

        if self.is_operation_running():
            QMessageBox.information(self, tr("Overlay Layers"), tr("Another operation is still running."))
            return False
        base_frames = self._original_frames or self._map_frames
        if not base_frames:
            QMessageBox.information(self, tr("Overlay Layers"), tr("Load a coronagraph series first."))
            return False
        if not hasattr(base_frames[0], "reproject_to"):
            QMessageBox.warning(
                self,
                tr("Overlay Layers"),
                tr("The loaded frames are derived arrays without full world coordinates,\n"
                   "so other instruments cannot be reprojected onto them. Reload the\n"
                   "series from the archive and build the composite before cropping."),
            )
            return False
        specs = [s for s in self._overlay_specs if s.enabled]
        if not specs:
            QMessageBox.information(self, tr("Overlay Layers"), tr("Add at least one layer first."))
            return False

        # Only what reprojection depends on: the base's styling and difference
        # mode are applied when drawing.
        self._composite_token = layer_config_hash(specs)

        # Composited pixels are held for the whole series, so check the cost up
        # front rather than discovering it when the OS kills the process.
        shape = np.asarray(getattr(base_frames[0], "data")).shape[:2]
        megabytes = len(base_frames) * shape[0] * shape[1] * 3 / (1024.0 * 1024.0)
        if megabytes > 2048:
            QMessageBox.warning(
                self,
                tr("Overlay Layers"),
                tr("This series would need about {megabytes:.1f} GB of composited images ({count} frames at "
                   "{shape}x{shape2}).\n\nLoad a shorter time range, a coarser cadence, or crop before building.").format(megabytes=megabytes / 1024.0, count=len(base_frames), shape=shape[1], shape2=shape[0]),
            )
            return False

        estimate = len(base_frames) * len(specs)
        reprojections = min(estimate, CompositeBuildWorker.MAX_LAYER_FILES * len(specs))
        if estimate > 60 or megabytes > 512:
            answer = QMessageBox.question(
                self,
                tr("Overlay Layers"),
                tr("{count} frames x {count2} layer(s).\n\nUp to {reprojections} reprojections, roughly "
                   "{reprojections2:.0f}-{reprojections3:.0f} minutes plus downloads, and about {megabytes:.0f} "
                   "MB of composited images.\n\nContinue?").format(count=len(base_frames), count2=len(specs), reprojections=reprojections, reprojections2=reprojections * 0.5 / 60, reprojections3=reprojections * 1.5 / 60, megabytes=megabytes),
            )
            if answer != QMessageBox.Yes:
                return False

        self._composite_pending_labels = [str(s.label) for s in specs]
        self.overlay_progress.setValue(0)
        self.overlay_progress.setVisible(True)
        self._set_busy(True, tr("Building the overlay composite…"))
        self._start_worker(
            CompositeBuildWorker(
                base_frames,
                specs,
                window_minutes=int(self.overlay_window_spin.value()),
                cache_dir=self.cache_dir,
            )
        )
        return True

    def _on_composite_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.overlay_progress.setValue(int(round(100.0 * done / total)))

    def _on_composite_finished(self, stack: Any, warnings: Any) -> None:
        self.overlay_progress.setVisible(False)
        notes = list(warnings or [])
        if stack is None or not getattr(stack, "specs", None):
            self._composite_token = ""
            self._composite_stack = None
            QMessageBox.warning(
                self,
                tr("Overlay Layers"),
                tr("No composite could be built.") + "\n\n" + ("\n".join(notes) or tr("No layers produced data.")),
            )
            self._render_current_frame()
            return
        if self._crop_applied and self._applied_crop_pixels is not None and len(stack) == len(self._map_frames):
            # Built on the uncropped frames: cut it like the frames on screen.
            stack = stack.cropped(self._applied_crop_pixels)
        self._composite_stack = stack
        self._composite_labels = list(getattr(self, "_composite_pending_labels", []) or [])
        self._refresh_overlay_note()
        self._render_current_frame()
        if notes:
            self.analysis_text.setPlainText(
                tr("Overlay composite built with warnings:") + "\n  " + "\n  ".join(notes)
            )
            QMessageBox.information(
                self,
                tr("Overlay Layers"),
                tr("The composite was built, but some layers were skipped:") + "\n\n" + "\n".join(notes[:8]),
            )

    def _restore_overlay_layers(self, saved: Any) -> None:
        """Rebuild the layer stack from a saved session recipe.

        Only the recipe is restored; the composited pixels are not stored in the
        session, so the user re-runs Build. Unknown or malformed entries are
        skipped rather than failing the whole restore.
        """
        from src.backend.solar.coronagraph_composite import LayerSpec

        if not isinstance(saved, dict):
            return
        window_minutes = saved.get("window_minutes")
        if window_minutes:
            was = self.overlay_window_spin.blockSignals(True)
            self.overlay_window_spin.setValue(int(window_minutes))
            self.overlay_window_spin.blockSignals(was)

        fields = {f for f in LayerSpec.__dataclass_fields__}
        specs: list[Any] = []
        for entry in saved.get("layers") or []:
            if not isinstance(entry, dict):
                continue
            payload = {k: v for k, v in entry.items() if k in fields}
            if not payload.get("instrument"):
                continue
            # JSON turns the SECCHI (spacecraft, detector, wavelength) tuple into
            # a list; restore the tuple so it matches the combo's userData.
            if isinstance(payload.get("value"), list):
                payload["value"] = tuple(payload["value"])
            try:
                specs.append(LayerSpec(**payload))
            except Exception:
                continue

        self._overlay_specs = specs
        self._composite_stack = None
        self._composite_token = ""
        self._composite_labels = []
        self._refresh_overlay_list()
        if specs:
            self.statusBar().showMessage(
                tr("Restored {count} overlay layer(s) — click Build Composite to render them.").format(count=len(specs)),
                8000,
            )

    def open_multiview_dialog(self) -> None:
        """Compare the loaded view against a second observable's viewpoint."""
        if not self._map_frames:
            QMessageBox.information(self, tr("Compare Viewpoint"), tr("Load frames first."))
            return
        from src.ui.solar.multiview_dialog import MultiViewpointDialog

        # Pass the original loader outputs: crop/composite replace _map_frames
        # with derived wrappers that cannot be reprojected (no reproject_to).
        reference = self._original_frames or self._map_frames
        index = max(0, min(self._current_frame_index, len(reference) - 1))
        dialog = MultiViewpointDialog(
            self,
            reference_frames=reference,
            reference_index=index,
            reference_label=self._frames_word(),
            cache_dir=self.cache_dir,
            jsoc_email=str(self.jsoc_email_edit.text() or "").strip(),
            theme=self.theme,
        )
        self._multiview_dialog = dialog
        dialog.show()

    def open_gcs_fitting_window(self) -> None:
        """Open the standalone three-viewpoint GCS fitting window."""
        # Lazy import, as every heavy window here is: it keeps this window's own
        # import cheap. No packaging entry is needed — the specs bundle 'src.ui'
        # as a whole package (FITS_Analyzer.spec:112).
        from src.ui.gcs.gcs_fitting_window import GCSFittingWindow

        existing = getattr(self, "_gcs_window", None)
        try:
            alive = existing is not None and bool(existing.windowTitle())
        except Exception:
            alive = False
        # Reopening from a different parent frame must update an existing GCS
        # window too; previously its original event remained silently selected.
        target = None
        frames = self._map_frames or self._original_frames
        if frames:
            index = max(0, min(int(getattr(self, "_current_frame_index", 0)), len(frames) - 1))
            target = frame_observation_time(frames[index])
        host = self._project_host()
        if host is not None and hasattr(host, "open_gcs_fitting_window"):
            # One GCS window per project: the main window owns it, so the radio
            # and solar windows always drive the same fit.
            self._gcs_window = host.open_gcs_fitting_window(target, cache_dir=self.cache_dir)
            return
        if not alive:
            # The GCS window loads only Helioviewer JPEG2000 frames, so nothing
            # loaded here is handed over as pixels. What carries across is the
            # moment: starting on the frame being looked at means "Fetch all" goes
            # straight to this event.
            self._gcs_window = GCSFittingWindow(
                self,
                target_time=target,
                cache_dir=self.cache_dir,
                theme=self.theme,
            )
        elif target is not None:
            self._gcs_window.set_target_time(target)
        self._gcs_window.show()
        self._gcs_window.raise_()
        self._gcs_window.activateWindow()

    def _on_query_wavelength_changed(self, _index: int) -> None:
        # High-resolution VSO / JSOC / composite only apply to SDO; gate the
        # SDO-only download controls for HMI and SOHO/LASCO observables, and
        # adapt the visible tool groups to the selected instrument.
        self._apply_observable_download_gating()
        self._apply_instrument_visibility()
        if self._map_frames:
            return
        self._select_default_colormap_for_wavelength()
        self._render_current_frame()

    def _select_default_colormap_for_wavelength(self, frame: Any | None = None) -> None:
        name = self._default_aia_colormap_name(frame)
        index = self.colormap_combo.findText(name)
        if index < 0:
            return
        was_blocked = self.colormap_combo.blockSignals(True)
        self.colormap_combo.setCurrentIndex(index)
        self.colormap_combo.blockSignals(was_blocked)
        for canvas in self._all_plot_canvases():
            canvas.set_colormap_name(name)

    def _frame_lasco_detector(self, frame: Any | None = None) -> str | None:
        """If the frame (or the selected observable) is SOHO/LASCO, return its
        detector ('C2'/'C3'), else None."""
        source = frame
        if source is None and self._map_frames:
            source = self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
        if source is not None:
            instrument = str(getattr(source, "instrument", "") or "").upper()
            if "LASCO" in instrument:
                detector = str(getattr(source, "detector", "") or "").strip().upper()
                return detector if detector in LASCO_COLORMAPS else "C2"
            # An explicit non-LASCO frame must not fall back to the combo.
            if frame is not None:
                return None
        if frame is None:
            instrument, value = self._current_observable()
            if instrument == "LASCO":
                detector = str(value or "").strip().upper()
                return detector if detector in LASCO_COLORMAPS else "C2"
        return None

    def _frame_hmi_product(self, frame: Any | None = None) -> str | None:
        """If the frame (or the selected observable) is HMI, return its product."""
        source = frame
        if source is None and self._map_frames:
            source = self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
        if source is not None:
            instrument = str(getattr(source, "instrument", "") or "").upper()
            meta = getattr(source, "meta", {}) or {}
            content = str((meta.get("content") if isinstance(meta, dict) else "") or "").strip().lower()
            if content in HMI_PRODUCT_CONTENT:
                return HMI_PRODUCT_CONTENT[content]
            if "HMI" in instrument:
                return "magnetogram"
            if source is not None and frame is not None:
                return None
        if frame is None:
            instrument, value = self._current_observable()
            if instrument == "HMI":
                return str(value)
        return None

    def _frame_eit_colormap(self, frame: Any | None = None) -> str | None:
        """Colormap for a SOHO/EIT frame (or the selected observable).

        EIT shares its 171 and 304 A passbands with AIA, so without this step the
        wavelength fallback at the end of the chain would hand an EIT frame
        sdoaia171/sdoaia304 - and sdoaia193 for its 195 and 284 passbands, which
        AIA does not carry at all.
        """
        source = frame
        if source is None and self._map_frames:
            source = self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
        if source is not None:
            instrument = str(getattr(source, "instrument", "") or "").upper()
            detector = str(getattr(source, "detector", "") or "").strip().upper()
            # Level-zero frames report "EIT"; L1 frames the full instrument name.
            if "EIT" in instrument or detector == "EIT":
                return _eit_colormap_name(self._frame_wavelength_value(source))
            # An explicit non-EIT frame must not fall back to the combo.
            if frame is not None:
                return None
        if frame is None:
            instrument, value = self._current_observable()
            if instrument == "EIT":
                return _eit_colormap_name(value)
        return None

    def _frame_stereo_suvi_colormap(self, frame: Any | None = None) -> str | None:
        """Colormap for a STEREO/SECCHI or GOES/SUVI frame (or selected observable)."""
        source = frame
        if source is None and self._map_frames:
            source = self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
        if source is not None:
            instrument = str(getattr(source, "instrument", "") or "").upper()
            detector = str(getattr(source, "detector", "") or "").strip().upper()
            if "SUVI" in instrument:
                return _suvi_colormap_name(self._frame_wavelength_value(source))
            if "SECCHI" in instrument or detector in ("COR1", "COR2", "EUVI", "HI1", "HI2"):
                return _secchi_colormap_name(detector, self._frame_wavelength_value(source))
            # An explicit non-STEREO/SUVI frame must not fall back to the combo.
            if frame is not None:
                return None
        if frame is None:
            instrument, value = self._current_observable()
            if instrument == "SUVI":
                return _suvi_colormap_name(value)
            if instrument == "SECCHI":
                _spacecraft, det, wavelength = value
                return _secchi_colormap_name(det, wavelength)
        return None

    def _default_aia_colormap_name(self, frame: Any | None = None) -> str:
        detector = self._frame_lasco_detector(frame)
        if detector is not None:
            return LASCO_COLORMAPS.get(detector, "soholasco2")
        eit = self._frame_eit_colormap(frame)
        if eit is not None:
            return eit
        stereo_suvi = self._frame_stereo_suvi_colormap(frame)
        if stereo_suvi is not None:
            return stereo_suvi
        product = self._frame_hmi_product(frame)
        if product is not None:
            return HMI_COLORMAPS.get(product, "gray")
        wavelength = self._frame_wavelength_value(frame)
        if wavelength is None:
            instrument, value = self._current_observable()
            if instrument == "AIA":
                try:
                    wavelength = float(value)
                except Exception:
                    wavelength = None
        if wavelength is None:
            return "sdoaia193"
        rounded = int(round(float(wavelength)))
        if rounded in AIA_WAVELENGTHS:
            return f"sdoaia{rounded}"
        return "sdoaia193"

    def _frame_wavelength_value(self, frame: Any | None = None) -> float | None:
        source = frame
        if source is None and self._map_frames:
            source = self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
        if source is None:
            return None
        candidates = [
            getattr(source, "wavelength", None),
            getattr(source, "meta", {}).get("wavelnth") if isinstance(getattr(source, "meta", None), dict) else None,
            getattr(source, "meta", {}).get("wave_len") if isinstance(getattr(source, "meta", None), dict) else None,
        ]
        for value in candidates:
            parsed = self._parse_wavelength_value(value)
            if parsed is not None:
                return parsed
        return None

    @staticmethod
    def _parse_wavelength_value(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except Exception:
            pass
        try:
            numeric = getattr(value, "value", None)
            if numeric is not None:
                return float(numeric)
        except Exception:
            pass
        match = re.search(r"(\d+(?:\.\d+)?)", str(value))
        if not match:
            return None
        try:
            return float(match.group(1))
        except Exception:
            return None

    def _on_colormap_changed(self, _text: str) -> None:
        self._render_current_frame()

    def _on_grid_toggled(self, checked: bool) -> None:
        # Keep the plain rectilinear grid off on both canvases (it is replaced by
        # the solar-coordinate graticule) and (re)draw the graticule itself.
        for canvas in self._all_plot_canvases():
            if hasattr(canvas, "set_grid_visible"):
                canvas.set_grid_visible(False)
        # The frame combo also selects the frame for the live hover readout, so it
        # stays enabled even when the graticule itself is hidden.
        self._refresh_graticule_overlay()

    def _on_colorbar_toggled(self, checked: bool) -> None:
        for canvas in self._all_plot_canvases():
            canvas.set_colorbar_visible(bool(checked))

    def _on_crop_toggled(self, checked: bool) -> None:
        if not checked:
            self.pyqt_canvas.disable_roi_selector()
            return
        if self._current_map_data is None:
            self._set_crop_mode_checked(False)
            return
        # Crop-ROI dragging and click-measurement modes both consume canvas
        # mouse input — turning one on turns the other off.
        if hasattr(self, "_measure") and self._measure.mode is not None:
            for btn in (self.ruler_tool_btn, self.profile_tool_btn, self.height_time_btn):
                if btn.isChecked():
                    btn.blockSignals(True)
                    btn.setChecked(False)
                    btn.blockSignals(False)
            self._measure.set_mode(None)
        if self._active_canvas() is not self.pyqt_canvas:
            self.renderer_combo.setCurrentText("PyQtGraph")
        self.pyqt_canvas.enable_roi_selector()

    def _set_crop_mode_checked(self, checked: bool) -> None:
        was_blocked = self.crop_check.blockSignals(True)
        self.crop_check.setChecked(bool(checked))
        self.crop_check.blockSignals(was_blocked)
        if not checked:
            self.pyqt_canvas.disable_roi_selector()

    def _on_crop_roi_selected(self, bounds: tuple[int, int, int, int] | None) -> None:
        if bounds is None or self._current_map_data is None:
            return
        self._set_crop_fields_from_pixel_bounds(bounds)
        x0, x1, y0, y1 = bounds
        self.statusBar().showMessage(tr("Crop rectangle: x=[{x0},{x1}], y=[{y0},{y1}] px").format(x0=x0, x1=x1, y0=y0, y1=y1), 4000)

    def _set_crop_fields_from_pixel_bounds(self, bounds: tuple[int, int, int, int]) -> None:
        x0, x1, y0, y1 = self._axis_bounds_from_pixel_bounds(bounds)
        spins = (self.crop_x0_spin, self.crop_x1_spin, self.crop_y0_spin, self.crop_y1_spin)
        old_blocks = [spin.blockSignals(True) for spin in spins]
        try:
            self.crop_x0_spin.setValue(float(x0))
            self.crop_x1_spin.setValue(float(x1))
            self.crop_y0_spin.setValue(float(y0))
            self.crop_y1_spin.setValue(float(y1))
        finally:
            for spin, blocked in zip(spins, old_blocks):
                spin.blockSignals(blocked)

    def _axis_bounds_from_pixel_bounds(self, bounds: tuple[int, int, int, int]) -> tuple[float, float, float, float]:
        x_low, x_high, y_low, y_high = [float(v) for v in bounds]
        tx = self._current_axis_transform
        x_ref_pix = float(tx.get("x_ref_pix", 0.0))
        y_ref_pix = float(tx.get("y_ref_pix", 0.0))
        x_scale = float(tx.get("x_scale_arcsec_per_pix", 1.0)) or 1.0
        y_scale = float(tx.get("y_scale_arcsec_per_pix", 1.0)) or 1.0
        x_ref_arcsec = float(tx.get("x_ref_arcsec", 0.0))
        y_ref_arcsec = float(tx.get("y_ref_arcsec", 0.0))
        x0 = x_ref_arcsec + (x_low - x_ref_pix) * x_scale
        x1 = x_ref_arcsec + (x_high - x_ref_pix) * x_scale
        y0 = y_ref_arcsec + (y_low - y_ref_pix) * y_scale
        y1 = y_ref_arcsec + (y_high - y_ref_pix) * y_scale
        x_min, x_max = sorted((float(x0), float(x1)))
        y_min, y_max = sorted((float(y0), float(y1)))
        return x_min, x_max, y_min, y_max

    def _sync_crop_fields_to_view(self) -> None:
        rect = self._active_canvas().map_view_rect()
        x0, y0, w, h = rect
        self.crop_x0_spin.setValue(float(x0))
        self.crop_x1_spin.setValue(float(x0 + w))
        self.crop_y0_spin.setValue(float(y0))
        self.crop_y1_spin.setValue(float(y0 + h))

    def _crop_bounds_from_axis_fields(self, shape: tuple[int, ...]) -> CropBounds:
        x0_arc = float(self.crop_x0_spin.value())
        x1_arc = float(self.crop_x1_spin.value())
        y0_arc = float(self.crop_y0_spin.value())
        y1_arc = float(self.crop_y1_spin.value())
        x0 = self._axis_x_to_pixel(x0_arc)
        x1 = self._axis_x_to_pixel(x1_arc)
        y0 = self._axis_y_to_pixel(y0_arc)
        y1 = self._axis_y_to_pixel(y1_arc)
        nx = int(shape[1])
        ny = int(shape[0])
        x_low, x_high = sorted((int(np.floor(x0)), int(np.ceil(x1))))
        y_low, y_high = sorted((int(np.floor(y0)), int(np.ceil(y1))))
        x_low = max(0, min(nx, x_low))
        x_high = max(0, min(nx, x_high))
        y_low = max(0, min(ny, y_low))
        y_high = max(0, min(ny, y_high))
        if x_high <= x_low or y_high <= y_low:
            raise ValueError("Crop region does not overlap the current image.")
        return (x_low, x_high, y_low, y_high)

    def _axis_x_to_pixel(self, x_arcsec: float) -> float:
        tx = self._current_axis_transform
        scale = float(tx.get("x_scale_arcsec_per_pix", 1.0)) or 1.0
        return (float(x_arcsec) - float(tx.get("x_ref_arcsec", 0.0))) / scale + float(tx.get("x_ref_pix", 0.0))

    def _axis_y_to_pixel(self, y_arcsec: float) -> float:
        tx = self._current_axis_transform
        scale = float(tx.get("y_scale_arcsec_per_pix", 1.0)) or 1.0
        return (float(y_arcsec) - float(tx.get("y_ref_arcsec", 0.0))) / scale + float(tx.get("y_ref_pix", 0.0))

    def apply_axis_crop(self):
        if not self._map_frames or self._current_map_data is None:
            QMessageBox.information(
                self,
                tr("Apply Crop"),
                tr("Load or upload solar frames first, then enter the X/Y arcsec bounds to crop."),
            )
            return
        try:
            bounds = self._crop_bounds_from_axis_fields(self._current_map_data.shape)
            self._map_frames = crop_maps(self._map_frames, bounds)
            # Overlay layers are on the uncropped grid; crop them alongside the
            # frames so the two stay registered.
            if self._composite_stack is not None:
                self._composite_stack = self._composite_stack.cropped(bounds)
            self._regions = []
            self.region_table.setRowCount(0)
            self._current_frame_index = 0
            self.frame_slider.blockSignals(True)
            self.frame_slider.setRange(0, max(0, len(self._map_frames) - 1))
            self.frame_slider.setValue(0)
            self.frame_slider.blockSignals(False)
            # Cropping changes the image extent, so force every canvas to snap
            # its view + axes to the new (smaller) region instead of keeping the
            # previous full-disk range.
            self._reset_canvas_views()
            self._render_current_frame()
            self._set_crop_mode_checked(False)
            # Remember the applied crop so a saved session can reproduce it.
            absolute = tuple(int(v) for v in bounds)
            previous = self._applied_crop_pixels if self._crop_applied else None
            if previous is not None:
                # A second crop is in pixels of the already cropped frames.
                absolute = (previous[0] + absolute[0], previous[0] + absolute[1],
                            previous[2] + absolute[2], previous[2] + absolute[3])
            self._applied_crop_pixels = absolute
            self._crop_applied = True
            self._applied_crop_arcsec = [
                float(self.crop_x0_spin.value()),
                float(self.crop_x1_spin.value()),
                float(self.crop_y0_spin.value()),
                float(self.crop_y1_spin.value()),
            ]
            self.analysis_text.setPlainText(
                tr("Applied crop x=[{x0},{x1}], y=[{y0},{y1}].").format(
                    x0=bounds[0], x1=bounds[1], y0=bounds[2], y1=bounds[3])
                + "\n" + self._frame_resolution_status(self._map_frames)
            )
            self._notify_project_modified()
        except Exception as exc:
            QMessageBox.critical(self, tr("Apply Crop"), str(exc))

    # ------------------------------------------------------------------
    # Processing level
    # ------------------------------------------------------------------

    def _reset_level_state(self, frames: list[Any], metadata: dict[str, Any]) -> None:
        """Record the level a freshly loaded sequence arrived at.

        The archive metadata is trusted first because it says what was actually
        requested; the FITS header is the fallback for locally uploaded files,
        which carry no query context at all.
        """
        level = str(metadata.get("level") or "").strip()
        if not level and frames:
            level = detect_frame_level(frames[0]) or ""
        self._base_level = level or None
        self._current_level = self._base_level
        self._level_warnings = []

    def _reset_derotation_state(self) -> None:
        self._derotation_applied = False
        self._derotation_meta = {}

    def _refresh_level_controls(self) -> None:
        """Repopulate the level card for the loaded instrument.

        Instruments with a single published level get no card at all — an empty
        combo would only invite the question of what the other options are.
        """
        if not hasattr(self, "level_combo"):
            return
        frames = self._leveled_frames or self._map_frames
        options: tuple[LevelOption, ...] = levels_for_frame(frames[0]) if frames else ()
        if self._loaded_is_quicklook():
            # Calibration levels describe FITS data; JP2 quicklooks have none.
            options = ()

        self.level_combo.blockSignals(True)
        self.level_combo.clear()
        for option in options:
            self.level_combo.addItem(tr(option.label), option.key)
            index = self.level_combo.count() - 1
            self.level_combo.setItemData(index, tr(option.description), Qt.ToolTipRole)
        if self._current_level:
            match = self.level_combo.findData(self._current_level)
            if match >= 0:
                self.level_combo.setCurrentIndex(match)
        self.level_combo.blockSignals(False)

        self.calibration_group.setVisible(bool(options))
        self.level_status_label.setText(self._level_status_text())

    def _level_status_text(self) -> str:
        """One line saying which level is on screen and where it came from."""
        if not self._map_frames:
            return tr("Level: no data loaded")
        if not self._current_level:
            return tr("Level: not recorded by the archive or the file header")

        frames = self._leveled_frames or self._map_frames
        option = find_level_option(frames[0], self._current_level)
        if option is None:
            return tr("Level: {level}").format(level=self._current_level)
        origin = tr("computed locally") if option.is_local else tr("as downloaded")
        text = tr("Current: {level} — {origin}").format(level=tr(option.label), origin=origin)
        if option.is_local and self._level_warnings:
            text += "\n⚠ " + backend_text(self._level_warnings[0])
        return text

    def apply_calibration_level(self) -> None:
        """Re-derive the sequence at the level chosen in the combo."""
        if self._refuse_for_quicklook(tr("Processing Level")):
            return
        if self.is_operation_running():
            QMessageBox.information(
                self, tr("Processing Level"), tr("Another operation is still running.")
            )
            return
        if not self._original_frames:
            QMessageBox.information(
                self, tr("Processing Level"), tr("Load or upload solar frames first.")
            )
            return

        target = self.level_combo.currentData()
        if not target:
            return
        option = find_level_option(self._original_frames[0], target)
        if option is None:
            return

        if target == self._current_level:
            self.statusBar().showMessage(tr("Already showing {label}.").format(label=tr(option.label)), 4000)
            return

        # An archive level we cannot derive locally means going back to the
        # archive. That includes the case where the baseline is unknown (a
        # locally uploaded file whose header does not record a level): guessing
        # would either fabricate data or fail with a traceback, so ask instead.
        if requires_download(option, self._base_level) or (
            not option.is_local and not self._base_level
        ):
            self._prompt_level_redownload(option)
            return

        if target == self._base_level:
            # The pristine frames are still in memory — no work to redo.
            self._restore_base_level(option)
            return

        if not _has_world_coordinates(self._original_frames[0]):
            QMessageBox.warning(
                self,
                tr("Processing Level"),
                tr("The loaded frames are derived arrays without full world "
                   "coordinates, so they cannot be re-processed. Reload the series "
                   "and change the level before cropping."),
            )
            return

        self._start_worker(
            CalibrationLevelWorker(
                self._original_frames, str(target), base_level=self._base_level
            )
        )

    def _prompt_level_redownload(self, option: LevelOption) -> None:
        """Offer to re-query the archive for a level that must be downloaded."""
        answer = QMessageBox.question(
            self,
            tr("Processing Level"),
            tr("{label} is a separate archive product, so it cannot be computed from the frames already "
               "loaded.\n\nSearch the archive again at this level and download it?").format(label=tr(option.label)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            # Put the combo back on what is actually on screen.
            self._refresh_level_controls()
            return
        self._requested_level = option.key
        self.search_archives()

    def _restore_base_level(self, option: LevelOption) -> None:
        """Go back to the as-downloaded frames, which were never discarded."""
        discarded = self._derotation_applied or self._crop_applied
        self._leveled_frames = list(self._original_frames)
        self._map_frames = list(self._leveled_frames)
        self._current_level = self._base_level
        self._level_warnings = []
        self._after_frames_replaced(
            tr("Restored {label}.").format(label=tr(option.label)), discarded=discarded
        )

    def _on_level_finished(self, result: LevelResult) -> None:
        """Adopt the newly levelled frames as the working sequence."""
        discarded = self._derotation_applied or self._crop_applied
        self._leveled_frames = list(result.frames)
        self._map_frames = list(self._leveled_frames)
        self._current_level = result.level
        self._level_warnings = list(result.warnings)

        option = find_level_option(self._map_frames[0], result.level)
        label = tr(option.label) if option else tr("Level {level}").format(level=result.level)
        message = tr("Applied {label} to {count} frame(s).").format(label=label, count=len(self._map_frames))
        if result.warnings:
            message += "\n" + joined("\n", map(backend_text, result.warnings))
        self._after_frames_replaced(message, discarded=discarded)

    # ------------------------------------------------------------------
    # Derotation
    # ------------------------------------------------------------------

    def _refresh_derotation_controls(self) -> None:
        """Enable the derotation card only when the loaded data can support it."""
        if not hasattr(self, "derotate_check"):
            return
        frames = self._leveled_frames or self._map_frames
        usable = len(frames) >= 2 and bool(frames) and _has_world_coordinates(frames[0])

        self.derotate_ref_spin.setRange(1, max(1, len(frames)))
        for widget in (
            self.derotate_check,
            self.derotate_mode_combo,
            self.derotate_ref_combo,
            self.derotate_pad_spin,
        ):
            widget.setEnabled(usable)
        self.apply_derotation_btn.setEnabled(usable and self.derotate_check.isChecked())
        self.reset_derotation_btn.setEnabled(self._derotation_applied)
        self.derotate_ref_spin.setEnabled(
            usable and self.derotate_ref_combo.currentData() == "index"
        )
        self.derotate_pad_spin.setEnabled(
            usable and self.derotate_mode_combo.currentData() == MODE_REPROJECT
        )

        if frames and len(frames) >= 2 and not _has_world_coordinates(frames[0]):
            self.derotation_status_label.setText(
                tr("Derotation needs frames with full world coordinates. Reload the "
                   "series and derotate before cropping.")
            )
        elif not self._derotation_applied:
            self.derotation_status_label.setText(tr("Derotation: off"))

    def _on_derotate_toggled(self, checked: bool) -> None:
        # The region comes from the crop rectangle, so offer it straight away.
        if checked and not self.crop_check.isChecked() and self._map_frames:
            self._set_crop_mode_checked(True)
            self._on_crop_toggled(True)
        self._refresh_derotation_controls()

    def _derotation_reference_index(self) -> int:
        choice = self.derotate_ref_combo.currentData()
        if choice == "current":
            return int(self._current_frame_index)
        if choice == "index":
            return max(0, int(self.derotate_ref_spin.value()) - 1)
        return 0

    def apply_derotation(self) -> None:
        """Cut the selected region out of every frame, following solar rotation."""
        if self.is_operation_running():
            QMessageBox.information(
                self, tr("Solar Derotation"), tr("Another operation is still running.")
            )
            return
        frames = self._leveled_frames or self._map_frames
        if len(frames) < 2:
            QMessageBox.information(
                self, tr("Solar Derotation"), tr("Load at least two frames to derotate.")
            )
            return
        if not _has_world_coordinates(frames[0]):
            QMessageBox.warning(
                self,
                tr("Solar Derotation"),
                tr("These frames are derived arrays without full world coordinates, "
                   "so solar rotation cannot be computed for them. Reload the series "
                   "and derotate before cropping."),
            )
            return

        bounds = (
            float(self.crop_x0_spin.value()),
            float(self.crop_x1_spin.value()),
            float(self.crop_y0_spin.value()),
            float(self.crop_y1_spin.value()),
        )
        if bounds[0] == bounds[1] or bounds[2] == bounds[3]:
            QMessageBox.information(
                self,
                tr("Solar Derotation"),
                tr("Draw a rectangle on the image (or type X/Y arcsec bounds) to "
                   "choose the area to derotate."),
            )
            return

        spec = DerotationSpec(
            bounds_arcsec=bounds,
            mode=str(self.derotate_mode_combo.currentData() or MODE_TRACK),
            reference_index=self._derotation_reference_index(),
            pad_arcsec=float(self.derotate_pad_spin.value()),
        )
        self._start_worker(DerotationWorker(list(frames), spec))

    def _on_derotation_finished(self, result: DerotationResult) -> None:
        """Adopt the derotated cut-out as the working sequence."""
        self._map_frames = list(result.frames)
        self._derotation_applied = True
        self._derotation_meta = {
            "mode": result.mode,
            "reference_index": int(result.reference_index),
            "reference_time": result.reference_time,
            "bounds_arcsec": [
                float(self.crop_x0_spin.value()),
                float(self.crop_x1_spin.value()),
                float(self.crop_y0_spin.value()),
                float(self.crop_y1_spin.value()),
            ],
            "pad_arcsec": float(self.derotate_pad_spin.value()),
            "kept_indexes": list(result.kept_indexes),
        }
        # The cut-out is a new grid: composites and region hits belong to the
        # full frames they were measured on.
        self._composite_stack = None
        self._composite_token = ""
        self._crop_applied = False
        self._applied_crop_arcsec = None
        self._applied_crop_pixels = None

        mode_label = tr(DEROTATION_MODE_LABELS.get(result.mode, result.mode))
        message = (
            tr("Derotated {count} frame(s) — {mode}, reference {reference}.").format(
                count=len(result.frames), mode=mode_label, reference=result.reference_time or tr("frame 1"))
        )
        if result.warnings:
            message += "\n" + joined("\n", map(backend_text, result.warnings))
        self._after_frames_replaced(message, discarded=False)
        self.derotation_status_label.setText(
            tr("Derotation: on — {mode_label}, {count} frame(s)").format(mode_label=mode_label, count=len(result.frames))
        )
        self._set_crop_mode_checked(False)

    def reset_derotation(self) -> None:
        """Discard the cut-out and go back to the full frames."""
        if self.is_operation_running():
            QMessageBox.information(
                self, tr("Solar Derotation"), tr("Another operation is still running.")
            )
            return
        if not self._leveled_frames:
            return
        self._map_frames = list(self._leveled_frames)
        self._reset_derotation_state()
        self._composite_stack = None
        self._composite_token = ""
        self._crop_applied = False
        self._applied_crop_arcsec = None
        self._applied_crop_pixels = None
        self._after_frames_replaced(tr("Restored the full frames."), discarded=False)
        self.derotation_status_label.setText(tr("Derotation: off"))

    def _after_frames_replaced(self, message: str, *, discarded: bool) -> None:
        """Shared clean-up for any operation that swaps out ``_map_frames``.

        Region hits, the frame index and the canvas view all belong to the
        previous sequence, so they are reset together rather than left to go
        stale one at a time.
        """
        if discarded:
            self._reset_derotation_state()
            self._crop_applied = False
            self._applied_crop_arcsec = None
            self._applied_crop_pixels = None
            self._composite_stack = None
            self._composite_token = ""
            message += "\n" + tr("The previous crop/derotation was cleared — re-apply it if you need it.")

        self._regions = []
        self._metadata_regions = []
        self.region_table.setRowCount(0)
        self._current_frame_index = 0
        self.frame_slider.blockSignals(True)
        self.frame_slider.setRange(0, max(0, len(self._map_frames) - 1))
        self.frame_slider.setValue(0)
        self.frame_slider.setEnabled(len(self._map_frames) > 1)
        self.frame_slider.blockSignals(False)
        self._reset_canvas_views()
        self._render_current_frame()
        self._set_loaded_state(bool(self._map_frames))
        self._refresh_level_controls()
        self._refresh_derotation_controls()
        self._update_load_summary()
        self.analysis_text.setPlainText(
            message + "\n" + self._frame_resolution_status(self._map_frames)
        )
        self.statusBar().showMessage(message.splitlines()[0], 6000)

    def _reset_canvas_views(self) -> None:
        for canvas in self._all_plot_canvases():
            reset = getattr(canvas, "reset_map_view", None)
            if callable(reset):
                try:
                    reset()
                except Exception:
                    pass

    def reset_loaded_frames(self):
        if not self._original_frames:
            return
        self._map_frames = list(self._original_frames)
        # "Restored" means restored to what was downloaded, so the processing
        # level and derotation go back to their as-downloaded state too —
        # otherwise the level card would keep claiming a level these frames are
        # no longer at.
        self._leveled_frames = list(self._original_frames)
        self._current_level = self._base_level
        self._level_warnings = []
        self._reset_derotation_state()
        # Composites were cropped in step with the frames, so they cannot be
        # un-cropped; drop them and let the user rebuild on the restored series.
        self._composite_stack = None
        self._composite_token = ""
        self._composite_labels = []
        self._crop_applied = False
        self._applied_crop_arcsec = None
        self._applied_crop_pixels = None
        self._regions = []
        self.region_table.setRowCount(0)
        self._current_frame_index = 0
        self.frame_slider.blockSignals(True)
        self.frame_slider.setRange(0, max(0, len(self._map_frames) - 1))
        self.frame_slider.setValue(0)
        self.frame_slider.blockSignals(False)
        self._set_crop_mode_checked(False)
        self._reset_canvas_views()
        self._render_current_frame()
        self.analysis_text.setPlainText(self._loaded_frame_status_text("Restored", self._map_frames))
        self._update_load_summary()
        self._apply_instrument_visibility()
        self._refresh_level_controls()
        self.derotation_status_label.setText(tr("Derotation: off"))
        self._refresh_derotation_controls()

    def reset_all(self):
        """Return the tool to a clean slate: clear data + UI defaults + cache."""
        if self._busy or self.is_operation_running():
            QMessageBox.information(
                self, tr("Reset All"), tr("Wait for the current operation to finish before resetting.")
            )
            return
        reply = QMessageBox.question(
            self,
            tr("Reset All"),
            tr("Reset Solar Image Analysis to defaults and delete the download cache?\n\nCache folder:\n"
               "{cache_dir}\n\nLoaded frames, search results and active regions will be cleared. Your saved "
               "JSOC e-mail is kept.").format(cache_dir=self.cache_dir),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        # 1) Clear loaded / analysis state.
        self._clear_loaded_data()

        # 2) Reset query + display controls to their construction defaults.
        self._reset_controls_to_defaults()

        # 3) Clear the plot + analysis panels.
        self._clear_plot_panels()

        # 4) Delete the download cache.
        removed = self._clear_cache_folder()
        self.statusBar().showMessage(tr("Reset complete. Cache cleared ({removed}).").format(removed=removed), 6000)

    def _clear_loaded_data(self) -> None:
        """Forget every loaded frame and the analysis derived from it."""
        self._search_result = None
        self._loaded_paths = []
        self._original_frames = []
        self._leveled_frames = []
        self._map_frames = []
        self._stored_frames = []
        self._base_level = None
        self._current_level = None
        self._level_warnings = []
        self._requested_level = None
        self._reset_derotation_state()
        self._loaded_config_key = None
        self._exposure_varies = False
        self._map_metadata = {}
        self._regions = []
        self._metadata_regions = []
        self._current_frame_index = 0
        self._current_map_data = None
        self._current_axis_transform = self._default_axis_transform()
        self._save_target_dir = None
        self._overlay_magnetogram = None
        self._vector_frames = []
        self._vector_geometry_cache = {}
        self.results_table.setRowCount(0)
        self.region_table.setRowCount(0)
        self.archive_results_status_label.setText(tr("Run Fetch to list matching archive files."))
        self.metadata_status_label.setText(tr("Metadata: not loaded"))
        self.download_load_btn.setEnabled(False)
        self._set_results_selection_controls_enabled(False)

    def _reset_controls_to_defaults(self) -> None:
        self._set_north_up_silently(True)
        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        self.wavelength_combo.setCurrentText("AIA 193 A")
        self.start_dt_edit.setDateTime(QDateTime(now - timedelta(hours=2)))
        self.end_dt_edit.setDateTime(QDateTime(now))
        self.sample_seconds_spin.setValue(120)
        self.max_records_spin.setValue(120)
        self.high_resolution_check.setChecked(False)
        idx = self.source_combo.findData("auto")
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)
        idx = self.frame_size_combo.findData(SIZE_FULL)
        if idx >= 0:
            self.frame_size_combo.setCurrentIndex(idx)
        self._set_product(PRODUCT_FITS_FULL, frame_size=SIZE_SYNOPTIC, jp2_max_px=DEFAULT_JP2_MAX_PX)
        self._save_product_settings()
        self.cutout_x_spin.setValue(0.0)
        self.cutout_y_spin.setValue(0.0)
        self.cutout_w_spin.setValue(500.0)
        self.cutout_h_spin.setValue(500.0)
        self.clip_low_slider.setValue(1.0)
        self.clip_high_slider.setValue(99.9)
        self.colormap_combo.setCurrentText("sdoaia193")
        select_value(self.scale_combo, "linear")
        self.renderer_combo.setCurrentText("PyQtGraph")
        self.solar_limb_check.setChecked(False)
        self.grid_check.setChecked(True)
        self.colorbar_check.setChecked(True)
        self.region_overlay_check.setChecked(True)
        self.movie_labels_check.setChecked(True)
        self.crop_x0_spin.setValue(-1100.0)
        self.crop_x1_spin.setValue(1100.0)
        self.crop_y0_spin.setValue(-1100.0)
        self.crop_y1_spin.setValue(1100.0)
        self._set_crop_mode_checked(False)
        self.derotate_check.setChecked(False)
        self.derotate_mode_combo.setCurrentIndex(
            max(0, self.derotate_mode_combo.findData(MODE_TRACK))
        )
        self.derotate_ref_combo.setCurrentIndex(
            max(0, self.derotate_ref_combo.findData("first"))
        )
        self.derotate_ref_spin.setValue(1)
        self.derotate_pad_spin.setValue(60.0)
        self.derotation_status_label.setText(tr("Derotation: off"))
        self.level_status_label.setText(tr("Level: no data loaded"))
        self.vector_show_check.setChecked(False)
        self.vector_arrows_check.setChecked(True)
        self.vector_stream_check.setChecked(False)
        self.vector_mag_check.setChecked(False)
        self.vector_spacing_spin.setValue(64)
        self.vector_threshold_spin.setValue(200)
        self.vector_status_label.setText(tr("No vector field data loaded."))

    def _clear_plot_panels(self) -> None:
        self._set_loaded_state(False)
        for canvas in self._all_plot_canvases():
            try:
                canvas.clear_plot()
                canvas.set_map_title(tr("No image data loaded."))
            except Exception:
                pass
        self.plot_title_label.setText(tr("No image data loaded."))
        self.analysis_text.clear()
        self._update_load_summary()
        self._apply_instrument_visibility()
        self._update_size_estimate()

    def _clear_cache_folder(self) -> str:
        cache_path = Path(self.cache_dir)
        skipped = 0
        try:
            for child in cache_path.iterdir():
                try:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
                except Exception:
                    skipped += 1
        except FileNotFoundError:
            pass
        except Exception:
            pass
        try:
            cache_path.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        return tr("some items in use were skipped") if skipped else f"{cache_path}"

    def detect_active_regions(self):
        if self._refuse_for_quicklook(tr("Active Regions")):
            return
        if self._current_map_data is None:
            QMessageBox.information(self, tr("Active Regions"), tr("Load or render a solar disk frame first."))
            return
        try:
            regions = detect_active_regions(
                self._current_map_data,
                threshold_percentile=float(self.threshold_spin.value()),
                min_area_px=int(self.min_area_spin.value()),
                max_regions=25,
                axis_transform=self._current_axis_transform,
            )
            if self._metadata_regions:
                regions = label_regions_with_metadata(regions, self._metadata_regions)
            self._regions = list(regions)
            self._populate_region_table()
            self._refresh_region_overlays()
            self.analysis_text.setPlainText(tr("Detected {count} active-region candidate(s) in the current frame.").format(count=len(self._regions)))
            self.export_regions_btn.setEnabled(bool(self._regions))
            self._sync_menu_action_state(loaded=bool(self._map_frames))
        except Exception as exc:
            QMessageBox.critical(self, tr("Active Regions"), str(exc))

    def fetch_active_region_labels(self):
        try:
            spec = self._build_query_spec()
        except Exception as exc:
            QMessageBox.warning(self, tr("NOAA/HEK Labels"), str(exc))
            return
        self._set_busy(True, tr("Fetching active-region metadata..."))
        self._start_worker(SolarMetadataWorker(spec.start_dt, spec.end_dt))

    def _populate_region_table(self):
        self.region_table.setRowCount(len(self._regions))
        for row, region in enumerate(self._regions):
            values = [
                str(region.region_id),
                region.label,
                region.noaa_number,
                f"({region.centroid_x_arcsec:.1f}, {region.centroid_y_arcsec:.1f})",
                str(region.area_px),
                f"{region.peak:.6g}",
                region.metadata_source,
            ]
            for col, value in enumerate(values):
                self.region_table.setItem(row, col, QTableWidgetItem(value))

    def _refresh_region_overlays(self) -> None:
        self._active_canvas().set_region_overlays(self._regions, visible=self.region_overlay_check.isChecked())

    def _refresh_limb_overlay(self) -> None:
        if not self.solar_limb_check.isChecked() or not self._map_frames:
            self._active_canvas().set_aia_limb_overlay(None, None, visible=False)
            return
        frame = self._map_frames[self._current_frame_index]
        radius = self._solar_radius_arcsec(frame)
        theta = np.linspace(0.0, 2.0 * np.pi, 720)
        self._active_canvas().set_aia_limb_overlay(radius * np.cos(theta), radius * np.sin(theta), visible=True)

    def _grid_frame_key(self) -> str:
        return solar_frame_key_from_display(self.grid_frame_combo.currentText())

    def _refresh_graticule_overlay(self) -> None:
        """Draw the solar-coordinate graticule for the current frame and frame key.

        Degrades silently (hides the graticule) for frames without a usable solar
        coordinate system, mirroring how the limb overlay handles non-solar data.
        """
        canvas = self._active_canvas()
        if not hasattr(canvas, "set_solar_graticule"):
            return
        if not self.grid_check.isChecked() or not self._map_frames:
            canvas.set_solar_graticule(None, None, visible=False)
            return
        frame = self._map_frames[self._current_frame_index]
        frame_key = self._grid_frame_key()
        # Cache per (frame, frame key) so stepping/playing a sequence with the grid
        # on does not recompute the ~dozens of coordinate transforms each render.
        cache = getattr(self, "_graticule_cache", None)
        if cache is None:
            cache = self._graticule_cache = {}
        cache_key = (id(frame), frame_key)
        if cache_key in cache:
            polylines, labels = cache[cache_key]
        else:
            try:
                polylines, labels = graticule_arcsec(frame, frame_key=frame_key)
            except Exception:
                polylines, labels = [], []
            if len(cache) > 128:
                cache.clear()
            cache[cache_key] = (polylines, labels)
        canvas.set_solar_graticule(polylines, labels, visible=bool(polylines))

    def _solar_radius_arcsec(self, frame: Any) -> float:
        for attr in ("rsun_obs", "rsun_arcseconds"):
            value = getattr(frame, attr, None)
            radius = self._as_float(value, unit_hint="arcsec")
            if radius is not None and np.isfinite(radius) and radius > 0:
                return float(radius)
        meta = getattr(frame, "meta", {}) or {}
        for key in ("rsun_obs", "RSUN_OBS"):
            if key in meta:
                radius = self._as_float(meta.get(key), unit_hint="arcsec")
                if radius is not None and np.isfinite(radius) and radius > 0:
                    return float(radius)
        # No RSUN_OBS (STEREO/SECCHI, GONG, a crop of either): derive it from
        # the observer distance as SunPy does, rather than assume Earth's view.
        from src.backend.solar.surface_measure import solar_radius_arcsec_from_meta

        derived = solar_radius_arcsec_from_meta(meta)
        if derived is not None and np.isfinite(derived) and derived > 0:
            return float(derived)
        return 960.0

    def load_magnetogram_overlay(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("Load HMI Magnetogram (overlay)"),
            "",
            "FITS files (*.fit *.fits *.fit.gz *.fits.gz)",
        )
        if not paths:
            return
        try:
            frame_set = load_aia_maps_streaming([paths[0]])
            self._overlay_magnetogram = frame_set.maps[0]
        except Exception as exc:
            QMessageBox.critical(self, tr("Magnetogram Overlay"), str(exc))
            return
        self.statusBar().showMessage(
            tr("Magnetogram overlay loaded: {name}. Click Composite to apply.").format(name=Path(paths[0]).name), 6000
        )
        if self._map_frames:
            self.show_composite_plot()

    def load_vector_field_files(self):
        """Load hmi.B_720s vector segments (field/inclination/azimuth[/disambig])
        from disk and assemble them into overlay time steps."""
        if self.is_operation_running():
            QMessageBox.information(self, tr("Vector Field"), tr("Another operation is still running."))
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("Load HMI Vector FITS (hmi.B_720s segments)"),
            "",
            "FITS files (*.fit *.fits *.fit.gz *.fits.gz)",
        )
        if not paths:
            return
        self._set_busy(True, tr("Loading HMI vector field segments..."))
        self._start_worker(VectorFieldLoadWorker(list(paths)))

    def download_vector_field(self):
        """Download the measured full-disk vector field (hmi.B_720s) for the
        query time window via the JSOC fast path."""
        if self.is_operation_running():
            QMessageBox.information(self, tr("Vector Field"), tr("Another operation is still running."))
            return
        email, _prefer = self._jsoc_params()
        if not email:
            QMessageBox.information(
                self,
                tr("Vector Field"),
                tr("The hmi.B_720s vector field is served by JSOC, which needs a registered "
                   "notify e-mail.\nEnter it in the JSOC Notify E-mail field first.\n\n"
                   "Register once (free) at https://jsoc.stanford.edu/ajax/register_email.html"),
            )
            return
        start_dt = self.start_dt_edit.dateTime().toPython().replace(tzinfo=None)
        end_dt = self.end_dt_edit.dateTime().toPython().replace(tzinfo=None)
        if end_dt <= start_dt:
            QMessageBox.warning(self, tr("Vector Field"), tr("End time must be after start time."))
            return
        sample = int(self.sample_seconds_spin.value() or 0)
        # The vector pipeline runs at a fixed 720 s cadence; honour a coarser
        # requested sampling but never ask for more than the series provides.
        cadence = max(720, sample if sample > 0 else 720)
        steps = max(1, int((end_dt - start_dt).total_seconds() // cadence) + 1)
        if steps > 6:
            approx_mb = steps * 4 * 13
            reply = QMessageBox.question(
                self,
                tr("Vector Field"),
                tr("This window covers about {steps} vector time steps (4 segments each, ≈ {approx_mb} MB "
                   "total).\n\nDownload anyway?").format(steps=steps, approx_mb=approx_mb),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        self._set_busy(True, tr("Downloading hmi.B_720s vector field via JSOC..."))
        self._start_worker(
            VectorFieldDownloadWorker(
                start_dt=start_dt,
                end_dt=end_dt,
                cadence_seconds=cadence,
                email=email,
                cache_dir=self.cache_dir,
            )
        )

    @Slot(object)
    def _on_vector_frames_loaded(self, frames_obj: object):
        frames = list(frames_obj or [])
        if not frames:
            self._on_worker_failed(tr("The vector field worker returned no usable time steps."))
            return
        self._vector_frames = frames
        self._vector_geometry_cache = {}
        times = sorted(frame.time for frame in frames if frame.time is not None)
        label = tr("{count} vector time step(s) loaded").format(count=len(frames))
        if times:
            label += f" · {times[0]:%Y-%m-%d %H:%M} → {times[-1]:%H:%M} UTC"
        self.vector_status_label.setText(label)
        # The overlay needs an HMI base image in the plot area; when none is
        # loaded, plot the vector field's own Bz magnetogram so the download
        # is visible immediately.
        plotted_base = self._ensure_vector_base_frames(frames)
        if not self.vector_show_check.isChecked():
            self.vector_show_check.setChecked(True)  # toggled() refreshes the overlay
        else:
            self._refresh_vector_overlay()
        extra = (
            "\n" + tr("Plotted the vertical-field (Bz) magnetogram derived from the vector data as the base image.")
            if plotted_base
            else ""
        )
        self.analysis_text.setPlainText(
            tr("Loaded the HMI vector magnetic field (hmi.B_720s Milne-Eddington inversion).\n"
               "{label}.{extra}\nArrows show the transverse component (red = vertical field toward the "
               "observer, blue = away); the nearest time step is matched to each displayed HMI frame "
               "automatically.").format(label=label, extra=extra)
        )
        self.statusBar().showMessage(label, 6000)

    @Slot(object)
    def _on_vector_no_records(self, latest_obj: object):
        """The requested window has no hmi.B_720s records — offer the newest.

        The definitive vector series lags real time by days to weeks, so a
        'recent' window is routinely empty. When JSOC told us the newest
        record that does exist, offer to move the query window there and
        re-download instead of leaving a dead-end error.
        """
        latest_text = str(latest_obj or "").strip()
        latest_dt = parse_trec_time(latest_text) if latest_text else None
        base = tr(
            "JSOC has no hmi.B_720s vector magnetic field records in the requested "
            "time window.\nThe definitive vector pipeline lags real time by days to "
            "weeks, so very recent windows are usually empty."
        )
        self.statusBar().showMessage(tr("No hmi.B_720s vector records in the requested window."), 8000)
        self.analysis_text.setPlainText(base)
        if latest_dt is None:
            QMessageBox.information(
                self, tr("Vector Field"), base + "\n\n" + tr("Choose an earlier time window and try again.")
            )
            return
        reply = QMessageBox.question(
            self,
            tr("Vector Field"),
            base
            + "\n\n"
            + tr("Newest available record: {record}\n"
                 "Move the query time window there and download the newest vector data?").format(record=latest_text),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return
        span_seconds = (
            self.end_dt_edit.dateTime().toPython() - self.start_dt_edit.dateTime().toPython()
        ).total_seconds()
        span_seconds = min(max(span_seconds, 720.0), 6 * 3600.0)
        self.start_dt_edit.setDateTime(QDateTime(latest_dt - timedelta(seconds=span_seconds)))
        self.end_dt_edit.setDateTime(QDateTime(latest_dt + timedelta(minutes=1)))
        # The failed worker's thread may still be winding down (this handler
        # can run from inside its notification); defer the retry if so.
        if self.is_operation_running():
            self._pending_vector_download = True
        else:
            self.download_vector_field()

    def _ensure_vector_base_frames(self, vframes: list[Any]) -> bool:
        """Guarantee the plot area shows something the overlay can draw on.

        Keeps an already-loaded HMI sequence untouched (the overlay lands on
        it). With nothing loaded, plots Bz frames derived from the vector
        data; with a non-HMI sequence loaded (AIA/LASCO, where the overlay
        cannot be drawn), asks before replacing it. Returns True when the Bz
        base frames were plotted.
        """
        if self._map_frames:
            idx = max(0, min(self._current_frame_index, len(self._map_frames) - 1))
            if self._frame_hmi_product(self._map_frames[idx]) is not None:
                return False
            reply = QMessageBox.question(
                self,
                tr("Vector Field"),
                tr("The loaded frames are not HMI, so the vector field cannot be overlaid "
                   "on them.\n\nPlot the vector field's own vertical-field (Bz) magnetogram "
                   "instead? This replaces the currently loaded frames."),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply != QMessageBox.Yes:
                return False
        try:
            base_frames = [vector_display_frame(vf) for vf in vframes]
        except Exception as exc:  # noqa: BLE001 - overlay data is still usable
            self.statusBar().showMessage(tr("Could not build Bz base frames: {error}").format(error=exc), 6000)
            return False
        paths = [str(vf.source_paths[0]) for vf in vframes if vf.source_paths]
        times = [vf.time for vf in vframes if vf.time is not None]
        metadata = {
            "n_frames": len(base_frames),
            "observatory": "SDO",
            "instrument": "HMI",
            "detector": "",
            "wavelength": "",
            "date": times[0].isoformat() if times else "",
        }
        self._apply_loaded_frames(base_frames, paths=paths, metadata=metadata)
        return True

    def _vector_overlay_options(self) -> VectorOverlayOptions:
        return VectorOverlayOptions(
            show_arrows=self.vector_arrows_check.isChecked(),
            show_streamlines=self.vector_stream_check.isChecked(),
            show_magnitude=self.vector_mag_check.isChecked(),
            grid_step_px=int(self.vector_spacing_spin.value()),
            min_transverse_gauss=float(self.vector_threshold_spin.value()),
        )

    def _refresh_vector_overlay(self) -> None:
        canvas = self._active_canvas()
        setter = getattr(canvas, "set_vector_field_overlay", None)
        if setter is None:
            return
        if not (self.vector_show_check.isChecked() and self._vector_frames and self._map_frames):
            setter(None)
            return
        idx = max(0, min(self._current_frame_index, len(self._map_frames) - 1))
        frame = self._map_frames[idx]
        # HMI-only: the vector data shares HMI's stored (CCD) orientation, so it
        # aligns on HMI products but not on AIA/LASCO frames.
        if self._frame_hmi_product(frame) is None:
            setter(None)
            self.vector_status_label.setText(
                tr("Vector field overlay applies to HMI frames only — load or select an "
                   "HMI observable to see it.")
            )
            return
        target_time = frame_observation_time(frame)
        vframe = nearest_vector_frame(self._vector_frames, target_time)
        if vframe is None:
            setter(None)
            return
        options = self._vector_overlay_options()
        if not (options.show_arrows or options.show_streamlines or options.show_magnitude):
            setter(None)
            return
        key = (id(vframe), options)
        geometry = self._vector_geometry_cache.get(key)
        if geometry is None:
            try:
                geometry = build_overlay_geometry(vframe, options)
            except Exception as exc:  # noqa: BLE001 - never take the render loop down
                setter(None)
                self.statusBar().showMessage(tr("Vector field overlay failed: {error}").format(error=exc), 6000)
                return
            if len(self._vector_geometry_cache) > 24:
                self._vector_geometry_cache.clear()
            self._vector_geometry_cache[key] = geometry
        setter(geometry)
        status = tr("Overlaying {count} arrow(s)").format(count=geometry.arrow_count)
        if geometry.streamline_count:
            status += ", " + tr("{count} streamline(s)").format(count=geometry.streamline_count)
        if vframe.time is not None and target_time is not None:
            delta = abs((vframe.time - target_time).total_seconds())
            status += " · " + tr("Δt to frame {seconds:.0f} s").format(seconds=delta)
        self.vector_status_label.setText(status)

    def show_composite_plot(self):
        if not self._map_frames:
            QMessageBox.information(self, tr("Composite"), tr("Load or upload EUV disk frames first."))
            return
        try:
            if self._overlay_magnetogram is not None:
                base = self._map_frames[max(0, min(self._current_frame_index, len(self._map_frames) - 1))]
                composite = make_magnetogram_composite(
                    base,
                    self._overlay_magnetogram,
                    base_colormap=self._resolved_colormap_name(),
                    base_scale=self.scale_combo.currentData(),
                    base_percentile_low=float(self.clip_low_slider.value()),
                    base_percentile_high=float(self.clip_high_slider.value()),
                    threshold_gauss=float(self.mag_threshold_spin.value()),
                )
                note = tr(
                    "Composited the current AIA frame with HMI magnetogram polarity contours "
                    "(red = +, blue = −, ±{gauss} G)."
                ).format(gauss=int(self.mag_threshold_spin.value()))
            else:
                composite = make_composite(self._map_frames, AiaCompositeSpec(frame_indexes=(0, 1, 2)))
                note = tr("Rendered an RGB AIA composite from the first three loaded frames.")
            self._map_frames = [composite]
            self._current_frame_index = 0
            self.frame_slider.blockSignals(True)
            self.frame_slider.setRange(0, 0)
            self.frame_slider.setValue(0)
            self.frame_slider.blockSignals(False)
            self._reset_canvas_views()
            self._render_current_frame()
            self.analysis_text.setPlainText(note)
        except Exception as exc:
            QMessageBox.critical(self, tr("Composite Plot"), str(exc))

    # ------------------------------------------------------------- project
    def _project_host(self) -> Any:
        """The main window that owns the project, or None when opened alone."""
        parent = self.parent()
        while parent is not None:
            if hasattr(parent, "_project_coordinator") and hasattr(parent, "save_project"):
                return parent
            try:
                parent = parent.parent()
            except Exception:
                return None
        return None

    def _notify_project_modified(self) -> None:
        if self._restoring_project or self._pending_session_restore is not None:
            return
        self.projectModified.emit()

    def open_project(self) -> None:
        host = self._project_host()
        if host is None:
            return
        host.open_project()

    def save_project(self) -> bool:
        host = self._project_host()
        return bool(host.save_project()) if host is not None else False

    def save_project_as(self) -> bool:
        host = self._project_host()
        return bool(host.save_project_as()) if host is not None else False

    def _default_session_name(self) -> str:
        label = re.sub(r"[^A-Za-z0-9]+", "_", self._loaded_instrument_label() or "solar").strip("_")
        label = label or "solar"
        stamp = ""
        if self._map_frames:
            try:
                when = frame_observation_time(self._map_frames[0])
                if isinstance(when, datetime):
                    stamp = when.strftime("_%Y%m%d_%H%M")
            except Exception:
                stamp = ""
        return f"{label}{stamp}.efaproj"

    def _collect_session_meta(self) -> dict[str, Any]:
        """Snapshot the display state and CME picks for a saved session.

        The FITS frames themselves are embedded separately by the writer; this
        captures only what cannot be re-derived from the files.
        """
        measure = getattr(self, "_measure", None)
        picks = getattr(measure, "picks", {}) or {}
        circles = getattr(measure, "circles", {}) or {}
        circle_points = getattr(measure, "_circle_points", {}) or {}
        locked_center = getattr(measure, "_locked_center", None)
        frame_times: list[str | None] = []
        for frame in self._map_frames:
            when = None
            try:
                when = frame_observation_time(frame)
            except Exception:
                when = None
            frame_times.append(when.isoformat() if isinstance(when, datetime) else None)
        view = {
            "renderer": self.renderer_combo.currentText(),
            "colormap": self.colormap_combo.currentText(),
            "scale": self.scale_combo.currentData(),
            "clip_low": float(self.clip_low_slider.value()),
            "clip_high": float(self.clip_high_slider.value()),
            "difference_mode": self.movie_content_combo.currentData(),
            "movie_format": self.movie_format_combo.currentText(),
            "movie_labels": bool(self.movie_labels_check.isChecked()),
            "nrgf": bool(self.nrgf_check.isChecked()),
            "fps": float(self.fps_spin.value()),
            "solar_limb": bool(self.solar_limb_check.isChecked()),
            "grid": bool(self.grid_check.isChecked()),
            "grid_frame": self.grid_frame_combo.currentText(),
            "colorbar": bool(self.colorbar_check.isChecked()),
            "region_overlay": bool(self.region_overlay_check.isChecked()),
            "mag_threshold": int(self.mag_threshold_spin.value()),
            "crop_applied": bool(self._crop_applied),
            "crop_bounds": list(self._applied_crop_arcsec) if self._applied_crop_arcsec else None,
            # Processing level and derotation are provenance, not just display
            # state: the same files at level 1 and level 1.5 are different data.
            "base_level": self._base_level,
            "calibration_level": self._current_level,
            "level_warnings": list(self._level_warnings),
            "derotation": dict(self._derotation_meta) if self._derotation_applied else None,
            "derotation_settings": {
                "mode": str(self.derotate_mode_combo.currentData() or MODE_TRACK),
                "reference": str(self.derotate_ref_combo.currentData() or "first"),
                "reference_index": int(self.derotate_ref_spin.value()),
                "pad_arcsec": float(self.derotate_pad_spin.value()),
            },
            "current_frame_index": int(self._current_frame_index),
            "frame_count": len(self._map_frames),
            # Measurements are image positions, so the orientation travels with them.
            "north_up": bool(self.north_up_check.isChecked()),
            # Reopening a cubic analysis as a straight line would silently
            # change every speed it reports, so the fit degree travels with it.
            "fit_order": int(self.tracking_panel.fit_order()),
        }
        source = {
            "instrument_label": self._loaded_instrument_label(),
            "observable_index": int(self.wavelength_combo.currentIndex()),
            # The combo is grouped by mission and its order changes when a
            # mission is added, so the selection travels as its userData too;
            # the index is only the fallback for sessions written before this.
            "observable_data": _normalize_observable_data(self.wavelength_combo.currentData()),
            "observable_text": self.wavelength_combo.currentText(),
            "start": self.start_dt_edit.dateTime().toPython().replace(tzinfo=None).isoformat(),
            "end": self.end_dt_edit.dateTime().toPython().replace(tzinfo=None).isoformat(),
            "sample_seconds": int(self.sample_seconds_spin.value()),
            "max_records": int(self.max_records_spin.value()),
            "high_resolution": bool(self.high_resolution_check.isChecked()),
            "exposure_varies": bool(self._exposure_varies),
            "frame_count": len(self._map_frames),
            "frame_times": frame_times,
        }
        # The layer stack is saved as a recipe, not as pixels: re-embedding every
        # overlay instrument's FITS would balloon the session file, and the layer
        # frames stay in the shared archive cache anyway. On restore the stack
        # reappears and, if it was built, is built again.
        overlay = {
            "window_minutes": int(self.overlay_window_spin.value()),
            "layers": [asdict(spec) for spec in self._overlay_specs],
            "built": bool(self._has_live_composite()),
        }
        return {
            "source": source,
            "view": view,
            "overlay_layers": overlay,
            # Settings only; see serialize_pfss_state for why the solution
            # itself is not stored.
            "pfss": serialize_pfss_state(self._collect_pfss_state()),
            "measurements": {
                "height_time_picks": serialize_picks(picks),
                "circle_fits": serialize_circle_fits(circles),
                "circle_points": serialize_circle_points(circle_points),
                "circle_lock_center": (
                    [float(locked_center[0]), float(locked_center[1])]
                    if locked_center is not None
                    else None
                ),
                # Length / area tools: the recorded table, the shapes still on
                # the tools, and the panel settings that measured them.
                "surface_records": serialize_records(self._measure.surface.records)
                if hasattr(self, "_measure")
                else [],
                "surface_shapes": serialize_shapes(self._measure.surface.shapes)
                if hasattr(self, "_measure")
                else {},
                "surface_settings": self._surface_panel_settings(),
            },
        }

    def _surface_panel_settings(self) -> dict[str, Any]:
        panel = self.surface_panel
        return {
            "shape": panel.shape(),
            "threshold": asdict(panel.threshold_settings()) | {
                "mode": str(panel.threshold_combo.currentData() or "none")
            },
            "tint": bool(panel.tint_enabled()),
            "corrected": bool(panel.corrected()),
            "area_method": asdict(panel.area_settings()),
        }

    def _restore_surface_measurements(
        self, measurements: Mapping[str, Any], remap: dict[int, int] | None, n: int
    ) -> tuple[int, int]:
        """Put the length/area table, shapes and settings back; returns ``(kept, dropped)``."""
        settings = measurements.get("surface_settings")
        if isinstance(settings, Mapping):
            panel = self.surface_panel
            if settings.get("shape"):
                panel.set_shape_silently(str(settings["shape"]))
            if isinstance(settings.get("threshold"), Mapping):
                panel.apply_threshold_settings(dict(settings["threshold"]))
            panel.tint_check.setChecked(bool(settings.get("tint", True)))
            panel.set_corrected(bool(settings.get("corrected", True)))
            if isinstance(settings.get("area_method"), Mapping):
                panel.apply_area_settings(dict(settings["area_method"]))
        kept: list[Any] = []
        dropped = 0
        for record in deserialize_records(measurements.get("surface_records")):
            new_index = record.frame_index if remap is None else remap.get(record.frame_index)
            if new_index is None or not 0 <= new_index < n:
                dropped += 1
                continue
            record.frame_index = int(new_index)
            kept.append(record)
        surface = self._measure.surface
        surface.restore_records(kept)
        surface.restore_shapes(deserialize_shapes(measurements.get("surface_shapes")))
        return len(kept), dropped

    def project_has_content(self) -> bool:
        """Loaded frames are what makes this window part of a project."""
        return bool(self._map_frames)

    def thumbnail_near(self, when: datetime, *, tolerance_s: float = 1800.0) -> Any:
        """The loaded frame nearest ``when``, as the event-figure composer draws it.

        The frame as processed here (level, derotation, crop) with this
        window's colormap, scale and clip percentiles; ``None`` when no frame
        lies within ``tolerance_s``.
        """
        from src.backend.common.event_figure import ThumbnailImage

        best = None
        best_gap = None
        for frame in self._map_frames:
            try:
                stamp = frame_observation_time(frame)
            except Exception:
                stamp = None
            if stamp is None:
                continue
            stamp = stamp.replace(tzinfo=None)
            gap = abs((stamp - when.replace(tzinfo=None)).total_seconds())
            if gap <= tolerance_s and (best_gap is None or gap < best_gap):
                best, best_gap = (frame, stamp), gap
        if best is None:
            return None
        frame, stamp = best
        try:
            data = self._prepare_map_array(frame.data, "thumbnail")
        except Exception:
            return None
        if data.ndim != 2:
            return ThumbnailImage(stamp, self._loaded_instrument_label(), data, "loaded")
        step = max(1, int(max(data.shape) // 512))
        data = np.asarray(data[::step, ::step], dtype=float)
        if self.scale_combo.currentData() == "log":
            with np.errstate(invalid="ignore", divide="ignore"):
                data = np.where(data > 0, np.log10(data), np.nan)
        finite = data[np.isfinite(data)]
        levels = None
        if finite.size:
            low = float(np.percentile(finite, float(self.clip_low_slider.value())))
            high = float(np.percentile(finite, float(self.clip_high_slider.value())))
            levels = (low, high) if high > low else None
        cmap = self.matplotlib_canvas._matplotlib_colormap(self._resolved_colormap_name())
        return ThumbnailImage(stamp, self._loaded_instrument_label(), data, "loaded", cmap=cmap, levels=levels)

    def report_section(self) -> Any:
        """The project report's Solar Image Analysis section, or ``None`` with no frames.

        The current frame as it is on screen, what the frames are and how they
        were processed, and the CME measurements with their kinematics.
        """
        from src.backend.session.project_report import ProjectReportFigure, ProjectReportSection

        if not self._map_frames:
            return None
        times = []
        for frame in self._map_frames:
            try:
                when = frame_observation_time(frame)
            except Exception:
                when = None
            if isinstance(when, datetime):
                times.append(when.replace(tzinfo=None))
        span = f"{min(times):%Y-%m-%d %H:%M:%S} to {max(times):%Y-%m-%d %H:%M:%S} UTC" if times else "Not available"
        measure = getattr(self, "_measure", None)
        picks = len(getattr(measure, "picks", {}) or {})
        circles = len(getattr(measure, "circles", {}) or {})
        layers = [str(spec.label) for spec in self._overlay_specs if spec.enabled]
        crop = "None"
        if self._crop_applied and self._applied_crop_arcsec:
            x0, x1, y0, y1 = self._applied_crop_arcsec
            crop = f'x {x0:.0f}″ to {x1:.0f}″, y {y0:.0f}″ to {y1:.0f}″'
        kinematics = self.tracking_panel.report_text.strip() if (picks or circles) else ""
        pairs = [
            ("Instrument", self._loaded_instrument_label()),
            ("Product", "JP2 quicklook (8-bit display values, not calibrated)" if self._loaded_is_quicklook() else "FITS"),
            ("Frames", f"{len(self._map_frames)} ({span})"),
            ("Processing level", self._current_level or "As downloaded"),
            ("Derotation", DEROTATION_MODE_LABELS.get(self._derotation_meta.get("mode"), "Applied")
             if self._derotation_applied else "None"),
            ("Crop", crop),
            ("View", f"{self.movie_content_combo.currentData()}, {self.colormap_combo.currentText()}, "
                     f"{self.scale_combo.currentData()} scale"),
            ("Overlay layers", ", ".join(layers) + ("" if self._has_live_composite() else " (not built)")
             if layers else "None"),
            ("Height–time picks", picks),
            ("Circle fits", circles),
        ]
        if kinematics:
            pairs.append(("Kinematics", kinematics))

        index = int(self._current_frame_index)
        title = "Current Frame"
        png = None
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as folder:
                target = Path(folder) / "frame.png"
                self._save_canvas_plot(str(target))
                png = target.read_bytes()
        except Exception:
            png = None
        figure = ProjectReportFigure(
            title,
            png_bytes=png,
            caption=self._frame_title(self._map_frames[index], index) if 0 <= index < len(self._map_frames) else "",
            availability_note="The current frame could not be captured.",
        )
        return ProjectReportSection("Solar Image Analysis", pairs=pairs, figures=[figure])

    def _project_source_query(self) -> dict[str, Any]:
        """What re-fetches these frames when a linked project's files are gone."""
        instrument, value = self._current_observable()
        return {
            "instrument": str(instrument or ""),
            "observable": _normalize_observable_data(value),
            "level": self._base_level,
            "archive_source": str(self.source_combo.currentData() or "auto"),
            # Re-fetching must ask for the same product: JP2 frames re-downloaded
            # as full FITS would be different data under the same measurements.
            "product": self._current_product(),
            "frame_size": self._frame_size_mode(),
            "jp2_max_px": int(self._jp2_max_px()),
        }

    def project_part_payload(self, storage: str) -> tuple[dict[str, Any], dict[str, str]]:
        """``(meta, files)`` for the project's solar part.

        The meta is the session meta (view, picks, circles, PFSS settings …)
        plus where the frames are: their paths and the archive query in link
        mode, their embedded member names in embed mode. ``files`` maps those
        member names to the FITS files to embed.
        """
        meta = self._collect_session_meta()
        meta["source"]["query"] = self._project_source_query()
        meta["frame_paths"] = [str(path) for path in self._loaded_paths]
        meta["storage"] = str(storage)
        files: dict[str, str] = {}
        frame_files: list[str] = []
        if storage == STORAGE_EMBED:
            for index, path in enumerate(self._loaded_paths):
                if not os.path.isfile(str(path)):
                    continue
                arcname = f"solar/frames/{index:04d}_{safe_member_name(path, 'frame.fits')}"
                files[arcname] = str(path)
                frame_files.append(arcname)
        meta["frame_files"] = frame_files
        return meta, files

    def restore_project_part(self, meta: dict[str, Any], extracted_files: dict[str, str]) -> None:
        """Reload a project's frames, then replay its view and measurements.

        Embedded frames come from the unpacked project. Linked frames are used
        where they still exist; when any is gone the saved archive query is run
        again and the frames nearest the saved times are downloaded. Either way
        the restore itself happens in ``_apply_loaded_frames`` once the frames
        are in memory, with measurements remapped onto the frames by time.
        """
        meta = dict(meta or {})
        if self._busy or self.is_operation_running():
            QMessageBox.information(
                self,
                tr("Open Project"),
                tr("Solar Image Analysis is busy; stop the current operation and open the project again."),
            )
            return
        self.clear_for_project()
        # Frames must come back in the orientation their measurements were made
        # in. Projects saved before North Up existed were never rotated.
        self._set_north_up_silently(bool(dict(meta.get("view") or {}).get("north_up", False)))

        paths: list[str] = []
        frame_files = [str(name) for name in meta.get("frame_files") or []]
        if frame_files and extracted_files:
            paths = [extracted_files[name] for name in frame_files if name in extracted_files]
        if not paths:
            linked = [str(path) for path in meta.get("frame_paths") or [] if str(path or "").strip()]
            existing = [path for path in linked if os.path.isfile(path)]
            if linked and len(existing) == len(linked):
                paths = existing
            elif self._project_can_refetch(meta):
                self._refetch_project_frames(meta, missing=len(linked) - len(existing))
                return
            else:
                paths = existing
        if not paths:
            self._restore_source_widgets(dict(meta.get("source") or {}))
            QMessageBox.warning(
                self,
                tr("Open Project"),
                tr("The project's solar frames could not be found and cannot be fetched again; "
                   "only the query settings were restored."),
            )
            return
        self._pending_session_restore = meta
        self.statusBar().showMessage(tr("Opening project: loading {count} solar frame(s)…").format(count=len(paths)), 6000)
        # Frames load asynchronously; _apply_loaded_frames applies the restore.
        query = dict(dict(meta.get("source") or {}).get("query") or {})
        if query.get("jp2_max_px") is not None and any(is_jp2_path(path) for path in paths):
            # JP2 frames come back at the size their measurements were made on.
            self.load_local_paths(paths, jp2_max_px=query.get("jp2_max_px"))
        else:
            self.load_local_paths(paths)

    @staticmethod
    def _project_can_refetch(meta: dict[str, Any]) -> bool:
        source = dict(meta.get("source") or {})
        return bool(source.get("start") and source.get("end") and source.get("observable_data") is not None)

    def _refetch_project_frames(self, meta: dict[str, Any], *, missing: int) -> None:
        source = dict(meta.get("source") or {})
        self._restore_source_widgets(source)
        try:
            self.sample_seconds_spin.setValue(int(source.get("sample_seconds") or self.sample_seconds_spin.value()))
            self.max_records_spin.setValue(int(source.get("max_records") or self.max_records_spin.value()))
            self.high_resolution_check.setChecked(bool(source.get("high_resolution", False)))
        except (TypeError, ValueError):
            pass
        query = dict(source.get("query") or {})
        archive_source = query.get("archive_source")
        if archive_source:
            index = self.source_combo.findData(str(archive_source))
            if index >= 0:
                self.source_combo.setCurrentIndex(index)
        # Projects written before products existed downloaded full FITS.
        self._set_product(
            str(query.get("product") or PRODUCT_FITS_FULL),
            frame_size=query.get("frame_size"),
            jp2_max_px=query.get("jp2_max_px"),
        )
        if query.get("level"):
            self._requested_level = str(query.get("level"))
        self._pending_session_restore = meta
        self._pending_session_fetch = {"frame_times": list(source.get("frame_times") or [])}
        self.statusBar().showMessage(
            tr("{missing} linked solar frame(s) are missing; fetching them from the archive again…").format(missing=missing), 8000
        )
        self.search_archives()

    def _select_rows_for_project_restore(self, result: Any) -> None:
        """Check the archive rows nearest the project's saved frame times."""
        pending, self._pending_session_fetch = self._pending_session_fetch, None
        rows = list(getattr(result, "rows", []) or [])
        if not rows:
            self._pending_session_restore = None
            QMessageBox.warning(
                self,
                tr("Open Project"),
                tr("The archive no longer lists the project's solar frames; the measurements were not restored."),
            )
            return
        wanted = [self._parse_frame_time(value) for value in (pending or {}).get("frame_times") or []]
        wanted = [when for when in wanted if when is not None]
        chosen: set[int] = set()
        if wanted:
            for when in wanted:
                best = min(
                    range(len(rows)),
                    key=lambda i: abs((rows[i].start.replace(tzinfo=None) - when).total_seconds()),
                )
                chosen.add(best)
        else:
            chosen = set(range(len(rows)))
        for index in range(self.results_table.rowCount()):
            item = self.results_table.item(index, 0)
            if item is not None:
                item.setCheckState(Qt.Checked if index in chosen else Qt.Unchecked)
        # Downloading has to wait for the search thread to finish winding down.
        self._pending_session_download = True

    def clear_for_project(self) -> None:
        """Drop loaded frames and measurements without touching the cache or settings."""
        if self._busy or self.is_operation_running():
            return
        self._pending_composite_rebuild = False
        try:
            self.clear_all_measurements()
        except Exception:
            pass
        if not self._map_frames and not self._loaded_paths:
            return
        self._clear_loaded_data()
        self._clear_plot_panels()

    def _apply_session_restore(self, meta: dict[str, Any]) -> None:
        """Replay saved display state and CME picks after the frames reload."""
        self._restoring_project = True
        try:
            self._apply_session_restore_inner(meta)
        finally:
            self._restoring_project = False
        if self._overlay_was_built(meta.get("overlay_layers")):
            # Built again as if Build Composite were clicked, once the frames'
            # loader has stopped (see _on_worker_stopped).
            self._pending_composite_rebuild = True
            if not self.is_operation_running():
                QTimer.singleShot(0, self._start_pending_composite_rebuild)

    def _overlay_was_built(self, saved: Any) -> bool:
        """Whether a saved overlay recipe was on screen as a composite.

        Recipes saved before ``built`` was stored count as built when any layer
        is ticked: the AIA Sun box, for one, ticks its layer only by building it.
        """
        if not isinstance(saved, dict) or not any(spec.enabled for spec in self._overlay_specs):
            return False
        built = saved.get("built")
        return True if built is None else bool(built)

    def _start_pending_composite_rebuild(self) -> None:
        if not self._pending_composite_rebuild or self.is_operation_running():
            return
        self._pending_composite_rebuild = False
        if self._map_frames and any(spec.enabled for spec in self._overlay_specs):
            self.build_composite()

    def _apply_session_restore_inner(self, meta: dict[str, Any]) -> None:
        view = dict(meta.get("view") or {})
        source = dict(meta.get("source") or {})
        n = len(self._map_frames)
        # Measurements are keyed by frame index. When the reloaded frames are
        # not the saved ones (a linked project re-fetched, a file missing), the
        # indices are remapped to the nearest frame in time.
        remap = self._frame_index_remap(source.get("frame_times"))

        self._restore_source_widgets(source)
        self._restore_view_widgets(view)
        self._restore_overlay_layers(meta.get("overlay_layers"))
        self._restore_pfss_state(deserialize_pfss_state(meta.get("pfss")))

        # Frames always reload uncropped, so re-apply the saved crop.
        if view.get("crop_applied"):
            bounds = view.get("crop_bounds") or []
            if len(bounds) == 4:
                spins = (self.crop_x0_spin, self.crop_x1_spin, self.crop_y0_spin, self.crop_y1_spin)
                for spin, value in zip(spins, bounds):
                    was = spin.blockSignals(True)
                    spin.setValue(float(value))
                    spin.blockSignals(was)
                self.apply_axis_crop()
                n = len(self._map_frames)

        # Level and derotation are re-derived by background workers, which the
        # synchronous restore path cannot chain. The settings come back so the
        # work is one click away, and the user is told rather than left to
        # wonder why the frames look different from when they saved.
        self._restore_processing_widgets(view)

        # The fit degree has to land before the measurements, so the fit that
        # gets recomputed below is the one that was saved.
        self.tracking_panel.set_fit_order(int(view.get("fit_order", 1) or 1))

        # Restore the measurements, dropping any that fall outside the range.
        measurements = meta.get("measurements") or {}
        unmatched = 0
        picks, dropped = self._remap_indexed(deserialize_picks(measurements.get("height_time_picks")), remap, n)
        unmatched += dropped
        circles, dropped = self._remap_indexed(deserialize_circle_fits(measurements.get("circle_fits")), remap, n)
        unmatched += dropped
        circle_points, _dropped = self._remap_indexed(
            deserialize_circle_points(measurements.get("circle_points")), remap, n
        )
        surface_kept = 0
        if hasattr(self, "_measure"):
            surface_kept, dropped = self._restore_surface_measurements(measurements, remap, n)
            unmatched += dropped
        self._last_restore_unmatched = unmatched
        if (picks or circles or surface_kept) and not self.measurements_check.isChecked():
            # Restored measurements need the tracking panel available to be seen.
            self.measurements_check.setChecked(True)
        if hasattr(self, "_measure"):
            # Picks first, circles second: the tool checked last owns the panel.
            self._measure.restore_picks(picks)
            self._measure.restore_circle_fits(
                circles, circle_points, measurements.get("circle_lock_center")
            )
            if circles:
                self.circle_tool_btn.setChecked(True)
            # Keep the checkbox honest about the restored lock state.
            locked = getattr(self._measure, "_locked_center", None) is not None
            if self.tracking_panel.lock_center_check.isChecked() != locked:
                self.tracking_panel.lock_center_check.blockSignals(True)
                self.tracking_panel.lock_center_check.setChecked(locked)
                self.tracking_panel.lock_center_check.blockSignals(False)
        self._sync_tracking_panel_visibility()
        if surface_kept and not (picks or circles):
            self.measure_side_tabs.setCurrentWidget(self.surface_panel)

        # Land on the saved frame and render with the restored display state.
        target = int(view.get("current_frame_index", 0) or 0)
        if remap:
            target = remap.get(target, target)
        self._set_frame_index(max(0, min(target, max(0, n - 1))))
        self._refresh_graticule_overlay()
        self._refresh_region_overlays()

        # Recompute the fit so the tracking panel shows the CME kinematics again.
        if hasattr(self, "_measure"):
            if len(circles) >= 2:
                self._measure.finish_circle_fit()
            elif len(picks) >= 2:
                self._measure.finish_height_time()

        restored = tr("{count} CME pick(s)").format(count=len(picks))
        if circles:
            restored += ", " + tr("{count} circle fit(s)").format(count=len(circles))
        if surface_kept:
            restored += ", " + tr("{count} surface measurement(s)").format(count=surface_kept)
        message = tr("Solar analysis restored: {count} frame(s), {restored}.").format(count=n, restored=restored)
        if unmatched:
            message += " " + tr(
                "{count} measurement(s) were dropped: no reloaded frame within "
                "the time tolerance of the frame they were made on."
            ).format(count=unmatched)
            QMessageBox.warning(self, tr("Open Project"), message)
        self.statusBar().showMessage(message, 9000)

    @staticmethod
    def _parse_frame_time(value: Any) -> datetime | None:
        if isinstance(value, datetime):
            return value.replace(tzinfo=None)
        text = str(value or "").strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", ""))
        except ValueError:
            return None
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed

    def _frame_index_remap(self, saved_times: Any) -> dict[int, int] | None:
        """Saved frame index -> reloaded frame index, matched by observation time.

        ``None`` when the project carries no frame times (files saved before
        they were stored): the index order is then trusted as it always was.
        A saved frame matches the nearest reloaded frame within half the
        reloaded cadence (at least 30 s, at most 10 min); unmatched ones are
        left out and reported.
        """
        if not isinstance(saved_times, (list, tuple)) or not saved_times:
            return None
        saved = [self._parse_frame_time(value) for value in saved_times]
        if not any(when is not None for when in saved):
            return None
        current: list[datetime | None] = []
        for frame in self._map_frames:
            try:
                when = frame_observation_time(frame)
            except Exception:
                when = None
            current.append(when.replace(tzinfo=None) if isinstance(when, datetime) else None)
        timed = sorted(when for when in current if when is not None)
        gaps = [(b - a).total_seconds() for a, b in zip(timed, timed[1:]) if b > a]
        tolerance = 30.0
        if gaps:
            tolerance = min(600.0, max(30.0, 0.5 * float(np.median(gaps))))
        mapping: dict[int, int] = {}
        for old_index, when in enumerate(saved):
            if when is None:
                continue
            best = None
            best_gap = None
            for new_index, candidate in enumerate(current):
                if candidate is None:
                    continue
                gap = abs((candidate - when).total_seconds())
                if gap <= tolerance and (best_gap is None or gap < best_gap):
                    best, best_gap = new_index, gap
            if best is not None:
                mapping[old_index] = best
        return mapping

    @staticmethod
    def _remap_indexed(items: dict[int, Any], remap: dict[int, int] | None, n: int) -> tuple[dict[int, Any], int]:
        """Re-key frame-indexed measurements; returns ``(kept, dropped)``."""
        out: dict[int, Any] = {}
        dropped = 0
        for index, entry in sorted(items.items()):
            new_index = index if remap is None else remap.get(index)
            if new_index is None or not 0 <= new_index < n or new_index in out:
                dropped += 1
                continue
            out[new_index] = entry
        return out, dropped

    def _observable_index_for_data(self, data: Any) -> int | None:
        """Combo index whose userData matches a saved observable, else None."""
        if data is None:
            return None
        target = _normalize_observable_data(data)
        for index in range(self.wavelength_combo.count()):
            if _normalize_observable_data(self.wavelength_combo.itemData(index)) == target:
                return index
        return None

    def _restore_source_widgets(self, source: dict[str, Any]) -> None:
        # Prefer the saved userData: a stored position means something different
        # as soon as the observable list gains a mission.
        index = self._observable_index_for_data(source.get("observable_data"))
        if index is None:
            idx = source.get("observable_index")
            if isinstance(idx, int) and 0 <= idx < self.wavelength_combo.count():
                index = idx
        if index is not None:
            was = self.wavelength_combo.blockSignals(True)
            self.wavelength_combo.setCurrentIndex(index)
            self.wavelength_combo.blockSignals(was)
        for key, edit in (("start", self.start_dt_edit), ("end", self.end_dt_edit)):
            text = source.get(key)
            if not text:
                continue
            try:
                dt = datetime.fromisoformat(str(text)).replace(tzinfo=None)
            except ValueError:
                continue
            was = edit.blockSignals(True)
            edit.setDateTime(QDateTime(dt))
            edit.blockSignals(was)

    def _restore_processing_widgets(self, view: dict[str, Any]) -> None:
        """Put the saved level/derotation choices back into the controls."""
        settings = view.get("derotation_settings") or {}
        mode = settings.get("mode")
        if mode:
            index = self.derotate_mode_combo.findData(str(mode))
            if index >= 0:
                self.derotate_mode_combo.setCurrentIndex(index)
        reference = settings.get("reference")
        if reference:
            index = self.derotate_ref_combo.findData(str(reference))
            if index >= 0:
                self.derotate_ref_combo.setCurrentIndex(index)
        try:
            self.derotate_ref_spin.setValue(int(settings.get("reference_index", 1)))
            self.derotate_pad_spin.setValue(float(settings.get("pad_arcsec", 60.0)))
        except (TypeError, ValueError):
            pass

        saved_level = view.get("calibration_level")
        if saved_level:
            index = self.level_combo.findData(str(saved_level))
            if index >= 0:
                was = self.level_combo.blockSignals(True)
                self.level_combo.setCurrentIndex(index)
                self.level_combo.blockSignals(was)

        other_level = bool(saved_level and str(saved_level) != str(self._current_level or ""))
        if view.get("derotation"):
            self.derotate_check.setChecked(True)
        self._refresh_derotation_controls()
        pending = ""
        if other_level and view.get("derotation"):
            pending = tr("Saved processing level {level} and derotation — click Apply to reproduce it.")
        elif other_level:
            pending = tr("Saved processing level {level} — click Apply to reproduce it.")
        elif view.get("derotation"):
            pending = tr("Saved derotation — click Apply to reproduce it.")
        if pending:
            self.derotation_status_label.setText(pending.format(level=saved_level))

    def _restore_view_widgets(self, view: dict[str, Any]) -> None:
        for combo, text in (
            (self.renderer_combo, view.get("renderer")),
            (self.colormap_combo, view.get("colormap")),
            (self.movie_format_combo, view.get("movie_format")),
            (self.grid_frame_combo, view.get("grid_frame")),
        ):
            if text:
                was = combo.blockSignals(True)
                combo.setCurrentText(str(text))
                combo.blockSignals(was)
        was = self.movie_content_combo.blockSignals(True)
        select_value(self.movie_content_combo, view.get("difference_mode"))
        self.movie_content_combo.blockSignals(was)
        was = self.scale_combo.blockSignals(True)
        select_value(self.scale_combo, view.get("scale"))
        self.scale_combo.blockSignals(was)
        for check, value in (
            (self.grid_check, view.get("grid")),
            (self.colorbar_check, view.get("colorbar")),
            (self.region_overlay_check, view.get("region_overlay")),
            (self.solar_limb_check, view.get("solar_limb")),
            (self.nrgf_check, view.get("nrgf")),
            (self.movie_labels_check, view.get("movie_labels")),
        ):
            if value is not None:
                was = check.blockSignals(True)
                check.setChecked(bool(value))
                check.blockSignals(was)
        for slider, value in (
            (self.clip_low_slider, view.get("clip_low")),
            (self.clip_high_slider, view.get("clip_high")),
        ):
            if value is not None:
                was = slider.blockSignals(True)
                slider.setValue(float(value))
                slider.blockSignals(was)
        for spin, value in (
            (self.fps_spin, view.get("fps")),
            (self.mag_threshold_spin, view.get("mag_threshold")),
        ):
            if value is not None:
                was = spin.blockSignals(True)
                spin.setValue(type(spin.value())(value))
                spin.blockSignals(was)
        # Swap to the saved renderer and push colorbar/colormap/grid onto the
        # now-active canvas (their toggle handlers were bypassed above).
        self._on_renderer_changed(self.renderer_combo.currentText())
        self._on_colorbar_toggled(self.colorbar_check.isChecked())
        self._sync_nrgf_enabled()

    def export_plot(self):
        canvas = self._active_canvas()
        if hasattr(canvas, "has_plot_content"):
            has_content = canvas.has_plot_content()
        else:
            has_content = getattr(getattr(canvas, "map_image", None), "image", None) is not None
        if not has_content:
            QMessageBox.information(self, tr("Export Plot"), tr("No plot is available yet."))
            return
        path, _ = pick_export_path(
            self,
            tr("Export Solar Plot"),
            f"{self._export_basename('solar_analysis')}.png",
            "PNG (*.png);;PDF (*.pdf);;SVG (*.svg);;TIFF (*.tiff *.tif);;JPG (*.jpg *.jpeg)",
        )
        if not path:
            return
        try:
            self._save_canvas_plot(path)
            self.statusBar().showMessage(tr("Plot saved: {path}").format(path=path), 5000)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Plot"), str(exc))

    def _save_canvas_plot(self, path: str) -> None:
        """Save the frame as it is displayed, with every display adjustment.

        Both canvases render their scene again rather than reading the screen:
        a screen grab of the hardware accelerated (OpenGL) canvas is blank.
        """
        self._active_canvas().save_plot(path)

    def export_cropped_fits(self):
        if not self._map_frames or self._current_map_data is None:
            QMessageBox.information(
                self,
                tr("Export Cropped FITS"),
                tr("Load or upload solar frames first, then enter the X/Y arcsec bounds to export a crop."),
            )
            return
        path, _ = pick_export_path(
            self,
            tr("Export Cropped FITS"),
            f"{self._export_basename('crop')}.fits",
            "FITS (*.fits *.fit);;Compressed FITS (*.fits.gz *.fit.gz)",
        )
        if not path:
            return
        try:
            bounds = self._crop_bounds_from_axis_fields(self._current_map_data.shape)
            frame = self._map_frames[self._current_frame_index]
            write_cropped_fits(frame, bounds, path)
            self.statusBar().showMessage(tr("Cropped FITS saved: {path}").format(path=path), 5000)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Cropped FITS"), str(exc))

    def export_regions_csv(self):
        if not self._regions:
            QMessageBox.information(self, tr("Export Regions"), tr("Detect active regions first."))
            return
        path, _ = pick_export_path(
            self, tr("Export Regions CSV"), f"{self._export_basename('active_regions')}.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            keys = list(asdict(self._regions[0]).keys())
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=keys)
                writer.writeheader()
                for region in self._regions:
                    writer.writerow(asdict(region))
            self.statusBar().showMessage(tr("Region CSV saved: {path}").format(path=path), 5000)
        except Exception as exc:
            QMessageBox.critical(self, tr("Export Regions"), str(exc))

    def export_movie(self, *, default_suffix: str | None = None):
        if not self._map_frames:
            return
        if self.is_operation_running():
            QMessageBox.information(self, tr("Export Movie"), tr("Another operation is still running."))
            return
        suffix = default_suffix or (".gif" if self.movie_format_combo.currentText().upper() == "GIF" else ".mp4")
        default_name = f"{self._export_basename('movie')}{suffix}"
        path, _ = pick_export_path(self, tr("Export Movie"), default_name, "MP4 (*.mp4);;GIF (*.gif)")
        if not path:
            return

        # Resolve the MP4/ffmpeg question up front (on the UI thread) so the
        # background worker never has to pop a dialog mid-render.
        if path.lower().endswith(".mp4") and not _imageio_ffmpeg_available():
            reply = QMessageBox.question(
                self,
                tr("Export Movie"),
                tr("MP4 export needs the 'imageio-ffmpeg' package, which isn't available.\n\n"
                   "Export an animated GIF instead?"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply != QMessageBox.Yes:
                return
            path = str(Path(path).with_suffix(".gif"))

        crop_bounds = None
        if self.crop_check.isChecked() and self._current_map_data is not None:
            crop_bounds = self._crop_bounds_from_axis_fields(self._current_map_data.shape)

        # A composite is exported as RGB frames blended exactly as on screen —
        # the processed base (difference, NRGF, colormap, clip, scale) with the
        # layers over it — and then written as "raw": apply_display_scale and
        # array_to_rgb_uint8 pass RGB through untouched, and crop_array handles
        # it. Each frame is blended when the export worker reads it, with the
        # settings captured here, so the window stays responsive.
        movie_frames = self._map_frames
        movie_mode = self._movie_mode()
        label_frames = self._map_frames
        if self._has_live_composite():
            render = self._composite_renderer()
            movie_frames = [
                _LazyRgbFrame(render, index, base) for index, base in enumerate(self._map_frames)
            ]
            movie_mode = "raw"

        spec = AiaMovieExportSpec(
            path=path,
            fps=float(self.fps_spin.value()),
            mode=movie_mode,
            crop_bounds=crop_bounds,
            percentile_low=float(self.clip_low_slider.value()),
            percentile_high=float(self.clip_high_slider.value()),
            colormap_name=self._resolved_colormap_name(),
            scale=self.scale_combo.currentData(),
            # Match the preview: difference movies normalise unequal exposures.
            normalize_exposure=bool(self._exposure_varies) and movie_mode != "raw",
            frame_labels=self._movie_frame_labels(label_frames, self._movie_mode()),
        )
        self._set_busy(True, tr("Exporting movie ({count} frame(s))…").format(count=len(movie_frames)))
        self.progress_panel.set_status_text(tr("Preparing export…"))
        self._start_worker(MovieExportWorker(movie_frames, spec))

    def _composite_renderer(self) -> Any:
        """``render(index) -> RGB`` for composite movie frames, settings frozen now.

        Reads no widget when called, so the export worker can run it.
        """
        from src.backend.solar.coronagraph_composite import blend_stack_frame

        mode = self._movie_mode()
        nrgf = self._nrgf_active()
        base_spec = self._composite_base_spec()
        stack = self._composite_stack
        specs = self._live_layer_specs(stack)
        frames = list(self._map_frames)

        def render(index: int) -> np.ndarray:
            _frame, current, _title = self._processed_frame(index, mode=mode, nrgf=nrgf, frames=frames)
            return blend_stack_frame(current, base_spec, stack, index, mode=mode, specs=specs)

        return render

    def _movie_frame_labels(self, movie_frames: list[Any], movie_mode: str) -> tuple[tuple[str, ...], ...]:
        """The caption of every movie frame, or nothing when labels are off.

        A composite shows several instruments, so its caption names the base
        and every layer drawn on it.
        """
        if not self.movie_labels_check.isChecked():
            return ()
        if self._has_live_composite():
            layers = [s.label for s in self._live_layer_specs() if s is not None and s.enabled and s.label]
            base = movie_instrument_text(self._map_frames[0]) if self._map_frames else ""
            text = " + ".join([base, *layers]) if base else " + ".join(layers)
            return movie_frame_labels(movie_frames, mode=movie_mode, instrument_text=text or None)
        return movie_frame_labels(movie_frames, mode=movie_mode)

    @Slot(int, int)
    def _on_export_progress(self, done: int, total: int):
        total = max(1, int(total))
        pct = int(max(0, min(100, int(done) * 100 / total)))
        if self.progress.maximum() <= 0:
            self.progress.setRange(0, 100)
        self.progress.setValue(pct)
        self.progress_panel.set_status_text(tr("Rendering frame {done} of {total}  ·  {pct}%").format(done=int(done), total=total, pct=pct))
        self.statusBar().showMessage(tr("Exporting movie: frame {done}/{total}").format(done=int(done), total=total), 2000)

    @Slot(str)
    def _on_export_finished(self, out_path: str):
        self.statusBar().showMessage(tr("Movie saved: {out_path}").format(out_path=out_path), 6000)
        self.analysis_text.setPlainText(tr("Movie exported to:\n{out_path}").format(out_path=out_path))

    def stop_active_operation(self):
        worker = self._active_worker
        if worker is not None and hasattr(worker, "cancel"):
            try:
                worker.cancel()
            except Exception:
                pass
        if worker is None or not self.is_operation_running():
            return
        self.stop_btn.setEnabled(False)
        if hasattr(self, "stop_action"):
            self.stop_action.setEnabled(False)
        self.statusBar().showMessage(
            tr("Cancelling... completed downloads stay in cache and will load if available."),
            7000,
        )

    def closeEvent(self, event):
        if self.is_operation_running():
            # Don't trap the user behind a running download: cancel it, hide the
            # window so it visually closes at once, and finish closing for real
            # in _on_worker_stopped once the worker thread has actually stopped.
            self._pending_close = True
            worker = self._active_worker
            # Any worker exposing cancel(), matching stop_active_operation. Only
            # SunPyWorker was cancelled here before, so closing the window during
            # a calibration, derotation or PFSS solve waited for it to finish.
            if worker is not None and hasattr(worker, "cancel"):
                try:
                    worker.cancel()
                except Exception:
                    pass
            self.stop_btn.setEnabled(False)
            if hasattr(self, "stop_action"):
                self.stop_action.setEnabled(False)
            self.statusBar().showMessage(
                tr("Cancelling download… the window will close once it stops. "
                   "Completed files stay in the cache."),
                7000,
            )
            self._play_timer.stop()
            self.hide()
            event.ignore()
            return
        self._play_timer.stop()
        super().closeEvent(event)

    def _frame_title(self, frame: Any, frame_index: int) -> str:
        obs = self._safe_text(getattr(frame, "observatory", None))
        inst = self._safe_text(getattr(frame, "instrument", None))
        det = self._safe_text(getattr(frame, "detector", None))
        wl = self._safe_text(getattr(frame, "wavelength", None))
        date = self._safe_text(getattr(frame, "date", None))
        chunks = ["/".join([x for x in (obs, inst) if x])]
        # Show the detector (e.g. LASCO C2/C3) when it adds information beyond
        # the instrument name.
        if det and det.upper() != (inst or "").upper():
            chunks.append(det)
        if wl:
            chunks.append(wl)
        if date:
            chunks.append(f"{date} UTC" if "UTC" not in date.upper() else date)
        if self._loaded_is_quicklook():
            # Every figure made from these frames says what they are, cropped
            # or derotated ones included.
            chunks.append("JP2 quicklook")
        return " | ".join([x for x in chunks if x]) or f"Frame {frame_index + 1}"

    def _frame_wavelength_text(self) -> str:
        if not self._map_frames:
            return ""
        return self._safe_text(getattr(self._map_frames[self._current_frame_index], "wavelength", ""))

    def _prepare_map_array(self, raw_data: Any, label: str) -> np.ndarray:
        arr = np.asarray(raw_data)
        arr = np.squeeze(arr)
        if arr.ndim == 2:
            return np.asarray(arr, dtype=float)
        if arr.ndim == 3 and arr.shape[-1] in (3, 4):
            # Keep RGB dtype intact: matplotlib reads float images as 0..1 and
            # integer images as 0..255, so casting a uint8 composite to float
            # would clip every channel above 1 to white.
            return arr
        if arr.ndim > 2:
            arr2 = np.asarray(arr[0]).squeeze()
            if arr2.ndim == 2:
                return np.asarray(arr2, dtype=float)
        raise ValueError(f"Unsupported map array shape for {label}: {arr.shape}")

    def _axis_transform_for_arcsec(self, frame: Any, data_shape: tuple[int, ...]) -> dict[str, float]:
        ny = int(data_shape[0]) if len(data_shape) >= 1 else 0
        nx = int(data_shape[1]) if len(data_shape) >= 2 else 0
        x_ref_pix = (max(nx, 1) - 1) / 2.0
        y_ref_pix = (max(ny, 1) - 1) / 2.0
        x_scale = 1.0
        y_scale = 1.0
        x_ref_arcsec = 0.0
        y_ref_arcsec = 0.0

        scale = getattr(frame, "scale", None)
        x_scale_val = self._as_float(self._pick_component(scale, ("axis1", "x")), unit_hint="arcsec / pix")
        y_scale_val = self._as_float(self._pick_component(scale, ("axis2", "y")), unit_hint="arcsec / pix")
        meta = getattr(frame, "meta", {}) or {}
        if x_scale_val is None:
            x_scale_val = self._as_float(self._meta_get(meta, "cdelt1", "CDELT1"), unit_hint="arcsec / pix")
        if y_scale_val is None:
            y_scale_val = self._as_float(self._meta_get(meta, "cdelt2", "CDELT2"), unit_hint="arcsec / pix")
        if x_scale_val is not None and np.isfinite(x_scale_val):
            x_scale = x_scale_val
        if y_scale_val is not None and np.isfinite(y_scale_val):
            y_scale = y_scale_val

        ref_pixel = getattr(frame, "reference_pixel", None)
        x_ref_val = self._as_float(self._pick_component(ref_pixel, ("x", "axis1")), unit_hint="pix")
        y_ref_val = self._as_float(self._pick_component(ref_pixel, ("y", "axis2")), unit_hint="pix")
        x_ref_from_attr = x_ref_val is not None
        y_ref_from_attr = y_ref_val is not None
        if x_ref_val is None:
            x_ref_meta = self._as_float(self._meta_get(meta, "crpix1", "CRPIX1"), unit_hint="pix")
            if x_ref_meta is not None:
                x_ref_val = x_ref_meta - 1.0
        if y_ref_val is None:
            y_ref_meta = self._as_float(self._meta_get(meta, "crpix2", "CRPIX2"), unit_hint="pix")
            if y_ref_meta is not None:
                y_ref_val = y_ref_meta - 1.0
        crop_origin = getattr(frame, "_crop_origin_px", None)
        if crop_origin is not None:
            try:
                crop_x, crop_y = float(crop_origin[0]), float(crop_origin[1])
            except Exception:
                crop_x, crop_y = 0.0, 0.0
            if x_ref_from_attr and x_ref_val is not None:
                x_ref_val = x_ref_val - crop_x
            if y_ref_from_attr and y_ref_val is not None:
                y_ref_val = y_ref_val - crop_y
        if x_ref_val is not None and np.isfinite(x_ref_val):
            x_ref_pix = x_ref_val
        if y_ref_val is not None and np.isfinite(y_ref_val):
            y_ref_pix = y_ref_val

        ref_coord = getattr(frame, "reference_coordinate", None)
        x_arc_val = self._as_float(self._pick_component(ref_coord, ("Tx", "x", "lon")), unit_hint="arcsec")
        y_arc_val = self._as_float(self._pick_component(ref_coord, ("Ty", "y", "lat")), unit_hint="arcsec")
        if x_arc_val is None:
            x_arc_val = self._as_float(self._meta_get(meta, "crval1", "CRVAL1"), unit_hint="arcsec")
        if y_arc_val is None:
            y_arc_val = self._as_float(self._meta_get(meta, "crval2", "CRVAL2"), unit_hint="arcsec")
        if x_arc_val is not None and np.isfinite(x_arc_val):
            x_ref_arcsec = x_arc_val
        if y_arc_val is not None and np.isfinite(y_arc_val):
            y_ref_arcsec = y_arc_val

        return {
            "x_ref_pix": float(x_ref_pix),
            "y_ref_pix": float(y_ref_pix),
            "x_scale_arcsec_per_pix": float(x_scale),
            "y_scale_arcsec_per_pix": float(y_scale),
            "x_ref_arcsec": float(x_ref_arcsec),
            "y_ref_arcsec": float(y_ref_arcsec),
        }

    def _default_axis_transform(self) -> dict[str, float]:
        return {
            "x_ref_pix": 0.0,
            "y_ref_pix": 0.0,
            "x_scale_arcsec_per_pix": 1.0,
            "y_scale_arcsec_per_pix": 1.0,
            "x_ref_arcsec": 0.0,
            "y_ref_arcsec": 0.0,
        }

    def _pick_component(self, obj: Any, attrs: tuple[str, ...]) -> Any:
        if obj is None:
            return None
        for attr in attrs:
            if hasattr(obj, attr):
                try:
                    value = getattr(obj, attr)
                    if value is not None:
                        return value
                except Exception:
                    continue
        return None

    def _meta_get(self, meta: dict[str, Any], *keys: str) -> Any:
        if not meta:
            return None
        for key in keys:
            if key in meta:
                return meta.get(key)
            lower = key.lower()
            if lower in meta:
                return meta.get(lower)
            upper = key.upper()
            if upper in meta:
                return meta.get(upper)
        return None

    def _as_float(self, value: Any, unit_hint: str | None = None) -> float | None:
        if value is None:
            return None
        to_value = getattr(value, "to_value", None)
        if callable(to_value):
            if unit_hint:
                try:
                    return float(to_value(unit_hint))
                except Exception:
                    pass
            try:
                return float(to_value())
            except Exception:
                pass
        raw = getattr(value, "value", None)
        if raw is not None:
            try:
                return float(raw)
            except Exception:
                pass
        try:
            return float(value)
        except Exception:
            return None

    def _safe_text(self, value: Any) -> str:
        if value is None:
            return ""
        try:
            return str(value).strip()
        except Exception:
            return repr(value)
