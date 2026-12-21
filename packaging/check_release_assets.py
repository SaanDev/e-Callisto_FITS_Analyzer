"""Check a published release before announcing it.

One tag per release (``v3.4.0-beta``) carries the full app's installers and Lite's,
for Windows, Linux and macOS, from 3.3.0 also Windows and Linux arm64
ones, and from 3.4.0 a Linux .rpm and AppImage beside each .deb. Every copy of either app that is already installed picks its download
from that one list, by rules that cannot be changed after the fact:

- full app up to 3.1.x: the first installer listed for its platform, of any
  kind (it cannot tell Lite's apart);
- full app 3.2.x: the first that is not Lite's, whatever its CPU;
- Lite 3.2.x: the first of Lite's, whatever its CPU;
- from 3.3.0, both apps: their own installer for their own CPU.

GitHub's API lists a release's assets **sorted by name** (case ignored), not
in upload order, so re-uploading changes nothing: only the names decide
what old copies download. ``update_checker.installer_name`` gives the names
that sort right (``_lite`` and the CPU after the version); the build
scripts use them. Run this before announcing a release:

    python packaging/check_release_assets.py v3.3.1

or, before uploading anything, against the names the build scripts make
(sorted as GitHub will list them):

    python packaging/check_release_assets.py v3.3.1 --planned

or against the installers a build made, before uploading them (the release
workflow does this; every planned installer must be there, and nothing else):

    python packaging/check_release_assets.py v3.3.1 --dir dist

It checks that

- the six x64 installers are there, named as ``installer_name`` names them;
- each update check above, old or new, picks its own installer;
- Windows and Linux arm64 installers (optional) come in pairs, full app and
  Lite, and today's checks on arm64 builds pick them;
- Linux .rpm and AppImage packages (from 3.4.0; optional in a published
  release) come in pairs, full app and Lite, and today's checks on an RPM or
  AppImage install pick them, while every .deb install still takes its .deb;
- the release title names either no platform or all three, so neither
  checker scores it down for one platform.

It exits with status 1 if anything is wrong.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.backend.services import update_checker  # noqa: E402
from src.backend.services.update_checker import (  # noqa: E402
    ARCH_ARM64,
    ARCH_X64,
    PACKAGE_APPIMAGE,
    PACKAGE_DEB,
    PACKAGE_RPM,
)

SYSTEMS = {
    "Windows": update_checker.PLATFORM_WINDOWS,
    "Linux": update_checker.PLATFORM_LINUX,
    "Darwin": update_checker.PLATFORM_MACOS,
}
ARM64_SYSTEMS = ("Windows", "Linux")
# Linux packages beside the .deb, built from 3.4.0 (build_rpm_appimage_linux.sh).
EXTRA_LINUX_PACKAGES = (PACKAGE_RPM, PACKAGE_APPIMAGE)
EXTRA_LINUX_PACKAGES_FROM = (3, 4, 0)


def expected_name(
    version: str, system: str, arch: str = ARCH_X64, *, lite: bool = False, package: str = PACKAGE_DEB
) -> str:
    return update_checker.installer_name(version, SYSTEMS[system], arch, lite=lite, package=package) or ""


def has_extra_linux_packages(version: str) -> bool:
    """Whether the build makes the Linux .rpm and AppImage for this version (3.4.0 on)."""
    numbers = update_checker.normalize_version(version)
    return numbers + (0,) * (3 - len(numbers)) >= EXTRA_LINUX_PACKAGES_FROM


def planned_assets(version: str, *, arm64: bool = True) -> list[dict]:
    """Every installer the build scripts make, listed as GitHub lists them."""
    names = []
    for system in SYSTEMS:
        arches = [ARCH_X64, ARCH_ARM64] if arm64 and system in ARM64_SYSTEMS else [ARCH_X64]
        if system == "Darwin":
            arches = [ARCH_ARM64]  # the one Apple Silicon DMG
        packages = [PACKAGE_DEB]
        if system == "Linux" and has_extra_linux_packages(version):
            packages += list(EXTRA_LINUX_PACKAGES)
        for arch in arches:
            for package in packages:
                for lite in (False, True):
                    names.append(expected_name(version, system, arch, lite=lite, package=package))
    return github_order([{"name": n, "browser_download_url": f"https://example.invalid/{n}"} for n in names])


def folder_assets(folder: str | Path) -> list[dict]:
    """The installers in a folder, listed as GitHub will list them once uploaded."""
    files = [p for p in Path(folder).iterdir() if p.is_file() and not p.name.startswith(".")]
    return github_order([{"name": p.name, "browser_download_url": p.resolve().as_uri()} for p in files])


def check_folder(folder: str | Path, version: str) -> list[str]:
    """``check_assets`` on a folder of built installers, which must be exactly the planned ones."""
    assets = folder_assets(folder)
    names = {a["name"] for a in assets}
    planned = {a["name"] for a in planned_assets(version)}
    problems = [f"{n} is missing." for n in sorted(planned - names, key=str.lower)]
    problems += [f"{n} is not a planned installer for {version}." for n in sorted(names - planned, key=str.lower)]
    return problems + check_assets(assets, version)


def github_order(assets: list[dict]) -> list[dict]:
    """Assets in the order GitHub's API lists them: by name, case ignored."""
    return sorted(assets, key=lambda a: str(a.get("name") or "").lower())


