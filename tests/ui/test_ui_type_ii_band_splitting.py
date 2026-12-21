"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Type II band-splitting window: zoom modes, the UT time axis, custom titles
and axis labels, the Analyzer run used for each band, and the Excel export.
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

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


def test_each_band_keeps_its_analyzer_run_and_the_source_is_chosen():
    _app()
    dlg = _dialog(_session(B1), ut_start_sec=UT_START)
    assert dlg.upper_run_combo.currentText().startswith("Run 1")
    assert dlg.lower_run_combo.currentData() == ""

    dlg.band_combo.setCurrentIndex(1)  # working on the lower band now
    dlg.restore_session(dict(dlg.session_state(), analyzer=_session(B2, fit_a=100.0)["analyzer"]), emit_change=False)
    assert dlg.lower_run_combo.currentText().startswith("Run 2")
    assert dlg.upper_run_combo.currentText().startswith("Run 1")

    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    upper_result = dict(dlg._results)
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(121.39)
    assert upper_result["analyzer_run_label"].startswith("Run 1")
    assert "Run 1" in dlg.analyzer_source_label.text()

    dlg.source_band_combo.setCurrentIndex(1)
    assert dlg._results == {}
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(99.27)
    dlg._calculate_parameters()
    assert dlg._results["analyzer_run_label"].startswith("Run 2")
    assert dlg._results["compression_ratio"] == pytest.approx(upper_result["compression_ratio"])
    assert dlg._results["alfven_speed_km_s"] != pytest.approx(upper_result["alfven_speed_km_s"])

    state = dlg.session_state()["type_ii"]
    assert state["analyzer_source_band"] == "lower"
    assert len(state["analyzer_runs"]) == 2
    dlg.close()


def test_rerunning_the_analyzer_keeps_points_and_the_other_band_result():
    _app()
    dlg = _dialog(_session(B1))
    _pick_and_fit(dlg)
    dlg._calculate_parameters()
    before = dict(dlg._results)

    dlg.band_combo.setCurrentIndex(1)
    dlg.restore_session(dict(dlg.session_state(), analyzer=_session(B2, fit_a=100.0)["analyzer"]), emit_change=False)

    assert len(dlg._upper_points) == 3 and len(dlg._lower_points) == 3
    assert dlg._upper_fit is not None and dlg._lower_fit is not None
    # The new run went to the lower band; the upper band run still feeds the result.
    assert dlg._results.get("magnetic_field_g") == pytest.approx(before["magnetic_field_g"])
    dlg.close()


# --- Export ------------------------------------------------------------------------


def test_export_button_follows_results_and_writes_the_workbook(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    _app()
    dlg = _dialog(_session(B1), ut_start_sec=UT_START)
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
    assert values["interval_start_UT"] == "09:29:59"
    assert values["magnetic_field_B"] == pytest.approx(dlg._results["magnetic_field_g"])
    assert values["alfven_mach_number_MA"] == pytest.approx(dlg._results["alfven_mach_number"])
    assert values["analyzer_run"].startswith("Run 1")
    assert "BvR" in wb.sheetnames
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


def test_main_window_remembers_both_runs_made_before_the_window_opens():
    _app()
    win = _main_window()
    win._on_analysis_session_changed(_session(B1), source="analyzer", log_message=False, mark_dirty=False)
    win._on_analysis_session_changed(_session(B2, fit_a=100.0), source="analyzer", log_message=False, mark_dirty=False)

    type_ii = win._analysis_session["type_ii"]
    assert len(type_ii["analyzer_runs"]) == 2
    assert all(type_ii["analyzer_assignment"].values())

    dlg = win._open_or_focus_type_ii_dialog()
    assert dlg is not None
    assert dlg.ut_start_sec == pytest.approx(UT_START)
    assert dlg.upper_run_combo.currentText().startswith("Run 1")
    assert dlg.lower_run_combo.currentText().startswith("Run 2")
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(121.39)
    dlg.close()
    win.close()


def test_main_window_keeps_picked_points_when_the_analyzer_reruns():
    _app()
    win = _main_window()
    win._on_analysis_session_changed(_session(B1), source="analyzer", log_message=False, mark_dirty=False)
    dlg = win._open_or_focus_type_ii_dialog()
    _pick_and_fit(dlg)
    dlg._emit_session_changed()
    QApplication.processEvents()

    dlg.band_combo.setCurrentIndex(1)
    # An Analyzer window holding an older Type II copy (no runs) sends a new run.
    stale = dict(_session(B2, fit_a=100.0), type_ii={})
    stale["type_ii"] = {
        "upper": dict(win._analysis_session["type_ii"]["upper"]),
        "lower": dict(win._analysis_session["type_ii"]["lower"]),
        "upper_fit": win._analysis_session["type_ii"]["upper_fit"],
        "lower_fit": win._analysis_session["type_ii"]["lower_fit"],
    }
    win._on_analysis_session_changed(stale, source="analyzer", log_message=False, mark_dirty=False)

    assert len(dlg._upper_points) == 3 and len(dlg._lower_points) == 3
    assert len(win._analysis_session["type_ii"]["analyzer_runs"]) == 2
    assert dlg.lower_run_combo.currentText().startswith("Run 2")
    assert dlg.upper_run_combo.currentText().startswith("Run 1")
    dlg.close()
    win.close()
