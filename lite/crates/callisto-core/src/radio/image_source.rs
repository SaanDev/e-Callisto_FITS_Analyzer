//! What the header of a file made from an image says about it
//! (`image_spectrum.py`, `describe_image_source`). Such a file opens with the
//! unit and the colours of the image, without dB, and is never joined to
//! receiver data.

use super::array::Array2;
use super::artemis;
use super::frequency_axis::format_g;
use super::image_spectrum::convert::END_OF_SCALE;
use super::image_spectrum::file::read_colours;
use crate::fits::{Header, HeaderValue};

pub const RELATIVE_UNIT: &str = "Relative";
/// `IMAGE_HAS_NO_DB`.
pub const IMAGE_HAS_NO_DB: &str =
    "This file was read from an image. The conversion to dB belongs to a receiver and cannot be used for it.";

#[derive(Clone, Debug, Default, PartialEq)]
pub struct ImageSource {
    pub file_name: String,
    pub sha256: String,
    /// The colour bar's own unit, or `Relative` without typed values.
    pub unit: String,
    pub calibrated: bool,
    pub colour_scale: String,
    pub seconds_per_column: f64,
    pub time_error_px: f64,
    pub frequency_error_px: f64,
    /// Shares of the picture in percent.
    pub filled: f64,
    pub empty: f64,
    pub at_top: f64,
    /// Value at the strong end of the colour scale, and its length; None for processed values.
    pub strong_value: Option<f64>,
    pub scale_span: Option<f64>,
    /// The lowest value at which one of several joined images was cut off; None for `strong_value`.
    pub clip_value: Option<f64>,
    pub rows_per_channel: f64,
    /// The colours of the picture, from the lowest value to the highest.
    pub colours: Vec<[u8; 3]>,
}

impl ImageSource {
    /// The values at the two ends of the colours; None for processed values.
    pub fn value_range(&self) -> Option<(f64, f64)> {
        let span = self.scale_span.filter(|span| *span != 0.0)?;
        self.strong_value.map(|strong| (strong - span, strong))
    }

    /// Where the picture was at the end of its colours, so that the true value may be higher.
    ///
    /// `data` are the values of the file, before any background is taken off.
    /// Single samples are left out (a binary opening with 3 x 3 samples): the
    /// strongest one of an unclipped plot is at the end of the scale too.
    pub fn clipped(&self, data: &Array2) -> Vec<bool> {
        let (rows, cols) = data.shape();
        let Some((low, high)) = self.value_range() else { return vec![false; rows * cols] };
        let limit = self.clip_value.unwrap_or(high) - END_OF_SCALE * 1.01 * (high - low);
        let strong: Vec<bool> = data.data.iter().map(|v| f64::from(*v) >= limit).collect();
        let mut out = vec![false; rows * cols];
        if !strong.contains(&true) {
            return out;
        }
        for row in 1..rows.saturating_sub(1) {
            for col in 1..cols.saturating_sub(1) {
                let block = || (row - 1..row + 2).flat_map(|r| (col - 1..col + 2).map(move |c| r * cols + c));
                if strong[row * cols + col] && block().all(|at| strong[at]) {
                    block().for_each(|at| out[at] = true);
                }
            }
        }
        out
    }

    pub fn summary(&self) -> String {
        let kind = if self.calibrated {
            format!("intensity in {} from the colour bar", self.unit)
        } else {
            "relative intensity".to_owned()
        };
        format!("Read from the image {} ({kind})", self.file_name)
    }

    /// Label and text of what a report should say, in English.
    pub fn details(&self) -> Vec<(&'static str, String)> {
        let unit = if self.calibrated { self.unit.clone() } else { format!("{RELATIVE_UNIT} (not calibrated)") };
        let error = format!("{:.2} px in time, {:.2} px in frequency", self.time_error_px, self.frequency_error_px);
        let mut rows = vec![
            ("Image file", self.file_name.clone()),
            ("Image SHA-256", self.sha256.clone()),
            ("Colour scale", self.colour_scale.clone()),
            ("Intensity unit", unit),
            ("Time per pixel", format!("{} s", format_g(self.seconds_per_column, 3))),
            ("Axis error", error),
            ("Filled from neighbours", format!("{:.2}%", self.filled)),
            ("Left empty", format!("{:.2}%", self.empty)),
            ("At the strong end of the scale", format!("{:.2}%", self.at_top)),
        ];
        rows.retain(|(_, text)| !text.is_empty());
        rows
    }
}

