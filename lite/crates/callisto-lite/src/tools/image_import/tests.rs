//! From a picture of a spectrum to an open file, as in the full app's
//! `tests/ui/test_ui_image_import.py`. The windows get simulated events and are
//! not painted.

use std::sync::atomic::{AtomicUsize, Ordering};

use callisto_core::fits::Header;
use callisto_core::plot::Colormap;
use callisto_core::radio::fits_io::load_callisto_fits;
use egui::{Event, Key, Modifiers, PointerButton, Pos2, RawInput, Rect, vec2};

use super::*;
use crate::app::{LiteApp, Settings};
use crate::theme::Palette;

const NAME: &str = "DEMO_20200102_061500_01.png";
/// The drawn plot: its data area, and the ticks with their values.
const PLOT: PixelBox = PixelBox { x0: 81, y0: 31, x1: 481, y1: 271 };
const SECOND: PixelBox = PixelBox { x0: 81, y0: 291, x1: 481, y1: 451 };
/// What is found of it: the pixel beside a frame may be mixed with its colour.
const FOUND: PixelBox = PixelBox { x0: 82, y0: 32, x1: 480, y1: 270 };
const TIME_TICKS: [usize; 4] = [120, 220, 320, 420];
const FREQUENCY_TICKS: [usize; 4] = [50, 110, 170, 230];

fn folder() -> PathBuf {
    static NUMBER: AtomicUsize = AtomicUsize::new(0);
    let number = NUMBER.fetch_add(1, Ordering::Relaxed);
    let folder = std::env::temp_dir().join(format!("callisto-lite-import-{}-{number}", std::process::id()));
    let _ = std::fs::remove_dir_all(&folder);
    std::fs::create_dir_all(&folder).unwrap();
    folder
}

/// One second and 0.25 MHz per pixel; a drifting lane on a quiet background, 0 to 10.
fn strength(x: usize, y: usize) -> f64 {
    let lane = 45.0 + 0.45 * (x - PLOT.x0) as f64;
    let y = if y >= SECOND.y0 { y as f64 - 40.0 } else { y as f64 };
    0.5 + 8.5 * (-0.5 * ((y - lane) / 9.0).powi(2)).exp()
}

struct Drawing {
    ticks: bool,
    bar: bool,
    bands: usize,
    clipped_above: f64,
}

impl Default for Drawing {
    fn default() -> Self {
        Drawing { ticks: true, bar: true, bands: 1, clipped_above: f64::INFINITY }
    }
}

impl Drawing {
    /// Save the picture of a plot with these parts.
    fn save(&self, path: &Path) {
        let colours = Colormap::by_name("viridis").lut;
        let colour = |value: f64| {
            let [r, g, b, _] = colours[(value / 10.0 * 256.0).clamp(0.0, 255.0) as usize];
            image::Rgb([r, g, b])
        };
        let black = image::Rgb([0, 0, 0]);
        let height = if self.bands > 1 { 500 } else { 320 };
        let mut page = image::RgbImage::from_pixel(620, height, image::Rgb([255; 3]));
        let mut put = |x: usize, y: usize, c| page.put_pixel(x as u32, y as u32, c);
        for area in [PLOT, SECOND].into_iter().take(self.bands) {
            for y in area.y0 - 1..=area.y1 {
                for x in area.x0 - 1..=area.x1 {
                    let inside = (area.x0..area.x1).contains(&x) && (area.y0..area.y1).contains(&y);
                    let value = strength(x.clamp(area.x0, area.x1 - 1), y);
                    put(
                        x,
                        y,
                        if inside { colour(if value > self.clipped_above { 10.0 } else { value }) } else { black },
                    );
                }
            }
            if self.ticks {
                for x in TIME_TICKS {
                    (area.y1 + 1..area.y1 + 7).for_each(|y| put(x, y, black));
                }
                for y in FREQUENCY_TICKS.map(|y| y - PLOT.y0 + area.y0).into_iter().filter(|y| *y < area.y1) {
                    (area.x0 - 7..area.x0 - 1).for_each(|x| put(x, y, black));
                }
            }
        }
        if self.bar {
            for y in PLOT.y0 - 1..=PLOT.y1 {
                for x in 520..=541 {
                    let inside = (521..541).contains(&x) && (PLOT.y0..PLOT.y1).contains(&y);
                    let part = (PLOT.y1 as f64 - y as f64 - 0.5) / PLOT.height() as f64;
                    put(x, y, if inside { colour(10.0 * part) } else { black });
                }
            }
            for y in [PLOT.y0, 90, 150, 210, PLOT.y1 - 1] {
                (542..548).for_each(|x| put(x, y, black));
            }
        }
        page.save(path).unwrap();
    }
}

