"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Layouts that adapt to the window: rows that wrap and pages that scroll.

A ``QHBoxLayout`` of buttons sets the least width of its window: on a small or
portrait screen the window then opens wider than the screen, or squeezes its
controls. ``FlowLayout`` needs only the width of its widest item,
``ResponsiveRow`` stacks whole groups when they no longer fit side by side, and
``scroll_page`` keeps a tall page from setting the least height of its window.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QScrollArea,
    QSizePolicy,
    QToolBar,
    QToolButton,
    QWidget,
)


class FlowLayout(QLayout):
    """Left-to-right items that continue on the next line when they run out of width."""

    def __init__(self, parent: QWidget | None = None, *, spacing: int = 6):
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    # ---- QLayout interface
    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802 (Qt naming)
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._arrange(QRect(0, 0, int(width), 0), apply=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        """Everything on one line, which is what the row asks for when there is room."""
        width = height = 0
        shown = [item for item in self._items if not item.isEmpty()]
        for item in shown:
            hint = item.sizeHint()
            width += hint.width()
            height = max(height, hint.height())
        width += self.spacing() * max(0, len(shown) - 1)
        margins = self.contentsMargins()
        return QSize(width + margins.left() + margins.right(), height + margins.top() + margins.bottom())

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    # ---- placement
    def _arrange(self, rect: QRect, *, apply: bool) -> int:
        """Place the items in *rect* and return the height they take."""
        area = rect.marginsRemoved(self.contentsMargins())
        gap = self.spacing()
        rows: list[list[tuple[QLayoutItem, QSize]]] = [[]]
        used = 0
        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint().expandedTo(item.minimumSize())
            size.setWidth(min(size.width(), max(item.minimumSize().width(), area.width())))
            needed = size.width() + (gap if rows[-1] else 0)
            if rows[-1] and used + needed > area.width():
                rows.append([])
                used, needed = 0, size.width()
            rows[-1].append((item, size))
            used += needed

        y = area.y()
        for row in rows:
            if not row:
                continue
            row_height = max(size.height() for _item, size in row)
            x = area.x()
            for item, size in row:
                if apply:
                    top = y + (row_height - size.height()) // 2
                    item.setGeometry(QRect(QPoint(x, top), size))
                x += size.width() + gap
            y += row_height + gap
        margins = self.contentsMargins()
        bottom = y - gap if any(rows) else area.y()
        return bottom - rect.y() + margins.bottom()


def flow_row(*widgets: QWidget, spacing: int = 6, parent: QWidget | None = None) -> QWidget:
    """A widget holding *widgets* in one wrapping row."""
    row = QWidget(parent)
    layout = FlowLayout(row, spacing=spacing)
    for widget in widgets:
        layout.addWidget(widget)
    policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    policy.setHeightForWidth(True)
    row.setSizePolicy(policy)
    return row


def labelled(text: str, field: QWidget, parent: QWidget | None = None) -> QWidget:
    """A field with its label, which a wrapping row keeps on the same line."""
    pair = QWidget(parent)
    layout = QHBoxLayout(pair)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    label = QLabel(text, pair)
    label.setBuddy(field)
    layout.addWidget(label)
    layout.addWidget(field, 1)
    return pair


class ResponsiveRow(QWidget):
    """Groups side by side, or stacked once the widget is too narrow for them."""

    def __init__(self, groups: list[tuple[QWidget, int]], parent: QWidget | None = None, *, spacing: int = 6):
        super().__init__(parent)
        self._groups = list(groups)
        self._box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(spacing)
        # The layout would otherwise pin the row's least width to that of all
        # its groups together, and it could never become narrow enough to stack.
        self._box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        for widget, stretch in self._groups:
            self._box.addWidget(widget, stretch)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def is_stacked(self) -> bool:
        return self._box.direction() == QBoxLayout.Direction.TopToBottom

    def _hints(self) -> list[QSize]:
        return [widget.minimumSizeHint().expandedTo(widget.minimumSize()) for widget, _stretch in self._groups]

    def _side_by_side_width(self) -> int:
        return sum(hint.width() for hint in self._hints()) + self._box.spacing() * (len(self._groups) - 1)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt naming)
        hints = self._hints()
        heights = [hint.height() for hint in hints]
        stacked = self.is_stacked()
        height = sum(heights) + self._box.spacing() * (len(heights) - 1) if stacked else max(heights)
        return QSize(max(hint.width() for hint in hints), height)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._side_by_side_width(), self.minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._arrange()

    def language_changed(self) -> None:
        self._arrange()

    def _arrange(self) -> None:
        wanted = (
            QBoxLayout.Direction.TopToBottom
            if self.width() < self._side_by_side_width()
            else QBoxLayout.Direction.LeftToRight
        )
        if wanted != self._box.direction():
            self._box.setDirection(wanted)
            self.updateGeometry()


