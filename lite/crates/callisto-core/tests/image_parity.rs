//! What Lite reads from a picture against the full app, on the same pictures.
//!
//! `lite/parity/make_image_reference.py` runs the full app's code and writes
//! `image.json`, the spectra and the FITS files. Without them the test only
//! prints a note, unless `CALLISTO_PARITY_REQUIRED=1`, which CI sets.
//! `CALLISTO_IMAGE_REFERENCE` names another folder than `lite/parity/out`.

use std::path::{Path, PathBuf};

use callisto_core::pyjson;
use callisto_core::radio::fits_io::load_callisto_fits;
use callisto_core::radio::image_source::describe_image_source;
use callisto_core::radio::image_spectrum::colours::{find_bar_ticks, find_colour_bar, match_colormaps};
use callisto_core::radio::image_spectrum::file::{build_header, read_settings, write_image_spectrum};
use callisto_core::radio::image_spectrum::names::{guess_quicklook, hints_from_name, suggested_fit_name};
use callisto_core::radio::image_spectrum::picture::load_image;
use callisto_core::radio::image_spectrum::plot_area::{background_colour, find_plot_areas, find_ticks};
use callisto_core::radio::image_spectrum::{Axis, ImageImportSettings, PixelBox, Ticks, convert_image};
use serde_json::Value;

