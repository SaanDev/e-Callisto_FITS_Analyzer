"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

# The results of a band-splitting event, from its picked points and its chosen
# session. The window, the workspace (for the events not on show), the exports
# and the project report all go through evaluate_event().

from functools import lru_cache
from typing import Any, Mapping, Sequence

import numpy as np

from src.backend.radio.density_models import compare_models, fitted_backbone, normalize_density_model
from src.backend.radio.type_ii_band_splitting import ShockInputs, evaluate_bands, power_law
from src.backend.session.analysis_session import (
    normalize_type_ii_density_band,
    selected_type_ii_source_session,
    type_ii_inputs_key,
)

#: results_state() values.
NO_RESULTS = "none"
CURRENT = "current"
#: Made before 3.4.0 with another method; shown as saved until the user updates them.
EARLIER_METHOD = "earlier"
#: Made before 3.4.0, and the session they came from has changed since: not exported.
OUTDATED = "outdated"

#: A session matches picked points when most lie in its time range and close to its fit.
_MATCH_TIME_FRACTION = 0.6
_MATCH_FREQ_TOLERANCE = 0.04


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def band_points(event: Mapping[str, Any], band: str) -> tuple[np.ndarray, np.ndarray]:
    """The picked times and frequencies of one band."""
    block = dict(event.get(band) or {})
    times, freqs = (
        np.asarray(block.get(key) if block.get(key) is not None else [], dtype=float).reshape(-1)
        for key in ("time_seconds", "freqs")
    )
    if times.size != freqs.size:
        return np.array([], dtype=float), np.array([], dtype=float)
    return times, freqs


def source_session(event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The named session that supplies the event's shock speed."""
    return selected_type_ii_source_session(
        {
            "sessions": list(sessions or ()),
            "analyzer_assignment": event.get("analyzer_assignment"),
            "analyzer_source_band": event.get("analyzer_source_band"),
        }
    )


def has_results(results: Mapping[str, Any] | None) -> bool:
    src = dict(results or {})
    return any(_number(src.get(key)) is not None for key in ("compression_ratio", "magnetic_field_g"))


def results_state(event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]] = ()) -> str:
    """Whether the saved results are current, from an earlier method, or out of date."""
    results = dict(event.get("results") or {})
    if not has_results(results):
        return NO_RESULTS
    if results.get("method_version"):
        return CURRENT
    key = str(results.get("inputs_key") or "")
    if key and key != type_ii_inputs_key(event.get("analysis_inputs")):
        return OUTDATED
    saved_source = str(results.get("source_session_id") or "")
    if saved_source and saved_source != str((source_session(event, sessions) or {}).get("id") or ""):
        return OUTDATED
    return EARLIER_METHOD


def value_with_error(value: Any, error: Any, *, digits: int = 3) -> str:
    """``1.274 ± 0.004``: two digits of the error set the decimals; ``digits`` without one, "—" without a value."""
    number, sigma = _number(value), _number(error)
    if number is None:
        return "—"
    if sigma is None or sigma <= 0.0:
        return f"{number:.{digits}f}"
    decimals = int(np.clip(1 - np.floor(np.log10(sigma)), 0, 6))
    return f"{number:.{decimals}f} ± {sigma:.{decimals}f}"


#: The shock speeds the Analyzer gives, in the order they are shown.
SPEED_MODES = ("initial", "average")
_SPEED_KEYS = {
    "initial": ("initial_shock_speed_km_s", "initial_shock_speed_err_km_s"),
    "average": ("avg_shock_speed_km_s", "avg_shock_speed_err_km_s"),
}


#: V_A and B with their errors, as the results hold them.
_SPEED_PAIRS = (("alfven_speed_km_s", "alfven_speed_err_km_s"), ("magnetic_field_g", "magnetic_field_err_g"))


def _chosen_mode(inputs: Mapping[str, Any]) -> str:
    return "average" if str(inputs.get("speed_mode") or "initial") == "average" else "initial"


def _speed_behind(results: Mapping[str, Any], inputs: Mapping[str, Any]) -> tuple[float, float | None] | None:
    """The shock speed the results were made with and its error; None when the inputs have changed since."""
    used, used_err = (_number(inputs.get(key)) for key in _SPEED_KEYS[_chosen_mode(inputs)])
    va, mach = _number(results.get("alfven_speed_km_s")), _number(results.get("alfven_mach_number"))
    if not (used and va and mach) or used <= 0.0 or abs(va * mach / used - 1.0) > 2e-3:
        return None
    return used, used_err


