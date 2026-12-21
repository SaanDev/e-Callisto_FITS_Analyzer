"""
e-CALLISTO FITS Analyzer
Version 3.3.1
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
    "fold",
    "speed_mode",
)
TYPE_II_ANALYSIS_INPUT_NUMERIC_FIELDS = (
    "initial_shock_speed_km_s",
    "avg_shock_speed_km_s",
    "initial_shock_height_rs",
    "avg_shock_height_rs",
    "start_freq_mhz",
    "avg_drift_mhz_s",
    "avg_drift_err_mhz_s",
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

#: How many Analyzer runs the band-splitting window remembers.
TYPE_II_ANALYZER_RUN_LIMIT = 8
TYPE_II_BANDS = ("upper", "lower")
TYPE_II_TIME_AXIS_MODES = ("ut", "seconds")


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
    return fit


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
    return out


def _normalize_type_ii_results(raw: Mapping[str, Any] | None, *, fold: int) -> dict[str, Any]:
    src = dict(raw or {})
    out: dict[str, Any] = {}
    for key in TYPE_II_RESULT_NUMERIC_FIELDS:
        out[key] = _safe_float(src.get(key))
    out["lower_extrapolated"] = _safe_bool(src.get("lower_extrapolated", False), False)
    out["warning"] = str(src.get("warning") or "").strip()
    out["analyzer_run_id"] = str(src.get("analyzer_run_id") or "").strip()
    out["analyzer_run_label"] = str(src.get("analyzer_run_label") or "").strip()
    return out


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
    return out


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


def normalize_type_ii_analyzer_run(raw: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """One remembered Analyzer run, or None when it has no usable shock summary."""
    if not isinstance(raw, Mapping):
        return None
    run_id = str(raw.get("id") or "").strip()
    if not run_id:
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
        "id": run_id,
        "number": max(1, _safe_int(raw.get("number", 1), 1)),
        "created": str(raw.get("created") or ""),
        "shock_summary": shock,
        "fit_params": _normalize_fit_params(raw.get("fit_params")),
        "fold": fold,
        "density_model": normalize_density_model(raw.get("density_model")),
        "t0_s": _normalize_t0_seconds(raw.get("t0_s")),
        "time_range_s": _finite_pair(raw.get("time_range_s")),
        "freq_range_mhz": _finite_pair(raw.get("freq_range_mhz")),
    }


def _normalize_type_ii_analyzer_runs(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    runs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        run = normalize_type_ii_analyzer_run(item)
        if run is None or run["id"] in seen:
            continue
        seen.add(run["id"])
        runs.append(run)
    return runs[-TYPE_II_ANALYZER_RUN_LIMIT:]


def _normalize_type_ii_assignment(raw: Any, runs: Sequence[Mapping[str, Any]]) -> dict[str, str | None]:
    src = dict(raw or {}) if isinstance(raw, Mapping) else {}
    known = {str(run.get("id")) for run in runs}
    out: dict[str, str | None] = {}
    for band in TYPE_II_BANDS:
        value = str(src.get(band) or "").strip()
        out[band] = value if value in known else None
    return out


def _normalize_type_ii_band(value: Any) -> str:
    band = str(value or "upper").strip().lower()
    return band if band in TYPE_II_BANDS else "upper"


def _normalize_type_ii_time_axis(value: Any) -> str:
    mode = str(value or "").strip().lower()
    return mode if mode in TYPE_II_TIME_AXIS_MODES else ""


def _normalize_type_ii_view(raw: Any) -> dict[str, list[float]] | None:
    if not isinstance(raw, Mapping):
        return None
    xlim = _finite_pair(raw.get("xlim"))
    ylim = _finite_pair(raw.get("ylim"))
    if xlim is None or ylim is None or xlim[0] == xlim[1] or ylim[0] == ylim[1]:
        return None
    return {"xlim": xlim, "ylim": ylim}


def selected_type_ii_analyzer_run(type_ii: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The remembered Analyzer run that feeds the band-splitting calculation, if any."""
    if not isinstance(type_ii, Mapping):
        return None
    runs = [run for run in (type_ii.get("analyzer_runs") or []) if isinstance(run, Mapping)]
    if not runs:
        return None
    assignment = dict(type_ii.get("analyzer_assignment") or {})
    band = _normalize_type_ii_band(type_ii.get("analyzer_source_band"))
    run_id = str(assignment.get(band) or "")
    for run in runs:
        if str(run.get("id")) == run_id:
            return dict(run)
    return None


def type_ii_run_registry(type_ii: Mapping[str, Any] | None) -> dict[str, Any]:
    """The remembered Analyzer runs, their band assignment and the source band, normalized."""
    src = dict(type_ii or {}) if isinstance(type_ii, Mapping) else {}
    runs = _normalize_type_ii_analyzer_runs(src.get("analyzer_runs"))
    return {
        "analyzer_runs": runs,
        "analyzer_assignment": _normalize_type_ii_assignment(src.get("analyzer_assignment"), runs),
        "analyzer_source_band": _normalize_type_ii_band(src.get("analyzer_source_band")),
    }


