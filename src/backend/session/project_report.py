"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
import io
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from src.backend.radio.density_models import density_model_label
from src.backend.radio.density_models import density_model_label
from src.backend.session.analysis_session import type_ii_session_summary
from src.backend.session.type_ii_events import (
    SPEED_MODES,
    method_text,
    model_comparison,
    model_range_text,
    repeat_texts,
    repeatability,
    speed_values,
    value_with_error,
)


ProgressCallback = Callable[[int, str], None]


class ReportGenerationCancelled(RuntimeError):
    pass


@dataclass(init=False)
class ProjectReportFigure:
    title: str
    source_filename: str = ""
    caption: str = ""
    png_bytes: bytes | None = None
    image_path: str = ""
    availability_note: str = ""

    def __init__(
        self,
        title: str,
        *,
        source_filename: str = "",
        caption: str = "",
        png_bytes: bytes | None = None,
        image_png: bytes | None = None,
        image_path: str = "",
        availability_note: str = "",
    ):
        self.title = str(title or "Figure")
        self.source_filename = str(source_filename or "")
        self.caption = str(caption or "")
        self.png_bytes = png_bytes if png_bytes is not None else image_png
        self.image_path = str(image_path or "")
        self.availability_note = str(availability_note or "")

    @property
    def image_png(self) -> bytes | None:
        return self.png_bytes

    @image_png.setter
    def image_png(self, value: bytes | None) -> None:
        self.png_bytes = value


@dataclass
class ProjectReportSection:
    """A section another window contributes: Solar Image Analysis, GCS CME fitting.

    ``table`` is ``(headers, rows)`` for a multi-column table (the recorded
    fits, say); ``pairs`` are key/value rows as in the other sections.
    """

    title: str
    pairs: Sequence[tuple[str, Any]] = field(default_factory=tuple)
    figures: Sequence[ProjectReportFigure] = field(default_factory=tuple)
    table: tuple[Sequence[str], Sequence[Sequence[Any]]] | None = None
    table_title: str = ""
    notes: Sequence[str] = field(default_factory=tuple)


@dataclass
class ProjectReportInput:
    title: str
    app: Mapping[str, Any] = field(default_factory=dict)
    data_source: Mapping[str, Any] = field(default_factory=dict)
    processing: Mapping[str, Any] = field(default_factory=dict)
    rfi: Mapping[str, Any] = field(default_factory=dict)
    annotations: Sequence[Mapping[str, Any]] = field(default_factory=tuple)
    light_curve: Mapping[str, Any] = field(default_factory=dict)
    analysis_session: Mapping[str, Any] | None = None
    analysis_row: Mapping[str, Any] = field(default_factory=dict)
    #: Every named analysis session: ``{"name", "session"}`` (a flat session).
    #: Empty for a project from before named sessions (``analysis_session`` alone).
    analysis_sessions: Sequence[Mapping[str, Any]] = field(default_factory=tuple)
    #: Every band-splitting event: ``{"name", "upper_session", "lower_session",
    #: "source_session", "results"}``.
    type_ii_events: Sequence[Mapping[str, Any]] = field(default_factory=tuple)
    project_path: str = ""
    fits_primary: str = ""
    station: str = ""
    date_obs: str = ""
    generated_at: str = ""
    selected_header: Mapping[str, Any] = field(default_factory=dict)
    full_header: str = ""
    figures: Sequence[ProjectReportFigure] = field(default_factory=tuple)
    #: The event story (:class:`~src.backend.session.event_story.EventStory`), when one could be told.
    event_story: Any = None
    #: Its figures, in order: the event chain, the event overview, the geomagnetic response.
    story_figures: Sequence[ProjectReportFigure] = field(default_factory=tuple)
    #: What the story is missing and why (a catalog that could not be fetched, say).
    story_notes: Sequence[str] = field(default_factory=tuple)
    #: False for a project without a radio spectrum: its data, processing,
    #: analysis and FITS-header sections are left out.
    has_radio: bool = True
    #: Solar Image Analysis and GCS sections, after the radio ones.
    sections: Sequence[ProjectReportSection] = field(default_factory=tuple)


@dataclass
class ProjectReportResult:
    path: str
    file_size: int
    figures_written: int


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _emit(progress_cb: ProgressCallback | None, value: int, text: str) -> None:
    if progress_cb is not None:
        progress_cb(int(value), str(text))


def _as_mapping(value: Any) -> dict[str, Any]:
    return dict(value or {}) if isinstance(value, Mapping) else {}


def _fmt_number(value: Any, digits: int = 5) -> str:
    if value is None:
        return "Not available"
    if isinstance(value, str) and value == "":
        return "Not available"
    try:
        f = float(value)
    except Exception:
        return str(value)
    if not math.isfinite(f):
        return "Not available"
    return f"{f:.{digits}g}"


