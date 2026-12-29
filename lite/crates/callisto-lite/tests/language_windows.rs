//! Draws the windows in every language and reads the text on them.
//!
//! No text may stay in English that has a translation, or that nobody has
//! thought about: what is the same in every language is listed in [`ENGLISH`]
//! and [`NAMES`].
//! The longer texts must also fit where the English ones do.
//!
//! With `CALLISTO_LITE_LANGUAGE_SHOTS=1` (needs a GPU or a software wgpu
//! adapter) it saves a picture of each window as well, to
//! `lite/reference/compare/language/`.

use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::{Path, PathBuf};
use std::sync::{Arc, LazyLock, Mutex, MutexGuard};
use std::time::{Duration, Instant};

use callisto_core::radio::archive::{BASE_URL, set_mock_http};
use callisto_core::radio::burst_list::BURST_LIST_BASE_URL;
use callisto_core::radio::processing::BackgroundMethod;
use callisto_lite::analysis::type_ii_settings::TypeIISettingsDialog;
use callisto_lite::app::{LiteApp, Settings};
use callisto_lite::downloads::DateTimeState;
use callisto_lite::downloads::stations::StationService;
use callisto_lite::i18n::{self, Language};
use callisto_lite::menus::{Command, Item, MenuState, menu_bar};
use callisto_lite::theme::{Palette, ThemeMode};
use egui::epaint::ClippedShape;
use egui::{Event, FullOutput, PointerButton, Rect, Shape, Vec2, ViewportId, pos2, vec2};
use egui_kittest::TestRenderer;

fn lite_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn fixture(name: &str) -> String {
    lite_dir().join("parity/fixtures").join(name).to_string_lossy().into_owned()
}

const FILE: &str = "INDIA-GAURI_20261007_041500_02.fit.gz";

/// The active language belongs to the whole program: one test at a time.
fn alone() -> MutexGuard<'static, ()> {
    static ONE: Mutex<()> = Mutex::new(());
    ONE.lock().unwrap_or_else(|e| e.into_inner())
}

// ---------------------------------------------------------------- the stage

/// One window as last drawn.
#[derive(Clone)]
struct Window {
    title: String,
    size: Vec2,
    shapes: Vec<ClippedShape>,
}

#[derive(Default)]
struct Drawn {
    windows: BTreeMap<String, Window>,
    /// What the next window drawn beside the main one gets.
    typed: Vec<Event>,
    /// Sizes the windows asked for (`ViewportCommand::InnerSize`).
    sizes: HashMap<ViewportId, Vec2>,
    textures: Vec<egui::TexturesDelta>,
    time: f64,
    /// Windows this high show all that their side panels scroll.
    tall: Option<f32>,
}

fn shots() -> bool {
    std::env::var("CALLISTO_LITE_LANGUAGE_SHOTS").is_ok_and(|v| v == "1")
}

impl Drawn {
    /// The sizes the windows ask for; egui hands them all to the main window.
    fn keep_sizes(&mut self, out: &FullOutput) {
        for (id, v) in &out.viewport_output {
            for command in &v.commands {
                if let egui::ViewportCommand::InnerSize(size) = command {
                    self.sizes.insert(*id, *size);
                }
            }
        }
    }

    /// Only pictures need the textures; epaint wants the others cleared.
    fn keep_textures(&mut self, out: &mut FullOutput) {
        if shots() {
            self.textures.push(std::mem::take(&mut out.textures_delta));
        } else {
            out.textures_delta.clear();
        }
    }
}

impl Drop for Drawn {
    fn drop(&mut self) {
        self.textures.iter_mut().for_each(|t| t.clear());
    }
}

thread_local! {
    static DRAWN: RefCell<Drawn> = RefCell::default();
}

const PPP: f32 = 1.5;

fn input(id: ViewportId, parent: Option<ViewportId>, size: Vec2, events: Vec<Event>) -> egui::RawInput {
    let info = |parent| egui::ViewportInfo {
        parent,
        native_pixels_per_point: Some(PPP),
        focused: Some(true),
        ..Default::default()
    };
    let mut viewports: egui::ViewportIdMap<egui::ViewportInfo> = Default::default();
    viewports.insert(ViewportId::ROOT, info(None));
    viewports.insert(id, info(parent));
    egui::RawInput {
        viewport_id: id,
        viewports,
        screen_rect: Some(Rect::from_min_size(pos2(0.0, 0.0), size)),
        max_texture_side: Some(8192),
        time: Some(DRAWN.with_borrow(|d| d.time)),
        events,
        focused: true,
        ..Default::default()
    }
}

/// Keeps what a window has drawn, and the size it wants to have.
fn keep(title: String, size: Vec2, mut out: FullOutput) {
    DRAWN.with_borrow_mut(|d| {
        d.keep_sizes(&out);
        d.keep_textures(&mut out);
        d.windows.insert(title.clone(), Window { title, size, shapes: out.shapes });
    });
}

