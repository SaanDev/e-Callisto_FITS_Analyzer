//! About → Check for Updates... and the startup check (`check_for_app_updates`,
//! `_on_update_check_finished`, `_start_update_download` and the download
//! progress dialog): Lite's releases on GitHub (`lite-` tags only), the
//! status bar's update label, the boxes and the installer download.
//!
//! "Update and Restart" (`src/ui/app/update_install.py`) downloads, checks and
//! prepares the update here ([`callisto_core::update_install`]). The main
//! window then asks about unsaved changes ([`Updates::take_question`]) and
//! closes once the installer has permission ([`Updates::take_ready`]).

use std::path::PathBuf;
use std::time::{Duration, Instant};

use callisto_core::update_install::{self, InstallPlan, RunningInstall, State};
use callisto_core::updates::{self, Download, UpdateCheck};
use egui::{Id, Rect, pos2, vec2};

use crate::downloads::jobs::Job;
use crate::fonts::Weight;
use crate::i18n::{joined, mark, shown, text, tr, word};
use crate::theme::Palette;
use crate::ui::message_box::{Answer, Icon, MessageBox, Role};
use crate::ui::{qt, widgets};

/// `QTimer.singleShot(1500, window.check_for_startup_updates)`.
pub const STARTUP_DELAY: Duration = Duration::from_millis(1500);

/// A status bar message for the main window: text and timeout in ms (0 stays).
pub type StatusMessage = (String, u64);

enum Pending {
    Plain,
    Available(UpdateCheck),
    Downloaded(PathBuf),
}

/// The running check, and whether it was asked for (not the startup check).
type Check = (Job<(), Result<UpdateCheck, String>>, bool);

/// The progress dialog's contents.
struct DialogView {
    label: String,
    progress: qt::Progress,
    /// The window grows with the label, never shrinks (`ensureSizeIsAtLeastSizeHint`).
    size: egui::Vec2,
}

impl DialogView {
    fn new() -> Self {
        DialogView {
            label: mark("Downloading update...").into(),
            progress: qt::Progress::busy(),
            size: egui::Vec2::ZERO,
        }
    }

    /// `_on_update_download_progress`.
    fn downloaded(&mut self, done: u64, total: u64) {
        if total > 0 {
            self.progress =
                qt::Progress { min: 0, max: total as i64, value: done.min(total) as i64, format: "%p%".into() };
            let pct = 100.0 * done as f64 / total as f64;
            self.label = text!(
                "Downloading update... {percent:.1f}% ({done} / {total})",
                percent = format!("{pct:.1}"),
                done = updates::format_bytes(done),
                total = updates::format_bytes(total)
            );
        } else {
            self.progress = qt::Progress::busy();
            self.label = if done > 0 {
                text!("Downloading update... {done}", done = updates::format_bytes(done))
            } else {
                mark("Downloading update...").into()
            };
        }
    }

    /// `_show_step`: a step without a percentage.
    fn step(&mut self, label: &str) {
        self.progress = qt::Progress::busy();
        self.label = label.to_owned();
    }
}

struct DownloadDialog {
    job: Job<(u64, u64), Result<Download, String>>,
    view: DialogView,
}

/// What "Update and Restart" reports while it works.
enum Step {
    Downloaded(u64, u64),
    Preparing,
}

/// How far "Update and Restart" is.
enum Stage {
    /// Downloading, checking and preparing; `None` when cancelled, else the prepared copy.
    Preparing(Job<Step, Result<Option<Option<PathBuf>>, String>>),
    /// The main window asks about unsaved changes.
    Asking,
    /// The installer waits for the user's permission.
    Waiting(RunningInstall),
}

struct Installing {
    stage: Stage,
    plan: InstallPlan,
    update: PathBuf,
    sha256: String,
    version: String,
    staged: Option<PathBuf>,
    view: DialogView,
}

pub struct Updates {
    /// The status bar's update label and its tooltip.
    pub status: String,
    pub tooltip: String,
    check: Option<Check>,
    download: Option<DownloadDialog>,
    boxes: Vec<(MessageBox, Pending)>,
    startup_at: Option<Instant>,
    /// What the startup check found, until its window has opened.
    startup_update: Option<UpdateCheck>,
    /// Where "Update and Restart" downloads to.
    pub folder: PathBuf,
    install: Option<Installing>,
    /// The version this start was updated to, until the status bar has said so.
    updated_to: Option<String>,
    /// For the status bar, with the next frame.
    messages: Vec<StatusMessage>,
}

