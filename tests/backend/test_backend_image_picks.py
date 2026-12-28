"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Points picked on a spectrum read from an image, and files that may be combined.
"""

from __future__ import annotations

import numpy as np
import pytest
from astropy.io import fits

from src.backend.radio import burst_processor
from src.backend.radio import image_spectrum as im
from src.backend.radio.artemis import linear_unit_for_header
from src.backend.radio.image_picks import ImagePicks
from src.backend.radio.multi_station_comparison import (
    comparison_intensity_label,
    load_comparison_dataset,
    visual_for_datasets,
)
from tests.helpers.learmonth import write_test_callisto_fit

FREQS = np.linspace(80.0, 20.0, 241)
TIMES = np.arange(300) * 0.5


def source(**changes):
    header = fits.Header()
    header["IMGDATA"] = True
    header["IMGFILE"] = "plot.png"
    header["IMGCAL"] = False
    header["CDELT1"] = 0.5
    header["IMGMAX"] = 255.0
    header["IMGSPAN"] = 255.0
    header["IMGROWS"] = 4.8
    for key, value in changes.items():
        header[key] = value
    return im.describe_image_source(header)


def lane(peak):
    """A lane of 3 MHz width at 50 MHz, cut off at 255 like a picture."""
    return np.minimum(255.0, np.repeat(peak * np.exp(-0.5 * ((FREQS - 50.0) / 1.5) ** 2)[:, None], TIMES.size, axis=1))


def test_a_click_beside_an_unclipped_lane_moves_to_its_peak():
    data = lane(200.0)
    picks = ImagePicks(source(), data, FREQS, TIMES)

    x, y, clipped = picks.snap(data, 40.1, 51.5)

    assert not clipped
    assert (x, y) == (40.0, pytest.approx(50.0, abs=0.05))


def test_the_window_counts_channels_and_not_rows_of_pixels():
    data = lane(200.0)
    assert ImagePicks(source(), data, FREQS, TIMES).rows() == 19
    assert ImagePicks(source(IMGROWS=0.5), data, FREQS, TIMES).rows() == 4


def test_a_click_on_a_clipped_lane_stays_where_it_is():
    data = lane(900.0)
    picks = ImagePicks(source(), data, FREQS, TIMES)

    assert picks.snap(data, 40.1, 51.5) == (40.1, 51.5, True)
    assert picks.near_clipped([40.0, 41.0, np.nan], [50.0, 25.0, 50.0]).tolist() == [True, False, False]


def test_processed_values_have_no_clipped_part():
    header = fits.Header([("IMGDATA", True), ("IMGMAX", 255.0), ("IMGSPAN", 255.0), ("CDELT1", 0.5)])
    im.forget_clipping(header)
    picks = ImagePicks(im.describe_image_source(header), lane(900.0), FREQS, TIMES)

    assert not picks.clipped.any()


def test_a_burst_of_a_few_columns_is_fast():
    picks = ImagePicks(source(), lane(200.0), FREQS, TIMES)

    assert picks.columns([10.0, 20.0]) == 21
    assert picks.is_fast([10.0, 20.0])
    assert not picks.is_fast([10.0, 140.0])
    assert not picks.is_fast([10.0])


# --- combining and comparing --------------------------------------------------


def image_file(path, start, *, name="a.png", top=0.0, **changes):
    header = fits.Header()
    hours, rest = divmod(start, 3600)
    header["DATE-OBS"] = "2020-01-01"
    header["TIME-OBS"] = f"{hours:02d}:{rest // 60:02d}:{rest % 60:02d}"
    header["IMGDATA"] = True
    header["IMGFILE"] = name
    header["IMGSHA"] = name[0] * 64
    header["IMGCAL"] = False
    header["IMGCMAP"] = "viridis"
    header["IMGTOP"] = top
    header["CDELT1"] = 3.0
    for key, value in changes.items():
        header[key] = value
    data = np.ones((40, 300), dtype=np.float32)
    axes = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="TIME", format="300D", array=np.array([np.arange(300) * 3.0])),
            fits.Column(name="FREQUENCY", format="40D", array=np.array([np.linspace(80.0, 41.0, 40)])),
        ]
    )
    fits.HDUList([fits.PrimaryHDU(data, header), axes]).writeto(path)
    return str(path)


def receiver_file(path):
    return write_test_callisto_fit(
        path,
        data=np.ones((40, 300), dtype=np.uint8),
        freqs=np.linspace(80.0, 41.0, 40),
        time=np.arange(300) * 3.0,
        date_obs="2020/01/01",
        time_obs="00:15:00",
    )


def test_two_images_of_one_kind_combine_and_name_both(tmp_path):
    first = image_file(tmp_path / "DEMO_20200101_000000_img01.fit", 0, name="a.png", top=2.0)
    second = image_file(tmp_path / "DEMO_20200101_001500_img01.fit", 900, name="b.png", top=4.0)

    combined = burst_processor.combine_compatible([first, second])

    source = im.describe_image_source(combined["header0"])
    assert combined["data"].shape == (40, 600)
    assert source.file_name == "a.png; b.png"
    assert source.sha256 == "a" * 64 + "; " + "b" * 64
    assert source.at_top == pytest.approx(3.0)
    # The main window keeps the header as text in a project.
    text = combined["header0"].tostring(sep="\n", endcard=True, padding=False)
    assert im.describe_image_source(fits.Header.fromstring(text, sep="\n")).sha256 == source.sha256


def test_an_image_does_not_combine_with_a_receiver_file(tmp_path):
    first = image_file(tmp_path / "DEMO_20200101_000000_img01.fit", 0)
    second = str(receiver_file(tmp_path / "DEMO_20200101_001500_img01.fit"))

    inspection = burst_processor.inspect_combination([first, second])

    assert not inspection["valid"]
    assert inspection["error"] == "Files made from an image cannot be combined with files from a receiver."
    assert not burst_processor.are_time_combinable([first, second])
    assert len(burst_processor.group_combinable_paths([first, second])) == 2


def test_images_with_different_scales_do_not_combine(tmp_path):
    first = image_file(tmp_path / "DEMO_20200101_000000_img01.fit", 0)
    second = image_file(tmp_path / "DEMO_20200101_001500_img01.fit", 900, IMGCAL=True, BUNIT="dB")

    assert "different intensity scales" in burst_processor.inspect_combination([first, second])["error"]


def test_the_unit_is_the_images_own(tmp_path):
    image = load_comparison_dataset(image_file(tmp_path / "DEMO_20200101_000000_img01.fit", 0))
    receiver = load_comparison_dataset(str(receiver_file(tmp_path / "DEMO_20200101_001500_01.fit")))
    in_db = {"use_db": True}

    assert linear_unit_for_header(image.header0) == "Relative"
    assert comparison_intensity_label([receiver], in_db) == "Intensity [dB]"
    assert comparison_intensity_label([image], in_db) == "Intensity [Relative]"
    assert comparison_intensity_label([image, receiver], {}) == "Intensity [mixed units]"
    assert visual_for_datasets([image, receiver], in_db)["use_db"] is False
