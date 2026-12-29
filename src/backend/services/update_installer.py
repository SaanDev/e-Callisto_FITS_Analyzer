"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Installs an update from inside the app ("Update and Restart").

The steps, which ``src/ui/app/update_install.py`` runs:

1. :func:`install_plan`: how this copy can be replaced, or None when it cannot
   (a copy run from source, an app opened from its disk image, a folder
   without write access). Then the window offers the plain download only.
2. :func:`download_update`: the release's installer into the updates folder,
   checked against the SHA-256 that GitHub lists for it.
3. :func:`prepare_update`: unpacks what must be ready before the app closes.
4. :func:`start_install`: starts the installer. It asks for permission while
   the app is still open, and touches no file before the app has closed.
5. :meth:`RunningInstall.state` says when permission was given. Then the app
   closes, and the installer installs the update and opens the app again.

=============  ==============================================================
Copy           Installed by
=============  ==============================================================
Windows        the release's own installer, silently
               (``packaging/windows/in_app_update.iss``)
.deb, .rpm     the system's package manager, through ``pkexec``
AppImage       the new file takes the place of the old one
macOS          the new ``.app`` takes the place of the old one
=============  ==============================================================

Lite does the same in ``lite/crates/callisto-core/src/update_install.rs``, with
the same shell scripts (``tests/packaging/test_in_app_update.py`` compares them).
"""

from __future__ import annotations

import hashlib
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

from src.backend.services.update_checker import (
    PACKAGE_APPIMAGE,
    PACKAGE_RPM,
    linux_package_format,
)

METHOD_WINDOWS = "windows"
METHOD_PACKAGE = "package"
METHOD_APPIMAGE = "appimage"
METHOD_MACOS = "macos"

#: Where the .deb and the .rpm put the app.
LINUX_INSTALLED_EXECUTABLE = "/opt/e-callisto-fits-analyzer/e-callisto-fits-analyzer"

STATE_WAITING = "waiting"  # the user has not answered the permission prompt
STATE_READY = "ready"      # the installer waits for the app to close
STATE_FAILED = "failed"    # nothing was installed, and nothing will be

CHECKSUM_MESSAGE = "The downloaded file is damaged: it does not match the checksum of the release. It was deleted."
NO_APP_MESSAGE = "The disk image does not contain the app."
SIGNATURE_MESSAGE = "The signature of the new app is not valid."

# ------------------------------------------------------------------ scripts
#
# Kept as text and passed to ``sh -c``: a script file that the user can write
# must not be what runs as root. The same scripts are in Lite, in
# lite/crates/callisto-core/src/update_scripts/.

#: Runs as root. $1 the app's process, $2 the package, $3 its SHA-256, $4 deb or rpm.
#: The package is checked again in a folder that only root can write to.
LINUX_ROOT_SCRIPT = r"""
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
umask 022
dir=$(mktemp -d /var/tmp/e-callisto-update.XXXXXX) || exit 3
trap 'rm -rf "$dir"' EXIT
file="$dir/update.$4"
cp -- "$2" "$file" || exit 3
echo "$3  $file" | sha256sum -c - >&2 || exit 3
echo READY
exec 1>&2
n=0
while kill -0 "$1" 2>/dev/null; do
  n=$((n + 1))
  [ "$n" -gt 600 ] && exit 4
  sleep 0.5
done
if [ "$4" = deb ]; then
  if command -v apt-get >/dev/null 2>&1; then
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=120 install -y "$file"
  else
    dpkg -i "$file"
  fi
elif command -v dnf >/dev/null 2>&1; then
  dnf install -y "$file"
elif command -v zypper >/dev/null 2>&1; then
  zypper --non-interactive install --allow-unsigned-rpm "$file"
elif command -v yum >/dev/null 2>&1; then
  yum install -y "$file"
else
  rpm -U "$file"
