//! The language of the windows.
//!
//! English text is written in the code. The Spanish and German text comes
//! from the full app's `assets/translations/app_<code>.ts`, and what only
//! Lite says from `crates/callisto-lite/assets/translations/lite_<code>.ts`,
//! which wins; `build.rs` packs both. To add text or check it, see
//! `tests/translations.rs`.
//!
//! The windows are drawn anew for every frame, so another language shows at
//! once if text is translated where it is drawn, and never before:
//!
//! * [`tr`] and [`trf!`] give the text to draw now, in the active language.
//! * Text that is kept (a status message, a notice, a dialog's label) stays
//!   English. Make it with a plain literal, or with [`text!`] when it has
//!   values in it, and pass it through [`shown`] where it is drawn.
//! * [`mark`] notes text in a table, for [`tr`] or [`shown`] later.
//!
//! Never compare, save or log translated text. Plot titles, axis labels,
//! saved files, reports and logs stay in English.

use std::borrow::Cow;
use std::collections::{HashMap, VecDeque};
use std::io::Read;
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::{Arc, LazyLock, Mutex, MutexGuard, OnceLock};

use crate::core_texts;

/// Overrides the saved choice, for tests and screen captures.
pub const LANGUAGE_VARIABLE: &str = "CALLISTO_LITE_LANGUAGE";

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub enum Language {
    #[default]
    English,
    Spanish,
    German,
}

impl Language {
    pub const ALL: [Language; 3] = [Language::English, Language::Spanish, Language::German];
    /// The languages with a table.
    pub const TRANSLATED: [Language; 2] = [Language::Spanish, Language::German];

    pub fn code(self) -> &'static str {
        match self {
            Language::English => "en",
            Language::Spanish => "es",
            Language::German => "de",
        }
    }

    /// The language's own name, so that it can be found from any language.
    /// "beta" goes once a fluent speaker has checked the translation.
    pub fn name(self) -> &'static str {
        match self {
            Language::English => "English",
            Language::Spanish => "Español (beta)",
            Language::German => "Deutsch (beta)",
        }
    }

    /// The language of a saved code; English for anything unknown.
    pub fn from_code(code: &str) -> Self {
        let code = code.trim();
        Self::ALL.into_iter().find(|l| l.code().eq_ignore_ascii_case(code)).unwrap_or_default()
    }

    /// The language [`LANGUAGE_VARIABLE`] asks for.
    pub fn from_env() -> Option<Self> {
        let code = std::env::var(LANGUAGE_VARIABLE).ok()?;
        (!code.trim().is_empty()).then(|| Self::from_code(&code))
    }
}

static ACTIVE: AtomicU8 = AtomicU8::new(0);

pub fn active() -> Language {
    Language::ALL[ACTIVE.load(Ordering::Relaxed) as usize]
}

/// Change the language of every window from the next frame on.
pub fn set_active(language: Language) {
    ACTIVE.store(language as u8, Ordering::Relaxed);
}

// ------------------------------------------------------------------ tables

/// One language's text by its English text, alone or with a note.
#[derive(Default)]
struct Table {
    plain: HashMap<&'static str, &'static str>,
    noted: HashMap<(&'static str, &'static str), &'static str>,
}

impl Table {
    /// The records `build.rs` packed: English, note and translation.
    fn unpack(packed: &[u8]) -> Self {
        let mut text = String::new();
        flate2::read::DeflateDecoder::new(packed).read_to_string(&mut text).expect("the packed translations are valid");
        // Kept for as long as the app runs, like the text in the code.
        let text: &'static str = Box::leak(text.into_boxed_str());
        let mut table = Table::default();
        for record in text.split_terminator('\u{1e}') {
            let mut fields = record.split('\u{1f}');
            let (Some(source), Some(note), Some(translation)) = (fields.next(), fields.next(), fields.next()) else {
                continue;
            };
            if note.is_empty() {
                table.plain.insert(source, translation);
            } else {
                table.noted.insert((source, note), translation);
            }
        }
        table
    }
}

