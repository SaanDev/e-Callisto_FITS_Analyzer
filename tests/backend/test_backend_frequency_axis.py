"""
Frequency-axis helper tests.
"""

from __future__ import annotations

import numpy as np

from src.backend.radio.frequency_axis import (
    even_frequency_rows,
    rows_for_image,
    axis_edges,
    finite_data_limits,
    frequency_edges,
    frequency_gap_spans,
    invalid_row_mask,
    masked_display_data,
    matplotlib_extent,
    percentile_data_limits,
    pyqtgraph_extent,
)


def test_frequency_edges_descending_axis_cover_full_channel_bounds():
    freqs = np.array([300.0, 290.0, 280.0], dtype=float)

    edges = frequency_edges(freqs, default_step=10.0)

    assert np.allclose(edges, np.array([305.0, 295.0, 285.0, 275.0]))


def test_axis_edges_cover_full_time_channel_bounds():
    times = np.array([1.0, 2.0, 3.0, 4.0], dtype=float)

    edges = axis_edges(times, default_step=1.0)

    assert np.allclose(edges, np.array([0.5, 1.5, 2.5, 3.5, 4.5]))


def test_matplotlib_and_pyqtgraph_extents_use_same_frequency_bounds():
    freqs = np.array([300.0, 290.0, 280.0], dtype=float)
    time = np.array([5.0, 6.0, 7.0], dtype=float)

    mpl_extent = matplotlib_extent(freqs, time, default_step=10.0)
    qt_extent = pyqtgraph_extent(freqs, time, default_step=10.0)

    assert mpl_extent == [5.0, 7.0, 275.0, 305.0]
    assert qt_extent == [5.0, 7.0, 305.0, 275.0]


def test_invalid_row_mask_respects_explicit_gap_rows():
    data = np.array(
        [
            [10.0, 11.0],
            [np.nan, np.nan],
            [20.0, 21.0],
        ],
        dtype=float,
    )
    gap_row_mask = np.array([False, False, True], dtype=bool)

    out = invalid_row_mask(data, gap_row_mask)

    assert np.array_equal(out, np.array([False, True, True], dtype=bool))


def test_frequency_gap_spans_groups_contiguous_gap_rows():
    freqs = np.array([130.0, 120.0, 110.0, 100.0, 90.0], dtype=float)
    gap_row_mask = np.array([False, True, True, False, True], dtype=bool)

    spans = frequency_gap_spans(freqs, gap_row_mask, default_step=10.0)

    assert spans == [(105.0, 125.0), (85.0, 95.0)]


def test_masked_display_data_and_limits_ignore_gap_rows():
    data = np.array(
        [
            [10.0, 11.0],
            [np.nan, np.nan],
            [20.0, 21.0],
        ],
        dtype=float,
    )

    masked = masked_display_data(data)
    vmin, vmax = finite_data_limits(data)

    assert masked.mask[1, 0]
    assert masked.mask[1, 1]
    assert vmin == 10.0
    assert vmax == 21.0


def test_percentile_data_limits_ignore_non_finite_values():
    data = np.array(
        [
            [0.0, 10.0, np.nan],
            [20.0, np.inf, 30.0],
        ],
        dtype=float,
    )

    vmin, vmax = percentile_data_limits(data, 5.0, 98.0)

    finite = np.array([0.0, 10.0, 20.0, 30.0], dtype=float)
    assert vmin == np.percentile(finite, 5.0)
    assert vmax == np.percentile(finite, 98.0)


# Two scales with different steps and the repeated test rows of a CALLISTO file.
UNEVEN = np.concatenate([np.arange(400.0, 200.0, -10.0), np.arange(200.0, 50.0, -1.0), np.full(8, 50.0)])


def _drawn_at(freqs, rows):
    """The frequency each image row is drawn at."""
    edges = matplotlib_extent(freqs, np.arange(2.0))[2:]
    top, bottom = edges[1], edges[0]
    return top + (np.arange(len(rows)) + 0.5) * (bottom - top) / len(rows)


def test_even_tables_are_drawn_as_they_are():
    data = np.arange(12.0).reshape(6, 2)
    for freqs in (np.linspace(80.0, 20.0, 6), np.linspace(20.0, 80.0, 6), np.round(np.linspace(80.0, 20.0, 200), 1)):
        assert even_frequency_rows(freqs) is None
    assert rows_for_image(data, np.linspace(80.0, 20.0, 6)) is data
    assert even_frequency_rows(np.array([50.0, 50.0, 50.0])) is None
    assert even_frequency_rows(np.array([80.0, np.nan, 20.0])) is None
    assert even_frequency_rows(np.array([80.0, 20.0])) is None


def test_uneven_tables_are_drawn_at_their_own_frequencies():
    for freqs in (UNEVEN, UNEVEN[::-1]):
        rows = even_frequency_rows(freqs)
        drawn = _drawn_at(freqs, rows)
        nearest = np.abs(freqs[None, :] - drawn[:, None]).min(axis=1)
        np.testing.assert_allclose(np.abs(freqs[rows] - drawn), nearest, atol=1e-9)
        assert set(np.unique(freqs)) == set(freqs[rows])
        # Of the rows that repeat 50 MHz, the one next to 51 MHz is shown.
        assert set(rows[freqs[rows] == 50.0]) == {int(np.flatnonzero(freqs == 51.0)[0]) + (1 if freqs is UNEVEN else -1)}


def test_a_long_observation_is_not_multiplied():
    assert len(even_frequency_rows(UNEVEN)) > 2 * UNEVEN.size
    assert len(even_frequency_rows(UNEVEN, columns=345_600)) == UNEVEN.size
