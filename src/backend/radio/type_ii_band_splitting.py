"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

# Type II band-splitting: from the picked points of the two bands to the
# compression ratio X, the Alfven Mach number, the Alfven speed and the
# magnetic field.
#
# evaluate_bands() is the one calculation: the window, the exports, the project
# report and the saved events all use its result, so they always agree.
#
# Assumptions (Smerd et al. 1974; Vrsnak et al. 2002): a perpendicular shock in
# a low-beta plasma, with the upper band emitted behind the shock and the lower
# band ahead of it. The Alfven speed is that of the plasma ahead of the shock,
# so its density comes from the lower band unless the user chooses the upper.

from dataclasses import dataclass
import math
import warnings
from typing import Any

import numpy as np

from src.backend.radio.density_models import DEFAULT_DENSITY_MODEL, height_rs_from_frequency


MU_0 = 4.0 * math.pi * 1e-7
PROTON_MASS_KG = 1.67262192369e-27
PLASMA_FREQ_COEFF_MHZ = 0.00898

#: Version of the calculation, saved with its results. Results without one were
#: made before 3.4.0 (or its beta) and are never recalculated without asking.
METHOD_VERSION = 2
#: Samples of the averaging interval; fixed, so that results do not depend on
#: the time resolution of the file or on which window is open.
SAMPLE_COUNT = 512
DENSITY_BANDS = ("lower", "upper")
DEFAULT_DENSITY_BAND = "lower"


@dataclass(frozen=True)
class ShockInputs:
    """What the Analyzer supplies: the shock speed, and how it read the emission."""

    speed_km_s: float | None = None
    speed_err_km_s: float | None = None
    fold: int = 1
    density_model: str = DEFAULT_DENSITY_MODEL
    #: 2 for harmonic emission: the plasma frequency is half the observed one.
    harmonic_number: int = 1
    #: Time origin of the power-law fits, in seconds from the start of the data.
    t0_s: float = 0.0


def power_law(x: np.ndarray | float, a: float, b: float) -> np.ndarray | float:
    return a * np.power(x, -b)


def power_law_drift_rate(x: np.ndarray | float, a: float, b: float) -> np.ndarray | float:
    return -a * b * np.power(x, -b - 1.0)


def power_law_fit_mask(time_values: Any, freq_values: Any) -> np.ndarray:
    x = np.asarray(time_values, dtype=float).reshape(-1)
    y = np.asarray(freq_values, dtype=float).reshape(-1)
    return np.isfinite(x) & np.isfinite(y) & (x > 0.0) & (y > 0.0)


def initial_power_law_guess(time_values: Any, freq_values: Any) -> tuple[float, float]:
    x = np.asarray(time_values, dtype=float).reshape(-1)
    y = np.asarray(freq_values, dtype=float).reshape(-1)
    mask = power_law_fit_mask(x, y)
    if np.count_nonzero(mask) >= 2:
        lx = np.log(x[mask])
        ly = np.log(y[mask])
        try:
            slope, intercept = np.polyfit(lx, ly, 1)
            a0 = float(np.exp(intercept))
            b0 = float(max(1e-9, -slope))
            if np.isfinite(a0) and a0 > 0.0 and np.isfinite(b0):
                return a0, b0
        except Exception:
            pass

    positive_freqs = y[np.isfinite(y) & (y > 0.0)]
    if positive_freqs.size:
        return float(np.nanmax(positive_freqs)), 0.5
    return 1.0, 0.5


