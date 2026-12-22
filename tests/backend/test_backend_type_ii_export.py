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
    summary_row,
    write_type_ii_export,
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
        "event_name": "B1/B2",
        "upper_session": "B1",
        "lower_session": "B2",
        "source_session": "B1",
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
    assert row["shock_speed_initial"] == pytest.approx(1012.47)
    assert row["alfven_speed_VA_initial"] == pytest.approx(744.4)
    assert row["magnetic_field_B_initial"] == pytest.approx(1.2)
    # Both follow the shock speed, so the average speed's values are known too.
    assert row["shock_speed_average"] == pytest.approx(1080.48)
    assert row["alfven_speed_VA_average"] == pytest.approx(744.4 * 1080.48 / 1012.47)
    assert row["magnetic_field_B_average"] == pytest.approx(1.2 * 1080.48 / 1012.47)
    assert row["BvR_shock_speed"] == "initial"
    assert row["fold"] == 2
    assert row["event_name"] == "B1/B2"
    assert row["upper_session"] == "B1"
    assert row["lower_session"] == "B2"
    assert row["source_session"] == "B1"
    assert row["upper_fit_b"] == pytest.approx(4.91)
    assert row["lower_points"] == 2
    assert row["lower_extrapolated"] is False
    assert isinstance(row["magnetic_field_B_initial"], float)
    # Results without a method_version are from before 3.4.0.
    assert row["method"] == 1
    assert row["density_band"] is None and row["magnetic_field_B_initial_err"] is None

    points = _rows(wb["Points"])
    assert points[0] == POINTS_HEADERS
    point_rows = [dict(zip(POINTS_HEADERS, r)) for r in points[1:]]
    assert [(r["band"], r["time_s"]) for r in point_rows] == [
        ("upper", 950.0), ("upper", 1000.0), ("upper", 1050.0), ("lower", 950.0), ("lower", 1040.0),
    ]
    assert [r["session"] for r in point_rows] == ["B1", "B1", "B1", "B2", "B2"]
    assert point_rows[0]["event_name"] == "B1/B2"
    assert point_rows[0]["interval_UT"] == "09:45:35-09:48:20"
    assert point_rows[0]["time_UT"] == "09:45:48.00"

    bvr = _rows(wb["BvR"])
    assert bvr[0] == BVR_HEADERS
    assert [dict(zip(BVR_HEADERS, r))["height_Rs"] for r in bvr[1:]] == pytest.approx([1.02, 1.08, 1.14])
    assert {dict(zip(BVR_HEADERS, r))["event_name"] for r in bvr[1:]} == {"B1/B2"}


def test_results_of_the_average_speed_go_in_its_columns():
    payload = _payload()
    payload["analysis_inputs"] = dict(payload["analysis_inputs"], speed_mode="average")
    payload["results"] = dict(payload["results"], alfven_speed_km_s=1080.48 / 1.36)
    row = dict(zip(SUMMARY_HEADERS, summary_row(payload)))
    assert row["magnetic_field_B_average"] == pytest.approx(1.2)
    assert row["alfven_speed_VA_initial"] == pytest.approx(1012.47 / 1.36)
    assert row["magnetic_field_B_initial"] == pytest.approx(1.2 * 1012.47 / 1080.48)
    assert row["BvR_shock_speed"] == "average"


def test_values_that_do_not_belong_to_the_shock_speeds_are_not_converted():
    payload = _payload()
    payload["results"] = dict(payload["results"], alfven_speed_km_s=300.0)
    row = dict(zip(SUMMARY_HEADERS, summary_row(payload)))
    assert row["alfven_speed_VA_initial"] == pytest.approx(300.0)
    assert row["alfven_speed_VA_average"] is None and row["magnetic_field_B_average"] is None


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
    assert dict(zip(POINTS_HEADERS, _rows(wb["Points"])[1]))["interval_UT"] == "937.0-1102.0 s"


