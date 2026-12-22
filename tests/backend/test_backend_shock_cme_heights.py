"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The radio shock against the CME: the lane's heights, the CME fit extended back
to the burst with its 95% range, and what is said when it cannot be told.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pytest

from src.backend.radio.density_models import RSUN_KM as RADIO_RSUN_KM
from src.backend.radio.density_models import height_rs_from_frequency
from src.backend.session import shock_cme_heights as S
from src.backend.solar.coronagraph import RSUN_KM
from tests.backend.test_backend_type_ii_models import SPAN, T0, UPPER, _session

BASE = datetime(2022, 3, 2, 17, 30)
LANE_END = BASE + timedelta(seconds=SPAN[1])


def _track(key=S.PICKS, *, height, speed, first_min=20.0, step_min=12.0, count=6, noise=0.0, accel=0.0, order=1,
           error=None, seed=1):
    """A CME at ``height`` R☉ at the end of the lane, moving at ``speed`` km/s then (``accel`` in km/s²)."""
    rng = np.random.default_rng(seed)
    rows = []
    for index in range(count):
        t = (first_min + step_min * index) * 60.0
        h = height + (speed * t + 0.5 * accel * t * t) / RSUN_KM + (rng.normal(0.0, noise) if noise else 0.0)
        rows.append((LANE_END + timedelta(seconds=t), h) + ((error,) if error is not None else ()))
    return S.front_track(key, rows, order=order)


def test_radio_heights_are_the_analyzers():
    """The lane's heights follow the session's model, and their slope is its shock speed."""
    for model, harmonic, fold in (("newkirk", 1, 2), ("saito", 2, 1), ("mann", 1, 1)):
        session = _session(model, fold=fold, harmonic=harmonic)
        radio = S.radio_shock(session, BASE)
        assert radio.times[0] == BASE + timedelta(seconds=SPAN[0])
        assert abs((radio.times[-1] - LANE_END).total_seconds()) < 1e-3
        middle = (SPAN[0] + SPAN[1]) / 2
        freq = UPPER["a"] * (middle - T0) ** -UPPER["b"] / harmonic
        height, low, high = radio.at(BASE + timedelta(seconds=middle))
        assert height == pytest.approx(float(height_rs_from_frequency(freq, model, fold)), abs=1e-4)
        assert low <= height <= high and high > low
        seconds = np.array([(t - radio.times[0]).total_seconds() for t in radio.times])
        speed = np.gradient(radio.heights_rsun, seconds) * RADIO_RSUN_KM
        assert speed.mean() == pytest.approx(session["shock_summary"]["avg_shock_speed_km_s"], rel=0.01)


@pytest.mark.parametrize("share,verdict,word", [(0.72, S.ABOVE, "above"), (1.0, S.LEVEL, "level with"),
                                                (1.6, S.BELOW, "below")])
def test_a_known_cme_is_placed_where_it_was(share, verdict, word):
    radio = S.radio_shock(_session(), BASE)
    shock = float(radio.heights_rsun[-1])
    track = _track(height=share * shock, speed=700.0, noise=0.004)
    row = S.shock_cme_heights(radio, [track]).main
    assert row.when == radio.times[-1]  # the end of the lane needs the least extension
    assert row.extended == pytest.approx(timedelta(minutes=20), abs=timedelta(seconds=1))
    assert row.front_rsun == pytest.approx(share * shock, abs=row.margin_rsun)
    assert row.ratio == pytest.approx(1 / share, abs=0.03)
    assert row.verdict == verdict
    assert word in S.result_text(row)
    assert row.ratio_range[0] < row.ratio < row.ratio_range[1]


def test_every_density_model_must_agree_before_the_shock_is_called_above_or_below():
    radio = S.radio_shock(_session(), BASE)
    shock, low, high = radio.at(radio.times[-1])
    # Between the session's own height and the lowest model: the models disagree.
    between = (shock + low) / 2
    row = S.compare(radio, _track(height=between, speed=700.0, noise=0.0005))
    assert low < row.front_rsun < shock and row.margin_rsun < 0.02
    assert row.verdict == S.LEVEL