def merge_type_ii_run_registries(primary: Mapping[str, Any] | None, secondary: Mapping[str, Any] | None) -> dict[str, Any]:
    """Both registries' runs; ``primary`` wins on the assignment and source band.

    The Analyzer and Maximum Intensities windows carry a copy of the Type II
    block that can predate runs remembered since, so their payloads are merged
    into the main window's registry rather than replacing it.
    """
    first = type_ii_run_registry(primary)
    second = type_ii_run_registry(secondary)
    by_id: dict[str, dict[str, Any]] = {}
    for run in second["analyzer_runs"] + first["analyzer_runs"]:
        by_id[run["id"]] = run
    runs = sorted(by_id.values(), key=lambda run: (int(run.get("number", 0)), str(run.get("created", ""))))
    runs = runs[-TYPE_II_ANALYZER_RUN_LIMIT:]
    assignment = {}
    known = {run["id"] for run in runs}
    for band in TYPE_II_BANDS:
        value = first["analyzer_assignment"].get(band) or second["analyzer_assignment"].get(band)
        assignment[band] = value if value in known else None
    source_band = first["analyzer_source_band"] if primary else second["analyzer_source_band"]
    return {"analyzer_runs": runs, "analyzer_assignment": assignment, "analyzer_source_band": source_band}


def _run_fingerprint(shock: Mapping[str, Any], fit: Mapping[str, Any] | None, fold: int, t0_s: float, density: str) -> str:
    def _tag(value: Any) -> str:
        number = _safe_float(value)
        return "-" if number is None or not np.isfinite(number) else f"{number:.6g}"

    fit = dict(fit or {})
    parts = [
        _tag(shock.get("start_freq_mhz")),
        _tag(shock.get("initial_shock_speed_km_s")),
        _tag(shock.get("avg_shock_speed_km_s")),
        _tag(shock.get("initial_shock_height_rs")),
        _tag(fit.get("a")),
        _tag(fit.get("b")),
        str(int(fold)),
        _tag(t0_s),
        str(density),
    ]
    return "|".join(parts)


