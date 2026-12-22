"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The same Type II lanes picked several times: mean and spread of the results
(type_ii_events.repeatability), their storage with the event and their export.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from src.backend.radio.type_ii_band_splitting import power_law
from src.backend.radio.type_ii_export import REPEATS_HEADERS, repeat_rows, write_type_ii_export
from src.backend.session import analysis_workspace as W
from src.backend.session.type_ii_events import MIN_ATTEMPTS, evaluate_event, repeat_texts, repeatability

UPPER = {"a": 9.0e3, "b": 0.85}
LOWER = {"a": 7.6e3, "b": 0.85}
TIMES = np.linspace(300.0, 700.0, 14)
INPUTS = {
    "start_freq_mhz": 60.0, "initial_shock_speed_km_s": 900.0, "initial_shock_speed_err_km_s": 45.0,
    "avg_shock_speed_km_s": 700.0, "avg_shock_speed_err_km_s": 30.0, "fold": 1, "density_model": "newkirk",
    "harmonic_number": 1, "t0_s": 0.0, "speed_mode": "initial",
}


def _bands(rng, scatter=0.25):
    return {
        band: {"time_seconds": TIMES, "freqs": power_law(TIMES, **lane) + rng.normal(0.0, scatter, TIMES.size)}
        for band, lane in (("upper", UPPER), ("lower", LOWER))
    }


def _event(attempts, *, seed=1, scatter=0.25):
    rng = np.random.default_rng(seed)
    event = {"id": "e1", "name": "A1", **_bands(rng, scatter), "analysis_inputs": dict(INPUTS), "density_band": "lower"}
    event["results"] = evaluate_event(event)["results"]
    event["repeat_picks"] = [_bands(rng, scatter) for _ in range(attempts)]
    return event


def _row(out, name, mode=""):
    return next(row for row in out["rows"] if row["name"] == name and row["speed_mode"] == mode)


def test_mean_and_spread_are_those_of_the_attempts():
    event = _event(3)
    out = repeatability(event)
    assert out["attempts"] == 4 and out["failed"] == 0
    ratios = [event["results"]["compression_ratio"]] + [
        evaluate_event({**event, **pick})["results"]["compression_ratio"] for pick in event["repeat_picks"]
    ]
    row = _row(out, "X")
    assert row["values"] == pytest.approx(ratios)
    assert row["mean"] == pytest.approx(np.mean(ratios)) and row["spread"] == pytest.approx(np.std(ratios, ddof=1))
    assert row["error"] == pytest.approx(event["results"]["compression_ratio_err"])


def test_a_spread_needs_three_attempts():
    assert repeatability(_event(0)) == {}
    two = repeatability(_event(MIN_ATTEMPTS - 2))
    assert two["attempts"] == 2 and all(row["spread"] is None for row in two["rows"])
    assert repeat_texts(two["rows"][0])[1] == "—"
    assert repeatability(_event(MIN_ATTEMPTS - 1))["rows"][0]["spread"] is not None


def test_the_shock_speed_is_the_same_in_every_attempt():
    out = repeatability(_event(4))
    # V_A = V_s / M_A, so V_A times M_A gives the one shock speed back.
    for mode, speed in (("initial", 900.0), ("average", 700.0)):
        products = np.array(_row(out, "V_A", mode)["values"]) * np.array(_row(out, "M_A")["values"])
        assert products == pytest.approx(np.full(5, speed))
    # Its error is in the error of the results, never in the spread.
    assert _row(out, "V_A", "initial")["error"] > 3 * _row(out, "V_A", "initial")["spread"]


def test_the_error_of_the_fits_agrees_with_the_spread_of_many_picks():
    # Points with a known scatter: the error given for one event must be the spread of many.
    events = [_event(19, seed=seed) for seed in range(4)]
    outs = [repeatability(event) for event in events]
    for name in ("X", "M_A"):
        spread = np.sqrt(np.mean([_row(out, name)["spread"] ** 2 for out in outs]))
        error = np.mean([_row(out, name)["error"] for out in outs])
        assert error == pytest.approx(spread, rel=0.35), name


def test_attempts_without_a_result_are_counted_not_used():
    event = _event(3)
    crossed = {"upper": event["repeat_picks"][0]["lower"], "lower": event["repeat_picks"][0]["upper"]}
    event["repeat_picks"].append(crossed)
    out = repeatability(event)
    assert out["attempts"] == 4 and out["failed"] == 1


def test_results_of_an_earlier_method_are_not_compared():
    event = _event(3)
    event["results"] = {key: value for key, value in event["results"].items() if key != "method_version"}
    assert repeatability(event) == {}


def _saved(event):
    ws = W.normalize_workspace({"sessions": [], "type_ii": {"events": [event], "active_event_id": "e1"}})
    meta, arrays = W.workspace_to_project_payload(ws)
    return W.workspace_from_project_payload(json.loads(json.dumps(meta)), arrays)["type_ii"]["events"][0]


def test_attempts_are_saved_with_the_event_and_optional():
    event = _event(3)
    back = _saved(event)
    assert len(back["repeat_picks"]) == 3
    assert back["repeat_picks"][2]["lower"]["freqs"] == pytest.approx(event["repeat_picks"][2]["lower"]["freqs"])
    # Events without attempts read and write as before.
    assert "repeat_picks" not in _saved(_event(0))
    broken = dict(event, repeat_picks=[{"upper": {"time_seconds": [1.0, 2.0], "freqs": [3.0]}}, "x", None])
    assert "repeat_picks" not in _saved(broken)


def test_the_export_has_the_spread_beside_the_error(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    event = _event(3)
    payload = {
        "filename": "GAURI_20141105_092958_59", "ut_start_sec": 34198.0, "event_name": "A1",
        "results": event["results"], "analysis_inputs": event["analysis_inputs"], "repeatability": repeatability(event),
    }
    path = tmp_path / "split.xlsx"
    write_type_ii_export(str(path), payload)
    rows = list(openpyxl.load_workbook(path)["Repeats"].iter_rows(values_only=True))
    assert rows[0] == REPEATS_HEADERS and len(rows) == 7
    first = dict(zip(REPEATS_HEADERS, rows[1]))
    assert first["quantity"] == "X" and first["attempts"] == 4
    assert first["spread"] == pytest.approx(_row(repeatability(event), "X")["spread"])
    # Too few attempts: nothing to report, and no sheet.
    assert repeat_rows({**payload, "repeatability": repeatability(_event(1))}) == []
