"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import os
import platform
import re
import sys
import sysconfig
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

GITHUB_REPO = "SaanDev/e-Callisto_FITS_Analyzer"
GITHUB_API_BASE = f"https://api.github.com/repos/{GITHUB_REPO}"
GITHUB_RELEASES_LIST_URL = f"{GITHUB_API_BASE}/releases?per_page=50"

PLATFORM_WINDOWS = "windows"
PLATFORM_MACOS = "macos"
PLATFORM_LINUX = "linux"
PLATFORM_UNKNOWN = "unknown"

ARCH_X64 = "x64"
ARCH_ARM64 = "arm64"
ARCH_UNKNOWN = "unknown"

# Linux package types, from 3.4.0: the .deb (Debian, Ubuntu), the .rpm (Fedora,
# RHEL, openSUSE) and the AppImage (any distribution). An install takes its own
# type again (``linux_package_format``); every copy before 3.4.0 takes the .deb.
PACKAGE_DEB = "deb"
PACKAGE_RPM = "rpm"
PACKAGE_APPIMAGE = "appimage"
_PACKAGE_EXTENSIONS = {PACKAGE_DEB: ".deb", PACKAGE_RPM: ".rpm", PACKAGE_APPIMAGE: ".AppImage"}
# The file the .rpm and the AppImage put beside the app's executable, naming
# their type (packaging/linux/build_rpm_appimage_linux.sh). The .deb has none.
PACKAGE_FORMAT_FILE = "package-format"

# Platforms whose installers are built per CPU (from 3.3.0: x64 and arm64).
# macOS has the one Apple Silicon DMG, so its choice ignores the CPU.
_ARCH_AWARE_PLATFORMS = {PLATFORM_WINDOWS, PLATFORM_LINUX}

