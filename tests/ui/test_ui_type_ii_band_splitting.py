"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Type II band-splitting window: zoom modes, the UT time axis, custom titles
and axis labels, the named session used for each band, several events,
the colormap, annotations and the Excel export.
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from src.backend.session import analysis_workspace as W
from src.ui.gui_main import MainWindow, TypeIIBandSplittingDialog

# 09:29:58 UT, the start of the GAURI 2014-11-05 combined file.
UT_START = 9 * 3600 + 29 * 60 + 58

B1 = {
    "start_freq_mhz": 121.39,
    "initial_shock_speed_km_s": 1012.47,
    "avg_shock_speed_km_s": 1080.48,
    "initial_shock_height_rs": 1.187,
    "avg_shock_height_rs": 1.254,
    "avg_drift_mhz_s": -0.4877,
}
B2 = dict(B1, start_freq_mhz=99.27, initial_shock_speed_km_s=1170.20, avg_shock_speed_km_s=1256.36)


def _app():
    return QApplication.instance() or QApplication([])


def _session(shock, *, fit_a=120.0, freqs=(118.0, 104.0)):
    return {
        "source": {"filename": "GAURI_20141105_combined_time", "shape": [4, 5]},
        "max_intensity": {"time_channels": [0.0, 2.0], "time_seconds": [1.0, 3.0], "freqs": list(freqs)},
        "analyzer": {"fold": 2, "fit_params": {"a": fit_a, "b": 0.3}, "shock_summary": dict(shock)},
    }


def _dialog(session=None, **kwargs):
    data = np.random.default_rng(1).random((4, 5))
    freqs = np.array([120.0, 110.0, 100.0, 90.0], dtype=float)
    times = np.array([1.0, 2.0, 3.0, 4.0, 5.0], dtype=float)
    return TypeIIBandSplittingDialog(data, freqs, times, "GAURI_20141105_combined_time", session=session, **kwargs)


def _pick_and_fit(dlg):
    dlg._upper_points = [(1.0, 118.0), (2.0, 110.0), (3.0, 104.0)]
    dlg._lower_points = [(1.0, 108.0), (2.0, 100.0), (3.0, 95.0)]
    dlg._fit_both_bands()


class _Click:
    def __init__(self, pos):
        self._pos = pos

    def button(self):
        from PySide6.QtCore import Qt

        return Qt.MouseButton.LeftButton

    def scenePos(self):
        return self._pos


def _click_at(dlg, x, y):
    dlg._on_plot_clicked(_Click(dlg.plot_item.vb.mapViewToScene(__import__("pyqtgraph").Point(x, y))))


# --- Zoom ----------------------------------------------------------------------


def test_mouse_modes_are_exclusive_and_set_the_view_box_mode():
    _app()
    dlg = _dialog()
    assert dlg.pan_button.isChecked()
    dlg.zoom_box_button.setChecked(True)
    assert not dlg.pan_button.isChecked() and not dlg.add_points_button.isChecked()
    assert dlg.plot_item.vb.state["mouseMode"] == dlg.plot_item.vb.RectMode
    dlg.add_points_button.setChecked(True)
    assert not dlg.zoom_box_button.isChecked()
    assert dlg.plot_item.vb.state["mouseMode"] == dlg.plot_item.vb.PanMode
    dlg.close()


def test_zoom_is_kept_while_points_are_added_on_both_bands():
    _app()
    dlg = _dialog()
    dlg.show()
    QApplication.processEvents()
    dlg.plot_item.vb.setRange(xRange=(1.5, 3.5), yRange=(95.0, 115.0), padding=0.0)
    dlg._on_view_changed_manually()
    dlg.add_points_button.setChecked(True)

    _click_at(dlg, 2.0, 110.0)
    dlg.band_combo.setCurrentIndex(1)
    _click_at(dlg, 2.0, 100.0)

    (x0, x1), (y0, y1) = dlg.plot_item.vb.viewRange()
    assert (x0, x1) == pytest.approx((1.5, 3.5), abs=1e-6)
    assert (y0, y1) == pytest.approx((95.0, 115.0), abs=1e-6)
    assert dlg._upper_points[0] == pytest.approx((2.0, 110.0), abs=0.05)
    assert dlg._lower_points[0] == pytest.approx((2.0, 100.0), abs=0.05)

    dlg._reset_view()
    assert dlg._current_view() is None
    dlg.close()


