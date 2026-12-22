//! A project of the full app with several named analysis sessions and
//! band-splitting events: Lite shows one of each, and saving keeps them all.

use std::collections::BTreeMap;
use std::path::PathBuf;

use callisto_core::project::{Npy, read_project, write_project};
use callisto_core::pyjson::{Json, Object, dumps_compact, loads};
use callisto_lite::analysis::{AnalysisWindows, Source};
use callisto_lite::project::ProjectState;
use callisto_lite::session::Session;

const COLS: usize = 40;

fn scratch(name: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("callisto_named_sessions_{}", std::process::id()));
    std::fs::create_dir_all(&d).unwrap();
    d.join(name)
}

fn f64s(v: &[f64]) -> Npy {
    Npy::from_f64(&[v.len()], v)
}

/// Lane A (on show, 700 km/s) and Lane B (1500 km/s); Event 1 uses A, Event 2
/// (on show) uses B. The project also holds a solar part, which Lite keeps.
fn write(path: &std::path::Path) {
    let session = |speed: f64| {
        format!(
            r#"{{"max_intensity": {{"point_count": {COLS}}}, "analyzer": {{"fold": 1, "density_model": "newkirk",
            "fit_params": {{"a": 500.0, "b": 0.4}}, "shock_summary": {{"start_freq_mhz": 60.0,
            "initial_shock_speed_km_s": {speed:.1}, "avg_shock_speed_km_s": 600.0,
            "initial_shock_height_rs": 1.5, "avg_shock_height_rs": 1.6}}}}}}"#
        )
    };
    let fields = |session: &str| {
        format!(
            r#""analyzer_assignment": {{"upper": "{session}", "lower": "{session}"}}, "analyzer_source_band": "upper",
            "upper": {{"point_count": 4}}, "lower": {{"point_count": 4}}, "results": {{}}, "analysis_inputs": {{}},
            "repeat_picks": [{{"upper": {{"time_seconds": [300.0, 420.0], "freqs": [81.0, 57.0]}},
            "lower": {{"time_seconds": [300.0, 420.0], "freqs": [61.0, 43.0]}}}}]"#
        )
    };
    let text = format!(
        r#"{{"filename": "a.fit", "current_plot_type": "Background Subtracted",
        "parts": {{"radio": true, "solar": true}}, "solar": {{"kept": 1}},
        "analysis_session": {{"max_intensity": {{"point_count": {COLS}}}, "analyzer": {analyzer}, "type_ii": {{{b}}}}},
        "analysis_workspace": {{"version": 1, "active_session_id": "a",
        "sessions": [{{"id": "a", "name": "Lane A", "session": {sa}}}, {{"id": "b", "name": "Lane B", "session": {sb}}}],
        "type_ii": {{"active_event_id": "e2", "events": [{{"id": "e1", "name": "Event 1", {a}}},
        {{"id": "e2", "name": "Event 2", {b}}}]}}}}}}"#,
        analyzer = dumps_compact(loads(&session(700.0)).unwrap().get("analyzer").unwrap()),
        sa = session(700.0),
        sb = session(1500.0),
        a = fields("a"),
        b = fields("b"),
    );
    let Json::Object(meta) = loads(&text).unwrap() else { panic!("an object") };

    let time: Vec<f64> = (0..COLS).map(|i| i as f64 * 20.0).collect();
    let freqs = [90.0, 80.0, 70.0, 60.0, 50.0, 40.0];
    let spectrum: Vec<f32> = (0..freqs.len() * COLS).map(|i| (i % 7) as f32).collect();
    let mut arrays: BTreeMap<String, Npy> = BTreeMap::new();
    for name in ["raw_data", "noise_reduced_data"] {
        arrays.insert(name.into(), Npy::from_f32(&[freqs.len(), COLS], &spectrum));
    }
    arrays.insert("freqs".into(), f64s(&freqs));
    arrays.insert("time".into(), f64s(&time));
    arrays.insert("solar_image".into(), f64s(&[1.0, 2.0]));
    let lane = |f0: f64| (0..COLS).map(|i| f0 - i as f64 * 0.5).collect::<Vec<_>>();
    for (prefix, f0) in [("", 70.0), ("ws_s0_", 70.0), ("ws_s1_", 60.0)] {
        arrays
            .insert(format!("{prefix}analysis_time_channels"), f64s(&(0..COLS).map(|i| i as f64).collect::<Vec<_>>()));
        arrays.insert(format!("{prefix}analysis_time_seconds"), f64s(&time));
        arrays.insert(format!("{prefix}analysis_freqs"), f64s(&lane(f0)));
    }
    for (prefix, shift) in [("ws_type_ii_e0_", 0.0), ("ws_type_ii_e1_", 1.0), ("ws_type_ii_", 1.0), ("type_ii_", 1.0)] {
        for (band, lane) in [("upper", [80.0, 70.0, 62.0, 56.0]), ("lower", [60.0, 52.0, 46.0, 42.0])] {
            arrays.insert(format!("{prefix}{band}_time_seconds"), f64s(&[300.0, 340.0, 380.0, 420.0]));
            arrays.insert(format!("{prefix}{band}_freqs"), f64s(&lane.map(|f| f + shift)));
        }
    }
    write_project(path, &meta, &arrays, &BTreeMap::new(), None, None).unwrap();
}