def test_several_events_give_one_summary_row_each(tmp_path):
    first = _payload()
    second = _payload(
        event_name="A1f/A1h",
        upper_session="A1f",
        lower_session="A1h",
        source_session="A1f",
        bvr_profile=None,
        results=dict(first["results"], compression_ratio=1.21, start_time_s=1500.0, end_time_s=1580.0),
    )
    shared = {key: first[key] for key in ("filename", "ut_start_sec")}
    events = [{k: v for k, v in item.items() if k not in shared} for item in (first, second)]
    path = tmp_path / "events.xlsx"
    write_type_ii_workbook(str(path), dict(shared, events=events))

    wb = openpyxl.load_workbook(path)
    summary = [dict(zip(SUMMARY_HEADERS, r)) for r in _rows(wb["Summary"])[1:]]
    assert [r["event_name"] for r in summary] == ["B1/B2", "A1f/A1h"]
    assert [r["compression_ratio_X"] for r in summary] == pytest.approx([1.469, 1.21])
    assert summary[1]["upper_session"] == "A1f"
    points = [dict(zip(POINTS_HEADERS, r)) for r in _rows(wb["Points"])[1:]]
    assert {r["event_name"] for r in points} == {"B1/B2", "A1f/A1h"}
    assert {r["session"] for r in points if r["event_name"] == "A1f/A1h"} == {"A1f", "A1h"}
    bvr = [dict(zip(BVR_HEADERS, r)) for r in _rows(wb["BvR"])[1:]]
    assert {r["event_name"] for r in bvr} == {"B1/B2"}


def test_append_refuses_a_workbook_from_the_one_event_export(tmp_path):
    path = tmp_path / "old.xlsx"
    old = openpyxl.Workbook()
    old.active.title = "Summary"
    old.active.append(["Date", "Station", "interval_start_UT", "analyzer_run"])
    old.save(path)
    with pytest.raises(ValueError, match="this version"):
        write_type_ii_workbook(str(path), _payload(), append=True)


# --- CSV, TXT and JSON ---------------------------------------------------------------


def _two_events():
    first = _payload()
    second = _payload(event_name="A1f/A1h", upper_session="A1f", lower_session="A1h", bvr_profile=None)
    shared = {key: first[key] for key in ("filename", "ut_start_sec")}
    return dict(shared, events=[{k: v for k, v in item.items() if k not in shared} for item in (first, second)])


def test_csv_export_writes_summary_with_points_and_bvr_beside_it(tmp_path):
    import csv

    path = tmp_path / "split.csv"
    written = write_type_ii_export(str(path), _two_events())
    assert [p.split("\\")[-1].split("/")[-1] for p in written] == ["split.csv", "split_points.csv", "split_bvr.csv"]
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert tuple(rows[0]) == SUMMARY_HEADERS
    summary = [dict(zip(rows[0], row)) for row in rows[1:]]
    assert [row["event_name"] for row in summary] == ["B1/B2", "A1f/A1h"]
    assert float(summary[0]["compression_ratio_X"]) == pytest.approx(1.469)
    with open(tmp_path / "split_points.csv", newline="", encoding="utf-8") as handle:
        assert tuple(next(csv.reader(handle))) == POINTS_HEADERS

    # Appending adds rows; another CSV is refused and left as it was.
    write_type_ii_export(str(path), _payload(), append=True)
    with open(path, newline="", encoding="utf-8") as handle:
        assert len(list(csv.reader(handle))) == 4
    other = tmp_path / "other.csv"
    other.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        write_type_ii_export(str(other), _payload(), append=True)
    assert other.read_text(encoding="utf-8") == "a,b\n1,2\n"
    assert not (tmp_path / "other_points.csv").exists()


