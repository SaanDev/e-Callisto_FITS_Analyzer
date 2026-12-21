"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Analyzer runs the Type II band-splitting window remembers per band, and the
new Type II session fields (src/backend/session/analysis_session.py), plus the
saved Type II figure's zoom and UT axis (src/backend/radio/radio_figures.py).
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from src.backend.session.analysis_session import (
    TYPE_II_ANALYZER_RUN_LIMIT,
    TYPE_II_PLOT_STYLE_DEFAULTS,
    TYPE_II_PLOT_STYLE_TEXT_FIELDS,
    analyzer_run_from_session,
    merge_type_ii_run_registries,
    normalize_session,
    register_analyzer_run,
    selected_type_ii_analyzer_run,
    to_project_payload,
    type_ii_run_registry,
)

B1 = {
    "start_freq_mhz": 121.39,
    "initial_shock_speed_km_s": 1012.47,
    "avg_shock_speed_km_s": 1080.48,
    "initial_shock_height_rs": 1.187,
    "avg_shock_height_rs": 1.254,
}
B2 = dict(B1, start_freq_mhz=99.27, initial_shock_speed_km_s=1170.20, avg_shock_speed_km_s=1256.36)


def _session(shock, *, fit_a=1.06e17, times=(945.0, 1056.0), freqs=(257.0, 150.0), type_ii=None):
    return {
        "source": {"filename": "GAURI_20141105_combined_time"},
        "max_intensity": {"time_channels": list(range(len(times))), "time_seconds": list(times), "freqs": list(freqs)},
        "analyzer": {"fold": 2, "fit_params": {"a": fit_a, "b": 4.91}, "shock_summary": dict(shock)},
        "type_ii": dict(type_ii or {}),
    }


def test_analyzer_run_needs_a_complete_shock_summary():
    assert analyzer_run_from_session({"analyzer": {"shock_summary": {"start_freq_mhz": 100.0}}}) is None
    run = analyzer_run_from_session(_session(B1))
    assert run["time_range_s"] == [945.0, 1056.0]
    assert run["freq_range_mhz"] == [150.0, 257.0]
    assert run["fold"] == 2
    # The same result gives the same id, so registering it twice changes nothing.
    assert analyzer_run_from_session(_session(B1))["id"] == run["id"]


def test_runs_go_to_the_preferred_band_or_the_first_empty_one():
    registry, run1, band1 = register_analyzer_run({}, _session(B1))
    assert band1 == "upper" and run1["number"] == 1

    again, none, no_band = register_analyzer_run(registry, _session(B1))
    assert none is None and no_band is None and again == registry

    registry, run2, band2 = register_analyzer_run(registry, _session(B2, fit_a=4.16e17, freqs=(220.0, 124.0)))
    assert band2 == "lower" and run2["number"] == 2
    assert registry["analyzer_assignment"] == {"upper": run1["id"], "lower": run2["id"]}

    # A rerun on the upper band, made with the band-splitting window on the upper band.
    rerun = dict(B1, start_freq_mhz=122.0)
    registry, run3, band3 = register_analyzer_run(registry, _session(rerun), preferred_band="upper")
    assert band3 == "upper"
    assert registry["analyzer_assignment"]["upper"] == run3["id"]
    assert registry["analyzer_assignment"]["lower"] == run2["id"]


def test_a_new_run_with_both_bands_taken_follows_frequency_overlap():
    registry, _r1, _ = register_analyzer_run({}, _session(B1, freqs=(257.0, 150.0)))
    registry, _r2, _ = register_analyzer_run(registry, _session(B2, fit_a=4.16e17, freqs=(220.0, 124.0)))
    lower_rerun = dict(B2, start_freq_mhz=98.0)
    registry, run, band = register_analyzer_run(registry, _session(lower_rerun, fit_a=4.0e17, freqs=(150.0, 120.0)))
    assert band == "lower"
    assert registry["analyzer_assignment"]["lower"] == run["id"]


def test_registry_keeps_the_newest_runs_only():
    registry = {}
    for index in range(TYPE_II_ANALYZER_RUN_LIMIT + 3):
        registry, _run, _band = register_analyzer_run(registry, _session(dict(B1, start_freq_mhz=100.0 + index)))
    runs = registry["analyzer_runs"]
    assert len(runs) == TYPE_II_ANALYZER_RUN_LIMIT
    assert runs[-1]["number"] == TYPE_II_ANALYZER_RUN_LIMIT + 3
    known = {run["id"] for run in runs}
    assert all(value is None or value in known for value in registry["analyzer_assignment"].values())


def test_merge_keeps_runs_from_both_and_the_primary_assignment():
    registry, run1, _ = register_analyzer_run({}, _session(B1))
    stale = type_ii_run_registry(None)  # an Analyzer window's older copy
    merged = merge_type_ii_run_registries(registry, stale)
    assert merged["analyzer_assignment"]["upper"] == run1["id"]

    other, run2, _ = register_analyzer_run({}, _session(B2, fit_a=4.16e17))
    merged = merge_type_ii_run_registries(registry, other)
    assert {run["id"] for run in merged["analyzer_runs"]} == {run1["id"], run2["id"]}
    assert merged["analyzer_assignment"]["upper"] == run1["id"]


