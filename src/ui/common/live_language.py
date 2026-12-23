"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Changes the language of the windows that are open.

:func:`switch_language` reads every text on the screen, asks ``i18n`` what it was
made from, and puts the same text back in the new language. The windows stay
open with their data, selections and unsaved work. No signal is sent while the
text changes, so nothing is recalculated or marked as changed.

What Qt does not hold needs a little help:

* a hint drawn in an empty matplotlib figure is marked with ``gid=HINT``; all
  other words in plots stay in English;
* ``live_texts()`` of a widget returns pairs of a shown text and the function
  that sets it;
* ``language_changed()`` of a widget, or of an object that belongs to one, is
  called at the end, for text that is worked out again and for sizes that depend
  on the text.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QGroupBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QSpinBox,
    QStatusBar,
    QTabBar,
    QTableWidget,
    QTextBrowser,
    QTextEdit,
    QTreeWidget,
    QWidget,
)
from shiboken6 import getCppPointer

from src.ui.common import i18n

LOGGER = logging.getLogger(__name__)

#: Set on a widget whose words are names.
KEEPS_TEXT = "keepsText"
#: Set on a table to the number of the column that holds names.
KEEPS_COLUMN = "keepsColumn"

#: ``ax.text(..., tr("No data."), gid=HINT)`` marks a hint that follows the language.
HINT = "live-language-hint"

Place = tuple[str, Callable[[str], object]]

#: Qt's own arrows beside many tabs. It names them for screen readers only when it makes them.
_TAB_ARROWS = {"ScrollLeftButton": "Scroll Left", "ScrollRightButton": "Scroll Right"}

#: Holds the texts that the last switch put on a widget. Two English words can
#: share a translation; with these, switching back finds the right one again.
_PUT_HERE = "liveLanguageTexts"


class _PutHere:
    def __init__(self) -> None:
        self.texts: dict[str, str] = {}


def keep_text(*widgets: QWidget) -> None:
    """Never translate the items or the text of these widgets.

    They hold names: those that somebody typed, or colormaps, of which "Custom"
    is one.
    """
    for widget in widgets:
        widget.setProperty(KEEPS_TEXT, True)


def keep_column(table: QTableWidget, column: int) -> None:
    """The same for one column of a table; its heading and tooltips still follow the language."""
    table.setProperty(KEEPS_COLUMN, column)


def _still(read: Callable[[], str], old: str, put: Callable[[str], object]) -> Callable[[str], None]:
    """Set a text only if it did not follow another one, as the tooltip of an action follows its name."""

    def apply(new: str) -> None:
        if read() == old:
            put(new)

    return apply


def _action_places(action: QAction) -> Iterator[Place]:
    yield action.text(), action.setText
    for read, put in (
        (action.toolTip, action.setToolTip),
        (action.iconText, action.setIconText),
        (action.statusTip, action.setStatusTip),
        (action.whatsThis, action.setWhatsThis),
    ):
        yield read(), _still(read, read(), put)


def _tree_items(tree: QTreeWidget):
    waiting = [tree.topLevelItem(index) for index in range(tree.topLevelItemCount())]
    while waiting:
        item = waiting.pop()
        yield item
        waiting.extend(item.child(index) for index in range(item.childCount()))


def _item_places(widget: QWidget) -> Iterator[Place]:
    if isinstance(widget, QTableWidget):
        rows, columns = range(widget.rowCount()), range(widget.columnCount())
        items = [widget.horizontalHeaderItem(column) for column in columns]
        items += [widget.verticalHeaderItem(row) for row in rows]
        names = widget.property(KEEPS_COLUMN)
        for item in (widget.item(row, column) for row in rows for column in columns):
            if item is not None:
                if names is None or item.column() != names:
                    yield item.text(), item.setText
                yield item.toolTip(), item.setToolTip
    elif isinstance(widget, QListWidget):
        items = [widget.item(row) for row in range(widget.count())]
    else:
        items = []
        for item in (widget.headerItem(), *_tree_items(widget)):
            for column in range(widget.columnCount()):
                yield item.text(column), lambda new, i=item, c=column: i.setText(c, new)
                yield item.toolTip(column), lambda new, i=item, c=column: i.setToolTip(c, new)
    for item in items:
        if item is not None:
            yield item.text(), item.setText
            yield item.toolTip(), item.setToolTip


def _show_message(bar: QStatusBar) -> Callable[[str], None]:
    """Show a message again for the time that it had left."""

    def show(text: str) -> None:
        timers = bar.findChildren(QTimer, options=Qt.FindChildOption.FindDirectChildrenOnly)
        left = max((timer.remainingTime() for timer in timers if timer.isActive()), default=0)
        bar.showMessage(text, max(0, left))

    return show


def _set_document(edit: QPlainTextEdit | QTextEdit) -> Callable[[str], None]:
    def put(text: str) -> None:
        position = edit.verticalScrollBar().value()
        edit.setPlainText(text)
        edit.verticalScrollBar().setValue(position)

    return put


