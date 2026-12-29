"""
e-CALLISTO FITS Analyzer
Version 3.4.0
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""


import numpy as np
import pytest
import tempfile
from pathlib import Path

pytest.importorskip("PySide6")

from matplotlib.colors import LinearSegmentedColormap
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.ui.widgets.accelerated_plot_widget import AcceleratedPlotWidget


def _app():
    return QApplication.instance() or QApplication([])


def test_accelerated_widget_constructs():
    _app()
    widget = AcceleratedPlotWidget()
    assert hasattr(widget, "is_available")


def test_accelerated_widget_enables_hover_mouse_tracking():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    assert widget.hasMouseTracking() is True
    assert widget._graphics.hasMouseTracking() is True
    assert widget._graphics.viewport().hasMouseTracking() is True


def test_accelerated_widget_update_image_no_crash():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    data = np.random.rand(8, 16).astype(np.float32)
    widget.update_image(
        data,
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Background Subtracted",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )
    widget.set_text_style(
        font_family="Helvetica",
        tick_font_px=10,
        axis_label_font_px=12,
        title_font_px=14,
        title_bold=True,
        axis_italic=True,
        ticks_bold=True,
    )


def test_accelerated_widget_update_image_accepts_explicit_levels():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.update_image(
        np.array([[0.0, 10.0], [20.0, 1000.0]], dtype=np.float32),
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        levels=(0.0, 20.0),
    )

    assert tuple(float(v) for v in widget._image.getLevels()) == (0.0, 20.0)
    widget.close()


def _drawn(item):
    """The colours an image item puts on the screen, as rows of RGBA bytes."""
    item.render()
    image = item.qimage.convertToFormat(item.qimage.Format.Format_RGBA8888)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine() // 4, 4)
    return pixels[:, : image.width()].astype(int)


@pytest.mark.parametrize("hole", ["pixel", "gap"])
def test_a_hole_in_the_data_leaves_the_other_colours_as_they_are(hole):
    """The limits of the colour bar, 0.5 to 3 dB here, belong to the values and not to the colours."""
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")
    colours = LinearSegmentedColormap.from_list("test", ["blue", "red", "yellow"])
    data = np.tile(np.linspace(0.0, 4.0, 200, dtype=np.float32), (4, 1))
    options = {"extent": [0.0, 200.0, 20.0, 80.0], "cmap": colours, "levels": (0.5, 3.0)}
    widget.update_image(data, **options)
    whole = _drawn(widget._image)

    data = data.copy()
    data[1, :10] = np.nan
    gap = np.array([False, True, False, False]) if hole == "gap" else None
    widget.update_image(data, gap_row_mask=gap, **options)
    holed = _drawn(widget._image)

    assert np.abs(holed[2:] - whole[2:]).max() <= 3
    assert len(np.unique(holed[2, :, :3], axis=0)) > 60
    assert hole == "gap" or not holed[1, :10, 3].any()
    assert tuple(float(v) for v in widget._image.getLevels()) == (0.5, 3.0)
    widget.close()


def test_accelerated_widget_update_image_keeps_extent_after_set_image():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.update_image(
        np.zeros((200, 7200), dtype=np.float32),
        extent=[0.0, 1800.0, 15.0, 87.0],
        cmap=_DummyCmap(),
        levels=(0.0, 1.0),
    )

    mapped = widget._image.mapRectToParent(widget._image.boundingRect())
    assert mapped.width() == pytest.approx(1800.0)
    assert mapped.height() == pytest.approx(72.0)
    widget.close()


def test_accelerated_widget_left_drag_pans_plot():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.resize(800, 500)
    widget.show()
    QApplication.processEvents()
    widget.update_image(
        np.random.rand(16, 32).astype(np.float32),
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )
    QApplication.processEvents()

    before = widget.get_view()
    viewport = widget._graphics.viewport()
    start = viewport.rect().center()
    end = start + QPoint(100, 60)

    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(viewport, end, delay=20)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    QApplication.processEvents()

    after = widget.get_view()
    widget.close()
    assert before and after
    assert not widget._views_close(before, after)


def test_accelerated_widget_gap_rows_render_with_gray_hatch_pattern():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    data = np.array(
        [
            [1.0, 2.0, 3.0],
            [np.nan, np.nan, np.nan],
            [4.0, 5.0, 6.0],
        ],
        dtype=np.float32,
    )
    widget.update_image(
        data,
        extent=[0.0, 3.0, 30.0, 0.0],
        cmap=_DummyCmap(),
        gap_row_mask=np.array([False, True, False], dtype=bool),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )

    rendered = np.asarray(widget._image.image)
    assert rendered.ndim == 3
    assert rendered.shape[2] == 4
    assert np.all(rendered[1, :, 3] > 0)
    gap_colors = np.unique(rendered[1, :, :3].reshape(-1, 3), axis=0)
    assert gap_colors.shape[0] >= 2


def test_accelerated_widget_export_item_available():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")
    assert widget.export_plot_item() is not None


def test_pyqtgraph_image_export_not_empty():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    data = np.random.rand(16, 32).astype(np.float32)
    widget.resize(800, 500)
    widget.update_image(
        data,
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )

    import pyqtgraph.exporters as pg_exporters

    exporter = pg_exporters.ImageExporter(widget.export_plot_item())
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "plot.png"
        exporter.export(str(out))
        assert out.exists()
        assert out.stat().st_size > 0


def test_accelerated_widget_lasso_capture_api_no_crash():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")
    widget.begin_lasso_capture()
    widget.stop_interaction_capture()


def test_accelerated_widget_annotation_capture_api_no_crash():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")
    widget.begin_annotation_capture("polygon")
    widget.begin_annotation_capture("line")
    widget.begin_annotation_capture("text")
    widget.stop_interaction_capture()


def test_accelerated_widget_measurement_overlay_api_no_crash():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")
    widget.begin_measurement_capture()
    widget.show_measurement([(1.0, 20.0), (4.0, 35.0)], "dt=3.000 s")
    assert widget._measurement_scatter_item is not None
    assert widget._measurement_line_item is not None
    widget.clear_measurement()
    assert widget._measurement_scatter_item is None
    widget.stop_interaction_capture()


def test_accelerated_widget_goes_overlay_lifecycle():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.update_image(
        np.random.rand(8, 16).astype(np.float32),
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )

    payload = {
        "satellite_number": 18,
        "satellite_numbers": (17, 18),
        "series": {
            "xrsa": {
                "x_seconds": np.array([0.0, 2.0, 4.0, 6.0], dtype=float),
                "flux_wm2": np.array([6e-9, 8e-9, 1e-8, 2e-8], dtype=float),
                "channel_label": "xrsa",
            },
            "xrsb": {
                "x_seconds": np.array([0.0, 2.0, 4.0, 6.0], dtype=float),
                "flux_wm2": np.array([1e-8, 2e-8, 4e-8, 6e-8], dtype=float),
                "channel_label": "xrsb",
            },
        },
        "x_seconds": np.array([0.0, 2.0, 4.0, 6.0], dtype=float),
        "flux_wm2": np.array([1e-8, 2e-8, 4e-8, 6e-8], dtype=float),
        "channel_label": "xrsb",
    }
    widget.set_goes_overlay(payload, visible_channels=("xrsa", "xrsb"))

    assert widget._goes_overlay_payload is payload
    assert widget._goes_curve_items

    x_b, y_b = widget._goes_curve_items["xrsb"].getData()
    x_a, y_a = widget._goes_curve_items["xrsa"].getData()
    assert np.allclose(x_b, payload["series"]["xrsb"]["x_seconds"])
    assert np.allclose(y_b, np.log10(payload["series"]["xrsb"]["flux_wm2"]))
    assert np.allclose(x_a, payload["series"]["xrsa"]["x_seconds"])
    assert np.allclose(y_a, np.log10(payload["series"]["xrsa"]["flux_wm2"]))

    widget.clear_goes_overlay()
    x_data, y_data = widget._goes_curve_items["xrsb"].getData()
    assert widget._goes_overlay_payload is None
    assert len(x_data) == 0
    assert len(y_data) == 0


def test_accelerated_widget_rect_zoom_hides_and_restores_goes_overlay():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.update_image(
        np.random.rand(8, 16).astype(np.float32),
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )

    payload = {
        "satellite_number": 18,
        "satellite_numbers": (18,),
        "series": {
            "xrsb": {
                "x_seconds": np.array([0.0, 2.0, 4.0, 6.0], dtype=float),
                "flux_wm2": np.array([1e-8, 2e-8, 4e-8, 6e-8], dtype=float),
                "channel_label": "xrsb",
            },
        },
    }
    widget.set_goes_overlay(payload, visible_channels=("xrsb",))
    assert widget._goes_overlay_rect_zoom_hidden is False

    widget.start_rect_zoom_once()
    assert widget._rect_zoom_once is True
    assert widget._goes_overlay_rect_zoom_hidden is True
    assert widget._goes_axis is None or widget._goes_axis.isVisible() is False

    widget.cancel_rect_zoom()
    assert widget._rect_zoom_once is False
    assert widget._goes_overlay_rect_zoom_hidden is False
    assert widget._goes_axis is None or widget._goes_axis.isVisible() is True

    x_data, y_data = widget._goes_curve_items["xrsb"].getData()
    assert np.allclose(x_data, payload["series"]["xrsb"]["x_seconds"])
    assert np.allclose(y_data, np.log10(payload["series"]["xrsb"]["flux_wm2"]))


def test_accelerated_widget_light_curve_overlay_lifecycle():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.update_image(
        np.random.rand(8, 16).astype(np.float32),
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )

    widget.set_light_curve_overlay(
        np.array([0.0, 1.0, 2.0], dtype=float),
        np.array([50.0, 51.0, 50.5], dtype=float),
    )
    assert widget._light_curve_item is not None
    assert len(widget._light_curve_items) == 1
    xs, ys = widget._light_curve_item.getData()
    assert len(xs) == 3
    assert len(ys) == 3

    widget.clear_light_curve_overlay()
    assert widget._light_curve_item is None
    assert widget._light_curve_items == []
    widget.close()


def test_accelerated_widget_multiple_light_curve_overlay_lifecycle():
    _app()
    widget = AcceleratedPlotWidget()
    if not widget.is_available:
        pytest.skip("pyqtgraph not available in test environment")

    class _DummyCmap:
        def __call__(self, x):
            arr = np.asarray(x, dtype=float)
            rgba = np.zeros((arr.size, 4), dtype=float)
            rgba[:, 0] = arr
            rgba[:, 1] = 1.0 - arr
            rgba[:, 2] = 0.5
            rgba[:, 3] = 1.0
            return rgba

    widget.update_image(
        np.random.rand(8, 16).astype(np.float32),
        extent=[0.0, 10.0, 20.0, 80.0],
        cmap=_DummyCmap(),
        title="Preview",
        x_label="Time [s]",
        y_label="Frequency [MHz]",
    )

    widget.set_light_curve_overlays(
        [
            {
                "time": np.array([0.0, 1.0, 2.0], dtype=float),
                "y": np.array([50.0, 51.0, 50.5], dtype=float),
                "color": "#00e5ff",
                "line_width": 3.0,
                "opacity": 0.8,
                "line_style": "dashed",
                "show_label": True,
                "label": "50.000 MHz",
                "label_x": 0.0,
                "label_y": 50.2,
            },
            {
                "time": np.array([0.0, 1.0, 2.0], dtype=float),
                "y": np.array([60.0, 59.0, 60.5], dtype=float),
                "color": "#ffb000",
                "line_width": 2.0,
                "opacity": 1.0,
                "line_style": "dotted",
                "show_label": False,
            },
        ]
    )

    assert widget._light_curve_item is widget._light_curve_items[0]
    assert len(widget._light_curve_items) == 2
    assert len(widget._light_curve_label_items) == 1
    xs, ys = widget._light_curve_items[1].getData()
    assert np.allclose(xs, [0.0, 1.0, 2.0])
    assert np.allclose(ys, [60.0, 59.0, 60.5])

    widget.clear_light_curve_overlay()
    assert widget._light_curve_item is None
    assert widget._light_curve_items == []
    assert widget._light_curve_label_items == []
    widget.close()
