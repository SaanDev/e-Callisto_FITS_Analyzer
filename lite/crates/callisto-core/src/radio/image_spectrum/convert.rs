//! Turning the picture into a spectrum on even time and frequency steps.

use std::collections::BTreeMap;

use chrono::NaiveDate;

use super::axes::{AxisFit, AxisPoint, DAY_SECONDS, Scale, fit_axis, median_step, unwrap_times};
use super::colours::{ColourScale, read_levels};
use super::picture::SourceImage;
use super::view::{Pixels, median, segments, share};
use super::{PixelBox, RELATIVE_MAXIMUM};
use crate::pyjson::Json;
use crate::radio::array::Array2;
use crate::radio::numeric::linspace;

/// The most rows a joined or logarithmic image is resampled to.
const MAX_ROWS: usize = 4096;
/// Share of the colour scale that counts as its very end.
pub(crate) const END_OF_SCALE: f64 = 0.002;

/// One plot area with its own frequency axis.
#[derive(Clone, Debug, PartialEq)]
pub struct FrequencyBand {
    pub area: PixelBox,
    pub points: Vec<AxisPoint>,
    pub scale: Scale,
}

/// Everything that turns the picture into data. Frequencies in MHz, times in seconds.
#[derive(Clone, Debug, PartialEq)]
pub struct ImageImportSettings {
    pub bands: Vec<FrequencyBand>,
    pub time_points: Vec<AxisPoint>,
    pub colours: ColourScale,
    pub excluded: Vec<PixelBox>,
    /// The times are clock times (UT); otherwise seconds from an unknown start.
    pub clock_times: bool,
    pub station: String,
    pub focus_code: String,
    /// Date of the first column.
    pub observed_on: Option<NaiveDate>,
}

impl Default for ImageImportSettings {
    fn default() -> Self {
        ImageImportSettings {
            bands: Vec::new(),
            time_points: Vec::new(),
            colours: ColourScale::new(super::ScaleKind::Brightness, "", Vec::new()),
            excluded: Vec::new(),
            clock_times: true,
            station: String::new(),
            focus_code: String::new(),
            observed_on: None,
        }
    }
}

fn points_json(points: &[AxisPoint]) -> Json {
    Json::Array(points.iter().map(|p| Json::Array(vec![Json::Float(p.pixel), Json::Float(p.value)])).collect())
}

fn points_from(raw: Option<&Json>) -> Option<Vec<AxisPoint>> {
    let point = |raw: &Json| {
        let pair = raw.as_array()?;
        Some(AxisPoint { pixel: pair.first()?.as_f64()?, value: pair.get(1)?.as_f64()? })
    };
    raw.and_then(Json::as_array).map_or(Some(Vec::new()), |list| list.iter().map(point).collect())
}

impl ImageImportSettings {
    /// The same document the full app stores in the FITS file.
    pub fn to_json(&self) -> Json {
        let text = |v: &str| Json::Str(v.to_owned());
        let bands = self.bands.iter().map(|band| {
            Json::Object(BTreeMap::from([
                ("box".into(), band.area.to_json()),
                ("scale".into(), text(band.scale.key())),
                ("points".into(), points_json(&band.points)),
            ]))
        });
        Json::Object(BTreeMap::from([
            ("version".into(), Json::Int(1)),
            ("bands".into(), Json::Array(bands.collect())),
            ("time_points".into(), points_json(&self.time_points)),
            ("colours".into(), self.colours.to_json()),
            ("excluded".into(), Json::Array(self.excluded.iter().map(|area| area.to_json()).collect())),
            ("clock_times".into(), Json::Bool(self.clock_times)),
            ("station".into(), text(&self.station)),
            ("focus_code".into(), text(&self.focus_code)),
            ("observed_on".into(), self.observed_on.map_or(Json::Null, |day| Json::Str(day.to_string()))),
        ]))
    }