/// Every window in its own viewport and at its own size, as eframe has them.
fn draw_viewport(ctx: &egui::Context, mut viewport: egui::ImmediateViewport<'_>) {
    let id = viewport.ids.this;
    let builder = &viewport.builder;
    let opening = builder.inner_size.unwrap_or(vec2(800.0, 600.0));
    let mut size = DRAWN.with_borrow(|d| d.sizes.get(&id).copied()).unwrap_or(opening);
    if let Some(tall) = DRAWN.with_borrow(|d| d.tall) {
        size.y = tall;
    }
    let title = builder.title.clone().unwrap_or_default();
    let typed = DRAWN.with_borrow_mut(|d| std::mem::take(&mut d.typed));
    let out = ctx.run_ui(input(id, Some(viewport.ids.parent), size, typed), |ui| (viewport.viewport_ui_cb)(ui));
    keep(title, size, out);
}

struct Stage {
    ctx: egui::Context,
    app: LiteApp,
    size: Vec2,
}

impl Stage {
    fn new() -> Self {
        Self::with_size(vec2(1600.0, 1000.0))
    }

    fn with_size(size: Vec2) -> Self {
        let ctx = egui::Context::default();
        ctx.set_embed_viewports(false);
        egui::Context::set_immediate_viewport_renderer(draw_viewport);
        DRAWN.with_borrow_mut(|d| *d = Drawn::default());
        let settings =
            Settings { theme_mode: ThemeMode::Light, language: i18n::active().code().into(), ..Default::default() };
        let mut app = LiteApp::with_settings(&ctx, settings);
        app.os_dark_override = Some(false);
        // Nothing is asked of the archive, as with `CALLISTO_LITE_OFFLINE`.
        app.session.set_archive(None, false);
        app.stations =
            StationService::new(Arc::new(|_, _| Err("The archive is offline (CALLISTO_LITE_OFFLINE).".to_owned())));
        let mut stage = Stage { ctx, app, size };
        stage.steps(4);
        stage
    }

    fn step_with(&mut self, events: Vec<Event>) {
        DRAWN.with_borrow_mut(|d| {
            d.windows.clear();
            d.time += 0.25;
        });
        let mut frame = eframe::Frame::_new_kittest();
        let out = self.ctx.clone().run_ui(input(ViewportId::ROOT, None, self.size, events), |ui| {
            eframe::App::ui(&mut self.app, ui, &mut frame);
        });
        keep("Main window".into(), self.size, out);
    }

    fn steps(&mut self, n: usize) {
        for _ in 0..n {
            self.step_with(Vec::new());
        }
    }

    fn until(&mut self, what: &str, mut done: impl FnMut(&LiteApp) -> bool) {
        let deadline = Instant::now() + Duration::from_secs(60);
        while !done(&self.app) {
            assert!(Instant::now() < deadline, "{what} never came");
            std::thread::sleep(Duration::from_millis(10));
            self.steps(1);
        }
        self.steps(3);
    }

    fn run(&mut self, command: Command) {
        self.app.handle(command);
        self.steps(4);
    }

    /// Draws something that belongs to no state of the app.
    fn draw(&mut self, mut show: impl FnMut(&egui::Context, &Palette)) {
        let p = Palette::new(false);
        for _ in 0..4 {
            DRAWN.with_borrow_mut(|d| {
                d.windows.clear();
                d.time += 0.25;
            });
            let mut out =
                self.ctx.clone().run_ui(input(ViewportId::ROOT, None, self.size, Vec::new()), |ui| show(ui.ctx(), &p));
            DRAWN.with_borrow_mut(|d| {
                d.keep_sizes(&out);
                d.keep_textures(&mut out);
            });
        }
    }

    /// The pointer over a place of the main plot.
    fn point(&mut self, (x, y): (f64, f64), pressed: Option<bool>) {
        let pos = self.app.session.canvas.screen_pos(x, y).expect("the canvas has been drawn");
        let mut events = vec![Event::PointerMoved(pos)];
        if let Some(pressed) = pressed {
            let button = PointerButton::Primary;
            events.push(Event::PointerButton { pos, button, pressed, modifiers: Default::default() });
        }
        self.step_with(events);
    }

    /// Draws the open windows higher, or at their own size again.
    fn make_tall(&mut self, height: Option<f32>) {
        DRAWN.with_borrow_mut(|d| d.tall = height);
        self.steps(4);
    }

    fn click(&mut self, at: (f64, f64)) {
        self.point(at, Some(true));
        self.point(at, Some(false));
    }

    fn open_file(&mut self) {
        self.app.open_paths(&[fixture(FILE)]);
        self.steps(4);
        assert!(self.app.session.has_data(), "the file was loaded");
    }

    fn subtract_background(&mut self) {
        self.app.session.set_background_method(BackgroundMethod::Mean);
        self.app.session.apply_background_subtraction();
        self.steps(3);
    }

    fn isolate_burst(&mut self) {
        const LASSO: [(f64, f64); 6] =
            [(100.0, 85.0), (300.0, 88.0), (500.0, 70.0), (520.0, 45.0), (350.0, 35.0), (150.0, 50.0)];
        self.app.session.activate_lasso();
        self.steps(2);
        self.point(LASSO[0], Some(true));
        for at in &LASSO[1..] {
            self.point(*at, None);
        }
        self.point(LASSO[5], Some(false));
        self.steps(3);
        assert_eq!(self.app.session.current_plot_type, "Isolated Burst");
    }
}

// ---------------------------------------------------------------- the texts