@pytest.mark.parametrize("order,count", [(1, 5), (2, 7)])
@pytest.mark.parametrize("known_errors", [False, True])
def test_the_range_holds_the_true_height_95_times_in_100(order, count, known_errors):
    """Extended back to the burst, whether the points' errors are known or read from their scatter."""
    rng = np.random.default_rng(5)
    t = 1200.0 + 720.0 * np.arange(count)
    accel = 0.02 if order == 2 else 0.0
    truth = 2.0 + (600.0 * t + 0.5 * accel * t * t) / RSUN_KM
    times = [BASE + timedelta(seconds=float(value)) for value in t]
    inside = 0
    trials = 1500
    for _ in range(trials):
        errors = [0.05] * count if known_errors else None
        series = S.HeightTimeSeries.build("CME", times, truth + rng.normal(0, 0.05, count), errors, order=order)
        height, margin = S.height_at(series, [BASE])
        inside += abs(height[0] - 2.0) <= margin[0]
    # With known errors the wider of the two ranges is used, so it may hold a little more often.
    assert 0.935 <= inside / trials <= (0.995 if known_errors else 0.965)


def test_two_times_give_a_height_but_no_verdict():
    radio = S.radio_shock(_session(), BASE)
    row = S.compare(radio, _track(height=1.5, speed=700.0, count=2))
    assert np.isfinite(row.front_rsun) and np.isnan(row.margin_rsun)
    assert row.verdict == S.UNCLEAR and "3 or more recorded times" in row.reason
    assert row.ratio_range is None and "±" not in S.height_text(row)
    # The points' own errors give the range that their scatter cannot.
    assert S.compare(radio, _track(height=1.1, speed=700.0, count=2, error=0.01)).verdict == S.ABOVE
    one = S.compare(radio, _track(height=1.5, speed=700.0, count=1))
    assert one.verdict == S.UNCLEAR and "2 or more" in one.reason and S.height_text(one) == "—"


def test_a_fit_that_falls_below_the_surface_is_not_a_height():
    radio = S.radio_shock(_session(), BASE)
    row = S.compare(radio, _track(height=-1.0, speed=1500.0, noise=0.01))
    assert row.verdict == S.UNCLEAR and "below the Sun's surface" in row.reason
    assert S.height_text(row) == "—" and S.ratio_text(row) == "—" and row.notes == ()


def test_a_wide_range_says_nothing_about_the_shock():
    radio = S.radio_shock(_session(), BASE)
    row = S.compare(radio, _track(height=1.6, speed=700.0, noise=0.5, count=4))
    assert row.margin_rsun > 0.5 * row.front_rsun
    assert row.verdict == S.UNCLEAR and "too uncertain" in S.suggestion_text(row)


def test_the_answer_is_marked_when_it_depends_on_the_fit():
    """An accelerating CME: a straight line puts it too low at the burst."""
    radio = S.radio_shock(_session(), BASE)
    shock = float(radio.heights_rsun[-1])

    def both(share):
        made = _track(height=share * shock, speed=350.0, accel=0.03, noise=0.001, count=8, first_min=15.0, step_min=6.0)
        rows = list(zip(made.series.times, made.series.heights_rsun))
        return S.compare(radio, made), S.compare(radio, S.front_track(S.PICKS, rows, order=2))

    straight, curved = both(1.015)
    assert (straight.verdict, curved.verdict) == (S.LEVEL, S.BELOW)
    assert curved.front_rsun == pytest.approx(1.015 * shock, abs=curved.margin_rsun)
    assert any("the shock below the front: the answer depends on the fit" in note for note in straight.notes)
    assert any("the shock level with the front: the answer depends on the fit" in note for note in curved.notes)
    # Far from the edge both fits agree, but the straight line's range misses the true height.
    straight, curved = both(1.5)
    assert straight.verdict == curved.verdict == S.BELOW
    assert any("but the answer stays the same" in note for note in straight.notes)


def test_notes_say_how_far_the_fit_was_extended_and_what_is_projected():
    radio = S.radio_shock(_session(), BASE)
    short = S.compare(radio, _track(height=1.2, speed=700.0, noise=0.002, first_min=90.0, step_min=12.0, count=4))
    assert any("1.5 h before the first recorded time, longer than the 36 min" in note for note in short.notes)
    assert any("measured on the sky" in note for note in short.notes)
    gcs = S.compare(radio, _track(S.GCS, height=1.2, speed=700.0, noise=0.002))
    assert not any("measured on the sky" in note for note in gcs.notes)


def test_overlapping_tracks_are_compared_where_both_were_seen():
    radio = S.radio_shock(_session(), BASE)
    start = radio.times[0] + (radio.times[-1] - radio.times[0]) / 2
    track = S.front_track(S.CIRCLES, [(start + timedelta(seconds=24 * i), 1.3 + 0.02 * i) for i in range(20)])
    row = S.compare(radio, track)
    assert row.extended == timedelta(0) and start < row.when < radio.times[-1]
    assert not any("extended" in note for note in row.notes)
    late = S.radio_shock(_session(), BASE + timedelta(hours=2))
    assert S.compare(late, track).when == late.times[0]


