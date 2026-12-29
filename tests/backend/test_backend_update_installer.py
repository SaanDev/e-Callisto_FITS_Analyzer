"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

What "Update and Restart" decides, downloads and checks. The installations
themselves are in tests/packaging/test_in_app_update.py.
"""

import hashlib
import os
import sys

import pytest

import src.backend.services.update_checker as update_checker
import src.backend.services.update_installer as installer

CONTENT = b"installer" * 100_000


@pytest.fixture
def folder(tmp_path):
    """The updates folder; ``tmp_path`` itself also holds the test's settings."""
    path = tmp_path / "updates"
    path.mkdir()
    return path


SHA256 = hashlib.sha256(CONTENT).hexdigest()
URL = "https://example.invalid/e-CALLISTO_FITS_Analyzer_v9.9.9_Setup.exe"


class Response:
    def __init__(self, content=CONTENT, breaks_after=None):
        self.content, self.breaks_after = content, breaks_after
        self.headers = {"Content-Length": str(len(content))}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        for number, start in enumerate(range(0, len(self.content), chunk_size)):
            if number == self.breaks_after:
                raise OSError("connection lost")
            yield self.content[start:start + chunk_size]


def serve(monkeypatch, response):
    asked = []

    def get(url, **_kwargs):
        asked.append(url)
        return response

    monkeypatch.setattr(installer.requests, "get", get)
    return asked


# ------------------------------------------------------------- the release


def test_checksum_and_name_come_with_the_installer(monkeypatch):
    name = update_checker.installer_name("9.9.9", "windows")
    release = {
        "tag_name": "v9.9.9", "name": "v9.9.9", "html_url": "https://example.invalid/tag",
        "assets": [{"name": name, "browser_download_url": URL, "digest": f"sha256:{SHA256.upper()}"}],
    }
    monkeypatch.setattr(update_checker, "_github_get_json", lambda *_a, **_k: [release])
    result = update_checker.check_for_updates("3.4.0", system_name="Windows")
    assert (result.download_url, result.asset_name, result.asset_sha256) == (URL, name, SHA256)

    for digest in (None, "", "md5:abc", "sha256:1234", f"sha256:{SHA256}0"):
        release["assets"][0]["digest"] = digest
        result = update_checker.check_for_updates("3.4.0", system_name="Windows")
        assert result.update_available and result.asset_sha256 is None


# -------------------------------------------------------------------- plan


def test_a_copy_run_from_source_can_only_download():
    assert installer.install_plan(frozen=False) is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths")
def test_windows_needs_an_installed_copy(tmp_path):
    exe = tmp_path / "app.exe"
    exe.write_bytes(b"")
    found = {"platform_name": "win32", "executable": str(exe), "frozen": True, "environ": {}}
    assert installer.install_plan(**found) is None  # a copied folder
    (tmp_path / "unins000.exe").write_bytes(b"")
    plan = installer.install_plan(**found)
    assert (plan.method, plan.target) == (installer.METHOD_WINDOWS, os.path.realpath(tmp_path))


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths")
def test_linux_packages_need_pkexec_and_a_package_manager(monkeypatch):
    monkeypatch.setattr(installer, "linux_package_format", lambda *_a: "rpm")
    monkeypatch.setattr(installer.os.path, "realpath", lambda path: str(path))
    found = {"platform_name": "linux", "executable": installer.LINUX_INSTALLED_EXECUTABLE, "frozen": True, "environ": {}}

    def having(*names):
        return installer.install_plan(**found, which=lambda name: name if name in names else None)

    assert having("pkexec", "dnf").package == "rpm"
    assert having("dnf") is None
    assert having("pkexec", "apt-get") is None  # an .rpm install on a system without rpm tools
    monkeypatch.setattr(installer, "linux_package_format", lambda *_a: "deb")
    assert having("pkexec", "apt-get").package == "deb"
    # A copy in another folder is not the package's.
    assert installer.install_plan(**{**found, "executable": "/home/me/app"}, which=lambda name: name) is None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths")
def test_appimage_and_mac_app_need_a_folder_that_can_be_written_to(tmp_path, monkeypatch):
    image = tmp_path / "App.AppImage"
    image.write_bytes(b"")
    linux = {"platform_name": "linux", "executable": "/tmp/.mount/app", "frozen": True, "environ": {"APPIMAGE": str(image)}}
    exe = tmp_path / "The App.app" / "Contents" / "MacOS" / "app"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    macos = {"platform_name": "darwin", "executable": str(exe), "frozen": True, "environ": {}}
    assert installer.install_plan(**linux).target == os.path.realpath(image)
    assert installer.install_plan(**macos).target == os.path.realpath(tmp_path / "The App.app")
    monkeypatch.setattr(installer.os, "access", lambda *_a: False)  # a disk image, or another user's folder
    assert installer.install_plan(**linux) is None
    assert installer.install_plan(**macos) is None


