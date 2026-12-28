"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import os
import re
import shutil
import tempfile
from urllib.parse import unquote, urljoin, urlsplit
import numpy as np
import requests
from astropy.io import fits
from src.backend.radio.batch_processing import PLOTUTIL_DISPLAY_LIMITS, subtract_background
from src.backend.radio import callisto_cache
from src.backend.radio.callisto_archive import (
    ARCHIVE_SOURCES,
    ArchiveListingError,
    DEFAULT_SOURCE_ID,
    DOWNLOAD_TIMEOUT,
    archive_source,
    day_url,
    REQUEST_TIMEOUT,
    build_archive_session,
    list_day,
    normalize_source_id,
    source_id_for_url,
    source_label,
)
from src.backend.radio.callisto_naming import parse_callisto_archive_filename
from src.backend.radio.fits_io import load_callisto_fits
from src.backend.radio.frequency_axis import rows_for_image
from src.backend.radio.spectral_overview import (
    SPECTRAL_OVERVIEW_FIGURE_SIZE,
    SpectralOverviewCancelled,
    SpectralOverviewResult,
    SpectralOverviewSource,
    build_spectral_overview,
    render_spectral_overview_figure,
)
from src.ui.common.gui_shared import (
    fit_window_to_screen,
    pick_export_path,
    screen_for_widget,
)
from src.ui.common.backend_texts import backend_text
from src.ui.common.i18n import joined, plural, tr
from src.ui.common.live_language import HINT
from src.ui.downloads.archive_stations import (
    ArchiveStationLoader,
    StationAvailabilityLabel,
    StationComboBinding,
)
from src.ui.radio.burst_list_tab import BurstListTab
from src.ui.widgets.responsive import FlowLayout, flow_row, labelled
from src.version import APP_NAME, APP_ORG

from PySide6.QtCore import (
    QT_TRANSLATE_NOOP,
    Qt, QDate, QDateTime, QSettings, QThread, QUrl, Signal, QObject, QRunnable, Slot,
    QThreadPool, QMetaObject, Q_ARG
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QLabel, QPushButton, QComboBox, QVBoxLayout,
    QHBoxLayout, QDateEdit, QListWidget, QFileDialog, QMessageBox,
    QListWidgetItem, QProgressBar, QGroupBox, QDialog, QApplication,
    QCalendarWidget, QSpinBox, QTabWidget, QWidget, QDateTimeEdit,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox,
    QAbstractItemView, QGridLayout, QSizePolicy, QScrollArea,
    QTreeWidget, QTreeWidgetItem
)

from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

_OVERVIEW_EXPORT_FILTERS = "PNG (*.png);;PDF (*.pdf);;EPS (*.eps);;SVG (*.svg);;TIFF (*.tiff)"

# Listing the stations of a long event window reads one archive day per UTC day.
MAX_EVENT_STATION_DAYS = 7

ARCHIVE_SOURCE_SETTING_KEY = "callisto/archive_source"


def _make_settings() -> QSettings:
    """Factory kept separate so tests can redirect the settings store."""
    return QSettings(APP_ORG, APP_NAME)


def _saved_archive_source() -> str:
    return normalize_source_id(_make_settings().value(ARCHIVE_SOURCE_SETTING_KEY, DEFAULT_SOURCE_ID))


@dataclass(frozen=True)
class CallistoEventCandidate:
    station: str
    observed_at_utc: datetime
    filename: str
    url: str
    receiver_id: str

    @property
    def source_id(self) -> str:
        """The server this file was listed on, which its URL always says."""
        return source_id_for_url(self.url)


def _station_key(value: str) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _href_filename(href) -> str:
    return unquote(os.path.basename(urlsplit(str(href or "")).path))


def _candidate_matches_station(
    *,
    parsed_station: str,
    filename: str,
    selected_station: str,
) -> bool:
    selected_key = _station_key(selected_station)
    if not selected_key:
        return False
    if _station_key(parsed_station) == selected_key:
        return True
    return os.path.basename(filename).lower().startswith(str(selected_station).strip().lower() + "_")


def utc_archive_dates_for_window(start_dt: datetime, stop_dt: datetime) -> list:
    if stop_dt < start_dt:
        raise ValueError("End time must be after start time.")

    dates = []
    current = start_dt.date()
    last = stop_dt.date()
    while current <= last:
        dates.append(current)
        current = current + timedelta(days=1)
    return dates


def filter_event_candidates(
    hrefs: list[str],
    *,
    day_url: str,
    selected_stations: list[str],
    start_dt: datetime,
    stop_dt: datetime,
) -> list[CallistoEventCandidate]:
    candidates: list[CallistoEventCandidate] = []
    selected = [str(station or "").strip() for station in selected_stations if str(station or "").strip()]

    for href in hrefs:
        filename = _href_filename(href)
        try:
            station, observed_at, receiver_id = parse_callisto_archive_filename(filename)
        except ValueError:
            continue
        if observed_at < start_dt or observed_at > stop_dt:
            continue
        if not any(
            _candidate_matches_station(
                parsed_station=station,
                filename=filename,
                selected_station=selected_station,
            )
            for selected_station in selected
        ):
            continue
        candidates.append(
            CallistoEventCandidate(
                station=station,
                observed_at_utc=observed_at,
                filename=filename,
                url=urljoin(day_url, href),
                receiver_id=receiver_id,
            )
        )

    return candidates


def sort_event_candidates(candidates: list[CallistoEventCandidate]) -> list[CallistoEventCandidate]:
    seen: set[str] = set()
    unique: list[CallistoEventCandidate] = []
    for candidate in candidates:
        key = candidate.url or candidate.filename
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    unique.sort(key=lambda item: (_station_key(item.station), item.observed_at_utc, item.filename.lower()))
    return unique


def filter_spectral_overview_candidates(
    hrefs: list[str],
    *,
    day_url: str,
    station: str,
    observation_date,
) -> list[CallistoEventCandidate]:
    selected_key = _station_key(station)
    candidates: list[CallistoEventCandidate] = []
    for href in hrefs:
        filename = _href_filename(href)
        try:
            parsed_station, observed_at, receiver_id = parse_callisto_archive_filename(filename)
        except ValueError:
            continue
        if _station_key(parsed_station) != selected_key or observed_at.date() != observation_date:
            continue
        candidates.append(
            CallistoEventCandidate(
                station=parsed_station,
                observed_at_utc=observed_at,
                filename=filename,
                url=urljoin(day_url, href),
                receiver_id=receiver_id,
            )
        )
    return sort_event_candidates(candidates)


def select_spectral_overview_focus_code(
    candidates: list[CallistoEventCandidate],
    requested_focus_code: str = "",
) -> tuple[list[str], str, list[CallistoEventCandidate]]:
    groups: dict[str, list[CallistoEventCandidate]] = {}
    for candidate in candidates:
        groups.setdefault(str(candidate.receiver_id or "").strip(), []).append(candidate)
    groups.pop("", None)
    focus_codes = sorted(groups)
    if not focus_codes:
        raise ValueError("No focus codes were found for the selected station and date.")

    requested = str(requested_focus_code or "").strip()
    if requested:
        if requested not in groups:
            raise ValueError(f"Focus code '{requested}' is not available for the selected station and date.")
        selected = requested
    else:
        selected = sorted(focus_codes, key=lambda code: (-len(groups[code]), code))[0]
    return focus_codes, selected, sort_event_candidates(groups[selected])


def group_spectral_overview_candidates(
    candidates: list[CallistoEventCandidate],
) -> dict[str, list[CallistoEventCandidate]]:
    groups: dict[str, list[CallistoEventCandidate]] = {}
    for candidate in candidates:
        focus_code = str(candidate.receiver_id or "").strip()
        if focus_code:
            groups.setdefault(focus_code, []).append(candidate)
    return {
        focus_code: sort_event_candidates(groups[focus_code])
        for focus_code in sorted(groups)
    }


