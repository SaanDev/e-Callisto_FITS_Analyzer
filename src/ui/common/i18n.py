"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The language of the windows.

English text is written in the code, inside ``tr()``. The Spanish and German
text is in ``assets/translations``: edit the ``.ts`` files, then run
``python scripts/update_translations.py``.

Three rules keep the translations working:

* ``tr()`` takes plain text. Put values in afterwards,
  ``tr("Loaded {name}").format(name=name)``. An f-string is filled in before
  ``tr()`` sees it, so it matches no translation and silently stays English.
  Do not call ``tr()`` inside an f-string either: the text is not collected.
* A table built when a module is imported marks its text with
  ``QT_TRANSLATE_NOOP("", "...")`` and calls ``tr()`` when it is shown. Labels
  that come from ``src/backend`` are marked in ``backend_texts.py``.
* Never compare, save or parse text that is on the screen. Keep the value as
  item data.

Plot titles, axis labels, saved files, reports and logs stay in English.
"""

from __future__ import annotations

import os
from typing import NamedTuple

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QSettings, QTranslator

from src.core.paths import project_base_path
from src.version import APP_NAME, APP_ORG


class Language(NamedTuple):
    code: str
    #: The language's own name, so that it can be found from any language.
    name: str


DEFAULT_LANGUAGE = "en"
#: "beta" is removed once a fluent speaker has checked the translation.
LANGUAGES: tuple[Language, ...] = (
    Language("en", "English"),
    Language("es", "Español (beta)"),
    Language("de", "Deutsch (beta)"),
)
SETTINGS_KEY = "ui/language"
#: Overrides the saved choice, for tests and screen captures.
LANGUAGE_VARIABLE = "E_CALLISTO_LANGUAGE"

_active_language = DEFAULT_LANGUAGE
_translators: list[QTranslator] = []


def tr(text: str, note: str | None = None) -> str:
    """Return ``text`` in the language of the windows.

    ``note`` tells apart two uses of one English word that need different
    translations, for example "Open" on a button and as a state.
    """
    return QCoreApplication.translate("", text, note)


def english(text: str, note: str | None = None) -> str:
    """Return ``text`` unchanged.

    Text that is shown and also saved is built by a function with a parameter
    named ``tr``: the window passes :func:`tr`, the saved file ``english``. Keep
    that name, because only calls written ``tr("...")`` are collected.
    """
    return text


def plural(count: float, one: str, many: str) -> str:
    """Pick the form for ``count``; English, Spanish and German share the rule.

    ``plural(n, tr("{n} file"), tr("{n} files")).format(n=n)``
    """
    return one if count == 1 else many


def add_values(combo, values) -> None:
    """Fill a combo box with translated labels, each keeping its English value as data.

    ``values`` are marked with ``QT_TRANSLATE_NOOP("", ...)``. Read the choice
    with ``currentData()``: it is the same in every language, so code can compare
    it and a project can save it.
    """
    for value in values:
        combo.addItem(tr(value), value)


def select_value(combo, value: object) -> bool:
    """Select the item whose data is ``value``; leave the combo box alone if there is none."""
    index = combo.findData(value)
    if index < 0:
        return False
    combo.setCurrentIndex(index)
    return True


def _make_settings() -> QSettings:
    """The app's settings; tests replace this with a temporary file."""
    return QSettings(APP_ORG, APP_NAME)


def normalize_language(code: object) -> str:
    text = str(code or "").strip().lower()
    return text if any(text == language.code for language in LANGUAGES) else DEFAULT_LANGUAGE


def saved_language() -> str:
    """The language chosen in the View menu, used from the next start on."""
    return normalize_language(_make_settings().value(SETTINGS_KEY, DEFAULT_LANGUAGE))


def save_language(code: str) -> None:
    _make_settings().setValue(SETTINGS_KEY, normalize_language(code))


def active_language() -> str:
    """The language the windows are in now."""
    return _active_language


def translations_dir() -> str:
    return os.path.join(project_base_path(module_file=__file__), "assets", "translations")


def install_language(app: QCoreApplication, code: str | None = None) -> str:
    """Load the language of the windows and return its code.

    Call it before any window is built. Without ``code`` it follows
    ``E_CALLISTO_LANGUAGE``, then the saved choice.
    """
    global _active_language

    for translator in _translators:
        app.removeTranslator(translator)
    _translators.clear()

    if code is None:
        code = os.environ.get(LANGUAGE_VARIABLE, "").strip() or saved_language()
    code = normalize_language(code)
    _active_language = DEFAULT_LANGUAGE
    if code == DEFAULT_LANGUAGE:
        return code

    translator = QTranslator()
    if not translator.load(os.path.join(translations_dir(), f"app_{code}.qm")):
        return DEFAULT_LANGUAGE
    # Qt's own buttons (Save, Cancel, Yes). Without this file only they stay English.
    qt_translator = QTranslator()
    if qt_translator.load(f"qtbase_{code}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(qt_translator)
        _translators.append(qt_translator)
    app.installTranslator(translator)
    _translators.append(translator)
    _active_language = code
    return code
