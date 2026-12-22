"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Spanish and German windows (src/ui/common/i18n.py, assets/translations).

The first half reads the source code, so that later features cannot forget a
translation. The second half builds the windows in every language and checks that
saved results do not change with it.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtCore import QTranslator
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
    QDoubleSpinBox,
    QTableWidget,
    QTabWidget,
    QTreeWidget,
    QWidget,
)

from src.backend.common.event_figure import PANEL_LABELS, SIZE_PRESETS
from src.backend.gcs.shock_model import SHOCK_MODEL_LABELS
from src.backend.radio.batch_processing import _BACKGROUND_METHOD_LABELS
from src.backend.session.project_session import read_project_meta
from src.backend.solar.calibration_levels import LEVEL_OPTIONS
from src.backend.solar.data_products import JP2_MAX_PX_LABELS, PRODUCT_LABELS
from src.backend.solar.helioviewer_jp2 import QUICKLOOK_NOTE
from src.backend.solar.pfss_magnetograms import SOURCE_DESCRIPTIONS as MAGNETOGRAM_DESCRIPTIONS
from src.backend.solar.pfss_magnetograms import SOURCE_LABELS as MAGNETOGRAM_LABELS
from src.backend.solar.pfss_model import SEED_MODE_LABELS
from src.backend.space_weather.event_catalogs import SOURCE_LABELS as EVENT_SOURCE_LABELS
from src.backend.space_weather.goes_overlay import GOES_OVERLAY_CHANNEL_LABELS
from src.ui.app.main_window import MainWindow
from src.ui.cme.cme_movie_helper import CMEMovieHelperWindow
from src.ui.cme.soho_lasco_viewer import CMEViewer
from src.ui.common import i18n
from src.ui.common.backend_texts import match_message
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
from src.ui.radio.dialogs.light_curve_frequency_dialog import LightCurveFrequencyDialog
from src.ui.radio.dialogs.max_intensity_dialog import MaxIntensityPlotDialog
from src.ui.radio.dialogs.multi_station_comparison_dialog import MultiStationComparisonDialog
from src.ui.radio.dialogs.rfi_control_dialog import RFIControlDialog
from src.ui.radio.dialogs.type_ii_band_splitting_dialog import TypeIIBandSplittingDialog
from src.ui.radio.dialogs.type_ii_export_dialog import TypeIIExportDialog
from src.ui.solar.helioviewer_preview_dialog import HelioviewerPreviewDialog
from src.ui.solar.multiview_dialog import MultiViewpointDialog
from src.ui.solar.pfss_diagnostics_window import PfssDiagnosticsWindow
from src.ui.solar.solar_data_analysis_window import DEROTATION_MODE_LABELS, SolarDataAnalysisWindow
from src.ui.solar.solar_measure_tools import JMapDialog, LineProfileDialog
from src.ui.solar.sunpy_plot_window import SunPyPlotWindow
from src.ui.solar.sunpy_solar_viewer import SunPySolarViewer
from src.ui.space_weather import dst_index_gui, goes_sgps_gui, goes_xrs_gui, kp_index_gui
from src.ui.space_weather.geomagnetic_controller import GeomagneticController
from src.ui.space_weather.geomagnetic_response_window import GeomagneticResponseWindow

ROOT = Path(__file__).resolve().parents[2]
TRANSLATED = [language.code for language in i18n.LANGUAGES if language.code != i18n.DEFAULT_LANGUAGE]

#: Words that are the same in every language: names, units and stored values.
SAME_EVERYWHERE = re.compile(
    r"e-CALLISTO|STEREO|SWAVES|GOES|RMSE|RdYlBu|Custom|Default|Digits|Counts|MHz|UTC|_Type_II_Band_Splitting\.xlsx"
    r"|\(Language\)|\bGIF\b|RdBu_r|PyQtGraph|Matplotlib|XRS|Flux|open area|^event=.*"
)


