"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The Type II band-splitting calculation (src/backend/radio/type_ii_band_splitting.py).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from src.backend.radio.density_models import height_rs_from_frequency
from src.backend.radio.type_ii_band_splitting import (
    METHOD_VERSION,
    MU_0,
    PLASMA_FREQ_COEFF_MHZ,
    PROTON_MASS_KG,
    ShockInputs,
    evaluate_bands,
    fit_frequency,
    fit_power_law,
    magnetic_field_gauss,
)

T = np.linspace(60.0, 240.0, 13)
RATIO = 1.2


def _lanes(times=T, ratio=RATIO, t0=0.0):
    upper = 600.0 * np.power(times - t0, -0.5)
    return (times, upper), (times, upper / ratio)


def test_fit_power_law_returns_compact_metrics():
    times = np.array([1.0, 2.0, 3.0, 4.0])
    fit = fit_power_law(times, 96.0 * np.power(times, -0.42))
    assert fit["point_count"] == 4
    assert fit["a"] == pytest.approx(96.0)
    assert fit["b"] == pytest.approx(0.42)
    assert fit["r2"] > 0.999
    assert fit["rmse"] < 1e-6


def test_two_points_fit_without_an_error_estimate():
    fit = fit_power_law([1.0, 2.0], [90.0, 70.0])
    assert fit["cov"] is None
    with pytest.raises(ValueError):
        fit_power_law([1.0, 1.0], [90.0, 70.0])


def test_results_match_the_plasma_formulae():
    upper, lower = _lanes()
    out = evaluate_bands(upper, lower, ShockInputs(speed_km_s=1000.0))
    r = out["results"]
    x = RATIO**2
    mach = math.sqrt(x * (x + 5.0) / (2.0 * (4.0 - x)))
    density_m3 = (lower[1][0] / PLASMA_FREQ_COEFF_MHZ) ** 2 * 1e6
    field = 1000.0 / mach * 1e3 * math.sqrt(MU_0 * PROTON_MASS_KG * density_m3) * 1e4
    assert (r["start_time_s"], r["end_time_s"]) == (60.0, 240.0)
    assert r["compression_ratio"] == pytest.approx(x)
    assert r["alfven_mach_number"] == pytest.approx(mach)
    assert r["alfven_speed_km_s"] == pytest.approx(1000.0 / mach)
    assert r["magnetic_field_g"] == pytest.approx(field)
    assert r["upper_start_freq_mhz"] == pytest.approx(upper[1][0])
    assert r["bandwidth_mhz"] == pytest.approx(r["avg_upper_freq_mhz"] - r["avg_lower_freq_mhz"])
    assert r["upper_avg_drift_mhz_s"] < 0.0
    assert r["warning"] == "" and out["message"] == ""
    assert r["method_version"] == METHOD_VERSION


def test_x_and_mach_need_no_shock_speed():
    out = evaluate_bands(*_lanes())
    r = out["results"]
    assert r["compression_ratio"] == pytest.approx(RATIO**2)
    assert r["alfven_mach_number"] > 1.0
    assert r["alfven_speed_km_s"] is None and r["magnetic_field_g"] is None
    assert out["profile"] is None
    assert "session" in out["message"]


def test_missing_points_are_named_and_the_other_band_is_still_fitted():
    upper, _lower = _lanes()
    out = evaluate_bands(upper, ([], []))
    assert out["upper_fit"]["b"] == pytest.approx(0.5)
    assert out["lower_fit"] is None and out["results"] == {}
    assert "lower band" in out["message"]


