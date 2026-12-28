//! The Spectral Overview tab: a station's full UTC day per focus code, as
//! Plotutil median-dB panels of four hours each
//! (`CallistoDownloaderApp._build_spectral_overview_tab`,
//! `SpectralOverviewWorker`, `SpectralOverviewScrollArea`).

use std::collections::BTreeMap;
use std::path::PathBuf;
use std::sync::atomic::Ordering;

use callisto_core::mpl::figures::overview_figure;
use callisto_core::mpl::{Axes, AxesText, AxisSpec, Figure, HAlign, Label, Ticks, VAlign, WHITE, hex};
use callisto_core::radio::archive::{
    DOWNLOAD_TIMEOUT_S, Source, agent, check_archive_server, get_with_retries, list_day,
};
use callisto_core::radio::downloader::{self, Candidate};
use callisto_core::radio::spectral_overview::{
    DEFAULT_PANEL_RENDER_COLUMNS, FIGURE_SIZE, OverviewError, OverviewResult, OverviewSource, build_spectral_overview,
};
use chrono::NaiveDate;
use egui::{Id, Rect, Sense, Ui, pos2, vec2};

use super::jobs::{Job, Reporter};
use super::single::section;
use super::stations::{StationCombo, StationLoader, StationService};
use super::{Retry, Shared, at, lay_out};
use crate::figure_view::FigureView;
use crate::i18n::{self, Language, joined, mark, shown, text, tr, word};
use crate::session::NoticeKind;
use crate::ui::qlayout::{BoxLayout, GridLayout, Layout, Policy, Size, WidgetSpec};
use crate::ui::qt;

/// `SpectralOverviewScrollArea._MINIMUM_PREVIEW_HEIGHT`.
const MIN_PREVIEW_HEIGHT: f32 = 650.0;

pub enum Msg {
    Range(i64, i64),
    Value(i64),
    Text(String),
    FocusCodes(Vec<String>),
}

/// How a generation ended without results. A `Server` failure (the listing
/// or every file transfer failed) offers Retry (`serverFailed`).
enum Stop {
    Cancelled,
    Failed(String),
    Server(String),
}

impl From<OverviewError> for Stop {
    fn from(e: OverviewError) -> Self {
        match e {
            OverviewError::Cancelled => Stop::Cancelled,
            OverviewError::Failed(m) => Stop::Failed(m),
        }
    }
}

type OverviewOutcome = Result<(Vec<OverviewResult>, Vec<String>), Stop>;

const READY_STATUS: &str = mark(
    "Select a station and UTC date, then generate full-day Plotutil median-dB overviews for every available focus code.",
);

struct Preview {
    title: String,
    result: Option<OverviewResult>,
    view: FigureView,
    scroll: f32,
}

pub struct OverviewTab {
    pub date: NaiveDate,
    loader: StationLoader,
    combo: StationCombo,
    /// `(label, focus code)`; the first is "all".
    focus: Vec<(String, String)>,
    focus_current: usize,
    job: Option<Job<Msg, OverviewOutcome>>,
    progress: qt::Progress,
    status: String,
    tooltip: String,
    previews: Vec<Preview>,
    /// The language of the placeholder's note.
    placeholder_language: Language,
    current: usize,
    cancelling: bool,
}

impl Default for OverviewTab {
    fn default() -> Self {
        Self::new()
    }
}

