//! The FITS file of a spectrum read from an image, marked as such. The full
//! app writes the same keys and the same settings, so either program can open
//! the file of the other.

use std::path::Path;

use super::axes::{DAY_SECONDS, format_clock};
use super::colours::{ColourScale, hex_colours};
use super::convert::{ImageImportSettings, ImageSpectrum};
use super::names::ascii_text;
use crate::fits::{FitsFile, Header, HeaderValue, axis_table_bytes, hdu_bytes, text_table_bytes};
use crate::pyjson::{dumps_compact, loads};
use crate::radio::image_source::is_image_header;

const SETTINGS_EXTENSION: &str = "IMGSET";
const SETTINGS_COLUMN: &str = "SETTINGS";
/// Colours in the header, of which each needs six characters.
const HEADER_COLOURS: usize = 129;
const COLOURS_PER_CARD: usize = 11;

/// The colours of the picture, so that programs can draw the file as the picture was.
fn write_colours(header: &mut Header, scale: &ColourScale) {
    for (number, part) in scale.drawn_colours(HEADER_COLOURS).chunks(COLOURS_PER_CARD).enumerate() {
        let text: String = part.iter().flatten().map(|v| format!("{v:02X}")).collect();
        header.set(&format!("IMGCLR{}", number + 1), HeaderValue::Str(text), "");
    }
}

/// The colours of the picture in a header, from the lowest value to the highest.
pub fn read_colours(header: &Header) -> Vec<[u8; 3]> {
    let text: String = (1..100).map_while(|number| header.get_str(&format!("IMGCLR{number}"))).collect();
    hex_colours(&text).filter(|colours| colours.len() >= 2).unwrap_or_default()
}

/// Add the picture's colours to a header that does not have them, from the settings in the file.
pub fn complete_image_header(header: &mut Header, fits: &FitsFile) {
    if is_image_header(header)
        && !header.contains("IMGCLR1")
        && let Some(settings) = settings_in(fits)
    {
        write_colours(header, &settings.colours);
    }
}

fn settings_in(fits: &FitsFile) -> Option<ImageImportSettings> {
    let table = fits.bintables().find(|i| {
        fits.hdus[*i].header.get_str("EXTNAME").is_some_and(|n| n.eq_ignore_ascii_case(SETTINGS_EXTENSION))
    })?;
    ImageImportSettings::from_json(&loads(&fits.read_text(table, SETTINGS_COLUMN).ok()?).ok()?)
}

/// The settings a file was converted with, or None when it holds none.
pub fn read_settings(path: &Path) -> Option<ImageImportSettings> {
    settings_in(&FitsFile::open(path).ok()?)
}

/// `round(value, 3)`.
fn rounded(value: f64) -> HeaderValue {
    HeaderValue::Float(format!("{value:.3}").parse().unwrap_or(value))
}

