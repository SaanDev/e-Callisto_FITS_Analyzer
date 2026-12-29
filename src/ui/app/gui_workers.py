"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import requests
from PySide6.QtCore import QCoreApplication, QObject, QRunnable, QStandardPaths, Signal, Slot

from src.core.paths import source_main_path, source_project_root
from src.backend.radio.batch_processing import (
    BACKGROUND_METHOD_PLOTUTIL,
    DEFAULT_DB_SCALE,
    PLOTUTIL_DB_SCALE,
    PLOTUTIL_DISPLAY_LIMITS,
    background_method_label,
    build_unique_output_png_path,
    locked_view_overlaps_data,
    list_fit_files,
    normalize_background_method,
    save_background_subtracted_png,
    subtract_background,
)
from src.backend.radio import callisto_cache
from src.backend.radio.artemis import db_scale_for_header, linear_unit_for_header
from src.backend.radio.image_spectrum import IMAGE_HAS_NO_DB, is_image_header
from src.backend.radio.fits_io import extract_ut_start_sec, load_callisto_fits
from src.backend.space_weather.goes_overlay import goes_overlay_payload_from_dict
from src.backend.session.project_report import ReportGenerationCancelled, generate_project_report_pdf
from src.backend.services.update_checker import check_for_updates
from src.backend.services.update_installer import download_update, prepare_update
from src.backend.session.view_config import normalize_view_config
from src.ui.common.i18n import tr


def _default_sunpy_cache_dir() -> Path:
    app_data = str(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or "").strip()
    if not app_data:
        app_data = str(Path.home() / ".local" / "share" / "e-callisto-fits-analyzer")
    out = Path(app_data) / "sunpy_cache"
    out.mkdir(parents=True, exist_ok=True)
    return out


class DownloaderImportWorker(QObject):
    progress_text = Signal(str)
    progress_range = Signal(int, int)
    progress_value = Signal(int)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, urls):
        super().__init__()
        self.urls = list(urls or [])

    @Slot()
    def run(self):
        if not self.urls:
            self.failed.emit(tr("No files were received from the downloader."))
            return

        local_files = []
        remote_count = sum(1 for source in self.urls if _is_remote_source(source))
        if remote_count == len(self.urls):
            self.progress_text.emit(tr("Downloading selected FITS files..."))
        elif remote_count == 0:
            self.progress_text.emit(tr("Preparing selected FITS files..."))
        else:
            self.progress_text.emit(tr("Downloading and preparing selected FITS files..."))
        self.progress_range.emit(0, len(self.urls))
        self.progress_value.emit(0)

        cached_count = 0
        try:
            for i, source in enumerate(self.urls, start=1):
                if _is_remote_source(source):
                    cached_path, was_cached = callisto_cache.fetch_cached(source)
                    local_path = str(cached_path)
                    if was_cached:
                        cached_count += 1
                        self.progress_text.emit(tr("Using cached {file_name}...").format(file_name=os.path.basename(local_path)))
                else:
                    local_path = os.path.abspath(os.fspath(source))
                    if not os.path.isfile(local_path):
                        raise FileNotFoundError(f"Local FITS file does not exist: {local_path}")

                local_files.append(local_path)
                self.progress_value.emit(i)
        except Exception as e:
            self.failed.emit(tr("Failed to prepare one or more FITS files:\n{error}").format(error=e))
            return

        if cached_count:
            self.progress_text.emit(tr("Prepared {count} file(s), {cached_count} from cache.").format(count=len(local_files), cached_count=cached_count))
        try:
            callisto_cache.enforce_cache_limit()
        except Exception:
            pass

        if len(local_files) == 1:
            try:
                res = load_callisto_fits(local_files[0], memmap=False)
                payload = {
                    "kind": "single",
                    "filename": os.path.basename(local_files[0]),
                    "source_path": local_files[0],
                    "data": res.data,
                    "freqs": res.freqs,
                    "time": res.time,
                    "header0": res.header0.copy(),
                    "ut_start_sec": extract_ut_start_sec(res.header0),
                }
                self.finished.emit(payload)
            except Exception as e:
                self.failed.emit(tr("Could not load FITS file:\n{error}").format(error=e))
            return

        from src.backend.radio.burst_processor import combine_compatible, inspect_combination

        try:
            self.progress_text.emit(tr("Checking file compatibility..."))
            inspection = inspect_combination(local_files)
            if not inspection.get("valid", False):
                self.finished.emit({"kind": "invalid", "error": inspection.get("error", "")})
                return

            combine_type = str(inspection.get("combine_type") or "")
            if combine_type in {"frequency", "time_frequency"}:
                relation = dict(inspection.get("frequency_relation") or {})
                if relation.get("has_gap", False) or relation.get("has_overlap", False):
                    self.finished.emit(
                        {
                            "kind": "frequency_options_required",
                            "files": local_files,
                            "relation": relation,
                            "combine_type": combine_type,
                        }
                    )
                    return

            self.progress_text.emit(
                {
                    "time": tr("Combining files (time mode)..."),
                    "frequency": tr("Combining files (frequency mode)..."),
                    "time_frequency": tr("Combining files (time + frequency mode)..."),
                }.get(combine_type, tr("Combining files..."))
            )
            combined = combine_compatible(local_files)
            self.finished.emit({"kind": "combined", "combined": combined})
        except Exception as e:
            self.failed.emit(tr("An error occurred while combining files:\n{error}").format(error=e))


