"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")
pytest.importorskip("astropy")

import numpy as np
from matplotlib.figure import Figure
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import src.ui.app.main_window as main_window_module
from src.backend.session.project_report import ProjectReportFigure
from src.ui.app.main_window import MainWindow


def _app():
    return QApplication.instance() or QApplication([])


def _find_menu_action(menu_bar, text: str):
    for menu_action in menu_bar.actions():
        menu = menu_action.menu()
        if menu is None:
            continue
        for action in menu.actions():
            if action.text() == text:
                return action
    return None


def _solid_png(color: str = "#1f60c4") -> bytes:
    image = QImage(16, 16, QImage.Format_RGB32)
    image.fill(QColor(color))
    return MainWindow._qimage_to_png_bytes(image)


def test_file_menu_exposes_project_report_action_and_enablement():
    _app()
    win = MainWindow(theme=None)

    action = _find_menu_action(win.menuBar(), "Generate Project Report...")
    assert action is win.generate_project_report_action
    assert action.isEnabled() is False

    win.raw_data = np.ones((2, 3), dtype=float)
    win.freqs = np.array([90.0, 80.0])
    win.time = np.array([0.0, 1.0, 2.0])
    win.filename = "demo.fit"
    win._sync_project_actions()

    assert win.generate_project_report_action.isEnabled() is True
    win.close()


def test_generate_project_report_without_data_shows_message(monkeypatch):
    _app()
    win = MainWindow(theme=None)
    messages = []
    monkeypatch.setattr(main_window_module.QMessageBox, "information", lambda *args, **kwargs: messages.append(args))

    win.generate_project_report()

    assert messages
    assert messages[0][1] == "Generate Project Report"
    assert "Load a FITS file, solar images or a GCS event first" in messages[0][2]
    win.close()


def test_a_solar_only_project_gets_a_report_with_its_solar_section(tmp_path, monkeypatch):
    _app()
    from src.backend.session.project_report import generate_project_report_pdf
    from tests.ui.test_ui_project_parts import _frame_files, _solar_with_picks, _sync_loader

    monkeypatch.setenv("ECALLISTO_PROJECTS_CACHE", str(tmp_path / "projects_cache"))
    _sync_loader(monkeypatch)
    win = MainWindow(theme=None)
    solar = _solar_with_picks(win, _frame_files(tmp_path, 3))
    win._sync_project_actions()
    assert win.raw_data is None
    assert win.generate_project_report_action.isEnabled() is True

    report = win._build_project_report_input()
    assert report.has_radio is False
    (section,) = report.sections
    assert section.title == "Solar Image Analysis"
    pairs = dict(section.pairs)
    assert pairs["Frames"].startswith("3 (2012-07-12 16:00:00 to 2012-07-12 16:20:00 UTC")
    assert pairs["Height–time picks"] == 2
    assert section.figures[0].png_bytes  # the frame as it is on screen
    # Only the space-weather figures that were drawn; none here.
    assert list(report.figures) == []

    result = generate_project_report_pdf(str(tmp_path / "solar.pdf"), report)
    assert result.figures_written >= 1
    solar.close()
    win.close()


def test_pick_project_report_path_appends_pdf_extension(monkeypatch, tmp_path):
    _app()
    win = MainWindow(theme=None)
    target = tmp_path / "report_without_ext"
    monkeypatch.setattr(
        main_window_module.QFileDialog,
        "getSaveFileName",
        lambda *_args, **_kwargs: (str(target), "PDF (*.pdf)"),
    )

    assert win._pick_project_report_path() == f"{target}.pdf"
    win.close()


def test_project_report_default_filename_uses_original_sources(tmp_path):
    _app()
    win = MainWindow(theme=None)
    win.filename = "Graph Title That Should Not Be Used"
    win._project_path = str(tmp_path / "saved_project.efaproj")
    win._combined_sources = [
        str(tmp_path / "CALLISTO_A_20260101.fit"),
        str(tmp_path / "CALLISTO_B_20260101.fit"),
    ]

    default_path = win._project_report_default_path()

    assert default_path.startswith(str(tmp_path))
    assert default_path.endswith("CALLISTO_A_20260101_CALLISTO_B_20260101_project_report.pdf")
    win.close()