    /// Settings read back from a file; None when they are incomplete.
    pub fn from_json(raw: &Json) -> Option<ImageImportSettings> {
        let list = |key: &str| raw.get(key).and_then(Json::as_array).map_or(&[][..], |list| list);
        let bands = list("bands").iter().map(|band| {
            let log = band.get("scale").and_then(Json::as_str) == Some(Scale::Log.key());
            Some(FrequencyBand {
                area: PixelBox::from_json(band.get("box")?)?,
                points: points_from(band.get("points"))?,
                scale: if log { Scale::Log } else { Scale::Linear },
            })
        });
        let text = |key: &str| raw.get(key).and_then(Json::as_str).unwrap_or_default().to_owned();
        Some(ImageImportSettings {
            bands: bands.collect::<Option<_>>()?,
            time_points: points_from(raw.get("time_points"))?,
            colours: ColourScale::from_json(raw.get("colours")?).ok()?,
            excluded: list("excluded").iter().map(PixelBox::from_json).collect::<Option<_>>()?,
            clock_times: raw.get("clock_times").is_none_or(Json::truthy),
            station: text("station"),
            focus_code: text("focus_code"),
            observed_on: raw.get("observed_on").and_then(Json::as_str).and_then(|day| day.parse().ok()),
        })
    }
}

/// What the conversion can say about its own accuracy. Shares are in percent.
#[derive(Clone, Debug, PartialEq)]
pub struct ImageQuality {
    pub seconds_per_column: f64,
    pub mhz_per_row: f64,
    pub time_error_px: f64,
    pub frequency_error_px: f64,
    pub colour_distance: f64,
    pub filled: f64,
    pub empty: f64,
    pub at_top: f64,
    pub at_bottom: f64,
    pub ambiguous: f64,
    /// Rows of the result that one channel of the picture takes.
    pub rows_per_channel: f64,
    /// Finest frequency step of the picture when the result is coarser.
    pub finer_step_mhz: Option<f64>,
}

/// Data as the program expects them: high frequency first, time from zero.
#[derive(Clone, Debug, PartialEq)]
pub struct ImageSpectrum {
    pub data: Array2,
    pub freqs: Vec<f64>,
    pub time: Vec<f64>,
    /// Seconds of the day of the first column, or None without clock times.
    pub start_seconds: Option<f64>,
    pub unit: String,
    pub quality: ImageQuality,
    pub settings: ImageImportSettings,
    pub source_name: String,
    pub source_sha256: String,
    /// Rows without any value: the gaps between joined bands.
    pub gap_rows: Vec<bool>,
}

impl ImageSpectrum {
    /// A quiet spectrum is mostly background, which is weak, so a relative
    /// scale that says otherwise probably runs the wrong way
    /// (`strong_end_is_first`).
    pub fn mostly_strong(&self) -> bool {
        let known = self.data.data.iter().filter(|v| v.is_finite()).map(|v| f64::from(*v)).collect();
        !self.settings.colours.calibrated() && median(known) > 0.55 * RELATIVE_MAXIMUM
    }
}

/// One band while it is converted.
struct Part {
    area: PixelBox,
    fit: AxisFit,
    /// Frequencies of the edges between the rows.
    edges: Vec<f64>,
    level: Vec<f32>,
    counts: Counts,
}

#[derive(Default)]
struct Counts {
    pixels: usize,
    filled: usize,
    empty: usize,
    top: usize,
    bottom: usize,
    double: usize,
    distance: f64,
    /// Rows of the picture that repeat one channel.
    repeat: f64,
}

