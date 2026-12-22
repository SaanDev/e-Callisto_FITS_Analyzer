"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The radio shock and the CME on one height-time graph (src/backend/session/shock_cme_heights.py).

The radio shock's height comes from an Analyzer session: its fitted lane, turned
into heights with the session's density model, with the spread of all five models
around it. The CME's heights come from the front points or circles recorded in
Solar Image Analysis and from the GCS window's recorded fits.

A coronagraph usually sees the CME only after the burst, so its height-time fit
is extended back to the radio time. The comparison is made at the moment of the
lane that needs the least extension, and it only calls the shock above or below
the front when every density model lies outside the fit's 95% range.

Heights are compared in solar radii, the unit each side is measured in. Nothing
here imports Qt.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from src.backend.common.figure_export import origin_legend, origin_style, style_origin_axes
from src.backend.gcs.gcs_figures import FIT_ORDER_NAMES, HeightTimeSeries, fit_series
from src.backend.radio.density_models import (
    DENSITY_MODEL_ORDER,
    density_model_label,
    height_rs_from_frequency,
    normalize_density_model,
)
from src.backend.session.type_ii_events import session_backbone
from src.backend.solar.coronagraph import RSUN_KM

GCS = "gcs"
PICKS = "picks"
CIRCLES = "circles"
GCS_SHOCK = "gcs_shock"

#: Which front the result is told for when several were recorded: the
#: three-dimensional GCS height first, then what is measured on the sky.
FRONT_ORDER = (GCS, PICKS, CIRCLES, GCS_SHOCK)

FRONT_LABELS = {
    GCS: "GCS apex",
    PICKS: "CME front (plane of sky)",
    CIRCLES: "CME circle fit (plane of sky)",
    GCS_SHOCK: "GCS shock",
}

#: What the shock is compared with, in a sentence.
FRONT_NOUNS = {
    GCS: "the CME front (GCS apex)",
    PICKS: "the CME front",
    CIRCLES: "the CME front (circle fit)",
    GCS_SHOCK: "the shock seen in the images",
}

#: Heights measured on the sky; the true height can only be greater.
PROJECTED = frozenset({PICKS, CIRCLES})

#: A CME track further than this from the burst belongs to another event.
MAX_GAP = timedelta(hours=6)

#: Above this share of the front's height, its 95% range says nothing about the shock.
MAX_RELATIVE_MARGIN = 0.5

ABOVE, LEVEL, BELOW, UNCLEAR = "above", "level", "below", "unclear"

CAVEAT = (
    "Metric Type II bursts usually start below a coronagraph's view, so this suggests where the shock was "
    "but does not prove it."
)


@dataclass(frozen=True)
class RadioShock:
    """A session's lane as heights: its own density model, and the lowest and highest of all five."""

    name: str
    times: tuple[datetime, ...]
    heights_rsun: np.ndarray
    low_rsun: np.ndarray
    high_rsun: np.ndarray
    model: str
    fold: int
    harmonic_number: int

    @property
    def label(self) -> str:
        fold = f"{self.fold}×" if self.fold > 1 else ""
        return f"Radio shock ({fold}{density_model_label(self.model)})"

    def at(self, when: datetime) -> tuple[float, float, float]:
        """Height, lowest and highest at ``when`` (NaN outside what the models reach)."""
        start = self.times[0]
        seconds = [(t - start).total_seconds() for t in self.times]
        at = (when - start).total_seconds()
        return tuple(float(np.interp(at, seconds, values)) for values in (self.heights_rsun, self.low_rsun, self.high_rsun))


@dataclass(frozen=True)
class FrontTrack:
    """One recorded CME (or white-light shock) height series and the fit chosen for it."""

    key: str
    series: HeightTimeSeries

    @property
    def label(self) -> str:
        return FRONT_LABELS[self.key]

    @property
    def start(self) -> datetime:
        return self.series.times[0]

    @property
    def end(self) -> datetime:
        return self.series.times[-1]


