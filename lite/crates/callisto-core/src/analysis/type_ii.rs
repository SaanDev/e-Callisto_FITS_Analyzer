//! Type II band-splitting (`src/backend/radio/type_ii_band_splitting.py`):
//! the upper and lower lanes' power laws give the compression ratio, the
//! Alfvén Mach number, the Alfvén speed and the magnetic field, and a
//! magnetic-field profile against shock height.
//!
//! [`evaluate_bands`] is the one calculation, as in the full app: the results
//! and the B-versus-R profile always agree.

use super::density::{DensityModel, height_rs};
use super::fit::{PowerLawFit, fit_power_law, fit_power_law_since, power_law, power_law_drift_rate};
use crate::radio::numeric::linspace;

pub const MU_0: f64 = 4.0 * std::f64::consts::PI * 1e-7;
pub const PROTON_MASS_KG: f64 = 1.67262192369e-27;
pub const PLASMA_FREQ_COEFF_MHZ: f64 = 0.00898;

/// `METHOD_VERSION`, saved with the results. Results without one (0) were made
/// before 3.4.0 and are shown as saved until they are calculated again.
pub const METHOD_VERSION: i64 = 2;
/// `SAMPLE_COUNT`: samples of the averaging interval.
pub const SAMPLE_COUNT: usize = 512;

/// The band whose plasma density gives B.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum DensityBand {
    /// The plasma ahead of the shock.
    #[default]
    Lower,
    Upper,
}

impl DensityBand {
    pub fn key(self) -> &'static str {
        match self {
            Self::Lower => "lower",
            Self::Upper => "upper",
        }
    }

    /// `normalize_type_ii_density_band`.
    pub fn parse(value: &str) -> Self {
        if value.trim().eq_ignore_ascii_case("upper") { Self::Upper } else { Self::Lower }
    }
}

/// `ShockInputs`: what the Analyzer supplies.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ShockInputs {
    pub speed_km_s: Option<f64>,
    pub speed_err_km_s: Option<f64>,
    pub fold: i64,
    pub density_model: DensityModel,
    /// 2 for harmonic emission: the plasma frequency is half the observed one.
    pub harmonic_number: i64,
    /// Time origin of the power-law fits, in seconds from the start of the data.
    pub t0_s: f64,
}

impl Default for ShockInputs {
    fn default() -> Self {
        Self {
            speed_km_s: None,
            speed_err_km_s: None,
            fold: 1,
            density_model: DensityModel::Newkirk,
            harmonic_number: 1,
            t0_s: 0.0,
        }
    }
}

/// `magnetic_field_gauss`: B of a plasma with this Alfvén speed and electron
/// plasma frequency.
pub fn magnetic_field_gauss(alfven_speed_km_s: f64, plasma_freq_mhz: f64) -> f64 {
    let density_m3 = (plasma_freq_mhz / PLASMA_FREQ_COEFF_MHZ).powi(2) * 1e6;
    alfven_speed_km_s * 1000.0 * (MU_0 * PROTON_MASS_KG * density_m3).sqrt() * 1e4
}

/// `alfven_mach_number` of a perpendicular shock in a low-beta plasma.
pub fn alfven_mach_number(x: f64) -> f64 {
    ((x * (x + 5.0)) / (2.0 * (4.0 - x))).sqrt()
}

/// The averages and plasma parameters of an event. An unknown value is NaN,
/// an unknown error `None`.
#[derive(Clone, Debug, PartialEq)]
pub struct TypeIIResults {
    pub start_time_s: f64,
    pub end_time_s: f64,
    pub upper_start_freq_mhz: f64,
    pub lower_start_freq_mhz: f64,
    pub avg_upper_freq_mhz: f64,
    pub avg_lower_freq_mhz: f64,
    pub bandwidth_mhz: f64,
    pub upper_avg_drift_mhz_s: f64,
    pub compression_ratio: f64,
    pub alfven_mach_number: f64,
    pub alfven_speed_km_s: f64,
    pub magnetic_field_g: f64,
    pub compression_ratio_err: Option<f64>,
    pub alfven_mach_number_err: Option<f64>,
    pub alfven_speed_err_km_s: Option<f64>,
    pub magnetic_field_err_g: Option<f64>,
    pub density_freq_mhz: Option<f64>,
    pub density_band: DensityBand,
    /// 0 for results from before 3.4.0.
    pub method_version: i64,
    pub lower_extrapolated: bool,
    pub warning: String,
}