fi
"""

#: $1 the script above, $2 to $5 its arguments, $6 the log, then the command that opens the app.
#: The app opens again even when the installation failed, and then says so.
LINUX_PACKAGE_SCRIPT = r"""
pkexec /bin/sh -c "$1" sh "$2" "$3" "$4" "$5" 2>"$6"
status=$?
kill -0 "$2" 2>/dev/null && exit "$status"
[ "$status" -eq 0 ] && rm -f -- "$3"
shift 6
exec "$@" </dev/null >/dev/null 2>&1
"""

#: $1 the app's process, then the command that opens the app.
REOPEN_SCRIPT = r"""
n=0
while kill -0 "$1" 2>/dev/null; do
  n=$((n + 1))
  [ "$n" -gt 600 ] && exit 4
  sleep 0.5
done
shift
exec "$@" </dev/null >/dev/null 2>&1
"""

#: $1 the app's process, $2 the new app, $3 the installed app, $4 where the old one waits,
#: then the command that opens the app. The old app comes back if the new one cannot take its place.
MACOS_SCRIPT = r"""
n=0
while kill -0 "$1" 2>/dev/null; do
  n=$((n + 1))
  [ "$n" -gt 600 ] && exit 4
  sleep 0.5
done
rm -rf "$4"
if mv "$3" "$4"; then
  if mv "$2" "$3"; then
    rm -rf "$4"
  else
    mv "$4" "$3"
  fi
fi
rm -rf "$2"
shift 4
exec "$@" </dev/null >/dev/null 2>&1
"""


class UpdateInstallError(RuntimeError):
    """An update could not be downloaded, prepared or started."""


# --------------------------------------------------------------------- plan


@dataclass(frozen=True)
class InstallPlan:
    """How this copy of the app is replaced."""

    method: str
    #: What is replaced: the program folder, the AppImage or the ``.app``.
    target: str
    #: What opens the app afterwards.
    executable: str
    #: ``deb`` or ``rpm``.
    package: str = ""


def _macos_bundle(executable: Path) -> Path | None:
    for parent in executable.parents:
        if parent.suffix == ".app":
            return parent
    return None


def _can_replace(path: Path) -> bool:
    return path.exists() and os.access(path.parent, os.W_OK | os.X_OK)


def install_plan(
    *,
    platform_name: str | None = None,
    executable: str | None = None,
    frozen: bool | None = None,
    environ: dict | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> InstallPlan | None:
    """How this copy can be replaced; None when only a download can be offered."""
    platform_name = sys.platform if platform_name is None else platform_name
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    environ = os.environ if environ is None else environ
    executable = sys.executable if executable is None else executable
    if not frozen or not executable:
        return None
    exe = Path(os.path.realpath(executable))

    if platform_name.startswith("win"):
        # The uninstaller lies beside an app that Setup installed. A copied
        # folder has none, and Setup would update another copy.
        if any(exe.parent.glob("unins*.exe")):
            return InstallPlan(METHOD_WINDOWS, str(exe.parent), str(exe))
        return None

    if platform_name == "darwin":
        bundle = _macos_bundle(exe)
        # A quarantined app runs from a hidden read-only copy until it is moved.
        if bundle is None or "/AppTranslocation/" in str(bundle) or not _can_replace(bundle):
            return None
        return InstallPlan(METHOD_MACOS, str(bundle), str(bundle))

    if platform_name.startswith("linux"):
        package = linux_package_format(str(exe), environ)
        if package == PACKAGE_APPIMAGE:
            image = Path(os.path.realpath(str(environ.get("APPIMAGE") or "").strip() or os.devnull))
            if not image.is_file() or not _can_replace(image):
                return None
            return InstallPlan(METHOD_APPIMAGE, str(image), str(image))
        if exe.as_posix() != LINUX_INSTALLED_EXECUTABLE or not which("pkexec"):
            return None
        managers = ("dnf", "zypper", "yum", "rpm") if package == PACKAGE_RPM else ("apt-get", "dpkg")
        if not any(which(name) for name in managers):
            return None
        return InstallPlan(METHOD_PACKAGE, str(exe.parent), str(exe), package)
    return None


# ----------------------------------------------------------------- download


def safe_file_name(name: str) -> str:
    """The release file's name without anything that could leave the updates folder."""
    base = re.split(r"[\\/]", str(name or ""))[-1].strip()
    return base if base and base not in {".", ".."} else ""


