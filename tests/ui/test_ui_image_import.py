"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

From a picture of a spectrum to an open data set, and what is off for such data.
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

import pyqtgraph as pg
from astropy.io import fits
from matplotlib.colorbar import Colorbar
from PIL import Image
from PySide6.QtCore import QEvent, QMimeData, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from src.backend.radio import image_spectrum as im
from src.backend.radio.image_picks import ImagePicks
from src.backend.session.presets import build_preset
from src.ui.app.gui_workers import BatchProcessWorker
from src.ui.app.main_window import MainWindow
from src.ui.radio import image_layouts
from src.ui.radio.dialogs.image_import_dialog import DRAW_AREA, DRAW_EXCLUDED, ImageImportDialog, _short
from src.ui.radio.dialogs.type_ii_band_splitting_dialog import TypeIIBandSplittingDialog
from src.ui.radio.image_notes import image_point_notes
from src.ui.widgets.collapsible_sections import is_group_expanded, set_group_expanded
from tests.backend.test_backend_image_picks import FREQS, TIMES, lane, source
from tests.backend.test_backend_image_spectrum import START, burst, draw, grid, two_bands, visible
from tests.helpers.learmonth import write_test_callisto_fit

NAME = "DEMO_20200102_061500_01.png"


def _app():
    return QApplication.instance() or QApplication([])


def _flush(times: int = 8):
    for _ in range(times):
        _app().processEvents()


@pytest.fixture(autouse=True)
def messages(monkeypatch):
    """No message box may wait for an answer; what they say is kept."""
    said = []

    def record(answer=None):
        return staticmethod(lambda _parent, title, text="", *_a, **_k: said.append((title, text)) or answer)

    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, record())
    monkeypatch.setattr(QMessageBox, "question", record(QMessageBox.StandardButton.Yes))
    return said


def _picture(path, *, peak=None):
    """A plot with a colour bar, saved as a file, and the labels at its axes."""
    edges, freqs, times = grid()
    data = burst(freqs, times)
    if peak is not None:
        data[data > peak] = 40.0
    image, _pixel, axes = draw(data, times, edges)
    Image.fromarray(image.rgb).save(path)
    return str(path), axes


def _type(points, first, last):
    """Put values at the first and the last point of a list."""
    points._edits[0].setText(str(first))
    points._edits[-1].setText(str(last))


def _fill_in(dialog, axes, *, bar=True):
    times = visible(axes.get_xticks(), axes.get_xlim())
    freqs = visible(axes.get_yticks(), axes.get_ylim())[::-1]
    _type(dialog.time_points, im.format_clock(START + times[0]), im.format_clock(START + times[-1]))
    _type(dialog.frequency_points, freqs[0], freqs[-1])
    if bar:
        _type(dialog.bar_points, 10, 0)
        dialog.unit_edit.setText("sfu")


@pytest.fixture
def window():
    _app()
    win = MainWindow(theme=None)
    yield win
    win._project_dirty = False
    win.close()
    win.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _flush()


@pytest.fixture
def imported(window, tmp_path):
    """The main window after a picture was dropped on it and converted."""
    path, axes = _picture(tmp_path / NAME)
    assert window.open_dropped_paths([path])
    _fill_in(window._image_import_dialog, axes)
    assert window._image_import_dialog.convert_and_open()
    _flush()
    return window


# --- from the picture to the data ---------------------------------------------


def test_a_dropped_picture_becomes_an_open_file(imported, tmp_path):
    assert imported.filename == "DEMO_20200102_061500_img01.fit"
    assert (tmp_path / imported.filename).is_file()
    assert imported.freqs[0] == pytest.approx(80.0, abs=0.5) and imported.freqs[-1] == pytest.approx(20.0, abs=0.5)
    assert imported.ut_start_sec == pytest.approx(START, abs=1.0)
    assert imported._extract_observation_date().isoformat() == "2020-01-02"
    assert np.nanmax(imported.raw_data) == pytest.approx(9.0, abs=0.2)
    assert imported.canvas.ax.get_title() == "DEMO_20200102_061500_img01.fit-Raw"
    # The import window has done its work.
    assert imported._image_import_dialog is None