@dataclass(frozen=True)
class Comparison:
    """The radio shock against one front, at one moment."""

    key: str
    when: datetime
    shock_rsun: float
    shock_low_rsun: float
    shock_high_rsun: float
    front_rsun: float = math.nan
    #: Half width of the fit's 95% range; NaN when it cannot be estimated.
    margin_rsun: float = math.nan
    order: int = 1
    verdict: str = UNCLEAR
    #: Why there is no verdict.
    reason: str = ""
    #: How far the fit is extended from its nearest recorded time (0 inside the track).
    extended: timedelta = timedelta(0)
    notes: tuple[str, ...] = ()

    @property
    def ratio(self) -> float:
        return self.shock_rsun / self.front_rsun if self.front_rsun > 0 else math.nan

    @property
    def ratio_range(self) -> tuple[float, float] | None:
        """The ratio over every density model and the fit's 95% range."""
        low, high = self.front_rsun - self.margin_rsun, self.front_rsun + self.margin_rsun
        if not (math.isfinite(low) and math.isfinite(high)) or low <= 0:
            return None
        return self.shock_low_rsun / high, self.shock_high_rsun / low


@dataclass(frozen=True)
class ShockCMEHeights:
    radio: RadioShock | None = None
    fronts: tuple[FrontTrack, ...] = ()
    comparisons: tuple[Comparison, ...] = ()
    #: Which front the result is told for.
    main_key: str = ""
    #: What is missing or was left out.
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def main(self) -> Comparison | None:
        return next((row for row in self.comparisons if row.key == self.main_key), None)


# --- Building the two sides -----------------------------------------------------


def radio_shock(session: Mapping[str, Any] | None, base_utc: datetime | None) -> RadioShock | None:
    """The heights of a session summary's fitted lane; ``base_utc`` is the UT of time 0 s."""
    lane = session_backbone(session)
    if lane is None or base_utc is None:
        return None
    src = dict(session or {})
    model = normalize_density_model(src.get("density_model"))
    fold = max(1, min(4, int(src.get("fold") or 1)))
    heights = np.vstack([height_rs_from_frequency(lane["freq_mhz"], key, fold) for key in DENSITY_MODEL_ORDER])
    own = heights[DENSITY_MODEL_ORDER.index(model)]
    usable = np.isfinite(own)
    if usable.sum() < 2:
        return None
    heights, own = heights[:, usable], own[usable]
    return RadioShock(
        name=str(src.get("name") or ""),
        times=tuple(base_utc + timedelta(seconds=float(t)) for t in np.asarray(lane["time_s"])[usable]),
        heights_rsun=own,
        # The session's own model is always finite here, so every column has a value.
        low_rsun=np.nanmin(heights, axis=0),
        high_rsun=np.nanmax(heights, axis=0),
        model=model,
        fold=fold,
        harmonic_number=int(lane["harmonic_number"]),
    )


def front_track(key: str, rows: Iterable[Sequence[Any]], *, order: int = 1) -> FrontTrack | None:
    """A track from ``(time, height R☉[, 1σ error R☉])`` rows; None without a usable one."""
    kept = []
    for row in rows:
        when, height = row[0], row[1]
        error = row[2] if len(row) > 2 else None
        if not isinstance(when, datetime) or height is None or not math.isfinite(float(height)):
            continue
        kept.append((when.replace(tzinfo=None), float(height), math.nan if error is None else float(error)))
    if not kept:
        return None
    times, heights, errors = zip(*kept)
    known = any(math.isfinite(error) and error > 0 for error in errors)
    return FrontTrack(
        key, HeightTimeSeries.build(FRONT_LABELS[key], times, heights, errors if known else None, order=max(1, int(order)))
    )


# --- Comparing them -------------------------------------------------------------


def _t95(dof: int) -> float:
    from scipy.stats import t

    return float(t.ppf(0.975, dof))


