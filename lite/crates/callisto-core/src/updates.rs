//! About → Check for Updates (`update_checker.py`, `UpdateDownloadWorker`):
//! the newest stable GitHub release for this platform, and its installer
//! downloaded.
//!
//! From 3.2.0 one tag per release (`v3.3.1`, pre-releases `v3.4.0-beta`) carries the
//! full app's installers and Lite's, Lite's marked `lite` in the file name.
//! Up to 3.3.0 that was `e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe`,
//! `e-callisto-fits-analyzer_3.3.0-lite_amd64.deb` and
//! `e-callisto-fits-analyzer_3.3.0-lite_macOS_arm64.dmg`; later releases put
//! `lite` after the version (`…v3.3.1_Setup_lite.exe`, `…3.3.1_lite_amd64.deb`,
//! `…3.3.1_macOS_lite_arm64.dmg`), so the full app's installers sort first:
//! GitHub lists assets by name, and old update checks take the first one
//! (`installer_name` in `update_checker.py`). Lite takes only its own
//! installers, and only releases that have one for this platform; the full
//! app skips them. Lite's version is the release's with `-lite` (3.3.1-lite).
//!
//! From 3.3.0 Windows and Linux also have arm64 installers, named for their
//! CPU (`…3.3.1_Setup_lite_arm64.exe`, `…3.3.1_lite_arm64.deb`; a name
//! without one is x64). There each build takes only installers for its own
//! CPU ([`Arch::current`]), as `update_checker.py` does; macOS has one DMG.
//! A CPU this cannot name takes the x64 installer.
//!
//! From 3.4.0 Linux also has an .rpm and an AppImage of each app, named as the
//! .deb with their own extension (`…3.4.0_lite_amd64.rpm`,
//! `…3.4.0_lite_arm64.AppImage`). Each install takes its own type again
//! ([`Package::current`]), as `linux_package_format` in `update_checker.py`.

use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;

use anyhow::{Context, Result, bail};
use serde_json::Value;

pub const GITHUB_REPO: &str = "SaanDev/e-Callisto_FITS_Analyzer";

fn releases_url() -> String {
    format!("https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=50")
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Platform {
    Windows,
    MacOs,
    Linux,
    Unknown,
}

impl Platform {
    /// `_platform_family()` for the running system.
    pub fn current() -> Self {
        match std::env::consts::OS {
            "windows" => Platform::Windows,
            "macos" => Platform::MacOs,
            "linux" => Platform::Linux,
            _ => Platform::Unknown,
        }
    }

    /// `_asset_extension_priority`: an RPM system cannot install a .deb, nor
    /// the reverse; the AppImage runs on both.
    fn extensions(self, package: Package) -> &'static [&'static str] {
        match (self, package) {
            (Platform::Windows, _) => &[".exe", ".msi", ".zip"],
            (Platform::MacOs, _) => &[".dmg", ".pkg", ".zip"],
            (Platform::Linux, Package::Rpm) => &[".rpm", ".appimage"],
            (Platform::Linux, Package::AppImage) => &[".appimage"],
            (Platform::Linux, Package::Deb) => &[".deb", ".appimage", ".tar.gz", ".zip"],
            (Platform::Unknown, _) => &[".exe", ".dmg", ".deb", ".appimage", ".pkg", ".zip", ".tar.gz"],
        }
    }

    /// Installers built per CPU (`_ARCH_AWARE_PLATFORMS`).
    fn by_arch(self) -> bool {
        matches!(self, Platform::Windows | Platform::Linux)
    }
}

/// How Lite was installed on Linux (`PACKAGE_DEB`, `PACKAGE_RPM`,
/// `PACKAGE_APPIMAGE`); the .deb everywhere else.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Package {
    Deb,
    Rpm,
    AppImage,
}

impl Package {
    /// `linux_package_format()`: an AppImage's runtime sets `APPIMAGE`; the
    /// .rpm puts `package-format` in `/usr/share/e-callisto-fits-analyzer-lite`
    /// (lite/packaging/linux/build_rpm_appimage_linux.sh). Anything else is
    /// the .deb.
    pub fn current() -> Self {
        if std::env::var_os("APPIMAGE").is_some_and(|v| !v.is_empty()) {
            return Package::AppImage;
        }
        let marker = std::env::current_exe()
            .ok()
            .and_then(|exe| exe.parent().and_then(Path::parent).map(Path::to_path_buf))
            .map(|prefix| prefix.join("share").join("e-callisto-fits-analyzer-lite").join("package-format"));
        match marker.and_then(|m| std::fs::read_to_string(m).ok()) {
            Some(text) => Package::from_name(&text),
            None => Package::Deb,
        }
    }

    /// The type a `package-format` file names; the .deb for anything else.
    pub fn from_name(text: &str) -> Self {
        match text.trim().to_ascii_lowercase().as_str() {
            "rpm" => Package::Rpm,
            "appimage" => Package::AppImage,
            _ => Package::Deb,
        }
    }

    fn extension(self) -> &'static str {
        match self {
            Package::Deb => ".deb",
            Package::Rpm => ".rpm",
            Package::AppImage => ".AppImage",
        }
    }
}

/// A CPU (`ARCH_X64`, `ARCH_ARM64`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Arch {
    X64,
    Arm64,
    Unknown,
}

impl Arch {
    /// `current_arch()`: the CPU this build is for, which an x64 build keeps
    /// when emulated on Windows on ARM.
    pub fn current() -> Self {
        match std::env::consts::ARCH {
            "x86_64" => Arch::X64,
            "aarch64" => Arch::Arm64,
            _ => Arch::Unknown,
        }
    }

    /// `asset_arch`: the CPU an installer is for, from its name; x64 when
    /// it names none, as every installer before 3.3.0.
    pub fn of_asset(name: &str) -> Self {
        let n = name.to_lowercase();
        if n.split(|c: char| !c.is_ascii_alphanumeric()).any(|w| w == "arm64" || w == "aarch64") {
            Arch::Arm64
        } else {
            Arch::X64
        }
    }
}

/// `UpdateCheckResult`.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct UpdateCheck {
    pub update_available: bool,
    pub current_version: String,
    pub latest_version: String,
    pub release_name: String,
    pub release_url: String,
    pub download_url: String,
    pub published_at: String,
    pub notes: String,
    /// The installer's file name; empty when the release has none.
    pub asset_name: String,
    /// The SHA-256 GitHub lists for it; empty when it lists none.
    pub asset_sha256: String,
}