/// A text on a window and the part of it that shows.
#[derive(Clone, Debug)]
struct Text {
    text: String,
    rect: Rect,
    clip: Rect,
    /// The button or field it is on.
    frame: Option<Rect>,
}

fn texts(shapes: &[ClippedShape]) -> Vec<Text> {
    fn add(shape: &Shape, clip: Rect, frames: &mut Vec<Rect>, out: &mut Vec<Text>) {
        match shape {
            Shape::Vec(all) => all.iter().for_each(|s| add(s, clip, frames, out)),
            // The size of a button or a field, not of a card or a mark.
            // A menu or a list over other things: what is under it cannot be seen.
            Shape::Rect(r) if r.rect.height() > 44.0 && r.fill.is_opaque() => {
                let r = r.rect.intersect(clip);
                frames.retain(|f| !r.intersects(*f));
                out.retain(|t| !r.contains(t.rect.center()));
            }
            Shape::Rect(r) if (16.0..=44.0).contains(&r.rect.height()) && r.rect.width() > 24.0 => frames.push(r.rect),
            Shape::Text(t) => {
                let rect = t.visual_bounding_rect();
                if !t.galley.text().trim().is_empty() && rect.intersects(clip) {
                    let around = |f: &&Rect| f.contains(rect.center()) && f.height() + 2.0 >= rect.height();
                    let frame = frames.iter().rev().find(around).copied();
                    out.push(Text { text: t.galley.text().to_owned(), rect, clip, frame });
                }
            }
            _ => {}
        }
    }
    let (mut frames, mut out) = (Vec::new(), Vec::new());
    shapes.iter().for_each(|s| add(&s.shape, s.clip_rect, &mut frames, &mut out));
    out
}

/// What was drawn: the scene, the window and its texts.
type Scenes = Vec<(String, Window)>;

struct Camera {
    scenes: Scenes,
    renderer: Option<egui_kittest::wgpu::WgpuTestRenderer>,
    out: PathBuf,
}

impl Camera {
    fn new() -> Self {
        Camera { scenes: Vec::new(), renderer: None, out: lite_dir().join("reference/compare/language") }
            .with_shots(shots())
    }

    fn with_shots(mut self, on: bool) -> Self {
        if on {
            std::fs::create_dir_all(&self.out).unwrap();
            let gpu = callisto_lite::gpu::GpuPreference::from_env();
            let setup = callisto_lite::gpu::wgpu_options(gpu).wgpu_setup;
            self.renderer = Some(egui_kittest::wgpu::WgpuTestRenderer::from_setup(setup));
        }
        self
    }

    /// Notes what the windows show now.
    fn take(&mut self, stage: &mut Stage, scene: &str) {
        println!("{} {scene}", i18n::active().code());
        let windows: Vec<Window> = DRAWN.with_borrow(|d| d.windows.values().cloned().collect());
        let several = windows.len() > 1;
        for w in windows {
            // Only the window the scene is about.
            if several && w.title == "Main window" {
                continue;
            }
            self.scenes.push((scene.to_owned(), w.clone()));
            let Some(renderer) = &mut self.renderer else { continue };
            for mut textures in DRAWN.with_borrow_mut(|d| std::mem::take(&mut d.textures)) {
                renderer.handle_delta(&mut textures);
                textures.clear();
            }
            // The renderer takes the size from the last frame.
            let mut empty = stage.ctx.run_ui(input(ViewportId::ROOT, None, w.size, Vec::new()), |_| {});
            renderer.handle_delta(&mut empty.textures_delta);
            empty.textures_delta.clear();
            empty.shapes = w.shapes;
            let image = renderer.render(&stage.ctx, &empty).expect("render");
            let k = self.scenes.iter().filter(|(s, _)| s == scene).count();
            let name =
                format!("{scene}{}_{}.png", if k > 1 { format!("_{k}") } else { String::new() }, i18n::active().code());
            image.save(self.out.join(name)).unwrap();
        }
    }
}

// --------------------------------------------------------------- the scenes

const CATALOG: &str = "#Date\tTime\tType\tStations\n\
    20261007\t04:20-04:22\tIII\tINDIA-GAURI, GERMANY-DLR\n\
    20261007\t05:05-05:09\tII\tGERMANY-DLR, AUSTRIA-OE3FLB, (TRIEST)\tslow drift\n\
    20261007\t10:16-10:16\t\tBIR\n";

/// The archive has the fixtures' day and a burst catalog.
fn install_archive() {
    let fixtures = lite_dir().join("parity/fixtures");
    let names: BTreeSet<String> = std::fs::read_dir(&fixtures)
        .unwrap()
        .filter_map(|e| e.ok()?.file_name().into_string().ok())
        .filter(|n| n.ends_with(".fit.gz"))
        .collect();
    let rows: String = names.iter().map(|n| format!("<tr><td><a href=\"{n}\">{n}</a></td></tr>")).collect();
    let listing = format!("<html><body><table>{rows}</table></body></html>");
    set_mock_http(Some(Arc::new(move |url: &str| {
        let name = url.trim_end_matches('/').rsplit('/').next().unwrap_or("");
        if url.starts_with(BASE_URL) {
            if url.ends_with("/2026/10/07/") {
                return Some((200, listing.clone().into_bytes()));
            }
            if let Ok(bytes) = std::fs::read(fixtures.join(name)) {
                return Some((200, bytes));
            }
            return Some(if url.ends_with('/') { (200, b"<html></html>".to_vec()) } else { (404, Vec::new()) });
        }
        if url == BURST_LIST_BASE_URL {
            return Some((200, b"<a href=\"2026/\">2026/</a>".to_vec()));
        }
        if url == format!("{BURST_LIST_BASE_URL}2026/") {
            return Some((200, b"<a href=\"e-CALLISTO_2026_10.txt\">x</a>".to_vec()));
        }
        if url.ends_with("e-CALLISTO_2026_10.txt") {
            return Some((200, CATALOG.as_bytes().to_vec()));
        }
        Some((404, Vec::new()))
    })));
}

