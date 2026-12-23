"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Spanish and German windows (src/ui/common/i18n.py, assets/translations).

The first half reads the source code, so that later features cannot forget a
translation. The second half opens the windows in every language.
"""

from __future__ import annotations

import ast
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6.QtCore import QTranslator

from src.backend.common.event_figure import PANEL_LABELS, SIZE_PRESETS
from src.backend.gcs.shock_model import SHOCK_MODEL_LABELS
from src.backend.radio.batch_processing import _BACKGROUND_METHOD_LABELS
from src.backend.solar.calibration_levels import LEVEL_OPTIONS
from src.backend.solar.data_products import JP2_MAX_PX_LABELS, PRODUCT_LABELS
from src.backend.solar.helioviewer_jp2 import QUICKLOOK_NOTE
from src.backend.solar.pfss_magnetograms import SOURCE_DESCRIPTIONS as MAGNETOGRAM_DESCRIPTIONS
from src.backend.solar.pfss_magnetograms import SOURCE_LABELS as MAGNETOGRAM_LABELS
from src.backend.solar.pfss_model import SEED_MODE_LABELS
from src.backend.space_weather.event_catalogs import SOURCE_LABELS as EVENT_SOURCE_LABELS
from src.backend.space_weather.goes_overlay import GOES_OVERLAY_CHANNEL_LABELS
from src.ui.app.main_window import MainWindow
from src.ui.common import i18n
from src.ui.common.backend_texts import match_message
from src.ui.help.bug_report_dialog import BugReportDialog
from src.ui.solar.solar_data_analysis_window import DEROTATION_MODE_LABELS
from tests.helpers.ui_language import ROOT, TRANSLATED, WINDOWS, close_window, flush, window_texts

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
    flush(3)
    texts = list(window_texts(window))
    close_window(window)

    assert texts[0][1]
    assert [entry for entry in texts if entry[1] in english] == []
    assert [entry for entry in texts if re.search(r"\{\w+[^}]*\}", entry[1])] == []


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
        flush()
        assert i18n.saved_language() == "de"
        assert window.language_actions["de"].isChecked()
    finally:
        window.close()
