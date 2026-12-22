"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import math
import os
import re
from typing import Any, Mapping, Sequence

import numpy as np

from src.backend.radio.density_models import density_model_label, normalize_density_model
from src.backend.radio.station_names import station_from_filename
from src.backend.session.type_ii_events import speed_values

SUMMARY_SHEET = "Summary"
POINTS_SHEET = "Points"
BVR_SHEET = "BvR"
MODELS_SHEET = "Models"
REPEATS_SHEET = "Repeats"

SUMMARY_HEADERS: tuple[str, ...] = (
    "Date",
    "Station",
    "event_name",
    "upper_session",
    "lower_session",
    "interval_start_UT",
    "interval_end_UT",
    "interval_start_s",
    "interval_end_s",
    "upper_start_freq",
    "lower_start_freq",
    "avg_upper_freq",
    "avg_lower_freq",
    "bandwidth",
    "upper_avg_drift",
    "compression_ratio_X",
    "compression_ratio_X_err",
    "alfven_mach_number_MA",
    "alfven_mach_number_MA_err",
    "shock_speed_initial",
    "alfven_speed_VA_initial",
    "alfven_speed_VA_initial_err",
    "magnetic_field_B_initial",
    "magnetic_field_B_initial_err",
    "shock_speed_average",
    "alfven_speed_VA_average",
    "alfven_speed_VA_average_err",
    "magnetic_field_B_average",
    "magnetic_field_B_average_err",
    "BvR_shock_speed",
    "analyzer_start_freq",
    "fold",
    "density_model",
    "density_band",
    "harmonic_number",
    "t0_s",
    "method",
    "source_session",
    "upper_fit_a",
    "upper_fit_b",
    "upper_R_sq",
    "upper_RMSE",
    "upper_points",
    "lower_fit_a",
    "lower_fit_b",
    "lower_R_sq",
    "lower_RMSE",
    "lower_points",
    "lower_extrapolated",
    "warning",
)
POINTS_HEADERS: tuple[str, ...] = ("Date", "event_name", "interval_UT", "band", "session", "time_s", "time_UT", "freq_MHz")
BVR_HEADERS: tuple[str, ...] = (
    "Date",
    "event_name",
    "interval_UT",
    "height_Rs",
    "magnetic_field_G",
    "alfven_mach_number",
    "alfven_speed_km_s",
    "compression_ratio",
)
#: One row per density model; X and M_A do not depend on it and are in Summary.
MODELS_HEADERS: tuple[str, ...] = (
    "Date",
    "event_name",
    "interval_UT",
    "source_session",
    "density_model",
    "used_in_summary",
    "fold",
    *(
        f"{column}_{mode}{suffix}"
        for mode in ("initial", "average")
        for column in ("shock_speed", "shock_height", "alfven_speed_VA", "magnetic_field_B")
        for suffix in ("", "_err")
    ),
)


#: Only for events picked several times: the spread of the attempts beside the error of the results.
REPEATS_HEADERS: tuple[str, ...] = (
    "Date",
    "event_name",
    "interval_UT",
    "attempts",
    "quantity",
    "unit",
    "shock_speed",
    "mean",
    "spread",
    "error_of_results",
)


