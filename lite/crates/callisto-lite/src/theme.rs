//! Colours of the full app's Modern view, so Lite looks the same.
//!
//! Every value is copied from the full app's stylesheets:
//! * app-wide: `src/ui/common/theme_manager.py`, `AppTheme._modern_qss`
//! * sidebar surface: `src/ui/app/main_window.py`, `_sidebar_panel_qss`
//! * sidebar cards: `src/ui/app/main_window.py`, `_modern_sidebar_qss`
//! * Qt palette colours that show through (scroll areas, pop-ups, toolbar
//!   separators): `AppTheme._modern_palette` in light mode and
//!   `AppTheme._dark_palette` in dark mode.

use crate::i18n::mark;
use egui::Color32;
use serde::{Deserialize, Serialize};

/// View → Theme, as in the full app.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ThemeMode {
    #[default]
    System,
    Light,
    Dark,
}

impl ThemeMode {
    pub fn label(self) -> &'static str {
        match self {
            ThemeMode::System => mark("System"),
            ThemeMode::Light => mark("Light"),
            ThemeMode::Dark => mark("Dark"),
        }
    }

    /// Whether this mode draws dark, given the operating system's scheme.
    pub fn is_dark(self, os_dark: bool) -> bool {
        match self {
            ThemeMode::System => os_dark,
            ThemeMode::Light => false,
            ThemeMode::Dark => true,
        }
    }
}

const fn hex(rgb: u32) -> Color32 {
    Color32::from_rgb((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8)
}

#[derive(Clone, Debug, PartialEq)]
pub struct Palette {
    pub dark: bool,

    // App-wide (AppTheme._modern_qss).
    pub page_bg: Color32,
    pub surface_bg: Color32,
    pub surface_alt: Color32,
    pub input_bg: Color32,
    pub border: Color32,
    /// The outline of an empty check box or radio button.
    pub control_line: Color32,
    pub text: Color32,
    pub muted: Color32,
    pub hover: Color32,
    pub pressed: Color32,
    pub accent: Color32,
    pub accent_soft: Color32,
    /// A button filled with the accent while the pointer is on it, and its text.
    pub accent_pressed: Color32,
    pub on_accent: Color32,
    pub disabled: Color32,

    // Sidebar surface and scrollbar (_sidebar_panel_qss).
    pub sidebar_panel: Color32,
    pub sidebar_handle: Color32,
    pub sidebar_handle_hover: Color32,

    // Sidebar cards (_modern_sidebar_qss).
    pub card: Color32,
    pub card_collapsed: Color32,
    pub hairline: Color32,
    pub field: Color32,
    pub field_alt: Color32,
    pub card_text: Color32,
    pub heading: Color32,
    pub card_muted: Color32,
    pub card_accent: Color32,
    pub card_accent_soft: Color32,
    pub card_accent_text: Color32,
    pub control: Color32,
    pub control_hover: Color32,

    /// The Qt palette behind the stylesheet (scroll areas, pop-ups, toolbar
    /// separators, matplotlib figures, Fusion tab panes).
    pub qt: QtPalette,

    /// Opacity Qt gives a disabled toolbar icon (QIcon::Disabled).
    pub disabled_icon_alpha: f32,
}

/// The Qt palette roles Fusion and `AppTheme.apply_mpl` read.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct QtPalette {
    pub window: Color32,
    pub window_text: Color32,
    pub base: Color32,
    pub button: Color32,
    pub mid: Color32,
    pub text: Color32,
    pub highlight: Color32,
    /// `QPalette::Dark` and `Light`: the shades of `qDrawShadePanel` frames
    /// (measured from the full app's colour dialog).
    pub dark: Color32,
    pub light: Color32,
}

impl QtPalette {
    pub fn new(dark: bool) -> Self {
        if dark {
            // AppTheme._dark_palette.
            QtPalette {
                window: hex(0x2b2b2b),
                window_text: hex(0xf0f0f0),
                base: hex(0x1f1f1f),
                button: hex(0x353535),
                mid: hex(0x5a5a5a),
                text: hex(0xf0f0f0),
                highlight: hex(0x0a84ff),
                dark: hex(0x1e1e1e),
                light: hex(0x787878),
            }
        } else {
            // AppTheme._modern_palette: the stylesheet's own colours, and
            // Fusion's light shades for the roles it leaves alone. Never the
            // operating system's scheme: light mode is light on a dark one too.
            // `mid` only draws the FITS preview's grid, over a dark spectrum:
            // dark, so that the lines don't cover the data.
            QtPalette {
                window: hex(0xf4f7fc),
                window_text: hex(0x202a36),
                base: hex(0xffffff),
                button: hex(0xffffff),
                mid: hex(0x262626),
                text: hex(0x202a36),
                highlight: hex(0x146fda),
                dark: hex(0x9f9f9f),
                light: hex(0xffffff),
            }
        }
    }