def test_nothing_can_be_converted_until_the_axes_have_values(tmp_path):
    _app()
    path, axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog(path)
    try:
        assert dialog.convert_now() is None
        # The button stays active; pressed too early it says what is missing and goes there.
        assert dialog.convert_button.isEnabled()
        assert "times" in dialog.need_label.text() and "frequencies" in dialog.need_label.text()
        set_group_expanded(dialog.time_points, False)
        dialog.convert_button.click()
        assert is_group_expanded(dialog.time_points)
        assert dialog.focusWidget() is dialog.time_points._edits[0]
        assert not list(tmp_path.glob("*.fit"))
        _fill_in(dialog, axes)
        dialog.frequency_points._edits[1].setText("")
        dialog.convert_button.click()
        assert dialog.focusWidget() is dialog.frequency_points._edits[1]
        _fill_in(dialog, axes)
        dialog.date_edit.setText("2020-13-01")
        assert dialog.convert_now() is None
        assert "YYYY-MM-DD" in dialog.need_label.text()
        dialog.date_edit.setText("")
        assert dialog.convert_now() is not None
        assert dialog.convert_button.isEnabled() and not dialog.need_label.text()
        assert dialog.spectrum().unit == "sfu"
        assert dialog.output_path().endswith("_img.fit")
    finally:
        dialog.close()


def _bare_picture(path):
    """Only the colours of a spectrum, as in a screenshot cut to the data."""
    source_path, _axes = _picture(path.with_name("whole.png"))
    image = im.load_image(source_path)
    box = im.find_plot_areas(image.rgb)[0].data
    Image.fromarray(image.rgb[box.y0 : box.y1, box.x0 : box.x1]).save(path)
    return str(path)


def test_an_area_drawn_by_hand_without_ticks_gets_values_at_its_edges(window, tmp_path):
    window.open_image_import(path=_bare_picture(tmp_path / "bare.png"))
    dialog = window._image_import_dialog
    height, width = dialog._image.rgb.shape[:2]
    dialog._begin(DRAW_AREA)
    dialog._box_drawn(im.Box(4, 4, width - 4, height - 4))
    # There is something to type in, and the cursor is there.
    assert [point.edge for point in dialog.time_points.points()] == ["left", "right"]
    assert [point.edge for point in dialog.frequency_points.points()] == ["top", "bottom"]
    assert dialog.focusWidget() is dialog.time_points._edits[0]
    assert "Left edge" in dialog.time_points._edits[0].placeholderText()
    _type(dialog.time_points, "06:15", "06:30")
    _type(dialog.frequency_points, 80, 20)
    # A corrected edge takes its value along; the pixels are counted from their middle.
    dialog._box_edited("band", 0, im.Box(10, 6, width - 4, height - 4))
    assert dialog.time_points.points()[0] == (9.5, "06:15", "left")
    assert dialog.frequency_points.points()[0] == (5.5, "80", "top")
    assert dialog.convert_and_open()
    _flush()
    step = 60.0 / (height - 10)
    assert window.freqs[0] == pytest.approx(80.0 - 0.5 * step, abs=1e-3)
    assert window.freqs[-1] == pytest.approx(20.0 + 0.5 * step, abs=1e-3)
    assert window.ut_start_sec == pytest.approx(6.25 * 3600 + 450.0 / (width - 14), abs=0.01)


