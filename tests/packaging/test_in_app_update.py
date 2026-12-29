"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Real updates of a small stand-in app: a running program is replaced and opened
again by the code that the app itself uses.

* Windows: an Inno Setup installer made from the app's own script, with another
  AppId, without administrator rights and into a temporary folder. Needs Inno
  Setup 6; skipped without it.
* Linux: the package scripts with stand-ins for pkexec and apt-get, and the AppImage.
* macOS: a disk image with a small signed app.
"""

from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("requests")

from src.backend.services import update_installer as installer

ROOT = Path(__file__).resolve().parents[2]
FULL_ISS = ROOT / "packaging" / "windows" / "FITS_Analyzer_InnoSetup.iss"
LITE_ISS = ROOT / "lite" / "packaging" / "windows" / "Lite_InnoSetup.iss"
LITE_SCRIPTS = ROOT / "lite" / "crates" / "callisto-core" / "src" / "update_scripts"

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
on_linux = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")
on_macos = pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")


def wait_for(condition, timeout=60.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


def test_lite_runs_the_same_scripts():
    for name, script in (
        ("linux_root.sh", installer.LINUX_ROOT_SCRIPT),
        ("linux_package.sh", installer.LINUX_PACKAGE_SCRIPT),
        ("reopen.sh", installer.REOPEN_SCRIPT),
        ("macos.sh", installer.MACOS_SCRIPT),
    ):
        text = (LITE_SCRIPTS / name).read_text(encoding="utf-8")
        assert text.strip() == script.strip(), name


@pytest.mark.parametrize("script", [FULL_ISS, LITE_ISS], ids=["full", "lite"])
def test_both_windows_installers_can_update_from_inside_the_app(script):
    text = script.read_text(encoding="utf-8")
    assert r'#include AddBackslash(RepoRoot) + "packaging\windows\in_app_update.iss"' in text
    # Its own functions would clash with the shared ones.
    assert "[Code]" not in text


# ------------------------------------------------------------------ Windows

APP_SOURCE = r"""
using System; using System.IO; using System.Threading; using System.Diagnostics;
class StandIn {
    static void Main(string[] args) {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        if (args.Length > 0) {  // the running app, until it is told to close
            while (!File.Exists(Path.Combine(folder, "close.txt"))) Thread.Sleep(50);
            return;
        }
        File.WriteAllText(Path.Combine(folder, "opened.txt"), File.ReadAllText(Path.Combine(folder, "version.txt")));
    }
}
"""


def _iscc():
    found = shutil.which("iscc")
    if found:
        return found
    for folder in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        path = Path(folder) / "Inno Setup 6" / "ISCC.exe"
        if folder and path.is_file():
            return str(path)
    return None


def _csc():
    path = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    return str(path) if path.is_file() else None


def _test_installer(source: Path) -> str:
    """The app's installer script, made harmless: nothing of it reaches the real installation."""
    text = source.read_text(encoding="utf-8")
    text, ids = re.subn(r"AppId=\{\{[0-9A-F-]+\}", "AppId={{0DDBA11C-A111-5700-7E57-0123456789AB}", text)
    text, rights = re.subn(r"PrivilegesRequired=admin", "PrivilegesRequired=lowest\nUninstallable=no", text)
    text, icons = re.subn(r"\[Icons\].*?(?=\[Run\])", "", text, flags=re.DOTALL)
    text, packing = re.subn(r"Compression=lzma2", "Compression=none", text)
    assert (ids, rights, icons, packing) == (1, 1, 1, 1)
    return text


@pytest.fixture(scope="module")
def stand_in(tmp_path_factory):
    """The stand-in app's program, compiled once."""
    iscc, csc = _iscc(), _csc()
    if not iscc or not csc:
        pytest.skip("needs Inno Setup 6 and the .NET Framework compiler")
    folder = tmp_path_factory.mktemp("stand_in")
    source, program = folder / "app.cs", folder / "app.exe"
    source.write_text(APP_SOURCE, encoding="utf-8")
    subprocess.run([csc, "/nologo", "/target:winexe", f"/out:{program}", str(source)], check=True)
    return iscc, program