fn placeholder() -> Preview {
    // `Figure(figsize=(12, 8))`, axis off, a grey note in the middle.
    let mut x = AxisSpec::origin(hex(0x000000, 1.0));
    x.major = Ticks::None;
    x.minor = Ticks::None;
    x.ticks_low = false;
    x.ticks_high = false;
    x.labels_low = false;
    let y = x.clone();
    let ax = Axes {
        position: [0.125, 0.11, 0.775, 0.77],
        box_aspect: None,
        xlim: (0.0, 1.0),
        ylim: (0.0, 1.0),
        facecolor: None,
        images: Vec::new(),
        x,
        y,
        grids: Vec::new(),
        texts: vec![AxesText {
            x: 0.5,
            y: 0.5,
            label: Label::new(tr("Generated spectral overview will appear here."), 12.0, hex(0x737b84, 1.0)),
            ha: HAlign::Center,
            va: VAlign::Center,
        }],
        spine_color: WHITE,
        spine_width_pt: 0.0,
        title: None,
        title_pad_pt: 6.0,
        scatters: Vec::new(),
        lines: Vec::new(),
        legend: None,
        axis_zorder: 1.5,
        y_log: false,
        spans: Vec::new(),
        data_texts: Vec::new(),
    };
    let fig = Figure {
        width: 1200.0,
        height: 800.0,
        dpi: 100.0,
        facecolor: WHITE,
        axes: vec![ax],
        texts: Vec::new(),
        constrained: None,
    };
    Preview { title: mark("Preview").into(), result: None, view: FigureView::new(fig), scroll: 0.0 }
}

impl OverviewTab {
    pub fn new() -> Self {
        OverviewTab {
            date: chrono::Local::now().date_naive(),
            loader: StationLoader::default(),
            combo: StationCombo::default(),
            focus: vec![(mark("All available focus codes").into(), String::new())],
            focus_current: 0,
            job: None,
            progress: qt::Progress::busy(),
            status: READY_STATUS.into(),
            tooltip: String::new(),
            previews: vec![placeholder()],
            placeholder_language: i18n::active(),
            current: 0,
            cancelling: false,
        }
    }

    pub fn is_running(&self) -> bool {
        self.job.is_some()
    }

    pub fn request_cancel(&mut self) {
        if let Some(j) = &self.job {
            j.request_cancel();
        }
    }

    pub fn request_stations(&mut self, svc: &StationService) {
        if let Some(e) = self.loader.request(svc, &[self.date]) {
            self.combo.apply(&e);
        }
    }

    /// The server the tab starts on, before its first station lookup.
    pub(crate) fn start_on(&mut self, source: Source) {
        self.loader.source = source;
    }

    /// The selected server changed: the overviews of the previous one go,
    /// the station list reloads, and a listed station stays selected.
    pub(crate) fn set_source(&mut self, svc: &StationService, source: Source) {
        self.combo.remember_current();
        self.previews = vec![placeholder()];
        self.current = 0;
        self.reset_focus();
        self.status = READY_STATUS.into();
        self.tooltip.clear();
        if let Some(e) = self.loader.set_source(svc, source) {
            self.combo.apply(&e);
            self.reset_focus();
        }
    }

    fn reset_focus(&mut self) {
        self.focus = vec![(mark("All available focus codes").into(), String::new())];
        self.focus_current = 0;
    }

