"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

A band-splitting event with every density model: the shared comparison
(density_models.compare_models), V_A and B per model
(type_ii_events.model_comparison), the "Models" export sheet and the report.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.backend.radio.density_models import (
    DENSITY_MODEL_ORDER,
    RSUN_KM,
    compare_models,
    fitted_backbone,
    height_rs_from_frequency,
    shock_parameters,
)
from src.backend.radio.type_ii_band_splitting import power_law
from src.backend.radio.type_ii_export import MODELS_HEADERS, SUMMARY_HEADERS, type_ii_tables, write_type_ii_export
from src.backend.session.analysis_session import normalize_type_ii_session_summary, type_ii_event_inputs
from src.backend.session.type_ii_events import (
    SPEED_MODES,
    compare_session_models,
    evaluate_event,
    model_comparison,
    model_range_text,
)

UPPER = {"a": 9.0e3, "b": 0.85}
LOWER = {"a": 7.6e3, "b": 0.85}
T0 = 40.0
SPAN = (340.0, 740.0)


def _session(model="newkirk", *, fold=2, harmonic=1, session_id="A1", t0=T0):
    """A session summary as the Analyzer would save it."""
    fit = dict(UPPER, std_errs=[60.0, 0.002], r2=0.99, rmse=0.3)
    _t, freq, drift, err = fitted_backbone(
        fit["a"], fit["b"], SPAN[0] - t0, SPAN[1] - t0, a_err=60.0, b_err=0.002
    )
    made = shock_parameters(
        freq / harmonic, drift / harmonic, err / harmonic, freq_err_mhz=0.3 / harmonic, model=model, fold=fold
    )
    shock = {key: value for key, value in made.items() if np.ndim(value) == 0}
    shock.update(start_freq_err_mhz=0.3 / harmonic, harmonic_number=harmonic, harmonic=harmonic == 2)
    return normalize_type_ii_session_summary(
        {
            "id": session_id, "name": session_id, "color": "#ff0000", "shock_summary": shock, "fit_params": fit,
            "fold": fold, "density_model": model, "t0_s": t0,
            "time_range_s": [0.0, SPAN[1]], "fit_range_s": list(SPAN),
        }
    )


def _event(sessions, *, speed_mode="initial", density_band="lower"):
    times = np.linspace(360.0, 700.0, 12)
    rng = np.random.default_rng(4)
    event = {
        "id": "e1", "name": "Event 1",
        "upper": {"time_seconds": times, "freqs": power_law(times - T0, **UPPER) + rng.normal(0, 0.2, times.size)},
        "lower": {"time_seconds": times, "freqs": power_law(times - T0, **LOWER) + rng.normal(0, 0.2, times.size)},
        "analyzer_assignment": {"upper": "A1", "lower": None},
        "analyzer_source_band": "upper",
        "analysis_inputs": {"speed_mode": speed_mode},
        "density_band": density_band,
    }
    event["analysis_inputs"] = type_ii_event_inputs(event, sessions=sessions, fallback_shock={}, fallback_fold=1)
    event.update({key: evaluate_event(event, sessions)[key] for key in ("upper_fit", "lower_fit", "results")})
    return event


def test_compare_models_is_shock_parameters_for_every_model():
    _t, freq, drift, err = fitted_backbone(9.0e3, 0.85, 300.0, 700.0, a_err=60.0, b_err=0.002)
    out = compare_models(freq, drift, err, freq_err_mhz=0.3, fold=2)
    assert tuple(out) == tuple(DENSITY_MODEL_ORDER)
    for key, values in out.items():
        alone = shock_parameters(freq, drift, err, freq_err_mhz=0.3, model=key, fold=2)
        assert values["avg_shock_speed_km_s"] == alone["avg_shock_speed_km_s"]


@pytest.mark.parametrize("model", DENSITY_MODEL_ORDER)
def test_a_shock_of_known_speed_comes_back_with_its_own_model(model):
    # A lane made by a shock at constant speed through ``model``: that model gives the speed back.
    speed, start = 800.0, 1.6
    freqs = np.linspace(20.0, 120.0, 200_001)
    heights = height_rs_from_frequency(freqs, model)
    good = np.isfinite(heights)
    when = np.array([-1.0, 0.0, 1.0])
    # np.interp needs rising heights, which are falling frequencies.
    lane = np.interp(start + speed * when / RSUN_KM, heights[good][::-1], freqs[good][::-1])
    drift = (lane[2] - lane[0]) / 2.0
    out = compare_models(lane[1:2], np.array([drift]), np.array([0.0]), freq_err_mhz=0.0)
    assert out[model]["avg_shock_height_rs"] == pytest.approx(start, abs=1e-4)
    assert out[model]["avg_shock_speed_km_s"] == pytest.approx(speed, rel=2e-3)
    speeds = [values["avg_shock_speed_km_s"] for values in out.values()]
    assert np.nanmax(speeds) / np.nanmin(speeds) > 1.1