def test_ticks_of_a_wrong_plot_are_dropped_when_the_area_is_drawn(tmp_path):
    _app()
    path, _axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog(path)
    try:
        before = dialog.frequency_points.points()
        dialog._begin(DRAW_AREA)
        dialog._box_drawn(im.Box(200, 100, 320, 160))
        after = dialog.frequency_points.points()
        assert after != before and all(100 - 1 <= point.pixel <= 160 for point in after)
        # A typed value keeps its place in the picture.
        dialog.frequency_points._edits[0].setText("70")
        kept = dialog.frequency_points.points()[0]
        dialog._begin(DRAW_AREA)
        dialog._box_drawn(im.Box(210, 100, 330, 160))
        assert dialog.frequency_points.points()[0] == kept
    finally:
        dialog.close()


def test_a_layout_remembers_which_points_are_edges(tmp_path, monkeypatch):
    _app()
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Bare", True)))
    path = _bare_picture(tmp_path / "bare.png")
    dialog = ImageImportDialog(path)
    try:
        height, width = dialog._image.rgb.shape[:2]
        dialog._begin(DRAW_AREA)
        dialog._box_drawn(im.Box(4, 4, width - 4, height - 4))
        _type(dialog.frequency_points, 80, 20)
        state = dialog.layout_state()
        assert dialog._apply_layout(state)
        assert [point.edge for point in dialog.time_points.points()] == ["left", "right"]
        assert dialog.frequency_points.points() == [(3.5, "80", "top"), (height - 4.5, "20", "bottom")]
        # A layout from before there were edges still opens.
        state.pop("time_edges")
        state["bands"][0]["points"] = [entry[:2] for entry in state["bands"][0]["points"]]
        assert dialog._apply_layout(state)
        assert [point.text for point in dialog.frequency_points.points()] == ["80", "20"]
    finally:
        dialog.close()


def test_the_preview_is_made_in_the_background(tmp_path):
    _app()
    path, axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog(path)
    try:
        _fill_in(dialog, axes)
        dialog._delay.stop()
        dialog._start_preview()
        dialog._thread.wait()
        _flush()
        assert dialog.spectrum() is not None and dialog._thread is None
        # Closing while another one runs waits for it.
        dialog.reverse_check.setChecked(True)
        dialog.unit_edit.setText("dB")
        dialog._start_preview()
    finally:
        dialog.close()
    assert dialog._thread is None


def test_a_picture_on_the_clipboard_can_be_pasted(tmp_path):
    _app()
    path, axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog()
    try:
        QApplication.clipboard().setImage(QImage(path))
        assert dialog.paste()
        _fill_in(dialog, axes)
        assert dialog.convert_now().freqs[0] == pytest.approx(80.0, abs=0.5)
        QApplication.clipboard().clear()
        assert not dialog.paste()
    finally:
        dialog.close()


