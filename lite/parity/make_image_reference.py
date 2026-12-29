"""Write what the full app reads from pictures of spectra, for Lite's tests.

Runs ``src/backend/radio/image_spectrum.py`` itself: the frame, the ticks and
the colour bar it finds, the colormaps it suggests, and the converted spectrum
for each kind of colour scale. The Rust test
``crates/callisto-core/tests/image_parity.rs`` replays every case.

usage (from the repository root, in the full app's environment):
    venv/Scripts/python.exe lite/parity/make_image_reference.py
    venv/Scripts/python.exe lite/parity/make_image_reference.py --out FOLDER PICTURE ...

Without pictures it draws its own, with known axes, into ``lite/parity/out``.
With pictures the reference goes to FOLDER; point the test there with
``CALLISTO_IMAGE_REFERENCE=FOLDER``.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.backend.radio import image_spectrum as im  # noqa: E402

START = 6 * 3600 + 15 * 60


def draw(folder: Path) -> list[Path]:
    """Pictures of a drifting lane, as other programs save them."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from PIL import Image

    times = np.arange(300.0)

    def lane(freqs):
        high, low = freqs.max(), freqs.min()
        middle = high * (low / high) ** (0.1 + 0.8 * times / times[-1])
        noise = np.random.default_rng(3).normal(0.0, 0.15, (freqs.size, times.size))
        return 1.0 + 8.0 * np.exp(-0.5 * ((freqs[:, None] - middle) / (0.06 * middle)) ** 2) + noise

    def figure(name, *, bands=((20.0, 80.0),), scale="linear", cmap="viridis", dark=False, inside=False, bar=True, text=""):
        fig = Figure(figsize=(9, 5), dpi=100, facecolor="black" if dark else "white")
        FigureCanvasAgg(fig)
        height = 0.78 / len(bands)
        ink = "white" if dark else "black"
        for number, (low, high) in enumerate(bands):
            axes = fig.add_axes([0.1, 0.12 + number * height, 0.72, height * 0.94], facecolor=fig.get_facecolor())
            edges = np.geomspace(low, high, 61) if scale == "log" else np.linspace(low, high, 61)
            data = lane(0.5 * (edges[1:] + edges[:-1]))
            mesh = axes.pcolormesh(np.arange(301.0) - 0.5, edges, data, cmap=cmap, vmin=0.0, vmax=10.0, antialiased=False)
            axes.set_yscale(scale)
            axes.tick_params(direction="in" if inside else "out", length=8, color=ink, labelcolor=ink)
            for spine in axes.spines.values():
                spine.set_color(ink)
        if bar:
            fig.colorbar(mesh, cax=fig.add_axes([0.86, 0.12, 0.025, 0.78]))
        if text:
            axes.text(0.55, 0.85, text, transform=axes.transAxes, color="white", fontsize=13)
        path = folder / name
        drawn = path.with_suffix(".png") if path.suffix == ".bmp" else path
        fig.savefig(drawn, facecolor=fig.get_facecolor())
        if drawn != path:
            Image.open(drawn).convert("RGB").save(path)
        return path

    paths = [
        figure("plain.png"),
        figure("BIR_20110607_063000_59.fit.gz.png", dark=True, cmap="jet", text="Type II"),
        figure("log.png", scale="log", cmap="inferno", bar=False),
        figure("bands_20031028.png", bands=((20.0, 80.0), (80.0, 300.0)), cmap="gnuplot2"),
        figure("inside.bmp", inside=True, cmap="gray", bar=False),
        figure("lossy.jpg", cmap="plasma"),
    ]
    # An 8-bit spectrum in its own palette, drawn over white with a black frame.
    data = np.clip(lane(np.linspace(80.0, 20.0, 200)) * 22.0, 0, 235).astype(np.uint8)
    palette = [v for i in range(236) for v in (i, max(0, 2 * i - 255), 255 - i)] + [0, 0, 0, 255, 255, 255]
    page = np.full((260, 380), 237, dtype=np.uint8)
    page[28:232, 38:342] = 236
    page[30:230, 40:340] = data
    for x in range(60, 340, 40):
        page[232:240, x] = 236
    for y in range(50, 230, 30):
        page[y, 30:38] = 236
    picture = Image.fromarray(page, "P")
    picture.putpalette(palette)
    for name in ("own_palette.gif", "own_palette.png", "own_palette.tif"):
        picture.save(folder / name)
        paths.append(folder / name)
    return paths


def ticks(found: im.Ticks) -> dict:
    return {"major": list(found.major), "minor": list(found.minor), "side": found.side}