impl Default for Updates {
    fn default() -> Self {
        Self::new()
    }
}

/// Whether Lite may ask GitHub at startup (`CALLISTO_LITE_OFFLINE` keeps it quiet).
fn startup_check_allowed() -> bool {
    std::env::var_os("CALLISTO_LITE_OFFLINE").is_none_or(|v| v.is_empty() || v == "0")
}

impl Updates {
    pub fn new() -> Self {
        Updates {
            status: mark("Updates: not checked").into(),
            tooltip: mark("Updates: not checked").into(),
            check: None,
            download: None,
            boxes: Vec::new(),
            startup_at: None,
            startup_update: None,
            folder: eframe::storage_dir(crate::APP_NAME)
                .unwrap_or_else(|| std::env::temp_dir().join(crate::APP_NAME))
                .join("updates"),
            install: None,
            updated_to: None,
            messages: Vec::new(),
        }
    }

    /// Schedules the startup check.
    pub fn schedule_startup(&mut self) {
        if startup_check_allowed() {
            self.startup_at = Some(Instant::now() + STARTUP_DELAY);
        }
    }

    /// The check is running (Check for Updates... is disabled meanwhile).
    pub fn checking(&self) -> bool {
        self.check.is_some()
    }

    fn set_status(&mut self, text: &str, tooltip: &str) {
        self.status = text.trim().to_owned();
        self.tooltip = if tooltip.trim().is_empty() { self.status.clone() } else { tooltip.trim().to_owned() };
    }

    /// `check_for_app_updates`.
    pub fn check(&mut self, ctx: &egui::Context, interactive: bool) -> Vec<StatusMessage> {
        if self.check.is_some() {
            return vec![(mark("Update check is already running...").into(), 3000)];
        }
        self.set_status(mark("Updates: checking..."), mark("Checking GitHub releases for updates."));
        let job = Job::spawn(ctx, |_| updates::check_for_updates(crate::APP_VERSION).map_err(|e| e.to_string()));
        self.check = Some((job, interactive));
        vec![(mark("Checking for updates...").into(), 0)]
    }

    /// `_on_update_check_finished`.
    pub fn finished(&mut self, result: Result<UpdateCheck, String>, interactive: bool) -> Vec<StatusMessage> {
        let keep = if interactive { 5000 } else { 0 };
        match result {
            Err(e) => {
                let detail = if e.trim().is_empty() { mark("Unknown error.").to_owned() } else { e.trim().to_owned() };
                self.set_status(mark("Updates: check failed"), &detail);
                if interactive {
                    self.boxes.push((
                        MessageBox::ok(
                            Icon::Warning,
                            "Update Check Failed",
                            &text!("Could not check for updates.\n\n{error}", error = word(detail)),
                        ),
                        Pending::Plain,
                    ));
                }
                vec![(mark("Update check failed.").into(), keep)]
            }
            Ok(r) if r.update_available => {
                let latest = if r.latest_version.trim().is_empty() {
                    mark("new version").to_owned()
                } else {
                    r.latest_version.trim().to_owned()
                };
                let latest = word(latest);
                self.set_status(
                    &text!("Updates: v{latest_version} available", latest_version = latest),
                    &text!("Update available: v{latest_version}", latest_version = latest),
                );
                // An update that was put off stays, so it does not download twice.
                self.clear_downloads(update_install::safe_file_name(&r.asset_name).unwrap_or_default());
                if interactive {
                    self.startup_update = None;
                    self.offer(r);
                } else {
                    self.startup_update = Some(r);
                }
                vec![(text!("Update available: v{latest_version}", latest_version = latest), keep)]
            }
            Ok(_) => {
                let v = crate::APP_VERSION;
                self.set_status(
                    mark("Updates: up to date"),
                    &text!("You are already using the latest version (v{version}).", version = v),
                );
                self.clear_downloads("");
                if interactive {
                    self.boxes.push((up_to_date_box(), Pending::Plain));
                }
                let message = match self.updated_to.take() {
                    Some(version) => text!("Updated to v{version}.", version),
                    None => mark("You are already using the latest version.").into(),
                };
                vec![(message, keep)]
            }
        }
    }