    /// Fusion's `buttonColor`: the button colour lifted (`lighter`) and
    /// desaturated (greys stay grey).
    pub fn fusion_button(&self) -> Color32 {
        let c = self.button;
        let gray = (c.r() as i32 * 11 + c.g() as i32 * 16 + c.b() as i32 * 5) / 32;
        lighter(c, 100 + ((180 - gray) / 6).max(1))
    }

    /// Fusion's tab-widget pane (`tabFrameColor`).
    pub fn tab_frame(&self) -> Color32 {
        lighter(self.fusion_button(), 104)
    }
}

impl Palette {
    pub fn new(dark: bool) -> Self {
        if dark {
            Self {
                dark,
                page_bg: hex(0x0f151e),
                surface_bg: hex(0x171f2b),
                surface_alt: hex(0x202b3b),
                input_bg: hex(0x121a25),
                border: hex(0x314055),
                control_line: hex(0x64799a),
                text: hex(0xe8eef8),
                muted: hex(0x9db0c9),
                hover: hex(0x29364a),
                pressed: hex(0x334760),
                accent: hex(0x4ea3ff),
                accent_soft: hex(0x1f3650),
                accent_pressed: hex(0x7dbbff),
                on_accent: hex(0x0b1622),
                disabled: hex(0x6f8098),

                sidebar_panel: hex(0x151b24),
                sidebar_handle: hex(0x39465a),
                sidebar_handle_hover: hex(0x4a5a72),

                card: hex(0x1e2733),
                card_collapsed: hex(0x1a222c),
                hairline: hex(0x2c3849),
                field: hex(0x141b24),
                field_alt: hex(0x1a222c),
                card_text: hex(0xe6ecf5),
                heading: hex(0xf2f6fb),
                card_muted: hex(0x93a2b8),
                card_accent: hex(0x4d9fff),
                card_accent_soft: hex(0x22344b),
                card_accent_text: hex(0xbcd9ff),
                control: hex(0x26313f),
                control_hover: hex(0x2f3c4d),

                qt: QtPalette::new(dark),
                disabled_icon_alpha: 0.86,
            }
        } else {
            Self {
                dark,
                page_bg: hex(0xf4f7fc),
                surface_bg: hex(0xffffff),
                surface_alt: hex(0xf5f9ff),
                input_bg: hex(0xffffff),
                border: hex(0xd3dcea),
                control_line: hex(0x8296ae),
                text: hex(0x202a36),
                muted: hex(0x61758f),
                hover: hex(0xecf3ff),
                pressed: hex(0xdfeaff),
                accent: hex(0x146fda),
                accent_soft: hex(0xe8f2ff),
                accent_pressed: hex(0x0f5fba),
                on_accent: hex(0xffffff),
                disabled: hex(0x98a9bf),

                sidebar_panel: hex(0xeef2f7),
                sidebar_handle: hex(0xc6d0dd),
                sidebar_handle_hover: hex(0xadbaca),

                card: hex(0xffffff),
                card_collapsed: hex(0xfbfcfe),
                hairline: hex(0xe3e9f1),
                field: hex(0xf7f9fc),
                field_alt: hex(0xeef2f8),
                card_text: hex(0x1b2532),
                heading: hex(0x0f1722),
                card_muted: hex(0x64748b),
                card_accent: hex(0x0b74d4),
                card_accent_soft: hex(0xe8f1fd),
                card_accent_text: hex(0x0b5aa6),
                control: hex(0xf2f5f9),
                control_hover: hex(0xe6ecf4),

                qt: QtPalette::new(dark),
                disabled_icon_alpha: 0.79,
            }
        }
    }

    /// Qt's `QColor::darker(110)` / `lighter(110)` of the palette window,
    /// which Fusion uses for toolbar separators.
    pub fn separator_dark(&self) -> Color32 {
        scale(self.qt.window, 1.0 / 1.1)
    }

    pub fn separator_light(&self) -> Color32 {
        scale(self.qt.window, 1.1)
    }

