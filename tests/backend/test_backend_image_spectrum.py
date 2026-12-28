"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

A spectrum read back from a picture of its plot, where the answer is known.
"""

from __future__ import annotations

import io
from datetime import date

import numpy as np
import pytest

pytest.importorskip("matplotlib")
from astropy.io import fits
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image

from src.backend.radio import image_spectrum as im
from src.backend.radio.artemis import is_artemis_header
from src.backend.radio.fits_io import extract_ut_start_sec, load_callisto_fits

START = 6 * 3600 + 15 * 60


def burst(freqs: np.ndarray, times: np.ndarray) -> np.ndarray:
    """A lane that drifts from the top to the bottom of the band, 0 to 10, on a quiet sky at 1."""
    high, low = float(np.max(freqs)), float(np.min(freqs))
    lane = high * (low / high) ** (0.1 + 0.8 * times / times[-1])
    return 1.0 + 8.0 * np.exp(-0.5 * ((freqs[:, None] - lane[None, :]) / (0.06 * lane[None, :])) ** 2)


def draw(
    data,
    times,
    edges,
    *,
    cmap="viridis",
    scale="linear",
    dark=False,
    inside=False,
    margin=0.0,
    bar=True,
    invert=False,
    picture_format="png",
    text="",
    dpi=100,
):
    """The plot as another program would save it, and the pixel positions of its axes."""
    figure = Figure(figsize=(9, 5), dpi=dpi, facecolor="black" if dark else "white")
    FigureCanvasAgg(figure)
    axes = figure.add_axes([0.1, 0.12, 0.72, 0.78], facecolor="black" if dark else "white")
    ink = "white" if dark else "black"
    step = times[1] - times[0]
    time_edges = np.append(times, times[-1] + step) - 0.5 * step
    mesh = axes.pcolormesh(time_edges, edges, data, cmap=cmap, vmin=0.0, vmax=10.0, antialiased=False)
    axes.set_yscale(scale)
    span = time_edges[-1] - time_edges[0]
    axes.set_xlim(time_edges[0] - margin * span, time_edges[-1] + margin * span)
    low, high = np.min(edges), np.max(edges)
    axes.set_ylim(low - margin * (high - low), high + margin * (high - low))
    if invert:
        axes.invert_yaxis()
    axes.tick_params(direction="in" if inside else "out", length=8, color=ink, labelcolor=ink)
    for spine in axes.spines.values():
        spine.set_color(ink)
    if bar:
        colour_axes = figure.add_axes([0.86, 0.12, 0.025, 0.78])
        figure.colorbar(mesh, cax=colour_axes)
    if text:
        axes.text(0.55, 0.85, text, transform=axes.transAxes, color="white", fontsize=13)
    buffer = io.BytesIO()
    options = {"pil_kwargs": {"quality": 92}} if picture_format == "jpg" else {}
    figure.savefig(buffer, format=picture_format, facecolor=figure.get_facecolor(), **options)
    height = figure.canvas.get_width_height()[1]

    def pixel(time=None, frequency=None):
        x, y = axes.transData.transform((times[0] if time is None else time, low if frequency is None else frequency))
        return x - 0.5 if frequency is None else height - y - 0.5

    return im.load_image(buffer.getvalue(), name="plot." + picture_format), pixel, axes


def visible(ticks, limits, *, inside=False):
    """The ticks that can be seen; one drawn inwards on a corner is lost in the frame."""
    low, high = sorted(limits)
    edge = 0.01 * (high - low) if inside else 0.0
    return [value for value in ticks if low + edge <= value <= high - edge]


def settings_for(image, axes, *, scale=im.SCALE_LINEAR, colours=None, **options):
    """What the user does: accept the detected area, type the first and the last label."""
    area = im.find_plot_areas(image.rgb)[0]
    time_ticks = im.find_ticks(image.rgb, area.frame, "time")
    found_t = time_ticks.major
    found_f = im.find_ticks(image.rgb, area.frame, "frequency").major
    inside = time_ticks.side.endswith("inside")
    times = visible(axes.get_xticks(), axes.get_xlim(), inside=inside)
    freqs = visible(axes.get_yticks(), axes.get_ylim(), inside=inside)
    if axes.get_ylim()[0] < axes.get_ylim()[1]:
        freqs = freqs[::-1]
    assert (len(found_t), len(found_f)) == (len(times), len(freqs))
    if colours is None:
        colours = im.colour_bar_scale(image, im.find_colour_bar(image.rgb, [area]), low=0.0, high=10.0, unit="sfu")
    return im.ImageImportSettings(
        bands=(
            im.FrequencyBand(
                area.data, (im.AxisPoint(found_f[0], freqs[0]), im.AxisPoint(found_f[-1], freqs[-1])), scale
            ),
        ),
        time_points=(im.AxisPoint(found_t[0], times[0] + START), im.AxisPoint(found_t[-1], times[-1] + START)),
        colours=colours,
        **options,
    )


def grid(count=60, low=20.0, high=80.0, columns=300):
    edges = np.linspace(low, high, count + 1)
    return edges, 0.5 * (edges[:-1] + edges[1:]), np.arange(columns, dtype=float)


def truth_at(spectrum, freqs, times, data):
    """The drawn data at the points of the spectrum that was read back."""
    rows = np.abs(spectrum.freqs[:, None] - freqs[None, :]).argmin(axis=1)
    seconds = spectrum.time + (spectrum.start_seconds - START)
    cols = np.abs(seconds[:, None] - times[None, :]).argmin(axis=1)
    return data[np.ix_(rows, cols)]


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("inside", [False, True])
@pytest.mark.parametrize("invert", [False, True])
def test_axes_and_values_come_back(dark, inside, invert):
    edges, freqs, times = grid()
    data = burst(freqs, times)
    image, pixel, axes = draw(data, times, edges, dark=dark, inside=inside, invert=invert)
    spectrum = im.convert_image(image, settings_for(image, axes))

    seconds_per_px, mhz_per_px = spectrum.quality.seconds_per_column, spectrum.quality.mhz_per_row
    assert spectrum.start_seconds - START == pytest.approx(-0.5, abs=3.5 * seconds_per_px)
    # Every column and row carries the time and frequency it was drawn at.
    x = im.fit_axis([im.AxisPoint(pixel(time=t), t) for t in (0.0, 299.0)])
    left = spectrum.settings.bands[0].box.x0
    assert spectrum.start_seconds - START == pytest.approx(float(x.values(left)), abs=seconds_per_px)
    assert np.all(np.diff(spectrum.freqs) < 0)
    assert spectrum.freqs[0] == pytest.approx(80.0, abs=4 * mhz_per_px)
    assert spectrum.freqs[-1] == pytest.approx(20.0, abs=4 * mhz_per_px)
    assert spectrum.unit == "sfu"
    error = np.abs(spectrum.data - truth_at(spectrum, freqs, times, data))
    assert np.nanmedian(error) < 0.05
    assert spectrum.quality.filled < 0.5


def test_empty_margin_inside_the_frame_is_left_out():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges, dark=True, inside=True, margin=0.04)
    area = im.find_plot_areas(image.rgb)[0]
    assert area.data.x0 - area.frame.x0 > 15 and area.data.y0 - area.frame.y0 > 8
    spectrum = im.convert_image(image, settings_for(image, axes))
    assert spectrum.start_seconds - START == pytest.approx(-0.5, abs=1.5)
    assert spectrum.freqs[0] == pytest.approx(80.0, abs=0.5)


def test_logarithmic_axis_becomes_an_even_grid():
    edges = np.geomspace(20.0, 800.0, 121)
    freqs = np.sqrt(edges[:-1] * edges[1:])
    times = np.arange(300, dtype=float)
    data = burst(freqs, times)
    image, pixel, _axes = draw(data, times, edges, scale="log")
    area = im.find_plot_areas(image.rgb)[0]
    points = tuple(im.AxisPoint(pixel(frequency=f), f) for f in (700.0, 200.0, 30.0))
    assert im.better_scale(points) == im.SCALE_LOG
    colours = im.colour_bar_scale(image, im.find_colour_bar(image.rgb, [area]), low=0.0, high=10.0, unit="sfu")
    spectrum = im.convert_image(
        image,
        im.ImageImportSettings(
            bands=(im.FrequencyBand(area.data, points, im.SCALE_LOG),),
            time_points=(im.AxisPoint(pixel(time=0.0), START), im.AxisPoint(pixel(time=299.0), START + 299.0)),
            colours=colours,
        ),
    )
    assert spectrum.quality.frequency_error_px < 0.05
    steps = np.diff(spectrum.freqs)
    assert np.allclose(steps, steps[0])
    assert spectrum.freqs.size <= im.MAX_ROWS
    # The lane is where it was drawn, at both ends of the axis.
    for second in (40.0, 150.0, 260.0):
        column = int(np.argmin(np.abs(spectrum.time + spectrum.start_seconds - START - second)))
        lane = 800.0 * (20.0 / 800.0) ** (0.1 + 0.8 * second / 299.0)
        assert spectrum.freqs[int(np.nanargmax(spectrum.data[:, column]))] == pytest.approx(lane, rel=0.04)


def test_jpeg_artefacts_do_not_move_the_burst():
    edges, freqs, times = grid()
    data = burst(freqs, times)
    image, _pixel, axes = draw(data, times, edges, picture_format="jpg")
    assert image.lossy
    spectrum = im.convert_image(image, settings_for(image, axes))
    truth = truth_at(spectrum, freqs, times, data)
    assert np.nanmedian(np.abs(spectrum.data - truth)) < 0.15
    assert spectrum.quality.empty < 1.0


def test_lettering_over_the_data_is_filled_and_counted():
    edges, freqs, times = grid()
    data = burst(freqs, times)
    image, _pixel, axes = draw(data, times, edges, text="Type II")
    spectrum = im.convert_image(image, settings_for(image, axes))
    quality = spectrum.quality
    assert 0.05 < quality.filled + quality.empty < 3.0
    truth = truth_at(spectrum, freqs, times, data)
    assert np.nanmax(np.abs(spectrum.data - truth)[: spectrum.freqs.size // 3, spectrum.time.size // 2 :]) < 5.0


def test_ticks_drawn_into_the_data_leave_no_holes():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges, inside=True)
    rgb = image.rgb.copy()
    box = im.find_plot_areas(image.rgb)[0].data
    # Major ticks of a large picture: long along the edge, a few pixels thick.
    for y in range(box.y0 + 40, box.y1 - 20, 60):
        rgb[y : y + 3, box.x0 : box.x0 + 24] = rgb[y : y + 3, box.x1 - 24 : box.x1] = 0
    for x in range(box.x0 + 50, box.x1 - 20, 90):
        rgb[box.y1 - 24 : box.y1, x : x + 3] = 0
    settings = settings_for(image, axes)
    marked = im.convert_image(im.replace(image, rgb=rgb), settings)
    assert marked.quality.filled > 0.3 and marked.quality.empty == 0.0
    clean = im.convert_image(image, settings)
    error = np.abs(marked.data - clean.data)
    # On a scale to 10. Only where a tick crosses the steep edge of the lane is a filled pixel off.
    assert np.percentile(error, 99.9) < 0.5 and error.max() < 2.0


@pytest.mark.parametrize("falling", [False, True])
def test_the_file_carries_the_colours_of_its_picture(tmp_path, falling):
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    settings = settings_for(image, axes)
    if falling:
        settings = im.replace(settings, colours=im.replace(settings.colours, low=10.0, high=0.0))
    path = im.write_image_spectrum(im.convert_image(image, settings), tmp_path / "x_img.fit")

    def error():
        """How far the drawn file is from the picture, for the worst pixel in twenty."""
        loaded = load_callisto_fits(path)
        source = im.describe_image_source(loaded.header0)
        low, high = source.value_range
        assert (low, high) == pytest.approx((0.0, 10.0))
        drawn = im.image_colormap(source.colours)((loaded.data - low) / (high - low))[..., :3] * 255.0
        box = settings.bands[0].box
        picture = image.rgb[box.y0 : box.y1, box.x0 : box.x1].astype(float)
        assert drawn.shape == picture.shape
        return np.percentile(np.abs(drawn - picture).max(axis=2), 95)

    assert error() < 6.0
    # Files from before the header had the colours take them from their settings.
    with fits.open(path, mode="update") as hdul:
        for key in [key for key in hdul[0].header if key.startswith("IMGCLR")]:
            del hdul[0].header[key]
    assert "IMGCLR1" not in fits.getheader(path)
    assert error() < 6.0


def test_drawn_colours_of_each_kind_of_scale():
    grey = im.ColourScale(im.COLOURS_BRIGHTNESS)
    assert grey.drawn_colours(3)[[0, -1]].tolist() == [[0, 0, 0], [255, 255, 255]]
    assert im.replace(grey, reverse=True).drawn_colours(3)[[0, -1]].tolist() == [[255, 255, 255], [0, 0, 0]]
    known = im.ColourScale(im.COLOURS_MAP, name=im.APP_MAP, colours=im.colormap_colours(im.APP_MAP))
    assert known.drawn_colours(3).tolist() == [[0, 0, 255], [254, 0, 0], [255, 255, 0]]
    # The frame around a bar is blended into its last pixels and is not a colour of the scale.
    framed = np.array(im.colormap_colours(im.APP_MAP))
    framed[0], framed[-1] = framed[0] * 0.8, framed[-1] * 0.6
    bar = im.ColourScale(im.COLOURS_BAR, colours=tuple(map(tuple, framed)))
    assert bar.drawn_colours(256)[[0, -1]].tolist() == [[2, 0, 253], [255, 253, 0]]


def test_excluded_area_stays_empty():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    settings = settings_for(image, axes)
    box = settings.bands[0].box
    hidden = im.Box(box.x0 + 100, box.y0 + 50, box.x0 + 200, box.y0 + 90)
    spectrum = im.convert_image(image, im.replace(settings, excluded=(hidden,)))
    assert np.all(np.isnan(spectrum.data[50:90, 100:200]))
    assert spectrum.quality.empty == pytest.approx(100.0 * hidden.area / box.area, rel=0.05)


def test_clipped_colours_are_counted():
    edges, freqs, times = grid()
    data = burst(freqs, times)
    data[data > 6.0] = 40.0
    image, _pixel, axes = draw(data, times, edges, cmap="gnuplot2")
    spectrum = im.convert_image(image, settings_for(image, axes))
    share = 100.0 * float(np.mean(truth_at(spectrum, freqs, times, data) > 10.0))
    assert spectrum.quality.at_top == pytest.approx(share, abs=0.5)
    assert np.nanmax(spectrum.data) == pytest.approx(10.0, abs=0.05)


def test_colormap_is_recognised_and_gives_relative_values():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges, cmap="inferno", bar=False)
    area = im.find_plot_areas(image.rgb)[0]
    assert im.find_colour_bar(image.rgb, [area]) is None
    match = im.match_colormaps(image, area.data)[0]
    assert match.name == "inferno" and match.share > 0.98
    colours = im.ColourScale(im.COLOURS_MAP, match.name, im.colormap_colours(match.name))
    spectrum = im.convert_image(image, settings_for(image, axes, colours=colours))
    assert spectrum.unit == im.RELATIVE_UNIT
    assert 0.0 <= np.nanmin(spectrum.data) and np.nanmax(spectrum.data) <= im.RELATIVE_MAXIMUM
    assert np.nanmax(spectrum.data) == pytest.approx(0.9 * im.RELATIVE_MAXIMUM, rel=0.03)


def test_reversed_brightness_makes_dark_strong():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges, cmap="gray_r", bar=False)
    box = im.find_plot_areas(image.rgb)[0].data
    plain = im.ColourScale(im.COLOURS_BRIGHTNESS)
    assert im.strong_end_is_first(im.read_levels(image, box, plain).level)
    spectrum = im.convert_image(image, settings_for(image, axes, colours=im.replace(plain, reverse=True)))
    column = spectrum.data[:, spectrum.time.size // 2]
    lane = 80.0 * (20.0 / 80.0) ** 0.5
    assert spectrum.freqs[int(np.nanargmax(column))] == pytest.approx(lane, abs=1.5)


def test_palette_of_an_8_bit_picture_is_the_scale():
    values = np.tile(np.linspace(0, 255, 256), (120, 2)).astype(np.uint8)
    picture = Image.fromarray(np.pad(values, 20, constant_values=0), mode="P")
    picture.putpalette([v for colour in im.colormap_colours(im.QUICKLOOK_MAP) for v in colour])
    buffer = io.BytesIO()
    picture.save(buffer, format="GIF")
    image = im.load_image(buffer.getvalue())
    box = im.Box(20, 20, 20 + values.shape[1], 20 + values.shape[0])
    scale = im.palette_scale(image, box)
    assert scale is not None and scale.kind == im.COLOURS_PALETTE
    level = im.read_levels(image, box, scale).level
    assert np.corrcoef(level.ravel(), values.ravel())[0, 1] > 0.999


def two_bands():
    """Two plots, one above the other: 100 to 200 MHz over 20 to 80 MHz."""
    rgb = np.full((420, 640, 3), 255, dtype=np.uint8)
    table = np.array(im.colormap_colours("viridis"), dtype=np.uint8)
    boxes = (im.Box(60, 30, 600, 180), im.Box(60, 220, 600, 370))
    for number, box in enumerate(boxes):
        rgb[box.y0 : box.y1, box.x0 : box.x1] = 0
        level = np.full((box.height - 2, box.width - 2), 40)
        level[:, 200 + 100 * number : 220 + 100 * number] = 200
        rgb[box.y0 + 1 : box.y1 - 1, box.x0 + 1 : box.x1 - 1] = table[level]
    buffer = io.BytesIO()
    Image.fromarray(rgb).save(buffer, format="PNG")
    return im.load_image(buffer.getvalue(), name="bands.png"), boxes


def test_stacked_bands_are_joined_with_a_gap():
    image, frames = two_bands()
    areas = im.find_plot_areas(image.rgb)
    assert [area.frame for area in areas] == list(frames)
    limits = ((200.0, 100.0), (80.0, 20.0))
    bands = tuple(
        im.FrequencyBand(area.data, (im.AxisPoint(area.data.y0 - 0.5, high), im.AxisPoint(area.data.y1 - 0.5, low)))
        for area, (high, low) in zip(areas, limits)
    )
    colours = im.ColourScale(im.COLOURS_MAP, "viridis", im.colormap_colours("viridis"))
    spectrum = im.convert_image(
        image,
        im.ImageImportSettings(bands, (im.AxisPoint(60.0, START), im.AxisPoint(600.0, START + 540.0)), colours),
    )
    gap = (spectrum.freqs < 100.0) & (spectrum.freqs > 80.0)
    steps = np.diff(spectrum.freqs)
    assert np.allclose(steps, steps[0])
    assert np.count_nonzero(spectrum.gap_rows) == pytest.approx(np.count_nonzero(gap), abs=1)
    assert spectrum.freqs[0] == pytest.approx(200.0, abs=0.5) and spectrum.freqs[-1] == pytest.approx(20.0, abs=0.5)
    upper = np.nanmean(spectrum.data[spectrum.freqs > 101.0], axis=0)
    lower = np.nanmean(spectrum.data[spectrum.freqs < 79.0], axis=0)
    assert abs(int(np.argmax(upper)) - 200) <= 12 and abs(int(np.argmax(lower)) - 300) <= 12


def close_bands(line):
    """Two areas of quiet noise, four rows apart, with the ticks of the upper one in between."""
    rgb = np.zeros((420, 640, 3), dtype=np.uint8)
    table = np.array(im.colormap_colours("viridis"), dtype=np.uint8)
    level = np.random.default_rng(3).integers(30, 60, (300, 500))
    rgb[50:350, 80:580] = table[level]
    rgb[198:202, 80:580] = 0
    for x in (80, 330, 579):
        rgb[196:202, x] = 255
    rgb[50:350, [80, 579]] = 255
    rgb[[50, 349], 80:580] = 255
    if line:
        rgb[[197, 202], 80:580] = 255
    return rgb


def test_an_excluded_part_of_one_band_keeps_the_values_of_another():
    """Two plots of the same burst, 40 to 80 MHz over 20 to 50 MHz, the lower one drawn finer."""
    pictures = []
    for count, low, high in ((40, 40.0, 80.0), (60, 20.0, 50.0)):
        edges, freqs, times = grid(count, low, high)
        image, _pixel, axes = draw(np.full((count, 300), 4.0), times, edges)
        pictures.append((image, settings_for(image, axes)))
    (upper, settings), (lower, second) = pictures
    down = upper.height
    band = second.bands[0]
    box = im.Box(band.box.x0, band.box.y0 + down, band.box.x1, band.box.y1 + down)
    points = tuple(im.AxisPoint(point.pixel + down, point.value) for point in band.points)
    both = im.SourceImage(rgb=np.vstack([upper.rgb, lower.rgb]), name="both.png", sha256="0")
    # From 50 MHz down to 45 MHz, where the upper plot has data too.
    hole = im.Box(box.x0 + 100, box.y0, box.x0 + 200, box.y0 + box.height // 6)
    spectrum = im.convert_image(
        both, im.replace(settings, bands=(settings.bands[0], im.FrequencyBand(box, points)), excluded=(hole,))
    )
    assert np.all(np.isfinite(spectrum.data))
    np.testing.assert_allclose(spectrum.data, 4.0, atol=0.1)


def test_a_picture_without_any_data_is_refused():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    everything = im.Box(0, 0, image.width, image.height)
    with pytest.raises(im.ImageSpectrumError, match="Nothing is left"):
        im.convert_image(image, settings_for(image, axes, excluded=(everything,)))


def test_bands_that_stand_close_are_told_apart():
    assert [area.frame for area in im.find_plot_areas(close_bands(True))] == [im.Box(80, 50, 580, 198), im.Box(80, 202, 580, 350)]


def test_missing_channels_do_not_divide_a_plot():
    assert [area.frame for area in im.find_plot_areas(close_bands(False))] == [im.Box(80, 50, 580, 350)]


def test_file_round_trip(tmp_path):
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    settings = settings_for(image, axes, station="ARTEMIS-IV", focus_code="01", observed_on=date(2003, 10, 28))
    spectrum = im.convert_image(image, settings)
    name = im.suggested_fit_name(settings, spectrum.start_seconds, image.name)
    assert name == "ARTEMIS-IV_20031028_061500_img01.fit"
    path = im.write_image_spectrum(spectrum, tmp_path / name)

    loaded = load_callisto_fits(path)
    np.testing.assert_allclose(np.asarray(loaded.data), spectrum.data)
    np.testing.assert_allclose(loaded.freqs, spectrum.freqs)
    np.testing.assert_allclose(loaded.time, spectrum.time)
    assert extract_ut_start_sec(loaded.header0) == pytest.approx(spectrum.start_seconds, abs=0.001)
    assert loaded.header0["DATE-OBS"] == "2003-10-28"
    # A picture of an ARTEMIS plot is not an ARTEMIS file: its time is in seconds.
    assert not is_artemis_header(loaded.header0)

    source = im.describe_image_source(loaded.header0)
    assert source.file_name == "plot.png" and source.sha256 == image.sha256
    assert source.calibrated and source.unit == "sfu"
    assert dict(source.details())["Image SHA-256"] == image.sha256
    assert im.read_settings(path) == settings
    parsed = im.hints_from_name(name)
    assert (parsed.station, parsed.observed_on) == ("ARTEMIS-IV", date(2003, 10, 28))


def test_file_without_date_or_clock_times(tmp_path):
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    colours = im.ColourScale(im.COLOURS_MAP, "viridis", im.colormap_colours("viridis"))
    settings = im.replace(settings_for(image, axes, colours=colours), clock_times=False)
    spectrum = im.convert_image(image, settings)
    name = im.suggested_fit_name(settings, spectrum.start_seconds, "Fig 3: burst.png")
    assert name == "Fig 3_ burst_img.fit"
    header = load_callisto_fits(im.write_image_spectrum(spectrum, tmp_path / "x_img.fit")).header0
    assert "DATE-OBS" not in header and "TIME-OBS" not in header
    source = im.describe_image_source(header)
    assert source.unit == im.RELATIVE_UNIT and not source.calibrated


def test_a_start_just_before_midnight_stays_on_its_day():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    spectrum = im.convert_image(image, settings_for(image, axes, observed_on=date(2020, 1, 2)))
    header = im.build_header(im.replace(spectrum, start_seconds=86399.9997))
    assert (header["DATE-OBS"], header["TIME-OBS"]) == ("2020-01-02", "23:59:59.999")


def test_letters_that_a_header_cannot_hold():
    assert im.ascii_text("Zürich") == "Zurich"
    assert im.ascii_text("µV m⁻¹") == "uV m-1"
    assert im.ascii_text("太陽 A") == "?? A"


def test_a_file_with_damaged_settings_still_opens(tmp_path):
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    path = tmp_path / "x_img.fit"
    im.write_image_spectrum(im.convert_image(image, settings_for(image, axes)), path)
    text = '{"colours": null}'
    with fits.open(path) as hdul:
        # As in a file from before the colours were kept in the header.
        for card in [key for key in hdul[0].header if key.startswith("IMGCLR")]:
            del hdul[0].header[card]
        column = fits.Column(name="SETTINGS", format=f"{len(text)}A", array=np.array([text]))
        settings = fits.BinTableHDU.from_columns([column], name=im.SETTINGS_EXTENSION)
        fits.HDUList([hdul[0].copy(), hdul[1].copy(), settings]).writeto(tmp_path / "y_img.fit")
    loaded = load_callisto_fits(tmp_path / "y_img.fit")
    assert im.describe_image_source(loaded.header0).colours == ()
    assert im.read_settings(tmp_path / "y_img.fit") is None


def test_joined_images_with_other_limits_keep_their_range_and_clipping():
    def header(strong, span):
        out = fits.Header()
        out[im.IMAGE_SOURCE_KEY], out["IMGCAL"], out["BUNIT"] = True, True, "dB"
        out["IMGMAX"], out["IMGSPAN"] = strong, span
        return out

    first, second = header(10.0, 12.0), header(20.0, 20.0)
    combined = first.copy()
    im.describe_combined_images(combined, [first, second])
    source = im.describe_image_source(combined)
    assert source.value_range == (-2.0, 20.0)
    data = np.zeros((9, 18))
    data[3:6, 3:6] = 10.0  # the end of the first image's colours
    data[3:6, 12:15] = 20.0
    assert source.clipped(data).sum() == 18
    im.forget_clipping(combined)
    assert not im.describe_image_source(combined).clipped(data).any()
    # Images with the same limits need no limit of their own.
    same = first.copy()
    im.describe_combined_images(same, [first, first])
    assert "IMGCLIP" not in same and im.describe_image_source(same).value_range == (-2.0, 10.0)


def test_other_headers_are_not_image_files():
    assert im.describe_image_source(None) is None
    assert im.describe_image_source({"ORIGIN": "Someone"}) is None
    assert not im.is_image_header({im.IMAGE_SOURCE_KEY: "yes"})


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("06:15", 22500.0), ("6:15:30", 22530.0), ("23:59:59.5 UT", 86399.5), ("18", 64800.0), ("24:00", 86400.0)],
)
def test_clock_text(text, seconds):
    assert im.parse_clock(text) == pytest.approx(seconds)


@pytest.mark.parametrize("text", ["", "6.5", "25:00", "24:10", "06:61", "06:15:75", "-1:00", "06:15:20:10", "abc"])
def test_clock_text_that_is_refused(text):
    with pytest.raises(im.ImageSpectrumError):
        im.parse_clock(text)


def test_times_run_on_past_midnight():
    points = [im.AxisPoint(700.0, 1800.0), im.AxisPoint(100.0, 84600.0), im.AxisPoint(400.0, 0.0)]
    assert [point.value for point in im.unwrap_times(points)] == [84600.0, 86400.0, 88200.0]


def test_bad_axis_points_are_refused():
    point = im.AxisPoint
    for points in (
        [point(10, 1)],
        [point(10, 1), point(10, 2)],
        [point(10, 5), point(90, 5)],
        [point(10, 1), point(50, 9), point(90, 4)],
    ):
        with pytest.raises(im.ImageSpectrumError):
            im.fit_axis(points)
    with pytest.raises(im.ImageSpectrumError):
        im.fit_axis([point(10, 0), point(90, 10)], im.SCALE_LOG)
    fit = im.fit_axis([point(0, 10), point(50, 20), point(103, 30)])
    assert fit.error_px == pytest.approx(1.0, abs=0.01)


def test_names_that_follow_no_pattern():
    assert im.hints_from_name("BIR_20110607_063000_59.fit.gz.png").station == "BIR"
    assert im.hints_from_name("20000706spectrograph.gif").observed_on == date(2000, 7, 6)
    assert im.hints_from_name("figure3.png") == im.NameHints()
    saved = im.hints_from_name("Australia-ASSA_20261224_041500_62.fit.gz-Background Subtracted.png")
    assert (saved.station, saved.focus_code) == ("Australia-ASSA", "62")


def test_files_that_are_no_picture(tmp_path):
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not a picture")
    with pytest.raises(im.ImageSpectrumError):
        im.load_image(broken)
    tiny = io.BytesIO()
    Image.new("RGB", (4, 4)).save(tiny, format="PNG")
    with pytest.raises(im.ImageSpectrumError):
        im.load_image(tiny.getvalue())


def test_missing_values_of_a_measured_picture_are_dark():
    values = np.tile(np.linspace(-3.0, 5.0, 40, dtype=np.float32), (30, 1))
    values[2, 3], values[4, 5] = np.nan, np.inf
    buffer = io.BytesIO()
    Image.fromarray(values).save(buffer, format="TIFF")
    rgb = im.load_image(buffer.getvalue()).rgb
    assert (rgb[2, 3, 0], rgb[4, 5, 0], rgb[0, 0, 0], rgb[0, -1, 0]) == (0, 0, 0, 255)


def test_bar_values_come_from_its_labels():
    edges, freqs, times = grid()
    image, _pixel, _axes = draw(burst(freqs, times), times, edges)
    bar = im.find_colour_bar(image.rgb, im.find_plot_areas(image.rgb))
    ticks = im.find_bar_ticks(image.rgb, bar).major
    assert len(ticks) == 6
    points = (im.AxisPoint(ticks[-1], 0.0), im.AxisPoint(ticks[0], 10.0))
    low, high = im.bar_end_values(bar, points)
    assert low == pytest.approx(0.0, abs=0.06) and high == pytest.approx(10.0, abs=0.06)
    # Without the labels at the ends, the ends are worked out from the others.
    inner = (im.AxisPoint(ticks[-2], 2.0), im.AxisPoint(ticks[1], 8.0))
    assert im.bar_end_values(bar, inner) == pytest.approx((low, high), abs=0.1)


def test_clipped_part_is_found_again_in_the_file(tmp_path):
    edges, freqs, times = grid()
    data = burst(freqs, times)
    data[data > 6.0] = 40.0
    image, _pixel, axes = draw(data, times, edges, cmap="gnuplot2")
    spectrum = im.convert_image(image, settings_for(image, axes))
    loaded = load_callisto_fits(im.write_image_spectrum(spectrum, tmp_path / "x_img.fit"))
    source = im.describe_image_source(loaded.header0)
    mask = source.clipped(loaded.data)
    truth = truth_at(spectrum, freqs, times, data) > 10.0
    assert np.mean(mask == truth) > 0.98
    assert 100.0 * mask.mean() == pytest.approx(spectrum.quality.at_top, abs=0.6)
    # Sixty channels are drawn over about 390 rows.
    assert source.rows_per_channel == pytest.approx(spectrum.freqs.size / 60.0, rel=0.05)


def test_falling_bar_values_need_no_reverse():
    edges, freqs, times = grid()
    image, _pixel, axes = draw(burst(freqs, times), times, edges)
    settings = settings_for(image, axes)
    turned = im.replace(settings.colours, low=10.0, high=0.0, reverse=True)
    straight = im.convert_image(image, settings).data
    fallen = im.convert_image(image, im.replace(settings, colours=turned)).data
    np.testing.assert_allclose(fallen, 10.0 - straight, atol=1e-4)


def test_a_file_that_is_not_clipped_has_no_clipped_part():
    source = im.describe_image_source({im.IMAGE_SOURCE_KEY: True, "BUNIT": "Relative"})
    assert not source.clipped(np.full((4, 4), 255.0)).any()
    source = im.describe_image_source({im.IMAGE_SOURCE_KEY: True, "IMGMAX": 255.0, "IMGSPAN": 255.0})
    peak = np.zeros((9, 9))
    peak[4, 4] = 255.0
    assert not source.clipped(peak).any()
    peak[3:6, 3:6] = 255.0
    assert source.clipped(peak).sum() == 9