def _source_files() -> list[Path]:
    return [ROOT / "src" / "main.py", *sorted((ROOT / "src" / "ui").rglob("*.py"))]


def _name(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _calls(tree, *names):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if called in names:
                yield node


def _messages(code: str) -> dict[tuple[str, str], str]:
    root = ET.parse(ROOT / "assets" / "translations" / f"app_{code}.ts").getroot()
    return {
        (message.findtext("source") or "", message.findtext("comment") or ""): message.findtext("translation") or ""
        for message in root.iter("message")
    }


# ------------------------------------------------------------------ source code


def test_tr_is_given_plain_text():
    """An f-string or a joined text never matches a translation and stays English without a warning."""
    problems = []
    for path in _source_files():
        if path.name == "i18n.py":
            continue
        for call in _calls(ast.parse(path.read_text(encoding="utf-8-sig")), "tr"):
            for argument in call.args:
                filled_in = isinstance(argument, (ast.JoinedStr, ast.BinOp)) or (
                    isinstance(argument, ast.Call) and getattr(argument.func, "attr", "") == "format"
                )
                if filled_in:
                    problems.append(f"{_name(path)}:{call.lineno}")
    assert problems == []


def test_tables_built_at_import_are_translated_when_they_are_shown():
    """Modules are imported once, so tr() at module level would freeze the text."""
    problems = []

    def visit(path, node, inside_function):
        for child in ast.iter_child_nodes(node):
            is_function = isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
            if not inside_function and isinstance(child, ast.Call) and getattr(child.func, "id", "") == "tr":
                problems.append(f"{_name(path)}:{child.lineno}")
            visit(path, child, inside_function or is_function)

    for path in _source_files():
        visit(path, ast.parse(path.read_text(encoding="utf-8-sig")), False)
    assert problems == []


_SHOWS_TEXT = (
    "setText", "setToolTip", "setStatusTip", "setPlaceholderText", "setWindowTitle", "setTitle", "setLabelText",
    "setInformativeText", "setTabText", "setHeaderLabels", "setHorizontalHeaderLabels", "addTab", "addRow", "addItem",
    "addItems", "addMenu", "addButton", "showMessage", "information", "warning", "critical", "question", "getText",
    "getItem", "getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory", "QLabel",
    "QPushButton", "QCheckBox", "QRadioButton", "QGroupBox", "QAction", "QToolButton", "QProgressDialog",
)


def _untranslated(node):
    """Literal words of an argument that do not go through tr()."""
    if isinstance(node, ast.Call):
        called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if called == "format":
            yield from _untranslated(node.func.value)
        return
    if isinstance(node, (ast.Compare, ast.Subscript, ast.Attribute)):
        return
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, str):
            return
        # Parts of an HTML tag that an f-string cut in two are not words either.
        words = re.sub(r"<[^>]*>?|^[^<]*>|&\w+;|[\w-]+:(?=[\w\s#]*(;|$))", " ", node.value)
        if re.search(r"[A-Za-z]{3,}", words) and re.search(r"[A-Z]| ", words.strip()):
            yield node.value
        return
    if isinstance(node, ast.IfExp):
        yield from _untranslated(node.body)
        yield from _untranslated(node.orelse)
        return
    for child in ast.iter_child_nodes(node):
        yield from _untranslated(child)


def test_text_of_the_translated_windows_goes_through_tr():
    problems = []
    for path in _source_files():
        for call in _calls(ast.parse(path.read_text(encoding="utf-8-sig")), *_SHOWS_TEXT, "text"):
            called = call.func.attr if isinstance(call.func, ast.Attribute) else call.func.id
            arguments = call.args
            if called == "addItem":
                arguments = arguments[:1]  # the second one is the item's data
            elif called == "text":
                arguments = arguments[2:3]  # a hint drawn in a plot: text(x, y, words)
            for argument in arguments:
                for text in _untranslated(argument):
                    file_types = "(*." in text
                    if not file_types and re.search(r"[A-Za-z]{3,}", SAME_EVERYWHERE.sub("", text)):
                        problems.append(f"{_name(path)}:{call.lineno} {called}({text!r})")
    assert problems == []