def _places(widget: QWidget) -> Iterator[Place]:
    """Every text of one widget and the way to set it."""
    yield widget.windowTitle(), widget.setWindowTitle
    yield widget.toolTip(), widget.setToolTip
    yield widget.statusTip(), widget.setStatusTip
    yield widget.whatsThis(), widget.setWhatsThis
    yield widget.accessibleName(), widget.setAccessibleName
    yield widget.accessibleDescription(), widget.setAccessibleDescription
    if hasattr(widget, "live_texts"):
        yield from widget.live_texts()
    yield from _hint_places(widget)

    names = bool(widget.property(KEEPS_TEXT))
    if isinstance(widget, (QLabel, QAbstractButton)):
        if not names:
            yield widget.text(), widget.setText
    elif isinstance(widget, (QGroupBox, QMenu)):
        yield widget.title(), widget.setTitle
    elif isinstance(widget, QComboBox):
        yield widget.placeholderText(), widget.setPlaceholderText
        for index in range(widget.count()):
            if not names:
                yield widget.itemText(index), lambda new, i=index: widget.setItemText(i, new)
            tip = widget.itemData(index, Qt.ItemDataRole.ToolTipRole)
            if tip:
                yield str(tip), lambda new, i=index: widget.setItemData(i, new, Qt.ItemDataRole.ToolTipRole)
    elif isinstance(widget, QLineEdit):
        yield widget.placeholderText(), widget.setPlaceholderText
        if widget.isReadOnly() and not names:
            yield widget.text(), widget.setText
    elif isinstance(widget, QAbstractSpinBox):
        yield widget.specialValueText(), widget.setSpecialValueText
        if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            yield widget.prefix(), widget.setPrefix
            yield widget.suffix(), widget.setSuffix
    elif isinstance(widget, (QPlainTextEdit, QTextEdit)):
        yield widget.placeholderText(), widget.setPlaceholderText
        if widget.isReadOnly() and not isinstance(widget, QTextBrowser) and not names:
            yield widget.toPlainText(), _set_document(widget)
    elif isinstance(widget, QTabBar):
        for index in range(widget.count()):
            if not names:
                yield widget.tabText(index), lambda new, i=index: widget.setTabText(i, new)
            yield widget.tabToolTip(index), lambda new, i=index: widget.setTabToolTip(i, new)
    elif isinstance(widget, (QTableWidget, QListWidget, QTreeWidget)):
        if not names:
            yield from _item_places(widget)
    elif isinstance(widget, QProgressBar):
        yield widget.format(), widget.setFormat
    elif isinstance(widget, QStatusBar):
        yield widget.currentMessage(), _show_message(widget)


def _hint_places(canvas: QWidget) -> Iterator[Place]:
    if not hasattr(canvas, "draw_idle"):
        return
    for axes in canvas.figure.axes:
        for artist in axes.texts:
            if artist.get_gid() == HINT:
                yield artist.get_text(), lambda new, a=artist: (a.set_text(new), canvas.draw_idle())


def _modules(widget: QWidget) -> tuple[str, ...]:
    """The modules of the widget and of the widgets around it, the nearest first."""
    found: dict[str, None] = {}
    node: QWidget | None = widget
    while node is not None:
        for kind in type(node).__mro__:
            if kind.__module__.startswith("src."):
                found[kind.__module__] = None
        node = node.parentWidget()
    return tuple(found)


def _fit_again(combo: QComboBox) -> None:
    """A combo box keeps the width of its first items unless its policy is set anew."""
    policy = combo.sizeAdjustPolicy()
    if policy == QComboBox.SizeAdjustPolicy.AdjustToContentsOnFirstShow:
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        combo.setSizeAdjustPolicy(policy)


def switch_language(app: QCoreApplication, code: str) -> str:
    """Show all windows of the app in ``code`` and return the language that they are in now."""
    widgets = QApplication.allWidgets()
    found: list[tuple[QObject, str, Callable[[str], object], tuple[str, ...]]] = []
    actions: dict[int, None] = {}
    for widget in widgets:
        modules = _modules(widget)
        found += [(widget, text, put, modules) for text, put in _places(widget) if text]
        children = [child for child in widget.children() if isinstance(child, QAction)]
        for action in (*widget.actions(), *children):
            pointer = getCppPointer(action)[0]
            if pointer not in actions:
                actions[pointer] = None
                found += [(action, text, put, modules) for text, put in _action_places(action) if text]

    code = i18n.install_language(app, code)
    # Qt changes its own words (Save, Cancel) now, so that ours are set after it.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.LanguageChange.value)

    earlier: dict[int, _PutHere | None] = {}
    now: dict[int, _PutHere] = {}
    for owner, text, put, modules in found:
        key = getCppPointer(owner)[0]
        if key not in earlier:
            earlier[key], now[key] = owner.property(_PUT_HERE), _PutHere()
            owner.setProperty(_PUT_HERE, now[key])
        before = earlier[key].texts.get(text) if earlier[key] is not None else None
        new = i18n.shown_again(text, modules) if before is None else i18n.made_again(before)
        if new is None:
            continue
        now[key].texts[str.__str__(new)] = new
        blocker = QSignalBlocker(owner) if isinstance(owner, QWidget) else None
        try:
            put(new)
        except Exception:
            LOGGER.exception("event=language_text_failed widget=%s", type(owner).__name__)
        finally:
            if blocker is not None:
                blocker.unblock()
    for widget in widgets:
        if isinstance(widget, QComboBox):
            _fit_again(widget)
        elif widget.objectName() in _TAB_ARROWS:
            widget.setAccessibleName(QCoreApplication.translate("QTabBar", _TAB_ARROWS[widget.objectName()]))
    helpers = [child for widget in widgets for child in widget.children() if not isinstance(child, QWidget)]
    for thing in (*widgets, *helpers):
        if hasattr(thing, "language_changed"):
            try:
                thing.language_changed()
            except Exception:
                LOGGER.exception("event=language_changed_failed widget=%s", type(thing).__name__)
    return code
