//! Finding the plot in a picture: its frame, the data inside it and the tick
//! marks along its sides.

use std::collections::BTreeMap;

use super::PixelBox;
use super::view::{
    Pixels, View, contrast, longest_runs, median, median_colour, median_position, pack, segments, share, whole,
};

/// Contrast with the background (0-255) that counts as drawn.
const INK_CONTRAST: i32 = 60;

/// A plot in the picture: its frame, and the part of it that holds data.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PlotArea {
    pub frame: PixelBox,
    pub data: PixelBox,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Axis {
    Time,
    Frequency,
}

/// Tick positions along one axis, in pixels.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Ticks {
    pub major: Vec<f64>,
    pub minor: Vec<f64>,
    /// Where they were found, such as `bottom outside`.
    pub side: String,
}

/// The commonest colour along the edge of the picture.
pub fn background_colour(rgb: Pixels) -> [i32; 3] {
    let (rows, cols) = (rgb.rows, rgb.cols);
    let rim: Vec<[u8; 3]> = [
        rgb.lines(0..2),
        rgb.lines(rows.saturating_sub(2)..rows),
        rgb.part(0..rows, 0..2),
        rgb.part(0..rows, cols.saturating_sub(2)..cols),
    ]
    .into_iter()
    .flat_map(|side| (0..side.rows).flat_map(move |row| side.row(row)))
    .collect();
    // Rounded to 8 levels a channel, so that JPEG noise does not split the vote.
    let rough = |c: [u8; 3]| pack(c.map(|v| v >> 3));
    let mut votes = BTreeMap::new();
    for colour in &rim {
        *votes.entry(rough(*colour)).or_insert(0usize) += 1;
    }
    let mut commonest = (0, 0);
    for (colour, count) in votes {
        if count > commonest.1 {
            commonest = (colour, count);
        }
    }
    whole(median_colour(rim.into_iter().filter(|c| rough(*c) == commonest.0)))
}

/// The plots in the picture, largest first and from top to bottom when equal.
///
/// A plot is a rectangle whose upper and lower edges are long straight lines
/// (or the edge of the data itself, when it has no frame) and whose sides are
/// drawn all the way between them.
pub fn find_plot_areas(rgb: Pixels) -> Vec<PlotArea> {
    let (height, width) = (rgb.rows, rgb.cols);
    let colour = background_colour(rgb);
    let ink: Vec<bool> =
        (0..height).flat_map(|row| rgb.row(row).map(move |c| contrast(c, colour) > INK_CONTRAST)).collect();
    let ink = View::new(&ink, height, width);
    let (starts, ends) = longest_runs(ink);
    let length = |row: usize| ends[row] - starts[row];
    let tolerance = (width / 100).clamp(6, 16);
    let shortest = 24.max((0.2 * width as f64) as usize);
    let mut remaining: Vec<bool> = (0..height).map(|row| length(row) >= shortest).collect();

    let mut found: Vec<PixelBox> = Vec::new();
    loop {
        // Start from the longest line, take every row that runs the same way.
        let mut longest: Option<usize> = None;
        for row in (0..height).filter(|row| remaining[*row]) {
            if longest.is_none_or(|best| length(row) > length(best)) {
                longest = Some(row);
            }
        }
        let Some(longest) = longest else { break };
        let rows: Vec<usize> = (0..height)
            .filter(|row| {
                remaining[*row]
                    && starts[*row].abs_diff(starts[longest]) <= tolerance
                    && ends[*row].abs_diff(ends[longest]) <= tolerance
            })
            .collect();
        for row in &rows {
            remaining[*row] = false;
        }
        if rows.len() < 2 {
            continue;
        }
        let mut x0 = median_position(rows.iter().map(|row| starts[*row]));
        let mut x1 = median_position(rows.iter().map(|row| ends[*row]));
        let (top, bottom) = (rows[0], rows[rows.len() - 1] + 1);
        // A tick at the corner makes the line longer than the plot is wide.
        x0 += side_offset(ink.part(top..bottom, x0..x1));
        x1 -= side_offset(ink.part(top..bottom, x0..x1).mirrored());
        let left = ink.part(top..bottom, x0..x0 + 3);
        let right = ink.part(top..bottom, x1.saturating_sub(3)..x1);
        let mut sides: Vec<bool> =
            (0..bottom - top).map(|row| left.row(row).any(|v| v) && right.row(row).any(|v| v)).collect();
        close_gaps(&mut sides, 3);
        for (start, stop) in segments(&sides) {
            // Labels right under the frame can lengthen its side; the line itself cannot.
            let drawn: Vec<usize> =
                rows.iter().copied().filter(|row| (top + start..top + stop).contains(row)).collect();
            if drawn.len() < 2 {
                continue;
            }
            let area = PixelBox::new(x0, drawn[0], x1, drawn[drawn.len() - 1] + 1);
            let lowest = 16.max((0.06 * height as f64) as usize);
            found.extend(split_bands(rgb, area, colour).into_iter().filter(|part| part.height() >= lowest));
        }
    }

    found.sort_by_key(|area| std::cmp::Reverse(area.area()));
    let mut kept: Vec<PixelBox> = Vec::new();
    for area in found {
        if !kept.iter().any(|other| overlap(area, *other) as f64 > 0.3 * area.area() as f64) {
            kept.push(area);
        }
    }
    let Some(largest) = kept.first().map(|area| area.area() as f64) else { return Vec::new() };
    kept.retain(|area| area.area() as f64 >= 0.12 * largest);
    kept.sort_by_key(|area| (-(4.0 * area.area() as f64 / largest).round_ties_even() as i64, area.y0));
    kept.into_iter().map(|frame| PlotArea { frame, data: find_data_box(rgb, frame) }).collect()
}