def test_project_report_figures_use_explicit_dynamic_spectrum_titles(monkeypatch):
    _app()
    win = MainWindow(theme=None)
    base = np.linspace(1.0, 40.0, 24, dtype=float).reshape(4, 6)
    win.raw_data = base
    win.noise_reduced_original = base + 10.0
    win.noise_reduced_data = base + 25.0
    win.current_plot_type = "Isolated Burst"
    win.freqs = np.array([90.0, 84.0, 78.0, 72.0], dtype=float)
    win.time = np.arange(6, dtype=float)
    win.filename = "demo.fit"
    win._light_curve_records = [{"frequency_mhz": 84.0, "requested_mhz": 84.0}]

    render_calls = []

    def fake_dynamic_renderer(data, *, plot_type=None, overlays=None, view=None):
        render_calls.append((plot_type, data, overlays, view))
        return _solid_png()

    monkeypatch.setattr(win, "_render_original_dynamic_spectrum_export_png", fake_dynamic_renderer)
    monkeypatch.setattr(
        win,
        "_capture_max_intensity_fit_report_figure",
        lambda _session: ProjectReportFigure(title="Maximum Intensity Fit", availability_note="Not available"),
    )
    monkeypatch.setattr(
        win,
        "_capture_type_ii_report_figure",
        lambda _session: ProjectReportFigure(title="Type II Band Splitting", availability_note="Not available"),
    )

    figures = win._build_project_report_figures({})
    titles = [figure.title for figure in figures]

    assert titles[:3] == [
        "Raw Dynamic Spectrum",
        "Background Subtracted Dynamic Spectrum",
        "Light Curves With Dynamic Spectrum",
    ]
    assert "Burst Isolated Dynamic Spectrum" not in titles
    assert "Current Main View" not in titles
    assert "GOES X-Ray Overlay" not in titles
    assert [call[0] for call in render_calls] == ["Raw", "Background Subtracted", "Isolated Burst"]
    assert np.array_equal(render_calls[1][1], win.noise_reduced_original)
    assert np.array_equal(render_calls[2][1], win.noise_reduced_data)
    assert render_calls[-1][2]
    win.close()


def test_project_report_omits_burst_isolated_dynamic_spectrum(monkeypatch):
    _app()
    win = MainWindow(theme=None)
    base = np.arange(24, dtype=float).reshape(4, 6)
    mask = np.zeros_like(base, dtype=bool)
    mask[1:3, 2:5] = True
    win.raw_data = base + 100.0
    win.noise_reduced_original = base + 10.0
    win.noise_reduced_data = base + 25.0
    win.lasso_mask = mask
    win.current_plot_type = "Isolated Burst"
    win.freqs = np.array([90.0, 84.0, 78.0, 72.0], dtype=float)
    win.time = np.arange(6, dtype=float)
    win.filename = "demo.fit"

    render_calls = []

    def fake_dynamic_renderer(data, *, plot_type=None, overlays=None, view=None):
        render_calls.append((plot_type, np.asarray(data)))
        return _solid_png()

    monkeypatch.setattr(win, "_render_original_dynamic_spectrum_export_png", fake_dynamic_renderer)
    monkeypatch.setattr(
        win,
        "_capture_max_intensity_fit_report_figure",
        lambda _session: ProjectReportFigure(title="Maximum Intensity Fit", availability_note="Not available"),
    )
    monkeypatch.setattr(
        win,
        "_capture_type_ii_report_figure",
        lambda _session: ProjectReportFigure(title="Type II Band Splitting", availability_note="Not available"),
    )

    figures = win._build_project_report_figures({})
    titles = [figure.title for figure in figures]
    rendered_plot_types = [plot_type for plot_type, _data in render_calls]

    assert "Burst Isolated Dynamic Spectrum" not in titles
    assert "Isolated Burst" not in rendered_plot_types
    assert rendered_plot_types == ["Raw", "Background Subtracted"]
    win.close()


def test_original_dynamic_spectrum_export_ignores_stale_default_view():
    _app()
    win = MainWindow(theme=None)
    extent = (0.0, 1800.0, 15.0, 87.0)

    stale = win._dynamic_spectrum_view_for_extent({"xlim": (0.0, 1.0), "ylim": (0.0, 1.0)}, extent)
    valid = win._dynamic_spectrum_view_for_extent({"xlim": (100.0, 200.0), "ylim": (20.0, 60.0)}, extent)

    assert stale is None
    assert valid == {"xlim": (100.0, 200.0), "ylim": (20.0, 60.0)}
    win.close()