    fn offer(&mut self, r: UpdateCheck) {
        self.boxes.push((available_box(&r, plan(&r).is_some()), Pending::Available(r)));
    }

    /// `_show_startup_update`: offers the update that the startup check found,
    /// once nothing else needs an answer (`free`: in the main window).
    pub fn offer_startup(&mut self, ctx: &egui::Context, free: bool) {
        if self.startup_update.is_none() {
            return;
        }
        let busy = ctx.input(|i| i.pointer.any_down() || i.viewport().minimized == Some(true));
        if !free || busy || self.check.is_some() || !self.boxes.is_empty() {
            ctx.request_repaint_after(Duration::from_millis(300));
        } else if let Some(r) = self.startup_update.take() {
            self.offer(r);
        }
    }

    fn clear_downloads(&self, keep: &str) {
        if self.install.is_none() {
            update_install::clear_updates(&self.folder, keep);
        }
    }

    /// `_start_update_download`.
    fn start_download(&mut self, ctx: &egui::Context, r: &UpdateCheck) {
        if self.download.is_some() || self.install.is_some() {
            self.boxes.push((
                MessageBox::ok(Icon::Information, "Update Download", "An update download is already in progress."),
                Pending::Plain,
            ));
            return;
        }
        let url = r.download_url.trim().to_owned();
        if url.is_empty() {
            self.boxes.push((
                MessageBox::ok(Icon::Warning, "Update Download", "No download URL is available for this update."),
                Pending::Plain,
            ));
            return;
        }
        let name = updates::suggest_filename(&url, &r.latest_version, crate::APP_VERSION);
        let Some(path) = rfd::FileDialog::new()
            .set_title(tr("Save Update Installer"))
            .set_directory(super::default_download_dir())
            .set_file_name(&name)
            .add_filter(
                "Installer files (*.exe *.msi *.dmg *.pkg *.deb *.appimage *.zip *.tar.gz)",
                &["exe", "msi", "dmg", "pkg", "deb", "appimage", "zip", "gz"],
            )
            .add_filter("All files (*)", &["*"])
            .save_file()
        else {
            return;
        };
        if path.is_dir() {
            self.boxes.push((
                MessageBox::ok(Icon::Warning, "Invalid Path", "Please choose a file path, not a folder."),
                Pending::Plain,
            ));
            return;
        }
        let job = Job::spawn(ctx, move |rep| {
            let flag = rep.cancel_flag();
            let mut progress = |done: u64, total: u64| rep.send((done, total));
            updates::download(&url, &path, &mut progress, &|| flag.load(std::sync::atomic::Ordering::Relaxed))
                .map_err(|e| e.to_string())
        });
        self.download = Some(DownloadDialog { job, view: DialogView::new() });
    }

    /// "Update and Restart" (`UpdateInstaller.start`).
    pub fn start_install(&mut self, ctx: &egui::Context, r: &UpdateCheck, plan: InstallPlan) {
        if self.download.is_some() || self.install.is_some() {
            self.boxes.push((
                MessageBox::ok(Icon::Information, "Update Download", "An update download is already in progress."),
                Pending::Plain,
            ));
            return;
        }
        let Some(name) = update_install::safe_file_name(&r.asset_name) else { return };
        let (update, url, sha256) = (self.folder.join(name), r.download_url.clone(), r.asset_sha256.clone());
        let (to, hash, how) = (update.clone(), sha256.clone(), plan.clone());
        let job = Job::spawn(ctx, move |rep| {
            let work = || -> anyhow::Result<Option<Option<PathBuf>>> {
                let mut progress = |done, total| rep.send(Step::Downloaded(done, total));
                if !update_install::download_update(&url, &to, &hash, &mut progress, &|| rep.cancelled())?
                    || rep.cancelled()
                {
                    return Ok(None);
                }
                rep.send(Step::Preparing);
                update_install::prepare_update(&how, &to).map(Some)
            };
            work().map_err(|e| e.to_string())
        });
        self.install = Some(Installing {
            stage: Stage::Preparing(job),
            plan,
            update,
            sha256,
            version: r.latest_version.clone(),
            staged: None,
            view: DialogView::new(),
        });
    }