def analyzer_run_from_session(session: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The Analyzer result a session holds, as a run to remember; None when it is incomplete."""
    if not isinstance(session, Mapping):
        return None
    import hashlib

    analyzer = dict(session.get("analyzer") or {})
    max_block = dict(session.get("max_intensity") or {})
    fold = max(1, min(4, _safe_int(analyzer.get("fold", 1), 1)))
    shock = dict(analyzer.get("shock_summary") or {})
    fit = _normalize_fit_params(analyzer.get("fit_params"))
    t0_s = _normalize_t0_seconds(analyzer.get("t0_s"))
    density = normalize_density_model(analyzer.get("density_model"))

    def _range(values: Any) -> list[float] | None:
        arr = _to_1d_float_array(values)
        if arr is None:
            return None
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            return None
        return [float(np.min(arr)), float(np.max(arr))]

    fingerprint = _run_fingerprint(shock, fit, int(shock.get("fold", fold) or fold), t0_s, density)
    raw = {
        "id": hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:12],
        "created": _now_iso(),
        "shock_summary": shock,
        "fit_params": fit,
        "fold": int(_safe_int(shock.get("fold", fold), fold)),
        "density_model": density,
        "t0_s": t0_s,
        "time_range_s": _range(max_block.get("time_seconds")),
        "freq_range_mhz": _range(max_block.get("freqs")),
    }
    return normalize_type_ii_analyzer_run(raw)


def _range_overlap(a: Sequence[float] | None, b: Sequence[float] | None) -> float:
    if not a or not b:
        return 0.0
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def register_analyzer_run(
    registry: Mapping[str, Any] | None,
    session: Mapping[str, Any] | None,
    *,
    preferred_band: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    """Remember the session's Analyzer run; returns (registry, new run or None, band it went to).

    A run already remembered changes nothing. A new run goes to
    ``preferred_band`` (the band being worked on in the band-splitting
    window) when given; otherwise to the first band with no run, or else to
    the band whose run covers the most of its frequency range. It is not
    assigned when none of these apply; the user then picks it.
    """
    out = type_ii_run_registry(registry)
    run = analyzer_run_from_session(session)
    if run is None or any(existing["id"] == run["id"] for existing in out["analyzer_runs"]):
        return out, None, None

    run["number"] = 1 + max((int(existing.get("number", 0)) for existing in out["analyzer_runs"]), default=0)
    out["analyzer_runs"] = (out["analyzer_runs"] + [run])[-TYPE_II_ANALYZER_RUN_LIMIT:]
    known = {existing["id"] for existing in out["analyzer_runs"]}
    assignment = {band: (value if value in known else None) for band, value in out["analyzer_assignment"].items()}

    band: str | None = None
    if preferred_band in TYPE_II_BANDS:
        band = str(preferred_band)
    else:
        empty = [name for name in TYPE_II_BANDS if not assignment.get(name)]
        if empty:
            band = empty[0]
        else:
            runs_by_id = {existing["id"]: existing for existing in out["analyzer_runs"]}
            scores = {
                name: _range_overlap(run.get("freq_range_mhz"), runs_by_id[assignment[name]].get("freq_range_mhz"))
                for name in TYPE_II_BANDS
            }
            best = max(TYPE_II_BANDS, key=lambda name: scores[name])
            if scores[best] > 0.0 and scores["upper"] != scores["lower"]:
                band = best
    if band is not None:
        assignment[band] = run["id"]
    out["analyzer_assignment"] = assignment
    return out, run, band


def _has_type_ii_payload(type_ii: Mapping[str, Any] | None) -> bool:
    if not isinstance(type_ii, Mapping):
        return False
    upper = dict(type_ii.get("upper") or {})
    lower = dict(type_ii.get("lower") or {})
    results = dict(type_ii.get("results") or {})
    analysis_inputs = dict(type_ii.get("analysis_inputs") or {})
    plot_style = dict(type_ii.get("plot_style") or {})
    if upper.get("time_seconds") is not None or lower.get("time_seconds") is not None:
        return True
    if type_ii.get("upper_fit") is not None or type_ii.get("lower_fit") is not None:
        return True
    if any(results.get(key) is not None for key in TYPE_II_RESULT_NUMERIC_FIELDS):
        return True
    if any(results.get(key) is not None for key in TYPE_II_LEGACY_RESULT_NUMERIC_FIELDS):
        return True
    if any(analysis_inputs.get(key) is not None for key in TYPE_II_ANALYSIS_INPUT_NUMERIC_FIELDS):
        return True
    if plot_style and any(plot_style.get(key) != TYPE_II_PLOT_STYLE_DEFAULTS.get(key) for key in TYPE_II_PLOT_STYLE_DEFAULTS):
        return True
    if type_ii.get("analyzer_runs"):
        return True
    return bool(results.get("warning", ""))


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

    type_ii_raw = dict(session.get("type_ii") or {})
    type_ii_fold = max(1, min(4, _safe_int(type_ii_raw.get("fold", 1), 1)))
    analyzer_runs = _normalize_type_ii_analyzer_runs(type_ii_raw.get("analyzer_runs"))
    run_block = {
        "analyzer_runs": analyzer_runs,
        "analyzer_assignment": _normalize_type_ii_assignment(type_ii_raw.get("analyzer_assignment"), analyzer_runs),
        "analyzer_source_band": _normalize_type_ii_band(type_ii_raw.get("analyzer_source_band")),
    }
    # With a chosen Analyzer run the band-splitting inputs come from it, not
    # from whichever run the Analyzer window holds now.
    source_run = selected_type_ii_analyzer_run(run_block)
    inputs_shock = source_run["shock_summary"] if source_run else shock_summary
    inputs_fold = int(source_run["fold"]) if source_run else fold
    type_ii = {
        "upper": _normalize_type_ii_points(type_ii_raw.get("upper")),
        "lower": _normalize_type_ii_points(type_ii_raw.get("lower")),
        "upper_fit": _normalize_type_ii_fit(type_ii_raw.get("upper_fit")),
        "lower_fit": _normalize_type_ii_fit(type_ii_raw.get("lower_fit")),
        "analysis_inputs": _normalize_type_ii_analysis_inputs(
            type_ii_raw.get("analysis_inputs"),
            analyzer_fold=inputs_fold,
            shock_summary=inputs_shock,
            legacy_fold=type_ii_raw.get("fold", type_ii_fold),
        ),
        "fold": type_ii_fold,
        "results": _normalize_type_ii_results(type_ii_raw.get("results"), fold=type_ii_fold),
        "plot_style": _normalize_type_ii_plot_style(type_ii_raw.get("plot_style")),
        **run_block,
        "view_range": _normalize_type_ii_view(type_ii_raw.get("view_range")),
        "time_axis": _normalize_type_ii_time_axis(type_ii_raw.get("time_axis")),
    }
    type_ii["fold"] = int(type_ii["analysis_inputs"].get("fold", type_ii_fold) or type_ii_fold)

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

    meta_session["type_ii"] = type_ii
    return meta_session, arrays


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
            if current_cols > 0 and len(time_channels) != current_cols:
                return False, "Analysis vector length does not match current dataset time-axis length."

    src_shape = _shape_from((normalized.get("source") or {}).get("shape"))
    cur_shape = _shape_from(current_shape)
    if src_shape and cur_shape and src_shape != cur_shape:
        return False, "Saved analysis source shape does not match current dataset shape."

    return True, ""