def _normalize_utc_datetime(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.replace(tzinfo=None)


def check_archive_server(client=None, source_id: str = DEFAULT_SOURCE_ID) -> tuple[bool, str]:
    source = archive_source(source_id)
    if source.listing_url:
        # This server refuses its directory indexes, so a root probe proves
        # nothing. The day listing that follows reports any failure itself.
        return True, ""

    session = client or build_archive_session()
    close_session = client is None

    try:
        try:
            response = session.head(source.files_url, timeout=8, allow_redirects=True)
            try:
                if response.status_code < 400:
                    return True, ""
            finally:
                response.close()
        except Exception:
            pass

        response = session.get(source.files_url, timeout=REQUEST_TIMEOUT, allow_redirects=True, stream=True)
        try:
            if response.status_code >= 400:
                return False, f"HTTP {response.status_code}"
            return True, ""
        finally:
            response.close()
    except Exception as e:
        return False, str(e)
    finally:
        if close_session:
            session.close()


# -----------------------------
# Worker: fetch list of files
# -----------------------------
class FetchWorker(QObject):
    finished = Signal(object)        # list[tuple[str, str]] OR [("__SERVER_UNREACHABLE__", msg)] etc.
    progressMax = Signal(int)        # set progress bar maximum
    progressStep = Signal(int)       # set progress bar value

    def __init__(self, date_py, station: str, source_id: str = DEFAULT_SOURCE_ID):
        super().__init__()
        self.date = date_py          # datetime.date
        self.station = station
        self.source_id = archive_source(source_id).id

    def _check_server(self, client=None) -> tuple[bool, str]:
        return check_archive_server(client, self.source_id)

    def _day_url(self) -> str:
        return day_url(self.date, self.source_id)

    def run(self):
        results: list[tuple[str, str]] = []

        with build_archive_session() as session:
            ok, msg = self._check_server(session)
            if not ok:
                results.append(("__SERVER_UNREACHABLE__", msg))
                self.finished.emit(results)
                return

            try:
                # Unreadable names stay in the list so the user can still see them.
                files = list_day(self.date, self.source_id, session, include_unparsed=True)

                self.progressMax.emit(len(files))

                station_key = self.station.strip().lower()

                for i, entry in enumerate(files, start=1):
                    # Filter by station for the whole day
                    if station_key in entry.filename.lower():
                        results.append((entry.filename, entry.download_url))

                    self.progressStep.emit(i)

            except requests.RequestException as e:
                results = [("__SERVER_UNREACHABLE__", str(e))]
            except Exception as e:
                results = [("__FETCH_ERROR__", str(e))]

        self.finished.emit(results)


class EventFetchWorker(QObject):
    finished = Signal(object)
    progressMax = Signal(int)
    progressStep = Signal(int)

    def __init__(
        self,
        start_dt: datetime,
        stop_dt: datetime,
        stations: list[str],
        source_id: str = DEFAULT_SOURCE_ID,
    ):
        super().__init__()
        self.start_dt = _normalize_utc_datetime(start_dt)
        self.stop_dt = _normalize_utc_datetime(stop_dt)
        self.stations = [str(station or "").strip() for station in stations if str(station or "").strip()]
        self.source_id = archive_source(source_id).id

    def _day_url(self, date_py) -> str:
        return day_url(date_py, self.source_id)

    def run(self):
        try:
            dates = utc_archive_dates_for_window(self.start_dt, self.stop_dt)
        except ValueError as exc:
            self.finished.emit({"error": str(exc), "candidates": [], "warnings": []})
            return

        candidates: list[CallistoEventCandidate] = []
        warnings: list[str] = []
        server = source_label(self.source_id)
        successful_days = 0

        with build_archive_session() as session:
            ok, msg = check_archive_server(session, self.source_id)
            if not ok:
                self.finished.emit(
                    {"error": tr("{server} FITS server is not responding: {error}").format(server=server, error=msg), "candidates": [], "warnings": []}
                )
                return

            self.progressMax.emit(len(dates))
            for index, date_py in enumerate(dates, start=1):
                try:
                    files = list_day(date_py, self.source_id, session)
                    candidates.extend(
                        filter_event_candidates(
                            [entry.download_url for entry in files],
                            day_url=self._day_url(date_py),
                            selected_stations=self.stations,
                            start_dt=self.start_dt,
                            stop_dt=self.stop_dt,
                        )
                    )
                    successful_days += 1
                except requests.RequestException as exc:
                    warnings.append(f"{date_py:%Y-%m-%d}: {exc}")
                except Exception as exc:
                    warnings.append(f"{date_py:%Y-%m-%d}: {exc}")
                self.progressStep.emit(index)

        if not successful_days:
            self.finished.emit(
                {
                    "error": tr("Could not read {server} for the selected window.\n\n{details}").format(
                        server=server, details="\n".join(warnings[:3])
                    ),
                    "candidates": [],
                    "warnings": warnings,
                }
            )
            return

        candidates = sort_event_candidates(candidates)
        missing_stations = [
            station
            for station in self.stations
            if not any(
                _candidate_matches_station(
                    parsed_station=candidate.station,
                    filename=candidate.filename,
                    selected_station=station,
                )
                for candidate in candidates
            )
        ]
        self.finished.emit(
            {
                "candidates": candidates,
                "warnings": warnings,
                "missing_stations": missing_stations,
            }
        )


class SpectralOverviewWorker(QObject):
    progressRange = Signal(int, int)
    progressValue = Signal(int)
    progressText = Signal(str)
    focusCodesDiscovered = Signal(object, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()
    #: Emitted just before ``failed`` when the server, not the request, is at fault.
    serverFailed = Signal(str)

    def __init__(self, date_py, station: str, focus_code: str = "", source_id: str = DEFAULT_SOURCE_ID):
        super().__init__()
        self.date = date_py
        self.station = str(station or "").strip()
        self.focus_code = str(focus_code or "").strip()
        self.source_id = archive_source(source_id).id
        self._cancel_requested = False

    @Slot()
    def request_cancel(self):
        self._cancel_requested = True

    def _is_cancelled(self) -> bool:
        return bool(self._cancel_requested)

    def _check_cancelled(self) -> None:
        if self._is_cancelled():
            raise SpectralOverviewCancelled("Spectral overview generation was cancelled.")

    def _day_url(self) -> str:
        return day_url(self.date, self.source_id)

    @Slot()
    def run(self):
        server = source_label(self.source_id)
        try:
            self._check_cancelled()
            self.progressText.emit(tr("Reading the selected day from {server}...").format(server=server))
            url_day = self._day_url()
            with build_archive_session() as session:
                ok, message = check_archive_server(session, self.source_id)
                if not ok:
                    raise ArchiveListingError(f"{server} FITS server is not responding: {message}")
                files = list_day(self.date, self.source_id, session)

                candidates = filter_spectral_overview_candidates(
                    [entry.download_url for entry in files],
                    day_url=url_day,
                    station=self.station,
                    observation_date=self.date,
                )
                if not candidates:
                    raise ValueError("No FITS files were found for the selected station on that UTC date.")

                focus_groups = group_spectral_overview_candidates(candidates)
                focus_codes = list(focus_groups)
                if not focus_codes:
                    raise ValueError("No focus codes were found for the selected station and date.")
                if self.focus_code:
                    if self.focus_code not in focus_groups:
                        raise ValueError(
                            f"Focus code '{self.focus_code}' is not available for the selected station and date."
                        )
                    selected_codes = [self.focus_code]
                else:
                    selected_codes = focus_codes
                selected = [
                    candidate
                    for focus_code in selected_codes
                    for candidate in focus_groups[focus_code]
                ]
                self.focusCodesDiscovered.emit(focus_codes, self.focus_code)
                self.progressRange.emit(0, len(selected))
                self.progressValue.emit(0)

                warnings_by_focus: dict[str, list[str]] = {focus_code: [] for focus_code in selected_codes}
                sources_by_focus: dict[str, list[SpectralOverviewSource]] = {
                    focus_code: [] for focus_code in selected_codes
                }
                with tempfile.TemporaryDirectory(prefix="callisto_spectral_overview_") as temp_dir:
                    for index, candidate in enumerate(selected, start=1):
                        self._check_cancelled()
                        self.progressText.emit(
                            tr("Downloading {filename} ({index}/{count})...").format(filename=candidate.filename, index=index, count=len(selected))
                        )
                        out_path = os.path.join(temp_dir, candidate.filename)
                        try:
                            with session.get(candidate.url, stream=True, timeout=DOWNLOAD_TIMEOUT) as response:
                                response.raise_for_status()
                                with open(out_path, "wb") as handle:
                                    for chunk in response.iter_content(chunk_size=1024 * 128):
                                        self._check_cancelled()
                                        if chunk:
                                            handle.write(chunk)
                            sources_by_focus[candidate.receiver_id].append(
                                SpectralOverviewSource(
                                    path=out_path,
                                    station=candidate.station,
                                    observed_at_utc=candidate.observed_at_utc,
                                    focus_code=candidate.receiver_id,
                                    filename=candidate.filename,
                                )
                            )
                        except SpectralOverviewCancelled:
                            raise
                        except Exception as exc:
                            warnings_by_focus[candidate.receiver_id].append(f"{candidate.filename}: {exc}")
                        self.progressValue.emit(index)

                    if not any(sources_by_focus.values()):
                        raise ArchiveListingError(
                            f"None of the selected focus-code FITS files could be downloaded from {server}."
                        )

                    self.progressRange.emit(0, 0)
                    results: list[SpectralOverviewResult] = []
                    build_errors: list[str] = []
                    for focus_index, focus_code in enumerate(selected_codes, start=1):
                        self._check_cancelled()
                        sources = sources_by_focus[focus_code]
                        if not sources:
                            build_errors.append(tr("Focus code {focus_code}: no FITS files could be downloaded.").format(focus_code=focus_code))
                            continue
                        self.progressText.emit(
                            tr("Building focus code {focus_code} ({focus_index}/{count})...").format(focus_code=focus_code, focus_index=focus_index, count=len(selected_codes))
                        )
                        try:
                            result = build_spectral_overview(
                                sources,
                                temp_dir=temp_dir,
                                cancel_check=self._is_cancelled,
                                progress_callback=self.progressText.emit,
                            )
                            results.append(
                                replace(
                                    result,
                                    total_sources=len(focus_groups[focus_code]),
                                    warnings=tuple(warnings_by_focus[focus_code]) + tuple(result.warnings),
                                )
                            )
                        except SpectralOverviewCancelled:
                            raise
                        except Exception as exc:
                            build_errors.append(tr("Focus code {focus_code}: {error}").format(focus_code=focus_code, error=exc))
                    if not results:
                        raise ValueError("\n".join(build_errors) or tr("No focus-code overview could be generated."))
                    self._check_cancelled()
                    self.finished.emit({"results": results, "errors": build_errors})
        except SpectralOverviewCancelled:
            self.cancelled.emit()
        except (ArchiveListingError, requests.RequestException) as exc:
            message = str(exc) if server in str(exc) else f"{server}: {exc}"
            self.serverFailed.emit(message)
            self.failed.emit(message)
        except Exception as exc:
            self.failed.emit(str(exc))


# -----------------------------
# Download runnable
# -----------------------------
def deliver_archive_file(
    url: str, out_path: str, filename: str = "", *, progress_cb=None
) -> bool:
    """Resolve an archive URL through the shared cache and place it at ``out_path``.

    Returns True when the bytes came from the cache instead of the network.
    """
    if progress_cb is None:
        cached_path, was_cached = callisto_cache.fetch_cached(url, filename)
    else:
        cached_path, was_cached = callisto_cache.fetch_cached(
            url, filename, progress_cb=progress_cb
        )
    if os.path.abspath(str(cached_path)) != os.path.abspath(str(out_path)):
        shutil.copy2(str(cached_path), str(out_path))
    return was_cached


class DownloadTask(QObject, QRunnable):
    done = Signal(bool, bool, str)

    def __init__(self, url: str, out_path: str, filename: str = ""):
        QObject.__init__(self)
        QRunnable.__init__(self)
        self.url = url
        self.out_path = out_path
        self.filename = filename or os.path.basename(out_path)
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        try:
            was_cached = deliver_archive_file(self.url, self.out_path, self.filename)
            self.done.emit(True, was_cached, "")
        except Exception as exc:
            self.done.emit(False, False, str(exc))


class EventDownloadTask(QObject, QRunnable):
    progress = Signal(str, float, str)
    done = Signal(str, str, bool, str)

    def __init__(self, candidate: CallistoEventCandidate, out_path: str):
        QObject.__init__(self)
        QRunnable.__init__(self)
        self.candidate = candidate
        self.out_path = out_path
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        filename = self.candidate.filename

        def report_progress(fraction, message):
            # Cache resolution precedes copying to the requested destination.
            # Only report completion after that copy has succeeded.
            fraction = max(0.0, min(0.99, float(fraction)))
            self.progress.emit(filename, fraction, str(message))

        try:
            self.progress.emit(filename, 0.0, tr("Preparing {filename}...").format(filename=filename))
            deliver_archive_file(
                self.candidate.url, self.out_path, filename,
                progress_cb=report_progress,
            )
            self.progress.emit(filename, 1.0, tr("Ready: {filename}").format(filename=filename))
            self.done.emit(filename, self.out_path, True, "")
        except Exception as exc:
            self.done.emit(filename, self.out_path, False, str(exc))


# -----------------------------
# Preview window
# -----------------------------
def _build_plotutil_preview_figure(data, freqs, times):
    data = subtract_background(data, method="plotutil_median_db")
    fig = Figure()
    ax = fig.add_subplot(111)

    if freqs is not None and times is not None and len(freqs) > 1 and len(times) > 1:
        freqs = np.array(freqs, dtype=float).ravel()
        times = np.array(times, dtype=float).ravel()

        fmin = float(np.nanmin(freqs))
        fmax = float(np.nanmax(freqs))
        tmin = float(np.nanmin(times))
        tmax = float(np.nanmax(times))

        # If freqs are descending (high -> low), row 0 should be at the top
        origin = "upper" if freqs[0] > freqs[-1] else "lower"

        extent = [tmin, tmax, fmin, fmax]
        im = ax.imshow(
            rows_for_image(data, freqs),
            aspect="auto",
            extent=extent,
            origin=origin,
            cmap="inferno",
            vmin=PLOTUTIL_DISPLAY_LIMITS[0],
            vmax=PLOTUTIL_DISPLAY_LIMITS[1],
        )

        ax.set_xlabel("Time [s]")
        ax.set_ylabel("Frequency [MHz]")
        ax.set_ylim(fmin, fmax)

    else:
        # Fallback: show channels, but keep 0 at bottom (not inverted)
        im = ax.imshow(
            data,
            aspect="auto",
            origin="lower",
            cmap="inferno",
            vmin=PLOTUTIL_DISPLAY_LIMITS[0],
            vmax=PLOTUTIL_DISPLAY_LIMITS[1],
        )
        ax.set_xlabel("Time bin")
        ax.set_ylabel("Frequency channel")
        ax.set_ylim(0.0, float(data.shape[0] - 1))

    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("Background-subtracted intensity [dB]")
    return fig, ax, cbar


_COMBINE_TAB_LABELS = {
    "time": QT_TRANSLATE_NOOP("", "Combined (time)"),
    "frequency": QT_TRANSLATE_NOOP("", "Combined (frequency)"),
    "time_frequency": QT_TRANSLATE_NOOP("", "Combined (time + frequency)"),
}


def build_preview_panels(local_files: list[tuple[str, str]]) -> tuple[list[dict], list[str]]:
    """Group downloaded files into the largest valid combinations for preview.

    ``local_files`` is a list of ``(local_path, display_name)``.  Returns the
    panel payloads plus any per-panel error messages.  Frequency merging uses
    the backend defaults; Import is the path that offers gap/overlap options.
    """
    from src.backend.radio.burst_processor import group_combinable_paths

    names = {str(path): name for path, name in local_files}
    paths = [str(path) for path, _name in local_files]

    panels: list[dict] = []
    errors: list[str] = []

    try:
        groups = group_combinable_paths(paths)
    except Exception as exc:
        errors.append(tr("Could not inspect the selection for combining: {error}").format(error=exc))
        groups = [{"paths": [path], "combine_type": None, "combined": None} for path in paths]

    for group in groups:
        group_paths = list(group.get("paths", []))
        combined = group.get("combined", None)
        combine_type = str(group.get("combine_type") or "")

        if combined is not None:
            sources = [names.get(path, os.path.basename(path)) for path in group_paths]
            notes = []
            gap_fill = str(combined.get("gap_fill") or "")
            overlap_policy = str(combined.get("overlap_policy") or "")
            gap_mask = combined.get("gap_row_mask", None)
            if gap_fill and gap_mask is not None and bool(np.any(np.asarray(gap_mask))):
                notes.append(tr("frequency gap filled ({gap_fill})").format(gap_fill=gap_fill))
            if overlap_policy and combined.get("overlap_connection_mhz", None) is not None:
                notes.append(tr("overlap resolved ({overlap_policy})").format(overlap_policy=overlap_policy))
            subtitle = tr("{count} files: {names}").format(count=len(sources), names=", ".join(sources))
            if notes:
                subtitle += "  \u2014  " + joined("; ", notes) + " " + tr("(use Import for full control)")
            panels.append(
                {
                    "title": tr(_COMBINE_TAB_LABELS.get(combine_type, QT_TRANSLATE_NOOP("", "Combined"))),
                    "subtitle": subtitle,
                    "data": combined.get("data"),
                    "freqs": combined.get("freqs"),
                    "time": combined.get("time"),
                    "combine_type": combine_type,
                }
            )
            continue

        for path in group_paths:
            name = names.get(path, os.path.basename(path))
            try:
                res = load_callisto_fits(path, memmap=False)
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                continue
            try:
                _station, observed_at, focus_code = parse_callisto_archive_filename(name)
                title = tr("Focus {focus_code}").format(focus_code=focus_code) + f" \u00b7 {observed_at:%H:%M:%S}"
            except ValueError:
                title = name
            panels.append(
                {
                    "title": title,
                    "subtitle": name,
                    "data": res.data,
                    "freqs": res.freqs,
                    "time": res.time,
                    "combine_type": None,
                }
            )

    return panels, errors


class PreviewPrepareWorker(QObject):
    """Download (or reuse cached) files and build preview panels off the GUI thread."""

    progressMax = Signal(int)
    progressStep = Signal(int)
    progressText = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, candidates: list[CallistoEventCandidate]):
        super().__init__()
        self.candidates = list(candidates or [])

    @Slot()
    def run(self):
        if not self.candidates:
            self.failed.emit(tr("No files were selected for preview."))
            return

        local_files: list[tuple[str, str]] = []
        errors: list[str] = []
        cached_count = 0

        self.progressMax.emit(len(self.candidates))
        try:
            with build_archive_session() as session:
                for index, candidate in enumerate(self.candidates, start=1):
                    self.progressText.emit(
                        tr("Preparing {filename} ({index}/{count})...").format(filename=candidate.filename, index=index, count=len(self.candidates))
                    )
                    try:
                        path, was_cached = callisto_cache.fetch_cached(
                            candidate.url, candidate.filename, session=session
                        )
                    except Exception as exc:
                        errors.append(f"{candidate.filename}: {exc}")
                        continue
                    cached_count += int(bool(was_cached))
                    local_files.append((str(path), candidate.filename))
                    self.progressStep.emit(index)
        except Exception as exc:
            self.failed.emit(str(exc))
            return

        if not local_files:
            self.failed.emit(
                tr("None of the selected files could be prepared.\n\n") + "\n".join(errors[:8])
            )
            return

        self.progressText.emit(tr("Building preview..."))
        try:
            panels, panel_errors = build_preview_panels(local_files)
        except Exception as exc:
            self.failed.emit(tr("Could not build the preview:\n{error}").format(error=exc))
            return

        errors.extend(panel_errors)
        if not panels:
            self.failed.emit(tr("No preview could be produced.\n\n") + "\n".join(errors[:8]))
            return

        try:
            callisto_cache.enforce_cache_limit()
        except Exception:
            pass

        self.finished.emit(
            {
                "panels": panels,
                "errors": errors,
                "cached_count": cached_count,
                "total": len(self.candidates),
                "source_label": source_label(self.candidates[0].source_id),
            }
        )


class PreviewWindow(QDialog):
    """Preview one or more spectrograms; the tab bar is hidden for a single panel.

    ``source_label`` names the server the files came from; the window keeps showing
    that dataset, and that name, after the downloader moves on to another server.
    """

    def __init__(self, panels: list[dict], title: str = "", parent=None, source_label: str = ""):
        super().__init__(parent)
        window_title = tr("FITS Preview: {title}").format(title=title) if title else tr("FITS Preview")
        self.setWindowTitle(window_title + f" ({source_label})" if source_label else window_title)
        fit_window_to_screen(self, 900, 600, min_width=640, min_height=480)

        self._figures: list[Figure] = []
        theme = QApplication.instance().property("theme_manager")

        self.preview_tabs = QTabWidget(self)
        for panel in panels:
            page = QWidget(self)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            page_layout.setSpacing(4)

            subtitle = str(panel.get("subtitle") or "")
            if subtitle:
                caption = QLabel(subtitle, page)
                caption.setObjectName("DownloaderStatusLabel")
                caption.setWordWrap(True)
                page_layout.addWidget(caption)

            fig, ax, cbar = _build_plotutil_preview_figure(
                panel.get("data"), panel.get("freqs"), panel.get("time")
            )
            if theme:
                theme.apply_mpl(fig, ax, cbar)
            self._figures.append(fig)
            page_layout.addWidget(FigureCanvas(fig))

            self.preview_tabs.addTab(page, str(panel.get("title") or tr("Preview")))

        self.preview_tabs.tabBar().setVisible(self.preview_tabs.count() > 1)

        layout = QVBoxLayout()
        layout.addWidget(self.preview_tabs)
        self.setLayout(layout)

        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowCloseButtonHint)
        self.setWindowModality(Qt.NonModal)
        self.setAttribute(Qt.WA_DeleteOnClose)