    pub fn tick(&mut self, sh: &mut Shared) {
        if let Some(e) = self.loader.tick(&sh.ctx, sh.svc, sh.resolved) {
            self.combo.apply(&e);
            // currentTextChanged resets the focus selector.
            self.reset_focus();
        }
        let Some(job) = &mut self.job else { return };
        let (msgs, done) = job.poll();
        for m in msgs {
            match m {
                Msg::Range(a, b) => {
                    self.progress.min = a;
                    self.progress.max = b;
                }
                Msg::Value(v) => self.progress.value = v,
                Msg::Text(t) => {
                    if !self.cancelling {
                        self.status = t;
                    }
                }
                Msg::FocusCodes(codes) => {
                    // `_update_overview_focus_codes`.
                    let requested = self.focus[self.focus_current].1.clone();
                    self.focus =
                        vec![(text!("All available focus codes ({count})", count = codes.len()), String::new())];
                    self.focus.extend(codes.iter().map(|c| (c.clone(), c.clone())));
                    self.focus_current =
                        self.focus.iter().position(|f| !requested.is_empty() && f.1 == requested).unwrap_or(0);
                }
            }
        }
        let Some(outcome) = done else { return };
        self.job = None;
        self.cancelling = false;
        match outcome {
            Err(Stop::Cancelled) => self.status = mark("Spectral overview generation cancelled.").into(),
            Err(Stop::Failed(m) | Stop::Server(m)) if m.is_empty() => {
                self.status = mark("Spectral overview generation failed.").into();
                sh.out.notice(
                    NoticeKind::Critical,
                    "Spectral Overview Failed",
                    "Could not generate the spectral overview.",
                );
            }
            Err(Stop::Failed(m)) => {
                self.status = mark("Spectral overview generation failed.").into();
                sh.out.notice(NoticeKind::Critical, "Spectral Overview Failed", m);
            }
            Err(Stop::Server(m)) => {
                self.status = mark("Spectral overview generation failed.").into();
                sh.out.server_failed(m.clone(), Retry::OverviewGenerate);
                sh.out.notice(NoticeKind::Critical, "Spectral Overview Failed", m);
            }
            Ok((results, errors)) => {
                let total: usize = results.iter().map(|r| r.total_sources).sum();
                let loaded: usize = results.iter().map(|r| r.loaded_sources).sum();
                let warnings: usize = results.iter().map(|r| r.warnings.len()).sum::<usize>() + errors.len();
                let codes = results.iter().map(|r| r.focus_code.clone()).collect::<Vec<_>>().join(", ");
                let mut status = text!(
                    "Generated {count} focus-code overview(s): {focus_codes}. Loaded {loaded}/{total} FITS file(s) from {server}.",
                    count = results.len(),
                    focus_codes = codes,
                    loaded,
                    total,
                    server = self.loader.source.label(),
                );
                let mut details = errors.clone();
                details.extend(results.iter().flat_map(|r| {
                    r.warnings
                        .iter()
                        .map(|w| text!("Focus {focus_code}: {warning}", focus_code = &r.focus_code, warning = word(w)))
                }));
                if warnings > 0 {
                    let more = text!("{count} warning(s); hover for details.", count = warnings);
                    status = joined(" ", [status, more]);
                    self.tooltip = joined("\n", details);
                } else {
                    self.tooltip.clear();
                }
                self.status = status;
                self.previews = results
                    .into_iter()
                    .map(|r| {
                        let fig = overview_figure(&r, FIGURE_SIZE.0 * 100.0, FIGURE_SIZE.1 * 100.0);
                        Preview {
                            title: text!("Focus {focus_code}", focus_code = &r.focus_code),
                            result: Some(r),
                            view: FigureView::new(fig),
                            scroll: 0.0,
                        }
                    })
                    .collect();
                self.current = 0;
            }
        }
    }

    /// The focus codes as listed; the first item is the app's own text.
    fn focus_texts(&self) -> Vec<String> {
        self.focus
            .iter()
            .map(|(text, code)| if code.is_empty() { shown(text).into_owned() } else { text.clone() })
            .collect()
    }

    fn layout(&self, ui: &Ui) -> Layout {
        let running = self.job.is_some();
        let focus_texts = self.focus_texts();
        let focus_labels: Vec<&str> = focus_texts.iter().map(String::as_str).collect();
        let grid = GridLayout::new([9; 4], 8, 8)
            .column_stretch(3, 1)
            .widget(qt::label_spec(ui, "date_label", tr("Date (UTC):")), 0, 0)
            .widget(qt::date_spec(ui, "date", "9999-12-31").min_width(128), 0, 1)
            .widget(qt::label_spec(ui, "station_label", tr("Station:")), 0, 2)
            .widget_span(qt::combo_len_spec("station", 22).min_width(180), 0, 3, 1, 3)
            .widget_span(super::status_label(ui, "stations_status", &self.loader.summary), 1, 0, 1, 6)
            .widget(qt::label_spec(ui, "focus_label", tr("Focus code:")), 2, 0)
            .widget(qt::combo_spec(ui, "focus", &focus_labels).min_width(180), 2, 1)
            .widget_span(qt::button_spec(ui, "generate", tr("Generate Overview"), true), 2, 2, 1, 2)
            .widget(qt::button_spec(ui, "cancel", tr("Cancel"), false), 2, 4)
            .widget(qt::button_spec(ui, "export", tr("Export..."), false), 2, 5)
            .widget_span(qt::progress_spec("progress").hidden(!running), 3, 0, 1, 6)
            .widget_span(super::status_label(ui, "status", &self.status), 4, 0, 1, 6);
        let plot = BoxLayout::v([9; 4], 6).widget(WidgetSpec::new(
            "preview_tabs",
            Size::new(620, 484),
            Policy::Expanding,
            Policy::Expanding,
        ));
        BoxLayout::v([2, 10, 2, 2], 8).add(section("controls", grid)).add_stretched(section("plot", plot), 1).into()
    }