def test_view_survives_a_trip_to_b_vs_r_and_the_session():
    _app()
    dlg = _dialog(_session(B1))
    _pick_and_fit(dlg)
    dlg.plot_item.vb.setRange(xRange=(1.5, 3.5), yRange=(95.0, 115.0), padding=0.0)
    dlg._on_view_changed_manually()

    dlg.bvr_button.setChecked(True)
    assert dlg._plot_mode == "bvr"
    assert not dlg.zoom_box_button.isEnabled()
    dlg.bvr_button.setChecked(False)
    assert dlg.plot_item.vb.viewRange()[0] == pytest.approx([1.5, 3.5], abs=1e-6)

    state = dlg.session_state()
    assert state["type_ii"]["view_range"] == {"xlim": pytest.approx([1.5, 3.5]), "ylim": pytest.approx([95.0, 115.0])}
    dlg.close()

    reopened = _dialog(state)
    assert reopened._current_view() == {"xlim": pytest.approx([1.5, 3.5]), "ylim": pytest.approx([95.0, 115.0])}
    assert reopened.plot_item.vb.viewRange()[0] == pytest.approx([1.5, 3.5], abs=1e-6)
    reopened.close()


# --- UT axis and labels ------------------------------------------------------------


def test_time_axis_is_ut_when_known_and_can_switch_to_seconds():
    _app()
    dlg = _dialog(ut_start_sec=UT_START)
    axis = dlg.plot_item.getAxis("bottom")
    assert dlg.time_axis_combo.isEnabled() and dlg.time_axis_combo.currentData() == "ut"
    assert axis.tickStrings([937.0], 1.0, 10.0) == ["09:45:35"]
    assert dlg._x_axis_label == "Time [UT]"

    dlg.time_axis_combo.setCurrentIndex(1)
    assert dlg._x_axis_label == "Time (s)"
    assert dlg.session_state()["type_ii"]["time_axis"] == "seconds"
    assert axis.tickStrings([937.0], 1.0, 10.0) != ["09:45:35"]
    dlg.close()

    plain = _dialog()
    assert not plain.time_axis_combo.isEnabled()
    assert plain._x_axis_label == "Time (s)"
    plain.close()


def test_results_and_default_title_carry_ut_times():
    _app()
    dlg = _dialog(_session(B1), ut_start_sec=UT_START)
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    assert "09:29:59 UT" in dlg.interval_label.text()
    assert "09:30:01 UT" in dlg.interval_label.text()
    assert dlg._resolved_labels("spectrum")[0] == "GAURI_20141105_combined_time Type II band-splitting 09:29:59–09:30:01 UT"

    fig = dlg.origin_figure()
    ax = fig.axes[0]
    assert ax.get_xlabel() == "Time [UT]"
    assert "09:29:59" in ax.get_title()
    dlg.close()


def test_custom_title_and_labels_reach_the_screen_and_the_saved_figure():
    _app()
    dlg = _dialog(_session(B1), ut_start_sec=UT_START)
    _pick_and_fit(dlg)
    style = dict(dlg._plot_style, spectrum_title="B1/B2 <split> band", spectrum_y_label="f (MHz)", bvr_title="B(R) for B1/B2")
    dlg._on_settings_style_applied(style)

    assert dlg._plot_title == "B1/B2 &lt;split&gt; band"
    assert dlg._y_axis_label == "f (MHz)"
    ax = dlg.origin_figure().axes[0]
    assert ax.get_title() == "B1/B2 <split> band"
    assert ax.get_ylabel() == "f (MHz)"
    assert ax.get_xlabel() == "Time [UT]"

    dlg.bvr_button.setChecked(True)
    assert dlg._plot_title == "B(R) for B1/B2"
    assert dlg.origin_figure().axes[0].get_title() == "B(R) for B1/B2"
    assert dlg.session_state()["type_ii"]["plot_style"]["spectrum_title"] == "B1/B2 <split> band"
    dlg.close()


