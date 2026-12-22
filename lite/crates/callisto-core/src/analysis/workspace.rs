//! The named analysis sessions and band-splitting events of a project
//! (`analysis_workspace.py`). Lite shows one session and one event: the ones
//! on show when the project was saved. The rest is kept here as the file had
//! it, and what changed in Lite is merged into the session and event on show
//! when the project is saved again.

use super::annotations::{new_id, now_iso};
use super::session::{AnalysisSession, BandPoints};
use super::session_json::{Arrays, analyzer_from_json, inputs_from_json, to_project_payload};
use crate::pyjson::{Json, Object, dumps_compact};

/// `ARRAY_PREFIX`: the workspace's array names start with this.
pub const ARRAY_PREFIX: &str = "ws_";

const VECTORS: [&str; 3] = ["analysis_time_channels", "analysis_time_seconds", "analysis_freqs"];
const BANDS: [&str; 2] = ["upper", "lower"];
/// The parts of an event Lite can change (`TYPE_II_EVENT_FIELDS` without the chosen sessions).
const EVENT_KEYS: [&str; 8] =
    ["upper", "lower", "upper_fit", "lower_fit", "analysis_inputs", "fold", "results", "density_band"];

#[derive(Clone, Debug)]
pub struct Workspace {
    /// `meta.analysis_workspace` and its arrays, as the project had them.
    meta: Object,
    arrays: Arrays,
    /// The session on show as Lite opened it, to tell what changed since.
    opened: (Json, Arrays),
}

fn text(o: Option<&Json>, key: &str) -> String {
    o.and_then(|o| o.get(key)).filter(|v| v.truthy()).map(Json::py_str).unwrap_or_default().trim().to_owned()
}

fn list<'a>(o: Option<&'a Json>, key: &str) -> &'a [Json] {
    o.and_then(|o| o.get(key)).and_then(Json::as_array).map_or(&[], Vec::as_slice)
}

/// The entry with this id, else the first.
fn index_of(items: &[Json], id: &str) -> Option<usize> {
    items.iter().position(|e| text(Some(e), "id") == id).or((!items.is_empty()).then_some(0))
}

fn same(a: Option<&Json>, b: Option<&Json>) -> bool {
    a.map(dumps_compact) == b.map(dumps_compact)
}

fn same_arrays(a: &Arrays, b: &Arrays, keys: &[String]) -> bool {
    let bits = |m: &Arrays, k: &String| m.get(k).map(|v| v.iter().map(|x| x.to_bits()).collect::<Vec<_>>());
    keys.iter().all(|k| bits(a, k) == bits(b, k))
}

fn band_vectors(band: &str) -> [String; 2] {
    [format!("type_ii_{band}_time_seconds"), format!("type_ii_{band}_freqs")]
}

/// `_source_summary`'s choice: the source band's session, else the other band's.
fn chosen_session(event: Option<&Json>) -> String {
    let assignment = event.and_then(|e| e.get("analyzer_assignment"));
    let (source, other) = if source_band(event) == "lower" { ("lower", "upper") } else { ("upper", "lower") };
    let id = text(assignment, source);
    if id.is_empty() { text(assignment, other) } else { id }
}

fn source_band(event: Option<&Json>) -> &'static str {
    if text(event, "analyzer_source_band").to_lowercase() == "lower" { "lower" } else { "upper" }
}

fn object_at<'a>(o: &'a mut Object, key: &str) -> &'a mut Object {
    let v = o.entry(key.to_owned()).or_insert_with(Json::object);
    if v.as_object().is_none() {
        *v = Json::object();
    }
    v.as_object_mut().expect("an object")
}

fn list_at<'a>(o: &'a mut Object, key: &str) -> &'a mut Vec<Json> {
    let v = o.entry(key.to_owned()).or_insert_with(|| Json::Array(Vec::new()));
    if v.as_array().is_none() {
        *v = Json::Array(Vec::new());
    }
    match v {
        Json::Array(a) => a,
        _ => unreachable!("made a list above"),
    }
}