fn main_window(c: &mut Camera) {
    let mut s = Stage::with_size(vec2(1600.0, 2600.0));
    c.take(&mut s, "main_empty");
    s.open_file();
    c.take(&mut s, "main_file");
    s.subtract_background();
    s.app.session.activate_ruler_tool();
    s.steps(1);
    s.click((150.0, 80.0));
    s.click((420.0, 45.0));
    c.take(&mut s, "main_ruler");
    s.isolate_burst();
    s.run(Command::PlotMaximumIntensities);
    s.app.analysis.close_all();
    s.steps(2);
    c.take(&mut s, "main_isolated");
}

fn menus(c: &mut Camera) {
    let mut s = Stage::new();
    let state = MenuState { language: i18n::active(), ..Default::default() };
    let all = menu_bar(&state);
    for menu in &all {
        let mut paths: Vec<Vec<&str>> = vec![vec![menu.title]];
        for item in &menu.items {
            if let Item::Submenu { label, .. } = item {
                paths.push(vec![menu.title, label]);
            }
        }
        for path in paths {
            s.app.menubar.open_path(&all, &path);
            s.steps(2);
            c.take(&mut s, &format!("menu_{}", path.join("_").to_lowercase().replace([' ', '.', '/'], "")));
        }
    }
}

fn dialogs(c: &mut Camera) {
    let mut s = Stage::new();
    s.open_file();
    s.subtract_background();
    let shown = |c: &mut Camera, s: &mut Stage, scene: &str, command: Command| {
        s.run(command);
        c.take(s, scene);
        assert_ne!(c.scenes.last().unwrap().1.title, "Main window", "{scene} did not open");
        let app = &mut s.app;
        (app.about, app.guide, app.cite, app.bug_report) = (None, None, None, None);
        (app.header_viewer, app.rfi_dialog, app.display_range_dialog) = (None, None, None);
        (app.input, app.light_curve_frequency, app.light_curve_settings) = (None, None, None);
        (app.text_annotation, app.combine_fits, app.batch, app.notice) = (None, None, None, None);
        s.steps(1);
    };
    for (scene, command) in [
        ("about", Command::About),
        ("cite", Command::CiteSoftware),
        ("report_bug", Command::ReportBug),
        ("fits_header", Command::ViewFitsHeader),
        ("rfi", Command::OpenRfiPanel),
        ("display_range", Command::SetDisplayRange),
        ("range_preset", Command::SaveDisplayRangePreset),
        ("range_preset_none", Command::ApplyDisplayRangePreset),
        ("preset_name", Command::SavePreset),
        ("light_curve", Command::LightCurveEnterFrequency),
        ("light_curve_settings", Command::LightCurveSettings),
        ("text_annotation", Command::AddText),
        ("combine_files", Command::CombineFits),
        ("batch", Command::OpenBatchProcessor),
    ] {
        shown(c, &mut s, scene, command);
    }
    // Two receivers of one station at the same time.
    let bands = ["GERMANY-DLR_20261007_050000_01.fit.gz", "GERMANY-DLR_20261007_050000_02.fit.gz"];
    s.app.open_paths(&bands.map(fixture));
    s.steps(4);
    assert!(s.app.combine_dialog.is_some(), "the overlap needs a choice");
    c.take(&mut s, "combine_options");
    s.app.combine_dialog = None;
    let mut color = callisto_lite::ui::color_dialog::ColorDialog::new("Choose Text Color", [200, 30, 30, 255]);
    s.draw(|ctx, p| {
        color.show(ctx, p);
    });
    c.take(&mut s, "color");
    let mut ridge = callisto_lite::analysis::ridge_dialog::RidgeSettingsDialog::new(&Default::default());
    s.draw(|ctx, p| {
        ridge.show(ctx, p);
    });
    c.take(&mut s, "ridge_settings");
    let mut up_to_date = callisto_lite::help::updates::up_to_date_box();
    s.draw(|ctx, p| {
        up_to_date.show(ctx, "up_to_date", p);
    });
    c.take(&mut s, "up_to_date");
    let mut downloaded = callisto_lite::help::updates::downloaded_box(Path::new("C:/callisto.exe"));
    s.draw(|ctx, p| {
        downloaded.show(ctx, "downloaded", p);
    });
    c.take(&mut s, "update_downloaded");
    let check = callisto_core::updates::UpdateCheck {
        current_version: callisto_lite::APP_VERSION.into(),
        latest_version: "9.9.9-lite".into(),
        release_url: "https://example.invalid/release".into(),
        published_at: "2026-12-29T10:00:00Z".into(),
        ..Default::default()
    };
    let mut available = callisto_lite::help::updates::available_box(&check, true);
    s.draw(|ctx, p| {
        available.show(ctx, "available", p);
    });
    c.take(&mut s, "update_available");
    // The start after an update that failed.
    s.app.updates.report("9.9.9-lite");
    s.steps(4);
    c.take(&mut s, "update_not_installed");
}