    /// Apply the colours egui's own widgets use (menus, popups, tooltips,
    /// scroll bars), matching the full app's QMenu and QToolTip rules.
    pub fn apply(&self, ctx: &egui::Context) {
        let mut visuals = if self.dark { egui::Visuals::dark() } else { egui::Visuals::light() };
        visuals.panel_fill = self.page_bg;
        visuals.window_fill = self.surface_bg;
        visuals.window_stroke = egui::Stroke::new(1.0, self.border);
        visuals.window_corner_radius = egui::CornerRadius::same(10);
        visuals.menu_corner_radius = egui::CornerRadius::same(10);
        visuals.window_shadow = egui::Shadow::NONE;
        visuals.popup_shadow = egui::Shadow::NONE;
        visuals.extreme_bg_color = self.input_bg;
        visuals.faint_bg_color = self.surface_alt;
        visuals.override_text_color = None;
        visuals.selection.bg_fill = self.accent;
        visuals.selection.stroke = egui::Stroke::new(1.0, Color32::WHITE);
        visuals.hyperlink_color = self.accent;

        let w = &mut visuals.widgets;
        for state in [&mut w.noninteractive, &mut w.inactive, &mut w.hovered, &mut w.active, &mut w.open] {
            state.corner_radius = egui::CornerRadius::same(7);
            state.fg_stroke = egui::Stroke::new(1.0, self.text);
            state.bg_stroke = egui::Stroke::NONE;
            state.expansion = 0.0;
        }
        w.noninteractive.bg_fill = self.surface_bg;
        w.noninteractive.weak_bg_fill = self.surface_bg;
        w.noninteractive.bg_stroke = egui::Stroke::new(1.0, self.border); // separators
        w.noninteractive.fg_stroke = egui::Stroke::new(1.0, self.text);
        w.inactive.bg_fill = Color32::TRANSPARENT;
        w.inactive.weak_bg_fill = Color32::TRANSPARENT;
        w.hovered.bg_fill = self.hover;
        w.hovered.weak_bg_fill = self.hover;
        w.active.bg_fill = self.pressed;
        w.active.weak_bg_fill = self.pressed;
        w.open.bg_fill = self.hover;
        w.open.weak_bg_fill = self.hover;
        visuals.disabled_alpha = 0.55;

        ctx.set_visuals(visuals);
    }
}

/// `QColor::lighter(factor)` on its 16-bit HSV value, for greyish colours.
pub fn lighter(c: Color32, factor: i32) -> Color32 {
    let ch = |v: u8| ((v as i32 * 257 * factor / 100).min(65535) / 257) as u8;
    Color32::from_rgb(ch(c.r()), ch(c.g()), ch(c.b()))
}

/// `QColor::darker(factor)` on its 16-bit HSV value, for greyish colours.
pub fn darker(c: Color32, factor: i32) -> Color32 {
    let ch = |v: u8| ((v as i32 * 257 * 100 / factor) / 257) as u8;
    Color32::from_rgb(ch(c.r()), ch(c.g()), ch(c.b()))
}

/// `QColor::darker(factor × 100)`, roughly: each channel divided by `f`.
pub fn darken(c: Color32, f: f32) -> Color32 {
    scale(c, 1.0 / f)
}

fn scale(c: Color32, f: f32) -> Color32 {
    let ch = |v: u8| ((v as f32 * f).round().clamp(0.0, 255.0)) as u8;
    Color32::from_rgb(ch(c.r()), ch(c.g()), ch(c.b()))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// WCAG contrast ratio of two opaque colours.
    fn contrast(a: Color32, b: Color32) -> f32 {
        let lum = |c: Color32| {
            let ch = |v: u8| {
                let v = v as f32 / 255.0;
                if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
            };
            0.2126 * ch(c.r()) + 0.7152 * ch(c.g()) + 0.0722 * ch(c.b())
        };
        let (x, y) = (lum(a).max(lum(b)), lum(a).min(lum(b)));
        (x + 0.05) / (y + 0.05)
    }

    /// Light mode once took these areas from the operating system's dark
    /// scheme, with the stylesheet's dark text on them.
    #[test]
    fn text_is_readable_on_every_palette_area() {
        for dark in [false, true] {
            let p = Palette::new(dark);
            let areas = [
                ("scroll areas", p.qt.window),
                ("calendar and pop-up lists", p.qt.base),
                ("table header", p.qt.fusion_button()),
                ("tab panes", p.qt.tab_frame()),
                ("page", p.page_bg),
            ];
            for (what, area) in areas {
                for (text, color) in [("text", p.text), ("palette text", p.qt.text)] {
                    let c = contrast(color, area);
                    assert!(c >= 4.5, "{text} on {what}, dark {dark}: {c:.1}");
                }
            }
        }
    }

    #[test]
    fn fusion_pane_matches_samples() {
        // The full app's overview tab in light mode, on a dark-mode Windows.
        assert_eq!(QtPalette::new(false).tab_frame(), hex(0xffffff));
    }

    #[test]
    fn separators_match_fusion_samples() {
        // Measured on the full app's toolbar.
        let light = Palette::new(false);
        assert_eq!(light.separator_dark(), hex(0xdee1e5));
        assert_eq!(light.separator_light(), hex(0xffffff));
        let dark = Palette::new(true);
        assert_eq!(dark.separator_dark(), hex(0x272727));
        assert_eq!(dark.separator_light(), hex(0x2f2f2f));
    }
}
