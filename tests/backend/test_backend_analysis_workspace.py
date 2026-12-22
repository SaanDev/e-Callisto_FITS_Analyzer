"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Named analysis sessions and Type II band-splitting events
(src/backend/session/analysis_workspace.py, analysis_session.py), and the
multi-event band-splitting figures (src/backend/radio/radio_figures.py).
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from src.backend.session import analysis_workspace as W
from src.backend.session.analysis_session import (
    TYPE_II_PLOT_STYLE_DEFAULTS,
    TYPE_II_PLOT_STYLE_TEXT_FIELDS,
    empty_type_ii_event,
    from_project_payload,
    next_default_name,
    normalize_session,
    selected_type_ii_source_session,
    to_project_payload,
    type_ii_inputs_key,
    unique_name,
)
from src.backend.session.type_ii_events import evaluate_event, matching_session, results_state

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


def _two_sessions():
    ws = W.empty_workspace()
    ws, b1 = W.add_session(ws, _session(B1), name="B1")
    ws, b2 = W.add_session(ws, _session(B2, fit_a=4.16e17), name="B2")
    return ws, b1, b2


def _event(name, index, *, upper=None, lower=None, source="upper", points=True, results=None):
    event = empty_type_ii_event(name=name, index=index)
    event["analyzer_assignment"] = {"upper": upper, "lower": lower}
    event["analyzer_source_band"] = source
    if points:
        event["upper"] = {"time_seconds": [950.0, 1000.0, 1040.0], "freqs": [250.0, 200.0, 170.0]}
        event["lower"] = {"time_seconds": [950.0, 1000.0, 1040.0], "freqs": [210.0, 170.0, 145.0]}
    event["results"] = dict(results or {})
    return event


def _speed_behind(event):
    """The shock speed the results were made with (V_A times M_A)."""
    return event["results"]["alfven_speed_km_s"] * event["results"]["alfven_mach_number"]


def _with_events(ws, events, **extra):
    return W.absorb_flat_session(ws, dict(W.flat_session_for(ws), type_ii=dict(extra, events=events)), source="type_ii")


def test_names_are_cleaned_unique_and_numbered():
    assert unique_name("  A1f   lane ", []) == "A1f lane"
    assert unique_name("B2", ["b2"]) == "B2 (2)"
    assert unique_name("", ["A1"], default="A1") == "A1 (2)"
    assert unique_name("Lane 7 / harmonic", []) == "Lane 7 / harmonic"
    # Fallbacks, only where nobody can be asked (an old project), are neutral.
    assert unique_name("", []) == "Session 1"
    assert next_default_name(["Session 1", "Session 2"]) == "Session 3"
    assert next_default_name(["Event 1"], prefix="Event ") == "Event 2"


def test_sessions_get_names_colours_and_summaries_for_band_splitting():
    ws, _b1, b2 = _two_sessions()
    assert W.session_names(ws) == ["B1", "B2"]
    assert ws["active_session_id"] == b2
    assert len({entry["color"] for entry in ws["sessions"]}) == 2
    summaries = ws["type_ii"]["sessions"]
    assert [item["name"] for item in summaries] == ["B1", "B2"]
    assert summaries[0]["shock_summary"]["start_freq_mhz"] == pytest.approx(121.39)


def test_flat_session_follows_the_active_session_and_absorbs_window_changes():
    ws, b1, _b2 = _two_sessions()
    ws = W.set_active_session(ws, b1)
    flat = W.flat_session_for(ws)
    assert flat["analyzer"]["shock_summary"]["start_freq_mhz"] == pytest.approx(121.39)
    flat["analyzer"]["fold"] = 1
    ws = W.absorb_flat_session(ws, flat, source="analyzer")
    assert W.entry_by_id(ws, b1)["session"]["analyzer"]["fold"] == 1
    # A stale band-splitting copy from the Analyzer does not overwrite the events.
    ws = _with_events(ws, [_event("E1", 0, upper=b1)])
    after = W.absorb_flat_session(ws, dict(flat, type_ii={"events": []}), source="analyzer")
    assert [event["name"] for event in after["type_ii"]["events"]] == ["E1"]


