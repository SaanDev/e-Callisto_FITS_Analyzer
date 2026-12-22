"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

A published Type II analysis, repeated with the app's own calculation.

Reference: arXiv:2603.26086 (v4), Sec. 4.5, Table 3 and Fig. 3: the burst of
2 March 2022 at Arecibo Observatory, fundamental lane, one-fold Newkirk model,
f = a t^-b with t counted from the start of the 17:30 UT file.

The paper's Fig. 3 was made with v2.2.0 or earlier, which averaged speed and
height over the lane picks. Since v2.5.0 the Analyzer averages over 400
points on the fitted curve instead. Both are checked here on the same picks: the
first reproduces the paper, the second is what a user sees today. It is 1.3 %
lower in speed, and its starting frequency is 1.9 MHz lower.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import curve_fit

from src.backend.radio.density_models import shock_parameters

PICKS_CSV = Path(__file__).parent / "fixtures" / "arecibo_20220302_lane_picks.csv"

#: Table 3 of the paper, with the extra digits its Fig. 3(d) shows.
PUBLISHED = {"drift": -0.0400, "speed": 449.00, "height": 1.715}
#: The rest of Fig. 3(d): the fit and the values at the start of the burst.
PUBLISHED_FIT = {"a": 82521.90, "b": 1.12, "r2": 0.8697, "rmse": 2.8773, "avg_freq": 34.84}
PUBLISHED_START = {"freq": 48.31, "speed": 486.81, "height": 1.522}

#: How far a result moves when the lane is drawn again. Measured, not chosen to
#: pass: the lasso of Fig. 3(c) was redrawn 600 times with its edges moved by
#: 1 MHz (sd, correlated over 30 s) and its ends by 5 s (sd). 95 % of the
#: results stay this close to the undisturbed one.
REDRAW_95 = {"drift": 0.0008, "speed": 9.0, "height": 0.005}
REDRAW_95_FIT = {"a": 10700.0, "b": 0.020, "r2": 0.013, "rmse": 0.11, "avg_freq": 0.24}
REDRAW_95_START = {"freq": 0.07, "speed": 9.7, "height": 0.001}

#: The picks are fixed, so the same code must return the same numbers.
SAME_CODE = 2e-4


def _power_law(t, a, b):
    return a * t ** (-b)


def _drift(t, a, b):
    return -a * b * t ** (-b - 1.0)


@pytest.fixture(scope="module")
def picks():
    """(time in s from the start of the 17:30 file, frequency in MHz) of every lane pick."""
    first, count, freq = np.loadtxt(PICKS_CSV, delimiter=",", skiprows=6, unpack=True)
    count = count.astype(int)
    samples = np.concatenate([np.arange(a, a + n) for a, n in zip(first.astype(int), count)])
    return samples * 0.25, np.repeat(freq, count)


@pytest.fixture(scope="module")
def fit(picks):
    """The Analyzer's least-squares power law: a, b and their standard errors."""
    t, f = picks
    slope, intercept = np.polyfit(np.log(t), np.log(f), 1)
    params, cov = curve_fit(
        _power_law, t, f, p0=(np.exp(intercept), -slope), bounds=([1e-12, 1e-9], [np.inf, np.inf]), maxfev=10000
    )
    return float(params[0]), float(params[1]), np.sqrt(np.diag(cov))


@pytest.fixture(scope="module")
def paper_method(picks, fit):
    """Speed and height at every pick, using the fitted drift: the averaging behind the published numbers."""
    t, f = picks
    a, b, errs = fit
    drift = _drift(t, a, b)
    result = shock_parameters(
        f,
        drift,
        np.abs(drift) * np.hypot(errs[0] / a, errs[1] / b),
        freq_err_mhz=float(np.std(f - _power_law(t, a, b))),
        model="newkirk",
        fold=1,
    )
    return {**result, "drift": float(np.mean(drift)), "drift_err": float(np.std(drift) / np.sqrt(drift.size))}


def test_the_picks_cover_the_published_interval_and_band(picks):
    # Fig. 3(d) shows points from 719 to 1392 s and from 22.4 to 54.9 MHz.
    t, f = picks
    assert t.size == 2690
    assert (t.min(), t.max()) == (718.5, 1392.25)
    assert (f.min(), f.max()) == (22.375, 54.938)


