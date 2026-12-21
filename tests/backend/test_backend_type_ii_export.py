"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Type II band-splitting Excel export (src/backend/radio/type_ii_export.py)
and the shared station lookup (src/backend/radio/station_names.py).
"""

from __future__ import annotations

import numpy as np
import pytest

openpyxl = pytest.importorskip("openpyxl")

from src.backend.radio.station_names import station_from_filename
from src.backend.radio.type_ii_export import (
    BVR_HEADERS,
    POINTS_HEADERS,
    SUMMARY_HEADERS,
    date_from_filename,
    format_ut_clock,
    write_type_ii_workbook,
)

# 09:29:58 UT, the start of the GAURI 2014-11-05 combined file.
UT_START = 9 * 3600 + 29 * 60 + 58


def _payload(**overrides):
    payload = {
        "filename": "GAURI_20141105_combined_time",
        "ut_start_sec": UT_START,
        "results": {
            "start_time_s": 937.0,
            "end_time_s": 1102.0,
            "upper_start_freq_mhz": 250.0,
            "lower_start_freq_mhz": 210.0,
            "avg_upper_freq_mhz": 200.0,
            "avg_lower_freq_mhz": 165.0,
            "bandwidth_mhz": 35.0,
            "upper_avg_drift_mhz_s": -0.9,
            "compression_ratio": 1.469,
            "alfven_mach_number": 1.36,
            "alfven_speed_km_s": 744.4,
            "magnetic_field_g": 1.2,
            "lower_extrapolated": False,
            "warning": "",
        },
        "analysis_inputs": {
            "initial_shock_speed_km_s": 1012.47,
            "avg_shock_speed_km_s": 1080.48,
            "start_freq_mhz": 121.39,
            "fold": 2,
            "speed_mode": "initial",
        },
        "density_model": "newkirk",
        "analyzer_run_label": "Run 1 · 09:45:44–09:47:35 UT · f₀ 121.4 MHz · fold 2",
        "upper_fit": {"a": 1.06e17, "b": 4.91, "r2": 0.93, "rmse": 8.26, "point_count": 3},
        "lower_fit": {"a": 4.16e17, "b": 5.14, "r2": 0.95, "rmse": 5.81, "point_count": 2},
        "upper_points": [(1000.0, 200.0), (950.0, 250.0), (1050.0, 160.0)],
        "lower_points": [(950.0, 210.0), (1040.0, 130.0)],
        "bvr_profile": {
            "heights_rs": np.array([1.02, 1.08, 1.14]),
            "magnetic_field_g": np.array([9.3, 6.8, 5.2]),
            "alfven_mach_number": np.array([1.3, 1.35, 1.4]),
            "alfven_speed_km_s": np.array([780.0, 750.0, 720.0]),
            "compression_ratio": np.array([1.4, 1.45, 1.5]),
        },
    }
    payload.update(overrides)
    return payload


def _rows(ws):
    return list(ws.iter_rows(values_only=True))


@pytest.mark.parametrize(
    ("name", "station"),
    [
        ("GAURI_20141105_combined_time", "INDIA-GAURI"),
        ("GAURI_20141105_092958_59.fit.gz", "INDIA-GAURI"),
        ("INDIA-GAURI_20141105_092958_59.fit.gz", "INDIA-GAURI"),
        ("MEXICO-LANCE-A_20200101_000000_01.fit", "MEXICO-LANCE-A"),
        ("BANTING_20200101_000000_01.fit", "Malaysia_Banting"),
        ("NEWSITE_20200101_000000_01.fit", "NEWSITE"),
        ("dynamic_spectrum", "UNKNOWN"),
        ("", "UNKNOWN"),
    ],
)
def test_station_from_filename_reads_archive_codes_and_full_names(name, station):
    assert station_from_filename(name) == station


def test_ut_clock_and_date_helpers():
    assert format_ut_clock(UT_START, 937.0) == "09:45:35"
    assert format_ut_clock(UT_START, 937.456, decimals=2) == "09:45:35.46"
    assert format_ut_clock(86399.6, 0.0) == "00:00:00"
    assert format_ut_clock(None, 5.0) == ""
    assert format_ut_clock(UT_START, float("nan")) == ""
    assert date_from_filename("GAURI_20141105_combined_time") == "2014-11-05"
    assert date_from_filename("demo.fit") == "UNKNOWN"


def test_workbook_has_summary_points_and_bvr_sheets_with_numbers(tmp_path):
    path = tmp_path / "split.xlsx"
    write_type_ii_workbook(str(path), _payload())

    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Summary", "Points", "BvR"]

    summary = _rows(wb["Summary"])
    assert summary[0] == SUMMARY_HEADERS
    assert len(summary) == 2
    row = dict(zip(SUMMARY_HEADERS, summary[1]))
    assert row["Date"] == "2014-11-05"
    assert row["Station"] == "INDIA-GAURI"
    assert row["interval_start_UT"] == "09:45:35"
    assert row["interval_end_UT"] == "09:48:20"
    assert row["compression_ratio_X"] == pytest.approx(1.469)
    assert row["alfven_mach_number_MA"] == pytest.approx(1.36)
    assert row["alfven_speed_VA"] == pytest.approx(744.4)
    assert row["magnetic_field_B"] == pytest.approx(1.2)
    assert row["shock_speed_used"] == pytest.approx(1012.47)
    assert row["shock_speed_mode"] == "initial"
    assert row["fold"] == 2
    assert row["analyzer_run"].startswith("Run 1")
    assert row["upper_fit_b"] == pytest.approx(4.91)
    assert row["lower_points"] == 2
    assert row["lower_extrapolated"] is False
    assert isinstance(row["magnetic_field_B"], float)

    points = _rows(wb["Points"])
    assert points[0] == POINTS_HEADERS
    assert [(r[2], r[3]) for r in points[1:]] == [
        ("upper", 950.0), ("upper", 1000.0), ("upper", 1050.0), ("lower", 950.0), ("lower", 1040.0),
    ]
    assert points[1][1] == "09:45:35-09:48:20"
    assert points[1][4] == "09:45:48.00"

    bvr = _rows(wb["BvR"])
    assert bvr[0] == BVR_HEADERS
    assert [r[2] for r in bvr[1:]] == pytest.approx([1.02, 1.08, 1.14])


def test_average_speed_mode_reports_the_average_speed(tmp_path):
    payload = _payload()
    payload["analysis_inputs"] = dict(payload["analysis_inputs"], speed_mode="average")
    path = tmp_path / "avg.xlsx"
    write_type_ii_workbook(str(path), payload)
    row = dict(zip(SUMMARY_HEADERS, _rows(openpyxl.load_workbook(path)["Summary"])[1]))
    assert row["shock_speed_used"] == pytest.approx(1080.48)
    assert row["shock_speed_mode"] == "average"


def test_append_adds_rows_and_refuses_other_workbooks(tmp_path):
    path = tmp_path / "split.xlsx"
    write_type_ii_workbook(str(path), _payload())
    write_type_ii_workbook(str(path), _payload(bvr_profile=None), append=True)

    wb = openpyxl.load_workbook(path)
    assert len(_rows(wb["Summary"])) == 3
    assert len(_rows(wb["Points"])) == 1 + 2 * 5
    assert len(_rows(wb["BvR"])) == 1 + 3

    other = tmp_path / "analyzer.xlsx"
    foreign = openpyxl.Workbook()
    foreign.active.append(["Date", "Station", "Best_fit"])
    foreign.save(other)
    with pytest.raises(ValueError):
        write_type_ii_workbook(str(other), _payload(), append=True)

    foreign = openpyxl.Workbook()
    foreign.active.title = "Summary"
    foreign.active.append(["Date", "Station", "Best_fit"])
    foreign.save(other)
    with pytest.raises(ValueError):
        write_type_ii_workbook(str(other), _payload(), append=True)
    assert _rows(openpyxl.load_workbook(other)["Summary"]) == [("Date", "Station", "Best_fit")]


def test_workbook_without_ut_start_or_profile(tmp_path):
    path = tmp_path / "plain.xlsx"
    write_type_ii_workbook(str(path), _payload(ut_start_sec=None, bvr_profile=None, filename="demo"))
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Summary", "Points"]
    row = dict(zip(SUMMARY_HEADERS, _rows(wb["Summary"])[1]))
    assert row["interval_start_UT"] is None or row["interval_start_UT"] == ""
    assert row["interval_start_s"] == pytest.approx(937.0)
    assert row["Station"] == "UNKNOWN"
    assert _rows(wb["Points"])[1][1] == "937.0-1102.0 s"
