//! The picture in the import window, with the areas and ticks found on it
//! (`src/ui/radio/image_import_canvas.py`).
//!
//! Draws the picture, the boxes of the plot areas and the colour bar, whose
//! edges can be dragged, the tick marks and the points whose values are typed.
//! The wheel zooms, a drag beside the edges moves the picture, a double click
//! shows all of it.
//!
//! Positions are pixel centres, as in `image_spectrum`. A pixel fills one unit
//! of the view, so its centre lies half a unit further on.

use callisto_core::radio::image_spectrum::{PixelBox, SourceImage};
use egui::{
    Align2, Color32, ColorImage, CornerRadius, CursorIcon, Id, PointerButton, Pos2, Rect, Sense, Stroke, StrokeKind,
    TextureHandle, TextureOptions, Ui, pos2, vec2,
};

use crate::fonts::{Weight, ui_font};
use crate::ui::{qt, widgets};

pub const BAND: Color32 = Color32::from_rgb(0x22, 0xd3, 0xee);
pub const EXCLUDED: Color32 = Color32::from_rgb(0xff, 0x5c, 0x5c);
pub const BAR: Color32 = Color32::from_rgb(0xe8, 0x79, 0xf9);
pub const TIME: Color32 = Color32::from_rgb(0xff, 0xb0, 0x20);
pub const FREQUENCY: Color32 = Color32::from_rgb(0x4a, 0xde, 0x80);
const BACKGROUND: Color32 = Color32::from_rgb(0x20, 0x26, 0x2e);
const HINT: Color32 = Color32::from_rgb(0xc5, 0xcf, 0xdb);
const GRAB: f32 = 7.0;
/// The smallest box that can be drawn or dragged, in pixels of the picture.
const SMALLEST: usize = 4;
const LARGEST_SCALE: f32 = 40.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RegionKind {
    Band,
    Excluded,
    Bar,
}

impl RegionKind {
    fn colour(self) -> Color32 {
        match self {
            RegionKind::Band => BAND,
            RegionKind::Excluded => EXCLUDED,
            RegionKind::Bar => BAR,
        }
    }
}

/// A box on the picture whose edges can be dragged.
#[derive(Clone, Debug, PartialEq)]
pub struct Region {
    pub kind: RegionKind,
    pub index: usize,
    pub area: PixelBox,
    pub label: String,
    pub active: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MarkerAxis {
    Time,
    Frequency,
    /// A colour bar, by whether it stands upright.
    Bar(bool),
}

/// A tick mark on the edge of `area`; `name` is set for points with a typed value.
#[derive(Clone, Debug, PartialEq)]
pub struct Marker {
    pub axis: MarkerAxis,
    pub pixel: f64,
    pub area: PixelBox,
    pub text: String,
    pub name: String,
}

/// What a click or a drag in the picture is for.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum CanvasMode {
    #[default]
    None,
    Draw,
    Point,
}

/// What was done on the picture in this frame.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum CanvasEvent {
    Edited(RegionKind, usize, PixelBox),
    Drawn(PixelBox),
    Picked(f64, f64),
    /// Escape or a right click ended drawing or picking.
    Cancelled,
}

/// The sides of a box under the pointer.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
struct Sides {
    left: bool,
    right: bool,
    top: bool,
    bottom: bool,
}

impl Sides {
    fn cursor(self) -> CursorIcon {
        match (self.left, self.right, self.top, self.bottom) {
            (true, _, true, _) | (_, true, _, true) => CursorIcon::ResizeNwSe,
            (true, _, _, true) | (_, true, true, _) => CursorIcon::ResizeNeSw,
            (true, ..) | (_, true, ..) => CursorIcon::ResizeHorizontal,
            _ => CursorIcon::ResizeVertical,
        }
    }

    fn dragged(self, area: PixelBox, to: Pos2, size: (usize, usize)) -> PixelBox {
        let limited = |v: f32, low: usize, high: usize| (v.round().max(0.0) as usize).clamp(low, high.max(low));
        let mut out = area;
        if self.left {
            out.x0 = limited(to.x, 0, out.x1.saturating_sub(SMALLEST));
        }
        if self.right {
            out.x1 = limited(to.x, (out.x0 + SMALLEST).min(size.0), size.0);
        }
        if self.top {
            out.y0 = limited(to.y, 0, out.y1.saturating_sub(SMALLEST));
        }
        if self.bottom {
            out.y1 = limited(to.y, (out.y0 + SMALLEST).min(size.1), size.1);
        }
        out
    }
}