def test_maxima_without_a_session_make_the_first_one():
    ws = W.absorb_flat_session(W.empty_workspace(), _session(B1), source="max")
    assert W.session_names(ws) == ["Session 1"]


def test_each_event_takes_its_inputs_from_its_chosen_session():
    ws, b1, b2 = _two_sessions()
    ws = _with_events(ws, [_event("B1/B2", 0, upper=b1, lower=b2), _event("A1f/A1h", 1, upper=b2, lower=b1)])
    events = ws["type_ii"]["events"]
    assert events[0]["analysis_inputs"]["start_freq_mhz"] == pytest.approx(121.39)
    assert events[1]["analysis_inputs"]["start_freq_mhz"] == pytest.approx(99.27)
    # The active event's fields are mirrored at the top for older readers.
    assert ws["type_ii"]["analysis_inputs"]["start_freq_mhz"] == pytest.approx(121.39)
    assert selected_type_ii_source_session(ws["type_ii"])["id"] == b1
    # Named sessions but none chosen: no numeric inputs.
    lone = _with_events(ws, [_event("E", 0)])
    assert lone["type_ii"]["events"][0]["analysis_inputs"].get("start_freq_mhz") is None


def test_deleting_a_session_clears_the_events_that_used_it():
    ws, b1, b2 = _two_sessions()
    ws = _with_events(ws, [_event("B1/B2", 0, upper=b1, lower=b2)])
    assert W.events_using(ws, b1) == ["B1/B2"]
    assert ws["type_ii"]["events"][0]["results"]["source_session_name"] == "B1"
    ws = W.delete_session(ws, b1)
    event = ws["type_ii"]["events"][0]
    assert event["analyzer_assignment"]["upper"] is None
    assert event["analyzer_assignment"]["lower"] == b2
    # The other band's session takes over, and the results say so.
    assert event["results"]["source_session_name"] == "B2"
    assert _speed_behind(event) == pytest.approx(B2["initial_shock_speed_km_s"])
    assert W.session_names(ws) == ["B2"]
    assert ws["active_session_id"] == b2


def test_rename_and_duplicate_keep_names_unique():
    ws, b1, b2 = _two_sessions()
    ws = W.rename_session(ws, b1, "B2")
    assert W.entry_by_id(ws, b1)["name"] == "B2 (2)"
    ws, copy_id = W.duplicate_session(ws, b2)
    assert W.entry_by_id(ws, copy_id)["name"] == "B2 copy"
    assert ws["active_session_id"] == copy_id


def test_an_old_single_session_project_becomes_session_1_and_event_1():
    old = _session(
        B1,
        type_ii={
            "upper": {"time_seconds": [950.0, 1000.0], "freqs": [250.0, 200.0]},
            "lower": {"time_seconds": [950.0, 1000.0], "freqs": [210.0, 170.0]},
            "results": {"compression_ratio": 1.4},
        },
    )
    ws = W.workspace_from_flat_session(old)
    assert W.session_names(ws) == ["Session 1"]
    events = ws["type_ii"]["events"]
    assert [event["name"] for event in events] == ["Event 1"]
    assert np.asarray(events[0]["upper"]["time_seconds"]).tolist() == [950.0, 1000.0]
    # The event takes that session for its source band, so its inputs stay the same.
    assert events[0]["analyzer_assignment"]["upper"] == ws["sessions"][0]["id"]
    assert events[0]["analysis_inputs"]["start_freq_mhz"] == pytest.approx(121.39)