fn analysis(c: &mut Camera) {
    let mut s = Stage::new();
    s.open_file();
    s.subtract_background();
    s.isolate_burst();
    s.run(Command::PlotMaximumIntensities);
    c.take(&mut s, "maximum_intensities");
    let session = s.app.analysis.max.as_ref().unwrap().session_state();
    s.app.analysis.max = None;
    s.app.analysis.open_or_focus_analyzer(&mut s.app.session, Some(session), true);
    s.steps(3);
    c.take(&mut s, "analyzer");
    s.app.analysis.analyzer.as_mut().unwrap().plot_fit(None);
    s.steps(3);
    c.take(&mut s, "analyzer_fit");
    s.make_tall(Some(1500.0));
    c.take(&mut s, "analyzer_all");
    s.make_tall(None);
    let session = s.app.analysis.analyzer.as_ref().unwrap().session_state();
    s.app.analysis.analyzer = None;
    s.app.analysis.open_or_focus_type_ii(&mut s.app.session, None, &UI_FAMILY, Vec::new());
    s.steps(3);
    c.take(&mut s, "type_ii_empty");
    s.app.analysis.type_ii = None;
    s.app.analysis.open_or_focus_type_ii(&mut s.app.session, Some(session), &UI_FAMILY, Vec::new());
    s.steps(3);
    c.take(&mut s, "type_ii");
    s.make_tall(Some(2200.0));
    c.take(&mut s, "type_ii_all");
    s.make_tall(None);
    let mut graph = TypeIISettingsDialog::new(&Default::default(), &Default::default(), &UI_FAMILY, Vec::new());
    s.app.analysis.type_ii = None;
    s.draw(|ctx, p| {
        graph.show(ctx, p);
    });
    c.take(&mut s, "type_ii_settings");
}

fn downloads(c: &mut Camera) {
    install_archive();
    let cache = std::env::temp_dir().join(format!("callisto_lite_language_{}", std::process::id()));
    let mut s = Stage::new();
    s.app.stations = StationService::online();
    s.app.cache_root = cache.clone();
    s.app.learmonth_cache = cache.join("learmonth");
    let day = chrono::NaiveDate::from_ymd_opt(2026, 10, 7).unwrap();
    s.app.downloader_state = Some(DateTimeState {
        tab: 0,
        single_date: day,
        event_start: day.and_hms_opt(4, 15, 0).unwrap(),
        event_stop: day.and_hms_opt(4, 45, 0).unwrap(),
        overview_date: day,
        burst_start: day,
        burst_end: day,
    });
    s.run(Command::LaunchDownloader);
    s.until("the station list", |a| a.downloader.as_ref().unwrap().stations_loaded());
    let script = |s: &mut Stage, steps: &[&str]| {
        for step in steps {
            s.app.downloader.as_mut().unwrap().script.push_back((*step).into());
        }
        s.steps(steps.len() + 2);
    };
    c.take(&mut s, "download_single");
    script(&mut s, &["single|station|INDIA-GAURI", "single|show"]);
    s.until("the listing", |a| !a.downloader.as_ref().unwrap().busy());
    c.take(&mut s, "download_single_files");
    script(&mut s, &["tab|1"]);
    c.take(&mut s, "download_event");
    script(&mut s, &["event|check|INDIA-GAURI", "event|search"]);
    s.until("the search", |a| !a.downloader.as_ref().unwrap().busy());
    c.take(&mut s, "download_event_files");
    script(&mut s, &["tab|2"]);
    c.take(&mut s, "download_overview");
    script(&mut s, &["tab|3", "burst|load"]);
    s.until("the burst list", |a| !a.downloader.as_ref().unwrap().busy());
    script(&mut s, &["burst|select|0", "burst|find"]);
    s.until("the files", |a| !a.downloader.as_ref().unwrap().busy());
    c.take(&mut s, "download_burst");
    s.app.downloader = None;
    s.run(Command::LaunchLearmonthDownloader);
    c.take(&mut s, "learmonth");
    s.app.learmonth = None;
    set_mock_http(None);
    let _ = std::fs::remove_dir_all(cache);
}

fn comparison(c: &mut Camera) {
    let mut s = Stage::new();
    s.run(Command::MultiStationComparison);
    c.take(&mut s, "comparison_empty");
    let files = [fixture(FILE), fixture("BIR_20261007_101459_01.fit.gz")];
    let w = s.app.comparison.as_mut().unwrap();
    w.add_files(&files);
    w.on_method(4, &s.ctx);
    std::thread::sleep(Duration::from_millis(50));
    s.steps(4);
    s.app.comparison.as_mut().unwrap().set_measurement(0, (100.0, 80.0), (300.0, 50.0));
    s.steps(2);
    c.take(&mut s, "comparison");
    s.make_tall(Some(2000.0));
    c.take(&mut s, "comparison_all");
    s.make_tall(None);
    s.app.comparison = None;
    let mut export = callisto_lite::tools::comparison_export::ExportDialog::new(&Default::default());
    export.set_grid(true);
    s.draw(|ctx, p| {
        export.show(ctx, p);
    });
    c.take(&mut s, "comparison_export");
}

