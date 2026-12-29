//! A dynamic spectrum read from a picture of its plot
//! (`src/backend/radio/image_spectrum.py`).
//!
//! Older observations often survive only as a PNG or GIF. This module turns
//! such a picture into data with a time and a frequency axis and writes them
//! as a FITS file, which the rest of the program opens like any other:
//!
//! * [`picture`] reads the file, with its palette when it has one;
//! * [`plot_area`] finds the plot and its tick marks;
//! * [`axes`] makes axes from two or more points whose values were typed;
//! * [`colours`] makes intensity from the palette, the colour bar, a known
//!   colormap or the brightness;
//! * [`convert`] joins frequency bands and builds the spectrum;
//! * [`names`] reads the station and date from file names;
//! * [`file`] writes the FITS file, marked as read from an image.
//!
//! Positions are pixel centres: column 0 has its centre at 0.0. A
//! [`PixelBox`] is half open, so `x1 - x0` is its width in pixels.
//!
//! An image holds less than the file it was drawn from. Times and frequencies
//! come back to about a pixel; intensities are an order from weak to strong,
//! unless the colour bar's values are known.

pub mod axes;
mod colour_maps;
pub mod colours;
pub mod convert;
pub mod file;
pub mod names;
pub mod picture;
pub mod plot_area;
pub mod view;

pub use axes::{AxisFit, AxisPoint, Scale};
pub use colours::{ColourBar, ColourScale, ScaleKind};
pub use convert::{FrequencyBand, ImageImportSettings, ImageQuality, ImageSpectrum, convert_image};
pub use picture::SourceImage;
pub use plot_area::{Axis, PlotArea, Ticks};

use crate::pyjson::Json;
use view::View;

/// Relative intensities run from 0 to this, so that they survive an export to
/// whole numbers.
pub const RELATIVE_MAXIMUM: f64 = 255.0;

/// Pixels `x0 <= x < x1` and `y0 <= y < y1`.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PixelBox {
    pub x0: usize,
    pub y0: usize,
    pub x1: usize,
    pub y1: usize,
}

impl PixelBox {
    pub fn new(x0: usize, y0: usize, x1: usize, y1: usize) -> Self {
        PixelBox { x0, y0, x1, y1 }
    }

    pub fn width(&self) -> usize {
        self.x1.saturating_sub(self.x0)
    }

    pub fn height(&self) -> usize {
        self.y1.saturating_sub(self.y0)
    }

    pub fn area(&self) -> usize {
        self.width() * self.height()
    }

    /// The part inside a picture, with its corners in order.
    pub fn clipped(&self, width: usize, height: usize) -> PixelBox {
        PixelBox {
            x0: self.x0.min(self.x1),
            y0: self.y0.min(self.y1),
            x1: self.x0.max(self.x1).min(width),
            y1: self.y0.max(self.y1).min(height),
        }
    }

    /// This part of a picture.
    pub fn of<'a, T: Copy>(&self, view: View<'a, T>) -> View<'a, T> {
        view.part(self.y0..self.y1, self.x0..self.x1)
    }

    pub fn to_json(&self) -> Json {
        Json::Array([self.x0, self.y0, self.x1, self.y1].map(|v| Json::Int(v as i64)).to_vec())
    }

    pub fn from_json(raw: &Json) -> Option<PixelBox> {
        let values = raw.as_array()?;
        let at = |i: usize| values.get(i)?.as_f64().map(|v| v.round_ties_even().max(0.0) as usize);
        Some(PixelBox { x0: at(0)?, y0: at(1)?, x1: at(2)?, y1: at(3)? })
    }
}
