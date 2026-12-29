//! What the name of a picture says, and the name of the file made from it.

use chrono::{NaiveDate, NaiveDateTime, Timelike};
use icu_normalizer::DecomposingNormalizerBorrowed;
use icu_normalizer::properties::CanonicalCombiningClassMapBorrowed;

use super::axes::format_clock;
use super::convert::ImageImportSettings;
use super::picture::{SourceImage, is_image_path};
use super::plot_area::{PlotArea, Ticks};
use crate::radio::naming::{basename, parse_archive_filename};

#[derive(Clone, Debug, Default, PartialEq)]
pub struct NameHints {
    pub station: String,
    pub focus_code: String,
    pub observed_at: Option<NaiveDateTime>,
    pub observed_on: Option<NaiveDate>,
}

/// Station and date from a file name such as `BIR_20110607_063000_59.fit.gz.png`.
pub fn hints_from_name(name: &str) -> NameHints {
    let name = basename(name);
    let stem = if is_image_path(name) { name.rsplit_once('.').map_or(name, |(stem, _)| stem) } else { name };
    if let Ok((station, observed, focus)) = parse_archive_filename(stem) {
        // A picture saved by this program goes on with "62.fit.gz-Background Subtracted".
        let focus_code = focus.chars().take_while(char::is_ascii_alphanumeric).collect();
        return NameHints { station, focus_code, observed_at: Some(observed), observed_on: Some(observed.date()) };
    }
    NameHints { observed_on: date_in(stem), ..NameHints::default() }
}

/// The first `YYYYMMDD`, `YYYY-MM-DD` or `YYYY_MM_DD` that is a date and not a part of a longer number.
fn date_in(text: &str) -> Option<NaiveDate> {
    let bytes = text.as_bytes();
    let digits = |at: usize, count: usize| -> Option<u32> {
        let part = bytes.get(at..at + count)?;
        part.iter().all(u8::is_ascii_digit).then(|| part.iter().fold(0, |n, b| n * 10 + u32::from(b - b'0')))
    };
    let after = |at: usize| at + usize::from(matches!(bytes.get(at), Some(b'-' | b'_')));
    let mut at = 0;
    while at < bytes.len() {
        let begins = at == 0 || !bytes[at - 1].is_ascii_digit();
        let found = || {
            let year = digits(at, 4).filter(|year| begins && matches!(year / 100, 19 | 20))?;
            let month_at = after(at + 4);
            let month = digits(month_at, 2)?;
            let day_at = after(month_at + 2);
            let day = digits(day_at, 2)?;
            let ends = !bytes.get(day_at + 2).is_some_and(u8::is_ascii_digit);
            ends.then_some((year, month, day, day_at + 2))
        };
        match found() {
            Some((year, month, day, end)) => match NaiveDate::from_ymd_opt(year as i32, month, day) {
                Some(date) => return Some(date),
                None => at = end,
            },
            None => at += 1,
        }
    }
    None
}

/// Sizes of the 15-minute quicklooks in the e-CALLISTO archive, up to 2021 and since.
const QUICKLOOK_SIZES: [(usize, usize); 2] = [(1618, 1000), (2047, 1067)];

/// Values of the first and the last tick, for a picture from the e-CALLISTO archive.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct QuicklookGuess {
    pub times: (f64, f64),
    /// Uppermost and lowest label of the colour bar in dB, when the picture has one.
    pub bar: Option<(f64, f64)>,
}

/// What the labels of an archive quicklook say, from its file name and its known layout.
///
/// The labels are not read, so the user still has to compare them. Plots of
/// other lengths have other tick steps and are left alone.
pub fn guess_quicklook(image: &SourceImage, area: PlotArea, time: &Ticks, bar: &Ticks) -> Option<QuicklookGuess> {
    let observed = hints_from_name(&image.name).observed_at?;
    let ticks = &time.major;
    if !QUICKLOOK_SIZES.contains(&(image.width, image.height)) || ticks.len() < 2 {
        return None;
    }
    let steps = ticks.len() as f64 - 1.0;
    let spacing = (ticks[ticks.len() - 1] - ticks[0]) / steps;
    let minutes = 15.0 * spacing / area.data.width().max(1) as f64;
    let whole = minutes.round_ties_even();
    if whole < 1.0 || (minutes - whole).abs() > 0.05 {
        return None;
    }
    let first = (ticks[0] - area.data.x0 as f64) / spacing * whole;
    if (first - first.round_ties_even()).abs() > 0.1 {
        return None;
    }
    // The labels leave out the seconds of the start time.
    let minute = f64::from(observed.minute()) + first.round_ties_even();
    let start = 3600.0 * f64::from(observed.hour()) + 60.0 * minute;
    Some(QuicklookGuess {
        times: (start, start + 60.0 * whole * steps),
        bar: (bar.major.len() == 9).then_some((14.0, -2.0)),
    })
}

