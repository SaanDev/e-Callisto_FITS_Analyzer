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

from typing import Any, Mapping, Sequence

import numpy as np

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


def speed_values(results: Mapping[str, Any] | None, inputs: Mapping[str, Any] | None) -> dict[str, dict[str, float | None]]:
    """V_A and B with their errors for the "initial" and the "average" shock speed.

    The results hold them for the chosen speed. Both are proportional to the
    shock speed, so the other pair follows from it. X and M_A do not depend on
    the speed. A pair is all None when it cannot be told, also when the inputs
    are no longer those the results were made with.
    """
    src, given = dict(results or {}), dict(inputs or {})
    chosen = "average" if str(given.get("speed_mode") or "initial") == "average" else "initial"
    pairs = (("alfven_speed_km_s", "alfven_speed_err_km_s"), ("magnetic_field_g", "magnetic_field_err_g"))
    out = {mode: {key: None for pair in pairs for key in pair} for mode in SPEED_MODES}
    out[chosen] = {key: _number(src.get(key)) for pair in pairs for key in pair}

    other = "initial" if chosen == "average" else "average"
    used, used_err = (_number(given.get(key)) for key in _SPEED_KEYS[chosen])
    speed, speed_err = (_number(given.get(key)) for key in _SPEED_KEYS[other])
    va, mach = out[chosen]["alfven_speed_km_s"], _number(src.get("alfven_mach_number"))
    if not (used and speed and va and mach) or used <= 0.0 or speed <= 0.0:
        return out
    if abs(va * mach / used - 1.0) > 2e-3:
        return out
    for key, err_key in pairs:
        value, err = out[chosen][key], out[chosen][err_key]
        if value is None:
            continue
        out[other][key] = value * speed / used
        if value and None not in (err, used_err, speed_err):
            # The part from the fits is common to both; only the speed's own error differs.
            from_fits = max(0.0, (err / value) ** 2 - (used_err / used) ** 2)
            out[other][err_key] = abs(out[other][key]) * float(np.sqrt(from_fits + (speed_err / speed) ** 2))
    return out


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
