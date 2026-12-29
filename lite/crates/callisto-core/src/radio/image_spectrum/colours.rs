//! How the colours of a picture stand for intensity: its own palette, its
//! colour bar, a known colormap or its brightness.

use std::collections::{BTreeMap, BTreeSet, HashMap};

use super::axes::{AxisPoint, Scale, fit_axis};
use super::colour_maps::COLOUR_MAPS;
use super::names::ascii_text;
use super::picture::SourceImage;
use super::plot_area::{Axis, PlotArea, Ticks, background_colour, find_ticks, line_thickness};
use super::view::{Pixels, View, contrast, longest_runs, median, median_position, pack, resample, segments, share};
use super::{PixelBox, RELATIVE_MAXIMUM};
use crate::pyjson::Json;
use crate::radio::image_source::RELATIVE_UNIT;
use crate::radio::numeric::linspace;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ScaleKind {
    Palette,
    Bar,
    Map,
    Brightness,
}

impl ScaleKind {
    /// As the settings and the header name it.
    pub fn key(self) -> &'static str {
        match self {
            ScaleKind::Palette => "palette",
            ScaleKind::Bar => "bar",
            ScaleKind::Map => "colormap",
            ScaleKind::Brightness => "brightness",
        }
    }

    pub fn from_key(key: &str) -> Option<ScaleKind> {
        [ScaleKind::Palette, ScaleKind::Bar, ScaleKind::Map, ScaleKind::Brightness].into_iter().find(|k| k.key() == key)
    }
}

/// How the colours stand for intensity.
#[derive(Clone, Debug, PartialEq)]
pub struct ColourScale {
    pub kind: ScaleKind,
    pub name: String,
    /// From weak to strong.
    pub colours: Vec<[u8; 3]>,
    /// First and last palette index of a `Palette` scale, weak to strong.
    pub index_range: Option<(i64, i64)>,
    /// The values of the two ends when they are known; without them the scale is relative.
    pub low: Option<f64>,
    pub high: Option<f64>,
    pub unit: String,
    /// The strongest signal is at the other end. Values of the ends say this themselves.
    pub reverse: bool,
}

impl ColourScale {
    pub fn new(kind: ScaleKind, name: &str, colours: Vec<[u8; 3]>) -> Self {
        ColourScale {
            kind,
            name: name.to_owned(),
            colours,
            index_range: None,
            low: None,
            high: None,
            unit: String::new(),
            reverse: false,
        }
    }

    /// The typed values of the two ends, when they make a scale.
    pub fn ends(&self) -> Option<(f64, f64)> {
        let (low, high) = (self.low?, self.high?);
        (low.is_finite() && high.is_finite() && low != high).then_some((low, high))
    }

    pub fn calibrated(&self) -> bool {
        self.ends().is_some()
    }

    pub fn unit_label(&self) -> String {
        if !self.calibrated() {
            return RELATIVE_UNIT.to_owned();
        }
        let unit = ascii_text(&self.unit, 40);
        if unit.is_empty() { "Value".to_owned() } else { unit }
    }

    /// The lowest and the highest value the colours can stand for.
    pub fn value_range(&self) -> (f64, f64) {
        self.ends().map_or((0.0, RELATIVE_MAXIMUM), |(low, high)| (low.min(high), low.max(high)))
    }

    /// The first colour stands for the highest value.
    fn falls(&self) -> bool {
        self.ends().map_or(self.reverse, |(low, high)| high < low)
    }