/// What the pressed button is moving. Places are those of the picture.
#[derive(Clone, Debug)]
enum Drag {
    Draw { from: Pos2, to: Pos2 },
    Edge { region: Region, sides: Sides },
    Pan { last: Pos2 },
}

#[derive(Default)]
pub struct ImageCanvas {
    texture: Option<TextureHandle>,
    picture: Option<ColorImage>,
    size: (usize, usize),
    /// Points on the screen for one pixel of the picture.
    scale: f32,
    /// The place in the picture at the top left of the view.
    corner: Pos2,
    /// Not zoomed: the whole picture stays in view.
    zoomed: bool,
    drag: Option<Drag>,
    view: Option<Rect>,
}

impl ImageCanvas {
    pub fn set_image(&mut self, image: &SourceImage) {
        let pixels = image.rgb.iter().map(|[r, g, b]| Color32::from_rgb(*r, *g, *b)).collect();
        self.picture = Some(ColorImage::new([image.width, image.height], pixels));
        self.texture = None;
        self.size = (image.width, image.height);
        self.show_all();
    }

    pub fn show_all(&mut self) {
        self.zoomed = false;
        self.drag = None;
    }

    /// Points on the screen for one pixel of the picture.
    pub fn scale(&self) -> f32 {
        self.scale.max(0.05)
    }

    /// Where a place in the picture is on the screen, as last drawn.
    #[cfg(test)]
    pub fn screen(&self, x: f32, y: f32) -> Option<Pos2> {
        self.view.map(|view| self.to_screen(view, pos2(x, y)))
    }

    fn to_screen(&self, view: Rect, at: Pos2) -> Pos2 {
        view.min + (at - self.corner) * self.scale
    }

    fn to_picture(&self, view: Rect, at: Pos2) -> Pos2 {
        self.corner + (at - view.min) / self.scale
    }

    fn on_screen(&self, view: Rect, area: PixelBox) -> Rect {
        let corner = |x: usize, y: usize| self.to_screen(view, pos2(x as f32, y as f32));
        Rect::from_min_max(corner(area.x0, area.y0), corner(area.x1, area.y1))
    }

    /// Keep the picture in the view: centred where it is smaller, else without a gap.
    fn settle(&mut self, view: Rect) {
        let (w, h) = (self.size.0 as f32, self.size.1 as f32);
        let whole = (view.width() / w).min(view.height() / h);
        if !self.zoomed || self.scale <= whole {
            self.zoomed = false;
            self.scale = whole;
        }
        let place = |corner: f32, picture: f32, view: f32| {
            let shown = view / self.scale;
            if shown >= picture { (picture - shown) / 2.0 } else { corner.clamp(0.0, picture - shown) }
        };
        self.corner = pos2(place(self.corner.x, w, view.width()), place(self.corner.y, h, view.height()));
    }

    fn zoom(&mut self, view: Rect, at: Pos2, factor: f32) {
        let scale = self.scale * factor;
        if scale > LARGEST_SCALE || (factor < 1.0 && !self.zoomed) {
            return;
        }
        // The place under the pointer stays there.
        let fixed = self.to_picture(view, at);
        self.zoomed = true;
        self.scale = scale;
        self.corner = fixed - (at - view.min) / scale;
    }

    /// The box and its sides under the pointer, the active one first.
    fn edge_at(&self, view: Rect, regions: &[Region], at: Pos2) -> Option<(Region, Sides)> {
        let mut order: Vec<&Region> = regions.iter().collect();
        order.sort_by_key(|region| !region.active);
        order.into_iter().find_map(|region| {
            let area = self.on_screen(view, region.area);
            let near = |place: f32, edge: f32| (place - edge).abs() <= GRAB;
            let sides = Sides {
                left: near(at.x, area.left()),
                right: near(at.x, area.right()),
                top: near(at.y, area.top()),
                bottom: near(at.y, area.bottom()),
            };
            (area.expand(GRAB).contains(at) && sides != Sides::default()).then(|| (region.clone(), sides))
        })
    }

    fn drawn_box(&self, from: Pos2, to: Pos2) -> PixelBox {
        let drawn = Rect::from_two_pos(from, to);
        let limited = |v: f32, high: usize| (v.round().max(0.0) as usize).min(high);
        PixelBox::new(
            limited(drawn.left(), self.size.0),
            limited(drawn.top(), self.size.1),
            limited(drawn.right(), self.size.0),
            limited(drawn.bottom(), self.size.1),
        )
    }

