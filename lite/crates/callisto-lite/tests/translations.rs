//! Every text of the windows has a Spanish and a German translation.
//!
//! The sources are read for the text they hold (see [`TEXT_CALLS`]), so a new
//! message without a translation fails here. To add the missing ones to
//! Lite's own files, `assets/translations/lite_es.ts` and `lite_de.ts`:
//!
//! 1. Run this test with `CALLISTO_LITE_UPDATE_TRANSLATIONS=1`. It writes the
//!    texts the full app does not have, marked as unfinished, and takes out
//!    those no longer used.
//! 2. Fill them in, with the words of `docs/translation_glossary.md`, and
//!    take out `type="unfinished"`.

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use callisto_lite::core_texts::CORE_TEXTS;
use callisto_lite::i18n::{self, Language};

/// The calls whose literals are text of the windows. `text!`, `trf!` and
/// `tr_note` have it in their first one only.
const TEXT_CALLS: &[&str] = &[
    "tr",
    "mark",
    "word",
    "show_message",
    "status.show",
    ".warn",
    ".notify",
    ".notice",
    ".display_range_warning",
    ".informative",
    ".button",
    ".show_empty",
    ".clear_days",
    ".reset_progress",
    "info",
    "warning",
    "pick_folder",
    "question_box",
    "Readout::pending",
    "MessageBox::ok",
    "MessageBox::new",
    "InputDialog::text",
    "InputDialog::item",
    "ColorDialog::new",
    "Item::action",
    "Item::submenu",
    "Notice{",
    "Question{",
];
/// Calls with common names, which hold text in one file only.
const TEXT_CALLS_IN: &[(&str, &str)] =
    &[("menus.rs", "a"), ("max_window.rs", "menu"), ("sidebar.rs", "label"), ("sidebar.rs", "section_label")];
const FIRST_ONLY: &[&str] = &["text!", "trf!", "tr_note"];

/// Names that are the same in every language.
const ENGLISH: &[&str] = &["Raw FITS Percentile (5-98%)", "e-CALLISTO"];

fn crate_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

fn rust_files(dir: &Path, out: &mut Vec<PathBuf>) {
    let mut entries: Vec<_> = std::fs::read_dir(dir).unwrap().map(|e| e.unwrap().path()).collect();
    entries.sort();
    for path in entries {
        if path.is_dir() {
            rust_files(&path, out);
        } else if path.extension().is_some_and(|e| e == "rs") {
            out.push(path);
        }
    }
}

// ------------------------------------------------------- reading the sources

#[derive(Clone, Debug, PartialEq)]
enum Token {
    Name(String),
    Text(String),
    Mark(char),
}

fn unescaped(literal: &str) -> String {
    let mut out = String::new();
    let mut chars = literal.chars().peekable();
    while let Some(c) = chars.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match chars.next() {
            Some('n') => out.push('\n'),
            Some('r') => out.push('\r'),
            Some('t') => out.push('\t'),
            Some('0') => out.push('\0'),
            Some('x') => {
                let code: String = chars.by_ref().take(2).collect();
                out.push(u8::from_str_radix(&code, 16).unwrap() as char);
            }
            Some('u') => {
                let code: String = chars.by_ref().skip(1).take_while(|c| *c != '}').collect();
                out.push(char::from_u32(u32::from_str_radix(&code, 16).unwrap()).unwrap());
            }
            // The line goes on below, without its indentation.
            Some('\n') => while chars.next_if(|c| c.is_whitespace()).is_some() {},
            Some(c) => out.push(c),
            None => {}
        }
    }
    out
}