def test_workspace_round_trips_through_a_project_file():
    ws, b1, b2 = _two_sessions()
    style = dict(TYPE_II_PLOT_STYLE_DEFAULTS, spectrum_title="  B1/B2   split band ", cmap="inferno", annotate_results=True)
    ws = _with_events(
        ws,
        [_event("B1/B2", 0, upper=b1, lower=b2), _event("A1f/A1h", 1, upper=b2)],
        plot_style=style,
        view_range={"xlim": [900.0, 1100.0], "ylim": [100.0, 300.0]},
        time_axis="ut",
        save_scope="active",
    )
    meta, arrays = W.workspace_to_project_payload(ws)
    json.dumps(meta)  # the project file stores it as JSON
    assert all(name.startswith(W.ARRAY_PREFIX) for name in arrays)
    back = W.workspace_from_project_payload(json.loads(json.dumps(meta)), arrays)
    assert W.session_names(back) == ["B1", "B2"]
    assert back["active_session_id"] == ws["active_session_id"]
    assert np.asarray(W.entry_by_id(back, b1)["session"]["max_intensity"]["freqs"]).tolist() == [257.0, 150.0]
    events = back["type_ii"]["events"]
    assert [event["name"] for event in events] == ["B1/B2", "A1f/A1h"]
    assert np.asarray(events[1]["lower"]["freqs"]).tolist() == [210.0, 170.0, 145.0]
    plot_style = back["type_ii"]["plot_style"]
    assert plot_style["spectrum_title"] == "B1/B2 split band"
    assert plot_style["cmap"] == "inferno"
    assert plot_style["annotate_results"] is True
    assert set(TYPE_II_PLOT_STYLE_TEXT_FIELDS) <= set(plot_style)
    assert back["type_ii"]["view_range"] == {"xlim": [900.0, 1100.0], "ylim": [100.0, 300.0]}
    assert back["type_ii"]["time_axis"] == "ut"
    assert back["type_ii"]["save_scope"] == "active"


def test_the_flat_session_payload_keeps_every_event_for_older_readers():
    ws, b1, b2 = _two_sessions()
    ws = _with_events(ws, [_event("B1/B2", 0, upper=b1, lower=b2), _event("A1f/A1h", 1, upper=b2)])
    meta, arrays = to_project_payload(W.flat_session_for(ws))
    json.dumps(meta)
    assert "type_ii_upper_time_seconds" in arrays
    back = from_project_payload(meta, arrays)
    assert [event["name"] for event in back["type_ii"]["events"]] == ["B1/B2", "A1f/A1h"]
    assert np.asarray(back["type_ii"]["upper"]["freqs"]).tolist() == [250.0, 200.0, 170.0]


def test_bad_names_style_and_view_values_are_dropped():
    session = _session(
        B1,
        type_ii={
            "view_range": {"xlim": [1.0, 1.0], "ylim": [0.0, 1.0]},
            "time_axis": "hours",
            "save_scope": "some",
            "plot_style": {"cmap": "no_such_cmap", "annotate_names": 0},
        },
    )
    type_ii = normalize_session(session)["type_ii"]
    assert type_ii["view_range"] is None
    assert type_ii["time_axis"] == ""
    assert type_ii["save_scope"] == "all"
    assert type_ii["plot_style"]["cmap"] == ""
    assert type_ii["plot_style"]["annotate_names"] is False


def test_inputs_key_changes_with_the_analyzer_inputs():
    a = {"start_freq_mhz": 121.39, "initial_shock_speed_km_s": 1012.47, "fold": 2, "speed_mode": "initial"}
    assert type_ii_inputs_key(a) == type_ii_inputs_key(dict(a))
    assert type_ii_inputs_key(a) != type_ii_inputs_key(dict(a, start_freq_mhz=99.27))
    assert type_ii_inputs_key(a) != type_ii_inputs_key(dict(a, speed_mode="average"))


def test_refitting_a_session_updates_every_event_that_uses_it():
    ws, b1, b2 = _two_sessions()
    # The first event is on show; the second one is not.
    ws = _with_events(ws, [_event("On show", 0, upper=b1), _event("Other", 1, upper=b2)])
    assert _speed_behind(ws["type_ii"]["events"][1]) == pytest.approx(1170.20)
    ws = W.set_active_session(ws, b2)
    ws = W.absorb_flat_session(ws, _session(dict(B2, initial_shock_speed_km_s=3000.0)), source="analyzer")
    first, second = ws["type_ii"]["events"]
    assert _speed_behind(first) == pytest.approx(1012.47)
    assert second["analysis_inputs"]["initial_shock_speed_km_s"] == pytest.approx(3000.0)
    assert _speed_behind(second) == pytest.approx(3000.0)
    assert results_state(second, ws["type_ii"]["sessions"]) == "current"