def height_at(series: HeightTimeSeries, when: Sequence[datetime]) -> tuple[np.ndarray, np.ndarray] | None:
    """The fitted height and the half width of its 95% range (R☉) at each moment.

    The range comes from the scatter of the points about the fit, with Student's
    t for the few points a CME track has, or from the points' own errors when
    those are wider. NaN when neither is known. None without a fit.
    """
    fit = fit_series(series)
    if fit is None or fit.coeffs_km is None:
        return None
    start = series.times[0]
    seconds = np.array([(t - start).total_seconds() for t in when], dtype=float)
    heights = np.polyval(fit.coeffs_km, seconds) / RSUN_KM
    order = int(fit.order)
    gradient = np.vander(seconds, order + 1)
    margins = []
    dof = int(fit.times_s.size) - (order + 1)
    if fit.covariance_km is not None and dof > 0:
        variance = np.einsum("ij,jk,ik->i", gradient, np.asarray(fit.covariance_km, dtype=float), gradient)
        margins.append(_t95(dof) * np.sqrt(np.clip(variance, 0.0, None)) / RSUN_KM)
    errors = np.asarray(series.errors_rsun, dtype=float) if series.errors_rsun is not None else np.array([])
    if errors.size and np.all(np.isfinite(errors) & (errors > 0)):
        # How far each point moves the fitted height, times that point's error.
        scale = max(float(np.max(np.abs(fit.times_s))), 1.0)
        weights = np.vander(seconds / scale, order + 1) @ np.linalg.pinv(np.vander(fit.times_s / scale, order + 1))
        margins.append(1.96 * np.sqrt(np.square(weights) @ np.square(errors)))
    margin = np.max(np.vstack(margins), axis=0) if margins else np.full(seconds.shape, np.nan)
    return heights, margin


def comparison_time(radio: RadioShock, track: FrontTrack) -> datetime:
    """The moment of the lane that needs the least extension of the CME's fit."""
    start, end = max(radio.times[0], track.start), min(radio.times[-1], track.end)
    if start <= end:
        return start + (end - start) / 2
    return radio.times[-1] if radio.times[-1] < track.start else radio.times[0]


def _verdict(low: float, high: float, front: float, margin: float) -> str:
    if low > front + margin:
        return ABOVE
    if high < front - margin:
        return BELOW
    return LEVEL


def _minutes(span: timedelta) -> str:
    minutes = span.total_seconds() / 60.0
    if minutes >= 90:
        return f"{minutes / 60.0:.1f} h"
    return f"{minutes:.0f} min" if minutes >= 1 else f"{span.total_seconds():.0f} s"


def _place(radio: RadioShock, track: FrontTrack, when: datetime, order: int) -> Comparison:
    """The shock against ``track`` fitted at one degree."""
    shock, low, high = radio.at(when)
    row = Comparison(track.key, when, shock, low, high, order=order)
    found = height_at(replace(track.series, order=order), [when])
    if found is None:
        need = order + 1
        return replace(row, reason=f"The {FIT_ORDER_NAMES[order].lower()} fit needs {need} or more recorded times.")
    front, margin = float(found[0][0]), float(found[1][0])
    row = replace(row, front_rsun=front, margin_rsun=margin)
    if front < 1.0:
        return replace(row, reason="Extended back to the burst, the fit falls below the Sun's surface. "
                                   "The CME must have sped up after the burst, so its height then is unknown.")
    if not math.isfinite(margin):
        return replace(row, reason=f"The fit's uncertainty needs {order + 2} or more recorded times.")
    if margin > MAX_RELATIVE_MARGIN * front:
        return replace(row, reason="The CME's fit is too uncertain at the time of the burst.")
    return replace(row, verdict=_verdict(low, high, front, margin))