    /// Draws the picture in `rect` and returns what was done on it.
    #[allow(clippy::too_many_arguments)]
    pub fn show(
        &mut self,
        ui: &Ui,
        rect: Rect,
        id: Id,
        mode: CanvasMode,
        regions: &[Region],
        markers: &[Marker],
        hint: &str,
    ) -> Vec<CanvasEvent> {
        let painter = ui.painter_at(rect);
        painter.rect_filled(rect, CornerRadius::ZERO, BACKGROUND);
        self.view = Some(rect);
        if self.picture.is_none() {
            let lines = qt::wrap_lines(ui.ctx(), hint, rect.width() - 48.0, Weight::Regular);
            for (i, line) in lines.iter().enumerate() {
                let y = rect.center().y + qt::LINE * (i as f32 + 0.5 - lines.len() as f32 / 2.0);
                painter.text(
                    pos2(rect.center().x, y),
                    Align2::CENTER_CENTER,
                    line,
                    ui_font(qt::FONT_PX, Weight::Regular),
                    HINT,
                );
            }
            return Vec::new();
        }
        self.settle(rect);
        let events = self.input(ui, rect, id, mode, regions);
        self.settle(rect);
        self.paint_picture(ui, rect, &painter);

        // The box being dragged is drawn where it is now.
        let moving = match &self.drag {
            Some(Drag::Edge { region, .. }) => Some(region.clone()),
            _ => None,
        };
        for region in regions {
            let same = |r: &&Region| r.kind == region.kind && r.index == region.index;
            self.paint_region(rect, &painter, moving.as_ref().filter(same).unwrap_or(region));
        }
        // The typed points first: a tick value that would cover another text is left out.
        let mut taken = Vec::new();
        for named in [true, false] {
            for marker in markers.iter().filter(|marker| marker.name.is_empty() != named) {
                self.paint_marker(ui, rect, &painter, marker, &mut taken);
            }
        }
        if let Some(Drag::Draw { from, to }) = self.drag {
            outline(&painter, self.on_screen(rect, self.drawn_box(from, to)), Color32::WHITE, 1.5);
        }
        events
    }

    fn input(&mut self, ui: &Ui, view: Rect, id: Id, mode: CanvasMode, regions: &[Region]) -> Vec<CanvasEvent> {
        let mut events = Vec::new();
        let resp = ui.interact(view, id, Sense::click_and_drag());
        let over = resp.contains_pointer();
        let (at, pressed, released, right, escape, wheel) = ui.input(|i| {
            let wheel: f32 = i
                .events
                .iter()
                .filter_map(|e| match e {
                    // A notch of a wheel, or some points on a touch pad.
                    egui::Event::MouseWheel { unit: egui::MouseWheelUnit::Point, delta, .. } => Some(delta.y / 50.0),
                    egui::Event::MouseWheel { delta, .. } => Some(delta.y),
                    _ => None,
                })
                .sum();
            (
                i.pointer.interact_pos().or(i.pointer.latest_pos()),
                i.pointer.button_pressed(PointerButton::Primary),
                i.pointer.button_released(PointerButton::Primary),
                i.pointer.button_pressed(PointerButton::Secondary),
                i.key_pressed(egui::Key::Escape),
                wheel,
            )
        });
        if mode != CanvasMode::None && (escape || (right && over)) {
            self.drag = None;
            return vec![CanvasEvent::Cancelled];
        }
        let Some(at) = at else { return events };
        if over && wheel != 0.0 && self.drag.is_none() {
            self.zoom(view, at, 1.25f32.powf(wheel.clamp(-4.0, 4.0)));
        }
        let place = self.to_picture(view, at);

        if pressed && over {
            // A click takes the focus from a text field.
            ui.memory_mut(|m| m.request_focus(id));
            match mode {
                CanvasMode::Point => {
                    let limited = |v: f32, size: usize| f64::from(v - 0.5).clamp(0.0, size as f64 - 1.0);
                    events.push(CanvasEvent::Picked(limited(place.x, self.size.0), limited(place.y, self.size.1)));
                }
                CanvasMode::Draw => self.drag = Some(Drag::Draw { from: place, to: place }),
                CanvasMode::None => {
                    self.drag = Some(match self.edge_at(view, regions, at) {
                        Some((region, sides)) => Drag::Edge { region, sides },
                        None => Drag::Pan { last: at },
                    });
                }
            }
        }
        let size = self.size;
        let mut moved = None;
        match &mut self.drag {
            Some(Drag::Draw { to, .. }) => *to = place,
            Some(Drag::Edge { region, sides }) => {
                region.area = sides.dragged(region.area, place, size);
                ui.ctx().set_cursor_icon(sides.cursor());
            }
            Some(Drag::Pan { last }) => {
                moved = Some(at - *last);
                *last = at;
            }
            None if !over => {}
            None if mode != CanvasMode::None => ui.ctx().set_cursor_icon(CursorIcon::Crosshair),
            None => {
                if let Some((_, sides)) = self.edge_at(view, regions, at) {
                    ui.ctx().set_cursor_icon(sides.cursor());
                }
            }
        }
        if let Some(moved) = moved {
            self.corner -= moved / self.scale;
        }
        if released {
            match self.drag.take() {
                Some(Drag::Draw { from, to }) => {
                    let drawn = self.drawn_box(from, to);
                    if drawn.width() >= SMALLEST && drawn.height() >= SMALLEST {
                        events.push(CanvasEvent::Drawn(drawn));
                    }
                }
                Some(Drag::Edge { region, .. }) => {
                    let known = regions.iter().find(|r| r.kind == region.kind && r.index == region.index);
                    if known.is_some_and(|known| known.area != region.area) {
                        events.push(CanvasEvent::Edited(region.kind, region.index, region.area));
                    }
                }
                _ => {}
            }
        }
        if resp.double_clicked() && mode == CanvasMode::None {
            self.show_all();
        }
        events
    }