    pub fn show(&mut self, ui: &mut Ui, page: Rect, sh: &mut Shared) {
        let p = sh.p;
        let running = self.job.is_some();
        let (g, o) = lay_out(&self.layout(ui), page);
        qt::section_box(ui, at(&g, o, "controls"), tr("Full-Day Spectral Overview"), p);
        qt::section_box(ui, at(&g, o, "plot"), tr("Overview Preview"), p);
        for (id, text) in
            [("date_label", tr("Date (UTC):")), ("station_label", tr("Station:")), ("focus_label", tr("Focus code:"))]
        {
            qt::label(ui, at(&g, o, id), text, p.text);
        }
        if qt::date_edit(ui, at(&g, o, "date"), Id::new("overview_date"), &mut self.date, !running, p) {
            self.request_stations(sh.svc);
            self.reset_focus();
        }
        if let Some(i) = qt::combo(
            ui,
            at(&g, o, "station"),
            Id::new("overview_station"),
            &self.combo.items,
            self.combo.current,
            &self.combo.placeholder,
            !running,
            p,
        ) {
            if self.combo.current != Some(i) {
                self.reset_focus();
            }
            self.combo.activate(i);
        }
        let status_rect = at(&g, o, "stations_status");
        if self.loader.retry {
            if qt::status_with_link(ui, status_rect, Id::new("overview_retry"), &self.loader.summary, tr("Retry"), p)
                && let Some(e) = self.loader.reload(sh.svc)
            {
                self.combo.apply(&e);
            }
        } else {
            qt::status(ui, status_rect, &self.loader.summary, p);
        }
        let labels = self.focus_texts();
        if let Some(i) = qt::combo(
            ui,
            at(&g, o, "focus"),
            Id::new("overview_focus"),
            &labels,
            Some(self.focus_current),
            "",
            !running,
            p,
        ) {
            self.focus_current = i;
        }
        if qt::button(
            ui,
            at(&g, o, "generate"),
            Id::new("overview_generate"),
            tr("Generate Overview"),
            true,
            !running,
            p,
        )
        .clicked()
        {
            self.generate(sh);
        }
        if qt::button(
            ui,
            at(&g, o, "cancel"),
            Id::new("overview_cancel"),
            tr("Cancel"),
            false,
            running && !self.cancelling,
            p,
        )
        .clicked()
        {
            self.status = mark("Cancelling spectral overview generation...").into();
            self.cancelling = true;
            self.request_cancel();
        }
        let can_export = !running && self.previews.get(self.current).is_some_and(|x| x.result.is_some());
        if qt::button(ui, at(&g, o, "export"), Id::new("overview_export"), tr("Export..."), false, can_export, p)
            .clicked()
        {
            self.export(sh);
        }
        if running {
            qt::progress_bar(ui, at(&g, o, "progress"), &self.progress, p);
        }
        let status_rect = at(&g, o, "status");
        qt::status(ui, status_rect, &self.status, p);
        if !self.tooltip.is_empty() {
            ui.interact(status_rect, Id::new("overview_status_tip"), Sense::hover())
                .on_hover_text(shown(&self.tooltip).into_owned());
        }
        self.preview_area(ui, at(&g, o, "preview_tabs"), p);
    }