fn tokens(source: &str) -> Vec<Token> {
    let source = source.replace("\r\n", "\n");
    let s: Vec<char> = source.chars().collect();
    let at = |i: usize| s.get(i).copied().unwrap_or('\0');
    let mut out = Vec::new();
    let mut i = 0;
    while i < s.len() {
        let c = s[i];
        if c.is_whitespace() {
            i += 1;
        } else if c == '/' && at(i + 1) == '/' {
            while i < s.len() && s[i] != '\n' {
                i += 1;
            }
        } else if c == '/' && at(i + 1) == '*' {
            i += 2;
            while i < s.len() && !(s[i] == '*' && at(i + 1) == '/') {
                i += 1;
            }
            i += 2;
        } else if c == 'r' && (at(i + 1) == '"' || (at(i + 1) == '#' && matches!(at(i + 2), '"' | '#'))) {
            let hashes = s[i + 1..].iter().take_while(|c| **c == '#').count();
            let start = i + 2 + hashes;
            let mut end = start;
            while !(at(end) == '"' && (1..=hashes).all(|k| at(end + k) == '#')) {
                end += 1;
            }
            out.push(Token::Text(s[start..end].iter().collect()));
            i = end + 1 + hashes;
        } else if c == '"' {
            let start = i + 1;
            i = start;
            while s[i] != '"' {
                i += if s[i] == '\\' { 2 } else { 1 };
            }
            out.push(Token::Text(unescaped(&s[start..i].iter().collect::<String>())));
            i += 1;
        } else if c == '\'' {
            // A character, or a lifetime.
            if at(i + 1) == '\\' {
                i += 3;
                while s[i] != '\'' {
                    i += 1;
                }
                i += 1;
            } else if at(i + 2) == '\'' {
                i += 3;
            } else {
                i += 1;
            }
        } else if c.is_alphanumeric() || c == '_' {
            let start = i;
            while at(i).is_alphanumeric() || at(i) == '_' {
                i += 1;
            }
            out.push(Token::Name(s[start..i].iter().collect()));
        } else {
            out.push(Token::Mark(c));
            i += 1;
        }
    }
    out
}

/// A text in the sources: with its note, if it has one, and the names of the
/// values given with it.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
struct Found {
    text: String,
    note: Option<String>,
    file: String,
    values: Option<Vec<String>>,
}

/// An open bracket and what stands before it.
struct Open {
    call: String,
    texts: usize,
    values: Vec<String>,
    /// Where the text of a `text!` went in the list of what was found.
    found: Option<usize>,
}

/// The name before a bracket: `tr`, `text!`, `.notice`, `MessageBox::ok`,
/// `status.show`, `Notice{`; empty for a plain one.
fn call_before(before: &[Token], bracket: char) -> String {
    let name = |i: usize| match before.len().checked_sub(i).map(|k| &before[k]) {
        Some(Token::Name(n)) => Some(n.as_str()),
        _ => None,
    };
    let is = |i: usize, c: char| before.len().checked_sub(i).is_some_and(|k| before[k] == Token::Mark(c));
    if is(1, '!') {
        return name(2).map(|n| format!("{n}!")).unwrap_or_default();
    }
    let Some(last) = name(1) else { return String::new() };
    if bracket == '{' {
        return format!("{last}{{");
    }
    if is(2, ':') && is(3, ':') {
        return format!("{}::{last}", name(4).unwrap_or_default());
    }
    if is(2, '.') {
        return match name(3) {
            Some("status") => format!("status.{last}"),
            _ => format!(".{last}"),
        };
    }
    last.to_owned()
}

fn is_text_call(call: &str, file: &str) -> bool {
    let last = call.rsplit("::").next().unwrap_or(call);
    TEXT_CALLS.iter().any(|t| *t == call || (t.starts_with(|c: char| c.is_lowercase()) && *t == last))
        || (call == ".show_message")
        || TEXT_CALLS_IN.iter().any(|(f, c)| file.ends_with(f) && *c == call)
}

