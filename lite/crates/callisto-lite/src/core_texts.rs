//! What `callisto-core` says in the windows: progress, notes and errors.
//!
//! The core knows nothing of languages, and its English text also goes into
//! files, reports and logs. So its messages are listed here, and a finished
//! message is matched with the sentence it was made from. A message that is
//! not listed is shown in English; technical detail (HTTP replies, the
//! structure of a file) is left out on purpose.
//!
//! `tests/translations.rs` checks that each is still in the core's source and
//! has its translations. The names in braces are those of the full app where
//! it has the same sentence.

use std::sync::OnceLock;

use crate::i18n::{Value, word};

/// The first match counts, so a sentence that could swallow another one
/// stands after it.
pub const CORE_TEXTS: &[&str] = &[
    // Files that were read from an image
    "This file was read from an image. The conversion to dB belongs to a receiver and cannot be used for it.",
    "Files made from an image cannot be combined with files from a receiver.",
    "These images have different intensity scales, so their files cannot be combined.",
    "The image could not be read: {error}",
    "unknown image format",
    "The image is too large ({width} x {height} pixels).",
    "The image is too small to hold a spectrum.",
    "An axis needs two points at different places.",
    "A logarithmic axis needs values above zero.",
    "The points of an axis need different values.",
    "The values must rise or fall steadily along the axis.",
    "Give the time as HH:MM or HH:MM:SS.",
    "The colour bar is too small.",
    "This image has no palette. Choose another colour scale.",
    "The colour scale needs at least two colours.",
    "Mark the plot area first.",
    "Nothing is left of the data. Check the plot area, the excluded areas and the colours.",
    "Time must increase from left to right.",
    "The plot area is too small.",
    "The frequency axis reaches zero or below. Check its values and the plot area.",
    // Update and Restart
    "The downloaded file is damaged: it does not match the checksum of the release. It was deleted.",
    "The disk image does not contain the app.",
    "The signature of the new app is not valid.",
    // The Analyzer and Type II
    "File start",
    "Burst onset",
    "Custom time",
    "time > 0 s",
    "time after t₀ = {t0:.2f} s",
    "Power-law fitting requires at least two points with {where} and frequency > 0 MHz.",
    "Power-law fitting requires points at two different times.",
    "The current plot has no time samples.",
    "No finite intensity values at {actual_mhz:.3f} MHz.",
    "Measurement points must be finite.",
    "Measurement needs two points with different time values.",
    "Session restored and synced.",
    "Fit: {equation}",
    "Density model: {model}",
    "Fold: {fold}",
    "Avg shock speed: {avg_shock_speed_km_s:.2f} km/s",
    "Avg shock height: {avg_shock_height_rs:.3f} Rs",
    "Type II X: {compression_ratio:.4f}",
    "Type II M_A: {alfven_mach_number:.4f}",
    "Named session: {name} ({index} of {count})",
    "Band-splitting event: {name} ({index} of {count})",
    "The others are kept as saved.",
    "Analysis vectors have mismatched lengths.",
    "Analysis time-axis values do not match max-intensity vector length.",
    "Analysis time channels are outside the time axis of the current dataset.",
    "Saved analysis source shape does not match current dataset shape.",
    "The two bands do not overlap in time, so the lower-band fit was extrapolated.",
    "B versus R has no valid shock heights with this density model and fold.",
    "B versus R could not be fitted.",
    "B versus R leaves out samples: part of the interval has no height in this density model and part of the interval has no valid compression ratio.",
    "B versus R leaves out samples: part of the interval has no height in this density model.",
    "B versus R leaves out samples: part of the interval has no valid compression ratio.",
    "Upper band: {reason}",
    "Lower band: {reason}",
    "Pick at least two points on the upper and the lower band.",
    "Pick at least two points on the upper band.",
    "Pick at least two points on the lower band.",
    "The upper band must lie above the lower band. Check which band the points are on.",
    "The compression ratio X = {ratio} is not below 4, so these two lanes are not a split band.",
    "Choose a session with an Analyzer fit to get V_A and B.",
    // Presets, view configurations, projects and updates
    "Preset name is required",
    "Display range stop time must be later than start time.",
    "Display range frequency bounds must be different.",
    "Unsupported view config version: {version}",
    "View config JSON is empty.",
    "View config JSON is invalid.",
    "View config JSON must contain an object.",
    "Project save cancelled.",
    "Writing project…",
    "Embedded {name}",
    "Project saved.",
    "Missing update download URL.",
    "Missing destination path for update download.",
    // The project report
    "Project report generation was cancelled.",
    "Preparing report layout...",
    "Adding data and processing sections...",
    "Adding analysis sections...",
    "Adding figure: {title}",
    "Adding appendix...",
    "Writing PDF...",
    "Project report complete.",
    // The burst catalog
    "Burst list retrieval cancelled.",
    "Minimum frequency must not exceed maximum frequency.",
    "Start date must not be after end date.",
    "Could not reach the burst catalog: {error}",
    "Could not retrieve burst catalog (HTTP {status}): {url}",
    "Reading published burst catalog years…",
    "The burst catalog index contains no recognized year directories.",
    "Reading {year} burst catalog index…",
    "No published burst catalog for {year} month(s): {months}.",
    "No published burst catalog for year(s): {years}.",
    "The source reports no regular burst lists for 2012–2019; November 2014 has a separate unclassified CELESTINA detection list.",
    "Loading {name}…",
    "Published catalog is unavailable: {url}",
    "{name}: skipped {count} invalid record(s), at line(s) {lines}.",
    "{name}: {count} record(s) have dates outside the file's stated period; source dates were preserved.",
    "{name}: unclassified CELESTINA detections with at least {count} coincident stations; overlapping higher-threshold lists are omitted.",
    "Loaded {name}",
    "The burst end time must be at or after its start time.",
    "Select at least one station to find FITS files.",
    "Burst padding must not be negative.",
    "Reading {source_label} for {observation_date:%Y-%m-%d}...",
    "Checked {index} of {count} archive days.",
    "Unable to read the {server} FITS archive for the selected burst.",
    "No overlapping archive files found for: {stations}.",
    // Downloads
    "Using cached {file_name}...",
    "Using cached {name}",
    "Using local files for {name}",
    "Downloading selected FITS files...",
    "Downloading and preparing selected FITS files...",
    "Downloading {name}",
    "Downloaded {name}",
    "End time must be after start time.",
    "Focus {focus_code} — {count} file ({span})",
    "Focus {focus_code} — {count} files ({span})",
    "the selected dates",
    "{server} FITS server is not responding: {error}",
    "Could not read {server} for the selected window.\n\n{details}",
    "Combined (time)",
    "Combined (frequency)",
    "Combined (time + frequency)",
    "Combined",
    "{files}  —  {notes} (use Import for full control)",
    "frequency gap filled ({gap_fill}); overlap resolved ({overlap_policy})",
    "frequency gap filled ({gap_fill})",
    "overlap resolved ({overlap_policy})",
    "{count} files: {names}",
    "Select at least one FITS file to preview.",
    "Preparing selected FITS files for comparison...",
    "Preparing selected FITS files...",
    "Preparing {filename} ({index}/{count})...",
    "Prepared {index} of {count} FITS files.",
    "None of the selected files could be prepared.\n\n{details}",
    "Building preview...",
    "No preview could be produced.\n\n{details}",
    "Preview ready.",
    "Opening selected FITS files for comparison...",
    "Local FITS file does not exist: {path}",
    "No files were received from the downloader.",
    "Failed to prepare one or more FITS files:\n{error}",
    "Prepared {count} file(s), {cached_count} from cache.",
    "Could not load FITS file:\n{error}",
    "Checking file compatibility...",
    "Combining files (time mode)...",
    "Combining files (frequency mode)...",
    "Combining files (time + frequency mode)...",
    "An error occurred while combining files:\n{error}",
    "No files were received for comparison.",
    "Failed to prepare selected FITS files for comparison:\n{error}",
    "Could not download Learmonth archive data: {error}",
    "No Learmonth archive data were found for {date}.",
    "Learmonth archive request failed with HTTP {status}.",
    "Learmonth archive download completed without writing data.",
    // Combining and comparing files
    "Select consecutive time segments, matching frequency bands, or a complete timestamp × focus-code grid.",
    "Select at least two FITS files to combine.",
    "Invalid CALLISTO filename format: {name}",
    "All files in one combined dataset must come from the same station; found: {stations}.",
    "Duplicate focus code '{focus_code}' at {time}: {first} and {second}.",
    "Frequency combine requires at least two distinct focus codes at one timestamp.",
    "Incomplete time/frequency grid at {time} ({details}).",
    "Non-consecutive observation timestamps: {first} to {second} is {seconds} seconds; expected {range} seconds.",
    "The selected FITS files cannot be combined.",
    "The selected files are not time-combinable.",
    "Need at least two time segments to combine.",
    "Need at least 2 files to combine frequencies.",
    "Frequency bands overlap or interleave; selected overlap policy rejects overlap.",
    "Frequency combine requires the same station, date, and timestamp.",
    "Frequency combine requires distinct focus codes.",
    "Time arrays do not match; cannot frequency-combine.",
    "The selected files are not time-and-frequency combinable.",
    "Missing TIME-OBS; UT alignment unavailable for this file.",
    "Frequency-combined view contains {count} gap row(s).",
    "UT alignment unavailable because one or more files are missing TIME-OBS.",
    // The full-day spectrum
    "Spectral overview generation was cancelled.",
    "At least one FITS source is required.",
    "Spectral overview sources must share one station, UTC date, and focus code.",
    "Inspecting FITS frequency grids...",
    "No readable FITS sources were available for the overview.",
    "Building day-wide median for frequency configuration {index}/{count}...",
    "No valid FITS data remained after processing.",
    // The timeline
    "No source files to describe.",
    "A timeline must come from one station; found: {stations}.",
    "Every observation in a timeline must cover the same focus codes; {time} does not.",
    "Could not reach the archive ({server}): {error}",
    "No {station} data after {time} in the {server} archive.",
    "No {station} data before {time} in the {server} archive.",
    "{station} at {time} is missing focus code(s) {focus_codes}; the combined set cannot be extended.",
    "No consecutive {station} observation after {time}.",
    "No consecutive {station} observation before {time}.",
    "A single-observation dataset cannot be trimmed further.",
];