# Pre-release label directly after the numeric version: "-beta", "-beta2", "-rc1", "b1", "rc1", " Beta".
# Single-letter forms (a/b) must be attached or follow -/./_ so "3.1.0 a release" is not a match.
_PRERELEASE_SUFFIX_RE = re.compile(
    r"(?:[-_.\s]?(?:alpha|beta|preview|pre|rc|dev)|[-_.]?[ab])\d*(?![a-z])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class UpdateCheckResult:
    status: str
    current_version: str
    latest_version: str | None = None
    release_name: str | None = None
    release_url: str | None = None
    download_url: str | None = None
    published_at: str | None = None
    notes: str | None = None
    error: str | None = None
    # The installer behind download_url: its file name, and the SHA-256 GitHub
    # lists for it. None when the release has none for this copy.
    asset_name: str | None = None
    asset_sha256: str | None = None

    @property
    def update_available(self) -> bool:
        return self.status == "update_available"

    @property
    def is_error(self) -> bool:
        return self.status == "error"


def _extract_version_text(raw: str) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    text = text.lstrip("vV")
    match = re.search(r"\d+(?:\.\d+)*", text)
    if not match:
        return None
    return match.group(0)


def normalize_version(version: str) -> tuple[int, ...]:
    extracted = _extract_version_text(version or "")
    if not extracted:
        return ()
    return tuple(int(part) for part in extracted.split("."))


def _is_prerelease_version(version: str) -> bool:
    text = (version or "").strip().lstrip("vV")
    match = re.search(r"\d+(?:\.\d+)*", text)
    if not match:
        return False
    return bool(_PRERELEASE_SUFFIX_RE.match(text, match.end()))


def is_newer_version(current_version: str, latest_version: str) -> bool:
    current = normalize_version(current_version)
    latest = normalize_version(latest_version)
    if not current or not latest:
        return False
    n = max(len(current), len(latest))
    current = current + (0,) * (n - len(current))
    latest = latest + (0,) * (n - len(latest))
    if latest != current:
        return latest > current
    # Same numbers: a pre-release (3.1.0-beta) is older than its final release (3.1.0).
    return _is_prerelease_version(current_version) and not _is_prerelease_version(latest_version)


def _platform_family(system_name: str | None = None) -> str:
    text = (system_name or platform.system()).strip().lower()
    if text.startswith("win"):
        return PLATFORM_WINDOWS
    if text.startswith("darwin") or text.startswith("mac") or "osx" in text:
        return PLATFORM_MACOS
    if text.startswith("linux"):
        return PLATFORM_LINUX
    return PLATFORM_UNKNOWN


def linux_package_format(executable: str | None = None, environ: dict | None = None) -> str:
    """How this copy was installed on Linux: ``deb``, ``rpm`` or ``appimage``.

    An AppImage's runtime sets ``APPIMAGE``; the .rpm and the AppImage also
    put a ``package-format`` file beside the executable. Anything else (the
    .deb, a copy run from source) counts as the .deb.
    """
    env = os.environ if environ is None else environ
    if str(env.get("APPIMAGE") or "").strip():
        return PACKAGE_APPIMAGE
    exe = executable if executable is not None else (sys.executable if getattr(sys, "frozen", False) else "")
    if exe:
        try:
            text = (Path(exe).resolve().parent / PACKAGE_FORMAT_FILE).read_text(encoding="utf-8").strip().lower()
        except (OSError, ValueError):
            text = ""
        if text in _PACKAGE_EXTENSIONS:
            return text
    return PACKAGE_DEB


def _asset_extension_priority(platform_family: str, package: str | None = None) -> list[str]:
    if platform_family == PLATFORM_WINDOWS:
        return [".exe", ".msi", ".zip"]
    if platform_family == PLATFORM_MACOS:
        return [".dmg", ".pkg", ".zip"]
    if platform_family == PLATFORM_LINUX:
        # An RPM system cannot install a .deb, nor the reverse; the AppImage runs on both.
        if package == PACKAGE_RPM:
            return [".rpm", ".appimage"]
        if package == PACKAGE_APPIMAGE:
            return [".appimage"]
        return [".deb", ".appimage", ".tar.gz", ".zip"]
    return [".exe", ".dmg", ".deb", ".appimage", ".pkg", ".zip", ".tar.gz"]


# Lite's installers share the release tags from v3.2.0 on and are marked in
# their names. Up to 3.3.0: e-CALLISTO_FITS_Analyzer_v3.2.0-lite_Setup.exe,
# e-callisto-fits-analyzer_3.2.0-lite_amd64.deb, ..._3.2.0-lite_macOS_arm64.dmg.
# Later releases put "lite" after the version (see ``installer_name``).
_LITE_ASSET_RE = re.compile(r"[-_.]lite(?=[-_.])", re.IGNORECASE)


def is_lite_asset(name: str) -> bool:
    """Whether a release asset is an installer of e-CALLISTO FITS Analyzer Lite."""
    return bool(_LITE_ASSET_RE.search(str(name or "")))


def _normalize_arch(text: str | None) -> str:
    value = str(text or "").strip().lower()
    if value in {"arm64", "aarch64", "arm64e", "armv8", "armv8l"}:
        return ARCH_ARM64
    if value in {"x86_64", "amd64", "x64", "em64t"}:
        return ARCH_X64
    return ARCH_UNKNOWN


def current_arch() -> str:
    """The CPU this build of the app is for: ``x64``, ``arm64`` or ``unknown``.

    The running build's CPU, not the machine's. ``sysconfig`` names the
    interpreter's own build (``win-amd64``, ``win-arm64``, ``linux-aarch64``),
    so an x64 build emulated on Windows on ARM keeps taking x64 installers.
    """
    try:
        arch = _normalize_arch(sysconfig.get_platform().rsplit("-", 1)[-1])
    except Exception:
        arch = ARCH_UNKNOWN
    if arch == ARCH_UNKNOWN:
        arch = _normalize_arch(platform.machine())
    return arch


def _resolve_arch(system_name: str | None, machine: str | None) -> str:
    """The CPU to choose installers for.

    ``machine`` when given. Otherwise this build's CPU for a check of the
    running system (no ``system_name``), and x64 for a named system, the CPU
    every installer had before 3.3.0.
    """
    if machine:
        return _normalize_arch(machine)
    if system_name is None:
        return current_arch()
    return ARCH_X64


# Installers name their CPU from 3.3.0: e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_arm64.exe
# (v3.3.0_arm64_Setup.exe as first published), e-callisto-fits-analyzer_3.3.0_arm64.deb,
# ..._3.3.0_amd64.deb. A name without one is x64, as every Windows x64 installer is named.
_ARM64_ASSET_RE = re.compile(r"(?<![a-z0-9])(?:arm64|aarch64)(?![a-z0-9])", re.IGNORECASE)


def asset_arch(name: str) -> str:
    """The CPU a release asset is for, from its name (``x64`` when it names none)."""
    text = str(name or "")
    if _ARM64_ASSET_RE.search(text):
        return ARCH_ARM64
    return ARCH_X64


def installer_name(
    version: str,
    platform_family: str,
    arch: str = ARCH_X64,
    *,
    lite: bool = False,
    package: str = PACKAGE_DEB,
) -> str | None:
    """The file name of a release installer, as the build scripts name it.

    GitHub's API lists a release's assets sorted by name, not in upload
    order, and update checks before 3.3.0 take the first installer listed
    for their platform: 3.1.x the first of any kind, 3.2.x the first that is
    not Lite's, whatever its CPU (Lite 3.2.x: the first of Lite's). So
    ``_lite`` and the CPU go after the version, where they sort last:

    ===========  =========================================  ==============================================
    Platform     Full app                                   Lite
    ===========  =========================================  ==============================================
    Windows x64  e-CALLISTO_FITS_Analyzer_v3.3.0_Setup.exe  e-CALLISTO_FITS_Analyzer_v3.3.0_Setup_lite.exe
    Windows ARM  ..._v3.3.0_Setup_arm64.exe                 ..._v3.3.0_Setup_lite_arm64.exe
    Linux x64    e-callisto-fits-analyzer_3.3.0_amd64.deb   e-callisto-fits-analyzer_3.3.0_lite_amd64.deb
    Linux ARM    ..._3.3.0_arm64.deb                        ..._3.3.0_lite_arm64.deb
    macOS        ..._3.3.0_macOS_arm64.dmg                  ..._3.3.0_macOS_lite_arm64.dmg
    ===========  =========================================  ==============================================

    From 3.4.0 Linux also has an .rpm and an AppImage (``package``), named
    as the .deb with their own extension: ``..._3.4.0_amd64.rpm``,
    ``..._3.4.0_lite_arm64.AppImage``.

    The order holds whether GitHub compares ``_`` before or after letters.
    ``version`` may carry Lite's ``-lite`` (3.3.0-lite), which is dropped.
    None for an unknown platform.
    """
    v = str(version or "").strip().lstrip("vV")
    if v.lower().endswith("-lite"):
        v = v[: -len("-lite")]
    tag = "_lite" if lite else ""
    arm = _normalize_arch(arch) == ARCH_ARM64
    if platform_family == PLATFORM_WINDOWS:
        return f"e-CALLISTO_FITS_Analyzer_v{v}_Setup{tag}{'_arm64' if arm else ''}.exe"
    if platform_family == PLATFORM_LINUX:
        ext = _PACKAGE_EXTENSIONS.get(package, ".deb")
        return f"e-callisto-fits-analyzer_{v}{tag}_{'arm64' if arm else 'amd64'}{ext}"
    if platform_family == PLATFORM_MACOS:
        return f"e-callisto-fits-analyzer_{v}_macOS{tag}_arm64.dmg"
    return None


def asset_sha256(asset: dict[str, Any] | None) -> str | None:
    """The SHA-256 GitHub lists for a release file (``"digest": "sha256:..."``)."""
    match = re.fullmatch(r"sha256:([0-9a-f]{64})", str((asset or {}).get("digest") or "").strip().lower())
    return match.group(1) if match else None


def select_download_url(
    assets: list[dict[str, Any]],
    system_name: str | None = None,
    machine: str | None = None,
    package: str | None = None,
) -> str | None:
    """The address of :func:`select_asset`."""
    asset = select_asset(assets, system_name=system_name, machine=machine, package=package)
    return str(asset.get("browser_download_url") or "").strip() if asset else None


def select_asset(
    assets: list[dict[str, Any]],
    system_name: str | None = None,
    machine: str | None = None,
    package: str | None = None,
) -> dict[str, Any] | None:
    """The full app's installer for a platform (and, on Windows and Linux, a CPU).

    ``machine`` is the CPU (``x64``/``arm64``); see ``_resolve_arch`` for the
    default, and a CPU it cannot name counts as x64. On Windows and Linux
    only installers for that CPU are taken: an arm64 build is never offered
    an x64 one, nor the reverse. ``package`` is the Linux package type to
    take (``linux_package_format``); None takes the .deb.
    """
    if not assets:
        return None

    platform_family = _platform_family(system_name)
    extension_priority = _asset_extension_priority(platform_family, package)
    arch = _resolve_arch(system_name, machine)
    if arch == ARCH_UNKNOWN:
        # The x64 installer: every release has one, and Windows on ARM runs it
        # by emulation. Taking any CPU would take whichever name sorts first.
        arch = ARCH_X64
    by_arch = platform_family in _ARCH_AWARE_PLATFORMS

    lowered_assets: list[tuple[str, dict[str, Any]]] = []
    for asset in assets:
        name = str(asset.get("name") or "").strip()
        url = str(asset.get("browser_download_url") or "").strip()
        if not name or not url or is_lite_asset(name):
            continue
        if by_arch and asset_arch(name) != arch:
            continue
        lowered_assets.append((name.lower(), asset))

    for ext in extension_priority:
        for name, asset in lowered_assets:
            if name.endswith(ext):
                return asset

    if platform_family != PLATFORM_UNKNOWN:
        return None

    for _, asset in lowered_assets:
        return asset
    return None


def _github_get_json(url: str, timeout: float) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "e-callisto-fits-analyzer-update-check",
    }
    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.json()