/// The picked points without the blank an empty band comes back from the window as.
fn without_blank_bands(s: &AnalysisSession) -> AnalysisSession {
    let mut s = s.clone();
    for band in [&mut s.type_ii.upper, &mut s.type_ii.lower] {
        if !band.time_seconds.iter().zip(&band.freqs).any(|(t, f)| t.is_finite() && f.is_finite()) {
            *band = BandPoints::default();
        }
    }
    s
}

impl Workspace {
    /// The workspace of a project's meta and arrays; None when it has none.
    pub fn read(meta: &Object, arrays: &Arrays) -> Option<Self> {
        let block = meta.get("analysis_workspace")?;
        block.get("sessions")?.as_array()?;
        Some(Self {
            meta: block.as_object()?.clone(),
            arrays: arrays
                .iter()
                .filter(|(k, _)| k.starts_with(ARRAY_PREFIX))
                .map(|(k, v)| (k.clone(), v.clone()))
                .collect(),
            opened: (Json::object(), Arrays::new()),
        })
    }

    fn sessions(&self) -> &[Json] {
        self.meta.get("sessions").and_then(Json::as_array).map_or(&[], Vec::as_slice)
    }

    fn events(&self) -> &[Json] {
        list(self.meta.get("type_ii"), "events")
    }

    fn active_session(&self) -> Option<usize> {
        index_of(self.sessions(), &self.meta.get("active_session_id").map(Json::py_str).unwrap_or_default())
    }

    fn active_event(&self) -> Option<usize> {
        index_of(self.events(), &text(self.meta.get("type_ii"), "active_event_id"))
    }

    /// Takes the session as Lite opened it. An event that chose another named
    /// session keeps that session's shock speed, density model, harmonic
    /// setting and t0, not those of the session on show.
    pub fn attach(&mut self, session: &mut AnalysisSession) {
        if let Some(event) = self.active_event().map(|i| &self.events()[i]) {
            let chosen = chosen_session(Some(event));
            let on_show = self.active_session().map(|i| text(Some(&self.sessions()[i]), "id")).unwrap_or_default();
            if !chosen.is_empty()
                && chosen != on_show
                && let Some(entry) = self.sessions().iter().find(|e| text(Some(e), "id") == chosen)
            {
                let analyzer = analyzer_from_json(entry.get("session"));
                let shock = &analyzer.shock_summary;
                if shock.start_freq_mhz.is_some()
                    && shock.initial_shock_speed_km_s.is_some()
                    && shock.avg_shock_speed_km_s.is_some()
                {
                    let mut inputs = inputs_from_json(event.get("analysis_inputs"), &analyzer, &Json::Int(1));
                    inputs.other_session = Some(text(Some(entry), "name"));
                    session.type_ii.fold = inputs.fold;
                    session.type_ii.analysis_inputs = inputs;
                }
            }
        }
        self.opened = to_project_payload(session);
    }

    /// What Lite shows of the project, when there is more than that; "" otherwise.
    pub fn on_show_text(&self) -> String {
        let part = |label: &str, items: &[Json], at: Option<usize>| {
            let at = at.filter(|_| items.len() > 1)?;
            Some(format!("{label}: {} ({} of {})", text(items.get(at), "name"), at + 1, items.len()))
        };
        let lines: Vec<String> = [
            part("Named session", self.sessions(), self.active_session()),
            part("Band-splitting event", self.events(), self.active_event()),
        ]
        .into_iter()
        .flatten()
        .collect();
        if lines.is_empty() { String::new() } else { format!("{}\nThe others are kept as saved.", lines.join("\n")) }
    }

    /// `workspace_to_project_payload`: the project's workspace with the
    /// changes made in Lite. Whatever did not change goes back as it was; the
    /// full app brings the other events that use a changed session up to date.
    pub fn payload(&self, current: Option<&AnalysisSession>) -> (Json, Arrays) {
        let (mut meta, mut arrays) = (self.meta.clone(), self.arrays.clone());
        let Some(current) = current.map(without_blank_bands) else { return (Json::Object(meta), arrays) };
        let now = to_project_payload(&current);
        self.merge_session(&current, &now, &mut meta, &mut arrays);
        self.merge_event(&current, &now, &mut meta, &mut arrays);
        (Json::Object(meta), arrays)
    }

