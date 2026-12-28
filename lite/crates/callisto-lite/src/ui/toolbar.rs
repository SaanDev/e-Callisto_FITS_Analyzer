//! The main toolbar (`MainWindow._build_toolbar`): 36 px icons in 49 px
//! buttons, 6 px apart, three separators, and *Donate* and *Cite this
//! Software* on the right.

use egui::{Color32, CornerRadius, Id, Rect, Sense, Stroke, Ui, pos2, vec2};

use super::{qt, widgets};
use crate::fonts::Weight;
use crate::i18n::{self, Language, mark, tr};
use crate::icons::Icon;
use crate::menus::Command;
use crate::session::ToolbarState;
use crate::theme::Palette;

pub const HEIGHT: f32 = 65.0;
const BUTTON: f32 = 49.0;
const ICON: f32 = 36.0;
const SPACING: f32 = 6.0;
const SEPARATOR: f32 = 6.0;

pub struct ToolButton {
    pub icon: Icon,
    /// In English; also what tells the buttons apart.
    pub tooltip: &'static str,
    pub command: Command,
    pub enabled: bool,
}

/// `None` marks a separator. Enable states follow `_sync_toolbar_enabled_states`.
pub fn buttons(t: &ToolbarState) -> Vec<Option<ToolButton>> {
    let b = |icon, tooltip, command, enabled| Some(ToolButton { icon, tooltip, command, enabled });
    vec![
        b(Icon::Open, mark("Open / Load"), Command::Open, true),
        b(Icon::Download, mark("Download"), Command::LaunchDownloader, true),
        b(Icon::Export, mark("Export"), Command::ExportFigure, t.export),
        b(Icon::ExportFits, mark("Export as FITS"), Command::ExportToFit, t.export),
        b(Icon::ExportProject, mark("Save Project"), Command::SaveProject, t.save_project),
        None,
        b(Icon::Undo, mark("Undo"), Command::Undo, t.undo),
        b(Icon::Redo, mark("Redo"), Command::Redo, t.redo),
        None,
        b(Icon::Drift, mark("Estimate Drift Rate"), Command::EstimateDriftRate, t.processed_tools),
        b(Icon::Isolate, mark("Isolate Burst"), Command::IsolateBurst, t.processed_tools),
        b(Icon::Max, mark("Plot Maximum Intensities"), Command::PlotMaximumIntensities, t.processed_tools),
        b(Icon::Zoom, mark("Rectangular Zooming"), Command::RectangularZoom, t.rect_zoom),
        b(Icon::Lock, mark("Lock zooming and panning"), Command::LockNavigation, t.lock),
        b(Icon::Unlock, mark("Unlock zooming and panning"), Command::UnlockNavigation, t.unlock),
        None,
        b(Icon::ResetSelection, mark("Reset Selection"), Command::ResetSelection, t.reset_selection),
        b(Icon::ResetToRaw, mark("Reset to Raw"), Command::ResetToRaw, t.reset_to_raw),
        b(Icon::ResetAll, mark("Reset All"), Command::ResetAll, t.reset_all),
    ]
}

pub fn show(ui: &Ui, rect: Rect, items: &[Option<ToolButton>], commands: &mut Vec<Command>, p: &Palette) {
    let painter = ui.painter();
    painter.rect_filled(rect, 0.0, p.surface_bg);
    painter.line_segment(
        [pos2(rect.left(), rect.bottom() - 0.5), pos2(rect.right(), rect.bottom() - 0.5)],
        Stroke::new(1.0, p.border),
    );

    let top = rect.top() + 8.0;
    let mut x = rect.left() + 8.0;
    for (i, item) in items.iter().enumerate() {
        if i > 0 {
            x += SPACING;
        }
        match item {
            None => {
                separator(ui, x, top, p);
                x += SEPARATOR;
            }
            Some(button) => {
                let r = Rect::from_min_size(pos2(x, top), vec2(BUTTON, BUTTON));
                tool_button(ui, r, button, commands, p);
                x += BUTTON;
            }
        }
    }

    // QPushButton#ToolbarCiteButton, right-aligned with the 8 px padding and
    // centred on the tool buttons.
    let label = tr("Cite this Software");
    // 119 px on the full app; wider in a language that needs it.
    let cite_w = (widgets::text_width(ui, label, 12.0, Weight::Regular) + qt::BUTTON_SIDES).ceil();
    let cite_w = if i18n::active() == Language::English { 119.0 } else { cite_w.max(119.0) };
    let cite = Rect::from_min_size(pos2(rect.right() - 8.0 - cite_w, rect.top() + 17.0), vec2(cite_w, qt::BUTTON_H));
    let resp = ui.interact(cite, Id::new("cite_software"), Sense::click());
    let fill = if resp.is_pointer_button_down_on() {
        p.pressed
    } else if resp.hovered() {
        p.hover
    } else {
        p.surface_bg
    };
    widgets::qt_box(ui, cite, qt::BUTTON_RADIUS, fill, if resp.has_focus() { p.accent } else { p.border });
    widgets::text_center(ui, cite.center(), label, 12.0, Weight::Regular, p.text);
    if resp.clicked() {
        commands.push(Command::CiteSoftware);
    }
    resp.on_hover_text(tr("Open the citation window for this software"));

    donate_button(ui, cite.left() - SPACING, cite.top(), commands, p);
}

