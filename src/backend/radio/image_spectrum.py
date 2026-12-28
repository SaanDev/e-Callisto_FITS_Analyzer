"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

A dynamic spectrum read from a picture of its plot.

Older observations often survive only as a PNG or GIF. This module turns such
a picture into data with a time and a frequency axis and writes them as a FITS
file, which the rest of the program opens like any other. The parts:

* finding the plot area, the tick marks and the colour bar in the picture;
* axes from two or more points whose values the user typed;
* intensity from the picture's own palette, its colour bar, a known colormap or
  its brightness;
* joining frequency bands that are drawn one above the other;
* the FITS file, marked as read from an image.

Positions are pixel centres: column 0 has its centre at 0.0, as in matplotlib's
``imshow``. A :class:`Box` is half open, so ``x1 - x0`` is its width in pixels.

An image holds less than the file it was drawn from. Times and frequencies come
back to about a pixel; intensities are an order from weak to strong, unless the
colour bar's values are known. :data:`IMAGE_SOURCE_KEY` marks the file so that
nothing downstream mistakes them for receiver digits.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from astropy.io import fits

from src.backend.radio.callisto_naming import parse_callisto_archive_filename

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp")

#: Header key that marks a file as read from an image. ``ORIGIN`` and
#: ``OBSERVAT`` are left alone: other readers identify their files by them.
IMAGE_SOURCE_KEY = "IMGDATA"
SETTINGS_EXTENSION = "IMGSET"
RELATIVE_UNIT = "Relative"
IMAGE_HAS_NO_DB = "This file was read from an image. The conversion to dB belongs to a receiver and cannot be used for it."
#: Relative intensities run from 0 to this, so that they survive an export to
#: whole numbers.
RELATIVE_MAXIMUM = 255.0
#: Colormap that draws a converted file in the colours of its picture.
IMAGE_CMAP = "From Image"

SCALE_LINEAR = "linear"
SCALE_LOG = "log"

COLOURS_PALETTE = "palette"
COLOURS_BAR = "bar"
COLOURS_MAP = "colormap"
COLOURS_BRIGHTNESS = "brightness"

#: The most rows a joined or logarithmic image is resampled to.
MAX_ROWS = 4096
MAX_IMAGE_PIXELS = 60_000_000
DAY_SECONDS = 86400.0

#: Contrast with the background (0-255) that counts as drawn.
_INK_CONTRAST = 60
#: Share of the colour scale that counts as its very end.
_END_OF_SCALE = 0.002


class ImageSpectrumError(ValueError):
    """The picture or the values given for it cannot make a spectrum."""


# --- The picture -----------------------------------------------------------


@dataclass(frozen=True)
class SourceImage:
    rgb: np.ndarray
    name: str
    sha256: str
    #: Palette indices and colours of GIF and palette PNG files.
    index: np.ndarray | None = None
    palette: np.ndarray | None = None
    lossy: bool = False
    path: str | None = None

    @property
    def width(self) -> int:
        return int(self.rgb.shape[1])

    @property
    def height(self) -> int:
        return int(self.rgb.shape[0])


@dataclass(frozen=True)
class Box:
    """Pixels ``x0 <= x < x1`` and ``y0 <= y < y1``."""

    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self) -> int:
        return max(0, self.x1 - self.x0)

    @property
    def height(self) -> int:
        return max(0, self.y1 - self.y0)

    @property
    def area(self) -> int:
        return self.width * self.height

    def clipped(self, width: int, height: int) -> "Box":
        x0, x1 = sorted((int(self.x0), int(self.x1)))
        y0, y1 = sorted((int(self.y0), int(self.y1)))
        return Box(max(0, x0), max(0, y0), min(int(width), x1), min(int(height), y1))

    def as_list(self) -> list[int]:
        return [int(self.x0), int(self.y0), int(self.x1), int(self.y1)]

    @classmethod
    def from_list(cls, values: Sequence[Any]) -> "Box":
        x0, y0, x1, y1 = (int(round(float(value))) for value in values)
        return cls(x0, y0, x1, y1)


def is_image_path(path: Any) -> bool:
    return str(path or "").lower().endswith(IMAGE_SUFFIXES)


def load_image(source: str | os.PathLike[str] | bytes, *, name: str | None = None) -> SourceImage:
    """Read a picture from a file or from the bytes of one."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    path = None
    if isinstance(source, (bytes, bytearray)):
        payload = bytes(source)
    else:
        path = str(source)
        payload = Path(path).read_bytes()
    try:
        with Image.open(io.BytesIO(payload)) as opened:
            if opened.width * opened.height > MAX_IMAGE_PIXELS:
                raise ImageSpectrumError(
                    f"The image is too large ({opened.width} x {opened.height} pixels)."
                )
            lossy = str(opened.format or "").upper() in {"JPEG", "MPO", "WEBP"}
            picture = ImageOps.exif_transpose(opened)
            picture.load()
            rgb, index, palette = _picture_arrays(picture)
    except ImageSpectrumError:
        raise
    except UnidentifiedImageError as exc:
        # Pillow's own text names an object in memory.
        raise ImageSpectrumError("The image could not be read: unknown image format") from exc
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise ImageSpectrumError(f"The image could not be read: {exc}") from exc
    if min(rgb.shape[:2]) < 16:
        raise ImageSpectrumError("The image is too small to hold a spectrum.")
    return SourceImage(
        rgb=rgb,
        name=str(name or (os.path.basename(path) if path else "image")),
        sha256=hashlib.sha256(payload).hexdigest(),
        index=index,
        palette=palette,
        lossy=lossy,
        path=path,
    )


def _picture_arrays(picture) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
    from PIL import Image

    index = palette = None
    if picture.mode == "P":
        colours = picture.getpalette("RGB")
        if colours:
            palette = np.asarray(colours, dtype=np.uint8).reshape(-1, 3)
            index = np.asarray(picture, dtype=np.uint8).copy()
    if picture.mode in ("I", "F") or picture.mode.startswith("I;16"):
        # 16-bit greyscale: keep the range that is used.
        values = np.asarray(picture, dtype=float)
        known = np.isfinite(values)
        grey = np.zeros(values.shape, dtype=np.uint8)
        if known.any() and np.ptp(values[known]) > 0.0:
            low, high = float(values[known].min()), float(values[known].max())
            grey[known] = np.round((values[known] - low) / (high - low) * 255.0).astype(np.uint8)
        return np.repeat(grey[:, :, None], 3, axis=2), None, None
    if "A" in picture.getbands() or "transparency" in picture.info:
        clear = Image.new("RGBA", picture.size, (255, 255, 255, 255))
        picture = Image.alpha_composite(clear, picture.convert("RGBA"))
    return np.asarray(picture.convert("RGB"), dtype=np.uint8).copy(), index, palette


# --- The plot area ---------------------------------------------------------


@dataclass(frozen=True)
class PlotArea:
    """A plot in the picture: its frame, and the part of it that holds data."""

    frame: Box
    data: Box


def background_colour(rgb: np.ndarray) -> np.ndarray:
    """The commonest colour along the edge of the picture."""
    rim = np.concatenate(
        [rgb[:2].reshape(-1, 3), rgb[-2:].reshape(-1, 3), rgb[:, :2].reshape(-1, 3), rgb[:, -2:].reshape(-1, 3)]
    )
    # Rounded to 8 levels a channel, so that JPEG noise does not split the vote.
    packed = _pack(rim >> 3)
    values, counts = np.unique(packed, return_counts=True)
    commonest = values[int(np.argmax(counts))]
    return np.median(rim[packed == commonest], axis=0).astype(int)


def _pack(rgb: np.ndarray) -> np.ndarray:
    values = rgb.astype(np.uint32)
    return (values[..., 0] << 16) | (values[..., 1] << 8) | values[..., 2]


def _contrast(rgb: np.ndarray, colour: Sequence[int]) -> np.ndarray:
    return np.abs(rgb.astype(np.int16) - np.asarray(colour, dtype=np.int16)).max(axis=-1)


def _longest_runs(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Start and (exclusive) end of the longest run of True in every row."""
    rows, cols = mask.shape
    current = np.zeros(rows, dtype=np.int32)
    best = np.zeros(rows, dtype=np.int32)
    end = np.zeros(rows, dtype=np.int32)
    for col in range(cols):
        current = np.where(mask[:, col], current + 1, 0)
        longer = current > best
        best = np.where(longer, current, best)
        end = np.where(longer, col + 1, end)
    return end - best, end


def _segments(flags: np.ndarray) -> list[tuple[int, int]]:
    """Runs of True as (start, exclusive end)."""
    padded = np.concatenate(([False], np.asarray(flags, dtype=bool), [False])).astype(np.int8)
    steps = np.diff(padded)
    return list(zip(np.flatnonzero(steps == 1).tolist(), np.flatnonzero(steps == -1).tolist()))