/// The texts of one source file.
fn texts_in(source: &str, file: &str) -> Vec<Found> {
    // The unit tests stand at the end.
    let source = source.split("#[cfg(test)]\nmod ").next().unwrap();
    let source = source.split("#[cfg(test)]\r\nmod ").next().unwrap();
    let all = tokens(source);
    let mut open: Vec<Open> = Vec::new();
    let mut found: Vec<Found> = Vec::new();
    for (i, token) in all.iter().enumerate() {
        match token {
            Token::Mark(c @ ('(' | '[' | '{')) => {
                open.push(Open { call: call_before(&all[..i], *c), texts: 0, values: Vec::new(), found: None });
            }
            Token::Mark(')' | ']' | '}') => {
                if let Some(Open { found: Some(k), values, .. }) = open.pop() {
                    found[k].values = Some(values);
                }
            }
            Token::Name(name) => {
                if let Some(o) = open.last_mut()
                    && o.found.is_some()
                    && all[i - 1] == Token::Mark(',')
                {
                    o.values.push(name.clone());
                }
            }
            Token::Text(text) => {
                // A name in a `match`, or in a comparison, is no text to show.
                let next = (all.get(i + 1), all.get(i + 2));
                let pattern = matches!(next, (Some(Token::Mark('=')), Some(Token::Mark('>' | '='))))
                    || next.0 == Some(&Token::Mark('|'))
                    || (i > 1 && all[i - 1] == Token::Mark('=') && matches!(all[i - 2], Token::Mark('=' | '!')));
                if pattern || !text.chars().any(char::is_alphabetic) {
                    continue;
                }
                // Blocks, tuples and lists belong to the call around them.
                let around = open.iter().rposition(|o| {
                    let block = o.call.ends_with('{') && !TEXT_CALLS.contains(&o.call.as_str());
                    !(o.call.is_empty() || block || o.call == "vec!")
                });
                let Some(around) = around else { continue };
                let o = &mut open[around];
                o.texts += 1;
                let last = o.call.rsplit("::").next().unwrap_or(&o.call).to_owned();
                if FIRST_ONLY.contains(&last.as_str()) {
                    if last == "tr_note" && o.texts == 2 {
                        found.last_mut().unwrap().note = Some(text.clone());
                    }
                    if o.texts > 1 {
                        continue;
                    }
                    if last != "tr_note" {
                        o.found = Some(found.len());
                    }
                } else if !is_text_call(&o.call, file) {
                    continue;
                }
                found.push(Found { text: text.clone(), note: None, file: file.to_owned(), values: None });
            }
            Token::Mark(_) => {}
        }
    }
    found
}

fn all_texts() -> Vec<Found> {
    let src = crate_dir().join("src");
    let mut files = Vec::new();
    rust_files(&src, &mut files);
    let mut out = Vec::new();
    for path in files {
        let name = path.strip_prefix(&src).unwrap().to_string_lossy().replace('\\', "/");
        // The macros' own file.
        if name != "i18n.rs" {
            out.extend(texts_in(&std::fs::read_to_string(&path).unwrap(), &name));
        }
    }
    out.extend(CORE_TEXTS.iter().map(|t| Found {
        text: (*t).to_owned(),
        note: None,
        file: "core_texts.rs".into(),
        values: None,
    }));
    out.retain(|f| !ENGLISH.contains(&f.text.as_str()));
    out
}

/// The names in braces, each as often as it stands there.
fn names(template: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut rest = template;
    while let Some(open) = rest.find('{') {
        let Some(close) = rest[open..].find('}') else { break };
        out.push(rest[open + 1..open + close].split(':').next().unwrap());
        rest = &rest[open + close + 1..];
    }
    out.sort_unstable();
    out
}

// --------------------------------------------------------- Lite's `.ts` files

/// English text and note to the translation, `None` while unfinished.
type Entries = BTreeMap<(String, String), Option<String>>;

fn ts_file(language: Language) -> PathBuf {
    crate_dir().join(format!("assets/translations/lite_{}.ts", language.code()))
}

fn read_ts(path: &Path) -> Entries {
    let unescape = |t: &str| {
        t.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"").replace("&apos;", "'").replace("&amp;", "&")
    };
    let xml = std::fs::read_to_string(path).unwrap().replace("\r\n", "\n");
    let mut out = Entries::new();
    for message in xml.split("<message>").skip(1) {
        let field = |name: &str| {
            let from = message.find(&format!("<{name}"))?;
            let start = from + message[from..].find('>')? + 1;
            let end = start + message[start..].find(&format!("</{name}>"))?;
            Some((unescape(&message[start..end]), message[from..start].contains("unfinished")))
        };
        let source = field("source").expect("a message has its source").0;
        let note = field("comment").map(|c| c.0).unwrap_or_default();
        let (translation, unfinished) = field("translation").unwrap_or_default();
        let done = !unfinished && !translation.trim().is_empty();
        let old = out.insert((source.clone(), note), done.then_some(translation));
        assert!(old.is_none(), "{} has this text twice: {source}", path.display());
    }
    out
}

fn write_ts(language: Language, entries: &Entries) {
    let escape = |t: &str| t.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;");
    let mut xml = format!(
        "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<!DOCTYPE TS>\n<TS version=\"2.1\" language=\"{}\" \
         sourcelanguage=\"en\">\n<context>\n    <name></name>\n",
        language.code()
    );
    for ((source, note), translation) in entries {
        xml.push_str(&format!("    <message>\n        <source>{}</source>\n", escape(source)));
        if !note.is_empty() {
            xml.push_str(&format!("        <comment>{}</comment>\n", escape(note)));
        }
        match translation {
            Some(t) => xml.push_str(&format!("        <translation>{}</translation>\n", escape(t))),
            None => xml.push_str("        <translation type=\"unfinished\"></translation>\n"),
        }
        xml.push_str("    </message>\n");
    }
    xml.push_str("</context>\n</TS>\n");
    std::fs::write(ts_file(language), xml).unwrap();
}