    /// The inner tab widget: `#DownloaderTabs`-styled tabs over a Fusion
    /// pane holding the scrolling canvas.
    fn preview_area(&mut self, ui: &mut Ui, rect: Rect, p: &crate::theme::Palette) {
        if self.placeholder_language != i18n::active() {
            self.placeholder_language = i18n::active();
            self.previews.iter_mut().filter(|x| x.result.is_none()).for_each(|x| *x = placeholder());
        }
        let titles: Vec<&str> = self.previews.iter().map(|x| x.title.as_str()).collect();
        let enabled = vec![true; titles.len()];
        if let Some(i) = qt::tab_bar(ui, rect.min, Id::new("overview_tabs"), &titles, self.current, &enabled, p) {
            self.current = i;
        }
        let pane = Rect::from_min_max(pos2(rect.left(), rect.top() + 42.0), rect.max);
        ui.painter().rect_filled(pane, 0.0, p.qt.tab_frame());
        let area = pane.shrink(2.0);
        // QScrollArea: 1 px frame, the canvas as wide as the viewport.
        ui.painter().rect_stroke(
            area,
            0.0,
            egui::Stroke::new(1.0, crate::theme::darken(p.qt.window, 1.4)),
            egui::StrokeKind::Inside,
        );
        let vp = area.shrink(1.0);
        let Some(preview) = self.previews.get_mut(self.current) else { return };
        let mut canvas_h = |w: f32| MIN_PREVIEW_HEIGHT.max((w * (FIGURE_SIZE.1 / FIGURE_SIZE.0) as f32).round());
        let mut width = vp.width();
        let scroll = canvas_h(width) > vp.height();
        if scroll {
            width -= 10.0;
        }
        let height = canvas_h(width);
        let max_scroll = (height - vp.height()).max(0.0);
        if ui.rect_contains_pointer(vp) {
            let dy = ui.input(|i| i.smooth_scroll_delta.y);
            preview.scroll = (preview.scroll - dy).clamp(0.0, max_scroll);
        }
        preview.scroll = preview.scroll.clamp(0.0, max_scroll);
        let canvas = Rect::from_min_size(pos2(vp.left(), vp.top() - preview.scroll.round()), vec2(width, height));
        let clip = ui.new_child(egui::UiBuilder::new().max_rect(vp));
        let mut clipped = clip;
        clipped.set_clip_rect(vp);
        preview.view.show(&clipped, canvas);
        if scroll {
            let track =
                Rect::from_min_max(pos2(vp.right() - 10.0, vp.top() + 4.0), pos2(vp.right(), vp.bottom() - 4.0));
            let handle_h = (track.height() * vp.height() / height).max(24.0);
            let y = track.top()
                + (track.height() - handle_h) * if max_scroll > 0.0 { preview.scroll / max_scroll } else { 0.0 };
            let resp = ui.interact(track, Id::new(("overview_vbar", self.current)), Sense::drag());
            if resp.dragged() {
                preview.scroll =
                    (preview.scroll + resp.drag_delta().y * height / track.height()).clamp(0.0, max_scroll);
            }
            ui.painter().rect_filled(Rect::from_min_size(pos2(track.left(), y), vec2(10.0, handle_h)), 5.0, p.border);
        }
        let _ = &mut canvas_h;
    }

    /// Scripted steps (`DownloaderDialog::run_script`).
    pub(crate) fn script(&mut self, args: &[&str], sh: &mut Shared) {
        match args {
            ["station", name] => {
                self.combo.set_text(name);
                self.reset_focus();
            }
            ["generate"] => self.generate(sh),
            _ => {}
        }
    }

    /// `generate_spectral_overview`.
    pub(crate) fn generate(&mut self, sh: &mut Shared) {
        if self.job.is_some() {
            return sh.out.notice(
                NoticeKind::Information,
                "Overview In Progress",
                "A spectral overview is already being generated.",
            );
        }
        let station = self.combo.text().trim().to_owned();
        if station.is_empty() {
            return sh.out.notice(NoticeKind::Information, "No Station", self.loader.no_station_text());
        }
        let focus = self.focus[self.focus_current].1.clone();
        sh.out.clear_server_failure = true;
        self.progress = qt::Progress::busy();
        let source = self.loader.source;
        self.status =
            text!("Preparing full-day spectral overview from {server_label}...", server_label = source.label());
        self.tooltip.clear();
        let date = self.date;
        self.job = Some(Job::spawn(&sh.ctx, move |r| run(source, date, &station, &focus, r)));
    }