def test_density_band_sets_the_density_of_b_and_the_heights():
    upper, lower = _lanes()
    inputs = ShockInputs(speed_km_s=1000.0)
    low = evaluate_bands(upper, lower, inputs)
    high = evaluate_bands(upper, lower, inputs, density_band="upper")
    # B follows the plasma frequency, so the upper band gives sqrt(X) times the field.
    assert high["results"]["magnetic_field_g"] / low["results"]["magnetic_field_g"] == pytest.approx(RATIO)
    assert low["profile"]["heights_rs"][0] == pytest.approx(float(height_rs_from_frequency(lower[1][0])))
    assert high["profile"]["heights_rs"][0] == pytest.approx(float(height_rs_from_frequency(upper[1][0])))


@pytest.mark.parametrize("harmonic", [1, 2])
@pytest.mark.parametrize("model", ["newkirk", "saito", "leblanc", "mann"])
@pytest.mark.parametrize("band", ["lower", "upper"])
def test_b_vs_r_starts_at_the_reported_b_and_uses_the_model(harmonic, model, band):
    upper, lower = _lanes()
    out = evaluate_bands(
        upper,
        lower,
        ShockInputs(speed_km_s=1000.0, fold=2, density_model=model, harmonic_number=harmonic),
        density_band=band,
    )
    profile, r = out["profile"], out["results"]
    observed = (lower if band == "lower" else upper)[1][0]
    assert profile["magnetic_field_g"][0] == pytest.approx(r["magnetic_field_g"])
    assert r["density_freq_mhz"] == pytest.approx(observed / harmonic)
    assert profile["heights_rs"][0] == pytest.approx(float(height_rs_from_frequency(observed / harmonic, model, 2)))
    assert np.all(np.diff(profile["heights_rs"]) > 0.0)
    assert profile["fit"]["b"] > 0.0


def test_harmonic_emission_halves_b_but_not_x():
    upper, lower = _lanes()
    one = evaluate_bands(upper, lower, ShockInputs(speed_km_s=900.0))["results"]
    two = evaluate_bands(upper, lower, ShockInputs(speed_km_s=900.0, harmonic_number=2))["results"]
    assert two["magnetic_field_g"] == pytest.approx(one["magnetic_field_g"] / 2.0)
    assert two["compression_ratio"] == pytest.approx(one["compression_ratio"])


def test_time_origin_makes_the_fit_independent_of_where_the_lane_sits_in_the_file():
    here = evaluate_bands(*_lanes())
    times = T + 600.0
    later = evaluate_bands(*_lanes(times, t0=600.0), ShockInputs(t0_s=600.0))
    assert later["upper_fit"]["b"] == pytest.approx(here["upper_fit"]["b"])
    assert later["results"]["upper_avg_drift_mhz_s"] == pytest.approx(here["results"]["upper_avg_drift_mhz_s"])
    assert fit_frequency(later["upper_fit"], times[0]) == pytest.approx(600.0 * 60.0**-0.5)
    # Points before t0 cannot be fitted, and that is said.
    before = evaluate_bands(*_lanes(), ShockInputs(t0_s=5000.0))
    assert "after t0" in before["message"]


def test_averages_run_over_the_overlap_of_the_bands():
    times_low = T + 30.0
    lower = (times_low, 500.0 * np.power(times_low, -0.5))
    r = evaluate_bands(_lanes()[0], lower)["results"]
    assert (r["start_time_s"], r["end_time_s"]) == (90.0, 240.0)
    assert r["lower_extrapolated"] is False and r["warning"] == ""


def test_bands_without_overlap_warn_about_extrapolation():
    times_low = T + 400.0
    lower = (times_low, 500.0 * np.power(times_low, -0.5))
    r = evaluate_bands(_lanes()[0], lower)["results"]
    assert (r["start_time_s"], r["end_time_s"]) == (60.0, 240.0)
    assert r["lower_extrapolated"] is True
    assert "extrapolated" in r["warning"]


def test_swapped_and_unrelated_bands_are_explained():
    upper, lower = _lanes()
    swapped = evaluate_bands(lower, upper)
    assert swapped["results"] == {} and "above the lower band" in swapped["message"]
    apart = evaluate_bands(*_lanes(ratio=2.1))
    assert apart["results"] == {} and "not below 4" in apart["message"]