/// Bands that stand so close that the ticks between them join their sides.
///
/// A strip of background divides two bands when a frame line runs along both
/// of its edges. Without the lines it is a part of the data that is missing.
fn split_bands(rgb: Pixels, area: PixelBox, background: [i32; 3]) -> Vec<PixelBox> {
    let part = area.of(rgb);
    let empty: Vec<bool> =
        (0..part.rows).map(|row| share(part.row(row).map(|c| contrast(c, background) <= 12)) >= 0.9).collect();
    let mut cuts = vec![area.y0];
    for (start, stop) in segments(&empty) {
        if start < 8 || stop + 8 > area.height() {
            continue;
        }
        let (above, below) = (part.lines(0..start).flipped(), part.lines(stop..part.rows));
        if line_thickness(above) == 0 || line_thickness(below) == 0 {
            continue;
        }
        let (above, below) = (median_colour(above.row(0)), median_colour(below.row(0)));
        if (0..3).all(|k| (above[k] - below[k]).abs() <= 60.0) {
            cuts.extend([area.y0 + start, area.y0 + stop]);
        }
    }
    cuts.push(area.y1);
    cuts.as_chunks::<2>().0.iter().map(|[top, bottom]| PixelBox::new(area.x0, *top, area.x1, *bottom)).collect()
}

/// Columns before the first one that is drawn from top to bottom.
fn side_offset(ink: View<bool>) -> usize {
    let reach = (ink.cols / 40).clamp(8, 45);
    let (starts, ends) = longest_runs(ink.part(0..ink.rows, 0..reach).turned());
    let lengths: Vec<f64> = starts.iter().zip(&ends).map(|(start, end)| (end - start) as f64).collect();
    let longest = lengths.iter().copied().fold(0.0, f64::max);
    lengths.iter().position(|length| *length >= 0.9 * longest).unwrap_or(0)
}

fn close_gaps(flags: &mut [bool], longest: usize) {
    let open: Vec<bool> = flags.iter().map(|flag| !flag).collect();
    for (start, stop) in segments(&open) {
        if start > 0 && stop < flags.len() && stop - start <= longest {
            flags[start..stop].fill(true);
        }
    }
}

fn overlap(first: PixelBox, second: PixelBox) -> usize {
    let width = first.x1.min(second.x1).saturating_sub(first.x0.max(second.x0));
    let height = first.y1.min(second.y1).saturating_sub(first.y0.max(second.y0));
    width * height
}