fn picture(folder: &Path, name: &str, drawing: &Drawing) -> PathBuf {
    let path = folder.join(name);
    drawing.save(&path);
    path
}

/// The frequency of a row: 80 MHz at the first tick, 0.25 MHz per pixel.
fn mhz(y: usize) -> f64 {
    80.0 - 0.25 * (y as f64 - FREQUENCY_TICKS[0] as f64)
}

fn fill_in(window: &mut ImageImportWindow) {
    assert_eq!((window.times.len(), window.bands[0].points.len()), (2, 2), "two ticks per axis");
    window.times[0].text = "06:15:38".into();
    window.times[1].text = "06:20:38".into();
    window.bands[0].points[0].text = mhz(FREQUENCY_TICKS[0]).to_string();
    window.bands[0].points[1].text = mhz(FREQUENCY_TICKS[3]).to_string();
    window.changed();
}

/// A file from the computer's file manager.
#[derive(Debug)]
struct Dropped(PathBuf);

impl egui::DroppedFile for Dropped {
    fn path(&self) -> &Path {
        &self.0
    }

    fn bytes(&self) -> Result<Vec<u8>, String> {
        std::fs::read(&self.0).map_err(|e| e.to_string())
    }
}

fn dropped(path: &Path) -> RawInput {
    RawInput { dropped_files: vec![Arc::new(Dropped(path.to_path_buf()))], ..Default::default() }
}

/// The import window alone, at a size, with a mouse and a keyboard.
struct Stage {
    ctx: egui::Context,
    window: ImageImportWindow,
    size: egui::Vec2,
    time: f64,
    action: Option<ImageImportAction>,
}

impl Stage {
    fn new() -> Stage {
        Stage::with(ImageImportWindow::new(""))
    }

    fn with(window: ImageImportWindow) -> Stage {
        let ctx = egui::Context::default();
        egui_extras::install_image_loaders(&ctx);
        crate::fonts::SystemFonts::load().install(&ctx);
        let mut stage = Stage { ctx, window, size: vec2(1280.0, 800.0), time: 0.0, action: None };
        stage.steps(3);
        stage
    }

    fn step(&mut self, input: RawInput) {
        self.time += 0.1;
        let input = RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, self.size)),
            time: Some(self.time),
            focused: true,
            ..input
        };
        let (window, action) = (&mut self.window, &mut self.action);
        let mut out = self.ctx.run_ui(input, |ui| {
            if let Some(done) = window.frame(ui, &Palette::new(false)) {
                *action = Some(done);
            }
        });
        out.textures_delta.clear();
    }

    fn events(&mut self, events: Vec<Event>) {
        self.step(RawInput { events, ..Default::default() });
    }

    fn steps(&mut self, n: usize) {
        (0..n).for_each(|_| self.events(Vec::new()));
    }

    fn mouse(&mut self, pos: Pos2, pressed: bool) {
        let button = Event::PointerButton { pos, button: PointerButton::Primary, pressed, modifiers: Modifiers::NONE };
        self.events(vec![Event::PointerMoved(pos), button]);
    }

    fn click(&mut self, id: Id) {
        let at = self.ctx.read_response(id).expect("it is drawn").rect.center();
        self.mouse(at, true);
        self.mouse(at, false);
        self.steps(2);
    }

    fn write(&mut self, text: &str) {
        self.events(vec![Event::Text(text.into())]);
        self.steps(2);
    }

    /// Drag from one pixel corner of the picture to another.
    fn drag(&mut self, from: (usize, usize), to: (usize, usize)) {
        let at = |window: &ImageImportWindow, (x, y): (usize, usize)| {
            window.canvas.screen(x as f32, y as f32).expect("a picture is shown")
        };
        let (from, to) = (at(&self.window, from), at(&self.window, to));
        self.mouse(from, true);
        self.events(vec![Event::PointerMoved(from + (to - from) * 0.5)]);
        self.events(vec![Event::PointerMoved(to)]);
        self.mouse(to, false);
        self.steps(2);
    }

    fn settle(&mut self) {
        let limit = Instant::now() + Duration::from_secs(30);
        while !self.window.settled() {
            assert!(Instant::now() < limit, "the preview never came");
            std::thread::sleep(Duration::from_millis(10));
            self.steps(1);
        }
    }

    fn focused(&self) -> Option<Id> {
        self.ctx.memory(|m| m.focused())
    }
}