def test_what_is_missing_is_said():
    empty = S.shock_cme_heights(None, [None])
    assert empty.main is None and len(empty.notes) == 2 and S.result_text(empty.main) == ""
    radio = S.radio_shock(_session(), BASE)
    assert "No CME heights yet" in " ".join(S.shock_cme_heights(radio, []).notes)
    other = S.front_track(S.GCS, [(BASE + timedelta(hours=9 + i), 5.0 + i) for i in range(3)])
    result = S.shock_cme_heights(radio, [other])
    assert result.fronts == () and "recorded 8.8 h from the burst" in " ".join(result.notes)
    assert S.radio_shock(_session(), None) is None and S.radio_shock(None, BASE) is None
    assert S.front_track(S.PICKS, [(None, 2.0), (BASE, float("nan"))]) is None


def test_the_three_dimensional_front_is_the_one_the_result_is_told_for():
    radio = S.radio_shock(_session(), BASE)
    tracks = [_track(S.PICKS, height=1.2, speed=700.0, noise=0.002), _track(S.GCS, height=1.3, speed=800.0, noise=0.002),
              _track(S.GCS_SHOCK, height=1.6, speed=900.0, noise=0.002)]
    result = S.shock_cme_heights(radio, tracks)
    assert [row.key for row in result.comparisons] == [S.GCS, S.PICKS, S.GCS_SHOCK]
    assert result.main_key == S.GCS
    assert S.shock_cme_heights(radio, tracks, main_key=S.PICKS).main.key == S.PICKS
    # One GCS fit has no height at the burst, so the picks speak instead.
    single = _track(S.GCS, height=1.3, speed=800.0, count=1)
    assert S.shock_cme_heights(radio, [single, tracks[0]]).main_key == S.PICKS
    assert S.shock_cme_heights(radio, tracks, main_key=S.CIRCLES).main_key == S.GCS


def test_table_caption_and_saved_values_repeat_the_same_numbers():
    radio = S.radio_shock(_session(), BASE)
    result = S.shock_cme_heights(radio, [_track(S.GCS, height=1.3, speed=800.0, noise=0.002, error=0.05)])
    row = result.main
    cells = dict(zip(S.COMPARISON_HEADERS, S.comparison_rows(result)[0]))
    caption = S.report_caption(result)
    for text in (cells["CME (R☉)"], cells["Shock / CME"], cells["Time (UT)"], S.result_text(row), S.CAVEAT):
        assert text in caption
    rows = [dict(zip(S.DATA_HEADERS, values)) for values in S.data_rows(result)]
    measured = [r for r in rows if r["kind"] == "measured"]
    assert len(measured) == 6 and measured[0]["error_1sigma_rsun"] == 0.05
    fitted = [r for r in rows if r["kind"] == "linear fit"]
    assert fitted[0]["low_rsun"] < fitted[0]["height_rsun"] < fitted[0]["high_rsun"]
    assert {r["kind"] for r in rows} == {"radio", "measured", "linear fit"}


@pytest.mark.parametrize("burst_only", [False, True])
def test_the_graph_starts_at_the_surface_and_is_opaque(burst_only, tmp_path):
    from src.backend.common.figure_export import save_figure

    radio = S.radio_shock(_session(), BASE)
    result = S.shock_cme_heights(radio, [_track(S.GCS, height=1.3, speed=800.0, noise=0.01, error=0.05),
                                         _track(S.PICKS, height=1.2, speed=700.0, noise=0.01, order=2)])
    fig = S.heights_figure(result, title=S.heights_title(result), burst_only=burst_only)
    ax = fig.axes[0]
    assert ax.get_ylim()[0] == 1.0 and "2022-03-02" in ax.get_title()
    assert ax.get_ylim()[1] >= radio.high_rsun.max()
    labels = [text.get_text() for text in ax.get_legend().get_texts()]
    assert labels[0] == "Radio shock (2×Newkirk)" and "GCS apex: 95% range of the fit" in labels
    assert ("GCS apex" in labels) == (not burst_only)  # no recorded image falls inside the burst's minutes
    assert all(c.get_alpha() in (None, 1.0) for c in ax.collections)  # EPS has no transparency
    for suffix in ("png", "eps"):
        assert save_figure(fig, tmp_path / f"heights.{suffix}").stat().st_size > 5000


def test_an_empty_graph_can_still_be_drawn():
    assert S.heights_figure(S.shock_cme_heights(None, [])).axes
    assert S.heights_figure(S.shock_cme_heights(S.radio_shock(_session(), BASE), [])).axes