def test_a_picture_can_be_dropped_on_every_part_of_the_window(tmp_path):
    _app()
    path, _axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog()
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(path)])
    try:
        for part in (dialog.canvas.viewport(), dialog.preview, dialog.side_panel.widget()):
            dialog._image = None
            place = part.rect().center()
            options = (Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            entered = QDragEnterEvent(place, *options)
            QApplication.sendEvent(part, entered)
            assert entered.isAccepted()
            QApplication.sendEvent(part, QDropEvent(place.toPointF(), *options))
            assert dialog._image is not None and dialog._image.name == "plot.png"
    finally:
        dialog.close()


def test_a_file_name_cannot_make_a_folder(tmp_path):
    _app()
    path, axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog(path)
    try:
        _fill_in(dialog, axes)
        dialog.convert_now()
        dialog.name_edit.setText("burst 06/15 a:b")
        assert dialog.convert_and_open()
        assert [found.name for found in tmp_path.glob("**/*.fit")] == ["burst 06_15 a_b.fit"]
    finally:
        dialog.close()


def test_a_conversion_that_fails_says_so(tmp_path, monkeypatch):
    _app()
    path, axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog(path)

    def fail(*_args):
        raise MemoryError

    try:
        _fill_in(dialog, axes)
        monkeypatch.setattr(im, "convert_image", fail)
        assert not dialog.convert_and_open()
        assert "MemoryError" in dialog.need_label.text()
        assert not list(tmp_path.glob("*.fit"))
    finally:
        dialog.close()


def test_large_numbers_are_written_out():
    assert _short(13825.4, 4) == "13825" and _short(100.0, 2) == "100"
    assert _short(79.996, 4) == "80" and _short(0.0123, 2) == "0.012"


def test_a_file_that_exists_is_replaced_only_after_asking(tmp_path, monkeypatch):
    _app()
    path, axes = _picture(tmp_path / NAME)
    dialog = ImageImportDialog(path)
    try:
        _fill_in(dialog, axes)
        dialog.convert_now()
        with open(dialog.output_path(), "wb") as handle:
            handle.write(b"mine")
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
        assert not dialog.convert_and_open()
        with open(dialog.output_path(), "rb") as handle:
            assert handle.read() == b"mine"
    finally:
        dialog.close()


def test_an_area_that_is_left_out_stays_empty(tmp_path):
    _app()
    path, axes = _picture(tmp_path / "plot.png")
    dialog = ImageImportDialog(path)
    try:
        _fill_in(dialog, axes)
        box = dialog._bands[0].box
        dialog._begin(DRAW_EXCLUDED)
        dialog._box_drawn(im.Box(box.x0 + 20, box.y0 + 20, box.x0 + 60, box.y0 + 50))
        spectrum = dialog.convert_now()
        assert np.count_nonzero(np.isnan(spectrum.data)) == 40 * 30
        dialog._clear_excluded()
        assert not np.isnan(dialog.convert_now().data).any()
    finally:
        dialog.close()


# --- layouts and bands --------------------------------------------------------


def test_a_layout_fills_in_the_next_picture(tmp_path, monkeypatch):
    _app()
    path, axes = _picture(tmp_path / "first.png")
    dialog = ImageImportDialog(path)
    monkeypatch.setattr(dialog, "_ask_layout_name", lambda: "Demo")
    try:
        _fill_in(dialog, axes)
        dialog._save_layout()
        assert list(image_layouts.load_layouts()) == ["Demo"]
    finally:
        dialog.close()

    again = ImageImportDialog()
    try:
        again.layout_combo.setCurrentIndex(again.layout_combo.findData("Demo"))
        assert again.open_path(_picture(tmp_path / "second.png")[0])
        # Only the times are asked for; the labels of the first picture are not kept.
        assert [point.text for point in again.time_points.points()] == ["", ""]
        times = visible(axes.get_xticks(), axes.get_xlim())
        _type(again.time_points, im.format_clock(START + times[0]), im.format_clock(START + times[-1]))
        spectrum = again.convert_now()
        assert spectrum.unit == "sfu"
        assert spectrum.freqs[0] == pytest.approx(80.0, abs=0.5)
        again._delete_layout()
        assert image_layouts.load_layouts() == {}
    finally:
        again.close()


def test_stacked_bands_open_as_one_file_with_a_gap(window, tmp_path):
    image, _frames = two_bands()
    path = tmp_path / "bands.png"
    Image.fromarray(image.rgb).save(path)
    window.open_image_import(path=str(path))
    dialog = window._image_import_dialog
    dialog._add_band()
    assert len(dialog._bands) == 2
    dialog.time_points.set_points([(60.0, "06:15:00"), (600.0, "06:24:00")])
    for index, (high, low) in enumerate(((200, 100), (80, 20))):
        dialog._band_chosen(index)
        box = dialog._bands[index].box
        dialog.frequency_points.set_points([(box.y0 - 0.5, str(high)), (box.y1 - 0.5, str(low))])
        dialog._frequency_points_changed()
    dialog.colour_combo.setCurrentIndex(dialog.colour_combo.findData(im.COLOURS_MAP))
    dialog.map_combo.setCurrentIndex(max(0, dialog.map_combo.findData("viridis")))
    assert dialog.convert_and_open()
    _flush()

    gap = window._current_gap_row_mask()
    middle = (window.freqs > 81.0) & (window.freqs < 99.0)
    assert gap is not None and gap[middle].all() and not gap[~middle & (window.freqs > 101.0)].any()
    window.apply_background_subtraction(method="median")
    assert np.isfinite(window.noise_reduced_data[~gap]).all()


# --- it looks like the picture ------------------------------------------------


def _receiver_file(path):
    return str(
        write_test_callisto_fit(
            path,
            data=np.arange(12, dtype=np.uint8).reshape(3, 4),
            freqs=np.array([60.0, 50.0, 40.0]),
            time=np.array([0.0, 225.0, 450.0, 675.0]),
            date_obs="2020/01/02",
            time_obs="06:15:00",
        )
    )


def _colour_error(window, picture):
    """How far the plot is from the picture, for the worst pixel in twenty."""
    item = window.accel_canvas._image
    item.render()
    image = item.qimage.convertToFormat(item.qimage.Format.Format_RGB888)
    drawn = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    drawn = drawn[:, : 3 * image.width()].reshape(image.height(), image.width(), 3).astype(int)
    source = im.load_image(picture)
    box = im.find_plot_areas(source.rgb)[0].data
    part = source.rgb[box.y0 : box.y1, box.x0 : box.x1].astype(int)
    assert drawn.shape == part.shape
    return min(np.percentile(np.abs(rows - part).max(axis=2), 95) for rows in (drawn, drawn[::-1]))


def test_the_plot_has_the_colours_and_the_range_of_the_picture(imported, tmp_path):
    assert imported.current_cmap_name == imported.cmap_combo.currentText() == im.IMAGE_CMAP
    assert imported._current_dynamic_spectrum_levels() == pytest.approx((0.0, 10.0), abs=0.05)
    assert _colour_error(imported, tmp_path / NAME) < 6.0

    # Another colormap is only another view; undoing a step comes back to the picture.
    imported.apply_background_subtraction(method="median")
    imported.undo()
    assert imported.current_cmap_name == im.IMAGE_CMAP
    assert _colour_error(imported, tmp_path / NAME) < 6.0


def test_a_hole_in_the_picture_does_not_change_its_colours(imported, tmp_path):
    imported.raw_data[5, 5] = np.nan
    imported.plot_data(imported.raw_data, title="Raw")
    assert _colour_error(imported, tmp_path / NAME) < 6.0


def test_the_picture_colours_are_offered_only_while_it_is_open(window, tmp_path):
    names = [window.cmap_combo.itemText(i) for i in range(window.cmap_combo.count())]
    window.cmap_combo.setCurrentText("jet")
    path, axes = _picture(tmp_path / NAME)
    window.open_dropped_paths([path])
    _fill_in(window._image_import_dialog, axes)
    assert window._image_import_dialog.convert_and_open()
    assert window.cmap_combo.findText(im.IMAGE_CMAP) == 0 and window.current_cmap_name == im.IMAGE_CMAP

    window.open_fits_paths([_receiver_file(tmp_path / "REAL_20200102_061500_01.fit")])
    assert window.current_cmap_name == window.cmap_combo.currentText() == "jet"
    assert [window.cmap_combo.itemText(i) for i in range(window.cmap_combo.count())] == names
    # A view that was saved with a picture open has no colours to give here.
    window._apply_view_config_visual({"cmap": im.IMAGE_CMAP})
    assert window.current_cmap_name == window.cmap_combo.currentText() == "jet"


def test_a_default_preset_does_not_change_the_look_of_a_picture(window, tmp_path, monkeypatch):
    preset = build_preset(
        "BIR", {"cmap": "jet", "noise_clip_low": 2.0, "noise_clip_high": 28.0, "background_method": "mean"}
    )
    monkeypatch.setattr(window, "_default_preset_payload", lambda: preset)
    path, axes = _picture(tmp_path / NAME)
    window.open_dropped_paths([path])
    _fill_in(window._image_import_dialog, axes)
    assert window._image_import_dialog.convert_and_open()
    assert window.current_cmap_name == im.IMAGE_CMAP and window._threshold_display_levels() is None
    window.open_fits_paths([_receiver_file(tmp_path / "REAL_20200102_061500_01.fit")])
    assert window.current_cmap_name == "jet" and window.noise_clip_high == pytest.approx(28.0)


# --- what is off for such data ------------------------------------------------


def test_the_unit_is_the_images_own_and_db_is_off(imported):
    assert imported._intensity_unit_label() == "sfu"
    assert not imported.units_db_radio.isEnabled()

    imported.set_units_mode(True)
    assert not imported.use_db and imported._intensity_unit_label() == "sfu"

    imported.apply_background_subtraction(method="plotutil")
    assert imported._background_applied_method == "median"
    assert imported._intensity_unit_label() == "sfu"
    assert "[sfu]" in imported._colorbar_label_text


def test_a_receiver_file_gets_its_units_back(imported, tmp_path):
    path = _receiver_file(tmp_path / "REAL_20200102_061500_01.fit")
    assert "read from the image" in imported.windowTitle()
    imported.open_fits_paths([path])
    _flush()

    assert imported._image_source is None and imported._image_picks() is None
    assert "image" not in imported.windowTitle()
    assert imported.units_db_radio.isEnabled()
    assert imported._intensity_unit_label() == "Digits"


def test_archive_stepping_is_off_and_says_why(imported):
    assert imported._timeline_state() is None
    imported._refresh_timeline_panel()
    assert "read from an image" in imported.timeline_status_label.text()


def test_the_reports_name_the_image(imported):
    report = imported._build_project_report_input()

    assert report.data_source["image"]["Image file"] == NAME
    assert report.data_source["image"]["Intensity unit"] == "sfu"
    assert len(report.data_source["image"]["Image SHA-256"]) == 64


def test_the_pdf_report_has_a_part_about_the_image(imported, tmp_path, monkeypatch):
    from src.backend.session import project_report

    titles, original = [], project_report._section
    monkeypatch.setattr(project_report, "_section", lambda s, r, st, title: titles.append(title) or original(s, r, st, title))
    path = tmp_path / "report.pdf"
    project_report.generate_project_report_pdf(str(path), imported._build_project_report_input())

    assert path.read_bytes().startswith(b"%PDF")
    assert "Read From an Image" in titles


@pytest.mark.parametrize("view", [None, {"visual": {"use_db": True}, "_include_visual": True}])
def test_a_batch_draws_an_image_file_in_its_own_unit(imported, tmp_path, monkeypatch, view):
    labels, original = [], Colorbar.set_label
    monkeypatch.setattr(Colorbar, "set_label", lambda bar, text, *a, **k: labels.append(text) or original(bar, text, *a, **k))
    payloads = []
    out = tmp_path / "png"
    out.mkdir()
    worker = BatchProcessWorker(str(tmp_path), str(out), background_method="median", view_config=view)
    worker.finished.connect(payloads.append)
    worker.run()

    assert (payloads[0]["succeeded"], payloads[0]["failed"]) == (1, 0)
    assert labels[-1] == "Intensity [sfu]"


def test_a_batch_refuses_median_db_for_an_image_file(imported, tmp_path):
    payloads = []
    out = tmp_path / "png"
    out.mkdir()
    worker = BatchProcessWorker(str(tmp_path), str(out), background_method="plotutil_median_db")
    worker.finished.connect(payloads.append)
    worker.run()

    assert payloads[0]["succeeded"] == 0
    assert payloads[0]["errors"][0]["error"] == im.IMAGE_HAS_NO_DB


def test_export_keeps_fractions_and_forgets_the_clipping(imported, tmp_path, monkeypatch):
    path = tmp_path / "export.fit"
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda _p, _t, _l, items, *_a: (items[0], True)))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))

    imported.export_to_fits()
    np.testing.assert_allclose(fits.getdata(path), imported.raw_data)
    assert im.describe_image_source(fits.getheader(path)).strong_value is not None

    path.unlink()
    imported.apply_background_subtraction(method="median")
    imported.export_to_fits()
    exported = im.describe_image_source(fits.getheader(path))
    assert exported.unit == "sfu" and exported.strong_value is None