def test_settings_dialog_shows_default_labels_and_edits_them():
    _app()
    dlg = _dialog(ut_start_sec=UT_START)
    settings = dlg._open_or_focus_settings_dialog()
    edit = settings.label_edits["spectrum_x_label"]
    assert edit.placeholderText() == "Time [UT]"
    edit.setText("UT")
    assert dlg._x_axis_label == "UT"  # live preview
    settings.apply_button.click()
    assert dlg._plot_style["spectrum_x_label"] == "UT"
    settings.reset_button.click()
    assert edit.text() == ""
    settings.close()
    dlg.close()


# --- Analyzer runs -----------------------------------------------------------------


def _workspace(*shocks):
    ws = W.empty_workspace()
    ids = []
    for index, (name, shock) in enumerate(shocks):
        ws, session_id = W.add_session(ws, _session(shock, fit_a=120.0 - 20.0 * index), name=name)
        ids.append(session_id)
    return ws, ids


def test_each_band_uses_its_named_session_and_the_source_is_chosen():
    _app()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    dlg = _dialog(W.flat_session_for(ws), ut_start_sec=UT_START)
    labels = [dlg.upper_run_combo.itemText(i) for i in range(dlg.upper_run_combo.count())]
    assert labels[0] == "(none)" and labels[1].startswith("B1") and labels[2].startswith("B2")
    # Two sessions: nothing is chosen for the user, so there are no inputs yet.
    assert dlg.upper_run_combo.currentData() == ""
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] is None

    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    dlg.lower_run_combo.setCurrentIndex(dlg.lower_run_combo.findData(b2))
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    upper_result = dict(dlg._results)
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(121.39)
    assert upper_result["source_session_name"] == "B1"
    assert "B1" in dlg.analyzer_source_label.text()

    dlg.source_band_combo.setCurrentIndex(1)
    assert dlg._results == {}
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(99.27)
    dlg._calculate_parameters()
    assert dlg._results["source_session_name"] == "B2"
    assert dlg._results["compression_ratio"] == pytest.approx(upper_result["compression_ratio"])
    assert dlg._results["alfven_speed_km_s"] != pytest.approx(upper_result["alfven_speed_km_s"])

    state = dlg.session_state()["type_ii"]
    assert state["analyzer_source_band"] == "lower"
    assert [item["name"] for item in state["sessions"]] == ["B1", "B2"]
    assert state["events"][0]["analyzer_assignment"] == {"upper": b1, "lower": b2}
    dlg.close()


def test_a_single_session_feeds_calculate_without_choosing():
    _app()
    ws, (a1,) = _workspace(("A1f", B1))
    dlg = _dialog(W.flat_session_for(ws))
    assert dlg.upper_run_combo.currentData() == a1
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(121.39)
    dlg.close()


