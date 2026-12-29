//! What the analysis windows say about points on a spectrum that was read from
//! an image (`src/ui/radio/image_notes.py`).

use std::sync::Arc;

use callisto_core::radio::image_picks::ImagePicks;

use crate::i18n::text;

/// How far points on the open spectrum can be trusted; None for any other file.
pub type Picks = Option<Arc<ImagePicks>>;

/// What to keep in mind about these points, in English. A lane is its times in
/// s and frequencies in MHz.
pub fn image_point_notes(picks: &Picks, lanes: &[&[(f64, f64)]]) -> Vec<String> {
    let Some(picks) = picks else { return Vec::new() };
    let mut notes = Vec::new();
    let total: usize = lanes.iter().map(|lane| lane.len()).sum();
    let clipped: usize = lanes.iter().map(|lane| picks.near_clipped(lane)).sum();
    if clipped > 0 {
        notes.push(text!(
            "{count} of {total} points lie where the image is clipped. Their true peak is unknown, and shock speeds can be 10% off or more.",
            count = clipped,
            total
        ));
    }
    if lanes.iter().any(|lane| picks.is_fast(lane)) {
        let count = lanes.iter().map(|lane| picks.columns(lane)).max().unwrap_or(0);
        notes.push(text!(
            "The points cover only {count} columns of the image, as in a Type III burst. The drift rate is approximate.",
            count
        ));
    }
    notes
}