pub fn build_header(spectrum: &ImageSpectrum) -> Header {
    let (settings, quality) = (&spectrum.settings, &spectrum.quality);
    let scale = &settings.colours;
    let text = |v: &str| HeaderValue::Str(v.to_owned());
    let number = HeaderValue::Float;
    let mut h = Header::default();
    h.set("SIMPLE", HeaderValue::Bool(true), "conforms to FITS standard");
    h.set("BITPIX", HeaderValue::Int(-32), "array data type");
    h.set("NAXIS", HeaderValue::Int(2), "number of array dimensions");
    h.set("NAXIS1", HeaderValue::Int(spectrum.data.cols as i64), "");
    h.set("NAXIS2", HeaderValue::Int(spectrum.data.rows as i64), "");
    h.set("EXTEND", HeaderValue::Bool(true), "");
    h.set("CONTENT", text("Radio spectrum read from an image"), "Observation title");
    h.set("OBJECT", text("Sun"), "Observed object");
    if !settings.station.is_empty() {
        h.set("INSTRUME", text(&ascii_text(&settings.station, 60)), "Station or instrument, as typed");
    }
    if let Some(day) = settings.observed_on {
        h.set("DATE-OBS", text(&day.to_string()), "Date observation starts");
    }
    if let Some(start) = spectrum.start_seconds {
        // Rounded up to midnight it would belong to the next day.
        let clock = format_clock(start.min(DAY_SECONDS - 0.001), 3);
        h.set("TIME-OBS", text(&clock), "Time observation starts (UT)");
    }
    h.set("BUNIT", text(&spectrum.unit), "Intensity unit");
    let time = if spectrum.start_seconds.is_some() { "TIME [UT]" } else { "TIME [s]" };
    h.set("CTYPE1", text(time), "Title of axis 1");
    h.set("CRPIX1", HeaderValue::Int(1), "Reference pixel of axis 1");
    h.set("CRVAL1", number(spectrum.start_seconds.unwrap_or(0.0)), "Value on axis 1 [s]");
    h.set("CDELT1", number(quality.seconds_per_column), "Step on axis 1 [s]");
    h.set("CTYPE2", text("Frequency [MHz]"), "Title of axis 2");
    h.set("CRPIX2", HeaderValue::Int(1), "Reference pixel of axis 2");
    h.set("CRVAL2", number(spectrum.freqs[0]), "Value on axis 2 [MHz]");
    h.set("CDELT2", number(-quality.mhz_per_row), "Step on axis 2 [MHz]");
    h.set("FREQMIN", number(spectrum.freqs[spectrum.freqs.len() - 1]), "Minimum frequency [MHz]");
    h.set("FREQMAX", number(spectrum.freqs[0]), "Maximum frequency [MHz]");
    h.set("IMGDATA", HeaderValue::Bool(true), "Read from an image, not from a receiver");
    h.set("IMGFILE", text(&ascii_text(&spectrum.source_name, 66).replace('\'', " ")), "");
    h.set("IMGSHA", text(&ascii_text(&spectrum.source_sha256, 64)), "");
    h.set("IMGSCALE", text(scale.kind.key()), "Colours read from");
    h.set("IMGCMAP", text(&ascii_text(&scale.name, 40)), "Colour scale");
    h.set("IMGCAL", HeaderValue::Bool(scale.calibrated()), "Values of the colour bar were given");
    h.set("IMGTERR", rounded(quality.time_error_px), "Largest error of the time points [pixel]");
    h.set("IMGFERR", rounded(quality.frequency_error_px), "Largest error of the frequency points [pixel]");
    h.set("IMGFILL", rounded(quality.filled), "Covered pixels filled from neighbours [%]");
    h.set("IMGEMPTY", rounded(quality.empty), "Pixels left empty [%]");
    h.set("IMGTOP", rounded(quality.at_top), "Pixels at the strong end of the scale [%]");
    let (low, high) = scale.value_range();
    h.set("IMGMAX", number(high), "Value at the strong end of the scale");
    h.set("IMGSPAN", number(high - low), "Values from one end of the scale to the other");
    write_colours(&mut h, scale);
    h.set("IMGROWS", rounded(quality.rows_per_channel), "Rows for one channel of the image");
    h.set("IMGBANDS", HeaderValue::Int(settings.bands.len() as i64), "Frequency bands joined");
    h.add_history("Converted from an image by e-CALLISTO FITS Analyzer.");
    h.add_history(&format!("The settings are in the extension {SETTINGS_EXTENSION}."));
    h
}

/// Write the spectrum as a FITS file with the axis table e-CALLISTO files have.
pub fn write_image_spectrum(spectrum: &ImageSpectrum, path: &Path) -> Result<(), String> {
    let data: Vec<u8> = spectrum.data.data.iter().flat_map(|v| v.to_be_bytes()).collect();
    let mut out = hdu_bytes(&build_header(spectrum), &data);
    out.extend(axis_table_bytes(&[("TIME", &spectrum.time), ("FREQUENCY", &spectrum.freqs)]));
    // A FITS column holds plain ASCII; JSON writes other signs as numbers.
    let mut settings = String::new();
    for unit in dumps_compact(&spectrum.settings.to_json()).encode_utf16() {
        match char::from_u32(unit.into()).filter(char::is_ascii) {
            Some(c) => settings.push(c),
            None => settings.push_str(&format!("\\u{unit:04x}")),
        }
    }
    out.extend(text_table_bytes(SETTINGS_EXTENSION, SETTINGS_COLUMN, &settings));
    if let Some(folder) = path.parent() {
        std::fs::create_dir_all(folder).map_err(|e| e.to_string())?;
    }
    std::fs::write(path, out).map_err(|e| e.to_string())
}