/// How far the converted lane is from the drawn one, in MHz, at its middle.
fn lane_error(spectrum: &ImageSpectrum) -> f64 {
    let x = 200;
    let column = x - FOUND.x0;
    let best = (0..spectrum.freqs.len())
        .filter(|row| spectrum.data.row(*row)[column].is_finite())
        .max_by(|a, b| spectrum.data.row(*a)[column].total_cmp(&spectrum.data.row(*b)[column]))
        .unwrap();
    let lane = 45.0 + 0.45 * (x - PLOT.x0) as f64;
    (spectrum.freqs[best] - (80.0 - 0.25 * (lane - FREQUENCY_TICKS[0] as f64))).abs()
}

// ------------------------------------------------------------- the window alone

#[test]
fn the_plot_its_ticks_and_its_bar_are_found_and_converted() {
    let folder = folder();
    let mut window = ImageImportWindow::new("");
    assert!(window.open_path(&picture(&folder, NAME, &Drawing::default())));
    assert_eq!(window.bands[0].area, FOUND);
    assert_eq!(window.time_ticks.major, TIME_TICKS.map(|x| x as f64));
    let bar = window.bar.unwrap().area;
    assert!(bar.x0.abs_diff(521) <= 1 && bar.x1.abs_diff(541) <= 1 && bar.y0.abs_diff(31) <= 1, "{bar:?}");
    assert_eq!(window.bar.map(|bar| (bar.area, bar.vertical)), Some((bar, true)));
    assert_eq!((window.station.as_str(), window.date.as_str()), ("DEMO", "2020-01-02"));
    fill_in(&mut window);
    window.bar_points.first_mut().unwrap().text = "10".into();
    window.bar_points.last_mut().unwrap().text = "0".into();
    window.bar_unit = "sfu".into();
    assert!(window.convert_now(), "{}", window.problem());
    let spectrum = window.spectrum().unwrap();
    assert_eq!((spectrum.unit.as_str(), spectrum.data.shape().1), ("sfu", FOUND.width()));
    assert!(lane_error(spectrum) <= 0.5, "{}", lane_error(spectrum));
    let peak = spectrum.data.data.iter().copied().filter(|v| v.is_finite()).fold(0.0f32, f32::max);
    assert!((peak - 9.0).abs() < 0.2, "{peak}");
    assert_eq!(window.file_name, "DEMO_20200102_061500_img01.fit");
}

#[test]
fn an_early_press_leads_to_each_missing_value_in_turn() {
    let folder = folder();
    let mut stage = Stage::new();
    // Nothing to convert, so nothing to press.
    stage.click(Id::new("image_convert"));
    assert!(stage.window.problem().is_empty());

    stage.window.open_path(&picture(&folder, "plot.png", &Drawing { bar: false, ..Drawing::default() }));
    stage.steps(2);
    stage.window.open_sections[1] = false;
    stage.steps(1);
    for (field, value) in [
        (time_field(0), "06:15:39"),
        (time_field(1), "06:20:39"),
        (frequency_field(0, 0), "80"),
        (frequency_field(0, 1), "35"),
    ] {
        stage.click(Id::new("image_convert"));
        assert!(!stage.window.problem().is_empty());
        assert_eq!(stage.focused(), Some(field), "before {value}");
        stage.write(value);
    }
    assert_eq!(stage.window.times[1].text, "06:20:39");
    assert!(stage.action.is_none());
    stage.click(Id::new("image_convert"));
    let Some(ImageImportAction::Open(path)) = &stage.action else { panic!("{}", stage.window.problem()) };
    assert_eq!(path.parent(), Some(folder.as_path()));
    assert!(path.is_file());
}

