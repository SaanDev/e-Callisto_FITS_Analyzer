"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Points picked on a spectrum that was read from an image.

Such a spectrum needs three precautions that receiver data do not:

* where the picture is at the end of its colours the true peak is unknown, so a
  point there is not moved to a peak;
* the rows are pixels, several to a channel, so a search window given in
  channels covers more rows;
* a burst that crosses only a few columns has no accurate drift rate.

The numbers behind them come from comparing pictures of the e-CALLISTO archive
with their own FITS files.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from src.backend.radio.image_spectrum import ImageSource
from src.backend.radio.ridge_tracking import nearest_peak

#: Below this many columns the drift rate depends on single pixels, as for Type III bursts.
FAST_BURST_COLUMNS = 60
SNAP_CHANNELS = 4


class ImagePicks:
    """What a point on this spectrum is worth. ``raw_data`` are the values of the file."""

    def __init__(self, source: ImageSource, raw_data: Any, freqs: Any, time_seconds: Any):
        self.source = source
        self.freqs = np.asarray(freqs, dtype=float).reshape(-1)
        self.times = np.asarray(time_seconds, dtype=float).reshape(-1)
        self.clipped = source.clipped(raw_data)
        if self.clipped.shape != (self.freqs.size, self.times.size):
            self.clipped = np.zeros((self.freqs.size, self.times.size), dtype=bool)

    def rows(self, channels: int = SNAP_CHANNELS) -> int:
        """The rows of the picture that this many channels cover."""
        return max(int(channels), int(round(channels * self.source.rows_per_channel)))

    def near_clipped(self, times: Any, freqs: Any, channels: int = SNAP_CHANNELS) -> np.ndarray:
        """For every point, whether the picture is clipped within ``channels`` of it."""
        t = np.asarray(times, dtype=float).reshape(-1)
        f = np.asarray(freqs, dtype=float).reshape(-1)
        out = np.zeros(t.size, dtype=bool)
        if not self.clipped.any() or t.size != f.size:
            return out
        reach = self.rows(channels)
        for index, (time_s, freq) in enumerate(zip(t, f)):
            if np.isfinite(time_s) and np.isfinite(freq):
                column = int(np.argmin(np.abs(self.times - time_s)))
                row = int(np.argmin(np.abs(self.freqs - freq)))
                out[index] = bool(self.clipped[max(0, row - reach) : row + reach + 1, column].any())
        return out

    def snap(self, data: Any, time_s: float, freq_mhz: float) -> tuple[float, float, bool]:
        """The peak near a click, or the click itself where the picture is clipped."""
        if bool(self.near_clipped([time_s], [freq_mhz])[0]):
            return float(time_s), float(freq_mhz), True
        x, y = nearest_peak(data, self.freqs, self.times, time_s, freq_mhz, search_channels=self.rows())
        return x, y, False

    def columns(self, times: Any) -> int:
        """How many columns of the picture the points span."""
        t = np.asarray(times, dtype=float).reshape(-1)
        t = t[np.isfinite(t)]
        if t.size < 2 or self.source.seconds_per_column <= 0.0:
            return 0
        return int(round((float(t.max()) - float(t.min())) / self.source.seconds_per_column)) + 1

    def is_fast(self, times: Any) -> bool:
        return 0 < self.columns(times) < FAST_BURST_COLUMNS