def test_events_keep_their_own_points_sessions_and_results():
    _app()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    dlg = _dialog(W.flat_session_for(ws))
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    first_id = dlg._active_event_id
    first_x = dlg._results["compression_ratio"]

    assert dlg._new_event("A1f/A1h") is True
    assert dlg.event_combo.currentText() == "A1f/A1h"
    assert dlg._upper_points == [] and dlg._results == {}
    assert dlg.upper_run_combo.currentData() == ""
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    dlg._upper_points = [(2.0, 112.0), (3.0, 105.0), (4.0, 98.0)]
    dlg._lower_points = [(2.0, 100.0), (3.0, 96.0), (4.0, 91.0)]
    dlg._fit_both_bands()
    dlg._calculate_parameters()
    assert dlg._results["source_session_name"] == "B2"
    # The first event's lanes are drawn faded while the second is worked on.
    assert dlg._overlay_items

    dlg.event_combo.setCurrentIndex(dlg.event_combo.findData(first_id))
    assert dlg._active_event_id == first_id
    assert len(dlg._upper_points) == 3
    assert dlg.upper_run_combo.currentData() == b1
    assert dlg._results["compression_ratio"] == pytest.approx(first_x)

    events = dlg.session_state()["type_ii"]["events"]
    assert [event["name"] for event in events] == ["Event 1", "A1f/A1h"]
    assert len(dlg._events_with_results()) == 2

    assert dlg._rename_event("B1/B2") is True
    assert dlg.event_combo.currentText() == "B1/B2"
    assert dlg._delete_event(confirm=False) is True
    assert [event["name"] for event in dlg._events] == ["A1f/A1h"]
    dlg.close()


def test_colormap_choice_is_kept_and_used_for_the_saved_figure():
    _app()
    dlg = _dialog(_session(B1))
    index = dlg.cmap_combo.findData("inferno")
    assert index > 0 and dlg.cmap_combo.itemData(0) == ""
    dlg.cmap_combo.setCurrentIndex(index)
    assert dlg.session_state()["type_ii"]["plot_style"]["cmap"] == "inferno"
    assert dlg._effective_cmap().name == "inferno"
    fig = dlg.origin_figure()
    assert fig.axes[0].images[0].get_cmap().name.startswith("inferno")
    dlg.close()


def test_saved_figure_has_every_event_or_only_the_active_one():
    _app()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    dlg = _dialog(W.flat_session_for(ws))
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    _pick_and_fit(dlg)
    dlg._new_event("A1f/A1h")
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    dlg._upper_points = [(2.0, 112.0), (3.0, 105.0), (4.0, 98.0)]
    dlg._lower_points = [(2.0, 100.0), (3.0, 96.0), (4.0, 91.0)]
    dlg._fit_both_bands()

    style = dict(dlg._plot_style, annotate_names=True)
    dlg._apply_plot_style(style, persist=True)
    texts_all = [text.get_text() for text in dlg.origin_figure("all").axes[0].texts]
    active = dlg.origin_figure("active").axes[0]
    assert "B1" in texts_all and "B2" in texts_all
    assert dlg.origin_figure("all").axes[0].get_legend() is None
    # One event keeps its legend; the lane names are in it, not beside the lanes.
    legend = [text.get_text() for text in active.get_legend().get_texts()]
    assert "B2" in legend and "B1" not in legend
    assert "B2" not in [text.get_text() for text in active.texts]

    dlg._apply_plot_style(dict(style, annotate_names=False, annotate_fits=False), persist=True)
    clean = dlg.origin_figure("all").axes[0]
    assert not clean.texts and not clean.lines
    dlg.close()


# --- Export ------------------------------------------------------------------------