/// The magnetic field against shock height, by rising height.
#[derive(Clone, Debug, PartialEq)]
pub struct BvrProfile {
    pub sample_times_s: Vec<f64>,
    pub heights_rs: Vec<f64>,
    pub magnetic_field_g: Vec<f64>,
    pub alfven_mach_number: Vec<f64>,
    pub alfven_speed_km_s: Vec<f64>,
    pub compression_ratio: Vec<f64>,
    pub fit: PowerLawFit,
}

/// `evaluate_bands`' result. `message` says what stands in the way of the rest.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Evaluation {
    pub upper_fit: Option<PowerLawFit>,
    pub lower_fit: Option<PowerLawFit>,
    pub results: Option<TypeIIResults>,
    pub profile: Option<BvrProfile>,
    pub message: String,
}

fn mean(v: &[f64]) -> f64 {
    v.iter().sum::<f64>() / v.len() as f64
}

/// `_averaging_interval`: the time both bands were picked over; the upper
/// band's own span when they never overlap.
fn averaging_interval(upper_t: &[f64], lower_t: &[f64]) -> (f64, f64, &'static str) {
    let min = |v: &[f64]| v.iter().copied().fold(f64::INFINITY, f64::min);
    let max = |v: &[f64]| v.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let (start, end) = (min(upper_t).max(min(lower_t)), max(upper_t).min(max(lower_t)));
    if end > start {
        return (start, end, "");
    }
    (min(upper_t), max(upper_t), "The two bands do not overlap in time, so the lower-band fit was extrapolated.")
}

/// `_BandCurves`: everything as a function of the four fit parameters
/// (upper a and b, lower a and b).
struct BandCurves {
    fit_time: Vec<f64>,
    density_band: DensityBand,
    inputs: ShockInputs,
}

impl BandCurves {
    fn curves(&self, p: &[f64; 4]) -> (Vec<f64>, Vec<f64>) {
        (
            self.fit_time.iter().map(|&t| power_law(t, p[0], p[1])).collect(),
            self.fit_time.iter().map(|&t| power_law(t, p[2], p[3])).collect(),
        )
    }

    fn observed<'a>(&self, upper: &'a [f64], lower: &'a [f64]) -> &'a [f64] {
        if self.density_band == DensityBand::Lower { lower } else { upper }
    }

    /// X, M_A, V_A and B; the last two are NaN without a shock speed.
    fn values(&self, p: &[f64; 4]) -> [f64; 4] {
        let (upper, lower) = self.curves(p);
        let x = (mean(&upper) / mean(&lower)).powi(2);
        let mach = alfven_mach_number(x);
        let Some(speed) = self.inputs.speed_km_s else { return [x, mach, f64::NAN, f64::NAN] };
        let va = speed / mach;
        let plasma_freq = self.observed(&upper, &lower)[0] / self.inputs.harmonic_number as f64;
        [x, mach, va, magnetic_field_gauss(va, plasma_freq)]
    }