    fn merge_session(&self, current: &AnalysisSession, now: &(Json, Arrays), meta: &mut Object, arrays: &mut Arrays) {
        let vectors = VECTORS.map(str::to_owned);
        let new_vectors = !same_arrays(&now.1, &self.opened.1, &vectors);
        let differs = |k: &str| !same(now.0.get(k), self.opened.0.get(k)) || (k == "max_intensity" && new_vectors);
        let content = differs("max_intensity") || differs("analyzer");
        let index = match self.active_session() {
            Some(i) => i,
            None => {
                // The project had only band-splitting events: the first session is made now.
                if !content || (current.max_intensity.is_none() && !current.analyzer.has_content()) {
                    return;
                }
                let mut entry = Object::new();
                let id = new_id()[..12].to_owned();
                entry.insert("id".into(), id.clone().into());
                entry.insert("name".into(), "Session 1".to_owned().into());
                entry.insert("created".into(), now_iso().into());
                meta.insert("active_session_id".into(), id.into());
                list_at(meta, "sessions").push(Json::Object(entry));
                0
            }
        };
        let Some(entry) = list_at(meta, "sessions").get_mut(index).and_then(Json::as_object_mut) else { return };
        let whole = entry.get("session").and_then(Json::as_object).is_none();
        let session = object_at(entry, "session");
        for (key, value) in now.0.as_object().into_iter().flatten() {
            if key != "type_ii" && (whole || differs(key)) {
                session.insert(key.clone(), value.clone());
            }
        }
        if whole || new_vectors {
            for key in &vectors {
                let name = format!("{ARRAY_PREFIX}s{index}_{key}");
                match now.1.get(key) {
                    Some(v) => arrays.insert(name, v.clone()),
                    None => arrays.remove(&name),
                };
            }
        }
        if content {
            // The Analyzer values repeated for the band-splitting window; made again on opening.
            object_at(meta, "type_ii").insert("sessions".into(), Json::Array(Vec::new()));
        }
    }