/// A sentence cut at its values: the text before, between and after them.
struct Pattern {
    template: &'static str,
    texts: Vec<&'static str>,
    names: Vec<&'static str>,
}

impl Pattern {
    fn new(template: &'static str) -> Self {
        let (mut texts, mut names, mut rest) = (Vec::new(), Vec::new(), template);
        while let Some((before, after)) = rest.split_once('{') {
            let (field, after) = after.split_once('}').expect("a closed brace");
            texts.push(before);
            names.push(field.split(':').next().unwrap_or(field));
            rest = after;
        }
        texts.push(rest);
        Pattern { template, texts, names }
    }

    /// The values that make `text`, none of them empty.
    fn values<'t>(&self, text: &'t str) -> Option<Vec<&'t str>> {
        let mut values = Vec::with_capacity(self.names.len());
        take(text.strip_prefix(self.texts[0])?, &self.texts[1..], &mut values).then_some(values)
    }
}

/// Splits `text` at `texts`, each value as short as it can be.
fn take<'t>(text: &'t str, texts: &[&str], values: &mut Vec<&'t str>) -> bool {
    let Some((next, others)) = texts.split_first() else { return text.is_empty() };
    if others.is_empty() {
        let value = text.strip_suffix(next).filter(|v| !v.is_empty());
        values.extend(value);
        return value.is_some();
    }
    for (at, _) in text.match_indices(next) {
        if at == 0 {
            continue;
        }
        values.push(&text[..at]);
        if take(&text[at + next.len()..], others, values) {
            return true;
        }
        values.pop();
    }
    false
}