    fn paint_picture(&mut self, ui: &Ui, view: Rect, painter: &egui::Painter) {
        if self.texture.is_none()
            && let Some(picture) = &self.picture
        {
            // Single pixels are easier to tell apart unsmoothed.
            let options = TextureOptions {
                magnification: egui::TextureFilter::Nearest,
                minification: egui::TextureFilter::Linear,
                mipmap_mode: Some(egui::TextureFilter::Linear),
                ..TextureOptions::LINEAR
            };
            let largest = ui.input(|i| i.max_texture_side);
            self.texture = Some(ui.ctx().load_texture("import-image", reduced(picture, largest), options));
        }
        if let Some(texture) = &self.texture {
            let area = self.on_screen(view, PixelBox::new(0, 0, self.size.0, self.size.1));
            painter.image(texture.id(), area, Rect::from_min_max(Pos2::ZERO, pos2(1.0, 1.0)), Color32::WHITE);
        }
    }

    fn paint_region(&self, view: Rect, painter: &egui::Painter, region: &Region) {
        let area = self.on_screen(view, region.area);
        let colour = region.kind.colour();
        if region.kind == RegionKind::Excluded {
            painter.rect_filled(area, CornerRadius::ZERO, colour.gamma_multiply_u8(90));
        }
        outline(painter, area, colour, if region.active { 2.0 } else { 1.0 });
        if !region.label.is_empty() {
            outlined_text(painter, area.min + vec2(6.0, 14.0), &region.label, colour, Weight::Bold);
        }
    }

    fn paint_marker(&self, ui: &Ui, view: Rect, painter: &egui::Painter, marker: &Marker, taken: &mut Vec<Rect>) {
        let colour = match marker.axis {
            MarkerAxis::Time => TIME,
            MarkerAxis::Frequency => FREQUENCY,
            MarkerAxis::Bar(_) => BAR,
        };
        let area = self.on_screen(view, marker.area);
        let chosen = !marker.name.is_empty();
        let weight = if chosen { Weight::Bold } else { Weight::Regular };
        // The marks run into the plot, so that the printed labels stay readable.
        let (length, beyond) = if chosen { (14.0, 4.0) } else { (7.0, 2.0) };
        let words: Vec<&str> =
            [marker.name.as_str(), marker.text.as_str()].into_iter().filter(|w| !w.is_empty()).collect();
        let words = words.join(" ");
        let width = widgets::text_width(ui, &words, qt::FONT_PX, weight);
        // `place` is the middle of the text's left side.
        let half = qt::LINE / 2.0;
        let middle = marker.pixel as f32 + 0.5;
        let across = marker.axis == MarkerAxis::Time || marker.axis == MarkerAxis::Bar(false);
        let (line, place) = if across {
            let x = self.to_screen(view, pos2(middle, 0.0)).x;
            let top = if marker.axis == MarkerAxis::Time { area.bottom() - length } else { area.top() };
            let left = (x - 0.5 * width).max(view.left() + 4.0);
            ([pos2(x, area.bottom() - length), pos2(x, area.bottom() + beyond)], pos2(left, top - 4.0 - half))
        } else {
            let y = self.to_screen(view, pos2(0.0, middle)).y;
            let line = [pos2(area.left() - beyond, y), pos2(area.left() + length, y)];
            if marker.axis == MarkerAxis::Frequency {
                // Beside the edge of the plot and not on its line, where the picture may end too.
                let inside = y.min(area.bottom() - half - 2.0).max(area.top() + half + 2.0);
                (line, pos2(area.left() + length + 5.0, inside))
            } else {
                (line, pos2(area.left() - beyond - width - 6.0, y))
            }
        };
        for (shade, thickness) in
            [(shadow(200), if chosen { 4.5 } else { 3.0 }), (colour, if chosen { 2.5 } else { 1.0 })]
        {
            painter.line_segment(line, Stroke::new(thickness, shade));
        }
        if words.is_empty() {
            return;
        }
        let covers = Rect::from_min_size(place - vec2(3.0, half), vec2(width + 6.0, qt::LINE));
        if chosen || !taken.iter().any(|other| other.intersects(covers)) {
            taken.push(covers);
            outlined_text(painter, place, &words, colour, weight);
        }
    }
}

