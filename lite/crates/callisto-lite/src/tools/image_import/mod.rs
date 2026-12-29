//! File → Import from Image... (`src/ui/radio/dialogs/image_import_dialog.py`):
//! a picture of a dynamic spectrum becomes a FITS file.
//!
//! The left side shows the picture and, below it, the spectrum rebuilt from it.
//! The right side leads through four steps: the plot area, the axes, the
//! intensity and the observation. The program finds the plot, its ticks and
//! its colours; the values at the ticks are typed. All of the work is done by
//! `callisto_core::radio::image_spectrum`.
//!
//! This file holds what the window knows and does, [`view`] draws it.

mod canvas;
pub mod layouts;
#[cfg(test)]
mod tests;
mod view;

use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::{Duration, Instant};

use callisto_core::radio::image_spectrum::axes::{better_scale, format_clock, parse_clock, unwrap_times};
use callisto_core::radio::image_spectrum::colours::{
    ColormapMatch, bar_end_values, colormap_colours, colour_bar_scale, find_bar_ticks, find_colour_bar,
    known_colormaps, match_colormaps, palette_scale,
};
use callisto_core::radio::image_spectrum::file::write_image_spectrum;
use callisto_core::radio::image_spectrum::names::{guess_quicklook, hints_from_name, suggested_fit_name};
use callisto_core::radio::image_spectrum::picture::{is_image_path, load_image};
use callisto_core::radio::image_spectrum::plot_area::{find_plot_areas, find_ticks};
use callisto_core::radio::image_spectrum::{
    Axis, AxisFit, AxisPoint, ColourBar, ColourScale, FrequencyBand, ImageImportSettings, ImageSpectrum, PixelBox,
    PlotArea, Scale, ScaleKind, SourceImage, Ticks, axes::fit_axis, convert_image,
};
use chrono::NaiveDate;
use egui::Id;

use crate::downloads::Question;
use crate::downloads::jobs::Job;
use crate::figure_view::FigureView;
use crate::i18n::{joined, mark, shown, text, tr};
use crate::session::{Notice, NoticeKind};
use crate::ui::dialogs::InputDialog;
use canvas::{CanvasEvent, CanvasMode, ImageCanvas, RegionKind};
use layouts::{Layout, LayoutBand, LayoutBar, LayoutPoint, Layouts};

/// The files that can be opened.
const IMAGE_ENDINGS: [&str; 7] = ["png", "jpg", "jpeg", "gif", "tif", "tiff", "bmp"];
/// The frequency units and what they are in MHz.
const FREQUENCY_UNITS: [(&str, f64); 3] = [("kHz", 1e-3), ("MHz", 1.0), ("GHz", 1e3)];
const PREVIEW_DELAY: Duration = Duration::from_millis(350);

/// What the main window does for the import window.
#[derive(Clone, Debug, PartialEq)]
pub enum ImageImportAction {
    Close,
    /// A FITS file was written and should be opened.
    Open(PathBuf),
}

/// What a click or a drag in the picture is for.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Area,
    Band,
    Excluded,
    Bar,
    Time,
    Frequency,
    BarPoint,
}

/// An edge of the data area that a point stands for instead of a tick mark.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Edge {
    Left,
    Right,
    Top,
    Bottom,
}

impl Edge {
    const ALL: [Edge; 4] = [Edge::Left, Edge::Right, Edge::Top, Edge::Bottom];

    fn key(self) -> &'static str {
        match self {
            Edge::Left => "left",
            Edge::Right => "right",
            Edge::Top => "top",
            Edge::Bottom => "bottom",
        }
    }

    fn from_key(key: &str) -> Option<Edge> {
        Edge::ALL.into_iter().find(|edge| edge.key() == key)
    }

    fn name(self) -> &'static str {
        match self {
            Edge::Left => tr("Left edge"),
            Edge::Right => tr("Right edge"),
            Edge::Top => tr("Top edge"),
            Edge::Bottom => tr("Bottom edge"),
        }
    }

    /// Where the data begin or end. Pixel numbers mean the middle of a pixel.
    fn place(self, area: PixelBox) -> f64 {
        let edge = match self {
            Edge::Left => area.x0,
            Edge::Right => area.x1,
            Edge::Top => area.y0,
            Edge::Bottom => area.y1,
        };
        edge as f64 - 0.5
    }
}

/// A place on an axis and the text typed for it. One with an edge moves with it.
#[derive(Clone, Debug, PartialEq)]
struct Place {
    pixel: f64,
    text: String,
    edge: Option<Edge>,
}

impl Place {
    fn at(pixel: f64) -> Place {
        Place { pixel, text: String::new(), edge: None }
    }

    fn typed(&self) -> Option<&str> {
        Some(self.text.trim()).filter(|text| !text.is_empty())
    }
}

/// A plot area with its frequency labels as they were typed.
#[derive(Clone, Debug)]
struct Band {
    frame: PixelBox,
    area: PixelBox,
    ticks: Ticks,
    points: Vec<Place>,
    scale: Scale,
}

/// The parts that a conversion needs. "Convert and Open" leads to the first one that is missing.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Part {
    Image,
    Area,
    Time,
    Frequency(usize),
    Colours,
    Date,
}

/// Something still has to be typed or drawn; the text says what.
#[derive(Clone, Debug, PartialEq)]
struct Missing {
    text: String,
    part: Part,
}

