//! The Graph Properties colormaps, with both tables the canvas uses.

use std::collections::BTreeMap;
use std::sync::{Mutex, PoisonError};

use crate::radio::colormap_tables::COLORMAPS;
use crate::radio::numeric::linspace;

/// The colours of the picture a file was made from (`IMAGE_CMAP`). It is only
/// known while such a file is open, see [`Colormap::of_image`].
pub const IMAGE_CMAP: &str = "From Image";

const PREVIEW: &str = "combined_preview";
/// Only the multi-station comparison lists it (`_COLORMAP_NAMES`).
const COMPARISON_ONLY: &str = "gray";

/// One colormap from `MainWindow.cmap_combo`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Colormap {
    pub name: &'static str,
    /// pyqtgraph's 256-entry table (`_mpl_cmap_to_lookup`), for images
    /// without NaN or gaps, and for the colour bar.
    pub lut: &'static [[u8; 4]],
    /// matplotlib's own colours (`_rgba_lut_for_cmap`), for images with them.
    pub exact: &'static [[u8; 4]],
}

impl Colormap {
    /// The colormap called `name`; the full app's default ("Custom") otherwise.
    pub fn by_name(name: &str) -> Colormap {
        let (name, lut, exact) = COLORMAPS.iter().find(|c| c.0 == name).copied().unwrap_or(COLORMAPS[0]);
        Colormap { name, lut, exact }
    }

    /// The colormap through `colours`, from the lowest value to the highest
    /// (`image_colormap`).
    pub fn of_image(colours: &[[u8; 3]]) -> Colormap {
        // A colormap lives as long as the program, so each picture's is made once.
        static MADE: Mutex<BTreeMap<Vec<[u8; 3]>, Colormap>> = Mutex::new(BTreeMap::new());
        if colours.is_empty() {
            return Colormap::default();
        }
        let mut made = MADE.lock().unwrap_or_else(PoisonError::into_inner);
        *made.entry(colours.to_vec()).or_insert_with(|| {
            let table = colour_table(colours);
            let bytes = |step: f64| -> &'static [[u8; 4]] {
                let row = |c: &[f64; 3]| {
                    let [r, g, b] = c.map(|v| (v * 255.0 + step) as u8);
                    [r, g, b, 255]
                };
                Box::leak(table.iter().map(row).collect::<Vec<_>>().into_boxed_slice())
            };
            // pyqtgraph's table cuts the decimals off, Matplotlib's is rounded.
            Colormap { name: IMAGE_CMAP, lut: bytes(0.0), exact: bytes(0.5) }
        })
    }

    /// The names, in the order of the Graph Properties list.
    pub fn names() -> impl Iterator<Item = &'static str> {
        COLORMAPS.iter().map(|c| c.0).filter(|n| *n != PREVIEW && *n != COMPARISON_ONLY)
    }

    /// The Combine FITS Files preview's colormap (not in the list).
    pub fn combine_preview() -> Colormap {
        Colormap::by_name(PREVIEW)
    }
}

/// `LinearSegmentedColormap.from_list` with 256 colours.
fn colour_table(colours: &[[u8; 3]]) -> Vec<[f64; 3]> {
    let known: Vec<[f64; 3]> = colours.iter().map(|c| c.map(|v| f64::from(v) / 255.0)).collect();
    let (Some(first), Some(last)) = (known.first(), known.last()) else { return Vec::new() };
    let places: Vec<f64> = linspace(0.0, 1.0, known.len()).into_iter().map(|x| x * 255.0).collect();
    let wanted = linspace(0.0, 1.0, 256);
    let mut out = vec![*first];
    for at in wanted[1..255].iter().map(|x| x * 255.0) {
        let above = places.partition_point(|x| *x < at).clamp(1, known.len().max(2) - 1);
        let (Some(low), Some(high)) = (known.get(above - 1), known.get(above)) else { return vec![*first; 256] };
        let part = (at - places[above - 1]) / (places[above] - places[above - 1]);
        out.push(std::array::from_fn(|k| part * (high[k] - low[k]) + low[k]));
    }
    out.push(*last);
    out
}

impl Default for Colormap {
    fn default() -> Self {
        Colormap::by_name("Custom")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lookup() {
        assert_eq!(Colormap::names().count(), 11);
        let c = Colormap::by_name("viridis");
        assert_eq!((c.lut.len(), c.exact.len()), (256, 256));
        assert_eq!(Colormap::by_name("nope").name, "Custom");
        // Custom runs blue → red → yellow.
        assert_eq!(Colormap::default().lut[0], [0, 0, 255, 255]);
        assert_eq!(Colormap::default().lut[255], [255, 255, 0, 255]);
    }

    #[test]
    fn a_picture_brings_its_own_colours() {
        let c = Colormap::of_image(&[[0, 0, 0], [10, 200, 30], [255, 255, 255]]);
        assert_eq!((c.name, c.lut.len(), c.exact.len()), (IMAGE_CMAP, 256, 256));
        // As `image_colormap` makes them: cut off for the screen, rounded for figures.
        assert_eq!(
            [c.lut[0], c.lut[1], c.lut[128], c.lut[255]],
            [[0, 0, 0, 255], [0, 1, 0, 255], [10, 200, 30, 255], [255; 4]]
        );
        assert_eq!(
            [c.exact[0], c.exact[1], c.exact[128], c.exact[255]],
            [[0, 0, 0, 255], [0, 2, 0, 255], [11, 200, 31, 255], [255; 4]]
        );
        assert!(std::ptr::eq(c.lut, Colormap::of_image(&[[0, 0, 0], [10, 200, 30], [255, 255, 255]]).lut));
        assert_eq!(Colormap::of_image(&[[9, 9, 9]]).lut[200], [9, 9, 9, 255]);
        assert_eq!(Colormap::of_image(&[]).name, "Custom");
    }
}