def _is_lite_release(payload: dict[str, Any]) -> bool:
    """A release of e-CALLISTO FITS Analyzer Lite alone, tagged ``lite-…``.

    Lite ships in the same tags as the full application (``v3.2.0``), its
    installers told apart by name (``is_lite_asset``). A ``lite-`` tag is
    never offered to, or compared with, the full application.
    """
    tag = str(payload.get("tag_name") or "").strip().lower()
    return tag.startswith("lite-")


def _is_stable_release(payload: dict[str, Any]) -> bool:
    if not isinstance(payload, dict):
        return False
    if bool(payload.get("draft")):
        return False
    if bool(payload.get("prerelease")):
        return False
    if _is_lite_release(payload):
        return False

    tag = str(payload.get("tag_name") or "").strip()
    name = str(payload.get("name") or "").strip()
    return bool(_extract_version_text(tag) or _extract_version_text(name))


def _release_version(payload: dict[str, Any]) -> tuple[int, ...]:
    tag = str(payload.get("tag_name") or "").strip()
    name = str(payload.get("name") or "").strip()
    raw = _extract_version_text(tag) or _extract_version_text(name) or ""
    return normalize_version(raw)


def _release_text(payload: dict[str, Any]) -> str:
    tag = str(payload.get("tag_name") or "").strip().lower()
    name = str(payload.get("name") or "").strip().lower()
    return f"{tag} {name}".strip()