    /// The update is prepared: the main window asks about unsaved changes,
    /// then calls [`Updates::install`] or [`Updates::call_off`].
    pub fn take_question(&mut self) -> bool {
        let Some(i) = &mut self.install else { return false };
        let Stage::Preparing(job) = &mut i.stage else { return false };
        let (steps, done) = job.poll();
        for step in steps {
            match step {
                Step::Downloaded(done, total) => i.view.downloaded(done, total),
                Step::Preparing => i.view.step(mark("Preparing the update...")),
            }
        }
        match done {
            None => false,
            Some(Ok(Some(staged))) => {
                i.staged = staged;
                i.stage = Stage::Asking;
                true
            }
            Some(Ok(None)) => {
                self.install = None;
                self.messages.push((mark("Update download cancelled.").into(), 5000));
                false
            }
            Some(Err(e)) => {
                self.install = None;
                self.download_failed(e);
                false
            }
        }
    }

    /// Something in the main window still works: the update waits for another time.
    pub fn put_off(&mut self) {
        self.discard();
        self.boxes.push((
            MessageBox::ok(
                Icon::Information,
                "Update Ready",
                "The update is downloaded, but another window is still working.\n\nUpdate again when it has finished. The file does not download twice.",
            ),
            Pending::Plain,
        ));
    }

    /// The question about unsaved changes was cancelled.
    pub fn call_off(&mut self) {
        self.discard();
        self.messages.push((mark("The update was not installed.").into(), 5000));
    }

    fn discard(&mut self) {
        if let Some(i) = self.install.take() {
            update_install::discard_prepared(i.staged.as_deref());
        }
    }

    /// Starts the installer, which asks for permission and then waits for Lite to close.
    pub fn install(&mut self) {
        let Some(i) = &mut self.install else { return };
        match update_install::start_install(&i.plan, &i.update, &i.sha256, i.staged.as_deref(), std::process::id()) {
            Ok(running) => {
                i.stage = Stage::Waiting(running);
                i.view.step(mark("Waiting for permission to install the update..."));
            }
            Err(e) => {
                self.call_off();
                self.not_installed(
                    &text!(
                        "The update was not installed. You are still using v{version}.\n\n{error}",
                        version = crate::APP_VERSION,
                        error = word(e.to_string())
                    ),
                    "",
                );
            }
        }
    }

    /// The installer has permission: Lite closes, and it installs this version.
    pub fn take_ready(&mut self) -> Option<String> {
        let i = self.install.as_mut()?;
        let Stage::Waiting(running) = &mut i.stage else { return None };
        match running.state() {
            State::Waiting => None,
            State::Ready => self.install.take().map(|i| i.version),
            State::Failed => {
                let log = running.log_text();
                self.call_off();
                self.not_installed(
                    &text!(
                        "The update was not installed: permission was not given, or the installer could not start.\n\nYou are still using v{version}.",
                        version = crate::APP_VERSION
                    ),
                    &log,
                );
                None
            }
        }
    }

    /// From the question about unsaved changes on, the main window takes no input.
    pub fn blocks_input(&self) -> bool {
        self.install.as_ref().is_some_and(|i| !matches!(i.stage, Stage::Preparing(_)))
    }

    fn not_installed(&mut self, message: &str, log: &str) {
        self.boxes.push((not_installed_box(message, log), Pending::Plain));
    }

    /// `report_last_update`: after a start with an update pending, whether it was installed.
    pub fn report(&mut self, pending: &str) {
        let pending = pending.trim();
        if pending.is_empty() {
            return;
        }
        if !updates::is_newer_version(crate::APP_VERSION, pending) {
            self.updated_to = Some(pending.to_owned());
            return;
        }
        self.messages.push((mark("The update was not installed.").into(), 5000));
        let log = update_install::read_log(&self.folder.join("install.log"));
        self.not_installed(
            &text!(
                "The update to v{latest_version} was not installed. You are still using v{version}.",
                latest_version = pending,
                version = crate::APP_VERSION
            ),
            &log,
        );
    }