def file_sha256(path: str | Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def clear_updates(folder: str | Path, keep: str = "") -> None:
    """Delete downloaded updates, except the file named ``keep``."""
    try:
        entries = list(Path(folder).iterdir())
    except OSError:
        return
    for entry in entries:
        if entry.name == keep or not entry.is_file():
            continue
        try:
            entry.unlink()
        except OSError:
            pass  # still in use by the installer that just ran; next time


def download_update(
    url: str,
    destination: str | Path,
    sha256: str,
    *,
    progress: Callable[[int, int], None] = lambda _done, _total: None,
    cancelled: Callable[[], bool] = lambda: False,
    timeout: float = 30.0,
) -> bool:
    """Download a release file and check it. False when cancelled.

    A file that is already there with the right checksum is used as it is, so
    an update that was put off does not download twice.
    """
    destination = Path(destination)
    wanted = str(sha256 or "").strip().lower()
    if not str(url or "").startswith("https://") or not re.fullmatch(r"[0-9a-f]{64}", wanted):
        raise UpdateInstallError(CHECKSUM_MESSAGE)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        if file_sha256(destination) == wanted:
            return True
        destination.unlink()

    part = destination.with_name(destination.name + ".part")
    digest = hashlib.sha256()
    try:
        with requests.get(url, stream=True, timeout=timeout) as response:
            response.raise_for_status()
            try:
                total = max(0, int(str(response.headers.get("Content-Length") or "0").strip()))
            except ValueError:
                total = 0
            done = 0
            progress(done, total)
            with open(part, "wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    if cancelled():
                        return False
                    handle.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(done, total)
        if cancelled():
            return False
        if digest.hexdigest() != wanted:
            raise UpdateInstallError(CHECKSUM_MESSAGE)
        os.replace(part, destination)
        return True
    finally:
        # Left only by a stopped, failed or damaged download.
        part.unlink(missing_ok=True)


# ------------------------------------------------------------------ prepare


def _hidden_sibling(target: Path, label: str) -> Path:
    """A path beside ``target``, on the same disk, so that a rename can swap them."""
    return target.with_name(f".{target.name}.{label}")


def _run(arguments: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", check=False, env=child_environment(),
    )


def _checked(arguments: list[str]) -> None:
    done = _run(arguments)
    if done.returncode != 0:
        detail = done.stdout.strip().splitlines()
        raise UpdateInstallError(detail[-1] if detail else f"{arguments[0]}: {done.returncode}")


def _bundle_identifier(bundle: Path) -> str:
    try:
        with open(bundle / "Contents" / "Info.plist", "rb") as handle:
            return str(plistlib.load(handle).get("CFBundleIdentifier") or "")
    except (OSError, plistlib.InvalidFileException, ValueError):
        return ""


def _unpack_macos_app(image: Path, target: Path) -> Path:
    staged = _hidden_sibling(target, "update")
    shutil.rmtree(staged, ignore_errors=True)
    mount = Path(tempfile.mkdtemp(prefix="e-callisto-update-"))
    try:
        _checked(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mount), str(image)])
        try:
            wanted = _bundle_identifier(target)
            apps = [app for app in sorted(mount.glob("*.app")) if _bundle_identifier(app) == wanted]
            if not wanted or not apps:
                raise UpdateInstallError(NO_APP_MESSAGE)
            _checked(["ditto", str(apps[0]), str(staged)])
        finally:
            if _run(["hdiutil", "detach", str(mount)]).returncode != 0:
                _run(["hdiutil", "detach", "-force", str(mount)])
        if _run(["codesign", "--verify", "--deep", "--strict", str(staged)]).returncode != 0:
            raise UpdateInstallError(SIGNATURE_MESSAGE)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    finally:
        try:
            mount.rmdir()
        except OSError:
            pass
    return staged


