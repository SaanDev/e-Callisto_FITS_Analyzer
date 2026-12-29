//! Installs an update from inside Lite ("Update and Restart"), as
//! `src/backend/services/update_installer.py` does for the full app, whose
//! notes explain the steps:
//!
//! 1. [`install_plan`]: how this copy can be replaced, if it can.
//! 2. [`download_update`]: the release's installer, checked against the
//!    SHA-256 that GitHub lists for it.
//! 3. [`prepare_update`]: unpacks what must be ready before Lite closes.
//! 4. [`start_install`]: asks for permission while Lite is still open, and
//!    touches no file before Lite has closed.
//! 5. [`RunningInstall::state`] says when permission was given. Then Lite
//!    closes, and the installer installs the update and opens Lite again.
//!
//! On Windows the installer itself waits (`packaging/windows/in_app_update.iss`).
//! The shell scripts for the other systems are the full app's
//! (`tests/packaging/test_in_app_update.py` compares them). They are passed to
//! `sh -c` as text: a file that the user can write must not be what runs as root.

use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use anyhow::{Context, Result, bail};
use sha2::{Digest, Sha256};

use crate::updates::{self, Download, Package, Platform};

/// Where the .deb and the .rpm put Lite.
const LINUX_INSTALLED_EXECUTABLE: &str = "/usr/bin/e-callisto-fits-analyzer-lite";

pub const CHECKSUM_MESSAGE: &str =
    "The downloaded file is damaged: it does not match the checksum of the release. It was deleted.";
pub const NO_APP_MESSAGE: &str = "The disk image does not contain the app.";
pub const SIGNATURE_MESSAGE: &str = "The signature of the new app is not valid.";

const LINUX_ROOT_SCRIPT: &str = include_str!("update_scripts/linux_root.sh");
const LINUX_PACKAGE_SCRIPT: &str = include_str!("update_scripts/linux_package.sh");
const REOPEN_SCRIPT: &str = include_str!("update_scripts/reopen.sh");
const MACOS_SCRIPT: &str = include_str!("update_scripts/macos.sh");

// --------------------------------------------------------------------- plan

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Method {
    /// The release's own installer, silently.
    Windows,
    /// The system's package manager, through `pkexec`.
    Package(Package),
    /// The new file takes the place of the old one.
    AppImage,
    /// The new `.app` takes the place of the old one.
    MacOs,
}

/// How this copy of Lite is replaced.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct InstallPlan {
    pub method: Method,
    /// What is replaced: the program folder, the AppImage or the `.app`.
    pub target: PathBuf,
    /// What opens Lite afterwards.
    pub executable: PathBuf,
}

/// Where a copy of Lite runs, as far as [`plan_for`] needs to know.
struct Copy<'a> {
    platform: Platform,
    executable: PathBuf,
    /// `APPIMAGE`, set by an AppImage's runtime.
    appimage: Option<PathBuf>,
    package: Package,
    has_command: &'a dyn Fn(&str) -> bool,
}

/// How this copy can be replaced; `None` when only a download can be offered
/// (run from source, opened from its disk image, no write access).
pub fn install_plan() -> Option<InstallPlan> {
    let executable = std::env::current_exe().ok()?;
    // Windows' canonical paths (`\\?\C:\...`) are not for other programs.
    let executable = if cfg!(windows) { executable } else { executable.canonicalize().ok()? };
    plan_for(&Copy {
        platform: Platform::current(),
        executable,
        appimage: std::env::var_os("APPIMAGE").filter(|v| !v.is_empty()).map(PathBuf::from),
        package: Package::current(),
        has_command: &has_command,
    })
}

fn has_command(name: &str) -> bool {
    std::env::var_os("PATH").is_some_and(|path| std::env::split_paths(&path).any(|dir| dir.join(name).is_file()))
}

/// Whether the folder of `path` takes new files, tried with an empty one.
fn can_replace(path: &Path) -> bool {
    if !path.exists() {
        return false;
    }
    let probe = hidden_sibling(path, "write-test");
    let writable = std::fs::File::create(&probe).is_ok();
    let _ = std::fs::remove_file(&probe);
    writable
}

