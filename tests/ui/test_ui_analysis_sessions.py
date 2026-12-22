"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Named analysis sessions in the main window: one per Type II lane (A1f, A1h,
B1 ...), the Maximum-Intensity and Analyzer windows following the active one,
project save and reopen, the Analyzer's session_name column and the report.
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from src.backend.session import analysis_workspace as W
from src.ui.gui_main import MainWindow

B1 = {
    "start_freq_mhz": 121.39,
    "initial_shock_speed_km_s": 1012.47,
    "avg_shock_speed_km_s": 1080.48,
    "initial_shock_height_rs": 1.187,
    "avg_shock_height_rs": 1.254,
}
B2 = dict(B1, start_freq_mhz=99.27, initial_shock_speed_km_s=1170.20, avg_shock_speed_km_s=1256.36)


def _app():
    return QApplication.instance() or QApplication([])


def _flush():
    for _ in range(3):
        QApplication.processEvents()


def _two_lane_window():
    win = MainWindow(theme=None)
    win.filename = "GAURI_20141105_094458_59.fit"
    win.freqs = np.linspace(200.0, 40.0, 40)
    win.time = np.arange(0.0, 60.0, 1.0)
    data = np.zeros((40, 60))
    for j in range(60):
        data[min(39, 5 + j // 3), j] = 10.0
        data[min(39, 15 + j // 3), j] = 6.0
    win.raw_data = data.copy()
    win.noise_reduced_data = data.copy()
    win.plot_data(win.noise_reduced_data, title="Background Subtracted")
    _flush()
    return win


def _lasso_upper_lane(win):
    mask = np.zeros_like(win.noise_reduced_data, dtype=bool)
    mask[:12, :] = True
    win._plot_isolated_burst(mask)
    _flush()


def _close(*windows):
    for win in windows:
        for attr in ("_max_intensity_dialog", "_analyze_dialog", "_type_ii_dialog"):
            dialog = getattr(win, attr, None)
            if dialog is not None:
                dialog.close()
        win.close()


def _session(shock, fit_a=1e3):
    return {
        "max_intensity": {"time_channels": np.arange(5.0), "time_seconds": np.arange(5.0) + 10, "freqs": np.linspace(150, 100, 5)},
        "analyzer": {"fit_params": {"a": fit_a, "b": 0.5, "r2": 0.97}, "fold": 1, "shock_summary": dict(shock)},
    }


def test_sessions_are_named_listed_and_followed_by_the_analysis_windows():
    _app()
    win = _two_lane_window()
    _lasso_upper_lane(win)
    # Band-splitting picks on every lane, not just the lassoed one.
    assert win._type_ii_spectrum_source() is win.noise_reduced_original

    asked = []
    win._ask_session_name = lambda title, current="": asked.append(current) or "my lane 1"
    win.plot_max_intensities()
    _flush()
    # Nothing is named for the user: the first lane's session gets the typed name.
    assert asked == [""]
    assert W.session_names(win._workspace()) == ["my lane 1"]
    assert win.rename_analysis_session("A1f") is True
    second = win.new_analysis_session("A1h")
    _flush()

    ws = win._workspace()
    assert W.session_names(ws) == ["A1f", "A1h"]
    assert ws["active_session_id"] == second
    assert win.analysis_session_list.count() == 2
    dialog = win._max_intensity_dialog
    assert dialog.windowTitle().endswith("A1h")
    assert dialog.session_header.combo.count() == 2

    # Picking A1f in the window's header switches the whole app to it.
    dialog.session_header.combo.setCurrentIndex(0)
    _flush()
    assert win._workspace()["active_session_id"] == ws["sessions"][0]["id"]
    assert dialog.windowTitle().endswith("A1f")
    assert win.analysis_session_list.currentRow() == 0

    assert win.delete_analysis_session(confirm=False) is True
    assert W.session_names(win._workspace()) == ["A1h"]
    _close(win)


def test_cancelling_the_name_makes_no_session(monkeypatch):
    _app()
    win = _two_lane_window()
    monkeypatch.setattr(win, "_ask_session_name", lambda title, current="": None)
    win.plot_max_intensities()
    _flush()
    assert W.session_names(win._workspace()) == []
    assert win._max_intensity_dialog is None
    _close(win)


def test_max_intensities_on_a_second_lane_asks_for_a_new_session(monkeypatch):
    _app()
    win = _two_lane_window()
    names = iter(["Typed name", "B2"])
    monkeypatch.setattr(win, "_ask_session_name", lambda title, current="": next(names))
    win.plot_max_intensities()
    _flush()
    asked = []
    monkeypatch.setattr(win, "_ask_new_or_replace_session", lambda name: asked.append(name) or "new")
    win.plot_max_intensities()
    _flush()
    assert asked == ["Typed name"]
    assert W.session_names(win._workspace()) == ["Typed name", "B2"]
    _close(win)


def test_project_save_and_reopen_keeps_every_session_and_event():
    _app()
    win = _two_lane_window()
    ws = W.empty_workspace()
    ws, b1 = W.add_session(ws, _session(B1), name="B1")
    ws, b2 = W.add_session(ws, _session(B2, 800.0), name="B2")
    win._set_analysis_workspace(ws, mark_dirty=False)
    dlg = win._open_or_focus_type_ii_dialog()
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    dlg.lower_run_combo.setCurrentIndex(dlg.lower_run_combo.findData(b2))
    dlg._new_event("A1f/A1h")
    _flush()

    meta, arrays = win._capture_project_payload()
    assert "analysis_workspace" in meta and "analysis_session" in meta

    reopened = MainWindow(theme=None)
    reopened.filename = win.filename
    reopened.raw_data = win.raw_data.copy()
    reopened._apply_project_payload(meta, arrays)
    _flush()
    back = reopened._workspace()
    assert W.session_names(back) == ["B1", "B2"]
    assert [event["name"] for event in back["type_ii"]["events"]] == ["Event 1", "A1f/A1h"]
    assert back["type_ii"]["events"][0]["analyzer_assignment"] == {"upper": b1, "lower": b2}
    assert reopened.analysis_session_list.count() == 2
    _close(win, reopened)


def _analysed_lassoed_burst():
    """A lasso over part of the time axis, analysed in all three windows."""
    win = _two_lane_window()
    win.on_lasso_select([(11.5, 30.0), (44.5, 30.0), (44.5, 210.0), (11.5, 210.0)])
    _flush()
    win._ask_session_name = lambda title, current="": "A1f"
    win.plot_max_intensities()
    _flush()
    win._open_or_focus_analyzer_dialog(win._max_intensity_dialog.session_state())
    win._analyze_dialog.plot_fit()
    _flush()
    type_ii = win._open_or_focus_type_ii_dialog()
    type_ii._set_points("upper", [(14.0, 160.0), (25.0, 145.0), (40.0, 125.0)])
    type_ii._set_points("lower", [(14.0, 120.0), (25.0, 105.0), (40.0, 85.0)])
    type_ii._calculate()
    _flush()
    return win


def _window_values(win):
    """What the three analysis windows show, without the ids and times of saving."""
    maxima = win._max_intensity_dialog.session_state()["max_intensity"]
    analyzer = win._analyze_dialog.session_state()
    type_ii = win._type_ii_dialog.session_state()["type_ii"]
    return {
        "maxima": maxima,
        "analyzer_maxima": analyzer["max_intensity"],
        "analyzer": analyzer["analyzer"],
        "type_ii": {key: type_ii[key] for key in ("upper", "lower", "upper_fit", "lower_fit", "fold", "results")},
    }


def _assert_same(before, after, where=""):
    if isinstance(before, dict):
        assert set(before) == set(after), where
        for key in before:
            _assert_same(before[key], after[key], f"{where}/{key}")
    elif isinstance(before, (list, tuple, np.ndarray)):
        assert len(before) == len(after), where
        for index, (one, two) in enumerate(zip(before, after)):
            _assert_same(one, two, f"{where}[{index}]")
    elif isinstance(before, (float, np.floating)):
        assert after == pytest.approx(before, rel=1e-9, nan_ok=True), where
    else:
        assert before == after, where


def test_a_lassoed_burst_reopens_with_its_three_windows(tmp_path):
    _app()
    win = _analysed_lassoed_burst()
    before = _window_values(win)
    # The maxima cover the lassoed columns, not the whole time axis.
    channels = before["maxima"]["time_channels"]
    assert list(channels) == list(np.flatnonzero(win.lasso_mask.any(axis=0)))
    assert 0 < channels[0] and len(channels) < len(win.time)
    assert before["analyzer"]["fit_params"] and before["type_ii"]["upper_fit"] and before["type_ii"]["lower_fit"]
    project = tmp_path / "lassoed.efaproj"
    assert win._write_project_to(str(project), "link")

    reopened = MainWindow(theme=None)
    assert reopened.open_project_path(str(project))
    assert reopened._pending_analysis_restore["warning"] == ""
    _flush()
    assert reopened._max_intensity_dialog is not None
    assert reopened._analyze_dialog is not None
    assert reopened._type_ii_dialog is not None
    _assert_same(before, _window_values(reopened))
    assert W.session_names(reopened._workspace()) == ["A1f"]
    assert reopened._project_dirty is False  # an open is not an edit
    _close(win, reopened)


def test_an_analysis_of_a_longer_spectrum_is_kept_but_opens_no_window():
    _app()
    win = _analysed_lassoed_burst()
    meta, arrays = win._capture_project_payload()
    # The project now holds a spectrum that ends before the analysed burst does.
    for name in ("raw_data", "noise_reduced_data", "noise_reduced_original", "lasso_mask"):
        arrays[name] = arrays[name][:, :30]
    arrays["time"] = arrays["time"][:30]

    reopened = MainWindow(theme=None)
    reopened._apply_project_payload(meta, arrays)
    assert reopened._pending_analysis_restore["warning"].startswith("Analysis restore loaded with warning")
    _flush()
    assert reopened._max_intensity_dialog is None
    assert reopened._analyze_dialog is None
    assert reopened._type_ii_dialog is None
    saved = win._analysis_session["max_intensity"]["time_channels"]
    assert list(reopened._analysis_session["max_intensity"]["time_channels"]) == list(saved)
    _close(win, reopened)


def test_a_project_from_before_named_sessions_opens_as_a1():
    _app()
    win = _two_lane_window()
    win._analysis_session = _session(B1)
    meta, arrays = win._capture_project_payload()
    meta.pop("analysis_workspace", None)
    for name in [name for name in arrays if name.startswith(W.ARRAY_PREFIX)]:
        arrays.pop(name)

    reopened = MainWindow(theme=None)
    reopened.filename = win.filename
    reopened.raw_data = win.raw_data.copy()
    reopened._apply_project_payload(meta, arrays)
    # Nobody can be asked while a project opens: a neutral name the user can change.
    assert W.session_names(reopened._workspace()) == ["Session 1"]
    _close(win, reopened)


def test_analyzer_excel_export_has_the_session_name(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    _app()
    win = _two_lane_window()
    ws = W.empty_workspace()
    ws, _ = W.add_session(ws, _session(B1), name="A1f")
    win._set_analysis_workspace(ws, mark_dirty=False)
    win._open_or_focus_analyzer_dialog(win._analysis_session)
    _flush()
    dialog = win._analyze_dialog
    assert dialog.windowTitle().endswith("A1f")
    dialog.plot_fit()

    path = tmp_path / "analyzer.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    dialog.existing_excel_checkbox.setChecked(False)
    dialog.save_data()
    header, row = list(openpyxl.load_workbook(path).active.iter_rows(values_only=True))
    assert dict(zip(header, row))["session_name"] == "A1f"
    assert "A1f" in dialog.current_plot_title

    # A workbook from before named sessions keeps its columns; rows go to a new sheet.
    old = tmp_path / "old.xlsx"
    book = openpyxl.Workbook()
    book.active.append(["Date", "Station", "Best_fit"])
    book.save(old)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(old), "")))
    dialog.existing_excel_checkbox.setChecked(True)
    dialog.save_data()
    book = openpyxl.load_workbook(old)
    assert list(book.active.iter_rows(values_only=True)) == [("Date", "Station", "Best_fit")]
    rows = list(book["Sessions"].iter_rows(values_only=True))
    assert dict(zip(rows[0], rows[1]))["session_name"] == "A1f"

    # CSV, TXT and JSON, picked by the file type; a second save adds a row.
    import csv
    import json

    dialog.existing_excel_checkbox.setChecked(False)
    for name, chosen_filter in (("data", "CSV (*.csv)"), ("data.txt", ""), ("data.json", "")):
        target = tmp_path / name
        monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, t=target, f=chosen_filter, **k: (str(t), f)))
        dialog.save_data()
    with open(tmp_path / "data.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert dict(zip(rows[0], rows[1]))["session_name"] == "A1f"
    assert "# Analyzer" in (tmp_path / "data.txt").read_text(encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(tmp_path / "data.json"), "")))
    dialog.existing_excel_checkbox.setChecked(True)
    dialog.save_data()
    records = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))["tables"]["Analyzer"]
    assert [record["session_name"] for record in records] == ["A1f", "A1f"]
    _close(win)


def test_report_lists_every_session_and_event():
    _app()
    win = _two_lane_window()
    ws = W.empty_workspace()
    ws, b1 = W.add_session(ws, _session(B1), name="B1")
    ws, b2 = W.add_session(ws, _session(B2, 800.0), name="B2")
    win._set_analysis_workspace(ws, mark_dirty=False)
    dlg = win._open_or_focus_type_ii_dialog()
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b1))
    dlg._new_event("A1f/A1h")
    dlg.upper_run_combo.setCurrentIndex(dlg.upper_run_combo.findData(b2))
    _flush()

    sessions, events = win._report_named_analysis(win._analysis_session)
    assert [entry["name"] for entry in sessions] == ["B1", "B2"]
    # Events without picked points or results are left out.
    assert events == []
    dlg._upper_points = [(10.0, 150.0), (11.0, 140.0)]
    dlg._emit_session_changed()
    _flush()
    _sessions, events = win._report_named_analysis(win._analysis_session)
    assert [(event["name"], event["upper_session"]) for event in events] == [("A1f/A1h", "B2")]
    _close(win)