def _explicit_platform_markers(text: str) -> set[str]:
    markers: set[str] = set()
    if re.search(r"\bwindows\b", text):
        markers.add(PLATFORM_WINDOWS)
    if re.search(r"\bmac\s*os\b|\bmacos\b|\bdarwin\b|\bosx\b", text):
        markers.add(PLATFORM_MACOS)
    if re.search(r"\blinux\b|\bubuntu\b|\bdebian\b", text):
        markers.add(PLATFORM_LINUX)
    return markers


def _release_platform_score(
    payload: dict[str, Any],
    platform_family: str,
    machine: str | None = None,
    package: str | None = None,
) -> tuple[int, int]:
    """
    Returns:
      - tag_score: how well release metadata (tag/name) matches platform
      - asset_score: whether a platform-specific installer asset exists
    """
    text = _release_text(payload)
    markers = _explicit_platform_markers(text)
    if platform_family == PLATFORM_UNKNOWN:
        tag_score = 0
    elif platform_family in markers:
        tag_score = 2
    elif markers:
        tag_score = -2
    else:
        tag_score = 0

    assets_raw = payload.get("assets") or []
    assets = assets_raw if isinstance(assets_raw, list) else []
    asset_score = 1 if select_download_url(assets, system_name=platform_family, machine=machine, package=package) else 0
    return tag_score, asset_score