def prepare_update(plan: InstallPlan, update: str | Path) -> str:
    """Put the new app beside the old one, where that is how it is installed.

    Returns its path; "" for the installers and packages, which need no
    preparation. The old app is not touched.
    """
    target = Path(plan.target)
    if plan.method == METHOD_APPIMAGE:
        staged = _hidden_sibling(target, "update")
        try:
            shutil.copyfile(update, staged)
            os.chmod(staged, os.stat(target).st_mode | 0o755)
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
        return str(staged)
    if plan.method == METHOD_MACOS:
        return str(_unpack_macos_app(Path(update), target))
    return ""


def discard_prepared(staged: str) -> None:
    """Take back :func:`prepare_update`, for an update that is not installed now."""
    if not staged:
        return
    path = Path(staged)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


# -------------------------------------------------------------------- start

#: Set by an AppImage's runtime or by py2app for the running copy only.
_OWN_VARIABLES = {
    "APPIMAGE", "APPDIR", "ARGV0", "OWD", "ARGVZERO", "EXECUTABLEPATH", "RESOURCEPATH",
    "PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE", "PYTHONOPTIMIZE", "__PYVENV_LAUNCHER__",
    "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID",
}


def child_environment(
    environ: dict | None = None, *, frozen: bool | None = None, folders: list[str] | None = None
) -> dict[str, str]:
    """The environment without what the packaged app set up for itself.

    The new copy starts from it. It must not find the libraries and the
    certificate file of the old one, which for an AppImage are gone by then.
    """
    environ = dict(os.environ if environ is None else environ)
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if not frozen:
        return environ
    if folders is None:
        folders = [str(getattr(sys, "_MEIPASS", "") or ""), os.path.dirname(sys.executable), environ.get("APPDIR", "")]
    own = [os.path.normcase(os.path.realpath(folder)) for folder in folders if folder]

    def is_own(entry: str) -> bool:
        if not os.path.isabs(entry):
            return False
        path = os.path.normcase(os.path.realpath(entry))
        return any(path == folder or path.startswith(folder + os.sep) for folder in own)

    clean: dict[str, str] = {}
    for name, value in environ.items():
        if name in _OWN_VARIABLES or name.startswith(("_PYI_", "_MEIPASS")) or name.endswith("_PATH_ORIG"):
            continue
        # PyInstaller keeps the user's own value under another name.
        original = environ.get(f"{name}_ORIG") if name.endswith("_PATH") else None
        if original is not None:
            clean[name] = original
            continue
        entries = value.split(os.pathsep)
        kept = [entry for entry in entries if not is_own(entry)]
        if len(kept) == len(entries):
            clean[name] = value
        elif kept:
            clean[name] = os.pathsep.join(kept)
    return clean


def windows_ready_name(pid: int) -> str:
    """The mutex Setup makes once it runs with permission (``in_app_update.iss``)."""
    return f"e-CALLISTO-update-{int(pid)}"


def windows_arguments(update: str, target: str, pid: int) -> list[str]:
    """Setup shows its progress, but asks nothing. Errors are still shown."""
    return [str(update), "/SILENT", "/NORESTART", "/NOCANCEL", f"/UPDATEPID={int(pid)}", f"/DIR={target}"]


def _windows_mutex_exists(name: str) -> bool:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.OpenMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenMutexW(0x00100000, False, name)  # SYNCHRONIZE
    if handle:
        kernel32.CloseHandle(handle)
        return True
    # Setup runs as administrator: the app may not open its mutex, only see it.
    return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED


