"""
e-CALLISTO FITS Analyzer
Version 3.4.0
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Type II band-splitting window: zoom modes, the UT time axis, custom titles
and axis labels, the named session used for each band, several events, results
that follow the picked points, the colormap, annotations and the Excel export.
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.backend.session import analysis_workspace as W
from src.backend.session.type_ii_events import speed_values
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


# The lanes _pick_and_fit() picks, as the Analyzer would fit them.
UPPER_LANE = {"a": 118.0, "b": 0.11}
LOWER_LANE = {"a": 108.0, "b": 0.115}


def _session(shock, *, lane=UPPER_LANE, freqs=(118.0, 104.0)):
    return {
        "source": {"filename": "GAURI_20141105_combined_time", "shape": [4, 5]},
        "max_intensity": {"time_channels": [0.0, 2.0], "time_seconds": [1.0, 3.0], "freqs": list(freqs)},
        "analyzer": {"fold": 2, "fit_params": dict(lane), "shock_summary": dict(shock)},
    }


def _dialog(session=None, **kwargs):
    data = np.random.default_rng(1).random((4, 5))
    freqs = np.array([120.0, 110.0, 100.0, 90.0], dtype=float)
    times = np.array([1.0, 2.0, 3.0, 4.0, 5.0], dtype=float)
    return TypeIIBandSplittingDialog(data, freqs, times, "GAURI_20141105_combined_time", session=session, **kwargs)


UPPER = [(1.0, 118.0), (2.0, 110.0), (3.0, 104.0)]
LOWER = [(1.0, 108.0), (2.0, 100.0), (3.0, 95.0)]


def _pick_and_fit(dlg):
    dlg._set_points("upper", UPPER)
    dlg._set_points("lower", LOWER)


class _Click:
    def __init__(self, pos, right=False):
        self._pos = pos
        self._right = right

    def button(self):
        from PySide6.QtCore import Qt

        return Qt.MouseButton.RightButton if self._right else Qt.MouseButton.LeftButton

    def scenePos(self):
        return self._pos


def _click_at(dlg, x, y, *, right=False):
    dlg._on_plot_clicked(_Click(dlg.plot_item.vb.mapViewToScene(pg.Point(x, y)), right))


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
    dlg._set_active_band("lower")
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
    dlg = _dialog(_session(B1), ut_start_sec=UT_START)
    _pick_and_fit(dlg)
    dlg.plot_item.vb.setRange(xRange=(1.5, 3.5), yRange=(95.0, 115.0), padding=0.0)
    dlg._on_view_changed_manually()

    dlg.bvr_button.setChecked(True)
    assert dlg._plot_mode == "bvr"
    assert not dlg.zoom_box_button.isEnabled()
    # Heights are plain numbers, not clock times.
    assert dlg.plot_item.getAxis("bottom").tickStrings([1.5], 1.0, 0.1) == ["1.5"]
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
        ws, session_id = W.add_session(ws, _session(shock, lane=(UPPER_LANE, LOWER_LANE)[index]), name=name)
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
    upper_result = dict(dlg._results)
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(121.39)
    assert upper_result["source_session_name"] == "B1"
    assert "B1" in dlg.analyzer_source_label.text()

    dlg.source_band_combo.setCurrentIndex(1)
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(99.27)
    assert dlg._results["source_session_name"] == "B2"
    assert dlg._results["compression_ratio"] == pytest.approx(upper_result["compression_ratio"])
    assert dlg._results["alfven_speed_km_s"] != pytest.approx(upper_result["alfven_speed_km_s"])

    state = dlg.session_state()["type_ii"]
    assert state["analyzer_source_band"] == "lower"
    assert [item["name"] for item in state["sessions"]] == ["B1", "B2"]
    assert state["events"][0]["analyzer_assignment"] == {"upper": b1, "lower": b2}
    dlg.close()


def test_the_session_that_fits_the_points_is_chosen_and_the_window_says_so():
    _app()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    dlg = _dialog(W.flat_session_for(ws))
    assert dlg.upper_run_combo.currentData() == ""
    # "Shock speed from" is a question only when both bands have a session.
    assert dlg.source_band_combo.isHidden()

    dlg._set_points("upper", UPPER)
    assert dlg.upper_run_combo.currentData() == b1
    assert "B1" in dlg.status.currentMessage()
    dlg._set_points("lower", LOWER)
    assert dlg.lower_run_combo.currentData() == b2
    assert not dlg.source_band_combo.isHidden()

    # A session taken off by hand stays off.
    dlg.lower_run_combo.setCurrentIndex(0)
    dlg._set_points("lower", LOWER[:2])
    assert dlg.lower_run_combo.currentData() == ""
    dlg.close()


def test_a_session_of_another_lane_is_not_chosen():
    _app()
    ws = W.empty_workspace()
    ws, _id = W.add_session(ws, _session(B1, lane={"a": 60.0, "b": 0.1}), name="C1")
    dlg = _dialog(W.flat_session_for(ws))
    _pick_and_fit(dlg)
    assert dlg.upper_run_combo.currentData() == "" and dlg.lower_run_combo.currentData() == ""
    assert dlg._results["compression_ratio"] > 1.0
    assert dlg._results.get("magnetic_field_g") is None
    assert "session" in dlg.message_label.text().lower()
    dlg.close()


# --- Live results ------------------------------------------------------------------


def _shown(dlg):
    dlg.resize(1200, 800)
    dlg.show()
    QApplication.processEvents()
    dlg.add_points_button.setChecked(True)
    return dlg


def test_results_follow_the_clicks_without_a_button():
    _app()
    ws, _ids = _workspace(("B1", B1))
    dlg = _shown(_dialog(W.flat_session_for(ws)))
    _click_at(dlg, *UPPER[0])
    assert dlg._upper_fit is None and dlg.message_label.text()
    _click_at(dlg, *UPPER[2])
    assert dlg._upper_fit is not None
    dlg._set_active_band("lower")
    _click_at(dlg, *LOWER[0])
    assert dlg._results == {}
    _click_at(dlg, *LOWER[2])
    assert dlg._results["magnetic_field_g"] > 0.0
    # Two points a band leave no scatter, so no error is claimed.
    assert "±" not in dlg.compression_label.text()
    _click_at(dlg, *LOWER[1])
    dlg._set_active_band("upper")
    _click_at(dlg, *UPPER[1])
    assert "±" in dlg.compression_label.text()
    assert dlg.upper_band_button.text() == "Upper band (3)"
    dlg.close()


def _manual(dlg):
    dlg.fit_mode_combo.setCurrentIndex(dlg.fit_mode_combo.findData("manual"))
    return dlg


def test_picking_can_be_stopped_in_every_way_offered():
    _app()
    dlg = _shown(_dialog())
    _click_at(dlg, *UPPER[0])
    assert len(dlg._upper_points) == 1 and dlg.pick_button.text() == "Stop Picking"

    def _stopped():
        assert not dlg.add_points_button.isChecked() and dlg.pan_button.isChecked()
        assert dlg.pick_button.text() == "Start Picking" and dlg.isVisible()
        _click_at(dlg, *UPPER[1])
        assert len(dlg._upper_points) == 1  # clicks add nothing now, and the point stays

    dlg.pick_button.click()
    _stopped()
    dlg.pick_button.click()
    assert dlg.add_points_button.isChecked()
    dlg.add_points_button.click()  # the toolbar button, a second time
    _stopped()
    dlg.add_points_button.click()
    assert dlg.add_points_button.isChecked()
    QTest.keyClick(dlg.plot_widget, Qt.Key.Key_Escape)
    _stopped()
    dlg.close()


def test_manual_fitting_waits_for_fit_and_calculate():
    _app()
    dlg = _shown(_manual(_dialog(_session(B1))))
    assert dlg.fit_button.isVisible()
    _pick_and_fit(dlg)
    assert dlg._upper_fit is None and dlg._results == {}
    assert "Press Fit" in dlg.message_label.text()
    state = dlg.session_state()
    assert state["type_ii"]["events"][0]["upper_fit"] is None

    dlg.fit_button.click()
    assert dlg._upper_fit and dlg._lower_fit and dlg._results == {}
    assert "Press Calculate" in dlg.message_label.text()
    dlg.calculate_button.click()
    made = dict(dlg._results)
    assert made["magnetic_field_g"] > 0.0 and dlg.bvr_button.isEnabled()

    # Another option keeps the results asked for up to date.
    dlg.density_band_combo.setCurrentIndex(1)
    assert dlg._results["magnetic_field_g"] > made["magnetic_field_g"]
    dlg.density_band_combo.setCurrentIndex(0)

    # A changed point leaves no fit or result that does not belong to the points.
    dlg.upper_scatter_item.dragStarted.emit()
    dlg.upper_scatter_item.pointDragged.emit(1, 2.0, 112.0)
    dlg.upper_scatter_item.dragFinished.emit()
    assert dlg._upper_fit is None and dlg._lower_fit and dlg._results == {}
    assert not dlg.bvr_button.isEnabled()
    dlg.calculate_button.click()
    assert dlg._results["compression_ratio"] != made["compression_ratio"]

    # Back to automatic, the results follow the points again.
    dlg._undo_last_point()
    assert dlg._results == {}
    dlg.fit_mode_combo.setCurrentIndex(0)
    assert dlg._results["compression_ratio"] == pytest.approx(made["compression_ratio"])
    assert not dlg.fit_button.isVisible()
    dlg.close()


def test_the_fitting_choice_is_remembered_and_the_project_does_not_calculate_behind_it():
    _app()
    ws, _ids = _workspace(("B1", B1))
    dlg = _manual(_dialog(W.flat_session_for(ws)))
    _pick_and_fit(dlg)
    dlg._new_event("Two")
    _pick_and_fit(dlg)
    state = dlg.session_state()
    dlg.close()

    saved = W.absorb_flat_session(ws, state, source="type_ii")
    assert saved["type_ii"]["fit_mode"] == "manual"
    assert all(event["results"].get("compression_ratio") is None for event in saved["type_ii"]["events"])

    again = _dialog(W.flat_session_for(saved))
    assert again.fit_mode_combo.currentData() == "manual" and not again._results.get("compression_ratio")
    # Automatic fitting also brings the event not on show up to date.
    again.fit_mode_combo.setCurrentIndex(0)
    assert all(event["results"].get("magnetic_field_g") for event in again._all_events())
    again.close()
    assert _dialog().fit_mode_combo.currentData() == "auto"


def test_calculate_is_there_with_automatic_fitting_too():
    _app()
    dlg = _shown(_dialog(_session(B1)))
    assert dlg.calculate_button.isVisible() and dlg.calculate_button.text() == "Calculate"
    dlg.calculate_button.click()
    assert dlg._results == {} and "two points" in dlg.status.currentMessage()
    _pick_and_fit(dlg)
    before = dict(dlg._results)
    dlg.calculate_button.click()
    assert dlg._results == before and "Calculated Event 1" in dlg.status.currentMessage()
    dlg.close()


def test_results_show_both_shock_speeds():
    _app()
    dlg = _dialog(_session(B1))
    _pick_and_fit(dlg)
    shown = {mode: label.text() for mode, label in dlg.magnetic_field_labels.items()}
    speeds = {mode: label.text() for mode, label in dlg.alfven_speed_labels.items()}
    assert "—" not in "".join([*shown.values(), *speeds.values()])
    assert shown["initial"] != shown["average"] and speeds["initial"] != speeds["average"]
    initial = dlg._results["magnetic_field_g"]
    values = speed_values(dlg._results, dlg._analysis_inputs_from_context())
    # The other speed's values are what choosing that speed gives.
    dlg.speed_mode_combo.setCurrentIndex(1)
    assert dlg._results["magnetic_field_g"] == pytest.approx(values["average"]["magnetic_field_g"])
    assert values["initial"]["magnetic_field_g"] == pytest.approx(initial)
    assert {mode: label.text() for mode, label in dlg.magnetic_field_labels.items()} == shown
    dlg.close()


def test_lanes_are_labelled_by_event_and_band():
    _app()
    ws, (b1,) = _workspace(("B1", B1))
    dlg = _dialog(W.flat_session_for(ws))
    dlg._rename_event("A1")
    _pick_and_fit(dlg)
    names = {item.toPlainText() for (_event, _band, *kind), (_sig, item) in dlg._overlay_items.items() if kind == ["name"]}
    assert names == {"A1-Upper Band", "A1-Lower Band"}
    legend = [text.get_text() for text in dlg.origin_figure().axes[0].get_legend().get_texts()]
    assert legend == ["A1-Upper Band", "A1-Upper Band fit", "A1-Lower Band", "A1-Lower Band fit"]
    dlg.close()


def test_a_point_can_be_dragged_deleted_and_brought_back():
    _app()
    dlg = _shown(_dialog(_session(B1)))
    _pick_and_fit(dlg)
    before = dlg._results["compression_ratio"]
    heard = []
    dlg.sessionChanged.connect(heard.append)

    dlg.upper_scatter_item.dragStarted.emit()
    dlg.upper_scatter_item.pointDragged.emit(1, 2.0, 112.0)
    dlg.upper_scatter_item.pointDragged.emit(1, 2.1, 113.0)
    assert dlg._upper_points[1] == (2.1, 113.0)
    assert dlg._results["compression_ratio"] != before
    assert heard == []  # the main window hears once, on release
    dlg.upper_scatter_item.dragFinished.emit()
    assert len(heard) == 1
    dlg._undo_last_point()
    assert dlg._upper_points == UPPER
    assert dlg._results["compression_ratio"] == pytest.approx(before)

    # Right-click deletes a point of either band, not only the chosen one.
    _click_at(dlg, *LOWER[1], right=True)
    assert dlg._lower_points == [LOWER[0], LOWER[2]]
    _click_at(dlg, 4.8, 92.0, right=True)
    assert len(dlg._upper_points) == 3 and len(dlg._lower_points) == 2
    dlg._undo_last_point()
    assert dlg._lower_points == LOWER

    dlg._clear_active_band()
    assert dlg._upper_points == [] and dlg._results == {}
    dlg._undo_last_point()
    assert dlg._upper_points == UPPER and dlg._results
    dlg.close()


def test_points_move_only_in_points_mode():
    _app()
    dlg = _dialog()
    assert not dlg.upper_scatter_item.movable
    dlg.add_points_button.setChecked(True)
    assert dlg.upper_scatter_item.movable and dlg.lower_scatter_item.movable
    dlg.zoom_box_button.setChecked(True)
    assert not dlg.upper_scatter_item.movable
    dlg.close()


def test_snap_moves_a_click_to_the_peak_only_when_asked():
    _app()
    data = np.zeros((40, 5))
    data[20, :] = 10.0
    freqs = np.linspace(120.0, 81.0, 40)
    dlg = _shown(TypeIIBandSplittingDialog(data, freqs, np.arange(1.0, 6.0), "demo.fit"))
    _click_at(dlg, 3.0, 102.0)
    assert dlg._upper_points[-1][1] == pytest.approx(102.0, abs=0.2)
    dlg.snap_check.setChecked(True)
    _click_at(dlg, 3.0, 102.0)
    assert dlg._upper_points[-1][1] == pytest.approx(100.0, abs=0.2)
    dlg.close()


def test_the_density_band_is_the_users_choice_and_kept_with_the_event():
    _app()
    dlg = _dialog(_session(B1))
    _pick_and_fit(dlg)
    lower = dict(dlg._results)
    assert lower["density_band"] == "lower"
    dlg.density_band_combo.setCurrentIndex(1)
    upper = dict(dlg._results)
    assert upper["compression_ratio"] == pytest.approx(lower["compression_ratio"])
    assert upper["magnetic_field_g"] > lower["magnetic_field_g"]
    state = dlg.session_state()
    dlg.close()
    again = _dialog(state)
    assert again.density_band_combo.currentData() == "upper"
    assert again._results["magnetic_field_g"] == pytest.approx(upper["magnetic_field_g"])
    again.close()


def test_results_of_an_earlier_version_stay_until_updated():
    _app()
    ws, _ids = _workspace(("B1", B1))
    dlg = _dialog(W.flat_session_for(ws))
    _pick_and_fit(dlg)
    state = dlg.session_state()
    dlg.close()
    for block in (state["type_ii"], state["type_ii"]["events"][0]):
        block["results"] = {
            key: value
            for key, value in dict(block["results"], magnetic_field_g=9.9).items()
            if key in ("compression_ratio", "alfven_mach_number", "alfven_speed_km_s", "magnetic_field_g")
        }

    old = _dialog(state)
    assert old._results["magnetic_field_g"] == pytest.approx(9.9)
    assert "earlier method" in old.method_label.text()
    assert old.session_state()["type_ii"]["results"]["magnetic_field_g"] == pytest.approx(9.9)
    old.calculate_button.click()
    assert old._results["magnetic_field_g"] < 9.0
    assert old.method_label.isHidden()
    old.close()


def test_an_empty_pixel_leaves_the_other_colours_as_they_are():
    _app()

    def drawn(data):
        dlg = _shown(_dialog(_session(B1), display_data=data, display_levels=(0.5, 3.0)))
        dlg.image_item.render()
        image = dlg.image_item.qimage.convertToFormat(QImage.Format.Format_RGB888)
        rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
        rows = rows[:, : 3 * image.width()].astype(int).copy()
        dlg.close()
        return rows

    data = np.linspace(0.0, 4.0, 20).reshape(4, 5)
    whole = drawn(data)
    data[0, 0] = np.nan
    assert np.abs(drawn(data)[1:] - whole[1:]).max() <= 3


def test_a_click_does_not_redraw_the_image(monkeypatch):
    _app()
    dlg = _shown(_dialog(_session(B1)))
    drawn = []
    original = dlg.image_item.setImage
    # pyqtgraph calls it again, without an image, for new levels or colours.
    monkeypatch.setattr(dlg.image_item, "setImage", lambda *a, **k: (drawn.extend([1] if a else []), original(*a, **k)))
    _click_at(dlg, *UPPER[0])
    _pick_and_fit(dlg)
    assert drawn == []
    dlg.cmap_combo.setCurrentIndex(dlg.cmap_combo.findData("inferno"))
    assert drawn == [1]
    dlg.close()


def test_events_keep_their_own_points_sessions_and_results():
    _app()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    dlg = _dialog(W.flat_session_for(ws))
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    _pick_and_fit(dlg)
    first_id = dlg._active_event_id
    first_x = dlg._results["compression_ratio"]

    assert dlg._new_event("A1f/A1h") is True
    assert dlg.event_combo.currentText() == "A1f/A1h"
    assert dlg._upper_points == [] and dlg._results == {}
    assert dlg.upper_run_combo.currentData() == ""
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    dlg._set_points("upper", [(2.0, 112.0), (3.0, 105.0), (4.0, 98.0)])
    dlg._set_points("lower", [(2.0, 100.0), (3.0, 96.0), (4.0, 91.0)])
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

    # Refitting a session changes the results of every event that uses it.
    faster = dict(B2, initial_shock_speed_km_s=2 * B2["initial_shock_speed_km_s"])
    old_speed = events[1]["results"]["alfven_speed_km_s"]
    ws = W.absorb_flat_session(ws, dlg.session_state(), source="type_ii")
    ws = W.absorb_flat_session(W.set_active_session(ws, b2), _session(faster, lane=LOWER_LANE), source="analyzer")
    other = ws["type_ii"]["events"][1]
    assert other["results"]["alfven_speed_km_s"] == pytest.approx(2 * old_speed)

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
    dlg._set_points("upper", [(2.0, 112.0), (3.0, 105.0), (4.0, 98.0)])
    dlg._set_points("lower", [(2.0, 100.0), (3.0, 96.0), (4.0, 91.0)])

    style = dict(dlg._plot_style, annotate_names=True)
    dlg._apply_plot_style(style, persist=True)
    texts_all = [text.get_text() for text in dlg.origin_figure("all").axes[0].texts]
    active = dlg.origin_figure("active").axes[0]
    assert "Event 1-Upper Band" in texts_all and "A1f/A1h-Upper Band" in texts_all
    assert dlg.origin_figure("all").axes[0].get_legend() is None
    # One event keeps its legend; the lane names are in it, not beside the lanes.
    legend = [text.get_text() for text in active.get_legend().get_texts()]
    assert "A1f/A1h-Upper Band" in legend and "Event 1-Upper Band" not in legend
    assert "A1f/A1h-Upper Band" not in [text.get_text() for text in active.texts]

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
    assert values["magnetic_field_B_initial"] == pytest.approx(dlg._results["magnetic_field_g"])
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
    dlg._new_event("A1f/A1h")
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    _pick_and_fit(dlg)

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


def test_the_export_agrees_with_the_window_after_a_session_is_refitted(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    _app()
    win = _main_window()
    ws, (b1, b2) = _workspace(("B1", B1), ("B2", B2))
    win._set_analysis_workspace(ws, mark_dirty=False)
    dlg = win._open_or_focus_type_ii_dialog()
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    _pick_and_fit(dlg)
    dlg.source_band_combo.setCurrentIndex(0)
    first = dlg._active_event_id
    dlg._new_event("Second")
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    _pick_and_fit(dlg)
    QApplication.processEvents()

    # Refit B1 while the other event is on show.
    faster = dict(B1, initial_shock_speed_km_s=3000.0)
    win._set_analysis_workspace(W.set_active_session(win._workspace(), b1))
    win._on_analysis_session_changed(_session(faster), source="analyzer", log_message=False, mark_dirty=False)
    QApplication.processEvents()

    path = tmp_path / "all.xlsx"
    assert dlg._export_results(str(path), scope="all") is True
    rows = list(openpyxl.load_workbook(path)["Summary"].iter_rows(values_only=True))
    row = next(r for r in (dict(zip(rows[0], line)) for line in rows[1:]) if r["event_name"] == "Event 1")
    assert row["shock_speed_initial"] == pytest.approx(3000.0)
    assert row["alfven_speed_VA_initial"] == pytest.approx(3000.0 / row["alfven_mach_number_MA"])

    dlg.event_combo.setCurrentIndex(dlg.event_combo.findData(first))
    assert dlg._results["alfven_speed_km_s"] == pytest.approx(row["alfven_speed_VA_initial"])
    assert dlg._results["magnetic_field_g"] == pytest.approx(row["magnetic_field_B_initial"])
    _sessions, events = win._report_named_analysis(win._analysis_session)
    told = next(event for event in events if event["name"] == "Event 1")
    assert told["results"]["magnetic_field_g"] == pytest.approx(row["magnetic_field_B_initial"])
    assert "lower band" in told["method"]
    dlg.close()
    win.close()


def test_export_asks_once_for_scope_and_file():
    from src.ui.radio.dialogs.type_ii_export_dialog import TypeIIExportDialog

    _app()
    dialog = TypeIIExportDialog(None, event_count=2, active_name="B1/B2", active_ready=True, note="")
    assert dialog.scope() == "all" and dialog.append() is False
    dialog.close()
    only = TypeIIExportDialog(None, event_count=1, active_name="B1/B2", active_ready=False, note="Left out: A")
    assert only.scope() == "all"
    only.close()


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
    # The only session fits the upper lane: it is chosen from the points.
    _pick_and_fit(dlg)
    assert dlg._selected_run_id() == win._workspace()["sessions"][0]["id"]
    QApplication.processEvents()
    before = dict(dlg._results)

    # An Analyzer window holding an older band-splitting copy reruns the fit of A1.
    stale = dict(_session(B2, lane=dict(UPPER_LANE, a=118.5)), type_ii={})
    win._on_analysis_session_changed(stale, source="analyzer", log_message=False, mark_dirty=False)

    assert len(dlg._upper_points) == 3 and len(dlg._lower_points) == 3
    assert dlg._upper_fit is not None and dlg._lower_fit is not None
    assert W.session_names(win._workspace()) == ["Session 1"]
    # The results follow the new shock speed.
    assert dlg._results["alfven_speed_km_s"] == pytest.approx(
        before["alfven_speed_km_s"] * B2["initial_shock_speed_km_s"] / B1["initial_shock_speed_km_s"]
    )
    assert dlg._analysis_inputs_from_context()["start_freq_mhz"] == pytest.approx(99.27)
    dlg.close()
    win.close()


# --- The density models compared ----------------------------------------------------


def _analyzed_workspace(model="leblanc"):
    """The real Analyzer window's result for a harmonic lane, as the one named session."""
    from src.ui.gui_main import AnalyzeDialog

    # Two points lie before t = 0, where the power law does not exist.
    times = np.concatenate([[-0.5, -0.2], np.linspace(1.0, 5.0, 40)])
    freqs = 118.0 * np.maximum(times, 0.9) ** -0.11 + np.random.default_rng(7).normal(0.0, 0.1, times.size)
    analyzer = AnalyzeDialog(
        times / 0.25, freqs, "GAURI_20141105_combined_time", fundamental=False, harmonic=True, time_seconds=times
    )
    analyzer.fold_combo.setCurrentIndex(1)
    analyzer.density_model_combo.setCurrentIndex(analyzer.density_model_combo.findData(model))
    analyzer.plot_fit()
    ws, _session_id = W.add_session(W.empty_workspace(), analyzer.session_state(), name="A1")
    return analyzer, ws