def test_a_project_keeps_the_image_and_does_not_pass_it_on(imported, tmp_path, monkeypatch):
    project = tmp_path / "image.efaproj"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(project), "")))
    assert imported.save_project_as()

    other = MainWindow(theme=None)
    try:
        assert other.open_project_path(str(project))
        _flush()
        assert other._image_source.file_name == NAME
        assert not other.units_db_radio.isEnabled()
        assert "read from the image" in other.windowTitle()
        assert other.current_cmap_name == other.cmap_combo.currentText() == im.IMAGE_CMAP
        assert _colour_error(other, tmp_path / NAME) < 6.0
    finally:
        other._project_dirty = False
        other.close()
        other.deleteLater()


def test_reset_all_forgets_the_image(imported):
    title = imported.windowTitle().split(" — ")[0]
    imported._project_dirty = False
    imported.open_image_import()
    imported.reset_all()
    _flush()

    assert imported._image_source is None
    assert imported.windowTitle() == title
    assert imported._image_import_dialog is None
    assert imported.units_db_radio.isEnabled()
    assert imported.cmap_combo.findText(im.IMAGE_CMAP) < 0
    assert imported.current_cmap_name == imported.cmap_combo.currentText() == "Custom"


def test_several_pictures_at_once_are_refused(window, messages, tmp_path):
    first, second = (_picture(tmp_path / name)[0] for name in ("a.png", "b.png"))
    assert not window.open_dropped_paths([first, second])
    assert "one image" in messages[-1][1]
    assert window._image_import_dialog is None