    /// `_parameter_errors`: 1-sigma errors, propagated linearly from the fits
    /// and the shock speed.
    fn errors(&self, p: &[f64; 4], upper: &PowerLawFit, lower: &PowerLawFit) -> [Option<f64>; 4] {
        let (Some(cu), Some(cl)) = (upper.cov, lower.cov) else { return [None; 4] };
        let mut cov = [[0.0; 4]; 4];
        for i in 0..2 {
            for j in 0..2 {
                cov[i][j] = cu[i][j];
                cov[i + 2][j + 2] = cl[i][j];
            }
        }
        let mut jacobian = [[0.0; 4]; 4];
        for k in 0..4 {
            let step = 1e-6 * p[k].abs().max(1e-9);
            let (mut high, mut low) = (*p, *p);
            high[k] += step;
            low[k] -= step;
            let (h, l) = (self.values(&high), self.values(&low));
            for (row, (h, l)) in jacobian.iter_mut().zip(h.iter().zip(l)) {
                row[k] = (h - l) / (2.0 * step);
            }
        }
        let values = self.values(p);
        let mut out = [None; 4];
        for (i, row) in jacobian.iter().enumerate() {
            let mut variance = 0.0;
            for j in 0..4 {
                for k in 0..4 {
                    variance += row[j] * cov[j][k] * row[k];
                }
            }
            if let (Some(speed), true) = (self.inputs.speed_km_s, i >= 2) {
                // V_A and B are proportional to the shock speed. Without its error theirs is unknown.
                let relative = self.inputs.speed_err_km_s.map_or(f64::NAN, |e| e / speed);
                variance += (values[i] * relative).powi(2);
            }
            out[i] = (variance.is_finite() && variance >= 0.0).then(|| variance.sqrt());
        }
        out
    }

    /// `_bvr_profile`, and a note on what was left out.
    fn profile(&self, p: &[f64; 4], times: &[f64], speed: f64) -> (Option<BvrProfile>, String) {
        let (upper, lower) = self.curves(p);
        let x: Vec<f64> = upper.iter().zip(&lower).map(|(u, l)| (u / l).powi(2)).collect();
        let plasma: Vec<f64> =
            self.observed(&upper, &lower).iter().map(|f| f / self.inputs.harmonic_number as f64).collect();
        let heights: Vec<f64> =
            plasma.iter().map(|&f| height_rs(f, self.inputs.density_model, self.inputs.fold as f64)).collect();
        let good_x = |i: usize| x[i].is_finite() && x[i] > 1.0 && x[i] < 4.0;
        let good_height = |i: usize| heights[i].is_finite() && heights[i] > 0.0;
        let all = 0..times.len();
        let mut notes = Vec::new();
        if !all.clone().all(good_height) {
            notes.push("part of the interval has no height in this density model");
        }
        if !all.clone().all(good_x) {
            notes.push("part of the interval has no valid compression ratio");
        }
        let mut order: Vec<usize> = all.filter(|&i| good_x(i) && good_height(i)).collect();
        if order.len() < 2 {
            return (None, "B versus R has no valid shock heights with this density model and fold.".into());
        }
        order.sort_by(|&i, &j| heights[i].total_cmp(&heights[j]));
        let pick = |v: &[f64]| order.iter().map(|&i| v[i]).collect::<Vec<_>>();
        let (heights_rs, compression_ratio) = (pick(&heights), pick(&x));
        let alfven_mach_number: Vec<f64> = compression_ratio.iter().map(|&x| alfven_mach_number(x)).collect();
        let alfven_speed_km_s: Vec<f64> = alfven_mach_number.iter().map(|m| speed / m).collect();
        let magnetic_field_g: Vec<f64> =
            alfven_speed_km_s.iter().zip(pick(&plasma)).map(|(&va, f)| magnetic_field_gauss(va, f)).collect();
        let Ok(fit) = fit_power_law(&heights_rs, &magnetic_field_g) else {
            return (None, "B versus R could not be fitted.".into());
        };
        let note = if notes.is_empty() {
            String::new()
        } else {
            format!("B versus R leaves out samples: {}.", notes.join(" and "))
        };
        let profile = BvrProfile {
            sample_times_s: pick(times),
            heights_rs,
            magnetic_field_g,
            alfven_mach_number,
            alfven_speed_km_s,
            compression_ratio,
            fit,
        };
        (Some(profile), note)
    }
}