def test_the_power_law_fit_matches_the_paper(picks, fit):
    t, f = picks
    a, b, _errs = fit
    residual = f - _power_law(t, a, b)
    ours = {
        "a": a,
        "b": b,
        "r2": 1.0 - float(np.sum(residual ** 2) / np.sum((f - f.mean()) ** 2)),
        "rmse": float(np.sqrt(np.mean(residual ** 2))),
        "avg_freq": float(f.mean()),
    }
    for key, published in PUBLISHED_FIT.items():
        assert ours[key] == pytest.approx(published, abs=REDRAW_95_FIT[key]), key


def test_the_published_shock_values_come_back(paper_method):
    ours = paper_method
    assert ours["drift"] == pytest.approx(PUBLISHED["drift"], abs=REDRAW_95["drift"])
    assert ours["avg_shock_speed_km_s"] == pytest.approx(PUBLISHED["speed"], abs=REDRAW_95["speed"])
    assert ours["avg_shock_height_rs"] == pytest.approx(PUBLISHED["height"], abs=REDRAW_95["height"])
    assert ours["start_freq_mhz"] == pytest.approx(PUBLISHED_START["freq"], abs=REDRAW_95_START["freq"])
    assert ours["initial_shock_speed_km_s"] == pytest.approx(PUBLISHED_START["speed"], abs=REDRAW_95_START["speed"])
    assert ours["initial_shock_height_rs"] == pytest.approx(PUBLISHED_START["height"], abs=REDRAW_95_START["height"])

    # The quoted uncertainties: 0.0003 MHz/s, 1.27 km/s and 0.002 solar radii.
    assert ours["drift_err"] == pytest.approx(0.0003, abs=0.00005)
    assert ours["avg_shock_speed_err_km_s"] == pytest.approx(1.27, abs=0.05)
    assert ours["avg_shock_height_err_rs"] == pytest.approx(0.002, abs=0.0005)


def test_the_shock_calculation_has_not_moved(paper_method):
    ours = paper_method
    assert ours["drift"] == pytest.approx(-0.039961, rel=SAME_CODE)
    assert ours["avg_shock_speed_km_s"] == pytest.approx(448.864, rel=SAME_CODE)
    assert ours["avg_shock_height_rs"] == pytest.approx(1.714878, rel=SAME_CODE)
    assert ours["initial_shock_speed_km_s"] == pytest.approx(486.288, rel=SAME_CODE)
    assert ours["initial_shock_height_rs"] == pytest.approx(1.521894, rel=SAME_CODE)


def test_the_analyzer_window_on_the_same_picks(picks, fit):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from src.ui.radio.dialogs.analyze_dialog import AnalyzeDialog

    app = QApplication.instance() or QApplication([])
    t, f = picks
    dialog = AnalyzeDialog(t * 4.0, f, "Arecibo-Observatory_20220302_combined_time.fit", time_seconds=t)
    try:
        dialog.plot_fit()
        fitted, ours = dict(dialog._fit_params), dict(dialog._shock_summary)
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()

    assert (ours["density_model"], ours["fold"], ours["harmonic_number"]) == ("newkirk", 1, 1)
    assert fitted["a"] == pytest.approx(fit[0], rel=SAME_CODE)
    assert fitted["b"] == pytest.approx(fit[1], rel=SAME_CODE)

    # The three published averages agree within the redraw spread.
    assert ours["avg_drift_mhz_s"] == pytest.approx(PUBLISHED["drift"], abs=REDRAW_95["drift"])
    assert ours["avg_shock_speed_km_s"] == pytest.approx(PUBLISHED["speed"], abs=REDRAW_95["speed"])
    assert ours["avg_shock_height_rs"] == pytest.approx(PUBLISHED["height"], abs=REDRAW_95["height"])

    # What the window shows today. The speed is lower than the published one for
    # every lane, not by chance, and the start values do not agree with the paper
    # (48.31 MHz, 487 km/s, 1.522): both come from the averaging change above.
    assert ours["avg_drift_mhz_s"] == pytest.approx(-0.039940, rel=SAME_CODE)
    assert ours["avg_shock_speed_km_s"] == pytest.approx(443.009, rel=SAME_CODE)
    assert ours["avg_shock_height_rs"] == pytest.approx(1.713907, rel=SAME_CODE)
    assert ours["start_freq_mhz"] == pytest.approx(46.4248, rel=SAME_CODE)
    assert ours["initial_shock_speed_km_s"] == pytest.approx(474.326, rel=SAME_CODE)
    assert ours["initial_shock_height_rs"] == pytest.approx(1.540802, rel=SAME_CODE)