def compare(radio: RadioShock, track: FrontTrack) -> Comparison:
    """Where the radio shock was against one recorded front."""
    when = comparison_time(radio, track)
    order = track.series.order
    row = _place(radio, track, when, order)
    if when < track.start:
        extended, side = track.start - when, "before the first"
    elif when > track.end:
        extended, side = when - track.end, "after the last"
    else:
        extended, side = timedelta(0), ""
    notes = []
    if extended and row.front_rsun >= 1.0:
        text = f"The CME's fit is extended to {_minutes(extended)} {side} recorded time"
        if extended > track.end - track.start:
            text += f", longer than the {_minutes(track.end - track.start)} it was tracked for, so treat it as rough"
        notes.append(text + ".")
    if track.key in PROJECTED and row.front_rsun >= 1.0:
        notes.append("The CME's heights are measured on the sky; the true heights can be greater.")
    if row.verdict != UNCLEAR:
        others = [_place(radio, track, when, other) for other in (1, 2, 3) if other != order]
        others = [other for other in others if other.verdict != UNCLEAR]
        changed = [other for other in others if other.verdict != row.verdict]
        apart = [other for other in others if abs(other.front_rsun - row.front_rsun) > row.margin_rsun]
        if changed:
            other = changed[0]
            notes.append(f"A {FIT_ORDER_NAMES[other.order].lower()} fit gives {height_text(other)} R☉ then, which would put "
                         f"the shock {_VERDICT_WORDS[other.verdict]} the front: the answer depends on the fit.")
        elif apart:
            notes.append(f"A {FIT_ORDER_NAMES[apart[0].order].lower()} fit gives {height_text(apart[0])} R☉ then, outside "
                         "this range, but the answer stays the same.")
    return replace(row, extended=extended, notes=tuple(notes))


def shock_cme_heights(radio: RadioShock | None, fronts: Iterable[FrontTrack | None], *,
                      main_key: str | None = None) -> ShockCMEHeights:
    """Everything the graph and the result need.

    ``main_key`` chooses the front the result is told for; without it (or when
    that front was not recorded) the first of :data:`FRONT_ORDER` that has a fit.
    """
    tracks = {track.key: track for track in fronts if track is not None}
    notes = []
    if radio is None:
        notes.append("No shock height yet: fit a Type II lane in the Analyzer first.")
    else:
        for key, track in list(tracks.items()):
            gap = max(track.start - radio.times[-1], radio.times[0] - track.end)
            if gap > MAX_GAP:
                notes.append(f"{track.label} is left out: it was recorded {_minutes(gap)} from the burst.")
                del tracks[key]
    ordered = tuple(tracks[key] for key in FRONT_ORDER if key in tracks)
    if not ordered:
        notes.append("No CME heights yet: record the CME's front in Solar Image Analysis or a fit in GCS CME Fitting.")
    comparisons = tuple(compare(radio, track) for track in ordered) if radio is not None else ()
    if main_key not in tracks:
        fitted = [row.key for row in comparisons if math.isfinite(row.front_rsun)]
        main_key = (fitted or [track.key for track in ordered] or [""])[0]
    return ShockCMEHeights(radio, ordered, comparisons, main_key, tuple(notes))


# --- In words -------------------------------------------------------------------


_VERDICT_WORDS = {ABOVE: "above", LEVEL: "level with", BELOW: "below"}

_SUGGESTIONS = {
    ABOVE: "This fits a shock ahead of the CME's nose.",
    LEVEL: "This fits a shock close to the CME's nose.",
    BELOW: "This fits a shock on the CME's flank.",
}


def range_text(low: float, high: float, digits: int = 2) -> str:
    low_text, high_text = f"{low:.{digits}f}", f"{high:.{digits}f}"
    return low_text if low_text == high_text else f"{low_text}–{high_text}"