class DownloaderCalendarWidget(QCalendarWidget):
    def __init__(self, configure_hook, parent=None):
        super().__init__(parent)
        self._configure_hook = configure_hook

    def showEvent(self, event):
        super().showEvent(event)
        if callable(self._configure_hook):
            self._configure_hook(self)


class SpectralOverviewScrollArea(QScrollArea):
    """Fit overview width to the viewport while preserving readable panel height."""

    _FIGURE_HEIGHT_TO_WIDTH = SPECTRAL_OVERVIEW_FIGURE_SIZE[1] / SPECTRAL_OVERVIEW_FIGURE_SIZE[0]
    _MINIMUM_PREVIEW_HEIGHT = 650

    def __init__(self, parent=None):
        super().__init__(parent)
        self._overview_canvas: FigureCanvas | None = None
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def set_overview_canvas(self, canvas: FigureCanvas) -> None:
        self._overview_canvas = canvas
        canvas.setMinimumWidth(0)
        canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setWidget(canvas)
        self._sync_canvas_height()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_canvas_height()

    def _sync_canvas_height(self) -> None:
        if self._overview_canvas is None:
            return
        viewport_width = max(1, self.viewport().width())
        target_height = max(
            self._MINIMUM_PREVIEW_HEIGHT,
            int(round(viewport_width * self._FIGURE_HEIGHT_TO_WIDTH)),
        )
        self._overview_canvas.setMinimumHeight(target_height)