fn open(path: &std::path::Path, cache: &str) -> (Session, ProjectState) {
    let mut s = Session::new();
    let mut p = ProjectState::new(scratch(cache));
    p.open(&mut s, path).unwrap();
    s.flush_deferred();
    (s, p)
}

fn workspace(meta: &Object) -> &Json {
    meta.get("analysis_workspace").expect("the named sessions")
}

fn items<'a>(block: &'a Json, key: &str) -> &'a Vec<Json> {
    block.get(key).and_then(Json::as_array).unwrap()
}

#[test]
fn saving_keeps_every_named_session_and_event() {
    let original = scratch("original.efaproj");
    write(&original);
    let before = read_project(&original, None).unwrap();

    // Opened and saved: nothing of the workspace changes.
    let (mut s, mut p) = open(&original, "c1");
    assert!(s.analysis_summary_text().contains("Named session: Lane A (1 of 2)"), "{}", s.analysis_summary_text());
    let same = scratch("same.efaproj");
    let storage = p.storage;
    p.save(&mut s, &same, storage).unwrap();
    let saved = read_project(&same, None).unwrap();
    assert_eq!(workspace(&saved.meta), workspace(&before.meta));
    for (k, v) in before.arrays.iter().filter(|(k, _)| k.starts_with("ws_") || k.starts_with("solar")) {
        assert_eq!(saved.arrays[k].to_f64(), v.to_f64(), "{k}");
    }

    // A new fit of Lane A, a point more and new results for Event 2.
    let mut w = AnalysisWindows::default();
    let mut refit = s.analysis.clone().unwrap();
    refit.analyzer.shock_summary.initial_shock_speed_km_s = Some(820.0);
    refit.max_intensity.as_mut().unwrap().freqs[0] = 71.5;
    w.on_session_changed(&mut s, refit, Source::Analyzer, true);
    w.open_or_focus_type_ii(&mut s, None, "Segoe UI", Vec::new());
    let t2 = w.type_ii.as_mut().unwrap();
    assert!(t2.detail_html()[0].contains("From the session Lane B"), "{}", t2.detail_html()[0]);
    t2.set_add_points(true);
    t2.add_point(460.0, 52.0);
    t2.fit_both();
    t2.calculate();
    let state = t2.session_state();
    let speed = state.type_ii.results.as_ref().unwrap();
    assert!((speed.alfven_speed_km_s * speed.alfven_mach_number - 1500.0).abs() < 1e-6, "Lane B's shock speed");
    w.on_session_changed(&mut s, state, Source::TypeII, true);
    let changed = scratch("changed.efaproj");
    p.save(&mut s, &changed, storage).unwrap();

    let saved = read_project(&changed, None).unwrap();
    let (was, now) = (workspace(&before.meta), workspace(&saved.meta));
    assert_eq!(items(now, "sessions").len(), 2);
    assert_eq!(items(now, "sessions")[1], items(was, "sessions")[1], "Lane B");
    let shock =
        |v: &Json| v.get("session")?.get("analyzer")?.get("shock_summary")?.get("initial_shock_speed_km_s")?.as_f64();
    assert_eq!(shock(&items(now, "sessions")[0]), Some(820.0));
    let (was, now) = (was.get("type_ii").unwrap(), now.get("type_ii").unwrap());
    assert_eq!(items(now, "events")[0], items(was, "events")[0], "Event 1");
    let b = |v: &Json| v.get("results")?.get("magnetic_field_g")?.as_f64();
    assert!(b(&items(now, "events")[1]).is_some());
    // Lite has no Repeat Picks, but the attempts of the event it changed stay.
    assert_eq!(items(&items(now, "events")[1], "repeat_picks").len(), 1);
    assert_eq!(items(now, "events")[1].get("repeat_picks"), items(was, "events")[1].get("repeat_picks"));
    let vector = |k: &str| saved.arrays[k].to_f64().unwrap();
    // The solar part is kept beside them, without old copies of these arrays.
    assert_eq!(vector("ws_s0_analysis_freqs")[0], 71.5);
    assert_eq!(vector("ws_s1_analysis_freqs")[0], 60.0);
    assert_eq!(vector("ws_type_ii_e1_upper_freqs").len(), 5);
    assert_eq!(vector("ws_type_ii_e0_upper_freqs").len(), 4);
    assert_eq!(vector("solar_image"), [1.0, 2.0]);

    // Opened again, the same session and event are on show.
    let (s, _) = open(&changed, "c2");
    let again = s.analysis.as_ref().unwrap();
    assert_eq!(again.analyzer.shock_summary.initial_shock_speed_km_s, Some(820.0));
    assert_eq!(again.type_ii.analysis_inputs.initial_shock_speed_km_s, Some(1500.0));
    assert_eq!(again.type_ii.upper.freqs.len(), 5);

    // A project without named sessions gets none.
    let mut meta = before.meta.clone();
    meta.remove("analysis_workspace");
    let plain = scratch("plain.efaproj");
    write_project(&plain, &meta, &before.arrays, &BTreeMap::new(), None, None).unwrap();
    p.open(&mut Session::new(), &plain).unwrap();
    let (mut s, mut p) = open(&plain, "c3");
    p.save(&mut s, &plain, storage).unwrap();
    let saved = read_project(&plain, None).unwrap();
    assert!(!saved.meta.contains_key("analysis_workspace"));
    assert!(!saved.arrays.keys().any(|k| k.starts_with("ws_")));
}