def test_the_model_comparison_matches_the_analyzers():
    from src.backend.session.type_ii_events import compare_session_models

    _app()
    analyzer, ws = _analyzed_workspace()
    again = compare_session_models(W.session_summaries(ws)[0])
    assert set(again) == set(analyzer._model_comparison)
    for key, values in analyzer._model_comparison.items():
        for name in (
            "initial_shock_speed_km_s", "initial_shock_speed_err_km_s", "initial_shock_height_err_rs",
            "avg_shock_speed_km_s", "avg_shock_height_rs",
        ):
            assert again[key][name] == pytest.approx(values[name], rel=1e-9, nan_ok=True), (key, name)
    analyzer.close()


def test_the_compare_models_card_shows_every_model_and_both_speeds():
    _app()
    analyzer, ws = _analyzed_workspace()
    dlg = _dialog(W.flat_session_for(ws), ut_start_sec=UT_START)
    dlg.show()
    panel = dlg.model_panel
    from src.ui.widgets.collapsible_sections import is_group_expanded, set_group_expanded

    assert not is_group_expanded(dlg.models_box) and not panel.table.isVisible()
    set_group_expanded(dlg.models_box, True)
    assert panel.empty_label.isVisible() and not panel.table.isVisible()

    _pick_and_fit(dlg)
    dlg.upper_run_combo.setCurrentIndex(1)
    assert panel.table.isVisible() and not panel.empty_label.isVisible()
    rows = [[panel.table.item(r, c).text() if panel.table.item(r, c) else "" for c in range(4)] for r in range(12)]
    assert rows[0][0] == "Initial shock speed (2-fold)" and rows[6][0] == "Average shock speed (2-fold)"
    assert [row[0] for row in rows[1:6]] == ["Newkirk", "Saito", "Leblanc", "Baumbach-Allen", "Mann"]
    # The session's own model is bold and gives the values in Results.
    assert [panel.table.item(r, 0).font().bold() for r in range(1, 6)] == [False, False, True, False, False]
    shown = speed_values(dlg._results, dlg._analysis_inputs_from_context())
    assert rows[3][3] == f"{shown['initial']['magnetic_field_g']:.3f}"
    assert rows[9][2] == f"{shown['average']['alfven_speed_km_s']:.0f}"
    assert "Average" in panel.range_label.text() and " G" in panel.range_label.text()

    payload = dlg.export_payload()["events"][0]["model_comparison"]
    assert len(payload["rows"]) == 5 and payload["density_model"] == "leblanc"

    # Without a session there is no shock speed to compare, and the card says what to do.
    dlg.upper_run_combo.setCurrentIndex(0)
    assert not panel.table.isVisible() and "session" in panel.empty_label.text()
    dlg.close()
    analyzer.close()