# -----------------------------
# Main downloader dialog
# -----------------------------
class CallistoDownloaderApp(QDialog):
    import_request = Signal(list)   # list of URLs
    comparison_request = Signal(list)   # list of URLs or local FITS paths
    import_success = Signal()
    #: A day, a file or a burst was selected: (UTC datetime, label, source),
    #: source "downloader" or "burst_list". Drives the main window's
    #: geomagnetic response while this dialog is open.
    event_time_selected = Signal(object, str, str)

    _OVERVIEW_READY_TEXT = (
        QT_TRANSLATE_NOOP("", "Select a station and UTC date, then generate full-day Plotutil median-dB overviews "
           "for every available focus code.")
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_files: list[str] = []
        self.file_url_map: dict[str, str] = {}
        self.threadpool = QThreadPool.globalInstance()

        self._fetch_thread: QThread | None = None
        self._fetch_worker: FetchWorker | None = None

        self._download_total = 0
        self._download_done = 0
        self._download_cached = 0
        self._download_failures: list[str] = []

        self._file_tree_updating = False
        self._preview_thread: QThread | None = None
        self._preview_worker: PreviewPrepareWorker | None = None
        self._preview_windows: list[PreviewWindow] = []

        self._event_fetch_thread: QThread | None = None
        self._event_fetch_worker: EventFetchWorker | None = None
        self._event_candidates: list[CallistoEventCandidate] = []
        self._event_download_total = 0
        self._event_download_done = 0
        self._event_download_success_paths: list[str] = []
        self._event_download_failures: list[str] = []

        self._overview_thread: QThread | None = None
        self._overview_worker: SpectralOverviewWorker | None = None
        self._overview_result: SpectralOverviewResult | None = None
        self._overview_figure: Figure | None = None
        self._overview_results: dict[str, SpectralOverviewResult] = {}
        self._overview_figures: dict[str, Figure] = {}
        self._overview_canvases: dict[str, FigureCanvas] = {}
        self._overview_close_after_finish = False
        self._burst_pending_result = None

        # Station pickers list what the archive holds for the chosen dates.
        # Event stations the user checked stay checked on later windows.
        self._event_checked_station_keys: set[str] = set()
        self._event_station_days: tuple | None = None
        self._event_station_list_updating = False
        self._event_prune_checked_stations = False

        # Restored first: the tabs look up their stations as they are built.
        self._archive_source_id = _saved_archive_source()
        self._server_retry = None

        self.setWindowTitle(tr("e-CALLISTO FITS Downloader"))
        self.setObjectName("CallistoDownloaderDialog")

        self.init_ui()
        self._fit_to_available_screen()
        self._connect_theme_updates()

    def date_time_state(self) -> dict[str, object]:
        """Return the observation dates/times that should survive a reopen."""
        return {
            "active_tab": int(self.tabs.currentIndex()),
            "archive_source": self._archive_source_id,
            "single_station_date": self.date_edit.date(),
            "event_start_utc": self.event_start_dt_edit.dateTime(),
            "event_stop_utc": self.event_stop_dt_edit.dateTime(),
            "overview_date": self.overview_date_edit.date(),
            **self.burst_list_tab.date_time_state(),
        }

    def restore_date_time_state(self, state: dict[str, object] | None) -> None:
        """Restore a state returned by :meth:`date_time_state`."""
        if not isinstance(state, dict):
            return
        if "archive_source" in state:
            self.set_archive_source(normalize_source_id(state.get("archive_source")))
        self.burst_list_tab.restore_date_time_state(state)

        single_date = state.get("single_station_date")
        if isinstance(single_date, QDate) and single_date.isValid():
            self.date_edit.setDate(single_date)

        event_start = state.get("event_start_utc")
        if isinstance(event_start, QDateTime) and event_start.isValid():
            self.event_start_dt_edit.setDateTime(event_start)

        event_stop = state.get("event_stop_utc")
        if isinstance(event_stop, QDateTime) and event_stop.isValid():
            self.event_stop_dt_edit.setDateTime(event_stop)

        overview_date = state.get("overview_date")
        if isinstance(overview_date, QDate) and overview_date.isValid():
            self.overview_date_edit.setDate(overview_date)

        try:
            tab_index = int(state.get("active_tab", 0))
        except (TypeError, ValueError):
            tab_index = 0
        if 0 <= tab_index < self.tabs.count():
            self.tabs.setCurrentIndex(tab_index)

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        server_picker, server_failure_row = self._build_server_row()

        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("DownloaderTabs")
        self.tabs.setDocumentMode(True)
        # The server applies to every tab, so it sits beside them; its failures
        # get a line of their own, which takes no room while there is none.
        self.tabs.setCornerWidget(server_picker, Qt.TopRightCorner)
        self.tabs.addTab(self._build_single_station_tab(), tr("Single Station"))
        self.tabs.addTab(self._build_event_tab(), tr("Multi-Station Event"))
        self.tabs.addTab(self._build_spectral_overview_tab(), tr("Spectral Overview"))
        self.burst_list_tab = BurstListTab(parent=self, source_id=self._archive_source_id)
        self.burst_list_tab.import_request.connect(self.import_request.emit)
        self.burst_list_tab.server_failed.connect(self._report_server_failure)
        self.burst_list_tab.event_time_selected.connect(
            lambda when, label: self.event_time_selected.emit(when, label, "burst_list")
        )
        self.burst_list_tab.comparison_request.connect(self._compare_burst_files)
        self.burst_list_tab.cache_changed.connect(self._update_cache_size_label)
        self.burst_list_tab.busy_changed.connect(self._set_burst_running)
        self.burst_list_tab.idle.connect(self._burst_work_finished)
        self.tabs.addTab(self.burst_list_tab, tr("Burst List"))
        layout.addWidget(server_failure_row)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(self._build_cache_footer())
        self.setLayout(layout)
        self._apply_downloader_style()

    # -----------------------------
    # FITS server selection
    # -----------------------------
    def _build_server_row(self) -> tuple[QWidget, QWidget]:
        """The server picker, and the line that reports a server's failure."""
        self.server_combo = QComboBox(self)
        self.server_combo.setObjectName("DownloaderServerCombo")
        self.server_combo.setToolTip(
            tr("The server all four tabs search and download FITS files from. "
               "It cannot be changed while a search or download is running.")
        )
        for source in ARCHIVE_SOURCES:
            self.server_combo.addItem(source.label, source.id)
        self.server_combo.setCurrentIndex(self.server_combo.findData(self._archive_source_id))
        self.server_combo.currentIndexChanged.connect(self._on_server_selected)

        self.server_failure_label = QLabel("", self)
        self.server_failure_label.setObjectName("DownloaderStatusLabel")
        self.server_failure_label.setTextFormat(Qt.PlainText)
        self.server_failure_label.setWordWrap(True)
        self.server_failure_label.setVisible(False)
        self.server_retry_btn = QPushButton(tr("Retry"), self)
        self.server_retry_btn.setVisible(False)
        self.server_retry_btn.clicked.connect(self._retry_after_server_failure)

        picker = labelled(tr("Server:"), self.server_combo, self)
        failure_row = QWidget(self)
        row = QHBoxLayout(failure_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.server_failure_label, 1)
        row.addWidget(self.server_retry_btn)
        return picker, failure_row

    def archive_source_id(self) -> str:
        return self._archive_source_id

    def _server_label(self) -> str:
        return source_label(self._archive_source_id)

    def set_archive_source(self, source_id: str) -> None:
        """Select a server as the user would; refused while its work is running."""
        self.server_combo.setCurrentIndex(self.server_combo.findData(archive_source(source_id).id))

    @Slot(int)
    def _on_server_selected(self, index: int) -> None:
        source_id = self.server_combo.itemData(index)
        if source_id == self._archive_source_id:
            return
        if self._archive_work_active():
            self.server_combo.blockSignals(True)
            self.server_combo.setCurrentIndex(self.server_combo.findData(self._archive_source_id))
            self.server_combo.blockSignals(False)
            return

        self._archive_source_id = source_id
        settings = _make_settings()
        settings.setValue(ARCHIVE_SOURCE_SETTING_KEY, source_id)
        settings.sync()

        self._clear_server_failure()
        self._clear_results_of_previous_server()
        # Dates and time windows stay. Nothing is searched until the user asks.
        self.single_station_binding.remember_current()
        self.overview_station_binding.remember_current()
        self._event_prune_checked_stations = True
        for loader in (self.single_station_loader, self.event_station_loader, self.overview_station_loader):
            loader.set_source(source_id)
        self.burst_list_tab.set_archive_source(source_id)

    def _clear_results_of_previous_server(self) -> None:
        self.file_tree.clear()
        self.file_url_map.clear()
        self.selected_files.clear()
        self.status_label.setText("")

        self._event_candidates = []
        self.event_results_table.setRowCount(0)
        self._sync_event_actions()
        self.event_status_label.setText(tr("Select stations and a UTC event time window."))

        self._clear_overview_previews()
        self._add_overview_placeholder()
        self._reset_overview_focus_selector()
        self.overview_export_btn.setEnabled(False)
        self.overview_status_label.setText(tr(self._OVERVIEW_READY_TEXT))
        self.overview_status_label.setToolTip("")

    def _archive_work_active(self) -> bool:
        """True while a search, download, preview or overview is using the server."""
        if self.burst_list_tab.is_busy():
            return True
        for thread in (self._fetch_thread, self._preview_thread, self._event_fetch_thread, self._overview_thread):
            if thread is not None:
                return True
        return (
            self._download_total > self._download_done
            or self._event_download_total > self._event_download_done
        )

    def _sync_server_selector(self) -> None:
        self.server_combo.setEnabled(not self._archive_work_active())

    def _release_worker_thread(self, thread_attribute: str, worker_attribute: str) -> None:
        """Free a finished worker and its thread from a ``QThread.finished`` slot.

        finished() is emitted while the OS thread is still winding down, so join it
        first, and free the worker here rather than through its own deleteLater:
        two racing destructions of one wrapper hang or crash (see
        ``BurstListTab._worker_finished``).
        """
        thread = getattr(self, thread_attribute)
        if thread is not None:
            thread.wait()
        setattr(self, thread_attribute, None)
        setattr(self, worker_attribute, None)
        if thread is not None:
            thread.deleteLater()
        self._sync_server_selector()

    @Slot(str, object)
    def _report_server_failure(self, message: str, retry) -> None:
        """Offer to repeat what failed. The server stays selected; the user may change it."""
        text = str(message or "").strip()
        self._server_retry = retry
        self.server_failure_label.setText(text.splitlines()[0] if text else tr("{server_label} failed.").format(server_label=self._server_label()))
        self.server_failure_label.setToolTip(text)
        self.server_failure_label.setVisible(True)
        self.server_retry_btn.setVisible(True)

    def _clear_server_failure(self) -> None:
        self._server_retry = None
        self.server_failure_label.clear()
        self.server_failure_label.setToolTip("")
        self.server_failure_label.setVisible(False)
        self.server_retry_btn.setVisible(False)

    @Slot()
    def _retry_after_server_failure(self) -> None:
        retry = self._server_retry
        if retry is None or self._archive_work_active():
            return
        self._clear_server_failure()
        retry()

    def _build_cache_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)

        self.cache_size_label = QLabel(tr("Cache: 0 B"), self)
        self.cache_size_label.setObjectName("DownloaderStatusLabel")
        self.cache_size_label.setToolTip(
            tr("Downloaded FITS files are kept here and reused by Preview, Import, "
               "Compare and Download.")
        )

        self.open_cache_btn = QPushButton(tr("Open Cache Folder"), self)
        self.open_cache_btn.clicked.connect(self.open_cache_folder)
        self.clear_cache_btn = QPushButton(tr("Clear Cache"), self)
        self.clear_cache_btn.clicked.connect(self.clear_cache)

        row.addWidget(self.cache_size_label)
        row.addStretch(1)
        row.addWidget(self.open_cache_btn)
        row.addWidget(self.clear_cache_btn)

        self._update_cache_size_label()
        return row

    def _fit_to_available_screen(self) -> None:
        screen = screen_for_widget(self)
        if screen is None:
            self.setMinimumSize(640, 480)
            self.resize(1200, 800)
            return

        available = screen.availableGeometry()
        width = min(1540, int(available.width() * 0.94))
        height = min(980, int(available.height() * 0.90))
        self.setMinimumSize(min(640, width), min(480, height))
        self.resize(width, height)
        self.move(
            available.x() + max(0, (available.width() - width) // 2),
            available.y() + max(0, (available.height() - height) // 2),
        )

    @staticmethod
    def _configure_overview_canvas(canvas: FigureCanvas, scroll: SpectralOverviewScrollArea) -> None:
        scroll.set_overview_canvas(canvas)

    def _connect_theme_updates(self) -> None:
        app = QApplication.instance()
        theme = app.property("theme_manager") if app is not None else None
        if theme is None:
            return
        try:
            theme.themeChanged.connect(lambda _dark: self._apply_downloader_style())
        except Exception:
            pass
        try:
            theme.viewModeChanged.connect(lambda _mode: self._apply_downloader_style())
        except Exception:
            pass

    def _apply_downloader_style(self) -> None:
        app = QApplication.instance()
        theme = app.property("theme_manager") if app is not None else None
        view_mode = ""
        dark = False
        if theme is not None:
            try:
                view_mode = str(theme.view_mode()).lower()
            except Exception:
                view_mode = ""
            try:
                dark = bool(theme.is_dark())
            except Exception:
                dark = False
        if view_mode and view_mode != "modern":
            self.setStyleSheet("")
            return

        if dark:
            page_bg = "#0f151e"
            surface_bg = "#171f2b"
            surface_alt = "#202b3b"
            input_bg = "#121a25"
            border = "#314055"
            text = "#e8eef8"
            muted = "#9db0c9"
            hover = "#29364a"
            accent = "#4ea3ff"
            accent_pressed = "#7dbbff"
            on_accent = "#0b1622"
            accent_soft = "#1f3650"
        else:
            page_bg = "#f4f7fc"
            surface_bg = "#ffffff"
            surface_alt = "#f5f9ff"
            input_bg = "#ffffff"
            border = "#d3dcea"
            text = "#202a36"
            muted = "#61758f"
            hover = "#ecf3ff"
            accent = "#146fda"
            accent_pressed = "#0f5fba"
            on_accent = "#ffffff"
            accent_soft = "#e8f2ff"

        self.setStyleSheet(
            f"""
            QDialog#CallistoDownloaderDialog {{
                background: {page_bg};
            }}
            QTabWidget#DownloaderTabs::pane {{
                border: none;
                background: transparent;
                top: 6px;
            }}
            QTabWidget#DownloaderTabs QTabBar {{
                qproperty-drawBase: 0;
            }}
            QTabWidget#DownloaderTabs QTabBar::tab {{
                min-height: 22px;
                min-width: 96px;
                padding: 4px 14px;
                margin-right: 5px;
                border: 1px solid {border};
                border-radius: 8px;
                background: {surface_bg};
                color: {muted};
                font-weight: 600;
            }}
            QTabWidget#DownloaderTabs QTabBar::tab:hover {{
                background: {hover};
                color: {text};
            }}
            QTabWidget#DownloaderTabs QTabBar::tab:selected {{
                background: {accent_soft};
                border-color: {accent};
                color: {text};
            }}
            QWidget#DownloaderTabPage {{
                background: transparent;
            }}
            QGroupBox#DownloaderSection {{
                background: {surface_bg};
                border: 1px solid {border};
                border-radius: 8px;
                margin-top: 11px;
                padding: 6px;
                font-weight: 600;
            }}
            QGroupBox#DownloaderSection::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: {muted};
            }}
            QListWidget#EventStationList,
            QTreeWidget#DownloaderFileTree,
            QTableWidget#EventResultsTable {{
                background: {input_bg};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 5px;
            }}
            QTableWidget#EventResultsTable::item {{
                padding: 5px;
            }}
            QPushButton#PrimaryDownloaderButton {{
                background: {accent};
                border-color: {accent};
                color: {on_accent};
                font-weight: 600;
            }}
            QPushButton#PrimaryDownloaderButton:hover {{
                background: {accent_pressed};
                border-color: {accent_pressed};
            }}
            QPushButton#PrimaryDownloaderButton:disabled {{
                background: {surface_alt};
                border-color: {border};
                color: {muted};
            }}
            QLabel#DownloaderStatusLabel {{
                color: {muted};
                padding: 2px 4px;
            }}
            QCheckBox#AutoOpenComparison {{
                color: {text};
            }}
            """
        )

    def _build_single_station_tab(self) -> QWidget:
        page = QWidget(self)
        page.setObjectName("DownloaderTabPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)

        # ---- Parameters
        param_group = QGroupBox(tr("Observation Parameters"))
        param_group.setObjectName("DownloaderSection")

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setMinimumWidth(max(140, self.date_edit.sizeHint().width()))
        self.calendar_popup = DownloaderCalendarWidget(self._configure_calendar_popup, self)
        self.date_edit.setCalendarWidget(self.calendar_popup)
        self._configure_calendar_popup(self.calendar_popup)

        self.station_dropdown = self._new_station_combo()
        self.single_station_loader = ArchiveStationLoader(self, source_id=self._archive_source_id)
        self.single_station_binding = StationComboBinding(self.station_dropdown, self.single_station_loader)
        self.single_station_status = StationAvailabilityLabel(self.single_station_loader, page)
        self.date_edit.dateChanged.connect(self._request_single_stations)
        self.date_edit.dateChanged.connect(self._emit_day_selected)

        self.show_button = QPushButton(tr("Show Available FITS"))
        self.show_button.setObjectName("PrimaryDownloaderButton")
        self.show_button.clicked.connect(self.show_available_fits)

        param_column = QVBoxLayout()
        param_column.setSpacing(4)
        param_column.addWidget(
            flow_row(
                labelled(tr("Date:"), self.date_edit),
                labelled(tr("Station:"), self.station_dropdown),
                self.show_button,
                spacing=12,
            )
        )
        param_column.addWidget(self.single_station_status)
        param_group.setLayout(param_column)
        self._request_single_stations()

        # ---- File list, grouped by focus code
        file_group = QGroupBox(tr("Available FITS Files (Whole Day, grouped by focus code)"))
        file_group.setObjectName("DownloaderSection")
        file_layout = QVBoxLayout()
        self.file_tree = QTreeWidget()
        self.file_tree.setObjectName("DownloaderFileTree")
        self.file_tree.setColumnCount(2)
        self.file_tree.setHeaderLabels([tr("File"), tr("UTC Time")])
        self.file_tree.setRootIsDecorated(True)
        self.file_tree.setUniformRowHeights(True)
        self.file_tree.header().setStretchLastSection(False)
        self.file_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.file_tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.file_tree.itemChanged.connect(self._on_file_tree_item_changed)
        self.file_tree.currentItemChanged.connect(self._emit_file_selected)
        self.file_tree.setMinimumHeight(90)
        file_layout.addWidget(self.file_tree, 1)
        file_group.setLayout(file_layout)

        # ---- Actions on the files ticked above, in the same card

        self.select_all_btn = QPushButton(tr("Select All"))
        self.deselect_all_btn = QPushButton(tr("Deselect All"))
        self.download_btn = QPushButton(tr("Download Selected"))
        self.preview_btn = QPushButton(tr("Preview Selected"))
        self.compare_button = QPushButton(tr("Compare"))
        self.import_button = QPushButton(tr("Import"))

        self.select_all_btn.clicked.connect(self.select_all_files)
        self.deselect_all_btn.clicked.connect(self.deselect_all_files)
        self.download_btn.clicked.connect(self.download_selected_files)
        self.preview_btn.clicked.connect(self.preview_selected_files)
        self.compare_button.clicked.connect(self.handle_compare)
        self.import_button.clicked.connect(self.handle_import)

        self.import_button.setObjectName("PrimaryDownloaderButton")
        file_layout.addWidget(
            flow_row(
                self.select_all_btn, self.deselect_all_btn, self.preview_btn,
                self.download_btn, self.compare_button, self.import_button,
            )
        )

        # ---- Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)

        self.status_label = QLabel("", page)
        self.status_label.setObjectName("DownloaderStatusLabel")
        self.status_label.setWordWrap(True)

        layout.addWidget(param_group)
        layout.addWidget(file_group, 1)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status_label)
        return page

    def _build_event_tab(self) -> QWidget:
        page = QWidget(self)
        page.setObjectName("DownloaderTabPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)

        station_group = QGroupBox(tr("Stations"))
        station_group.setObjectName("DownloaderSection")
        station_group.setMinimumWidth(210)
        station_group.setMaximumWidth(340)
        station_layout = QVBoxLayout(station_group)
        station_layout.setSpacing(8)
        self.event_station_filter = QLineEdit(self)
        self.event_station_filter.setPlaceholderText(tr("Filter stations"))
        self.event_station_filter.textChanged.connect(self._filter_event_stations)
        self.event_station_list = QListWidget(self)
        self.event_station_list.setObjectName("EventStationList")
        self.event_station_list.setMinimumHeight(110)
        self.event_station_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.event_station_list.itemChanged.connect(self._on_event_station_item_changed)
        self.event_station_loader = ArchiveStationLoader(self, source_id=self._archive_source_id)
        self.event_station_status = StationAvailabilityLabel(self.event_station_loader, station_group)
        self.event_station_loader.loading.connect(self._on_event_stations_loading)
        self.event_station_loader.loaded.connect(self._on_event_stations_loaded)
        station_button_row = QHBoxLayout()
        station_button_row.setSpacing(8)
        self.event_select_all_stations_btn = QPushButton(tr("Select All"))
        self.event_clear_stations_btn = QPushButton(tr("Clear"))
        self.event_select_all_stations_btn.clicked.connect(self.select_all_event_stations)
        self.event_clear_stations_btn.clicked.connect(self.clear_event_stations)
        station_button_row.addWidget(self.event_select_all_stations_btn)
        station_button_row.addWidget(self.event_clear_stations_btn)
        station_layout.addWidget(self.event_station_filter)
        station_layout.addWidget(self.event_station_status)
        station_layout.addWidget(self.event_station_list)
        station_layout.addLayout(station_button_row)

        window_group = QGroupBox(tr("Event Window"))
        window_group.setObjectName("DownloaderSection")
        window_layout = FlowLayout(window_group, spacing=8)
        now = QDateTime.currentDateTimeUtc()
        self.event_start_dt_edit = QDateTimeEdit(now.addSecs(-3600), self)
        self.event_stop_dt_edit = QDateTimeEdit(now, self)
        for edit in (self.event_start_dt_edit, self.event_stop_dt_edit):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
            edit.setMinimumWidth(190)
            edit.dateTimeChanged.connect(self._request_event_stations)
        self.event_search_btn = QPushButton(tr("Search Matching FITS"))
        self.event_search_btn.setObjectName("PrimaryDownloaderButton")
        self.event_search_btn.clicked.connect(self.search_event_fits)
        window_layout.addWidget(labelled(tr("Start (UTC):"), self.event_start_dt_edit))
        window_layout.addWidget(labelled(tr("Stop (UTC):"), self.event_stop_dt_edit))
        window_layout.addWidget(self.event_search_btn)

        results_group = QGroupBox(tr("Matching FITS Files"))
        results_group.setObjectName("DownloaderSection")
        results_layout = QVBoxLayout(results_group)
        self.event_results_table = QTableWidget(0, 5, self)
        self.event_results_table.setObjectName("EventResultsTable")
        self.event_results_table.setHorizontalHeaderLabels(["", tr("Station"), tr("UTC Time"), tr("Filename"), tr("Receiver")])
        self.event_results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.event_results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.event_results_table.setAlternatingRowColors(True)
        self.event_results_table.setShowGrid(False)
        self.event_results_table.setWordWrap(False)
        self.event_results_table.verticalHeader().setVisible(False)
        self.event_results_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.event_results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.event_results_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.event_results_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.event_results_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.event_results_table.setMinimumHeight(90)
        results_layout.addWidget(self.event_results_table, 1)

        self.event_select_all_results_btn = QPushButton(tr("Select All"))
        self.event_clear_results_btn = QPushButton(tr("Clear Selection"))
        self.event_download_btn = QPushButton(tr("Download Selected"))
        self.event_import_btn = QPushButton(tr("Import"))
        self.event_import_btn.setObjectName("PrimaryDownloaderButton")
        self.event_compare_btn = QPushButton(tr("Compare"))
        self.event_select_all_results_btn.clicked.connect(self.select_all_event_results)
        self.event_clear_results_btn.clicked.connect(self.clear_event_results_selection)
        self.event_download_btn.clicked.connect(self.download_selected_event_files)
        self.event_import_btn.clicked.connect(self.import_selected_event_files)
        self.event_compare_btn.clicked.connect(self.compare_selected_event_files)
        results_layout.addWidget(
            flow_row(
                self.event_select_all_results_btn, self.event_clear_results_btn, self.event_download_btn,
                self.event_compare_btn, self.event_import_btn,
            )
        )

        self.event_progress_bar = QProgressBar(self)
        self.event_progress_bar.setVisible(False)
        self.event_status_label = QLabel(tr("Select stations and a UTC event time window."), self)
        self.event_status_label.setObjectName("DownloaderStatusLabel")
        self.event_status_label.setWordWrap(True)

        right_panel = QWidget(self)
        right_panel.setObjectName("DownloaderWorkflowPanel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addWidget(window_group, 0)
        right_layout.addWidget(results_group, 1)
        right_layout.addWidget(self.event_progress_bar, 0)
        right_layout.addWidget(self.event_status_label, 0)

        content_row = QHBoxLayout()
        content_row.setSpacing(10)
        content_row.addWidget(station_group, 0)
        content_row.addWidget(right_panel, 1)
        layout.addLayout(content_row, 1)
        self._sync_event_actions()
        self._request_event_stations()
        return page

    def _build_spectral_overview_tab(self) -> QWidget:
        page = QWidget(self)
        page.setObjectName("DownloaderTabPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)

        controls_group = QGroupBox(tr("Full-Day Spectral Overview"))
        controls_group.setObjectName("DownloaderSection")
        controls_layout = QVBoxLayout(controls_group)
        controls_layout.setSpacing(6)

        self.overview_date_edit = QDateEdit(QDate.currentDate(), self)
        self.overview_date_edit.setCalendarPopup(True)
        self.overview_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.overview_date_edit.setMinimumWidth(128)
        self.overview_calendar_popup = DownloaderCalendarWidget(self._configure_calendar_popup, self)
        self.overview_date_edit.setCalendarWidget(self.overview_calendar_popup)
        self._configure_calendar_popup(self.overview_calendar_popup)

        self.overview_station_dropdown = self._new_station_combo()
        self.overview_station_dropdown.setMinimumWidth(180)
        self.overview_station_loader = ArchiveStationLoader(self, source_id=self._archive_source_id)
        self.overview_station_binding = StationComboBinding(self.overview_station_dropdown, self.overview_station_loader)
        self.overview_station_status = StationAvailabilityLabel(self.overview_station_loader, controls_group)
        self.overview_date_edit.dateChanged.connect(self._request_overview_stations)

        self.overview_focus_combo = QComboBox(self)
        self.overview_focus_combo.addItem(tr("All available focus codes"), "")
        self.overview_focus_combo.setMinimumWidth(180)
        self.overview_date_edit.dateChanged.connect(self._reset_overview_focus_selector)
        self.overview_station_dropdown.currentTextChanged.connect(self._reset_overview_focus_selector)

        self.overview_generate_btn = QPushButton(tr("Generate Overview"), self)
        self.overview_generate_btn.setObjectName("PrimaryDownloaderButton")
        self.overview_cancel_btn = QPushButton(tr("Cancel"), self)
        self.overview_export_btn = QPushButton(tr("Export..."), self)
        self.overview_cancel_btn.setEnabled(False)
        self.overview_export_btn.setEnabled(False)
        self.overview_generate_btn.clicked.connect(self.generate_spectral_overview)
        self.overview_cancel_btn.clicked.connect(self.cancel_spectral_overview)
        self.overview_export_btn.clicked.connect(self.export_spectral_overview)

        controls_layout.addWidget(
            flow_row(
                labelled(tr("Date (UTC):"), self.overview_date_edit),
                labelled(tr("Station:"), self.overview_station_dropdown),
                labelled(tr("Focus code:"), self.overview_focus_combo),
                self.overview_generate_btn,
                self.overview_cancel_btn,
                self.overview_export_btn,
                spacing=8,
            )
        )
        controls_layout.addWidget(self.overview_station_status)

        self.overview_progress_bar = QProgressBar(self)
        self.overview_progress_bar.setVisible(False)
        self.overview_status_label = QLabel(tr(self._OVERVIEW_READY_TEXT), self)
        self.overview_status_label.setObjectName("DownloaderStatusLabel")
        self.overview_status_label.setWordWrap(True)
        controls_layout.addWidget(self.overview_progress_bar)
        controls_layout.addWidget(self.overview_status_label)

        plot_group = QGroupBox(tr("Overview Preview"))
        plot_group.setObjectName("DownloaderSection")
        plot_layout = QVBoxLayout(plot_group)
        self.overview_preview_tabs = QTabWidget(self)
        self.overview_preview_tabs.currentChanged.connect(self._on_overview_preview_tab_changed)
        self._add_overview_placeholder()
        plot_layout.addWidget(self.overview_preview_tabs)

        layout.addWidget(controls_group, 0)
        layout.addWidget(plot_group, 1)
        self._request_overview_stations()
        return page

    def _add_overview_placeholder(self) -> None:
        placeholder = Figure(figsize=(12, 8), facecolor="white")
        placeholder_ax = placeholder.add_subplot(111)
        placeholder_ax.axis("off")
        placeholder_ax.text(
            0.5,
            0.9,
            tr("Generated spectral overview will appear here."),
            ha="center",
            va="center",
            color="#737b84",
            gid=HINT,
        )
        self.overview_canvas = FigureCanvas(placeholder)
        self.overview_plot_scroll = SpectralOverviewScrollArea(self)
        self._configure_overview_canvas(self.overview_canvas, self.overview_plot_scroll)
        self.overview_preview_tabs.addTab(self.overview_plot_scroll, tr("Preview"))

    def _configure_calendar_popup(self, calendar: QCalendarWidget):
        year_edit = calendar.findChild(QSpinBox, "qt_calendar_yearedit")
        if year_edit is None:
            return

        year_edit.setMinimumWidth(96)
        year_edit.setMaximumWidth(96)
        year_edit.setMinimumHeight(34)
        year_edit.setAlignment(Qt.AlignCenter)
        year_edit.setStyleSheet(
            """
            QSpinBox {
                padding: 0px 22px 0px 4px;
            }
            QSpinBox::up-button,
            QSpinBox::down-button {
                width: 20px;
            }
            QSpinBox::up-button {
                height: 16px;
            }
            QSpinBox::down-button {
                height: 16px;
            }
            QSpinBox::up-arrow,
            QSpinBox::down-arrow {
                width: 10px;
                height: 10px;
            }
            """
        )
        year_edit.setMinimumHeight(34)

        line_edit = year_edit.lineEdit()
        if line_edit is not None:
            line_edit.setAlignment(Qt.AlignCenter)
            line_edit.setMinimumWidth(60)
            line_edit.setStyleSheet("border: none; background: transparent; padding: 0px 2px 0px 0px;")

    # -----------------------------
    # Archive station pickers
    # -----------------------------
    def _new_station_combo(self) -> QComboBox:
        combo = QComboBox(self)
        # Keep the width of a long station name while the list is still loading.
        combo.setMinimumContentsLength(22)
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        return combo

    def _warn_no_station(self, status: StationAvailabilityLabel) -> None:
        QMessageBox.information(
            self, tr("No Station"), tr("No station is selected. {summary}").format(summary=status.summary()).strip()
        )

    def _request_single_stations(self, *_args) -> None:
        self.single_station_loader.request([self.date_edit.date().toPython()])

    def _request_overview_stations(self, *_args) -> None:
        self.overview_station_loader.request([self.overview_date_edit.date().toPython()])

    def _request_event_stations(self, *_args) -> None:
        try:
            days = utc_archive_dates_for_window(
                self._event_datetime_from_edit(self.event_start_dt_edit),
                self._event_datetime_from_edit(self.event_stop_dt_edit),
            )
        except ValueError:
            self._clear_event_station_days(tr("Stop time is before start time."))
            return
        if len(days) > MAX_EVENT_STATION_DAYS:
            self._clear_event_station_days(
                tr("The window spans {count} UTC days. Narrow it to {max_event_station_days} days or fewer to "
                   "list its stations.").format(count=len(days), max_event_station_days=MAX_EVENT_STATION_DAYS)
            )
            return
        days = tuple(days)
        if days != self._event_station_days:
            self._event_station_days = days
            self.event_station_loader.request(days)

    def _clear_event_station_days(self, message: str) -> None:
        self._event_station_days = None
        self.event_station_loader.cancel()
        self._fill_event_station_list([])
        self.event_station_status.show_message(message)

    @Slot()
    def _on_event_stations_loading(self):
        self._fill_event_station_list([])

    @Slot(object)
    def _on_event_stations_loaded(self, stations):
        if self._event_prune_checked_stations:
            # After a server change, only checked stations it also has stay checked.
            self._event_prune_checked_stations = False
            self._event_checked_station_keys &= {_station_key(station) for station in stations}
        self._fill_event_station_list(stations)

    def _fill_event_station_list(self, stations) -> None:
        self._event_station_list_updating = True
        try:
            self.event_station_list.clear()
            for station in stations:
                item = QListWidgetItem(station)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                checked = _station_key(station) in self._event_checked_station_keys
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
                self.event_station_list.addItem(item)
        finally:
            self._event_station_list_updating = False
        self._filter_event_stations(self.event_station_filter.text())

    @Slot(QListWidgetItem)
    def _on_event_station_item_changed(self, item: QListWidgetItem):
        if self._event_station_list_updating:
            return
        key = _station_key(item.text())
        if item.checkState() == Qt.Checked:
            self._event_checked_station_keys.add(key)
        else:
            self._event_checked_station_keys.discard(key)

    # -----------------------------
    # Full-day spectral overview
    # -----------------------------
    def _reset_overview_focus_selector(self, *_args) -> None:
        self.overview_focus_combo.clear()
        self.overview_focus_combo.addItem(tr("All available focus codes"), "")

    def _set_overview_running(self, running: bool) -> None:
        self.tabs.setTabEnabled(0, not running)
        self.tabs.setTabEnabled(1, not running)
        self.tabs.setTabEnabled(self.tabs.indexOf(self.burst_list_tab), not running)
        self.overview_date_edit.setEnabled(not running)
        self.overview_station_dropdown.setEnabled(not running)
        self.overview_focus_combo.setEnabled(not running)
        self.overview_generate_btn.setEnabled(not running)
        self.overview_cancel_btn.setEnabled(running)
        self.overview_export_btn.setEnabled((not running) and self._overview_figure is not None)
        self.overview_progress_bar.setVisible(running)

    def generate_spectral_overview(self):
        if self.burst_list_tab.is_busy():
            return
        if self._overview_thread is not None and self._overview_thread.isRunning():
            QMessageBox.information(self, tr("Overview In Progress"), tr("A spectral overview is already being generated."))
            return

        date_py = self.overview_date_edit.date().toPython()
        station = self.overview_station_dropdown.currentText().strip()
        if not station:
            self._warn_no_station(self.overview_station_status)
            return
        focus_code = str(self.overview_focus_combo.currentData() or "")
        self._clear_server_failure()
        self._set_overview_running(True)
        self.overview_progress_bar.setRange(0, 0)
        self.overview_progress_bar.setValue(0)
        self.overview_status_label.setText(tr("Preparing full-day spectral overview from {server_label}...").format(server_label=self._server_label()))
        self.overview_status_label.setToolTip("")

        self._overview_thread = QThread(self)
        self._overview_worker = SpectralOverviewWorker(date_py, station, focus_code, source_id=self._archive_source_id)
        self._overview_worker.moveToThread(self._overview_thread)
        self._overview_thread.started.connect(self._overview_worker.run)
        self._overview_worker.progressRange.connect(self.overview_progress_bar.setRange)
        self._overview_worker.progressValue.connect(self.overview_progress_bar.setValue)
        self._overview_worker.progressText.connect(self.overview_status_label.setText)
        self._overview_worker.focusCodesDiscovered.connect(self._update_overview_focus_codes)
        self._overview_worker.finished.connect(self._on_spectral_overview_finished)
        self._overview_worker.serverFailed.connect(self._on_spectral_overview_server_failed)
        self._overview_worker.failed.connect(self._on_spectral_overview_failed)
        self._overview_worker.cancelled.connect(self._on_spectral_overview_cancelled)
        for terminal_signal in (
            self._overview_worker.finished,
            self._overview_worker.failed,
            self._overview_worker.cancelled,
        ):
            terminal_signal.connect(self._overview_thread.quit)

        def _cleanup_overview_thread():
            self._release_worker_thread("_overview_thread", "_overview_worker")
            self._set_overview_running(False)
            if self._overview_close_after_finish:
                self._overview_close_after_finish = False
                self.close()

        self._overview_thread.finished.connect(_cleanup_overview_thread)
        self._overview_thread.start()
        self._sync_server_selector()

    @Slot(str)
    def _on_spectral_overview_server_failed(self, message: str) -> None:
        self._report_server_failure(message, self.generate_spectral_overview)

    @Slot()
    def cancel_spectral_overview(self):
        if self._overview_worker is None:
            return
        self.overview_status_label.setText(tr("Cancelling spectral overview generation..."))
        self.overview_cancel_btn.setEnabled(False)
        self._overview_worker.request_cancel()

    @Slot(object, str)
    def _update_overview_focus_codes(self, focus_codes, selected_focus: str):
        requested = str(self.overview_focus_combo.currentData() or "")
        codes = [str(code) for code in list(focus_codes or [])]
        self.overview_focus_combo.clear()
        self.overview_focus_combo.addItem(tr("All available focus codes ({count})").format(count=len(codes)), "")
        for code in codes:
            self.overview_focus_combo.addItem(code, code)
        if requested and requested in codes:
            self.overview_focus_combo.setCurrentIndex(self.overview_focus_combo.findData(requested))

    def _clear_overview_previews(self) -> None:
        for figure in self._overview_figures.values():
            try:
                figure.clear()
            except Exception:
                pass
        self._overview_results.clear()
        self._overview_figures.clear()
        self._overview_canvases.clear()
        self._overview_result = None
        self._overview_figure = None
        while self.overview_preview_tabs.count():
            widget = self.overview_preview_tabs.widget(0)
            self.overview_preview_tabs.removeTab(0)
            if widget is not None:
                widget.deleteLater()

    def _set_overview_results(self, results: list[SpectralOverviewResult]) -> None:
        rendered: list[tuple[SpectralOverviewResult, Figure]] = []
        for result in results:
            rendered.append((result, render_spectral_overview_figure(result)))

        self._clear_overview_previews()
        for result, figure in rendered:
            focus_code = str(result.focus_code)
            canvas = FigureCanvas(figure)
            scroll = SpectralOverviewScrollArea(self)
            self._configure_overview_canvas(canvas, scroll)
            index = self.overview_preview_tabs.addTab(scroll, tr("Focus {code}").format(code=focus_code))
            self.overview_preview_tabs.tabBar().setTabData(index, focus_code)
            self._overview_results[focus_code] = result
            self._overview_figures[focus_code] = figure
            self._overview_canvases[focus_code] = canvas
            canvas.draw_idle()
        self.overview_preview_tabs.setCurrentIndex(0)
        self._on_overview_preview_tab_changed(0)

    @Slot(int)
    def _on_overview_preview_tab_changed(self, index: int) -> None:
        export_button = getattr(self, "overview_export_btn", None)
        if index < 0:
            self._overview_result = None
            self._overview_figure = None
            if export_button is not None:
                export_button.setEnabled(False)
            return
        focus_code = str(self.overview_preview_tabs.tabBar().tabData(index) or "")
        self._overview_result = self._overview_results.get(focus_code)
        self._overview_figure = self._overview_figures.get(focus_code)
        if export_button is not None:
            export_button.setEnabled(
                self._overview_figure is not None
                and not (self._overview_thread is not None and self._overview_thread.isRunning())
            )

    @Slot(object)
    def _on_spectral_overview_finished(self, payload):
        if isinstance(payload, SpectralOverviewResult):
            results = [payload]
            errors = []
        elif isinstance(payload, dict):
            results = list(payload.get("results") or [])
            errors = list(payload.get("errors") or [])
        else:
            self._on_spectral_overview_failed(tr("Unexpected spectral overview result."))
            return
        if not results or not all(isinstance(result, SpectralOverviewResult) for result in results):
            self._on_spectral_overview_failed(tr("No valid focus-code spectral overview was returned."))
            return
        try:
            self._set_overview_results(results)
        except Exception as exc:
            self._on_spectral_overview_failed(tr("Could not render spectral overview:\n{error}").format(error=exc))
            return

        total_files = sum(result.total_sources for result in results)
        loaded_files = sum(result.loaded_sources for result in results)
        total_warnings = sum(len(result.warnings) for result in results) + len(errors)
        focus_codes = ", ".join(result.focus_code for result in results)
        status = (
            tr("Generated {count} focus-code overview(s): {focus_codes}. "
               "Loaded {loaded}/{total} FITS file(s) from {server}.").format(
                count=len(results),
                focus_codes=focus_codes,
                loaded=loaded_files,
                total=total_files,
                server=self._server_label(),
            )
        )
        warning_details = errors + [
            tr("Focus {focus_code}: {warning}").format(focus_code=result.focus_code, warning=warning)
            for result in results
            for warning in result.warnings
        ]
        if total_warnings:
            status += " " + tr("{count} warning(s); hover for details.").format(count=total_warnings)
            self.overview_status_label.setToolTip(joined("\n", warning_details))
        else:
            self.overview_status_label.setToolTip("")
        self.overview_status_label.setText(status)
        self.overview_export_btn.setEnabled(self._overview_figure is not None)

    @Slot(str)
    def _on_spectral_overview_failed(self, message: str):
        self.overview_status_label.setText(tr("Spectral overview generation failed."))
        QMessageBox.critical(
            self,
            tr("Spectral Overview Failed"),
            str(message or tr("Could not generate the spectral overview.")),
        )

    @Slot()
    def _on_spectral_overview_cancelled(self):
        self.overview_status_label.setText(tr("Spectral overview generation cancelled."))

    def export_spectral_overview(self):
        if self._overview_figure is None or self._overview_result is None:
            QMessageBox.information(self, tr("Export Spectral Overview"), tr("Generate a spectral overview before exporting."))
            return
        result = self._overview_result
        default_name = (
            f"{result.station}_{result.observation_date:%Y%m%d}_{result.focus_code}_spectral_overview"
        )
        path, ext = pick_export_path(
            self,
            tr("Export Spectral Overview"),
            default_name,
            _OVERVIEW_EXPORT_FILTERS,
            default_filter="PNG (*.png)",
        )
        if not path:
            return
        try:
            current_ext = os.path.splitext(path)[1].lstrip(".").lower()
            export_ext = current_ext or str(ext or "png").lower()
            export_format = "tiff" if export_ext in {"tif", "tiff"} else export_ext
            self._overview_figure.savefig(
                path,
                dpi=300,
                bbox_inches="tight",
                facecolor="white",
                format=export_format,
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                tr("Export Spectral Overview Failed"),
                tr("Could not export spectral overview:\n{error}").format(error=exc),
            )
            return
        QMessageBox.information(self, tr("Export Spectral Overview"), tr("Spectral overview saved:\n{path}").format(path=path))

    # -----------------------------
    # Multi-station event workflow
    # -----------------------------
    def _filter_event_stations(self, text: str) -> None:
        query = str(text or "").strip().lower()
        for row in range(self.event_station_list.count()):
            item = self.event_station_list.item(row)
            item.setHidden(bool(query) and query not in item.text().lower())

    def select_all_event_stations(self):
        for row in range(self.event_station_list.count()):
            item = self.event_station_list.item(row)
            if not item.isHidden():
                item.setCheckState(Qt.Checked)

    def clear_event_stations(self):
        for row in range(self.event_station_list.count()):
            self.event_station_list.item(row).setCheckState(Qt.Unchecked)
        self._event_checked_station_keys.clear()

    def _checked_event_stations(self) -> list[str]:
        return [
            self.event_station_list.item(row).text()
            for row in range(self.event_station_list.count())
            if self.event_station_list.item(row).checkState() == Qt.Checked
        ]

    def _event_datetime_from_edit(self, edit: QDateTimeEdit) -> datetime:
        return _normalize_utc_datetime(edit.dateTime().toPython())

    def _sync_event_actions(self) -> None:
        has_results = self.event_results_table.rowCount() > 0
        self.event_select_all_results_btn.setEnabled(has_results)
        self.event_clear_results_btn.setEnabled(has_results)
        self.event_download_btn.setEnabled(has_results)
        self.event_import_btn.setEnabled(has_results)
        self.event_compare_btn.setEnabled(has_results)

    def search_event_fits(self):
        stations = self._checked_event_stations()
        if not stations:
            QMessageBox.warning(self, tr("No Stations"), tr("Please select at least one station."))
            return

        start_dt = self._event_datetime_from_edit(self.event_start_dt_edit)
        stop_dt = self._event_datetime_from_edit(self.event_stop_dt_edit)
        if stop_dt < start_dt:
            QMessageBox.warning(self, tr("Invalid Time Window"), tr("Stop time must be after start time."))
            return

        if self._event_fetch_thread is not None and self._event_fetch_thread.isRunning():
            QMessageBox.information(self, tr("Search In Progress"), tr("An event search is already running."))
            return

        self._clear_server_failure()
        self._event_candidates = []
        self.event_results_table.setRowCount(0)
        self._sync_event_actions()
        self.event_status_label.setText(tr("Searching {server_label} listings...").format(server_label=self._server_label()))
        self.event_progress_bar.setVisible(True)
        self.event_progress_bar.setValue(0)
        self.event_progress_bar.setMaximum(0)
        self.event_search_btn.setEnabled(False)

        self._event_fetch_thread = QThread(self)
        self._event_fetch_worker = EventFetchWorker(start_dt, stop_dt, stations, source_id=self._archive_source_id)
        self._event_fetch_worker.moveToThread(self._event_fetch_thread)
        self._event_fetch_thread.started.connect(self._event_fetch_worker.run)
        self._event_fetch_worker.progressMax.connect(
            lambda value: QMetaObject.invokeMethod(
                self.event_progress_bar,
                "setMaximum",
                Qt.QueuedConnection,
                Q_ARG(int, value),
            )
        )
        self._event_fetch_worker.progressStep.connect(self.update_event_fetch_progress)
        self._event_fetch_worker.finished.connect(self.display_event_search_results)
        self._event_fetch_worker.finished.connect(self._event_fetch_thread.quit)

        def _cleanup_event_thread():
            self._release_worker_thread("_event_fetch_thread", "_event_fetch_worker")
            self.event_search_btn.setEnabled(True)

        self._event_fetch_thread.finished.connect(_cleanup_event_thread)
        self._event_fetch_thread.start()
        self._sync_server_selector()

    def update_event_fetch_progress(self, step: int):
        QMetaObject.invokeMethod(
            self.event_progress_bar,
            "setValue",
            Qt.QueuedConnection,
            Q_ARG(int, step),
        )

    def display_event_search_results(self, payload):
        self.event_progress_bar.setVisible(False)
        self.event_search_btn.setEnabled(True)

        if not isinstance(payload, dict):
            QMessageBox.critical(self, tr("Search Error"), tr("Unexpected event search result."))
            return
        if payload.get("error"):
            error = str(payload.get("error"))
            self.event_status_label.setText(error.splitlines()[0])
            self._report_server_failure(error, self.search_event_fits)
            QMessageBox.critical(self, tr("Search Error"), error)
            return

        candidates = list(payload.get("candidates") or [])
        self._event_candidates = candidates
        self.event_results_table.setRowCount(0)

        for candidate in candidates:
            self._append_event_candidate_row(candidate)

        self._sync_event_actions()
        warnings = list(payload.get("warnings") or [])
        missing = list(payload.get("missing_stations") or [])
        if candidates:
            status = tr("Found {count} matching FITS file(s) on {server}.").format(
                count=len(candidates), server=self._server_label()
            )
        else:
            status = (
                tr("No matching FITS files were found on {server_label} for the selected stations and time window.").format(server_label=self._server_label())
            )
        if missing:
            shown = ", ".join(missing[:8])
            suffix = "..." if len(missing) > 8 else ""
            status += " " + tr("No matches for: {stations}.").format(stations=f"{shown}{suffix}")
        if warnings:
            status += " " + tr("Warnings: {warnings}").format(warnings="; ".join(str(item) for item in warnings[:3]))
        self.event_status_label.setText(status)

    def _append_event_candidate_row(self, candidate: CallistoEventCandidate) -> None:
        row = self.event_results_table.rowCount()
        self.event_results_table.insertRow(row)

        check_item = QTableWidgetItem("")
        check_item.setFlags(check_item.flags() | Qt.ItemIsUserCheckable)
        check_item.setCheckState(Qt.Checked)
        check_item.setData(Qt.UserRole, candidate)
        self.event_results_table.setItem(row, 0, check_item)
        self.event_results_table.setItem(row, 1, QTableWidgetItem(candidate.station))
        self.event_results_table.setItem(
            row,
            2,
            QTableWidgetItem(candidate.observed_at_utc.strftime("%Y-%m-%d %H:%M:%S")),
        )
        filename_item = QTableWidgetItem(candidate.filename)
        filename_item.setToolTip(candidate.url)
        self.event_results_table.setItem(row, 3, filename_item)
        self.event_results_table.setItem(row, 4, QTableWidgetItem(candidate.receiver_id))

    def select_all_event_results(self):
        for row in range(self.event_results_table.rowCount()):
            item = self.event_results_table.item(row, 0)
            if item is not None:
                item.setCheckState(Qt.Checked)

    def clear_event_results_selection(self):
        for row in range(self.event_results_table.rowCount()):
            item = self.event_results_table.item(row, 0)
            if item is not None:
                item.setCheckState(Qt.Unchecked)

    def _checked_event_candidates(self) -> list[CallistoEventCandidate]:
        selected: list[CallistoEventCandidate] = []
        for row in range(self.event_results_table.rowCount()):
            item = self.event_results_table.item(row, 0)
            if item is None or item.checkState() != Qt.Checked:
                continue
            candidate = item.data(Qt.UserRole)
            if isinstance(candidate, CallistoEventCandidate):
                selected.append(candidate)
        return selected

    def compare_selected_event_files(self):
        selected = self._checked_event_candidates()
        if not selected:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select files to compare."))
            return

        self.comparison_request.emit([candidate.url for candidate in selected])
        self.accept()

    def import_selected_event_files(self):
        selected = self._checked_event_candidates()
        if not selected:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select files to import."))
            return

        # The main-window import worker inspects the complete selection and
        # applies time-only, frequency-only, or time + frequency combination.
        self.import_request.emit([candidate.url for candidate in selected])

    def download_selected_event_files(self):
        selected = self._checked_event_candidates()
        if not selected:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select files to download."))
            return

        output_dir = QFileDialog.getExistingDirectory(self, tr("Select Download Folder"))
        if not output_dir:
            return

        self._clear_server_failure()
        self._event_download_total = len(selected)
        self._event_download_done = 0
        self._event_download_success_paths = []
        self._event_download_failures = []
        self.event_download_btn.setEnabled(False)
        self.event_search_btn.setEnabled(False)
        self.event_progress_bar.setVisible(True)
        self.event_progress_bar.setMaximum(len(selected))
        self.event_progress_bar.setValue(0)
        self.event_status_label.setText(tr("Downloading selected event FITS files from {server_label}...").format(server_label=self._server_label()))
        self._sync_server_selector()

        for candidate in selected:
            out_path = os.path.join(output_dir, candidate.filename)
            task = EventDownloadTask(candidate, out_path)
            task.done.connect(self._on_event_download_done)
            self.threadpool.start(task)

    @Slot(str, str, bool, str)
    def _on_event_download_done(self, filename: str, out_path: str, success: bool, error: str):
        self._event_download_done += 1
        if success:
            self._event_download_success_paths.append(out_path)
        else:
            reason = error or tr("download failed")
            self._event_download_failures.append(f"{filename}: {reason}")

        QMetaObject.invokeMethod(
            self.event_progress_bar,
            "setValue",
            Qt.QueuedConnection,
            Q_ARG(int, self._event_download_done),
        )

        if self._event_download_done >= self._event_download_total:
            QMetaObject.invokeMethod(
                self.event_progress_bar,
                "setVisible",
                Qt.QueuedConnection,
                Q_ARG(bool, False),
            )
            QMetaObject.invokeMethod(self, "finish_event_download", Qt.QueuedConnection)

    @Slot()
    def finish_event_download(self):
        self.event_download_btn.setEnabled(self.event_results_table.rowCount() > 0)
        self.event_search_btn.setEnabled(True)
        self._sync_server_selector()

        success_count = len(self._event_download_success_paths)
        failed_count = len(self._event_download_failures)
        status = (
            tr("Downloaded {count} of {total} selected FITS file(s) from {server}.").format(
                count=success_count, total=self._event_download_total, server=self._server_label()
            )
        )
        if failed_count:
            status += " " + tr("{count} failed.").format(count=failed_count)
            self._report_server_failure(status, self.download_selected_event_files)
        self.event_status_label.setText(status)

        details = [status]
        if self._event_download_failures:
            details.append("")
            details.append(tr("Failures:"))
            details.extend(self._event_download_failures[:8])
            if len(self._event_download_failures) > 8:
                details.append("...")
        QMessageBox.information(self, tr("Download Complete"), "\n".join(details))

    # -----------------------------
    # Fetch list
    # -----------------------------
    def update_fetch_progress(self, step: int):
        QMetaObject.invokeMethod(
            self.progress_bar, "setValue",
            Qt.QueuedConnection, Q_ARG(int, step)
        )

    def show_available_fits(self):
        station = self.station_dropdown.currentText().strip()
        if not station:
            self._warn_no_station(self.single_station_status)
            return

        self._clear_server_failure()
        self.file_tree.clear()
        self.file_url_map.clear()

        date_py = self.date_edit.date().toPython()

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_bar.setMaximum(0)
        self.status_label.setText(tr("Searching {server_label}...").format(server_label=self._server_label()))

        # Always create a new thread
        self._fetch_thread = QThread(self)
        self._fetch_worker = FetchWorker(date_py, station, source_id=self._archive_source_id)

        self._fetch_worker.moveToThread(self._fetch_thread)

        self._fetch_worker.progressMax.connect(
            lambda m: QMetaObject.invokeMethod(
                self.progress_bar,
                "setMaximum",
                Qt.QueuedConnection,
                Q_ARG(int, m)
            )
        )

        self._fetch_worker.progressStep.connect(self.update_fetch_progress)
        self._fetch_worker.finished.connect(self.display_fetched_files)

        # Proper cleanup
        self._fetch_worker.finished.connect(self._fetch_thread.quit)

        def _cleanup_thread():
            self._release_worker_thread("_fetch_thread", "_fetch_worker")

        self._fetch_thread.finished.connect(_cleanup_thread)

        self._fetch_thread.started.connect(self._fetch_worker.run)
        self._fetch_thread.start()
        self._sync_server_selector()

    @staticmethod
    def _focus_group_label(focus_code: str, candidates: list[CallistoEventCandidate]) -> str:
        count = len(candidates)
        first = candidates[0].observed_at_utc.strftime("%H:%M")
        last = candidates[-1].observed_at_utc.strftime("%H:%M")
        span = first if first == last else f"{first}\u2013{last}"
        return plural(
            count,
            tr("Focus {focus_code} — {count} file ({span})"),
            tr("Focus {focus_code} — {count} files ({span})"),
        ).format(focus_code=focus_code, count=count, span=span)

    def _add_file_group(self, label: str, entries: list[CallistoEventCandidate]) -> None:
        group = QTreeWidgetItem(self.file_tree, [label, ""])
        group.setFlags((group.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsSelectable)
        group.setCheckState(0, Qt.Unchecked)
        group.setFirstColumnSpanned(False)

        for candidate in entries:
            observed = candidate.observed_at_utc
            time_text = observed.strftime("%H:%M:%S") if observed is not None else "\u2014"
            child = QTreeWidgetItem(group, [candidate.filename, time_text])
            child.setFlags(child.flags() | Qt.ItemIsUserCheckable)
            child.setCheckState(0, Qt.Unchecked)
            child.setData(0, Qt.UserRole, candidate)
            self.file_url_map[candidate.filename] = candidate.url

        group.setExpanded(True)

    def display_fetched_files(self, files: list):
        self.file_tree.clear()
        self.file_url_map.clear()
        self.progress_bar.setVisible(False)
        self.status_label.setText("")
        server = self._server_label()

        if files and files[0][0] == "__SERVER_UNREACHABLE__":
            self._report_server_failure(
                tr("{server} FITS server is not responding.\n{files}").format(server=server, files=files[0][1]), self.show_available_fits
            )
            QMessageBox.critical(self, tr("Server Error"),
                                 tr("{server} FITS server is not responding.\n\nDetails:\n{files}").format(server=server, files=files[0][1]))
            return

        if files and files[0][0] == "__FETCH_ERROR__":
            self._report_server_failure(
                tr("Could not load the {server} listing for the selected date.\n{files}").format(server=server, files=files[0][1]), self.show_available_fits
            )
            QMessageBox.critical(self, tr("Fetch Error"),
                                 tr("Could not load the {server} listing for the selected date.\n\nDetails:\n{files}").format(server=server, files=files[0][1]))
            return

        valid_files = [(name, url) for (name, url) in files if name and url]
        if not valid_files:
            QMessageBox.information(self, tr("No Data Found"),
                                    tr("No FITS files were found on {server} for the selected station on that date.").format(server=server))
            return

        self.status_label.setText(tr("Found {count} FITS file(s) on {server}.").format(count=len(valid_files), server=server))

        parsed: list[CallistoEventCandidate] = []
        unparsed: list[CallistoEventCandidate] = []
        for name, url in valid_files:
            try:
                station, observed_at, focus_code = parse_callisto_archive_filename(name)
            except ValueError:
                # Keep unrecognised names visible rather than dropping them silently.
                unparsed.append(
                    CallistoEventCandidate(
                        station="", observed_at_utc=None, filename=name, url=url, receiver_id=""
                    )
                )
                continue
            parsed.append(
                CallistoEventCandidate(
                    station=station,
                    observed_at_utc=observed_at,
                    filename=name,
                    url=url,
                    receiver_id=focus_code,
                )
            )

        self._file_tree_updating = True
        try:
            for focus_code, candidates in group_spectral_overview_candidates(parsed).items():
                self._add_file_group(self._focus_group_label(focus_code, candidates), candidates)

            if unparsed:
                unparsed.sort(key=lambda candidate: candidate.filename.lower())
                count = len(unparsed)
                label = plural(count, tr("Unparsed ({count} file)"), tr("Unparsed ({count} files)"))
                self._add_file_group(label.format(count=count), unparsed)
        finally:
            self._file_tree_updating = False

    # -----------------------------
    # Selection helpers
    # -----------------------------
    def _emit_day_selected(self, qdate=None) -> None:
        qdate = qdate if qdate is not None else self.date_edit.date()
        try:
            day = datetime(qdate.year(), qdate.month(), qdate.day())
        except (ValueError, AttributeError):
            return
        self.event_time_selected.emit(day, tr("Downloader: {name}").format(name=f"{day:%Y-%m-%d}"), "downloader")

    def _emit_file_selected(self, item, _previous=None) -> None:
        """A FITS file picked in the list: its start time, from the file name."""
        if item is None or item.childCount():
            return
        name = str(item.text(0) or "")
        match = re.search(r"(\d{8})_(\d{6})", name)
        if not match:
            return
        try:
            when = datetime.strptime(match.group(1) + match.group(2), "%Y%m%d%H%M%S")
        except ValueError:
            return
        self.event_time_selected.emit(when, tr("Downloader: {name}").format(name=name), "downloader")

    def _on_file_tree_item_changed(self, item: QTreeWidgetItem, column: int):
        if column != 0 or self._file_tree_updating:
            return

        self._file_tree_updating = True
        try:
            if item.childCount() > 0:
                state = item.checkState(0)
                if state != Qt.PartiallyChecked:
                    for row in range(item.childCount()):
                        item.child(row).setCheckState(0, state)
            else:
                parent = item.parent()
                if parent is not None:
                    self._sync_group_check_state(parent)
        finally:
            self._file_tree_updating = False

    @staticmethod
    def _sync_group_check_state(group: QTreeWidgetItem) -> None:
        total = group.childCount()
        checked = sum(
            1 for row in range(total) if group.child(row).checkState(0) == Qt.Checked
        )
        if checked == 0:
            group.setCheckState(0, Qt.Unchecked)
        elif checked == total:
            group.setCheckState(0, Qt.Checked)
        else:
            group.setCheckState(0, Qt.PartiallyChecked)

    def _set_all_files_checked(self, state) -> None:
        for index in range(self.file_tree.topLevelItemCount()):
            self.file_tree.topLevelItem(index).setCheckState(0, state)

    def select_all_files(self):
        self._set_all_files_checked(Qt.Checked)

    def deselect_all_files(self):
        self._set_all_files_checked(Qt.Unchecked)

    def _checked_candidates(self) -> list[CallistoEventCandidate]:
        selected: list[CallistoEventCandidate] = []
        for index in range(self.file_tree.topLevelItemCount()):
            group = self.file_tree.topLevelItem(index)
            for row in range(group.childCount()):
                child = group.child(row)
                if child.checkState(0) != Qt.Checked:
                    continue
                candidate = child.data(0, Qt.UserRole)
                if candidate is not None:
                    selected.append(candidate)
        return selected

    # -----------------------------
    # Download
    # -----------------------------
    def download_selected_files(self):
        selected = self._checked_candidates()
        if not selected:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select files to download."))
            return

        output_dir = QFileDialog.getExistingDirectory(self, tr("Select Download Folder"))
        if not output_dir:
            return

        self._clear_server_failure()
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(selected))
        self.progress_bar.setValue(0)
        self.status_label.setText(tr("Downloading {count} FITS file(s) from {server_label}...").format(count=len(selected), server_label=self._server_label()))
        self._download_total = len(selected)
        self._download_done = 0
        self._download_cached = 0
        self._download_failures = []
        self._sync_server_selector()

        for candidate in selected:
            out_path = os.path.join(output_dir, candidate.filename)
            task = DownloadTask(candidate.url, out_path, candidate.filename)
            task.done.connect(self._on_download_done)
            self.threadpool.start(task)

    @Slot(bool, bool, str)
    def _on_download_done(self, success: bool, was_cached: bool, error: str):
        self._download_done += 1
        if success:
            self._download_cached += int(bool(was_cached))
        else:
            self._download_failures.append(str(error or tr("Unknown error")))

        QMetaObject.invokeMethod(
            self.progress_bar, "setValue",
            Qt.QueuedConnection, Q_ARG(int, self._download_done)
        )

        if self._download_done >= self._download_total:
            QMetaObject.invokeMethod(
                self.progress_bar, "setVisible",
                Qt.QueuedConnection, Q_ARG(bool, False)
            )
            QMetaObject.invokeMethod(
                self, "show_download_complete_message",
                Qt.QueuedConnection
            )

    @Slot()
    def show_download_complete_message(self):
        try:
            callisto_cache.enforce_cache_limit()
        except Exception:
            pass
        self._update_cache_size_label()
        self._sync_server_selector()
        self.status_label.setText("")

        failed = len(self._download_failures)
        succeeded = max(0, self._download_total - failed)
        details = [
            tr("Server: {server_label}").format(server_label=self._server_label()),
            tr("Files requested: {download_total}").format(download_total=self._download_total),
            tr("Saved: {succeeded} ({download_cached} reused from cache)").format(succeeded=succeeded, download_cached=self._download_cached),
            tr("Failed: {failed}").format(failed=failed),
        ]
        if self._download_failures:
            details.append("")
            details.append(tr("Failures:"))
            details.extend(self._download_failures[:8])
            if failed > 8:
                details.append("...")
            self._report_server_failure(
                tr("{failed} of {total} downloads from {server} failed.\n{details}").format(
                    failed=failed,
                    total=self._download_total,
                    server=self._server_label(),
                    details="\n".join(self._download_failures[:8]),
                ),
                self.download_selected_files,
            )
            QMessageBox.warning(self, tr("Download Finished"), "\n".join(details))
            return
        QMessageBox.information(self, tr("Download Complete"), "\n".join(details))

    # -----------------------------
    # Import
    # -----------------------------
    def handle_import(self):
        urls = [candidate.url for candidate in self._checked_candidates() if candidate.url]

        if not urls:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select at least one FITS file."))
            return

        self.import_request.emit(urls)

    def handle_compare(self):
        urls = [candidate.url for candidate in self._checked_candidates() if candidate.url]

        if not urls:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select at least one FITS file."))
            return

        self.comparison_request.emit(urls)
        self.accept()

    # -----------------------------
    # Preview
    # -----------------------------
    def preview_selected_files(self):
        selected = [
            candidate for candidate in self._checked_candidates() if candidate.url
        ]
        if not selected:
            QMessageBox.warning(self, tr("No Selection"), tr("Please select files to preview."))
            return

        if self._preview_thread is not None and self._preview_thread.isRunning():
            QMessageBox.information(
                self, tr("Preview In Progress"), tr("Another preview is already being prepared.")
            )
            return

        self._clear_server_failure()
        self.preview_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(selected))
        self.progress_bar.setValue(0)

        self._preview_thread = QThread(self)
        self._preview_worker = PreviewPrepareWorker(selected)
        self._preview_worker.moveToThread(self._preview_thread)

        self._preview_worker.progressMax.connect(
            lambda m: QMetaObject.invokeMethod(
                self.progress_bar, "setMaximum", Qt.QueuedConnection, Q_ARG(int, m)
            )
        )
        self._preview_worker.progressStep.connect(self.update_fetch_progress)
        self._preview_worker.progressText.connect(self._on_preview_progress_text)
        self._preview_worker.finished.connect(self._on_preview_ready)
        self._preview_worker.failed.connect(self._on_preview_failed)

        self._preview_worker.finished.connect(self._preview_thread.quit)
        self._preview_worker.failed.connect(self._preview_thread.quit)

        def _cleanup_thread():
            self._release_worker_thread("_preview_thread", "_preview_worker")

        self._preview_thread.finished.connect(_cleanup_thread)
        self._preview_thread.started.connect(self._preview_worker.run)
        self._preview_thread.start()
        self._sync_server_selector()

    @Slot(str)
    def _on_preview_progress_text(self, text: str):
        self.status_label.setText(backend_text(text))

    def _finish_preview_run(self):
        self.progress_bar.setVisible(False)
        self.preview_btn.setEnabled(True)
        self.status_label.setText("")
        self._update_cache_size_label()

    @Slot(object)
    def _on_preview_ready(self, payload):
        self._finish_preview_run()

        panels = list((payload or {}).get("panels", []))
        errors = list((payload or {}).get("errors", []))
        if not panels:
            QMessageBox.critical(self, tr("Preview Error"), "\n".join(errors[:8]) or tr("No preview available."))
            return

        title = panels[0].get("title", "") if len(panels) == 1 else tr("{count} panels").format(count=len(panels))
        window = PreviewWindow(panels, title, parent=self, source_label=str((payload or {}).get("source_label") or ""))
        window.show()
        self._preview_windows.append(window)
        window.destroyed.connect(lambda *_args, ref=window: self._forget_preview_window(ref))

        if errors:
            QMessageBox.warning(
                self,
                tr("Preview Warnings"),
                tr("Some files could not be previewed:\n\n{files}").format(files="\n".join(errors[:8])),
            )

    def _forget_preview_window(self, window) -> None:
        if window in self._preview_windows:
            self._preview_windows.remove(window)

    @Slot(str)
    def _on_preview_failed(self, message: str):
        self._finish_preview_run()
        self._report_server_failure(
            f"{self._server_label()}: {str(message).strip()}", self.preview_selected_files
        )
        QMessageBox.critical(self, tr("Preview Error"), str(message))

    # -----------------------------
    # Cache
    # -----------------------------
    def _update_cache_size_label(self):
        if not hasattr(self, "cache_size_label"):
            return
        try:
            size_text = callisto_cache.format_size(callisto_cache.cache_size_bytes())
        except Exception:
            size_text = "unavailable"
        self.cache_size_label.setText(tr("Cache: {size_text}").format(size_text=size_text))

    def _cache_is_busy(self) -> bool:
        if self.burst_list_tab.is_busy():
            return True
        for thread in (self._fetch_thread, self._preview_thread, self._event_fetch_thread, self._overview_thread):
            if thread is not None and thread.isRunning():
                return True
        return self._download_total > self._download_done or bool(
            self._event_download_total > self._event_download_done
        )

    def open_cache_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(callisto_cache.cache_root())))

    def clear_cache(self):
        if self._cache_is_busy():
            QMessageBox.information(
                self, tr("Cache Busy"), tr("Cannot clear the cache while a download or preview is running.")
            )
            return

        cache_dir = callisto_cache.cache_root()
        size_text = callisto_cache.format_size(callisto_cache.cache_size_bytes())
        reply = QMessageBox.question(
            self,
            tr("Clear Cache"),
            tr("Delete all cached e-CALLISTO FITS files?\n\n{cache_dir}\n({size_text})").format(cache_dir=cache_dir, size_text=size_text),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        skipped = callisto_cache.clear_cache()
        self._update_cache_size_label()
        if skipped:
            QMessageBox.warning(
                self, tr("Cache Cleared"), tr("Cache cleared with {skipped} item(s) skipped (in use).").format(skipped=skipped)
            )

    def _set_burst_running(self, running: bool):
        for index in range(self.tabs.count()):
            if self.tabs.widget(index) is not self.burst_list_tab:
                self.tabs.setTabEnabled(index, not running)
        self._sync_server_selector()

    def _compare_burst_files(self, urls):
        self.comparison_request.emit(urls)
        self.accept()

    def _burst_work_finished(self):
        if self._burst_pending_result is not None:
            result = self._burst_pending_result
            self._burst_pending_result = None
            self.done(result)

    def done(self, result):
        # A dialog can also close through Escape or a successful import. Keep
        # its workers alive until pending requests/downloads have finished.
        if hasattr(self, "burst_list_tab") and self.burst_list_tab.is_busy():
            self._burst_pending_result = result
            self.burst_list_tab.request_cancel()
            return
        super().done(result)

    def closeEvent(self, event):
        if self.burst_list_tab.is_busy():
            self._burst_pending_result = QDialog.Rejected
            self.burst_list_tab.request_cancel()
            event.ignore()
            return
        if self._preview_thread is not None and self._preview_thread.isRunning():
            self._preview_thread.quit()
            self._preview_thread.wait(3000)
        if self._overview_thread is not None and self._overview_thread.isRunning():
            self._overview_close_after_finish = True
            if self._overview_worker is not None:
                self._overview_worker.request_cancel()
            event.ignore()
            return
        if hasattr(self, "overview_preview_tabs"):
            self._clear_overview_previews()
        super().closeEvent(event)
