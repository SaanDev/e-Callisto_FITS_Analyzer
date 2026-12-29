//! The full app's downloader figures: the FITS preview
//! (`callisto_downloader._build_plotutil_preview_figure` +
//! `AppTheme.apply_mpl`) and the full-day spectral overview
//! (`spectral_overview.render_spectral_overview_figure`); and the PNGs
//! batch processing writes (`batch_processing.save_background_subtracted_png`),
//! and the multi-station comparison's grid export
//! (`multi_station_comparison.render_comparison_grid_figure`).

use std::sync::Arc;

use super::{
    Axes, AxesText, AxisSpec, BLACK, Face, FigText, Figure, Formatter, Grid, HAlign, Image, Interpolation, Label, Rgba,
    Side, Ticks, VAlign, WHITE, colorbar_beside, colorbar_image, grid_positions, hex, subplot_with_colorbar,
};
use crate::plot::Colormap;
use crate::radio::array::Array2;
use crate::radio::batch::{BatchFigureSpec, format_ut_tick};
use crate::radio::comparison::{
    Alignment, PanelPayload, comparison_colormap, dataset_extent, grid_dimensions, ut_tick,
};
use crate::radio::frequency_axis::{format_g, frequency_edges, rows_for_image};
use crate::radio::image_spectrum::axes::format_clock;
use crate::radio::image_spectrum::{ImageSpectrum, Scale};
use crate::radio::processing::{BackgroundMethod, PLOTUTIL_DB_SCALE, subtract_background};
use crate::radio::spectral_overview::{DISPLAY_LIMITS, OverviewResult, SECONDS_PER_PANEL};

/// The Qt palette colours `AppTheme.apply_mpl` gives a figure.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct QtColors {
    /// `QPalette.Window`: the figure background.
    pub window: Rgba,
    /// `QPalette.Base`: the axes background.
    pub base: Rgba,
    /// `QPalette.WindowText`: ticks, labels, spines.
    pub text: Rgba,
    /// `QPalette.Mid`: the grid (alpha 0.25).
    pub mid: Rgba,
}

pub(super) fn colorbar_axes(
    position: [f64; 4],
    box_aspect: Option<(f64, (f64, f64))>,
    image: Image,
    fg: Rgba,
    label: Label,
    tick_pt: f64,
) -> Axes {
    let (vmin, vmax) = (image.vmin, image.vmax);
    let mut y = AxisSpec::origin(fg);
    y.ticks_low = false;
    y.labels_low = false;
    y.labels_high = true;
    y.label_side = Side::High;
    y.label = Some(label);
    y.tick_label_pt = tick_pt;
    let mut x = AxisSpec::origin(fg);
    x.major = Ticks::None;
    x.minor = Ticks::None;
    x.ticks_low = false;
    x.ticks_high = false;
    x.labels_low = false;
    Axes {
        position,
        box_aspect,
        xlim: (0.0, 1.0),
        ylim: (vmin, vmax),
        facecolor: None,
        images: vec![image],
        x,
        y,
        grids: Vec::new(),
        texts: Vec::new(),
        spine_color: fg,
        spine_width_pt: 1.5,
        title: None,
        title_pad_pt: 6.0,
        scatters: Vec::new(),
        lines: Vec::new(),
        legend: None,
        axis_zorder: 1.5,
        y_log: false,
        spans: Vec::new(),
        data_texts: Vec::new(),
    }
}