fn plan_for(copy: &Copy) -> Option<InstallPlan> {
    let exe = &copy.executable;
    match copy.platform {
        Platform::Windows => {
            // The uninstaller lies beside an app that Setup installed. A copied
            // folder has none, and Setup would update another copy.
            let folder = exe.parent()?;
            let installed = std::fs::read_dir(folder).ok()?.flatten().any(|entry| {
                let name = entry.file_name().to_string_lossy().to_lowercase();
                name.starts_with("unins") && name.ends_with(".exe")
            });
            installed.then(|| InstallPlan {
                method: Method::Windows,
                target: folder.to_path_buf(),
                executable: exe.clone(),
            })
        }
        Platform::MacOs => {
            let bundle = exe.ancestors().skip(1).find(|p| p.extension().is_some_and(|e| e == "app"))?;
            // A quarantined app runs from a hidden read-only copy until it is moved.
            if bundle.to_string_lossy().contains("/AppTranslocation/") || !can_replace(bundle) {
                return None;
            }
            Some(InstallPlan { method: Method::MacOs, target: bundle.to_path_buf(), executable: bundle.to_path_buf() })
        }
        Platform::Linux => {
            if let Some(image) = &copy.appimage {
                let image = image.canonicalize().ok()?;
                if !image.is_file() || !can_replace(&image) {
                    return None;
                }
                return Some(InstallPlan { method: Method::AppImage, target: image.clone(), executable: image });
            }
            if exe != Path::new(LINUX_INSTALLED_EXECUTABLE) || !(copy.has_command)("pkexec") {
                return None;
            }
            let managers: &[&str] = match copy.package {
                Package::Rpm => &["dnf", "zypper", "yum", "rpm"],
                _ => &["apt-get", "dpkg"],
            };
            managers.iter().any(|name| (copy.has_command)(name)).then(|| InstallPlan {
                method: Method::Package(copy.package),
                target: exe.clone(),
                executable: exe.clone(),
            })
        }
        Platform::Unknown => None,
    }
}

// ----------------------------------------------------------------- download

/// The release file's name without anything that could leave the updates folder.
pub fn safe_file_name(name: &str) -> Option<&str> {
    let base = name.rsplit(['/', '\\']).next()?.trim();
    (!base.is_empty() && base != "." && base != "..").then_some(base)
}

pub fn file_sha256(path: &Path) -> Result<String> {
    let mut file = std::fs::File::open(path)?;
    let mut hash = Sha256::new();
    let mut buffer = vec![0u8; 256 * 1024];
    loop {
        let n = file.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        hash.update(&buffer[..n]);
    }
    Ok(hash.finalize().iter().map(|byte| format!("{byte:02x}")).collect())
}

/// Deletes downloaded updates, except the file named `keep`.
pub fn clear_updates(folder: &Path, keep: &str) {
    let Ok(entries) = std::fs::read_dir(folder) else { return };
    for entry in entries.flatten() {
        if entry.file_name() != keep && entry.path().is_file() {
            // Still in use by the installer that just ran: next time.
            let _ = std::fs::remove_file(entry.path());
        }
    }
}

/// Downloads a release file and checks it. `Ok(false)` when cancelled. A file
/// that is already there with the right checksum is used as it is, so an
/// update that was put off does not download twice.
pub fn download_update(
    url: &str,
    destination: &Path,
    sha256: &str,
    progress: &mut dyn FnMut(u64, u64),
    cancelled: &dyn Fn() -> bool,
) -> Result<bool> {
    if !url.starts_with("https://") {
        bail!(CHECKSUM_MESSAGE);
    }
    fetch(url, destination, sha256, progress, cancelled)
}

fn fetch(
    url: &str,
    destination: &Path,
    sha256: &str,
    progress: &mut dyn FnMut(u64, u64),
    cancelled: &dyn Fn() -> bool,
) -> Result<bool> {
    let wanted = sha256.trim().to_lowercase();
    if wanted.len() != 64 || !wanted.bytes().all(|b| b.is_ascii_hexdigit()) {
        bail!(CHECKSUM_MESSAGE);
    }
    if destination.is_file() {
        if file_sha256(destination)? == wanted {
            return Ok(true);
        }
        std::fs::remove_file(destination)?;
    }
    match updates::download(url, destination, progress, cancelled)? {
        Download::Cancelled => Ok(false),
        Download::Done(_) => {
            check(destination, &wanted)?;
            Ok(true)
        }
    }
}

/// Deletes the file unless it has the checksum.
fn check(path: &Path, sha256: &str) -> Result<()> {
    if file_sha256(path)? != sha256.trim().to_lowercase() {
        let _ = std::fs::remove_file(path);
        bail!(CHECKSUM_MESSAGE);
    }
    Ok(())
}

// ------------------------------------------------------------------ prepare

/// A path beside `target`, on the same disk, so that a rename can swap them.
fn hidden_sibling(target: &Path, label: &str) -> PathBuf {
    target.with_file_name(format!(".{}.{label}", target.file_name().unwrap_or_default().to_string_lossy()))
}