    /// `_on_update_download_failed`.
    fn download_failed(&mut self, e: String) {
        self.messages.push((mark("Update download failed.").into(), 5000));
        let msg = if e.trim().is_empty() { mark("Unknown error.").to_owned() } else { e };
        self.boxes.push((
            MessageBox::ok(
                Icon::Critical,
                "Update Download Failed",
                &text!("Could not download the update.\n\n{error}", error = word(msg)),
            ),
            Pending::Plain,
        ));
    }

    /// Runs the check and the download, and shows their windows. Returns
    /// the status bar messages.
    pub fn show(&mut self, ctx: &egui::Context, p: &Palette) -> Vec<StatusMessage> {
        let mut out = std::mem::take(&mut self.messages);
        if let Some(at) = self.startup_at {
            if Instant::now() >= at {
                self.startup_at = None;
                out.extend(self.check(ctx, false));
            } else {
                ctx.request_repaint_after(at - Instant::now());
            }
        }
        if let Some((job, interactive)) = &mut self.check {
            let interactive = *interactive;
            if let (_, Some(result)) = job.poll() {
                self.check = None;
                out.extend(self.finished(result, interactive));
            }
        }
        if let Some(d) = &mut self.download {
            let (msgs, done) = d.job.poll();
            for (done_bytes, total) in msgs {
                d.view.downloaded(done_bytes, total);
            }
            if let Some(result) = done {
                self.download = None;
                match result {
                    Ok(Download::Done(path)) => {
                        out.push((mark("Update downloaded successfully.").into(), 5000));
                        self.boxes.push((downloaded_box(&path), Pending::Downloaded(path)));
                    }
                    Ok(Download::Cancelled) => out.push((mark("Update download cancelled.").into(), 5000)),
                    Err(e) => self.download_failed(e),
                }
            } else if download_dialog(ctx, &mut d.view, !d.job.cancel_requested(), true, p) {
                d.job.request_cancel();
            }
        }
        if let Some(i) = &mut self.install {
            match &i.stage {
                Stage::Preparing(job) => {
                    if download_dialog(ctx, &mut i.view, !job.cancel_requested(), true, p) {
                        job.request_cancel();
                    }
                }
                Stage::Asking => {}
                // Not on top: the system's password prompt must not be behind it.
                Stage::Waiting(_) => {
                    download_dialog(ctx, &mut i.view, false, false, p);
                }
            }
        }
        if let Some((b, _)) = self.boxes.first_mut()
            && let Some(answer) = b.show(ctx, "update_box", p)
        {
            let (b, pending) = self.boxes.remove(0);
            let label = match answer {
                Answer::Button(i) => b.buttons.get(i).map(|(l, _)| l.clone()),
                Answer::Closed => None,
            };
            match (pending, label.as_deref()) {
                (Pending::Available(r), Some("Update and Restart")) => {
                    if let Some(plan) = plan(&r) {
                        self.start_install(ctx, &r, plan);
                    }
                }
                (Pending::Available(r), Some("Download")) => self.start_download(ctx, &r),
                (Pending::Available(r), Some("Release Page")) => {
                    if open::that_detached(r.release_url.trim()).is_err() {
                        self.boxes.push((
                            MessageBox::ok(
                                Icon::Warning,
                                "Open URL Failed",
                                &text!("Could not open URL:\n{text}", text = r.release_url.trim()),
                            ),
                            Pending::Plain,
                        ));
                    }
                }
                (Pending::Downloaded(path), Some("Open File")) => {
                    if open::that_detached(&path).is_err() {
                        self.boxes.push((
                            MessageBox::ok(
                                Icon::Warning,
                                "Open File Failed",
                                &text!("Could not open file:\n{out_path}", out_path = path.display().to_string()),
                            ),
                            Pending::Plain,
                        ));
                    }
                }
                (Pending::Downloaded(path), Some("Open Folder")) => {
                    let folder = path.parent().map(PathBuf::from).unwrap_or(path);
                    if open::that_detached(&folder).is_err() {
                        self.boxes.push((
                            MessageBox::ok(
                                Icon::Warning,
                                "Open Folder Failed",
                                &text!("Could not open folder:\n{folder}", folder = folder.display().to_string()),
                            ),
                            Pending::Plain,
                        ));
                    }
                }
                _ => {}
            }
        }
        out
    }
}

