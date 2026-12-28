//! Files the full app made from an image of a spectrum (`image_spectrum.py`,
//! `describe_image_source`). Lite has no import window, but such a file opens
//! with the unit of the image, without dB, and never joined to receiver data.

use super::artemis;
use crate::fits::Header;

pub const RELATIVE_UNIT: &str = "Relative";
/// `IMAGE_HAS_NO_DB`.
pub const IMAGE_HAS_NO_DB: &str =
    "This file was read from an image. The conversion to dB belongs to a receiver and cannot be used for it.";

#[derive(Clone, Debug, PartialEq)]
pub struct ImageSource {
    pub file_name: String,
    /// The colour bar's own unit, or `Relative` without typed values.
    pub unit: String,
    pub colour_scale: String,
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
    let calibrated = h.get_bool("IMGCAL") == Some(true);
    Some(ImageSource {
        // A name longer than its card goes on in CONTINUE cards, after an `&`.
        file_name: or(text("IMGFILE").trim_end_matches('&').to_owned(), "image"),
        unit: if calibrated { or(text("BUNIT"), "Value") } else { RELATIVE_UNIT.to_owned() },
        colour_scale: text("IMGCMAP"),
    })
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::fits::HeaderValue;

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
}