@pytest.mark.parametrize("model", DENSITY_MODEL_ORDER)
@pytest.mark.parametrize("harmonic", (1, 2))
def test_each_row_is_what_the_event_gives_with_that_model_in_the_analyzer(model, harmonic):
    shown = _session("newkirk", harmonic=harmonic)
    comparison = model_comparison(_event([shown]), [shown])
    assert comparison["density_model"] == "newkirk" and comparison["fold"] == 2
    row = next(item for item in comparison["rows"] if item["density_model"] == model)

    for mode in SPEED_MODES:
        other = _session(model, harmonic=harmonic)
        direct = _event([other], speed_mode=mode)["results"]
        for key in ("alfven_speed_km_s", "alfven_speed_err_km_s", "magnetic_field_g", "magnetic_field_err_g"):
            assert row[mode][key] == pytest.approx(direct[key], rel=1e-6), (mode, key)


def test_the_comparison_does_not_depend_on_the_speed_chosen_for_the_graph():
    session = _session()
    first = model_comparison(_event([session], speed_mode="initial"), [session])
    second = model_comparison(_event([session], speed_mode="average"), [session])
    for one, two in zip(first["rows"], second["rows"]):
        for mode in SPEED_MODES:
            assert one[mode] == pytest.approx(two[mode], rel=1e-9)


def test_ranges_are_the_lowest_and_highest_model():
    session = _session()
    comparison = model_comparison(_event([session]), [session])
    fields = [row["average"]["magnetic_field_g"] for row in comparison["rows"]]
    assert comparison["ranges"]["average"]["magnetic_field_g"] == (min(fields), max(fields))
    text = model_range_text(comparison, "average")
    assert f"B {min(fields):.3f}–{max(fields):.3f} G" in text and "km/s" in text


def test_no_comparison_when_the_fit_no_longer_gives_the_saved_speed():
    session = _session()
    event = _event([session])
    assert compare_session_models(session)
    changed = dict(session, fit_params=dict(session["fit_params"], a=9.9e3))
    assert compare_session_models(changed) == {}
    assert model_comparison(event, [changed]) == {}
    assert model_comparison(event, [dict(session, fit_params=None)]) == {}
    # Results that belong to other inputs are not rescaled either.
    stale = dict(event, analysis_inputs=dict(event["analysis_inputs"], initial_shock_speed_km_s=5000.0))
    assert model_comparison(stale, [session]) == {}
    assert model_comparison(dict(event, results={}), [session]) == {}


def test_a_summary_from_before_the_fit_range_still_compares():
    # Projects saved earlier hold only the points' range; it is the fit's unless points lie before t0.
    session = _session()
    old = {key: value for key, value in session.items() if key != "fit_range_s"}
    old["time_range_s"] = list(SPAN)
    assert compare_session_models(old).keys() == compare_session_models(session).keys()
    # With points before t0 the range is not the fit's, so the comparison is refused, not wrong.
    old["time_range_s"] = [0.0, SPAN[1]]
    assert compare_session_models(old) == {}


def _payload(event, session):
    return {
        "filename": "ALASKA_20220302_173000_01", "ut_start_sec": 17.5 * 3600,
        "events": [{
            "event_name": event["name"], "source_session": "A1", "results": event["results"],
            "analysis_inputs": event["analysis_inputs"], "density_model": "newkirk",
            "model_comparison": model_comparison(event, [session]),
        }],
    }


def test_the_export_has_a_models_sheet_that_agrees_with_the_summary(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    session = _session()
    path = tmp_path / "split.xlsx"
    write_type_ii_export(str(path), _payload(_event([session]), session))
    book = openpyxl.load_workbook(path)
    rows = list(book["Models"].iter_rows(values_only=True))
    assert rows[0] == MODELS_HEADERS and len(rows) == 6
    used = [dict(zip(MODELS_HEADERS, row)) for row in rows[1:] if row[MODELS_HEADERS.index("used_in_summary")]]
    summary = dict(zip(SUMMARY_HEADERS, list(book["Summary"].iter_rows(values_only=True))[1]))
    assert len(used) == 1
    for key in ("shock_speed_initial", "alfven_speed_VA_initial", "magnetic_field_B_initial", "magnetic_field_B_average_err"):
        assert used[0][key] == pytest.approx(summary[key], rel=1e-9)


def test_rows_can_be_added_to_a_file_made_before_the_models_sheet(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    session = _session()
    payload = _payload(_event([session]), session)
    path = tmp_path / "split.xlsx"
    earlier = {**payload, "events": [{k: v for k, v in payload["events"][0].items() if k != "model_comparison"}]}
    write_type_ii_export(str(path), earlier)
    assert "Models" not in openpyxl.load_workbook(path).sheetnames
    write_type_ii_export(str(path), payload, append=True)
    book = openpyxl.load_workbook(path)
    assert book["Summary"].max_row == 3 and book["Models"].max_row == 6


@pytest.mark.parametrize("ext", ("csv", "txt", "json"))
def test_text_exports_carry_the_models_too(tmp_path, ext):
    session = _session()
    payload = _payload(_event([session]), session)
    assert len(type_ii_tables(payload)["Models"][1]) == 5
    written = write_type_ii_export(str(tmp_path / f"split.{ext}"), payload)
    text = "".join(open(path, encoding="utf-8").read() for path in written)
    assert "Leblanc" in text and "used_in_summary" in text