fn table(language: Language) -> Option<&'static Table> {
    static SPANISH: OnceLock<Table> = OnceLock::new();
    static GERMAN: OnceLock<Table> = OnceLock::new();
    match language {
        Language::English => None,
        Language::Spanish => {
            Some(SPANISH.get_or_init(|| Table::unpack(include_bytes!(concat!(env!("OUT_DIR"), "/texts_es.bin")))))
        }
        Language::German => {
            Some(GERMAN.get_or_init(|| Table::unpack(include_bytes!(concat!(env!("OUT_DIR"), "/texts_de.bin")))))
        }
    }
}

/// The translation of `text`, if there is one.
pub fn translation(language: Language, text: &str, note: Option<&str>) -> Option<&'static str> {
    let table = table(language)?;
    match note {
        None => table.plain.get(text).copied(),
        Some(note) => {
            let noted: &HashMap<(&str, &str), &'static str> = &table.noted;
            noted.get(&(text, note)).copied()
        }
    }
}

/// Every English text with its translation, for the tests.
pub fn translations(language: Language) -> impl Iterator<Item = (&'static str, &'static str)> {
    let noted = table(language).into_iter().flat_map(|t| t.noted.iter().map(|((text, _), t)| (*text, *t)));
    table(language).into_iter().flat_map(|t| t.plain.iter().map(|(text, t)| (*text, *t))).chain(noted)
}

// -------------------------------------------------------------- text to draw

/// `text` in the active language.
pub fn tr(text: &'static str) -> &'static str {
    translation(active(), text, None).unwrap_or(text)
}

/// [`tr`] for an English word with two meanings that need different
/// translations; `note` tells which one is meant.
pub fn tr_note(text: &'static str, note: &'static str) -> &'static str {
    translation(active(), text, Some(note)).unwrap_or(text)
}

/// Note `text` for translation; it is translated where it is drawn.
pub const fn mark(text: &'static str) -> &'static str {
    text
}

/// Kept English text in the active language: a literal, a message made with
/// [`text!`] or [`joined`], or one of the core's. Other text, such as a file
/// name, comes back as it is.
pub fn shown(text: &str) -> Cow<'_, str> {
    shown_in(active(), text)
}

fn shown_in(language: Language, text: &str) -> Cow<'_, str> {
    if language == Language::English || text.is_empty() {
        return Cow::Borrowed(text);
    }
    if let Some(translated) = translation(language, text, None) {
        return Cow::Borrowed(translated);
    }
    // Taken out first: a message can hold others, which look here again.
    let origin = origins().by_text.get(text).cloned();
    if let Some(origin) = origin {
        return Cow::Owned(origin.text(language));
    }
    match core_texts::matched(text) {
        Some((template, values)) => {
            let template = translation(language, template, None).unwrap_or(template);
            Cow::Owned(fill(template, &values, language))
        }
        // A summary has a message on each line.
        None if text.contains('\n') => {
            Cow::Owned(text.split('\n').map(|line| shown_in(language, line)).collect::<Vec<_>>().join("\n"))
        }
        None => Cow::Borrowed(text),
    }
}

// -------------------------------------------------------- text with values

/// A value inside a message.
#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    /// Shown as it is: a number, a file name.
    Plain(String),
    /// Text of the app itself, which follows the language ([`word`]).
    Text(String),
}

impl Value {
    fn text(&self, language: Language) -> Cow<'_, str> {
        match self {
            Value::Plain(s) => Cow::Borrowed(s),
            Value::Text(s) => shown_in(language, s),
        }
    }
}

/// A value that is text of the app itself: a method's name, another message.
pub fn word(text: impl Into<String>) -> Value {
    Value::Text(text.into())
}

/// What [`text!`] and [`trf!`] take as values. Names and numbers stay as they
/// are; only a [`word`] is translated.
pub trait ToValue {
    fn to_value(&self) -> Value;
}

impl ToValue for Value {
    fn to_value(&self) -> Value {
        self.clone()
    }
}