/// The data inside a frame, without its lines and without an empty margin.
pub fn find_data_box(rgb: Pixels, frame: PixelBox) -> PixelBox {
    let part = frame.of(rgb);
    // Top, bottom, left and right.
    let lines = [part, part.flipped(), part.turned(), part.turned().flipped()].map(line_thickness);
    let drawn: Vec<f64> = lines.iter().filter(|value| **value > 0).map(|value| *value as f64).collect();
    // A line that disappears in dark data next to it is as thick as the others.
    let usual = if drawn.len() >= 2 { median(drawn).round_ties_even() as usize } else { 0 };
    let trim = lines.map(|value| match if value > 0 { value } else { usual } {
        0 => 0,
        thickness => thickness + 1,
    });
    let (x1, y1) = (frame.x1.saturating_sub(trim[3]), frame.y1.saturating_sub(trim[1]));
    let inner = PixelBox::new(frame.x0 + trim[2], frame.y0 + trim[0], x1, y1);
    if inner.width() < 8 || inner.height() < 8 {
        return frame;
    }

    let colour = background_colour(rgb);
    let part = inner.of(rgb);
    let empty = |view: Pixels| -> Vec<bool> {
        (0..view.rows).map(|row| share(view.row(row).map(|c| contrast(c, colour) <= 12)) >= 0.9).collect()
    };
    let (rows, cols) = (empty(part), empty(part.turned()));
    let turned = |flags: &[bool]| flags.iter().rev().copied().collect::<Vec<_>>();
    let area = PixelBox::new(
        inner.x0 + margin(&cols),
        inner.y0 + margin(&rows),
        inner.x1 - margin(&turned(&cols)),
        inner.y1 - margin(&turned(&rows)),
    );
    if area.width() >= 8 && area.height() >= 8 { area } else { inner }
}

/// Lines of one colour at the start of `view`; 0 when it is not a drawn line.
pub(super) fn line_thickness(view: Pixels) -> usize {
    if view.rows == 0 || view.cols == 0 {
        return 0;
    }
    let colour = whole(median_colour(view.row(0)));
    let limit = view.rows.min(8);
    let count = (0..limit).take_while(|row| share(view.row(*row).map(|c| contrast(c, colour) <= 60)) >= 0.9).count();
    if count >= limit { 0 } else { count }
}

/// How many lines at the start are an empty margin; long ones are missing data.
fn margin(empty: &[bool]) -> usize {
    let count = empty.iter().position(|flag| !flag).unwrap_or(empty.len());
    if count >= 2 && count as f64 <= 0.2 * empty.len() as f64 { count } else { 0 }
}

/// A picture of how strongly each pixel is drawn, zero where nothing is.
struct Drawn {
    rows: usize,
    cols: usize,
    strength: Vec<f64>,
}

/// Tick marks of the time (lower, upper) or frequency (left, right) axis.
pub fn find_ticks(rgb: Pixels, frame: PixelBox, axis: Axis) -> Ticks {
    let colour = background_colour(rgb);
    // For the frequency the same search on the turned picture: its upper edge is the left side.
    let (rgb, frame, names) = match axis {
        Axis::Time => (rgb, frame, ["bottom", "top"]),
        Axis::Frequency => (rgb.turned(), PixelBox::new(frame.y0, frame.x0, frame.y1, frame.x1), ["right", "left"]),
    };
    let reach = (0.04 * rgb.rows as f64).clamp(14.0, 40.0) as usize;
    let first = frame.x0.saturating_sub(2);
    let picture = rgb.part(0..rgb.rows, first..frame.x1 + 2);
    // Every strip starts at the frame and runs away from it.
    let mut strips = [
        (names[0], false, picture.lines(frame.y1..frame.y1 + reach)),
        (names[1], false, picture.lines(frame.y0.saturating_sub(reach)..frame.y0).flipped()),
        (names[0], true, picture.lines(frame.y0.max(frame.y1.saturating_sub(reach))..frame.y1).flipped()),
        (names[1], true, picture.lines(frame.y0..frame.y1.min(frame.y0 + reach))),
    ];
    if axis == Axis::Frequency {
        strips.swap(0, 1);
        strips.swap(2, 3);
    }
    let (mut best, mut best_score) = (Ticks::default(), 0.0);
    for (name, inside, strip) in strips {
        if strip.rows < 4 {
            continue;
        }
        let drawn = if inside {
            let Some(mut drawn) = drawn_from_line(strip) else { continue };
            for (i, value) in drawn.strength.iter_mut().enumerate() {
                let column = i % drawn.cols + first;
                if column < frame.x0 + 4 || column + 5 > frame.x1 {
                    *value = 0.0;
                }
            }
            drawn
        } else {
            let strength = (0..strip.rows)
                .flat_map(|row| strip.row(row).map(|c| contrast(c, colour)))
                .map(|v| if v > INK_CONTRAST { f64::from(v) } else { 0.0 })
                .collect();
            Drawn { rows: strip.rows, cols: strip.cols, strength }
        };
        let ticks = ticks_in_strip(&drawn, first);
        let score = tick_score(&ticks);
        if score > best_score {
            best = Ticks { side: format!("{name} {}", if inside { "inside" } else { "outside" }), ..ticks };
            best_score = score;
        }
    }
    best
}