// ------------------------------------------------------------------- tests

#[test]
fn reads_the_texts_of_a_source() {
    let source = r##"
        // tr("A comment")
        fn f<'a>(x: &'a str) {
            let c = '"';
            self.notice(NoticeKind::Warning, "No File", text!("Could not read {name}: {error}", name, error = word(e)));
            let t = tr(if x == "a" { "Yes" } else { "No" });
            match x { "b" => mark("Match"), _ => r#"raw"# };
            Id::new("an id");
            items(vec![("open", mark("Open\u{2026}")), ("x", "not text")]);
            tr_note("Open", "a menu");
            w.status.show("Ready", 0);
            format!("not {x}");
        }
        #[cfg(test)]
        mod tests { fn g() { tr("In a test"); } }
    "##
    .replace("        #[cfg(test)]\n        mod", "#[cfg(test)]\nmod");
    let found = texts_in(&source, "x.rs");
    let texts: Vec<&str> = found.iter().map(|f| f.text.as_str()).collect();
    assert_eq!(
        texts,
        ["No File", "Could not read {name}: {error}", "Yes", "No", "Match", "Open\u{2026}", "Open", "Ready"]
    );
    assert_eq!(found[1].values, Some(vec!["name".to_owned(), "error".to_owned()]));
    assert_eq!(found[6].note.as_deref(), Some("a menu"));
}

#[test]
fn every_text_is_translated() {
    let texts = all_texts();
    assert!(texts.len() > 1000, "only {} texts found", texts.len());
    let used: BTreeSet<(String, String)> =
        texts.iter().map(|f| (f.text.clone(), f.note.clone().unwrap_or_default())).collect();
    let update = std::env::var("CALLISTO_LITE_UPDATE_TRANSLATIONS").is_ok_and(|v| v == "1");
    let mut wrong = Vec::new();
    for language in Language::TRANSLATED {
        let own = read_ts(&ts_file(language));
        let missing: BTreeMap<_, &str> = texts
            .iter()
            .filter(|f| i18n::translation(language, &f.text, f.note.as_deref()).is_none())
            .map(|f| ((f.text.clone(), f.note.clone().unwrap_or_default()), f.file.as_str()))
            .collect();
        if update {
            let mut entries: Entries = own.into_iter().filter(|(k, _)| used.contains(k)).collect();
            for key in missing.keys() {
                entries.entry(key.clone()).or_insert(None);
            }
            write_ts(language, &entries);
            println!("{}: {} texts, {} to translate", language.code(), entries.len(), missing.len());
            continue;
        }
        wrong.extend(
            missing.iter().map(|((t, _), file)| format!("{} {file}: no translation of {t:?}", language.code())),
        );
        wrong.extend(
            own.keys()
                .filter(|k| !used.contains(*k))
                .map(|k| format!("{}: no longer used: {:?}", language.code(), k.0)),
        );
    }
    assert!(wrong.is_empty(), "{} texts:\n{}", wrong.len(), wrong.join("\n"));
}

/// A name that a translation got wrong would show as `{nmae}`.
#[test]
fn translations_have_the_values_of_the_english_text() {
    let mut wrong = Vec::new();
    for f in all_texts() {
        let expected: BTreeSet<&str> = names(&f.text).into_iter().collect();
        if let Some(values) = &f.values {
            let given: BTreeSet<&str> = values.iter().map(String::as_str).collect();
            if given != expected {
                wrong.push(format!("{}: {:?} is given {given:?}", f.file, f.text));
            }
        }
        for language in Language::TRANSLATED {
            let Some(t) = i18n::translation(language, &f.text, f.note.as_deref()) else { continue };
            let has: BTreeSet<&str> = names(t).into_iter().collect();
            if has != expected {
                wrong.push(format!("{} {:?} has {has:?}, not {expected:?}", language.code(), f.text));
            }
        }
    }
    assert!(wrong.is_empty(), "{}", wrong.join("\n"));
}