    /// `count` colours from the lowest value to the highest, as the picture shows them.
    pub fn drawn_colours(&self, count: usize) -> Vec<[u8; 3]> {
        let mut table: Vec<[f64; 3]> = if self.colours.len() >= 2 {
            let mut table: Vec<[f64; 3]> = self.colours.iter().map(|c| c.map(f64::from)).collect();
            if self.kind == ScaleKind::Bar {
                without_edge_colours(&mut table);
            }
            table
        } else {
            // Brightness, in even steps of lightness as it was read.
            let lightness: Vec<f64> = (0..256).map(|v| rgb_to_lab([f64::from(v); 3])[0]).collect();
            linspace(0.0, 100.0, 256)
                .into_iter()
                .map(|wanted| {
                    let above = lightness.iter().position(|v| *v >= wanted).unwrap_or(255);
                    let below = above.saturating_sub(1);
                    let part = if above == below {
                        0.0
                    } else {
                        (wanted - lightness[below]) / (lightness[above] - lightness[below])
                    };
                    [(below as f64 + part.clamp(0.0, 1.0)); 3]
                })
                .collect()
        };
        if self.falls() {
            table.reverse();
        }
        resample(&table, count).into_iter().map(|c| c.map(|v| v.round_ties_even().clamp(0.0, 255.0) as u8)).collect()
    }

    pub fn to_json(&self) -> Json {
        let whole = |v: u8| Json::Int(v.into());
        let number = |v: Option<f64>| v.map_or(Json::Null, Json::Float);
        let mut out = BTreeMap::new();
        out.insert("kind".into(), Json::Str(self.kind.key().into()));
        out.insert("name".into(), Json::Str(self.name.clone()));
        out.insert(
            "colours".into(),
            Json::Array(self.colours.iter().map(|c| Json::Array(c.iter().map(|v| whole(*v)).collect())).collect()),
        );
        let range = self.index_range.map_or(Json::Null, |(a, b)| Json::Array(vec![Json::Int(a), Json::Int(b)]));
        out.insert("index_range".into(), range);
        out.insert("low".into(), number(self.low));
        out.insert("high".into(), number(self.high));
        out.insert("unit".into(), Json::Str(self.unit.clone()));
        out.insert("reverse".into(), Json::Bool(self.reverse));
        Json::Object(out)
    }

    pub fn from_json(raw: &Json) -> Result<ColourScale, String> {
        let unknown = || "Unknown colour scale.".to_owned();
        let kind = raw.get("kind").and_then(Json::as_str).and_then(ScaleKind::from_key).ok_or_else(unknown)?;
        let colours: Option<Vec<[u8; 3]>> = match raw.get("colours") {
            None | Some(Json::Null) => Some(Vec::new()),
            Some(list) => list.as_array().and_then(|list| list.iter().map(triple).collect()),
        };
        let range = |v: &Json| Some((v.as_array()?.first()?.as_i64()?, v.as_array()?.get(1)?.as_i64()?));
        let text = |key: &str| raw.get(key).and_then(Json::as_str).unwrap_or_default().to_owned();
        let number = |key: &str| raw.get(key).and_then(Json::as_f64);
        Ok(ColourScale {
            index_range: raw.get("index_range").and_then(range),
            low: number("low"),
            high: number("high"),
            unit: text("unit"),
            reverse: raw.get("reverse").is_some_and(Json::truthy),
            ..ColourScale::new(kind, &text("name"), colours.ok_or_else(unknown)?)
        })
    }
}

fn triple(raw: &Json) -> Option<[u8; 3]> {
    let values = raw.as_array()?;
    let at = |i: usize| values.get(i)?.as_i64().map(|v| v.clamp(0, 255) as u8);
    Some([at(0)?, at(1)?, at(2)?])
}

/// Takes the frame line out that is blended into the first or last pixels of a colour bar.
fn without_edge_colours(colours: &mut [[f64; 3]]) {
    if colours.len() < 32 {
        return;
    }
    for _ in 0..2 {
        let steps: Vec<f64> = colours[..13].windows(2).map(|pair| step(pair[0], pair[1])).collect();
        let usual = median(steps[2..].to_vec());
        if let Some(index) = [1, 0].into_iter().find(|i| steps[*i] > 6.0 && steps[*i] > 4.0 * usual) {
            let clean = colours[index + 1];
            colours[..=index].fill(clean);
        }
        // Then the other end; the second turn puts the order back.
        colours.reverse();
    }
}