# --- The same lanes picked again ------------------------------------------------------


def _shifted(points, by):
    return [(t, f + by) for t, f in points]


def _repeat_dialog():
    from src.ui.widgets.collapsible_sections import set_group_expanded

    ws, (b1,) = _workspace(("B1", B1))
    dlg = _dialog(W.flat_session_for(ws), ut_start_sec=UT_START)
    dlg.show()
    set_group_expanded(dlg.repeat_box, True)
    return dlg


def test_repeated_picks_hide_the_event_and_give_a_spread():
    _app()
    dlg = _repeat_dialog()
    panel = dlg.repeat_panel
    assert not panel.start_button.isEnabled()  # nothing to repeat yet
    _pick_and_fit(dlg)
    dlg.upper_run_combo.setCurrentIndex(1)
    own = dict(dlg._results)
    assert panel.start_button.isEnabled() and not panel.table.isVisible()
    sent = []
    dlg.sessionChanged.connect(sent.append)

    panel.start_button.click()
    # Nothing of the event may be seen: points, fits, names, results.
    assert dlg._upper_points == [] and dlg._lower_points == [] and dlg._overlay_items == {}
    assert dlg.compression_label.text().count("—") == 1 and "Hidden" in dlg.message_label.text()
    assert dlg.add_points_button.isChecked() and not panel.save_button.isEnabled()
    assert not dlg.event_panel.isEnabled() and not dlg.export_button.isEnabled() and not dlg.save_plot_button.isEnabled()

    dlg._set_points("upper", _shifted(UPPER, 0.4))
    dlg._set_points("lower", _shifted(LOWER, -0.3))
    assert "—" in dlg.compression_label.text()  # the attempt's own results are hidden too
    # What the main window gets meanwhile is the event, not the attempt.
    assert list(sent[-1]["type_ii"]["upper"]["freqs"]) == [f for _t, f in UPPER]
    assert sent[-1]["type_ii"]["results"]["compression_ratio"] == pytest.approx(own["compression_ratio"])
    assert panel.save_button.isEnabled()
    panel.save_button.click()

    # Two of three: the next attempt starts, empty again.
    assert dlg._attempt is not None and dlg._upper_points == [] and "Attempt 3" in panel.text_label.text()
    dlg._set_points("upper", _shifted(UPPER, -0.2))
    dlg._set_points("lower", _shifted(LOWER, 0.3))
    panel.save_button.click()

    # The event is back as it was, with the spread beside the error of the results.
    assert dlg._attempt is None and [f for _t, f in dlg._upper_points] == [f for _t, f in UPPER]
    assert dlg._results["compression_ratio"] == pytest.approx(own["compression_ratio"])
    assert panel.table.isVisible() and panel.table.rowCount() == 6
    assert panel.table.item(0, 0).text() == "X" and "3 attempts" in panel.text_label.text()
    assert dlg.event_panel.isEnabled() and dlg.export_button.isEnabled()
    exported = dlg.export_payload()["events"][0]
    assert exported["repeatability"]["attempts"] == 3
    assert exported["results"]["compression_ratio"] == pytest.approx(own["compression_ratio"])

    # A fourth is one more than needed, so it is not counted against the least number.
    panel.start_button.click()
    assert "Attempt 4.<" in panel.text_label.text()
    panel.cancel_button.click()

    panel.remove_button.click()
    assert not panel.table.isVisible() and "2 of at least 3" in panel.text_label.text()
    dlg.close()