fn remove(path: &Path) {
    let _ = if path.is_dir() { std::fs::remove_dir_all(path) } else { std::fs::remove_file(path) };
}

/// Runs a system tool; its last line of text is the error.
fn run(program: &str, arguments: &[&str]) -> Result<String> {
    let output = Command::new(program).args(arguments).stdin(Stdio::null()).output().context(program.to_owned())?;
    if output.status.success() {
        return Ok(String::from_utf8_lossy(&output.stdout).trim().to_owned());
    }
    let text = [output.stdout, output.stderr].concat();
    let text = String::from_utf8_lossy(&text).trim().to_owned();
    match text.lines().last() {
        Some(line) => bail!("{line}"),
        None => bail!("{program}: {}", output.status),
    }
}

fn bundle_identifier(bundle: &Path) -> String {
    let info = bundle.join("Contents").join("Info.plist");
    run("/usr/libexec/PlistBuddy", &["-c", "Print :CFBundleIdentifier", &info.to_string_lossy()]).unwrap_or_default()
}

fn copy_from_disk_image(mount: &Path, target: &Path, staged: &Path) -> Result<()> {
    let wanted = bundle_identifier(target);
    let app = std::fs::read_dir(mount)?
        .flatten()
        .map(|entry| entry.path())
        .find(|path| path.extension().is_some_and(|e| e == "app") && bundle_identifier(path) == wanted);
    match app {
        Some(app) if !wanted.is_empty() => {
            run("ditto", &[&app.to_string_lossy(), &staged.to_string_lossy()])?;
            Ok(())
        }
        _ => bail!(NO_APP_MESSAGE),
    }
}

fn unpack_macos_app(image: &Path, target: &Path) -> Result<PathBuf> {
    let staged = hidden_sibling(target, "update");
    remove(&staged);
    let mount = std::env::temp_dir().join(format!("e-callisto-lite-update-{}", std::process::id()));
    std::fs::create_dir_all(&mount)?;
    let at = mount.to_string_lossy().into_owned();
    let result = run(
        "hdiutil",
        &["attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", &at, &image.to_string_lossy()],
    )
    .and_then(|_| {
        let copied = copy_from_disk_image(&mount, target, &staged);
        if run("hdiutil", &["detach", &at]).is_err() {
            let _ = run("hdiutil", &["detach", "-force", &at]);
        }
        copied
    })
    .and_then(|()| {
        run("codesign", &["--verify", "--deep", "--strict", &staged.to_string_lossy()])
            .map_err(|_| anyhow::anyhow!(SIGNATURE_MESSAGE))
    });
    let _ = std::fs::remove_dir(&mount);
    match result {
        Ok(_) => Ok(staged),
        Err(e) => {
            remove(&staged);
            Err(e)
        }
    }
}

#[cfg(unix)]
fn make_executable(path: &Path) -> Result<()> {
    use std::os::unix::fs::PermissionsExt;
    let mode = std::fs::metadata(path)?.permissions().mode();
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(mode | 0o755))?;
    Ok(())
}

#[cfg(not(unix))]
fn make_executable(_path: &Path) -> Result<()> {
    Ok(())
}

/// Puts the new Lite beside the old one, where that is how it is installed,
/// and returns its path. The old one is not touched.
pub fn prepare_update(plan: &InstallPlan, update: &Path) -> Result<Option<PathBuf>> {
    match plan.method {
        Method::Windows | Method::Package(_) => Ok(None),
        Method::MacOs => unpack_macos_app(update, &plan.target).map(Some),
        Method::AppImage => {
            let staged = hidden_sibling(&plan.target, "update");
            let copied = std::fs::copy(update, &staged).map_err(Into::into).and_then(|_| make_executable(&staged));
            if copied.is_err() {
                remove(&staged);
            }
            copied.map(|()| Some(staged))
        }
    }
}

/// Takes back [`prepare_update`], for an update that is not installed now.
pub fn discard_prepared(staged: Option<&Path>) {
    if let Some(path) = staged {
        remove(path);
    }
}

// -------------------------------------------------------------------- start

/// Set by an AppImage's runtime or by the desktop for the running copy only.
const OWN_VARIABLES: [&str; 6] = ["APPIMAGE", "APPDIR", "ARGV0", "OWD", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID"];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    /// The user has not answered the permission prompt.
    Waiting,
    /// The installer waits for Lite to close.
    Ready,
    /// Nothing was installed, and nothing will be.
    Failed,
}