def _at_speed(
    results: Mapping[str, Any], used: tuple[float, float | None], speed: float, speed_err: float | None
) -> dict[str, float | None]:
    """V_A and B at another shock speed: both are proportional to it."""
    out: dict[str, float | None] = {}
    used_speed, used_err = used
    for key, err_key in _SPEED_PAIRS:
        value, err = _number(results.get(key)), _number(results.get(err_key))
        out[key] = None if value is None else value * speed / used_speed
        out[err_key] = None
        if value and None not in (err, used_err, speed_err):
            # The part from the fits is common to both; only the speed's own error differs.
            from_fits = max(0.0, (err / value) ** 2 - (used_err / used_speed) ** 2)
            out[err_key] = abs(out[key]) * float(np.sqrt(from_fits + (speed_err / speed) ** 2))
    return out


def speed_values(results: Mapping[str, Any] | None, inputs: Mapping[str, Any] | None) -> dict[str, dict[str, float | None]]:
    """V_A and B with their errors for the "initial" and the "average" shock speed.

    The results hold them for the chosen speed. Both are proportional to the
    shock speed, so the other pair follows from it. X and M_A do not depend on
    the speed. A pair is all None when it cannot be told, also when the inputs
    are no longer those the results were made with.
    """
    src, given = dict(results or {}), dict(inputs or {})
    chosen = _chosen_mode(given)
    out = {mode: {key: None for pair in _SPEED_PAIRS for key in pair} for mode in SPEED_MODES}
    out[chosen] = {key: _number(src.get(key)) for pair in _SPEED_PAIRS for key in pair}

    other = "initial" if chosen == "average" else "average"
    speed, speed_err = (_number(given.get(key)) for key in _SPEED_KEYS[other])
    used = _speed_behind(src, given)
    if used is not None and speed and speed > 0.0:
        out[other] = _at_speed(src, used, speed, speed_err)
    return out


# --- The same event with every density model ---------------------------------------

#: How far the recalculated speed may be from the session's own before the comparison is refused.
_MODEL_TOLERANCE = 5e-3
#: Session values shown per shock speed: result key of compare_models() -> column.
_MODEL_KEYS = {
    "initial": ("initial_shock_speed_km_s", "initial_shock_speed_err_km_s", "initial_shock_height_rs", "initial_shock_height_err_rs"),
    "average": ("avg_shock_speed_km_s", "avg_shock_speed_err_km_s", "avg_shock_height_rs", "avg_shock_height_err_rs"),
}
_MODEL_COLUMNS = ("shock_speed_km_s", "shock_speed_err_km_s", "shock_height_rs", "shock_height_err_rs")


def _session_lane(session: Mapping[str, Any] | None) -> tuple | None:
    """What the fitted lane of a session depends on; None without a usable fit."""
    src = dict(session or {})
    fit = dict(src.get("fit_params") or {})
    a, b = _number(fit.get("a")), _number(fit.get("b"))
    span = src.get("fit_range_s") or src.get("time_range_s")
    if a is None or b is None or a <= 0.0 or not span:
        return None
    t0 = _number(src.get("t0_s")) or 0.0
    start, end = (float(value) - t0 for value in span)
    if start <= 0.0 or end <= start:
        return None
    a_err, b_err = (_number(value) for value in list(fit.get("std_errs") or (None, None))[:2])
    harmonic = 2 if int(_number(dict(src.get("shock_summary") or {}).get("harmonic_number")) or 1) == 2 else 1
    return a, b, a_err, b_err, start, end, harmonic