class DownloaderComparisonWorker(QObject):
    progress_text = Signal(str)
    progress_range = Signal(int, int)
    progress_value = Signal(int)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, sources):
        super().__init__()
        self.sources = list(sources or [])

    @Slot()
    def run(self):
        if not self.sources:
            self.failed.emit(tr("No files were received for comparison."))
            return

        remote_count = sum(1 for source in self.sources if _is_remote_source(source))
        if remote_count == 0:
            self.progress_text.emit(tr("Opening selected FITS files for comparison..."))
        else:
            self.progress_text.emit(tr("Preparing selected FITS files for comparison..."))
        self.progress_range.emit(0, len(self.sources))
        self.progress_value.emit(0)

        local_files = []
        cached_count = 0
        try:
            for i, source in enumerate(self.sources, start=1):
                if _is_remote_source(source):
                    cached_path, was_cached = callisto_cache.fetch_cached(source)
                    local_path = str(cached_path)
                    if was_cached:
                        cached_count += 1
                        self.progress_text.emit(tr("Using cached {file_name}...").format(file_name=os.path.basename(local_path)))
                else:
                    local_path = os.path.abspath(os.fspath(source))
                    if not os.path.isfile(local_path):
                        raise FileNotFoundError(f"Local FITS file does not exist: {local_path}")

                local_files.append(local_path)
                self.progress_value.emit(i)
        except Exception as e:
            self.failed.emit(tr("Failed to prepare selected FITS files for comparison:\n{error}").format(error=e))
            return

        if cached_count:
            self.progress_text.emit(tr("Prepared {count} file(s), {cached_count} from cache.").format(count=len(local_files), cached_count=cached_count))
        try:
            callisto_cache.enforce_cache_limit()
        except Exception:
            pass

        self.finished.emit(local_files)


def _is_remote_source(value) -> bool:
    try:
        parsed = urlparse(str(value or "").strip())
    except Exception:
        return False
    return parsed.scheme in {"http", "https"}


class UpdateCheckWorker(QObject):
    finished = Signal(object)

    def __init__(self, current_version: str):
        super().__init__()
        self.current_version = str(current_version or "").strip()

    @Slot()
    def run(self):
        result = check_for_updates(self.current_version)
        self.finished.emit(result)