/// How an installer says that it has permission.
enum Signal {
    /// Setup makes a mutex of this name.
    Mutex(String),
    /// The script writes READY.
    Output(Arc<AtomicBool>),
    /// It needs none.
    Running,
}

/// The started installer, seen from the Lite that waits to close.
pub struct RunningInstall {
    child: Child,
    signal: Signal,
    log: Option<PathBuf>,
}

impl RunningInstall {
    /// Never blocks.
    pub fn state(&mut self) -> State {
        let ended = !matches!(self.child.try_wait(), Ok(None));
        let ready = match &self.signal {
            Signal::Mutex(name) => mutex_exists(name),
            Signal::Output(ready) => ready.load(Ordering::Relaxed),
            Signal::Running => !ended,
        };
        match (ready, ended) {
            (true, _) => State::Ready,
            (false, true) => State::Failed,
            (false, false) => State::Waiting,
        }
    }

    pub fn log_text(&self) -> String {
        self.log.as_deref().map(read_log).unwrap_or_default()
    }
}

/// The end of the package manager's messages; empty without any.
pub fn read_log(path: &Path) -> String {
    const LIMIT: usize = 600;
    let text = std::fs::read(path).map(|b| String::from_utf8_lossy(&b).trim().to_owned()).unwrap_or_default();
    match text.chars().count() {
        n if n > LIMIT => format!("...{}", text.chars().skip(n - LIMIT).collect::<String>()),
        _ => text,
    }
}

/// The mutex Setup makes once it runs with permission (`in_app_update.iss`).
fn windows_ready_name(pid: u32) -> String {
    format!("e-CALLISTO-update-{pid}")
}

/// Setup shows its progress, but asks nothing. Errors are still shown.
fn windows_arguments(target: &Path, pid: u32) -> [String; 5] {
    [
        "/SILENT".into(),
        "/NORESTART".into(),
        "/NOCANCEL".into(),
        format!("/UPDATEPID={pid}"),
        format!("/DIR={}", target.display()),
    ]
}

#[cfg(windows)]
fn mutex_exists(name: &str) -> bool {
    use windows_sys::Win32::Foundation::{CloseHandle, ERROR_ACCESS_DENIED, GetLastError};
    use windows_sys::Win32::System::Threading::{OpenMutexW, SYNCHRONIZATION_SYNCHRONIZE};
    let wide: Vec<u16> = name.encode_utf16().chain([0]).collect();
    // SAFETY: `wide` ends with a zero and outlives the call, and the handle is closed once.
    unsafe {
        let handle = OpenMutexW(SYNCHRONIZATION_SYNCHRONIZE, 0, wide.as_ptr());
        if !handle.is_null() {
            CloseHandle(handle);
            return true;
        }
        // Setup runs as administrator: Lite may not open its mutex, only see it.
        GetLastError() == ERROR_ACCESS_DENIED
    }
}

#[cfg(not(windows))]
fn mutex_exists(_name: &str) -> bool {
    false
}

fn spawn(command: &mut Command, stdout: Stdio) -> Result<Child> {
    for name in OWN_VARIABLES {
        command.env_remove(name);
    }
    // Ctrl+C in the terminal that started Lite must not stop the installer.
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(command, 0);
    Ok(command.stdin(Stdio::null()).stdout(stdout).stderr(Stdio::null()).spawn()?)
}

fn shell(script: &str, arguments: &[&str]) -> Command {
    let mut command = Command::new("/bin/sh");
    command.arg("-c").arg(script.replace("\r\n", "\n")).arg("sh").args(arguments).current_dir("/");
    command
}

/// Starts the installation, which waits for the process `pid` (Lite) to end.
/// The file is checked once more, because it may have waited on the disk
/// while the user saved a project.
pub fn start_install(
    plan: &InstallPlan,
    update: &Path,
    sha256: &str,
    staged: Option<&Path>,
    pid: u32,
) -> Result<RunningInstall> {
    start_with(plan, update, sha256, staged, pid, &[])
}

