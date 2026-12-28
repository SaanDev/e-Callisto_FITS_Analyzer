//! The Spanish and German text (`src/i18n.rs`), packed from the `.ts` files;
//! on Windows also the executable's icon and version information
//! (`assets/windows/callisto-lite.rc`), as Explorer and the installer show
//! them.

use std::io::Write;
use std::path::{Path, PathBuf};

/// The text between `<name>` (or `<name ...>`) and `</name>`, and the tag's
/// attributes.
fn element<'a>(xml: &'a str, name: &str) -> Option<(&'a str, &'a str)> {
    let start = xml.find(&format!("<{name}"))? + name.len() + 1;
    let open = start + xml[start..].find('>')?;
    let attributes = &xml[start..open];
    if attributes.ends_with('/') {
        return Some(("", attributes));
    }
    let end = open + xml[open..].find(&format!("</{name}>"))?;
    Some((&xml[open + 1..end], attributes))
}

fn unescape(text: &str) -> String {
    text.replace("\r\n", "\n")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&apos;", "'")
        .replace("&amp;", "&")
}

/// Append a Qt Linguist file's finished messages: English, note and
/// translation, separated by control characters.
fn collect(path: &Path, out: &mut String) {
    let xml = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    for message in xml.split("<message>").skip(1) {
        let message = message.split("</message>").next().unwrap_or_default();
        let (Some((source, _)), Some((translation, attributes))) =
            (element(message, "source"), element(message, "translation"))
        else {
            continue;
        };
        if translation.trim().is_empty() || attributes.contains("unfinished") {
            continue;
        }
        let note = element(message, "comment").map_or("", |(note, _)| note);
        for (field, end) in [(source, '\u{1f}'), (note, '\u{1f}'), (translation, '\u{1e}')] {
            out.push_str(&unescape(field));
            out.push(end);
        }
    }
}

fn pack_translations() {
    let crate_dir = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap());
    let out_dir = PathBuf::from(std::env::var("OUT_DIR").unwrap());
    for code in ["es", "de"] {
        let mut texts = String::new();
        // Lite's own file last: a later text replaces an earlier one.
        for file in [
            crate_dir.join(format!("../../../assets/translations/app_{code}.ts")),
            crate_dir.join(format!("assets/translations/lite_{code}.ts")),
        ] {
            println!("cargo:rerun-if-changed={}", file.display());
            collect(&file, &mut texts);
        }
        let packed = std::fs::File::create(out_dir.join(format!("texts_{code}.bin"))).unwrap();
        let mut packed = flate2::write::DeflateEncoder::new(packed, flate2::Compression::best());
        packed.write_all(texts.as_bytes()).unwrap();
        packed.finish().unwrap();
    }
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    pack_translations();
    println!("cargo:rerun-if-changed=assets/windows/callisto-lite.rc");
    println!("cargo:rerun-if-changed=../../../assets/branding/icon.ico");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }
    let version = std::env::var("CARGO_PKG_VERSION").unwrap_or_default();
    let mut parts: Vec<u32> = version.split(['.', '-']).filter_map(|p| p.parse().ok()).collect();
    parts.resize(4, 0);
    let numeric = parts.iter().map(u32::to_string).collect::<Vec<_>>().join(",");
    let icon =
        std::path::Path::new(&std::env::var("CARGO_MANIFEST_DIR").unwrap()).join("../../../assets/branding/icon.ico");
    // rc takes forward slashes, which need no escaping in its string.
    let icon = icon.to_string_lossy().replace('\\', "/");
    embed_resource::compile(
        "assets/windows/callisto-lite.rc",
        [format!("VERSION_NUMERIC={numeric}"), format!("VERSION_TEXT=\"{version}\""), format!("ICON_PATH=\"{icon}\"")],
    )
    .manifest_optional()
    .unwrap();
}