/// What the clipboard holds for "Paste".
#[derive(Clone, Debug, PartialEq)]
pub enum Pasted {
    File(PathBuf),
    /// Width, height and RGBA bytes.
    Picture(usize, usize, Vec<u8>),
    Nothing,
}

pub struct ImageImportWindow {
    image: Option<Arc<SourceImage>>,
    areas: Vec<PlotArea>,
    bands: Vec<Band>,
    current: usize,
    time_ticks: Ticks,
    excluded: Vec<PixelBox>,
    bar: Option<ColourBar>,
    bar_ticks: Ticks,
    palette: Option<ColourScale>,
    matches: Vec<ColormapMatch>,
    /// The times were filled in from the file name.
    guessed: bool,
    mode: Option<Mode>,

    // What is typed and chosen on the right side.
    clock: bool,
    times: Vec<Place>,
    /// Index into [`FREQUENCY_UNITS`].
    unit: usize,
    colours: ScaleKind,
    colormap: &'static str,
    bar_points: Vec<Place>,
    bar_unit: String,
    reverse: bool,
    station: String,
    date: String,
    file_name: String,
    name_edited: bool,
    folder: String,

    spectrum: Option<ImageSpectrum>,
    mostly_strong: bool,
    /// What is missing or wrong, in English.
    problem: String,
    /// When the preview is renewed.
    due: Option<Instant>,
    job: Option<Job<(), Result<ImageSpectrum, String>>>,
    again: bool,

    layouts: Layouts,
    layouts_changed: bool,
    /// The layout that is chosen, "" for none.
    layout: String,

    canvas: ImageCanvas,
    preview: FigureView,
    /// Size and theme the preview was drawn for.
    preview_for: Option<(egui::Vec2, bool)>,
    open_sections: [bool; 4],
    panel_w: f32,
    /// The picture's share of the height it has with the preview.
    split: f32,
    scroll: f32,
    content_h: f32,
    /// The field or button that gets the focus next, and the one that had it last.
    focus: Option<Id>,
    focused: Option<Id>,
    /// The place of a field that just got the focus.
    reveal: Option<egui::Rect>,
    /// The text fields drawn in this frame.
    fields: Vec<Id>,
    /// The V key was pressed as a letter, so its release does not mean "Paste".
    letter_v: bool,
    notices: Vec<Notice>,
    ask_name: Option<InputDialog>,
    overwrite: Option<(Question, PathBuf)>,
    written: Option<PathBuf>,
}

impl ImageImportWindow {
    /// `layouts` are the saved ones, as [`Layouts::json`] writes them.
    pub fn new(layouts: &str) -> Self {
        let mut window = ImageImportWindow {
            image: None,
            areas: Vec::new(),
            bands: Vec::new(),
            current: 0,
            time_ticks: Ticks::default(),
            excluded: Vec::new(),
            bar: None,
            bar_ticks: Ticks::default(),
            palette: None,
            matches: Vec::new(),
            guessed: false,
            mode: None,
            clock: true,
            times: Vec::new(),
            unit: 1,
            colours: ScaleKind::Bar,
            colormap: "",
            bar_points: Vec::new(),
            bar_unit: String::new(),
            reverse: false,
            station: String::new(),
            date: String::new(),
            file_name: String::new(),
            name_edited: false,
            folder: String::new(),
            spectrum: None,
            mostly_strong: false,
            problem: String::new(),
            due: None,
            job: None,
            again: false,
            layouts: Layouts::read(layouts),
            layouts_changed: false,
            layout: String::new(),
            canvas: ImageCanvas::default(),
            preview: FigureView::default(),
            preview_for: None,
            open_sections: [true; 4],
            panel_w: 380.0,
            split: 0.6,
            scroll: 0.0,
            content_h: 0.0,
            focus: None,
            focused: None,
            reveal: None,
            fields: Vec::new(),
            letter_v: false,
            notices: Vec::new(),
            ask_name: None,
            overwrite: None,
            written: None,
        };
        window.find_colours();
        window
    }

    /// The layouts to store, once after they changed.
    pub fn take_changed_layouts(&mut self) -> Option<String> {
        std::mem::take(&mut self.layouts_changed).then(|| self.layouts.json())
    }

    /// The last result, or None while something is missing.
    pub fn spectrum(&self) -> Option<&ImageSpectrum> {
        self.spectrum.as_ref()
    }

    /// What is missing or wrong, in English.
    pub fn problem(&self) -> &str {
        &self.problem
    }

    /// Whether the preview shows the present settings.
    pub fn settled(&self) -> bool {
        self.due.is_none() && self.job.is_none()
    }

    fn warn(&mut self, title: &'static str, text: String) {
        self.notices.push(Notice { kind: NoticeKind::Warning, title: title.into(), text });
    }

    // ----------------------------------------------------- opening a picture