@pytest.fixture
def windows_app(tmp_path, stand_in):
    iscc, program = stand_in

    def build(script: Path):
        text = _test_installer(script)
        name = re.search(r'#define AppExeName "([^"]+)"', text).group(1)
        # A folder with a space, as in Program Files.
        installed, new = tmp_path / "installed app", tmp_path / "new"
        for folder, version in ((installed, "old"), (new, "new")):
            folder.mkdir()
            (folder / "version.txt").write_text(version, encoding="utf-8")
            shutil.copy(program, folder / name)
        iss = tmp_path / "test.iss"
        iss.write_text(text, encoding="utf-8")
        done = subprocess.run(
            [iscc, "/Q", f"/O{tmp_path}", "/Fsetup", f"/DRepoRoot={ROOT}", f"/DDistDir={new}", f"/DStageDir={new}", str(iss)],
            capture_output=True, text=True, check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        return installed, installed / name, tmp_path / "setup.exe"

    return build


@on_windows
@pytest.mark.parametrize("script", [FULL_ISS, LITE_ISS], ids=["full", "lite"])
def test_windows_setup_waits_for_the_app_and_opens_the_new_one(windows_app, script):
    installed, exe, setup = windows_app(script)
    app = subprocess.Popen([str(exe), "--stay"])
    try:
        plan = installer.InstallPlan(installer.METHOD_WINDOWS, str(installed), str(exe))
        running = installer.start_install(plan, setup, installer.file_sha256(setup), pid=app.pid)
        assert installer.wait_until_decided(running, 60) == installer.STATE_READY
        # Setup has permission now, and still leaves the open app alone.
        time.sleep(1.5)
        assert app.poll() is None
        assert running.process.poll() is None
        assert (installed / "version.txt").read_text(encoding="utf-8") == "old"

        (installed / "close.txt").write_text("", encoding="utf-8")
        assert app.wait(10) == 0
        assert wait_for((installed / "opened.txt").exists)
        assert wait_for(lambda: (installed / "opened.txt").read_text(encoding="utf-8") == "new", 5)
        assert running.process.wait(30) == 0
    finally:
        app.kill()


@on_windows
def test_windows_setup_that_stops_opens_the_old_app_again(windows_app, monkeypatch):
    installed, exe, setup = windows_app(FULL_ISS)
    # Setup stops at a write-protected file. The app lets it say so; here nobody could answer.
    (installed / "version.txt").chmod(0o444)
    arguments = installer.windows_arguments
    monkeypatch.setattr(installer, "windows_arguments", lambda *a: [*arguments(*a), "/SUPPRESSMSGBOXES"])
    app = subprocess.Popen([str(exe), "--stay"])
    try:
        plan = installer.InstallPlan(installer.METHOD_WINDOWS, str(installed), str(exe))
        running = installer.start_install(plan, setup, installer.file_sha256(setup), pid=app.pid)
        assert installer.wait_until_decided(running, 60) == installer.STATE_READY
        (installed / "close.txt").write_text("", encoding="utf-8")
        assert wait_for((installed / "opened.txt").exists)
        assert wait_for(lambda: (installed / "opened.txt").read_text(encoding="utf-8") == "old", 5)
        assert running.process.wait(30) != 0
    finally:
        app.kill()


@on_windows
def test_windows_setup_that_ends_without_permission_is_a_failure(tmp_path):
    ended = subprocess.Popen(["cmd", "/c", "exit 2"])
    running = installer.RunningInstall(ended, ready_name=installer.windows_ready_name(ended.pid))
    assert installer.wait_until_decided(running, 20) == installer.STATE_FAILED


# -------------------------------------------------------------------- Linux


@pytest.fixture
def linux_app(tmp_path, monkeypatch):
    """A running stand-in app, and stand-ins for the programs that need root."""
    tools = tmp_path / "tools"
    tools.mkdir()
    app, opened, record = tmp_path / "app", tmp_path / "opened", tmp_path / "installed"

    def tool(name, body):
        path = tools / name
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    app.write_text(f'#!/bin/sh\necho open > "{opened}"\n', encoding="utf-8")
    app.chmod(0o755)
    tool("pkexec", 'exec "$@"')
    # The last argument is the package, in the folder that only root can write to.
    tool("apt-get", f'for last; do :; done\ncat "$last" > "{record}"')
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    script = installer.LINUX_ROOT_SCRIPT
    assert "PATH=/usr/sbin" in script
    monkeypatch.setattr(installer, "LINUX_ROOT_SCRIPT", script.replace("PATH=/usr/sbin", f"PATH={tools}:/usr/sbin"))

    package = tmp_path / "update.deb"
    package.write_bytes(b"new package")
    running = subprocess.Popen(["sleep", "120"])

    class App:
        plan = installer.InstallPlan(installer.METHOD_PACKAGE, str(tmp_path), str(app), "deb")
        process = running

        def start(self, sha256=None):
            return installer.start_install(
                self.plan, package, sha256 or installer.file_sha256(package), pid=running.pid
            )

        def close(self):
            running.kill()
            running.wait()

    found = App()
    found.tool, found.opened, found.record, found.package = tool, opened, record, package
    yield found
    found.close()


@on_linux
def test_linux_package_waits_for_the_app_and_opens_it_again(linux_app):
    install = linux_app.start()
    assert installer.wait_until_decided(install, 20) == installer.STATE_READY
    time.sleep(1.0)
    assert not linux_app.record.exists() and not linux_app.opened.exists()
    linux_app.close()
    assert wait_for(linux_app.opened.exists, 20)
    assert linux_app.record.read_bytes() == b"new package"
    assert not linux_app.package.exists()


@on_linux
def test_linux_package_without_permission_changes_nothing(linux_app):
    linux_app.tool("pkexec", "echo 'Request dismissed' >&2; exit 126")
    install = linux_app.start()
    assert installer.wait_until_decided(install, 20) == installer.STATE_FAILED
    assert "Request dismissed" in install.log_text()
    time.sleep(0.5)
    assert not linux_app.record.exists() and not linux_app.opened.exists()
    assert linux_app.package.exists()


@on_linux
def test_linux_package_changed_after_the_check_is_not_installed(linux_app):
    # The user's own programs can write to the downloaded file until root has its copy.
    linux_app.tool("pkexec", f'echo other > "{linux_app.package}"\nexec "$@"')
    install = linux_app.start()
    assert installer.wait_until_decided(install, 20) == installer.STATE_FAILED
    assert not linux_app.record.exists()


@on_linux
def test_linux_app_opens_again_when_the_package_manager_fails(linux_app):
    linux_app.tool("apt-get", "echo 'E: broken packages' >&2; exit 100")
    install = linux_app.start()
    assert installer.wait_until_decided(install, 20) == installer.STATE_READY
    linux_app.close()
    assert wait_for(linux_app.opened.exists, 20)
    assert "broken packages" in install.log_text()
    assert linux_app.package.exists()


@on_linux
def test_appimage_is_replaced_and_opened_again(tmp_path):
    image, update, opened = tmp_path / "App.AppImage", tmp_path / "new.AppImage", tmp_path / "opened"
    image.write_text("old", encoding="utf-8")
    image.chmod(0o755)
    update.write_text(f'#!/bin/sh\necho new > "{opened}"\n', encoding="utf-8")
    plan = installer.InstallPlan(installer.METHOD_APPIMAGE, str(image), str(image))
    staged = installer.prepare_update(plan, update)
    assert image.read_text(encoding="utf-8") == "old"
    app = subprocess.Popen(["sleep", "120"])
    try:
        install = installer.start_install(plan, update, installer.file_sha256(update), staged, pid=app.pid)
        assert install.state() == installer.STATE_READY
        time.sleep(1.0)
        assert not opened.exists()
    finally:
        app.kill()
        app.wait()
    assert wait_for(opened.exists, 20)
    assert not Path(staged).exists()


# -------------------------------------------------------------------- macOS


def _macos_app(folder: Path, version: str, identifier: str = "org.example.standin") -> Path:
    bundle = folder / "Stand In.app"
    program = bundle / "Contents" / "MacOS" / "standin"
    program.parent.mkdir(parents=True)
    program.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    program.chmod(0o755)
    (bundle / "Contents" / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": identifier, "CFBundleExecutable": "standin", "CFBundleName": "Stand In",
        "CFBundlePackageType": "APPL", "CFBundleShortVersionString": version, "LSUIElement": True,
    }))
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(bundle)], check=True, capture_output=True)
    return bundle