/// `_extract_version_text`: the first dotted number, `v` prefixes dropped.
pub fn version_text(raw: &str) -> Option<String> {
    let text = raw.trim().trim_start_matches(['v', 'V']);
    let start = text.find(|c: char| c.is_ascii_digit())?;
    let rest = &text[start..];
    let mut end = 0;
    let bytes = rest.as_bytes();
    while end < bytes.len() {
        let digit = bytes[end].is_ascii_digit();
        let dot = bytes[end] == b'.' && bytes.get(end + 1).is_some_and(u8::is_ascii_digit);
        if !(digit || dot) {
            break;
        }
        end += 1;
    }
    Some(rest[..end].to_owned())
}

/// `normalize_version`.
pub fn normalize_version(v: &str) -> Vec<u64> {
    version_text(v).map(|t| t.split('.').filter_map(|p| p.parse().ok()).collect()).unwrap_or_default()
}

/// `_is_prerelease_version`: a pre-release label straight after the number.
fn is_prerelease(v: &str) -> bool {
    let text = v.trim().trim_start_matches(['v', 'V']);
    let Some(num) = version_text(text) else { return false };
    let Some(pos) = text.find(&num) else { return false };
    let after = text[pos + num.len()..].to_lowercase();
    let mut s = after.as_str();
    // `(?:[-_.\s]?(?:alpha|beta|preview|pre|rc|dev)|[-_.]?[ab])\d*(?![a-z])`
    let word = |s: &str| -> Option<usize> {
        ["alpha", "beta", "preview", "pre", "rc", "dev"].iter().find(|w| s.starts_with(**w)).map(|w| w.len())
    };
    // `\d*(?![a-z])` backtracks: only a letter straight after the label fails.
    let tail_ok = |s: &str| !s.starts_with(|c: char| c.is_ascii_lowercase());
    let sep = s.starts_with(['-', '_', '.', ' ', '\t']);
    let body = if sep { &s[1..] } else { s };
    if let Some(n) = word(body)
        && tail_ok(&body[n..])
    {
        return true;
    }
    if s.starts_with(['-', '_', '.']) {
        s = &s[1..];
    }
    s.starts_with(['a', 'b']) && tail_ok(&s[1..])
}

/// `is_newer_version`.
pub fn is_newer_version(current: &str, latest: &str) -> bool {
    let (mut c, mut l) = (normalize_version(current), normalize_version(latest));
    if c.is_empty() || l.is_empty() {
        return false;
    }
    let n = c.len().max(l.len());
    c.resize(n, 0);
    l.resize(n, 0);
    if l != c {
        return l > c;
    }
    // Same numbers: a pre-release is older than its final release.
    is_prerelease(current) && !is_prerelease(latest)
}

fn s(v: &Value, k: &str) -> String {
    v.get(k).and_then(Value::as_str).unwrap_or("").trim().to_owned()
}

/// The suffix Lite's version and installer names carry.
pub const LITE_SUFFIX: &str = "-lite";

/// An installer of Lite: `lite` set off in its name (`…3.2.0-lite_Setup.exe`,
/// `…3.3.1_Setup_lite.exe`).
pub fn is_lite_asset(name: &str) -> bool {
    let n = name.to_lowercase();
    let b = n.as_bytes();
    let sep = |c: u8| matches!(c, b'-' | b'_' | b'.');
    n.match_indices("lite").any(|(i, _)| i > 0 && sep(b[i - 1]) && b.get(i + 4).is_some_and(|&c| sep(c)))
}

/// `select_download_url`: the platform's preferred installer, of Lite's; on
/// Windows and Linux only one for `arch` (x64 for a CPU this cannot name,
/// never whichever installer GitHub happens to list first).
pub fn select_download_url(assets: &[Value], platform: Platform, arch: Arch) -> Option<String> {
    select_download_url_for(assets, platform, arch, Package::Deb)
}

/// `asset_sha256`: what GitHub lists for a release file (`"digest": "sha256:..."`).
fn asset_sha256(asset: &Value) -> String {
    let digest = s(asset, "digest").to_lowercase();
    match digest.strip_prefix("sha256:") {
        Some(hash) if hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit()) => hash.to_owned(),
        _ => String::new(),
    }
}

/// [`select_download_url`] for an install of `package` (on Linux).
pub fn select_download_url_for(assets: &[Value], platform: Platform, arch: Arch, package: Package) -> Option<String> {
    select_asset(assets, platform, arch, package).map(|a| s(a, "browser_download_url"))
}

/// `select_asset`: the release file behind [`select_download_url_for`].
fn select_asset(assets: &[Value], platform: Platform, arch: Arch, package: Package) -> Option<&Value> {
    let arch = if arch == Arch::Unknown { Arch::X64 } else { arch };
    let by_arch = platform.by_arch();
    let named: Vec<(String, &Value)> = assets
        .iter()
        .map(|a| (s(a, "name").to_lowercase(), a))
        .filter(|(n, a)| !n.is_empty() && !s(a, "browser_download_url").is_empty() && is_lite_asset(n))
        .filter(|(n, _)| !by_arch || Arch::of_asset(n) == arch)
        .collect();
    for ext in platform.extensions(package) {
        if let Some((_, asset)) = named.iter().find(|(n, _)| n.ends_with(ext)) {
            return Some(asset);
        }
    }
    if platform != Platform::Unknown {
        return None;
    }
    named.first().map(|(_, asset)| *asset)
}

/// `_is_stable_release`: neither a draft nor a pre-release, with a version.
fn is_stable(r: &Value) -> bool {
    if r.get("draft").and_then(Value::as_bool).unwrap_or(false)
        || r.get("prerelease").and_then(Value::as_bool).unwrap_or(false)
    {
        return false;
    }
    release_version(r).is_some()
}

/// A release's version: from its tag (`v3.2.0`, `v3.1.1(Windows)`), else its name.
fn release_version(r: &Value) -> Option<String> {
    version_text(&s(r, "tag_name")).or_else(|| version_text(&s(r, "name")))
}

/// `_explicit_platform_markers`.
fn platform_markers(text: &str) -> Vec<Platform> {
    let words: Vec<&str> = text.split(|c: char| !c.is_ascii_alphanumeric()).filter(|w| !w.is_empty()).collect();
    let has = |w: &str| words.contains(&w);
    let mut m = Vec::new();
    if has("windows") {
        m.push(Platform::Windows);
    }
    if has("macos") || has("darwin") || has("osx") || words.windows(2).any(|p| p == ["mac", "os"]) {
        m.push(Platform::MacOs);
    }
    if has("linux") || has("ubuntu") || has("debian") {
        m.push(Platform::Linux);
    }
    m
}