def test_a_cancelled_attempt_changes_nothing():
    _app()
    dlg = _repeat_dialog()
    _pick_and_fit(dlg)
    steps = len(dlg._undo[dlg._active_event_id])
    before = dlg.session_state()["type_ii"]
    dlg.repeat_panel.start_button.click()
    dlg._set_points("upper", _shifted(UPPER, 3.0))
    dlg._undo_last_point()
    assert dlg._upper_points == []
    dlg._undo_last_point()  # not further back than the attempt
    assert dlg._upper_points == []
    dlg.repeat_panel.cancel_button.click()
    after = dlg.session_state()["type_ii"]
    assert list(after["upper"]["freqs"]) == list(before["upper"]["freqs"])
    assert "repeat_picks" not in after["events"][0]
    assert len(dlg._undo[dlg._active_event_id]) == steps

    # Closing the window in the middle of an attempt drops it as well.
    dlg.repeat_panel.start_button.click()
    dlg._set_points("upper", _shifted(UPPER, 3.0))
    states = []
    dlg.sessionChanged.connect(states.append)
    dlg.close()
    assert list(states[-1]["type_ii"]["upper"]["freqs"]) == list(before["upper"]["freqs"])


def test_attempts_that_give_no_result_are_not_saved():
    _app()
    dlg = _repeat_dialog()
    _pick_and_fit(dlg)
    dlg.repeat_panel.start_button.click()
    dlg._set_points("upper", LOWER)
    dlg._set_points("lower", UPPER)
    dlg.repeat_panel.save_button.click()
    assert dlg._attempt is not None and dlg._repeat_count() == 0
    assert "#b26a00" in dlg.repeat_panel.text_label.text()
    dlg.close()