def result_text(row: Comparison | None) -> str:
    """The answer in one sentence."""
    if row is None:
        return ""
    if row.verdict == UNCLEAR:
        return "The shock can't be placed against " + FRONT_NOUNS[row.key] + "."
    tail = ", within the uncertainties" if row.verdict == LEVEL else ""
    return f"The shock is {_VERDICT_WORDS[row.verdict]} {FRONT_NOUNS[row.key]}{tail}."


def suggestion_text(row: Comparison | None) -> str:
    """What the answer suggests about the shock, or why there is none."""
    if row is None:
        return ""
    if row.verdict == UNCLEAR:
        return row.reason
    return _SUGGESTIONS[row.verdict] if row.key != GCS_SHOCK else ""


def height_text(row: Comparison) -> str:
    """The front's height with its 95% range."""
    if not math.isfinite(row.front_rsun) or row.front_rsun < 1.0:
        return "—"
    text = f"{row.front_rsun:.2f}"
    return text + (f" ± {row.margin_rsun:.2f}" if math.isfinite(row.margin_rsun) else "")


def ratio_text(row: Comparison) -> str:
    if not math.isfinite(row.front_rsun) or row.front_rsun < 1.0:
        return "—"
    limits = row.ratio_range
    return f"{row.ratio:.2f}" + (f" ({range_text(*limits)})" if limits is not None else "")


def comparison_rows(result: ShockCMEHeights) -> list[tuple[str, str, str, str, str, str]]:
    """One row per front, as :data:`COMPARISON_HEADERS` names the columns."""
    return [
        (
            FRONT_LABELS[row.key],
            f"{row.when:%H:%M:%S}",
            f"{row.shock_rsun:.2f} ({range_text(row.shock_low_rsun, row.shock_high_rsun)})",
            height_text(row),
            ratio_text(row),
            {ABOVE: "Above", LEVEL: "Level", BELOW: "Below", UNCLEAR: "Unclear"}[row.verdict],
        )
        for row in result.comparisons
    ]


COMPARISON_HEADERS = ("Compared with", "Time (UT)", "Shock (R☉)", "CME (R☉)", "Shock / CME", "Shock is")


def report_caption(result: ShockCMEHeights) -> str:
    """The graph's caption in the PDF report: the answer, the numbers and the limits."""
    row = result.main
    if row is None:
        return ""
    parts = [result_text(row), suggestion_text(row)]
    if row.front_rsun >= 1.0:
        parts.append(f"At {row.when:%H:%M:%S} UT the shock is at {row.shock_rsun:.2f} R☉ "
                     f"({range_text(row.shock_low_rsun, row.shock_high_rsun)} over five density models) and the front at "
                     f"{height_text(row)} R☉ (95% range); shock / CME = {ratio_text(row)}.")
    parts.extend(row.notes)
    parts.append(CAVEAT)
    return " ".join(part for part in parts if part)


#: One line per plotted value, for the saved table.
DATA_HEADERS = ("series", "kind", "time_utc", "height_rsun", "low_rsun", "high_rsun", "error_1sigma_rsun")


def data_rows(result: ShockCMEHeights, *, samples: int = 60) -> list[tuple]:
    """Every drawn value; ``low``/``high`` are the models' spread or the fit's 95% range."""
    rows: list[tuple] = []

    def stamp(when: datetime) -> str:
        return when.isoformat(sep=" ", timespec="milliseconds")

    def number(value: float) -> float | str:
        return round(float(value), 5) if math.isfinite(value) else ""

    if result.radio is not None:
        radio = result.radio
        for index in np.unique(np.linspace(0, len(radio.times) - 1, samples).astype(int)):
            rows.append((radio.label, "radio", stamp(radio.times[index]), number(radio.heights_rsun[index]),
                         number(radio.low_rsun[index]), number(radio.high_rsun[index]), ""))
    for track in result.fronts:
        errors = track.series.errors_rsun or [math.nan] * len(track.series.times)
        for when, height, error in zip(track.series.times, track.series.heights_rsun, errors):
            rows.append((track.label, "measured", stamp(when), number(height), "", "", number(error)))
        curve = _curve(result.radio, track, samples)
        if curve is not None:
            for when, height, margin in zip(*curve):
                rows.append((track.label, f"{FIT_ORDER_NAMES[track.series.order].lower()} fit", stamp(when), number(height),
                             number(height - margin), number(height + margin), ""))
    return rows