pub fn convert_image(image: &SourceImage, settings: &ImageImportSettings) -> Result<ImageSpectrum, String> {
    if settings.bands.is_empty() {
        return Err("Mark the plot area first.".into());
    }
    let points = if settings.clock_times { unwrap_times(&settings.time_points) } else { settings.time_points.clone() };
    let time_fit = fit_axis(&points, Scale::Linear)?;
    if time_fit.slope <= 0.0 {
        return Err("Time must increase from left to right.".into());
    }

    let mut parts = Vec::new();
    for band in &settings.bands {
        let area = band.area.clipped(image.width, image.height);
        if area.width() < 8 || area.height() < 4 {
            return Err("The plot area is too small.".into());
        }
        let fit = fit_axis(&band.points, band.scale)?;
        let edges: Vec<f64> = (area.y0..=area.y1).map(|row| fit.value(row as f64 - 0.5)).collect();
        if edges.iter().any(|edge| *edge <= 0.0) {
            return Err("The frequency axis reaches zero or below. Check its values and the plot area.".into());
        }
        let (level, counts) = band_levels(image, area, settings)?;
        parts.push(Part { area, fit, edges, level, counts });
    }

    let x0 = parts.iter().map(|part| part.area.x0).min().unwrap_or(0);
    let x1 = parts.iter().map(|part| part.area.x1).max().unwrap_or(0);
    let start = time_fit.value(x0 as f64);
    let Joined { level, freqs, step, finest } = join_bands(&parts, x0, x1);
    if !level.data.iter().any(|v| v.is_finite()) {
        return Err("Nothing is left of the data. Check the plot area, the excluded areas and the colours.".into());
    }

    let mut data = level;
    let ends = settings.colours.ends();
    for value in &mut data.data {
        let level = f64::from(*value);
        *value = ends.map_or(RELATIVE_MAXIMUM * level, |(low, high)| low + (high - low) * level) as f32;
    }

    let pixels: usize = parts.iter().map(|part| part.counts.pixels).sum();
    let percent = |count: fn(&Counts) -> usize| {
        100.0 * parts.iter().map(|part| count(&part.counts)).sum::<usize>() as f64 / pixels.max(1) as f64
    };
    // A plot repeats the rows of a channel, so its width is that of several rows.
    let channels = parts.iter().map(|part| median_step(&part.edges) * part.counts.repeat).collect();
    let quality = ImageQuality {
        seconds_per_column: time_fit.slope,
        mhz_per_row: step,
        time_error_px: time_fit.error_px,
        frequency_error_px: parts.iter().map(|part| part.fit.error_px).fold(0.0, f64::max),
        colour_distance: median(parts.iter().map(|part| part.counts.distance).collect()),
        filled: percent(|c| c.filled),
        empty: percent(|c| c.empty),
        at_top: percent(|c| c.top),
        at_bottom: percent(|c| c.bottom),
        ambiguous: percent(|c| c.double),
        rows_per_channel: (median(channels) / step).max(1.0),
        finer_step_mhz: (step > 1.5 * finest).then_some(finest),
    };
    Ok(ImageSpectrum {
        gap_rows: data.rows_iter().map(|row| !row.iter().any(|v| v.is_finite())).collect(),
        data,
        freqs,
        time: (x0..x1).map(|column| time_fit.value(column as f64) - start).collect(),
        start_seconds: settings.clock_times.then(|| start.rem_euclid(DAY_SECONDS)),
        unit: settings.colours.unit_label(),
        quality,
        settings: settings.clone(),
        source_name: image.name.clone(),
        source_sha256: image.sha256.clone(),
    })
}

fn repeated_rows(part: Pixels) -> f64 {
    let changed =
        (1..part.rows).filter(|row| share(part.row(*row).zip(part.row(row - 1)).map(|(a, b)| a != b)) > 0.02).count();
    (part.rows as f64 / (1.0 + changed as f64)).clamp(1.0, 40.0)
}