/// Runs of characters that `keep` refuses, each replaced by `with`.
fn replace_runs(text: &str, with: char, keep: impl Fn(char) -> bool) -> String {
    let mut out = String::new();
    let mut inside = false;
    for c in text.chars() {
        if keep(c) {
            out.push(c);
        } else if !inside {
            out.push(with);
        }
        inside = !keep(c);
    }
    out
}

/// `STATION_YYYYMMDD_HHMMSS_img.fit`, or the image's own name without a date.
pub fn suggested_fit_name(settings: &ImageImportSettings, start_seconds: Option<f64>, image_name: &str) -> String {
    let (Some(day), Some(start)) = (settings.observed_on, start_seconds) else {
        let name = basename(image_name);
        let mut stem = name.rsplit_once('.').map_or(name, |(stem, _)| if stem.is_empty() { name } else { stem });
        while let Some(shorter) = [".fits", ".fit", ".gz"].iter().find_map(|suffix| {
            let end = stem.len().checked_sub(suffix.len())?;
            stem.get(end..)?.eq_ignore_ascii_case(suffix).then(|| &stem[..end])
        }) {
            stem = shorter;
        }
        let stem = replace_runs(stem, '_', |c| c >= ' ' && !"<>:\"/\\|?*".contains(c));
        let stem = stem.trim_matches([' ', '.']);
        return format!("{}_img.fit", if stem.is_empty() { "image" } else { stem });
    };
    let station =
        replace_runs(&ascii_text(&settings.station, usize::MAX), '-', |c| c.is_ascii_alphanumeric() || c == '-');
    let station = station.trim_matches('-');
    let mut code = ascii_text(&settings.focus_code, usize::MAX);
    code.retain(|c| c.is_ascii_alphanumeric());
    format!(
        "{}_{}_{}_img{code}.fit",
        if station.is_empty() { "IMAGE" } else { station },
        day.format("%Y%m%d"),
        format_clock(start.floor(), 0).replace(':', ""),
    )
}

/// FITS headers hold plain ASCII only. Letters lose their accents, and a micro sign becomes `u`.
pub fn ascii_text(value: &str, limit: usize) -> String {
    let combining = CanonicalCombiningClassMapBorrowed::new();
    let mut out = String::new();
    for c in DecomposingNormalizerBorrowed::new_nfkd().normalize(value).chars() {
        match c {
            // Signs that have no simpler form of their own.
            'μ' => out.push('u'),
            '\u{2212}' | '\u{2013}' => out.push('-'),
            '°' => out.push_str("deg"),
            'ß' => out.push_str("ss"),
            'ø' => out.push('o'),
            'Ø' => out.push('O'),
            ' '..='~' => out.push(c),
            c if c.is_ascii() => out.push(' '),
            c if combining.get_u8(c) != 0 => {}
            _ => out.push('?'),
        }
    }
    out.trim().chars().take(limit).collect::<String>().trim_end().to_owned()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_name_gives_the_station_and_the_date() {
        let hints = hints_from_name("C:/x/BIR_20110607_063000_59.fit.gz.png");
        assert_eq!((hints.station.as_str(), hints.focus_code.as_str()), ("BIR", "59"));
        assert_eq!(hints.observed_at.unwrap().to_string(), "2011-06-07 06:30:00");
        let saved = hints_from_name("Australia-ASSA_20261224_041500_62.fit.gz-Background Subtracted.png");
        assert_eq!(saved.focus_code, "62");

        let day = |name: &str| hints_from_name(name).observed_on.map(|d| d.to_string());
        assert_eq!(day("20000706spectrograph.gif").as_deref(), Some("2000-07-06"));
        assert_eq!(day("event 2003-10_28 b.png").as_deref(), Some("2003-10-28"));
        assert_eq!(day("20031340_20031028.png").as_deref(), Some("2003-10-28"));
        assert_eq!((day("120031028.png"), day("2003102.png"), day("plot.png")), (None, None, None));
    }

    #[test]
    fn a_file_is_named_after_station_and_start() {
        let mut settings =
            ImageImportSettings { station: "Zürich / 7m".into(), focus_code: "0 1".into(), ..Default::default() };
        assert_eq!(suggested_fit_name(&settings, Some(1.0), "a:b?.fit.gz.png"), "a_b__img.fit");
        assert_eq!(suggested_fit_name(&settings, None, ".png"), "png_img.fit");
        settings.observed_on = NaiveDate::from_ymd_opt(2011, 6, 7);
        assert_eq!(suggested_fit_name(&settings, Some(22530.9), "x.png"), "Zurich-7m_20110607_061530_img01.fit");
        assert_eq!(suggested_fit_name(&settings, None, "x.png"), "x_img.fit");
    }

    #[test]
    fn headers_get_plain_letters() {
        assert_eq!(ascii_text(" µJy/Å−1 é°\n\u{65e5} ", 99), "uJy/A-1 edeg ?");
        assert_eq!(ascii_text("ab cd", 3), "ab");
    }
}