def test_density_model_harmonic_and_t0_reach_the_event():
    ws, b1, _b2 = _two_sessions()
    ws = _with_events(ws, [_event("E", 0, upper=b1)])
    before = ws["type_ii"]["events"][0]
    ws = W.set_active_session(ws, b1)
    flat = _session(dict(B1, harmonic=True, harmonic_number=2))
    flat["analyzer"].update(density_model="saito", t0_mode="custom", t0_s=900.0)
    flat["max_intensity"]["harmonic"] = True
    ws = W.absorb_flat_session(ws, flat, source="analyzer")
    after = ws["type_ii"]["events"][0]
    inputs = after["analysis_inputs"]
    assert (inputs["density_model"], inputs["harmonic_number"], inputs["t0_s"]) == ("saito", 2, 900.0)
    assert after["upper_fit"]["t0_s"] == 900.0
    assert after["results"]["density_freq_mhz"] == pytest.approx(before["results"]["density_freq_mhz"] / 2.0, rel=0.03)


def _legacy_project(**results):
    saved = {"compression_ratio": 1.4, "alfven_speed_km_s": 700.0, "alfven_mach_number": 1.3, "magnetic_field_g": 4.2}
    old = _session(
        B1,
        type_ii={
            "upper": {"time_seconds": [950.0, 1000.0, 1040.0], "freqs": [250.0, 200.0, 170.0]},
            "lower": {"time_seconds": [950.0, 1000.0, 1040.0], "freqs": [210.0, 170.0, 145.0]},
            "upper_fit": {"a": 1.0e14, "b": 3.9},
            "lower_fit": {"a": 9.0e13, "b": 3.95},
            "results": dict(saved, **results),
        },
    )
    return W.workspace_from_flat_session(old), saved


def test_results_from_an_earlier_version_are_never_recalculated_silently():
    ws, saved = _legacy_project()
    meta, arrays = W.workspace_to_project_payload(ws)
    ws = W.workspace_from_project_payload(json.loads(json.dumps(meta)), arrays)
    event = ws["type_ii"]["events"][0]
    assert {key: event["results"][key] for key in saved} == saved
    assert event["upper_fit"]["a"] == 1.0e14
    assert results_state(event, ws["type_ii"]["sessions"]) == "earlier"
    # Updating is a request: evaluate_event gives the new results.
    assert evaluate_event(event, ws["type_ii"]["sessions"])["results"]["method_version"]


def test_earlier_results_are_out_of_date_once_their_session_changes():
    key = type_ii_inputs_key(dict(B1, fold=2, speed_mode="initial"))
    ws, saved = _legacy_project(inputs_key=key)
    assert results_state(ws["type_ii"]["events"][0], ws["type_ii"]["sessions"]) == "earlier"
    ws = W.absorb_flat_session(ws, _session(B2), source="analyzer")
    event = ws["type_ii"]["events"][0]
    assert event["results"]["magnetic_field_g"] == saved["magnetic_field_g"]
    assert results_state(event, ws["type_ii"]["sessions"]) == "outdated"


def test_new_results_and_the_density_choice_survive_a_project_file():
    ws, b1, _b2 = _two_sessions()
    ws = _with_events(ws, [dict(_event("E", 0, upper=b1), density_band="upper")])
    meta, arrays = W.workspace_to_project_payload(ws)
    event = W.workspace_from_project_payload(json.loads(json.dumps(meta)), arrays)["type_ii"]["events"][0]
    before = ws["type_ii"]["events"][0]
    assert event["density_band"] == event["results"]["density_band"] == "upper"
    assert event["results"] == before["results"]
    assert event["upper_fit"]["cov"] == before["upper_fit"]["cov"] and event["upper_fit"]["cov"]


def test_a_session_is_matched_to_points_only_when_it_is_the_only_one():
    times = np.linspace(950.0, 1050.0, 6)
    lane = {"upper": {"time_seconds": times, "freqs": 1.06e17 * times**-4.91}}
    sessions = W.session_summaries(_two_sessions()[0])
    assert matching_session(lane, "upper", sessions) == sessions[0]["id"]
    assert matching_session(lane, "lower", sessions) == ""
    twice = sessions + [dict(sessions[0], id="again")]
    assert matching_session(lane, "upper", twice) == ""
    far = {"upper": {"time_seconds": times + 5000.0, "freqs": lane["upper"]["freqs"]}}
    assert matching_session(far, "upper", sessions) == ""