def session_backbone(session: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A session's fitted lane as the Analyzer samples it, at the fundamental; None without a usable fit."""
    lane = _session_lane(session)
    if lane is None:
        return None
    a, b, a_err, b_err, start, end, harmonic = lane
    since, freq, drift, drift_err = fitted_backbone(a, b, start, end, a_err=a_err, b_err=b_err)
    return {
        "time_s": since + (_number((session or {}).get("t0_s")) or 0.0),
        "freq_mhz": freq / harmonic,
        "drift_mhz_s": drift / harmonic,
        "drift_err_mhz_s": drift_err / harmonic,
        "harmonic_number": harmonic,
    }


@lru_cache(maxsize=64)
def _models_of_lane(lane: tuple, freq_err: float | None, fold: int) -> dict[str, dict[str, Any]]:
    # Kept, because every click in the band-splitting window asks for the same few lanes.
    a, b, a_err, b_err, start, end, harmonic = lane
    _since, freq, drift, drift_err = fitted_backbone(a, b, start, end, a_err=a_err, b_err=b_err)
    return compare_models(
        freq / harmonic,
        drift / harmonic,
        drift_err / harmonic,
        freq_err_mhz=np.nan if freq_err is None else freq_err,
        fold=fold,
    )


def compare_session_models(session: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """The Analyzer's model comparison, made again from a session's summary (read-only).

    Empty when the summary has no usable fit, or when its own model does not
    give back the speed it was saved with (its points changed after the fit).
    """
    lane = _session_lane(session)
    if lane is None:
        return {}
    src = dict(session or {})
    shock = dict(src.get("shock_summary") or {})
    # The frequency error only feeds the height's error, so it may be missing.
    fold = max(1, min(4, int(_number(src.get("fold")) or 1)))
    out = _models_of_lane(lane, _number(shock.get("start_freq_err_mhz")), fold)
    own = out[normalize_density_model(src.get("density_model"))]
    for key in ("initial_shock_speed_km_s", "avg_shock_speed_km_s"):
        saved, made = _number(shock.get(key)), _number(own.get(key))
        if not saved or made is None or abs(made / saved - 1.0) > _MODEL_TOLERANCE:
            return {}
    return out


#: Name, unit and digits of the compared values, for the range sentence and the tables.
MODEL_VALUES = (
    ("shock_speed_km_s", "shock speed", "km/s", 0),
    ("alfven_speed_km_s", "V_A", "km/s", 0),
    ("magnetic_field_g", "B", "G", 3),
)


def model_range_text(comparison: Mapping[str, Any], mode: str) -> str:
    """``shock speed 890–1240 km/s, V_A 610–850 km/s, B 1.02–1.42 G``: lowest and highest of the models."""
    ranges = dict(dict(comparison.get("ranges") or {}).get(mode) or {})
    return ", ".join(
        f"{name} {ranges[key][0]:.{digits}f}–{ranges[key][1]:.{digits}f} {unit}"
        for key, name, unit, digits in MODEL_VALUES
        if key in ranges
    )


def model_comparison(
    event: Mapping[str, Any],
    sessions: Sequence[Mapping[str, Any]] = (),
    *,
    session: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The event's shock speed, V_A and B with each density model.

    ``{"fold", "density_model", "rows": [{"density_model", "initial": {...},
    "average": {...}}], "ranges": {mode: {column: (low, high)}}}``, or empty
    when there are no results or no fit to compare. ``session`` stands in for
    an event without a named session. X and M_A come from the frequency ratio
    alone, so they are the same for every model; V_A and B follow the speed.
    """
    results, inputs = dict(event.get("results") or {}), dict(event.get("analysis_inputs") or {})
    used = _speed_behind(results, inputs)
    source = source_session(event, sessions) or (dict(session) if session and not sessions else None)
    models = compare_session_models(source) if used is not None else {}
    if not models:
        return {}
    rows = []
    for key, values in models.items():
        row: dict[str, Any] = {"density_model": key}
        for mode in SPEED_MODES:
            cells = {column: _number(values.get(name)) for column, name in zip(_MODEL_COLUMNS, _MODEL_KEYS[mode])}
            speed = cells["shock_speed_km_s"]
            if speed:
                cells.update(_at_speed(results, used, speed, cells["shock_speed_err_km_s"]))
            else:
                cells.update({key: None for pair in _SPEED_PAIRS for key in pair})
            row[mode] = cells
        rows.append(row)
    ranges: dict[str, dict[str, tuple[float, float]]] = {}
    for mode in SPEED_MODES:
        ranges[mode] = {}
        for column in ("shock_speed_km_s", "shock_height_rs", "alfven_speed_km_s", "magnetic_field_g"):
            known = [row[mode][column] for row in rows if row[mode][column] is not None]
            if len(known) > 1:
                ranges[mode][column] = (min(known), max(known))
    return {
        "fold": int(next(iter(models.values()))["fold"]),
        "density_model": normalize_density_model(source.get("density_model")),
        "rows": rows,
        "ranges": ranges,
    }


def method_text(event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]] = ()) -> str:
    """How the event's results were made, in one sentence for a report; "" without results."""
    state = results_state(event, sessions)
    if state == EARLIER_METHOD:
        return "Made with an earlier method (before version 3.4.0)."
    if state == OUTDATED:
        return "Out of date: made with an earlier method, and its session has changed since."
    results = dict(event.get("results") or {})
    if state != CURRENT or _number(results.get("magnetic_field_g")) is None:
        return ""
    used = shock_inputs(event.get("analysis_inputs"))
    band = normalize_type_ii_density_band(results.get("density_band"))
    lane = "harmonic" if used.harmonic_number == 2 else "fundamental"
    text = f"B uses the density of the {band} band ({lane} emission)"
    known = [
        mode
        for mode, values in speed_values(results, event.get("analysis_inputs")).items()
        if values["magnetic_field_g"] is not None
    ]
    text += f" and the {' or the '.join(known)} shock speed."
    if _number(results.get("magnetic_field_err_g")) is not None:
        text += " Errors come from the fits and the shock speed, not from the density model."
    return text


def shock_inputs(inputs: Mapping[str, Any] | None) -> ShockInputs:
    """The Analyzer inputs as the calculation takes them, at the chosen shock speed."""
    src = dict(inputs or {})
    average = str(src.get("speed_mode") or "initial") == "average"
    prefix = "avg" if average else "initial"
    return ShockInputs(
        speed_km_s=_number(src.get(f"{prefix}_shock_speed_km_s")),
        speed_err_km_s=_number(src.get(f"{prefix}_shock_speed_err_km_s")),
        fold=max(1, min(4, int(_number(src.get("fold")) or 1))),
        density_model=str(src.get("density_model") or "newkirk"),
        harmonic_number=2 if int(_number(src.get("harmonic_number")) or 1) == 2 else 1,
        t0_s=_number(src.get("t0_s")) or 0.0,
    )


def _harmonics_disagree(event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]]) -> bool:
    chosen = {str(value) for value in dict(event.get("analyzer_assignment") or {}).values() if value}
    numbers = {
        int((item.get("shock_summary") or {}).get("harmonic_number") or 1)
        for item in sessions or ()
        if str(item.get("id")) in chosen
    }
    return len(numbers) > 1


def evaluate_event(event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """``upper_fit``, ``lower_fit``, ``results``, ``profile`` and ``message`` of an event.

    ``event["analysis_inputs"]`` holds the values of its chosen session, as the
    session normalizers fill them in.
    """
    inputs = dict(event.get("analysis_inputs") or {})
    density_band = normalize_type_ii_density_band(event.get("density_band"))
    out = evaluate_bands(
        band_points(event, "upper"),
        band_points(event, "lower"),
        shock_inputs(inputs),
        density_band=density_band,
    )
    for band in ("upper_fit", "lower_fit"):
        if out[band]:
            out[band] = {key: value for key, value in out[band].items() if key not in ("fit_time", "fit_freq")}
    results = out["results"]
    if results:
        run = source_session(event, sessions)
        results["source_session_id"] = str(run.get("id")) if run else ""
        results["source_session_name"] = str(run.get("name") or "") if run else ""
        results["inputs_key"] = type_ii_inputs_key(inputs, density_band=density_band)
        if _harmonics_disagree(event, sessions):
            note = "One band's session is fundamental and the other harmonic; both bands should be the same."
            results["warning"] = " ".join(part for part in (results["warning"], note) if part)
    return out


def refresh_event(
    event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]] = (), *, fit_new: bool = True
) -> dict[str, Any]:
    """The event with results that follow from its session as it is now.

    Results from an earlier method are left as saved (see :func:`results_state`).
    Without ``fit_new`` (manual fitting) an event that has no results yet waits
    for the user.
    """
    out = dict(event)
    results = dict(out.get("results") or {})
    if has_results(results):
        if not results.get("method_version"):
            return out
        key = type_ii_inputs_key(out.get("analysis_inputs"), density_band=out.get("density_band"))
        source = str((source_session(out, sessions) or {}).get("id") or "")
        if results.get("inputs_key") == key and str(results.get("source_session_id") or "") == source:
            return out
    elif not fit_new:
        return out
    if max(band_points(out, "upper")[0].size, band_points(out, "lower")[0].size) < 2:
        return out
    done = evaluate_event(out, sessions)
    out.update({key: done[key] for key in ("upper_fit", "lower_fit", "results")})
    return out


