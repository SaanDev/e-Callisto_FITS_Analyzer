"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

A published band-splitting analysis, repeated with the app's own calculation.

Reference: Vasanth et al. 2014, Solar Physics (arXiv:1305.1760), Table 2, for a
perpendicular shock: the Type II burst of 13 June 2010 seen at Hiraiso, its
harmonic lane, the one-fold Newkirk model, and the density of the lower band
(their Eqs. 1 to 5, the same method as the app's).

This checks the step from X, the plasma frequency and the shock speed to M_A,
V_A and B, and from the frequency to the height. It does not check the picking
of the lanes or the shock speed: the paper gives no picks, so the lanes here are
made up to have the published X and frequency, and the speed is the paper's.
"""

from __future__ import annotations

from itertools import product

import numpy as np
import pytest

from src.backend.radio.density_models import height_rs_from_frequency
from src.backend.radio.type_ii_band_splitting import ShockInputs, evaluate_bands

#: UT: plasma frequency (MHz), shock speed (km/s), X, then M_A, V_A (km/s) and B (G).
TABLE_2 = {
    "05:39": (78.0, 818.0, 1.44, 1.35, 606.0, 2.41),
    "05:40": (66.0, 603.0, 1.53, 1.42, 425.0, 1.43),
    "05:41": (59.0, 580.0, 1.54, 1.43, 406.0, 1.22),
}
#: Plasma frequency (MHz) and distance from the Sun's centre (R☉), for every time in the table.
HEIGHTS = {99.0: 1.24, 78.0: 1.32, 66.0: 1.39, 59.0: 1.43, 52.0: 1.49}

#: Half a unit in the last printed digit of each column.
ROUNDING = {"freq": 0.5, "speed": 0.5, "x": 0.005, "mach": 0.005, "va": 0.5, "field": 0.005}


def _results(freq_mhz, speed_km_s, x, density_band="lower"):
    """The app's results for a drifting harmonic lane pair with this X, starting at this plasma frequency."""
    times = np.linspace(100.0, 160.0, 7)
    lower = 2.0 * freq_mhz * (times / times[0]) ** -0.8
    out = evaluate_bands(
        (times, lower * np.sqrt(x)), (times, lower),
        ShockInputs(speed_km_s=speed_km_s, harmonic_number=2), density_band=density_band,
    )
    made = out["results"]
    return made["alfven_mach_number"], made["alfven_speed_km_s"], made["magnetic_field_g"]


@pytest.mark.parametrize("ut", TABLE_2)
def test_the_published_mach_number_alfven_speed_and_field_come_back(ut):
    freq, speed, x, *published = TABLE_2[ut]
    # The paper's inputs are rounded, so its results may lie anywhere between these.
    corners = np.array([
        _results(freq + f * ROUNDING["freq"], speed + v * ROUNDING["speed"], x + dx * ROUNDING["x"])
        for f, v, dx in product((-1, 1), repeat=3)
    ])
    for value, low, high, own in zip(
        published, corners.min(axis=0), corners.max(axis=0), (ROUNDING["mach"], ROUNDING["va"], ROUNDING["field"])
    ):
        assert low - own <= value <= high + own
    # That leaves little room: the printed inputs alone are within half a percent.
    assert _results(freq, speed, x) == pytest.approx(published, rel=0.005)


@pytest.mark.parametrize("ut", TABLE_2)
def test_the_upper_bands_density_does_not_give_the_published_field(ut):
    freq, speed, x, _mach, _va, field = TABLE_2[ut]
    upper = _results(freq, speed, x, density_band="upper")[2]
    assert upper == pytest.approx(field * np.sqrt(x), rel=0.005)
    assert upper > 1.19 * field


def test_the_published_heights_come_back():
    for freq, height in HEIGHTS.items():
        # 0.01: the table cuts off its last digit for some rows and rounds it for others.
        assert height_rs_from_frequency(freq, "newkirk", 1) == pytest.approx(height, abs=0.01)