def fit_power_law(time_values: Any, freq_values: Any, *, t0_s: float = 0.0) -> dict[str, Any]:
    """Fit ``f = a (t - t0)^-b``.

    ``cov`` is the 2x2 covariance of (a, b), or None when it is undefined (two
    points fit exactly). ``fit_time`` is measured from ``t0_s``.
    """
    x = np.asarray(time_values, dtype=float).reshape(-1) - float(t0_s)
    y = np.asarray(freq_values, dtype=float).reshape(-1)
    mask = power_law_fit_mask(x, y)
    if np.count_nonzero(mask) < 2:
        where = "time > 0 s" if float(t0_s) == 0.0 else f"time after t0 = {float(t0_s):.1f} s"
        raise ValueError(f"Power-law fitting requires at least two points with {where} and frequency > 0 MHz.")
    if np.unique(x[mask]).size < 2:
        raise ValueError("Power-law fitting requires points at two different times.")

    fit_time = x[mask]
    fit_freq = y[mask]
    from scipy.optimize import OptimizeWarning, curve_fit

    with warnings.catch_warnings():
        # Two points leave the covariance undefined; it is reported as None below.
        warnings.simplefilter("ignore", OptimizeWarning)
        params, cov = curve_fit(
            power_law,
            fit_time,
            fit_freq,
            p0=initial_power_law_guess(fit_time, fit_freq),
            bounds=([1e-12, 1e-9], [np.inf, np.inf]),
            maxfev=10000,
        )
    a = float(params[0])
    b = abs(float(params[1]))

    std_errs = [math.nan, math.nan]
    try:
        diag = np.sqrt(np.diag(cov))
        if diag.size >= 2:
            std_errs = [float(diag[0]), float(diag[1])]
    except Exception:
        pass

    predicted = np.asarray(power_law(fit_time, a, b), dtype=float)
    residuals = fit_freq - predicted
    rmse = float(np.sqrt(np.mean(np.square(residuals)))) if residuals.size else math.nan
    ss_res = float(np.sum(np.square(residuals)))
    ss_tot = float(np.sum(np.square(fit_freq - np.mean(fit_freq))))
    if ss_tot > 0.0:
        r2 = float(1.0 - (ss_res / ss_tot))
    else:
        r2 = 1.0 if ss_res <= 1e-12 else 0.0

    return {
        "a": a,
        "b": b,
        "std_errs": std_errs,
        "cov": np.asarray(cov, dtype=float).tolist() if np.all(np.isfinite(cov)) else None,
        "t0_s": float(t0_s),
        "r2": r2,
        "rmse": rmse,
        "point_count": int(fit_time.size),
        "fit_time": fit_time,
        "fit_freq": fit_freq,
    }


def magnetic_field_gauss(alfven_speed_km_s: Any, plasma_freq_mhz: Any) -> Any:
    """B (gauss) of a plasma with this Alfven speed and electron plasma frequency."""
    density_m3 = np.square(np.asarray(plasma_freq_mhz, dtype=float) / PLASMA_FREQ_COEFF_MHZ) * 1e6
    return np.asarray(alfven_speed_km_s, dtype=float) * 1000.0 * np.sqrt(MU_0 * PROTON_MASS_KG * density_m3) * 1e4


def alfven_mach_number(compression_ratio: Any) -> Any:
    """M_A of a perpendicular shock in a low-beta plasma, from the compression ratio X."""
    x = np.asarray(compression_ratio, dtype=float)
    return np.sqrt((x * (x + 5.0)) / (2.0 * (4.0 - x)))


def fit_frequency(fit: dict[str, Any], time_seconds: Any) -> Any:
    """The fitted band frequency (MHz) at ``time_seconds``, measured on the data's own time axis."""
    t = np.asarray(time_seconds, dtype=float) - float(fit.get("t0_s") or 0.0)
    return power_law(t, float(fit["a"]), float(fit["b"]))


def _band_arrays(points: Any) -> tuple[np.ndarray, np.ndarray]:
    times, freqs = points
    t = np.asarray(times if times is not None else [], dtype=float).reshape(-1)
    f = np.asarray(freqs if freqs is not None else [], dtype=float).reshape(-1)
    if t.size != f.size:
        return np.array([], dtype=float), np.array([], dtype=float)
    return t, f


def _averaging_interval(upper_t: np.ndarray, lower_t: np.ndarray) -> tuple[float, float, str]:
    """The time both bands were picked over; the upper band's own span when they never overlap."""
    start = float(max(np.min(upper_t), np.min(lower_t)))
    end = float(min(np.max(upper_t), np.max(lower_t)))
    if end > start:
        return start, end, ""
    return (
        float(np.min(upper_t)),
        float(np.max(upper_t)),
        "The two bands do not overlap in time, so the lower-band fit was extrapolated.",
    )