def _extensions(system: str, package: str | None = None) -> list[str]:
    return update_checker._asset_extension_priority(SYSTEMS[system], package)


def _first(assets: list[dict], system: str, keep, package: str | None = None) -> str | None:
    for ext in _extensions(system, package):
        for a in assets:
            name = str(a.get("name") or "")
            if name.lower().endswith(ext) and keep(name):
                return name
    return None


def pick_full_v31(assets: list[dict], system: str) -> str | None:
    """Full app up to 3.1.x: the first installer with the platform's extension."""
    return _first(assets, system, lambda _n: True)


def pick_full_v32(assets: list[dict], system: str) -> str | None:
    """Full app 3.2.x: the first that is not Lite's, whatever its CPU."""
    return _first(assets, system, lambda n: not update_checker.is_lite_asset(n))


def pick_lite_v32(assets: list[dict], system: str) -> str | None:
    """Lite 3.2.x: the first of Lite's, whatever its CPU."""
    return _first(assets, system, update_checker.is_lite_asset)


def pick_full_now(assets: list[dict], system: str, arch: str, package: str | None = None) -> str | None:
    """Today's full app (``update_checker.select_download_url``)."""
    url = update_checker.select_download_url(assets, system_name=system, machine=arch, package=package)
    return url.rsplit("/", 1)[-1] if url else None


def pick_lite_now(assets: list[dict], system: str, arch: str, package: str | None = None) -> str | None:
    """Today's Lite (``updates::select_download_url_for`` in callisto-core)."""
    by_arch = SYSTEMS[system] in (update_checker.PLATFORM_WINDOWS, update_checker.PLATFORM_LINUX)
    return _first(
        assets,
        system,
        lambda n: update_checker.is_lite_asset(n) and (not by_arch or update_checker.asset_arch(n) == arch),
        package,
    )


def check_assets(assets: list[dict], version: str) -> list[str]:
    """What is wrong with a release's assets, given in the order GitHub lists them."""
    names = [str(a.get("name") or "") for a in assets]
    problems: list[str] = []

    def want(label: str, got: str | None, expected: str) -> None:
        if got != expected:
            problems.append(f"{label} would download {got!r}, not {expected!r}.")

    for system in SYSTEMS:
        arch = ARCH_ARM64 if system == "Darwin" else ARCH_X64
        full = expected_name(version, system, arch)
        lite = expected_name(version, system, arch, lite=True)
        missing = [n for n in (full, lite) if n not in names]
        for n in missing:
            problems.append(f"Missing {n}.")
        if missing:
            continue
        want(f"{system}: the full app up to 3.1.x", pick_full_v31(assets, system), full)
        want(f"{system}: the full app 3.2.x", pick_full_v32(assets, system), full)
        want(f"{system}: Lite 3.2.x", pick_lite_v32(assets, system), lite)
        want(f"{system}: today's full app ({arch})", pick_full_now(assets, system, arch), full)
        want(f"{system}: today's Lite ({arch})", pick_lite_now(assets, system, arch), lite)

    for system in ARM64_SYSTEMS:
        full = expected_name(version, system, ARCH_ARM64)
        lite = expected_name(version, system, ARCH_ARM64, lite=True)
        present = [n for n in (full, lite) if n in names]
        stray = [
            n
            for n in names
            if update_checker.asset_arch(n) == ARCH_ARM64
            and any(n.lower().endswith(ext) for ext in _extensions(system)[:1])
            and n not in (full, lite)
        ]
        for n in stray:
            problems.append(f"{system} arm64: {n!r} is not named as installer_name names it "
                            f"({full!r} / {lite!r}); old copies may pick it.")
        if not present:
            continue
        for n in (full, lite):
            if n not in names:
                problems.append(f"{system} arm64: {n} is missing, beside {present[0]}.")
        if full in names:
            want(f"{system}: today's full app (arm64)", pick_full_now(assets, system, ARCH_ARM64), full)
        if lite in names:
            want(f"{system}: today's Lite (arm64)", pick_lite_now(assets, system, ARCH_ARM64), lite)

    # The .rpm and the AppImage: in full app / Lite pairs, each taken by its
    # own installs. The .deb checks above show .deb installs still take the .deb.
    for package in EXTRA_LINUX_PACKAGES:
        for arch in (ARCH_X64, ARCH_ARM64):
            full = expected_name(version, "Linux", arch, package=package)
            lite = expected_name(version, "Linux", arch, lite=True, package=package)
            present = [n for n in (full, lite) if n in names]
            if not present:
                continue
            for n in (full, lite):
                if n not in names:
                    problems.append(f"Linux {package} ({arch}): {n} is missing, beside {present[0]}.")
            if full in names:
                want(f"Linux: today's full app ({arch}, {package})", pick_full_now(assets, "Linux", arch, package), full)
            if lite in names:
                want(f"Linux: today's Lite ({arch}, {package})", pick_lite_now(assets, "Linux", arch, package), lite)
    return problems