/// `_build_plotutil_preview_figure` for a canvas of `width` × `height`
/// logical pixels.
pub fn preview_figure(data: &Array2, freqs: &[f64], times: &[f64], width: f64, height: f64, c: QtColors) -> Figure {
    let db = subtract_background(data, BackgroundMethod::PlotutilMedianDb, None, false, PLOTUTIL_DB_SCALE);
    let inferno = Colormap::by_name("inferno");
    let (vmin, vmax) = DISPLAY_LIMITS;
    let mut x = AxisSpec::origin(c.text);
    let mut y = AxisSpec::origin(c.text);
    let finite = |v: &[f64]| v.iter().copied().filter(|x| x.is_finite()).collect::<Vec<_>>();
    let (fs, ts) = (finite(freqs), finite(times));
    let (extent, origin_upper, xlim, ylim) = if freqs.len() > 1 && times.len() > 1 && !fs.is_empty() && !ts.is_empty() {
        let (fmin, fmax) =
            (fs.iter().copied().fold(f64::INFINITY, f64::min), fs.iter().copied().fold(f64::NEG_INFINITY, f64::max));
        let (tmin, tmax) =
            (ts.iter().copied().fold(f64::INFINITY, f64::min), ts.iter().copied().fold(f64::NEG_INFINITY, f64::max));
        x.label = Some(Label::new("Time [s]", 12.0, c.text));
        y.label = Some(Label::new("Frequency [MHz]", 12.0, c.text));
        ([tmin, tmax, fmin, fmax], freqs[0] > freqs[freqs.len() - 1], (tmin, tmax), (fmin, fmax))
    } else {
        // Channels, with 0 at the bottom.
        x.label = Some(Label::new("Time bin", 12.0, c.text));
        y.label = Some(Label::new("Frequency channel", 12.0, c.text));
        let (rows, cols) = (db.rows as f64, db.cols as f64);
        ([-0.5, cols - 0.5, -0.5, rows - 0.5], false, (-0.5, cols - 0.5), (0.0, rows - 1.0))
    };
    let image = Image {
        data: rows_for_image(&Arc::new(db), freqs),
        extent,
        origin_upper,
        cmap: inferno,
        vmin,
        vmax,
        interpolation: Interpolation::Auto,
    };
    let (main, cbar, aspect) = subplot_with_colorbar();
    let mut grid_color = c.mid;
    grid_color[3] = (0.25f64 * 255.0).round() as u8;
    let ax = Axes {
        position: main,
        box_aspect: None,
        xlim,
        ylim,
        facecolor: Some(c.base),
        images: vec![image],
        x,
        y,
        grids: vec![Grid { major: true, color: grid_color, width_pt: 0.8 }],
        texts: Vec::new(),
        spine_color: c.text,
        spine_width_pt: 1.5,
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
    let bar = colorbar_axes(
        cbar,
        Some(aspect),
        colorbar_image(&inferno, vmin, vmax),
        c.text,
        Label::new("Background-subtracted intensity [dB]", 12.0, c.text),
        12.0,
    );
    Figure { width, height, dpi: 100.0, facecolor: c.window, axes: vec![ax, bar], texts: Vec::new(), constrained: None }
}

/// `_resolve_cmap`: a known colormap, else viridis.
fn batch_cmap(name: &str) -> Colormap {
    let c = Colormap::by_name(name.trim());
    if c.name == name.trim() || name.trim().eq_ignore_ascii_case("custom") { c } else { Colormap::by_name("viridis") }
}

/// `save_background_subtracted_png`'s figure: `Figure(figsize=(10, 6))`,
/// the image with its colour bar, title and labels, UT ticks when asked,
/// the locked display range when given.
pub fn batch_figure(spec: &BatchFigureSpec) -> Figure {
    let cmap = batch_cmap(&spec.cmap_name);
    let (vmin, vmax) = spec.levels.unwrap_or((0.0, 1.0));
    let mut x = AxisSpec::origin(BLACK);
    let mut y = AxisSpec::origin(BLACK);
    x.label = spec.x_label.as_ref().map(|t| Label::new(t.clone(), 12.0, BLACK));
    y.label = spec.y_label.as_ref().map(|t| Label::new(t.clone(), 12.0, BLACK));
    if let Some((start, seconds)) = spec.ut_ticks {
        x.formatter = Formatter::Func(Arc::new(move |v: f64| format_ut_tick(v, start, seconds)));
    }
    let [x0, x1, bottom, top] = spec.extent;
    let image = Image {
        data: rows_for_image(&Arc::new(spec.display.clone()), &spec.freqs),
        extent: spec.extent,
        origin_upper: true,
        cmap,
        vmin,
        vmax,
        interpolation: Interpolation::Auto,
    };
    let (main, cbar, aspect) = subplot_with_colorbar();
    let mut ax = Axes::new(main, x, y);
    ax.xlim = spec.xlim.unwrap_or((x0, x1));
    ax.ylim = spec.ylim.unwrap_or((bottom, top));
    ax.facecolor = Some(WHITE);
    ax.images = vec![image];
    ax.title = spec.title.as_ref().map(|t| Label::new(t.clone(), 14.4, BLACK));
    let bar = colorbar_axes(
        cbar,
        Some(aspect),
        colorbar_image(&cmap, vmin, vmax),
        BLACK,
        Label::new(spec.colorbar_label.clone(), 12.0, BLACK),
        12.0,
    );
    Figure {
        width: 1000.0,
        height: 600.0,
        dpi: 100.0,
        facecolor: WHITE,
        axes: vec![ax, bar],
        texts: Vec::new(),
        constrained: None,
    }
}

/// What the grid export draws the panels with.
#[derive(Clone, Debug)]
pub struct GridOptions {
    /// The panels' time alignment, as the window last rendered them.
    pub alignment: Alignment,
    /// The locked display range's times, when one is locked.
    pub time_range: Option<(f64, f64)>,
    pub use_db: bool,
    /// `comparison_unit` when it is not dB.
    pub linear_unit: String,
    pub cmap: String,
    /// `COLOR_SCALE_PER_STATION`: a colour bar beside every panel.
    pub per_station: bool,
    pub columns: Option<usize>,
    pub title: String,
}

/// `render_comparison_grid_figure`: the panels in a grid on a shared time
/// axis, each in its own frequency range, titled, with one colour bar on
/// the right or one per panel.
pub fn comparison_grid_figure(payloads: &[PanelPayload], o: &GridOptions) -> Figure {
    let n = payloads.len().max(1);
    let (rows, cols) = grid_dimensions(n, o.columns);
    let (width, height) = ((5.0 * cols as f64 + 1.2) * 100.0, (3.6 * rows as f64 + 1.4) * 100.0);
    let extents: Vec<[f64; 4]> = payloads.iter().map(|p| dataset_extent(&p.dataset, &p.time_axis)).collect();
    let xlim = o.time_range.unwrap_or_else(|| {
        (
            extents.iter().map(|e| e[0]).fold(f64::INFINITY, f64::min),
            extents.iter().map(|e| e[1]).fold(f64::NEG_INFINITY, f64::max),
        )
    });
    let show_seconds = (xlim.1 - xlim.0).abs() <= 300.0;
    let ut = o.alignment == Alignment::Ut;
    let right = if o.per_station { 0.89 } else { 0.865 };
    let (bottoms, tops, lefts, rights) = grid_positions([0.075, 0.08, right, 0.84], rows, cols, 0.28, 0.48, &[], &[]);
    let cmap = comparison_colormap(&o.cmap);
    let unit = format!("Intensity [{}]", if o.use_db { "dB" } else { o.linear_unit.as_str() });
    let mut axes = Vec::new();
    let mut bars = Vec::new();
    for (i, (p, ext)) in payloads.iter().zip(&extents).enumerate() {
        let (r, c) = (i / cols, i % cols);
        let cell = [lefts[c], bottoms[r], rights[c], tops[r]];
        let (position, bar) = if o.per_station {
            let (main, bar, aspect) = colorbar_beside(cell, 0.038, 0.018);
            (main, Some((bar, aspect)))
        } else {
            ([cell[0], cell[1], cell[2] - cell[0], cell[3] - cell[1]], None)
        };
        let mut x = AxisSpec::origin(BLACK);
        let mut y = AxisSpec::origin(BLACK);
        x.tick_label_pt = 8.0;
        y.tick_label_pt = 8.0;
        if c == 0 {
            y.label = Some(Label::new("Frequency [MHz]", 9.0, BLACK));
        }
        if i + cols >= payloads.len() {
            x.label = Some(Label::new(if ut { "Observation time [UTC]" } else { "Time [s]" }, 9.0, BLACK));
        }
        // `subplots(sharex=True)` keeps x tick labels on the last row only.
        x.labels_low = r == rows - 1;
        if ut {
            x.formatter = Formatter::Func(Arc::new(move |v: f64| ut_tick(v, show_seconds)));
        }
        let mut ax = Axes::new(position, x, y);
        ax.xlim = xlim;
        ax.ylim = (ext[2], ext[3]);
        ax.facecolor = Some(WHITE);
        ax.images = vec![Image {
            data: rows_for_image(&p.display, &p.dataset.freqs),
            extent: p.mpl_extent,
            origin_upper: true,
            cmap,
            vmin: p.levels.0,
            vmax: p.levels.1,
            interpolation: Interpolation::Auto,
        }];
        ax.title = Some(Label::new(p.dataset.label.clone(), 10.0, hex(0x111827, 1.0)).with_face(Face::UiSemibold));
        ax.title_pad_pt = 9.0;
        axes.push(ax);
        if let Some((bar, aspect)) = bar {
            bars.push(colorbar_axes(
                bar,
                Some(aspect),
                colorbar_image(&cmap, p.levels.0, p.levels.1),
                BLACK,
                Label::new(unit.as_str(), 8.0, BLACK),
                7.0,
            ));
        }
    }
    if !o.per_station
        && let Some(first) = payloads.first()
    {
        let image = colorbar_image(&cmap, first.levels.0, first.levels.1);
        bars.push(colorbar_axes(
            [0.905, 0.16, 0.018, 0.66],
            None,
            image,
            BLACK,
            Label::new(unit.as_str(), 9.0, BLACK),
            8.0,
        ));
    }
    axes.extend(bars);
    let suptitle = FigText {
        x: 0.5,
        y: 0.975,
        label: Label::new(o.title.clone(), 15.0, hex(0x11113f, 1.0)).with_face(Face::UiBold),
        ha: HAlign::Center,
        va: VAlign::Top,
        rotation: 0.0,
    };
    Figure { width, height, dpi: 100.0, facecolor: WHITE, axes, texts: vec![suptitle], constrained: None }
}

/// `render_spectral_overview_figure` for a canvas of `width` × `height`.
pub fn overview_figure(result: &OverviewResult, width: f64, height: f64) -> Figure {
    let all: Vec<f64> =
        result.segments.iter().flat_map(|s| s.freqs.iter().copied()).filter(|f| f.is_finite()).collect();
    let fmin = all.iter().copied().fold(f64::INFINITY, f64::min);
    let fmax = all.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let viridis = Colormap::by_name("viridis");
    let (vmin, vmax) = DISPLAY_LIMITS;
    let (bottoms, tops, lefts, rights) = super::grid_positions([0.065, 0.070, 0.87, 0.915], 6, 1, 0.0, 0.30, &[], &[]);
    let hhmm: Arc<dyn Fn(f64) -> String + Send + Sync> =
        Arc::new(|v: f64| format!("{:02}:00", ((v / 3600.0).floor() as i64).rem_euclid(24)));
    let mut axes = Vec::new();
    for p in 0..6 {
        let (start, stop) = (p as f64 * SECONDS_PER_PANEL, (p + 1) as f64 * SECONDS_PER_PANEL);
        let mut images = Vec::new();
        for seg in &result.segments {
            let t = &seg.utc_seconds;
            if t.is_empty() {
                continue;
            }
            let tmax = t.iter().copied().fold(f64::NEG_INFINITY, f64::max);
            let tmin = t.iter().copied().fold(f64::INFINITY, f64::min);
            if tmax < start || tmin >= stop {
                continue;
            }
            let inside: Vec<usize> = (0..t.len()).filter(|&i| t[i] >= start && t[i] < stop).collect();
            if inside.is_empty() {
                continue;
            }
            let rows = seg.data_db.rows;
            let mut panel = Array2::filled(rows, inside.len(), 0.0);
            for r in 0..rows {
                let (src, dst) = (seg.data_db.row(r), panel.row_mut(r));
                for (k, &i) in inside.iter().enumerate() {
                    dst[k] = src[i];
                }
            }
            let x0 = t[inside[0]];
            let x1 = if inside.len() == 1 { stop.min(x0 + 1.0) } else { t[*inside.last().unwrap()] };
            let edges = frequency_edges(&seg.freqs, 1.0);
            images.push(Image {
                data: rows_for_image(&Arc::new(panel), &seg.freqs),
                extent: [x0, x1, edges[edges.len() - 1], edges[0]],
                origin_upper: true,
                cmap: viridis,
                vmin,
                vmax,
                interpolation: Interpolation::Nearest,
            });
        }
        let rendered = !images.is_empty();
        let mut x = AxisSpec::origin(BLACK);
        x.major = Ticks::Fixed((0..4).map(|k| start + k as f64 * 3600.0).collect());
        x.minor = Ticks::Fixed((0..16).map(|k| start + k as f64 * 900.0).collect());
        x.formatter = Formatter::Func(hhmm.clone());
        x.tick_label_pt = 8.0;
        let mut y = AxisSpec::origin(BLACK);
        y.tick_label_pt = 8.0;
        let mut texts = vec![AxesText {
            x: 1.012,
            y: 0.5,
            label: Label::new(format!("{:02}-{:02} UT", p * 4, (p + 1) * 4), 11.0, BLACK),
            ha: HAlign::Left,
            va: VAlign::Center,
        }];
        if !rendered {
            texts.push(AxesText {
                x: 0.5,
                y: 0.5,
                label: Label::new("No data", 11.0, hex(0x7a828a, 1.0)),
                ha: HAlign::Center,
                va: VAlign::Center,
            });
        }
        axes.push(Axes {
            position: [lefts[0], bottoms[p], rights[0] - lefts[0], tops[p] - bottoms[p]],
            box_aspect: None,
            xlim: (start, stop),
            ylim: (fmin, fmax),
            facecolor: Some(WHITE),
            images,
            x,
            y,
            grids: vec![
                Grid { major: true, color: hex(0x59636e, 0.55), width_pt: 0.7 },
                Grid { major: false, color: hex(0xa8b0b8, 0.45), width_pt: 0.4 },
            ],
            texts,
            spine_color: BLACK,
            spine_width_pt: 1.5,
            title: None,
            title_pad_pt: 6.0,
            scatters: Vec::new(),
            lines: Vec::new(),
            legend: None,
            axis_zorder: 1.5,
            y_log: false,
            spans: Vec::new(),
            data_texts: Vec::new(),
        });
    }
    axes.push(colorbar_axes(
        [0.935, 0.18, 0.014, 0.64],
        None,
        colorbar_image(&viridis, vmin, vmax),
        BLACK,
        Label::new("Background-subtracted intensity [dB]", 11.0, BLACK),
        9.0,
    ));
    let title = format!(
        "Full-day spectrum | {} | {} | Focus {}",
        result.observation_date.format("%Y-%m-%d"),
        result.station,
        result.focus_code
    );
    let texts = vec![
        FigText {
            x: 0.5,
            y: 0.975,
            label: Label::new(title, 14.0, BLACK),
            ha: HAlign::Center,
            va: VAlign::Top,
            rotation: 0.0,
        },
        FigText {
            x: 0.020,
            y: 0.5,
            label: Label::new("Frequency [MHz]", 12.0, BLACK),
            ha: HAlign::Left,
            va: VAlign::Center,
            rotation: 90.0,
        },
        FigText {
            x: 0.47,
            y: 0.020,
            label: Label::new("Time [UTC]", 12.0, BLACK),
            ha: HAlign::Center,
            va: VAlign::Baseline,
            rotation: 0.0,
        },
    ];
    Figure { width, height, dpi: 100.0, facecolor: WHITE, axes, texts, constrained: None }
}

/// The rebuilt spectrum in the image import window (`ImageImportDialog._draw_preview`):
/// drawn like the picture, so that the two can be compared line by line.
/// `width` and `height` are those of the canvas, in logical pixels.
pub fn image_import_figure(spectrum: &ImageSpectrum, width: f64, height: f64, c: QtColors) -> Figure {
    let quality = &spectrum.quality;
    let start = spectrum.start_seconds.unwrap_or(0.0);
    let (half_time, half_row) = (0.5 * quality.seconds_per_column, 0.5 * quality.mhz_per_row);
    let freqs = &spectrum.freqs;
    let low = freqs.last().copied().unwrap_or(0.0) - half_row;
    let high = freqs.first().copied().unwrap_or(1.0) + half_row;
    let left = start - half_time;
    let right = start + spectrum.time.last().copied().unwrap_or(0.0) + half_time;
    let log = low > 0.0 && spectrum.settings.bands.iter().all(|band| band.scale == Scale::Log);

    let mut x = AxisSpec::origin(c.text);
    let mut y = AxisSpec::origin(c.text);
    (x.tick_label_pt, y.tick_label_pt) = (9.0, 9.0);
    y.label = Some(Label::new("Frequency (MHz)", 9.0, c.text));
    if spectrum.start_seconds.is_some() {
        let step = clock_step(right - left);
        let first = (left / step).ceil() as i64;
        let ticks = (first..).map(|i| i as f64 * step).take_while(|t| *t <= right).collect();
        x.major = Ticks::Fixed(ticks);
        x.formatter = Formatter::Func(Arc::new(move |v: f64| clock_text(v, step)));
        x.label = Some(Label::new("Time (UT)", 9.0, c.text));
    } else {
        x.label = Some(Label::new("Time (s)", 9.0, c.text));
    }
    if log {
        let decades = (low.log10().floor() as i32)..=(high.log10().ceil() as i32);
        let ticks = decades.flat_map(|d| [1.0, 2.0, 5.0].map(|m| m * 10f64.powi(d)));
        y.major = Ticks::Fixed(ticks.filter(|f| (low..=high).contains(f)).collect());
        y.minor = Ticks::None;
        y.formatter = Formatter::Func(Arc::new(|v: f64| format_g(v, 6)));
    }

    let finite = || spectrum.data.data.iter().copied().filter(|v| v.is_finite()).map(f64::from);
    let (vmin, vmax) = (finite().fold(f64::INFINITY, f64::min), finite().fold(f64::NEG_INFINITY, f64::max));
    let image = Image {
        data: Arc::new(spectrum.data.clone()),
        extent: [left, right, low, high],
        origin_upper: true,
        cmap: Colormap::by_name("inferno"),
        vmin,
        vmax: if vmax > vmin { vmax } else { vmin + 1.0 },
        interpolation: Interpolation::Auto,
    };
    let mut ax = Axes::new(image_import_position(width, height), x, y);
    (ax.xlim, ax.ylim, ax.y_log) = ((left, right), (low, high), log);
    ax.facecolor = Some(hex(0x8a8f98, 1.0));
    ax.images = vec![image];
    ax.spine_color = c.text;
    ax.title = Some(Label::new("Result: bright is strong", 10.0, c.text));
    Figure { width, height, dpi: 100.0, facecolor: c.window, axes: vec![ax], texts: Vec::new(), constrained: None }
}

/// The axes of [`image_import_figure`]: room for the labels, whatever the size.
pub fn image_import_position(width: f64, height: f64) -> [f64; 4] {
    let part = |pixels: f64, size: f64| (pixels / size.max(1.0)).min(0.4);
    let (left, right) = (part(62.0, width), part(14.0, width));
    let (bottom, top) = (part(44.0, height), part(26.0, height));
    [left, bottom, 1.0 - left - right, 1.0 - bottom - top]
}

/// A round distance between clock ticks, so that five to seven fit into this many seconds.
pub fn clock_step(span: f64) -> f64 {
    const STEPS: [f64; 16] =
        [1.0, 2.0, 5.0, 10.0, 15.0, 30.0, 60.0, 120.0, 300.0, 600.0, 900.0, 1800.0, 3600.0, 7200.0, 10800.0, 21600.0];
    STEPS.into_iter().find(|step| span / step <= 7.0).unwrap_or(43200.0)
}

/// `HH:MM` where seconds would say more than the image shows, else `HH:MM:SS`.
pub fn clock_text(value: f64, step: f64) -> String {
    if step >= 60.0 {
        format_clock(60.0 * (value / 60.0).round_ties_even(), 0)[..5].to_owned()
    } else {
        format_clock(value, 0)
    }
}
