//! Points picked on a spectrum that was read from an image
//! (`src/backend/radio/image_picks.py`).
//!
//! Where the picture is at the end of its colours the true peak is unknown;
//! the rows are pixels, several to a channel; and a burst that crosses only a
//! few columns has no accurate drift rate. The numbers behind these rules come
//! from comparing pictures of the e-CALLISTO archive with their own FITS files.

use super::array::Array2;
use super::image_source::ImageSource;

/// Below this many columns the drift rate depends on single pixels, as for Type III bursts.
pub const FAST_BURST_COLUMNS: usize = 60;
const NEAR_CHANNELS: usize = 4;

/// What a point on this spectrum is worth.
#[derive(Clone, Debug, PartialEq)]
pub struct ImagePicks {
    seconds_per_column: f64,
    rows_per_channel: f64,
    freqs: Vec<f64>,
    times: Vec<f64>,
    clipped: Vec<bool>,
    any_clipped: bool,
}

fn nearest(values: &[f64], wanted: f64) -> usize {
    let mut best = (0, f64::INFINITY);
    for (i, value) in values.iter().enumerate() {
        let apart = (value - wanted).abs();
        if apart < best.1 {
            best = (i, apart);
        }
    }
    best.0
}

impl ImagePicks {
    /// `raw` are the values of the file.
    pub fn new(source: &ImageSource, raw: &Array2, freqs: &[f64], times: &[f64]) -> Self {
        let mut clipped = source.clipped(raw);
        if raw.shape() != (freqs.len(), times.len()) {
            clipped = vec![false; freqs.len() * times.len()];
        }
        ImagePicks {
            seconds_per_column: source.seconds_per_column,
            rows_per_channel: source.rows_per_channel,
            freqs: freqs.to_vec(),
            times: times.to_vec(),
            any_clipped: clipped.contains(&true),
            clipped,
        }
    }

    /// The rows of the picture that this many channels cover.
    pub fn rows(&self, channels: usize) -> usize {
        channels.max((channels as f64 * self.rows_per_channel).round_ties_even() as usize)
    }

    /// How many of the points (time, frequency) the picture is clipped at, within a few channels.
    pub fn near_clipped(&self, points: &[(f64, f64)]) -> usize {
        if !self.any_clipped {
            return 0;
        }
        let reach = self.rows(NEAR_CHANNELS);
        points
            .iter()
            .filter(|(time, freq)| {
                if !time.is_finite() || !freq.is_finite() {
                    return false;
                }
                let (col, row) = (nearest(&self.times, *time), nearest(&self.freqs, *freq));
                (row.saturating_sub(reach)..(row + reach + 1).min(self.freqs.len()))
                    .any(|r| self.clipped[r * self.times.len() + col])
            })
            .count()
    }

    /// How many columns of the picture the points span.
    pub fn columns(&self, points: &[(f64, f64)]) -> usize {
        let times: Vec<f64> = points.iter().map(|p| p.0).filter(|t| t.is_finite()).collect();
        if times.len() < 2 || self.seconds_per_column <= 0.0 {
            return 0;
        }
        let first = times.iter().copied().fold(f64::INFINITY, f64::min);
        let last = times.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        ((last - first) / self.seconds_per_column).round_ties_even() as usize + 1
    }

    pub fn is_fast(&self, points: &[(f64, f64)]) -> bool {
        (1..FAST_BURST_COLUMNS).contains(&self.columns(points))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 40 rows at 1 MHz, 100 columns at 0.5 s, clipped at 30-34 MHz from 20 s to 30 s.
    fn picks(rows_per_channel: f64) -> ImagePicks {
        let freqs: Vec<f64> = (0..40).map(|i| 60.0 - i as f64).collect();
        let times: Vec<f64> = (0..100).map(|i| i as f64 * 0.5).collect();
        let mut data = Array2::filled(40, 100, 20.0);
        for row in 26..31 {
            data.row_mut(row)[40..61].fill(255.0);
        }
        data.row_mut(3)[7] = 255.0;
        let source = ImageSource {
            strong_value: Some(255.0),
            scale_span: Some(255.0),
            seconds_per_column: 0.5,
            rows_per_channel,
            ..ImageSource::default()
        };
        ImagePicks::new(&source, &data, &freqs, &times)
    }

    #[test]
    fn points_near_a_clipped_lane_are_counted() {
        let one = picks(1.0);
        assert_eq!(one.near_clipped(&[(25.0, 32.0), (25.0, 38.0), (25.0, 39.0), (5.0, 32.0), (f64::NAN, 32.0)]), 2);
        // The strongest single sample of a plot is not a clipped area.
        assert_eq!(one.near_clipped(&[(3.5, 57.0)]), 0);
        assert_eq!((picks(2.5).rows(4), picks(2.5).near_clipped(&[(25.0, 44.0)])), (10, 1));
    }

    #[test]
    fn a_burst_of_few_columns_is_fast() {
        let picks = picks(1.0);
        assert_eq!(picks.columns(&[(10.0, 50.0), (20.0, 30.0)]), 21);
        assert!(picks.is_fast(&[(10.0, 50.0), (20.0, 30.0)]));
        assert!(!picks.is_fast(&[(5.0, 50.0), (45.0, 30.0)]) && !picks.is_fast(&[(5.0, 50.0)]));
    }
}