fn read_npy(path: &Path) -> Vec<f64> {
    let bytes = std::fs::read(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let header = u16::from_le_bytes([bytes[8], bytes[9]]) as usize;
    bytes[10 + header..].as_chunks::<8>().0.iter().map(|c| f64::from_le_bytes(*c)).collect()
}

struct Checks {
    picture: String,
    failures: Vec<String>,
}

impl Checks {
    fn same<T: PartialEq + std::fmt::Debug>(&mut self, what: &str, got: T, want: T) {
        if got != want {
            self.failures.push(format!("{}: {what}: {got:?} instead of {want:?}", self.picture));
        }
    }

    fn close(&mut self, what: &str, got: f64, want: f64, tolerance: f64) {
        if (got - want).abs() > tolerance {
            self.failures.push(format!("{}: {what}: {got} instead of {want}", self.picture));
        }
    }

    fn all_close(&mut self, what: &str, got: &[f64], want: &[f64], tolerance: f64) {
        self.same(&format!("{what} (number)"), got.len(), want.len());
        let worst = got.iter().zip(want).map(|(a, b)| (a - b).abs()).fold(0.0, f64::max);
        self.close(&format!("{what} (largest difference)"), worst, 0.0, tolerance);
    }

    fn ticks(&mut self, what: &str, got: &Ticks, want: &Value, tolerance: f64) {
        self.same(what, got.side.as_str(), want["side"].as_str().unwrap());
        self.all_close(what, &got.major, &numbers(&want["major"]), tolerance);
        self.all_close(what, &got.minor, &numbers(&want["minor"]), tolerance);
    }
}

fn numbers(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect()
}

fn area(v: &Value) -> PixelBox {
    let at: Vec<usize> = numbers(v).into_iter().map(|v| v as usize).collect();
    PixelBox::new(at[0], at[1], at[2], at[3])
}

#[test]
fn pictures_are_read_as_the_full_app_reads_them() {
    let folder = std::env::var_os("CALLISTO_IMAGE_REFERENCE")
        .map_or_else(|| Path::new(env!("CARGO_MANIFEST_DIR")).join("../../parity/out"), PathBuf::from);
    let Ok(text) = std::fs::read_to_string(folder.join("image.json")) else {
        assert!(std::env::var_os("CALLISTO_PARITY_REQUIRED").is_none(), "run lite/parity/make_image_reference.py");
        println!("no reference pictures; run lite/parity/make_image_reference.py");
        return;
    };
    let cases: Vec<Value> = serde_json::from_str(&text).unwrap();
    let mut failures = Vec::new();
    std::thread::scope(|scope| {
        let runs: Vec<_> = cases.iter().map(|case| scope.spawn(|| check(case, &folder))).collect();
        for run in runs {
            failures.extend(run.join().unwrap());
        }
    });
    assert!(failures.is_empty(), "{} differences:\n{}", failures.len(), failures.join("\n"));
}

fn check(case: &Value, folder: &Path) -> Vec<String> {
    let path = PathBuf::from(case["path"].as_str().unwrap());
    let name = path.file_name().unwrap().to_string_lossy().into_owned();
    let mut c = Checks { picture: name.clone(), failures: Vec::new() };
    let started = std::time::Instant::now();
    let image = load_image(&path).unwrap();
    let rgb = image.pixels();
    let lossy = case["lossy"].as_bool().unwrap();
    c.same("size", vec![image.width as f64, image.height as f64], numbers(&case["size"]));
    c.same("lossy", image.lossy, lossy);
    c.same("sha256", image.sha256.as_str(), case["sha256"].as_str().unwrap());
    let background: Vec<f64> = background_colour(rgb).map(f64::from).to_vec();
    c.same("background", background, numbers(&case["background"]));
    let hints = hints_from_name(&name);
    let day = |v: Option<String>| v.unwrap_or_default();
    let got = [
        hints.station,
        hints.focus_code,
        day(hints.observed_at.map(|v| v.to_string())),
        day(hints.observed_on.map(|v| v.to_string())),
    ];
    let want: Vec<&str> = case["hints"].as_array().unwrap().iter().map(|v| v.as_str().unwrap()).collect();
    c.same("name hints", got.each_ref().map(String::as_str).to_vec(), want);

    let areas = find_plot_areas(rgb);
    let got: Vec<PixelBox> = areas.iter().flat_map(|a| [a.frame, a.data]).collect();
    let want: Vec<PixelBox> =
        case["areas"].as_array().unwrap().iter().flat_map(|a| [area(&a[0]), area(&a[1])]).collect();
    c.same("plot areas", got, want);
    let bar = find_colour_bar(rgb, &areas);
    let want = &case["bar"];
    c.same(
        "colour bar",
        bar.map(|b| (b.area, b.vertical)),
        (!want.is_null()).then(|| (area(&want[0]), want[1] == true)),
    );
    // A JPEG decoder may round a colour the other way, which moves a mark a little.
    let place = if lossy { 0.2 } else { 1e-9 };
    let bar_ticks = bar.map(|bar| find_bar_ticks(rgb, bar)).unwrap_or_default();
    if bar.is_some() {
        c.ticks("ticks of the colour bar", &bar_ticks, &case["bar_ticks"], place);
    }
    if !c.failures.is_empty() || areas.is_empty() {
        return c.failures;
    }
    for (area, want) in areas.iter().zip(case["ticks"].as_array().unwrap()) {
        c.ticks("time ticks", &find_ticks(rgb, area.frame, Axis::Time), &want[0], place);
        c.ticks("frequency ticks", &find_ticks(rgb, area.frame, Axis::Frequency), &want[1], place);
    }
    let guess = guess_quicklook(&image, areas[0], &find_ticks(rgb, areas[0].frame, Axis::Time), &bar_ticks);
    let pair = |v: &Value| (v[0].as_f64().unwrap(), v[1].as_f64().unwrap());
    let want = &case["guess"];
    let want = (!want.is_null()).then(|| (pair(&want[0]), (!want[1].is_null()).then(|| pair(&want[1]))));
    c.same("guess", guess.map(|g| (g.times, g.bar)), want);
    let matches = match_colormaps(&image, areas[0].data);
    for (i, want) in case["matches"].as_array().unwrap().iter().enumerate().take(if lossy { 1 } else { 6 }) {
        c.same("colormap", matches[i].name, want[0].as_str().unwrap());
        let tolerance = if lossy { 0.03 } else { 1e-9 };
        c.close("colormap share", matches[i].share, want[1].as_f64().unwrap(), tolerance);
        c.close("colormap distance", matches[i].distance, want[2].as_f64().unwrap(), 10.0 * tolerance);
    }
    let read = started.elapsed();

    for want in case["spectra"].as_array().unwrap() {
        let stem = want["stem"].as_str().unwrap();
        c.picture = format!("{name} {stem} ({})", want["settings"]["colours"]["kind"].as_str().unwrap());
        let raw = pyjson::from_serde(&want["settings"]);
        let settings = ImageImportSettings::from_json(&raw).unwrap();
        c.same("settings", pyjson::loads(&pyjson::dumps_compact(&settings.to_json())).unwrap(), raw);
        let spectrum = convert_image(&image, &settings).unwrap();
        let values = |key: &str| read_npy(&folder.join(format!("{stem}.{key}.npy")));
        c.all_close("frequencies", &spectrum.freqs, &values("freqs"), 1e-8);
        c.all_close("times", &spectrum.time, &values("time"), 1e-8);
        c.close("start", spectrum.start_seconds.unwrap(), want["start"].as_f64().unwrap(), 1e-8);
        c.same("unit", spectrum.unit.as_str(), want["unit"].as_str().unwrap());

        let (low, high) = settings.colours.value_range();
        let expected = values("data");
        c.same("samples", spectrum.data.data.len(), expected.len());
        let (mut empty, mut off, mut worst) = (0, 0, 0.0f64);
        for (got, want) in spectrum.data.data.iter().zip(&expected) {
            let apart = (f64::from(*got) - want).abs() / (high - low);
            empty += usize::from(got.is_nan() != want.is_nan());
            off += usize::from(apart > 1e-5);
            worst = if apart.is_nan() { worst } else { worst.max(apart) };
        }
        let part = |count: usize| count as f64 / expected.len() as f64;
        c.close("share of samples empty in one only", part(empty), 0.0, if lossy { 2e-3 } else { 0.0 });
        // Two colours of a scale can be equally near; then either level is right.
        c.close(&format!("share of other values (up to {worst})"), part(off), 0.0, if lossy { 1.0 } else { 1e-4 });
        if lossy {
            let mean = spectrum.data.data.iter().zip(&expected).map(|(a, b)| (f64::from(*a) - b).abs());
            let known: Vec<f64> = mean.filter(|v| v.is_finite()).collect();
            c.close("mean difference", known.iter().sum::<f64>() / known.len() as f64 / (high - low), 0.0, 0.01);
        }

        let q = &spectrum.quality;
        let tolerance = if lossy { 0.5 } else { 0.01 };
        for (key, got) in [
            ("seconds_per_column", q.seconds_per_column),
            ("mhz_per_row", q.mhz_per_row),
            ("time_error_px", q.time_error_px),
            ("frequency_error_px", q.frequency_error_px),
            ("colour_distance", q.colour_distance),
            ("filled", q.filled),
            ("empty", q.empty),
            ("at_top", q.at_top),
            ("at_bottom", q.at_bottom),
            ("ambiguous", q.ambiguous),
            ("rows_per_channel", q.rows_per_channel),
        ] {
            c.close(key, got, want["quality"][key].as_f64().unwrap(), tolerance);
        }
        let finer = want["quality"]["finer_step_mhz"].as_f64();
        c.close("finer step", q.finer_step_mhz.unwrap_or(-1.0), finer.unwrap_or(-1.0), 1e-9);
        let suggested = suggested_fit_name(&settings, spectrum.start_seconds, &image.name);
        c.same("file name", suggested.as_str(), want["name"].as_str().unwrap());
        let source = describe_image_source(&build_header(&spectrum)).unwrap();
        let clipped = source.clipped(&spectrum.data).iter().filter(|v| **v).count();
        let details: Vec<Vec<String>> = source.details().into_iter().map(|(a, b)| vec![a.to_owned(), b]).collect();
        if !lossy {
            c.close("clipped samples", clipped as f64, want["clipped"].as_f64().unwrap(), 3.0);
            c.same("details", details, serde_json::from_value(want["details"].clone()).unwrap());
        }
        c.same("mostly strong", spectrum.mostly_strong(), want["mostly_strong"] == true);

        // Each program reads the file of the other, with the same axes, colours and settings.
        let own = folder.join(format!("{stem}.lite.fit"));
        write_image_spectrum(&spectrum, &own).unwrap();
        let theirs = PathBuf::from(want["file"].as_str().unwrap());
        c.same("settings in the files", read_settings(&own), read_settings(&theirs));
        c.same("own settings", read_settings(&own), Some(settings));
        let (own, theirs) = (load_callisto_fits(&own).unwrap(), load_callisto_fits(&theirs).unwrap());
        c.same("shape", own.data.shape(), theirs.data.shape());
        c.all_close("frequencies in the file", &own.freqs, &theirs.freqs, 1e-8);
        for card in &theirs.header0.cards {
            let Some(want) = &card.value else { continue };
            let got = own.header0.get_str(&card.key).unwrap_or_else(|| "missing".into());
            match (got.parse::<f64>(), want.parse::<f64>()) {
                (Ok(got), Ok(want)) => c.close(&card.key, got, want, tolerance.max(1e-6)),
                _ if card.key.starts_with("IMGCLR") && lossy => {}
                _ => c.same(&card.key, got.as_str(), want.trim()),
            }
        }
        let keys = |h: &callisto_core::fits::Header| h.cards.iter().map(|c| c.key.clone()).collect::<Vec<_>>();
        c.same("header keys", keys(&own.header0), keys(&theirs.header0));
    }
    println!("{name}: read in {read:.1?}, all spectra after {:.1?}", started.elapsed());
    c.failures
}