/// `_release_platform_score`.
fn platform_score(r: &Value, platform: Platform, arch: Arch, package: Package) -> (i32, i32) {
    let text = format!("{} {}", s(r, "tag_name").to_lowercase(), s(r, "name").to_lowercase());
    let markers = platform_markers(text.trim());
    let tag_score = if platform == Platform::Unknown {
        0
    } else if markers.contains(&platform) {
        2
    } else if !markers.is_empty() {
        -2
    } else {
        0
    };
    let assets = r.get("assets").and_then(Value::as_array).cloned().unwrap_or_default();
    (tag_score, select_download_url_for(&assets, platform, arch, package).is_some() as i32)
}

/// `_pick_latest_stable_release_for_platform` over a release list; `None`
/// when no release has a Lite installer for this platform and CPU.
pub fn pick_release(releases: &Value, platform: Platform, arch: Arch) -> Result<Option<Value>> {
    pick_release_for(releases, platform, arch, Package::Deb)
}

/// [`pick_release`] for an install of `package` (on Linux).
pub fn pick_release_for(releases: &Value, platform: Platform, arch: Arch, package: Package) -> Result<Option<Value>> {
    let Some(list) = releases.as_array() else { bail!("Unexpected release list payload from GitHub API.") };
    let stable: Vec<&Value> = list.iter().filter(|r| is_stable(r)).collect();
    if stable.is_empty() {
        bail!("No stable release found in GitHub release list.");
    }
    let mut scored: Vec<(Vec<u64>, i32, i32, String, &Value)> = stable
        .into_iter()
        .filter_map(|r| {
            let mut v = normalize_version(&release_version(r)?);
            if v.is_empty() {
                return None;
            }
            if v.len() < 5 {
                v.resize(5, 0);
            }
            let (t, a) = platform_score(r, platform, arch, package);
            Some((v, t, a, s(r, "published_at"), r))
        })
        .collect();
    if scored.is_empty() {
        bail!("No parseable stable release version found.");
    }
    // Only releases with a Lite installer for this platform and CPU: the
    // full app's per-platform releases before 3.2.0 have none, and releases
    // before 3.3.0 no arm64 one.
    scored.retain(|x| x.2 > 0);
    if scored.is_empty() {
        return Ok(None);
    }
    scored.sort_by(|a, b| (&b.0, b.1, b.2, &b.3).cmp(&(&a.0, a.1, a.2, &a.3)));
    Ok(Some(scored[0].4.clone()))
}

/// `check_for_updates` on a release list (for tests and the worker).
pub fn evaluate(releases: &Value, current_version: &str, platform: Platform, arch: Arch) -> Result<UpdateCheck> {
    evaluate_for(releases, current_version, platform, arch, Package::Deb)
}

/// [`evaluate`] for an install of `package` (on Linux).
pub fn evaluate_for(
    releases: &Value,
    current_version: &str,
    platform: Platform,
    arch: Arch,
    package: Package,
) -> Result<UpdateCheck> {
    // No Lite installer for this platform and CPU yet (before Lite's first
    // release, or while a release's assets upload): nothing newer, so up to date.
    let Some(r) = pick_release_for(releases, platform, arch, package)? else {
        return Ok(UpdateCheck { current_version: current_version.to_owned(), ..UpdateCheck::default() });
    };
    let numbers = release_version(&r).context("Could not parse release version from GitHub response.")?;
    let latest = format!("{numbers}{LITE_SUFFIX}");
    let release_url = s(&r, "html_url");
    let assets = r.get("assets").and_then(Value::as_array).cloned().unwrap_or_default();
    let asset = select_asset(&assets, platform, arch, package);
    let download_url = asset.map_or_else(|| release_url.clone(), |a| s(a, "browser_download_url"));
    let name = s(&r, "name");
    Ok(UpdateCheck {
        update_available: is_newer_version(current_version, &latest),
        current_version: current_version.to_owned(),
        release_name: if name.is_empty() { format!("v{numbers}") } else { name },
        latest_version: latest,
        release_url,
        download_url,
        published_at: s(&r, "published_at"),
        notes: s(&r, "body"),
        asset_name: asset.map(|a| s(a, "name")).unwrap_or_default(),
        asset_sha256: asset.map(asset_sha256).unwrap_or_default(),
    })
}

fn agent(timeout: Duration) -> ureq::Agent {
    ureq::Agent::config_builder()
        .timeout_global(Some(timeout))
        .user_agent("e-callisto-fits-analyzer-lite-update-check")
        .build()
        .into()
}

/// `check_for_updates`: asks GitHub (8 s timeout).
pub fn check_for_updates(current_version: &str) -> Result<UpdateCheck> {
    check_at(&releases_url(), current_version, Platform::current(), Arch::current(), Package::current())
}

/// `check_for_updates` against a release list at `url`.
fn check_at(url: &str, current_version: &str, platform: Platform, arch: Arch, package: Package) -> Result<UpdateCheck> {
    let mut resp = agent(Duration::from_secs(8))
        .get(url)
        .header("Accept", "application/vnd.github+json")
        .header("X-GitHub-Api-Version", "2022-11-28")
        .call()
        .map_err(|e| anyhow::anyhow!("{e}"))?;
    let text = resp.body_mut().with_config().limit(32 * 1024 * 1024).read_to_string()?;
    let releases: Value = serde_json::from_str(&text)?;
    evaluate_for(&releases, current_version, platform, arch, package)
}

/// `_extract_whats_new_section`: the "What's New" section of release
/// notes, else all of them.
fn whats_new(markdown: &str) -> String {
    let text = markdown.replace("\r\n", "\n").replace('\r', "\n");
    let text = text.trim();
    let lines: Vec<&str> = text.split('\n').collect();
    let heading = |l: &str| -> Option<(usize, String)> {
        let t = l.trim_start();
        let level = t.chars().take_while(|c| *c == '#').count();
        (1..=6).contains(&level).then(|| (level, t[level..].trim().to_owned()))
    };
    let simplify = |h: &str| {
        let h: String =
            h.to_lowercase().chars().map(|c| if c.is_ascii_alphanumeric() || c == ' ' { c } else { ' ' }).collect();
        h.split_whitespace().collect::<Vec<_>>().join(" ")
    };
    let Some((start, level)) = lines.iter().enumerate().find_map(|(i, l)| {
        let (lv, h) = heading(l)?;
        let h = simplify(&h);
        (h.contains("what s new") || h.contains("whats new")).then_some((i, lv))
    }) else {
        return text.to_owned();
    };
    let end = (start + 1..lines.len())
        .find(|&j| {
            let t = lines[j].trim_start();
            let lv = t.chars().take_while(|c| *c == '#').count();
            (1..=6).contains(&lv) && t[lv..].starts_with(char::is_whitespace) && lv <= level
        })
        .unwrap_or(lines.len());
    lines[start..end].join("\n").trim().to_owned()
}