#[test]
fn an_area_drawn_by_hand_without_ticks_gets_values_at_its_edges() {
    let folder = folder();
    let mut stage = Stage::new();
    stage.window.open_path(&picture(&folder, "bare.png", &Drawing { ticks: false, bar: false, ..Drawing::default() }));
    stage.steps(2);
    stage.click(button_id(Mode::Area));
    assert_eq!(stage.window.mode, Some(Mode::Area));
    stage.drag((PLOT.x0, PLOT.y0), (PLOT.x1, PLOT.y1));
    assert_eq!((stage.window.mode, stage.window.bands[0].area), (None, PLOT));
    // The cursor is in the first field, and the places are the edges of the box.
    assert_eq!(stage.focused(), Some(time_field(0)));
    let edges: Vec<_> = stage.window.times.iter().map(|place| (place.pixel, place.edge)).collect();
    assert_eq!(edges, [(80.5, Some(Edge::Left)), (480.5, Some(Edge::Right))]);
    // They move with the edge that is dragged.
    stage.drag((PLOT.x1, 150), (PLOT.x1 - 60, 150));
    assert_eq!(stage.window.bands[0].area.x1, PLOT.x1 - 60);
    assert_eq!(stage.window.times[1].pixel, 420.5);
}

#[test]
fn a_point_clicked_near_a_tick_is_put_on_it() {
    let folder = folder();
    let mut stage = Stage::new();
    stage.window.open_path(&picture(&folder, "plot.png", &Drawing::default()));
    stage.steps(2);
    stage.click(button_id(Mode::Time));
    let at = stage.window.canvas.screen(222.0, 274.0).unwrap();
    stage.mouse(at, true);
    stage.mouse(at, false);
    stage.steps(2);
    assert_eq!((stage.window.times.len(), stage.window.times[2].pixel), (3, 220.0));
    assert_eq!(stage.focused(), Some(time_field(2)));
    // Escape stops a mode and leaves the window open.
    stage.click(button_id(Mode::Excluded));
    let escape =
        Event::Key { key: Key::Escape, physical_key: None, pressed: true, repeat: false, modifiers: Modifiers::NONE };
    stage.events(vec![Event::PointerMoved(at), escape]);
    assert!(stage.window.mode.is_none() && stage.action.is_none());
}

#[test]
fn the_preview_is_made_in_the_background() {
    let folder = folder();
    let mut stage = Stage::new();
    stage.window.open_path(&picture(&folder, "plot.png", &Drawing::default()));
    fill_in(&mut stage.window);
    assert!(!stage.window.settled());
    stage.settle();
    assert!(stage.window.spectrum().is_some(), "{}", stage.window.problem());
    // A change that makes no sense takes the old result away and says why.
    stage.window.times[1].text = "late".into();
    stage.window.changed();
    stage.settle();
    assert!(stage.window.spectrum().is_none() && !stage.window.problem().is_empty());
}

#[test]
fn pictures_can_be_pasted_and_dropped() {
    let folder = folder();
    let mut stage = Stage::new();
    assert!(!stage.window.paste(Pasted::Nothing));
    assert_eq!(stage.window.notices.remove(0).text, "There is no image on the clipboard.");
    let path = picture(&folder, NAME, &Drawing::default());
    let pixels = image::open(&path).unwrap().to_rgba8();
    let (width, height) = (pixels.width() as usize, pixels.height() as usize);
    assert!(stage.window.paste(Pasted::Picture(width, height, pixels.into_raw())));
    assert_eq!((stage.window.bands[0].area, stage.window.station.as_str()), (FOUND, ""));

    stage.step(dropped(&path));
    assert_eq!(stage.window.station, "DEMO");
    assert_eq!(single_image(&[path.clone(), path.clone()]), None);
    assert_eq!(single_image(&[folder.join("a.fit")]), None);
    // A file that is no picture is named in a message.
    std::fs::write(folder.join("broken.png"), b"not a picture").unwrap();
    assert!(!stage.window.open_path(&folder.join("broken.png")));
    assert_eq!(stage.window.notices.len(), 1);
}