/// The largest difference of the three channels.
fn step(a: [f64; 3], b: [f64; 3]) -> f64 {
    (0..3).map(|k| (a[k] - b[k]).abs()).fold(0.0, f64::max)
}

/// sRGB (0-255) to CIELAB, where equal distances look equally different.
pub fn rgb_to_lab(rgb: [f64; 3]) -> [f64; 3] {
    let linear = rgb.map(|v| {
        let v = v / 255.0;
        if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
    });
    let sum = |row: [f64; 3], white: f64| (row[0] * linear[0] + row[1] * linear[1] + row[2] * linear[2]) / white;
    let [x, y, z] = [
        sum([0.4124564, 0.3575761, 0.1804375], 0.95047),
        sum([0.2126729, 0.7151522, 0.0721750], 1.0),
        sum([0.0193339, 0.1191920, 0.9503041], 1.08883),
    ]
    .map(|v| if v > 0.008856 { v.cbrt() } else { 7.787 * v + 16.0 / 116.0 });
    [116.0 * y - 16.0, 500.0 * (x - y), 200.0 * (y - z)]
}

fn distance(a: [f64; 3], b: [f64; 3]) -> f64 {
    ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2) + (a[2] - b[2]).powi(2)).sqrt()
}

/// Colours in order of lightness, to find the one nearest to another colour.
struct ColourIndex {
    lab: Vec<[f64; 3]>,
    order: Vec<usize>,
}

impl ColourIndex {
    fn new(colours: impl Iterator<Item = [f64; 3]>) -> Self {
        let lab: Vec<[f64; 3]> = colours.map(rgb_to_lab).collect();
        let mut order: Vec<usize> = (0..lab.len()).collect();
        order.sort_by(|a, b| lab[*a][0].total_cmp(&lab[*b][0]));
        ColourIndex { lab, order }
    }

    /// Place and distance of the nearest colour; the first one when several are equal.
    fn nearest(&self, colour: [f64; 3]) -> (usize, f64) {
        let start = self.order.partition_point(|i| self.lab[*i][0] < colour[0]);
        let (mut best, mut least) = (0, f64::INFINITY);
        let mut look = |i: usize| -> bool {
            // Lightness alone is already farther away than the best.
            if (self.lab[i][0] - colour[0]).abs() > least {
                return false;
            }
            let apart = distance(self.lab[i], colour);
            if apart < least || (apart == least && i < best) {
                (best, least) = (i, apart);
            }
            true
        };
        let (mut up, mut down) = (start, start);
        let (mut rising, mut falling) = (true, true);
        while rising || falling {
            rising = rising && up < self.order.len() && look(self.order[up]);
            up += 1;
            falling = falling && down > 0 && look(self.order[down - 1]);
            down = down.saturating_sub(1);
        }
        (best, least)
    }
}

/// Colour table of the e-CALLISTO quicklooks up to 2021, as (index, R, G, B).
const QUICKLOOK_STOPS: [(u8, [u8; 3]); 25] = [
    (0, [0, 0, 0]),
    (9, [0, 0, 46]),
    (27, [0, 0, 140]),
    (45, [0, 0, 234]),
    (49, [4, 0, 249]),
    (54, [33, 0, 228]),
    (63, [76, 0, 180]),
    (72, [80, 0, 131]),
    (81, [89, 0, 82]),
    (90, [134, 0, 33]),
    (99, [180, 0, 0]),
    (108, [228, 0, 0]),
    (117, [255, 21, 0]),
    (126, [255, 70, 0]),
    (135, [255, 114, 33]),
    (144, [255, 158, 77]),
    (153, [255, 163, 36]),
    (162, [255, 163, 0]),
    (171, [186, 163, 0]),
    (180, [193, 187, 12]),
    (189, [239, 242, 41]),
    (198, [255, 255, 71]),
    (225, [255, 255, 158]),
    (252, [255, 255, 245]),
    (255, [255, 255, 255]),
];
pub const QUICKLOOK_MAP: &str = "e-CALLISTO quicklook";
pub const APP_MAP: &str = "Blue-red-yellow";

