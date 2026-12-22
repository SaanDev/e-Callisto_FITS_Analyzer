"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import uuid
from typing import Any, Mapping, Sequence

import numpy as np

from src.backend.radio.density_models import normalize_density_model

SESSION_SCHEMA_VERSION = 1

SHOCK_SUMMARY_FIELDS = (
    "avg_freq_mhz",
    "avg_freq_err_mhz",
    "avg_drift_mhz_s",
    "avg_drift_err_mhz_s",
    "start_freq_mhz",
    "start_freq_err_mhz",
    "initial_shock_speed_km_s",
    "initial_shock_speed_err_km_s",
    "initial_shock_height_rs",
    "initial_shock_height_err_rs",
    "avg_shock_speed_km_s",
    "avg_shock_speed_err_km_s",
    "avg_shock_height_rs",
    "avg_shock_height_err_rs",
    "fold",
    "fundamental",
    "harmonic",
    "harmonic_number",
    "observed_avg_freq_mhz",
    "observed_avg_drift_mhz_s",
    "observed_start_freq_mhz",
)

TYPE_II_POINT_FIELDS = ("time_seconds", "freqs")
TYPE_II_ANALYSIS_INPUT_FIELDS = (
    "initial_shock_speed_km_s",
    "avg_shock_speed_km_s",
    "initial_shock_height_rs",
    "avg_shock_height_rs",
    "start_freq_mhz",
    "avg_drift_mhz_s",
    "avg_drift_err_mhz_s",
    "initial_shock_speed_err_km_s",
    "avg_shock_speed_err_km_s",
    "fold",
    "speed_mode",
    "density_model",
    "harmonic_number",
    "t0_s",
)
TYPE_II_ANALYSIS_INPUT_NUMERIC_FIELDS = (
    "initial_shock_speed_km_s",
    "avg_shock_speed_km_s",
    "initial_shock_height_rs",
    "avg_shock_height_rs",
    "start_freq_mhz",
    "avg_drift_mhz_s",
    "avg_drift_err_mhz_s",
    "initial_shock_speed_err_km_s",
    "avg_shock_speed_err_km_s",
)
TYPE_II_RESULT_FIELDS = (
    "start_time_s",
    "end_time_s",
    "upper_start_freq_mhz",
    "lower_start_freq_mhz",
    "avg_upper_freq_mhz",
    "avg_lower_freq_mhz",
    "bandwidth_mhz",
    "upper_avg_drift_mhz_s",
    "compression_ratio",
    "alfven_mach_number",
    "alfven_speed_km_s",
    "magnetic_field_g",
    "compression_ratio_err",
    "alfven_mach_number_err",
    "alfven_speed_err_km_s",
    "magnetic_field_err_g",
    "density_freq_mhz",
    "density_band",
    "method_version",
    "lower_extrapolated",
    "warning",
)
TYPE_II_RESULT_NUMERIC_FIELDS = (
    "start_time_s",
    "end_time_s",
    "upper_start_freq_mhz",
    "lower_start_freq_mhz",
    "avg_upper_freq_mhz",
    "avg_lower_freq_mhz",
    "bandwidth_mhz",
    "upper_avg_drift_mhz_s",
    "compression_ratio",
    "alfven_mach_number",
    "alfven_speed_km_s",
    "magnetic_field_g",
    "compression_ratio_err",
    "alfven_mach_number_err",
    "alfven_speed_err_km_s",
    "magnetic_field_err_g",
    "density_freq_mhz",
)
TYPE_II_LEGACY_RESULT_NUMERIC_FIELDS = (
    "upper_drift_mhz_s",
    "shock_speed_km_s",
    "shock_height_rs",
)
TYPE_II_PLOT_STYLE_DEFAULTS = {
    "font_family": "",
    "title_font_px": 14,
    "axis_label_font_px": 12,
    "tick_font_px": 11,
    "title_bold": False,
    "title_italic": False,
    "axis_bold": False,
    "axis_italic": False,
    "ticks_bold": False,
    "ticks_italic": False,
    "upper_line_color": "#ff5a1f",
    "upper_marker_color": "#ff8c42",
    "upper_line_width": 2,
    "upper_marker_size": 9,
    "lower_line_color": "#0ea5e9",
    "lower_marker_color": "#38bdf8",
    "lower_line_width": 2,
    "lower_marker_size": 9,
    "bvr_line_color": "#f59e0b",
    "bvr_marker_color": "#34d399",
    "bvr_line_width": 2,
    "bvr_marker_size": 8,
}
TYPE_II_PLOT_STYLE_NUMERIC_FIELDS = (
    "title_font_px",
    "axis_label_font_px",
    "tick_font_px",
    "upper_line_width",
    "upper_marker_size",
    "lower_line_width",
    "lower_marker_size",
    "bvr_line_width",
    "bvr_marker_size",
)
TYPE_II_PLOT_STYLE_BOOLEAN_FIELDS = (
    "title_bold",
    "title_italic",
    "axis_bold",
    "axis_italic",
    "ticks_bold",
    "ticks_italic",
)
TYPE_II_PLOT_STYLE_COLOR_FIELDS = (
    "upper_line_color",
    "upper_marker_color",
    "lower_line_color",
    "lower_marker_color",
    "bvr_line_color",
    "bvr_marker_color",
)
#: Custom title and axis labels; an empty string means "use the default".
TYPE_II_PLOT_STYLE_TEXT_FIELDS = (
    "spectrum_title",
    "spectrum_x_label",
    "spectrum_y_label",
    "bvr_title",
    "bvr_x_label",
    "bvr_y_label",
)
TYPE_II_PLOT_STYLE_DEFAULTS.update({key: "" for key in TYPE_II_PLOT_STYLE_TEXT_FIELDS})
#: What the saved band-splitting figure draws over the spectrum, chosen by the user.
TYPE_II_ANNOTATION_DEFAULTS = {
    "annotate_names": True,
    "annotate_fits": True,
    "annotate_results": False,
    "annotate_intervals": False,
}
TYPE_II_PLOT_STYLE_ANNOTATION_FIELDS = tuple(TYPE_II_ANNOTATION_DEFAULTS)
TYPE_II_PLOT_STYLE_DEFAULTS.update(TYPE_II_ANNOTATION_DEFAULTS)
#: The band-splitting window's own colormap name; "" follows the main window.
TYPE_II_PLOT_STYLE_DEFAULTS["cmap"] = ""