#[test]
fn a_file_that_exists_is_replaced_only_after_asking() {
    let folder = folder();
    let mut window = ImageImportWindow::new("");
    window.open_path(&picture(&folder, NAME, &Drawing::default()));
    fill_in(&mut window);
    let path = folder.join("DEMO_20200102_061500_img01.fit");
    std::fs::write(&path, b"mine").unwrap();
    window.convert_and_open();
    let (question, asked) = window.overwrite.take().expect("a question");
    assert_eq!((question.text.contains("already exists"), &asked), (true, &path));
    assert!(window.written.is_none() && std::fs::read(&path).unwrap() == b"mine");
    window.write(asked);
    assert_eq!(window.written, Some(path));
    // A name cannot make a folder, and there must be one.
    window.file_name = "a/b:c".into();
    assert_eq!(window.output_path(), folder.join("a_b_c.fit"));
    window.name_edited = true;
    window.file_name = "  ".into();
    window.written = None;
    window.convert_and_open();
    assert!(window.written.is_none() && window.notices.len() == 1);
}

#[test]
fn a_layout_fills_in_the_next_picture() {
    let folder = folder();
    let mut window = ImageImportWindow::new("");
    window.open_path(&picture(&folder, NAME, &Drawing::default()));
    fill_in(&mut window);
    window.excluded.push(PixelBox::new(100, 40, 130, 60));
    window.save_layout("Demo plots");
    let json = window.take_changed_layouts().expect("something to store");
    assert!(window.take_changed_layouts().is_none());

    let mut next = ImageImportWindow::new(&json);
    next.open_path(&picture(&folder, "other.png", &Drawing::default()));
    assert!(next.bands[0].points.iter().all(|point| point.text.is_empty()));
    next.choose_layout("Demo plots".into());
    assert_eq!(next.bands[0].points[1].text, "35");
    assert_eq!((next.excluded.len(), next.station.as_str()), (1, "DEMO"));
    // The times belong to one picture only.
    assert!(next.times.iter().all(|place| place.text.is_empty()) && next.date.is_empty());
    next.delete_layout();
    assert_eq!(next.take_changed_layouts().as_deref().map(Layouts::read).map(|l| l.names().len()), Some(0));
}

#[test]
fn stacked_bands_are_joined_with_a_gap() {
    let folder = folder();
    let mut window = ImageImportWindow::new("");
    window.open_path(&picture(&folder, NAME, &Drawing { bands: 2, ..Drawing::default() }));
    assert_eq!(window.areas.len(), 2);
    if window.bands[0].area != FOUND {
        window.use_area(window.areas.iter().copied().find(|area| area.data == FOUND));
    }
    window.add_band();
    assert_eq!((window.bands.len(), window.bands[1].area.y0), (2, SECOND.y0 + 1));
    fill_in(&mut window);
    assert!(!window.convert_now());
    assert_eq!(window.problem(), "Type the frequencies of two points for band 2.");
    window.bands[1].points[0].text = "20".into();
    window.bands[1].points[1].text = "10".into();
    assert!(window.convert_now(), "{}", window.problem());
    let spectrum = window.spectrum().unwrap();
    assert!(spectrum.gap_rows.contains(&true) && !spectrum.gap_rows[0]);
    window.remove_band();
    assert_eq!((window.bands.len(), window.current), (1, 0));
}