    /// `export_spectral_overview`.
    fn export(&mut self, sh: &mut Shared) {
        let Some(preview) = self.previews.get(self.current) else { return };
        let (Some(result), Some(fig)) = (&preview.result, preview.view.figure()) else {
            return sh.out.notice(
                NoticeKind::Information,
                "Export Spectral Overview",
                "Generate a spectral overview before exporting.",
            );
        };
        let name = format!(
            "{}_{}_{}_spectral_overview",
            result.station,
            result.observation_date.format("%Y%m%d"),
            result.focus_code
        );
        let Some(path) = rfd::FileDialog::new()
            .set_title(tr("Export Spectral Overview"))
            .set_file_name(crate::figure_export::figure_file_name(&name))
            .add_filter("PNG (*.png)", &["png"])
            .add_filter("PDF (*.pdf)", &["pdf"])
            .add_filter("EPS (*.eps)", &["eps"])
            .add_filter("SVG (*.svg)", &["svg"])
            .add_filter("TIFF (*.tiff)", &["tiff", "tif"])
            .save_file()
        else {
            return;
        };
        let path: PathBuf =
            crate::figure_export::with_figure_extension(path, &crate::figure_export::FIGURE_EXTENSIONS).0;
        match crate::figure_export::save_figure(&sh.ctx, fig, &path, 300.0) {
            Ok(()) => sh.out.notice(
                NoticeKind::Information,
                "Export Spectral Overview",
                text!("Spectral overview saved:\n{path}", path = path.display().to_string()),
            ),
            Err(e) => sh.out.notice(
                NoticeKind::Critical,
                "Export Spectral Overview Failed",
                text!("Could not export spectral overview:\n{error}", error = word(e.to_string())),
            ),
        }
    }
}