def _disk_image(folder: Path, image: Path) -> Path:
    subprocess.run(
        ["hdiutil", "create", "-quiet", "-srcfolder", str(folder), "-format", "UDZO", str(image)], check=True
    )
    return image


def _macos_version(bundle: Path) -> str:
    return plistlib.loads((bundle / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"]


@on_macos
def test_macos_app_is_replaced_from_the_disk_image(tmp_path):
    installed = _macos_app(tmp_path / "Applications", "1.0")
    image = _disk_image(_macos_app(tmp_path / "release", "2.0").parent, tmp_path / "update.dmg")
    plan = installer.InstallPlan(installer.METHOD_MACOS, str(installed), str(installed))
    staged = installer.prepare_update(plan, image)
    assert _macos_version(installed) == "1.0"
    app = subprocess.Popen(["sleep", "120"])
    try:
        install = installer.start_install(plan, image, installer.file_sha256(image), staged, pid=app.pid)
        assert install.state() == installer.STATE_READY
        time.sleep(1.0)
        assert _macos_version(installed) == "1.0"
    finally:
        app.kill()
        app.wait()
    assert install.process.wait(60) is not None
    assert _macos_version(installed) == "2.0"
    assert [path.name for path in installed.parent.iterdir()] == [installed.name]


@on_macos
def test_macos_refuses_another_app(tmp_path):
    installed = _macos_app(tmp_path / "Applications", "1.0")
    other = _macos_app(tmp_path / "release", "2.0", identifier="org.example.other")
    image = _disk_image(other.parent, tmp_path / "update.dmg")
    plan = installer.InstallPlan(installer.METHOD_MACOS, str(installed), str(installed))
    with pytest.raises(installer.UpdateInstallError):
        installer.prepare_update(plan, image)
    assert [path.name for path in installed.parent.iterdir()] == [installed.name]