# --- The graph ------------------------------------------------------------------


@dataclass(frozen=True)
class HeightsPalette:
    """The graph's colours: Origin's on white for saved graphs, the theme's on screen."""

    background: str = "#ffffff"
    text: str = "#000000"
    radio: str = "#FF0000"
    fronts: Mapping[str, str] = field(
        default_factory=lambda: {GCS: "#0000FF", PICKS: "#000000", CIRCLES: "#800080", GCS_SHOCK: "#008000"}
    )


def dark_heights_palette(background: str, text: str) -> HeightsPalette:
    return HeightsPalette(background, text, "#ff7b72",
                          {GCS: "#79b8ff", PICKS: text, CIRCLES: "#d2a8ff", GCS_SHOCK: "#7ee787"})


_MARKERS = {GCS: "o", PICKS: "s", CIRCLES: "D", GCS_SHOCK: "^"}


def _tint(colour: str, background: str, share: float = 0.22) -> str:
    """``colour`` mixed into the page: opaque, because EPS has no transparency."""
    from matplotlib.colors import to_hex, to_rgb

    front, back = np.array(to_rgb(colour)), np.array(to_rgb(background))
    return to_hex(share * front + (1.0 - share) * back)


def _curve(radio: RadioShock | None, track: FrontTrack, samples: int):
    """The fit from the burst to the end of the track: times, heights and 95% half widths."""
    start, end = track.start, track.end
    if radio is not None:
        start, end = min(start, radio.times[0]), max(end, radio.times[-1])
    times = [start + (end - start) * float(share) for share in np.linspace(0.0, 1.0, samples)]
    found = height_at(track.series, times)
    return None if found is None else (times, found[0], found[1])