class UpdateDownloadWorker(QObject):
    progress = Signal(int, int)  # downloaded_bytes, total_bytes (0 if unknown)
    finished = Signal(str)       # destination path
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, url: str, destination_path: str):
        super().__init__()
        self.url = str(url or "").strip()
        self.destination_path = str(destination_path or "").strip()
        self._cancel_requested = False

    @Slot()
    def request_cancel(self):
        self._cancel_requested = True

    @Slot()
    def run(self):
        if not self.url:
            self.failed.emit(tr("Missing update download URL."))
            return
        if not self.destination_path:
            self.failed.emit(tr("Missing destination path for update download."))
            return

        temp_path = f"{self.destination_path}.part"
        try:
            dest_dir = os.path.dirname(self.destination_path)
            if dest_dir:
                os.makedirs(dest_dir, exist_ok=True)

            with requests.get(self.url, stream=True, timeout=30) as response:
                response.raise_for_status()
                total_raw = str(response.headers.get("Content-Length", "0") or "0").strip()
                try:
                    total_bytes = max(0, int(total_raw))
                except Exception:
                    total_bytes = 0

                downloaded = 0
                self.progress.emit(downloaded, total_bytes)

                with open(temp_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=1024 * 128):
                        if self._cancel_requested:
                            try:
                                f.close()
                            except Exception:
                                pass
                            try:
                                if os.path.exists(temp_path):
                                    os.remove(temp_path)
                            except Exception:
                                pass
                            self.cancelled.emit()
                            return

                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        self.progress.emit(downloaded, total_bytes)

            if self._cancel_requested:
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except Exception:
                    pass
                self.cancelled.emit()
                return

            os.replace(temp_path, self.destination_path)
            self.finished.emit(self.destination_path)
        except Exception as e:
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except Exception:
                pass
            self.failed.emit(str(e))


class UpdatePrepareWorker(QObject):
    """Downloads an update, checks it and prepares it for "Update and Restart"."""

    progress = Signal(int, int)  # downloaded_bytes, total_bytes (0 if unknown)
    preparing = Signal()
    finished = Signal(str)       # the prepared copy's path; "" when none is needed
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, url: str, path: str, sha256: str, plan):
        super().__init__()
        self.url = str(url or "")
        self.path = str(path or "")
        self.sha256 = str(sha256 or "")
        self.plan = plan
        self._cancel_requested = False

    @Slot()
    def request_cancel(self):
        self._cancel_requested = True

    @Slot()
    def run(self):
        try:
            downloaded = download_update(
                self.url, self.path, self.sha256,
                progress=self.progress.emit, cancelled=lambda: self._cancel_requested,
            )
            if not downloaded or self._cancel_requested:
                self.cancelled.emit()
                return
            self.preparing.emit()
            staged = prepare_update(self.plan, self.path)
        except Exception as e:
            self.failed.emit(str(e))
            return
        self.finished.emit(staged)


class ProjectReportWorker(QObject):
    progress = Signal(int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, output_path: str, report_input):
        super().__init__()
        self.output_path = str(output_path or "")
        self.report_input = report_input
        self._cancel_requested = False

    @Slot()
    def request_cancel(self):
        self._cancel_requested = True

    def _progress(self, value: int, text: str) -> None:
        if self._cancel_requested:
            raise ReportGenerationCancelled("Project report generation was cancelled.")
        self.progress.emit(int(value), str(text or ""))

    @Slot()
    def run(self):
        if self._cancel_requested:
            self.cancelled.emit()
            return
        try:
            result = generate_project_report_pdf(
                self.output_path,
                self.report_input,
                progress_cb=self._progress,
            )
        except ReportGenerationCancelled:
            self.cancelled.emit()
            return
        except Exception as e:
            self.failed.emit(str(e))
            return
        if self._cancel_requested:
            self.cancelled.emit()
            return
        self.finished.emit(result)