class WrappedLabel(QLabel):
    """A wrapping label that is always as tall as its text at the width it has.

    Qt works out the size hint of a wrapping label without knowing the width,
    and a layout that holds the label to that hint hides the last lines.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setWordWrap(True)

    def _fitted(self, hint: QSize) -> QSize:
        if self.testAttribute(Qt.WidgetAttribute.WA_Resized):
            hint.setHeight(self.heightForWidth(self.width()))
        return hint

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt naming)
        return self._fitted(super().sizeHint())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self._fitted(super().minimumSizeHint())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()


class ToolbarFitter(QObject):
    """Picks the largest icon size with which every item of a toolbar is visible."""

    def __init__(self, toolbar: QToolBar, *, sizes: tuple[int, ...]):
        super().__init__(toolbar)
        self._sizes = tuple(sorted(sizes, reverse=True))

    def eventFilter(self, toolbar, event) -> bool:  # noqa: N802 (Qt naming)
        if event.type() == QEvent.Type.Resize:
            self.fit(toolbar, event.size().width())
        return False

    def language_changed(self) -> None:
        toolbar = self.parent()
        self.fit(toolbar, toolbar.width())

    def fit(self, toolbar: QToolBar, width: int) -> None:
        current = toolbar.iconSize().width()
        icons = sum(
            1
            for action in toolbar.actions()
            if isinstance(toolbar.widgetForAction(action), QToolButton) and not action.icon().isNull()
        )
        full = toolbar.sizeHint().width()
        for size in self._sizes:
            if full + icons * (size - current) <= width or size == self._sizes[-1]:
                if size != current:
                    toolbar.setIconSize(QSize(size, size))
                return


def fit_plot_title(plot_item) -> None:
    """Let a pyqtgraph title shrink to its plot instead of widening the plot.

    pyqtgraph makes the full title the least width of the plot, so a long file
    name pushed the right side of the plot (the colour bar) out of the window.
    The font keeps its size; only the drawing is scaled while space is short.
    """
    label = plot_item.titleLabel
    place = label.resizeEvent

    def update_min() -> None:
        height = float(label.item.boundingRect().height())
        label.setMinimumWidth(0.0)
        label.setMinimumHeight(height)
        label._sizeHint = {
            Qt.SizeHint.MinimumSize: (0.0, height),
            Qt.SizeHint.PreferredSize: (0.0, height),
            Qt.SizeHint.MaximumSize: (-1, -1),
            Qt.SizeHint.MinimumDescent: (0, 0),
        }
        label.updateGeometry()

    def resize_event(event) -> None:
        natural = float(label.item.boundingRect().width())
        room = float(label.rect().width())
        label.item.setScale(max(0.5, min(1.0, room / natural)) if natural > 0 and room > 0 else 1.0)
        place(event)

    label.updateMin = update_min
    label.resizeEvent = resize_event
    update_min()


def scroll_page(content: QWidget, parent: QWidget | None = None) -> QScrollArea:
    """*content* in a frameless area that scrolls when it is taller than its window."""
    area = QScrollArea(parent)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(content)
    return area