/// `_markdown_to_plain_text`.
fn markdown_to_plain(md: &str) -> String {
    let mut text = md.replace("\r\n", "\n").replace('\r', "\n");
    // Fenced code blocks.
    while let Some(a) = text.find("```") {
        let Some(b) = text[a + 3..].find("```") else { break };
        text.replace_range(a..a + 3 + b + 3, "");
    }
    let mut out = Vec::new();
    for line in text.split('\n') {
        let mut l = line.to_owned();
        // Headings, block quotes, rules, bullets.
        let t = l.trim_start();
        let hashes = t.chars().take_while(|c| *c == '#').count();
        if (1..=6).contains(&hashes) {
            l = t[hashes..].trim_start().to_owned();
        }
        if let Some(rest) = l.trim_start().strip_prefix('>') {
            l = rest.strip_prefix(' ').unwrap_or(rest).to_owned();
        }
        let tt = l.trim();
        if tt.len() >= 3
            && (tt.chars().all(|c| c == '-') || tt.chars().all(|c| c == '*') || tt.chars().all(|c| c == '_'))
        {
            l = String::new();
        }
        let tl = l.trim_start();
        if let Some(rest) = tl.strip_prefix("- ").or_else(|| tl.strip_prefix("* ")).or_else(|| tl.strip_prefix("+ ")) {
            l = format!("- {}", rest.trim_start());
        }
        out.push(inline_plain(&l));
    }
    let mut text = out.join("\n");
    while text.contains("\n\n\n") {
        text = text.replace("\n\n\n", "\n\n");
    }
    text.trim().to_owned()
}

/// Inline markdown to text: code, images, links, emphasis.
fn inline_plain(line: &str) -> String {
    let mut s = line.replace('`', "");
    // Images, then links: keep the text of `[text](url)`.
    while let Some(a) = s.find('[') {
        let Some(b) = s[a..].find("](").map(|i| a + i) else { break };
        let Some(c) = s[b..].find(')').map(|i| b + i) else { break };
        let image = a > 0 && s.as_bytes()[a - 1] == b'!';
        let label = s[a + 1..b].to_owned();
        let from = if image { a - 1 } else { a };
        s.replace_range(from..=c, if image { "" } else { &label });
    }
    for mark in ["**", "__", "*", "_"] {
        while let Some(a) = s.find(mark) {
            let Some(b) = s[a + mark.len()..].find(mark).map(|i| a + mark.len() + i) else { break };
            let inner = s[a + mark.len()..b].to_owned();
            s.replace_range(a..b + mark.len(), &inner);
        }
    }
    s
}

/// `_release_notes_preview`: the What's New section as text, at most `limit` characters.
pub fn release_notes_preview(notes: &str, limit: usize) -> String {
    let raw = notes.replace("\r\n", "\n").replace('\r', "\n");
    let raw = raw.trim();
    if raw.is_empty() {
        return String::new();
    }
    let clean = markdown_to_plain(&whats_new(raw));
    if clean.chars().count() <= limit {
        return clean;
    }
    let cut: String = clean.chars().take(limit).collect();
    format!("{}...", cut.trim_end())
}

/// `_format_bytes`.
pub fn format_bytes(n: u64) -> String {
    let units = ["B", "KB", "MB", "GB", "TB"];
    let mut v = n as f64;
    let mut i = 0;
    while v >= 1024.0 && i < units.len() - 1 {
        v /= 1024.0;
        i += 1;
    }
    if i == 0 { format!("{} {}", v as u64, units[0]) } else { format!("{v:.1} {}", units[i]) }
}

/// `_suggest_update_filename`: the URL's file name, else one for this platform.
pub fn suggest_filename(url: &str, latest_version: &str, current_version: &str) -> String {
    let path = url.split(['?', '#']).next().unwrap_or("");
    let base = path.rsplit('/').next().unwrap_or("");
    let base = percent_decode(base);
    if !base.is_empty() && base != "." && path.contains('/') && !path.ends_with('/') {
        return base;
    }
    let v = if latest_version.trim().is_empty() { current_version } else { latest_version.trim() };
    let v = v.trim_start_matches(['v', 'V']);
    installer_name_for(v, Platform::current(), Arch::current(), Package::current())
}

/// The file name of Lite's installer, as its build scripts name it
/// (`installer_name(..., lite=True)` in `update_checker.py`): `lite` and the
/// CPU after the version, so the full app's x64 installer sorts first.
/// `version` may carry `-lite`, which the name leaves out.
pub fn installer_name(version: &str, platform: Platform, arch: Arch) -> String {
    installer_name_for(version, platform, arch, Package::Deb)
}

/// [`installer_name`] of the Linux `package` (`…_lite_amd64.rpm`, `…_lite_arm64.AppImage`).
pub fn installer_name_for(version: &str, platform: Platform, arch: Arch, package: Package) -> String {
    let v = version.trim().trim_start_matches(['v', 'V']);
    let v = v.strip_suffix(LITE_SUFFIX).unwrap_or(v);
    let arm = arch == Arch::Arm64;
    match platform {
        Platform::Windows => format!("e-CALLISTO_FITS_Analyzer_v{v}_Setup_lite{}.exe", if arm { "_arm64" } else { "" }),
        Platform::MacOs => format!("e-callisto-fits-analyzer_{v}_macOS_lite_arm64.dmg"),
        Platform::Linux => {
            format!("e-callisto-fits-analyzer_{v}_lite_{}{}", if arm { "arm64" } else { "amd64" }, package.extension())
        }
        Platform::Unknown => format!("e-CALLISTO_FITS_Analyzer_v{v}{LITE_SUFFIX}.bin"),
    }
}