def check_release(release: dict, tag: str) -> list[str]:
    version = tag.lstrip("vV")
    problems: list[str] = []
    if release.get("draft"):
        problems.append("The release is still a draft.")
    if bool(release.get("prerelease")) != bool(re.search(r"\d(?:[-_.]?(?:alpha|beta|preview|pre|rc|dev))", version, re.I)):
        problems.append("The pre-release flag does not match the tag (pre-releases are tagged like v3.3.0-beta).")
    markers = update_checker._explicit_platform_markers(update_checker._release_text(release))
    if markers and len(markers) < 3:
        problems.append(f"The title or tag names only {sorted(markers)}: name all three platforms or none.")
    # GitHub already lists them by name; sorting again keeps the check honest
    # if that ever changes, since old copies take the list as it comes.
    assets = list(release.get("assets") or [])
    if [a.get("name") for a in assets] != [a.get("name") for a in github_order(assets)]:
        print("\nNote: GitHub no longer lists the assets by name; checking them in the order given.")
    problems += check_assets(assets, version)
    return problems


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    planned = "--planned" in args
    args = [a for a in args if a != "--planned"]
    folder = None
    if "--dir" in args:
        i = args.index("--dir")
        if i + 1 >= len(args):
            print(__doc__)
            return 2
        folder = args[i + 1]
        del args[i : i + 2]
    if len(args) != 1 or (planned and folder):
        print(__doc__)
        return 2
    tag = args[0].strip()
    version = tag.lstrip("vV")

    if folder is not None:
        if not Path(folder).is_dir():
            print(f"No such folder: {folder}")
            return 1
        assets = folder_assets(folder)
        print(f"Installers in {folder} for {tag}, as GitHub will list them:")
        for a in assets:
            print(f"  {a['name']}")
        problems = check_folder(folder, version)
    elif planned:
        assets = planned_assets(version)
        print(f"Planned installers for {tag}, as GitHub will list them:")
        for a in assets:
            print(f"  {a['name']}")
        problems = check_assets(assets, version)
    else:
        import requests

        url = f"{update_checker.GITHUB_API_BASE}/releases/tags/{tag}"
        resp = requests.get(url, headers={"Accept": "application/vnd.github+json"}, timeout=15)
        if resp.status_code != 200:
            print(f"Could not read release {tag}: HTTP {resp.status_code}")
            return 1
        release = resp.json()
        assets = release.get("assets") or []
        print(f"Release {tag}: {release.get('name')!r}, {len(assets)} assets, in the order GitHub lists them:")
        for a in assets:
            print(f"  {a.get('name')}")
        problems = check_release(release, tag)

    if problems:
        print("\nProblems:")
        for p in problems:
            print(f"  - {p}")
        print("\nGitHub lists assets by name, so re-uploading does not help: rename them as "
              "update_checker.installer_name names them (gh api -X PATCH "
              "repos/OWNER/REPO/releases/assets/ID -f name=NEW).")
        return 1
    print("\nAll good: every update check, old and new, picks its own installer.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