class GoesOverlayLoadWorker(QObject):
    progress = Signal(object, object)
    finished = Signal(str, object)
    failed = Signal(str, str)
    cancelled = Signal(str)

    def __init__(
        self,
        request_key: str,
        *,
        start_utc,
        end_utc,
        base_utc,
        satellite_numbers=None,
        cache_dir: str | Path | None = None,
    ):
        super().__init__()
        self.request_key = str(request_key or "").strip()
        self.start_utc = start_utc
        self.end_utc = end_utc
        self.base_utc = base_utc
        self.satellite_numbers = tuple(satellite_numbers or (16, 17, 18, 19))
        self.cache_dir = Path(cache_dir).expanduser().resolve() if cache_dir else _default_sunpy_cache_dir()
        self._cancel_requested = False

    @Slot()
    def request_cancel(self):
        self._cancel_requested = True

    def _emit_progress(self, value, text) -> None:
        if self._cancel_requested:
            return
        self.progress.emit(value, text)

    def _helper_command(self, request_path: str, response_path: str) -> list[str]:
        if getattr(sys, "frozen", False):
            binary = str(QCoreApplication.applicationFilePath() or sys.executable)
            return [binary, "--mode=goes-overlay-helper", "--request-file", request_path, "--response-file", response_path]

        main_py = source_main_path()
        return [sys.executable, str(main_py), "--mode=goes-overlay-helper", "--request-file", request_path, "--response-file", response_path]

    def _terminate_process(self, proc: subprocess.Popen | None) -> None:
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=1.5)
            return
        except Exception:
            pass
        try:
            proc.kill()
            proc.wait(timeout=1.5)
        except Exception:
            pass

    @staticmethod
    def _read_text_if_exists(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""

    @staticmethod
    def _format_subprocess_failure(returncode: int | None, stderr_text: str) -> str:
        code = int(returncode) if returncode is not None else -1
        if code in {-11, 139}:
            return (
                tr("GOES overlay helper crashed while loading SunPy archive data. "
                   "The request was aborted to keep the main application running.")
            )
        detail = (stderr_text or "").strip().splitlines()
        if detail:
            return detail[-1].strip()
        return tr("GOES overlay helper exited with code {code}.").format(code=code)

    @Slot()
    def run(self):
        if self._cancel_requested:
            self.cancelled.emit(self.request_key)
            return
        self._emit_progress(5, tr("Loading GOES overlay..."))

        temp_dir = Path(tempfile.mkdtemp(prefix="callisto_goes_overlay_"))
        request_path = temp_dir / "request.json"
        response_path = temp_dir / "response.json"
        stderr_path = temp_dir / "stderr.log"
        proc = None

        request_payload = {
            "start_utc": self.start_utc.isoformat(),
            "end_utc": self.end_utc.isoformat(),
            "base_utc": self.base_utc.isoformat(),
            "cache_dir": str(self.cache_dir),
            "satellite_numbers": [int(item) for item in self.satellite_numbers],
        }

        try:
            request_path.write_text(json.dumps(request_payload), encoding="utf-8")

            with stderr_path.open("w", encoding="utf-8") as stderr_handle:
                proc = subprocess.Popen(
                    self._helper_command(str(request_path), str(response_path)),
                    stdout=subprocess.DEVNULL,
                    stderr=stderr_handle,
                    stdin=subprocess.DEVNULL,
                    cwd=str(source_project_root()),
                )

            while proc.poll() is None:
                if self._cancel_requested:
                    self._terminate_process(proc)
                    self.cancelled.emit(self.request_key)
                    return
                time.sleep(0.15)

            if self._cancel_requested:
                self.cancelled.emit(self.request_key)
                return

            stderr_text = self._read_text_if_exists(stderr_path)
            raw_response = {}
            if response_path.exists():
                try:
                    raw_response = json.loads(response_path.read_text(encoding="utf-8"))
                except Exception:
                    raw_response = {}
            if proc.returncode != 0:
                if isinstance(raw_response, dict) and raw_response:
                    self.failed.emit(
                        self.request_key,
                        str(raw_response.get("error") or self._format_subprocess_failure(proc.returncode, stderr_text)),
                    )
                else:
                    self.failed.emit(self.request_key, self._format_subprocess_failure(proc.returncode, stderr_text))
                return

            if not response_path.exists():
                self.failed.emit(self.request_key, tr("GOES overlay helper exited without producing a response."))
                return

            if not bool(raw_response.get("ok")):
                self.failed.emit(self.request_key, str(raw_response.get("error") or tr("Could not load GOES XRS data.")))
                return

            payload = goes_overlay_payload_from_dict(dict(raw_response.get("payload") or {}))
        except Exception as exc:
            if self._cancel_requested:
                self.cancelled.emit(self.request_key)
                return
            self.failed.emit(self.request_key, str(exc))
            return
        finally:
            self._terminate_process(proc)
            for path in (request_path, response_path, stderr_path):
                try:
                    path.unlink(missing_ok=True)
                except Exception:
                    pass
            try:
                temp_dir.rmdir()
            except Exception:
                pass

        if self._cancel_requested:
            self.cancelled.emit(self.request_key)
            return
        self.finished.emit(self.request_key, payload)


class BatchProcessWorker(QObject):
    progress_text = Signal(str)
    progress_range = Signal(int, int)
    progress_value = Signal(int)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        input_dir: str,
        output_dir: str,
        cmap_name: str = "Custom",
        output_mode: str = "background_subtracted",
        background_method: str = "mean",
        cold_digits: float = 0.0,
        view_config: dict | None = None,
    ):
        super().__init__()
        self.input_dir = str(input_dir or "").strip()
        self.output_dir = str(output_dir or "").strip()
        self.cmap_name = str(cmap_name or "").strip() or "Custom"
        mode = str(output_mode or "").strip().lower()
        self.output_mode = "raw" if mode == "raw" else "background_subtracted"
        self.background_method = normalize_background_method(background_method)
        try:
            self.cold_digits = float(cold_digits)
        except Exception:
            self.cold_digits = 0.0
        try:
            self.view_config = normalize_view_config(view_config) if view_config else None
            if isinstance(view_config, dict) and not bool(view_config.get("_include_visual", True)):
                self.view_config["_include_visual"] = False
        except Exception:
            self.view_config = None
        self.effective_cmap_name = self.cmap_name
        try:
            if self.view_config and bool(self.view_config.get("_include_visual", True)):
                visual_cmap = str((self.view_config.get("visual") or {}).get("cmap") or "").strip()
                if visual_cmap:
                    self.effective_cmap_name = visual_cmap
        except Exception:
            self.effective_cmap_name = self.cmap_name
        self._cancel_requested = False

    @Slot()
    def request_cancel(self):
        self._cancel_requested = True

    @Slot()
    def run(self):
        if not self.input_dir:
            self.failed.emit(tr("Input folder is required."))
            return
        if not self.output_dir:
            self.failed.emit(tr("Output folder is required."))
            return
        if not os.path.isdir(self.input_dir):
            self.failed.emit(tr("Input folder does not exist."))
            return

        try:
            os.makedirs(self.output_dir, exist_ok=True)
        except Exception as e:
            self.failed.emit(tr("Could not create output folder:\n{error}").format(error=e))
            return

        try:
            files = list_fit_files(self.input_dir, recursive=False)
        except Exception as e:
            self.failed.emit(tr("Could not list FIT files:\n{error}").format(error=e))
            return

        total = len(files)
        self.progress_range.emit(0, max(0, total))
        self.progress_value.emit(0)

        if total == 0:
            self.progress_text.emit(tr("No FIT files found in selected input folder."))
            self.finished.emit(
                {
                    "kind": "batch",
                    "input_dir": self.input_dir,
                    "output_dir": self.output_dir,
                    "total": 0,
                    "processed": 0,
                    "succeeded": 0,
                    "failed": 0,
                    "cancelled": False,
                    "output_mode": self.output_mode,
                    "background_method": self.background_method,
                    "cmap_name": self.effective_cmap_name,
                    "cold_digits": self.cold_digits,
                    "view_config": self.view_config,
                    "locked_axes": bool(self.view_config and self.view_config.get("range")),
                    "results": [],
                    "errors": [],
                    "warnings": [],
                }
            )
            return

        results: list[dict] = []
        errors: list[dict] = []
        warnings: list[dict] = []
        processed = 0

        for idx, file_path in enumerate(files, start=1):
            if self._cancel_requested:
                break

            processed = idx
            base = os.path.basename(file_path)
            self.progress_text.emit(tr("Processing {base} ({idx}/{total})...").format(base=base, idx=idx, total=total))

            try:
                res = load_callisto_fits(file_path, memmap=False)
                # The counts-to-dB constant belongs to the receiver that wrote
                # the file, so it is resolved per file rather than per batch —
                # an ARTEMIS folder and a CALLISTO folder both export correctly.
                instrument_db_scale = db_scale_for_header(res.header0, DEFAULT_DB_SCALE)
                plotutil_db_scale = db_scale_for_header(res.header0, PLOTUTIL_DB_SCALE)
                linear_unit = linear_unit_for_header(res.header0)
                # The spectrum of an image is drawn in its own unit, whatever the view asks for.
                from_image = is_image_header(res.header0)
                if from_image and self.output_mode != "raw" and self.background_method == BACKGROUND_METHOD_PLOTUTIL:
                    raise ValueError(IMAGE_HAS_NO_DB)
                if self.output_mode == "raw":
                    out_data = np.asarray(res.data, dtype=np.float32)
                    title_suffix = "Raw"
                    output_data_units = "digits"
                    output_db_scale = instrument_db_scale
                    default_display_limits = None
                else:
                    out_data = subtract_background(
                        res.data,
                        method=self.background_method,
                        db_scale=plotutil_db_scale,
                    )
                    method_label = background_method_label(self.background_method)
                    title_suffix = f"Background Subtracted ({method_label})"
                    output_data_units = "db" if self.background_method == BACKGROUND_METHOD_PLOTUTIL else "digits"
                    output_db_scale = plotutil_db_scale if output_data_units == "db" else instrument_db_scale
                    default_display_limits = (
                        PLOTUTIL_DISPLAY_LIMITS if self.background_method == BACKGROUND_METHOD_PLOTUTIL else None
                    )

                out_path = build_unique_output_png_path(self.output_dir, base)

                lower = base.lower()
                if lower.endswith(".fit.gz"):
                    title_stem = base[:-7]
                elif lower.endswith(".fits.gz"):
                    title_stem = base[:-8]
                elif lower.endswith(".fit"):
                    title_stem = base[:-4]
                elif lower.endswith(".fits"):
                    title_stem = base[:-5]
                else:
                    title_stem = os.path.splitext(base)[0]

                title = f"{title_stem}-{title_suffix}"
                ut_start_sec = extract_ut_start_sec(res.header0)
                if ut_start_sec is None:
                    ut_start_sec = 0.0
                if self.view_config and self.view_config.get("range") and not locked_view_overlaps_data(
                    res.freqs,
                    res.time,
                    self.view_config,
                ):
                    warnings.append(
                        {
                            "input_path": file_path,
                            "warning": tr("Locked display range does not overlap this file's time/frequency extent."),
                        }
                    )

                save_background_subtracted_png(
                    out_data,
                    res.freqs,
                    res.time,
                    out_path,
                    title,
                    self.effective_cmap_name,
                    ut_start_sec=ut_start_sec,
                    cold_digits=self.cold_digits,
                    db_scale=output_db_scale,
                    data_units=output_data_units,
                    default_display_limits=default_display_limits,
                    view_config=self.view_config,
                    linear_unit=linear_unit,
                    allow_db=not from_image,
                )
                results.append({"input_path": file_path, "output_path": out_path})
            except Exception as e:
                errors.append({"input_path": file_path, "error": str(e)})

            self.progress_value.emit(idx)

        cancelled = self._cancel_requested and processed < total
        if cancelled:
            self.progress_text.emit(tr("Batch processing cancelled."))
        else:
            self.progress_text.emit(tr("Batch processing complete."))

        self.finished.emit(
            {
                "kind": "batch",
                "input_dir": self.input_dir,
                "output_dir": self.output_dir,
                "total": total,
                "processed": processed,
                "succeeded": len(results),
                "failed": len(errors),
                "cancelled": cancelled,
                "output_mode": self.output_mode,
                "background_method": self.background_method,
                "cmap_name": self.effective_cmap_name,
                "cold_digits": self.cold_digits,
                "view_config": self.view_config,
                "locked_axes": bool(self.view_config and self.view_config.get("range")),
                "results": results,
                "errors": errors,
                "warnings": warnings,
            }
        )