/// In the order in which they win over maps that look almost the same.
pub fn known_colormaps() -> impl Iterator<Item = &'static str> {
    [QUICKLOOK_MAP, APP_MAP].into_iter().chain(COLOUR_MAPS.iter().map(|(name, _)| *name))
}

fn between(stops: &[(f64, [u8; 3])], x: f64) -> [u8; 3] {
    let above = stops.iter().position(|(at, _)| *at >= x).unwrap_or(stops.len() - 1).max(1);
    let ((x0, low), (x1, high)) = (stops[above - 1], stops[above]);
    let part = ((x - x0) / (x1 - x0)).clamp(0.0, 1.0);
    std::array::from_fn(|k| {
        (f64::from(low[k]) + (f64::from(high[k]) - f64::from(low[k])) * part).round_ties_even() as u8
    })
}

/// `count` colours of a colormap from its low to its high end.
pub fn colormap_colours(name: &str, count: usize) -> Result<Vec<[u8; 3]>, String> {
    if name == QUICKLOOK_MAP {
        let stops = QUICKLOOK_STOPS.map(|(at, colour)| (f64::from(at), colour));
        return Ok(linspace(0.0, 255.0, count).into_iter().map(|x| between(&stops, x)).collect());
    }
    if name == APP_MAP {
        let stops = [(0.0, [0, 0, 255]), (0.5, [255, 0, 0]), (1.0, [255, 255, 0])];
        return Ok(linspace(0.0, 1.0, count).into_iter().map(|x| between(&stops, x)).collect());
    }
    let (_, text) =
        COLOUR_MAPS.iter().find(|(known, _)| *known == name).ok_or_else(|| format!("Unknown colormap: {name}"))?;
    let table = hex_colours(text).unwrap_or_default();
    let last = table.len() - 1;
    Ok(linspace(0.0, 1.0, count).into_iter().map(|x| table[((x * table.len() as f64) as usize).min(last)]).collect())
}

/// Colours written as six hexadecimal digits each.
pub fn hex_colours(text: &str) -> Option<Vec<[u8; 3]>> {
    if !text.is_ascii() || !text.len().is_multiple_of(6) {
        return None;
    }
    let byte = |i: usize| u8::from_str_radix(&text[i..i + 2], 16).ok();
    (0..text.len()).step_by(6).map(|i| Some([byte(i)?, byte(i + 2)?, byte(i + 4)?])).collect()
}

#[derive(Clone, Debug, PartialEq)]
pub struct ColormapMatch {
    pub name: &'static str,
    /// Share of the pixels whose colour lies on the map.
    pub share: f64,
    pub distance: f64,
}