# --- picking on such data -----------------------------------------------------


class _Click:
    """A left click on the spectrum, given in seconds and MHz."""

    def __init__(self, dialog, seconds, mhz):
        self._pos = dialog.plot_item.vb.mapViewToScene(pg.Point(seconds, mhz))

    def scenePos(self):  # noqa: N802 (Qt naming)
        return self._pos

    def button(self):
        return Qt.MouseButton.LeftButton


@pytest.mark.parametrize(("peak", "frequency", "noted"), [(200.0, 50.0, False), (900.0, 51.5, True)])
def test_a_click_snaps_only_where_the_picture_is_not_clipped(peak, frequency, noted):
    _app()
    data = lane(peak)
    dialog = TypeIIBandSplittingDialog(data, FREQS, TIMES, "x_img.fit", display_unit="Relative")
    try:
        dialog.set_image_picks(ImagePicks(source(), data, FREQS, TIMES))
        dialog.resize(1000, 700)
        dialog.show()
        _flush()
        dialog.snap_check.setChecked(True)
        dialog.add_points_button.setChecked(True)
        for seconds in (20.0, 60.0, 100.0):
            dialog._on_plot_clicked(_Click(dialog, seconds, 51.5))
        assert [f for _t, f in dialog._band_points(dialog._active_band_key())] == pytest.approx([frequency] * 3, abs=0.1)
        assert ("clipped" in dialog.warning_label.text()) is noted
    finally:
        dialog.close()
        dialog.deleteLater()


def test_the_analysis_windows_warn_about_clipped_and_fast_bursts():
    clipped = ImagePicks(source(), lane(900.0), FREQS, TIMES)

    notes = image_point_notes(clipped, [([10.0, 12.0, 14.0], [50.0, 50.0, 25.0])])

    assert any("2 of 3" in note for note in notes)
    assert any("Type III" in note for note in notes)
    assert image_point_notes(clipped, [([10.0, 140.0], [30.0, 25.0])]) == []
    assert image_point_notes(None, [([10.0, 12.0], [50.0, 50.0])]) == []