/// `plan_for`: how this update can be installed from here; `None` when it can only be downloaded.
fn plan(r: &UpdateCheck) -> Option<InstallPlan> {
    let known = !r.asset_sha256.is_empty() && r.download_url.starts_with("https://");
    (known && update_install::safe_file_name(&r.asset_name).is_some()).then(update_install::install_plan)?
}

/// `_show_not_installed`.
pub fn not_installed_box(message: &str, log: &str) -> MessageBox {
    let b = MessageBox::ok(Icon::Warning, "Update Not Installed", message);
    if log.is_empty() { b } else { b.details(log) }
}

/// `_show_update_available_dialog`. `can_install`: with "Update and Restart",
/// which a copy run from source does not have, for example.
pub fn available_box(r: &UpdateCheck, can_install: bool) -> MessageBox {
    let mut lines = vec![
        text!("Current version: v{current_version}", current_version = r.current_version),
        text!("Latest version: v{latest_version}", latest_version = r.latest_version),
    ];
    if !r.published_at.is_empty() {
        lines.push(text!(
            "Published: {published_at}",
            published_at = r.published_at.chars().take(10).collect::<String>()
        ));
    }
    if can_install {
        lines.push(String::new());
        lines.push(
            mark("Update and Restart installs the new version and opens the app again. You can save an open project first.")
                .to_owned(),
        );
    }
    let mut b = MessageBox::new(
        Icon::Information,
        "Update Available",
        &text!("A newer version of {app} is available.", app = crate::APP_NAME),
    )
    .informative(&joined("\n", &lines));
    let notes = updates::release_notes_preview(&r.notes, 1400);
    if !notes.is_empty() {
        b = b.details(&notes);
    }
    if can_install {
        b = b.button("Update and Restart", Role::Accept);
    }
    b = b.button("Download", if can_install { Role::Action } else { Role::Accept });
    if !r.release_url.is_empty() && r.release_url != r.download_url {
        b = b.button("Release Page", Role::Action);
    }
    b.button("Close", Role::Reject)
}

pub fn up_to_date_box() -> MessageBox {
    MessageBox::ok(
        Icon::Information,
        "Up to Date",
        &text!("You are using the latest version.\n\nCurrent: v{version}", version = crate::APP_VERSION),
    )
}

/// `_on_update_download_finished`'s box.
pub fn downloaded_box(path: &std::path::Path) -> MessageBox {
    MessageBox::new(Icon::Information, "Update Downloaded", "The update was downloaded successfully.")
        .informative(&text!(
            "Saved to:\n{out_path}\n\nClose the app and run this installer/package to complete the update.",
            out_path = path.display().to_string()
        ))
        .button("Open File", Role::Action)
        .button("Open Folder", Role::Action)
        .button("OK", Role::Accept)
}

/// The progress dialog's size (`QProgressDialog::sizeHint`).
fn progress_size(ctx: &egui::Context, label: &str) -> egui::Vec2 {
    let w = ctx
        .fonts_mut(|f| {
            f.layout_no_wrap(
                label.to_owned(),
                crate::fonts::ui_font(qt::FONT_PX, Weight::Regular),
                egui::Color32::WHITE,
            )
            .size()
            .x
        })
        .ceil();
    vec2((w + 22.0).max(200.0), 11.0 * 2.0 + 26.0 + qt::LINE + 6.0 + qt::BUTTON_H + 6.0)
}

/// The dialog's contents at `size` (`QProgressDialogPrivate::layout`).
/// Returns true for Cancel.
pub fn download_dialog_body(
    ui: &mut egui::Ui,
    label: &str,
    progress: &qt::Progress,
    cancel_enabled: bool,
    p: &Palette,
) -> bool {
    let full = ui.max_rect();
    let (sp, mb, bar_h) = (6.0, 11.0, 26.0);
    let cancel_w = widgets::text_width(ui, tr("Cancel"), qt::FONT_PX, Weight::Regular).ceil() + qt::BUTTON_SIDES;
    let cancel = Rect::from_min_size(
        pos2(full.right() - 11.0 - cancel_w, full.bottom() - mb - qt::BUTTON_H),
        vec2(cancel_w, qt::BUTTON_H),
    );
    let lh = full.height() - mb - bar_h - sp - (qt::BUTTON_H + sp);
    let label_rect = Rect::from_min_size(pos2(full.left() + 11.0, full.top()), vec2(full.width() - 22.0, lh));
    widgets::text_center(ui, label_rect.center(), label, qt::FONT_PX, Weight::Regular, p.text);
    let bar = Rect::from_min_size(pos2(full.left() + 11.0, full.top() + lh + sp), vec2(full.width() - 22.0, bar_h));
    qt::progress_bar(ui, bar, progress, p);
    qt::button(ui, cancel, Id::new("update_download_cancel"), tr("Cancel"), false, cancel_enabled, p).clicked()
}

