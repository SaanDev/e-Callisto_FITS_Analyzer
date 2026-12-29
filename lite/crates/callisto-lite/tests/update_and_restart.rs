//! "Update and Restart" in the main window, frame by frame, with a stand-in
//! for the installer. The installations themselves are tested in
//! `callisto-core` (`update_install.rs`).

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::{Duration, Instant};

use callisto_core::update_install::{InstallPlan, Method, file_sha256};
use callisto_core::updates::UpdateCheck;
use callisto_lite::app::{LiteApp, Settings};
use callisto_lite::downloads::stations::StationService;
use callisto_lite::session::{Notice, NoticeKind};
use egui::epaint::ClippedShape;
use egui::{Event, FullOutput, Pos2, Rect, Shape, ViewportCommand, ViewportId, pos2, vec2};

#[derive(Default)]
struct Drawn {
    windows: BTreeMap<String, Vec<(String, Pos2)>>,
    /// What the window of this title gets next.
    events: Option<(String, Vec<Event>)>,
    closing: bool,
}

thread_local! {
    static DRAWN: RefCell<Drawn> = RefCell::default();
}

fn input(id: ViewportId, parent: Option<ViewportId>, size: egui::Vec2, events: Vec<Event>) -> egui::RawInput {
    let mut viewports: egui::ViewportIdMap<egui::ViewportInfo> = Default::default();
    viewports.insert(ViewportId::ROOT, Default::default());
    viewports.insert(id, egui::ViewportInfo { parent, focused: Some(true), ..Default::default() });
    let screen_rect = Some(Rect::from_min_size(pos2(0.0, 0.0), size));
    egui::RawInput { viewport_id: id, viewports, screen_rect, events, focused: true, ..Default::default() }
}

fn texts(shapes: &[ClippedShape]) -> Vec<(String, Pos2)> {
    fn add(shape: &Shape, out: &mut Vec<(String, Pos2)>) {
        match shape {
            Shape::Vec(all) => all.iter().for_each(|s| add(s, out)),
            Shape::Text(t) => out.push((t.galley.text().to_owned(), t.visual_bounding_rect().center())),
            _ => {}
        }
    }
    let mut out = Vec::new();
    shapes.iter().for_each(|s| add(&s.shape, &mut out));
    out
}

fn keep(title: &str, mut out: FullOutput) {
    out.textures_delta.clear();
    let closing = out.viewport_output.get(&ViewportId::ROOT);
    let closing = closing.is_some_and(|v| v.commands.contains(&ViewportCommand::Close));
    DRAWN.with_borrow_mut(|d| {
        d.closing |= closing;
        d.windows.insert(title.to_owned(), texts(&out.shapes));
    });
}

fn draw_viewport(ctx: &egui::Context, mut viewport: egui::ImmediateViewport<'_>) {
    let title = viewport.builder.title.clone().unwrap_or_default();
    let size = viewport.builder.inner_size.unwrap_or(vec2(800.0, 600.0));
    let events = DRAWN.with_borrow_mut(|d| d.events.take_if(|(to, _)| *to == title));
    let events = events.map(|(_, events)| events).unwrap_or_default();
    let input = input(viewport.ids.this, Some(viewport.ids.parent), size, events);
    keep(&title, ctx.run_ui(input, |ui| (viewport.viewport_ui_cb)(ui)));
}

struct Stage {
    ctx: egui::Context,
    app: LiteApp,
    dir: PathBuf,
    /// The installer's process id, and so its signal, is this program's: one test at a time.
    _alone: MutexGuard<'static, ()>,
}