class _BandCurves:
    """The averages and plasma parameters as functions of the four fit parameters."""

    def __init__(self, times: np.ndarray, density_band: str, inputs: ShockInputs):
        self.fit_time = times - inputs.t0_s
        self.density_band = density_band
        self.inputs = inputs

    def curves(self, params: Any) -> tuple[np.ndarray, np.ndarray]:
        au, bu, al, bl = (float(v) for v in params)
        return power_law(self.fit_time, au, bu), power_law(self.fit_time, al, bl)

    def values(self, params: Any) -> np.ndarray:
        """X, M_A, V_A and B; the last two are NaN without a shock speed."""
        upper, lower = self.curves(params)
        x = float((np.mean(upper) / np.mean(lower)) ** 2)
        with np.errstate(invalid="ignore", divide="ignore"):
            mach = float(alfven_mach_number(x))
        speed = self.inputs.speed_km_s
        if speed is None:
            return np.array([x, mach, np.nan, np.nan])
        va = float(speed) / mach
        observed = lower[0] if self.density_band == "lower" else upper[0]
        return np.array([x, mach, va, float(magnetic_field_gauss(va, observed / self.inputs.harmonic_number))])


def _parameter_errors(model: _BandCurves, params: np.ndarray, upper_fit: dict, lower_fit: dict) -> list[float | None]:
    """1-sigma errors of X, M_A, V_A and B, propagated linearly from the fits and the shock speed."""
    blocks = (upper_fit.get("cov"), lower_fit.get("cov"))
    if any(block is None for block in blocks):
        return [None, None, None, None]
    cov = np.zeros((4, 4), dtype=float)
    cov[:2, :2] = np.asarray(blocks[0], dtype=float)
    cov[2:, 2:] = np.asarray(blocks[1], dtype=float)
    jacobian = np.empty((4, 4), dtype=float)
    for index in range(4):
        step = 1e-6 * max(abs(float(params[index])), 1e-9)
        high, low = params.copy(), params.copy()
        high[index] += step
        low[index] -= step
        jacobian[:, index] = (model.values(high) - model.values(low)) / (2.0 * step)
    variance = np.einsum("ij,jk,ik->i", jacobian, cov, jacobian)
    speed, speed_err = model.inputs.speed_km_s, model.inputs.speed_err_km_s
    if speed is not None:
        # V_A and B are proportional to the shock speed. Without its error theirs is unknown.
        relative = float(speed_err) / float(speed) if speed_err is not None else math.nan
        variance[2:] += np.square(model.values(params)[2:] * relative)
    return [float(math.sqrt(v)) if math.isfinite(v) and v >= 0.0 else None for v in variance]


def _bvr_profile(model: _BandCurves, params: np.ndarray, times: np.ndarray) -> tuple[dict[str, Any] | None, str]:
    """The magnetic field against shock height, and a note on what was left out."""
    inputs = model.inputs
    upper, lower = model.curves(params)
    x = np.square(upper / lower)
    observed = lower if model.density_band == "lower" else upper
    plasma_freq = observed / inputs.harmonic_number
    with np.errstate(invalid="ignore", divide="ignore"):
        mach = alfven_mach_number(x)
        heights = np.asarray(height_rs_from_frequency(plasma_freq, inputs.density_model, inputs.fold), dtype=float)
    usable_x = np.isfinite(x) & (x > 1.0) & (x < 4.0)
    usable_height = np.isfinite(heights) & (heights > 0.0)
    keep = usable_x & usable_height
    notes = []
    if not np.all(usable_height):
        notes.append("part of the interval has no height in this density model")
    if not np.all(usable_x):
        notes.append("part of the interval has no valid compression ratio")
    note = f"B versus R leaves out samples: {' and '.join(notes)}." if notes else ""
    if np.count_nonzero(keep) < 2:
        return None, "B versus R has no valid shock heights with this density model and fold."
    va = float(inputs.speed_km_s) / mach[keep]
    field = magnetic_field_gauss(va, plasma_freq[keep])
    order = np.argsort(heights[keep])
    try:
        fit = fit_power_law(heights[keep][order], field[order])
    except (ValueError, RuntimeError):
        return None, "B versus R could not be fitted."
    return {
        "sample_times_s": times[keep][order],
        "heights_rs": heights[keep][order],
        "magnetic_field_g": field[order],
        "alfven_mach_number": mach[keep][order],
        "alfven_speed_km_s": va[order],
        "compression_ratio": x[keep][order],
        "fit": fit,
    }, note