/// `evaluate_bands`: everything that follows from the picked points (times and
/// frequencies) of the two bands.
pub fn evaluate_bands(
    upper: (&[f64], &[f64]),
    lower: (&[f64], &[f64]),
    inputs: ShockInputs,
    density_band: DensityBand,
) -> Evaluation {
    let mut inputs = inputs;
    if !inputs.speed_km_s.is_some_and(|v| v.is_finite() && v > 0.0) {
        (inputs.speed_km_s, inputs.speed_err_km_s) = (None, None);
    }
    let mut out = Evaluation::default();
    let mut missing = Vec::new();
    for (name, title, (t, f)) in [("upper", "Upper", upper), ("lower", "Lower", lower)] {
        if t.len() != f.len() || t.len() < 2 {
            missing.push(name);
            continue;
        }
        match fit_power_law_since(t, f, inputs.t0_s) {
            Ok(fit) if name == "upper" => out.upper_fit = Some(fit),
            Ok(fit) => out.lower_fit = Some(fit),
            Err(e) => out.message = format!("{title} band: {e}"),
        }
    }
    if !missing.is_empty() {
        out.message = format!("Pick at least two points on the {} band.", missing.join(" and the "));
    }
    let (Some(upper_fit), Some(lower_fit)) = (&out.upper_fit, &out.lower_fit) else { return out };

    let data_time = |fit: &PowerLawFit| fit.fit_time.iter().map(|t| t + inputs.t0_s).collect::<Vec<_>>();
    let (start, end, warning) = averaging_interval(&data_time(upper_fit), &data_time(lower_fit));
    let times = linspace(start, end, SAMPLE_COUNT);
    let model = BandCurves { fit_time: times.iter().map(|t| t - inputs.t0_s).collect(), density_band, inputs };
    let params = [upper_fit.a, upper_fit.b, lower_fit.a, lower_fit.b];
    let [x, mach, va, field] = model.values(&params);
    if !x.is_finite() || x <= 1.0 {
        out.message = "The upper band must lie above the lower band. Check which band the points are on.".into();
        return out;
    }
    if x >= 4.0 {
        out.message =
            format!("The compression ratio X = {x:.2} is not below 4, so these two lanes are not a split band.");
        return out;
    }

    let errors = model.errors(&params, upper_fit, lower_fit);
    let (upper_curve, lower_curve) = model.curves(&params);
    let mut notes = vec![warning.to_owned()];
    match inputs.speed_km_s {
        Some(speed) => {
            let (profile, note) = model.profile(&params, &times, speed);
            out.profile = profile;
            notes.push(note);
        }
        None => out.message = "Choose a session with an Analyzer fit to get V_A and B.".into(),
    }
    notes.retain(|n| !n.is_empty());
    let has_speed = inputs.speed_km_s.is_some();
    let bandwidth: Vec<f64> = upper_curve.iter().zip(&lower_curve).map(|(u, l)| u - l).collect();
    let drift: Vec<f64> = model.fit_time.iter().map(|&t| power_law_drift_rate(t, params[0], params[1])).collect();
    out.results = Some(TypeIIResults {
        start_time_s: start,
        end_time_s: end,
        upper_start_freq_mhz: upper_curve[0],
        lower_start_freq_mhz: lower_curve[0],
        avg_upper_freq_mhz: mean(&upper_curve),
        avg_lower_freq_mhz: mean(&lower_curve),
        bandwidth_mhz: mean(&bandwidth),
        upper_avg_drift_mhz_s: mean(&drift),
        compression_ratio: x,
        alfven_mach_number: mach,
        alfven_speed_km_s: va,
        magnetic_field_g: field,
        compression_ratio_err: errors[0],
        alfven_mach_number_err: errors[1],
        alfven_speed_err_km_s: errors[2].filter(|_| has_speed),
        magnetic_field_err_g: errors[3].filter(|_| has_speed),
        density_freq_mhz: has_speed
            .then(|| model.observed(&upper_curve, &lower_curve)[0] / inputs.harmonic_number as f64),
        density_band,
        method_version: METHOD_VERSION,
        lower_extrapolated: !warning.is_empty(),
        warning: notes.join(" "),
    });
    out
}