impl Stage {
    fn new(name: &str) -> Self {
        static ONE: Mutex<()> = Mutex::new(());
        let alone = ONE.lock().unwrap_or_else(|e| e.into_inner());
        let dir = std::env::temp_dir().join(format!("callisto lite update {name} {}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("updates")).unwrap();
        let ctx = egui::Context::default();
        ctx.set_embed_viewports(false);
        egui::Context::set_immediate_viewport_renderer(draw_viewport);
        DRAWN.with_borrow_mut(|d| *d = Drawn::default());
        let mut app = LiteApp::with_settings(&ctx, Settings { language: "en".into(), ..Default::default() });
        app.session.set_archive(None, false);
        app.stations = StationService::new(Arc::new(|_, _| Err("offline".to_owned())));
        app.updates.folder = dir.join("updates");
        let mut stage = Stage { ctx, app, dir, _alone: alone };
        stage.steps(4);
        stage
    }

    fn steps(&mut self, n: usize) {
        for _ in 0..n {
            DRAWN.with_borrow_mut(|d| d.windows.clear());
            let mut frame = eframe::Frame::_new_kittest();
            let input = input(ViewportId::ROOT, None, vec2(1600.0, 1000.0), Vec::new());
            let out = self.ctx.clone().run_ui(input, |ui| eframe::App::ui(&mut self.app, ui, &mut frame));
            keep("Main window", out);
        }
    }

    fn until(&mut self, what: &str, done: impl Fn(&Self) -> bool) {
        let end = Instant::now() + Duration::from_secs(30);
        while !done(self) {
            let windows = DRAWN.with_borrow(|d| d.windows.keys().cloned().collect::<Vec<_>>());
            assert!(Instant::now() < end, "{what} never came; open: {windows:?}");
            std::thread::sleep(Duration::from_millis(10));
            self.steps(1);
        }
    }

    /// The texts of an open window, one below the other.
    fn window(&self, title: &str) -> Option<String> {
        DRAWN.with_borrow(|d| {
            d.windows.get(title).map(|all| all.iter().map(|(t, _)| t.as_str()).collect::<Vec<_>>().join("\n"))
        })
    }

    fn click(&mut self, title: &str, button: &str) {
        self.steps(3);
        let pos = DRAWN.with_borrow(|d| d.windows[title].iter().find(|(t, _)| t == button).unwrap().1);
        for pressed in [true, false] {
            let click = Event::PointerButton {
                pos,
                button: egui::PointerButton::Primary,
                pressed,
                modifiers: Default::default(),
            };
            let events = vec![Event::PointerMoved(pos), click];
            DRAWN.with_borrow_mut(|d| d.events = Some((title.to_owned(), events)));
            self.steps(1);
        }
    }

    fn open_file(&mut self) {
        let fixture = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../parity/fixtures/INDIA-GAURI_20261007_041500_02.fit.gz")
            .to_string_lossy()
            .into_owned();
        self.app.open_paths(&[fixture]);
        self.steps(4);
        assert!(self.app.project.is_dirty(&self.app.session));
    }

    /// The update has been downloaded before, so nothing is asked of the network.
    /// Setup's stand-in gives its signal; it writes "started" first.
    #[cfg(windows)]
    fn update(&mut self, allowed: bool) {
        let setup = self.dir.join("updates").join("setup.cmd");
        let (pid, dir) = (std::process::id(), self.dir.display());
        let signal = format!(
            "@powershell -NoProfile -Command \"$m = New-Object System.Threading.Mutex($false, 'e-CALLISTO-update-{pid}'); \
             while (Test-Path '{dir}\\started') {{ Start-Sleep -Milliseconds 50 }}\"\r\n"
        );
        let text = format!("@echo on>\"{dir}\\started\"\r\n{}", if allowed { &*signal } else { "" });
        std::fs::write(&setup, text).unwrap();
        self.start(&setup, Method::Windows);
    }

    /// An AppImage needs no permission. Its stand-in is opened when these tests end.
    #[cfg(unix)]
    fn update(&mut self, _allowed: bool) {
        let image = self.dir.join("updates").join("new.AppImage");
        std::fs::write(&image, "#!/bin/sh\nexit 0\n").unwrap();
        std::fs::write(self.dir.join("Lite.AppImage"), "old").unwrap();
        self.start(&image, Method::AppImage);
    }

    fn start(&mut self, file: &Path, method: Method) {
        let target = self.dir.join("Lite.AppImage");
        let check = UpdateCheck {
            update_available: true,
            latest_version: "99.0.0-lite".into(),
            download_url: "https://127.0.0.1:1/setup".into(),
            asset_name: file.file_name().unwrap().to_string_lossy().into_owned(),
            asset_sha256: file_sha256(file).unwrap(),
            ..Default::default()
        };
        let ctx = self.ctx.clone();
        self.app.updates.start_install(&ctx, &check, InstallPlan { method, executable: target.clone(), target });
    }

    fn started(&self) -> bool {
        let image = std::fs::read_to_string(self.dir.join("Lite.AppImage"));
        self.dir.join("started").exists() || image.is_ok_and(|text| text != "old")
    }
}

impl Drop for Stage {
    fn drop(&mut self) {
        // Setup's stand-in ends without this file, and with it the signal for the next test.
        if std::fs::remove_file(self.dir.join("started")).is_ok() {
            std::thread::sleep(Duration::from_millis(500));
        }
        let _ = std::fs::remove_dir_all(&self.dir);
    }
}

fn closing() -> bool {
    DRAWN.with_borrow(|d| d.closing)
}

#[test]
fn lite_closes_once_the_installer_may_install() {
    let mut s = Stage::new("ready");
    s.update(true);
    s.until("closing", |_| closing());
    assert!(s.started());
    assert_eq!(s.app.settings.pending_update, "99.0.0-lite");
    assert!(!s.app.updates.blocks_input());
}

#[test]
fn unsaved_changes_are_asked_about_first() {
    let mut s = Stage::new("unsaved");
    s.open_file();
    s.update(true);
    s.until("the question", |s| s.window("Unsaved Project").is_some());
    assert!(!s.started() && s.app.updates.blocks_input());

    // Cancel: Lite stays as it is, and nothing is left beside it.
    s.click("Unsaved Project", "Cancel");
    s.steps(3);
    assert!(!s.started() && !closing() && !s.app.updates.blocks_input());
    assert!(s.app.settings.pending_update.is_empty());
    assert!(s.window("Main window").unwrap().contains("The update was not installed."));
    assert!(std::fs::read_dir(&s.dir).unwrap().flatten().all(|e| !e.file_name().to_string_lossy().starts_with('.')));

    // The same update again; Discard closes without a second question.
    s.update(true);
    s.until("the question", |s| s.window("Unsaved Project").is_some());
    s.click("Unsaved Project", "Discard");
    s.until("closing", |_| closing());
    assert!(s.started() && s.app.project.is_dirty(&s.app.session));
    assert!(s.window("Unsaved Project").is_none());
}

#[cfg(windows)]
#[test]
fn without_permission_lite_stays_open() {
    let mut s = Stage::new("refused");
    s.update(false);
    s.until("the answer", |s| s.window("Update Not Installed").is_some());
    let text = s.window("Update Not Installed").unwrap();
    assert!(text.contains("permission was not given") && text.contains(callisto_lite::APP_VERSION), "{text}");
    assert!(s.started() && !closing() && !s.app.updates.blocks_input());
    assert!(s.app.settings.pending_update.is_empty());
}

#[test]
fn a_damaged_download_is_not_started() {
    let mut s = Stage::new("damaged");
    let file = s.dir.join("updates").join("setup.bin");
    std::fs::write(&file, "x").unwrap();
    let plan = InstallPlan { method: Method::Windows, target: s.dir.clone(), executable: s.dir.clone() };
    let check = UpdateCheck {
        download_url: "http://127.0.0.1:1/setup".into(),
        asset_name: "setup.bin".into(),
        asset_sha256: "0".repeat(64),
        ..Default::default()
    };
    let ctx = s.ctx.clone();
    s.app.updates.start_install(&ctx, &check, plan);
    s.until("the answer", |s| s.window("Update Download Failed").is_some());
    assert!(s.window("Update Download Failed").unwrap().contains("does not match the checksum"));
    assert!(!closing() && !s.app.updates.blocks_input());
}

#[test]
fn the_next_start_says_what_happened() {
    let mut s = Stage::new("report");
    s.app.updates.report("");
    s.app.updates.report(callisto_lite::APP_VERSION);
    s.steps(3);
    assert!(s.window("Update Not Installed").is_none());
    std::fs::write(s.dir.join("updates").join("install.log"), "E: broken packages\n").unwrap();
    s.app.updates.report("99.0.0-lite");
    s.steps(3);
    let text = s.window("Update Not Installed").unwrap();
    assert!(text.contains("The update to v99.0.0-lite was not installed.") && text.contains("Show Details"), "{text}");
}

// ------------------------------------------------- the window after opening

const OFFER: &str = "Update Available";

fn found(update_available: bool) -> UpdateCheck {
    UpdateCheck {
        update_available,
        current_version: callisto_lite::APP_VERSION.into(),
        latest_version: "99.0.0-lite".into(),
        download_url: "https://127.0.0.1:1/setup".into(),
        ..Default::default()
    }
}

#[test]
fn an_update_found_at_startup_opens_its_window_once() {
    let mut s = Stage::new("startup");
    s.app.updates.finished(Ok(found(true)), false);
    s.until("the window", |s| s.window(OFFER).is_some());
    s.steps(3);
    let text = s.window(OFFER).unwrap();
    assert!(text.contains("v99.0.0-lite") && text.contains("Download"), "{text}");
    s.click(OFFER, "Close");
    s.steps(5);
    assert!(s.window(OFFER).is_none(), "closed for this start");
}

#[test]
fn without_an_update_nothing_opens_at_startup() {
    let mut s = Stage::new("nothing");
    for result in [Ok(found(false)), Err("no network".to_owned())] {
        s.app.updates.finished(result, false);
        s.steps(5);
        let windows = DRAWN.with_borrow(|d| d.windows.keys().cloned().collect::<Vec<_>>());
        assert_eq!(windows, ["Main window"]);
    }
}

#[test]
fn the_startup_window_waits_for_other_questions() {
    let mut s = Stage::new("waits");
    // One of the main window's messages, and the report about the last update.
    s.app.session.notices.push(Notice { kind: NoticeKind::Information, title: "First".into(), text: "One".into() });
    s.steps(2);
    s.app.updates.finished(Ok(found(true)), false);
    s.steps(5);
    assert!(s.window("First").is_some() && s.window(OFFER).is_none());
    s.app.updates.report("99.0.0-lite");
    s.click("First", "OK");
    s.steps(5);
    assert!(s.window("Update Not Installed").is_some() && s.window(OFFER).is_none());
    s.click("Update Not Installed", "OK");
    s.until("the window", |s| s.window(OFFER).is_some());
}

#[test]
fn a_check_by_hand_shows_the_update_only_once() {
    let mut s = Stage::new("by hand");
    s.app.updates.finished(Ok(found(true)), false);
    s.app.updates.finished(Ok(found(true)), true);
    s.until("the window", |s| s.window(OFFER).is_some());
    s.click(OFFER, "Close");
    s.steps(5);
    assert!(s.window(OFFER).is_none());
}