def find_plot_areas(rgb: np.ndarray, *, background: Sequence[int] | None = None) -> list[PlotArea]:
    """The plots in the picture, largest first and from top to bottom when equal.

    A plot is a rectangle whose upper and lower edges are long straight lines
    (or the edge of the data itself, when it has no frame) and whose sides are
    drawn all the way between them.
    """
    height, width = rgb.shape[:2]
    colour = background_colour(rgb) if background is None else np.asarray(background, dtype=int)
    ink = _contrast(rgb, colour) > _INK_CONTRAST
    starts, ends = _longest_runs(ink)
    lengths = ends - starts
    tolerance = int(np.clip(width // 100, 6, 16))
    remaining = lengths >= max(24, int(0.2 * width))

    found: list[Box] = []
    while np.any(remaining):
        # Start from the longest line, take every row that runs the same way.
        row = int(np.argmax(np.where(remaining, lengths, -1)))
        same = remaining & (np.abs(starts - starts[row]) <= tolerance) & (np.abs(ends - ends[row]) <= tolerance)
        remaining &= ~same
        rows = np.flatnonzero(same)
        if rows.size < 2:
            continue
        x0, x1 = int(np.median(starts[rows])), int(np.median(ends[rows]))
        top, bottom = int(rows[0]), int(rows[-1]) + 1
        # A tick at the corner makes the line longer than the plot is wide.
        x0 += _side_offset(ink[top:bottom, x0:x1])
        x1 -= _side_offset(ink[top:bottom, x0:x1][:, ::-1])
        left = ink[top:bottom, x0 : min(x0 + 3, width)].any(axis=1)
        right = ink[top:bottom, max(0, x1 - 3) : x1].any(axis=1)
        for start, stop in _segments(_close_gaps(left & right, 3)):
            # Labels right under the frame can lengthen its side; the line itself cannot.
            drawn = rows[(rows >= top + start) & (rows < top + stop)]
            if drawn.size < 2:
                continue
            box = Box(x0, int(drawn[0]), x1, int(drawn[-1]) + 1)
            found += [part for part in _split_bands(rgb, box, colour) if part.height >= max(16, int(0.06 * height))]

    found.sort(key=lambda box: -box.area)
    kept: list[Box] = []
    for box in found:
        if not any(_overlap(box, other) > 0.3 * box.area for other in kept):
            kept.append(box)
    if not kept:
        return []
    largest = kept[0].area
    kept = [box for box in kept if box.area >= 0.12 * largest]
    kept.sort(key=lambda box: (-round(4.0 * box.area / largest), box.y0))
    return [PlotArea(frame=box, data=find_data_box(rgb, box, background=colour)) for box in kept]


def _split_bands(rgb: np.ndarray, box: Box, background: np.ndarray) -> list[Box]:
    """Bands that stand so close that the ticks between them join their sides.

    A strip of background divides two bands when a frame line runs along both
    of its edges. Without the lines it is a part of the data that is missing.
    """
    part = rgb[box.y0 : box.y1, box.x0 : box.x1]
    empty = np.mean(_contrast(part, background) <= 12, axis=1) >= 0.9
    cuts = [box.y0]
    for start, stop in _segments(empty):
        if start < 8 or stop > box.height - 8:
            continue
        above, below = part[:start][::-1], part[stop:]
        if not (_line_thickness(above) and _line_thickness(below)):
            continue
        if np.max(np.abs(np.median(above[0], axis=0) - np.median(below[0], axis=0))) <= 60:
            cuts += [box.y0 + start, box.y0 + stop]
    cuts.append(box.y1)
    return [Box(box.x0, top, box.x1, bottom) for top, bottom in zip(cuts[::2], cuts[1::2])]


def _side_offset(ink: np.ndarray) -> int:
    """Columns before the first one that is drawn from top to bottom."""
    reach = int(np.clip(ink.shape[1] // 40, 8, 45))
    starts, ends = _longest_runs(ink[:, :reach].T)
    lengths = ends - starts
    return int(np.argmax(lengths >= 0.9 * np.max(lengths)))


def _close_gaps(flags: np.ndarray, longest: int) -> np.ndarray:
    out = np.asarray(flags, dtype=bool).copy()
    for start, stop in _segments(~out):
        if 0 < start and stop < out.size and stop - start <= longest:
            out[start:stop] = True
    return out


def _overlap(first: Box, second: Box) -> int:
    width = min(first.x1, second.x1) - max(first.x0, second.x0)
    height = min(first.y1, second.y1) - max(first.y0, second.y0)
    return max(0, width) * max(0, height)


def find_data_box(rgb: np.ndarray, frame: Box, *, background: Sequence[int] | None = None) -> Box:
    """The data inside a frame, without its lines and without an empty margin."""
    colour = background_colour(rgb) if background is None else np.asarray(background, dtype=int)
    part = rgb[frame.y0 : frame.y1, frame.x0 : frame.x1]
    views = {"top": part, "bottom": part[::-1], "left": part.transpose(1, 0, 2), "right": part.transpose(1, 0, 2)[::-1]}
    lines = {side: _line_thickness(view) for side, view in views.items()}
    drawn = [value for value in lines.values() if value]
    # A line that disappears in dark data next to it is as thick as the others.
    usual = int(round(float(np.median(drawn)))) if len(drawn) >= 2 else 0
    trim = {side: (value or usual) + 1 if usual or value else 0 for side, value in lines.items()}
    inner = Box(frame.x0 + trim["left"], frame.y0 + trim["top"], frame.x1 - trim["right"], frame.y1 - trim["bottom"])
    if inner.width < 8 or inner.height < 8:
        return frame

    part = rgb[inner.y0 : inner.y1, inner.x0 : inner.x1]
    empty = _contrast(part, colour) <= 12
    rows, cols = empty.mean(axis=1) >= 0.9, empty.mean(axis=0) >= 0.9
    box = Box(
        inner.x0 + _margin(cols),
        inner.y0 + _margin(rows),
        inner.x1 - _margin(cols[::-1]),
        inner.y1 - _margin(rows[::-1]),
    )
    return box if box.width >= 8 and box.height >= 8 else inner


def _line_thickness(view: np.ndarray) -> int:
    """Lines of one colour at the start of ``view``; 0 when it is not a drawn line."""
    colour = np.median(view[0], axis=0)
    limit = min(8, view.shape[0])
    count = 0
    while count < limit and np.mean(_contrast(view[count], colour) <= 60) >= 0.9:
        count += 1
    return 0 if count >= limit else count


def _margin(empty: np.ndarray) -> int:
    """How many lines at the start are an empty margin; long ones are missing data."""
    filled = np.flatnonzero(~empty)
    count = int(filled[0]) if filled.size else empty.size
    return count if 2 <= count <= 0.2 * empty.size else 0


# --- Tick marks ------------------------------------------------------------


@dataclass(frozen=True)
class Ticks:
    """Tick positions along one axis, in pixels."""

    major: tuple[float, ...] = ()
    minor: tuple[float, ...] = ()
    side: str = ""


def find_ticks(rgb: np.ndarray, frame: Box, axis: str, *, background: Sequence[int] | None = None) -> Ticks:
    """Tick marks of the ``"time"`` (lower, upper) or ``"frequency"`` (left, right) axis."""
    colour = background_colour(rgb) if background is None else np.asarray(background, dtype=int)
    names = ("bottom", "top")
    if axis == "frequency":
        # The same search on the turned picture: its upper edge is the left side.
        rgb = rgb.transpose(1, 0, 2)
        frame = Box(frame.y0, frame.x0, frame.y1, frame.x1)
        names = ("right", "left")
    height = rgb.shape[0]
    reach = int(np.clip(0.04 * height, 14, 40))
    first = max(0, frame.x0 - 2)
    picture = rgb[:, first : frame.x1 + 2]
    # Every strip starts at the frame and runs away from it.
    strips = [
        (names[0], False, picture[frame.y1 : min(height, frame.y1 + reach)]),
        (names[1], False, picture[max(0, frame.y0 - reach) : frame.y0][::-1]),
        (names[0], True, picture[max(frame.y0, frame.y1 - reach) : frame.y1][::-1]),
        (names[1], True, picture[frame.y0 : min(frame.y1, frame.y0 + reach)]),
    ]
    if axis == "frequency":
        strips = [strips[1], strips[0], strips[3], strips[2]]
    best, best_score = Ticks(), 0.0
    for name, inside, strip in strips:
        if strip.shape[0] < 4:
            continue
        if inside:
            drawn = _drawn_from_line(strip)
            if drawn is None:
                continue
            columns = np.arange(strip.shape[1]) + first
            drawn[:, (columns < frame.x0 + 4) | (columns > frame.x1 - 5)] = 0.0
        else:
            contrast = _contrast(strip, colour).astype(float)
            drawn = np.where(contrast > _INK_CONTRAST, contrast, 0.0)
        ticks = _ticks_in_strip(drawn, offset=first)
        score = _tick_score(ticks)
        if score > best_score:
            best = Ticks(ticks.major, ticks.minor, f"{name} {'inside' if inside else 'outside'}")
            best_score = score
    return best


def _drawn_from_line(strip: np.ndarray) -> np.ndarray | None:
    """How strongly each pixel stands out from the data in the colour of the frame line.

    The frame line is the first row of ``strip`` and is left out of the result.
    Returns None when there is no line there.
    """
    from scipy import ndimage

    thickness = _line_thickness(strip)
    if not 0 < thickness <= 6:
        return None
    apart = _contrast(strip, np.median(strip[0], axis=0).astype(int)).astype(float)
    # The blurred edge of the line belongs to it.
    while thickness < 7 and np.median(apart[thickness]) < 0.6 * np.median(apart[thickness + 1 : thickness + 4]):
        thickness += 1
    apart = apart[thickness:]
    around = ndimage.median_filter(apart, size=(1, 15), mode="nearest")
    return np.where((around > 30.0) & (apart < 0.6 * around), around - apart, 0.0)


def _ticks_in_strip(drawn: np.ndarray, *, offset: int) -> Ticks:
    """Short thin marks that begin at the first row; ``drawn`` is zero where nothing is."""
    if drawn.shape[0] < 4:
        return Ticks()
    blank = drawn <= 0.0
    length = np.where(blank.any(axis=0), blank.argmax(axis=0), drawn.shape[0])
    marks: list[tuple[float, int]] = []
    for start, stop in _segments(length >= 3):
        if stop - start > 6:
            continue
        rows = int(np.max(length[start:stop]))
        weight = drawn[:rows, start:stop].sum(axis=0)
        marks.append((float(np.sum(np.arange(start, stop) * weight) / np.sum(weight)) + offset, rows))
    if not 2 <= len(marks) <= 400:
        return Ticks()
    lengths = np.array([mark[1] for mark in marks], dtype=float)
    if np.mean(lengths >= drawn.shape[0]) > 0.5:
        # Lines through the whole strip are a grid or data, not ticks.
        return Ticks()
    longest = float(np.median(lengths[lengths >= 0.8 * np.max(lengths)]))
    is_major = np.ones(lengths.size, dtype=bool)
    if longest >= 1.35 * float(np.min(lengths)):
        is_major = lengths >= 0.75 * longest
    positions = np.array([mark[0] for mark in marks])
    return Ticks(tuple(positions[is_major].tolist()), tuple(positions[~is_major].tolist()))


def _tick_score(ticks: Ticks) -> float:
    if len(ticks.major) < 2:
        return -1.0
    score = 1.0 + min(len(ticks.major), 12) / 12.0
    if len(ticks.major) >= 3:
        steps = np.diff(np.asarray(ticks.major))
        if float(np.std(steps)) <= max(1.0, 0.03 * float(np.mean(steps))):
            score += 2.0
    return score


# --- Axes ------------------------------------------------------------------


@dataclass(frozen=True)
class AxisPoint:
    pixel: float
    value: float


@dataclass(frozen=True)
class AxisFit:
    """``value = slope * pixel + intercept``, or its decimal logarithm."""

    slope: float
    intercept: float
    scale: str = SCALE_LINEAR
    #: Largest distance of a point from the line, in pixels.
    error_px: float = 0.0
    count: int = 2

    def values(self, pixels: Any) -> np.ndarray:
        line = self.slope * np.asarray(pixels, dtype=float) + self.intercept
        return np.power(10.0, line) if self.scale == SCALE_LOG else line

    def pixels(self, values: Any) -> np.ndarray:
        numbers = np.asarray(values, dtype=float)
        if self.scale == SCALE_LOG:
            numbers = np.log10(numbers)
        return (numbers - self.intercept) / self.slope


def fit_axis(points: Sequence[AxisPoint], scale: str = SCALE_LINEAR) -> AxisFit:
    """A straight line through the points, in the value or in its logarithm."""
    pixels = np.array([float(point.pixel) for point in points], dtype=float)
    values = np.array([float(point.value) for point in points], dtype=float)
    keep = np.isfinite(pixels) & np.isfinite(values)
    pixels, values = pixels[keep], values[keep]
    if pixels.size < 2 or float(np.ptp(pixels)) < 2.0:
        raise ImageSpectrumError("An axis needs two points at different places.")
    if scale == SCALE_LOG:
        if np.any(values <= 0.0):
            raise ImageSpectrumError("A logarithmic axis needs values above zero.")
        values = np.log10(values)
    centre = float(np.mean(pixels))
    slope, level = np.polyfit(pixels - centre, values, 1)
    if not np.isfinite(slope) or abs(slope) * float(np.ptp(pixels)) < 1e-9:
        raise ImageSpectrumError("The points of an axis need different values.")
    order = np.argsort(pixels)
    steps = np.diff(values[order])
    if np.any(steps * np.sign(slope) <= 0.0):
        raise ImageSpectrumError("The values must rise or fall steadily along the axis.")
    intercept = float(level) - float(slope) * centre
    error = float(np.max(np.abs((values - intercept) / slope - pixels)))
    return AxisFit(float(slope), intercept, SCALE_LOG if scale == SCALE_LOG else SCALE_LINEAR, error, int(pixels.size))


def better_scale(points: Sequence[AxisPoint]) -> str | None:
    """Linear or logarithmic, whichever three or more points follow; None when it is open."""
    if len(points) < 3:
        return None
    errors = {}
    for scale in (SCALE_LINEAR, SCALE_LOG):
        try:
            errors[scale] = fit_axis(points, scale).error_px
        except ImageSpectrumError:
            errors[scale] = math.inf
    best = min(errors, key=errors.get)
    other = SCALE_LOG if best == SCALE_LINEAR else SCALE_LINEAR
    if not math.isfinite(errors[best]) or errors[other] < 2.0 * errors[best] + 1.0:
        return None
    return best


def unwrap_times(points: Sequence[AxisPoint]) -> list[AxisPoint]:
    """Clock times in seconds that keep rising from left to right past midnight."""
    ordered = sorted(points, key=lambda point: point.pixel)
    out: list[AxisPoint] = []
    shift = 0.0
    for point in ordered:
        value = float(point.value) + shift
        if out and value <= out[-1].value and out[-1].value - value > DAY_SECONDS / 2.0:
            shift += DAY_SECONDS
            value += DAY_SECONDS
        out.append(AxisPoint(float(point.pixel), value))
    return out


def parse_clock(text: Any) -> float:
    """``HH:MM``, ``HH:MM:SS`` or whole hours, in seconds of the day."""
    cleaned = re.sub(r"\s*(UTC|UT|Z)$", "", str(text or "").strip(), flags=re.IGNORECASE)
    parts = cleaned.split(":")
    if not 1 <= len(parts) <= 3 or not all(re.fullmatch(r"\d{1,2}(\.\d*)?", part) for part in parts):
        raise ImageSpectrumError("Give the time as HH:MM or HH:MM:SS.")
    if any("." in part for part in parts[:-1]) or (len(parts) == 1 and "." in parts[0]):
        raise ImageSpectrumError("Give the time as HH:MM or HH:MM:SS.")
    hours, minutes, seconds = (float(part) for part in parts + ["0"] * (3 - len(parts)))
    total = hours * 3600.0 + minutes * 60.0 + seconds
    if total > DAY_SECONDS or minutes >= 60 or seconds >= 60:
        raise ImageSpectrumError("Give the time as HH:MM or HH:MM:SS.")
    return total


def format_clock(seconds: float, *, decimals: int = 0) -> str:
    total = round(float(seconds), decimals) % DAY_SECONDS
    hours, rest = divmod(total, 3600.0)
    minutes, secs = divmod(rest, 60.0)
    width = 2 if decimals == 0 else 3 + decimals
    return f"{int(hours):02d}:{int(minutes):02d}:{secs:0{width}.{decimals}f}"


# --- Colours ---------------------------------------------------------------


@dataclass(frozen=True)
class ColourScale:
    """How the colours stand for intensity.

    ``colours`` run from weak to strong. ``low`` and ``high`` are the values of
    the two ends when they are known; without them the scale is relative.
    """

    kind: str
    name: str = ""
    colours: tuple[tuple[int, int, int], ...] = ()
    #: First and last palette index of a ``palette`` scale, weak to strong.
    index_range: tuple[int, int] | None = None
    low: float | None = None
    high: float | None = None
    unit: str = ""
    #: The strongest signal is at the other end. Values of the ends say this themselves.
    reverse: bool = False

    @property
    def calibrated(self) -> bool:
        return (
            self.low is not None
            and self.high is not None
            and math.isfinite(float(self.low))
            and math.isfinite(float(self.high))
            and float(self.low) != float(self.high)
        )

    @property
    def unit_label(self) -> str:
        return (ascii_text(self.unit, 40) or "Value") if self.calibrated else RELATIVE_UNIT

    @property
    def strong_value(self) -> float:
        """The value at the strong end, where a picture cuts off higher ones."""
        return max(float(self.low), float(self.high)) if self.calibrated else RELATIVE_MAXIMUM

    @property
    def value_range(self) -> tuple[float, float]:
        """The lowest and the highest value the colours can stand for."""
        if not self.calibrated:
            return 0.0, RELATIVE_MAXIMUM
        return min(float(self.low), float(self.high)), max(float(self.low), float(self.high))

    def drawn_colours(self, count: int) -> np.ndarray:
        """``count`` colours from the lowest value to the highest, as the picture shows them."""
        if len(self.colours) >= 2:
            table = np.asarray(self.colours, dtype=float).reshape(-1, 3)
            if self.kind == COLOURS_BAR:
                table = _without_edge_colours(table)
        else:
            # Brightness, in even steps of lightness as it was read.
            grey = np.repeat(np.arange(256.0)[:, None], 3, axis=1)
            lightness = rgb_to_lab(grey)[:, 0]
            table = np.repeat(np.interp(np.linspace(0.0, 100.0, 256), lightness, grey[:, 0])[:, None], 3, axis=1)
        if float(self.high) < float(self.low) if self.calibrated else self.reverse:
            table = table[::-1]
        where = np.linspace(0.0, table.shape[0] - 1.0, count)
        drawn = np.stack([np.interp(where, np.arange(table.shape[0]), table[:, k]) for k in range(3)], axis=1)
        return np.clip(np.rint(drawn), 0, 255).astype(np.uint8)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "colours": [[int(v) for v in colour] for colour in self.colours],
            "index_range": None if self.index_range is None else [int(v) for v in self.index_range],
            "low": self.low,
            "high": self.high,
            "unit": self.unit,
            "reverse": bool(self.reverse),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ColourScale":
        kind = str(raw.get("kind") or "")
        if kind not in (COLOURS_PALETTE, COLOURS_BAR, COLOURS_MAP, COLOURS_BRIGHTNESS):
            raise ImageSpectrumError("Unknown colour scale.")
        index_range = raw.get("index_range")
        return cls(
            kind=kind,
            name=str(raw.get("name") or ""),
            colours=tuple(tuple(int(v) for v in colour[:3]) for colour in raw.get("colours") or ()),
            index_range=None if not index_range else (int(index_range[0]), int(index_range[1])),
            low=None if raw.get("low") is None else float(raw["low"]),
            high=None if raw.get("high") is None else float(raw["high"]),
            unit=str(raw.get("unit") or ""),
            reverse=bool(raw.get("reverse", False)),
        )


def _without_edge_colours(colours: np.ndarray) -> np.ndarray:
    """A colour bar without the frame line that is blended into its first or last pixels."""
    out = np.array(colours, dtype=float)
    if out.shape[0] < 32:
        return out
    for view in (out, out[::-1]):
        steps = np.abs(np.diff(view[:13], axis=0)).max(axis=1)
        for index in (1, 0):
            if steps[index] > 6.0 and steps[index] > 4.0 * float(np.median(steps[2:])):
                view[: index + 1] = view[index + 1]
                break
    return out


def rgb_to_lab(rgb: Any) -> np.ndarray:
    """sRGB (0-255) to CIELAB, where equal distances look equally different."""
    values = np.asarray(rgb, dtype=float) / 255.0
    linear = np.where(values <= 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)
    matrix = np.array(
        [[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]]
    )
    xyz = linear @ matrix.T / np.array([0.95047, 1.0, 1.08883])
    cube = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.stack(
        [116.0 * cube[..., 1] - 16.0, 500.0 * (cube[..., 0] - cube[..., 1]), 200.0 * (cube[..., 1] - cube[..., 2])],
        axis=-1,
    )


#: Colour table of the e-CALLISTO quicklooks up to 2021, as (index, R, G, B).
_QUICKLOOK_STOPS = (
    (0, 0, 0, 0), (9, 0, 0, 46), (27, 0, 0, 140), (45, 0, 0, 234), (49, 4, 0, 249), (54, 33, 0, 228),
    (63, 76, 0, 180), (72, 80, 0, 131), (81, 89, 0, 82), (90, 134, 0, 33), (99, 180, 0, 0), (108, 228, 0, 0),
    (117, 255, 21, 0), (126, 255, 70, 0), (135, 255, 114, 33), (144, 255, 158, 77), (153, 255, 163, 36),
    (162, 255, 163, 0), (171, 186, 163, 0), (180, 193, 187, 12), (189, 239, 242, 41), (198, 255, 255, 71),
    (225, 255, 255, 158), (252, 255, 255, 245), (255, 255, 255, 255),
)
QUICKLOOK_MAP = "e-CALLISTO quicklook"
APP_MAP = "Blue-red-yellow"
#: Tried first, so that they win over maps that look almost the same.
_COMMON_MAPS = (
    "gnuplot2", "viridis", "plasma", "inferno", "magma", "jet", "gray", "hot", "CMRmap", "gnuplot", "cubehelix",
    "turbo", "rainbow", "hsv", "bone", "copper", "coolwarm", "RdBu", "seismic", "nipy_spectral", "gist_ncar",
    "gist_heat", "afmhot", "Blues", "Reds", "YlOrRd", "RdYlBu", "Spectral", "terrain", "ocean", "gist_stern",
    "gist_earth", "cividis", "winter", "summer", "autumn", "spring", "cool", "Wistia", "pink", "brg", "gist_rainbow",
    "twilight", "PuOr", "bwr", "YlGnBu", "Oranges", "Greens", "Purples",
)


def known_colormaps() -> tuple[str, ...]:
    return (QUICKLOOK_MAP, APP_MAP, *_COMMON_MAPS)


def colormap_colours(name: str, count: int = 256) -> tuple[tuple[int, int, int], ...]:
    """``count`` colours of a colormap from its low to its high end."""
    if name == QUICKLOOK_MAP:
        stops = np.array(_QUICKLOOK_STOPS, dtype=float)
        where = np.linspace(0.0, 255.0, count)
        table = np.stack([np.interp(where, stops[:, 0], stops[:, k]) for k in (1, 2, 3)], axis=1)
    elif name == APP_MAP:
        where = np.linspace(0.0, 1.0, count)
        stops = np.array([[0, 0, 255], [255, 0, 0], [255, 255, 0]], dtype=float)
        table = np.stack([np.interp(where, (0.0, 0.5, 1.0), stops[:, k]) for k in range(3)], axis=1)
    else:
        from matplotlib import colormaps

        try:
            table = colormaps[name](np.linspace(0.0, 1.0, count))[:, :3] * 255.0
        except KeyError as exc:
            raise ImageSpectrumError(f"Unknown colormap: {name}") from exc
    return tuple(tuple(int(v) for v in row) for row in np.round(table).astype(int))


@dataclass(frozen=True)
class ColormapMatch:
    name: str
    #: Share of the pixels whose colour lies on the map.
    share: float
    distance: float


def match_colormaps(image: SourceImage, box: Box) -> list[ColormapMatch]:
    """Known colormaps, the best match for the colours in ``box`` first."""
    from scipy.spatial import cKDTree

    pixels = image.rgb[box.y0 : box.y1, box.x0 : box.x1].reshape(-1, 3)
    if pixels.size == 0:
        return []
    # One colour of each 4-level cell, weighted by how often the cell occurs.
    cells, first, counts = np.unique(_pack(pixels >> 2), return_index=True, return_counts=True)
    if cells.size > 6000:
        order = np.argsort(-counts)[:6000]
        first, counts = first[order], counts[order]
    colours = rgb_to_lab(pixels[first])
    weights = counts / counts.sum()
    near = 9.0 if image.lossy else 5.0
    matches = []
    for name in known_colormaps():
        tree = cKDTree(rgb_to_lab(np.array(colormap_colours(name, 512))))
        distance, _nearest = tree.query(colours)
        order = np.argsort(distance)
        middle = float(distance[order][np.searchsorted(np.cumsum(weights[order]), 0.5)])
        matches.append(ColormapMatch(name, float(weights[distance <= near].sum()), middle))
    rank = {name: place for place, name in enumerate(known_colormaps())}
    return sorted(matches, key=lambda match: (-round(match.share, 2), round(match.distance, 1), rank[match.name]))


def palette_scale(image: SourceImage, box: Box) -> ColourScale | None:
    """The picture's own palette as the colour scale, when it is in order.

    Programs that draw an 8-bit spectrum into a GIF or PNG store its colour
    table as the palette, so that the index of a pixel is its intensity. A
    palette that was made afterwards from the colours of the picture has no
    such order and is not used.
    """
    if image.index is None or image.palette is None:
        return None
    used = np.bincount(image.index[box.y0 : box.y1, box.x0 : box.x1].ravel(), minlength=256)[: len(image.palette)]
    if used.sum() == 0:
        return None
    colours = image.palette[: used.size].astype(int)
    steps = np.abs(np.diff(colours, axis=0)).max(axis=1)
    best = None
    for start, stop in _segments(steps <= 32):
        first, last = start, stop
        # Entries of one repeated colour at the ends are unused ones.
        while first < last and steps[first] == 0:
            first += 1
        while last > first and steps[last - 1] == 0:
            last -= 1
        share = used[first : last + 1].sum() / used.sum()
        if last - first >= 24 and (best is None or share > best[0]):
            best = (share, first, last)
    if best is None or best[0] < 0.6 or np.count_nonzero(used[best[1] : best[2] + 1]) < 12:
        return None
    _share, first, last = best
    return ColourScale(
        COLOURS_PALETTE,
        name="Image palette",
        colours=tuple(tuple(int(v) for v in colour) for colour in colours[first : last + 1]),
        index_range=(int(first), int(last)),
    )


@dataclass(frozen=True)
class ColourBar:
    box: Box
    vertical: bool


def find_colour_bar(rgb: np.ndarray, areas: Sequence[PlotArea], *, background: Sequence[int] | None = None) -> ColourBar | None:
    """A strip of changing colour, usually beside the plot."""
    colour = background_colour(rgb) if background is None else np.asarray(background, dtype=int)
    drawn = _contrast(rgb, colour) > 24
    for number, area in enumerate(areas):
        if number == 0 or not _looks_like_bar(rgb, area.data):
            drawn[area.frame.y0 : area.frame.y1, area.frame.x0 : area.frame.x1] = False
    best: tuple[float, ColourBar] | None = None
    for vertical in (True, False):
        mask, picture = (drawn, rgb) if vertical else (drawn.T, rgb.transpose(1, 0, 2))
        for box in _bar_candidates(mask, picture):
            turned = box if vertical else Box(box.y0, box.x0, box.y1, box.x1)
            score = float(box.height)
            if best is None or score > best[0]:
                best = (score, ColourBar(turned, vertical))
    return None if best is None else best[1]


def _looks_like_bar(rgb: np.ndarray, box: Box) -> bool:
    return bool(_bar_colours(rgb[box.y0 : box.y1, box.x0 : box.x1]) is not None and box.height > 4 * box.width)


def _bar_candidates(mask: np.ndarray, picture: np.ndarray) -> list[Box]:
    height, width = mask.shape
    starts, ends = _longest_runs(mask.T)
    lengths = ends - starts
    long_enough = lengths >= max(24, int(0.12 * height))
    boxes = []
    for left, right in _segments(long_enough):
        column = left
        while column < right:
            # Neighbouring columns whose runs agree belong to one strip.
            stop = column + 1
            while stop < right and abs(starts[stop] - starts[stop - 1]) <= 2 and abs(ends[stop] - ends[stop - 1]) <= 2:
                stop += 1
            if 5 <= stop - column <= 0.12 * width:
                top, bottom = int(np.median(starts[column:stop])), int(np.median(ends[column:stop]))
                # A pale end can look like the background; the frame beside it does not.
                for side in (*range(max(0, column - 3), column), *range(stop, min(width, stop + 3))):
                    if starts[side] <= top + 2 and ends[side] >= bottom - 2 and ends[side] - starts[side] <= 1.6 * (bottom - top):
                        top, bottom = min(top, int(starts[side])), max(bottom, int(ends[side]))
                box = _without_lines(picture, Box(column, top, stop, bottom))
                if box.height >= 24 and _bar_colours(picture[box.y0 : box.y1, box.x0 : box.x1]) is not None:
                    boxes.append(box)
            column = stop
    return boxes


def _without_lines(picture: np.ndarray, box: Box) -> Box:
    """A colour bar without the frame around it."""
    part = picture[box.y0 : box.y1, box.x0 : box.x1]
    turned = part.transpose(1, 0, 2)
    trims = [_line_thickness(view) for view in (turned, part, turned[::-1], part[::-1])]
    trims = [value if value <= 4 else 0 for value in trims]
    box = Box(box.x0 + trims[0], box.y0 + trims[1], box.x1 - trims[2], box.y1 - trims[3])
    colours = np.median(picture[box.y0 : box.y1, box.x0 : box.x1].astype(float), axis=1)
    return Box(box.x0, box.y0 + _line_rows(colours), box.x1, box.y1 - _line_rows(colours[::-1]))


def _line_rows(colours: np.ndarray) -> int:
    """Rows at the start of a colour bar that belong to the line around it.

    What is left of the line is a jump within the first few rows. A bar of a
    few plain colours jumps too, but not that close to its end.
    """
    if colours.shape[0] < 24:
        return 0
    steps = np.abs(np.diff(colours, axis=0)).max(axis=1)
    jumps = np.flatnonzero(steps[:4] > max(30.0, 4.0 * float(np.median(steps))))
    return int(jumps[-1]) + 1 if jumps.size else 0


def _bar_colours(part: np.ndarray) -> np.ndarray | None:
    """One colour a row of an upright strip, or None when it is not a colour bar."""
    rows, cols = part.shape[:2]
    if rows < 16 or cols < 3:
        return None
    edge = max(0, int(0.2 * cols))
    middle = part[:, edge : cols - edge].astype(float)
    colours = np.median(middle, axis=1)
    spread = np.median(np.abs(middle - colours[:, None, :]).max(axis=2), axis=1)
    steps = np.abs(np.diff(colours, axis=0)).max(axis=1)
    distinct = len(np.unique(_pack(colours.astype(np.uint8) >> 3)))
    if np.mean(spread <= 12) < 0.9 or np.mean(steps <= 24) < 0.9 or distinct < 10:
        return None
    return colours


def colour_bar_scale(
    image: SourceImage,
    bar: ColourBar,
    *,
    low: float | None = None,
    high: float | None = None,
    unit: str = "",
    reverse: bool = False,
) -> ColourScale:
    """The scale of a colour bar; its lower or left end is weak unless ``reverse``."""
    box = bar.box.clipped(image.width, image.height)
    part = image.rgb[box.y0 : box.y1, box.x0 : box.x1]
    if not bar.vertical:
        part = part.transpose(1, 0, 2)
    if part.shape[0] < 8 or part.shape[1] < 1:
        raise ImageSpectrumError("The colour bar is too small.")
    edge = int(0.2 * part.shape[1])
    colours = np.median(part[:, edge : part.shape[1] - edge].astype(float), axis=1)
    colours = _without_edge_colours(colours)
    if bar.vertical:
        colours = colours[::-1]
    return ColourScale(
        COLOURS_BAR,
        name="Colour bar",
        colours=tuple(tuple(int(round(v)) for v in colour) for colour in colours),
        low=low,
        high=high,
        unit=unit,
        reverse=reverse,
    )


def bar_end_values(bar: ColourBar, points: Sequence[AxisPoint]) -> tuple[float, float]:
    """Values of the first and last colour of a bar, from two or more of its labels."""
    fit = fit_axis(points, SCALE_LINEAR)
    ends = (bar.box.y1 - 1, bar.box.y0) if bar.vertical else (bar.box.x0, bar.box.x1 - 1)
    low, high = fit.values(ends)
    return float(low), float(high)


def find_bar_ticks(rgb: np.ndarray, bar: ColourBar, *, background: Sequence[int] | None = None) -> Ticks:
    """Tick marks along a colour bar."""
    around = Box(bar.box.x0 - 2, bar.box.y0 - 2, bar.box.x1 + 2, bar.box.y1 + 2).clipped(rgb.shape[1], rgb.shape[0])
    return find_ticks(rgb, around, "frequency" if bar.vertical else "time", background=background)


@dataclass(frozen=True)
class Levels:
    """Intensity levels from 0 (weak) to 1 (strong), and how well the colours fit."""

    level: np.ndarray
    distance: np.ndarray
    #: Pixels whose colour stands for two different levels.
    ambiguous: np.ndarray


def read_levels(image: SourceImage, box: Box, scale: ColourScale) -> Levels:
    """The level of every pixel in ``box``."""
    part = image.rgb[box.y0 : box.y1, box.x0 : box.x1]
    shape = part.shape[:2]
    nothing = np.zeros(shape, dtype=bool)
    if scale.kind == COLOURS_PALETTE:
        if image.index is None or scale.index_range is None:
            raise ImageSpectrumError("This image has no palette. Choose another colour scale.")
        first, last = scale.index_range
        index = image.index[box.y0 : box.y1, box.x0 : box.x1].astype(float)
        level = (index - first) / float(last - first)
        distance = np.where((level < 0.0) | (level > 1.0), 100.0, 0.0)
        ambiguous = nothing
    elif scale.kind == COLOURS_BRIGHTNESS:
        lab = rgb_to_lab(part)
        level = lab[..., 0] / 100.0
        distance = np.hypot(lab[..., 1], lab[..., 2])
        ambiguous = nothing
        # Brightness says nothing about colour, so only a grey picture can
        # show that something coloured was drawn over it.
        if float(np.median(distance)) > 6.0:
            distance = np.zeros(shape)
    else:
        level, distance, ambiguous = _levels_from_colours(part, scale.colours)
    level = np.clip(level, 0.0, 1.0)
    if scale.reverse and not scale.calibrated:
        level = 1.0 - level
    return Levels(level.astype(np.float32), distance.astype(np.float32), ambiguous)


def _levels_from_colours(part: np.ndarray, colours: Sequence[Sequence[int]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    from scipy.spatial import cKDTree

    table = np.asarray(colours, dtype=float).reshape(-1, 3)
    if table.shape[0] < 2:
        raise ImageSpectrumError("The colour scale needs at least two colours.")
    count = max(512, min(2048, 2 * table.shape[0]))
    where = np.linspace(0.0, table.shape[0] - 1.0, count)
    fine = np.stack([np.interp(where, np.arange(table.shape[0]), table[:, k]) for k in range(3)], axis=1)
    lab = rgb_to_lab(fine)
    tree = cKDTree(lab)

    # Every colour is looked up once, however many pixels have it.
    packed, first, inverse = np.unique(_pack(part).ravel(), return_index=True, return_inverse=True)
    distance, nearest = tree.query(rgb_to_lab(part.reshape(-1, 3)[first]))
    # A run of equal colours at an end of the scale is that end, not its middle.
    same = np.linalg.norm(np.diff(lab, axis=0), axis=1) < 0.05
    group = np.concatenate(([0], np.cumsum(~same)))
    lower = np.searchsorted(group, group[nearest], side="left").astype(float)
    upper = np.searchsorted(group, group[nearest], side="right").astype(float) - 1.0
    level = 0.5 * (lower + upper)
    level = np.where(lower == 0, 0.0, np.where(upper == count - 1, count - 1.0, level)) / (count - 1.0)

    apart = np.abs(np.arange(count)[:, None] - np.arange(count)[None, :]) > 0.08 * count
    alike = np.linalg.norm(lab[:, None, :] - lab[None, :, :], axis=2) < 3.0
    repeated = np.any(apart & alike, axis=1)
    shape = part.shape[:2]
    inverse = inverse.reshape(-1)
    return (
        level[inverse].reshape(shape),
        distance[inverse].reshape(shape),
        repeated[nearest][inverse].reshape(shape),
    )


def strong_end_is_first(level: np.ndarray) -> bool:
    """Whether most of the spectrum sits at the strong end, as it does when the scale is turned.

    Quiet sky fills most of a dynamic spectrum, so its common level belongs to
    the weak half.
    """
    finite = np.asarray(level)[np.isfinite(level)]
    return bool(finite.size and float(np.median(finite)) > 0.55)


# --- The spectrum ----------------------------------------------------------


@dataclass(frozen=True)
class FrequencyBand:
    """One plot area with its own frequency axis."""

    box: Box
    points: tuple[AxisPoint, ...] = ()
    scale: str = SCALE_LINEAR


@dataclass(frozen=True)
class ImageImportSettings:
    """Everything that turns the picture into data. Frequencies in MHz, times in seconds."""

    bands: tuple[FrequencyBand, ...]
    time_points: tuple[AxisPoint, ...]
    colours: ColourScale
    excluded: tuple[Box, ...] = ()
    #: The times are clock times (UT); otherwise seconds from an unknown start.
    clock_times: bool = True
    station: str = ""
    focus_code: str = ""
    #: Date of the first column.
    observed_on: date | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "bands": [
                {
                    "box": band.box.as_list(),
                    "scale": band.scale,
                    "points": [[float(p.pixel), float(p.value)] for p in band.points],
                }
                for band in self.bands
            ],
            "time_points": [[float(p.pixel), float(p.value)] for p in self.time_points],
            "colours": self.colours.as_dict(),
            "excluded": [box.as_list() for box in self.excluded],
            "clock_times": bool(self.clock_times),
            "station": self.station,
            "focus_code": self.focus_code,
            "observed_on": None if self.observed_on is None else self.observed_on.isoformat(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ImageImportSettings":
        def points(values) -> tuple[AxisPoint, ...]:
            return tuple(AxisPoint(float(pixel), float(value)) for pixel, value in values or ())

        day = raw.get("observed_on")
        return cls(
            bands=tuple(
                FrequencyBand(
                    Box.from_list(band["box"]),
                    points(band.get("points")),
                    SCALE_LOG if band.get("scale") == SCALE_LOG else SCALE_LINEAR,
                )
                for band in raw.get("bands") or ()
            ),
            time_points=points(raw.get("time_points")),
            colours=ColourScale.from_dict(raw.get("colours") or {}),
            excluded=tuple(Box.from_list(box) for box in raw.get("excluded") or ()),
            clock_times=bool(raw.get("clock_times", True)),
            station=str(raw.get("station") or ""),
            focus_code=str(raw.get("focus_code") or ""),
            observed_on=date.fromisoformat(day) if day else None,
        )


@dataclass(frozen=True)
class ImageQuality:
    """What the conversion can say about its own accuracy. Shares are in percent."""

    seconds_per_column: float
    mhz_per_row: float
    time_error_px: float
    frequency_error_px: float
    colour_distance: float
    filled: float
    empty: float
    at_top: float
    at_bottom: float
    ambiguous: float
    #: Rows of the result that one channel of the picture takes.
    rows_per_channel: float = 1.0
    #: Finest frequency step of the picture when the result is coarser, else None.
    finer_step_mhz: float | None = None


@dataclass(frozen=True)
class ImageSpectrum:
    """Data as the program expects them: high frequency first, time from zero."""

    data: np.ndarray
    freqs: np.ndarray
    time: np.ndarray
    #: Seconds of the day of the first column, or None without clock times.
    start_seconds: float | None
    unit: str
    quality: ImageQuality
    settings: ImageImportSettings
    source_name: str = "image"
    source_sha256: str = ""
    gap_rows: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=bool))


def convert_image(image: SourceImage, settings: ImageImportSettings) -> ImageSpectrum:
    """Turn the picture into a spectrum on even time and frequency steps."""
    if not settings.bands:
        raise ImageSpectrumError("Mark the plot area first.")
    points = unwrap_times(settings.time_points) if settings.clock_times else list(settings.time_points)
    time_fit = fit_axis(points, SCALE_LINEAR)
    if time_fit.slope <= 0.0:
        raise ImageSpectrumError("Time must increase from left to right.")

    parts = []
    for band in settings.bands:
        box = band.box.clipped(image.width, image.height)
        if box.width < 8 or box.height < 4:
            raise ImageSpectrumError("The plot area is too small.")
        fit = fit_axis(band.points, band.scale)
        edges = fit.values(np.arange(box.y0, box.y1 + 1) - 0.5)
        if np.min(edges) <= 0.0:
            raise ImageSpectrumError("The frequency axis reaches zero or below. Check its values and the plot area.")
        parts.append((box, fit, edges, _band_levels(image, box, settings)))

    x0, x1 = min(part[0].x0 for part in parts), max(part[0].x1 for part in parts)
    seconds = time_fit.values(np.arange(x0, x1))
    level, freqs, step, finest = _join_bands(parts, x0, x1)
    if not np.any(np.isfinite(level)):
        raise ImageSpectrumError("Nothing is left of the data. Check the plot area, the excluded areas and the colours.")

    scale = settings.colours
    if scale.calibrated:
        data = float(scale.low) + (float(scale.high) - float(scale.low)) * level
    else:
        data = RELATIVE_MAXIMUM * level

    counts = {key: sum(part[3][1][key] for part in parts) for key in ("pixels", "filled", "empty", "top", "bottom", "double")}
    share = lambda key: 100.0 * counts[key] / max(1, counts["pixels"])  # noqa: E731
    quality = ImageQuality(
        seconds_per_column=float(time_fit.slope),
        mhz_per_row=float(step),
        time_error_px=float(time_fit.error_px),
        frequency_error_px=float(max(part[1].error_px for part in parts)),
        colour_distance=float(np.median([part[3][1]["distance"] for part in parts])),
        filled=share("filled"),
        empty=share("empty"),
        at_top=share("top"),
        at_bottom=share("bottom"),
        ambiguous=share("double"),
        rows_per_channel=max(1.0, float(np.median([_channel_mhz(part) for part in parts])) / step),
        finer_step_mhz=float(finest) if step > 1.5 * finest else None,
    )
    return ImageSpectrum(
        data=data.astype(np.float32),
        freqs=freqs,
        time=seconds - seconds[0],
        start_seconds=float(seconds[0]) % DAY_SECONDS if settings.clock_times else None,
        unit=scale.unit_label,
        quality=quality,
        settings=settings,
        source_name=image.name,
        source_sha256=image.sha256,
        gap_rows=empty_rows(data),
    )


def _channel_mhz(part: tuple) -> float:
    """Width of a channel as it is drawn: a plot repeats the rows of a channel."""
    _box, _fit, edges, (_level, counts) = part
    return float(np.median(np.abs(np.diff(edges)))) * counts["repeat"]


def _repeated_rows(part: np.ndarray) -> float:
    changed = np.mean(np.any(part[1:] != part[:-1], axis=2), axis=1) > 0.02
    return float(np.clip(part.shape[0] / (1.0 + np.count_nonzero(changed)), 1.0, 40.0))


def _band_levels(image: SourceImage, box: Box, settings: ImageImportSettings) -> tuple[np.ndarray, dict[str, float]]:
    """Levels of one band, with what covers the data taken out."""
    levels = read_levels(image, box, settings.colours)
    level = levels.level.copy()
    distance = levels.distance
    typical = float(np.median(distance))
    foreign = distance > float(np.clip(4.0 * typical + 6.0, 12.0, 40.0))
    foreign = _grow_large_marks(foreign)

    outside = np.zeros(level.shape, dtype=bool)
    for area in settings.excluded:
        area = area.clipped(image.width, image.height)
        x0, x1 = max(area.x0, box.x0) - box.x0, min(area.x1, box.x1) - box.x0
        y0, y1 = max(area.y0, box.y0) - box.y0, min(area.y1, box.y1) - box.y0
        if x1 > x0 and y1 > y0:
            outside[y0:y1, x0:x1] = True

    level[foreign | outside] = np.nan
    before = int(np.count_nonzero(np.isnan(level)))
    # Thin lines and lettering are bridged; anything wider stays empty, because
    # the picture does not say what was there. Values on both sides are better
    # than one: a tick at the left or right edge has them above and below only.
    wide, high = max(6, box.width // 100), max(6, box.height // 100)
    for both in (True, False):
        _bridge_short_gaps(level, ~outside, longest=wide, both=both)
        _bridge_short_gaps(level.T, ~outside.T, longest=high, both=both)
    empty = int(np.count_nonzero(np.isnan(level)))
    good = ~(foreign | outside)
    scale = settings.colours
    falls = scale.calibrated and float(scale.high) < float(scale.low)
    strong, weak = levels.level >= 1.0 - _END_OF_SCALE, levels.level <= _END_OF_SCALE
    if falls:
        strong, weak = weak, strong
    return level, {
        "pixels": float(level.size),
        "filled": float(before - empty),
        "empty": float(empty),
        "top": float(np.count_nonzero(good & strong)),
        "bottom": float(np.count_nonzero(good & weak)),
        "double": float(np.count_nonzero(good & levels.ambiguous)),
        "distance": typical,
        "repeat": _repeated_rows(image.rgb[box.y0 : box.y1, box.x0 : box.x1]),
    }


def _grow_large_marks(mask: np.ndarray) -> np.ndarray:
    """Widen drawn marks by a pixel, for their blurred edges; single pixels stay as they are."""
    if not mask.any():
        return mask
    from scipy import ndimage

    labels, count = ndimage.label(mask, structure=np.ones((3, 3)))
    if count == 0:
        return mask
    sizes = np.bincount(labels.ravel())
    large = sizes >= 12
    large[0] = False
    return mask | ndimage.binary_dilation(large[labels], structure=np.ones((3, 3)))


def _bridge_short_gaps(level: np.ndarray, allowed: np.ndarray, *, longest: int, both: bool) -> None:
    """Fill gaps of up to ``longest`` columns from their neighbours, in place.

    With ``both``, only gaps that have a value on each side.
    """
    missing = np.isnan(level) & allowed
    for row in np.flatnonzero(missing.any(axis=1)):
        values = level[row]
        for start, stop in _segments(missing[row]):
            if stop - start > longest:
                continue
            left = values[start - 1] if start > 0 else np.nan
            right = values[stop] if stop < values.size else np.nan
            if (np.isnan(left) or np.isnan(right)) if both else (np.isnan(left) and np.isnan(right)):
                continue
            left, right = (right if np.isnan(left) else left), (left if np.isnan(right) else right)
            values[start:stop] = np.linspace(left, right, stop - start + 2)[1:-1]


def _join_bands(parts: Sequence[tuple], x0: int, x1: int) -> tuple[np.ndarray, np.ndarray, float, float]:
    """All bands on one even frequency grid: levels, frequencies (high first), step and the finest step."""
    columns = x1 - x0
    if len(parts) == 1 and parts[0][1].scale == SCALE_LINEAR:
        box, fit, _edges, (level, _counts) = parts[0]
        freqs = fit.values(np.arange(box.y0, box.y1))
        if fit.slope > 0.0:
            level, freqs = level[::-1], freqs[::-1]
        return level, np.asarray(freqs, dtype=float), abs(fit.slope), abs(fit.slope)

    finest = min(float(np.min(np.abs(np.diff(edges)))) for _box, _fit, edges, _levels in parts)
    lowest = min(float(np.min(edges)) for _box, _fit, edges, _levels in parts)
    highest = max(float(np.max(edges)) for _box, _fit, edges, _levels in parts)
    rows = int(np.clip(math.ceil((highest - lowest) / finest), 2, MAX_ROWS))
    grid = np.linspace(highest, lowest, rows + 1)
    step = (highest - lowest) / rows

    joined = np.full((rows, columns), np.nan, dtype=np.float32)
    order = sorted(parts, key=lambda part: -float(np.median(np.abs(np.diff(part[2])))))
    for box, fit, edges, (level, _counts) in order:
        # The finest band is written last and wins where bands overlap.
        low, high = float(np.min(edges)), float(np.max(edges))
        upper, lower = np.minimum(grid[:-1], high), np.maximum(grid[1:], low)
        inside = np.flatnonzero(upper - lower > 0.25 * step)
        if inside.size == 0:
            continue
        # Mean of the picture's rows under each new row, by cumulative sums.
        first = fit.pixels(upper[inside]) - (box.y0 - 0.5)
        second = fit.pixels(lower[inside]) - (box.y0 - 0.5)
        start, stop = np.minimum(first, second), np.maximum(first, second)
        known = ~np.isnan(level)
        total = _cumulative(np.where(known, level, 0.0))
        weight = _cumulative(known.astype(np.float64))
        have = _at(weight, stop) - _at(weight, start)
        value = _at(total, stop) - _at(total, start)
        extent = (stop - start)[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = np.where(have >= 0.5 * extent, value / have, np.nan)
        # Where this band is empty, the values of a coarser one stay.
        across = slice(box.x0 - x0, box.x1 - x0)
        joined[inside, across] = np.where(np.isnan(mean), joined[inside, across], mean)
    return joined, 0.5 * (grid[:-1] + grid[1:]), step, finest


def _cumulative(values: np.ndarray) -> np.ndarray:
    return np.concatenate([np.zeros((1, values.shape[1])), np.cumsum(values, axis=0, dtype=np.float64)])


def _at(cumulative: np.ndarray, position: np.ndarray) -> np.ndarray:
    """A cumulative sum read at fractional rows."""
    limited = np.clip(position, 0.0, cumulative.shape[0] - 1.0)
    lower = np.minimum(np.floor(limited).astype(int), cumulative.shape[0] - 2)
    part = (limited - lower)[:, None]
    return cumulative[lower] * (1.0 - part) + cumulative[lower + 1] * part


def empty_rows(data: np.ndarray) -> np.ndarray:
    """Rows without any value: the gaps between joined bands."""
    return ~np.any(np.isfinite(np.asarray(data)), axis=1)


# --- Names -----------------------------------------------------------------


@dataclass(frozen=True)
class NameHints:
    station: str = ""
    focus_code: str = ""
    observed_at: datetime | None = None
    observed_on: date | None = None


def hints_from_name(name: Any) -> NameHints:
    """Station and date from a file name such as ``BIR_20110607_063000_59.fit.gz.png``."""
    stem = os.path.basename(str(name or ""))
    if is_image_path(stem):
        stem = os.path.splitext(stem)[0]
    try:
        station, observed, focus = parse_callisto_archive_filename(stem)
        # A picture saved by this program goes on with "62.fit.gz-Background Subtracted".
        focus = re.match(r"[A-Za-z0-9]*", focus).group()
        return NameHints(station, focus, observed, observed.date())
    except ValueError:
        pass
    for match in re.finditer(r"(?<!\d)((?:19|20)\d{2})[-_]?(\d{2})[-_]?(\d{2})(?!\d)", stem):
        try:
            return NameHints(observed_on=date(*(int(part) for part in match.groups())))
        except ValueError:
            continue
    return NameHints()


#: Sizes of the 15-minute quicklooks in the e-CALLISTO archive, up to 2021 and since.
_QUICKLOOK_SIZES = ((1618, 1000), (2047, 1067))


@dataclass(frozen=True)
class QuicklookGuess:
    """Values of the first and the last tick, for a picture from the e-CALLISTO archive."""

    times: tuple[float, float]
    #: Uppermost and lowest label of the colour bar in dB, when the picture has one.
    bar: tuple[float, float] | None = None


def guess_quicklook(image: SourceImage, area: PlotArea, time_ticks: Ticks, bar_ticks: Ticks) -> QuicklookGuess | None:
    """What the labels of an archive quicklook say, from its file name and its known layout.

    The labels are not read, so the user still has to compare them. Plots of
    other lengths have other tick steps and are left alone.
    """
    observed = hints_from_name(image.name).observed_at
    if observed is None or (image.width, image.height) not in _QUICKLOOK_SIZES or len(time_ticks.major) < 2:
        return None
    ticks = time_ticks.major
    spacing = (ticks[-1] - ticks[0]) / (len(ticks) - 1)
    minutes = 15.0 * spacing / max(1, area.data.width)
    if round(minutes) < 1 or abs(minutes - round(minutes)) > 0.05:
        return None
    first = (ticks[0] - area.data.x0) / spacing * round(minutes)
    if abs(first - round(first)) > 0.1:
        return None
    # The labels leave out the seconds of the start time.
    start = 3600.0 * observed.hour + 60.0 * (observed.minute + round(first))
    end = start + 60.0 * round(minutes) * (len(ticks) - 1)
    return QuicklookGuess((start, end), (14.0, -2.0) if len(bar_ticks.major) == 9 else None)


def suggested_fit_name(spectrum_settings: ImageImportSettings, start_seconds: float | None, image_name: str) -> str:
    """``STATION_YYYYMMDD_HHMMSS_img.fit``, or the image's own name without a date."""
    settings = spectrum_settings
    if settings.observed_on is None or start_seconds is None:
        stem = re.sub(r"(\.(fits?|gz))+$", "", os.path.splitext(os.path.basename(str(image_name)))[0], flags=re.IGNORECASE)
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stem).strip(" .") or "image"
        return f"{stem}_img.fit"
    station = re.sub(r"[^A-Za-z0-9-]+", "-", ascii_text(settings.station)).strip("-") or "IMAGE"
    code = re.sub(r"[^A-Za-z0-9]+", "", ascii_text(settings.focus_code))
    clock = format_clock(math.floor(start_seconds)).replace(":", "")
    return f"{station}_{settings.observed_on:%Y%m%d}_{clock}_img{code}.fit"


#: Plain letters for signs that have no simpler form of their own.
_PLAIN = str.maketrans({"\u03bc": "u", "\u2212": "-", "\u2013": "-", "\u00b0": "deg", "\u00df": "ss", "\u00f8": "o", "\u00d8": "O"})


def ascii_text(value: Any, limit: int | None = None) -> str:
    """FITS headers hold plain ASCII only. Letters lose their accents, and a micro sign becomes ``u``."""
    text = unicodedata.normalize("NFKD", str(value or "")).translate(_PLAIN)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).encode("ascii", "replace").decode("ascii")
    text = "".join(ch if 32 <= ord(ch) < 127 else " " for ch in text).strip()
    return text if limit is None else text[:limit].rstrip()


# --- The FITS file ---------------------------------------------------------


def _scale_span(scale: ColourScale) -> float:
    return abs(float(scale.high) - float(scale.low)) if scale.calibrated else RELATIVE_MAXIMUM


#: Colours in the header, of which each needs six characters.
_HEADER_COLOURS = 129
_COLOURS_PER_CARD = 11


def _write_colours(header: fits.Header, scale: ColourScale) -> None:
    """The colours of the picture, so that programs can draw the file as the picture was."""
    text = scale.drawn_colours(_HEADER_COLOURS).tobytes().hex().upper()
    size = 6 * _COLOURS_PER_CARD
    for number, start in enumerate(range(0, len(text), size), start=1):
        header[f"IMGCLR{number}"] = (text[start : start + size], "")


def _read_colours(header: Any) -> tuple[tuple[int, int, int], ...]:
    text = ""
    for number in range(1, 100):
        part = header.get(f"IMGCLR{number}")
        if part is None:
            break
        text += str(part).strip()
    try:
        values = bytes.fromhex(text)
    except ValueError:
        return ()
    if len(values) < 6 or len(values) % 3:
        return ()
    return tuple(tuple(values[start : start + 3]) for start in range(0, len(values), 3))


def complete_image_header(header: Any, hdul: Any) -> None:
    """Add the picture's colours to a header that does not have them, from the settings in the file."""
    if not is_image_header(header) or "IMGCLR1" in header:
        return
    try:
        raw = json.loads(str(hdul[SETTINGS_EXTENSION].data["SETTINGS"][0]))
        _write_colours(header, ColourScale.from_dict(raw["colours"]))
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        pass


def image_colormap(colours: Sequence[Sequence[int]]):
    """A Matplotlib colormap of the picture's colours."""
    from matplotlib.colors import LinearSegmentedColormap

    return LinearSegmentedColormap.from_list(IMAGE_CMAP, np.asarray(colours, dtype=float) / 255.0, N=256)


def build_header(spectrum: ImageSpectrum) -> fits.Header:
    settings, quality = spectrum.settings, spectrum.quality
    scale = settings.colours
    header = fits.Header()
    header["CONTENT"] = ("Radio spectrum read from an image", "Observation title")
    header["OBJECT"] = ("Sun", "Observed object")
    if settings.station:
        header["INSTRUME"] = (ascii_text(settings.station, 60), "Station or instrument, as typed")
    if settings.observed_on is not None:
        header["DATE-OBS"] = (settings.observed_on.isoformat(), "Date observation starts")
    if spectrum.start_seconds is not None:
        # Rounded up to midnight it would belong to the next day.
        start = min(float(spectrum.start_seconds), DAY_SECONDS - 0.001)
        header["TIME-OBS"] = (format_clock(start, decimals=3), "Time observation starts (UT)")
    header["BUNIT"] = (spectrum.unit, "Intensity unit")
    header["CTYPE1"] = ("TIME [UT]" if spectrum.start_seconds is not None else "TIME [s]", "Title of axis 1")
    header["CRPIX1"] = (1, "Reference pixel of axis 1")
    header["CRVAL1"] = (float(spectrum.start_seconds or 0.0), "Value on axis 1 [s]")
    header["CDELT1"] = (quality.seconds_per_column, "Step on axis 1 [s]")
    header["CTYPE2"] = ("Frequency [MHz]", "Title of axis 2")
    header["CRPIX2"] = (1, "Reference pixel of axis 2")
    header["CRVAL2"] = (float(spectrum.freqs[0]), "Value on axis 2 [MHz]")
    header["CDELT2"] = (-quality.mhz_per_row, "Step on axis 2 [MHz]")
    header["FREQMIN"] = (float(np.min(spectrum.freqs)), "Minimum frequency [MHz]")
    header["FREQMAX"] = (float(np.max(spectrum.freqs)), "Maximum frequency [MHz]")
    header[IMAGE_SOURCE_KEY] = (True, "Read from an image, not from a receiver")
    header["IMGFILE"] = (ascii_text(spectrum.source_name, 66), "")
    header["IMGSHA"] = (ascii_text(spectrum.source_sha256, 64), "")
    header["IMGSCALE"] = (scale.kind, "Colours read from")
    header["IMGCMAP"] = (ascii_text(scale.name, 40), "Colour scale")
    header["IMGCAL"] = (bool(scale.calibrated), "Values of the colour bar were given")
    header["IMGTERR"] = (round(quality.time_error_px, 3), "Largest error of the time points [pixel]")
    header["IMGFERR"] = (round(quality.frequency_error_px, 3), "Largest error of the frequency points [pixel]")
    header["IMGFILL"] = (round(quality.filled, 3), "Covered pixels filled from neighbours [%]")
    header["IMGEMPTY"] = (round(quality.empty, 3), "Pixels left empty [%]")
    header["IMGTOP"] = (round(quality.at_top, 3), "Pixels at the strong end of the scale [%]")
    header["IMGMAX"] = (scale.strong_value, "Value at the strong end of the scale")
    header["IMGSPAN"] = (_scale_span(scale), "Values from one end of the scale to the other")
    _write_colours(header, scale)
    header["IMGROWS"] = (round(quality.rows_per_channel, 3), "Rows for one channel of the image")
    header["IMGBANDS"] = (len(settings.bands), "Frequency bands joined")
    header["HISTORY"] = "Converted from an image by e-CALLISTO FITS Analyzer."
    header["HISTORY"] = f"The settings are in the extension {SETTINGS_EXTENSION}."
    return header


def write_image_spectrum(spectrum: ImageSpectrum, out_path: str | os.PathLike[str]) -> str:
    """Write the spectrum as a FITS file with the axis table e-CALLISTO files have."""
    primary = fits.PrimaryHDU(data=spectrum.data.astype(np.float32), header=build_header(spectrum))
    times = np.asarray(spectrum.time, dtype=np.float64)
    freqs = np.asarray(spectrum.freqs, dtype=np.float64)
    axes = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="TIME", format=f"{times.size}D", array=np.array([times])),
            fits.Column(name="FREQUENCY", format=f"{freqs.size}D", array=np.array([freqs])),
        ]
    )
    text = json.dumps(spectrum.settings.as_dict(), ensure_ascii=True, separators=(",", ":"))
    settings = fits.BinTableHDU.from_columns(
        [fits.Column(name="SETTINGS", format=f"{len(text)}A", array=np.array([text]))], name=SETTINGS_EXTENSION
    )
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fits.HDUList([primary, axes, settings]).writeto(destination, overwrite=True, output_verify="silentfix")
    return str(destination)


def read_settings(path: str | os.PathLike[str]) -> ImageImportSettings | None:
    """The settings a file was converted with, or None when it holds none."""
    try:
        with fits.open(path, memmap=False) as hdul:
            text = str(hdul[SETTINGS_EXTENSION].data["SETTINGS"][0])
        return ImageImportSettings.from_dict(json.loads(text))
    except (AttributeError, OSError, KeyError, IndexError, TypeError, ValueError):
        return None


@dataclass(frozen=True)
class ImageSource:
    """What the header of a converted file says about where it came from."""

    file_name: str
    sha256: str
    unit: str
    calibrated: bool
    colour_scale: str
    seconds_per_column: float
    time_error_px: float
    frequency_error_px: float
    filled: float
    empty: float
    at_top: float
    #: Value and length of the colour scale; None in a header without them.
    strong_value: float | None = None
    scale_span: float | None = None
    #: The lowest value at which one of several joined images was cut off; None for ``strong_value``.
    clip_value: float | None = None
    rows_per_channel: float = 1.0
    #: The colours of the picture, from the lowest value to the highest.
    colours: tuple[tuple[int, int, int], ...] = ()

    @property
    def value_range(self) -> tuple[float, float] | None:
        """The values at the two ends of the colours; None for processed values."""
        if self.strong_value is None or not self.scale_span:
            return None
        return self.strong_value - self.scale_span, self.strong_value

    def clipped(self, data: Any) -> np.ndarray:
        """Where the picture was at the end of its colours, so that the true value may be higher.

        ``data`` are the values of the file, before any background is taken
        off. Single samples are left out: the strongest one of an unclipped
        plot is at the end of the scale too.
        """
        values = np.asarray(data, dtype=float)
        if values.ndim != 2 or self.strong_value is None or not self.scale_span:
            return np.zeros(values.shape, dtype=bool)
        limit = self.strong_value if self.clip_value is None else self.clip_value
        with np.errstate(invalid="ignore"):
            mask = values >= limit - _END_OF_SCALE * 1.01 * self.scale_span
        if not mask.any():
            return mask
        from scipy import ndimage

        return ndimage.binary_opening(mask, structure=np.ones((3, 3)))

    def summary(self) -> str:
        kind = f"intensity in {self.unit} from the colour bar" if self.calibrated else "relative intensity"
        return f"Read from the image {self.file_name} ({kind})"

    def details(self) -> list[tuple[str, str]]:
        """Label and text of what a report should say, in English."""
        rows = [
            ("Image file", self.file_name),
            ("Image SHA-256", self.sha256),
            ("Colour scale", self.colour_scale),
            ("Intensity unit", self.unit if self.calibrated else f"{RELATIVE_UNIT} (not calibrated)"),
            ("Time per pixel", f"{self.seconds_per_column:.3g} s"),
            ("Axis error", f"{self.time_error_px:.2f} px in time, {self.frequency_error_px:.2f} px in frequency"),
            ("Filled from neighbours", f"{self.filled:.2f}%"),
            ("Left empty", f"{self.empty:.2f}%"),
            ("At the strong end of the scale", f"{self.at_top:.2f}%"),
        ]
        return [(label, text) for label, text in rows if text]


def is_image_header(header: Any) -> bool:
    if header is None:
        return False
    try:
        return header.get(IMAGE_SOURCE_KEY, False) is True
    except Exception:
        return False


def forget_clipping(header: fits.Header) -> None:
    """For a file with processed values, where the end of the colour scale means nothing any more."""
    for key in ("IMGMAX", "IMGSPAN", "IMGCLIP"):
        header.remove(key, ignore_missing=True)


def describe_image_source(header: Any) -> ImageSource | None:
    """The image behind a converted file, or None for any other file."""
    if not is_image_header(header):
        return None

    def number(key: str) -> float:
        try:
            return float(header.get(key, 0.0) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    calibrated = header.get("IMGCAL", False) is True
    return ImageSource(
        file_name=str(header.get("IMGFILE", "") or "image").strip(),
        sha256=str(header.get("IMGSHA", "") or "").strip(),
        unit=(str(header.get("BUNIT", "") or "").strip() or "Value") if calibrated else RELATIVE_UNIT,
        calibrated=calibrated,
        colour_scale=str(header.get("IMGCMAP", "") or "").strip(),
        seconds_per_column=number("CDELT1"),
        time_error_px=number("IMGTERR"),
        frequency_error_px=number("IMGFERR"),
        filled=number("IMGFILL"),
        empty=number("IMGEMPTY"),
        at_top=number("IMGTOP"),
        strong_value=number("IMGMAX") if "IMGMAX" in header else None,
        scale_span=number("IMGSPAN") if "IMGSPAN" in header else None,
        clip_value=number("IMGCLIP") if "IMGCLIP" in header else None,
        rows_per_channel=max(1.0, number("IMGROWS")),
        colours=_read_colours(header),
    )


def check_sources_match(headers: Sequence[Any]) -> None:
    """Refuse to join files whose intensities do not mean the same."""
    images = [describe_image_source(header) for header in headers]
    if not any(image is not None for image in images):
        return
    if any(image is None for image in images):
        raise ImageSpectrumError("Files made from an image cannot be combined with files from a receiver.")
    if len({(image.unit, image.colour_scale) for image in images}) > 1:
        raise ImageSpectrumError("These images have different intensity scales, so their files cannot be combined.")


def describe_combined_images(header: fits.Header, headers: Sequence[Any]) -> None:
    """Let the header of a combined file name all of its images and their worst figures."""
    images = [image for image in map(describe_image_source, headers) if image is not None]
    if len(images) < 2:
        return
    header["IMGFILE"] = "; ".join(image.file_name for image in images)
    header["IMGSHA"] = "; ".join(image.sha256 for image in images)
    header["IMGTERR"] = max(image.time_error_px for image in images)
    header["IMGFERR"] = max(image.frequency_error_px for image in images)
    header["IMGFILL"] = round(sum(image.filled for image in images) / len(images), 3)
    header["IMGEMPTY"] = round(sum(image.empty for image in images) / len(images), 3)
    header["IMGTOP"] = round(sum(image.at_top for image in images) / len(images), 3)
    ranges = [image.value_range for image in images]
    if any(limits is None for limits in ranges):
        return
    low, high = min(limits[0] for limits in ranges), max(limits[1] for limits in ranges)
    header["IMGMAX"], header["IMGSPAN"] = high, high - low
    # A joined file has one limit: rather a warning too many than a clipped peak without one.
    clip = min(image.strong_value if image.clip_value is None else image.clip_value for image in images)
    if clip < high:
        header["IMGCLIP"] = (clip, "Lowest value at which an image was cut off")


def with_station(settings: ImageImportSettings, hints: NameHints) -> ImageImportSettings:
    """Fill in the station and date a file name gives, where nothing was typed."""
    return replace(
        settings,
        station=settings.station or hints.station,
        focus_code=settings.focus_code or hints.focus_code,
        observed_on=settings.observed_on or hints.observed_on,
    )