def test_normalized_session_takes_inputs_from_the_chosen_run():
    registry, run1, _ = register_analyzer_run({}, _session(B1))
    registry, run2, _ = register_analyzer_run(registry, _session(B2, fit_a=4.16e17))
    # The Analyzer window now holds the B2 run; the upper (B1) run is the source.
    session = _session(B2, fit_a=4.16e17, type_ii=dict(registry, analyzer_source_band="upper"))
    normalized = normalize_session(session)
    inputs = normalized["type_ii"]["analysis_inputs"]
    assert inputs["start_freq_mhz"] == pytest.approx(121.39)
    assert inputs["initial_shock_speed_km_s"] == pytest.approx(1012.47)
    assert selected_type_ii_analyzer_run(normalized["type_ii"])["id"] == run1["id"]

    session["type_ii"]["analyzer_source_band"] = "lower"
    inputs = normalize_session(session)["type_ii"]["analysis_inputs"]
    assert inputs["start_freq_mhz"] == pytest.approx(99.27)
    assert selected_type_ii_analyzer_run(normalize_session(session)["type_ii"])["id"] == run2["id"]


def test_new_type_ii_fields_survive_normalization_and_project_payload():
    registry, _run, _ = register_analyzer_run({}, _session(B1))
    style = dict(TYPE_II_PLOT_STYLE_DEFAULTS, spectrum_title="  B1/B2   split band ", bvr_y_label="B (G)")
    session = _session(
        B1,
        type_ii=dict(
            registry,
            upper={"time_seconds": [950.0, 1000.0], "freqs": [250.0, 200.0]},
            view_range={"xlim": [900.0, 1100.0], "ylim": [100.0, 300.0]},
            time_axis="ut",
            plot_style=style,
            results={"compression_ratio": 1.4, "analyzer_run_id": registry["analyzer_runs"][0]["id"]},
        ),
    )
    normalized = normalize_session(session)
    type_ii = normalized["type_ii"]
    assert type_ii["view_range"] == {"xlim": [900.0, 1100.0], "ylim": [100.0, 300.0]}
    assert type_ii["time_axis"] == "ut"
    assert type_ii["plot_style"]["spectrum_title"] == "B1/B2 split band"
    assert type_ii["plot_style"]["bvr_y_label"] == "B (G)"
    assert set(TYPE_II_PLOT_STYLE_TEXT_FIELDS) <= set(type_ii["plot_style"])
    assert type_ii["results"]["analyzer_run_id"] == registry["analyzer_runs"][0]["id"]
    assert len(type_ii["analyzer_runs"]) == 1

    meta, arrays = to_project_payload(session)
    json.dumps(meta)  # the project file stores it as JSON
    assert "type_ii_upper_time_seconds" in arrays
    reloaded = normalize_session(meta)
    assert reloaded["type_ii"]["analyzer_assignment"] == type_ii["analyzer_assignment"]
    assert reloaded["type_ii"]["view_range"] == type_ii["view_range"]


def test_bad_view_and_axis_values_are_dropped():
    session = _session(B1, type_ii={"view_range": {"xlim": [1.0, 1.0], "ylim": [0.0, 1.0]}, "time_axis": "hours"})
    type_ii = normalize_session(session)["type_ii"]
    assert type_ii["view_range"] is None
    assert type_ii["time_axis"] == ""


def test_type_ii_figure_keeps_the_zoom_and_labels_time_in_ut():
    pytest.importorskip("matplotlib")
    from src.backend.radio.frequency_axis import matplotlib_extent
    from src.backend.radio.radio_figures import BandTrace, SpectrumImage, type_ii_spectrum_figure

    freqs = np.linspace(400.0, 45.0, 40)
    time = np.linspace(0.0, 2700.0, 60)
    image = SpectrumImage(np.zeros((40, 60)), matplotlib_extent(freqs, time), "viridis", (0.0, 1.0), "dB")
    bands = [BandTrace("Upper band", [(950.0, 250.0), (1050.0, 160.0)], None, "#ff8c42", "#ff5a1f")]
    fig = type_ii_spectrum_figure(
        image,
        bands,
        title="B1/B2",
        x_label="Time [UT]",
        ut_start_sec=9 * 3600 + 29 * 60 + 58,
        view={"xlim": (937.0, 1102.0), "ylim": (100.0, 300.0)},
    )
    ax = fig.axes[0]
    fig.canvas.draw()
    assert ax.get_xlim() == pytest.approx((937.0, 1102.0))
    assert ax.get_ylim() == pytest.approx((100.0, 300.0))
    ticks = [label.get_text() for label in ax.get_xticklabels() if label.get_text()]
    assert ticks and all(text.startswith("09:4") for text in ticks)
    assert ax.get_xlabel() == "Time [UT]"
    assert ax.get_title() == "B1/B2"