fn percent_decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%'
            && i + 2 < b.len()
            && let Ok(v) = u8::from_str_radix(&s[i + 1..i + 3], 16)
        {
            out.push(v);
            i += 3;
            continue;
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// How a download ended.
pub enum Download {
    Done(PathBuf),
    Cancelled,
}

/// `UpdateDownloadWorker.run`: `url` streamed to `<dest>.part`, then
/// renamed; `progress(downloaded, total)` (total 0 when unknown);
/// `cancelled()` stops it and removes the partial file.
pub fn download(
    url: &str,
    dest: &Path,
    progress: &mut dyn FnMut(u64, u64),
    cancelled: &dyn Fn() -> bool,
) -> Result<Download> {
    if url.trim().is_empty() {
        bail!("Missing update download URL.");
    }
    if dest.as_os_str().is_empty() {
        bail!("Missing destination path for update download.");
    }
    let part = PathBuf::from(format!("{}.part", dest.display()));
    if let Some(dir) = dest.parent().filter(|d| !d.as_os_str().is_empty()) {
        std::fs::create_dir_all(dir)?;
    }
    let result = (|| -> Result<Download> {
        let resp = agent(Duration::from_secs(3600)).get(url).call().map_err(|e| anyhow::anyhow!("{e}"))?;
        let total: u64 = resp
            .headers()
            .get("Content-Length")
            .and_then(|v| v.to_str().ok())
            .and_then(|v| v.trim().parse().ok())
            .unwrap_or(0);
        let mut reader = resp.into_body().into_reader();
        let mut f = std::fs::File::create(&part)?;
        let mut done = 0u64;
        progress(done, total);
        let mut buf = vec![0u8; 128 * 1024];
        loop {
            if cancelled() {
                drop(f);
                let _ = std::fs::remove_file(&part);
                return Ok(Download::Cancelled);
            }
            let n = reader.read(&mut buf)?;
            if n == 0 {
                break;
            }
            f.write_all(&buf[..n])?;
            done += n as u64;
            progress(done, total);
        }
        f.flush()?;
        drop(f);
        if dest.exists() {
            std::fs::remove_file(dest)?;
        }
        std::fs::rename(&part, dest)?;
        // An AppImage runs once it is executable.
        #[cfg(unix)]
        if dest.to_string_lossy().to_lowercase().ends_with(".appimage") {
            use std::os::unix::fs::PermissionsExt;
            if let Ok(meta) = std::fs::metadata(dest) {
                let mut perms = meta.permissions();
                perms.set_mode(perms.mode() | 0o755);
                let _ = std::fs::set_permissions(dest, perms);
            }
        }
        Ok(Download::Done(dest.to_path_buf()))
    })();
    if result.is_err() {
        let _ = std::fs::remove_file(&part);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn release(tag: &str, assets: &[&str], published: &str) -> Value {
        json!({
            "tag_name": tag, "name": tag, "draft": false, "prerelease": false, "published_at": published,
            "html_url": format!("https://github.com/x/releases/{tag}"), "body": "## What's New\n- **Faster** loading\n\n## Other\nx",
            "assets": assets.iter().map(|a| json!({"name": a, "browser_download_url": format!("https://dl/{a}")})).collect::<Vec<_>>(),
        })
    }

    #[test]
    fn versions_like_the_full_app() {
        assert_eq!(version_text("lite-v1.2.3"), Some("1.2.3".into()));
        assert_eq!(version_text("v3.1.1(Windows)"), Some("3.1.1".into()));
        assert!(!is_prerelease("3.2.0-lite"));
        assert!(is_prerelease("3.3.0-beta-lite"));
        assert!(!is_newer_version("3.2.0-lite", "3.2.0-lite"));
        assert!(is_newer_version("1.0.0", "1.0.1"));
        assert!(!is_newer_version("1.0.1", "1.0.1"));
        assert!(is_newer_version("1.0.0-beta", "1.0.0"));
        assert!(!is_newer_version("1.0.0", "1.0.0-rc1"));
        // As `update_checker.py` answers them.
        for (v, pre) in [
            ("1.0.0", false),
            ("v1.0.0-beta", true),
            ("1.0.0b1", true),
            ("1.0.0 Beta", true),
            ("1.0.0rc2", true),
            ("1.0.0-alpha3x", true),
            ("1.0.0a", true),
            ("1.0.0 a release", false),
            ("1.0.0.dev", true),
            ("1.0.0-pre", true),
            ("1.0.0_rc1", true),
            ("2", false),
            ("1.0.0-final", false),
            ("1.0.0beta", true),
            ("lite-v1.2", false),
        ] {
            assert_eq!(is_prerelease(v), pre, "{v}");
        }
        for (a, b, newer) in [
            ("1.0.0", "1.0", false),
            ("1.0", "1.0.1", true),
            ("1.0.0b1", "1.0.0", true),
            ("1.0.0", "1.0.0b1", false),
            ("1.0.0-beta", "1.0.0-rc1", false),
            ("2.0", "10.0", true),
            ("x", "1.0", false),
        ] {
            assert_eq!(is_newer_version(a, b), newer, "{a} {b}");
        }
    }

    /// The releases as published: per platform up to 3.1.1, one tag from 3.2.0.
    fn published() -> Value {
        json!([
            release("v3.1.1(Windows)", &["e-CALLISTO_FITS_Analyzer_v3.1.1_Setup.exe"], "2026-10-14"),
            release("v3.1.1(Linux)", &["e-callisto-fits-analyzer_3.1.1_amd64.deb"], "2026-10-14"),
            release("v3.1.0(MacOS)", &["e-callisto-fits-analyzer_3.1.0_macOS_arm64.dmg"], "2026-10-06"),
            release(
                "v3.2.0",
                &[
                    "e-CALLISTO_FITS_Analyzer_v3.2.0_Setup.exe",
                    "e-callisto-fits-analyzer_3.2.0_amd64.deb",
                    "e-callisto-fits-analyzer_3.2.0_macOS_arm64.dmg",
                    "e-CALLISTO_FITS_Analyzer_v3.2.0-lite_Setup.exe",
                    "e-callisto-fits-analyzer_3.2.0-lite_amd64.deb",
                    "e-callisto-fits-analyzer_3.2.0-lite_macOS_arm64.dmg",
                ],
                "2026-11-01",
            ),
        ])
    }

    #[test]
    fn lite_takes_its_own_installers() {
        assert!(is_lite_asset("e-CALLISTO_FITS_Analyzer_v3.2.0-lite_Setup.exe"));
        assert!(is_lite_asset("e-callisto-fits-analyzer_3.3.0-beta-lite_amd64.deb"));
        assert!(!is_lite_asset("e-CALLISTO_FITS_Analyzer_v3.2.0_Setup.exe"));
        assert!(!is_lite_asset("satellite_3.2.0.exe"));
        let list = published();
        for (platform, file) in [
            (Platform::Windows, "e-CALLISTO_FITS_Analyzer_v3.2.0-lite_Setup.exe"),
            (Platform::Linux, "e-callisto-fits-analyzer_3.2.0-lite_amd64.deb"),
            (Platform::MacOs, "e-callisto-fits-analyzer_3.2.0-lite_macOS_arm64.dmg"),
        ] {
            let r = evaluate(&list, "3.2.0-lite", platform, Arch::X64).unwrap();
            assert!(!r.update_available, "{platform:?}");
            assert_eq!(r.latest_version, "3.2.0-lite");
            assert_eq!(r.download_url, format!("https://dl/{file}"));
        }
        // A newer release, and a pre-release of Lite updating to its final release.
        let mut newer = list.as_array().unwrap().clone();
        newer.push(release(
            "v3.3.0",
            &["e-CALLISTO_FITS_Analyzer_v3.3.0_Setup.exe", "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe"],
            "2026-12-01",
        ));
        let mut beta = release("v3.4.0-beta", &["e-CALLISTO_FITS_Analyzer_v3.4.0-beta-lite_Setup.exe"], "2026-12-20");
        beta["prerelease"] = json!(true);
        newer.push(beta);
        let r = evaluate(&Value::Array(newer.clone()), "3.2.0-lite", Platform::Windows, Arch::X64).unwrap();
        assert!(r.update_available);
        assert_eq!(r.latest_version, "3.3.0-lite");
        assert_eq!(r.download_url, "https://dl/e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe");
        assert!(
            evaluate(&Value::Array(newer), "3.3.0-beta-lite", Platform::Windows, Arch::X64).unwrap().update_available
        );
        // Before Lite's first release there is nothing newer: up to date.
        let old = json!([release("v3.1.1(Windows)", &["e-CALLISTO_FITS_Analyzer_v3.1.1_Setup.exe"], "2026-10-14")]);
        let none = evaluate(&old, "3.2.0-lite", Platform::Windows, Arch::X64).unwrap();
        assert!(!none.update_available);
        assert_eq!(none.current_version, "3.2.0-lite");
        assert!(none.download_url.is_empty());
        // Nor while a release's Lite installers are still uploading.
        let uploading = json!([release("v3.2.0", &["e-CALLISTO_FITS_Analyzer_v3.2.0_Setup.exe"], "2026-11-01")]);
        assert!(!evaluate(&uploading, "3.2.0-lite", Platform::Windows, Arch::X64).unwrap().update_available);
        // A payload that is not a release list is still an error.
        assert!(
            evaluate(&json!({"message": "API rate limit exceeded"}), "3.2.0-lite", Platform::Windows, Arch::X64)
                .is_err()
        );
        assert_eq!(release_notes_preview(&r.notes, 1400), "What's New\n- Faster loading");
    }

    /// 3.3.0 with arm64 installers beside the x64 ones, after 3.2.0 without.
    fn with_arm() -> Value {
        let mut list = published().as_array().unwrap().clone();
        list.push(release(
            "v3.3.0",
            &[
                "e-CALLISTO_FITS_Analyzer_v3.3.0_Setup.exe",
                "e-callisto-fits-analyzer_3.3.0_amd64.deb",
                "e-callisto-fits-analyzer_3.3.0_macOS_arm64.dmg",
                "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe",
                "e-callisto-fits-analyzer_3.3.0-lite_amd64.deb",
                "e-callisto-fits-analyzer_3.3.0-lite_macOS_arm64.dmg",
                "e-CALLISTO_FITS_Analyzer_v3.3.0_arm64_Setup.exe",
                "e-callisto-fits-analyzer_3.3.0_arm64.deb",
                "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_arm64_Setup.exe",
                "e-callisto-fits-analyzer_3.3.0-lite_arm64.deb",
            ],
            "2026-12-01",
        ));
        Value::Array(list)
    }

    #[test]
    fn each_linux_install_takes_its_own_package_type() {
        let names: Vec<String> = [Package::Deb, Package::Rpm, Package::AppImage]
            .into_iter()
            .flat_map(|p| [Arch::X64, Arch::Arm64].map(move |a| (p, a)))
            .flat_map(|(p, a)| {
                [
                    installer_name_for("3.4.0", Platform::Linux, a, p),
                    installer_name_for("3.4.0", Platform::Linux, a, p).replace("_lite", ""),
                ]
            })
            .collect();
        let mut names = names;
        names.sort_by_key(|n| n.to_lowercase());
        let r = release("v3.4.0", &names.iter().map(String::as_str).collect::<Vec<_>>(), "2027-01-10");
        let assets = r["assets"].as_array().unwrap().clone();
        let pick = |a, p| select_download_url_for(&assets, Platform::Linux, a, p).unwrap();
        assert_eq!(pick(Arch::X64, Package::Deb), "https://dl/e-callisto-fits-analyzer_3.4.0_lite_amd64.deb");
        assert_eq!(pick(Arch::Arm64, Package::Rpm), "https://dl/e-callisto-fits-analyzer_3.4.0_lite_arm64.rpm");
        assert_eq!(pick(Arch::X64, Package::AppImage), "https://dl/e-callisto-fits-analyzer_3.4.0_lite_amd64.AppImage");
        // Before 3.4.0 only the .deb: an RPM install falls back to nothing, not to it.
        let old = release("v3.3.1", &["e-callisto-fits-analyzer_3.3.1_lite_amd64.deb"], "2026-12-20");
        let old_assets = old["assets"].as_array().unwrap().clone();
        assert_eq!(select_download_url_for(&old_assets, Platform::Linux, Arch::X64, Package::Rpm), None);
        assert_eq!(Package::from_name("rpm\n"), Package::Rpm);
        assert_eq!(Package::from_name(" AppImage "), Package::AppImage);
        assert_eq!(Package::from_name("something"), Package::Deb);
        // The old entry points keep taking the .deb.
        assert_eq!(
            installer_name("3.4.0-lite", Platform::Linux, Arch::Arm64),
            "e-callisto-fits-analyzer_3.4.0_lite_arm64.deb"
        );
        let list = Value::Array(vec![r.clone(), old]);
        let check = evaluate_for(&list, "3.3.1-lite", Platform::Linux, Arch::Arm64, Package::AppImage).unwrap();
        assert!(check.update_available);
        assert_eq!(check.download_url, "https://dl/e-callisto-fits-analyzer_3.4.0_lite_arm64.AppImage");
    }

    #[test]
    fn each_cpu_takes_its_own_installer() {
        assert_eq!(Arch::of_asset("e-CALLISTO_FITS_Analyzer_v3.3.0-lite_arm64_Setup.exe"), Arch::Arm64);
        assert_eq!(Arch::of_asset("e-callisto-fits-analyzer_3.3.0-lite_aarch64.deb"), Arch::Arm64);
        assert_eq!(Arch::of_asset("e-callisto-fits-analyzer_3.3.0-lite_amd64.deb"), Arch::X64);
        assert_eq!(Arch::of_asset("e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe"), Arch::X64);
        assert_eq!(Arch::of_asset("charm64_3.3.0-lite.exe"), Arch::X64, "a whole word only");

        let list = with_arm();
        for (platform, arch, file) in [
            (Platform::Windows, Arch::X64, "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe"),
            (Platform::Windows, Arch::Arm64, "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_arm64_Setup.exe"),
            (Platform::Linux, Arch::X64, "e-callisto-fits-analyzer_3.3.0-lite_amd64.deb"),
            (Platform::Linux, Arch::Arm64, "e-callisto-fits-analyzer_3.3.0-lite_arm64.deb"),
            // macOS has the one DMG, whatever the CPU.
            (Platform::MacOs, Arch::Arm64, "e-callisto-fits-analyzer_3.3.0-lite_macOS_arm64.dmg"),
            (Platform::MacOs, Arch::X64, "e-callisto-fits-analyzer_3.3.0-lite_macOS_arm64.dmg"),
        ] {
            let r = evaluate(&list, "3.2.0-lite", platform, arch).unwrap();
            assert!(r.update_available, "{platform:?} {arch:?}");
            assert_eq!(r.download_url, format!("https://dl/{file}"), "{platform:?} {arch:?}");
        }

        // A newer release without arm64 installers (yet): arm64 stays on 3.3.0, x64 moves on.
        let mut newer = list.as_array().unwrap().clone();
        newer.push(release(
            "v3.3.1",
            &["e-CALLISTO_FITS_Analyzer_v3.3.1-lite_Setup.exe", "e-callisto-fits-analyzer_3.3.1-lite_amd64.deb"],
            "2026-12-10",
        ));
        let newer = Value::Array(newer);
        for platform in [Platform::Windows, Platform::Linux] {
            let arm = evaluate(&newer, "3.3.0-lite", platform, Arch::Arm64).unwrap();
            assert!(!arm.update_available, "{platform:?}");
            assert_eq!(arm.latest_version, "3.3.0-lite");
            let x64 = evaluate(&newer, "3.3.0-lite", platform, Arch::X64).unwrap();
            assert!(x64.update_available, "{platform:?}");
            assert_eq!(x64.latest_version, "3.3.1-lite");
        }

        // Before the first arm64 release: nothing for arm64, so up to date.
        let none = evaluate(&published(), "3.2.0-lite", Platform::Linux, Arch::Arm64).unwrap();
        assert!(!none.update_available && none.download_url.is_empty());
    }

    /// A dummy GitHub on localhost: answers each path in `routes` with its
    /// body (404 otherwise) and returns its base URL.
    fn serve(routes: Vec<(&'static str, Vec<u8>)>) -> String {
        use std::io::{BufRead, BufReader};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let base = format!("http://{}", listener.local_addr().unwrap());
        std::thread::spawn(move || {
            for mut stream in listener.incoming().flatten() {
                let mut reader = BufReader::new(stream.try_clone().unwrap());
                let mut first = String::new();
                reader.read_line(&mut first).unwrap();
                let mut line = String::new();
                while reader.read_line(&mut line).is_ok_and(|n| n > 2) {
                    line.clear();
                }
                let path = first.split_whitespace().nth(1).unwrap_or("").to_owned();
                let (status, body) = match routes.iter().find(|(p, _)| *p == path) {
                    Some((_, b)) => ("200 OK", b.as_slice()),
                    None => ("404 Not Found", &b"missing"[..]),
                };
                let head = format!("HTTP/1.1 {status}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", body.len());
                let _ = stream.write_all(head.as_bytes()).and_then(|_| stream.write_all(body));
            }
        });
        base
    }

    fn scratch_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("callisto-lite-updates-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    /// A dummy installer bigger than one read buffer, so progress is reported in steps.
    fn installer_bytes(tag: &[u8]) -> Vec<u8> {
        tag.iter().copied().cycle().take(300 * 1024 + 17).collect()
    }

    #[test]
    fn dummy_release_checked_and_downloaded() {
        let lite = installer_bytes(b"LITE");
        let full = installer_bytes(b"FULL");
        // Installers on one server; the release list, linking to them, on another.
        let base = serve(vec![
            ("/dl/e-CALLISTO_FITS_Analyzer_v3.2.1_Setup.exe", full),
            ("/dl/e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe", lite.clone()),
        ]);
        let asset = |n: &str| json!({"name": n, "browser_download_url": format!("{base}/dl/{n}")});
        let list = json!([
            {"tag_name": "v3.2.1", "name": "e-CALLISTO FITS Analyzer v3.2.1", "draft": false, "prerelease": false,
             "published_at": "2026-12-01", "html_url": "https://github.com/x/releases/tag/v3.2.1", "body": "## What's New\n- Fixes",
             // The full app's installer first, as uploaded.
             "assets": [asset("e-CALLISTO_FITS_Analyzer_v3.2.1_Setup.exe"), asset("e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe")]},
            release("v3.2.0", &["e-CALLISTO_FITS_Analyzer_v3.2.0_Setup.exe", "e-CALLISTO_FITS_Analyzer_v3.2.0-lite_Setup.exe"], "2026-11-01"),
        ]);
        let api = serve(vec![("/releases", serde_json::to_vec(&list).unwrap())]);

        // The check over HTTP, as the app makes it.
        let r = check_at(&format!("{api}/releases"), "3.2.0-lite", Platform::Windows, Arch::X64, Package::Deb).unwrap();
        assert!(r.update_available);
        assert_eq!(r.latest_version, "3.2.1-lite");
        assert_eq!(r.download_url, format!("{base}/dl/e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe"));
        // Already on it: up to date.
        assert!(
            !check_at(&format!("{api}/releases"), "3.2.1-lite", Platform::Windows, Arch::X64, Package::Deb)
                .unwrap()
                .update_available
        );

        // The download: Lite's installer, whole, under its release name.
        let dir = scratch_dir("download");
        let dest = dir.join(suggest_filename(&r.download_url, &r.latest_version, "3.2.0-lite"));
        assert_eq!(dest.file_name().unwrap(), "e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe");
        std::fs::write(&dest, b"an older download").unwrap();
        let mut steps = Vec::new();
        let done = download(&r.download_url, &dest, &mut |d, t| steps.push((d, t)), &|| false).unwrap();
        assert!(matches!(done, Download::Done(ref p) if *p == dest));
        assert_eq!(std::fs::read(&dest).unwrap(), lite, "replaced with Lite's installer");
        let total = lite.len() as u64;
        assert_eq!(steps.first(), Some(&(0, total)));
        assert_eq!(steps.last(), Some(&(total, total)));
        assert!(steps.len() > 2 && steps.windows(2).all(|w| w[0].0 <= w[1].0), "{steps:?}");
        assert!(!PathBuf::from(format!("{}.part", dest.display())).exists());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn dummy_download_cancelled_or_failed_leaves_nothing() {
        let base = serve(vec![("/dl/e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe", installer_bytes(b"LITE"))]);
        let dir = scratch_dir("cancel");
        let dest = dir.join("e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe");
        let part = PathBuf::from(format!("{}.part", dest.display()));

        // Cancelled after the first chunk.
        let calls = std::cell::Cell::new(0);
        let url = format!("{base}/dl/e-CALLISTO_FITS_Analyzer_v3.2.1-lite_Setup.exe");
        let out = download(&url, &dest, &mut |_, _| {}, &|| {
            calls.set(calls.get() + 1);
            calls.get() > 1
        })
        .unwrap();
        assert!(matches!(out, Download::Cancelled));
        assert!(!dest.exists() && !part.exists());

        // A missing asset (404) is an error, with no partial file left.
        assert!(download(&format!("{base}/dl/gone.exe"), &dest, &mut |_, _| {}, &|| false).is_err());
        assert!(!dest.exists() && !part.exists());
        // So is an unreachable release list.
        assert!(
            check_at(&format!("{base}/no-such-list"), "3.2.0-lite", Platform::Windows, Arch::X64, Package::Deb)
                .is_err()
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn sizes_and_names() {
        assert_eq!(format_bytes(512), "512 B");
        assert_eq!(format_bytes(1536), "1.5 KB");
        assert_eq!(suggest_filename("https://dl/a%20b.exe?x=1", "1.1.0", "1.0.0"), "a b.exe");
        let name = suggest_filename("", "3.3.0-lite", "3.2.0-lite");
        assert_eq!(name, installer_name("3.3.0", Platform::current(), Arch::current()));
        assert!(name.contains("3.3.0_") && name.contains("lite") && !name.contains("-lite"), "{name}");
    }

    #[test]
    fn installer_names_put_lite_and_the_cpu_last() {
        for (platform, arch, name) in [
            (Platform::Windows, Arch::X64, "e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite.exe"),
            (Platform::Windows, Arch::Arm64, "e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite_arm64.exe"),
            (Platform::Linux, Arch::X64, "e-callisto-fits-analyzer_3.3.1_lite_amd64.deb"),
            (Platform::Linux, Arch::Arm64, "e-callisto-fits-analyzer_3.3.1_lite_arm64.deb"),
            (Platform::MacOs, Arch::Arm64, "e-callisto-fits-analyzer_3.3.1_macOS_lite_arm64.dmg"),
        ] {
            assert_eq!(installer_name("3.3.1-lite", platform, arch), name);
            assert_eq!(installer_name("v3.3.1", platform, arch), name);
            assert!(is_lite_asset(name), "{name}");
            assert_eq!(Arch::of_asset(name), if name.ends_with(".dmg") { Arch::Arm64 } else { arch }, "{name}");
        }
        assert_eq!(
            installer_name("3.4.0-beta-lite", Platform::Windows, Arch::X64),
            "e-CALLISTO_FITS_Analyzer_v3.4.0-beta_Setup_lite.exe"
        );
    }

    /// A release as GitHub's API lists it: assets sorted by name, case ignored.
    fn release_sorted(tag: &str, version: &str) -> Value {
        let full = [
            format!("e-CALLISTO_FITS_Analyzer_v{version}_Setup.exe"),
            format!("e-CALLISTO_FITS_Analyzer_v{version}_Setup_arm64.exe"),
            format!("e-callisto-fits-analyzer_{version}_amd64.deb"),
            format!("e-callisto-fits-analyzer_{version}_arm64.deb"),
            format!("e-callisto-fits-analyzer_{version}_macOS_arm64.dmg"),
        ];
        let mut names: Vec<String> = full.to_vec();
        for (platform, arch) in [
            (Platform::Windows, Arch::X64),
            (Platform::Windows, Arch::Arm64),
            (Platform::Linux, Arch::X64),
            (Platform::Linux, Arch::Arm64),
            (Platform::MacOs, Arch::Arm64),
        ] {
            names.push(installer_name(version, platform, arch));
        }
        names.sort_by_key(|n| n.to_lowercase());
        let refs: Vec<&str> = names.iter().map(String::as_str).collect();
        release(tag, &refs, "2026-12-20")
    }

    #[test]
    fn renamed_installers_reach_the_right_cpu_and_an_unknown_cpu_takes_x64() {
        let list = Value::Array(vec![release_sorted("v3.3.1", "3.3.1")]);
        for (platform, arch, file) in [
            (Platform::Windows, Arch::X64, "e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite.exe"),
            (Platform::Windows, Arch::Arm64, "e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite_arm64.exe"),
            (Platform::Windows, Arch::Unknown, "e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite.exe"),
            (Platform::Linux, Arch::X64, "e-callisto-fits-analyzer_3.3.1_lite_amd64.deb"),
            (Platform::Linux, Arch::Arm64, "e-callisto-fits-analyzer_3.3.1_lite_arm64.deb"),
            (Platform::Linux, Arch::Unknown, "e-callisto-fits-analyzer_3.3.1_lite_amd64.deb"),
            (Platform::MacOs, Arch::Arm64, "e-callisto-fits-analyzer_3.3.1_macOS_lite_arm64.dmg"),
        ] {
            let r = evaluate(&list, "3.3.0-lite", platform, arch).unwrap();
            assert!(r.update_available, "{platform:?} {arch:?}");
            assert_eq!(r.download_url, format!("https://dl/{file}"), "{platform:?} {arch:?}");
        }
    }
}