/// QPushButton#ToolbarDonateButton: a 16 px heart and semibold "Donate" in
/// the soft pink of `_modern_qss`, right-aligned at `right`.
fn donate_button(ui: &Ui, right: f32, top: f32, commands: &mut Vec<Command>, p: &Palette) {
    let label = tr("Donate");
    const HEART: f32 = 16.0;
    const GAP: f32 = 4.0;
    // (background, border, text, hover, pressed), as in `_modern_qss`.
    let (bg, border, text, hover, pressed) = if p.dark {
        (0x33202b, 0x7a3552, 0xffb3cc, 0x45283a, 0x563047)
    } else {
        (0xfff2f6, 0xf2b8cb, 0xb4234f, 0xffe4ee, 0xffd3e2)
    };
    let rgb = |c: u32| Color32::from_rgb((c >> 16) as u8, (c >> 8) as u8, c as u8);

    let text_w = widgets::text_width(ui, label, 12.0, Weight::Semibold);
    let width = (HEART + GAP + text_w + qt::BUTTON_SIDES).ceil();
    let rect = Rect::from_min_size(pos2(right - width, top), vec2(width, qt::BUTTON_H));
    let resp = ui.interact(rect, Id::new("donate"), Sense::click());
    let fill = if resp.is_pointer_button_down_on() {
        rgb(pressed)
    } else if resp.hovered() {
        rgb(hover)
    } else {
        rgb(bg)
    };
    widgets::qt_box(ui, rect, qt::BUTTON_RADIUS, fill, rgb(border));
    let left = rect.center().x - (HEART + GAP + text_w) / 2.0;
    let heart = Rect::from_min_size(pos2(left, rect.center().y - HEART / 2.0), vec2(HEART, HEART));
    widgets::icon(ui, heart, Icon::Heart, p.dark, 1.0);
    widgets::text_left(ui, heart.right() + GAP, rect.center().y, label, 12.0, Weight::Semibold, rgb(text));
    if resp.clicked() {
        commands.push(Command::Donate);
    }
    resp.on_hover_text(tr("Support this software on GitHub Sponsors"));
}

fn tool_button(ui: &Ui, r: Rect, button: &ToolButton, commands: &mut Vec<Command>, p: &Palette) {
    let sense = if button.enabled { Sense::click() } else { Sense::hover() };
    let resp = ui.interact(r, Id::new(("toolbar", button.tooltip)), sense);
    if button.enabled && (resp.hovered() || resp.is_pointer_button_down_on()) {
        let fill = if resp.is_pointer_button_down_on() { p.pressed } else { p.hover };
        widgets::qt_box(ui, r, 10.0, fill, p.border);
    }
    let alpha = if button.enabled { 1.0 } else { p.disabled_icon_alpha };
    // Qt centres the icon 2/3 px up and left of the button centre, and puts
    // the pixmap on the next whole device pixel.
    let ppp = ui.ctx().pixels_per_point();
    let min = r.center() - vec2(2.0 / 3.0, 2.0 / 3.0) - vec2(ICON / 2.0, ICON / 2.0);
    let min = egui::pos2((min.x * ppp - 1e-3).ceil() / ppp, (min.y * ppp - 1e-3).ceil() / ppp);
    let icon = Rect::from_min_size(min, vec2(ICON, ICON));
    widgets::icon(ui, icon, button.icon, p.dark, alpha);
    if resp.clicked() {
        commands.push(button.command);
    }
    resp.on_hover_text(tr(button.tooltip));
}

/// Fusion's toolbar separator: a 2 px dark line and a 1 px light line in
/// the palette's window colour.
fn separator(ui: &Ui, x: f32, top: f32, p: &Palette) {
    let painter = ui.painter();
    // Measured on the full app: dark from x+2.33 to x+3.67, light to x+4.33.
    let cx = x + 10.0 / 3.0;
    let (y0, y1) = (top + 16.0 / 3.0, top + 128.0 / 3.0);
    painter.rect_filled(
        Rect::from_min_max(pos2(cx - 1.0, y0), pos2(cx + 1.0 / 3.0, y1)),
        CornerRadius::ZERO,
        p.separator_dark(),
    );
    painter.rect_filled(
        Rect::from_min_max(pos2(cx + 1.0 / 3.0, y0), pos2(cx + 1.0, y1)),
        CornerRadius::ZERO,
        p.separator_light(),
    );
}