/// The core's messages are matched by their wording, so they must be those
/// the core has.
#[test]
fn core_texts_are_those_of_the_core() {
    // The core puts these together from the parts given with them.
    const NO_HEIGHT: &str = "part of the interval has no height in this density model";
    const NO_RATIO: &str = "part of the interval has no valid compression ratio";
    const BANDS: &str = "Pick at least two points on the {} band.";
    const PART: &str = "{label}: {} ({} of {})";
    const LEFT_OUT: &str = "B versus R leaves out samples: {}.";
    const FOCUS: &str = "Focus {} \u{2014} {} {} ({})";
    const MODE: &str = "Combining files ({} mode)...";
    let composed: BTreeMap<&str, &[&str]> = BTreeMap::from([
        ("Fit: {equation}", ["Fit: f(x) = {} * {}^-{}"].as_slice()),
        ("Named session: {name} ({index} of {count})", &["Named session", PART]),
        ("Band-splitting event: {name} ({index} of {count})", &["Band-splitting event", PART]),
        ("The others are kept as saved.", &["{}\nThe others are kept as saved."]),
        (
            "B versus R leaves out samples: part of the interval has no height in this density model and part of the \
             interval has no valid compression ratio.",
            &[LEFT_OUT, NO_HEIGHT, " and ", NO_RATIO],
        ),
        (
            "B versus R leaves out samples: part of the interval has no height in this density model.",
            &[LEFT_OUT, NO_HEIGHT],
        ),
        ("B versus R leaves out samples: part of the interval has no valid compression ratio.", &[LEFT_OUT, NO_RATIO]),
        ("Upper band: {reason}", &["Upper", "{title} band: {e}"]),
        ("Lower band: {reason}", &["Lower", "{title} band: {e}"]),
        ("Pick at least two points on the upper and the lower band.", &[BANDS, "upper", " and the ", "lower"]),
        ("Pick at least two points on the upper band.", &[BANDS, "upper"]),
        ("Pick at least two points on the lower band.", &[BANDS, "lower"]),
        ("Focus {focus_code} \u{2014} {count} file ({span})", &[FOCUS, "file"]),
        ("Focus {focus_code} \u{2014} {count} files ({span})", &[FOCUS, "files"]),
        ("{files}  \u{2014}  {notes} (use Import for full control)", &["  \u{2014}  {} (use Import for full control)"]),
        (
            "frequency gap filled ({gap_fill}); overlap resolved ({overlap_policy})",
            &["frequency gap filled ({})", "; ", "overlap resolved ({})"],
        ),
        ("Combining files (time mode)...", &[MODE, "time"]),
        ("Combining files (frequency mode)...", &[MODE, "frequency"]),
        ("Combining files (time + frequency mode)...", &[MODE, "time + frequency"]),
        (
            "Non-consecutive observation timestamps: {first} to {second} is {seconds} seconds; expected {range} \
             seconds.",
            &["Non-consecutive observation timestamps: {} to {} is {} seconds; expected {}-{} seconds."],
        ),
        ("No {station} data after {time} in the {server} archive.", &["No {} data {} {} in the {} archive.", "after"]),
        (
            "No {station} data before {time} in the {server} archive.",
            &["No {} data {} {} in the {} archive.", "before"],
        ),
        ("No consecutive {station} observation after {time}.", &["No consecutive {} observation {} {}.", "after"]),
        ("No consecutive {station} observation before {time}.", &["No consecutive {} observation {} {}.", "before"]),
    ]);
    let src = crate_dir().join("../callisto-core/src");
    let mut files = Vec::new();
    rust_files(&src, &mut files);
    // `{…}` stands for any value, whatever its name.
    let plain = |t: &str| {
        let mut out = String::new();
        let mut depth = 0;
        for c in t.chars() {
            match c {
                '{' => depth += 1,
                '}' => {
                    depth -= 1;
                    out.push_str("{}");
                }
                c if depth == 0 => out.push(c),
                _ => {}
            }
        }
        out
    };
    let mut said = BTreeSet::new();
    for path in files {
        for token in tokens(&std::fs::read_to_string(&path).unwrap()) {
            if let Token::Text(t) = token {
                said.insert(plain(&t));
            }
        }
    }
    let gone: Vec<&&str> = CORE_TEXTS
        .iter()
        .filter(|t| match composed.get(**t) {
            Some(parts) => !parts.iter().all(|p| said.contains(&plain(p))),
            None => !said.contains(&plain(t)),
        })
        .collect();
    assert!(gone.is_empty(), "{} not in the core:\n{gone:#?}", gone.len());
}