impl<T: ToValue + ?Sized> ToValue for &T {
    fn to_value(&self) -> Value {
        (**self).to_value()
    }
}

macro_rules! plain_values {
    ($($t:ty),+) => {
        $(impl ToValue for $t {
            fn to_value(&self) -> Value {
                Value::Plain(self.to_string())
            }
        })+
    };
}
plain_values!(str, String, Cow<'_, str>, char, i32, i64, u8, u16, u32, u64, usize, f32, f64);

/// `template` with its `{name}`s replaced. A format after the name, as in
/// `{low:.3f}`, belongs to the full app, which shares the text; here the
/// values come formatted.
fn fill(template: &str, values: &[(&str, Value)], language: Language) -> String {
    let mut out = String::with_capacity(template.len() + 32);
    let mut rest = template;
    while let Some(open) = rest.find('{') {
        let Some(close) = rest[open..].find('}').map(|i| open + i) else { break };
        out.push_str(&rest[..open]);
        let field = &rest[open + 1..close];
        let name = field.split(':').next().unwrap_or(field);
        match values.iter().find(|(n, _)| *n == name) {
            Some((_, value)) => out.push_str(&value.text(language)),
            None => {
                debug_assert!(false, "no value for {{{name}}} in {template:?}");
                out.push_str(&rest[open..=close]);
            }
        }
        rest = &rest[close + 1..];
    }
    out.push_str(rest);
    out
}

/// What a kept message was made from.
#[derive(Debug)]
enum Origin {
    Filled { template: &'static str, values: Vec<(&'static str, Value)> },
    Joined { separator: &'static str, parts: Vec<Value> },
}

impl Origin {
    fn text(&self, language: Language) -> String {
        match self {
            Origin::Filled { template, values } => {
                fill(translation(language, template, None).unwrap_or(template), values, language)
            }
            Origin::Joined { separator, parts } => {
                parts.iter().map(|p| p.text(language)).collect::<Vec<_>>().join(separator)
            }
        }
    }

    /// Whether `text` is one of the parts, with nothing around it.
    fn is_only(&self, text: &str) -> bool {
        let is_text = |v: &Value| matches!(v, Value::Text(s) if s == text);
        match self {
            Origin::Filled { values, .. } => values.iter().any(|(_, v)| is_text(v)),
            Origin::Joined { parts, .. } => parts.iter().any(is_text),
        }
    }

    /// Messages of one kind share this.
    fn kind(&self) -> &'static str {
        match self {
            Origin::Filled { template, .. } => template,
            Origin::Joined { separator, .. } => separator,
        }
    }
}

/// How many messages of one kind are remembered. A message is made again and
/// again with other numbers; the older ones are no longer on the screen.
const KEPT_PER_KIND: usize = 300;

#[derive(Default)]
struct Origins {
    by_text: HashMap<String, Arc<Origin>>,
    recent: HashMap<&'static str, VecDeque<String>>,
}

fn origins() -> MutexGuard<'static, Origins> {
    static ORIGINS: LazyLock<Mutex<Origins>> = LazyLock::new(Default::default);
    ORIGINS.lock().unwrap_or_else(|e| e.into_inner())
}

/// The English text of `origin`, remembered for [`shown`].
fn remember(origin: Origin) -> String {
    let text = origin.text(Language::English);
    // One part alone is known by itself; remembered here, it would be made
    // from itself without end.
    if origin.is_only(&text) {
        return text;
    }
    let kind = origin.kind();
    let mut all = origins();
    if all.by_text.insert(text.clone(), Arc::new(origin)).is_none() {
        let recent = all.recent.entry(kind).or_default();
        recent.push_back(text.clone());
        if recent.len() > KEPT_PER_KIND
            && let Some(old) = recent.pop_front()
        {
            all.by_text.remove(&old);
        }
    }
    text
}

/// See [`text!`].
pub fn message(template: &'static str, values: Vec<(&'static str, Value)>) -> String {
    remember(Origin::Filled { template, values })
}