def _fmt_value(value: Any) -> str:
    if value is None:
        return "Not available"
    if isinstance(value, str) and value == "":
        return "Not available"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (np.bool_,)):
        return "Yes" if bool(value) else "No"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return _fmt_number(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        if not value:
            return "Not available"
        parts = [f"{k}: {_fmt_value(v)}" for k, v in value.items()]
        return "; ".join(parts)
    if isinstance(value, (list, tuple, set, np.ndarray)):
        try:
            values = list(value.tolist()) if isinstance(value, np.ndarray) else list(value)
        except Exception:
            return str(value)
        if not values:
            return "Not available"
        preview = ", ".join(_fmt_value(item) for item in values[:8])
        if len(values) > 8:
            preview += f", ... ({len(values)} total)"
        return preview
    return str(value)


def _safe_para_text(value: Any) -> str:
    return escape(_fmt_value(value)).replace("\n", "<br/>")


def _import_reportlab():
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            Image,
            KeepTogether,
            PageBreak,
            Paragraph,
            Preformatted,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
    except Exception as exc:
        raise RuntimeError(
            "ReportLab is required to generate PDF project reports. "
            "Install it with: python3 -m pip install reportlab"
        ) from exc
    return {
        "colors": colors,
        "TA_CENTER": TA_CENTER,
        "A4": A4,
        "ParagraphStyle": ParagraphStyle,
        "getSampleStyleSheet": getSampleStyleSheet,
        "inch": inch,
        "Image": Image,
        "KeepTogether": KeepTogether,
        "PageBreak": PageBreak,
        "Paragraph": Paragraph,
        "Preformatted": Preformatted,
        "SimpleDocTemplate": SimpleDocTemplate,
        "Spacer": Spacer,
        "Table": Table,
        "TableStyle": TableStyle,
    }


def _make_styles(rl):
    styles = rl["getSampleStyleSheet"]()
    ParagraphStyle = rl["ParagraphStyle"]
    TA_CENTER = rl["TA_CENTER"]
    colors = rl["colors"]
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=27,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#111827"),
            spaceAfter=16,
        )
    )
    styles.add(
        ParagraphStyle(
            name="ReportSubtitle",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#4b5563"),
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SmallText",
            parent=styles["Normal"],
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor("#374151"),
            wordWrap="CJK",
        )
    )
    styles.add(
        ParagraphStyle(
            name="TableKey",
            parent=styles["SmallText"],
            fontName="Helvetica-Bold",
            textColor=colors.HexColor("#111827"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="Caption",
            parent=styles["SmallText"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#6b7280"),
            spaceAfter=8,
        )
    )
    styles["Heading1"].textColor = colors.HexColor("#111827")
    styles["Heading2"].textColor = colors.HexColor("#1f2937")
    styles["Heading2"].spaceBefore = 10
    styles["Heading2"].spaceAfter = 7
    styles["Normal"].wordWrap = "CJK"
    return styles


#: The reports' typeface: DejaVu Sans, from matplotlib's own data directory.
_FONT_FACES = {
    "DejaVuSans": "DejaVuSans.ttf",
    "DejaVuSans-Bold": "DejaVuSans-Bold.ttf",
    "DejaVuSans-Oblique": "DejaVuSans-Oblique.ttf",
    "DejaVuSans-BoldOblique": "DejaVuSans-BoldOblique.ttf",
}


def register_report_font() -> tuple[str, str]:
    """Register DejaVu Sans with ReportLab; returns its regular and bold names.

    ReportLab's built-in Helvetica covers Latin-1 only, so "R☉", "α", "→", "−"
    and "≈" would print as empty boxes. DejaVu Sans has them all and is always
    present: matplotlib ships it (and so does every build).
    """
    import matplotlib
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    root = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    registered = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in _FONT_FACES.items():
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(root / filename)))
    pdfmetrics.registerFontFamily(
        "DejaVuSans",
        normal="DejaVuSans",
        bold="DejaVuSans-Bold",
        italic="DejaVuSans-Oblique",
        boldItalic="DejaVuSans-BoldOblique",
    )
    return "DejaVuSans", "DejaVuSans-Bold"


def report_styles(rl) -> Any:
    """The report's paragraph styles, in a typeface with the reports' symbols."""
    styles = _make_styles(rl)
    try:
        regular, bold = register_report_font()
    except Exception:
        return styles  # Helvetica still lays the report out; only the symbols go missing.
    for style in styles.byName.values():
        for attribute in ("fontName", "bulletFontName"):
            current = str(getattr(style, attribute, "") or "")
            if current:
                setattr(style, attribute, bold if "Bold" in current else regular)
    return styles


def _pair_table(rl, styles, pairs: Sequence[tuple[str, Any]], width: float):
    Paragraph = rl["Paragraph"]
    Table = rl["Table"]
    TableStyle = rl["TableStyle"]
    colors = rl["colors"]
    rows = []
    for key, value in pairs:
        rows.append(
            [
                Paragraph(_safe_para_text(key), styles["TableKey"]),
                Paragraph(_safe_para_text(value), styles["SmallText"]),
            ]
        )
    if not rows:
        rows = [[Paragraph("Status", styles["TableKey"]), Paragraph("Not available", styles["SmallText"])]]
    table = Table(rows, colWidths=[width * 0.32, width * 0.68], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d7dce3")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f6fa")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _section(story: list[Any], rl, styles, title: str) -> None:
    story.append(rl["Paragraph"](escape(title), styles["Heading2"]))


def _available_pairs(mapping: Mapping[str, Any], keys: Sequence[tuple[str, str]]) -> list[tuple[str, Any]]:
    src = _as_mapping(mapping)
    return [(label, src.get(key)) for label, key in keys]