class TimelineProbeWorker(QObject, QRunnable):
    """Report whether adjacent observations exist, optionally prefetching them.

    Runs on the global QThreadPool rather than a QThread: probing is an
    unattended background nicety, and a QThread destroyed while its blocking
    HTTP call is still in flight aborts the process.
    """

    finished = Signal(object)

    def __init__(self, state, *, prefetch: bool = False):
        QObject.__init__(self)
        QRunnable.__init__(self)
        self.state = state
        self.prefetch = bool(prefetch)
        self._cancelled = False
        self.setAutoDelete(True)

    def cancel(self) -> None:
        self._cancelled = True

    @Slot()
    def run(self):
        from src.backend.radio import callisto_timeline
        from src.backend.radio.callisto_archive import build_archive_session

        payload = {}
        session = None
        try:
            session = build_archive_session()
            for direction in ("next", "previous"):
                if self._cancelled:
                    return
                available, reason = callisto_timeline.probe_segment(
                    self.state, direction, session=session
                )
                payload[direction] = (available, reason)
                if available and self.prefetch and not self._cancelled:
                    try:
                        callisto_timeline.resolve_segment(
                            self.state, direction, session=session
                        )
                    except Exception:
                        # Prefetch is best-effort; the real fetch will report.
                        pass
        except Exception:
            payload = {}
        finally:
            if session is not None:
                try:
                    session.close()
                except Exception:
                    pass

        if not self._cancelled:
            self.finished.emit(payload)


