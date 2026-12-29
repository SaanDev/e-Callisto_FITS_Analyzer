//! How the import window looks: the picture and its preview on the left, the
//! four steps as cards on the right.

use callisto_core::mpl::figures::{clock_text, image_import_figure, image_import_position};
use callisto_core::radio::frequency_axis::format_g;
use callisto_core::radio::image_spectrum::{ColourBar, Scale, ScaleKind, Ticks};
use egui::{Color32, Id, Rect, Response, Sense, Stroke, Ui, UiBuilder, pos2, vec2};

use super::canvas::{self, Marker, MarkerAxis, Region, RegionKind};
use super::*;
use crate::downloads::{block_input, fit_to_screen, preview, question_box};
use crate::fonts::Weight;
use crate::i18n::{tr_note, trf};
use crate::theme::Palette;
use crate::tools::comparison::splitter_handle_vertical;
use crate::ui::dialogs::message_box;
use crate::ui::sidebar::{Column, section_card};
use crate::ui::{qt, widgets};

const MARGIN: f32 = 10.0;
const GAP: f32 = 8.0;
const HANDLE: f32 = 5.0;
const PANEL_MIN: f32 = 350.0;
/// Between a field and its label, and between fields of a row.
const NEAR: f32 = 6.0;
const POINT_GAP: f32 = 4.0;
const SCROLL_BAR: f32 = 10.0;

/// Shares of the picture, in percent, above which the window warns.
const CLIPPED_WARNING: f64 = 0.2;
const AMBIGUOUS_WARNING: f64 = 5.0;
/// Colour distance (CIELAB) above which the colours are not on the scale.
const DISTANCE_WARNING: f64 = 6.0;

/// Which points a list of rows shows.
#[derive(Clone, Copy, PartialEq, Eq)]
enum List {
    Time,
    Frequency,
    Bar,
}

/// A button of a wrapping row.
struct Press {
    id: Id,
    text: &'static str,
    tip: &'static str,
    enabled: bool,
    /// Pressed in, while its mode is on.
    on: bool,
}

impl Press {
    fn new(name: &'static str, text: &'static str, tip: &'static str) -> Press {
        Press { id: Id::new(("image_button", name)), text, tip, enabled: true, on: false }
    }

    fn mode(mode: Mode, current: Option<Mode>, text: &'static str, tip: &'static str) -> Press {
        Press { id: button_id(mode), text, tip, enabled: true, on: current == Some(mode) }
    }

    fn when(self, enabled: bool) -> Press {
        Press { enabled, ..self }
    }

    fn width(&self, ui: &Ui) -> f32 {
        (widgets::text_width(ui, self.text, qt::FONT_PX, Weight::Regular) + qt::BUTTON_SIDES).ceil()
    }
}

/// Places for things of these widths, side by side and on a new line where
/// `room` ends, and the height of all lines.
fn flow(widths: &[f32], room: f32, height: f32, gap: f32) -> (Vec<Rect>, f32) {
    let (mut x, mut y) = (0.0, 0.0);
    let mut places = Vec::new();
    for width in widths {
        let width = width.min(room);
        if x > 0.0 && x + width > room {
            (x, y) = (0.0, y + height + gap);
        }
        places.push(Rect::from_min_size(pos2(x, y), vec2(width, height)));
        x += width + gap;
    }
    (places, y + height)
}

/// Lines of `text` in a column `width` wide, from `top`; returns their height.
fn paragraph(ui: &Ui, left: f32, top: f32, lines: &[String], colour: Color32) -> f32 {
    for (i, line) in lines.iter().enumerate() {
        let y = top + qt::LINE * (i as f32 + 0.5);
        widgets::text_left(ui, left, y, line, qt::FONT_PX, Weight::Regular, colour);
    }
    qt::LINE * lines.len() as f32
}

fn warning_colour(p: &Palette) -> Color32 {
    if p.dark { Color32::from_rgb(0xf5, 0xb9, 0x42) } else { Color32::from_rgb(0x9a, 0x5b, 0x00) }
}

fn colour_kind_name(kind: ScaleKind) -> &'static str {
    match kind {
        ScaleKind::Bar => tr("Colour bar"),
        ScaleKind::Palette => tr("Palette of the image"),
        ScaleKind::Map => tr("Known colormap"),
        ScaleKind::Brightness => tr("Brightness"),
    }
}

impl ImageImportWindow {
    pub fn show(&mut self, ctx: &egui::Context, p: &Palette) -> Option<ImageImportAction> {
        let mut action = None;
        let title = match &self.image {
            Some(image) => format!("{} — {}", tr("Import from Image"), image.name),
            None => tr("Import from Image").to_owned(),
        };
        let builder = egui::ViewportBuilder::default()
            .with_title(title)
            .with_inner_size(fit_to_screen(ctx, 1280.0, 800.0))
            .with_min_inner_size(vec2(760.0, 420.0))
            .with_minimize_button(false);
        ctx.show_viewport_immediate(egui::ViewportId::from_hash_of("image_import"), builder, |ctx, _| {
            let close = ctx.input(|i| i.viewport().close_requested());
            egui::CentralPanel::default().frame(egui::Frame::NONE.fill(p.page_bg)).show(ctx, |ui| {
                action = self.frame(ui, p);
            });
            if close && action.is_none() {
                action = Some(ImageImportAction::Close);
            }
        });
        action
    }