# ---------------------------------------------------------------- download


def test_a_download_is_checked_and_used_again(tmp_path, monkeypatch):
    asked = serve(monkeypatch, Response())
    path, seen = tmp_path / "updates" / "setup.exe", []
    assert installer.download_update(URL, path, SHA256, progress=lambda *step: seen.append(step))
    assert path.read_bytes() == CONTENT
    assert seen[0] == (0, len(CONTENT)) and seen[-1] == (len(CONTENT), len(CONTENT))
    assert installer.download_update(URL, path, SHA256)
    assert asked == [URL]  # the second time it is already there
    path.write_bytes(b"something else")
    assert installer.download_update(URL, path, SHA256)
    assert path.read_bytes() == CONTENT and len(asked) == 2


@pytest.mark.parametrize("response", [Response(CONTENT[:-1] + b"X"), Response(CONTENT[:1000]), Response(breaks_after=2)],
                         ids=["changed", "cut short", "connection lost"])
def test_a_damaged_download_leaves_nothing(folder, monkeypatch, response):
    serve(monkeypatch, response)
    with pytest.raises((installer.UpdateInstallError, OSError)):
        installer.download_update(URL, folder / "setup.exe", SHA256)
    assert list(folder.iterdir()) == []


def test_a_cancelled_download_leaves_nothing(folder, monkeypatch):
    serve(monkeypatch, Response())
    seen = []
    done = installer.download_update(
        URL, folder / "setup.exe", SHA256, progress=lambda *step: seen.append(step), cancelled=lambda: len(seen) > 1
    )
    assert done is False
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("url, sha256", [(URL.replace("https", "http"), SHA256), (URL, ""), (URL, "zz")])
def test_nothing_is_downloaded_without_https_and_a_checksum(tmp_path, monkeypatch, url, sha256):
    asked = serve(monkeypatch, Response())
    with pytest.raises(installer.UpdateInstallError):
        installer.download_update(url, tmp_path / "setup.exe", sha256)
    assert asked == []


def test_a_file_changed_before_the_installation_is_not_started(tmp_path, monkeypatch):
    path = tmp_path / "setup.exe"
    path.write_bytes(b"changed on the disk")
    monkeypatch.setattr(installer.subprocess, "Popen", lambda *_a, **_k: pytest.fail("started a changed file"))
    plan = installer.InstallPlan(installer.METHOD_WINDOWS, str(tmp_path), str(tmp_path / "app.exe"))
    with pytest.raises(installer.UpdateInstallError):
        installer.start_install(plan, path, SHA256)
    assert not path.exists()


@pytest.mark.parametrize("name, safe", [
    ("setup.exe", "setup.exe"), ("../../evil.exe", "evil.exe"), ("a\\b\\c.exe", "c.exe"), ("..", ""), ("", ""), ("x/", ""),
])
def test_the_file_name_stays_in_the_updates_folder(name, safe):
    assert installer.safe_file_name(name) == safe


def test_old_downloads_are_cleared(folder):
    for name in ("old.exe", "new.exe", "install.log"):
        (folder / name).write_text("", encoding="utf-8")
    installer.clear_updates(folder, keep="new.exe")
    assert [path.name for path in folder.iterdir()] == ["new.exe"]
    installer.clear_updates(folder / "missing")


# ------------------------------------------------------------- environment


def test_the_new_copy_does_not_inherit_the_old_ones_folders(tmp_path):
    own, other = str(tmp_path / "app"), str(tmp_path / "other")
    clean = installer.child_environment(
        {
            "PATH": os.pathsep.join([other, own, os.path.join(own, "bin")]),
            "SSL_CERT_FILE": os.path.join(own, "cacert.pem"),
            "LD_LIBRARY_PATH": own, "LD_LIBRARY_PATH_ORIG": other,
            "_PYI_ARCHIVE_FILE": "x", "APPIMAGE": "/x.AppImage", "LANG": "de_DE.UTF-8", "OTHER": own + "-not-inside",
        },
        frozen=True, folders=[own],
    )
    assert clean == {"PATH": other, "LD_LIBRARY_PATH": other, "LANG": "de_DE.UTF-8", "OTHER": own + "-not-inside"}
    assert installer.child_environment({"LD_LIBRARY_PATH": "x"}, frozen=False) == {"LD_LIBRARY_PATH": "x"}
