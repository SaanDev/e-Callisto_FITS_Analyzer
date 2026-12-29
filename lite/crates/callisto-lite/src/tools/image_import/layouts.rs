//! Saved layouts for images of the same kind (`src/ui/radio/image_layouts.py`).
//!
//! A layout holds what pictures of one kind share: where the plot, the ticks
//! and the colour bar are, the frequency labels and the colour scale. The time
//! labels and the date belong to one picture and are left out.
//!
//! Places are stored as fractions of the picture, so that a layout also fits
//! the same plot saved at another size. The full app stores the same JSON.

use serde::de::{MapAccess, Visitor};
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::Value;

/// So that a damaged setting cannot fill the window.
const MAX_LAYOUTS: usize = 50;

/// Left, top, right and bottom.
pub type Corners = [f64; 4];

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct LayoutBand {
    pub frame: Corners,
    #[serde(rename = "box")]
    pub area: Corners,
    #[serde(default)]
    pub scale: String,
    pub points: Vec<LayoutPoint>,
}

/// A place along an axis, its typed text and the edge it stands for.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(from = "Vec<Value>", into = "(f64, String, String)")]
pub struct LayoutPoint {
    pub place: f64,
    pub text: String,
    pub edge: String,
}

impl From<Vec<Value>> for LayoutPoint {
    /// The first layouts had no edge, and points of a colour bar still have none.
    fn from(raw: Vec<Value>) -> Self {
        let text = |i: usize| raw.get(i).and_then(Value::as_str).unwrap_or_default().to_owned();
        LayoutPoint { place: raw.first().and_then(Value::as_f64).unwrap_or(f64::NAN), text: text(1), edge: text(2) }
    }
}

impl From<LayoutPoint> for (f64, String, String) {
    fn from(point: LayoutPoint) -> Self {
        (point.place, point.text, point.edge)
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct LayoutBar {
    #[serde(rename = "box")]
    pub area: Corners,
    pub vertical: bool,
    pub points: Vec<(f64, String)>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Layout {
    pub bands: Vec<LayoutBand>,
    pub times: Vec<f64>,
    #[serde(default)]
    pub time_edges: Option<Vec<String>>,
    #[serde(default = "yes")]
    pub clock: bool,
    #[serde(default)]
    pub frequency_unit: Option<String>,
    #[serde(default)]
    pub excluded: Option<Vec<Corners>>,
    #[serde(default)]
    pub colours: Option<String>,
    #[serde(default)]
    pub colormap: Option<String>,
    #[serde(default)]
    pub reverse: bool,
    #[serde(default)]
    pub bar: Option<LayoutBar>,
    #[serde(default)]
    pub unit: Option<String>,
    #[serde(default)]
    pub station: Option<String>,
}

fn yes() -> bool {
    true
}

/// The saved layouts by name, the newest last.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Layouts(Vec<(String, Value)>);

impl<'de> Deserialize<'de> for Layouts {
    fn deserialize<D: Deserializer<'de>>(raw: D) -> Result<Self, D::Error> {
        struct InOrder;
        impl<'de> Visitor<'de> for InOrder {
            type Value = Layouts;

            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("layouts by name")
            }

            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<Layouts, A::Error> {
                let mut out = Vec::new();
                while let Some((name, layout)) = map.next_entry::<String, Value>()? {
                    if !name.is_empty() && layout.is_object() {
                        out.push((name, layout));
                    }
                }
                Ok(Layouts(out))
            }
        }
        raw.deserialize_map(InOrder)
    }
}

impl Layouts {
    /// The saved layouts. A setting that cannot be read counts as none.
    pub fn read(json: &str) -> Layouts {
        serde_json::from_str(json).unwrap_or_default()
    }

    pub fn json(&self) -> String {
        let pair = |(name, layout): &(String, Value)| format!("{}: {layout}", Value::from(name.as_str()));
        format!("{{{}}}", self.0.iter().map(pair).collect::<Vec<_>>().join(", "))
    }

    /// The names in the order of the list.
    pub fn names(&self) -> Vec<String> {
        let mut names: Vec<String> = self.0.iter().map(|(name, _)| name.clone()).collect();
        names.sort_by_key(|name| name.to_lowercase());
        names
    }

    /// The layout called `name`; an error when it cannot be read.
    pub fn get(&self, name: &str) -> Option<Result<Layout, serde_json::Error>> {
        self.0.iter().find(|(n, _)| n == name).map(|(_, layout)| serde_json::from_value(layout.clone()))
    }

    pub fn save(&mut self, name: &str, layout: &Layout) {
        let Ok(layout) = serde_json::to_value(layout) else { return };
        self.delete(name);
        self.0.push((name.to_owned(), layout));
        // The oldest goes when there are too many.
        let extra = self.0.len().saturating_sub(MAX_LAYOUTS);
        self.0.drain(..extra);
    }

    pub fn delete(&mut self, name: &str) {
        self.0.retain(|(n, _)| n != name);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// As the full app writes it; the first point is from before edges were stored.
    const FULL_APP: &str = r#"{"Z\u00fcrich": {"bands": [{"frame": [0.1, 0.1, 0.9, 0.9], "box": [0.1, 0.12, 0.9, 0.9],
        "scale": "log", "points": [[0.2, "80"], [0.8, "20", "bottom"]]}], "times": [0.1, 0.9], "time_edges": ["", "right"],
        "clock": true, "frequency_unit": "MHz", "excluded": [], "colours": "bar", "colormap": null, "reverse": false,
        "bar": {"box": [0.92, 0.1, 0.94, 0.9], "vertical": true, "points": [[0.1, "15"], [0.9, "0"]]},
        "unit": "dB", "station": "X"}, "a": {}, "b": 3}"#;

    #[test]
    fn layouts_of_the_full_app_can_be_read() {
        let layouts = Layouts::read(FULL_APP);
        assert_eq!(layouts.names(), ["a", "Zürich"]);
        let layout = layouts.get("Zürich").unwrap().unwrap();
        assert_eq!((layout.bands[0].points[0].edge.as_str(), layout.bands[0].points[1].edge.as_str()), ("", "bottom"));
        assert_eq!(layout.bar.as_ref().unwrap().points[0], (0.1, "15".to_owned()));
        assert!(layouts.get("a").unwrap().is_err() && layouts.get("c").is_none());
        assert_eq!(Layouts::read(&layouts.json()), layouts);
        assert_eq!((Layouts::read("[1]"), Layouts::read("")), (Layouts::default(), Layouts::default()));

        let mut many = layouts;
        for number in 0..MAX_LAYOUTS {
            many.save(&format!("{number}"), &layout);
        }
        assert!(many.names().len() == MAX_LAYOUTS && many.get("Zürich").is_none());
        assert_eq!(Layouts::read(&many.json()).get("7").unwrap().unwrap(), layout);
    }
}