pub fn is_image_header(h: &Header) -> bool {
    h.get_bool("IMGDATA") == Some(true)
}

/// The image behind a converted file, or None for any other file.
pub fn describe_image_source(h: &Header) -> Option<ImageSource> {
    if !is_image_header(h) {
        return None;
    }
    let text = |key: &str| h.get_str(key).unwrap_or_default();
    let or = |text: String, other: &str| if text.is_empty() { other.to_owned() } else { text };
    let number = |key: &str| h.get_f64(key).unwrap_or(0.0);
    let calibrated = h.get_bool("IMGCAL") == Some(true);
    Some(ImageSource {
        // A name longer than its card goes on in CONTINUE cards, after an `&`.
        file_name: or(text("IMGFILE").trim_end_matches('&').to_owned(), "image"),
        sha256: text("IMGSHA").trim_end_matches('&').to_owned(),
        unit: if calibrated { or(text("BUNIT"), "Value") } else { RELATIVE_UNIT.to_owned() },
        calibrated,
        colour_scale: text("IMGCMAP"),
        seconds_per_column: number("CDELT1"),
        time_error_px: number("IMGTERR"),
        frequency_error_px: number("IMGFERR"),
        filled: number("IMGFILL"),
        empty: number("IMGEMPTY"),
        at_top: number("IMGTOP"),
        strong_value: h.get_f64("IMGMAX"),
        scale_span: h.get_f64("IMGSPAN"),
        clip_value: h.get_f64("IMGCLIP"),
        rows_per_channel: number("IMGROWS").max(1.0),
        colours: read_colours(h),
    })
}

/// For a file with processed values, where the end of the colour scale means nothing any more.
pub fn forget_clipping(h: &mut Header) {
    h.cards.retain(|card| !matches!(card.key.trim(), "IMGMAX" | "IMGSPAN" | "IMGCLIP"));
}

/// `linear_unit_for_header`.
pub fn linear_unit_for_header(h: &Header) -> String {
    describe_image_source(h).map_or_else(|| artemis::display_units(h).0.to_owned(), |image| image.unit)
}

/// `check_sources_match`: intensities that do not mean the same are not joined.
pub fn check_sources_match<'a>(headers: impl IntoIterator<Item = &'a Header>) -> Result<(), &'static str> {
    let images: Vec<Option<ImageSource>> = headers.into_iter().map(describe_image_source).collect();
    let Some(first) = images.iter().flatten().next() else { return Ok(()) };
    if images.iter().any(Option::is_none) {
        return Err("Files made from an image cannot be combined with files from a receiver.");
    }
    if images.iter().flatten().any(|i| (&i.unit, &i.colour_scale) != (&first.unit, &first.colour_scale)) {
        return Err("These images have different intensity scales, so their files cannot be combined.");
    }
    Ok(())
}