def _fit_equation_text(fit: Mapping[str, Any], t0_s: Any = 0.0) -> str | None:
    try:
        a = float(fit.get("a"))
        b = abs(float(fit.get("b")))
    except Exception:
        return None
    try:
        t0 = float(t0_s or 0.0)
    except (TypeError, ValueError):
        t0 = 0.0
    if t0:
        return f"f(x) = {_fmt_number(a)} * (x - {_fmt_number(t0)})^-{_fmt_number(b)}"
    return f"f(x) = {_fmt_number(a)} * x^-{_fmt_number(b)}"


def _analysis_pairs(report: ProjectReportInput) -> list[tuple[str, Any]]:
    return _session_pairs(report.analysis_session, report.analysis_row)


def _session_pairs(session: Mapping[str, Any] | None, row: Mapping[str, Any] | None = None) -> list[tuple[str, Any]]:
    row = _as_mapping(row)
    sess = _as_mapping(session)
    analyzer = _as_mapping(sess.get("analyzer"))
    fit = _as_mapping(analyzer.get("fit_params"))
    shock = _as_mapping(analyzer.get("shock_summary"))
    pairs = [
        ("Analysis run ID", sess.get("analysis_run_id")),
        ("Fit equation", _fit_equation_text(fit, analyzer.get("t0_s"))),
        ("R2", fit.get("r2", row.get("fit_r2"))),
        ("RMSE", fit.get("rmse", row.get("fit_rmse"))),
        ("Density model", density_model_label(analyzer.get("density_model"))),
        ("Fold", analyzer.get("fold", row.get("fold"))),
        ("Fundamental", _as_mapping(sess.get("max_intensity")).get("fundamental", row.get("fundamental"))),
        ("Harmonic", _as_mapping(sess.get("max_intensity")).get("harmonic", row.get("harmonic"))),
        ("Average frequency (MHz)", shock.get("avg_freq_mhz", row.get("avg_freq_mhz"))),
        ("Average drift (MHz/s)", shock.get("avg_drift_mhz_s", row.get("avg_drift_mhz_s"))),
        ("Initial shock speed (km/s)", shock.get("initial_shock_speed_km_s", row.get("initial_shock_speed_km_s"))),
        ("Average shock speed (km/s)", shock.get("avg_shock_speed_km_s", row.get("avg_shock_speed_km_s"))),
        ("Average shock height (Rs)", shock.get("avg_shock_height_rs", row.get("avg_shock_height_rs"))),
    ]
    return pairs


def _type_ii_pairs(session: Mapping[str, Any] | None) -> list[tuple[str, Any]]:
    type_ii = _as_mapping(_as_mapping(session).get("type_ii"))
    method = method_text(type_ii, type_ii.get("sessions") or ())
    return _type_ii_result_pairs(type_ii.get("results"), type_ii.get("analysis_inputs"), method=method)


def _with_error(results: Mapping[str, Any], key: str, error_key: str) -> Any:
    """``1.274 ± 0.0038``, or the value alone when its error is not known."""
    text = value_with_error(results.get(key), results.get(error_key))
    return text if "±" in text else results.get(key)


#: Label, value and error of the band-splitting results; the second two are given per shock speed.
#: Above the table of a spectrum that was read back from a picture.
IMAGE_SOURCE_NOTE = (
    "This spectrum was read from the colours of an image and not from receiver data. Positions in time and frequency "
    "are as good as the pixels of the image. Intensities at the strong end of the colour scale are clipped, so their "
    "true peak is unknown."
)

_TYPE_II_RATIOS = (
    ("Compression ratio", "compression_ratio", "compression_ratio_err"),
    ("Alfven Mach number", "alfven_mach_number", "alfven_mach_number_err"),
)
_TYPE_II_SPEED_RESULTS = (
    ("Alfven speed", "km/s", "alfven_speed_km_s", "alfven_speed_err_km_s"),
    ("Magnetic field", "G", "magnetic_field_g", "magnetic_field_err_g"),
)


def _type_ii_result_pairs(
    results: Mapping[str, Any] | None, inputs: Mapping[str, Any] | None = None, *, method: str = ""
) -> list[tuple[str, Any]]:
    results = _as_mapping(results)
    by_speed = speed_values(results, inputs)
    return [
        ("Start time (s)", results.get("start_time_s")),
        ("End time (s)", results.get("end_time_s")),
        ("Bandwidth (MHz)", results.get("bandwidth_mhz")),
        *((label, _with_error(results, key, error_key)) for label, key, error_key in _TYPE_II_RATIOS),
        *(
            (f"{label}, {mode} shock speed ({unit})", _with_error(by_speed[mode], key, error_key))
            for label, unit, key, error_key in _TYPE_II_SPEED_RESULTS
            for mode in SPEED_MODES
        ),
        *([("Method", method)] if method else []),
        ("Warning", results.get("warning")),
    ]


def _type_ii_models(session: Mapping[str, Any] | None) -> dict[str, Any]:
    """The density-model comparison of the only band-splitting event."""
    session = _as_mapping(session)
    type_ii = _as_mapping(session.get("type_ii"))
    shown = type_ii_session_summary(session, session_id="shown", name="", color="")
    return model_comparison(type_ii, type_ii.get("sessions") or (), session=shown)