class RunningInstall:
    """The started installer, seen from the app that waits to close."""

    def __init__(self, process: subprocess.Popen, *, ready_name: str = "", reads_ready: bool = False, log: str = ""):
        self.process = process
        self.log = log
        self._ready_name = ready_name
        self._reads_ready = reads_ready
        self._output = b""

    def state(self) -> str:
        """``waiting``, ``ready`` or ``failed``. Never blocks."""
        ended = self.process.poll() is not None
        if self._ready_name:
            if _windows_mutex_exists(self._ready_name):
                return STATE_READY
        elif self._reads_ready:
            try:
                self._output += os.read(self.process.stdout.fileno(), 4096)
            except BlockingIOError:
                pass
            except OSError:
                ended = True
            if b"READY" in self._output:
                return STATE_READY
        elif not ended:
            return STATE_READY
        return STATE_FAILED if ended else STATE_WAITING

    def log_text(self, limit: int = 600) -> str:
        return read_log(self.log, limit)


def read_log(path: str | Path, limit: int = 600) -> str:
    """The end of the package manager's messages."""
    if not path:
        return ""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    return text if len(text) <= limit else "..." + text[-limit:]


def _start_windows_setup(update: str, target: str, pid: int) -> subprocess.Popen:
    import ctypes

    # PyInstaller's library folder would be handed on to Setup.
    own_folder = str(getattr(sys, "_MEIPASS", "") or "") if getattr(sys, "frozen", False) else ""
    if own_folder:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        return subprocess.Popen(
            windows_arguments(update, target, pid), cwd=os.path.dirname(update), env=child_environment(),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
        )
    finally:
        if own_folder:
            ctypes.windll.kernel32.SetDllDirectoryW(own_folder)


def _start_script(script: str, *arguments: str, stdout=subprocess.DEVNULL) -> subprocess.Popen:
    return subprocess.Popen(
        ["/bin/sh", "-c", script, "sh", *arguments], cwd="/", env=child_environment(),
        stdin=subprocess.DEVNULL, stdout=stdout, stderr=subprocess.DEVNULL,
        close_fds=True, start_new_session=True,
    )


def start_install(
    plan: InstallPlan, update: str | Path, sha256: str, staged: str = "", *, pid: int | None = None
) -> RunningInstall:
    """Start the installation, which waits for this process to end.

    The file is checked once more, because it may have waited on the disk
    while the user saved a project.
    """
    update = str(update)
    pid = os.getpid() if pid is None else int(pid)
    if file_sha256(update) != str(sha256).strip().lower():
        Path(update).unlink(missing_ok=True)
        raise UpdateInstallError(CHECKSUM_MESSAGE)

    if plan.method == METHOD_WINDOWS:
        process = _start_windows_setup(update, plan.target, pid)
        return RunningInstall(process, ready_name=windows_ready_name(pid))

    if plan.method == METHOD_PACKAGE:
        log = os.path.join(os.path.dirname(update), "install.log")
        process = _start_script(
            LINUX_PACKAGE_SCRIPT, LINUX_ROOT_SCRIPT, str(pid), update, str(sha256).strip().lower(),
            plan.package, log, plan.executable, stdout=subprocess.PIPE,
        )
        os.set_blocking(process.stdout.fileno(), False)
        return RunningInstall(process, reads_ready=True, log=log)

    if plan.method == METHOD_APPIMAGE:
        # The running copy keeps its open file; the name now leads to the new one.
        os.replace(staged, plan.target)
        return RunningInstall(_start_script(REOPEN_SCRIPT, str(pid), plan.executable))

    if plan.method == METHOD_MACOS:
        previous = str(_hidden_sibling(Path(plan.target), "previous"))
        return RunningInstall(
            _start_script(MACOS_SCRIPT, str(pid), staged, plan.target, previous, "/usr/bin/open", plan.executable)
        )
    raise UpdateInstallError(f"Unknown installation method: {plan.method}")


def wait_until_decided(install: RunningInstall, timeout: float, interval: float = 0.1) -> str:
    """:meth:`RunningInstall.state` once it is no longer ``waiting`` (for tests and scripts)."""
    deadline = time.monotonic() + timeout
    while True:
        state = install.state()
        if state != STATE_WAITING or time.monotonic() >= deadline:
            return state
        time.sleep(interval)