def scales(image: im.SourceImage, area: im.PlotArea, bar: im.ColourBar | None, matches) -> list[im.ColourScale]:
    out = [im.ColourScale(im.COLOURS_MAP, matches[0].name, im.colormap_colours(matches[0].name))]
    palette = im.palette_scale(image, area.data)
    if palette is not None:
        out.append(palette)
    if bar is not None:
        out.append(im.colour_bar_scale(image, bar, low=0.5, high=12.25, unit="µJy"))
        out.append(replace(out[-1], low=9.0, high=-3.0, unit="dB"))
    else:
        out.append(im.ColourScale(im.COLOURS_BRIGHTNESS, "Brightness", reverse=True))
    return out


def case(path: Path, out: Path, number: int) -> dict:
    image = im.load_image(path)
    areas = im.find_plot_areas(image.rgb)
    bar = im.find_colour_bar(image.rgb, areas)
    raw = {
        "path": str(path.resolve()),
        "size": [image.width, image.height],
        "lossy": image.lossy,
        "sha256": image.sha256,
        "background": [int(v) for v in im.background_colour(image.rgb)],
        "areas": [[a.frame.as_list(), a.data.as_list()] for a in areas],
        "bar": None if bar is None else [bar.box.as_list(), bar.vertical],
        "bar_ticks": None if bar is None else ticks(im.find_bar_ticks(image.rgb, bar)),
        "spectra": [],
    }
    hints = im.hints_from_name(path.name)
    raw["hints"] = [hints.station, hints.focus_code, str(hints.observed_at or ""), str(hints.observed_on or "")]
    if not areas:
        return raw
    first = areas[0]
    raw["ticks"] = [
        [ticks(im.find_ticks(image.rgb, a.frame, "time")), ticks(im.find_ticks(image.rgb, a.frame, "frequency"))] for a in areas
    ]
    matches = im.match_colormaps(image, first.data)
    raw["matches"] = [[m.name, m.share, m.distance] for m in matches[:6]]
    guess = im.guess_quicklook(
        image, first, im.find_ticks(image.rgb, first.frame, "time"), im.Ticks() if bar is None else im.find_bar_ticks(image.rgb, bar)
    )
    raw["guess"] = None if guess is None else [list(guess.times), None if guess.bar is None else list(guess.bar)]

    log = "log" in path.stem
    # Bands of the same width belong together, from the highest frequency down.
    plots = [a.data for a in areas if abs(a.data.width - first.data.width) <= 2][:4]
    plots.sort(key=lambda box: box.y0)
    bands = []
    for place, box in enumerate(plots):
        top, bottom = 300.0 / 3.0**place, 300.0 / 3.0 ** (place + 1) + 5.0
        points = (im.AxisPoint(box.y0 + 3.25, top), im.AxisPoint(box.y1 - 9.5, bottom))
        bands.append(im.FrequencyBand(box, points, im.SCALE_LOG if log else im.SCALE_LINEAR))
    box = plots[0]
    settings = im.ImageImportSettings(
        bands=tuple(bands),
        time_points=(im.AxisPoint(box.x0 + 5.5, START), im.AxisPoint(box.x1 - 20.0, START + 840.0)),
        colours=im.ColourScale(im.COLOURS_BRIGHTNESS),
        excluded=(im.Box(box.x0 + 30, box.y0 + 5, box.x0 + 55, box.y0 + 25),),
        station="Zürich",
        focus_code="01",
        observed_on=date(2003, 10, 28),
    )
    for place, scale in enumerate(scales(image, first, bar, matches)):
        spectrum = im.convert_image(image, replace(settings, colours=scale))
        stem = f"image.{number}.{place}"
        for key, values in (("data", spectrum.data), ("freqs", spectrum.freqs), ("time", spectrum.time)):
            np.save(out / f"{stem}.{key}.npy", np.ascontiguousarray(values, dtype=np.float64))
        written = im.write_image_spectrum(spectrum, out / f"{stem}.fit")
        source = im.describe_image_source(im.build_header(spectrum))
        raw["spectra"].append(
            {
                "stem": stem,
                "file": written,
                "settings": spectrum.settings.as_dict(),
                "quality": asdict(spectrum.quality),
                "unit": spectrum.unit,
                "start": spectrum.start_seconds,
                "name": im.suggested_fit_name(spectrum.settings, spectrum.start_seconds, image.name),
                "clipped": int(source.clipped(spectrum.data).sum()),
                "details": [list(row) for row in source.details()],
                "mostly_strong": not scale.calibrated and im.strong_end_is_first(spectrum.data / im.RELATIVE_MAXIMUM),
            }
        )
    return raw


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("out"))
    parser.add_argument("pictures", nargs="*", type=Path)
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    pictures = options.pictures or draw(options.out)
    cases = [case(path, options.out, number) for number, path in enumerate(pictures)]
    (options.out / "image.json").write_text(json.dumps(cases, indent=1), encoding="utf-8")
    print(f"{len(cases)} pictures -> {options.out / 'image.json'}")


if __name__ == "__main__":
    main()