def matching_session(event: Mapping[str, Any], band: str, sessions: Sequence[Mapping[str, Any]]) -> str:
    """The id of the one session whose lane the band's points follow; "" when none or several do."""
    times, freqs = band_points(event, band)
    good = np.isfinite(times) & np.isfinite(freqs) & (freqs > 0.0)
    times, freqs = times[good], freqs[good]
    if times.size < 2:
        return ""
    matches = []
    for item in sessions or ():
        fit, span = item.get("fit_params"), item.get("time_range_s")
        if not fit or not span:
            continue
        since = times - float(item.get("t0_s") or 0.0)
        inside = (times >= span[0]) & (times <= span[1]) & (since > 0.0)
        if np.mean(inside) < _MATCH_TIME_FRACTION:
            continue
        lane = power_law(since[inside], float(fit["a"]), float(fit["b"]))
        if float(np.median(np.abs(freqs[inside] / lane - 1.0))) <= _MATCH_FREQ_TOLERANCE:
            matches.append(str(item.get("id")))
    return matches[0] if len(matches) == 1 else ""


# --- The same lane picked several times -------------------------------------------

#: Attempts, the event's own points included, before a mean and spread are given.
MIN_ATTEMPTS = 3
#: Result key, error key, name, unit; V_A and B are given per shock speed.
REPEAT_RATIOS = (
    ("compression_ratio", "compression_ratio_err", "X", ""),
    ("alfven_mach_number", "alfven_mach_number_err", "M_A", ""),
)
REPEAT_SPEED_VALUES = (
    ("alfven_speed_km_s", "alfven_speed_err_km_s", "V_A", "km/s"),
    ("magnetic_field_g", "magnetic_field_err_g", "B", "G"),
)