def test_every_text_is_in_the_translation_files():
    """Run ``python scripts/update_translations.py`` after changing text."""
    used = set()
    for path in _source_files():
        for call in _calls(ast.parse(path.read_text(encoding="utf-8-sig")), "tr", "QT_TRANSLATE_NOOP"):
            arguments = call.args[1:] if getattr(call.func, "id", "") == "QT_TRANSLATE_NOOP" else call.args
            values = [a.value for a in arguments if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if values and isinstance(arguments[0], ast.Constant):
                used.add((values[0], values[1] if len(values) > 1 else ""))
    for code in TRANSLATED:
        assert set(_messages(code)) == used, code


@pytest.mark.parametrize("code", TRANSLATED)
def test_translations_are_complete_and_keep_their_placeholders(code):
    fields = re.compile(r"\{[^{}]*\}")
    tags = re.compile(r"</?\w[^>]*>")
    problems = []
    for (source, _comment), text in _messages(code).items():
        if not text.strip() and source.strip():
            problems.append(f"not translated: {source!r}")
        elif sorted(fields.findall(source)) != sorted(fields.findall(text)):
            problems.append(f"other placeholders: {source!r} -> {text!r}")
        elif sorted(tags.findall(source)) != sorted(tags.findall(text)):
            problems.append(f"other tags: {source!r} -> {text!r}")
    assert problems == []


@pytest.mark.parametrize("code", TRANSLATED)
def test_the_compiled_file_is_up_to_date(code):
    """The packaged apps read the .qm file, not the .ts file."""
    translator = QTranslator()
    assert translator.load(str(Path(i18n.translations_dir()) / f"app_{code}.qm"))
    stale = [
        source for (source, comment), text in _messages(code).items()
        if translator.translate("", source, comment or None) != text
    ]
    assert stale == []


def test_labels_of_the_backend_are_marked():
    known = {source for source, _comment in _messages(TRANSLATED[0])}
    tables = (
        _BACKGROUND_METHOD_LABELS, GOES_OVERLAY_CHANNEL_LABELS, EVENT_SOURCE_LABELS, PANEL_LABELS, SHOCK_MODEL_LABELS,
        PRODUCT_LABELS, JP2_MAX_PX_LABELS, DEROTATION_MODE_LABELS, MAGNETOGRAM_LABELS, MAGNETOGRAM_DESCRIPTIONS,
        SEED_MODE_LABELS,
    )
    levels = [option for options in LEVEL_OPTIONS.values() for option in options]
    shown = {
        QUICKLOOK_NOTE, *SIZE_PRESETS, *(label for table in tables for label in table.values()),
        *(option.label for option in levels), *(option.description for option in levels),
    }
    names = {"DONKI", "STEREO/SWAVES", "GONG ADAPT"}
    symbols = {label for label in PANEL_LABELS.values() if "," in label or label.startswith("Dst")}
    assert shown - known - names - symbols == set()


def _finished_messages(node) -> list[str]:
    """What a message in the code looks like with values in it."""
    if isinstance(node, ast.IfExp):
        return _finished_messages(node.body) + _finished_messages(node.orelse)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        parts = [part.value if isinstance(part, ast.Constant) else None for part in node.values]
        return ["".join(value if part is None else part for part in parts) for value in ("7", "7 days")]
    return []


def test_progress_messages_of_the_backend_are_known():
    """The windows show these with backend_text(); add new ones to src/ui/common/backend_texts.py."""
    unknown = []
    for path in sorted((ROOT / "src" / "backend").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for call in _calls(tree, "progress", "progress_cb", "_progress", "report", "_report", "progress_callback"):
            for argument in [*call.args, *(keyword.value for keyword in call.keywords)]:
                messages = _finished_messages(argument)
                has_words = bool(messages) and re.search(r"[A-Za-z]{3,}.*[ …]", messages[0])
                if has_words and not any(match_message(text) for text in messages):
                    unknown.append(f"{_name(path)}:{call.lineno} {messages[0]!r}")
    assert unknown == []


# -------------------------------------------------------------------- windows


def _app():
    return QApplication.instance() or QApplication([])


def _flush(times: int = 10):
    for _ in range(times):
        _app().processEvents()


def _no_network(*_args, **_kwargs):
    raise OSError("no network in the tests")


@pytest.fixture
def language(monkeypatch):
    """Switch the language; back to English afterwards. Nothing touches the network."""
    from src.ui.solar import helioviewer_preview_dialog

    monkeypatch.setattr(helioviewer_preview_dialog, "fetch_preview", _no_network)
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(MainWindow, "_prompt_recovery_if_needed", lambda self: None, raising=False)
    app = _app()
    yield lambda code: i18n.install_language(app, code)
    i18n.install_language(app, "en")


def _fits(folder: Path) -> Path:
    from tests.helpers.learmonth import write_test_callisto_fit

    return write_test_callisto_fit(
        folder / "BIR_20240510_063000_01.fit",
        data=(np.arange(40 * 60) % 200).reshape(40, 60).astype(np.uint8),
        freqs=np.linspace(80.0, 20.0, 40),
        time=np.linspace(0.0, 1800.0, 60),
        date_obs="2024/05/10",
        time_obs="06:30:00",
    )


def _analyzer():
    time_s = np.arange(4.0, 60.0, 1.0)
    freqs = 360.0 * np.power(time_s + 20.0, -0.45)
    dialog = AnalyzeDialog(time_s / 0.25, freqs, "demo.fit", time_seconds=time_s)
    dialog.plot_fit()
    return dialog


def _type_ii():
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


class _SunImage:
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
    window._apply_loaded_frames([_SunImage(0), _SunImage(12)], paths=["a.fits", "b.fits"], metadata={})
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
    "Analyzer": _analyzer,
    "Type II band-splitting": _type_ii,
    "Type II export": lambda: TypeIIExportDialog(event_count=2, active_name="A1"),
    "maximum intensities": lambda: MaxIntensityPlotDialog(np.arange(8.0), np.linspace(80.0, 60.0, 8), "demo.fit"),
    "comparison": MultiStationComparisonDialog,
    "comparison export": ComparisonExportDialog,
    "batch processing": BatchProcessingDialog,
    "combine": lambda: CombineFitsDialog(None),
    "combine frequency": lambda: CombineFrequencyDialog(None),
    "combine time": lambda: CombineTimeDialog(None),
    "light curve": lambda: LightCurveFrequencyDialog(20.0, 80.0),
    "RFI": RFIControlDialog,
    "text annotation": lambda: TextAnnotationDialog(title=i18n.tr("Add Text Annotation")),
    "e-CALLISTO downloader": CallistoDownloaderApp,
    "Learmonth downloader": LearmonthDownloaderApp,
    "SWAVES downloader": SwavesDownloaderApp,
    "solar image analysis": _solar_window,
    "solar viewer": SunPySolarViewer,
    "solar plot": SunPyPlotWindow,
    "viewpoints": lambda: MultiViewpointDialog(None, reference_frames=[_SunImage(0)], reference_label="HMI"),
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


def _texts(window):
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
        elif isinstance(widget, QPlainTextEdit):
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


@pytest.mark.parametrize("name", WINDOWS)
@pytest.mark.parametrize("code", TRANSLATED)
def test_a_window_opens_without_english_text(language, code, name):
    assert language(code) == code
    messages = _messages(code)
    translations = set(messages.values())
    # English text whose translation differs: seeing it means that a tr() is missing.
    # "Custom" is also the name of a colormap, which keeps it.
    english = {source for (source, _c), text in messages.items() if text != source} - translations - {"Custom"}

    window = WINDOWS[name]()
    _flush(3)
    texts = list(_texts(window))
    main = window.parent()
    window.close()
    if main is not None:
        main.close()

    assert texts[0][1]
    assert [entry for entry in texts if entry[1] in english] == []
    assert [entry for entry in texts if re.search(r"\{\w+[^}]*\}", entry[1])] == []


def _plain(value):
    """Comparable form of saved data; the save time and ids are left out."""
    if isinstance(value, dict):
        skipped = {"saved_at", "created_at", "modified_at", "project_id", "timestamp", "ts", "time_saved"}
        return {str(key): _plain(item) for key, item in value.items() if key not in skipped}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _dates_removed(value) -> str:
    """Saved data as text, without its dates and random ids."""
    random_id = r"\"(?:[0-9a-f]{12}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\""
    text = re.sub(random_id, '"<id>"', json.dumps(_plain(value), sort_keys=True, default=str))
    return re.sub(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d[.\d]*(Z|[+-]\d\d:\d\d)?", "<date>", text)


def test_a_project_is_the_same_in_every_language_and_opens_in_the_others(language, tmp_path, monkeypatch):
    source = _fits(tmp_path)
    saved = {}
    for code in ("en", *TRANSLATED):
        language(code)
        window = MainWindow(theme=None)
        window.open_fits_paths([str(source)])
        _flush(20)
        window.apply_background_subtraction()
        _flush()
        window.set_units_mode(True)
        path = tmp_path / "same.efaproj"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, _path=str(path), **k: (_path, ""))
        monkeypatch.setattr(window, "_ask_project_storage", lambda current: "link")
        assert window.save_project_as()
        saved[code] = _dates_removed(read_project_meta(str(path)))
        path = path.rename(tmp_path / f"{code}.efaproj")
        window.close()
    for code in TRANSLATED:
        assert saved[code] == saved["en"]

    for saved_in, opened_in in (("de", "en"), ("en", "de"), ("es", "de")):
        language(opened_in)
        window = MainWindow(theme=None)
        assert window.open_project_path(str(tmp_path / f"{saved_in}.efaproj"))
        _flush(20)
        assert window.current_plot_type == "Background Subtracted"
        assert window.use_db is True
        assert window.noise_reduced_data is not None
        window.close()


def test_exported_results_are_the_same_in_every_language(language, tmp_path):
    analyzer, type_ii = {}, {}
    for code in ("en", *TRANSLATED):
        language(code)
        dialog = _analyzer()
        analyzer[code] = _dates_removed({"row": dialog._summary_values, "session": dialog.session_state()})
        dialog.close()

        dialog = _type_ii()
        path = tmp_path / f"{code}.csv"
        assert dialog._export_results(str(path), scope="all")
        exported = {p.name.replace(code, "x", 1): p.read_text(encoding="utf-8-sig") for p in tmp_path.glob(f"{code}*")}
        type_ii[code] = _dates_removed(exported)
        dialog.close()
    for code in TRANSLATED:
        assert analyzer[code] == analyzer["en"]
        assert type_ii[code] == type_ii["en"]


def _choose_file(monkeypatch, path: Path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    return path


def _solar_results(folder: Path, monkeypatch) -> dict[str, object]:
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
        _flush(2)
        measure.on_canvas_click(1000.0 + 60.0 * index + 4.0 * index**2, 0.0, "left")
    _flush()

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


def _gcs_results(folder: Path, monkeypatch) -> dict[str, object]:
    """Fit both models on three viewpoints; everything that is saved from it."""
    from tests.ui.test_ui_gcs_window import _sequence

    window = GCSFittingWindow(target_time=datetime(2012, 7, 12, 17))
    for panel, longitude in zip(window.panels, (-60.0, 0.0, 60.0)):
        panel.set_frames(_sequence(longitude, n=4))
    _flush()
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


def _event_results(folder: Path, monkeypatch) -> dict[str, object]:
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
    main.open_fits_paths([str(_fits(folder))])
    _flush(20)
    main.apply_background_subtraction()
    _flush()
    main._set_analysis_workspace(_workspace(_lane(), "A1"), mark_dirty=False)
    gcs = _record_gcs(main)
    names = iter([folder / "shock.png", folder / "shock.csv"])
    monkeypatch.setattr(shock_module, "pick_export_path", lambda *a: (str(next(names)), ""))
    shock = main.open_shock_cme_window()
    shock.save_graph_button.click()
    shock.save_data_button.click()
    composer = main.open_event_figure_composer()
    _flush()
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
    results = {}
    for code in ("en", *TRANSLATED):
        language(code)
        folder = tmp_path / "results"  # the same path each time: some of the files name it
        folder.mkdir()
        results[code] = make(folder, monkeypatch)
        folder.rename(tmp_path / code)
    for code in TRANSLATED:
        for part, english in results["en"].items():
            assert _dates_removed(results[code][part]) == _dates_removed(english), (code, part)


# --------------------------------------------------------------- choosing one


def test_the_language_menu_saves_the_choice_for_the_next_start(language, monkeypatch):
    language("en")
    messages = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: messages.append(a[2])))
    window = MainWindow(theme=None)
    try:
        assert [a.isChecked() for a in window.language_actions.values()] == [True, False, False]
        assert [a.text() for a in window.language_actions.values()] == ["English", "Español (beta)", "Deutsch (beta)"]

        window.language_actions["de"].trigger()
        assert i18n.saved_language() == "de"
        assert i18n.active_language() == "en"  # the open windows do not change
        assert messages == ["Deutsch (beta) will be used the next time you start the app."]

        window.language_actions["en"].trigger()
        assert i18n.saved_language() == "en"
        assert len(messages) == 1
    finally:
        window.close()


def test_the_saved_language_is_used_at_the_start(language, monkeypatch):
    monkeypatch.delenv(i18n.LANGUAGE_VARIABLE)
    i18n.save_language("es")
    assert language(None) == "es"
    assert i18n.tr("File") == "Archivo"
    monkeypatch.setenv(i18n.LANGUAGE_VARIABLE, "de")
    assert language(None) == "de"
    assert i18n.tr("File") == "Datei"
    i18n.save_language("xx")  # a language of a later version
    monkeypatch.delenv(i18n.LANGUAGE_VARIABLE)
    assert language(None) == "en"
    assert i18n.tr("File") == "File"


def test_report_wrong_wording_starts_the_bug_report(language):
    language("de")
    window = MainWindow(theme=None)
    try:
        window.report_wording_action.trigger()
        dialog = window._bug_report_dialog
        assert isinstance(dialog, BugReportDialog)
        assert dialog.title_edit.text() == "Wrong wording (de): "
        assert dialog.details_edit.toPlainText().startswith("Fenster oder Menü:")
        assert window._build_bug_report_context()["environment"]["language"] == "de"

        dialog.details_edit.setPlainText("my own text")
        window.report_wrong_wording()
        assert dialog.details_edit.toPlainText() == "my own text"
        dialog.close()
    finally:
        window.close()


def test_reset_all_keeps_the_language(language):
    language("de")
    i18n.save_language("de")
    window = MainWindow(theme=None)
    try:
        window.reset_all()
        _flush()
        assert i18n.saved_language() == "de"
        assert window.language_actions["de"].isChecked()
    finally:
        window.close()


def test_the_date_format_of_saved_times_does_not_follow_the_language(language):
    stamp = datetime(2024, 5, 10, 6, 30)
    for code in TRANSLATED:
        language(code)
        assert f"{stamp:%Y-%m-%d %H:%M}" == "2024-05-10 06:30"