/// `SpectralOverviewWorker.run`, on the server it was started with.
fn run(source: Source, date: NaiveDate, station: &str, focus_code: &str, r: &Reporter<Msg>) -> OverviewOutcome {
    let flag = r.cancel_flag();
    let cancelled = move || flag.load(Ordering::Relaxed);
    let check = |c: &dyn Fn() -> bool| if c() { Err(Stop::Cancelled) } else { Ok(()) };
    let fail = |m: String| Stop::Failed(m);
    let server = source.label();
    // A server message names the server once (`serverFailed`).
    let server_failed =
        |m: String| Stop::Server(if m.contains(server) { m } else { joined(" ", [&format!("{server}:"), &m]) });
    check(&cancelled)?;
    r.send(Msg::Text(text!("Reading the selected day from {server}...", server)));
    let (ok, message) = check_archive_server(source);
    if !ok {
        return Err(server_failed(text!(
            "{server} FITS server is not responding: {error}",
            server,
            error = word(message),
        )));
    }
    let urls: Vec<String> = list_day(source, date, false)
        .map_err(|e| server_failed(e.to_string()))?
        .into_iter()
        .map(|f| f.download_url)
        .collect();
    let candidates = downloader::filter_spectral_overview_candidates(&urls, &source.day_url(date), station, date);
    if candidates.is_empty() {
        return Err(fail(mark("No FITS files were found for the selected station on that UTC date.").into()));
    }
    let groups: BTreeMap<String, Vec<Candidate>> = downloader::group_by_focus_code(&candidates);
    let codes: Vec<String> = groups.keys().cloned().collect();
    if codes.is_empty() {
        return Err(fail(mark("No focus codes were found for the selected station and date.").into()));
    }
    let selected_codes: Vec<String> = if focus_code.is_empty() {
        codes.clone()
    } else if groups.contains_key(focus_code) {
        vec![focus_code.to_owned()]
    } else {
        return Err(fail(text!(
            "Focus code '{focus_code}' is not available for the selected station and date.",
            focus_code,
        )));
    };
    let selected: Vec<&Candidate> = selected_codes.iter().flat_map(|c| groups[c].iter()).collect();
    r.send(Msg::FocusCodes(codes));
    r.send(Msg::Range(0, selected.len() as i64));
    r.send(Msg::Value(0));

    let temp = std::env::temp_dir().join(format!(
        "callisto_spectral_overview_{}_{}",
        std::process::id(),
        chrono::Utc::now().timestamp_millis()
    ));
    std::fs::create_dir_all(&temp).map_err(|e| fail(e.to_string()))?;
    struct Cleanup(PathBuf);
    impl Drop for Cleanup {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }
    let _cleanup = Cleanup(temp.clone());
    let mut warnings: BTreeMap<String, Vec<String>> = selected_codes.iter().map(|c| (c.clone(), Vec::new())).collect();
    let mut sources: BTreeMap<String, Vec<OverviewSource>> =
        selected_codes.iter().map(|c| (c.clone(), Vec::new())).collect();
    let agent = agent(DOWNLOAD_TIMEOUT_S);
    for (i, c) in selected.iter().enumerate() {
        check(&cancelled)?;
        r.send(Msg::Text(text!(
            "Downloading {filename} ({index}/{count})...",
            filename = &c.filename,
            index = i + 1,
            count = selected.len(),
        )));
        let out = temp.join(&c.filename);
        let got = (|| -> Result<(), String> {
            let (status, resp) = get_with_retries(&agent, &c.url).map_err(|e| e.to_string())?;
            if status >= 400 {
                return Err(format!("{status} Client Error for url: {}", c.url));
            }
            let mut reader = resp.into_body().into_reader();
            let mut file = std::fs::File::create(&out).map_err(|e| e.to_string())?;
            let mut buf = vec![0u8; 128 * 1024];
            loop {
                if cancelled() {
                    return Err("cancelled".into());
                }
                let n = std::io::Read::read(&mut reader, &mut buf).map_err(|e| e.to_string())?;
                if n == 0 {
                    break;
                }
                std::io::Write::write_all(&mut file, &buf[..n]).map_err(|e| e.to_string())?;
            }
            Ok(())
        })();
        check(&cancelled)?;
        match got {
            Ok(()) => sources.get_mut(&c.receiver_id).unwrap().push(OverviewSource {
                path: out.to_string_lossy().into_owned(),
                station: c.station.clone(),
                observed_at: c.observed_at.unwrap(),
                focus_code: c.receiver_id.clone(),
                filename: c.filename.clone(),
            }),
            Err(e) => warnings.get_mut(&c.receiver_id).unwrap().push(format!("{}: {e}", c.filename)),
        }
        r.send(Msg::Value(i as i64 + 1));
    }
    if sources.values().all(Vec::is_empty) {
        return Err(server_failed(text!(
            "None of the selected focus-code FITS files could be downloaded from {server}.",
            server,
        )));
    }
    r.send(Msg::Range(0, 0));
    let mut results = Vec::new();
    let mut errors = Vec::new();
    for (k, code) in selected_codes.iter().enumerate() {
        check(&cancelled)?;
        let src = &sources[code];
        if src.is_empty() {
            errors.push(text!("Focus code {focus_code}: no FITS files could be downloaded.", focus_code = code));
            continue;
        }
        r.send(Msg::Text(text!(
            "Building focus code {focus_code} ({focus_index}/{count})...",
            focus_code = code,
            focus_index = k + 1,
            count = selected_codes.len(),
        )));
        let flag = r.cancel_flag();
        let is_cancelled = move || flag.load(Ordering::Relaxed);
        match build_spectral_overview(src, DEFAULT_PANEL_RENDER_COLUMNS, &is_cancelled, &mut |m| {
            r.send(Msg::Text(m.to_owned()))
        }) {
            Ok(mut result) => {
                result.total_sources = groups[code].len();
                let mut w = warnings[code].clone();
                w.extend(result.warnings);
                result.warnings = w;
                results.push(result);
            }
            Err(OverviewError::Cancelled) => return Err(Stop::Cancelled),
            Err(OverviewError::Failed(e)) => {
                errors.push(text!("Focus code {focus_code}: {error}", focus_code = code, error = word(e)))
            }
        }
    }
    if results.is_empty() {
        let text = if errors.is_empty() {
            mark("No focus-code overview could be generated.").to_owned()
        } else {
            joined("\n", errors)
        };
        return Err(fail(text));
    }
    check(&cancelled)?;
    Ok((results, errors))
}
