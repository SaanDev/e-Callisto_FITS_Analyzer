"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Offscreen tests for Analysis > Shock and CME Heights: what it reads from the
Analyzer sessions, Solar Image Analysis and GCS CME Fitting, the choices, the
saved files, the PDF report's figure and Reset All. Nothing touches the network.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from src.backend.radio.density_models import fitted_backbone, shock_parameters
from src.backend.session import analysis_workspace as W
from src.backend.session import shock_cme_heights as S
from src.ui.app import shock_cme_window as window_module
from src.ui.app.shock_cme_window import ShockCMEWindow, collect_heights, shock_cme_report_figures

FILE_START = datetime(2024, 5, 10, 6, 30)
SPAN = (340.0, 740.0)
T0 = 40.0


def _app():
    return QApplication.instance() or QApplication([])


def _flush(times: int = 10):
    for _ in range(times):
        _app().processEvents()


def _lane(a=9.0e3, b=0.85, model="newkirk", fold=2):
    """A fitted lane as the Maximum Intensities and Analyzer windows keep it."""
    _t, freq, drift, err = fitted_backbone(a, b, SPAN[0] - T0, SPAN[1] - T0, a_err=60.0, b_err=0.002)
    made = shock_parameters(freq, drift, err, freq_err_mhz=0.3, model=model, fold=fold)
    shock = {key: value for key, value in made.items() if np.ndim(value) == 0}
    shock.update(start_freq_err_mhz=0.3, harmonic_number=1)
    times = np.linspace(*SPAN, 60)
    return {
        "max_intensity": {"time_channels": np.arange(60.0), "time_seconds": times, "freqs": a * (times - T0) ** -b},
        "analyzer": {
            "fit_params": {"a": a, "b": b, "std_errs": [60.0, 0.002], "r2": 0.99, "rmse": 0.3},
            "fold": fold, "density_model": model, "t0_s": T0, "shock_summary": shock,
        },
    }


def _workspace(session, name):
    ws, _session_id = W.add_session(W.empty_workspace(), session, name=name)
    return ws


@pytest.fixture
def main(tmp_path, monkeypatch):
    """The main window with a spectrum and one fitted lane, "A1"."""
    from src.ui.app.main_window import MainWindow
    from tests.helpers.learmonth import write_test_callisto_fit

    import src.ui.solar.sunpy_solar_viewer as viewer

    _app()
    cache = tmp_path / "sunpy_cache"
    cache.mkdir()
    monkeypatch.setattr(viewer, "_default_cache_dir", lambda: cache)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    path = write_test_callisto_fit(
        tmp_path / "BIR_20240510_063000_01.fit",
        data=(np.arange(40 * 60) % 200).reshape(40, 60).astype(np.uint8),
        freqs=np.linspace(80.0, 20.0, 40), time=np.linspace(0.0, 899.0, 60),
        date_obs="2024/05/10", time_obs="06:30:00",
    )
    window = MainWindow(theme=None)
    window.open_fits_paths([str(path)])
    _flush(20)
    window._set_analysis_workspace(_workspace(_lane(), "A1"), mark_dirty=False)
    yield window
    for name in ("_solar_data_analysis_window", "_gcs_window"):
        tool = getattr(window, name, None)
        if tool is not None:
            tool.close()
    window._project_dirty = False
    window.close()


def _cme(start_height, speed, count=5, first_min=20):
    end = FILE_START + timedelta(seconds=SPAN[1])
    for index in range(count):
        t = 60.0 * (first_min + 12 * index)
        jitter = 0.006 * (-1) ** index
        yield end + timedelta(seconds=t), start_height + speed * t / 695_700 + jitter


def _record_picks(main, start_height=1.2, speed=700.0, count=5):
    solar = main._ensure_solar_window()
    solar._measure.picks = {i: (when, h, 0.0, 0.0, 90.0) for i, (when, h) in enumerate(_cme(start_height, speed, count))}
    return solar


def _record_gcs(main, start_height=1.4, speed=800.0, shock=False):
    from src.ui.solar.solar_measure_tools import GCSFitEntry, ShockFitEntry

    gcs = main._ensure_gcs_window()
    if shock:
        gcs._tracks["shock"].fits = {
            when: ShockFitEntry(when, h, 10.0, 5.0, 0.0, 0.6, 0.2, 1.0, "spheroid", 12.0, 30, 3, 70.0, 0.1, 0.1, 0.05, True)
            for when, h in _cme(start_height, speed)
        }
    else:
        gcs._tracks["gcs"].fits = {
            when: GCSFitEntry(when, h, 10.0, 5.0, 0.0, 25.0, 0.4, 12.0, 30, 3, 70.0, 0.1, 0.1, 0.05, True)
            for when, h in _cme(start_height, speed)
        }
    return gcs


def test_the_menu_opens_one_window_that_says_what_is_missing(main):
    menu = next(a.menu() for a in main.menuBar().actions() if a.text() == "Analysis")
    assert "Shock and CME Heights" in [a.text() for a in menu.actions()]
    main.open_shock_cme_action.trigger()
    window = main._shock_cme_window
    assert isinstance(window, ShockCMEWindow) and window.isVisible()
    assert window.result.radio.name == "A1" and window.result.main is None
    assert "Nothing to compare yet" in window.result_label.text()
    assert "No CME heights yet" in window.notes_label.text()
    assert window.open_row.isVisible() and window.save_graph_button.isEnabled()
    main.open_shock_cme_action.trigger()
    assert main._shock_cme_window is window

    # Nothing at all: no file, no session.
    main._set_analysis_workspace(W.empty_workspace(), mark_dirty=False)
    window.refresh()
    assert window.result.radio is None and "fit a Type II lane" in window.notes_label.text()
    assert not window.save_graph_button.isEnabled() and not window.burst_check.isEnabled()