def test_repeated_picks_survive_in_the_main_window():
    _app()
    from src.ui.widgets.collapsible_sections import set_group_expanded

    win = _main_window()
    ws, _ids = _workspace(("B1", B1))
    win._set_analysis_workspace(ws)
    dlg = win._open_or_focus_type_ii_dialog()
    set_group_expanded(dlg.repeat_box, True)
    _pick_and_fit(dlg)
    dlg.repeat_panel.start_button.click()
    for shift in (0.3, -0.3):
        dlg._set_points("upper", _shifted(UPPER, shift))
        dlg._set_points("lower", LOWER)
        QApplication.processEvents()
        assert dlg._attempt is not None  # the main window's update does not drop it
        dlg.repeat_panel.save_button.click()
        QApplication.processEvents()
    event = win._workspace()["type_ii"]["events"][0]
    assert len(event["repeat_picks"]) == 2
    assert list(event["upper"]["freqs"]) == [f for _t, f in UPPER]
    dlg.close()
    win.close()


def test_lane_names_stay_inside_the_view():
    _app()
    dlg = _dialog(ut_start_sec=UT_START)
    dlg.resize(1100, 700)
    dlg.show()
    _pick_and_fit(dlg)
    QApplication.processEvents()
    for left in (0.9, -20.0):
        dlg.plot_item.vb.setRange(xRange=(left, 5.0), yRange=(85.0, 125.0), padding=0.0)
        QApplication.processEvents()
        view = dlg.plot_item.vb.sceneBoundingRect()
        for band in ("upper", "lower"):
            item = dlg._overlay_items[(dlg._active_event_id, band, "name")][1]
            assert item.mapRectToScene(item.boundingRect()).left() >= view.left() - 2.0, (left, band)
    dlg.close()
