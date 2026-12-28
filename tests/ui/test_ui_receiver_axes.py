"""
UI tests for what a receiver's file says about itself: its frequencies, its
times and its decimals must reach the plot and the exported file unchanged.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

pytest.importorskip("PySide6")
fits = pytest.importorskip("astropy.io.fits")

from matplotlib import colormaps
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from src.backend.radio import radio_figures
from src.backend.radio.learmonth_axis import learmonth_frequencies
from src.ui.app.main_window import MainWindow


@pytest.fixture(autouse=True)
def messages(monkeypatch):
    shown = []
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: shown.append(a[1:3]) or QMessageBox.Yes))
    return shown


def _flush():
    for _ in range(8):
        QApplication.processEvents()


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    win = MainWindow(theme=None)
    yield win
    _flush()
    win._project_dirty = False
    win.close()
    win.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def write_file(folder, clock="061500", *, freqs=None, data=None, columns=40, step=0.25, station="DEMO", instrument="CALLISTO"):
    freqs = np.linspace(80.0, 20.0, 61) if freqs is None else np.asarray(freqs, float)
    data = (np.arange(freqs.size * columns).reshape(freqs.size, columns) % 200).astype(np.uint8) if data is None else data
    header = fits.Header()
    header["DATE-OBS"], header["TIME-OBS"] = "2024/01/02", f"{clock[:2]}:{clock[2:4]}:{clock[4:]}.000"
    header["INSTRUME"] = instrument
    table = fits.BinTableHDU.from_columns([
        fits.Column("TIME", f"{columns}D", array=[np.arange(columns) * step]),
        fits.Column("FREQUENCY", f"{freqs.size}D", array=[freqs]),
    ])
    path = folder / f"{station}_20240102_{clock}_01.fit"
    fits.HDUList([fits.PrimaryHDU(data, header), table]).writeto(path)
    return str(path)


def _open(window, *paths):
    assert window.open_fits_paths(list(paths))
    _flush()


# -----------------------------
# Export
# -----------------------------
@pytest.fixture
def export(window, tmp_path, monkeypatch):
    """Export what is on show with the list entry that starts with ``choice``."""
    offered = []

    def run(choice="Auto"):
        path = tmp_path / "out" / "export.fit"
        path.parent.mkdir(exist_ok=True)

        def pick(_parent, _title, _label, items, *_rest):
            offered.append(list(items))
            return next(item for item in items if item.startswith(choice)), True

        monkeypatch.setattr(QInputDialog, "getItem", staticmethod(pick))
        monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))
        window.export_to_fits()
        with fits.open(path) as hdul:
            return hdul[0].header["BITPIX"], np.array(hdul[0].data), offered[-1]

    return run


def test_auto_export_keeps_whole_numbers_small_and_decimals_exact(window, tmp_path, export):
    _open(window, write_file(tmp_path))
    bitpix, data, items = export()
    assert bitpix == 8 and np.array_equal(data, window.raw_data)
    assert [item.split()[0] for item in items] == ["Auto", "-32", "8", "16", "32"]

    window.apply_background_subtraction(method="mean")
    _flush()
    shown = np.asarray(window.current_display_data)
    assert np.any(shown != np.rint(shown))
    bitpix, data, _items = export()
    assert bitpix == -32
    np.testing.assert_allclose(data, shown, rtol=1e-6)

    bitpix, data, _items = export("16")
    assert bitpix == 16 and np.array_equal(data, np.rint(shown))


def test_auto_export_keeps_empty_samples_empty(window, tmp_path, export):
    data = np.full((61, 40), 7.0, np.float32)
    data[:, 10:20] = np.nan
    _open(window, write_file(tmp_path, data=data))
    bitpix, saved, _items = export()
    assert bitpix == -32 and np.array_equal(np.isnan(saved), np.isnan(data))


# -----------------------------
# Learmonth
# -----------------------------
def test_an_old_learmonth_file_opens_corrected_and_says_so(window, tmp_path):
    old = (25.0 + np.arange(802) * 155.0 / 802.0)[::-1]
    assert window.open_fits_paths([write_file(tmp_path, freqs=old, station="LEARMONTH", instrument="LEARMONTH")])
    np.testing.assert_allclose(window.freqs[::-1], learmonth_frequencies())
    assert window.statusBar().currentMessage().startswith("Learmonth frequencies corrected")

    assert window.open_fits_paths([write_file(tmp_path, "063000")])
    assert not window.statusBar().currentMessage().startswith("Learmonth")


# -----------------------------
# Missing time between files
# -----------------------------
def test_a_joined_file_with_missing_time_survives_every_step(window, tmp_path, export, messages):
    # 15 minutes at one sample every 5 s; the first file stops after 100 of 180 samples.
    paths = [write_file(tmp_path, "061500", columns=100, step=5.0), write_file(tmp_path, "063000", columns=180, step=5.0)]
    _open(window, *paths)
    empty = np.zeros(360, bool)
    empty[100:180] = True

    def check(data):
        np.testing.assert_array_equal(np.all(np.isnan(data), axis=0), empty)
        assert np.all(np.isfinite(np.asarray(data)[:, ~empty]))

    check(window.raw_data)
    assert window.time[180] == 900.0
    for method in ("mean", "median", "robust", "plotutil_median_db"):
        assert window.apply_background_subtraction(method=method)
        _flush()
        check(window.current_display_data)
    window._rfi_config = {"enabled": True, "kernel_time": 3, "kernel_freq": 3}
    window.apply_rfi_now()
    _flush()
    check(window.noise_reduced_data)

    seed = window._build_analysis_seed_from_current_data()
    channels = np.asarray(seed["max_intensity"]["time_channels"], int)
    assert np.array_equal(channels, np.flatnonzero(~empty))

    bitpix, saved, _items = export()
    assert bitpix == -32
    check(saved)
    assert not messages[:-1]


# -----------------------------
# Uneven frequency tables
# -----------------------------
UNEVEN = np.concatenate([np.arange(400.0, 200.0, -10.0), np.arange(200.0, 50.0, -1.0), np.full(8, 50.0)])
BURST = (UNEVEN <= 150.0) & (UNEVEN >= 100.0)


def _bright_band(image, y_bottom, y_top):
    """The lowest and highest frequency of the bright rows of a drawn image."""
    column = np.ma.filled(np.ma.asarray(image, dtype=float), 0.0)[:, 5]
    step = (y_bottom - y_top) / column.size
    bright = np.flatnonzero(column > 50.0)
    return y_top + (bright[-1] + 1) * step, y_top + bright[0] * step


@pytest.fixture
def uneven(window, tmp_path):
    data = np.zeros((UNEVEN.size, 40), np.uint8)
    data[BURST] = 100
    data[-7:, ::2] = 200
    _open(window, write_file(tmp_path, freqs=UNEVEN, data=data))
    return window


def test_a_burst_is_drawn_at_the_frequencies_of_the_file(uneven, tmp_path, monkeypatch):
    drawn = uneven.canvas.ax.images[0]
    _x0, _x1, bottom, top = drawn.get_extent()
    assert _bright_band(drawn.get_array(), bottom, top) == pytest.approx((99.5, 150.5), abs=0.5)
    # The rows that repeat 50 MHz keep their place in the data, and the colours keep their range.
    assert uneven.current_display_data.shape == (UNEVEN.size, 40)
    assert drawn.get_clim() == (0.0, 200.0)

    graph = uneven._origin_spectrum_graph(uneven.raw_data)
    assert isinstance(graph, radio_figures.SpectrumGraph)
    assert _bright_band(graph.image.data, *graph.image.extent[2:]) == pytest.approx((99.5, 150.5), abs=0.5)


def test_the_fast_plot_draws_the_same_frequencies(uneven):
    from src.ui.widgets.accelerated_plot_widget import _GAP_FILL_RGBA, _GAP_STRIPE_RGBA, AcceleratedPlotWidget

    canvas = AcceleratedPlotWidget()
    if not canvas.is_available:
        pytest.skip("pyqtgraph is not available")
    options = dict(extent=[0.0, 10.0, 405.0, 50.0], cmap=colormaps["inferno"], freqs=UNEVEN)
    canvas.update_image(uneven.raw_data, **options)
    assert _bright_band(canvas._image.image, 50.0, 405.0) == pytest.approx((99.5, 150.5), abs=0.5)
    assert tuple(canvas._image.levels) == (0.0, 200.0)

    # A gap follows its rows.
    mask = UNEVEN > 300.0
    canvas.update_image(uneven.raw_data, gap_row_mask=mask, **options)
    pixels = canvas._image.image[:, 5]
    marked = np.any([np.all(pixels == colour, axis=1) for colour in (_GAP_FILL_RGBA, _GAP_STRIPE_RGBA)], axis=0)
    assert np.all(marked[: np.count_nonzero(marked)])
    assert 405.0 - np.count_nonzero(marked) * 355.0 / marked.size == pytest.approx(305.0, abs=1.0)
    canvas.deleteLater()


def test_the_lasso_cuts_out_the_channels_it_surrounds(uneven):
    uneven.apply_background_subtraction(method="mean")
    _flush()
    uneven.on_lasso_select([(2.0, 99.5), (6.0, 99.5), (6.0, 150.5), (2.0, 150.5)])
    _flush()
    np.testing.assert_array_equal(np.any(uneven.lasso_mask, axis=1), BURST)