def _finite_or_none(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def format_ut_clock(ut_start_sec: float | None, seconds: Any, *, decimals: int = 0) -> str:
    """``HH:MM:SS`` (UT) of ``seconds`` after ``ut_start_sec``; empty when either is unknown."""
    start = _finite_or_none(ut_start_sec)
    offset = _finite_or_none(seconds)
    if start is None or offset is None:
        return ""
    total = (start + offset) % 86400.0
    scale = 10 ** max(0, int(decimals))
    total = round(total * scale) / scale
    if total >= 86400.0:
        total -= 86400.0
    hours = int(total // 3600)
    minutes = int((total % 3600) // 60)
    secs = total - hours * 3600 - minutes * 60
    if decimals > 0:
        width = 3 + int(decimals)
        return f"{hours:02d}:{minutes:02d}:{secs:0{width}.{int(decimals)}f}"
    return f"{hours:02d}:{minutes:02d}:{int(round(secs)):02d}"


def date_from_filename(filename: str | None) -> str:
    """``YYYY-MM-DD`` from an e-CALLISTO name such as ``GAURI_20141105_...``."""
    match = re.search(r"_(\d{4})(\d{2})(\d{2})(?:_|$)", os.path.basename(str(filename or "")))
    if not match:
        return "UNKNOWN"
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def _fit_values(fit: Mapping[str, Any] | None) -> tuple[Any, Any, Any, Any, Any]:
    src = dict(fit or {})
    count = src.get("point_count")
    return (
        _finite_or_none(src.get("a")),
        _finite_or_none(src.get("b")),
        _finite_or_none(src.get("r2")),
        _finite_or_none(src.get("rmse")),
        int(count) if count else None,
    )


def summary_row(payload: Mapping[str, Any]) -> list[Any]:
    """The Summary sheet row, in ``SUMMARY_HEADERS`` order; numbers stay numbers."""
    filename = str(payload.get("filename") or "")
    results = dict(payload.get("results") or {})
    inputs = dict(payload.get("analysis_inputs") or {})
    ut_start = payload.get("ut_start_sec")
    t_start = _finite_or_none(results.get("start_time_s"))
    t_end = _finite_or_none(results.get("end_time_s"))
    speed_mode = str(inputs.get("speed_mode") or "initial")
    by_speed = speed_values(results, inputs)
    density = payload.get("density_model")
    method = int(_finite_or_none(results.get("method_version")) or 0)
    upper = _fit_values(payload.get("upper_fit"))
    lower = _fit_values(payload.get("lower_fit"))
    return [
        str(payload.get("date") or date_from_filename(filename)),
        str(payload.get("station") or station_from_filename(filename)),
        str(payload.get("event_name") or ""),
        str(payload.get("upper_session") or ""),
        str(payload.get("lower_session") or ""),
        format_ut_clock(ut_start, t_start),
        format_ut_clock(ut_start, t_end),
        t_start,
        t_end,
        _finite_or_none(results.get("upper_start_freq_mhz")),
        _finite_or_none(results.get("lower_start_freq_mhz")),
        _finite_or_none(results.get("avg_upper_freq_mhz")),
        _finite_or_none(results.get("avg_lower_freq_mhz")),
        _finite_or_none(results.get("bandwidth_mhz")),
        _finite_or_none(results.get("upper_avg_drift_mhz_s")),
        _finite_or_none(results.get("compression_ratio")),
        _finite_or_none(results.get("compression_ratio_err")),
        _finite_or_none(results.get("alfven_mach_number")),
        _finite_or_none(results.get("alfven_mach_number_err")),
        _finite_or_none(inputs.get("initial_shock_speed_km_s")),
        *by_speed["initial"].values(),
        _finite_or_none(inputs.get("avg_shock_speed_km_s")),
        *by_speed["average"].values(),
        speed_mode,
        _finite_or_none(inputs.get("start_freq_mhz")),
        int(inputs.get("fold") or 1),
        density_model_label(normalize_density_model(density)) if density else "",
        # Results from before 3.4.0 (method 1) took the density at the Analyzer's start frequency.
        str(results.get("density_band") or "") if method else "",
        int(_finite_or_none(inputs.get("harmonic_number")) or 1),
        _finite_or_none(dict(payload.get("upper_fit") or {}).get("t0_s")) or 0.0,
        method or 1,
        str(payload.get("source_session") or ""),
        *upper,
        *lower,
        bool(results.get("lower_extrapolated", False)),
        str(results.get("warning") or ""),
    ]


def point_rows(payload: Mapping[str, Any]) -> list[list[Any]]:
    """One Points row per picked point: upper band first, then lower, in time order."""
    date, interval = _event_tags(payload)
    name = str(payload.get("event_name") or "")
    ut_start = payload.get("ut_start_sec")
    rows: list[list[Any]] = []
    for band in ("upper", "lower"):
        session = str(payload.get(f"{band}_session") or "")
        points = [
            (t, f)
            for t, f in ((_finite_or_none(p[0]), _finite_or_none(p[1])) for p in list(payload.get(f"{band}_points") or []))
            if t is not None and f is not None
        ]
        for t, f in sorted(points):
            rows.append([date, name, interval, band, session, t, format_ut_clock(ut_start, t, decimals=2), f])
    return rows


def bvr_rows(payload: Mapping[str, Any]) -> list[list[Any]]:
    """The magnetic field against shock height, when a profile was supplied."""
    profile = dict(payload.get("bvr_profile") or {})
    keys = ("heights_rs", "magnetic_field_g", "alfven_mach_number", "alfven_speed_km_s", "compression_ratio")
    columns = [np.asarray(profile.get(key, []), dtype=float).reshape(-1) for key in keys]
    size = min((column.size for column in columns), default=0)
    if size == 0:
        return []
    date, interval = _event_tags(payload)
    rows = []
    for index in range(size):
        values = [_finite_or_none(column[index]) for column in columns]
        if values[0] is None or values[1] is None:
            continue
        rows.append([date, str(payload.get("event_name") or ""), interval, *values])
    return rows


def model_rows(payload: Mapping[str, Any]) -> list[list[Any]]:
    """Shock speed, height, V_A and B with each density model, when a comparison was supplied."""
    comparison = dict(payload.get("model_comparison") or {})
    date, interval = _event_tags(payload)
    return [
        [
            date,
            str(payload.get("event_name") or ""),
            interval,
            str(payload.get("source_session") or ""),
            density_model_label(row["density_model"]),
            row["density_model"] == comparison.get("density_model"),
            int(comparison.get("fold") or 1),
            *(
                _finite_or_none(row[mode].get(key))
                for mode in ("initial", "average")
                for key in (
                    "shock_speed_km_s", "shock_speed_err_km_s", "shock_height_rs", "shock_height_err_rs",
                    "alfven_speed_km_s", "alfven_speed_err_km_s", "magnetic_field_g", "magnetic_field_err_g",
                )
            ),
        ]
        for row in comparison.get("rows") or ()
    ]


def repeat_rows(payload: Mapping[str, Any]) -> list[list[Any]]:
    """Mean and spread of the repeated picks, once there are enough of them."""
    repeats = dict(payload.get("repeatability") or {})
    date, interval = _event_tags(payload)
    return [
        [
            date,
            str(payload.get("event_name") or ""),
            interval,
            len(row["values"]),
            row["name"],
            row["unit"],
            row["speed_mode"],
            _finite_or_none(row["mean"]),
            _finite_or_none(row["spread"]),
            _finite_or_none(row["error"]),
        ]
        for row in repeats.get("rows") or ()
        if row["spread"] is not None
    ]


def _event_tags(payload: Mapping[str, Any]) -> tuple[str, str]:
    """Date and UT interval, to tell events apart once rows are appended to one workbook."""
    results = dict(payload.get("results") or {})
    ut_start = payload.get("ut_start_sec")
    date = str(payload.get("date") or date_from_filename(payload.get("filename")))
    start = format_ut_clock(ut_start, results.get("start_time_s"))
    end = format_ut_clock(ut_start, results.get("end_time_s"))
    if start and end:
        interval = f"{start}-{end}"
    else:
        t0 = _finite_or_none(results.get("start_time_s"))
        t1 = _finite_or_none(results.get("end_time_s"))
        interval = f"{t0:.1f}-{t1:.1f} s" if t0 is not None and t1 is not None else ""
    return date, interval


def _header_of(ws) -> tuple[str, ...]:
    row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
    return tuple(str(value) if value is not None else "" for value in row)


def _sheet_for(wb, name: str, headers: Sequence[str]):
    """The sheet to write into, created with its header row when missing."""
    if name in wb.sheetnames:
        ws = wb[name]
        current = tuple(h for h in _header_of(ws) if h)
        if current and current != tuple(headers):
            raise ValueError(
                f"The '{name}' sheet of this workbook has different columns. "
                "Choose a workbook made by this version of the Type II band-splitting export."
            )
        if not current:
            ws.append(list(headers))
        return ws
    ws = wb.create_sheet(name)
    ws.append(list(headers))
    return ws


def event_payloads(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One payload per band-splitting event: the shared file details with each event's own data."""
    events = [event for event in (payload.get("events") or []) if isinstance(event, Mapping)]
    if not events:
        return [dict(payload)]
    shared = {key: value for key, value in payload.items() if key != "events"}
    return [{**shared, **dict(event)} for event in events]


def write_type_ii_workbook(path: str, payload: Mapping[str, Any], *, append: bool = False) -> None:
    """Write (or append to) a band-splitting workbook: Summary, Points, BvR, Models and Repeats sheets.

    ``payload`` holds ``filename``, ``ut_start_sec`` and optionally ``date`` and
    ``station``, and either one event's data or ``events``: a list of them,
    one Summary row each. An event has ``event_name``, ``upper_session``/
    ``lower_session``, ``source_session``, ``results``, ``analysis_inputs``,
    ``upper_fit``/``lower_fit``, ``upper_points``/``lower_points``,
    ``density_model``, ``bvr_profile``, ``model_comparison`` and
    ``repeatability``. With ``append`` the rows are added to an existing
    workbook whose sheets have the same columns; the workbook is left
    untouched when they do not.
    """
    from openpyxl import Workbook, load_workbook

    if append:
        wb = load_workbook(path)
        if SUMMARY_SHEET not in wb.sheetnames:
            raise ValueError("This workbook has no 'Summary' sheet from the Type II band-splitting export.")
    else:
        wb = Workbook()
        wb.remove(wb.active)

    events = event_payloads(payload)
    summary = _sheet_for(wb, SUMMARY_SHEET, SUMMARY_HEADERS)
    points = _sheet_for(wb, POINTS_SHEET, POINTS_HEADERS)
    profiles = [bvr_rows(event) for event in events]
    has_profile = any(profiles)
    bvr = _sheet_for(wb, BVR_SHEET, BVR_HEADERS) if has_profile or BVR_SHEET in wb.sheetnames else None
    extras = [
        (_sheet_for(wb, name, headers), rows)
        for name, headers, rows in (
            (MODELS_SHEET, MODELS_HEADERS, [row for event in events for row in model_rows(event)]),
            (REPEATS_SHEET, REPEATS_HEADERS, [row for event in events for row in repeat_rows(event)]),
        )
        if rows or name in wb.sheetnames
    ]

    for event, profile in zip(events, profiles):
        summary.append(summary_row(event))
        for row in point_rows(event):
            points.append(row)
        if bvr is not None:
            for row in profile:
                bvr.append(row)
    for sheet, rows in extras:
        for row in rows:
            sheet.append(row)
    wb.save(path)


#: The ``format`` field of a band-splitting JSON export.
JSON_FORMAT_ID = "e-callisto-type-ii-band-splitting"


def type_ii_tables(payload: Mapping[str, Any]) -> dict[str, tuple[Sequence[str], list[list[Any]]]]:
    """The Summary, Points, BvR, Models and Repeats tables of every event in ``payload``."""
    events = event_payloads(payload)
    return {
        SUMMARY_SHEET: (SUMMARY_HEADERS, [summary_row(event) for event in events]),
        POINTS_SHEET: (POINTS_HEADERS, [row for event in events for row in point_rows(event)]),
        BVR_SHEET: (BVR_HEADERS, [row for event in events for row in bvr_rows(event)]),
        MODELS_SHEET: (MODELS_HEADERS, [row for event in events for row in model_rows(event)]),
        REPEATS_SHEET: (REPEATS_HEADERS, [row for event in events for row in repeat_rows(event)]),
    }


def write_type_ii_export(path: str, payload: Mapping[str, Any], *, append: bool = False) -> list[str]:
    """Write the band-splitting results as .xlsx, .csv, .txt or .json, from the extension of ``path``.

    Returns the files written: a CSV export puts Points and BvR in
    ``<stem>_points.csv`` and ``<stem>_bvr.csv`` beside the Summary file.
    """
    from src.backend.common.table_export import export_format, write_tables

    if export_format(path) == "xlsx":
        write_type_ii_workbook(path, payload, append=append)
        return [path]
    return write_tables(
        path,
        type_ii_tables(payload),
        append=append,
        format_id=JSON_FORMAT_ID,
        title="e-CALLISTO FITS Analyzer: Type II band-splitting results",
    )