    pub fn frame(&mut self, ui: &mut Ui, p: &Palette) -> Option<ImageImportAction> {
        let ctx = ui.ctx().clone();
        let modal = self.ask_name.is_some() || self.overwrite.is_some() || !self.notices.is_empty();
        if !modal {
            self.keys_and_drops(&ctx);
        }
        self.renew_preview(&ctx);

        let inner = ui.max_rect().shrink(MARGIN);
        let top = self.top_row(ui, inner, p);
        let (bottom, close) = self.bottom_row(ui, inner, p);
        let middle = Rect::from_min_max(pos2(inner.left(), top + GAP), pos2(inner.right(), bottom - GAP));

        let panel_w = self.panel_w.clamp(PANEL_MIN, (middle.width() - 260.0).max(PANEL_MIN)).round();
        let panel = Rect::from_min_max(pos2(middle.right() - panel_w, middle.top()), middle.max);
        let handle = Rect::from_min_max(pos2(panel.left() - HANDLE, middle.top()), pos2(panel.left(), middle.bottom()));
        let resp = splitter_handle_vertical(ui, handle, Id::new("image_splitter"));
        if resp.dragged() {
            self.panel_w = (panel_w - resp.drag_delta().x).max(PANEL_MIN);
        }
        self.pictures(ui, Rect::from_min_max(middle.min, pos2(handle.left(), middle.bottom())), p);
        self.side_panel(ui, panel, p);

        if modal {
            block_input(ui, Id::new("image_block"));
        }
        self.dialogs(&ctx, p);
        if let Some(path) = self.written.take() {
            return Some(ImageImportAction::Open(path));
        }
        close.then_some(ImageImportAction::Close)
    }

    fn dialogs(&mut self, ctx: &egui::Context, p: &Palette) {
        if let Some(dialog) = &mut self.ask_name
            && let Some(answer) = dialog.show(ctx, p)
        {
            self.ask_name = None;
            if let Some(name) = answer {
                self.save_layout(&name);
            }
        }
        if let Some((question, _)) = &self.overwrite
            && let Some(yes) = question_box(ctx, question, p)
            && let Some((_, path)) = self.overwrite.take()
            && yes
        {
            self.write(path);
        }
        if self.notices.first().is_some_and(|notice| message_box(ctx, notice, p)) {
            self.notices.remove(0);
        }
    }

    fn keys_and_drops(&mut self, ctx: &egui::Context) {
        let (events, dropped) = ctx.input(|i| {
            let dropped: Vec<PathBuf> = i.raw.dropped_files.iter().map(|file| file.path().to_path_buf()).collect();
            (i.events.clone(), dropped)
        });
        if let Some(path) = single_image(&dropped) {
            self.open_path(path);
        }
        let typing = ctx.memory(|m| m.focused()).is_some_and(|id| self.fields.contains(&id));
        for event in events {
            match event {
                // Ctrl+V with text on the clipboard: it belongs to the field that has the focus.
                egui::Event::Paste(_) => {
                    self.letter_v = true;
                    if !typing {
                        self.paste(clipboard());
                    }
                }
                egui::Event::Key { key: egui::Key::V, pressed: true, .. } => self.letter_v = true,
                // Ctrl+V without text only shows in the release of the key.
                egui::Event::Key { key: egui::Key::V, pressed: false, .. } => {
                    let was_a_letter = std::mem::take(&mut self.letter_v);
                    if !was_a_letter {
                        self.paste(clipboard());
                    }
                }
                _ => {}
            }
        }
    }

    // ------------------------------------------------------------- the frame

    /// The buttons above the picture; returns their bottom.
    fn top_row(&mut self, ui: &mut Ui, inner: Rect, p: &Palette) -> f32 {
        let presses = [
            Press::new("open", tr("Open Image..."), tr("Choose a PNG, JPG, GIF, TIFF or BMP file.")),
            Press::new("paste", tr("Paste"), tr("Use the image on the clipboard (Ctrl+V).")),
            Press::new(
                "save_layout",
                tr("Save Layout..."),
                tr("Keep the areas, frequency labels and colours for the next image of this kind."),
            )
            .when(!self.bands.is_empty()),
            Press::new("delete_layout", tr("Delete Layout"), tr("Delete the layout that is chosen."))
                .when(!self.layout.is_empty()),
        ];
        let label = tr_note("Layout", "of an image");
        let label_w = widgets::text_width(ui, label, qt::FONT_PX, Weight::Regular).ceil() + NEAR;
        let mut widths: Vec<f32> = presses.iter().map(|press| press.width(ui)).collect();
        widths.insert(2, label_w + 190.0);
        let (places, height) = flow(&widths, inner.width(), qt::BUTTON_H, GAP);
        let at = |i: usize| places[i].translate(inner.min.to_vec2());

        let names = self.layouts.names();
        let mut items = vec![tr_note("None", "layout").to_owned()];
        items.extend(names.iter().cloned());
        let current = names.iter().position(|name| *name == self.layout).map_or(0, |i| i + 1);
        qt::label(ui, at(2), label, p.text);
        let field = Rect::from_min_max(at(2).min + vec2(label_w, 0.0), at(2).max);
        if let Some(i) = qt::combo(ui, field, Id::new("image_layout"), &items, Some(current), "", true, p) {
            self.choose_layout(if i == 0 { String::new() } else { names[i - 1].clone() });
        }
        let clicked: Vec<bool> =
            presses.iter().zip([0, 1, 3, 4]).map(|(press, i)| self.press(ui, at(i), press, p)).collect();
        if clicked[0] {
            let mut dialog = rfd::FileDialog::new()
                .set_title(tr("Open Image"))
                .add_filter("Images (*.png *.jpg *.jpeg *.gif *.tif *.tiff *.bmp)", &IMAGE_ENDINGS);
            let path = self.image.as_ref().and_then(|image| image.path.clone());
            if let Some(folder) = path.as_deref().and_then(Path::parent) {
                dialog = dialog.set_directory(folder);
            }
            if let Some(path) = dialog.pick_file() {
                self.open_path(&path);
            }
        }
        if clicked[1] {
            self.paste(clipboard());
        }
        if clicked[2] {
            self.ask_layout_name();
        }
        if clicked[3] {
            self.delete_layout();
        }
        inner.top() + height
    }