/// Levels of one band, with what covers the data taken out.
fn band_levels(
    image: &SourceImage,
    area: PixelBox,
    settings: &ImageImportSettings,
) -> Result<(Vec<f32>, Counts), String> {
    let levels = read_levels(image, area, &settings.colours)?;
    let (rows, cols) = (area.height(), area.width());
    let typical = median(levels.distance.iter().map(|v| f64::from(*v)).collect());
    let limit = (4.0 * typical + 6.0).clamp(12.0, 40.0);
    let foreign: Vec<bool> = levels.distance.iter().map(|v| f64::from(*v) > limit).collect();
    let foreign = grow_large_marks(foreign, rows, cols);

    let mut outside = vec![false; rows * cols];
    for other in &settings.excluded {
        let other = other.clipped(image.width, image.height);
        let (left, right) = (other.x0.max(area.x0), other.x1.min(area.x1));
        for row in other.y0.max(area.y0)..other.y1.min(area.y1) {
            if left < right {
                let start = (row - area.y0) * cols - area.x0;
                outside[start + left..start + right].fill(true);
            }
        }
    }
    let good: Vec<bool> = foreign.iter().zip(&outside).map(|(a, b)| !a && !b).collect();
    let mut level: Vec<f32> =
        levels.level.iter().zip(&good).map(|(level, good)| if *good { *level } else { f32::NAN }).collect();

    let unknown = |level: &[f32]| level.iter().filter(|v| v.is_nan()).count();
    let before = unknown(&level);
    // Thin lines and lettering are bridged; anything wider stays empty, because
    // the picture does not say what was there. Values on both sides are better
    // than one: a tick at the left or right edge has them above and below only.
    let across = Lines { count: rows, length: cols, next: cols, step: 1 };
    let down = Lines { count: cols, length: rows, next: 1, step: cols };
    for both in [true, false] {
        bridge_short_gaps(&mut level, &outside, across, (cols / 100).max(6), both);
        bridge_short_gaps(&mut level, &outside, down, (rows / 100).max(6), both);
    }
    let empty = unknown(&level);

    let at_end = |strong: bool| {
        levels
            .level
            .iter()
            .zip(&good)
            .filter(|(level, good)| {
                let level = f64::from(**level);
                **good && if strong { level >= 1.0 - END_OF_SCALE } else { level <= END_OF_SCALE }
            })
            .count()
    };
    let falls = settings.colours.ends().is_some_and(|(low, high)| high < low);
    let counts = Counts {
        pixels: level.len(),
        filled: before - empty,
        empty,
        top: at_end(!falls),
        bottom: at_end(falls),
        double: levels.ambiguous.iter().zip(&good).filter(|(double, good)| **double && **good).count(),
        distance: typical,
        repeat: repeated_rows(area.of(image.pixels())),
    };
    Ok((level, counts))
}

/// Widen drawn marks by a pixel, for their blurred edges; single pixels stay as they are.
fn grow_large_marks(mask: Vec<bool>, rows: usize, cols: usize) -> Vec<bool> {
    let mut out = mask.clone();
    let mut seen = vec![false; mask.len()];
    let around = |at: usize| {
        let (row, col) = (at / cols, at % cols);
        (row.saturating_sub(1)..(row + 2).min(rows))
            .flat_map(move |r| (col.saturating_sub(1)..(col + 2).min(cols)).map(move |c| r * cols + c))
    };
    for start in 0..mask.len() {
        if !mask[start] || seen[start] {
            continue;
        }
        seen[start] = true;
        let mut mark = vec![start];
        let mut next = 0;
        while next < mark.len() {
            for other in around(mark[next]) {
                if mask[other] && !seen[other] {
                    seen[other] = true;
                    mark.push(other);
                }
            }
            next += 1;
        }
        if mark.len() >= 12 {
            for at in mark {
                for other in around(at) {
                    out[other] = true;
                }
            }
        }
    }
    out
}

/// The rows of an array, or its columns.
#[derive(Clone, Copy)]
struct Lines {
    count: usize,
    length: usize,
    /// From one line to the next, and from one value of a line to the next.
    next: usize,
    step: usize,
}

/// Fill gaps of up to `longest` values from their neighbours in the line.
/// With `both`, only gaps that have a value on each side.
fn bridge_short_gaps(level: &mut [f32], outside: &[bool], lines: Lines, longest: usize, both: bool) {
    let mut missing = vec![false; lines.length];
    for line in 0..lines.count {
        let at = |i: usize| line * lines.next + i * lines.step;
        for (i, flag) in missing.iter_mut().enumerate() {
            *flag = level[at(i)].is_nan() && !outside[at(i)];
        }
        for (start, stop) in segments(&missing) {
            if stop - start > longest {
                continue;
            }
            let left = if start > 0 { level[at(start - 1)] } else { f32::NAN };
            let right = if stop < lines.length { level[at(stop)] } else { f32::NAN };
            let (left, right) = match (left.is_nan(), right.is_nan()) {
                (false, false) => (left, right),
                (true, false) if !both => (right, right),
                (false, true) if !both => (left, left),
                _ => continue,
            };
            for (k, value) in linspace(left.into(), right.into(), stop - start + 2)[1..].iter().enumerate() {
                if start + k < stop {
                    level[at(start + k)] = *value as f32;
                }
            }
        }
    }
}

struct Joined {
    level: Array2,
    /// High first.
    freqs: Vec<f64>,
    step: f64,
    finest: f64,
}