/// See [`trf!`].
pub fn filled(template: &'static str, values: &[(&'static str, Value)]) -> String {
    fill(tr(template), values, active())
}

/// Texts of the app put together, in English; [`shown`] translates each part.
pub fn joined(separator: &'static str, parts: impl IntoIterator<Item = impl ToValue>) -> String {
    let parts = parts
        .into_iter()
        .map(|p| match p.to_value() {
            Value::Plain(s) | Value::Text(s) => Value::Text(s),
        })
        .collect();
    remember(Origin::Joined { separator, parts })
}

/// A message with values that is kept, in English: `text!("Loaded {count}
/// files", count = n)`. Draw it with [`shown`].
macro_rules! text {
    ($template:literal, $($name:ident $(= $value:expr)?),+ $(,)?) => {
        $crate::i18n::message($template, vec![$((stringify!($name), $crate::i18n::value!($name $(, $value)?))),+])
    };
}

/// A message with values to draw now, in the active language.
macro_rules! trf {
    ($template:literal, $($name:ident $(= $value:expr)?),+ $(,)?) => {
        $crate::i18n::filled($template, &[$((stringify!($name), $crate::i18n::value!($name $(, $value)?))),+])
    };
}

macro_rules! value {
    ($name:ident) => {
        $crate::i18n::ToValue::to_value(&$name)
    };
    ($name:ident, $value:expr) => {
        $crate::i18n::ToValue::to_value(&$value)
    };
}

pub(crate) use {text, trf, value};

#[cfg(test)]
mod tests {
    use super::*;

    const DE: Language = Language::German;

    fn found(count: usize) -> String {
        text!("Found {count} matching FITS file(s) on {server}.", count, server = "e-CALLISTO")
    }

    /// The German of [`found`], from the table.
    fn found_in_german(count: usize) -> String {
        translation(DE, "Found {count} matching FITS file(s) on {server}.", None)
            .unwrap()
            .replace("{count}", &count.to_string())
            .replace("{server}", "e-CALLISTO")
    }

    #[test]
    fn kept_messages_follow_the_language() {
        let kept = found(3);
        assert_eq!(kept, "Found 3 matching FITS file(s) on e-CALLISTO.");
        assert_eq!(shown_in(Language::English, &kept), kept);
        assert_eq!(shown_in(DE, &kept), found_in_german(3));
        assert_ne!(found_in_german(3), kept);
        // A name nobody knows stays as it is.
        assert_eq!(shown_in(DE, "BIR_20240102_000000_01.fit.gz"), "BIR_20240102_000000_01.fit.gz");
    }

    #[test]
    fn joined_messages_are_translated_part_by_part() {
        let two = joined(" ", [found(4), text!("{count} failed.", count = 2)]);
        let failed = translation(DE, "{count} failed.", None).unwrap().replace("{count}", "2");
        assert_eq!(shown_in(DE, &two), format!("{} {failed}", found_in_german(4)));
    }

    #[test]
    fn a_message_alone_is_not_made_from_itself() {
        // One status line, joined with nothing.
        let one = joined(" ", [found(5)]);
        assert_eq!(one, found(5));
        assert_eq!(shown_in(DE, &one), found_in_german(5));
        // Nor with nothing around it but empty text.
        let padded = joined("", [found(6), String::new()]);
        assert_eq!(shown_in(DE, &padded), found_in_german(6));
        // A name joined alone is no message at all.
        let name = joined("; ", ["BIR".to_owned()]);
        assert_eq!(shown_in(DE, &name), "BIR");
    }

    #[test]
    fn only_the_latest_messages_of_a_kind_are_kept() {
        // A kind of its own: the other tests share the messages kept.
        let first = text!("Step {count}", count = 1_000_000);
        for n in 0..=KEPT_PER_KIND {
            text!("Step {count}", count = 2_000_000 + n);
        }
        let all = origins();
        assert!(!all.by_text.contains_key(&first));
        assert!(all.recent["Step {count}"].len() <= KEPT_PER_KIND);
    }
}