    /// Open a picture and look for its plot.
    pub fn open_path(&mut self, path: &Path) -> bool {
        match load_image(path) {
            Ok(image) => {
                let path = std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf());
                let folder = path.parent().map(|folder| folder.to_string_lossy().into_owned()).unwrap_or_default();
                self.set_image(image, folder);
                true
            }
            Err(error) => {
                self.warn(mark("Open Image"), error);
                false
            }
        }
    }

    /// Open the picture on the clipboard, or a picture file that was copied.
    pub fn paste(&mut self, pasted: Pasted) -> bool {
        let (width, height, rgba) = match pasted {
            Pasted::File(path) => return self.open_path(&path),
            Pasted::Picture(width, height, rgba) => (width, height, rgba),
            Pasted::Nothing => {
                self.notices.push(Notice {
                    kind: NoticeKind::Information,
                    title: "Paste".into(),
                    text: "There is no image on the clipboard.".into(),
                });
                return false;
            }
        };
        match SourceImage::from_rgba(width, height, &rgba, "pasted.png") {
            Ok(image) => {
                let folder = if self.folder.is_empty() { documents() } else { self.folder.clone() };
                self.set_image(image, folder);
                true
            }
            Err(error) => {
                self.warn(mark("Paste"), error);
                false
            }
        }
    }

    fn set_image(&mut self, image: SourceImage, folder: String) {
        let hints = hints_from_name(&image.name);
        self.canvas.set_image(&image);
        self.image = Some(Arc::new(image));
        self.excluded.clear();
        self.name_edited = false;
        self.station = hints.station;
        self.date = hints.observed_on.map(|day| day.to_string()).unwrap_or_default();
        self.folder = folder;
        self.detect();
        self.apply_chosen_layout();
    }

    // ------------------------------------------------------------- detection

    /// Find the plot, its ticks and its colours, and start over with them.
    fn detect(&mut self) {
        let Some(image) = self.image.clone() else { return };
        self.areas = find_plot_areas(image.pixels());
        self.bar = find_colour_bar(image.pixels(), &self.areas);
        self.find_ticks_of_bar();
        self.use_area(self.areas.first().copied());
    }

    fn find_ticks_of_bar(&mut self) {
        self.bar_ticks = match (&self.image, self.bar) {
            (Some(image), Some(bar)) => find_bar_ticks(image.pixels(), bar),
            _ => Ticks::default(),
        };
    }

    fn frequency_ticks(&self, frame: PixelBox) -> Ticks {
        self.image.as_ref().map(|image| find_ticks(image.pixels(), frame, Axis::Frequency)).unwrap_or_default()
    }

    fn band_of(&self, area: PlotArea) -> Band {
        let ticks = self.frequency_ticks(area.frame);
        let points = places(&ticks, area.data, Axis::Frequency);
        Band { frame: area.frame, area: area.data, ticks, points, scale: Scale::Linear }
    }

    /// One plot area with everything that is found around it.
    fn use_area(&mut self, area: Option<PlotArea>) {
        let Some(image) = self.image.clone() else { return };
        self.mode = None;
        self.current = 0;
        self.bands = area.map(|area| self.band_of(area)).into_iter().collect();
        self.find_time_ticks();
        self.times = self.time_places();
        self.bar_points = ends(&self.bar_ticks);
        self.bar_unit.clear();
        self.clock = true;
        let guess = area.and_then(|area| guess_quicklook(&image, area, &self.time_ticks, &self.bar_ticks));
        self.guessed = guess.is_some();
        if let Some(guess) = guess {
            for (place, value) in self.times.iter_mut().zip([guess.times.0, guess.times.1]) {
                place.text = format_clock(value, 0);
            }
            if let Some((first, last)) = guess.bar {
                for (place, value) in self.bar_points.iter_mut().zip([first, last]) {
                    place.text = value.to_string();
                }
                self.bar_unit = "dB".into();
            }
        }
        self.find_colours();
        self.changed();
    }

    /// Stacked bands share the time axis under the lowest one.
    fn lowest(&self) -> Option<usize> {
        // The first of several at the same height.
        (0..self.bands.len()).rev().max_by_key(|i| self.bands[*i].frame.y1)
    }

    fn find_time_ticks(&mut self) {
        self.time_ticks = match (&self.image, self.lowest()) {
            (Some(image), Some(lowest)) => find_ticks(image.pixels(), self.bands[lowest].frame, Axis::Time),
            _ => Ticks::default(),
        };
    }

    fn time_places(&self) -> Vec<Place> {
        self.lowest().map(|i| places(&self.time_ticks, self.bands[i].area, Axis::Time)).unwrap_or_default()
    }

    /// Look for the time axis again; times that are typed keep their places.
    fn renew_time_places(&mut self) {
        self.find_time_ticks();
        if self.times.iter().all(|place| place.typed().is_none()) {
            self.times = self.time_places();
        }
    }

    /// Move the data area, and with it the points that stand for its edges.
    fn set_band_area(&mut self, index: usize, area: PixelBox) {
        let old = self.bands[index].area;
        if self.lowest() == Some(index) {
            move_points(&mut self.times, old, area);
        }
        move_points(&mut self.bands[index].points, old, area);
        self.bands[index].area = area;
    }

    /// What the colours can be read from, and the likeliest choice.
    fn find_colours(&mut self) {
        (self.palette, self.matches) = (None, Vec::new());
        if let (Some(image), Some(band)) = (&self.image, self.bands.first()) {
            self.palette = palette_scale(image, band.area);
            self.matches = match_colormaps(image, band.area);
        }
        self.colormap = self.matches.first().map_or("", |best| best.name);
        self.colours = if self.bar.is_some() {
            ScaleKind::Bar
        } else if self.palette.is_some() {
            ScaleKind::Palette
        } else if self.matches.first().is_some_and(|best| best.share >= 0.9) {
            ScaleKind::Map
        } else {
            ScaleKind::Brightness
        };
        self.reverse = false;
    }

    /// The kinds of colour scale to choose from.
    fn colour_kinds(&self) -> Vec<ScaleKind> {
        let mut kinds = vec![ScaleKind::Bar, ScaleKind::Palette, ScaleKind::Map, ScaleKind::Brightness];
        kinds.retain(|kind| *kind != ScaleKind::Palette || self.palette.is_some());
        kinds
    }

    // ----------------------------------------------------------------- areas

    /// Start drawing a box or picking a point in the picture; again to stop.
    fn begin(&mut self, mode: Mode) {
        let begin = self.image.is_some() && self.mode != Some(mode);
        self.mode = begin.then_some(mode);
    }

    fn canvas_mode(&self) -> CanvasMode {
        match self.mode {
            None => CanvasMode::None,
            Some(Mode::Time | Mode::Frequency | Mode::BarPoint) => CanvasMode::Point,
            Some(_) => CanvasMode::Draw,
        }
    }

    fn canvas_event(&mut self, event: CanvasEvent) {
        match event {
            CanvasEvent::Cancelled => self.mode = None,
            CanvasEvent::Drawn(area) => self.box_drawn(area),
            CanvasEvent::Picked(x, y) => self.point_picked(x, y),
            CanvasEvent::Edited(kind, index, area) => {
                match kind {
                    RegionKind::Band if index < self.bands.len() => {
                        self.set_band_area(index, area);
                        self.current = index;
                    }
                    RegionKind::Excluded if index < self.excluded.len() => self.excluded[index] = area,
                    RegionKind::Bar => {
                        if let Some(bar) = &mut self.bar {
                            bar.area = area;
                        }
                    }
                    _ => {}
                }
                self.changed();
            }
        }
    }

    fn box_drawn(&mut self, area: PixelBox) {
        let mode = self.mode.take();
        match mode {
            Some(Mode::Area) => {
                let frame = self.detected_at(area).map_or(area, |found| found.frame);
                if self.bands.is_empty() {
                    self.use_area(Some(PlotArea { frame, data: area }));
                } else {
                    self.set_band_area(self.current, area);
                    let ticks = self.frequency_ticks(frame);
                    let band = &mut self.bands[self.current];
                    band.frame = frame;
                    band.ticks = ticks;
                    if band.points.iter().all(|place| place.typed().is_none()) {
                        band.points = places(&band.ticks, area, Axis::Frequency);
                    }
                    self.renew_time_places();
                }
            }
            Some(Mode::Band) => {
                let found = self.detected_at(area);
                self.append_band(found.unwrap_or(PlotArea { frame: area, data: area }));
            }
            Some(Mode::Excluded) => self.excluded.push(area),
            Some(Mode::Bar) => {
                self.bar = Some(ColourBar { area, vertical: area.height() >= area.width() });
                self.find_ticks_of_bar();
                self.bar_points = ends(&self.bar_ticks);
                self.colours = ScaleKind::Bar;
            }
            _ => {}
        }
        self.changed();
        if mode == Some(Mode::Area) {
            // The values at the axes come next, and nothing else says so.
            self.go_to_missing();
        }
    }

    /// The detected plot that a hand-drawn box means.
    fn detected_at(&self, area: PixelBox) -> Option<PlotArea> {
        self.areas.iter().copied().find(|found| {
            let frame = found.frame;
            let shared = PixelBox::new(
                area.x0.max(frame.x0),
                area.y0.max(frame.y0),
                area.x1.min(frame.x1),
                area.y1.min(frame.y1),
            );
            shared.area() as f64 >= 0.7 * area.area().max(frame.area()) as f64
        })
    }

    /// Join the next detected plot of the same width, or let the user draw one.
    fn add_band(&mut self) {
        let Some(first) = self.bands.first().map(|band| band.frame) else { return };
        if self.mode == Some(Mode::Band) {
            self.mode = None;
            return;
        }
        let next = self.areas.iter().copied().find(|area| {
            let same = area.frame.x0.abs_diff(first.x0) <= 8 && area.frame.x1.abs_diff(first.x1) <= 8;
            same && self.bands.iter().all(|band| band.frame != area.frame)
        });
        match next {
            Some(area) => {
                self.mode = None;
                self.append_band(area);
                self.changed();
            }
            None => self.mode = Some(Mode::Band),
        }
    }

    fn append_band(&mut self, area: PlotArea) {
        let mut band = self.band_of(area);
        band.scale = self.bands.first().map_or(Scale::Linear, |first| first.scale);
        self.bands.push(band);
        self.current = self.bands.len() - 1;
        self.renew_time_places();
    }

    fn remove_band(&mut self) {
        if self.bands.len() > 1 {
            self.bands.remove(self.current);
            self.current = self.current.saturating_sub(1);
            self.renew_time_places();
            self.changed();
        }
    }

    // ---------------------------------------------------------------- points

    fn point_picked(&mut self, x: f64, y: f64) {
        let mode = self.mode.take();
        let reach = 8.0 / f64::from(self.canvas.scale());
        let (id, points) = match mode {
            Some(Mode::Time) => {
                self.times.push(Place::at(nearest_tick(&self.time_ticks, x, reach)));
                (time_field(self.times.len() - 1), &self.times)
            }
            Some(Mode::Frequency) if self.current < self.bands.len() => {
                let band = &mut self.bands[self.current];
                band.points.push(Place::at(nearest_tick(&band.ticks, y, reach)));
                (frequency_field(self.current, band.points.len() - 1), &band.points)
            }
            Some(Mode::BarPoint) if self.bar.is_some() => {
                let along = if self.bar.is_some_and(|bar| bar.vertical) { y } else { x };
                self.bar_points.push(Place::at(nearest_tick(&self.bar_ticks, along, reach)));
                (bar_field(self.bar_points.len() - 1), &self.bar_points)
            }
            _ => return,
        };
        debug_assert!(!points.is_empty());
        self.focus = Some(id);
        self.changed();
    }

    fn time_axis_points(&self) -> Result<Vec<AxisPoint>, String> {
        let mut points = Vec::new();
        for place in &self.times {
            if let Some(text) = place.typed() {
                let value = if self.clock { parse_clock(text)? } else { number(text)? };
                points.push(AxisPoint { pixel: place.pixel, value });
            }
        }
        if points.len() < 2 {
            return Err(mark("Type the times of two time points.").into());
        }
        Ok(if self.clock { unwrap_times(&points) } else { points })
    }

    fn frequency_axis_points(&self, index: usize) -> Result<Vec<AxisPoint>, String> {
        let mut points = Vec::new();
        for place in &self.bands[index].points {
            if let Some(text) = place.typed() {
                points.push(AxisPoint { pixel: place.pixel, value: number(text)? * FREQUENCY_UNITS[self.unit].1 });
            }
        }
        match points.len() {
            0 | 1 if self.bands.len() > 1 => {
                Err(text!("Type the frequencies of two points for band {number}.", number = index + 1))
            }
            0 | 1 => Err(mark("Type the frequencies of two frequency points.").into()),
            _ => Ok(points),
        }
    }

    /// The time axis and the frequency axis of the chosen band, as far as they are typed.
    fn fits(&self) -> (Option<AxisFit>, Option<AxisFit>) {
        let time = self.time_axis_points().and_then(|points| fit_axis(&points, Scale::Linear)).ok();
        let frequency = self.bands.get(self.current).and_then(|band| {
            self.frequency_axis_points(self.current).and_then(|points| fit_axis(&points, band.scale)).ok()
        });
        (time, frequency)
    }

    /// The scale that the typed frequencies fit better than the chosen one.
    fn better_frequency_scale(&self) -> Option<Scale> {
        let band = self.bands.get(self.current)?;
        better_scale(&self.frequency_axis_points(self.current).ok()?).filter(|better| *better != band.scale)
    }

    fn passes_midnight(&self, time: &AxisFit) -> bool {
        let day = |pixel: usize| (time.value(pixel as f64) / 86400.0).floor();
        self.clock && self.bands.first().is_some_and(|band| day(band.area.x0) != day(band.area.x1 - 1))
    }

    // -------------------------------------------------------------- settings

    /// Two or more values of the colour bar were typed.
    fn bar_is_calibrated(&self) -> bool {
        self.bar_points.iter().filter(|place| place.typed().is_some()).count() >= 2
    }

    fn colour_scale(&self) -> Result<ColourScale, String> {
        let Some(image) = &self.image else { return Err(mark("Open an image first.").into()) };
        let with = |mut scale: ColourScale| {
            scale.reverse = self.reverse;
            scale
        };
        match self.colours {
            ScaleKind::Palette if self.palette.is_some() => self.palette.clone().map(with).ok_or_else(String::new),
            ScaleKind::Map => {
                let name =
                    if self.colormap.is_empty() { known_colormaps().next().unwrap_or("") } else { self.colormap };
                Ok(with(ColourScale::new(ScaleKind::Map, name, colormap_colours(name, 256)?)))
            }
            ScaleKind::Brightness => Ok(with(ColourScale::new(ScaleKind::Brightness, "Brightness", Vec::new()))),
            _ => {
                let Some(bar) = self.bar else {
                    let text = mark("Draw a box over the colour bar, or read the intensity from something else.");
                    return Err(text.into());
                };
                let mut points = Vec::new();
                for place in &self.bar_points {
                    if let Some(text) = place.typed() {
                        points.push(AxisPoint { pixel: place.pixel, value: number(text)? });
                    }
                }
                let ends = if points.len() >= 2 { Some(bar_end_values(bar, &points)?) } else { None };
                colour_bar_scale(image, bar, ends, self.bar_unit.trim(), self.reverse)
            }
        }
    }

    fn observed_on(&self) -> Result<Option<NaiveDate>, String> {
        let text = self.date.trim();
        if text.is_empty() {
            return Ok(None);
        }
        let full = text.len() == 10;
        let day = NaiveDate::parse_from_str(text, "%Y-%m-%d").ok().filter(|_| full);
        day.map(Some).ok_or_else(|| mark("Give the date as YYYY-MM-DD, or leave it empty.").into())
    }

    /// The settings as they stand, or everything that is missing or wrong.
    fn import_settings(&self) -> Result<ImageImportSettings, Missing> {
        let missing = |text: &'static str, part| Err(Missing { text: text.into(), part });
        let Some(image) = &self.image else { return missing(mark("Open an image first."), Part::Image) };
        if self.bands.is_empty() {
            let text = mark("No plot was found. Press Draw Area and drag a box over the data.");
            return missing(text, Part::Area);
        }
        let mut texts: Vec<String> = Vec::new();
        let mut first = None;
        let mut note = |text: String, part: Part| {
            first.get_or_insert(part);
            if !texts.contains(&text) {
                texts.push(text);
            }
        };
        let checked = |points: Result<Vec<AxisPoint>, String>, scale| {
            points.and_then(|points| fit_axis(&points, scale).map(|_| points))
        };
        let time_points =
            checked(self.time_axis_points(), Scale::Linear).map_err(|text| note(text, Part::Time)).unwrap_or_default();
        let mut bands = Vec::new();
        for (index, band) in self.bands.iter().enumerate() {
            match checked(self.frequency_axis_points(index), band.scale) {
                Ok(points) => bands.push(FrequencyBand { area: band.area, points, scale: band.scale }),
                Err(text) => note(text, Part::Frequency(index)),
            }
        }
        let colours = self.colour_scale().map_err(|text| note(text, Part::Colours)).ok();
        let observed_on = self.observed_on().map_err(|text| note(text, Part::Date)).unwrap_or_default();
        let Some(colours) = colours.filter(|_| first.is_none()) else {
            return Err(Missing { text: joined(" ", texts), part: first.unwrap_or(Part::Colours) });
        };
        Ok(ImageImportSettings {
            bands,
            time_points,
            colours,
            excluded: self.excluded.clone(),
            clock_times: self.clock,
            station: self.station.trim().to_owned(),
            focus_code: hints_from_name(&image.name).focus_code,
            observed_on,
        })
    }

    /// Put the cursor where the next thing has to be typed or drawn.
    fn go_to_missing(&mut self) {
        let Err(missing) = self.import_settings() else { return };
        if let Part::Frequency(band) = missing.part {
            self.current = band;
        }
        // The field to type in next: the first empty one, else the first one.
        let open = |points: &[Place]| {
            points.iter().position(|place| place.typed().is_none()).or((!points.is_empty()).then_some(0))
        };
        let (section, id) = match missing.part {
            Part::Image => return,
            Part::Area => (0, button_id(Mode::Area)),
            Part::Time => (1, open(&self.times).map_or(button_id(Mode::Time), time_field)),
            Part::Frequency(band) => {
                let field = open(&self.bands[band].points).map(|i| frequency_field(band, i));
                (1, field.unwrap_or(button_id(Mode::Frequency)))
            }
            Part::Colours => (2, button_id(Mode::Bar)),
            Part::Date => (3, date_field()),
        };
        self.open_sections[section] = true;
        self.focus = Some(id);
    }

    // --------------------------------------------------------------- preview

    /// Something that the result depends on was changed.
    fn changed(&mut self) {
        self.due = Some(Instant::now() + PREVIEW_DELAY);
    }

    /// Takes a finished preview, and starts the next one when it is time.
    fn renew_preview(&mut self, ctx: &egui::Context) {
        if let Some(job) = &mut self.job
            && let (_, Some(result)) = job.poll()
        {
            self.job = None;
            if !std::mem::take(&mut self.again) {
                self.set_result(result);
            } else if self.due.is_none() {
                self.due = Some(Instant::now());
            }
        }
        let Some(due) = self.due else { return };
        let now = Instant::now();
        if now < due {
            ctx.request_repaint_after(due - now);
            return;
        }
        self.due = None;
        if self.job.is_some() {
            self.again = true;
            return;
        }
        match (self.import_settings(), &self.image) {
            (Err(missing), _) => self.set_result(Err(missing.text)),
            (Ok(settings), Some(image)) if !self.is_shown(&settings) => {
                let image = image.clone();
                self.job = Some(Job::spawn(ctx, move |_| convert_image(&image, &settings)));
            }
            _ => {}
        }
    }

    fn is_shown(&self, settings: &ImageImportSettings) -> bool {
        self.problem.is_empty() && self.spectrum.as_ref().is_some_and(|spectrum| spectrum.settings == *settings)
    }

    fn set_result(&mut self, result: Result<ImageSpectrum, String>) {
        (self.spectrum, self.problem) = match result {
            Ok(spectrum) => (Some(spectrum), String::new()),
            Err(problem) => (None, problem),
        };
        self.preview_for = None;
        self.preview.clear();
        self.mostly_strong = self.spectrum.as_ref().is_some_and(ImageSpectrum::mostly_strong);
        if let Some(spectrum) = &self.spectrum
            && !self.name_edited
        {
            self.file_name = suggested_fit_name(&spectrum.settings, spectrum.start_seconds, &spectrum.source_name);
        }
    }

    /// Convert with the present settings and show the result, without the delay.
    pub fn convert_now(&mut self) -> bool {
        self.due = None;
        // A preview that is still running is out of date by now.
        (self.job, self.again) = (None, false);
        match self.import_settings() {
            Err(missing) => self.set_result(Err(missing.text)),
            Ok(settings) if self.is_shown(&settings) => {}
            Ok(settings) => {
                if let Some(image) = self.image.clone() {
                    self.set_result(convert_image(&image, &settings));
                }
            }
        }
        self.spectrum.is_some()
    }

    // --------------------------------------------------------------- layouts

    fn choose_layout(&mut self, name: String) {
        self.layout = name;
        if self.image.is_none() {
            return;
        }
        if self.layout.is_empty() {
            self.detect();
        } else {
            self.apply_chosen_layout();
        }
    }

    fn ask_layout_name(&mut self) {
        let mut dialog = InputDialog::text("Save Layout", "Name of the layout");
        dialog.text = if self.layout.is_empty() { self.station.trim().to_owned() } else { self.layout.clone() };
        self.ask_name = Some(dialog);
    }

    fn save_layout(&mut self, name: &str) {
        let name = name.trim();
        if let Some(layout) = self.layout_state().filter(|_| !name.is_empty()) {
            self.layouts.save(name, &layout);
            self.layouts_changed = true;
            self.layout = name.to_owned();
        }
    }

    fn delete_layout(&mut self) {
        self.layouts.delete(&self.layout);
        self.layouts_changed = true;
        self.layout.clear();
    }

    /// What the next picture of this kind shares with this one.
    fn layout_state(&self) -> Option<Layout> {
        let image = self.image.as_ref()?;
        let (width, height) = (image.width as f64, image.height as f64);
        let place =
            |b: PixelBox| [b.x0 as f64 / width, b.y0 as f64 / height, b.x1 as f64 / width, b.y1 as f64 / height];
        let edge = |place: &Place| place.edge.map_or("", Edge::key).to_owned();
        let bands = self.bands.iter().map(|band| LayoutBand {
            frame: place(band.frame),
            area: place(band.area),
            scale: band.scale.key().to_owned(),
            points: band
                .points
                .iter()
                .map(|p| LayoutPoint { place: (p.pixel + 0.5) / height, text: p.text.trim().into(), edge: edge(p) })
                .collect(),
        });
        let bar = self.bar.map(|bar| {
            let along = if bar.vertical { height } else { width };
            let points = self.bar_points.iter().map(|p| ((p.pixel + 0.5) / along, p.text.trim().to_owned()));
            LayoutBar { area: place(bar.area), vertical: bar.vertical, points: points.collect() }
        });
        Some(Layout {
            bands: bands.collect(),
            times: self.times.iter().map(|p| (p.pixel + 0.5) / width).collect(),
            time_edges: Some(self.times.iter().map(edge).collect()),
            clock: self.clock,
            frequency_unit: Some(FREQUENCY_UNITS[self.unit].0.to_owned()),
            excluded: Some(self.excluded.iter().map(|area| place(*area)).collect()),
            colours: Some(self.colours.key().to_owned()),
            colormap: Some(self.colormap.to_owned()).filter(|name| !name.is_empty()),
            reverse: self.reverse,
            bar,
            unit: Some(self.bar_unit.trim().to_owned()),
            station: Some(self.station.trim().to_owned()),
        })
    }

    fn apply_chosen_layout(&mut self) {
        match self.layouts.get(&self.layout) {
            None => {}
            Some(Ok(layout)) => self.apply_layout(&layout),
            Some(Err(_)) => self.warn(mark("Layout"), mark("This layout could not be read.").into()),
        }
    }

    /// Fill in a saved layout; what it cannot supply stays as it was detected.
    fn apply_layout(&mut self, layout: &Layout) {
        let Some(image) = self.image.clone() else { return };
        if layout.bands.is_empty() {
            return;
        }
        let (width, height) = (image.width as f64, image.height as f64);
        let area = |[x0, y0, x1, y1]: layouts::Corners| {
            let at = |v: f64| v.round_ties_even().max(0.0) as usize;
            PixelBox::new(at(x0 * width), at(y0 * height), at(x1 * width), at(y1 * height))
                .clipped(image.width, image.height)
        };
        let bands: Vec<Band> = layout
            .bands
            .iter()
            .map(|raw| {
                let (frame, data) = (area(raw.frame), area(raw.area));
                let point = |p: &LayoutPoint| Place {
                    pixel: p.place * height - 0.5,
                    text: p.text.clone(),
                    edge: Edge::from_key(&p.edge),
                };
                let mut points: Vec<Place> = raw.points.iter().map(point).collect();
                move_points(&mut points, data, data);
                let scale = if raw.scale == Scale::Log.key() { Scale::Log } else { Scale::Linear };
                Band { frame, area: data, ticks: self.frequency_ticks(frame), points, scale }
            })
            .collect();
        let edges = layout.time_edges.clone().unwrap_or_default();
        let mut times: Vec<Place> = layout
            .times
            .iter()
            .enumerate()
            .map(|(i, place)| Place {
                pixel: place * width - 0.5,
                text: String::new(),
                edge: edges.get(i).and_then(|key| Edge::from_key(key)),
            })
            .collect();

        // Times that were filled in from the file name stay when the ticks are the same.
        let same = self.times.len() == times.len()
            && self.times.iter().zip(&times).all(|(a, b)| (a.pixel - b.pixel).abs() <= 2.0);
        (self.bands, self.current) = (bands, 0);
        self.excluded = layout.excluded.iter().flatten().map(|corners| area(*corners)).collect();
        self.bar = layout.bar.as_ref().map(|bar| ColourBar { area: area(bar.area), vertical: bar.vertical });
        self.find_ticks_of_bar();
        self.find_time_ticks();
        self.find_colours();
        if !same {
            if let Some(lowest) = self.lowest() {
                let data = self.bands[lowest].area;
                move_points(&mut times, data, data);
            }
            self.times = times;
            self.guessed = false;
        }
        self.clock = layout.clock;
        let unit = layout.frequency_unit.as_deref();
        self.unit = FREQUENCY_UNITS.iter().position(|(name, _)| Some(*name) == unit).unwrap_or(0);
        self.bar_points = layout
            .bar
            .iter()
            .flat_map(|bar| {
                let along = if bar.vertical { height } else { width };
                bar.points.iter().map(move |(place, text)| Place {
                    pixel: place * along - 0.5,
                    text: text.clone(),
                    edge: None,
                })
            })
            .collect();
        self.bar_unit = layout.unit.clone().unwrap_or_default();
        if let Some(kind) = layout.colours.as_deref().and_then(ScaleKind::from_key)
            && self.colour_kinds().contains(&kind)
        {
            self.colours = kind;
        }
        if let Some(found) = self.matches.iter().find(|found| Some(found.name) == layout.colormap.as_deref()) {
            self.colormap = found.name;
        }
        self.reverse = layout.reverse;
        if self.station.trim().is_empty() {
            self.station = layout.station.clone().unwrap_or_default();
        }
        self.changed();
    }

    // ------------------------------------------------------ writing the file

    fn output_path(&self) -> PathBuf {
        let mut name = self.file_name.trim().to_owned();
        // A slash would make a folder, and Windows refuses the other signs.
        if !Path::new(&name).is_absolute() {
            name = name.replace(['<', '>', ':', '"', '/', '\\', '|', '?', '*'], "_");
        }
        if !name.is_empty() && !crate::app::is_fits_path(&name) {
            name.push_str(".fit");
        }
        let folder = self.folder.trim();
        Path::new(&if folder.is_empty() { documents() } else { folder.to_owned() }).join(name)
    }

    /// Write the FITS file for the main window, or lead to what is missing.
    pub fn convert_and_open(&mut self) {
        if !self.convert_now() {
            self.go_to_missing();
            return;
        }
        let path = self.output_path();
        let name = path.file_name().map(|name| name.to_string_lossy().into_owned()).unwrap_or_default();
        if self.file_name.trim().is_empty() || name.is_empty() || name != name.trim_matches(['.', ' ']) {
            self.warn(mark("Convert and Open"), mark("Give the FITS file a name.").into());
        } else if path.exists() {
            let text = text!("{name} already exists. Replace it?", name);
            self.overwrite = Some((Question { title: "Convert and Open".into(), text }, path));
        } else {
            self.write(path);
        }
    }

    fn write(&mut self, path: PathBuf) {
        let Some(spectrum) = &self.spectrum else { return };
        match write_image_spectrum(spectrum, &path) {
            Ok(()) => self.written = Some(path),
            Err(error) => self.notices.push(Notice {
                kind: NoticeKind::Critical,
                title: "Convert and Open".into(),
                text: text!("Could not write the FITS file:\n{error}", error),
            }),
        }
    }
}