def test_txt_export_has_a_tab_separated_section_per_table(tmp_path):
    path = tmp_path / "split.txt"
    write_type_ii_export(str(path), _two_events())
    text = path.read_text(encoding="utf-8")
    for name in ("# Summary", "# Points", "# BvR"):
        assert name in text
    lines = text.splitlines()
    header = lines[lines.index("# Summary") + 1].split("\t")
    assert tuple(header) == SUMMARY_HEADERS
    first = dict(zip(header, lines[lines.index("# Summary") + 2].split("\t")))
    assert first["event_name"] == "B1/B2" and first["Station"] == "INDIA-GAURI"

    write_type_ii_export(str(path), _payload(), append=True)
    assert path.read_text(encoding="utf-8").count("# Summary") == 2
    foreign = tmp_path / "notes.txt"
    foreign.write_text("my notes\n", encoding="utf-8")
    with pytest.raises(ValueError):
        write_type_ii_export(str(foreign), _payload(), append=True)


def test_json_export_keeps_numbers_and_appends_events(tmp_path):
    import json

    path = tmp_path / "split.json"
    write_type_ii_export(str(path), _two_events())
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["format"] == "e-callisto-type-ii-band-splitting"
    summary = document["tables"]["Summary"]
    assert [row["event_name"] for row in summary] == ["B1/B2", "A1f/A1h"]
    assert summary[0]["magnetic_field_B_initial"] == pytest.approx(1.2)
    assert summary[0]["lower_extrapolated"] is False
    assert {row["event_name"] for row in document["tables"]["BvR"]} == {"B1/B2"}
    assert len(document["tables"]["Points"]) == 10

    write_type_ii_export(str(path), _payload(), append=True)
    assert len(json.loads(path.read_text(encoding="utf-8"))["tables"]["Summary"]) == 3
    foreign = tmp_path / "other.json"
    foreign.write_text('{"format": "something else"}', encoding="utf-8")
    with pytest.raises(ValueError):
        write_type_ii_export(str(foreign), _payload(), append=True)


def test_export_picks_the_format_from_the_extension(tmp_path):
    from src.backend.common.table_export import export_format, path_with_extension

    assert write_type_ii_export(str(tmp_path / "x.xlsx"), _payload()) == [str(tmp_path / "x.xlsx")]
    assert openpyxl.load_workbook(tmp_path / "x.xlsx").sheetnames == ["Summary", "Points", "BvR"]
    with pytest.raises(ValueError):
        write_type_ii_export(str(tmp_path / "x.dat"), _payload())
    assert export_format("a/B.JSON") == "json"
    assert path_with_extension("out", "CSV (*.csv)") == "out.csv"
    assert path_with_extension("out.txt", "CSV (*.csv)") == "out.txt"


def test_summary_tells_the_errors_and_how_the_field_was_made():
    payload = _payload(density_model="saito")
    payload["results"] = dict(
        payload["results"],
        compression_ratio_err=0.012,
        alfven_mach_number_err=0.009,
        alfven_speed_err_km_s=41.0,
        magnetic_field_err_g=0.07,
        density_band="lower",
        method_version=2,
    )
    payload["analysis_inputs"] = dict(payload["analysis_inputs"], harmonic_number=2)
    payload["upper_fit"] = dict(payload["upper_fit"], t0_s=120.0)
    row = dict(zip(SUMMARY_HEADERS, summary_row(payload)))
    assert row["compression_ratio_X_err"] == pytest.approx(0.012)
    assert row["alfven_mach_number_MA_err"] == pytest.approx(0.009)
    assert row["alfven_speed_VA_initial_err"] == pytest.approx(41.0)
    assert row["magnetic_field_B_initial_err"] == pytest.approx(0.07)
    assert (row["density_band"], row["harmonic_number"], row["t0_s"], row["method"]) == ("lower", 2, 120.0, 2)


def test_a_workbook_of_the_beta_is_not_appended_to(tmp_path):
    path = tmp_path / "beta.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Summary"
    wb.active.append([name for name in SUMMARY_HEADERS if not name.endswith("_err") and name != "method"])
    wb.save(path)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="different columns"):
        write_type_ii_workbook(str(path), _payload(), append=True)
    assert path.read_bytes() == before