def _add_model_comparison(story: list[Any], rl, styles, comparison: Mapping[str, Any] | None, width: float) -> None:
    """V_A and B with each density model, and how far they spread."""
    comparison = _as_mapping(comparison)
    rows = list(comparison.get("rows") or [])
    if not rows:
        return
    Paragraph, Spacer, inch = rl["Paragraph"], rl["Spacer"], rl["inch"]

    def _pair(row, key: str, digits: int) -> str:
        cells = [row[mode].get(key) for mode in SPEED_MODES]
        return " / ".join("–" if value is None else f"{value:.{digits}f}" for value in cells)

    block = [
        Paragraph("Density models compared", styles["Heading3"]),
        Paragraph(
            f"Initial / average shock speed, {int(comparison.get('fold') or 1)}-fold. * marks the model used above. "
            "X and M_A do not depend on the model; B changes only through the shock speed.",
            styles["SmallText"],
        ),
        _grid_table(
            rl, styles,
            ("Density model", "Shock speed (km/s)", "V_A (km/s)", "B (G)"),
            [
                [
                    density_model_label(row["density_model"])
                    + (" *" if row["density_model"] == comparison.get("density_model") else ""),
                    _pair(row, "shock_speed_km_s", 0),
                    _pair(row, "alfven_speed_km_s", 0),
                    _pair(row, "magnetic_field_g", 3),
                ]
                for row in rows
            ],
            width,
        ),
    ]
    for mode in SPEED_MODES:
        text = model_range_text(comparison, mode)
        if text:
            block.append(Paragraph(f"Range between the models, {mode} speed: {text}.", styles["SmallText"]))
    block.append(Spacer(1, 0.1 * inch))
    story.append(rl["KeepTogether"](block))


def _type_ii_repeats(session: Mapping[str, Any] | None) -> dict[str, Any]:
    """The repeated picks of the only band-splitting event."""
    type_ii = _as_mapping(_as_mapping(session).get("type_ii"))
    events = [event for event in (type_ii.get("events") or []) if isinstance(event, Mapping)]
    return repeatability(events[0], type_ii.get("sessions") or ()) if len(events) == 1 else {}


def _add_repeatability(story: list[Any], rl, styles, repeats: Mapping[str, Any] | None, width: float) -> None:
    """The spread of the repeated picks, beside the error of the results."""
    rows = [row for row in (_as_mapping(repeats).get("rows") or []) if row["spread"] is not None]
    if not rows:
        return
    Paragraph, Spacer, inch = rl["Paragraph"], rl["Spacer"], rl["inch"]
    block = [
        Paragraph("Repeated picks", styles["Heading3"]),
        Paragraph(
            f"The same lanes picked {len(rows[0]['values'])} times. The spread is the standard deviation of the "
            "attempts; the shock speed is the same in all of them, so it covers the band picking only.",
            styles["SmallText"],
        ),
        _grid_table(
            rl, styles,
            ("Value", "Mean", "Spread", "Error of the results"),
            [
                [
                    f"{row['name']}" + (f", {row['speed_mode']} shock speed" if row["speed_mode"] else "")
                    + (f" ({row['unit']})" if row["unit"] else ""),
                    *("–" if text == "—" else text for text in repeat_texts(row)),
                ]
                for row in rows
            ],
            width,
        ),
        Spacer(1, 0.1 * inch),
    ]
    story.append(rl["KeepTogether"](block))


def _session_overview_rows(sessions: Sequence[Mapping[str, Any]]) -> list[list[Any]]:
    rows = []
    for entry in sessions:
        sess = _as_mapping(_as_mapping(entry).get("session"))
        analyzer = _as_mapping(sess.get("analyzer"))
        fit = _as_mapping(analyzer.get("fit_params"))
        shock = _as_mapping(analyzer.get("shock_summary"))
        rows.append([
            _as_mapping(entry).get("name") or "",
            _fit_equation_text(fit, analyzer.get("t0_s")) or "Not fitted",
            _fmt_number(fit.get("r2"), 4) if fit.get("r2") is not None else "",
            _fmt_number(shock.get("start_freq_mhz"), 5) if shock.get("start_freq_mhz") is not None else "",
            _fmt_number(shock.get("avg_shock_speed_km_s"), 5) if shock.get("avg_shock_speed_km_s") is not None else "",
            _fmt_number(shock.get("avg_shock_height_rs"), 4) if shock.get("avg_shock_height_rs") is not None else "",
            analyzer.get("fold", ""),
        ])
    return rows


def _event_overview_rows(events: Sequence[Mapping[str, Any]]) -> list[list[Any]]:
    rows = []
    for entry in events:
        event = _as_mapping(entry)
        results = _as_mapping(event.get("results"))
        by_speed = speed_values(results, event.get("analysis_inputs"))
        rows.append([
            event.get("name") or "",
            event.get("upper_session") or "",
            event.get("lower_session") or "",
            *(
                _fmt_number(results[key], 4) if results.get(key) is not None else ""
                for _label, key, _error_key in _TYPE_II_RATIOS
            ),
            *(
                " / ".join(
                    _fmt_number(by_speed[mode][key], 4) if by_speed[mode][key] is not None else "–"
                    for mode in SPEED_MODES
                )
                if any(by_speed[mode][key] is not None for mode in SPEED_MODES)
                else ""
                for _label, _unit, key, _error_key in _TYPE_II_SPEED_RESULTS
            ),
        ])
    return rows