def test_heights_outside_the_density_model_are_left_out_and_noted():
    # 77 MHz needs a denser corona than Leblanc's model has at 1 R_sun for 1-fold.
    times = np.linspace(1.0, 60.0, 20)
    out = evaluate_bands(
        *_lanes(times), ShockInputs(speed_km_s=900.0, density_model="leblanc")
    )
    assert out["profile"] is not None
    assert np.all(np.isfinite(out["profile"]["heights_rs"]))
    assert out["profile"]["heights_rs"].size < 512
    assert "no height" in out["results"]["warning"]
    assert out["results"]["magnetic_field_g"] > 0.0


def test_errors_agree_with_a_monte_carlo_run():
    rng = np.random.default_rng(4)
    upper, lower = _lanes(np.linspace(60.0, 240.0, 25))
    sigma, speed, speed_err = 0.4, 1000.0, 30.0
    keys = ("compression_ratio", "alfven_mach_number", "alfven_speed_km_s", "magnetic_field_g")
    err_keys = ("compression_ratio_err", "alfven_mach_number_err", "alfven_speed_err_km_s", "magnetic_field_err_g")
    values, errors = [], []
    for _ in range(1500):
        r = evaluate_bands(
            (upper[0], upper[1] + rng.normal(0.0, sigma, 25)),
            (lower[0], lower[1] + rng.normal(0.0, sigma, 25)),
            ShockInputs(speed_km_s=rng.normal(speed, speed_err), speed_err_km_s=speed_err),
        )["results"]
        values.append([r[key] for key in keys])
        errors.append([r[key] for key in err_keys])
    scatter = np.std(values, axis=0)
    stated = np.sqrt(np.mean(np.square(errors), axis=0))
    assert stated == pytest.approx(scatter, rel=0.10)


def test_errors_are_none_when_they_are_unknown():
    upper, lower = _lanes()
    r = evaluate_bands(upper, lower, ShockInputs(speed_km_s=1000.0))["results"]
    assert r["compression_ratio_err"] is not None
    assert r["magnetic_field_err_g"] is None  # no error on the shock speed
    two = evaluate_bands((upper[0][:2], upper[1][:2]), (lower[0][:2], lower[1][:2]))["results"]
    assert two["compression_ratio"] == pytest.approx(RATIO**2)
    assert two["compression_ratio_err"] is None


def test_magnetic_field_scales_with_speed_and_frequency():
    base = float(magnetic_field_gauss(500.0, 60.0))
    assert float(magnetic_field_gauss(1000.0, 60.0)) == pytest.approx(2.0 * base)
    assert float(magnetic_field_gauss(500.0, 120.0)) == pytest.approx(2.0 * base)


def test_value_with_error_follows_the_size_of_the_error():
    from src.backend.session.type_ii_events import value_with_error

    assert value_with_error(1.27399, 0.0038) == "1.2740 ± 0.0038"
    assert value_with_error(834.2, 33.4) == "834 ± 33"
    assert value_with_error(744.4, None, digits=0) == "744"
    assert value_with_error(744.4, 0.0) == "744.400"
    assert value_with_error(None, 0.1) == "—"
    assert value_with_error(float("nan"), None) == "—"


def test_method_text_tells_the_band_or_that_the_results_are_old():
    from src.backend.session.type_ii_events import method_text

    event = {
        "analysis_inputs": {"harmonic_number": 2, "speed_mode": "average"},
        "results": {"compression_ratio": 1.4, "magnetic_field_g": 1.0, "density_band": "lower", "method_version": 2},
    }
    text = method_text(event)
    assert "lower band" in text and "harmonic" in text and "average shock speed" in text
    old = {"analysis_inputs": {}, "results": {"compression_ratio": 1.4, "magnetic_field_g": 1.0}}
    assert "earlier method" in method_text(old)
    assert method_text({}) == ""