class TimelineExtendWorker(QObject):
    """Fetch adjacent observations and re-combine the dataset off the GUI thread."""

    progress_text = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, state, direction: str, *, steps: int = 1, combine_options=None):
        super().__init__()
        self.state = state
        self.direction = str(direction)
        self.steps = max(1, int(steps or 1))
        self.combine_options = dict(combine_options or {})

    @Slot()
    def run(self):
        from src.backend.radio import callisto_timeline
        from src.backend.radio.burst_processor import combine_compatible
        from src.backend.radio.callisto_archive import build_archive_session

        state = self.state
        added = 0
        session = None
        try:
            session = build_archive_session()
            for step in range(self.steps):
                self.progress_text.emit(
                    tr("Fetching observation {step} of {steps}...").format(step=step + 1, steps=self.steps)
                )
                try:
                    paths = callisto_timeline.resolve_segment(
                        state, self.direction, session=session
                    )
                except callisto_timeline.TimelineUnavailable as exc:
                    if added == 0:
                        self.failed.emit(str(exc))
                        return
                    # Partial success: keep what we already have.
                    self.progress_text.emit(tr("Stopped after {added}: {error}").format(added=added, error=exc))
                    break

                merged = callisto_timeline.extended_paths(state, paths, self.direction)
                state = callisto_timeline.describe_timeline(merged)
                added += 1
        except Exception as exc:
            self.failed.emit(tr("Could not extend the timeline:\n{error}").format(error=exc))
            return
        finally:
            if session is not None:
                try:
                    session.close()
                except Exception:
                    pass

        if added == 0:
            self.failed.emit(tr("No further observations are available."))
            return

        self.progress_text.emit(tr("Combining..."))
        try:
            combined = combine_compatible(state.paths, **self.combine_options)
        except Exception as exc:
            self.failed.emit(tr("The extended selection could not be combined:\n{error}").format(error=exc))
            return

        try:
            callisto_cache.enforce_cache_limit()
        except Exception:
            pass

        self.finished.emit(
            {
                "combined": combined,
                "direction": self.direction,
                "added": added,
                # Prepending moves the existing samples later on the relative
                # axis; appending leaves them where they were.
                "align": (
                    "end"
                    if self.direction == callisto_timeline.DIRECTION_PREVIOUS
                    else "start"
                ),
            }
        )