def repeatability(event: Mapping[str, Any], sessions: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """How far the results move when the same lane is picked again.

    ``{"attempts", "failed", "rows": [{"name", "unit", "speed_mode", "values",
    "mean", "spread", "error"}]}``; empty without repeated picks or current
    results. The event's own points are the first attempt, and every attempt
    uses the event's session as it is now, so the shock speed is the same in
    all of them. ``spread`` is the sample standard deviation, from
    :data:`MIN_ATTEMPTS` attempts on; ``error`` is the one the results give.
    """
    picks = [pick for pick in (event.get("repeat_picks") or []) if isinstance(pick, Mapping)]
    if not picks or results_state(event, sessions) != CURRENT:
        return {}
    inputs = event.get("analysis_inputs")
    own = dict(event.get("results") or {})
    results, failed = [own], 0
    for pick in picks:
        made = evaluate_event({**dict(event), "upper": pick.get("upper"), "lower": pick.get("lower")}, sessions)["results"]
        if has_results(made):
            results.append(made)
        else:
            failed += 1
    by_speed = [speed_values(item, inputs) for item in results]

    def _row(name: str, unit: str, mode: str, values: list[Any], error: Any) -> dict[str, Any]:
        known = np.asarray([value for value in values if value is not None], dtype=float)
        enough = known.size >= MIN_ATTEMPTS
        return {
            "name": name,
            "unit": unit,
            "speed_mode": mode,
            "values": known.tolist(),
            "mean": float(np.mean(known)) if enough else None,
            "spread": float(np.std(known, ddof=1)) if enough else None,
            "error": _number(error),
        }

    rows = [
        _row(name, unit, "", [_number(item.get(key)) for item in results], own.get(err_key))
        for key, err_key, name, unit in REPEAT_RATIOS
    ]
    rows += [
        _row(name, unit, mode, [item[mode][key] for item in by_speed], by_speed[0][mode][err_key])
        for key, err_key, name, unit in REPEAT_SPEED_VALUES
        for mode in SPEED_MODES
    ]
    return {"attempts": len(results), "failed": failed, "rows": [row for row in rows if row["values"]]}


def repeat_texts(row: Mapping[str, Any]) -> tuple[str, str, str]:
    """Mean, spread and error of a :func:`repeatability` row, to the same number of decimals."""
    sigmas = [value for value in (row.get("spread"), row.get("error")) if value]
    decimals = int(np.clip(1 - np.floor(np.log10(min(sigmas))), 0, 6)) if sigmas else 3
    return tuple(
        "—" if row.get(key) is None else f"{row[key]:.{decimals}f}" for key in ("mean", "spread", "error")
    )