    /// What is missing, "Close" and "Convert and Open"; returns the top and whether to close.
    fn bottom_row(&mut self, ui: &mut Ui, inner: Rect, p: &Palette) -> (f32, bool) {
        let width = |ui: &Ui, text: &str, weight| {
            (widgets::text_width(ui, text, qt::FONT_PX, weight) + qt::BUTTON_SIDES).ceil().max(80.0)
        };
        let (convert, close) = (tr("Convert and Open"), tr("Close"));
        let (convert_w, close_w) = (width(ui, convert, Weight::Semibold), width(ui, close, Weight::Regular));
        let need = if self.image.is_some() { seen(&self.problem) } else { String::new() };
        let room = inner.width() - convert_w - close_w - 2.0 * GAP;
        let lines = if need.is_empty() { Vec::new() } else { qt::wrap_lines(ui.ctx(), &need, room, Weight::Regular) };
        let height = (qt::LINE * lines.len() as f32).max(qt::BUTTON_H);
        let top = inner.bottom() - height;
        let text_top = top + (height - qt::LINE * lines.len() as f32) / 2.0;
        paragraph(ui, inner.left(), text_top, &lines, warning_colour(p));

        let y = top + (height - qt::BUTTON_H) / 2.0;
        let convert_at = Rect::from_min_size(pos2(inner.right() - convert_w, y), vec2(convert_w, qt::BUTTON_H));
        let close_at = Rect::from_min_size(pos2(convert_at.left() - GAP - close_w, y), vec2(close_w, qt::BUTTON_H));
        let close = qt::button(ui, close_at, Id::new("image_close"), close, false, true, p).clicked();
        // Always active with an image: pressed too early, it leads to what is missing.
        let resp = qt::button(ui, convert_at, Id::new("image_convert"), convert, true, self.image.is_some(), p);
        if resp.on_hover_text(tr("Write the FITS file and open it in the main window.")).clicked() {
            self.convert_and_open();
        }
        (top, close)
    }

    /// The picture, the spectrum rebuilt from it and what there is to say about both.
    fn pictures(&mut self, ui: &mut Ui, rect: Rect, p: &Palette) {
        let (result, warnings) = self.result_texts();
        let texts = [
            (self.mode_hint().to_owned(), p.text),
            (result.join(" "), p.text),
            (warnings.join("\n"), warning_colour(p)),
        ];
        let blocks: Vec<(Vec<String>, Color32)> = texts
            .into_iter()
            .filter(|(text, _)| !text.is_empty())
            .map(|(text, colour)| (qt::wrap_lines(ui.ctx(), &text, rect.width(), Weight::Regular), colour))
            .collect();
        let text_h: f32 = blocks.iter().map(|(lines, _)| qt::LINE * lines.len() as f32 + 4.0).sum();
        let room = (rect.height() - text_h - HANDLE).max(60.0);
        let least = (140.0f32.min(room * 0.5), 120.0f32.min(room * 0.4));
        let canvas_h = (room * self.split).clamp(least.0, room - least.1).round();
        let canvas_at = Rect::from_min_size(rect.min, vec2(rect.width(), canvas_h));
        let handle = Rect::from_min_size(canvas_at.left_bottom(), vec2(rect.width(), HANDLE));
        let preview_at = Rect::from_min_size(handle.left_bottom(), vec2(rect.width(), room - canvas_h));
        let resp = qt::splitter_handle(ui, handle, Id::new("image_split"));
        if resp.dragged() {
            self.split = ((canvas_h + resp.drag_delta().y) / room).clamp(0.1, 0.9);
        }

        let (regions, markers) = self.overlay();
        let hint = tr("Open an image, paste one, or drop it here.");
        let mode = self.canvas_mode();
        for event in self.canvas.show(ui, canvas_at, Id::new("image_canvas"), mode, &regions, &markers, hint) {
            self.canvas_event(event);
        }
        self.show_preview(ui, preview_at, p);

        let mut y = preview_at.bottom();
        for (lines, colour) in &blocks {
            y += 4.0;
            y += paragraph(ui, rect.left(), y, lines, *colour);
        }
    }

    fn show_preview(&mut self, ui: &Ui, rect: Rect, p: &Palette) {
        let Some(spectrum) = &self.spectrum else {
            ui.painter().rect_filled(rect, 0.0, p.qt.window);
            let problem = seen(&self.problem);
            let text = if problem.is_empty() { tr("The rebuilt spectrum appears here.") } else { &problem };
            let lines = qt::wrap_lines(ui.ctx(), text, rect.width() - 40.0, Weight::Regular);
            let top = rect.center().y - qt::LINE * lines.len() as f32 / 2.0;
            for (i, line) in lines.iter().enumerate() {
                let at = pos2(rect.center().x, top + qt::LINE * (i as f32 + 0.5));
                widgets::text_center(ui, at, line, qt::FONT_PX, Weight::Regular, p.qt.window_text);
            }
            return;
        };
        let (size, dark) = (rect.size(), p.dark);
        let (width, height) = (f64::from(size.x), f64::from(size.y));
        match self.preview_for {
            Some(shown) if shown == (size, dark) => {}
            // The same picture at another size.
            Some((_, was_dark)) if was_dark == dark => {
                if let Some(mut figure) = self.preview.figure().cloned() {
                    figure.axes[0].position = image_import_position(width, height);
                    self.preview.set(figure);
                }
            }
            _ => self.preview.set(image_import_figure(spectrum, width, height, preview::colors(p))),
        }
        self.preview_for = Some((size, dark));
        self.preview.show(ui, rect);
    }

