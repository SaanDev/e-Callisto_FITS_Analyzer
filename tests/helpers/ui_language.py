"""
The windows of the program and what can be read in them, for the tests of its languages.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QGroupBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QSpinBox,
    QDoubleSpinBox,
    QTableWidget,
    QTabWidget,
    QTextEdit,
    QTreeWidget,
    QWidget,
)

from src.ui.app.main_window import MainWindow
from src.ui.cme.cme_movie_helper import CMEMovieHelperWindow
from src.ui.cme.soho_lasco_viewer import CMEViewer
from src.ui.common import i18n
from src.ui.downloads.callisto_downloader import CallistoDownloaderApp
from src.ui.downloads.learmonth_downloader import LearmonthDownloaderApp
from src.ui.downloads.swaves_downloader import SwavesDownloaderApp
from src.ui.gcs.gcs_fitting_window import GCSFittingWindow
from src.ui.help.bug_report_dialog import BugReportDialog
from src.ui.help.citation_dialog import CitationDialog
from src.ui.help.user_guide_dialog import UserGuideDialog
from src.ui.radio.dialogs.analyze_dialog import AnalyzeDialog
from src.ui.radio.dialogs.annotation_text_dialog import TextAnnotationDialog
from src.ui.radio.dialogs.batch_processing_dialog import BatchProcessingDialog
from src.ui.radio.dialogs.combine_dialogs import CombineFitsDialog, CombineFrequencyDialog, CombineTimeDialog
from src.ui.radio.dialogs.comparison_export_dialog import ComparisonExportDialog
from src.ui.radio.dialogs.image_import_dialog import ImageImportDialog
from src.ui.radio.dialogs.light_curve_frequency_dialog import LightCurveFrequencyDialog
from src.ui.radio.dialogs.max_intensity_dialog import MaxIntensityPlotDialog
from src.ui.radio.dialogs.multi_station_comparison_dialog import MultiStationComparisonDialog
from src.ui.radio.dialogs.rfi_control_dialog import RFIControlDialog
from src.ui.radio.dialogs.type_ii_band_splitting_dialog import TypeIIBandSplittingDialog
from src.ui.radio.dialogs.type_ii_export_dialog import TypeIIExportDialog
from src.ui.solar.helioviewer_preview_dialog import HelioviewerPreviewDialog
from src.ui.solar.multiview_dialog import MultiViewpointDialog
from src.ui.solar.pfss_diagnostics_window import PfssDiagnosticsWindow
from src.ui.solar.solar_data_analysis_window import SolarDataAnalysisWindow
from src.ui.solar.solar_measure_tools import JMapDialog, LineProfileDialog
from src.ui.solar.sunpy_plot_window import SunPyPlotWindow
from src.ui.solar.sunpy_solar_viewer import SunPySolarViewer
from src.ui.space_weather import dst_index_gui, goes_sgps_gui, goes_xrs_gui, kp_index_gui
from src.ui.space_weather.geomagnetic_controller import GeomagneticController
from src.ui.space_weather.geomagnetic_response_window import GeomagneticResponseWindow

ROOT = Path(__file__).resolve().parents[2]
TRANSLATED = [language.code for language in i18n.LANGUAGES if language.code != i18n.DEFAULT_LANGUAGE]


def qt_app():
    return QApplication.instance() or QApplication([])


def flush(times: int = 10):
    for _ in range(times):
        qt_app().processEvents()


def fits_file(folder: Path) -> Path:
    from tests.helpers.learmonth import write_test_callisto_fit

    return write_test_callisto_fit(
        folder / "BIR_20240510_063000_01.fit",
        data=(np.arange(40 * 60) % 200).reshape(40, 60).astype(np.uint8),
        freqs=np.linspace(80.0, 20.0, 40),
        time=np.linspace(0.0, 1800.0, 60),
        date_obs="2024/05/10",
        time_obs="06:30:00",
    )


def analyzer_dialog():
    time_s = np.arange(4.0, 60.0, 1.0)
    freqs = 360.0 * np.power(time_s + 20.0, -0.45)
    dialog = AnalyzeDialog(time_s / 0.25, freqs, "demo.fit", time_seconds=time_s)
    dialog.plot_fit()
    return dialog


def type_ii_dialog():
    shock = {
        "start_freq_mhz": 121.39, "initial_shock_speed_km_s": 1012.47, "avg_shock_speed_km_s": 1080.48,
        "initial_shock_height_rs": 1.187, "avg_shock_height_rs": 1.254, "avg_drift_mhz_s": -0.4877,
    }
    session = {
        "source": {"filename": "GAURI_20141105_combined_time", "shape": [4, 5]},
        "max_intensity": {"time_channels": [0.0, 2.0], "time_seconds": [1.0, 3.0], "freqs": [118.0, 104.0]},
        "analyzer": {"fold": 2, "fit_params": {"a": 118.0, "b": 0.11}, "shock_summary": shock},
    }
    dialog = TypeIIBandSplittingDialog(
        np.random.default_rng(1).random((4, 5)), np.array([120.0, 110.0, 100.0, 90.0]),
        np.array([1.0, 2.0, 3.0, 4.0, 5.0]), "GAURI_20141105_combined_time", session=session,
    )
    dialog._set_points("upper", [(1.0, 118.0), (2.0, 110.0), (3.0, 104.0)])
    dialog._set_points("lower", [(1.0, 108.0), (2.0, 100.0), (3.0, 95.0)])
    return dialog


def image_import_dialog():
    """A clipped picture with its axes filled in and the result on show."""
    from src.backend.radio import image_spectrum as im
    from tests.backend.test_backend_image_spectrum import START, burst, draw, grid, visible

    edges, freqs, times = grid()
    data = burst(freqs, times)
    data[data > 7.0] = 40.0
    image, _pixel, axes = draw(data, times, edges)
    dialog = ImageImportDialog()
    dialog._set_image(image, "")
    seconds = visible(axes.get_xticks(), axes.get_xlim())
    values = visible(axes.get_yticks(), axes.get_ylim())[::-1]
    for points, first, last in (
        (dialog.time_points, im.format_clock(START + seconds[0]), im.format_clock(START + seconds[-1])),
        (dialog.frequency_points, values[0], values[-1]),
    ):
        points._edits[0].setText(str(first))
        points._edits[-1].setText(str(last))
    assert dialog.convert_now() is not None
    return dialog


class SunImage:
    """An HMI image with the few header entries that the solar windows read."""

    observatory, instrument, detector, wavelength, nickname, source = "SDO", "HMI", "", "6173 Angstrom", "", ""

    def __init__(self, minute: int):
        self.data = np.random.default_rng(minute).random((64, 64)) * 100.0
        self.date = f"2024-05-10T06:{minute:02d}:00"
        self.meta = {
            "instrume": "HMI_FRONT2", "cdelt1": 40.0, "cdelt2": 40.0, "crpix1": 32.5, "crpix2": 32.5, "crval1": 0.0,
            "crval2": 0.0, "rsun_obs": 960.0, "hglt_obs": 0.0, "hgln_obs": 0.0, "exptime": 1.0,
        }


def _solar_window():
    window = SolarDataAnalysisWindow()
    window._apply_loaded_frames([SunImage(0), SunImage(12)], paths=["a.fits", "b.fits"], metadata={})
    window.measurements_check.setChecked(True)
    return window


def _geomagnetic_window():
    from tests.ui.test_ui_geomagnetic import StubLoader, _context

    controller = GeomagneticController(loader=StubLoader())
    controller.context = _context(datetime(2024, 5, 10, 17))
    return GeomagneticResponseWindow(controller)


def _opened_from_main(opener: str, attribute: str):
    main = MainWindow(theme=None)
    getattr(main, opener)()
    return getattr(main, attribute)


#: A window for each part of the program. Add a new window here.
WINDOWS = {
    "main window": lambda: MainWindow(theme=None),
    "Analyzer": analyzer_dialog,
    "Type II band-splitting": type_ii_dialog,
    "Type II export": lambda: TypeIIExportDialog(event_count=2, active_name="A1"),
    "maximum intensities": lambda: MaxIntensityPlotDialog(np.arange(8.0), np.linspace(80.0, 60.0, 8), "demo.fit"),
    "comparison": MultiStationComparisonDialog,
    "comparison export": ComparisonExportDialog,
    "batch processing": BatchProcessingDialog,
    "combine": lambda: CombineFitsDialog(None),
    "combine frequency": lambda: CombineFrequencyDialog(None),
    "combine time": lambda: CombineTimeDialog(None),
    "import from image": ImageImportDialog,
    "import from image, filled in": image_import_dialog,
    "light curve": lambda: LightCurveFrequencyDialog(20.0, 80.0),
    "RFI": RFIControlDialog,
    "text annotation": lambda: TextAnnotationDialog(title=i18n.tr("Add Text Annotation")),
    "e-CALLISTO downloader": CallistoDownloaderApp,
    "Learmonth downloader": LearmonthDownloaderApp,
    "SWAVES downloader": SwavesDownloaderApp,
    "solar image analysis": _solar_window,
    "solar viewer": SunPySolarViewer,
    "solar plot": SunPyPlotWindow,
    "viewpoints": lambda: MultiViewpointDialog(None, reference_frames=[SunImage(0)], reference_label="HMI"),
    "Helioviewer preview": lambda: HelioviewerPreviewDialog(detector="C2"),
    "PFSS diagnostics": lambda: PfssDiagnosticsWindow(None, solution=None),
    "intensity profile": lambda: LineProfileDialog([0.0, 1.0], [1.0, 2.0], title="HMI"),
    "J-map": lambda: JMapDialog(np.ones((3, 4)), [0.0, 3600.0, 7200.0], title="HI1"),
    "GCS fitting": lambda: GCSFittingWindow(target_time=datetime(2024, 5, 10, 7)),
    "CME catalogue": CMEViewer,
    "CME movie": CMEMovieHelperWindow,
    "Dst": dst_index_gui.MainWindow,
    "Kp": kp_index_gui.MainWindow,
    "GOES XRS": goes_xrs_gui.MainWindow,
    "GOES SEP": goes_sgps_gui.MainWindow,
    "geomagnetic response": _geomagnetic_window,
    "event figure": lambda: _opened_from_main("open_event_figure_composer", "_composer_window"),
    "shock and CME heights": lambda: _opened_from_main("open_shock_cme_window", "_shock_cme_window"),
    "bug report": lambda: BugReportDialog(repo="owner/name", context_provider=dict, provenance_provider=dict),
    "citation": CitationDialog,
    "user guide": UserGuideDialog,
}


def window_texts(window):
    """Everything that a user can read in a window, plots left out."""
    yield "title", window.windowTitle()
    for widget in window.findChildren(QWidget):
        kind = type(widget).__name__
        yield f"{kind} tip", widget.toolTip()
        if isinstance(widget, (QLabel, QAbstractButton)):
            yield kind, widget.text()
        elif isinstance(widget, (QGroupBox, QMenu)):
            yield kind, widget.title()
        elif isinstance(widget, QLineEdit):
            yield kind, widget.placeholderText()
        elif isinstance(widget, QComboBox):
            for index in range(widget.count()):
                yield kind, widget.itemText(index)
        elif isinstance(widget, QTabWidget):
            for index in range(widget.count()):
                yield kind, widget.tabText(index)
        elif isinstance(widget, QTableWidget):
            for column in range(widget.columnCount()):
                item = widget.horizontalHeaderItem(column)
                yield kind, item.text() if item else ""
                for row in range(widget.rowCount()):
                    cell = widget.item(row, column)
                    yield f"{kind} cell", cell.text() if cell else ""
        elif isinstance(widget, QTreeWidget):
            for column in range(widget.columnCount()):
                yield kind, widget.headerItem().text(column)
        elif isinstance(widget, QListWidget):
            for row in range(widget.count()):
                yield kind, widget.item(row).text()
        elif isinstance(widget, (QPlainTextEdit, QTextEdit)):
            yield kind, widget.placeholderText()
        elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            for text in (widget.prefix(), widget.suffix(), widget.specialValueText()):
                yield kind, text.strip()
    if isinstance(window, QMainWindow):
        yield "status bar", window.statusBar().currentMessage()
    for action in window.findChildren(QAction):
        if type(action.parent()).__module__.startswith("pyqtgraph"):
            continue  # the plot library's own right-click menu
        yield "QAction", action.text()
        yield "QAction tip", action.toolTip()


def close_window(window):
    """Close and delete a window, and the main window that it was opened from."""
    owner = window.parent() or window
    window.close()
    owner.close()
    owner.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


def _plain(value):
    """Comparable form of saved data; the save time and ids are left out."""
    if isinstance(value, dict):
        skipped = {"saved_at", "created_at", "modified_at", "project_id", "timestamp", "ts", "time_saved"}
        return {str(key): _plain(item) for key, item in value.items() if key not in skipped}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def without_dates(value) -> str:
    """Saved data as text, without its dates and random ids."""
    random_id = r"\"(?:[0-9a-f]{12}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\""
    text = re.sub(random_id, '"<id>"', json.dumps(_plain(value), sort_keys=True, default=str))
    # Ranges that end now are written to the minute; the test data are of other years.
    text = re.sub(rf"{datetime.now().year}-\d\d-\d\d \d\d:\d\d(?!:)", "<now>", text)
    return re.sub(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d[.\d]*(Z|[+-]\d\d:\d\d)?", "<date>", text)