fn shadow(alpha: u8) -> Color32 {
    Color32::from_black_alpha(alpha)
}

fn outline(painter: &egui::Painter, area: Rect, colour: Color32, width: f32) {
    // Dark under light, so that the line shows on every picture.
    painter.rect_stroke(area, CornerRadius::ZERO, Stroke::new(width + 2.0, shadow(200)), StrokeKind::Middle);
    painter.rect_stroke(area, CornerRadius::ZERO, Stroke::new(width, colour), StrokeKind::Middle);
}

fn outlined_text(painter: &egui::Painter, place: Pos2, words: &str, colour: Color32, weight: Weight) {
    let font = ui_font(qt::FONT_PX, weight);
    for step in [vec2(-1.0, 0.0), vec2(1.0, 0.0), vec2(0.0, -1.0), vec2(0.0, 1.0)] {
        painter.text(place + step, Align2::LEFT_CENTER, words, font.clone(), shadow(220));
    }
    painter.text(place, Align2::LEFT_CENTER, words, font, colour);
}

/// The picture with sides of at most `largest` pixels, for the graphics card.
fn reduced(picture: &ColorImage, largest: usize) -> ColorImage {
    let [width, height] = picture.size;
    let step = width.max(height).div_ceil(largest.max(1)).max(1);
    if step == 1 {
        return picture.clone();
    }
    let (w, h) = (width.div_ceil(step), height.div_ceil(step));
    let mut pixels = Vec::with_capacity(w * h);
    for row in 0..h {
        for col in 0..w {
            let (mut sum, mut count) = ([0u32; 3], 0);
            for y in row * step..((row + 1) * step).min(height) {
                for x in col * step..((col + 1) * step).min(width) {
                    let c = picture.pixels[y * width + x];
                    sum = [sum[0] + u32::from(c.r()), sum[1] + u32::from(c.g()), sum[2] + u32::from(c.b())];
                    count += 1;
                }
            }
            let [r, g, b] = sum.map(|v| (v / count.max(1)) as u8);
            pixels.push(Color32::from_rgb(r, g, b));
        }
    }
    ColorImage::new([w, h], pixels)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn edges_stay_in_the_picture_and_apart() {
        let area = PixelBox::new(10, 20, 60, 80);
        let sides = Sides { right: true, bottom: true, ..Sides::default() };
        assert_eq!(sides.dragged(area, pos2(500.0, -30.0), (100, 90)), PixelBox::new(10, 20, 100, 24));
        let sides = Sides { left: true, top: true, ..Sides::default() };
        assert_eq!(sides.dragged(area, pos2(59.4, 33.6), (100, 90)), PixelBox::new(56, 34, 60, 80));
        assert_eq!(sides.dragged(area, pos2(-5.0, -5.0), (100, 90)), PixelBox::new(0, 0, 60, 80));
    }

    #[test]
    fn large_pictures_are_reduced_for_the_screen() {
        let picture = ColorImage::new([5, 2], vec![Color32::from_rgb(10, 20, 30); 10]);
        assert_eq!(reduced(&picture, 8).size, [5, 2]);
        let small = reduced(&picture, 3);
        assert_eq!((small.size, small.pixels[2]), ([3, 1], Color32::from_rgb(10, 20, 30)));
    }
}