#[test]
fn the_window_can_be_used_at_every_size() {
    let folder = folder();
    let mut stage = Stage::new();
    stage.window.open_path(&picture(&folder, NAME, &Drawing::default()));
    fill_in(&mut stage.window);
    stage.settle();
    for size in [vec2(760.0, 420.0), vec2(1024.0, 600.0), vec2(1920.0, 1040.0)] {
        stage.size = size;
        stage.steps(3);
        let screen = Rect::from_min_size(Pos2::ZERO, size);
        for id in ["image_convert", "image_close", "image_canvas"] {
            let rect = stage.ctx.read_response(Id::new(id)).expect(id).rect;
            assert!(screen.contains_rect(rect) && rect.width() >= 60.0, "{id} at {size}: {rect}");
        }
        // The last field can be scrolled to.
        stage.window.focus = Some(Id::new("image_folder"));
        stage.steps(4);
        let folder = stage.ctx.read_response(Id::new("image_folder")).unwrap().rect;
        assert!(screen.contains_rect(folder), "the folder at {size}: {folder}");
        stage.window.focus = Some(Id::new("image_station"));
        stage.steps(4);
    }
    stage.click(Id::new("image_close"));
    assert_eq!(stage.action, Some(ImageImportAction::Close));
}

// ---------------------------------------------------------------- in the app

struct AppStage {
    ctx: egui::Context,
    app: LiteApp,
}

impl AppStage {
    fn new(settings: Settings) -> AppStage {
        let ctx = egui::Context::default();
        let mut app = LiteApp::with_settings(&ctx, settings);
        app.os_dark_override = Some(false);
        app.session.set_archive(None, false);
        let mut stage = AppStage { ctx, app };
        stage.steps(3);
        stage
    }

    /// Returns the titles the main window was given.
    fn step(&mut self, input: RawInput) -> Vec<String> {
        let input = RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1600.0, 1000.0))),
            focused: true,
            ..input
        };
        let mut frame = eframe::Frame::_new_kittest();
        let mut out = self.ctx.clone().run_ui(input, |ui| eframe::App::ui(&mut self.app, ui, &mut frame));
        out.textures_delta.clear();
        let commands = out.viewport_output.values().flat_map(|v| &v.commands);
        commands
            .filter_map(|c| if let egui::ViewportCommand::Title(title) = c { Some(title.clone()) } else { None })
            .collect()
    }

    fn steps(&mut self, n: usize) -> Vec<String> {
        (0..n).flat_map(|_| self.step(RawInput::default())).collect()
    }

    /// Drop a picture on the main window, fill in its axes and press "Convert and Open".
    fn import(&mut self, path: &Path, values: impl FnOnce(&mut ImageImportWindow)) -> Vec<String> {
        self.step(dropped(path));
        self.steps(2);
        let window = self.app.image_import.as_mut().expect("the import window opened");
        fill_in(window);
        values(window);
        window.convert_and_open();
        assert!(window.written.is_some(), "{} {:?}", window.problem(), window.notices);
        self.steps(4)
    }
}

fn header(session: &crate::session::Session) -> &Header {
    session.data.as_ref().unwrap().header0.as_ref().unwrap()
}

#[test]
fn a_dropped_picture_becomes_an_open_file_that_looks_like_it() {
    let folder = folder();
    let mut stage = AppStage::new(Settings::default());
    stage.app.session.graph.cmap = "plasma".into();
    let titles = stage.import(&picture(&folder, NAME, &Drawing::default()), |_| {});
    let session = &stage.app.session;
    assert!(stage.app.image_import.is_none());
    assert_eq!(session.filename(), "DEMO_20200102_061500_img01.fit");
    assert!(titles.last().is_some_and(|t| t.ends_with(&format!("read from the image {NAME}"))), "{titles:?}");
    assert_eq!(header(session).get_bool("IMGDATA"), Some(true));
    assert_eq!((session.intensity_linear_unit(), session.db_available()), ("Relative", false));
    // It has the colours of the picture, and they are offered only while it is open.
    assert_eq!((session.graph.cmap.as_str(), session.colormap_names()[0]), ("From Image", "From Image"));
    let (first, last) = (session.colormap().lut[0], session.colormap().lut[255]);
    let viridis = Colormap::by_name("viridis").lut;
    let near = |a: [u8; 4], b: [u8; 4]| a.iter().zip(b).all(|(a, b)| a.abs_diff(b) <= 6);
    assert!(near(first, viridis[0]) && near(last, viridis[255]), "{first:?} {last:?}");
    let picks = session.image_picks().expect("notes about points");
    assert!(Arc::ptr_eq(&picks, &session.image_picks().unwrap()));

    // The provenance names the picture.
    let payload = session.provenance_payload();
    let text = crate::session::Session::provenance_markdown(&payload);
    assert!(text.contains("## Read From an Image") && text.contains(NAME), "{text}");

    // Another file gets its own colours, title and units back.
    let gauri =
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../../parity/fixtures/INDIA-GAURI_20261007_041500_02.fit.gz");
    if gauri.is_file() {
        assert!(stage.app.open_paths(&[gauri.to_string_lossy().into_owned()]));
        let titles = stage.steps(3);
        assert!(titles.last().is_some_and(|t| !t.contains("image")), "{titles:?}");
        let session = &stage.app.session;
        assert_eq!((session.graph.cmap.as_str(), session.image_picks()), ("plasma", None));
        assert!(session.db_available() && !session.colormap_names().contains(&"From Image"));
    }
}