/// `describe_combined_images`: the header of a joined file names all of its
/// images, their worst figures, and the range and the lowest limit of their colours.
pub fn describe_combined_images(header: &mut Header, headers: &[&Header]) {
    let images: Vec<&Header> = headers.iter().copied().filter(|h| is_image_header(h)).collect();
    if images.len() < 2 {
        return;
    }
    let names: Vec<String> = images.iter().filter_map(|h| describe_image_source(h)).map(|i| i.file_name).collect();
    let mut names = names.join("; ").replace('\'', " ");
    // A card holds 68 characters. The checksums of several images do not fit into one.
    if names.chars().count() > 68 {
        names = names.chars().take(65).collect::<String>() + "...";
    }
    header.set_value("IMGFILE", HeaderValue::Str(names));
    header.cards.retain(|c| c.key.trim() != "IMGSHA");
    let figures = |key: &str| images.iter().map(|h| h.get_f64(key).unwrap_or(0.0)).collect::<Vec<f64>>();
    for key in ["IMGTERR", "IMGFERR"] {
        header.set_value(key, HeaderValue::Float(figures(key).into_iter().fold(0.0, f64::max)));
    }
    for key in ["IMGFILL", "IMGEMPTY", "IMGTOP"] {
        let mean = figures(key).iter().sum::<f64>() / images.len() as f64;
        header.set_value(key, HeaderValue::Float((mean * 1000.0).round() / 1000.0));
    }
    let limits: Option<Vec<(f64, f64, f64)>> = images
        .iter()
        .map(|h| {
            let (strong, span) = (h.get_f64("IMGMAX")?, h.get_f64("IMGSPAN").filter(|s| *s > 0.0)?);
            Some((strong - span, strong, h.get_f64("IMGCLIP").unwrap_or(strong)))
        })
        .collect();
    let Some(limits) = limits else { return };
    let low = limits.iter().map(|l| l.0).fold(f64::INFINITY, f64::min);
    let high = limits.iter().map(|l| l.1).fold(f64::NEG_INFINITY, f64::max);
    let clip = limits.iter().map(|l| l.2).fold(f64::INFINITY, f64::min);
    header.set_value("IMGMAX", HeaderValue::Float(high));
    header.set_value("IMGSPAN", HeaderValue::Float(high - low));
    if clip < high {
        header.set("IMGCLIP", HeaderValue::Float(clip), "Lowest value at which an image was cut off");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn image(calibrated: bool, unit: &str) -> Header {
        let mut h = Header::default();
        h.set("ORIGIN", HeaderValue::Str("ARTEMIS plot".into()), "");
        h.set("IMGDATA", HeaderValue::Bool(true), "");
        h.set("IMGFILE", HeaderValue::Str("plot.gif".into()), "");
        h.set("IMGCAL", HeaderValue::Bool(calibrated), "");
        h.set("BUNIT", HeaderValue::Str(unit.into()), "");
        h
    }

    #[test]
    fn the_unit_is_the_images_own() {
        let calibrated = describe_image_source(&image(true, "sfu")).unwrap();
        assert_eq!((calibrated.file_name.as_str(), calibrated.unit.as_str()), ("plot.gif", "sfu"));
        assert_eq!(linear_unit_for_header(&image(false, "")), "Relative");
        assert_eq!(linear_unit_for_header(&Header::default()), "Digits");
        assert!(describe_image_source(&Header::default()).is_none());
    }

    #[test]
    fn only_images_of_one_scale_are_joined() {
        let (sfu, relative, receiver) = (image(true, "sfu"), image(false, ""), Header::default());
        assert!(check_sources_match([&receiver, &receiver]).is_ok());
        assert!(check_sources_match([&sfu, &sfu]).is_ok());
        assert!(check_sources_match([&sfu, &receiver]).unwrap_err().contains("receiver"));
        assert!(check_sources_match([&sfu, &relative]).unwrap_err().contains("different intensity scales"));
    }

    #[test]
    fn a_joined_file_keeps_the_range_and_the_lowest_limit() {
        let with = |strong: f64, span: f64| {
            let mut h = image(true, "dB");
            h.set("IMGSHA", HeaderValue::Str("ab".into()), "");
            h.set("IMGMAX", HeaderValue::Float(strong), "");
            h.set("IMGSPAN", HeaderValue::Float(span), "");
            h
        };
        let (first, second) = (with(10.0, 12.0), with(20.0, 20.0));
        let mut joined = first.clone();
        describe_combined_images(&mut joined, &[&first, &second]);
        assert_eq!(joined.get_str("IMGFILE").as_deref(), Some("plot.gif; plot.gif"));
        assert!(!joined.contains("IMGSHA"));
        let number = |h: &Header, key: &str| h.get_f64(key);
        assert_eq!((number(&joined, "IMGMAX"), number(&joined, "IMGSPAN")), (Some(20.0), Some(22.0)));
        assert_eq!(number(&joined, "IMGCLIP"), Some(10.0));

        let mut same = first.clone();
        describe_combined_images(&mut same, &[&first, &first]);
        assert_eq!((number(&same, "IMGMAX"), number(&same, "IMGCLIP")), (Some(10.0), None));

        let mut many = first.clone();
        describe_combined_images(&mut many, &[&first; 12]);
        assert!(many.get_str("IMGFILE").unwrap().ends_with("..."));
        assert!(many.to_text().lines().all(|line| line.len() == 80));
        assert_eq!(Header::from_text(&many.to_text()).get_str("IMGFILE"), many.get_str("IMGFILE"));

        let mut receiver = Header::default();
        describe_combined_images(&mut receiver, &[&Header::default(), &Header::default()]);
        assert!(receiver.cards.is_empty());
    }
}