/// The path of a single picture among dropped or copied files.
pub fn single_image(paths: &[PathBuf]) -> Option<&PathBuf> {
    match paths {
        [path] if is_image_path(&path.to_string_lossy()) => Some(path),
        _ => None,
    }
}

/// What the clipboard of the computer holds.
fn clipboard() -> Pasted {
    let Ok(mut clipboard) = arboard::Clipboard::new() else { return Pasted::Nothing };
    let files = clipboard.get().file_list().unwrap_or_default();
    if let Some(path) = files.into_iter().find(|path| is_image_path(&path.to_string_lossy())) {
        return Pasted::File(path);
    }
    match clipboard.get_image() {
        Ok(picture) => Pasted::Picture(picture.width, picture.height, picture.bytes.into_owned()),
        Err(_) => Pasted::Nothing,
    }
}

fn documents() -> String {
    let home = std::env::home_dir().unwrap_or_default();
    let documents = home.join("Documents");
    if documents.is_dir() { documents } else { home }.to_string_lossy().into_owned()
}

fn number(text: &str) -> Result<f64, String> {
    let value = text.replace('−', "-").replace(',', ".").parse::<f64>().ok().filter(|value| value.is_finite());
    value.ok_or_else(|| text!("“{text}” is not a number.", text))
}