    fn merge_event(&self, current: &AnalysisSession, now: &(Json, Arrays), meta: &mut Object, arrays: &mut Arrays) {
        let (Some(new), old) = (now.0.get("type_ii"), self.opened.0.get("type_ii")) else { return };
        let old_part = |k: &str| old.and_then(|o| o.get(k));
        let block = object_at(meta, "type_ii");
        if !same(new.get("plot_style"), old_part("plot_style"))
            && let Some(style) = new.get("plot_style")
        {
            block.insert("plot_style".into(), style.clone());
        }
        let mut changed: Vec<&str> = EVENT_KEYS
            .into_iter()
            .filter(|k| {
                !same(new.get(k), old_part(k))
                    || (BANDS.contains(k) && !same_arrays(&now.1, &self.opened.1, &band_vectors(k)))
            })
            .collect();
        let index = match self.active_event() {
            Some(i) => i,
            None => {
                let t = &current.type_ii;
                let started = !t.upper.time_seconds.is_empty() || !t.lower.time_seconds.is_empty();
                if !started {
                    return;
                }
                let mut event = Object::new();
                let id = new_id()[..12].to_owned();
                event.insert("id".into(), id.clone().into());
                event.insert("name".into(), "Event 1".to_owned().into());
                block.insert("active_event_id".into(), id.into());
                list_at(block, "events").push(Json::Object(event));
                changed = EVENT_KEYS.to_vec();
                0
            }
        };
        if changed.is_empty() {
            return;
        }
        let mut parts: Vec<(&str, Json)> = changed.iter().filter_map(|k| Some((*k, new.get(k)?.clone()))).collect();

        // V_A and B came from the session on show: the event names it, as the
        // full app takes the shock speed from the session an event chose.
        let event = list_at(block, "events").get(index).cloned();
        let on_show = text(Some(&Json::Object(meta.clone())), "active_session_id");
        let used = changed.contains(&"results")
            && current.type_ii.analysis_inputs.other_session.is_none()
            && current.type_ii.results.as_ref().is_some_and(|r| r.alfven_speed_km_s.is_finite());
        if used && !on_show.is_empty() && chosen_session(event.as_ref()) != on_show {
            let mut assignment = event
                .as_ref()
                .and_then(|e| e.get("analyzer_assignment"))
                .and_then(Json::as_object)
                .cloned()
                .unwrap_or_default();
            assignment.insert(source_band(event.as_ref()).into(), on_show.into());
            parts.push(("analyzer_assignment", Json::Object(assignment)));
        }

        // The block repeats the event on show for readers from before events.
        let block = object_at(meta, "type_ii");
        for (key, value) in &parts {
            block.insert((*key).to_owned(), value.clone());
        }
        if let Some(event) = list_at(block, "events").get_mut(index).and_then(Json::as_object_mut) {
            for (key, value) in parts {
                event.insert(key.to_owned(), value);
            }
        }
        for band in BANDS.into_iter().filter(|b| changed.contains(b)) {
            for (key, end) in band_vectors(band).iter().zip(["time_seconds", "freqs"]) {
                for name in [format!("{ARRAY_PREFIX}{key}"), format!("{ARRAY_PREFIX}type_ii_e{index}_{band}_{end}")] {
                    match now.1.get(key) {
                        Some(v) => arrays.insert(name, v.clone()),
                        None => arrays.remove(&name),
                    };
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::analysis::session::{BandPoints, FitParams};
    use crate::analysis::session_json::normalize;
    use crate::analysis::type_ii::evaluate_bands;
    use crate::pyjson::loads;

    /// Two sessions (A on show, 700 km/s; B, 1500 km/s) and two events (E2 on
    /// show), with `chosen` as E2's session.
    fn project(chosen: &str) -> (Object, Arrays) {
        let session = |speed: f64| {
            format!(
                r#"{{"analysis_run_id": "r{speed}", "max_intensity": {{"point_count": 2}}, "note": "kept",
                "analyzer": {{"fit_params": {{"a": 500.0, "b": 0.4}}, "fold": 1, "density_model": "newkirk", "t0_s": 0.0,
                "shock_summary": {{"start_freq_mhz": 60.0, "initial_shock_speed_km_s": {speed:.1}, "avg_shock_speed_km_s": 600.0,
                "initial_shock_height_rs": 1.5, "avg_shock_height_rs": 1.6}}}}}}"#
            )
        };
        let event = |n: u8, session: &str| {
            format!(
                r#"{{"id": "e{n}", "name": "Event {n}", "color": "c{n}", "analyzer_source_band": "upper",
                "analyzer_assignment": {{"upper": {session}, "lower": null}}, "upper": {{"point_count": 3}},
                "lower": {{"point_count": 3}}, "results": {{"compression_ratio": 1.5, "inputs_key": "k{n}"}}, "analysis_inputs": {{}}}}"#
            )
        };
        let id = |s: &str| if s.is_empty() { "null".to_owned() } else { format!("\"{s}\"") };
        let text = format!(
            r#"{{"analysis_session": {{"analyzer": {a}, "max_intensity": {{}}, "type_ii": {{}}}},
            "analysis_workspace": {{"version": 1, "active_session_id": "a", "future": 7,
            "sessions": [{{"id": "a", "name": "Lane A", "session": {sa}}}, {{"id": "b", "name": "Lane B", "session": {sb}}}],
            "type_ii": {{"active_event_id": "e2", "sessions": [{{"id": "a"}}], "events": [{e1}, {e2}]}}}}}}"#,
            a = "{}",
            sa = session(700.0),
            sb = session(1500.0),
            e1 = event(1, &id("a")),
            e2 = event(2, &id(chosen)),
        );
        let Json::Object(mut meta) = loads(&text).unwrap() else { panic!("an object") };
        // The flat session repeats the one on show and the event on show.
        let ws = meta["analysis_workspace"].clone();
        let mut flat = list(Some(&ws), "sessions")[0].get("session").unwrap().as_object().unwrap().clone();
        flat.insert("type_ii".into(), list(ws.get("type_ii"), "events")[1].clone());
        meta.insert("analysis_session".into(), Json::Object(flat));

        let mut arrays = Arrays::new();
        for (i, f0) in [(0, 60.0), (1, 50.0)] {
            arrays.insert(format!("ws_s{i}_analysis_time_channels"), vec![0.0, 1.0]);
            arrays.insert(format!("ws_s{i}_analysis_freqs"), vec![f0, f0 - 5.0]);
        }
        for (prefix, shift) in
            [("ws_type_ii_e0_", 0.0), ("ws_type_ii_e1_", 1.0), ("ws_type_ii_", 1.0), ("type_ii_", 1.0)]
        {
            for (band, f0) in [("upper", 80.0), ("lower", 60.0)] {
                arrays.insert(format!("{prefix}{band}_time_seconds"), vec![100.0, 130.0, 170.0]);
                arrays.insert(format!("{prefix}{band}_freqs"), vec![f0 + shift, f0 - 7.0, f0 - 14.0]);
            }
        }
        arrays.insert("analysis_time_channels".into(), vec![0.0, 1.0]);
        arrays.insert("analysis_freqs".into(), vec![60.0, 55.0]);
        (meta, arrays)
    }

    fn open(chosen: &str) -> (Object, Arrays, Workspace, AnalysisSession) {
        let (meta, arrays) = project(chosen);
        let mut ws = Workspace::read(&meta, &arrays).unwrap();
        let mut session = normalize(&meta["analysis_session"], &arrays).unwrap();
        ws.attach(&mut session);
        (meta, arrays, ws, session)
    }

    fn calculate(s: &mut AnalysisSession) {
        let t = &s.type_ii;
        let done = evaluate_bands(
            (&t.upper.time_seconds, &t.upper.freqs),
            (&t.lower.time_seconds, &t.lower.freqs),
            t.analysis_inputs.shock_inputs(),
            t.density_band,
        );
        s.type_ii.results = done.results;
    }

    fn events(saved: &Json) -> &[Json] {
        list(saved.get("type_ii"), "events")
    }

    #[test]
    fn an_unchanged_project_goes_back_as_it_was() {
        let (meta, arrays, ws, session) = open("b");
        let (saved, vectors) = ws.payload(Some(&session));
        assert_eq!(dumps_compact(&saved), dumps_compact(&meta["analysis_workspace"]));
        let expected: Arrays = arrays.into_iter().filter(|(k, _)| k.starts_with("ws_")).collect();
        assert_eq!(vectors, expected);
        assert_eq!(ws.payload(None), (saved, vectors));
    }

    #[test]
    fn a_refit_changes_only_the_session_on_show() {
        let (meta, _, ws, mut session) = open("b");
        session.analyzer.fit_params = Some(FitParams { a: 400.0, b: 0.5, ..session.analyzer.fit_params.unwrap() });
        session.analyzer.shock_summary.initial_shock_speed_km_s = Some(820.0);
        let (saved, _) = ws.payload(Some(&session));
        let before = list(meta.get("analysis_workspace"), "sessions");
        let after = list(Some(&saved), "sessions");
        assert_eq!(after.len(), 2);
        assert_eq!(after[1], before[1]);
        let a = after[0].get("session").unwrap();
        assert_eq!(a.get("analyzer").unwrap().get("fit_params").unwrap().get("a"), Some(&Json::Float(400.0)));
        assert_eq!(a.get("note"), Some(&Json::Str("kept".into())), "what Lite does not know stays");
        // Neither event uses A's new speed in Lite; the full app brings Event 1 up to date.
        assert_eq!(events(&saved), list(meta["analysis_workspace"].get("type_ii"), "events"));
    }

    #[test]
    fn an_event_keeps_the_speed_of_its_own_session() {
        let (_, _, _, mut session) = open("b");
        assert_eq!(session.type_ii.analysis_inputs.initial_shock_speed_km_s, Some(1500.0));
        assert_eq!(session.type_ii.analysis_inputs.other_session.as_deref(), Some("Lane B"));
        let previous = session.clone();
        assert!(session.type_ii.results.is_some());
        session.analyzer.shock_summary.initial_shock_speed_km_s = Some(820.0);
        session.clear_outdated_type_ii_results(&previous);
        assert!(session.type_ii.results.is_some(), "Lane A was refitted, the event uses Lane B");

        let (_, _, _, mut session) = open("a");
        assert_eq!(session.type_ii.analysis_inputs.other_session, None);
        let previous = session.clone();
        session.analyzer.shock_summary.initial_shock_speed_km_s = Some(820.0);
        session.clear_outdated_type_ii_results(&previous);
        assert!(session.type_ii.results.is_none());
    }

    #[test]
    fn new_points_and_results_go_to_the_event_on_show() {
        let (meta, arrays, ws, mut session) = open("b");
        session.type_ii.upper.time_seconds.push(200.0);
        session.type_ii.upper.freqs.push(62.0);
        calculate(&mut session);
        let (saved, vectors) = ws.payload(Some(&session));
        let before = list(meta["analysis_workspace"].get("type_ii"), "events");
        let after = events(&saved);
        assert_eq!(after[0], before[0]);
        assert_eq!(vectors["ws_type_ii_e0_upper_freqs"], arrays["ws_type_ii_e0_upper_freqs"]);
        assert_eq!(vectors["ws_type_ii_e1_upper_freqs"], [81.0, 73.0, 66.0, 62.0]);
        assert_eq!(vectors["ws_type_ii_upper_freqs"], vectors["ws_type_ii_e1_upper_freqs"]);
        assert_eq!(vectors["ws_type_ii_e1_lower_freqs"], arrays["ws_type_ii_e1_lower_freqs"]);
        let results = after[1].get("results").unwrap();
        assert!(results.get("magnetic_field_g").and_then(Json::as_f64).is_some());
        assert_eq!(results.get("inputs_key"), None, "it described the old results");
        assert_eq!(after[1].get("name"), before[1].get("name"));
        assert_eq!(after[1].get("analyzer_assignment"), before[1].get("analyzer_assignment"));
    }

    #[test]
    fn results_from_the_session_on_show_name_it() {
        let (_, _, ws, mut session) = open("");
        assert_eq!(session.type_ii.analysis_inputs.initial_shock_speed_km_s, Some(700.0));
        calculate(&mut session);
        let (saved, _) = ws.payload(Some(&session));
        assert_eq!(chosen_session(events(&saved).get(1)), "a");
        assert_eq!(chosen_session(events(&saved).first()), "a");
    }

    #[test]
    fn a_blank_band_is_saved_empty() {
        let (_, _, ws, mut session) = open("b");
        session.type_ii.lower = BandPoints { time_seconds: vec![f64::NAN], freqs: vec![f64::NAN] };
        let (_, vectors) = ws.payload(Some(&session));
        assert!(!vectors.contains_key("ws_type_ii_e1_lower_freqs"));
        assert!(vectors.contains_key("ws_type_ii_e0_lower_freqs"));
    }

    #[test]
    fn a_project_with_only_events_gets_its_first_session() {
        let (mut meta, mut arrays) = project("");
        let block = meta.get_mut("analysis_workspace").unwrap().as_object_mut().unwrap();
        block.insert("sessions".into(), Json::Array(Vec::new()));
        block.insert("active_session_id".into(), String::new().into());
        arrays.retain(|k, _| !k.starts_with("ws_s"));
        let flat = object_at(&mut meta, "analysis_session");
        let analyzer = flat.remove("analyzer").unwrap();
        arrays.remove("analysis_freqs");
        let mut ws = Workspace::read(&meta, &arrays).unwrap();
        let mut session = normalize(&meta["analysis_session"], &arrays).unwrap();
        ws.attach(&mut session);
        assert_eq!(list(Some(&ws.payload(Some(&session)).0), "sessions").len(), 0);

        let mut o = Object::new();
        o.insert("analyzer".into(), analyzer);
        session.analyzer = analyzer_from_json(Some(&Json::Object(o)));
        let (saved, _) = ws.payload(Some(&session));
        let made = list(Some(&saved), "sessions");
        assert_eq!(made.len(), 1);
        assert_eq!(made[0].get("id"), saved.get("active_session_id"));
        assert!(made[0].get("session").unwrap().get("analyzer").is_some());
    }

    #[test]
    fn the_summary_names_what_is_on_show() {
        let (_, _, ws, _) = open("b");
        let text = ws.on_show_text();
        assert!(text.contains("Named session: Lane A (1 of 2)"), "{text}");
        assert!(text.contains("Band-splitting event: Event 2 (2 of 2)"), "{text}");
    }
}
