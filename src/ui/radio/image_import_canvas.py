"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The picture in the image import window.

Shows the picture with what was found in it: the plot areas, whose edges can be
dragged, the tick marks and the points whose values are typed. The wheel zooms,
a drag beside the edges moves the picture, a double click shows all of it.

Positions are pixel centres, as in ``image_spectrum.py``. A pixel fills one unit
of the scene, so its centre lies half a unit further on.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView

from src.backend.radio.image_spectrum import Box

KIND_BAND = "band"
KIND_EXCLUDED = "excluded"
KIND_BAR = "bar"

AXIS_TIME = "time"
AXIS_FREQUENCY = "frequency"
AXIS_BAR = "bar"

COLOURS = {
    KIND_BAND: QColor("#22d3ee"),
    KIND_EXCLUDED: QColor("#ff5c5c"),
    KIND_BAR: QColor("#e879f9"),
    AXIS_TIME: QColor("#ffb020"),
    AXIS_FREQUENCY: QColor("#4ade80"),
}
_GRAB_PX = 7
_MODE_NONE, MODE_DRAW, MODE_POINT = "", "draw", "point"


@dataclass(frozen=True)
class Region:
    """A box on the picture. Only those with ``movable`` edges can be dragged."""

    kind: str
    index: int
    box: Box
    label: str = ""
    active: bool = True


@dataclass(frozen=True)
class Marker:
    """A tick mark on the edge of ``box``; ``name`` is set for points with a typed value."""

    axis: str
    pixel: float
    box: Box
    text: str = ""
    name: str = ""
    vertical_bar: bool = True