TYPE_II_BANDS = ("upper", "lower")
TYPE_II_TIME_AXIS_MODES = ("ut", "seconds")
TYPE_II_SAVE_SCOPES = ("active", "all")
#: How many band-splitting events and named sessions a project keeps.
TYPE_II_EVENT_LIMIT = 32
TYPE_II_SESSION_LIMIT = 64
#: Longest name of a named session or band-splitting event.
NAME_LIMIT = 40
#: One colour per named session or event, bright enough to read over a spectrum.
EVENT_COLORS = (
    "#ff5a1f",
    "#0ea5e9",
    "#22c55e",
    "#e11d48",
    "#a855f7",
    "#facc15",
    "#14b8a6",
    "#f472b6",
    "#84cc16",
    "#6366f1",
)


def event_color(index: int) -> str:
    """The palette colour for the ``index``-th session or event (0-based)."""
    return EVENT_COLORS[int(index) % len(EVENT_COLORS)]


def clean_name(value: Any) -> str:
    """A session or event name on one line, at most :data:`NAME_LIMIT` characters."""
    return " ".join(str(value or "").split())[:NAME_LIMIT]


def unique_name(name: Any, taken: Sequence[str], *, default: str = "Session 1") -> str:
    """``name`` cleaned, or with " (2)", " (3)" ... added when another item already has it."""
    base = clean_name(name) or clean_name(default) or "Session 1"
    used = {str(item).casefold() for item in taken}
    if base.casefold() not in used:
        return base
    for number in range(2, 1000):
        candidate = f"{base[: NAME_LIMIT - 6]} ({number})"
        if candidate.casefold() not in used:
            return candidate
    return f"{base[: NAME_LIMIT - 13]} {uuid.uuid4().hex[:12]}"


def next_default_name(taken: Sequence[str], *, prefix: str = "Session ") -> str:
    """The first free name of ``prefix`` 1, 2, 3 ...: A1, A2 ... or "Event 1" ..."""
    used = {str(item).casefold() for item in taken}
    for number in range(1, 10000):
        candidate = f"{prefix}{number}"
        if candidate.casefold() not in used:
            return candidate
    return f"{prefix}{uuid.uuid4().hex[:6]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _safe_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return bool(default)
    return bool(value)


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except Exception:
        return None


def _safe_color(value: Any, default: str) -> str:
    text = str(value or "").strip()
    if not text:
        return str(default)
    if text.startswith("#") and len(text) in {4, 7}:
        return text.lower()
    return str(default)


def _shape_from(value: Any) -> list[int] | None:
    if value is None:
        return None
    if isinstance(value, np.ndarray):
        if value.ndim < 2:
            return None
        return [int(value.shape[0]), int(value.shape[1])]
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        if len(value) < 2:
            return None
        try:
            return [int(value[0]), int(value[1])]
        except Exception:
            return None
    return None


def _to_1d_float_array(value: Any) -> np.ndarray | None:
    if value is None:
        return None
    try:
        arr = np.asarray(value, dtype=float)
    except Exception:
        return None
    if arr.ndim == 0:
        return None
    return arr.reshape(-1).copy()