/// A picture of a plot with ticks and a colour bar, a clipped lane and a white frame.
fn draw_plot(path: &Path) {
    let colours = callisto_core::plot::Colormap::by_name("viridis").lut;
    let colour = |part: f64| {
        let [r, g, b, _] = colours[(part * 256.0).clamp(0.0, 255.0) as usize];
        image::Rgb([r, g, b])
    };
    let black = image::Rgb([0, 0, 0]);
    let mut page = image::RgbImage::from_pixel(620, 320, image::Rgb([255; 3]));
    for (x, y, pixel) in page.enumerate_pixels_mut() {
        let (plot, bar) = ((80..=481).contains(&x), (520..=541).contains(&x));
        if (30..=271).contains(&y) && (plot || bar) {
            let edge = y == 30 || y == 271 || [80, 481, 520, 541].contains(&x);
            let lane = (-0.5 * ((f64::from(y) - 9.0 - 0.45 * f64::from(x)) / 9.0).powi(2)).exp();
            let part = if bar { (271.0 - f64::from(y)) / 240.0 } else { 0.05 + 1.2 * lane };
            *pixel = if edge { black } else { colour(part) };
        } else if ((272..278).contains(&y) && [120, 220, 320, 420].contains(&x))
            || ((73..80).contains(&x) && [50, 110, 170, 230].contains(&y))
            || ((542..548).contains(&x) && [31, 90, 150, 210, 270].contains(&y))
        {
            *pixel = black;
        }
    }
    page.save(path).unwrap();
}