class ImageCanvas(QGraphicsView):
    # Kind, number and new box after an edge was dragged.
    boxEdited = Signal(str, int, object)
    boxDrawn = Signal(object)
    pointPicked = Signal(float, float)
    # Escape or a right click ended drawing or picking.
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self._pixmap = self.scene().addPixmap(QPixmap())
        self._pixmap.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setBackgroundBrush(QColor("#20262e"))
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # A graphics view takes every drag for its items; a dropped picture is for the window.
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)
        self._size = (0, 0)
        self._regions: list[Region] = []
        self._markers: list[Marker] = []
        self._hint = ""
        self._mode = _MODE_NONE
        self._fitted = True
        self._grabbed: tuple[Region, str] | None = None
        self._draw_from: QPointF | None = None
        self._draw_to: QPointF | None = None
        self._pan_from: QPoint | None = None

    # ---- content
    def set_image(self, rgb: np.ndarray | None) -> None:
        if rgb is None:
            self._pixmap.setPixmap(QPixmap())
            self._size = (0, 0)
        else:
            rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
            height, width = rgb.shape[:2]
            picture = QImage(rgb.data, width, height, 3 * width, QImage.Format.Format_RGB888)
            # The pixmap keeps its own copy, so the array may go.
            self._pixmap.setPixmap(QPixmap.fromImage(picture.copy()))
            self._size = (width, height)
        self.scene().setSceneRect(QRectF(0, 0, max(1, self._size[0]), max(1, self._size[1])))
        self.show_all()

    def set_overlay(self, regions: list[Region], markers: list[Marker]) -> None:
        self._regions, self._markers = list(regions), list(markers)
        self.viewport().update()

    def set_hint(self, text: str) -> None:
        """Text shown while there is no picture."""
        self._hint = text
        self.viewport().update()

    def live_texts(self):
        yield self._hint, self.set_hint

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._draw_from = self._draw_to = self._grabbed = None
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if mode else Qt.CursorShape.ArrowCursor)
        self.viewport().update()

    # ---- view
    def show_all(self) -> None:
        self._fitted = True
        self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        if self._fitted:
            self.show_all()

    def wheelEvent(self, event) -> None:  # noqa: N802
        if not self._size[0] or not event.angleDelta().y():
            event.ignore()
            return
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        scale = self.transform().m11() * factor
        if factor < 1.0 and self._fitted:
            return
        if scale <= 40.0:
            self._fitted = False
            self.scale(factor, factor)
        # Single pixels are easier to tell apart unsmoothed.
        smooth = self.transform().m11() < 2.0
        self._pixmap.setTransformationMode(
            Qt.TransformationMode.SmoothTransformation if smooth else Qt.TransformationMode.FastTransformation
        )
        shown = self.mapToScene(self.viewport().rect()).boundingRect()
        if factor < 1.0 and shown.contains(self.scene().sceneRect()):
            self.show_all()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self._mode:
            self.mousePressEvent(event)
        else:
            self.show_all()

    # ---- mouse
    def _pixel(self, position) -> QPointF:
        return self.mapToScene(position.toPoint())

    def _edge_at(self, position) -> tuple[Region, str] | None:
        """The box and its sides (such as ``"lt"``) under the pointer, the active one first."""
        point = QPointF(position)
        for region in sorted(self._regions, key=lambda r: not r.active):
            area = self._on_screen(region.box)
            if not area.adjusted(-_GRAB_PX, -_GRAB_PX, _GRAB_PX, _GRAB_PX).contains(point):
                continue
            sides = ""
            for side, distance in (
                ("l", point.x() - area.left()),
                ("r", point.x() - area.right()),
                ("t", point.y() - area.top()),
                ("b", point.y() - area.bottom()),
            ):
                if abs(distance) <= _GRAB_PX:
                    sides += side
            if sides:
                return region, sides
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self._size[0]:
            return
        if event.button() == Qt.MouseButton.RightButton and self._mode:
            self.cancelled.emit()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        at = self._pixel(event.position())
        if self._mode == MODE_POINT:
            width, height = self._size
            self.pointPicked.emit(
                float(np.clip(at.x() - 0.5, 0.0, width - 1.0)), float(np.clip(at.y() - 0.5, 0.0, height - 1.0))
            )
        elif self._mode == MODE_DRAW:
            self._draw_from = self._draw_to = at
        else:
            self._grabbed = self._edge_at(event.position())
            if self._grabbed is None:
                self._pan_from = event.position().toPoint()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not self._size[0]:
            return
        if self._draw_from is not None:
            self._draw_to = self._pixel(event.position())
            self.viewport().update()
        elif self._grabbed is not None:
            region, sides = self._grabbed
            box = self._dragged(region.box, sides, self._pixel(event.position()))
            moved = Region(region.kind, region.index, box, region.label, region.active)
            self._regions = [moved if r is region else r for r in self._regions]
            self._grabbed = (moved, sides)
            self.viewport().update()
        elif self._pan_from is not None:
            now = event.position().toPoint()
            step = now - self._pan_from
            self._pan_from = now
            for bar, change in ((self.horizontalScrollBar(), step.x()), (self.verticalScrollBar(), step.y())):
                bar.setValue(bar.value() - change)
        elif not self._mode:
            found = self._edge_at(event.position())
            shape = Qt.CursorShape.ArrowCursor
            if found is not None:
                sides = found[1]
                if len(sides) > 1:
                    diagonal = sides in ("lt", "rb")
                    shape = Qt.CursorShape.SizeFDiagCursor if diagonal else Qt.CursorShape.SizeBDiagCursor
                else:
                    shape = Qt.CursorShape.SizeHorCursor if sides in "lr" else Qt.CursorShape.SizeVerCursor
            self.viewport().setCursor(shape)

    def _dragged(self, box: Box, sides: str, at: QPointF) -> Box:
        width, height = self._size
        x, y = int(round(at.x())), int(round(at.y()))
        x0, y0, x1, y1 = box.x0, box.y0, box.x1, box.y1
        if "l" in sides:
            x0 = int(np.clip(x, 0, x1 - 4))
        if "r" in sides:
            x1 = int(np.clip(x, x0 + 4, width))
        if "t" in sides:
            y0 = int(np.clip(y, 0, y1 - 4))
        if "b" in sides:
            y1 = int(np.clip(y, y0 + 4, height))
        return Box(x0, y0, x1, y1)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._pan_from = None
        if self._draw_from is not None:
            box = self._drawn_box()
            self._draw_from = self._draw_to = None
            self.viewport().update()
            if box.width >= 4 and box.height >= 4:
                self.boxDrawn.emit(box)
        elif self._grabbed is not None:
            region = self._grabbed[0]
            self._grabbed = None
            self.boxEdited.emit(region.kind, region.index, region.box)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self._mode:
            self.cancelled.emit()
            return
        super().keyPressEvent(event)

    def _drawn_box(self) -> Box:
        a, b = self._draw_from, self._draw_to
        return Box(
            int(round(min(a.x(), b.x()))),
            int(round(min(a.y(), b.y()))),
            int(round(max(a.x(), b.x()))),
            int(round(max(a.y(), b.y()))),
        ).clipped(*self._size)

    # ---- drawing
    def _on_screen(self, box: Box) -> QRectF:
        return QRectF(
            QPointF(self.mapFromScene(QPointF(box.x0, box.y0))), QPointF(self.mapFromScene(QPointF(box.x1, box.y1)))
        )

    def drawForeground(self, painter: QPainter, _rect) -> None:  # noqa: N802
        painter.save()
        painter.resetTransform()
        if not self._size[0]:
            painter.setPen(QColor("#c5cfdb"))
            painter.drawText(
                self.viewport().rect().adjusted(24, 24, -24, -24),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._hint,
            )
            painter.restore()
            return
        for region in self._regions:
            self._draw_region(painter, region)
        # The typed points first: a tick value that would cover another text is left out.
        taken: list[QRectF] = []
        for marker in sorted(self._markers, key=lambda m: not m.name):
            self._draw_marker(painter, marker, taken)
        if self._draw_from is not None:
            self._outline(painter, self._on_screen(self._drawn_box()), QColor("#ffffff"), 1.5)
        painter.restore()

    @staticmethod
    def _outline(painter: QPainter, area: QRectF, colour: QColor, width: float) -> None:
        # Dark under light, so that the line shows on every picture.
        painter.setPen(QPen(QColor(0, 0, 0, 200), width + 2.0))
        painter.drawRect(area)
        painter.setPen(QPen(colour, width))
        painter.drawRect(area)

    def _draw_region(self, painter: QPainter, region: Region) -> None:
        area = self._on_screen(region.box)
        colour = COLOURS[region.kind]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if region.kind == KIND_EXCLUDED:
            painter.fillRect(area, QColor(colour.red(), colour.green(), colour.blue(), 90))
        self._outline(painter, area, colour, 2.0 if region.active else 1.0)
        if region.label:
            self._text(painter, area.topLeft() + QPointF(6, 18), region.label, colour)

    def _draw_marker(self, painter: QPainter, marker: Marker, taken: list[QRectF]) -> None:
        colour = COLOURS[KIND_BAR if marker.axis == AXIS_BAR else marker.axis]
        area = self._on_screen(marker.box)
        chosen = bool(marker.name)
        # The marks run into the plot, so that the printed labels stay readable.
        length, beyond = (14.0, 4.0) if chosen else (7.0, 2.0)
        words = " ".join(part for part in (marker.name, marker.text) if part)
        height = painter.fontMetrics().height()
        width = painter.fontMetrics().horizontalAdvance(words) + (4 if chosen else 0)
        if marker.axis == AXIS_TIME or (marker.axis == AXIS_BAR and not marker.vertical_bar):
            x = float(self.mapFromScene(QPointF(marker.pixel + 0.5, 0.0)).x())
            line = (QPointF(x, area.bottom() - length), QPointF(x, area.bottom() + beyond))
            left = max(4.0, x - 0.5 * width)
            place = QPointF(left, (area.top() if marker.axis == AXIS_BAR else area.bottom() - length) - 5)
        else:
            y = float(self.mapFromScene(QPointF(0.0, marker.pixel + 0.5)).y())
            line = (QPointF(area.left() - beyond, y), QPointF(area.left() + length, y))
            # Beside the edge of the plot and not on its line, where the picture may end too.
            place = QPointF(area.left() + length + 5, max(area.top() + height, min(y + 5, area.bottom() - 6)))
            if marker.axis == AXIS_BAR:
                place = QPointF(area.left() - beyond - width - 6, y + 5)
        for shade, thickness in ((QColor(0, 0, 0, 200), 4.5 if chosen else 3.0), (colour, 2.5 if chosen else 1.0)):
            painter.setPen(QPen(shade, thickness))
            painter.drawLine(*line)
        if not words:
            return
        covers = QRectF(place.x() - 3, place.y() - 0.8 * height, width + 6, height)
        if chosen or not any(covers.intersects(other) for other in taken):
            taken.append(covers)
            self._text(painter, place, words, colour, bold=chosen)

    @staticmethod
    def _text(painter: QPainter, place: QPointF, words: str, colour: QColor, *, bold: bool = True) -> None:
        font = QFont(painter.font())
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QColor(0, 0, 0, 220))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            painter.drawText(place + QPointF(dx, dy), words)
        painter.setPen(colour)
        painter.drawText(place, words)
        font.setBold(False)
        painter.setFont(font)