def test_it_reads_the_picks_circles_and_gcs_fits_of_the_project(main):
    solar = _record_picks(main)
    solar._measure.circles = {0: (FILE_START + timedelta(minutes=8), 1.3)}
    solar.tracking_panel.set_fit_order(2)
    _record_gcs(main)
    _record_gcs(main, 1.7, 900.0, shock=True)
    window = main.open_shock_cme_window()
    fronts = {track.key: track for track in window.result.fronts}
    assert set(fronts) == {S.PICKS, S.CIRCLES, S.GCS, S.GCS_SHOCK}
    assert fronts[S.PICKS].series.order == 2 and fronts[S.GCS].series.order == 1
    assert fronts[S.GCS].series.errors_rsun == (0.05,) * 5
    # Time 0 s of the spectrum is 06:30:00 UT, so the lane ends 740 s later.
    assert abs(window.result.radio.times[-1] - (FILE_START + timedelta(seconds=SPAN[1]))) < timedelta(milliseconds=5)
    row = window.result.main
    assert row.key == S.GCS and row.front_rsun == pytest.approx(1.4, abs=row.margin_rsun)
    assert "GCS apex" in window.result_label.text() and not window.open_row.isVisible()
    assert S.height_text(row) in window.numbers_label.text() and "95% range" in window.numbers_label.text()

    # The user's choice of front is kept when the window reads the project again.
    window.front_combo.setCurrentIndex(window.front_combo.findData(S.PICKS))
    assert window.result.main.key == S.PICKS
    window.refresh()
    assert window.result.main.key == S.PICKS and window.front_combo.currentData() == S.PICKS


def test_the_session_can_be_chosen_and_follows_the_analyzer(main):
    _record_picks(main)
    ws = _workspace(_lane(), "Lane A")
    ws, _id = W.add_session(ws, _lane(a=7.6e3, model="saito"), name="Lane B")
    main._set_analysis_workspace(ws, mark_dirty=False)
    window = main.open_shock_cme_window()
    names = [window.session_combo.itemText(i) for i in range(window.session_combo.count())]
    assert names == ["Lane A", "Lane B"] and window.session_combo.isEnabled()
    assert window.session_combo.currentText() == "Lane B"  # the active session
    window.session_combo.setCurrentIndex(0)
    assert window.result.radio.name == "Lane A" and window.result.radio.model == "newkirk"
    before = window.result.radio.heights_rsun[-1]
    main._set_analysis_workspace(_workspace(_lane(fold=4), "A1"), mark_dirty=False)
    window.refresh()
    assert window.result.radio.fold == 4 and window.result.radio.heights_rsun[-1] > before


def test_a_change_in_the_project_is_shown_without_a_button(main, monkeypatch):
    _record_picks(main)
    window = main.open_shock_cme_window()
    first = window.result.main.front_rsun
    _record_picks(main, start_height=1.6)
    main._project_coordinator.notify_modified()
    assert window._timer.isActive()
    window._timer.timeout.emit()
    assert window.result.main.front_rsun == pytest.approx(first + 0.4, abs=1e-6)


def test_the_saved_graph_and_table_hold_what_is_shown(main, monkeypatch, tmp_path):
    _record_gcs(main)
    window = main.open_shock_cme_window()
    paths = iter([tmp_path / "graph.png", tmp_path / "data.csv"])
    asked = []
    monkeypatch.setattr(window_module, "pick_export_path",
                        lambda _p, _c, name, _f, *_a: asked.append(name) or (str(next(paths)), ""))
    window.burst_check.setChecked(True)
    window.save_graph_button.click()
    window.save_data_button.click()
    assert asked == ["shock_cme_heights_20240510_063540"] * 2
    assert (tmp_path / "graph.png").stat().st_size > 10_000
    with open(tmp_path / "data.csv", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    measured = [float(row["height_rsun"]) for row in rows if row["kind"] == "measured"]
    assert measured == pytest.approx(window.result.fronts[0].series.heights_rsun, abs=1e-5)


def test_the_report_has_the_graph_only_with_both_sides(main):
    assert shock_cme_report_figures(main) == []
    _record_gcs(main)
    result, _sessions, _id = collect_heights(main)
    report = main._build_project_report_input()
    figure = next(f for f in report.figures if f.title == "Shock and CME Heights")
    assert figure.png_bytes and figure.caption == S.report_caption(result)
    assert S.height_text(result.main) in figure.caption


@pytest.mark.parametrize("size", [(620, 860), (1000, 560), (1500, 900)])
def test_it_fits_every_shape_of_screen(main, size):
    _record_gcs(main)
    window = main.open_shock_cme_window()
    window.resize(*size)
    _flush()
    assert window.width() <= size[0] and window.height() <= size[1]
    assert window.canvas.width() >= 280 and window.canvas.height() >= 220
    assert window.save_graph_button.isVisible()
    bottom = window.save_graph_button.mapTo(window, window.save_graph_button.rect().bottomRight())
    assert bottom.y() <= window.height() and bottom.x() <= window.width()


def test_reset_all_closes_it_for_good(main):
    import shiboken6

    window = main.open_shock_cme_window()
    main._project_dirty = False
    main.reset_all()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    _flush()
    assert main._shock_cme_window is None and not shiboken6.isValid(window)
    main._project_coordinator.notify_modified()  # nothing is left listening
