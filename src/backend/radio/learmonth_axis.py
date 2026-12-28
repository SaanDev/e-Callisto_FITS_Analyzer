"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

The frequencies of the Learmonth spectrograph, for the converter and the loader.

A scan holds two bands of 401 samples, 25-75 MHz and 75-180 MHz. The archive
says that the samples of a band run upwards in even steps of its width divided
by their number (sws.bom.gov.au/World_Data_Centre/2/8/8), so the steps of the
two bands differ. Up to version 3.4.0-beta the app spread one even scale over
all 802 samples, which put the middle of the spectrum up to 27.5 MHz too high.
"""

from __future__ import annotations

import numpy as np
from astropy.io import fits

BAND_SAMPLES = 401
LEARMONTH_BANDS = ((25.0, 75.0), (75.0, 180.0))
#: Header key of a file whose frequencies were put right when it was opened.
CORRECTED_KEY = "FREQCORR"


def learmonth_frequencies(bands=LEARMONTH_BANDS) -> np.ndarray:
    """MHz of every sample of a scan, in the order of the archive file."""
    steps = np.arange(BAND_SAMPLES, dtype=float) / BAND_SAMPLES
    return np.concatenate([low + steps * (high - low) for low, high in bands])


def correct_learmonth_frequencies(header: fits.Header, freqs: np.ndarray) -> np.ndarray:
    """The right frequencies for a file converted with one even scale, and its header to match.

    Any other file, and a Learmonth file that is right already, comes back as it is.
    """
    axis = np.asarray(freqs, dtype=float).ravel()
    if str(header.get("INSTRUME", "")).strip().upper() != "LEARMONTH" or axis.size != 2 * BAND_SAMPLES:
        return freqs
    low, high = LEARMONTH_BANDS[0][0], LEARMONTH_BANDS[-1][1]
    even = low + np.arange(axis.size) * (high - low) / axis.size
    down = axis[0] > axis[-1]
    # An exported copy holds the scale in single precision.
    if not np.allclose(axis[::-1] if down else axis, even, rtol=0.0, atol=1e-3):
        return freqs

    right = learmonth_frequencies()
    right = right[::-1].copy() if down else right
    for key, value in (
        ("CRVAL2", right[0]),
        ("CDELT2", np.median(np.diff(right))),
        ("FREQMIN", right.min()),
        ("FREQMAX", right.max()),
    ):
        if key in header:
            header[key] = float(value)
    header[CORRECTED_KEY] = (True, "Learmonth frequencies corrected on opening")
    return right
