"""
Projects, exports and measurements are the same in every language.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtWidgets import QFileDialog

from src.backend.session.project_session import read_project_meta
from src.ui.app.main_window import MainWindow
from src.ui.common.live_language import switch_language
from src.ui.gcs.gcs_fitting_window import GCSFittingWindow
from src.ui.solar.solar_data_analysis_window import SolarDataAnalysisWindow
from src.ui.space_weather.geomagnetic_controller import GeomagneticController
from src.ui.space_weather.geomagnetic_response_window import GeomagneticResponseWindow
from tests.helpers.ui_language import TRANSLATED, analyzer_dialog, fits_file, flush, qt_app, type_ii_dialog, without_dates


def test_a_project_is_the_same_in_every_language_and_opens_in_the_others(language, tmp_path, monkeypatch):
    source = fits_file(tmp_path)
    saved = {}
    for code in ("en", *TRANSLATED):
        language(code)
        window = MainWindow(theme=None)
        window.open_fits_paths([str(source)])
        flush(20)
        window.apply_background_subtraction()
        flush()
        window.set_units_mode(True)
        path = tmp_path / "same.efaproj"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, _path=str(path), **k: (_path, ""))
        monkeypatch.setattr(window, "_ask_project_storage", lambda current: "link")
        assert window.save_project_as()
        saved[code] = without_dates(read_project_meta(str(path)))
        path = path.rename(tmp_path / f"{code}.efaproj")
        window.close()
    for code in TRANSLATED:
        assert saved[code] == saved["en"]

    for saved_in, opened_in in (("de", "en"), ("en", "de"), ("es", "de")):
        language(opened_in)
        window = MainWindow(theme=None)
        assert window.open_project_path(str(tmp_path / f"{saved_in}.efaproj"))
        flush(20)
        assert window.current_plot_type == "Background Subtracted"
        assert window.use_db is True
        assert window.noise_reduced_data is not None
        window.close()


def test_exported_results_are_the_same_in_every_language(language, tmp_path):
    analyzer, type_ii = {}, {}
    for code in ("en", *TRANSLATED):
        language(code)
        dialog = analyzer_dialog()
        analyzer[code] = without_dates({"row": dialog._summary_values, "session": dialog.session_state()})
        dialog.close()

        dialog = type_ii_dialog()
        path = tmp_path / f"{code}.csv"
        assert dialog._export_results(str(path), scope="all")
        exported = {p.name.replace(code, "x", 1): p.read_text(encoding="utf-8-sig") for p in tmp_path.glob(f"{code}*")}
        type_ii[code] = without_dates(exported)
        dialog.close()
    for code in TRANSLATED:
        assert analyzer[code] == analyzer["en"]
        assert type_ii[code] == type_ii["en"]


def _choose_file(monkeypatch, path: Path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    return path


def _solar_results(folder: Path, monkeypatch, halfway) -> dict[str, object]:
    """Measure a CME and a region the way a user does; everything that is saved from it."""
    from tests.ui.test_ui_solar_surface_tools import DiskMap, _disk

    window = SolarDataAnalysisWindow()
    frames = [DiskMap(_disk(), date=f"2026-02-10T01:{12 * index:02d}:00") for index in range(4)]
    window._apply_loaded_frames(frames, paths=[f"frame{index}.fits" for index in range(4)], metadata={})
    window.measurements_check.setChecked(True)
    window.movie_content_combo.setCurrentIndex(1)
    window.scale_combo.setCurrentIndex(1)
    measure, panel = window._measure, window.surface_panel
    window.area_tool_btn.setChecked(True)
    panel.set_threshold_mode("sunspot")
    panel.set_shape("rectangle")
    measure.surface.on_drag("start", 230.0, 80.0)
    measure.surface.on_drag("finish", 370.0, 220.0)
    window.length_tool_btn.setChecked(True)
    measure.on_canvas_click(0.0, 0.0, "left")
    measure.on_canvas_click(100.0, 50.0, "left")
    panel.finish_btn.click()
    window.height_time_btn.setChecked(True)
    for index in range(4):
        window.frame_slider.setValue(index)
        flush(2)
        measure.on_canvas_click(1000.0 + 60.0 * index + 4.0 * index**2, 0.0, "left")
    flush()
    halfway()

    saved = {"csv": folder / "tracking.csv", "graph": folder / "graph.png"}
    _choose_file(monkeypatch, saved["csv"])
    window.tracking_panel.export_csv()
    window.tracking_panel.write_graph(str(saved["graph"]))
    measure.surface.export_csv(str(folder / "surface.csv"))
    measure.surface.export_json(str(folder / "surface.json"))
    window._save_canvas_plot(str(folder / "frame.png"))
    section = window.report_section()
    results = {
        "project": window._collect_session_meta(),
        "report": [section.title, section.pairs, [(figure.title, figure.caption) for figure in section.figures]],
        "files": {path.name: path.read_bytes().hex() for path in sorted(folder.iterdir()) if path.suffix != ".json"},
        "json": json.loads((folder / "surface.json").read_text(encoding="utf-8")),
    }
    window.close()
    return results


def _gcs_results(folder: Path, monkeypatch, halfway) -> dict[str, object]:
    """Fit both models on three viewpoints; everything that is saved from it."""
    from tests.ui.test_ui_gcs_window import _sequence

    window = GCSFittingWindow(target_time=datetime(2012, 7, 12, 17))
    for panel, longitude in zip(window.panels, (-60.0, 0.0, 60.0)):
        panel.set_frames(_sequence(longitude, n=4))
    flush()
    for model, heights in (("gcs", (5.0, 6.5, 8.5, 11.0)), ("shock", (7.0, 9.0, 11.5, 14.0))):
        window.set_editing_model(model)
        for index, height in enumerate(heights):
            window._show_time_index(index)
            change, parameters = (
                (window._on_parameters, window.parameters())
                if model == "gcs"
                else (window._on_shock_parameters, window.shock_parameters())
            )
            change(parameters.replace_values(height_rsun=height))
            window._on_commit()
        halfway()
        _choose_file(monkeypatch, folder / f"{model}.csv")
        window.tracking_panel.export_csv()
        window.tracking_panel.write_graph(str(folder / f"{model}.png"))
    window._write_analysis(folder / "analysis.json")
    section = window.report_section()
    report = window._report_input()
    results = {
        "project": window.project_state(),
        "report": [section.title, section.pairs, [(figure.title, figure.caption) for figure in section.figures]],
        "views": [window._export_title(), window._export_footer(), [view.caption for view in window._export_views()]],
        "pdf": {key: str(value) for key, value in vars(report).items() if key not in ("fit_figures", "current_figure")},
        "files": {path.name: path.read_bytes().hex() for path in sorted(folder.iterdir()) if path.suffix != ".json"},
        "json": json.loads((folder / "analysis.json").read_text(encoding="utf-8")),
    }
    window.close()
    return results


def _event_results(folder: Path, monkeypatch, halfway) -> dict[str, object]:
    """One event through the report, the shock and CME graph, the event figure and the geomagnetic export."""
    import dataclasses

    from src.ui.app import shock_cme_window as shock_module
    from tests.ui.test_ui_geomagnetic import StubLoader, _context
    from tests.ui.test_ui_shock_cme_window import _lane, _record_gcs, _workspace

    def readable(value):
        if dataclasses.is_dataclass(value):
            return {field.name: readable(getattr(value, field.name)) for field in dataclasses.fields(value)}
        if isinstance(value, dict):
            return {str(key): readable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [readable(item) for item in value]
        return hashlib.md5(value).hexdigest() if isinstance(value, bytes) else str(value)

    main = MainWindow(theme=None)
    main.open_fits_paths([str(fits_file(folder))])
    flush(20)
    main.apply_background_subtraction()
    flush()
    main._set_analysis_workspace(_workspace(_lane(), "A1"), mark_dirty=False)
    gcs = _record_gcs(main)
    halfway()
    names = iter([folder / "shock.png", folder / "shock.csv"])
    monkeypatch.setattr(shock_module, "pick_export_path", lambda *a: (str(next(names)), ""))
    shock = main.open_shock_cme_window()
    shock.save_graph_button.click()
    shock.save_data_button.click()
    composer = main.open_event_figure_composer()
    flush()
    halfway()
    composer.build_figure().savefig(folder / "event.png", dpi=60)

    controller = GeomagneticController(loader=StubLoader(), cache_dir=folder)
    controller.context = _context(datetime(2024, 5, 10, 17))
    geomagnetic = GeomagneticResponseWindow(controller)
    for name, export in (("geo.png", geomagnetic.export_figure), ("geo.csv", geomagnetic.export_csv)):
        _choose_file(monkeypatch, folder / name)
        export()
    results = {
        "report": readable(main._build_project_report_input()),
        "figure": readable(composer.current_spec()),
        "files": {p.name: p.read_bytes().hex() for p in sorted(folder.iterdir()) if p.suffix in (".png", ".csv")},
    }
    main._project_dirty = False
    for window in (geomagnetic, composer, shock, gcs, main):
        window.close()
    return results


@pytest.mark.parametrize("make", [_solar_results, _gcs_results, _event_results])
def test_solar_gcs_and_event_results_are_the_same_in_every_language(language, tmp_path, monkeypatch, make):
    """... and also when the language is changed in the middle of the work."""

    def change():
        for code in ("de", "es"):
            switch_language(qt_app(), code)
            flush()

    results = {}
    for code in ("en", *TRANSLATED, "changed"):
        language("en" if code == "changed" else code)
        folder = tmp_path / "results"  # the same path each time: some of the files name it
        folder.mkdir()
        results[code] = make(folder, monkeypatch, change if code == "changed" else lambda: None)
        folder.rename(tmp_path / code)
    for code in (*TRANSLATED, "changed"):
        for part, english in results["en"].items():
            assert without_dates(results[code][part]) == without_dates(english), (code, part)


def test_the_date_format_of_saved_times_does_not_follow_the_language(language):
    stamp = datetime(2024, 5, 10, 6, 30)
    for code in TRANSLATED:
        language(code)
        assert f"{stamp:%Y-%m-%d %H:%M}" == "2024-05-10 06:30"