def test_bands_read_as_fundamental_and_harmonic_are_warned_about():
    ws = W.empty_workspace()
    ws, f = W.add_session(ws, _session(B1), name="F")
    ws, h = W.add_session(ws, _session(dict(B2, harmonic=True, harmonic_number=2)), name="H")
    ws = _with_events(ws, [_event("E", 0, upper=f, lower=h)])
    assert "harmonic" in ws["type_ii"]["events"][0]["results"]["warning"]


# --- Figures ---------------------------------------------------------------------


def _image():
    from src.backend.radio.frequency_axis import matplotlib_extent
    from src.backend.radio.radio_figures import SpectrumImage

    freqs = np.linspace(400.0, 45.0, 40)
    time = np.linspace(0.0, 2700.0, 60)
    return SpectrumImage(np.zeros((40, 60)), matplotlib_extent(freqs, time), "viridis", (0.0, 1.0), "dB")


def test_type_ii_figure_keeps_the_zoom_and_labels_time_in_ut():
    pytest.importorskip("matplotlib")
    from src.backend.radio.radio_figures import BandTrace, type_ii_spectrum_figure

    bands = [BandTrace("Upper band", [(950.0, 250.0), (1050.0, 160.0)], None, "#ff8c42", "#ff5a1f")]
    fig = type_ii_spectrum_figure(
        _image(),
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


def _events():
    from src.backend.radio.radio_figures import BandTrace, TypeIIEvent

    def lane(t0, f0):
        return [(t0 + 20.0 * i, f0 - 15.0 * i) for i in range(5)]

    results = {"compression_ratio": 1.53, "alfven_mach_number": 1.43, "alfven_speed_km_s": 756.0, "magnetic_field_g": 1.2}
    return [
        TypeIIEvent(
            "B1/B2",
            (
                BandTrace("B1", lane(950.0, 250.0), None, "#1f77b4", "#1f77b4"),
                BandTrace("B2", lane(950.0, 200.0), None, "#1f77b4", "#1f77b4"),
            ),
            color="#1f77b4",
            results=results,
            interval=(950.0, 1030.0),
        ),
        TypeIIEvent(
            "A1f/A1h",
            (
                BandTrace("A1f", lane(1500.0, 180.0), None, "#d62728", "#d62728"),
                BandTrace("A1h", lane(1500.0, 150.0), None, "#d62728", "#d62728"),
            ),
            color="#d62728",
            results=dict(results, compression_ratio=1.21),
            interval=(1500.0, 1580.0),
        ),
    ]


@pytest.mark.parametrize(
    "flags",
    [
        dict(names=True, fits=True, results=True, intervals=True),
        dict(names=False, fits=False, results=False, intervals=False),
        dict(names=True, fits=False, results=False, intervals=False),
        dict(names=False, fits=True, results=True, intervals=False),
    ],
)
def test_multi_event_figure_draws_only_the_chosen_annotations(flags):
    pytest.importorskip("matplotlib")
    from src.backend.radio.radio_figures import TypeIIAnnotations, type_ii_spectrum_figure

    fig = type_ii_spectrum_figure(_image(), events=_events(), annotations=TypeIIAnnotations(**flags), title="All events")
    ax = fig.axes[0]
    texts = [text.get_text() for text in ax.texts]
    assert ("B1" in texts) is flags["names"]
    assert ("A1h" in texts) is flags["names"]
    point_lines = [line for line in ax.lines if len(line.get_xdata()) == 5]
    assert bool(point_lines) is flags["fits"]
    assert any("X = 1.53" in text for text in texts) is flags["results"]
    assert any("X = 1.21" in text for text in texts) is flags["results"]
    vertical = [
        line
        for line in ax.lines
        if len(line.get_xdata()) == 2 and len(set(np.asarray(line.get_xdata(), dtype=float).tolist())) == 1
    ]
    assert bool(vertical) is flags["intervals"]
    assert ax.get_legend() is None


def test_bvr_figure_draws_one_curve_per_event():
    pytest.importorskip("matplotlib")
    from src.backend.radio.radio_figures import BvrSeries, type_ii_bvr_figure

    heights = np.linspace(1.2, 1.6, 10)
    series = [
        BvrSeries(
            name=name,
            heights=heights,
            magnetic=scale * heights ** -2.0,
            fit_x=heights,
            fit_y=scale * heights ** -2.0,
            fit_label=f"{name} fit",
            marker_color=color,
            line_color=color,
        )
        for name, scale, color in (("B1/B2", 3.0, "#1f77b4"), ("A1f/A1h", 2.0, "#d62728"))
    ]
    fig = type_ii_bvr_figure(series, names=True, fits=True, title="B vs R")
    ax = fig.axes[0]
    assert len(ax.lines) == 4
    labels = [text.get_text() for text in ax.get_legend().get_texts()] if ax.get_legend() else []
    assert "B1/B2" in labels and "A1f/A1h" in labels


def test_the_other_shock_speeds_values_are_those_of_calculating_with_it():
    from src.backend.session.type_ii_events import evaluate_event, speed_values

    times = np.linspace(100.0, 400.0, 12)
    wiggle = 1.0 + 0.004 * np.sin(np.arange(12) * 2.3)
    event = {
        "upper": {"time_seconds": times, "freqs": 900.0 * times**-0.35 * wiggle},
        "lower": {"time_seconds": times, "freqs": 750.0 * times**-0.35 / wiggle},
        "analysis_inputs": {
            "initial_shock_speed_km_s": 1200.0,
            "initial_shock_speed_err_km_s": 60.0,
            "avg_shock_speed_km_s": 950.0,
            "avg_shock_speed_err_km_s": 12.0,
            "speed_mode": "initial",
        },
    }
    average = dict(event, analysis_inputs=dict(event["analysis_inputs"], speed_mode="average"))
    first, second = (evaluate_event(item)["results"] for item in (event, average))
    from_first = speed_values(first, event["analysis_inputs"])
    from_second = speed_values(second, average["analysis_inputs"])
    for mode, made in (("initial", first), ("average", second)):
        for values in (from_first[mode], from_second[mode]):
            for key, value in values.items():
                assert value == pytest.approx(made[key], rel=1e-6), (mode, key)


def test_the_results_box_gives_both_shock_speeds():
    pytest.importorskip("matplotlib")
    from dataclasses import replace

    from src.backend.radio.radio_figures import TypeIIAnnotations, type_ii_spectrum_figure

    pair = {
        "initial": {"alfven_speed_km_s": 756.0, "magnetic_field_g": 1.2},
        "average": {"alfven_speed_km_s": 640.0, "magnetic_field_g": 1.02},
    }
    first, second = _events()
    first = replace(first, results=dict(first.results, by_speed=pair))
    fig = type_ii_spectrum_figure(_image(), events=[first, second], annotations=TypeIIAnnotations(results=True))
    box = next(text.get_text() for text in fig.axes[0].texts if "X = 1.53" in text.get_text())
    assert "756 / 640 km/s" in box and "1.20 / 1.02 G" in box and "initial / average" in box
    assert "756 km/s" in box  # an event whose other speed is not known


def test_manual_fitting_is_kept_and_leaves_new_events_waiting():
    _ws, b1, _b2 = _two_sessions()
    waiting = dict(_event("Waiting", 0, upper=b1), results={}, upper_fit=None, lower_fit=None)
    ws = _with_events(_ws, [waiting], fit_mode="manual")
    assert ws["type_ii"]["fit_mode"] == "manual"
    assert ws["type_ii"]["events"][0]["results"].get("compression_ratio") is None
    back = W.workspace_from_project_payload(*W.workspace_to_project_payload(ws))
    assert back["type_ii"]["fit_mode"] == "manual"
    assert back["type_ii"]["events"][0]["results"].get("compression_ratio") is None
    assert _with_events(_ws, [waiting])["type_ii"]["events"][0]["results"]["compression_ratio"] > 1.0