def evaluate_bands(
    upper: Any,
    lower: Any,
    inputs: ShockInputs | None = None,
    *,
    density_band: str = DEFAULT_DENSITY_BAND,
) -> dict[str, Any]:
    """Everything that follows from the picked points of one band-splitting event.

    ``upper`` and ``lower`` are ``(times, frequencies)``. Never raises for what
    is only missing or unusable: what can be derived is, and ``message`` says
    what stands in the way of the rest. Returns

    * ``upper_fit``/``lower_fit``: the power-law fits, or None below two points;
    * ``results``: averages, X and M_A once both bands are fitted, and V_A and B
      once ``inputs`` has a shock speed, with 1-sigma errors (None if unknown);
    * ``profile``: the B-versus-R profile, or None.
    """
    inputs = inputs or ShockInputs()
    speed = inputs.speed_km_s
    if speed is not None and not (math.isfinite(float(speed)) and float(speed) > 0.0):
        inputs = ShockInputs(None, None, inputs.fold, inputs.density_model, inputs.harmonic_number, inputs.t0_s)
    density_band = density_band if density_band in DENSITY_BANDS else DEFAULT_DENSITY_BAND
    out: dict[str, Any] = {"upper_fit": None, "lower_fit": None, "results": {}, "profile": None, "message": ""}

    bands = {"upper": _band_arrays(upper), "lower": _band_arrays(lower)}
    missing = []
    for band, (times, freqs) in bands.items():
        if times.size < 2:
            missing.append(band)
            continue
        try:
            out[f"{band}_fit"] = fit_power_law(times, freqs, t0_s=inputs.t0_s)
        except (ValueError, RuntimeError) as exc:
            out["message"] = f"{band.capitalize()} band: {exc}"
    if missing:
        out["message"] = f"Pick at least two points on the {' and the '.join(missing)} band."
    upper_fit, lower_fit = out["upper_fit"], out["lower_fit"]
    if upper_fit is None or lower_fit is None:
        return out

    start, end, warning = _averaging_interval(
        upper_fit["fit_time"] + inputs.t0_s, lower_fit["fit_time"] + inputs.t0_s
    )
    times = np.linspace(start, end, SAMPLE_COUNT)
    model = _BandCurves(times, density_band, inputs)
    params = np.array([upper_fit["a"], upper_fit["b"], lower_fit["a"], lower_fit["b"]], dtype=float)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        upper_curve, lower_curve = model.curves(params)
        x, mach, va, field = model.values(params)
    if not math.isfinite(x) or x <= 1.0:
        out["message"] = "The upper band must lie above the lower band. Check which band the points are on."
        return out
    if x >= 4.0:
        out["message"] = f"The compression ratio X = {x:.2f} is not below 4, so these two lanes are not a split band."
        return out

    errors = _parameter_errors(model, params, upper_fit, lower_fit)
    observed = lower_curve[0] if density_band == "lower" else upper_curve[0]
    has_speed = inputs.speed_km_s is not None
    notes = [warning]
    if has_speed:
        out["profile"], note = _bvr_profile(model, params, times)
        notes.append(note)
    else:
        out["message"] = "Choose a session with an Analyzer fit to get V_A and B."
    out["results"] = {
        "start_time_s": start,
        "end_time_s": end,
        "upper_start_freq_mhz": float(upper_curve[0]),
        "lower_start_freq_mhz": float(lower_curve[0]),
        "avg_upper_freq_mhz": float(np.mean(upper_curve)),
        "avg_lower_freq_mhz": float(np.mean(lower_curve)),
        "bandwidth_mhz": float(np.mean(upper_curve - lower_curve)),
        "upper_avg_drift_mhz_s": float(np.mean(power_law_drift_rate(model.fit_time, params[0], params[1]))),
        "compression_ratio": float(x),
        "compression_ratio_err": errors[0],
        "alfven_mach_number": float(mach),
        "alfven_mach_number_err": errors[1],
        "alfven_speed_km_s": float(va) if has_speed else None,
        "alfven_speed_err_km_s": errors[2] if has_speed else None,
        "magnetic_field_g": float(field) if has_speed else None,
        "magnetic_field_err_g": errors[3] if has_speed else None,
        "density_freq_mhz": float(observed / inputs.harmonic_number) if has_speed else None,
        "density_band": density_band,
        "lower_extrapolated": bool(warning),
        "warning": " ".join(note for note in notes if note),
        "method_version": METHOD_VERSION,
    }
    return out