def _normalize_fit_params(raw: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    a = _safe_float(raw.get("a"))
    b = _safe_float(raw.get("b"))
    if a is None or b is None:
        return None
    b = abs(float(b))

    std_errs_in = raw.get("std_errs")
    std_errs = [None, None]
    if isinstance(std_errs_in, Sequence) and not isinstance(std_errs_in, (str, bytes)) and len(std_errs_in) >= 2:
        std_errs = [_safe_float(std_errs_in[0]), _safe_float(std_errs_in[1])]

    return {
        "a": float(a),
        "b": float(b),
        "std_errs": [
            float(std_errs[0]) if std_errs[0] is not None else None,
            float(std_errs[1]) if std_errs[1] is not None else None,
        ],
        "r2": _safe_float(raw.get("r2")),
        "rmse": _safe_float(raw.get("rmse")),
    }


#: Where the power-law time origin t0 sits. "file_start" is the historical
#: behaviour (t measured from the start of the loaded data).
T0_MODES = ("file_start", "burst_onset", "custom")
DEFAULT_T0_MODE = "file_start"


def normalize_t0_mode(value: Any) -> str:
    mode = str(value or "").strip().lower()
    return mode if mode in T0_MODES else DEFAULT_T0_MODE


def _normalize_t0_seconds(value: Any) -> float:
    t0 = _safe_float(value)
    return float(t0) if t0 is not None and np.isfinite(t0) else 0.0


def _normalize_shock_summary(raw: Mapping[str, Any] | None, *, fold: int, fundamental: bool, harmonic: bool) -> dict[str, Any]:
    src = dict(raw or {})
    out: dict[str, Any] = {}
    for key in SHOCK_SUMMARY_FIELDS:
        if key in ("fold", "fundamental", "harmonic", "harmonic_number"):
            continue
        out[key] = _safe_float(src.get(key))
    out["fold"] = int(_safe_int(src.get("fold", fold), fold))
    out["fundamental"] = _safe_bool(src.get("fundamental", fundamental), fundamental)
    out["harmonic"] = _safe_bool(src.get("harmonic", harmonic), harmonic)
    harmonic_default = 2 if out["harmonic"] else 1
    out["harmonic_number"] = int(_safe_int(src.get("harmonic_number", harmonic_default), harmonic_default))
    return out


def _normalize_type_ii_points(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    src = dict(raw or {})
    time_seconds = _to_1d_float_array(src.get("time_seconds"))
    freqs = _to_1d_float_array(src.get("freqs"))
    if time_seconds is None or freqs is None or len(time_seconds) != len(freqs) or len(time_seconds) == 0:
        time_seconds = None
        freqs = None
    return {
        "time_seconds": time_seconds,
        "freqs": freqs,
    }


def _normalize_type_ii_fit(raw: Mapping[str, Any] | None) -> dict[str, Any] | None:
    fit = _normalize_fit_params(raw)
    if fit is None:
        return None
    point_count = max(0, _safe_int((raw or {}).get("point_count", 0), 0))
    fit["point_count"] = point_count or None
    # The covariance of (a, b) and the time origin; a fit from before 3.4.0 has neither.
    cov = None
    try:
        matrix = np.asarray((raw or {}).get("cov"), dtype=float)
        if matrix.shape == (2, 2) and np.all(np.isfinite(matrix)):
            cov = matrix.tolist()
    except (TypeError, ValueError):
        pass
    fit["cov"] = cov
    fit["t0_s"] = _normalize_t0_seconds((raw or {}).get("t0_s"))
    return fit


def normalize_type_ii_density_band(value: Any) -> str:
    """The band whose plasma density gives B: the lower one unless the upper is chosen."""
    return "upper" if str(value or "").strip().lower() == "upper" else "lower"


def _normalize_type_ii_speed_mode(value: Any) -> str:
    mode = str(value or "initial").strip().lower()
    return mode if mode in {"initial", "average"} else "initial"


def _normalize_type_ii_analysis_inputs(
    raw: Mapping[str, Any] | None,
    *,
    analyzer_fold: int,
    shock_summary: Mapping[str, Any] | None,
    legacy_fold: Any = None,
) -> dict[str, Any]:
    src = dict(raw or {})
    shock = dict(shock_summary or {})
    out: dict[str, Any] = {}
    for key in TYPE_II_ANALYSIS_INPUT_NUMERIC_FIELDS:
        value = _safe_float(shock.get(key))
        if value is None:
            value = _safe_float(src.get(key))
        out[key] = value

    shock_has_numeric_inputs = any(_safe_float(shock.get(key)) is not None for key in TYPE_II_ANALYSIS_INPUT_NUMERIC_FIELDS)
    if shock_has_numeric_inputs:
        fold_source = shock.get("fold", analyzer_fold)
        fold_default = analyzer_fold if analyzer_fold > 0 else _safe_int(legacy_fold, 1)
    else:
        fold_source = src.get("fold", legacy_fold)
        fold_default = _safe_int(legacy_fold, analyzer_fold if analyzer_fold > 0 else 1)

    fold_value = _safe_int(fold_source, fold_default)
    out["fold"] = max(1, min(4, int(fold_value or 1)))
    out["speed_mode"] = _normalize_type_ii_speed_mode(src.get("speed_mode"))
    # How the Analyzer read the emission; it goes with the numbers above.
    reading = shock if shock_has_numeric_inputs else src
    out["density_model"] = normalize_density_model(reading.get("density_model"))
    harmonic_default = 2 if _safe_bool(reading.get("harmonic", False), False) else 1
    out["harmonic_number"] = 2 if _safe_int(reading.get("harmonic_number"), harmonic_default) == 2 else 1
    out["t0_s"] = _normalize_t0_seconds(reading.get("t0_s"))
    return out


def _normalize_type_ii_results(raw: Mapping[str, Any] | None, *, fold: int) -> dict[str, Any]:
    src = dict(raw or {})
    out: dict[str, Any] = {}
    for key in TYPE_II_RESULT_NUMERIC_FIELDS:
        out[key] = _safe_float(src.get(key))
    out["lower_extrapolated"] = _safe_bool(src.get("lower_extrapolated", False), False)
    out["warning"] = str(src.get("warning") or "").strip()
    # Which named session's Analyzer result was used, and a key of the inputs, so
    # results made with an Analyzer result that has changed since can be dropped.
    out["source_session_id"] = str(src.get("source_session_id") or "").strip()
    out["source_session_name"] = clean_name(src.get("source_session_name"))
    out["inputs_key"] = str(src.get("inputs_key") or "").strip()
    # Missing in results made before 3.4.0: see type_ii_events.results_state().
    version = _safe_int(src.get("method_version"), 0)
    out["method_version"] = version if version > 0 else None
    out["density_band"] = normalize_type_ii_density_band(src.get("density_band")) if version > 0 else ""
    return out


def type_ii_inputs_key(inputs: Mapping[str, Any] | None, *, density_band: str | None = None) -> str:
    """A key of the Analyzer inputs a band-splitting calculation used.

    With ``density_band`` it covers everything the calculation depends on
    besides the picked points; without, it is the key results from before
    3.4.0 were saved with.
    """
    src = dict(inputs or {})

    def _tag(value: Any) -> str:
        number = _safe_float(value)
        return "-" if number is None or not np.isfinite(number) else f"{number:.6g}"

    parts = [
        _tag(src.get(key))
        for key in (
            "start_freq_mhz",
            "initial_shock_speed_km_s",
            "avg_shock_speed_km_s",
            "initial_shock_height_rs",
            "avg_shock_height_rs",
        )
    ]
    parts.append(str(_safe_int(src.get("fold", 1), 1)))
    parts.append(_normalize_type_ii_speed_mode(src.get("speed_mode")))
    if density_band is not None:
        parts += [_tag(src.get("initial_shock_speed_err_km_s")), _tag(src.get("avg_shock_speed_err_km_s"))]
        parts.append(normalize_density_model(src.get("density_model")))
        parts.append(f"h{_safe_int(src.get('harmonic_number', 1), 1)}")
        parts.append(f"t0={_normalize_t0_seconds(src.get('t0_s')):.6g}")
        parts.append(normalize_type_ii_density_band(density_band))
    return "|".join(parts)


def _normalize_type_ii_plot_style(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    src = dict(raw or {})
    out: dict[str, Any] = {}
    out["font_family"] = str(src.get("font_family") or TYPE_II_PLOT_STYLE_DEFAULTS["font_family"]).strip()
    for key in TYPE_II_PLOT_STYLE_NUMERIC_FIELDS:
        default = TYPE_II_PLOT_STYLE_DEFAULTS[key]
        value = _safe_int(src.get(key), default)
        out[key] = max(1, int(value))
    for key in TYPE_II_PLOT_STYLE_BOOLEAN_FIELDS:
        out[key] = _safe_bool(src.get(key, TYPE_II_PLOT_STYLE_DEFAULTS[key]), TYPE_II_PLOT_STYLE_DEFAULTS[key])
    for key in TYPE_II_PLOT_STYLE_COLOR_FIELDS:
        out[key] = _safe_color(src.get(key), TYPE_II_PLOT_STYLE_DEFAULTS[key])
    for key in TYPE_II_PLOT_STYLE_TEXT_FIELDS:
        out[key] = _clean_label_text(src.get(key))
    for key in TYPE_II_PLOT_STYLE_ANNOTATION_FIELDS:
        out[key] = _safe_bool(src.get(key, TYPE_II_ANNOTATION_DEFAULTS[key]), TYPE_II_ANNOTATION_DEFAULTS[key])
    out["cmap"] = normalize_cmap_name(src.get("cmap"))
    return out


def normalize_cmap_name(value: Any) -> str:
    """A matplotlib colormap name, or "" (follow the main window) when it is not one."""
    name = str(value or "").strip()
    if not name:
        return ""
    try:
        from matplotlib import colormaps

        colormaps.get_cmap(name)
    except Exception:
        return ""
    return name


def _clean_label_text(value: Any) -> str:
    """One line of label text, at most 200 characters."""
    text = " ".join(str(value or "").split())
    return text[:200]


def _finite_pair(value: Any) -> list[float] | None:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) != 2:
        if isinstance(value, np.ndarray) and value.size == 2:
            value = value.reshape(-1).tolist()
        else:
            return None
    lo, hi = _safe_float(value[0]), _safe_float(value[1])
    if lo is None or hi is None or not (np.isfinite(lo) and np.isfinite(hi)):
        return None
    return [float(lo), float(hi)]


def normalize_type_ii_session_summary(raw: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A named session's Analyzer result as the band-splitting window lists it.

    None when it has no id or no usable shock summary (start frequency and
    both shock speeds), since such a session cannot feed Calculate.
    """
    if not isinstance(raw, Mapping):
        return None
    session_id = str(raw.get("id") or "").strip()
    if not session_id:
        return None
    fold = max(1, min(4, _safe_int(raw.get("fold", 1), 1)))
    shock_raw = dict(raw.get("shock_summary") or {})
    shock = _normalize_shock_summary(
        shock_raw,
        fold=fold,
        fundamental=_safe_bool(shock_raw.get("fundamental", True), True),
        harmonic=_safe_bool(shock_raw.get("harmonic", False), False),
    )
    if any(shock.get(key) is None for key in ("start_freq_mhz", "initial_shock_speed_km_s", "avg_shock_speed_km_s")):
        return None
    return {
        "id": session_id,
        "name": clean_name(raw.get("name")) or session_id,
        "color": _safe_color(raw.get("color"), EVENT_COLORS[0]),
        "shock_summary": shock,
        "fit_params": _normalize_fit_params(raw.get("fit_params")),
        "fold": fold,
        "density_model": normalize_density_model(raw.get("density_model")),
        "t0_s": _normalize_t0_seconds(raw.get("t0_s")),
        "time_range_s": _finite_pair(raw.get("time_range_s")),
        "freq_range_mhz": _finite_pair(raw.get("freq_range_mhz")),
        # The part of it the fit covers: after t0, where the power law exists.
        "fit_range_s": _finite_pair(raw.get("fit_range_s")),
    }


def _normalize_type_ii_session_summaries(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        summary = normalize_type_ii_session_summary(item)
        if summary is None or summary["id"] in seen:
            continue
        seen.add(summary["id"])
        out.append(summary)
    return out[:TYPE_II_SESSION_LIMIT]


def type_ii_session_summary(
    session: Mapping[str, Any] | None,
    *,
    session_id: str,
    name: str,
    color: str,
) -> dict[str, Any] | None:
    """The summary of a flat session's Analyzer result, or None when it has no complete result."""
    if not isinstance(session, Mapping):
        return None
    analyzer = dict(session.get("analyzer") or {})
    max_block = dict(session.get("max_intensity") or {})
    fold = max(1, min(4, _safe_int(analyzer.get("fold", 1), 1)))
    shock = dict(analyzer.get("shock_summary") or {})

    def _range(values: Any) -> list[float] | None:
        arr = _to_1d_float_array(values)
        if arr is None:
            return None
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            return None
        return [float(np.min(arr)), float(np.max(arr))]

    def _fitted_range() -> list[float] | None:
        times, freqs = (_to_1d_float_array(max_block.get(key)) for key in ("time_seconds", "freqs"))
        if times is None or freqs is None or times.size != freqs.size:
            return None
        t0 = _normalize_t0_seconds(analyzer.get("t0_s"))
        return _range(times[np.isfinite(times) & np.isfinite(freqs) & (times > t0) & (freqs > 0.0)])

    return normalize_type_ii_session_summary(
        {
            "id": session_id,
            "name": name,
            "color": color,
            "shock_summary": shock,
            "fit_params": analyzer.get("fit_params"),
            "fold": int(_safe_int(shock.get("fold", fold), fold)),
            "density_model": analyzer.get("density_model"),
            "t0_s": analyzer.get("t0_s"),
            "time_range_s": _range(max_block.get("time_seconds")),
            "freq_range_mhz": _range(max_block.get("freqs")),
            "fit_range_s": _fitted_range(),
        }
    )


def _normalize_type_ii_assignment(raw: Any) -> dict[str, str | None]:
    """The named session chosen for each band. An id is kept even when that session is
    not listed now (its Analyzer result may be incomplete for a while); deleting a
    session clears it from the events (see analysis_workspace.delete_session)."""
    src = dict(raw or {}) if isinstance(raw, Mapping) else {}
    return {band: (str(src.get(band) or "").strip() or None) for band in TYPE_II_BANDS}


def _normalize_type_ii_band(value: Any) -> str:
    band = str(value or "upper").strip().lower()
    return band if band in TYPE_II_BANDS else "upper"


def _normalize_type_ii_time_axis(value: Any) -> str:
    mode = str(value or "").strip().lower()
    return mode if mode in TYPE_II_TIME_AXIS_MODES else ""


def normalize_type_ii_fit_mode(value: Any) -> str:
    """"manual" when the user presses Fit and Calculate, else "auto": they follow the picked points."""
    return "manual" if str(value or "").strip().lower() == "manual" else "auto"


def _normalize_type_ii_save_scope(value: Any) -> str:
    scope = str(value or "all").strip().lower()
    return scope if scope in TYPE_II_SAVE_SCOPES else "all"


def _normalize_type_ii_view(raw: Any) -> dict[str, list[float]] | None:
    if not isinstance(raw, Mapping):
        return None
    xlim = _finite_pair(raw.get("xlim"))
    ylim = _finite_pair(raw.get("ylim"))
    if xlim is None or ylim is None or xlim[0] == xlim[1] or ylim[0] == ylim[1]:
        return None
    return {"xlim": xlim, "ylim": ylim}


def _source_summary(
    sessions: Sequence[Mapping[str, Any]],
    assignment: Mapping[str, Any],
    source_band: str,
) -> dict[str, Any] | None:
    # The band asked for; when it has no session, the other band's is used.
    other = "lower" if source_band == "upper" else "upper"
    session_id = str((assignment or {}).get(source_band) or (assignment or {}).get(other) or "")
    for item in sessions:
        if str(item.get("id")) == session_id:
            return dict(item)
    return None


def selected_type_ii_source_session(type_ii: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The named session whose Analyzer result feeds the active event's Calculate, if any."""
    if not isinstance(type_ii, Mapping):
        return None
    sessions = [item for item in (type_ii.get("sessions") or []) if isinstance(item, Mapping)]
    if not sessions:
        return None
    return _source_summary(
        sessions,
        dict(type_ii.get("analyzer_assignment") or {}),
        _normalize_type_ii_band(type_ii.get("analyzer_source_band")),
    )


#: The keys one band-splitting event holds; the type_ii block repeats the active one's.
TYPE_II_EVENT_FIELDS = (
    "upper",
    "lower",
    "upper_fit",
    "lower_fit",
    "analysis_inputs",
    "fold",
    "results",
    "analyzer_assignment",
    "analyzer_source_band",
    "density_band",
)


def _event_has_payload(event: Mapping[str, Any]) -> bool:
    upper = dict(event.get("upper") or {})
    lower = dict(event.get("lower") or {})
    results = dict(event.get("results") or {})
    if upper.get("time_seconds") is not None or lower.get("time_seconds") is not None:
        return True
    if event.get("upper_fit") is not None or event.get("lower_fit") is not None:
        return True
    if any(results.get(key) is not None for key in TYPE_II_RESULT_NUMERIC_FIELDS):
        return True
    if any(results.get(key) is not None for key in TYPE_II_LEGACY_RESULT_NUMERIC_FIELDS):
        return True
    if any(value for value in dict(event.get("analyzer_assignment") or {}).values()):
        return True
    return bool(results.get("warning", ""))


#: Repeated picks kept per event (see type_ii_events.repeatability).
TYPE_II_REPEAT_LIMIT = 20


def normalize_repeat_picks(raw: Any) -> list[dict[str, dict[str, list[float]]]]:
    """An event's repeated attempts at the same lane: the points of both bands, as plain lists."""
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    out = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        attempt = {}
        for band in TYPE_II_BANDS:
            points = _normalize_type_ii_points(item.get(band))
            times, freqs = points.get("time_seconds"), points.get("freqs")
            if times is None or freqs is None or len(times) != len(freqs) or len(times) < 2:
                break
            attempt[band] = {
                "time_seconds": [float(value) for value in times],
                "freqs": [float(value) for value in freqs],
            }
        if len(attempt) == len(TYPE_II_BANDS):
            out.append(attempt)
    return out[:TYPE_II_REPEAT_LIMIT]


def _normalize_type_ii_event(
    raw: Mapping[str, Any],
    *,
    sessions: Sequence[Mapping[str, Any]],
    fallback_shock: Mapping[str, Any],
    fallback_fold: int,
    index: int,
) -> dict[str, Any]:
    src = dict(raw or {})
    event_fold = max(1, min(4, _safe_int(src.get("fold", 1), 1)))
    analysis_inputs = type_ii_event_inputs(
        src, sessions=sessions, fallback_shock=fallback_shock, fallback_fold=fallback_fold
    )
    fold = int(analysis_inputs.get("fold", event_fold) or event_fold)
    event = {
        "id": str(src.get("id") or "").strip() or uuid.uuid4().hex[:12],
        "name": clean_name(src.get("name")) or f"Event {index + 1}",
        "color": _safe_color(src.get("color"), event_color(index)),
        "upper": _normalize_type_ii_points(src.get("upper")),
        "lower": _normalize_type_ii_points(src.get("lower")),
        "upper_fit": _normalize_type_ii_fit(src.get("upper_fit")),
        "lower_fit": _normalize_type_ii_fit(src.get("lower_fit")),
        "analysis_inputs": analysis_inputs,
        "fold": fold,
        "results": _normalize_type_ii_results(src.get("results"), fold=fold),
        "analyzer_assignment": _normalize_type_ii_assignment(src.get("analyzer_assignment")),
        "analyzer_source_band": _normalize_type_ii_band(src.get("analyzer_source_band")),
        "density_band": normalize_type_ii_density_band(src.get("density_band")),
    }
    repeats = normalize_repeat_picks(src.get("repeat_picks"))
    if repeats:
        event["repeat_picks"] = repeats
    return event


def type_ii_event_inputs(
    event: Mapping[str, Any],
    *,
    sessions: Sequence[Mapping[str, Any]],
    fallback_shock: Mapping[str, Any],
    fallback_fold: int,
) -> dict[str, Any]:
    """The Analyzer inputs of an event: its chosen named session's result.

    ``fallback_shock`` is the Analyzer result on show, for an event of a
    project without named sessions.
    """
    src = dict(event or {})
    source = _source_summary(
        sessions,
        _normalize_type_ii_assignment(src.get("analyzer_assignment")),
        _normalize_type_ii_band(src.get("analyzer_source_band")),
    )
    # With a chosen named session the inputs come from its Analyzer result.
    # A project without named sessions takes the Analyzer result on show (as
    # before 3.4.0); with named sessions, an event without one has no inputs.
    raw_inputs = dict(src.get("analysis_inputs") or {})
    if source is not None:
        inputs_shock = dict(source["shock_summary"], density_model=source["density_model"], t0_s=source["t0_s"])
        inputs_fold = int(source["fold"])
    elif sessions:
        inputs_shock, inputs_fold = {}, fallback_fold
        raw_inputs = {key: raw_inputs.get(key) for key in ("fold", "speed_mode") if key in raw_inputs}
    else:
        inputs_shock, inputs_fold = fallback_shock, fallback_fold
    return _normalize_type_ii_analysis_inputs(
        raw_inputs,
        analyzer_fold=inputs_fold,
        shock_summary=inputs_shock,
        legacy_fold=max(1, min(4, _safe_int(src.get("fold", 1), 1))),
    )


def _normalize_type_ii_events(
    type_ii_raw: Mapping[str, Any],
    *,
    sessions: Sequence[Mapping[str, Any]],
    fallback_shock: Mapping[str, Any],
    fallback_fold: int,
) -> list[dict[str, Any]]:
    raw_events = type_ii_raw.get("events")
    items: list[Mapping[str, Any]] = []
    if isinstance(raw_events, Sequence) and not isinstance(raw_events, (str, bytes)):
        items = [item for item in raw_events if isinstance(item, Mapping)]
    if not items:
        # A single band-splitting analysis from before events: it becomes "Event 1".
        legacy = {key: type_ii_raw.get(key) for key in TYPE_II_EVENT_FIELDS if key in type_ii_raw}
        if legacy:
            candidate = _normalize_type_ii_event(
                legacy, sessions=sessions, fallback_shock=fallback_shock, fallback_fold=fallback_fold, index=0
            )
            if _event_has_payload(candidate):
                items = [candidate]
    events: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    names: list[str] = []
    for item in items[:TYPE_II_EVENT_LIMIT]:
        event = _normalize_type_ii_event(
            item, sessions=sessions, fallback_shock=fallback_shock, fallback_fold=fallback_fold, index=len(events)
        )
        if event["id"] in seen_ids:
            event["id"] = uuid.uuid4().hex[:12]
        seen_ids.add(event["id"])
        event["name"] = unique_name(event["name"], names, default=f"Event {len(events) + 1}")
        names.append(event["name"])
        events.append(event)
    return events


def empty_type_ii_event(
    *,
    name: str,
    index: int,
    fallback_shock: Mapping[str, Any] | None = None,
    fallback_fold: int = 1,
) -> dict[str, Any]:
    """A new band-splitting event with no points yet."""
    return _normalize_type_ii_event(
        {"id": uuid.uuid4().hex[:12], "name": name},
        sessions=(),
        fallback_shock=dict(fallback_shock or {}),
        fallback_fold=int(fallback_fold or 1),
        index=index,
    )


def _has_type_ii_payload(type_ii: Mapping[str, Any] | None) -> bool:
    if not isinstance(type_ii, Mapping):
        return False
    events = [event for event in (type_ii.get("events") or []) if isinstance(event, Mapping)]
    if any(_event_has_payload(event) for event in events):
        return True
    if len(events) > 1:
        return True
    if _event_has_payload({key: type_ii.get(key) for key in TYPE_II_EVENT_FIELDS}):
        return True
    analysis_inputs = dict(type_ii.get("analysis_inputs") or {})
    if any(analysis_inputs.get(key) is not None for key in TYPE_II_ANALYSIS_INPUT_NUMERIC_FIELDS):
        return True
    plot_style = dict(type_ii.get("plot_style") or {})
    return bool(plot_style) and any(
        plot_style.get(key) != TYPE_II_PLOT_STYLE_DEFAULTS.get(key) for key in TYPE_II_PLOT_STYLE_DEFAULTS
    )


def normalize_type_ii_block(
    raw: Mapping[str, Any] | None,
    *,
    fallback_shock: Mapping[str, Any] | None = None,
    fallback_fold: int = 1,
) -> dict[str, Any]:
    """The band-splitting block: its events, the named sessions they can use, and the view.

    ``events`` holds every band-splitting event; the block also repeats the
    active event's fields (points, fits, inputs, results, chosen sessions) at
    its top level, so readers from before events still see one analysis.
    ``fallback_shock`` is the Analyzer result on show, used by an event that has
    no named session chosen.
    """
    type_ii_raw = dict(raw or {}) if isinstance(raw, Mapping) else {}
    shock = dict(fallback_shock or {})
    fold = max(1, min(4, _safe_int(fallback_fold, 1)))
    sessions = _normalize_type_ii_session_summaries(type_ii_raw.get("sessions"))
    events = _normalize_type_ii_events(type_ii_raw, sessions=sessions, fallback_shock=shock, fallback_fold=fold)
    active_id = str(type_ii_raw.get("active_event_id") or "").strip()
    if events and active_id not in {event["id"] for event in events}:
        active_id = events[0]["id"]
    if not events:
        active_id = ""
    active = next((event for event in events if event["id"] == active_id), None)
    if active is None:
        active = _normalize_type_ii_event(
            {}, sessions=sessions, fallback_shock=shock, fallback_fold=fold, index=0
        )
    block = {key: deepcopy(active[key]) for key in TYPE_II_EVENT_FIELDS}
    block.update(
        {
            "sessions": sessions,
            "events": events,
            "active_event_id": active_id,
            "plot_style": _normalize_type_ii_plot_style(type_ii_raw.get("plot_style")),
            "view_range": _normalize_type_ii_view(type_ii_raw.get("view_range")),
            "time_axis": _normalize_type_ii_time_axis(type_ii_raw.get("time_axis")),
            "fit_mode": normalize_type_ii_fit_mode(type_ii_raw.get("fit_mode")),
            "save_scope": _normalize_type_ii_save_scope(type_ii_raw.get("save_scope")),
            "active_session_id": str(type_ii_raw.get("active_session_id") or "").strip(),
        }
    )
    return block


def normalize_session(session: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Normalize a session payload into the canonical in-memory structure."""
    if not isinstance(session, Mapping):
        return None

    source = dict(session.get("source") or {})

    max_block_raw = dict(session.get("max_intensity") or {})
    time_channels = _to_1d_float_array(max_block_raw.get("time_channels"))
    time_seconds = _to_1d_float_array(max_block_raw.get("time_seconds"))
    freqs = _to_1d_float_array(max_block_raw.get("freqs"))

    if time_channels is None:
        time_channels = _to_1d_float_array(session.get("time_channels"))
    if time_seconds is None:
        time_seconds = _to_1d_float_array(session.get("time_seconds"))
    if freqs is None:
        freqs = _to_1d_float_array(session.get("freqs"))

    if time_seconds is not None and time_channels is not None and len(time_seconds) != len(time_channels):
        time_seconds = None
    if time_seconds is not None and freqs is not None and len(time_seconds) != len(freqs):
        time_seconds = None

    fundamental = _safe_bool(max_block_raw.get("fundamental", True), True)
    harmonic = _safe_bool(max_block_raw.get("harmonic", False), False)

    analyzer_raw = dict(session.get("analyzer") or {})
    fit_params = _normalize_fit_params(analyzer_raw.get("fit_params"))
    fold = max(1, min(4, _safe_int(analyzer_raw.get("fold", 1), 1)))
    shock_summary = _normalize_shock_summary(
        analyzer_raw.get("shock_summary"),
        fold=fold,
        fundamental=fundamental,
        harmonic=harmonic,
    )

    type_ii = normalize_type_ii_block(
        session.get("type_ii"),
        fallback_shock=dict(
            shock_summary,
            density_model=normalize_density_model(analyzer_raw.get("density_model")),
            t0_s=_normalize_t0_seconds(analyzer_raw.get("t0_s")),
        ),
        fallback_fold=fold,
    )

    has_max = time_channels is not None and freqs is not None and len(time_channels) == len(freqs) and len(time_channels) > 0
    has_analyzer = fit_params is not None or any(
        v is not None for k, v in shock_summary.items() if k not in {"fold", "fundamental", "harmonic", "harmonic_number"}
    )
    has_type_ii = _has_type_ii_payload(type_ii)
    if not has_max and not has_analyzer and not has_type_ii:
        return None

    normalized = {
        "version": _safe_int(session.get("version", SESSION_SCHEMA_VERSION), SESSION_SCHEMA_VERSION),
        "analysis_run_id": str(session.get("analysis_run_id") or uuid.uuid4()),
        "source": {
            "filename": str(source.get("filename") or ""),
            "is_combined": _safe_bool(source.get("is_combined", False), False),
            "combined_mode": source.get("combined_mode"),
            "combined_sources": list(source.get("combined_sources") or []),
            "shape": _shape_from(source.get("shape")),
        },
        "max_intensity": {
            "time_channels": time_channels,
            "time_seconds": time_seconds,
            "freqs": freqs,
            "fundamental": bool(fundamental),
            "harmonic": bool(harmonic),
        },
        "analyzer": {
            "fit_params": fit_params,
            "fold": fold,
            "shock_summary": shock_summary,
            "density_model": normalize_density_model(analyzer_raw.get("density_model")),
            "t0_mode": normalize_t0_mode(analyzer_raw.get("t0_mode")),
            "t0_s": _normalize_t0_seconds(analyzer_raw.get("t0_s")),
        },
        "type_ii": type_ii,
        "ui": {
            "restore_max_window": _safe_bool((session.get("ui") or {}).get("restore_max_window", has_max), has_max),
            "restore_analyzer_window": _safe_bool(
                (session.get("ui") or {}).get("restore_analyzer_window", has_analyzer),
                has_analyzer,
            ),
            "restore_type_ii_window": _safe_bool(
                (session.get("ui") or {}).get("restore_type_ii_window", has_type_ii),
                has_type_ii,
            ),
            "auto_outlier_cleaned": _safe_bool((session.get("ui") or {}).get("auto_outlier_cleaned", False), False),
            "auto_removed_count": max(0, _safe_int((session.get("ui") or {}).get("auto_removed_count", 0), 0)),
        },
        "updated_at": str(session.get("updated_at") or _now_iso()),
    }
    return normalized


def to_project_payload(session: Mapping[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, np.ndarray]]:
    """Return project-meta friendly session + arrays payload."""
    normalized = normalize_session(session)
    if normalized is None:
        return None, {}

    meta_session = deepcopy(normalized)
    arrays: dict[str, np.ndarray] = {}

    max_block = dict(meta_session.get("max_intensity") or {})
    time_channels = max_block.pop("time_channels", None)
    time_seconds = max_block.pop("time_seconds", None)
    freqs = max_block.pop("freqs", None)

    if time_channels is not None:
        arrays["analysis_time_channels"] = np.asarray(time_channels, dtype=float)
        max_block["point_count"] = int(arrays["analysis_time_channels"].shape[0])
    if time_seconds is not None:
        arrays["analysis_time_seconds"] = np.asarray(time_seconds, dtype=float)
        if "point_count" not in max_block:
            max_block["point_count"] = int(arrays["analysis_time_seconds"].shape[0])
    if freqs is not None:
        arrays["analysis_freqs"] = np.asarray(freqs, dtype=float)
        if "point_count" not in max_block:
            max_block["point_count"] = int(arrays["analysis_freqs"].shape[0])

    meta_session["max_intensity"] = max_block

    type_ii = dict(meta_session.get("type_ii") or {})
    for band_name in ("upper", "lower"):
        band_meta = dict(type_ii.get(band_name) or {})
        band_time = band_meta.pop("time_seconds", None)
        band_freqs = band_meta.pop("freqs", None)
        if band_time is not None:
            arrays[f"type_ii_{band_name}_time_seconds"] = np.asarray(band_time, dtype=float)
            band_meta["point_count"] = int(arrays[f"type_ii_{band_name}_time_seconds"].shape[0])
        if band_freqs is not None:
            arrays[f"type_ii_{band_name}_freqs"] = np.asarray(band_freqs, dtype=float)
            if "point_count" not in band_meta:
                band_meta["point_count"] = int(arrays[f"type_ii_{band_name}_freqs"].shape[0])
        type_ii[band_name] = band_meta

    events = []
    for index, event in enumerate(type_ii.get("events") or []):
        event = dict(event)
        for band_name in ("upper", "lower"):
            band_meta = dict(event.get(band_name) or {})
            band_time = band_meta.pop("time_seconds", None)
            band_freqs = band_meta.pop("freqs", None)
            if band_time is not None and band_freqs is not None:
                arrays[f"type_ii_e{index}_{band_name}_time_seconds"] = np.asarray(band_time, dtype=float)
                arrays[f"type_ii_e{index}_{band_name}_freqs"] = np.asarray(band_freqs, dtype=float)
                band_meta["point_count"] = int(np.asarray(band_time).shape[0])
            event[band_name] = band_meta
        events.append(event)
    type_ii["events"] = events

    meta_session["type_ii"] = type_ii
    return meta_session, arrays


def from_project_payload(meta_session: Mapping[str, Any] | None, arrays: Mapping[str, Any]) -> dict[str, Any] | None:
    """The session :func:`to_project_payload` wrote, with its vectors put back from ``arrays``."""
    if not isinstance(meta_session, Mapping):
        return None
    arrays = arrays or {}
    payload = deepcopy(dict(meta_session))
    max_block = dict(payload.get("max_intensity") or {})
    max_block["time_channels"] = arrays.get("analysis_time_channels", None)
    max_block["time_seconds"] = arrays.get("analysis_time_seconds", None)
    max_block["freqs"] = arrays.get("analysis_freqs", None)
    payload["max_intensity"] = max_block
    type_ii = dict(payload.get("type_ii") or {})
    for band_name in ("upper", "lower"):
        band = dict(type_ii.get(band_name) or {})
        band["time_seconds"] = arrays.get(f"type_ii_{band_name}_time_seconds", None)
        band["freqs"] = arrays.get(f"type_ii_{band_name}_freqs", None)
        type_ii[band_name] = band
    events = []
    for index, event in enumerate(type_ii.get("events") or []):
        event = dict(event or {})
        for band_name in ("upper", "lower"):
            band = dict(event.get(band_name) or {})
            band["time_seconds"] = arrays.get(f"type_ii_e{index}_{band_name}_time_seconds", None)
            band["freqs"] = arrays.get(f"type_ii_e{index}_{band_name}_freqs", None)
            event[band_name] = band
        events.append(event)
    if events:
        type_ii["events"] = events
    payload["type_ii"] = type_ii
    return normalize_session(payload)


def from_legacy_max_intensity(meta: Mapping[str, Any], arrays: Mapping[str, Any]) -> dict[str, Any] | None:
    """Build canonical session from legacy `meta.max_intensity` + arrays fields."""
    legacy = dict((meta or {}).get("max_intensity") or {})
    if not legacy.get("present"):
        return None

    time_channels = _to_1d_float_array((arrays or {}).get("max_time_channels"))
    time_seconds = _to_1d_float_array((arrays or {}).get("max_time_seconds"))
    freqs = _to_1d_float_array((arrays or {}).get("max_freqs"))
    if time_channels is None or freqs is None:
        return None
    if len(time_channels) == 0 or len(time_channels) != len(freqs):
        return None
    if time_seconds is not None and len(time_seconds) != len(time_channels):
        time_seconds = None

    analyzer_legacy = dict(legacy.get("analyzer") or {})
    fold = max(1, min(4, _safe_int(analyzer_legacy.get("fold", 1), 1)))
    fundamental = _safe_bool(legacy.get("fundamental", analyzer_legacy.get("fundamental", True)), True)
    harmonic = _safe_bool(legacy.get("harmonic", analyzer_legacy.get("harmonic", False)), False)

    source_shape = _shape_from((meta or {}).get("shape"))

    session = {
        "version": SESSION_SCHEMA_VERSION,
        "source": {
            "filename": str((meta or {}).get("filename") or ""),
            "is_combined": _safe_bool((meta or {}).get("is_combined", False), False),
            "combined_mode": (meta or {}).get("combined_mode"),
            "combined_sources": list((meta or {}).get("combined_sources") or []),
            "shape": source_shape,
        },
        "max_intensity": {
            "time_channels": time_channels,
            "time_seconds": time_seconds,
            "freqs": freqs,
            "fundamental": bool(fundamental),
            "harmonic": bool(harmonic),
        },
        "analyzer": {
            "fit_params": _normalize_fit_params(analyzer_legacy.get("fit_params")),
            "fold": int(fold),
            "shock_summary": _normalize_shock_summary(
                analyzer_legacy.get("shock_summary"),
                fold=fold,
                fundamental=fundamental,
                harmonic=harmonic,
            ),
        },
        "ui": {
            "restore_max_window": True,
            "restore_analyzer_window": bool(analyzer_legacy),
            "restore_type_ii_window": False,
        },
        "updated_at": _now_iso(),
    }
    return normalize_session(session)


def validate_session_for_source(
    session: Mapping[str, Any] | None,
    *,
    current_shape: Sequence[int] | None = None,
) -> tuple[bool, str]:
    """Validate analysis vectors against the current source shape."""
    normalized = normalize_session(session)
    if normalized is None:
        return False, "No analysis session payload."

    max_block = dict(normalized.get("max_intensity") or {})
    time_channels = _to_1d_float_array(max_block.get("time_channels"))
    time_seconds = _to_1d_float_array(max_block.get("time_seconds"))
    freqs = _to_1d_float_array(max_block.get("freqs"))

    if time_channels is not None or freqs is not None:
        if time_channels is None or freqs is None:
            return False, "Analysis session has incomplete max-intensity vectors."
        if len(time_channels) != len(freqs):
            return False, "Analysis vectors have mismatched lengths."
        if time_seconds is not None and len(time_seconds) != len(freqs):
            return False, "Analysis time-axis values do not match max-intensity vector length."

        if current_shape is not None:
            try:
                current_cols = int(current_shape[1])
            except Exception:
                current_cols = 0
            # A lassoed burst, a tracked ridge or removed outliers leave only some of
            # the channels, so the length says nothing; NaN counts as outside.
            if current_cols > 0 and not np.all((time_channels >= 0) & (time_channels < current_cols)):
                return False, "Analysis time channels are outside the time axis of the current dataset."

    src_shape = _shape_from((normalized.get("source") or {}).get("shape"))
    cur_shape = _shape_from(current_shape)
    if src_shape and cur_shape and src_shape != cur_shape:
        return False, "Saved analysis source shape does not match current dataset shape."

    return True, ""