/// Known colormaps, the best match for the colours in `area` first.
pub fn match_colormaps(image: &SourceImage, area: PixelBox) -> Vec<ColormapMatch> {
    // One colour of each 4-level cell, weighted by how often the cell occurs.
    let part = area.of(image.pixels());
    let mut cells: BTreeMap<u32, ([u8; 3], usize)> = BTreeMap::new();
    for colour in (0..part.rows).flat_map(|row| part.row(row)) {
        cells.entry(pack(colour.map(|v| v >> 2))).or_insert((colour, 0)).1 += 1;
    }
    let mut cells: Vec<([u8; 3], usize)> = cells.into_values().collect();
    if cells.is_empty() {
        return Vec::new();
    }
    if cells.len() > 6000 {
        cells.sort_by_key(|cell| std::cmp::Reverse(cell.1));
        cells.truncate(6000);
    }
    let total: usize = cells.iter().map(|cell| cell.1).sum();
    let cells: Vec<([f64; 3], f64)> = cells
        .into_iter()
        .map(|(colour, count)| (rgb_to_lab(colour.map(f64::from)), count as f64 / total as f64))
        .collect();
    let near = if image.lossy { 9.0 } else { 5.0 };
    let mut matches: Vec<ColormapMatch> = known_colormaps()
        .map(|name| {
            let map =
                ColourIndex::new(colormap_colours(name, 512).unwrap_or_default().into_iter().map(|c| c.map(f64::from)));
            let mut apart: Vec<(f64, f64)> =
                cells.iter().map(|(colour, weight)| (map.nearest(*colour).1, *weight)).collect();
            apart.sort_by(|a, b| a.0.total_cmp(&b.0));
            let mut seen = 0.0;
            let middle = apart
                .iter()
                .find(|(_, weight)| {
                    seen += weight;
                    seen >= 0.5
                })
                .or(apart.last())
                .map_or(0.0, |(distance, _)| *distance);
            let share = apart.iter().filter(|(distance, _)| *distance <= near).map(|(_, weight)| weight).sum();
            ColormapMatch { name, share, distance: middle }
        })
        .collect();
    // Equal ones stay in the order of the list.
    let rank =
        |m: &ColormapMatch| ((m.share * 100.0).round_ties_even() as i64, (m.distance * 10.0).round_ties_even() as i64);
    matches.sort_by_key(|m| (-rank(m).0, rank(m).1));
    matches
}