def _pad_version(version: tuple[int, ...], width: int = 5) -> tuple[int, ...]:
    return version + (0,) * max(0, width - len(version))


def _pick_latest_stable_release_for_platform(
    timeout: float,
    system_name: str | None,
    machine: str | None = None,
    package: str | None = None,
) -> dict[str, Any]:
    releases = _github_get_json(GITHUB_RELEASES_LIST_URL, timeout=timeout)
    if not isinstance(releases, list):
        raise ValueError("Unexpected release list payload from GitHub API.")

    stable_releases = [r for r in releases if _is_stable_release(r)]
    if not stable_releases:
        raise ValueError("No stable release found in GitHub release list.")

    platform_family = _platform_family(system_name)
    scored: list[tuple[tuple[int, ...], int, int, str, dict[str, Any]]] = []
    for release in stable_releases:
        version = _release_version(release)
        if not version:
            continue
        tag_score, asset_score = _release_platform_score(release, platform_family, machine=machine, package=package)
        published_at = str(release.get("published_at") or "")
        scored.append((_pad_version(version), tag_score, asset_score, published_at, release))

    if not scored:
        raise ValueError("No parseable stable release version found.")

    # Only releases with the full app's installer for this platform (and CPU),
    # as Lite takes only those with its own: a shared tag may carry Lite's
    # installer alone for a platform, no arm64 build, or none yet while its
    # assets upload.
    filtered = [item for item in scored if item[2] > 0]
    if not filtered:
        cpu = ""
        arch = _resolve_arch(system_name, machine)
        if platform_family in _ARCH_AWARE_PLATFORMS:
            cpu = f" ({arch if arch != ARCH_UNKNOWN else ARCH_X64})"
        raise ValueError(f"No release found for platform '{platform_family}'{cpu}.")

    filtered.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
    return filtered[0][-1]


def check_for_updates(
    current_version: str,
    timeout: float = 8.0,
    system_name: str | None = None,
    machine: str | None = None,
    package: str | None = None,
) -> UpdateCheckResult:
    """The newest stable release for this platform and CPU.

    With no ``system_name`` it checks the running system, for this build's
    CPU (``current_arch``). ``machine`` (``x64``/``arm64``) names the CPU of a
    named system; without it a named system is x64. ``package`` is the Linux
    package type to offer; for the running system it is how this copy was
    installed (``linux_package_format``), so an RPM or AppImage install is
    never offered the .deb.
    """
    try:
        platform_family = _platform_family(system_name)
        arch = _resolve_arch(system_name, machine)
        if package is None and system_name is None and platform_family == PLATFORM_LINUX:
            package = linux_package_format()
        release = _pick_latest_stable_release_for_platform(
            timeout=timeout, system_name=platform_family, machine=arch, package=package
        )

        latest_version = _extract_version_text(str(release.get("tag_name") or "")) or _extract_version_text(
            str(release.get("name") or "")
        )
        if not latest_version:
            raise ValueError("Could not parse release version from GitHub response.")

        release_name = str(release.get("name") or "").strip() or f"v{latest_version}"
        release_url = str(release.get("html_url") or "").strip() or None
        published_at = str(release.get("published_at") or "").strip() or None
        notes = str(release.get("body") or "").strip() or None

        assets_raw = release.get("assets") or []
        assets = assets_raw if isinstance(assets_raw, list) else []
        asset = select_asset(assets, system_name=platform_family, machine=arch, package=package)
        download_url = str(asset.get("browser_download_url") or "").strip() if asset else release_url

        status = "update_available" if is_newer_version(current_version, latest_version) else "up_to_date"

        return UpdateCheckResult(
            status=status,
            current_version=current_version,
            latest_version=latest_version,
            release_name=release_name,
            release_url=release_url,
            download_url=download_url,
            published_at=published_at,
            notes=notes,
            asset_name=str(asset.get("name") or "").strip() if asset else None,
            asset_sha256=asset_sha256(asset),
        )
    except Exception as exc:
        return UpdateCheckResult(
            status="error",
            current_version=current_version,
            error=str(exc),
        )