def test_original_dynamic_spectrum_export_renderer_produces_nonblack_png():
    _app()
    win = MainWindow(theme=None)
    win.freqs = np.array([90.0, 84.0, 78.0, 72.0], dtype=float)
    win.time = np.arange(6, dtype=float)
    win._gap_row_mask = np.array([False, True, False, False])
    data = np.array(
        [
            [1.0, 3.0, 6.0, 8.0, 10.0, 12.0],
            [np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
            [2.0, 4.0, 8.0, 16.0, 20.0, 28.0],
            [30.0, 26.0, 22.0, 18.0, 12.0, 8.0],
        ],
        dtype=float,
    )

    png = win._render_original_dynamic_spectrum_export_png(data, plot_type="Raw")
    black_png = _solid_png("#000000")

    assert png.startswith(b"\x89PNG")
    assert win._png_is_blank_or_black(png) is False
    assert win._png_is_blank_or_black(black_png) is True
    win.close()


def test_original_dynamic_spectrum_export_renderer_preserves_mid_spectrum_content():
    _app()
    win = MainWindow(theme=None)
    win.freqs = np.linspace(90.0, 20.0, 64)
    win.time = np.linspace(0.0, 1800.0, 240)
    data = np.zeros((64, 240), dtype=float)
    data[18:46, 110:175] = np.linspace(5.0, 60.0, 65)[None, :]

    png = win._render_original_dynamic_spectrum_export_png(data, plot_type="Raw")

    image = QImage()
    assert image.loadFromData(png, "PNG")
    rgba = win._qimage_to_rgba_array(image.convertToFormat(QImage.Format_RGBA8888))
    h, w = rgba.shape[:2]
    center = rgba[int(h * 0.25):int(h * 0.75), int(w * 0.25):int(w * 0.75), :3]
    assert float(np.std(center)) > 10.0
    assert int(np.max(center)) - int(np.min(center)) > 50
    win.close()


def test_report_dynamic_spectrum_is_an_origin_graph_in_light_mode(monkeypatch):
    _app()
    win = MainWindow(theme=None)
    win.filename = "demo.fit"
    win.freqs = np.linspace(82.0, 45.0, 24)
    win.time = np.linspace(0.0, 900.0, 36)
    data = np.zeros((24, 36), dtype=float)
    data[8:16, 12:24] = 10.0
    monkeypatch.setattr(win, "_is_dark_ui", lambda: True)

    built = {}
    real_builder = main_window_module.dynamic_spectrum_figure

    def spy(graph):
        built["graph"] = graph
        built["figure"] = real_builder(graph)
        return built["figure"]

    monkeypatch.setattr(main_window_module, "dynamic_spectrum_figure", spy)

    png = win._render_original_dynamic_spectrum_export_png(data, plot_type="Raw")

    graph = built["graph"]
    assert png.startswith(b"\x89PNG")
    assert graph.title == "demo.fit-Raw"
    assert graph.x_label == "Time [s]"
    assert graph.y_label == "Frequency [MHz]"
    assert graph.image.colorbar_label == "Intensity [Digits]"
    assert graph.image.levels == (0.0, 10.0)
    assert np.array_equal(graph.image.data, data)

    ax = built["figure"].axes[0]
    assert all(spine.get_visible() for spine in ax.spines.values())
    assert ax.xaxis.get_tick_params()["direction"] == "in"
    image = QImage()
    assert image.loadFromData(png, "PNG")
    assert image.pixelColor(0, 0) == QColor("#ffffff"), "the report page is light even in dark mode"
    win.close()


def test_report_dynamic_spectrum_levels_clip_display_outliers():
    _app()
    win = MainWindow(theme=None)
    data = np.full((20, 50), 100.0, dtype=float)
    data[6:14, 16:34] = 140.0
    data[0, 0] = 1000.0

    levels = win._report_levels_for_spectrum_data(data, data)

    assert levels is not None
    assert levels[0] <= 100.0
    assert 120.0 <= levels[1] < 1000.0
    win.close()


def test_report_isolated_burst_levels_use_stored_isolated_data_limits():
    _app()
    win = MainWindow(theme=None)
    win.noise_vmin = 0.0
    win.noise_vmax = 64.0
    data = np.zeros((20, 50), dtype=float)
    data[6:14, 16:34] = 50.0

    levels = win._report_levels_for_spectrum_data(data, data, plot_type="Isolated Burst")

    assert levels == (0.0, 50.0)
    win.close()


def test_type_ii_report_uses_the_dialogs_origin_figure(monkeypatch):
    _app()
    win = MainWindow(theme=None)

    class FakeTypeIIDialog:
        def __init__(self):
            self.called = False

        def origin_figure(self, scope=None, *, event_id=None, mode=None):
            self.called = (scope, event_id, mode) == ("active", None, None)
            return main_window_module.fit_graph_figure([1.0, 2.0, 3.0], [95.0, 90.0, 86.0], title="Type II")

    fake_dialog = FakeTypeIIDialog()
    win._type_ii_dialog = fake_dialog
    monkeypatch.setattr(win, "_dialog_alive", lambda dialog: dialog is fake_dialog)

    figure = win._capture_type_ii_report_figure(
        {
            "type_ii": {
                "upper": {"time_seconds": [1.0, 2.0], "freqs": [95.0, 90.0]},
                "lower": {"time_seconds": [1.0, 2.0], "freqs": [75.0, 70.0]},
            }
        }
    )

    assert fake_dialog.called is True
    assert figure.title == "Type II Band Splitting"
    assert figure.png_bytes.startswith(b"\x89PNG")
    win.close()


def test_max_intensity_report_figure_is_an_origin_fit_graph(monkeypatch):
    _app()
    win = MainWindow(theme=None)
    built = {}
    real_builder = main_window_module.fit_graph_figure

    def spy(*args, **kwargs):
        built["figure"] = real_builder(*args, **kwargs)
        return built["figure"]

    monkeypatch.setattr(main_window_module, "fit_graph_figure", spy)
    times = np.linspace(1.0, 60.0, 30)
    session = {
        "max_intensity": {"time_seconds": times, "freqs": 120.0 * times ** -0.4},
        "analyzer": {"fit_params": {"a": 120.0, "b": 0.4, "r2": 0.99, "rmse": 0.5}},
    }

    figure = win._capture_max_intensity_fit_report_figure(session)

    assert figure.png_bytes.startswith(b"\x89PNG")
    assert "R2: 0.99" in figure.caption
    data_line, fit_line = built["figure"].axes[0].get_lines()
    assert data_line.get_marker() == "s"
    assert fit_line.get_color().lower() == "#ff0000"
    win.close()


def test_solar_window_report_plot_is_restyled_on_a_copy():
    _app()
    win = MainWindow(theme=None)
    fig = Figure(figsize=(4, 3))
    fig.patch.set_facecolor("#202020")
    ax = fig.add_subplot(1, 1, 1)
    ax.set_facecolor("#111111")
    ax.plot([0, 1, 2], [3, 1, 2], color="#1f77b4")
    ax.set_title("Kyoto Dst Index", color="#f0f0f0")

    class FakeCanvas:
        def __init__(self, figure):
            self.fig = figure

    png = win._matplotlib_canvas_to_png_bytes(FakeCanvas(fig))

    image = QImage()
    assert image.loadFromData(png, "PNG")
    assert image.pixelColor(0, 0) == QColor("#ffffff")
    assert fig.get_facecolor()[:3] == pytest.approx((0x20 / 255.0,) * 3), "the window keeps its own look"
    win.close()


def test_goes_payload_report_uses_matplotlib_renderer():
    _app()
    win = MainWindow(theme=None)
    win._set_goes_overlay_checked(("xrsa", "xrsb"))
    win._goes_overlay_payload = {
        "series": {
            "xrsa": {
                "x_seconds": [0.0, 10.0, 20.0],
                "flux_wm2": [1e-7, 2e-7, 1.5e-7],
                "display_label": "GOES 1-8 A",
            },
            "xrsb": {
                "x_seconds": [0.0, 10.0, 20.0],
                "flux_wm2": [1e-6, 2e-6, 1.5e-6],
                "display_label": "GOES 0.5-4 A",
            },
        }
    }

    figure = win._capture_goes_payload_report_figure()

    assert figure.png_bytes.startswith(b"\x89PNG")
    assert "Matplotlib" in figure.caption
    win.close()


def test_a_gcs_only_project_gets_a_report_with_its_gcs_section(tmp_path, monkeypatch):
    _app()
    from datetime import datetime

    from tests.ui.test_ui_project_parts import _fake_fetch

    monkeypatch.setenv("ECALLISTO_PROJECTS_CACHE", str(tmp_path / "projects_cache"))
    _fake_fetch(monkeypatch, {"A": 0.0, "B": 62.0, "C": -70.0})
    win = MainWindow(theme=None)
    gcs = win.open_gcs_fitting_window(datetime(2012, 7, 12, 16, 12))
    for panel in gcs.panels:
        panel.start_fetch()
    for _ in range(10):
        QApplication.processEvents()
    win._sync_project_actions()
    assert win.raw_data is None and win.generate_project_report_action.isEnabled() is True

    report = win._build_project_report_input()
    (section,) = report.sections
    assert section.title == "GCS CME Fitting"
    pairs = dict(section.pairs)
    assert pairs["Recorded GCS fits"] == 0
    assert all(f"Viewpoint {label}" in pairs for label in ("A", "B", "C"))
    assert section.figures and section.figures[0].png_bytes
    headers, rows = section.table
    assert headers[0] == "UTC" and rows == []
    gcs.close()
    win.close()