/// The picture's own palette as the colour scale, when it is in order.
///
/// Programs that draw an 8-bit spectrum into a GIF or PNG store its colour
/// table as the palette, so that the index of a pixel is its intensity. A
/// palette that was made afterwards from the colours of the picture has no
/// such order and is not used.
pub fn palette_scale(image: &SourceImage, area: PixelBox) -> Option<ColourScale> {
    let palette = image.palette.as_ref()?;
    let colours = &palette.colours;
    let part = area.of(View::new(&palette.index, image.height, image.width));
    let mut used = vec![0usize; colours.len()];
    for index in (0..part.rows).flat_map(|row| part.row(row)) {
        if let Some(count) = used.get_mut(usize::from(index)) {
            *count += 1;
        }
    }
    let total: usize = used.iter().sum();
    if total == 0 {
        return None;
    }
    let steps: Vec<f64> = colours.windows(2).map(|c| step(c[0].map(f64::from), c[1].map(f64::from))).collect();
    let mut best: Option<(f64, usize, usize)> = None;
    for (mut first, mut last) in segments(&steps.iter().map(|v| *v <= 32.0).collect::<Vec<_>>()) {
        // Entries of one repeated colour at the ends are unused ones.
        while first < last && steps[first] == 0.0 {
            first += 1;
        }
        while last > first && steps[last - 1] == 0.0 {
            last -= 1;
        }
        let share = used[first..=last].iter().sum::<usize>() as f64 / total as f64;
        if last - first >= 24 && best.is_none_or(|b| share > b.0) {
            best = Some((share, first, last));
        }
    }
    let (share, first, last) = best?;
    if share < 0.6 || used[first..=last].iter().filter(|count| **count > 0).count() < 12 {
        return None;
    }
    Some(ColourScale {
        index_range: Some((first as i64, last as i64)),
        ..ColourScale::new(ScaleKind::Palette, "Image palette", colours[first..=last].to_vec())
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ColourBar {
    pub area: PixelBox,
    pub vertical: bool,
}

/// A strip of changing colour, usually beside the plot.
pub fn find_colour_bar(rgb: Pixels, areas: &[PlotArea]) -> Option<ColourBar> {
    let colour = background_colour(rgb);
    let mut drawn: Vec<bool> =
        (0..rgb.rows).flat_map(|row| rgb.row(row).map(move |c| contrast(c, colour) > 24)).collect();
    for (number, area) in areas.iter().enumerate() {
        if number == 0 || !looks_like_bar(rgb, area.data) {
            for row in area.frame.y0..area.frame.y1.min(rgb.rows) {
                drawn[row * rgb.cols + area.frame.x0..row * rgb.cols + area.frame.x1].fill(false);
            }
        }
    }
    let mask = View::new(&drawn, rgb.rows, rgb.cols);
    let mut best: Option<ColourBar> = None;
    let mut longest = 0;
    for vertical in [true, false] {
        let (mask, picture) = if vertical { (mask, rgb) } else { (mask.turned(), rgb.turned()) };
        for area in bar_candidates(mask, picture) {
            if area.height() > longest {
                longest = area.height();
                let area = if vertical { area } else { PixelBox::new(area.y0, area.x0, area.y1, area.x1) };
                best = Some(ColourBar { area, vertical });
            }
        }
    }
    best
}

fn looks_like_bar(rgb: Pixels, area: PixelBox) -> bool {
    area.height() > 4 * area.width() && bar_colours(area.of(rgb)).is_some()
}

fn bar_candidates(mask: View<bool>, picture: Pixels) -> Vec<PixelBox> {
    let (height, width) = (mask.rows, mask.cols);
    let (starts, ends) = longest_runs(mask.turned());
    let shortest = 24.max((0.12 * height as f64) as usize);
    let long: Vec<bool> = starts.iter().zip(&ends).map(|(start, end)| end - start >= shortest).collect();
    let mut out = Vec::new();
    for (left, right) in segments(&long) {
        let mut column = left;
        while column < right {
            // Neighbouring columns whose runs agree belong to one strip.
            let mut stop = column + 1;
            while stop < right
                && starts[stop].abs_diff(starts[stop - 1]) <= 2
                && ends[stop].abs_diff(ends[stop - 1]) <= 2
            {
                stop += 1;
            }
            if stop - column >= 5 && (stop - column) as f64 <= 0.12 * width as f64 {
                let mut top = median_position(starts[column..stop].iter().copied());
                let mut bottom = median_position(ends[column..stop].iter().copied());
                // A pale end can look like the background; the frame beside it does not.
                for side in (column.saturating_sub(3)..column).chain(stop..width.min(stop + 3)) {
                    if starts[side] <= top + 2
                        && ends[side] + 2 >= bottom
                        && (ends[side] - starts[side]) as f64 <= 1.6 * (bottom - top) as f64
                    {
                        (top, bottom) = (top.min(starts[side]), bottom.max(ends[side]));
                    }
                }
                let area = without_lines(picture, PixelBox::new(column, top, stop, bottom));
                if area.height() >= 24 && bar_colours(area.of(picture)).is_some() {
                    out.push(area);
                }
            }
            column = stop;
        }
    }
    out
}

/// The median colour of every row.
fn row_colours(view: Pixels) -> Vec<[f64; 3]> {
    (0..view.rows).map(|row| super::view::median_colour(view.row(row))).collect()
}

/// A colour bar without the frame around it.
fn without_lines(picture: Pixels, area: PixelBox) -> PixelBox {
    let part = area.of(picture);
    let turned = part.turned();
    let [left, top, right, bottom] = [turned, part, turned.flipped(), part.flipped()].map(|view| {
        let thickness = line_thickness(view);
        if thickness <= 4 { thickness } else { 0 }
    });
    let area =
        PixelBox::new(area.x0 + left, area.y0 + top, area.x1.saturating_sub(right), area.y1.saturating_sub(bottom));
    if area.width() == 0 || area.height() == 0 {
        return area;
    }
    let mut colours = row_colours(area.of(picture));
    let above = line_rows(&colours);
    colours.reverse();
    PixelBox::new(area.x0, area.y0 + above, area.x1, area.y1 - line_rows(&colours))
}

/// Rows at the start of a colour bar that belong to the line around it.
///
/// What is left of the line is a jump within the first few rows. A bar of a
/// few plain colours jumps too, but not that close to its end.
fn line_rows(colours: &[[f64; 3]]) -> usize {
    if colours.len() < 24 {
        return 0;
    }
    let steps: Vec<f64> = colours.windows(2).map(|pair| step(pair[0], pair[1])).collect();
    let limit = (4.0 * median(steps.clone())).max(30.0);
    steps[..4].iter().rposition(|v| *v > limit).map_or(0, |last| last + 1)
}

/// One colour a row of an upright strip, or None when it is not a colour bar.
fn bar_colours(part: Pixels) -> Option<Vec<[f64; 3]>> {
    if part.rows < 16 || part.cols < 3 {
        return None;
    }
    let edge = (0.2 * part.cols as f64) as usize;
    let middle = part.part(0..part.rows, edge..part.cols - edge);
    let colours = row_colours(middle);
    let even = |row: usize| median(middle.row(row).map(|c| step(c.map(f64::from), colours[row])).collect()) <= 12.0;
    let smooth = colours.windows(2).map(|pair| step(pair[0], pair[1]) <= 24.0);
    let distinct: BTreeSet<u32> = colours.iter().map(|c| pack(c.map(|v| v as u8 >> 3))).collect();
    if share((0..part.rows).map(even)) < 0.9 || share(smooth) < 0.9 || distinct.len() < 10 {
        return None;
    }
    Some(colours)
}

/// The scale of a colour bar; its lower or left end is weak unless `reverse`.
pub fn colour_bar_scale(
    image: &SourceImage,
    bar: ColourBar,
    ends: Option<(f64, f64)>,
    unit: &str,
    reverse: bool,
) -> Result<ColourScale, String> {
    let part = bar.area.clipped(image.width, image.height).of(image.pixels());
    let part = if bar.vertical { part } else { part.turned() };
    if part.rows < 8 || part.cols < 1 {
        return Err("The colour bar is too small.".into());
    }
    let edge = (0.2 * part.cols as f64) as usize;
    let mut colours = row_colours(part.part(0..part.rows, edge..part.cols - edge));
    without_edge_colours(&mut colours);
    if bar.vertical {
        colours.reverse();
    }
    let colours = colours.into_iter().map(|c| c.map(|v| v.round_ties_even() as u8)).collect();
    Ok(ColourScale {
        low: ends.map(|e| e.0),
        high: ends.map(|e| e.1),
        unit: unit.to_owned(),
        reverse,
        ..ColourScale::new(ScaleKind::Bar, "Colour bar", colours)
    })
}

/// Values of the first and last colour of a bar, from two or more of its labels.
pub fn bar_end_values(bar: ColourBar, points: &[AxisPoint]) -> Result<(f64, f64), String> {
    let fit = fit_axis(points, Scale::Linear)?;
    let area = bar.area;
    let (first, last) = if bar.vertical { (area.y1 - 1, area.y0) } else { (area.x0, area.x1 - 1) };
    Ok((fit.value(first as f64), fit.value(last as f64)))
}

/// Tick marks along a colour bar.
pub fn find_bar_ticks(rgb: Pixels, bar: ColourBar) -> Ticks {
    let area = bar.area;
    let around = PixelBox::new(area.x0.saturating_sub(2), area.y0.saturating_sub(2), area.x1 + 2, area.y1 + 2);
    find_ticks(rgb, around.clipped(rgb.cols, rgb.rows), if bar.vertical { Axis::Frequency } else { Axis::Time })
}

/// Intensity levels from 0 (weak) to 1 (strong), and how well the colours fit.
pub(super) struct Levels {
    pub level: Vec<f32>,
    pub distance: Vec<f32>,
    /// Pixels whose colour stands for two different levels.
    pub ambiguous: Vec<bool>,
}

/// The level of every pixel in `area`.
pub(super) fn read_levels(image: &SourceImage, area: PixelBox, scale: &ColourScale) -> Result<Levels, String> {
    let part = area.of(image.pixels());
    let colours = (0..part.rows).flat_map(|row| part.row(row));
    let size = part.rows * part.cols;
    let mut levels =
        Levels { level: Vec::with_capacity(size), distance: Vec::with_capacity(size), ambiguous: vec![false; size] };
    match scale.kind {
        ScaleKind::Palette => {
            let (Some(palette), Some((first, last))) = (&image.palette, scale.index_range) else {
                return Err("This image has no palette. Choose another colour scale.".into());
            };
            let index = area.of(View::new(&palette.index, image.height, image.width));
            for value in (0..index.rows).flat_map(|row| index.row(row)) {
                let level = (f64::from(value) - first as f64) / (last - first) as f64;
                levels.level.push(level as f32);
                levels.distance.push(if (0.0..=1.0).contains(&level) { 0.0 } else { 100.0 });
            }
        }
        ScaleKind::Brightness => {
            for colour in colours {
                let [l, a, b] = rgb_to_lab(colour.map(f64::from));
                levels.level.push((l / 100.0) as f32);
                levels.distance.push(a.hypot(b) as f32);
            }
            // Brightness says nothing about colour, so only a grey picture can
            // show that something coloured was drawn over it.
            if median(levels.distance.iter().map(|v| f64::from(*v)).collect()) > 6.0 {
                levels.distance.fill(0.0);
            }
        }
        ScaleKind::Map | ScaleKind::Bar => {
            let table = LevelTable::new(&scale.colours)?;
            // Every colour is looked up once, however many pixels have it.
            let mut known: HashMap<u32, (f32, f32, bool)> = HashMap::new();
            levels.ambiguous.clear();
            for colour in colours {
                let (level, distance, repeated) = *known.entry(pack(colour)).or_insert_with(|| table.look_up(colour));
                levels.level.push(level);
                levels.distance.push(distance);
                levels.ambiguous.push(repeated);
            }
        }
    }
    let turn = scale.reverse && !scale.calibrated();
    for level in &mut levels.level {
        *level = level.clamp(0.0, 1.0);
        if turn {
            *level = 1.0 - *level;
        }
    }
    Ok(levels)
}

/// The colours of a scale in fine steps, with the level each stands for.
struct LevelTable {
    colours: ColourIndex,
    level: Vec<f64>,
    repeated: Vec<bool>,
}

impl LevelTable {
    fn new(colours: &[[u8; 3]]) -> Result<Self, String> {
        if colours.len() < 2 {
            return Err("The colour scale needs at least two colours.".into());
        }
        let count = (2 * colours.len()).clamp(512, 2048);
        let table: Vec<[f64; 3]> = colours.iter().map(|c| c.map(f64::from)).collect();
        let index = ColourIndex::new(resample(&table, count).into_iter());
        let lab = &index.lab;

        // A run of equal colours at an end of the scale is that end, not its middle.
        let last = count as f64 - 1.0;
        let mut level = vec![0.0; count];
        let mut start = 0;
        for i in 1..=count {
            if i < count && distance(lab[i], lab[i - 1]) < 0.05 {
                continue;
            }
            level[start..i].fill(match (start, i) {
                (0, _) => 0.0,
                (_, end) if end == count => 1.0,
                _ => 0.5 * (start + i - 1) as f64 / last,
            });
            start = i;
        }
        let far = 0.08 * count as f64;
        let repeated = (0..count)
            .map(|i| (0..count).any(|k| i.abs_diff(k) as f64 > far && distance(lab[i], lab[k]) < 3.0))
            .collect();
        Ok(LevelTable { colours: index, level, repeated })
    }

    fn look_up(&self, colour: [u8; 3]) -> (f32, f32, bool) {
        let (place, distance) = self.colours.nearest(rgb_to_lab(colour.map(f64::from)));
        (self.level[place] as f32, distance as f32, self.repeated[place])
    }
}