def _add_named_analysis(story: list[Any], rl, styles, report: ProjectReportInput, width: float) -> None:
    """Overview tables, then one part per named session and per band-splitting event."""
    Paragraph = rl["Paragraph"]
    Spacer = rl["Spacer"]
    KeepTogether = rl["KeepTogether"]
    inch = rl["inch"]
    sessions = [entry for entry in list(report.analysis_sessions or []) if isinstance(entry, Mapping)]
    events = [entry for entry in list(report.type_ii_events or []) if isinstance(entry, Mapping)]

    _section(story, rl, styles, "Analysis Overview")
    if sessions:
        story.append(Paragraph("Analysis sessions", styles["Heading3"]))
        story.append(_grid_table(
            rl, styles,
            ("Session", "Fit", "R2", "Start freq. (MHz)", "Avg speed (km/s)", "Avg height (Rs)", "Fold"),
            _session_overview_rows(sessions),
            width,
        ))
        story.append(Spacer(1, 0.12 * inch))
    if events:
        story.append(Paragraph("Type II band-splitting events", styles["Heading3"]))
        story.append(Paragraph(
            "V_A and B are given for the initial / the average shock speed.", styles["SmallText"]
        ))
        story.append(_grid_table(
            rl, styles,
            ("Event", "Upper band", "Lower band", "X", "M_A", "V_A (km/s)", "B (G)"),
            _event_overview_rows(events),
            width,
        ))
        story.append(Spacer(1, 0.12 * inch))

    for entry in sessions:
        block = [Paragraph(f"Session {escape(str(entry.get('name') or ''))}", styles["Heading3"])]
        block.append(_pair_table(rl, styles, _session_pairs(entry.get("session")), width))
        block.append(Spacer(1, 0.1 * inch))
        story.append(KeepTogether(block))
    for entry in events:
        pairs = [
            ("Upper band session", entry.get("upper_session")),
            ("Lower band session", entry.get("lower_session")),
            ("Analyzer inputs from", entry.get("source_session")),
        ] + _type_ii_result_pairs(entry.get("results"), entry.get("analysis_inputs"), method=str(entry.get("method") or ""))
        block = [Paragraph(f"Type II event {escape(str(entry.get('name') or ''))}", styles["Heading3"])]
        block.append(_pair_table(rl, styles, pairs, width))
        block.append(Spacer(1, 0.1 * inch))
        story.append(KeepTogether(block))
        _add_model_comparison(story, rl, styles, entry.get("models"), width)
        _add_repeatability(story, rl, styles, entry.get("repeats"), width)


def _fit_image(rl, image_bytes: bytes, max_width: float, max_height: float):
    Image = rl["Image"]
    img = Image(io.BytesIO(image_bytes))
    width = float(getattr(img, "imageWidth", 0) or 1)
    height = float(getattr(img, "imageHeight", 0) or 1)
    scale = min(max_width / width, max_height / height, 1.0)
    img.drawWidth = width * scale
    img.drawHeight = height * scale
    return img


