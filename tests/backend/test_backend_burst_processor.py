"""
Backend tests for FITS combination helpers.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("astropy")

from astropy.io import fits

from src.backend.radio import burst_processor
from src.backend.radio import fits_io
from src.backend.radio.callisto_naming import station_from_name


class FakeHDU:
    def __init__(self, data=None, header=None):
        self.data = data
        self.header = header or fits.Header()


class FakeHDUList(list):
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def close(self):
        return None


class FakeBinaryColumns:
    def __init__(self, dtype):
        self.dtype = np.dtype(dtype)
        self.names = list(self.dtype.names or [])


class FakeBinaryTableHDU:
    def __init__(self, raw_table):
        self._raw_table = np.asarray(raw_table)
        self.columns = FakeBinaryColumns(self._raw_table.dtype.newbyteorder("<"))
        self._nrows = int(self._raw_table.shape[0])
        self._data_offset = 0

    @property
    def data(self):
        raise AssertionError("Astropy-style table .data should not be accessed")

    def _get_raw_data(self, nrows, dtype, data_offset):
        assert int(nrows) == self._nrows
        assert int(data_offset) == 0
        return self._raw_table.astype(dtype, copy=False)


def _header(freq_min, freq_max, *, step=10.0, focus=None):
    hdr = fits.Header()
    hdr["TIME-OBS"] = "01:02:03"
    hdr["FREQMIN"] = float(freq_min)
    hdr["FREQMAX"] = float(freq_max)
    hdr["CDELT2"] = float(step)
    if focus is not None:
        hdr["FOCUS"] = str(focus)
    return hdr


def _install_preview_and_load(monkeypatch, mapping):
    def fake_preview(path, memmap=False):
        payload = mapping[path]
        return fits_io.FitsPreviewResult(
            freqs=np.asarray(payload["freqs"], dtype=float),
            time=np.asarray(payload["time"], dtype=float),
            header0=payload["header0"],
            data_shape=np.asarray(payload["data"], dtype=float).shape,
            freq_source=payload.get("freq_source", "table"),
            time_source=payload.get("time_source", "table"),
        )

    def fake_load(path, memmap=False):
        payload = mapping[path]
        return fits_io.FitsLoadResult(
            data=np.asarray(payload["data"], dtype=float),
            freqs=np.asarray(payload["freqs"], dtype=float),
            time=np.asarray(payload["time"], dtype=float),
            header0=payload["header0"],
        )

    monkeypatch.setattr(burst_processor, "preview_callisto_fits", fake_preview)
    monkeypatch.setattr(burst_processor, "load_callisto_fits", fake_load)


def test_load_fits_reads_arrays(monkeypatch):
    data = np.array([[1.0, 2.0], [3.0, 4.0]])
    freqs = np.array([100.0, 200.0])
    times = np.array([0.0, 1.0])

    fake_hdul = FakeHDUList(
        [
            FakeHDU(data=data, header=fits.Header()),
            FakeHDU(data={"frequency": [freqs], "time": [times]}),
        ]
    )

    monkeypatch.setattr(fits_io.fits, "open", lambda *_args, **_kwargs: fake_hdul)

    loaded_data, loaded_freqs, loaded_time = burst_processor.load_fits("test.fit")

    assert np.array_equal(loaded_data, data)
    assert np.array_equal(loaded_freqs, freqs)
    assert np.array_equal(loaded_time, times)


def test_preview_and_load_use_header_frequency_range_when_axis_columns_missing(monkeypatch):
    data = np.arange(12, dtype=float).reshape(6, 2)
    hdr = fits.Header()
    hdr["NAXIS1"] = 2
    hdr["NAXIS2"] = 6
    hdr["FREQMIN"] = 30.0
    hdr["FREQMAX"] = 80.0

    fake_hdul = FakeHDUList([FakeHDU(data=data, header=hdr)])
    monkeypatch.setattr(fits_io.fits, "open", lambda *_args, **_kwargs: fake_hdul)

    preview = fits_io.preview_callisto_fits("test.fit")
    loaded = fits_io.load_callisto_fits("test.fit")

    assert preview.freq_source == "header-range"
    assert np.allclose(preview.freqs, np.array([80.0, 70.0, 60.0, 50.0, 40.0, 30.0]))
    assert np.allclose(loaded.freqs, np.array([80.0, 70.0, 60.0, 50.0, 40.0, 30.0]))
    assert np.array_equal(loaded.data, data)


def test_preview_and_load_read_binary_table_axes_without_touching_lazy_data(monkeypatch):
    data = np.arange(6, dtype=float).reshape(2, 3)
    hdr = fits.Header()
    hdr["NAXIS1"] = 3
    hdr["NAXIS2"] = 2

    raw_table = np.zeros(
        1,
        dtype=np.dtype(
            [
                ("TIME", ">f8", (3,)),
                ("FREQUENCY", ">f8", (2,)),
            ]
        ),
    )
    raw_table["TIME"][0] = np.array([0.0, 1.0, 2.0], dtype=float)
    raw_table["FREQUENCY"][0] = np.array([80.0, 70.0], dtype=float)

    fake_hdul = FakeHDUList([FakeHDU(data=data, header=hdr), FakeBinaryTableHDU(raw_table)])
    monkeypatch.setattr(fits_io.fits, "open", lambda *_args, **_kwargs: fake_hdul)

    preview = fits_io.preview_callisto_fits("test.fit")
    loaded = fits_io.load_callisto_fits("test.fit")

    assert np.array_equal(preview.time, np.array([0.0, 1.0, 2.0]))
    assert np.array_equal(preview.freqs, np.array([80.0, 70.0]))
    assert np.array_equal(loaded.time, np.array([0.0, 1.0, 2.0]))
    assert np.array_equal(loaded.freqs, np.array([80.0, 70.0]))
    assert np.array_equal(loaded.data, data)


def test_reduce_noise_applies_mean_clip_and_scale():
    data = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    low, high = -5.0, 20.0
    baseline = np.percentile(data, 25.0, axis=1, keepdims=True)
    expected = np.clip(data - baseline, low, high)
    expected = (expected - low) * 2500.0 / 256.0 / 25.4

    result = burst_processor.reduce_noise(data)

    assert np.allclose(result, expected)


def test_parse_filename_valid_and_invalid():
    station, obs_date, obs_time, focus = burst_processor.parse_filename("ABCD_20240101_120000_A.fit")
    assert (station, obs_date, obs_time, focus) == ("ABCD", "20240101", "120000", "A")

    with pytest.raises(ValueError):
        burst_processor.parse_filename("invalid.fit")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Malaysia_Banting_20240101_120000_59.fit.gz", ("Malaysia_Banting", "20240101", "120000", "59")),
        ("A_B_C_20240101_120000_121500_01.fit", ("A_B_C", "20240101", "120000", "01")),
        ("BIR_20240101_120000_121500_01.fit", ("BIR", "20240101", "120000", "01")),
    ],
)
def test_parse_filename_keeps_underscores_of_the_station(name, expected):
    assert burst_processor.parse_filename("C:/data/" + name) == expected


def test_files_of_a_station_with_an_underscore_can_be_joined(monkeypatch):
    paths = [f"Malaysia_Banting_20240101_{clock}_59.fit" for clock in ("120000", "121500")]
    monkeypatch.setattr(
        burst_processor,
        "load_callisto_fits",
        lambda path, memmap=False: SimpleNamespace(
            data=np.ones((2, 3)), freqs=np.array([80.0, 70.0]), time=np.array([0.0, 1.0, 2.0]), header0=fits.Header()
        ),
    )
    assert burst_processor.inspect_combination(paths)["valid"]
    combined = burst_processor.combine_time(paths)
    assert combined["filename"] == "Malaysia_Banting_20240101_combined_time"
    assert station_from_name(combined["filename"]) == "Malaysia_Banting"


def test_station_from_name_falls_back_to_the_first_part():
    assert [station_from_name(n) for n in ("BIR_20240101_120000_01.fit", "my_plot.fit", "", "20240101_x")] == ["BIR", "my", "", "20240101"]


def test_are_frequency_combinable_true(monkeypatch):
    time = np.array([0.0, 1.0, 2.0])
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.array([[11.0, 12.0, 13.0], [21.0, 22.0, 23.0]]),
            "freqs": np.array([10.0, 20.0]),
            "time": time,
            "header0": _header(10.0, 20.0, step=10.0, focus="A"),
        },
        "STAT_20240101_120000_B.fit": {
            "data": np.array([[31.0, 32.0, 33.0], [41.0, 42.0, 43.0]]),
            "freqs": np.array([40.0, 35.0]),
            "time": time,
            "header0": _header(35.0, 40.0, step=5.0, focus="B"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    assert burst_processor.are_frequency_combinable(list(mapping)) is True


def test_are_frequency_combinable_accepts_labeled_header_focus_code(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_56.fit": {
            "data": np.array([[1.0, 2.0], [3.0, 4.0]]),
            "freqs": np.array([80.0, 70.0]),
            "time": time,
            "header0": _header(70.0, 80.0, step=10.0, focus="Focuscode: 56"),
        },
        "STAT_20240101_120000_62.fit": {
            "data": np.array([[5.0, 6.0], [7.0, 8.0]]),
            "freqs": np.array([110.0, 100.0]),
            "time": time,
            "header0": _header(100.0, 110.0, step=10.0, focus="Focuscode: 62"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    assert burst_processor.are_frequency_combinable(list(mapping)) is True


def test_are_time_combinable_true(monkeypatch):
    freqs = np.array([100.0, 200.0])
    data = np.zeros((2, 2))
    times = np.array([0.0, 1.0])

    def fake_load(_path, **_options):
        return fits_io.FitsLoadResult(data, freqs, times, fits.Header())

    monkeypatch.setattr(burst_processor, "load_callisto_fits", fake_load)

    f1 = "STAT_20240101_120000_A.fit"
    f2 = "STAT_20240101_121500_A.fit"

    assert burst_processor.are_time_combinable([f1, f2]) is True


def test_are_time_combinable_true_across_midnight(monkeypatch):
    freqs = np.array([100.0, 200.0])
    data = np.zeros((2, 2))
    times = np.array([0.0, 1.0])

    def fake_load(_path, **_options):
        return fits_io.FitsLoadResult(data, freqs, times, fits.Header())

    monkeypatch.setattr(burst_processor, "load_callisto_fits", fake_load)

    f1 = "STAT_20240331_235500_A.fit"
    f2 = "STAT_20240401_001100_A.fit"

    assert burst_processor.are_time_combinable([f1, f2]) is True


def test_combine_frequency_regularizes_order_and_inserts_gap_rows(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_B.fit": {
            "data": np.array([[30.0, 31.0], [40.0, 41.0]]),
            "freqs": np.array([130.0, 120.0]),
            "time": time,
            "header0": _header(120.0, 130.0, step=10.0, focus="B"),
        },
        "STAT_20240101_120000_A.fit": {
            "data": np.array([[10.0, 11.0], [20.0, 21.0]]),
            "freqs": np.array([20.0, 10.0]),
            "time": time,
            "header0": _header(10.0, 20.0, step=10.0, focus="A"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_frequency(list(mapping))

    assert result["filename"] == "STAT_20240101_120000_freq_combined"
    assert result["ut_start_sec"] == 3723
    assert np.array_equal(result["freqs"], np.array([130.0, 120.0, 110.0, 100.0, 90.0, 80.0, 70.0, 60.0, 50.0, 40.0, 30.0, 20.0, 10.0]))
    assert result["data"].shape == (13, 2)
    assert result["gap_row_mask"] is None
    assert np.allclose(
        result["data"][2:11],
        np.array(
            [
                [30.5, 31.5],
                [28.5, 29.5],
                [26.5, 27.5],
                [24.5, 25.5],
                [22.5, 23.5],
                [20.5, 21.5],
                [18.5, 19.5],
                [16.5, 17.5],
                [14.5, 15.5],
            ]
        ),
    )
    assert np.array_equal(result["data"][:2], np.array([[30.0, 31.0], [40.0, 41.0]]))
    assert np.array_equal(result["data"][-2:], np.array([[10.0, 11.0], [20.0, 21.0]]))
    assert float(result["frequency_step_mhz"]) == pytest.approx(10.0)


def test_combine_frequency_hatched_gap_keeps_explicit_invalid_rows(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_B.fit": {
            "data": np.array([[30.0, 31.0], [40.0, 41.0]]),
            "freqs": np.array([130.0, 120.0]),
            "time": time,
            "header0": _header(120.0, 130.0, step=10.0, focus="B"),
        },
        "STAT_20240101_120000_A.fit": {
            "data": np.array([[10.0, 11.0], [20.0, 21.0]]),
            "freqs": np.array([20.0, 10.0]),
            "time": time,
            "header0": _header(10.0, 20.0, step=10.0, focus="A"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_frequency(list(mapping), gap_fill="hatched")

    assert result["gap_fill"] == "hatched"
    assert result["gap_row_mask"] is not None
    assert np.array_equal(
        result["gap_row_mask"],
        np.array([False, False, True, True, True, True, True, True, True, True, True, False, False]),
    )
    assert np.all(np.isnan(result["data"][2:11]))


def test_combine_frequency_rejects_overlapping_bands_when_requested(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.ones((2, 2)),
            "freqs": np.array([200.0, 100.0]),
            "time": time,
            "header0": _header(100.0, 200.0, step=100.0, focus="A"),
        },
        "STAT_20240101_120000_B.fit": {
            "data": np.ones((2, 2)),
            "freqs": np.array([150.0, 50.0]),
            "time": time,
            "header0": _header(50.0, 150.0, step=100.0, focus="B"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    with pytest.raises(ValueError, match="overlap|interleave"):
        burst_processor.combine_frequency(list(mapping), overlap_policy="reject")


def test_combine_frequency_splits_overlapping_bands_at_connection(monkeypatch):
    time = np.array([0.0])
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.array([[10.0], [20.0], [30.0], [40.0]]),
            "freqs": np.array([10.0, 20.0, 30.0, 40.0]),
            "time": time,
            "header0": _header(10.0, 40.0, step=10.0, focus="A"),
        },
        "STAT_20240101_120000_B.fit": {
            "data": np.array([[300.0], [400.0], [500.0], [600.0]]),
            "freqs": np.array([30.0, 40.0, 50.0, 60.0]),
            "time": time,
            "header0": _header(30.0, 60.0, step=10.0, focus="B"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_frequency(
        list(mapping),
        overlap_policy="split",
        overlap_connection_mhz=35.0,
    )

    assert np.array_equal(result["freqs"], np.array([60.0, 50.0, 40.0, 30.0, 20.0, 10.0]))
    assert np.array_equal(result["data"].ravel(), np.array([600.0, 500.0, 400.0, 30.0, 20.0, 10.0]))
    assert result["overlap_policy"] == "split"
    assert result["overlap_connection_mhz"] == pytest.approx(35.0)


def test_combine_frequency_overlap_policy_keeps_low_or_high_band(monkeypatch):
    time = np.array([0.0])
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.array([[10.0], [20.0], [30.0], [40.0]]),
            "freqs": np.array([10.0, 20.0, 30.0, 40.0]),
            "time": time,
            "header0": _header(10.0, 40.0, step=10.0, focus="A"),
        },
        "STAT_20240101_120000_B.fit": {
            "data": np.array([[300.0], [400.0], [500.0], [600.0]]),
            "freqs": np.array([30.0, 40.0, 50.0, 60.0]),
            "time": time,
            "header0": _header(30.0, 60.0, step=10.0, focus="B"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    low = burst_processor.combine_frequency(list(mapping), overlap_policy="low")
    high = burst_processor.combine_frequency(list(mapping), overlap_policy="high")

    assert np.array_equal(low["data"].ravel(), np.array([600.0, 500.0, 40.0, 30.0, 20.0, 10.0]))
    assert np.array_equal(high["data"].ravel(), np.array([600.0, 500.0, 400.0, 300.0, 20.0, 10.0]))


def test_combine_frequency_rejects_duplicate_focus_codes(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.ones((2, 2)),
            "freqs": np.array([20.0, 10.0]),
            "time": time,
            "header0": _header(10.0, 20.0, step=10.0, focus="A"),
        },
        "STAT_20240101_120000_A.fits": {
            "data": np.ones((2, 2)),
            "freqs": np.array([40.0, 30.0]),
            "time": time,
            "header0": _header(30.0, 40.0, step=10.0, focus="A"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    with pytest.raises(ValueError, match="distinct focus codes"):
        burst_processor.combine_frequency(list(mapping))


def test_combine_frequency_regularizes_different_channel_spacings(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.array(
                [
                    [1.0, 2.0],
                    [3.0, 4.0],
                    [5.0, 6.0],
                    [7.0, 8.0],
                    [9.0, 10.0],
                    [11.0, 12.0],
                ],
                dtype=float,
            ),
            "freqs": np.array([80.0, 70.0, 60.0, 50.0, 40.0, 30.0]),
            "time": time,
            "header0": _header(30.0, 80.0, step=10.0, focus="A"),
        },
        "STAT_20240101_120000_B.fit": {
            "data": np.array(
                [
                    [10.0, 20.0],
                    [30.0, 40.0],
                    [50.0, 60.0],
                    [70.0, 80.0],
                    [90.0, 100.0],
                    [110.0, 120.0],
                ],
                dtype=float,
            ),
            "freqs": np.array([350.0, 300.0, 250.0, 200.0, 150.0, 100.0]),
            "time": time,
            "header0": _header(100.0, 350.0, step=50.0, focus="B"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_frequency(list(mapping))

    assert result["freqs"][0] == pytest.approx(350.0)
    assert result["freqs"][-1] == pytest.approx(30.0)
    assert result["frequency_step_mhz"] == pytest.approx(10.0)
    assert result["data"].shape == (33, 2)
    assert result["gap_row_mask"] is None
    assert np.allclose(result["data"][26], np.array([53.75, 59.25]))
    assert np.array_equal(result["data"][0], np.array([10.0, 20.0]))
    assert np.array_equal(result["data"][5], np.array([30.0, 40.0]))
    assert np.array_equal(result["data"][-1], np.array([11.0, 12.0]))


def test_combine_frequency_accepts_irregular_axes_with_non_integer_grid_span(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {
        "STAT_20240101_120000_56.fit": {
            "data": np.array(
                [
                    [10.0, 11.0],
                    [12.0, 13.0],
                    [14.0, 15.0],
                    [16.0, 17.0],
                ],
                dtype=float,
            ),
            "freqs": np.array([88.370, 88.120, 87.810, 87.495]),
            "time": time,
            "header0": _header(87.495, 88.370, step=0.31, focus="Focuscode: 56"),
        },
        "STAT_20240101_120000_62.fit": {
            "data": np.array(
                [
                    [30.0, 31.0],
                    [32.0, 33.0],
                    [34.0, 35.0],
                    [36.0, 37.0],
                ],
                dtype=float,
            ),
            "freqs": np.array([107.995, 107.308, 106.621, 105.934]),
            "time": time,
            "header0": _header(105.934, 107.995, step=0.687, focus="Focuscode: 62"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    assert burst_processor.are_frequency_combinable(list(mapping)) is True

    result = burst_processor.combine_frequency(list(mapping))

    assert result["freqs"][0] == pytest.approx(107.995)
    assert result["freqs"][-1] == pytest.approx(87.495)
    assert result["data"].shape[0] == 67
    assert result["gap_row_mask"] is None
    assert not np.any(np.all(result["data"] == 0.0, axis=1))
    assert np.all(np.isfinite(result["data"]))
    assert np.array_equal(result["data"][0], np.array([30.0, 31.0]))
    assert np.array_equal(result["data"][-1], np.array([16.0, 17.0]))


def test_combine_frequency_allows_axis_range_without_freqminmax(monkeypatch):
    time = np.array([0.0, 1.0])
    hdr_a = fits.Header()
    hdr_a["TIME-OBS"] = "01:02:03"
    hdr_a["CDELT2"] = 10.0
    hdr_a["FOCUS"] = "A"
    hdr_b = fits.Header()
    hdr_b["TIME-OBS"] = "01:02:03"
    hdr_b["CDELT2"] = 10.0
    hdr_b["FOCUS"] = "B"
    mapping = {
        "STAT_20240101_120000_A.fit": {
            "data": np.array([[10.0, 11.0], [20.0, 21.0]]),
            "freqs": np.array([20.0, 10.0]),
            "time": time,
            "header0": hdr_a,
        },
        "STAT_20240101_120000_B.fit": {
            "data": np.array([[30.0, 31.0], [40.0, 41.0]]),
            "freqs": np.array([40.0, 30.0]),
            "time": time,
            "header0": hdr_b,
        },
    }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_frequency(list(mapping))

    assert np.array_equal(result["freqs"], np.array([40.0, 30.0, 20.0, 10.0]))
    assert result["gap_row_mask"] is None


def test_combine_time_stitches_time_axis(monkeypatch):
    freqs = np.array([100.0, 200.0])
    time = np.array([0.0, 1.0, 2.0])
    data1 = np.ones((2, 3))
    data2 = np.zeros((2, 3))

    hdr = fits.Header()
    hdr["TIME-OBS"] = "00:00:10"

    def fake_load(path, memmap=False):
        if path.endswith("120000_A.fit"):
            return fits_io.FitsLoadResult(data=data1, freqs=freqs, time=time, header0=hdr)
        return fits_io.FitsLoadResult(data=data2, freqs=freqs, time=time, header0=hdr)

    monkeypatch.setattr(burst_processor, "load_callisto_fits", fake_load)

    result = burst_processor.combine_time([
        "STAT_20240101_120000_A.fit",
        "STAT_20240101_121500_A.fit",
    ])

    assert result["data"].shape == (2, 6)
    assert np.array_equal(result["time"], np.array([0, 1, 2, 3, 4, 5], dtype=float))
    assert result["filename"] == "STAT_20240101_combined_time"
    assert result["ut_start_sec"] == 10


def _recordings(monkeypatch, *files):
    """Files given as (file-name time, TIME-OBS, seconds recorded), one sample per second."""
    loaded = {}
    for index, (clock, start, seconds) in enumerate(files):
        header = fits.Header()
        if start:
            header["TIME-OBS"] = start
        loaded[f"STAT_20240101_{clock}_A.fit"] = SimpleNamespace(
            data=np.full((2, seconds), index + 1, np.uint8),
            freqs=np.array([200.0, 100.0]),
            time=np.arange(seconds, dtype=float),
            header0=header,
        )
    monkeypatch.setattr(burst_processor, "load_callisto_fits", lambda path, memmap=False: loaded[path])
    return list(loaded)


def test_missing_time_between_files_stays_empty(monkeypatch):
    paths = _recordings(
        monkeypatch, ("061500", "06:15:00.4", 500), ("063000", "06:30:00.3", 900), ("064500", "06:45:00.3", 900)
    )
    result = burst_processor.combine_time(paths)

    data, time = result["data"], result["time"]
    np.testing.assert_array_equal(time, np.arange(2700.0))
    assert np.all(data[:, :500] == 1) and np.all(np.isnan(data[:, 500:900]))
    assert np.all(data[:, 900:1800] == 2) and np.all(data[:, 1800:] == 3)
    assert result["header0"]["NAXIS1"] == 2700


@pytest.mark.parametrize(
    "second_start, seconds",
    [
        ("06:30:00.7", 900),  # complete
        ("06:30:01.9", 900),  # a slow clock, or a header without fractions
        ("06:30:00", 905),  # longer than its slot
        ("06:15:00", 500),  # a header that contradicts the file name
        (None, 500),  # no start time at all
    ],
)
def test_files_without_missing_time_are_joined_as_before(monkeypatch, second_start, seconds):
    paths = _recordings(monkeypatch, ("061500", "06:15:00", seconds), ("063000", second_start, 900))
    result = burst_processor.combine_time(paths)
    np.testing.assert_array_equal(result["time"], np.arange(seconds + 900.0))
    assert result["data"].dtype == np.uint8


def test_missing_time_is_found_across_midnight(monkeypatch):
    paths = _recordings(monkeypatch, ("234500", "23:45:00", 600), ("235959", "23:59:59", 900))
    assert burst_processor.combine_time(paths)["data"].shape == (2, 899 + 900)


def test_combine_time_sorts_across_midnight(monkeypatch):
    freqs = np.array([100.0, 200.0])
    time = np.array([0.0, 1.0, 2.0])
    data1 = np.ones((2, 3))
    data2 = np.zeros((2, 3))

    hdr = fits.Header()
    hdr["TIME-OBS"] = "23:55:00"

    def fake_load(path, memmap=False):
        if path.endswith("20240331_235500_A.fit"):
            return fits_io.FitsLoadResult(data=data1, freqs=freqs, time=time, header0=hdr)
        return fits_io.FitsLoadResult(data=data2, freqs=freqs, time=time, header0=hdr)

    monkeypatch.setattr(burst_processor, "load_callisto_fits", fake_load)

    result = burst_processor.combine_time([
        "STAT_20240401_001100_A.fit",
        "STAT_20240331_235500_A.fit",
    ])

    assert result["data"].shape == (2, 6)
    assert np.array_equal(result["data"][:, :3], data1)
    assert np.array_equal(result["data"][:, 3:], data2)
    assert result["filename"] == "STAT_20240331_combined_time"


def test_combine_time_frequency_builds_complete_grid_independent_of_input_order(monkeypatch):
    first_time = np.array([0.0, 1.0])
    second_time = np.array([0.0, 1.0, 2.0])
    mapping = {
        "Australia-ASSA_20260201_233000_57.fit.gz": {
            "data": np.array([[10.0, 11.0], [20.0, 21.0]]),
            "freqs": np.array([20.0, 10.0]),
            "time": first_time,
            "header0": _header(10.0, 20.0, step=10.0, focus="57"),
        },
        "Australia-ASSA_20260201_233000_62.fit.gz": {
            "data": np.array([[30.0, 31.0], [40.0, 41.0]]),
            "freqs": np.array([40.0, 30.0]),
            "time": first_time,
            "header0": _header(30.0, 40.0, step=10.0, focus="62"),
        },
        "Australia-ASSA_20260201_234500_57.fit.gz": {
            "data": np.array([[110.0, 111.0, 112.0], [120.0, 121.0, 122.0]]),
            "freqs": np.array([20.0, 10.0]),
            "time": second_time,
            "header0": _header(10.0, 20.0, step=10.0, focus="57"),
        },
        "Australia-ASSA_20260201_234500_62.fit.gz": {
            "data": np.array([[130.0, 131.0, 132.0], [140.0, 141.0, 142.0]]),
            "freqs": np.array([40.0, 30.0]),
            "time": second_time,
            "header0": _header(30.0, 40.0, step=10.0, focus="62"),
        },
    }
    _install_preview_and_load(monkeypatch, mapping)
    unordered = [
        "Australia-ASSA_20260201_234500_62.fit.gz",
        "Australia-ASSA_20260201_233000_57.fit.gz",
        "Australia-ASSA_20260201_234500_57.fit.gz",
        "Australia-ASSA_20260201_233000_62.fit.gz",
    ]

    inspection = burst_processor.inspect_combination(unordered)
    result = burst_processor.combine_compatible(unordered)

    assert inspection["valid"] is True
    assert inspection["combine_type"] == "time_frequency"
    assert inspection["focus_codes"] == ["57", "62"]
    assert result["combine_type"] == "time_frequency"
    assert result["filename"] == "Australia-ASSA_20260201_time_frequency_combined"
    assert result["data"].shape == (4, 5)
    assert np.array_equal(result["freqs"], np.array([40.0, 30.0, 20.0, 10.0]))
    assert np.array_equal(result["time"], np.array([0.0, 1.0, 2.0, 3.0, 4.0]))
    assert np.array_equal(
        result["data"][:, :2],
        np.array([[30.0, 31.0], [40.0, 41.0], [10.0, 11.0], [20.0, 21.0]]),
    )
    assert np.array_equal(
        result["data"][:, 2:],
        np.array(
            [
                [130.0, 131.0, 132.0],
                [140.0, 141.0, 142.0],
                [110.0, 111.0, 112.0],
                [120.0, 121.0, 122.0],
            ]
        ),
    )
    assert result["header0"]["COMBMETH"] == "time_frequency"
    assert result["header0"]["NFILES"] == 4


def test_inspect_time_frequency_rejects_incomplete_or_duplicate_grid():
    incomplete = burst_processor.inspect_combination(
        [
            "STAT_20260201_233000_57.fit",
            "STAT_20260201_233000_62.fit",
            "STAT_20260201_234500_57.fit",
        ]
    )
    duplicate = burst_processor.inspect_combination(
        [
            "STAT_20260201_233000_57.fit",
            "STAT_20260201_233000_57.fits",
        ]
    )

    assert incomplete["valid"] is False
    assert incomplete["combine_type"] == "time_frequency"
    assert "missing focus code(s): 62" in incomplete["error"]
    assert duplicate["valid"] is False
    assert "Duplicate focus code '57'" in duplicate["error"]


def test_inspect_time_frequency_allows_consecutive_sequence_across_midnight(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {}
    for stamp in ("20260331_235500", "20260401_001100"):
        mapping[f"STAT_{stamp}_57.fit"] = {
            "data": np.ones((2, 2)),
            "freqs": np.array([20.0, 10.0]),
            "time": time,
            "header0": _header(10.0, 20.0, step=10.0, focus="57"),
        }
        mapping[f"STAT_{stamp}_62.fit"] = {
            "data": np.ones((2, 2)),
            "freqs": np.array([40.0, 30.0]),
            "time": time,
            "header0": _header(30.0, 40.0, step=10.0, focus="62"),
        }
    _install_preview_and_load(monkeypatch, mapping)

    inspection = burst_processor.inspect_combination(list(mapping))

    assert inspection["valid"] is True
    assert inspection["combine_type"] == "time_frequency"


@pytest.mark.parametrize(
    ("timestamps", "focus_codes"),
    [
        (["120000", "121500"], ["A", "B", "C"]),
        (["120000", "121500", "123000"], ["A", "B"]),
    ],
)
def test_combine_time_frequency_supports_arbitrary_complete_rectangles(
    monkeypatch,
    timestamps,
    focus_codes,
):
    time = np.array([0.0, 1.0])
    mapping = {}
    for timestamp_index, timestamp in enumerate(timestamps):
        for focus_index, focus in enumerate(focus_codes):
            low = 10.0 + 20.0 * focus_index
            high = low + 10.0
            value = 100.0 * timestamp_index + 10.0 * focus_index
            path = f"STAT_20260101_{timestamp}_{focus}.fit"
            mapping[path] = {
                "data": np.array([[value + 1.0, value + 2.0], [value + 3.0, value + 4.0]]),
                "freqs": np.array([high, low]),
                "time": time,
                "header0": _header(low, high, step=10.0, focus=focus),
            }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_time_frequency(list(reversed(mapping)))

    assert result["data"].shape == (2 * len(focus_codes), 2 * len(timestamps))
    assert result["timestamp_count"] == len(timestamps)
    assert result["focus_codes"] == focus_codes
    assert result["header0"]["NFILES"] == len(timestamps) * len(focus_codes)


def test_combine_time_frequency_propagates_shared_hatched_gap(monkeypatch):
    time = np.array([0.0, 1.0])
    mapping = {}
    for timestamp in ("120000", "121500"):
        mapping[f"STAT_20260101_{timestamp}_A.fit"] = {
            "data": np.ones((2, 2)),
            "freqs": np.array([20.0, 10.0]),
            "time": time,
            "header0": _header(10.0, 20.0, step=10.0, focus="A"),
        }
        mapping[f"STAT_20260101_{timestamp}_B.fit"] = {
            "data": np.full((2, 2), 2.0),
            "freqs": np.array([60.0, 50.0]),
            "time": time,
            "header0": _header(50.0, 60.0, step=10.0, focus="B"),
        }
    _install_preview_and_load(monkeypatch, mapping)

    result = burst_processor.combine_time_frequency(list(mapping), gap_fill="hatched")

    assert np.array_equal(
        result["gap_row_mask"],
        np.array([False, False, True, True, False, False]),
    )
    assert np.all(np.isnan(result["data"][2:4]))


def test_inspect_time_frequency_rejects_non_consecutive_or_mixed_station_grid():
    non_consecutive = burst_processor.inspect_combination(
        [
            "STAT_20260101_120000_A.fit",
            "STAT_20260101_120000_B.fit",
            "STAT_20260101_150000_A.fit",
            "STAT_20260101_150000_B.fit",
        ]
    )
    mixed_station = burst_processor.inspect_combination(
        [
            "STA_20260101_120000_A.fit",
            "STA_20260101_120000_B.fit",
            "STB_20260101_121500_A.fit",
            "STB_20260101_121500_B.fit",
        ]
    )

    assert non_consecutive["valid"] is False
    assert "Non-consecutive observation timestamps" in non_consecutive["error"]
    assert mixed_station["valid"] is False
    assert "same station" in mixed_station["error"]


def _grid_payload(data_value, freqs, header):
    return {
        "data": np.full((len(freqs), 3), float(data_value)),
        "freqs": np.asarray(freqs, dtype=float),
        "time": np.array([0.0, 1.0, 2.0]),
        "header0": header,
    }


def test_group_combinable_paths_splits_grid_from_orphans(monkeypatch):
    low = [100.0, 110.0]
    high = [120.0, 130.0]
    grid = {
        "STAT_20240101_120000_01.fit": _grid_payload(1, high, _header(120.0, 130.0, focus="01")),
        "STAT_20240101_121500_01.fit": _grid_payload(2, high, _header(120.0, 130.0, focus="01")),
        "STAT_20240101_120000_02.fit": _grid_payload(3, low, _header(100.0, 110.0, focus="02")),
        "STAT_20240101_121500_02.fit": _grid_payload(4, low, _header(100.0, 110.0, focus="02")),
    }
    orphans = {
        "STAT_20240101_030000_59.fit": _grid_payload(5, low, _header(100.0, 110.0, focus="59")),
        "OTHER_20240101_210000_62.fit": _grid_payload(6, low, _header(100.0, 110.0, focus="62")),
    }
    _install_preview_and_load(monkeypatch, {**grid, **orphans})

    groups = burst_processor.group_combinable_paths(list(grid) + list(orphans))

    assert len(groups) == 3
    assert groups[0]["combine_type"] == burst_processor.COMBINE_TIME_FREQUENCY
    assert sorted(groups[0]["paths"]) == sorted(grid)
    assert groups[0]["combined"] is not None
    assert [group["paths"] for group in groups[1:]] == [
        ["STAT_20240101_030000_59.fit"],
        ["OTHER_20240101_210000_62.fit"],
    ]
    assert all(group["combine_type"] is None for group in groups[1:])
    assert all(group["combined"] is None for group in groups[1:])


def test_group_combinable_paths_returns_singles_when_nothing_combines(monkeypatch):
    payloads = {
        "STAT_20240101_030000_01.fit": _grid_payload(1, [100.0, 110.0], _header(100.0, 110.0, focus="01")),
        "OTHER_20240102_210000_02.fit": _grid_payload(2, [100.0, 110.0], _header(100.0, 110.0, focus="02")),
    }
    _install_preview_and_load(monkeypatch, payloads)

    groups = burst_processor.group_combinable_paths(list(payloads))

    assert [group["paths"] for group in groups] == [[path] for path in payloads]
    assert all(group["combine_type"] is None for group in groups)


def test_group_combinable_paths_combines_a_whole_valid_selection(monkeypatch):
    freqs = np.array([100.0, 110.0])
    hdr = fits.Header()
    hdr["TIME-OBS"] = "00:00:10"
    payloads = {
        "STAT_20240101_120000_A.fit": {
            "data": np.ones((2, 3)), "freqs": freqs, "time": np.array([0.0, 1.0, 2.0]), "header0": hdr,
        },
        "STAT_20240101_121500_A.fit": {
            "data": np.zeros((2, 3)), "freqs": freqs, "time": np.array([0.0, 1.0, 2.0]), "header0": hdr,
        },
    }
    _install_preview_and_load(monkeypatch, payloads)

    groups = burst_processor.group_combinable_paths(list(payloads))

    assert len(groups) == 1
    assert groups[0]["combine_type"] == burst_processor.COMBINE_TIME
    assert groups[0]["combined"]["data"].shape == (2, 6)


def test_group_combinable_paths_skips_the_merge_when_combine_is_false(monkeypatch):
    freqs = np.array([100.0, 110.0])
    hdr = fits.Header()
    hdr["TIME-OBS"] = "00:00:10"
    payloads = {
        "STAT_20240101_120000_A.fit": {
            "data": np.ones((2, 3)), "freqs": freqs, "time": np.array([0.0, 1.0, 2.0]), "header0": hdr,
        },
        "STAT_20240101_121500_A.fit": {
            "data": np.zeros((2, 3)), "freqs": freqs, "time": np.array([0.0, 1.0, 2.0]), "header0": hdr,
        },
    }
    _install_preview_and_load(monkeypatch, payloads)

    groups = burst_processor.group_combinable_paths(list(payloads), combine=False)

    assert len(groups) == 1
    assert groups[0]["combine_type"] == burst_processor.COMBINE_TIME
    assert groups[0]["combined"] is None