/// A few digits, but never as a power of ten: 13825 and not 1.382e+04.
fn short(value: f64, digits: usize) -> String {
    let text = callisto_core::radio::frequency_axis::format_g(value, digits);
    if text.contains("e+") { format!("{value:.0}") } else { text }
}

/// The first and the last major tick, whose labels the user types.
fn ends(ticks: &Ticks) -> Vec<Place> {
    match ticks.major[..] {
        [first, .., last] => vec![Place::at(first), Place::at(last)],
        _ => Vec::new(),
    }
}

/// Two places to type values for: ticks, or the edges of the data where no ticks were found.
fn places(ticks: &Ticks, area: PixelBox, axis: Axis) -> Vec<Place> {
    let found = ends(ticks);
    if !found.is_empty() {
        return found;
    }
    let edges = if axis == Axis::Time { [Edge::Left, Edge::Right] } else { [Edge::Top, Edge::Bottom] };
    edges.map(|edge| Place { edge: Some(edge), ..Place::at(edge.place(area)) }).to_vec()
}

/// After the data area changed, the points at its edges stay at its edges.
fn move_points(points: &mut [Place], old: PixelBox, new: PixelBox) {
    for point in points {
        if let Some(edge) = point.edge
            && (point.pixel - edge.place(old)).abs() < 1.0
        {
            point.pixel = edge.place(new);
        }
    }
}

fn nearest_tick(ticks: &Ticks, pixel: f64, reach: f64) -> f64 {
    let all = ticks.major.iter().chain(&ticks.minor).copied();
    all.min_by(|a, b| (a - pixel).abs().total_cmp(&(b - pixel).abs()))
        .filter(|nearest| (nearest - pixel).abs() <= reach)
        .unwrap_or(pixel)
}

// The fields and buttons that can be asked for something.

fn time_field(index: usize) -> Id {
    Id::new(("image_time", index))
}

fn frequency_field(band: usize, index: usize) -> Id {
    Id::new(("image_frequency", band, index))
}

fn bar_field(index: usize) -> Id {
    Id::new(("image_bar", index))
}

fn date_field() -> Id {
    Id::new("image_date")
}

fn button_id(mode: Mode) -> Id {
    Id::new(("image_mode", mode as usize))
}

/// Kept English text as it is shown.
fn seen(text: &str) -> String {
    shown(text).into_owned()
}