/// How strongly each pixel stands out from the data in the colour of the frame line.
///
/// The frame line is the first row of `strip` and is left out of the result.
/// Returns None when there is no line there.
fn drawn_from_line(strip: Pixels) -> Option<Drawn> {
    let mut thickness = line_thickness(strip);
    if thickness == 0 || thickness > 6 {
        return None;
    }
    let colour = whole(median_colour(strip.row(0)));
    let apart: Vec<Vec<f64>> =
        (0..strip.rows).map(|row| strip.row(row).map(|c| f64::from(contrast(c, colour))).collect()).collect();
    // The blurred edge of the line belongs to it.
    while thickness < 7 {
        let next: Vec<f64> = apart.iter().skip(thickness + 1).take(3).flatten().copied().collect();
        // Without a next row its median is NaN, and nothing is below that.
        if median(apart[thickness].clone()) < 0.6 * median(next) {
            thickness += 1;
        } else {
            break;
        }
    }
    let rows = &apart[thickness..];
    let mut strength = Vec::with_capacity(rows.len() * strip.cols);
    for row in rows {
        let last = row.len() - 1;
        for (col, value) in row.iter().enumerate() {
            // The usual contrast of the 15 pixels around, the edge repeated.
            let around = median((0..15).map(|k| row[(col + k).saturating_sub(7).min(last)]).collect());
            strength.push(if around > 30.0 && *value < 0.6 * around { around - value } else { 0.0 });
        }
    }
    Some(Drawn { rows: rows.len(), cols: strip.cols, strength })
}

/// Short thin marks that begin at the first row.
fn ticks_in_strip(drawn: &Drawn, offset: usize) -> Ticks {
    if drawn.rows < 4 {
        return Ticks::default();
    }
    let at = |row: usize, col: usize| drawn.strength[row * drawn.cols + col];
    let length: Vec<usize> =
        (0..drawn.cols).map(|col| (0..drawn.rows).position(|row| at(row, col) <= 0.0).unwrap_or(drawn.rows)).collect();
    let mut marks: Vec<(f64, usize)> = Vec::new();
    for (start, stop) in segments(&length.iter().map(|v| *v >= 3).collect::<Vec<_>>()) {
        if stop - start > 6 {
            continue;
        }
        let rows = length[start..stop].iter().copied().max().unwrap_or(0);
        let weight = |col: usize| (0..rows).map(|row| at(row, col)).sum::<f64>();
        let total: f64 = (start..stop).map(weight).sum();
        marks.push(((start..stop).map(|col| col as f64 * weight(col)).sum::<f64>() / total + offset as f64, rows));
    }
    // Lines through the whole strip are a grid or data, not ticks.
    if !(2..=400).contains(&marks.len()) || share(marks.iter().map(|mark| mark.1 >= drawn.rows)) > 0.5 {
        return Ticks::default();
    }
    let lengths = || marks.iter().map(|mark| mark.1 as f64);
    let (shortest, highest) = (lengths().fold(f64::INFINITY, f64::min), lengths().fold(0.0, f64::max));
    let longest = median(lengths().filter(|v| *v >= 0.8 * highest).collect());
    let graded = longest >= 1.35 * shortest;
    let (major, minor): (Vec<_>, Vec<_>) = marks.iter().partition(|mark| !graded || mark.1 as f64 >= 0.75 * longest);
    let places = |marks: Vec<(f64, usize)>| marks.into_iter().map(|mark| mark.0).collect();
    Ticks { major: places(major), minor: places(minor), side: String::new() }
}

fn tick_score(ticks: &Ticks) -> f64 {
    let count = ticks.major.len();
    if count < 2 {
        return -1.0;
    }
    let mut score = 1.0 + count.min(12) as f64 / 12.0;
    if count >= 3 {
        let steps: Vec<f64> = ticks.major.windows(2).map(|pair| pair[1] - pair[0]).collect();
        let mean = steps.iter().sum::<f64>() / steps.len() as f64;
        let spread = (steps.iter().map(|step| (step - mean).powi(2)).sum::<f64>() / steps.len() as f64).sqrt();
        if spread <= (0.03 * mean).max(1.0) {
            score += 2.0;
        }
    }
    score
}
