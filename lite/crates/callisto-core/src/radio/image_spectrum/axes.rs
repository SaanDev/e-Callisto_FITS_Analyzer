//! Axes from two or more points whose values were typed.

use super::view::median;

pub const DAY_SECONDS: f64 = 86400.0;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Scale {
    #[default]
    Linear,
    Log,
}

impl Scale {
    /// As the settings name it.
    pub fn key(self) -> &'static str {
        match self {
            Scale::Linear => "linear",
            Scale::Log => "log",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct AxisPoint {
    pub pixel: f64,
    pub value: f64,
}

/// `value = slope * pixel + intercept`, or its decimal logarithm.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct AxisFit {
    pub slope: f64,
    pub intercept: f64,
    pub scale: Scale,
    /// Largest distance of a point from the line, in pixels.
    pub error_px: f64,
}

impl AxisFit {
    pub fn value(&self, pixel: f64) -> f64 {
        let line = self.slope * pixel + self.intercept;
        if self.scale == Scale::Log { 10f64.powf(line) } else { line }
    }

    pub fn pixel(&self, value: f64) -> f64 {
        let value = if self.scale == Scale::Log { value.log10() } else { value };
        (value - self.intercept) / self.slope
    }
}

/// A straight line through the points, in the value or in its logarithm.
pub fn fit_axis(points: &[AxisPoint], scale: Scale) -> Result<AxisFit, String> {
    let mut points: Vec<AxisPoint> =
        points.iter().copied().filter(|p| p.pixel.is_finite() && p.value.is_finite()).collect();
    points.sort_by(|a, b| a.pixel.total_cmp(&b.pixel));
    let reach = match (points.first(), points.last()) {
        (Some(first), Some(last)) => last.pixel - first.pixel,
        _ => 0.0,
    };
    if points.len() < 2 || reach < 2.0 {
        return Err("An axis needs two points at different places.".into());
    }
    if scale == Scale::Log {
        if points.iter().any(|p| p.value <= 0.0) {
            return Err("A logarithmic axis needs values above zero.".into());
        }
        for point in &mut points {
            point.value = point.value.log10();
        }
    }
    let count = points.len() as f64;
    let centre = points.iter().map(|p| p.pixel).sum::<f64>() / count;
    let level = points.iter().map(|p| p.value).sum::<f64>() / count;
    let slope = points.iter().map(|p| (p.pixel - centre) * (p.value - level)).sum::<f64>()
        / points.iter().map(|p| (p.pixel - centre).powi(2)).sum::<f64>();
    if !slope.is_finite() || slope.abs() * reach < 1e-9 {
        return Err("The points of an axis need different values.".into());
    }
    if points.windows(2).any(|pair| (pair[1].value - pair[0].value) * slope.signum() <= 0.0) {
        return Err("The values must rise or fall steadily along the axis.".into());
    }
    let intercept = level - slope * centre;
    let error_px = points.iter().map(|p| ((p.value - intercept) / slope - p.pixel).abs()).fold(0.0, f64::max);
    Ok(AxisFit { slope, intercept, scale, error_px })
}

/// Linear or logarithmic, whichever three or more points follow; None when it is open.
pub fn better_scale(points: &[AxisPoint]) -> Option<Scale> {
    if points.len() < 3 {
        return None;
    }
    let error = |scale| fit_axis(points, scale).map_or(f64::INFINITY, |fit| fit.error_px);
    let (linear, log) = (error(Scale::Linear), error(Scale::Log));
    let (best, least, other) = if linear <= log { (Scale::Linear, linear, log) } else { (Scale::Log, log, linear) };
    (least.is_finite() && other >= 2.0 * least + 1.0).then_some(best)
}

/// Clock times in seconds that keep rising from left to right past midnight.
pub fn unwrap_times(points: &[AxisPoint]) -> Vec<AxisPoint> {
    let mut points = points.to_vec();
    points.sort_by(|a, b| a.pixel.total_cmp(&b.pixel));
    let mut shift = 0.0;
    for i in 0..points.len() {
        points[i].value += shift;
        if i > 0 && points[i - 1].value - points[i].value > DAY_SECONDS / 2.0 {
            shift += DAY_SECONDS;
            points[i].value += DAY_SECONDS;
        }
    }
    points
}

/// `HH:MM`, `HH:MM:SS` or whole hours, in seconds of the day.
pub fn parse_clock(text: &str) -> Result<f64, String> {
    let wrong = || "Give the time as HH:MM or HH:MM:SS.".to_owned();
    let mut text = text.trim();
    for suffix in ["UTC", "UT", "Z"] {
        let start = text.len().saturating_sub(suffix.len());
        if text.get(start..).is_some_and(|end| end.eq_ignore_ascii_case(suffix)) {
            text = text[..start].trim_end();
            break;
        }
    }
    let parts: Vec<&str> = text.split(':').collect();
    if parts.len() > 3 {
        return Err(wrong());
    }
    let mut numbers = [0.0; 3];
    for (i, part) in parts.iter().enumerate() {
        let (whole, fraction) = part.split_once('.').map_or((*part, None), |(a, b)| (a, Some(b)));
        let digits = |s: &str| s.bytes().all(|b| b.is_ascii_digit());
        // Only the last of several parts may have decimals.
        let decimals = fraction.is_none_or(|f| digits(f) && i > 0 && i + 1 == parts.len());
        if !(1..=2).contains(&whole.len()) || !digits(whole) || !decimals {
            return Err(wrong());
        }
        numbers[i] = part.trim_end_matches('.').parse().map_err(|_| wrong())?;
    }
    let [hours, minutes, seconds] = numbers;
    let total = hours * 3600.0 + minutes * 60.0 + seconds;
    if total > DAY_SECONDS || minutes >= 60.0 || seconds >= 60.0 {
        return Err(wrong());
    }
    Ok(total)
}

/// `HH:MM:SS`, with decimals of the seconds.
pub fn format_clock(seconds: f64, decimals: usize) -> String {
    // Python's `round` and Rust's formatting both round the exact value, half to even.
    let rounded: f64 = format!("{seconds:.decimals$}").parse().unwrap_or(0.0);
    let total = rounded.rem_euclid(DAY_SECONDS);
    let (hours, rest) = ((total / 3600.0).floor(), total.rem_euclid(3600.0));
    let (minutes, secs) = ((rest / 60.0).floor(), rest.rem_euclid(60.0));
    let width = if decimals == 0 { 2 } else { 3 + decimals };
    format!("{hours:02}:{minutes:02}:{secs:0width$.decimals$}")
}

/// The median distance between neighbouring values.
pub(super) fn median_step(values: &[f64]) -> f64 {
    median(values.windows(2).map(|pair| (pair[1] - pair[0]).abs()).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn points(values: &[(f64, f64)]) -> Vec<AxisPoint> {
        values.iter().map(|(pixel, value)| AxisPoint { pixel: *pixel, value: *value }).collect()
    }

    #[test]
    fn a_line_goes_through_the_points() {
        let fit = fit_axis(&points(&[(10.0, 80.0), (110.0, 30.0)]), Scale::Linear).unwrap();
        assert!((fit.value(60.0) - 55.0).abs() < 1e-9 && (fit.pixel(55.0) - 60.0).abs() < 1e-9);
        let log = fit_axis(&points(&[(0.0, 1000.0), (200.0, 10.0)]), Scale::Log).unwrap();
        assert!((log.value(100.0) - 100.0).abs() < 1e-9 && log.error_px < 1e-9);
        let bent = fit_axis(&points(&[(0.0, 0.0), (50.0, 60.0), (100.0, 100.0)]), Scale::Linear).unwrap();
        assert!(bent.error_px > 5.0);
    }

    #[test]
    fn points_that_make_no_axis_are_refused() {
        let error = |values: &[(f64, f64)], scale| fit_axis(&points(values), scale).unwrap_err();
        assert_eq!(error(&[(1.0, 2.0)], Scale::Linear), "An axis needs two points at different places.");
        assert_eq!(error(&[(1.0, 2.0), (1.5, 9.0)], Scale::Linear), "An axis needs two points at different places.");
        assert_eq!(error(&[(1.0, 2.0), (9.0, 2.0)], Scale::Linear), "The points of an axis need different values.");
        assert!(error(&[(0.0, 1.0), (9.0, 5.0), (20.0, 3.0)], Scale::Linear).contains("steadily"));
        assert!(error(&[(0.0, 0.0), (9.0, 5.0)], Scale::Log).contains("above zero"));
    }

    #[test]
    fn three_points_tell_the_scale() {
        assert_eq!(better_scale(&points(&[(0.0, 1.0), (50.0, 10.0), (100.0, 100.0)])), Some(Scale::Log));
        assert_eq!(better_scale(&points(&[(0.0, 20.0), (50.0, 40.0), (100.0, 60.0)])), Some(Scale::Linear));
        assert_eq!(better_scale(&points(&[(0.0, 20.0), (50.0, 40.0)])), None);
        assert_eq!(better_scale(&points(&[(0.0, 100.0), (50.0, 101.0), (100.0, 102.0)])), None);
    }

    #[test]
    fn clocks_are_read_and_written() {
        for (text, seconds) in [("06:15", 22500.0), ("6:15:30.5 UT", 22530.5), ("24:00", DAY_SECONDS), ("7z", 25200.0)]
        {
            assert_eq!(parse_clock(text), Ok(seconds), "{text}");
        }
        for text in ["", "25:00", "24:01", "12:60", "1:2:3:4", "6.5", "1.5:30", "abc", "123:00", "-1:00"] {
            assert!(parse_clock(text).is_err(), "{text}");
        }
        assert_eq!(format_clock(22530.5, 3), "06:15:30.500");
        assert_eq!((format_clock(86399.6, 0), format_clock(90000.0, 0)), ("00:00:00".into(), "01:00:00".into()));
    }

    #[test]
    fn times_go_on_past_midnight() {
        let after = unwrap_times(&points(&[(100.0, 600.0), (0.0, 85800.0), (200.0, 1800.0)]));
        assert_eq!(after.iter().map(|p| p.value).collect::<Vec<_>>(), [85800.0, 87000.0, 88200.0]);
    }
}