fn image_import(c: &mut Camera) {
    let folder = std::env::temp_dir().join(format!("callisto_lite_language_image_{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap();
    let path = folder.join("DEMO_20200102_061500_01.png");
    draw_plot(&path);
    let mut s = Stage::new();
    s.run(Command::ImportFromImage);
    c.take(&mut s, "image_import_empty");
    let settled = |a: &LiteApp| a.image_import.as_ref().unwrap().settled();
    assert!(s.app.image_import.as_mut().unwrap().open_path(&path));
    s.until("the first preview", settled);
    c.take(&mut s, "image_import");
    // The button leads to each empty field.
    for value in ["06:15:38", "06:20:38", "80", "35"] {
        s.app.image_import.as_mut().unwrap().convert_and_open();
        s.steps(2);
        DRAWN.with_borrow_mut(|d| d.typed = vec![Event::Text(value.into())]);
        s.steps(2);
    }
    s.until("the preview", settled);
    let w = s.app.image_import.as_ref().unwrap();
    assert!(w.spectrum().is_some(), "{}", w.problem());
    c.take(&mut s, "image_import_ready");
    s.make_tall(Some(1700.0));
    c.take(&mut s, "image_import_all");
    s.make_tall(None);
    s.app.image_import.as_mut().unwrap().convert_and_open();
    s.steps(4);
    assert!(s.app.image_import.is_none() && s.app.session.image_source().is_some());
    c.take(&mut s, "image_opened");
    // The notes about its points.
    s.app.session.set_background_method(BackgroundMethod::Mean);
    s.app.session.apply_background_subtraction();
    s.steps(3);
    s.app.session.activate_lasso();
    s.steps(2);
    const LANE: [(f64, f64); 5] = [(40.0, 78.0), (300.0, 50.0), (300.0, 36.0), (150.0, 48.0), (40.0, 62.0)];
    s.point(LANE[0], Some(true));
    for at in &LANE[1..] {
        s.point(*at, None);
    }
    s.point(LANE[4], Some(false));
    s.steps(3);
    s.run(Command::PlotMaximumIntensities);
    c.take(&mut s, "image_maxima");
    let session = s.app.analysis.max.as_ref().unwrap().session_state();
    s.app.analysis.max = None;
    s.app.analysis.open_or_focus_analyzer(&mut s.app.session, Some(session), true);
    s.make_tall(Some(1500.0));
    c.take(&mut s, "image_analyzer");
    s.make_tall(None);
    s.app.analysis.analyzer = None;
    let _ = std::fs::remove_dir_all(folder);
}

type Part = (&'static str, fn(&mut Camera));
const PARTS: [Part; 7] = [
    ("main", main_window),
    ("menus", menus),
    ("dialogs", dialogs),
    ("analysis", analysis),
    ("downloads", downloads),
    ("comparison", comparison),
    ("image import", image_import),
];

fn drawn_in(language: Language, part: Part) -> Scenes {
    i18n::set_active(language);
    let mut camera = Camera::new();
    part.1(&mut camera);
    i18n::set_active(Language::English);
    camera.scenes
}

// ----------------------------------------------------------------- the tests

/// Texts that stay in English: those of the plots, which go into figures, and
/// the ones to quote.
const ENGLISH: &[&str] = &[
    "Frequency [MHz]",
    "Frequency (MHz)",
    "Time [s]",
    "Time (s)",
    "Time [UT]",
    "Time (UT)",
    "Result: bright is strong",
    "Intensity [Digits]",
    "Intensity [Relative]",
    "Maximum Intensity for Each Time Channel",
    "Original Data",
    "e-CALLISTO Multi-Station Comparison",
    "Astronomical and Space Science Unit",
    "University of Colombo, Sri Lanka",
    // The full app's name for the preset, which it saves.
    "Raw FITS Percentile (5-98%)",
];

/// Names and units.
const NAMES: &[&str] = &[
    "MHz", "Digits", "min", "Newkirk", "Saito", "Leblanc", "Baumbach", "Allen", "Mann", "Custom",
    // The subscript of t_start.
    "start", // The keys as Lite writes them, and the languages in their own words.
    "Ctrl", "Shift", "Alt", "Left", "Right", "English", "Deutsch", "Español", "beta",
];

static UI_FAMILY: LazyLock<String> =
    LazyLock::new(|| callisto_lite::fonts::SystemFonts::load().ui_family().unwrap_or("Segoe UI").to_owned());

/// Whether `text` is the same in every language.
fn is_same(text: &str) -> bool {
    let plain = text.split(" (x").next().unwrap_or(text).trim();
    ENGLISH.contains(&plain)
        || text.contains(".fit")
        // A folder.
        || text.contains(":\\")
        || text.starts_with('/')
        || text.contains("_Best_Fit")
        || text.contains(".exe")
        || text.contains("Station qualification: ")
        || text.contains(callisto_lite::help::cite::RECOMMENDED_CITATION_TEXT)
        || text.contains(callisto_lite::help::cite::CITATION_BIBTEX.trim())
        || text.starts_with("SIMPLE  = ")
        || text.starts_with('#')
        || text == *UI_FAMILY
        || text.split(|c: char| !c.is_alphabetic()).all(|word| {
            // A station, a burst type, an abbreviation.
            word.chars().count() < 3 || NAMES.contains(&word) || !word.chars().any(char::is_lowercase)
        })
}

/// Whether `text` is `template` with its values.
fn is_made_from(text: &str, template: &str) -> bool {
    let mut rest = text;
    for (i, part) in template.split('{').enumerate() {
        let part = if i == 0 { part } else { part.split_once('}').map_or(part, |(_, after)| after) };
        match rest.find(part) {
            Some(at) if i > 0 || at == 0 => rest = &rest[at + part.len()..],
            _ => return false,
        }
    }
    true
}

/// The boxes, buttons and fields drawn on a window, as far as they show. One
/// drawn in parts, as around a title, is one box.
fn boxes(shapes: &[ClippedShape]) -> Vec<Rect> {
    fn add(shape: &Shape, clip: Rect, out: &mut Vec<(Rect, Rect)>) {
        match shape {
            Shape::Vec(all) => all.iter().for_each(|s| add(s, clip, out)),
            Shape::Rect(r) if r.rect.width() > 24.0 && r.rect.height() > 16.0 && r.rect.intersects(clip) => {
                let seen = r.rect.intersect(clip);
                match out.iter_mut().find(|(whole, _)| *whole == r.rect) {
                    Some((_, part)) => *part = part.union(seen),
                    None => out.push((r.rect, seen)),
                }
            }
            _ => {}
        }
    }
    let mut out = Vec::new();
    shapes.iter().for_each(|s| add(&s.shape, s.clip_rect, &mut out));
    out.into_iter().map(|(_, seen)| seen).collect()
}

/// What does not fit on a window: texts that are cut, that lie on others, or
/// that stick out of their button or field, and boxes that lie on others.
fn misfits(w: &Window) -> BTreeSet<String> {
    let all = texts(&w.shapes);
    let mut out = BTreeSet::new();
    let boxes = boxes(&w.shapes);
    for (i, a) in boxes.iter().enumerate() {
        for b in &boxes[i + 1..] {
            let both = a.intersect(*b).shrink(1.0);
            let inside = |x: &Rect, y: &Rect| x.expand(2.0).contains_rect(*y);
            if both.is_positive() && !inside(a, b) && !inside(b, a) {
                out.insert(format!("boxes: {a:?} and {b:?}"));
            }
        }
    }
    let window = Rect::from_min_size(pos2(0.0, 0.0), w.size);
    for (i, t) in all.iter().enumerate() {
        let seen = t.clip.intersect(window);
        if t.rect.left() < seen.left() - 1.0 || t.rect.right() > seen.right() + 1.0 {
            out.insert(format!("cut: {:?} at {:.0}, shown up to {:.0}", t.text, t.rect.right(), seen.right()));
        }
        if t.text.trim_end().ends_with('\u{2026}') && !t.text.contains(' ') {
            out.insert(format!("shortened: {:?}", t.text));
        }
        if let Some(b) = t.frame
            && (t.rect.left() < b.left() - 1.0 || t.rect.right() > b.right() + 1.0)
        {
            out.insert(format!("sticks out: {:?}", t.text));
        }
        for other in &all[i + 1..] {
            let (a, b) = (t.rect.intersect(seen).shrink(1.5), other.rect.intersect(other.clip).shrink(1.5));
            let both = a.intersect(b);
            if a.is_positive() && b.is_positive() && both.width() > 1.0 && both.height() > 2.0 && t.text != other.text {
                out.insert(format!("overlap: {:?} and {:?}", t.text, other.text));
            }
        }
    }
    out
}

/// The texts of `before`, drawn in English, that `now` still has.
fn untranslated(language: Language, before: &BTreeSet<String>, now: &BTreeSet<String>) -> Vec<String> {
    let kept: Vec<&str> = i18n::translations(language).filter(|(s, t)| s == t).map(|(s, _)| s).collect();
    now.intersection(before)
        // The German word for it is the English one.
        .filter(|text| !(language == Language::German && text.starts_with("Website: ")))
        .filter(|text| !is_same(text) && !kept.iter().any(|k| is_made_from(text, k)))
        .cloned()
        .collect()
}

fn words(w: &Window) -> BTreeSet<String> {
    texts(&w.shapes).into_iter().map(|t| t.text).collect()
}

fn check(part: Part) {
    let _one = alone();
    let english = drawn_in(Language::English, part);
    let mut wrong: Vec<String> = Vec::new();
    for language in Language::TRANSLATED {
        let theirs = drawn_in(language, part);
        assert_eq!(theirs.len(), english.len(), "the same windows");
        for ((scene, ours), (_, w)) in english.iter().zip(&theirs) {
            let place = format!("{} {scene}", language.code());
            let english = untranslated(language, &words(ours), &words(w));
            wrong.extend(english.into_iter().map(|text| format!("{place}: in English: {text:?}")));
            // What does not fit in English either is not about the language.
            let ours = misfits(ours);
            let theirs = misfits(w);
            let kind = |all: &BTreeSet<String>, k: &str| all.iter().filter(|m| m.starts_with(k)).count();
            for k in ["cut", "shortened", "sticks out", "overlap", "boxes"] {
                // A menu lies over the window it belongs to.
                let menu = k == "boxes" && scene.starts_with("menu_");
                // The side panel of the comparison scrolls sideways, in English too.
                let scrolls = k == "cut" && scene.starts_with("comparison") && scene != "comparison_export";
                if !menu && !scrolls && kind(&theirs, k) > kind(&ours, k) {
                    let new = theirs.difference(&ours).filter(|m| m.starts_with(k));
                    wrong.extend(new.map(|m| format!("{place}: {m} (in English: {})", kind(&ours, k))));
                }
            }
        }
    }
    assert!(wrong.is_empty(), "{} texts are wrong:\n{}", wrong.len(), wrong.join("\n"));
}

#[test]
fn main_window_is_translated() {
    check(PARTS[0]);
}

#[test]
fn menus_are_translated() {
    check(PARTS[1]);
}

#[test]
fn dialogs_are_translated() {
    check(PARTS[2]);
}

#[test]
fn analysis_windows_are_translated() {
    check(PARTS[3]);
}

#[test]
fn download_windows_are_translated() {
    check(PARTS[4]);
}

#[test]
fn comparison_windows_are_translated() {
    check(PARTS[5]);
}

#[test]
fn image_import_is_translated() {
    check(PARTS[6]);
}

/// Every open window changes with the language, in the next frame, with what
/// it says already.
#[test]
fn open_windows_change_at_once() {
    fn all_words() -> BTreeSet<String> {
        DRAWN.with_borrow(|d| d.windows.values().flat_map(words).collect())
    }
    fn titles() -> BTreeSet<String> {
        DRAWN.with_borrow(|d| d.windows.keys().cloned().collect())
    }
    fn switch(s: &mut Stage, language: Language) -> BTreeSet<String> {
        s.app.handle(Command::Language(language));
        assert_eq!(s.app.settings.language, language.code(), "the language is saved");
        s.step_with(Vec::new());
        all_words()
    }

    let _one = alone();
    i18n::set_active(Language::English);
    let mut s = Stage::with_size(vec2(1600.0, 2600.0));
    s.open_file();
    s.subtract_background();
    s.isolate_burst();
    for command in [
        Command::PlotMaximumIntensities,
        Command::MultiStationComparison,
        Command::OpenBatchProcessor,
        Command::OpenRfiPanel,
        Command::LightCurveSettings,
        Command::ReportBug,
        Command::CiteSoftware,
        Command::About,
        Command::ImportFromImage,
    ] {
        s.run(command);
    }
    let session = s.app.analysis.max.as_ref().unwrap().session_state();
    s.app.analysis.open_or_focus_analyzer(&mut s.app.session, Some(session.clone()), true);
    s.app.analysis.open_or_focus_type_ii(&mut s.app.session, Some(session), &UI_FAMILY, Vec::new());
    s.app.session.show_message("No analysis session loaded.", 600_000);
    s.steps(4);
    let (before, names) = (all_words(), titles());
    assert_eq!(names.len(), 12, "{names:?}");

    let mut seen = vec![before.clone()];
    for language in Language::TRANSLATED {
        let now = switch(&mut s, language);
        let left = untranslated(language, &before, &now);
        assert!(left.is_empty(), "{} is not shown at once in:\n{}", language.code(), left.join("\n"));
        assert!(titles().len() == 12 && titles() != names, "{:?}", titles());
        assert!(!seen.contains(&now));
        seen.push(now);
    }
    assert_eq!(switch(&mut s, Language::English), before);
    assert_eq!(titles(), names);
}