def _draw_header_footer(report_title: str, rl):
    colors = rl["colors"]
    A4 = rl["A4"]
    inch = rl["inch"]

    def _inner(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#d7dce3"))
        canvas.setLineWidth(0.4)
        canvas.line(doc.leftMargin, 0.55 * inch, A4[0] - doc.rightMargin, 0.55 * inch)
        canvas.setFillColor(colors.HexColor("#6b7280"))
        canvas.setFont("Helvetica", 8)
        if canvas.getPageNumber() > 1:
            canvas.drawString(doc.leftMargin, A4[1] - 0.45 * inch, report_title[:90])
        canvas.drawRightString(A4[0] - doc.rightMargin, 0.35 * inch, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()

    return _inner


def _add_story_styles(rl, styles) -> None:
    ParagraphStyle = rl["ParagraphStyle"]
    colors = rl["colors"]
    styles.add(ParagraphStyle(
        name="StoryHeadline", parent=styles["Normal"], fontSize=10.5, leading=15,
        textColor=colors.HexColor("#111827"), backColor=colors.HexColor("#f3f6fa"),
        borderColor=colors.HexColor("#d7dce3"), borderWidth=0.5, borderPadding=(8, 9, 8, 9),
        spaceBefore=6, spaceAfter=14,
    ))
    styles.add(ParagraphStyle(
        name="StoryChain", parent=styles["SmallText"], fontSize=8.5, leading=11,
        textColor=colors.HexColor("#4b5563"), spaceAfter=6,
    ))
    styles.add(ParagraphStyle(name="StoryChapter", parent=styles["Heading3"], spaceBefore=8, spaceAfter=3))
    styles.add(ParagraphStyle(name="StoryText", parent=styles["Normal"], fontSize=9.2, leading=13, spaceAfter=4))


def _figure_block(rl, styles, figure: ProjectReportFigure, width: float, max_height: float) -> tuple[list[Any], int]:
    """A titled figure (or its availability note), with source and caption."""
    Paragraph = rl["Paragraph"]
    block: list[Any] = [Paragraph(escape(str(figure.title or "Figure")), styles["Heading3"])]
    image_bytes = figure.png_bytes
    if image_bytes is None and figure.image_path:
        try:
            image_bytes = Path(figure.image_path).read_bytes()
        except Exception:
            image_bytes = None
    written = 0
    if image_bytes:
        try:
            block.append(_fit_image(rl, image_bytes, width, max_height))
            written = 1
        except Exception as exc:
            block.append(Paragraph(f"Figure could not be embedded: {escape(str(exc))}", styles["SmallText"]))
    else:
        block.append(Paragraph(escape(str(figure.availability_note or "Not available")), styles["SmallText"]))
    if figure.source_filename:
        block.append(Paragraph(f"Source: {escape(str(figure.source_filename))}", styles["Caption"]))
    if figure.caption:
        block.append(Paragraph(escape(str(figure.caption)), styles["Caption"]))
    block.append(rl["Spacer"](1, 6))
    return block, written


def _timeline_table(rl, styles, event_story: Any, width: float):
    """Every milestone, in order: UT, time from the event start, where, what, source."""
    from src.backend.session.event_story import PHASE_COLORS, PHASE_LANES, elapsed_text, ut_text

    Paragraph = rl["Paragraph"]
    Table = rl["Table"]
    TableStyle = rl["TableStyle"]
    colors = rl["colors"]
    head = [Paragraph(f"<b>{text}</b>", styles["SmallText"]) for text in ("UT", "From start", "Where", "What", "Source")]
    rows = [head]
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d7dce3")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    anchor = event_story.anchor
    for index, milestone in enumerate(event_story.milestones, start=1):
        color = PHASE_COLORS.get(milestone.phase, "#374151")
        what = escape(milestone.title)
        if milestone.key:
            what = f"<b>{what}</b>"
        details = [d for d in (milestone.detail, f"until {ut_text(milestone.end, anchor)}" if milestone.end else "") if d]
        if details:
            what += f"<br/><font color='#6b7280'>{escape('; '.join(details))}</font>"
        rows.append([
            Paragraph(escape(ut_text(milestone.time, anchor)), styles["SmallText"]),
            Paragraph(escape(elapsed_text(milestone.time - anchor)), styles["SmallText"]),
            Paragraph(f"<font color='{color}'><b>{escape(PHASE_LANES.get(milestone.phase, milestone.phase))}</b></font>",
                      styles["SmallText"]),
            Paragraph(what, styles["SmallText"]),
            Paragraph(escape(milestone.source), styles["SmallText"]),
        ])
        if milestone.key:
            commands.append(("BACKGROUND", (0, index), (-1, index), colors.HexColor("#fbfbf3")))
    table = Table(rows, colWidths=[width * f for f in (0.15, 0.13, 0.13, 0.41, 0.18)], hAlign="LEFT", repeatRows=1)
    table.setStyle(TableStyle(commands))
    return table


def _add_event_story(flow: list[Any], rl, styles, report: ProjectReportInput, width: float) -> int:
    """The Event Story section: headline, chain graphic, key numbers, chapters, timeline, figures, sources.

    Returns the number of figures embedded.
    """
    from src.backend.session.event_story import PHASE_COLORS

    Paragraph = rl["Paragraph"]
    Spacer = rl["Spacer"]
    KeepTogether = rl["KeepTogether"]
    inch = rl["inch"]
    event_story = report.event_story
    figures = [figure for figure in list(report.story_figures or []) if figure]
    written = 0

    flow.append(Paragraph("Event Story", styles["Heading1"]))
    flow.append(Paragraph(escape(event_story.headline), styles["StoryHeadline"]))
    if event_story.chain:
        flow.append(Paragraph(f"<b>Chain:</b> {escape(event_story.chain)}", styles["StoryChain"]))
    if figures:
        block, count = _figure_block(rl, styles, figures[0], width, 4.9 * inch)
        flow.append(KeepTogether(block))
        written += count
    if event_story.key_numbers:
        flow.append(KeepTogether([Paragraph("Key Numbers", styles["Heading2"]),
                                  _pair_table(rl, styles, event_story.key_numbers, width)]))
        flow.append(Spacer(1, 0.1 * inch))
    if event_story.chapters:
        flow.append(Paragraph("What Happened", styles["Heading2"]))
        for phase, title, text in event_story.chapters:
            color = PHASE_COLORS.get(phase, "#111827")
            flow.append(KeepTogether([
                Paragraph(f"<font color='{color}'>{escape(title)}</font>", styles["StoryChapter"]),
                Paragraph(escape(text), styles["StoryText"]),
            ]))
    if event_story.milestones:
        flow.append(Paragraph("Timeline", styles["Heading2"]))
        flow.append(_timeline_table(rl, styles, event_story, width))
        flow.append(Paragraph("Bold rows are the steps joined on the event chain graphic.", styles["Caption"]))
    for figure in figures[1:]:
        block, count = _figure_block(rl, styles, figure, width, 6.2 * inch)
        flow.append(KeepTogether(block))
        written += count
    notes = [str(note) for note in report.story_notes or () if note]
    flow.append(Paragraph("Sources And Caveats", styles["Heading2"]))
    pairs = [(what, where) for what, where in event_story.sources]
    if pairs:
        flow.append(_pair_table(rl, styles, pairs, width))
    for line in list(event_story.caveats) + notes:
        flow.append(Paragraph(escape(line), styles["Caption"]))
    return written


def _grid_table(rl, styles, headers: Sequence[str], rows: Sequence[Sequence[Any]], width: float):
    """A plain multi-column table with a header row, repeated on each page."""
    Paragraph = rl["Paragraph"]
    Table = rl["Table"]
    TableStyle = rl["TableStyle"]
    colors = rl["colors"]
    data = [[Paragraph(f"<b>{escape(str(text))}</b>", styles["SmallText"]) for text in headers]]
    for row in rows:
        data.append([Paragraph(_safe_para_text(value), styles["SmallText"]) for value in row])
    columns = max(1, len(headers))
    table = Table(data, colWidths=[width / columns] * columns, hAlign="LEFT", repeatRows=1)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d7dce3")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def _add_window_section(flow: list[Any], rl, styles, section: ProjectReportSection, width: float) -> int:
    """One window's section: its key values, its figures, its table and notes. Returns figures embedded."""
    Paragraph = rl["Paragraph"]
    KeepTogether = rl["KeepTogether"]
    inch = rl["inch"]
    written = 0
    flow.append(Paragraph(escape(section.title), styles["Heading1"]))
    if section.pairs:
        flow.append(_pair_table(rl, styles, list(section.pairs), width))
        flow.append(rl["Spacer"](1, 0.12 * inch))
    for figure in [figure for figure in section.figures or () if figure]:
        block, count = _figure_block(rl, styles, figure, width, 5.6 * inch)
        flow.append(KeepTogether(block))
        written += count
    if section.table is not None:
        headers, rows = section.table
        if section.table_title:
            flow.append(Paragraph(escape(section.table_title), styles["Heading2"]))
        if rows:
            flow.append(_grid_table(rl, styles, list(headers), list(rows), width))
        else:
            flow.append(Paragraph("None recorded.", styles["SmallText"]))
    for note in section.notes or ():
        if note:
            flow.append(Paragraph(escape(str(note)), styles["Caption"]))
    return written


def generate_project_report_pdf(
    output_path: str,
    report: ProjectReportInput,
    *,
    progress_cb: ProgressCallback | None = None,
) -> ProjectReportResult:
    if not output_path:
        raise ValueError("Output path is required for the project report.")
    path = Path(output_path)
    if path.suffix.lower() != ".pdf":
        path = path.with_suffix(".pdf")
    if path.parent:
        path.parent.mkdir(parents=True, exist_ok=True)

    rl = _import_reportlab()
    data_source = dict(_as_mapping(report.data_source))
    image = dict(_as_mapping(data_source.get("image")))
    if data_source.get("combined_mode") == "time_frequency":
        data_source["combined_mode"] = "time + frequency"
    styles = report_styles(rl)
    _add_story_styles(rl, styles)
    SimpleDocTemplate = rl["SimpleDocTemplate"]
    Paragraph = rl["Paragraph"]
    Spacer = rl["Spacer"]
    KeepTogether = rl["KeepTogether"]
    PageBreak = rl["PageBreak"]
    Preformatted = rl["Preformatted"]
    A4 = rl["A4"]
    inch = rl["inch"]

    title = str(report.title or "e-CALLISTO Project Report")
    generated_at = str(report.generated_at or _now_iso())

    _emit(progress_cb, 5, "Preparing report layout...")
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.68 * inch,
        bottomMargin=0.72 * inch,
        title=title,
        author=str(_as_mapping(report.app).get("name") or "e-CALLISTO FITS Analyzer"),
    )
    story: list[Any] = []

    story.append(Spacer(1, 0.6 * inch))
    story.append(Paragraph(escape(title), styles["ReportTitle"]))
    subtitle = [
        f"Generated at: {escape(generated_at)}",
        f"Application: {escape(_fmt_value(_as_mapping(report.app).get('name')))} {escape(_fmt_value(_as_mapping(report.app).get('version')))}",
    ]
    if report.project_path:
        subtitle.append(f"Project: {escape(report.project_path)}")
    if report.fits_primary:
        subtitle.append(f"FITS primary: {escape(report.fits_primary)}")
    story.append(Paragraph("<br/>".join(subtitle), styles["ReportSubtitle"]))
    story.append(Spacer(1, 0.25 * inch))
    sections = [section for section in report.sections or () if section]
    if report.has_radio:
        cover = [
            ("Station", report.station),
            ("Observation date", report.date_obs),
            ("Current plot", _as_mapping(report.processing).get("plot_type")),
            ("Source file", data_source.get("filename")),
        ]
        if image:
            cover.append(("Read from an image", image.get("Image file")))
    else:
        cover = [("Radio spectrum", "Not part of this project")]
    if sections:
        cover.append(("Also in this report", ", ".join(section.title for section in sections)))
    if report.event_story is not None and report.event_story.chain:
        cover.append(("Event", report.event_story.chain))
    story.append(_pair_table(rl, styles, cover, doc.width))
    story.append(PageBreak())

    figures_written = 0
    if report.event_story is not None:
        _emit(progress_cb, 10, "Telling the event story...")
        figures_written += _add_event_story(story, rl, styles, report, doc.width)
        story.append(PageBreak())

    if report.has_radio:
        # Data, processing and analysis of the radio spectrum.
        _emit(progress_cb, 18, "Adding data and processing sections...")
        _section(story, rl, styles, "Data Source")
        story.append(
            _pair_table(
                rl,
                styles,
                _available_pairs(
                    data_source,
                    [
                        ("Filename", "filename"),
                        ("Combined", "is_combined"),
                        ("Combined mode", "combined_mode"),
                        ("Array shape", "shape"),
                        ("Frequency range (MHz)", "freq_range_mhz"),
                        ("Time range (s)", "time_range_s"),
                        ("Sources", "sources"),
                    ],
                )
                + [
                    ("Project path", report.project_path),
                    ("FITS primary", report.fits_primary),
                ],
                doc.width,
            )
        )
        story.append(Spacer(1, 0.12 * inch))

        if image:
            _section(story, rl, styles, "Read From an Image")
            story.append(Paragraph(escape(IMAGE_SOURCE_NOTE), styles["SmallText"]))
            story.append(Spacer(1, 0.06 * inch))
            story.append(_pair_table(rl, styles, list(image.items()), doc.width))
            story.append(Spacer(1, 0.12 * inch))

        _section(story, rl, styles, "Selected FITS Header")
        story.append(_pair_table(rl, styles, list(_as_mapping(report.selected_header).items()), doc.width))
        story.append(Spacer(1, 0.12 * inch))

        _section(story, rl, styles, "Processing")
        processing_pairs = _available_pairs(
            report.processing,
            [
                ("Plot type", "plot_type"),
                ("Units in dB", "use_db"),
                ("Use UT axis", "use_utc"),
                ("Colormap", "cmap"),
                ("Noise clip low", "noise_clip_low"),
                ("Noise clip high", "noise_clip_high"),
                ("Noise clip scale", "noise_clip_scale"),
                ("Active preset", "active_preset"),
            ],
        )
        story.append(_pair_table(rl, styles, processing_pairs, doc.width))
        story.append(Spacer(1, 0.12 * inch))

        _section(story, rl, styles, "RFI, Annotations, And Light Curves")
        story.append(
            _pair_table(
                rl,
                styles,
                [
                    ("RFI settings", report.rfi),
                    ("Annotation count", len(list(report.annotations or []))),
                    ("Annotations", report.annotations),
                    ("Light curve settings", _as_mapping(report.light_curve).get("settings")),
                    ("Light curve records", _as_mapping(report.light_curve).get("records")),
                ],
                doc.width,
            )
        )
        story.append(PageBreak())

        _emit(progress_cb, 34, "Adding analysis sections...")
        if report.analysis_sessions or report.type_ii_events:
            _add_named_analysis(story, rl, styles, report, doc.width)
        else:
            _section(story, rl, styles, "Analysis Summary")
            story.append(_pair_table(rl, styles, _analysis_pairs(report), doc.width))
            story.append(Spacer(1, 0.12 * inch))
            _section(story, rl, styles, "Type II Results")
            story.append(_pair_table(rl, styles, _type_ii_pairs(report.analysis_session), doc.width))
            story.append(Spacer(1, 0.12 * inch))
            _add_model_comparison(story, rl, styles, _type_ii_models(report.analysis_session), doc.width)
            _add_repeatability(story, rl, styles, _type_ii_repeats(report.analysis_session), doc.width)

    figure_items = [fig for fig in list(report.figures or []) if fig]
    if not figure_items and report.has_radio:
        _section(story, rl, styles, "Figures")
        story.append(Paragraph("Not available", styles["Normal"]))
    for idx, figure in enumerate(figure_items, start=1):
        _emit(progress_cb, 40 + int(35 * idx / max(1, len(figure_items))), f"Adding figure: {figure.title}")
        figure_block = []
        if idx == 1:
            figure_block.append(Paragraph("Figures", styles["Heading2"]))
        figure_block.append(Paragraph(escape(str(figure.title or f"Figure {idx}")), styles["Heading3"]))
        image_bytes = figure.png_bytes
        if image_bytes is None and figure.image_path:
            try:
                image_bytes = Path(figure.image_path).read_bytes()
            except Exception:
                image_bytes = None
        if image_bytes:
            try:
                figure_block.append(_fit_image(rl, image_bytes, doc.width, 4.65 * inch))
                figures_written += 1
            except Exception as exc:
                figure_block.append(Paragraph(f"Figure could not be embedded: {escape(str(exc))}", styles["SmallText"]))
        else:
            note = str(figure.availability_note or "Not available")
            figure_block.append(Paragraph(escape(note), styles["SmallText"]))
        if figure.source_filename:
            figure_block.append(Paragraph(f"Source: {escape(str(figure.source_filename))}", styles["Caption"]))
        if figure.caption:
            figure_block.append(Paragraph(escape(str(figure.caption)), styles["Caption"]))
        figure_block.append(Spacer(1, 0.1 * inch))
        story.append(KeepTogether(figure_block))

    for section in sections:
        _emit(progress_cb, 78, f"Adding {section.title}...")
        if story and not isinstance(story[-1], PageBreak):
            story.append(PageBreak())
        figures_written += _add_window_section(story, rl, styles, section, doc.width)

    if report.has_radio:
        story.append(PageBreak())
        _emit(progress_cb, 80, "Adding appendix...")
        _section(story, rl, styles, "Full FITS Header Appendix")
        header_text = str(report.full_header or "").strip()
        if header_text:
            story.append(
                Preformatted(
                    header_text[:18000],
                    styles["SmallText"],
                    maxLineLength=110,
                    newLineChars="\n",
                )
            )
            if len(header_text) > 18000:
                story.append(Paragraph("Header appendix was truncated for PDF readability.", styles["Caption"]))
        else:
            story.append(Paragraph("Not available", styles["Normal"]))

    _emit(progress_cb, 92, "Writing PDF...")
    on_page = _draw_header_footer(title, rl)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    _emit(progress_cb, 100, "Project report complete.")

    return ProjectReportResult(
        path=str(path),
        file_size=int(path.stat().st_size) if path.exists() else 0,
        figures_written=int(figures_written),
    )