#[test]
fn stacked_bands_open_with_their_gap() {
    let folder = folder();
    let mut stage = AppStage::new(Settings::default());
    stage.import(&picture(&folder, NAME, &Drawing { bands: 2, ..Drawing::default() }), |window| {
        window.add_band();
        let band = window.bands.last_mut().unwrap();
        band.points[0].text = "15".into();
        band.points[1].text = "5".into();
    });
    let d = stage.app.session.data.as_ref().unwrap();
    assert!(d.gap_rows.as_ref().is_some_and(|rows| rows.contains(&true)));
    let saved = load_callisto_fits(&folder.join(&d.filename)).unwrap();
    assert_eq!(saved.freqs, *d.freqs);
}

#[test]
fn the_analysis_windows_warn_about_clipped_and_fast_bursts() {
    let folder = folder();
    let mut stage = AppStage::new(Settings::default());
    stage.import(&picture(&folder, NAME, &Drawing { clipped_above: 7.0, ..Drawing::default() }), |_| {});
    let picks = stage.app.session.image_picks();
    let lane = |x: usize| ((x - PLOT.x0) as f64, mhz((45.0 + 0.45 * (x - PLOT.x0) as f64) as usize));
    let notes = crate::analysis::image_notes::image_point_notes;
    let (slow, quiet) = ([lane(150), lane(350)], [(70.0, mhz(200)), (270.0, mhz(40))]);
    assert_eq!(notes(&picks, &[&slow]).len(), 1);
    assert!(notes(&picks, &[&slow])[0].starts_with("2 of 2 points lie where the image is clipped."));
    assert!(notes(&picks, &[&quiet]).is_empty() && notes(&None, &[&slow]).is_empty());
    let fast = [(70.0, mhz(200)), (90.0, mhz(210))];
    assert!(notes(&picks, &[&fast])[0].starts_with("The points cover only 21 columns of the image"));
}

#[test]
fn saved_layouts_are_kept_in_the_settings() {
    let folder = folder();
    let mut stage = AppStage::new(Settings::default());
    let path = picture(&folder, NAME, &Drawing::default());
    stage.step(dropped(&path));
    stage.steps(2);
    stage.app.image_import.as_mut().unwrap().save_layout("Mine");
    stage.steps(2);
    assert_eq!(Layouts::read(&stage.app.settings.image_layouts).names(), ["Mine"]);
}

#[test]
fn numbers_and_ticks_are_read_as_people_mean_them() {
    assert_eq!(nearest_tick(&Ticks { major: vec![10.0], minor: vec![20.0], ..Ticks::default() }, 18.0, 3.0), 20.0);
    assert_eq!(nearest_tick(&Ticks::default(), 18.0, 3.0), 18.0);
    assert_eq!((short(13825.0, 4), short(0.25, 3)), ("13825".into(), "0.25".into()));
    assert!(number("1,5").is_ok_and(|v| v == 1.5) && number("−3").is_ok_and(|v| v == -3.0) && number("x").is_err());
}