/// All bands on one even frequency grid.
fn join_bands(parts: &[Part], x0: usize, x1: usize) -> Joined {
    let columns = x1 - x0;
    if let [part] = parts
        && part.fit.scale == Scale::Linear
    {
        let mut level = Array2::new(part.area.height(), columns, part.level.clone());
        let mut freqs: Vec<f64> = (part.area.y0..part.area.y1).map(|row| part.fit.value(row as f64)).collect();
        if part.fit.slope > 0.0 {
            level = level.flipped_rows();
            freqs.reverse();
        }
        let step = part.fit.slope.abs();
        return Joined { level, freqs, step, finest: step };
    }

    let steps = |part: &Part| part.edges.windows(2).map(|e| (e[1] - e[0]).abs()).fold(f64::INFINITY, f64::min);
    let low = |part: &Part| part.edges.iter().copied().fold(f64::INFINITY, f64::min);
    let high = |part: &Part| part.edges.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let finest = parts.iter().map(steps).fold(f64::INFINITY, f64::min);
    let lowest = parts.iter().map(low).fold(f64::INFINITY, f64::min);
    let highest = parts.iter().map(high).fold(f64::NEG_INFINITY, f64::max);
    let rows = (((highest - lowest) / finest).ceil() as usize).clamp(2, MAX_ROWS);
    let grid = linspace(highest, lowest, rows + 1);
    let step = (highest - lowest) / rows as f64;

    let mut joined = Array2::filled(rows, columns, f32::NAN);
    let mut order: Vec<&Part> = parts.iter().collect();
    // The finest band is written last and wins where bands overlap.
    order.sort_by(|a, b| median_step(&b.edges).total_cmp(&median_step(&a.edges)));
    for part in order {
        let (low, high, width) = (low(part), high(part), part.area.width());
        let (total, weight) = cumulative(&part.level, width);
        for row in 0..rows {
            let (upper, lower) = (grid[row].min(high), grid[row + 1].max(low));
            if upper - lower <= 0.25 * step {
                continue;
            }
            // Mean of the picture's rows under the new row, by cumulative sums.
            let top = part.area.y0 as f64 - 0.5;
            let (first, second) = (part.fit.pixel(upper) - top, part.fit.pixel(lower) - top);
            let (start, stop) = (Place::new(first.min(second), &part.area), Place::new(first.max(second), &part.area));
            let extent = (second - first).abs();
            let out = &mut joined.row_mut(row)[part.area.x0 - x0..part.area.x1 - x0];
            for (col, value) in out.iter_mut().enumerate() {
                let have = stop.read(&weight, width, col) - start.read(&weight, width, col);
                // Where this band is empty, the values of a coarser one stay.
                if have >= 0.5 * extent && have > 0.0 {
                    *value = ((stop.read(&total, width, col) - start.read(&total, width, col)) / have) as f32;
                }
            }
        }
    }
    Joined { level: joined, freqs: grid.windows(2).map(|e| 0.5 * (e[0] + e[1])).collect(), step, finest }
}

/// Sums of the known levels, and of their number, from the first row to each edge.
fn cumulative(level: &[f32], width: usize) -> (Vec<f64>, Vec<f64>) {
    let mut total = vec![0.0; level.len() + width];
    let mut weight = total.clone();
    for (i, value) in level.iter().enumerate() {
        let known = !value.is_nan();
        total[i + width] = total[i] + if known { f64::from(*value) } else { 0.0 };
        weight[i + width] = weight[i] + if known { 1.0 } else { 0.0 };
    }
    (total, weight)
}

/// A cumulative sum read at a fractional row.
struct Place {
    lower: usize,
    part: f64,
}

impl Place {
    fn new(position: f64, area: &PixelBox) -> Place {
        let limited = position.clamp(0.0, area.height() as f64);
        let lower = (limited.floor() as usize).min(area.height() - 1);
        Place { lower, part: limited - lower as f64 }
    }

    fn read(&self, sums: &[f64], width: usize, col: usize) -> f64 {
        let at = self.lower * width + col;
        sums[at] * (1.0 - self.part) + sums[at + width] * self.part
    }
}