/// The dialog's window; true when it is cancelled.
fn download_dialog(ctx: &egui::Context, d: &mut DialogView, cancel_enabled: bool, on_top: bool, p: &Palette) -> bool {
    let want = progress_size(ctx, &shown(&d.label));
    let grow = d.size != egui::Vec2::ZERO && (want.x > d.size.x || want.y > d.size.y);
    let size = if d.size == egui::Vec2::ZERO { want } else { d.size.max(want) };
    d.size = size;
    let builder = egui::ViewportBuilder::default()
        .with_title(tr("Downloading Update"))
        .with_inner_size(size)
        .with_resizable(false)
        .with_minimize_button(false)
        .with_maximize_button(false)
        .with_window_level(if on_top { egui::WindowLevel::AlwaysOnTop } else { egui::WindowLevel::Normal });
    let bg = p.page_bg;
    let (label, progress) = (shown(&d.label).into_owned(), d.progress.clone());
    let mut cancel = false;
    ctx.show_viewport_immediate(egui::ViewportId::from_hash_of("update_download"), builder, |ctx, _| {
        if ctx.input(|i| i.viewport().close_requested()) {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            cancel = true;
        }
        if grow {
            ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(size));
        }
        egui::CentralPanel::default().frame(egui::Frame::NONE.fill(bg)).show(ctx, |ui| {
            if download_dialog_body(ui, &label, &progress, cancel_enabled, p) {
                cancel = true;
            }
        });
    });
    ctx.request_repaint_after(Duration::from_millis(100));
    cancel
}

#[cfg(test)]
mod tests {
    use super::*;

    fn found(update_available: bool) -> UpdateCheck {
        UpdateCheck {
            update_available,
            latest_version: "99.0.0-lite".into(),
            download_url: "https://example.invalid/new.exe".into(),
            asset_name: "new.exe".into(),
            asset_sha256: "0".repeat(64),
            ..Default::default()
        }
    }

    #[test]
    fn update_and_restart_comes_before_download() {
        let labels = |can_install| {
            let b = available_box(&found(true), can_install);
            b.buttons.iter().map(|(label, _)| label.clone()).collect::<Vec<_>>()
        };
        assert_eq!(labels(true), ["Update and Restart", "Download", "Close"]);
        assert_eq!(labels(false), ["Download", "Close"]);
        // This test program was not installed.
        assert!(plan(&found(true)).is_none());
    }

    #[test]
    fn a_check_clears_old_downloads_and_says_what_was_installed() {
        let mut u = Updates::new();
        u.folder = std::env::temp_dir().join(format!("callisto-lite-update-check-{}", std::process::id()));
        std::fs::create_dir_all(&u.folder).unwrap();
        let files =
            |u: &Updates| std::fs::read_dir(&u.folder).unwrap().flatten().map(|e| e.file_name()).collect::<Vec<_>>();
        for name in ["old.exe", "new.exe"] {
            std::fs::write(u.folder.join(name), "").unwrap();
        }
        u.finished(Ok(found(true)), false);
        assert_eq!(files(&u), ["new.exe"], "put off, not downloaded twice");
        u.report(crate::APP_VERSION);
        let said = u.finished(Ok(found(false)), false);
        assert_eq!(said, [(format!("Updated to v{}.", crate::APP_VERSION), 0)]);
        assert!(files(&u).is_empty());
        let said = u.finished(Ok(found(false)), false);
        assert_eq!(said, [("You are already using the latest version.".to_owned(), 0)]);
        let _ = std::fs::remove_dir_all(&u.folder);
    }
}