def draw_heights(ax: Any, result: ShockCMEHeights, palette: HeightsPalette, *, burst_only: bool = False) -> None:
    """Draw both sides on ``ax``. ``burst_only`` looks at the minutes around the radio lane."""
    import matplotlib.dates as mdates

    radio = result.radio
    view = None
    if burst_only and radio is not None:
        pad = max((radio.times[-1] - radio.times[0]) * 0.5, timedelta(minutes=2))
        view = radio.times[0] - pad, radio.times[-1] + pad
    tops: list[float] = []
    for track in result.fronts:
        colour = palette.fronts[track.key]
        curve = _curve(radio, track, 240)
        if curve is not None:
            times, heights, margins = curve
            inside = np.array([track.start <= when <= track.end for when in times])
            if track.key == result.main_key and np.isfinite(margins).all():
                ax.fill_between(times, heights - margins, heights + margins, color=_tint(colour, palette.background, 0.16),
                                linewidth=0, label=f"{track.label}: 95% range of the fit", zorder=1)
            name = FIT_ORDER_NAMES[track.series.order].lower()
            ax.plot(times, np.where(inside, heights, np.nan), color=colour, lw=1.6, zorder=3)
            ax.plot(times, np.where(inside, np.nan, heights), color=colour, lw=1.4, ls="--", zorder=3,
                    label=None if inside.all() else f"{track.label}: {name} fit, extended")
            if view is not None:
                tops.extend(value for when, value in zip(times, heights) if view[0] <= when <= radio.times[-1])
        series = track.series
        errors = np.asarray(series.errors_rsun, dtype=float) if series.errors_rsun is not None else None
        if errors is not None:
            errors = np.where(np.isfinite(errors), errors, 0.0)
        seen = [h for when, h in zip(series.times, series.heights_rsun) if view is None or view[0] <= when <= view[1]]
        tops.extend(seen)
        ax.errorbar(list(series.times), series.heights_rsun, yerr=errors, fmt=_MARKERS[track.key], ms=6.5, color=colour,
                    ecolor=colour, elinewidth=1.0, capsize=3, label=track.label if seen else None, zorder=4)
    if radio is not None:
        times = list(radio.times)
        ax.fill_between(times, radio.low_rsun, radio.high_rsun, color=_tint(palette.radio, palette.background, 0.30),
                        linewidth=0, label="Radio shock, five density models", zorder=2)
        ax.plot(times, radio.heights_rsun, color=palette.radio, lw=2.4, label=radio.label, zorder=5)

    starts = [track.start for track in result.fronts] + ([radio.times[0]] if radio is not None else [])
    ends = [track.end for track in result.fronts] + ([radio.times[-1]] if radio is not None else [])
    if not starts:
        ax.text(0.5, 0.5, "Nothing to draw yet", ha="center", va="center", transform=ax.transAxes, color=palette.text)
        ax.set_xticks([])
        ax.set_yticks([])
        return
    if radio is not None:
        tops.append(float(np.max(radio.high_rsun)))
    if view is not None:
        start, end = view
    else:
        start, end = min(starts), max(ends)
        pad = max((end - start) * 0.04, timedelta(seconds=30))
        start, end = start - pad, end + pad
    # From the Sun's surface up: a fit extended below it is not a height. The
    # burst fills its close-up, so the legend gets room of its own there.
    ax.set_ylim(1.0, 1.0 + max(max(tops) - 1.0, 0.1) * (1.1 if view is None else 1.6))
    ax.set_xlim(start, end)
    locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
    ax.xaxis.set_major_locator(locator)
    seconds = end - start < timedelta(minutes=6)
    same_day = start.date() == end.date()
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S" if seconds else "%H:%M" if same_day else "%m-%d %H:%M"))
    ax.set_xlabel(f"Time (UT), {start:%Y-%m-%d}" if same_day else "Time (UT)")
    ax.set_ylabel("Height from the Sun's centre (R☉)")


def legend_entries(ax: Any) -> tuple[list, list]:
    """The legend with the radio shock first, then what was measured, then the fits."""
    handles, labels = ax.get_legend_handles_labels()

    def rank(label: str) -> int:
        return 0 if label.startswith("Radio shock (") else 1 if label.startswith("Radio") else 3 if ":" in label else 2

    order = sorted(range(len(labels)), key=lambda index: rank(labels[index]))
    return [handles[index] for index in order], [labels[index] for index in order]


def heights_figure(result: ShockCMEHeights, *, burst_only: bool = False, title: str = "", width_in: float = 7.2,
                   height_in: float = 5.0, dpi: float = 100.0) -> Any:
    """The graph for saving and for the PDF report, in the OriginPro style."""
    from matplotlib.figure import Figure
    from matplotlib.ticker import AutoMinorLocator

    with origin_style():
        fig = Figure(figsize=(width_in, height_in), dpi=dpi)
        ax = fig.add_subplot(1, 1, 1)
        fig.subplots_adjust(left=0.12, right=0.96, bottom=0.13, top=0.90 if title else 0.96)
        if title:
            ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
        draw_heights(ax, result, HeightsPalette(), burst_only=burst_only)
        style_origin_axes(ax)
        ax.xaxis.set_minor_locator(AutoMinorLocator(2))
        if result.radio is not None or result.fronts:
            handles, labels = legend_entries(ax)
            origin_legend(ax, handles=handles, labels=labels, loc="best", fontsize=8.5)
    return fig


def heights_title(result: ShockCMEHeights) -> str:
    when = result.radio.times[0] if result.radio is not None else (result.fronts[0].start if result.fronts else None)
    return "Shock and CME heights" + (f", {when:%Y-%m-%d}" if when is not None else "")