/// The sentence `text` was made from, and its values. A value can be text of
/// the app too, such as the reason in "Upper band: {reason}".
pub fn matched(text: &str) -> Option<(&'static str, Vec<(&'static str, Value)>)> {
    static PATTERNS: OnceLock<Vec<Pattern>> = OnceLock::new();
    PATTERNS
        .get_or_init(|| CORE_TEXTS.iter().filter(|t| t.contains('{')).map(|t| Pattern::new(t)).collect())
        .iter()
        .find_map(|p| Some((p, p.values(text)?)))
        .map(|(p, values)| (p.template, p.names.iter().copied().zip(values.into_iter().map(word)).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn found(text: &str) -> Option<(&'static str, Vec<String>)> {
        matched(text).map(|(template, values)| {
            let text = |v: Value| match v {
                Value::Plain(s) | Value::Text(s) => s,
            };
            (template, values.into_iter().map(|(_, v)| text(v)).collect())
        })
    }

    #[test]
    fn finds_the_sentence_and_its_values() {
        assert_eq!(
            found("Preparing BIR_20260101_120000_01.fit.gz (3/12)..."),
            Some((
                "Preparing {filename} ({index}/{count})...",
                vec!["BIR_20260101_120000_01.fit.gz".into(), "3".into(), "12".into()]
            ))
        );
        assert_eq!(found("Using cached a.fit..."), Some(("Using cached {file_name}...", vec!["a.fit".into()])));
        assert_eq!(
            found("Could not read Astrodoncel for the selected window.\n\na\nb"),
            Some((
                "Could not read {server} for the selected window.\n\n{details}",
                vec!["Astrodoncel".into(), "a\nb".into()]
            ))
        );
        assert_eq!(
            found("ONE_2026 (x) (2/3)... at 12:00 is missing focus code(s) 59; the combined set cannot be extended.")
                .map(|(t, v)| (t, v.len())),
            Some((
                "{station} at {time} is missing focus code(s) {focus_codes}; the combined set cannot be extended.",
                3
            ))
        );
    }

    #[test]
    fn leaves_other_text_alone() {
        for text in ["", "BIR_20260101_120000_01.fit.gz", "Downloading ", "Fold: ", "Loaded", "Learmonth"] {
            assert_eq!(found(text), None, "{text:?}");
        }
    }
}
