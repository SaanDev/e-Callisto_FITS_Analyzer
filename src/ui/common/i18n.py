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

``tr()`` returns a :class:`Shown`, a string that remembers its English text and
the values put into it. ``live_language.py`` uses that to change the open
windows when another language is chosen. Text put together with an f-string or
``join`` forgets it: use :func:`joined` or :func:`filled` for text that stays on
the screen.
"""

from __future__ import annotations

import os
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from string import Formatter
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

# ------------------------------------------------- what shown text was made from

#: How many texts are remembered for one template. A readout that follows the
#: mouse makes a new text for every move; the older ones are no longer shown.
_KEPT_PER_TEMPLATE = 1000

_lock = threading.RLock()
#: Shown text -> the ways it was made, the latest last.
_origins: dict[str, list["Origin"]] = {}
_recent: dict[object, "OrderedDict[str, None]"] = {}
#: Results of tr() in the active language.
_fixed: dict[tuple[str, str | None, str], "Shown"] = {}


@dataclass(eq=False, slots=True)
class Origin:
    """How to make a shown text again in another language."""

    remake: Callable[[], str]
    #: Module that asked for the text; it settles which of two equal texts is meant.
    module: str
    language: str
    source: object
    #: The text was put into a longer one, so it is probably not what a widget shows.
    part: bool = False


def _text(value: str) -> str:
    """The plain string of a :class:`Shown`."""
    return str.__str__(value)


class Shown(str):
    """Text in the language of the windows that can be made again in another one."""

    origin: Origin

    def __str__(self) -> str:
        """``str(text)``, ``f"{text}"`` and ``html.escape(text)`` keep the memory."""
        return self

    def __reduce__(self):
        """A copy or a pickled text is a plain string."""
        return str, (_text(self),)

    def format(self, *args, **values) -> str:
        text = str.format(self, *args, **values)
        if args or not hasattr(self, "origin"):
            return text
        fields = {}
        for _literal, name, spec, conversion in Formatter().parse(self):
            if name is not None:
                value, _key = Formatter().get_field(name, args, values)
                # The text of the value, not the value: an exception would keep
                # its frames, and an image its pixels, for as long as this lives.
                kept = value if isinstance(value, Shown) else Formatter().convert_field(value, conversion)
                fields[name, spec, conversion] = kept if isinstance(kept, Shown) else format(kept, spec or "")
        _mark_parts(fields.values())
        return _remember(text, lambda: _fill(made_again(self), fields), self.origin.module, _text(self))

    def __add__(self, other: str) -> str:
        return _join("", (self, other), self.origin.module) if hasattr(self, "origin") else _text(self) + other

    def __radd__(self, other: str) -> str:
        return _join("", (other, self), self.origin.module) if hasattr(self, "origin") else other + _text(self)

    def _changed(self, name: str, *args) -> str:
        text = getattr(str, name)(self, *args)
        if not hasattr(self, "origin"):
            return text
        return _remember(text, lambda: getattr(made_again(self), name)(*args), self.origin.module, (_text(self), name))

    def upper(self) -> str:
        return self._changed("upper")

    def lower(self) -> str:
        return self._changed("lower")

    def capitalize(self) -> str:
        return self._changed("capitalize")

    def strip(self, *args) -> str:
        return self._changed("strip", *args)

    def rstrip(self, *args) -> str:
        return self._changed("rstrip", *args)

    def replace(self, *args) -> str:
        return self._changed("replace", *args)

    def _pieces(self, name: str, *args) -> list[str]:
        pieces = getattr(str, name)(self, *args)
        if not hasattr(self, "origin"):
            return pieces
        return [_piece(self, piece, name, args, index) for index, piece in enumerate(pieces)]

    def split(self, *args) -> list[str]:
        return self._pieces("split", *args)

    def splitlines(self, *args) -> list[str]:
        return self._pieces("splitlines", *args)


def _piece(text: Shown, piece: str, name: str, args: tuple, index: int) -> Shown:
    def remake() -> str:
        pieces = getattr(made_again(text), name)(*args)
        return pieces[index] if index < len(pieces) else ""

    return _remember(piece, remake, text.origin.module, name)


def _fill(template: Shown, fields: dict) -> Shown:
    """Put the kept values of a text into its template in the new language."""
    fields = {field: made_again(value) for field, value in fields.items()}
    parts = []
    for literal, name, spec, conversion in Formatter().parse(template):
        parts.append(literal)
        if name is not None:
            parts.append(fields[name, spec, conversion])
    return _remember("".join(parts), lambda: _fill(made_again(template), fields), template.origin.module, _text(template))


def _mark_parts(parts: Iterable[str]) -> None:
    for part in parts:
        if hasattr(part, "origin"):
            part.origin.part = True


def _join(separator: str, parts: Iterable[str], module: str) -> Shown:
    parts = tuple(parts)
    if len(parts) > 1:
        _mark_parts(parts)
    return _remember(
        separator.join(parts), lambda: _join(separator, map(made_again, parts), module), module, "joined"
    )


def _remember(
    text: str, remake: Callable[[], str], module: str, template: object = None, source: object = None
) -> Shown:
    """Return ``text`` as :class:`Shown`. ``template`` limits how many texts of one kind are kept."""
    shown = Shown(text)
    source = template if source is None else source
    shown.origin = Origin(remake, module, _active_language, source)
    text = _text(text)
    with _lock:
        ways = _origins.setdefault(text, [])
        same = (module, _active_language, source)
        ways[:] = [way for way in ways if (way.module, way.language, way.source) != same] + [shown.origin]
        if template is not None:
            recent = _recent.setdefault((module, template), OrderedDict())
            recent[text] = None
            recent.move_to_end(text)
            if len(recent) > _KEPT_PER_TEMPLATE:
                _origins.pop(recent.popitem(last=False)[0], None)
    return shown


def _caller() -> str:
    return sys._getframe(2).f_globals.get("__name__", "")


def _translated(text: str, note: str | None, module: str) -> Shown:
    key = (text, note, module)
    shown = _fixed.get(key)
    if shown is None:
        shown = _remember(
            QCoreApplication.translate("", text, note), lambda: _translated(text, note, module), module, source=(text, note)
        )
        _fixed[key] = shown
    return shown


def tr(text: str, note: str | None = None) -> str:
    """Return ``text`` in the language of the windows.

    ``note`` tells apart two uses of one English word that need different
    translations, for example "Open" on a button and as a state.
    """
    return _translated(text, note, _caller())


def joined(separator: str, parts: Iterable[str]) -> str:
    """``separator.join(parts)`` that follows the language; plain parts, such as names, stay."""
    return _join(separator, parts, _caller())


def filled(template: str, **values) -> str:
    """``template.format(**values)`` for a template without words, such as ``"<b>{title}</b>: {value}"``."""
    return _plain(template, _caller()).format(**values)


def _plain(text: str, module: str) -> Shown:
    return _remember(text, lambda: _plain(text, module), module, "plain")


def remade(text: str, remake: Callable[[], str], kind: str = "") -> str:
    """``text`` that ``remake()``, which ends with ``remade()`` too, makes again in another language.

    ``remake`` must not hold a window or data.
    """
    return _remember(text, remake, _caller(), ("remade", kind))


def made_again(value: str) -> str:
    """A part of a text in the active language. Only text from ``tr()`` changes."""
    return value.origin.remake() if isinstance(value, Shown) and hasattr(value, "origin") else value


def recalled(text: str) -> str:
    """``text`` read back from a widget, with its memory, to put more text to it."""
    with _lock:
        ways = _origins.get(text)
        if not ways:
            return text
        shown = Shown(text)
        shown.origin = ways[-1]
    return shown


def shown_again(text: str, modules: Iterable[str] = ()) -> str | None:
    """``text`` read back from a widget, in the active language; ``None`` when it did not come from ``tr()``.

    ``modules`` are those of the widget and of the widgets around it, the nearest first.
    """
    with _lock:
        ways = list(_origins.get(text, ()))
    if not ways:
        return None
    ways.sort(key=lambda way: not way.part)
    for module in modules:
        near = [way for way in ways if way.module == module]
        if near:
            return near[-1].remake()
    return ways[-1].remake()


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
    """The language chosen in the View menu."""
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

    At the start it is called before any window is built; ``switch_language()``
    in ``live_language.py`` changes the windows that are open. Without ``code``
    it follows ``E_CALLISTO_LANGUAGE``, then the saved choice.
    """
    global _active_language

    for translator in _translators:
        app.removeTranslator(translator)
    _translators.clear()
    _fixed.clear()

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