def test_export_button_follows_results_and_writes_the_workbook(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    _app()
    ws, (a1,) = _workspace(("A1f", B1))
    dlg = _dialog(W.flat_session_for(ws), ut_start_sec=UT_START)
    assert not dlg.export_button.isEnabled()
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    assert dlg.export_button.isEnabled()

    path = tmp_path / "split.xlsx"
    assert dlg._export_results(str(path)) is True
    wb = openpyxl.load_workbook(path)
    header, row = list(wb["Summary"].iter_rows(values_only=True))
    values = dict(zip(header, row))
    assert values["Station"] == "INDIA-GAURI"
    assert values["Date"] == "2014-11-05"
    assert values["event_name"] == "Event 1"
    assert values["upper_session"] == "A1f"
    assert values["source_session"] == "A1f"
    assert values["interval_start_UT"] == "09:29:59"
    assert values["magnetic_field_B"] == pytest.approx(dlg._results["magnetic_field_g"])
    assert values["alfven_mach_number_MA"] == pytest.approx(dlg._results["alfven_mach_number"])
    assert "BvR" in wb.sheetnames
    dlg.close()


def test_export_writes_one_row_per_event_with_results(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    _app()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    dlg = _dialog(W.flat_session_for(ws), ut_start_sec=UT_START)
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    dlg._new_event("A1f/A1h")
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    _pick_and_fit(dlg)
    dlg._calculate_parameters()

    path = tmp_path / "events.xlsx"
    assert dlg._export_results(str(path), scope="all") is True
    rows = list(openpyxl.load_workbook(path)["Summary"].iter_rows(values_only=True))
    names = [dict(zip(rows[0], row))["event_name"] for row in rows[1:]]
    assert names == ["Event 1", "A1f/A1h"]

    import json

    as_json = tmp_path / "events.json"
    assert dlg._export_results(str(as_json), scope="all") is True
    summary = json.loads(as_json.read_text(encoding="utf-8"))["tables"]["Summary"]
    assert [row["event_name"] for row in summary] == ["Event 1", "A1f/A1h"]
    assert dlg._export_results(str(tmp_path / "events.csv"), scope="all") is True
    assert (tmp_path / "events_points.csv").exists()

    only = tmp_path / "active.xlsx"
    assert dlg._export_results(str(only), scope="active") is True
    rows = list(openpyxl.load_workbook(only)["Summary"].iter_rows(values_only=True))
    assert [dict(zip(rows[0], row))["event_name"] for row in rows[1:]] == ["A1f/A1h"]
    dlg.close()


# --- Main window -------------------------------------------------------------------


def _main_window():
    win = MainWindow(theme=None)
    win.filename = "GAURI_20141105_combined_time"
    win.freqs = np.array([120.0, 110.0, 100.0, 90.0], dtype=float)
    win.time = np.array([1.0, 2.0, 3.0, 4.0], dtype=float)
    win.raw_data = np.arange(16, dtype=float).reshape(4, 4)
    win.noise_reduced_data = win.raw_data.copy()
    win.ut_start_sec = float(UT_START)
    return win


def test_main_window_offers_every_named_session_to_band_splitting():
    _app()
    win = _main_window()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    win._set_analysis_workspace(ws, mark_dirty=False)

    dlg = win._open_or_focus_type_ii_dialog()
    assert dlg is not None
    assert dlg.ut_start_sec == pytest.approx(UT_START)
    assert [item["name"] for item in dlg._named_sessions()] == ["B1", "B2"]
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    dlg.lower_run_combo.setCurrentIndex(dlg.lower_run_combo.findData(b2))
    QApplication.processEvents()
    event = win._workspace()["type_ii"]["events"][0]
    assert event["analyzer_assignment"] == {"upper": b1, "lower": b2}
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(121.39)
    dlg.close()
    win.close()


def test_main_window_keeps_picked_points_when_the_analyzer_reruns():
    _app()
    win = _main_window()
    win._on_analysis_session_changed(_session(B1), source="analyzer", log_message=False, mark_dirty=False)
    assert W.session_names(win._workspace()) == ["Session 1"]
    dlg = win._open_or_focus_type_ii_dialog()
    # One session: it feeds Calculate without being chosen.
    assert dlg._selected_run_id() == win._workspace()["sessions"][0]["id"]
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    QApplication.processEvents()
    assert dlg._results

    # An Analyzer window holding an older band-splitting copy reruns the fit of A1.
    stale = dict(_session(B2, fit_a=100.0), type_ii={})
    win._on_analysis_session_changed(stale, source="analyzer", log_message=False, mark_dirty=False)

    assert len(dlg._upper_points) == 3 and len(dlg._lower_points) == 3
    assert dlg._upper_fit is not None and dlg._lower_fit is not None
    assert W.session_names(win._workspace()) == ["Session 1"]
    # The inputs changed under the result, so it has to be calculated again.
    assert dlg._results == {}
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(99.27)
    dlg.close()
    win.close()