    // ------------------------------------------------------------- its texts

    fn mode_hint(&self) -> &'static str {
        match self.mode {
            None => tr("Wheel: zoom. Drag: move the image, or an edge of a box. Double click: show all."),
            Some(Mode::Area) => tr("Drag a box over the data, without axes and labels."),
            Some(Mode::Band) => tr("Drag a box over the other frequency band."),
            Some(Mode::Excluded) => tr("Drag a box over the part that is not data."),
            Some(Mode::Bar) => tr("Drag a box over the colours of the bar, without its frame and labels."),
            Some(Mode::Time) => tr("Click a time tick whose label you can read."),
            Some(Mode::Frequency) => tr("Click a frequency tick whose label you can read."),
            Some(Mode::BarPoint) => tr("Click a tick of the colour bar whose label you can read."),
        }
    }

    /// What the result is like, and what to be careful about.
    fn result_texts(&self) -> (Vec<String>, Vec<String>) {
        let Some(spectrum) = &self.spectrum else { return (Vec::new(), Vec::new()) };
        let quality = &spectrum.quality;
        let mut lines = vec![
            trf!(
                "One image column is {seconds} s, one row {mhz} MHz.",
                seconds = format_g(quality.seconds_per_column, 3),
                mhz = format_g(quality.mhz_per_row, 3)
            ),
            trf!("Intensity unit: {unit}.", unit = seen(&spectrum.unit)),
        ];
        if quality.filled >= 0.005 || quality.empty >= 0.005 {
            lines.push(trf!(
                "Covered by lines or text: {filled}% filled from their neighbours, {empty}% left empty.",
                filled = short(quality.filled, 2),
                empty = short(quality.empty, 2)
            ));
        }
        let mut warnings = Vec::new();
        if quality.at_top >= CLIPPED_WARNING {
            warnings.push(trf!(
                "{share}% of the image is at the top of its colour scale. The true peak is unknown there, and shock speeds of a lane that runs through it can be 10% off or more.",
                share = format!("{:.1}", quality.at_top)
            ));
        }
        warnings.push(tr("Drift rates of fast Type III bursts from an image are only approximate.").to_owned());
        if let Some(fine) = quality.finer_step_mhz {
            warnings.push(trf!(
                "At low frequencies the image is finer than the result ({fine} instead of {coarse} MHz). Import the low frequencies on their own to keep this detail.",
                fine = format_g(fine, 2),
                coarse = format_g(quality.mhz_per_row, 2)
            ));
        }
        (lines, warnings)
    }

    fn colour_texts(&self) -> Vec<String> {
        let Some(spectrum) = &self.spectrum else { return Vec::new() };
        let quality = &spectrum.quality;
        let mut notes = vec![
            if quality.colour_distance > DISTANCE_WARNING {
                tr("Many colours of the image are not on this scale. Try another one.")
            } else {
                tr("The colours of the image match this scale.")
            }
            .to_owned(),
        ];
        if quality.ambiguous > AMBIGUOUS_WARNING {
            notes.push(trf!(
                "{share}% of the image has a colour that this scale uses twice.",
                share = format!("{:.0}", quality.ambiguous)
            ));
        }
        if self.mostly_strong {
            notes.push(
                tr("Most of the image counts as strong. Check whether the scale must be turned round.").to_owned(),
            );
        }
        notes
    }

    fn axis_texts(&self) -> Vec<String> {
        let mut lines = Vec::new();
        let typed = |points: &[Place]| points.iter().filter(|place| place.typed().is_some()).count();
        let (time, frequency) = self.fits();
        if self.guessed {
            lines.push(tr("Times filled in from the file name. Compare them with the image.").to_owned());
        }
        if let Some(time) = &time {
            if self.passes_midnight(time) {
                lines.push(tr("The image passes midnight. The date is that of its left edge.").to_owned());
            }
            if typed(&self.times) >= 3 {
                let error = format!("{:.1}", time.error_px);
                lines.push(trf!("Time points: largest error {error} px.", error));
            }
        }
        if let (Some(frequency), Some(band)) = (&frequency, self.bands.get(self.current))
            && typed(&band.points) >= 3
        {
            let error = format!("{:.1}", frequency.error_px);
            lines.push(trf!("Frequency points: largest error {error} px.", error));
        }
        match self.better_frequency_scale() {
            Some(Scale::Log) => lines.push(tr("The frequency points fit a logarithmic axis better.").to_owned()),
            Some(Scale::Linear) => lines.push(tr("The frequency points fit a linear axis better.").to_owned()),
            None => {}
        }
        lines
    }

    /// Boxes and ticks on the picture. Every tick shows the value the axis gives it.
    fn overlay(&self) -> (Vec<Region>, Vec<Marker>) {
        let region = |kind, index, area, label: String, active| Region { kind, index, area, label, active };
        let (mut regions, mut markers) = (Vec::new(), Vec::new());
        let (time, frequency) = self.fits();
        for (i, band) in self.bands.iter().enumerate() {
            let label = if self.bands.len() > 1 { (i + 1).to_string() } else { String::new() };
            regions.push(region(RegionKind::Band, i, band.area, label, i == self.current));
        }
        for (i, area) in self.excluded.iter().enumerate() {
            regions.push(region(RegionKind::Excluded, i, *area, String::new(), false));
        }
        if let (Some(lowest), Some(band)) = (self.lowest(), self.bands.get(self.current)) {
            let step = time.as_ref().map_or(0.0, |fit| (fit.value(1.0) - fit.value(0.0)).abs());
            let time_text = |pixel: f64| match &time {
                Some(fit) if self.clock => clock_text(fit.value(pixel), 5.0 * step),
                Some(fit) => short(fit.value(pixel), 4),
                None => String::new(),
            };
            let frame = self.bands[lowest].frame;
            markers.extend(marks(MarkerAxis::Time, "T", &self.time_ticks, &self.times, frame, time_text));
            let factor = FREQUENCY_UNITS[self.unit].1;
            let frequency_text =
                |pixel: f64| frequency.as_ref().map_or(String::new(), |fit| short(fit.value(pixel) / factor, 4));
            markers.extend(marks(MarkerAxis::Frequency, "F", &band.ticks, &band.points, band.frame, frequency_text));
        }
        if let Some(ColourBar { area, vertical }) = self.bar.filter(|_| self.colours == ScaleKind::Bar) {
            regions.push(region(RegionKind::Bar, 0, area, String::new(), false));
            let none = |_| String::new();
            markers.extend(marks(MarkerAxis::Bar(vertical), "C", &Ticks::default(), &self.bar_points, area, none));
        }
        (regions, markers)
    }

    // -------------------------------------------------------- the side panel

    fn side_panel(&mut self, ui: &mut Ui, rect: Rect, p: &Palette) {
        ui.painter().rect_filled(rect, 0.0, p.sidebar_panel);
        let max = (self.content_h - rect.height()).max(0.0);
        qt::wheel_scroll(ui, rect, &mut self.scroll, max);
        self.scroll = self.scroll.clamp(0.0, max).round();
        let (x, width) = (rect.left() + GAP, rect.width() - GAP - SCROLL_BAR - 4.0);
        let top = rect.top() + GAP - self.scroll;
        let clip = rect.intersect(ui.clip_rect());
        self.fields.clear();
        self.reveal = None;
        let bottom = ui
            .scope_builder(UiBuilder::new().max_rect(rect), |ui| {
                ui.set_clip_rect(clip);
                let mut y = top;
                for section in 0..4 {
                    let title = [tr("1. Plot Area"), tr("2. Axes"), tr("3. Intensity"), tr("4. Observation")][section];
                    let (id, open) = (Id::new(("image_section", section)), self.open_sections[section]);
                    let (end, folded) = section_card(ui, pos2(x, y), width, title, id, open, p, |ui, col| {
                        [Self::area_card, Self::axes_card, Self::colour_card, Self::observation_card][section](
                            self, ui, col, p,
                        );
                    });
                    if folded {
                        self.open_sections[section] = !open;
                    }
                    y = end + GAP;
                }
                y
            })
            .inner;
        self.content_h = bottom - top + GAP;

        // The field that has the focus stays in view.
        if let Some(field) = self.reveal.take() {
            let view = rect.shrink2(vec2(0.0, 2.0 * GAP));
            if field.top() < view.top() {
                self.scroll -= view.top() - field.top();
            } else if field.bottom() > view.bottom() {
                self.scroll += field.bottom() - view.bottom();
            }
            ui.ctx().request_repaint();
        }
        let bar = Rect::from_min_max(pos2(rect.right() - SCROLL_BAR, rect.top()), rect.max);
        qt::scroll_bar(ui, bar, Id::new("image_bar_scroll"), true, &mut self.scroll, self.content_h, rect.height(), p);
    }

    /// Give the field or button the focus when it was asked for, and note where the focus is.
    fn attend(&mut self, ui: &Ui, id: Id, rect: Rect) {
        if self.focus == Some(id) {
            // A click elsewhere takes the focus from a field, also the click that asked for it.
            if ui.input(|i| i.pointer.any_down() || i.pointer.any_released()) {
                ui.ctx().request_repaint();
            } else {
                self.focus = None;
                ui.memory_mut(|m| m.request_focus(id));
            }
        }
        if ui.memory(|m| m.has_focus(id)) && self.focused != Some(id) {
            self.focused = Some(id);
            self.reveal = Some(rect);
        }
    }

    fn press(&mut self, ui: &Ui, rect: Rect, press: &Press, p: &Palette) -> bool {
        self.attend(ui, press.id, rect);
        let resp = if press.on {
            qt::pressed_button(ui, rect, press.id, press.text, p)
        } else {
            qt::button(ui, rect, press.id, press.text, false, press.enabled, p)
        };
        resp.on_hover_text(press.tip).clicked()
    }

    /// Buttons side by side; returns the one that was clicked.
    fn presses(&mut self, ui: &Ui, col: &mut Column, presses: &[Press], p: &Palette) -> Option<Id> {
        let widths: Vec<f32> = presses.iter().map(|press| press.width(ui)).collect();
        let (places, height) = flow(&widths, col.w, qt::BUTTON_H, NEAR);
        let origin = col.next(height).min.to_vec2();
        let mut clicked = None;
        for (press, place) in presses.iter().zip(places) {
            if self.press(ui, place.translate(origin), press, p) {
                clicked = Some(press.id);
            }
        }
        clicked
    }

    fn field(&mut self, ui: &mut Ui, rect: Rect, id: Id, text: &mut String, hint: &str, p: &Palette) -> bool {
        self.fields.push(id);
        self.attend(ui, id, rect);
        qt::line_edit(ui, rect, id, text, hint, true, p)
    }

    /// Rows with the name of a point, its value and a button that removes it.
    fn points(&mut self, ui: &mut Ui, col: &mut Column, list: List, p: &Palette) {
        let (letter, colour, hint) = match list {
            List::Time => ("T", canvas::TIME, if self.clock { "HH:MM:SS" } else { "s" }),
            List::Frequency => ("F", canvas::FREQUENCY, FREQUENCY_UNITS[self.unit].0),
            List::Bar => ("C", canvas::BAR, tr("optional")),
        };
        let current = self.current;
        let mut points = match list {
            List::Time => std::mem::take(&mut self.times),
            List::Frequency => self.bands.get_mut(current).map(|b| std::mem::take(&mut b.points)).unwrap_or_default(),
            List::Bar => std::mem::take(&mut self.bar_points),
        };
        if points.is_empty() {
            return;
        }
        let rows = points.len() as f32;
        let all = col.next(rows * qt::FIELD_H + (rows - 1.0) * POINT_GAP);
        let (mut changed, mut removed) = (false, None);
        for (i, point) in points.iter_mut().enumerate() {
            let row = Rect::from_min_size(
                all.min + vec2(0.0, i as f32 * (qt::FIELD_H + POINT_GAP)),
                vec2(all.width(), qt::FIELD_H),
            );
            let id = match list {
                List::Time => time_field(i),
                List::Frequency => frequency_field(current, i),
                List::Bar => bar_field(i),
            };
            let name = Rect::from_min_size(row.min, vec2(34.0, row.height()));
            ui.painter().rect_filled(Rect::from_min_size(row.min + vec2(0.0, 5.0), vec2(4.0, 20.0)), 0.0, colour);
            let text = format!("{letter}{}", i + 1);
            widgets::text_left(ui, row.left() + 9.0, row.center().y, &text, qt::FONT_PX, Weight::Semibold, p.card_text);
            let mut placeholder = hint.to_owned();
            if let Some(edge) = point.edge {
                placeholder = format!("{}: {hint}", edge.name());
                ui.interact(name, id.with("name"), Sense::hover()).on_hover_text(edge.name());
            }
            let remove = Rect::from_min_max(pos2(row.right() - 24.0, row.top()), row.max);
            let field = Rect::from_min_max(pos2(name.right(), row.top()), pos2(remove.left() - 4.0, row.bottom()));
            changed |= self.field(ui, field, id, &mut point.text, &placeholder, p);
            if cross_button(ui, remove, id.with("remove"), p).on_hover_text(tr("Remove this point")).clicked() {
                removed = Some(i);
            }
        }
        if let Some(i) = removed {
            points.remove(i);
        }
        match list {
            List::Time => self.times = points,
            List::Frequency => self.bands[current].points = points,
            List::Bar => self.bar_points = points,
        }
        if changed || removed.is_some() {
            self.changed();
        }
    }

    // ------------------------------------------------------------- the cards

    fn area_card(&mut self, ui: &mut Ui, col: &mut Column, p: &Palette) {
        let there = self.image.is_some();
        if self.areas.len() > 1 {
            let items: Vec<String> = (1..=self.areas.len()).map(|number| trf!("Plot {number}", number)).collect();
            let frame = self.bands.first().map(|band| band.frame);
            let current = self.areas.iter().position(|area| Some(area.frame) == frame);
            let at = labelled(ui, col, tr("Plot in the image"), None, p);
            if let Some(i) = qt::combo(ui, at, Id::new("image_plot"), &items, current, "", true, p) {
                self.use_area(Some(self.areas[i]));
            }
        }
        if self.bands.len() > 1 {
            let items: Vec<String> = (1..=self.bands.len()).map(|number| trf!("Band {number}", number)).collect();
            let at = labelled(ui, col, tr("Frequency band"), None, p);
            if let Some(i) = qt::combo(ui, at, Id::new("image_band"), &items, Some(self.current), "", true, p) {
                self.current = i;
            }
        }
        if let Some(band) = self.bands.get(self.current) {
            let (width, height) = (band.area.width(), band.area.height());
            note(ui, col, &trf!("Data area: {width} × {height} pixels", width, height), p);
        } else if there {
            note(ui, col, tr("No plot area yet."), p);
        }

        let detect = Press::new("detect", tr("Detect Again"), tr("Look for the plot, ticks and colours again."));
        let remove = Press::new("remove_band", tr("Remove Band"), tr("Remove the band that is chosen."));
        let clear = Press::new("clear", tr("Clear Exclusions"), tr("Use the excluded areas again."));
        let ids = (detect.id, remove.id, clear.id);
        let mode = self.mode;
        let mut presses = vec![
            detect.when(there),
            Press::mode(Mode::Area, mode, tr("Draw Area"), tr("Drag a box over the data, without axes and labels."))
                .when(there),
            Press::mode(
                Mode::Band,
                mode,
                tr("Add Band"),
                tr("Join another frequency band that is drawn above or below this one."),
            )
            .when(!self.bands.is_empty()),
        ];
        if self.bands.len() > 1 {
            presses.push(remove);
        }
        presses.push(
            Press::mode(
                Mode::Excluded,
                mode,
                tr("Exclude Area"),
                tr("Drag a box over a label or an inset. The data under it stay empty."),
            )
            .when(there),
        );
        if !self.excluded.is_empty() {
            presses.push(clear);
        }
        match self.presses(ui, col, &presses, p) {
            Some(id) if id == ids.0 => self.detect(),
            Some(id) if id == ids.1 => self.remove_band(),
            Some(id) if id == ids.2 => {
                self.excluded.clear();
                self.changed();
            }
            Some(id) if id == button_id(Mode::Band) => self.add_band(),
            Some(id) if id == button_id(Mode::Area) => self.begin(Mode::Area),
            Some(_) => self.begin(Mode::Excluded),
            None => {}
        }
    }

    fn axes_card(&mut self, ui: &mut Ui, col: &mut Column, p: &Palette) {
        let kinds = [tr("Clock time (UT)").to_owned(), tr("Seconds").to_owned()];
        let at = labelled(ui, col, tr("Time labels"), None, p);
        if let Some(i) = qt::combo(ui, at, Id::new("image_clock"), &kinds, Some(usize::from(!self.clock)), "", true, p)
        {
            self.clock = i == 0;
            self.changed();
        }
        self.points(ui, col, List::Time, p);
        let add = Press::mode(
            Mode::Time,
            self.mode,
            tr("Add Time Point"),
            tr("Click a labelled time tick in the image, then type its time."),
        );
        if self.presses(ui, col, &[add.when(self.image.is_some())], p).is_some() {
            self.begin(Mode::Time);
        }

        // The unit and the scale stand side by side when there is room.
        let label = tr("Frequency labels");
        let label_w = widgets::text_width(ui, label, qt::FONT_PX, Weight::Regular).ceil() + NEAR;
        let (unit_w, scale_w) = (86.0, 124.0);
        let (places, height) = flow(&[label_w + unit_w, scale_w], col.w, qt::FIELD_H, NEAR);
        let origin = col.next(height).min.to_vec2();
        let first = places[0].translate(origin);
        qt::label(ui, first, label, p.card_text);
        let at = Rect::from_min_max(pos2(first.left() + label_w, first.top()), first.max);
        let units = FREQUENCY_UNITS.map(|(name, _)| name.to_owned());
        if let Some(i) = qt::combo(ui, at, Id::new("image_unit"), &units, Some(self.unit), "", true, p) {
            self.unit = i;
            self.changed();
        }
        let scales = [tr("Linear").to_owned(), tr("Logarithmic").to_owned()];
        let log = self.bands.get(self.current).is_some_and(|band| band.scale == Scale::Log);
        let at = places[1].translate(origin);
        let there = !self.bands.is_empty();
        let picked = qt::combo(ui, at, Id::new("image_scale"), &scales, Some(usize::from(log)), "", there, p);
        if let (Some(i), Some(band)) = (picked, self.bands.get_mut(self.current)) {
            band.scale = if i == 1 { Scale::Log } else { Scale::Linear };
            self.changed();
        }
        self.points(ui, col, List::Frequency, p);
        let add = Press::mode(
            Mode::Frequency,
            self.mode,
            tr("Add Frequency Point"),
            tr("Click a labelled frequency tick in the image, then type its frequency."),
        );
        if self.presses(ui, col, &[add.when(!self.bands.is_empty())], p).is_some() {
            self.begin(Mode::Frequency);
        }
        let lines = self.axis_texts();
        if !lines.is_empty() {
            note(ui, col, &lines.join("\n"), p);
        }
    }

    fn colour_card(&mut self, ui: &mut Ui, col: &mut Column, p: &Palette) {
        let there = self.image.is_some();
        let kinds = self.colour_kinds();
        let names: Vec<String> = kinds.iter().map(|kind| colour_kind_name(*kind).to_owned()).collect();
        let current = kinds.iter().position(|kind| *kind == self.colours);
        let at = labelled(ui, col, tr("Read from"), None, p);
        if let Some(i) = qt::combo(ui, at, Id::new("image_colours"), &names, current, "", there, p) {
            self.colours = kinds[i];
            self.changed();
        }
        if self.colours == ScaleKind::Map {
            let names: Vec<String> =
                self.matches.iter().map(|m| format!("{} ({:.0}%)", m.name, 100.0 * m.share)).collect();
            let current = self.matches.iter().position(|m| m.name == self.colormap);
            let at = labelled(ui, col, tr("Colormap"), None, p);
            if let Some(i) = qt::combo(ui, at, Id::new("image_map"), &names, current, "", there, p) {
                self.colormap = self.matches[i].name;
                self.changed();
            }
        }
        let bar = there && self.colours == ScaleKind::Bar;
        if bar {
            let draw = Press::mode(
                Mode::Bar,
                self.mode,
                tr("Draw Colour Bar"),
                tr("Drag a box over the colours of the bar, without its frame and labels."),
            );
            if self.presses(ui, col, &[draw], p).is_some() {
                self.begin(Mode::Bar);
            }
            self.points(ui, col, List::Bar, p);
            if self.bar.is_some() {
                let add = Press::mode(
                    Mode::BarPoint,
                    self.mode,
                    tr("Add Colour Bar Point"),
                    tr("Click a labelled tick of the colour bar, then type its value."),
                );
                if self.presses(ui, col, &[add], p).is_some() {
                    self.begin(Mode::BarPoint);
                }
            }
            let at = labelled(ui, col, tr("Unit"), None, p);
            let mut unit = std::mem::take(&mut self.bar_unit);
            let changed = self.field(ui, at, Id::new("image_bar_unit"), &mut unit, "dB", p);
            self.bar_unit = unit;
            if changed {
                self.changed();
            }
            if !self.bar_is_calibrated() {
                note(ui, col, tr("Without two values the intensity is relative, from 0 to 255."), p);
            }
        }
        // Two values of the colour bar say themselves which end is strong.
        if there && !(bar && self.bar_is_calibrated()) {
            let at = col.next(22.0);
            let id = Id::new("image_reverse");
            if qt::check_box(ui, at, id, tr("Turn the scale round"), &mut self.reverse, true, p) {
                self.changed();
            }
            ui.interact(at, id.with("tip"), Sense::hover())
                .on_hover_text(tr("Use it when dark, or the other end of the colours, stands for a strong signal."));
        }
        let notes = self.colour_texts();
        if !notes.is_empty() {
            note(ui, col, &notes.join("\n"), p);
        }
    }

    fn observation_card(&mut self, ui: &mut Ui, col: &mut Column, p: &Palette) {
        let labels = [tr("Station"), tr("Date"), tr("File name"), tr("Folder")];
        let widths = labels.map(|label| widgets::text_width(ui, label, qt::FONT_PX, Weight::Regular).ceil());
        let label_w = Some(widths.into_iter().fold(0.0, f32::max));

        let at = labelled(ui, col, labels[0], label_w, p);
        let mut text = std::mem::take(&mut self.station);
        let mut changed = self.field(ui, at, Id::new("image_station"), &mut text, "", p);
        self.station = text;

        let at = labelled(ui, col, labels[1], label_w, p);
        let mut text = std::mem::take(&mut self.date);
        changed |= self.field(ui, at, date_field(), &mut text, tr("YYYY-MM-DD"), p);
        self.date = text;
        let label_at = Rect::from_min_max(pos2(col.x, at.top()), pos2(at.left(), at.bottom()));
        ui.interact(label_at, date_field().with("tip"), Sense::hover()).on_hover_text(tr(
            "Date of the first column. It may stay empty; the GOES, CME and other event tools then stay off.",
        ));
        if changed {
            self.changed();
        }

        let at = labelled(ui, col, labels[2], label_w, p);
        let mut text = std::mem::take(&mut self.file_name);
        self.name_edited |= self.field(ui, at, Id::new("image_file_name"), &mut text, "", p);
        self.file_name = text;

        let at = labelled(ui, col, labels[3], label_w, p);
        let change = Press::new("folder", tr("Change..."), tr("Choose the folder of the FITS file."));
        let button = Rect::from_min_max(pos2(at.right() - change.width(ui), at.top()), at.max);
        let field = Rect::from_min_max(at.min, pos2(button.left() - NEAR, at.bottom()));
        let mut text = std::mem::take(&mut self.folder);
        self.field(ui, field, Id::new("image_folder"), &mut text, "", p);
        self.folder = text;
        if self.press(ui, button, &change, p) {
            let folder = if self.folder.trim().is_empty() { documents() } else { self.folder.trim().to_owned() };
            let dialog = rfd::FileDialog::new().set_title(tr("Folder")).set_directory(folder);
            if let Some(folder) = dialog.pick_folder() {
                self.folder = folder.to_string_lossy().into_owned();
            }
        }
    }
}