/// [`start_install`] with more variables for the installer (tests).
fn start_with(
    plan: &InstallPlan,
    update: &Path,
    sha256: &str,
    staged: Option<&Path>,
    pid: u32,
    environment: &[(&str, &str)],
) -> Result<RunningInstall> {
    check(update, sha256)?;
    let environment = environment.iter().copied();
    let id = pid.to_string();
    let (target, executable) = (plan.target.to_string_lossy(), plan.executable.to_string_lossy());
    let running = |child| RunningInstall { child, signal: Signal::Running, log: None };
    match plan.method {
        Method::Windows => {
            let mut command = Command::new(update);
            command.args(windows_arguments(&plan.target, pid)).envs(environment);
            if let Some(folder) = update.parent() {
                command.current_dir(folder);
            }
            let child = spawn(&mut command, Stdio::null())?;
            Ok(RunningInstall { child, signal: Signal::Mutex(windows_ready_name(pid)), log: None })
        }
        Method::Package(package) => {
            let log = update.with_file_name("install.log");
            let kind = if package == Package::Rpm { "rpm" } else { "deb" };
            let mut command = shell(
                LINUX_PACKAGE_SCRIPT,
                &[
                    &LINUX_ROOT_SCRIPT.replace("\r\n", "\n"),
                    &id,
                    &update.to_string_lossy(),
                    &sha256.trim().to_lowercase(),
                    kind,
                    &log.to_string_lossy(),
                    &executable,
                ],
            );
            let mut child = spawn(command.envs(environment), Stdio::piped())?;
            let ready = Arc::new(AtomicBool::new(false));
            if let Some(output) = child.stdout.take() {
                let ready = ready.clone();
                std::thread::spawn(move || {
                    for line in BufReader::new(output).lines().map_while(|line| line.ok()) {
                        if line.trim() == "READY" {
                            ready.store(true, Ordering::Relaxed);
                        }
                    }
                });
            }
            Ok(RunningInstall { child, signal: Signal::Output(ready), log: Some(log) })
        }
        Method::AppImage => {
            // The running copy keeps its open file; the name now leads to the new one.
            std::fs::rename(staged.context("The update is not prepared.")?, &plan.target)?;
            spawn(shell(REOPEN_SCRIPT, &[&id, &executable]).envs(environment), Stdio::null()).map(running)
        }
        Method::MacOs => {
            let staged = staged.context("The update is not prepared.")?.to_string_lossy();
            let previous = hidden_sibling(&plan.target, "previous");
            let arguments = [&*id, &*staged, &*target, &*previous.to_string_lossy(), "/usr/bin/open", &*executable];
            spawn(shell(MACOS_SCRIPT, &arguments).envs(environment), Stdio::null()).map(running)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{Duration, Instant};

    /// An empty folder with a space in its name, as in Program Files.
    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("callisto lite install {name} {}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        // As install_plan() finds it: macOS' temporary folder is a link.
        if cfg!(windows) { dir } else { dir.canonicalize().unwrap() }
    }

    fn wait_for(mut condition: impl FnMut() -> bool) -> bool {
        let end = Instant::now() + Duration::from_secs(30);
        while Instant::now() < end {
            if condition() {
                return true;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        false
    }

    fn decided(install: &mut RunningInstall) -> State {
        wait_for(|| install.state() != State::Waiting);
        install.state()
    }

    fn copy_of<'a>(platform: Platform, executable: &Path, has_command: &'a dyn Fn(&str) -> bool) -> Copy<'a> {
        let executable = executable.to_path_buf();
        Copy { platform, executable, appimage: None, package: Package::Deb, has_command }
    }

    #[test]
    fn only_an_installed_copy_can_be_replaced() {
        // This test program: built by cargo, not installed.
        assert_eq!(install_plan(), None);
        let dir = scratch("plan");

        let exe = dir.join("Lite.exe");
        std::fs::write(&exe, "").unwrap();
        let windows = copy_of(Platform::Windows, &exe, &|_| true);
        assert_eq!(plan_for(&windows), None, "a copied folder");
        std::fs::write(dir.join("unins000.exe"), "").unwrap();
        let plan = plan_for(&windows).unwrap();
        assert_eq!((plan.method, &plan.target, &plan.executable), (Method::Windows, &dir, &exe));

        let bundle = dir.join("Lite.app");
        let inside = bundle.join("Contents").join("MacOS").join("callisto-lite");
        std::fs::create_dir_all(inside.parent().unwrap()).unwrap();
        std::fs::write(&inside, "").unwrap();
        let plan = plan_for(&copy_of(Platform::MacOs, &inside, &|_| true)).unwrap();
        assert_eq!((plan.method, &plan.target, &plan.executable), (Method::MacOs, &bundle, &bundle));
        assert_eq!(plan_for(&copy_of(Platform::MacOs, &exe, &|_| true)), None, "not in an .app");

        let image = dir.join("Lite.AppImage");
        std::fs::write(&image, "").unwrap();
        let mounted = Copy { appimage: Some(image.clone()), ..copy_of(Platform::Linux, &exe, &|_| false) };
        let plan = plan_for(&mounted).unwrap();
        assert_eq!((plan.method, plan.target), (Method::AppImage, image.canonicalize().unwrap()));
        let gone = Copy { appimage: Some(dir.join("gone")), ..copy_of(Platform::Linux, &exe, &|_| false) };
        assert_eq!(plan_for(&gone), None);
        // Nothing of the write tests is left.
        assert!(std::fs::read_dir(&dir).unwrap().flatten().all(|e| !e.file_name().to_string_lossy().starts_with('.')));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn linux_packages_need_pkexec_and_a_package_manager() {
        let installed = Path::new(LINUX_INSTALLED_EXECUTABLE);
        let method = |package, commands: &'static [&'static str], exe: &Path| {
            let has = |name: &str| commands.contains(&name);
            plan_for(&Copy { package, ..copy_of(Platform::Linux, exe, &has) }).map(|plan| plan.method)
        };
        assert_eq!(method(Package::Deb, &["pkexec", "apt-get"], installed), Some(Method::Package(Package::Deb)));
        assert_eq!(method(Package::Rpm, &["pkexec", "zypper"], installed), Some(Method::Package(Package::Rpm)));
        assert_eq!(method(Package::Rpm, &["pkexec", "apt-get"], installed), None);
        assert_eq!(method(Package::Deb, &["apt-get"], installed), None);
        assert_eq!(method(Package::Deb, &["pkexec", "apt-get"], Path::new("/home/me/lite")), None);
    }

    #[test]
    fn names_and_checksums() {
        assert_eq!(safe_file_name("setup.exe"), Some("setup.exe"));
        assert_eq!(safe_file_name("../../evil.exe"), Some("evil.exe"));
        assert_eq!(safe_file_name("a\\b\\c.exe"), Some("c.exe"));
        for name in ["", "..", "x/", " "] {
            assert_eq!(safe_file_name(name), None, "{name:?}");
        }
        let dir = scratch("checksum");
        let path = dir.join("abc");
        std::fs::write(&path, "abc").unwrap();
        let hash = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
        assert_eq!(file_sha256(&path).unwrap(), hash);
        // Already there: used without a download, also with the digits in capitals.
        let nobody = "https://127.0.0.1:1/abc";
        assert!(download_update(nobody, &path, &hash.to_uppercase(), &mut |_, _| {}, &|| false).unwrap());
        // Nothing is asked for without HTTPS or a checksum.
        for (url, sha256) in [("http://127.0.0.1:1/abc", hash), (nobody, ""), (nobody, "zz")] {
            let error = download_update(url, &path, sha256, &mut |_, _| {}, &|| false).unwrap_err();
            assert_eq!(error.to_string(), CHECKSUM_MESSAGE);
        }
        // Changed on the disk: not started, and deleted.
        std::fs::write(&path, "changed").unwrap();
        let plan = InstallPlan { method: Method::Windows, target: dir.clone(), executable: path.clone() };
        assert!(start_install(&plan, &path, hash, None, 1).is_err_and(|e| e.to_string() == CHECKSUM_MESSAGE));
        assert!(!path.exists());

        for name in ["old.exe", "new.exe", "install.log"] {
            std::fs::write(dir.join(name), "").unwrap();
        }
        clear_updates(&dir, "new.exe");
        let left: Vec<_> = std::fs::read_dir(&dir).unwrap().flatten().map(|e| e.file_name()).collect();
        assert_eq!(left, ["new.exe"]);
        clear_updates(&dir.join("missing"), "");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_download_is_checked() {
        use std::io::Write;
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/setup.exe", listener.local_addr().unwrap());
        std::thread::spawn(move || {
            for mut stream in listener.incoming().flatten() {
                let mut reader = BufReader::new(stream.try_clone().unwrap());
                let mut line = String::new();
                while reader.read_line(&mut line).is_ok_and(|n| n > 2) {
                    line.clear();
                }
                let _ = stream.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\nConnection: close\r\n\r\nabc");
            }
        });
        let dir = scratch("download");
        let path = dir.join("updates").join("setup.exe");
        let hash = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
        let error = fetch(&url, &path, &hash.replace('b', "c"), &mut |_, _| {}, &|| false).unwrap_err();
        assert_eq!(error.to_string(), CHECKSUM_MESSAGE);
        assert!(!path.exists(), "a damaged file is deleted");
        assert!(!fetch(&url, &path, hash, &mut |_, _| {}, &|| true).unwrap(), "cancelled");
        assert!(!path.exists());
        assert!(fetch(&url, &path, hash, &mut |_, _| {}, &|| false).unwrap());
        assert_eq!(std::fs::read(&path).unwrap(), b"abc");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_long_log_keeps_its_end() {
        let dir = scratch("log");
        let path = dir.join("install.log");
        assert_eq!(read_log(&path), "");
        std::fs::write(&path, format!("{}\nE: broken packages\n", "x".repeat(900))).unwrap();
        let text = read_log(&path);
        assert!(text.starts_with("...x") && text.ends_with("E: broken packages") && text.len() == 603, "{text}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// A stand-in for Setup: it makes the mutex once it "has permission".
    #[cfg(windows)]
    #[test]
    fn windows_setup_gives_the_word_to_close() {
        let dir = scratch("windows");
        let setup = dir.join("setup.cmd");
        let pid = std::process::id();
        std::fs::write(
            &setup,
            format!(
                "@echo %*>\"%~dp0arguments.txt\"\r\n@powershell -NoProfile -Command \"while (-not (Test-Path allow.txt)) \
                 {{ Start-Sleep -Milliseconds 50 }}; $m = New-Object System.Threading.Mutex($false, '{}'); \
                 while (-not (Test-Path close.txt)) {{ Start-Sleep -Milliseconds 50 }}\"\r\n",
                windows_ready_name(pid)
            ),
        )
        .unwrap();
        let plan = InstallPlan { method: Method::Windows, target: dir.clone(), executable: dir.join("Lite.exe") };
        let mut install = start_install(&plan, &setup, &file_sha256(&setup).unwrap(), None, pid).unwrap();
        assert!(wait_for(|| dir.join("arguments.txt").is_file()));
        assert_eq!(install.state(), State::Waiting);
        std::fs::write(dir.join("allow.txt"), "").unwrap();
        assert_eq!(decided(&mut install), State::Ready);
        std::fs::write(dir.join("close.txt"), "").unwrap();
        assert!(wait_for(|| install.state() == State::Failed), "ended, and the mutex is gone");
        let arguments = std::fs::read_to_string(dir.join("arguments.txt")).unwrap();
        assert_eq!(
            // A batch file is given more quotes than a program.
            arguments.trim().replace('"', ""),
            format!("/SILENT /NORESTART /NOCANCEL /UPDATEPID={pid} /DIR={}", dir.display())
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// A running program in the place of Lite, until it is told to close.
    #[cfg(unix)]
    struct Running(Child);

    #[cfg(unix)]
    impl Running {
        fn new() -> Self {
            Running(Command::new("sleep").arg("120").spawn().unwrap())
        }

        fn close(&mut self) {
            let _ = self.0.kill();
            let _ = self.0.wait();
        }
    }

    #[cfg(unix)]
    impl Drop for Running {
        fn drop(&mut self) {
            self.close();
        }
    }

    #[cfg(unix)]
    fn tool(path: &Path, body: &str) {
        std::fs::write(path, format!("#!/bin/sh\n{body}\n")).unwrap();
        make_executable(path).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn an_appimage_is_replaced_and_opened_again() {
        let dir = scratch("appimage");
        let (image, update, opened) = (dir.join("Lite.AppImage"), dir.join("new.AppImage"), dir.join("opened"));
        tool(&image, "exit 1");
        std::fs::write(&update, format!("#!/bin/sh\necho \"$APPIMAGE\" > '{}'\n", opened.display())).unwrap();
        let plan = InstallPlan { method: Method::AppImage, target: image.clone(), executable: image.clone() };
        let staged = prepare_update(&plan, &update).unwrap().unwrap();
        assert!(std::fs::read_to_string(&image).unwrap().contains("exit 1"));
        let mut lite = Running::new();
        let hash = file_sha256(&update).unwrap();
        let mut install = start_install(&plan, &update, &hash, Some(&staged), lite.0.id()).unwrap();
        assert_eq!(install.state(), State::Ready);
        std::thread::sleep(Duration::from_millis(800));
        assert!(!opened.exists(), "Lite is still open");
        lite.close();
        assert!(wait_for(|| opened.exists()));
        assert!(!staged.exists());
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// The package scripts, with stand-ins for `pkexec` and `apt-get`.
    #[cfg(target_os = "linux")]
    #[test]
    fn a_linux_package_is_installed_once_lite_has_closed() {
        let dir = scratch("package");
        let tools = dir.join("tools");
        std::fs::create_dir_all(&tools).unwrap();
        let (exe, package) = (dir.join("lite"), dir.join("update.deb"));
        let (opened, record) = (dir.join("opened"), dir.join("installed"));
        tool(&exe, &format!("echo open > '{}'", opened.display()));
        tool(&tools.join("apt-get"), &format!("for last; do :; done\ncat \"$last\" > '{}'", record.display()));
        std::fs::write(&package, "new package").unwrap();
        let path = format!("{}:{}", tools.display(), std::env::var("PATH").unwrap());
        let plan = InstallPlan { method: Method::Package(Package::Deb), target: exe.clone(), executable: exe.clone() };
        let hash = file_sha256(&package).unwrap();
        let mut lite = Running::new();
        let start = |pid| start_with(&plan, &package, &hash, None, pid, &[("PATH", &path)]).unwrap();

        tool(&tools.join("pkexec"), "echo 'Request dismissed' >&2; exit 126");
        let mut refused = start(lite.0.id());
        assert_eq!(decided(&mut refused), State::Failed);
        assert_eq!(refused.log_text(), "Request dismissed");
        assert!(package.exists() && !record.exists() && !opened.exists());

        // The script sets its own PATH, which does not have the stand-ins.
        let own_path = format!("s|^PATH=/usr/sbin|PATH='{}':/usr/sbin|", tools.display());
        tool(
            &tools.join("pkexec"),
            &format!("script=$(printf '%s' \"$3\" | sed \"{own_path}\")\nshift 3\nexec /bin/sh -c \"$script\" \"$@\""),
        );
        let mut install = start(lite.0.id());
        assert_eq!(decided(&mut install), State::Ready, "{}", install.log_text());
        std::thread::sleep(Duration::from_millis(800));
        assert!(!record.exists() && !opened.exists(), "Lite is still open");
        lite.close();
        assert!(wait_for(|| opened.exists()), "{}", install.log_text());
        assert_eq!(std::fs::read_to_string(&record).unwrap(), "new package");
        assert!(!package.exists());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn a_macos_app_is_replaced_from_the_disk_image() {
        let dir = scratch("macos");
        let app = |folder: &str, version: &str, identifier: &str| {
            let bundle = dir.join(folder).join("Stand In.app");
            let program = bundle.join("Contents").join("MacOS").join("standin");
            std::fs::create_dir_all(program.parent().unwrap()).unwrap();
            tool(&program, "exit 0");
            let plist = format!(
                "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<plist version=\"1.0\"><dict>\
                 <key>CFBundleIdentifier</key><string>{identifier}</string>\
                 <key>CFBundleExecutable</key><string>standin</string><key>CFBundlePackageType</key><string>APPL</string>\
                 <key>CFBundleShortVersionString</key><string>{version}</string><key>LSUIElement</key><true/></dict></plist>"
            );
            std::fs::write(bundle.join("Contents").join("Info.plist"), plist).unwrap();
            run("codesign", &["--force", "--deep", "--sign", "-", &bundle.to_string_lossy()]).unwrap();
            bundle
        };
        let image = |folder: &str| {
            let path = dir.join(format!("{folder}.dmg"));
            let from = dir.join(folder);
            run(
                "hdiutil",
                &[
                    "create",
                    "-quiet",
                    "-srcfolder",
                    &from.to_string_lossy(),
                    "-format",
                    "UDZO",
                    &path.to_string_lossy(),
                ],
            )
            .unwrap();
            path
        };
        let version = |bundle: &Path| std::fs::read_to_string(bundle.join("Contents").join("Info.plist")).unwrap();
        let installed = app("Applications", "1.0", "org.example.standin");
        app("release", "2.0", "org.example.standin");
        app("other", "3.0", "org.example.other");
        let plan = InstallPlan { method: Method::MacOs, target: installed.clone(), executable: installed.clone() };

        assert!(prepare_update(&plan, &image("other")).is_err_and(|e| e.to_string() == NO_APP_MESSAGE));
        let update = image("release");
        let staged = prepare_update(&plan, &update).unwrap().unwrap();
        let mut lite = Running::new();
        let hash = file_sha256(&update).unwrap();
        let mut install = start_install(&plan, &update, &hash, Some(&staged), lite.0.id()).unwrap();
        assert_eq!(install.state(), State::Ready);
        std::thread::sleep(Duration::from_millis(800));
        assert!(version(&installed).contains("1.0"), "Lite is still open");
        lite.close();
        assert!(wait_for(|| install.state() == State::Failed), "the script has ended");
        assert!(version(&installed).contains("<string>2.0</string>"));
        assert_eq!(std::fs::read_dir(installed.parent().unwrap()).unwrap().count(), 1);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