/// A label in front of a field; returns the place of the field.
fn labelled(ui: &Ui, col: &mut Column, text: &str, label_w: Option<f32>, p: &Palette) -> Rect {
    let row = col.next(qt::FIELD_H);
    let width = label_w.unwrap_or_else(|| widgets::text_width(ui, text, qt::FONT_PX, Weight::Regular).ceil());
    qt::label(ui, row, text, p.card_text);
    Rect::from_min_max(pos2(row.left() + width + NEAR, row.top()), row.max)
}

/// Text that wraps to the width of the card.
fn note(ui: &Ui, col: &mut Column, text: &str, p: &Palette) {
    let lines = qt::wrap_lines(ui.ctx(), text, col.w, Weight::Regular);
    let at = col.next(qt::LINE * lines.len() as f32);
    paragraph(ui, at.left(), at.top(), &lines, p.card_text);
}

fn cross_button(ui: &Ui, rect: Rect, id: Id, p: &Palette) -> Response {
    let resp = ui.interact(rect, id, Sense::click());
    if resp.hovered() || resp.has_focus() {
        ui.painter().rect_filled(rect.shrink2(vec2(0.0, 3.0)), 6.0, p.control_hover);
    }
    for turn in [1.0, -1.0] {
        let arm = vec2(4.0, 4.0 * turn);
        ui.painter().line_segment([rect.center() - arm, rect.center() + arm], Stroke::new(1.4, p.card_text));
    }
    resp
}

/// Ticks with their values, and the numbered points in place of the ticks under them.
fn marks(
    axis: MarkerAxis,
    letter: &str,
    ticks: &Ticks,
    points: &[Place],
    area: PixelBox,
    value: impl Fn(f64) -> String,
) -> Vec<Marker> {
    let free = |pixel: &f64| points.iter().all(|point| (point.pixel - pixel).abs() >= 3.0);
    let plain = ticks.major.iter().copied().filter(free).map(|pixel| Marker {
        axis,
        pixel,
        area,
        text: value(pixel),
        name: String::new(),
    });
    let named = points.iter().enumerate().map(|(i, point)| Marker {
        axis,
        pixel: point.pixel,
        area,
        text: point.text.trim().to_owned(),
        name: format!("{letter}{}", i + 1),
    });
    plain.chain(named).collect()
}
