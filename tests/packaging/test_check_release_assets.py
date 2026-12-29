"""The release asset check: what installed copies, old and new, download."""

import importlib.util
import sys
from pathlib import Path

import pytest

# Loaded from its file: "packaging" is also the name of an installed library.
_SCRIPT = Path(__file__).resolve().parents[2] / "packaging" / "check_release_assets.py"
_spec = importlib.util.spec_from_file_location("check_release_assets", _SCRIPT)
check = importlib.util.module_from_spec(_spec)
sys.modules["check_release_assets"] = check
_spec.loader.exec_module(check)


def _assets(names):
    return [{"name": n, "browser_download_url": f"https://example.com/{n}"} for n in names]


# v3.3.0 as first published, in the order GitHub listed it (by name, case ignored).
PUBLISHED_330 = [
    "e-callisto-fits-analyzer_3.3.0-lite_amd64.deb",
    "e-callisto-fits-analyzer_3.3.0-lite_arm64.deb",
    "e-callisto-fits-analyzer_3.3.0-lite_macOS_arm64.dmg",
    "e-callisto-fits-analyzer_3.3.0_amd64.deb",
    "e-callisto-fits-analyzer_3.3.0_arm64.deb",
    "e-callisto-fits-analyzer_3.3.0_macOS_arm64.dmg",
    "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_arm64_Setup.exe",
    "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_Setup.exe",
    "e-CALLISTO_FITS_Analyzer_v3.3.0_arm64_Setup.exe",
    "e-CALLISTO_FITS_Analyzer_v3.3.0_Setup.exe",
]


def test_github_order_is_by_name_case_ignored():
    assert [a["name"] for a in check.github_order(_assets(reversed(PUBLISHED_330)))] == PUBLISHED_330


def test_first_published_330_names_sent_old_windows_copies_the_wrong_installer():
    assets = _assets(PUBLISHED_330)
    # The reported bug: a 3.2.x Windows x64 copy downloaded the arm64 setup.
    assert check.pick_full_v32(assets, "Windows") == "e-CALLISTO_FITS_Analyzer_v3.3.0_arm64_Setup.exe"
    assert check.pick_lite_v32(assets, "Windows") == "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_arm64_Setup.exe"
    # 3.1.x copies downloaded Lite on every platform.
    assert check.pick_full_v31(assets, "Windows") == "e-CALLISTO_FITS_Analyzer_v3.3.0-lite_arm64_Setup.exe"
    assert check.pick_full_v31(assets, "Linux") == "e-callisto-fits-analyzer_3.3.0-lite_amd64.deb"
    assert check.pick_full_v31(assets, "Darwin") == "e-callisto-fits-analyzer_3.3.0-lite_macOS_arm64.dmg"
    assert check.check_assets(assets, "3.3.0")


@pytest.mark.parametrize("version", ["3.3.0", "3.3.1", "3.4.0-beta", "3.4.0"])
@pytest.mark.parametrize("collate", [str.lower, str.upper], ids=["underscore-before-letters", "underscore-after-letters"])
def test_installer_names_reach_every_copy_whichever_way_github_compares_underscores(version, collate):
    assets = sorted(check.planned_assets(version), key=lambda a: collate(a["name"]))
    assert check.check_assets(assets, version) == []
    assert check.pick_full_v31(assets, "Windows") == f"e-CALLISTO_FITS_Analyzer_v{version}_Setup.exe"
    assert check.pick_full_v32(assets, "Windows") == f"e-CALLISTO_FITS_Analyzer_v{version}_Setup.exe"
    assert check.pick_lite_v32(assets, "Windows") == f"e-CALLISTO_FITS_Analyzer_v{version}_Setup_lite.exe"
    assert check.pick_full_v31(assets, "Linux") == f"e-callisto-fits-analyzer_{version}_amd64.deb"
    assert check.pick_lite_v32(assets, "Linux") == f"e-callisto-fits-analyzer_{version}_lite_amd64.deb"
    assert check.pick_full_v31(assets, "Darwin") == f"e-callisto-fits-analyzer_{version}_macOS_arm64.dmg"
    assert check.pick_lite_now(assets, "Windows", "arm64") == f"e-CALLISTO_FITS_Analyzer_v{version}_Setup_lite_arm64.exe"
    assert check.pick_full_now(assets, "Linux", "arm64") == f"e-callisto-fits-analyzer_{version}_arm64.deb"


def test_x64_only_release_passes_and_a_lone_arm64_installer_fails():
    x64 = [a for a in check.planned_assets("3.3.1", arm64=False)]
    assert check.check_assets(x64, "3.3.1") == []
    lone = check.github_order(x64 + _assets(["e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_arm64.exe"]))
    assert any("Setup_lite_arm64.exe is missing" in p for p in check.check_assets(lone, "3.3.1"))


def test_main_planned_exits_zero(capsys):
    assert check.main(["v3.3.1", "--planned"]) == 0
    assert "All good" in capsys.readouterr().out


def _touch_all(folder, names):
    for name in names:
        (folder / name).write_bytes(b"")


def test_folder_of_planned_installers_passes(tmp_path, capsys):
    _touch_all(tmp_path, [a["name"] for a in check.planned_assets("3.3.1")])
    assert check.check_folder(tmp_path, "3.3.1") == []
    assert check.main(["v3.3.1", "--dir", str(tmp_path)]) == 0
    assert "All good" in capsys.readouterr().out


def test_folder_missing_or_extra_installers_fails(tmp_path):
    names = [a["name"] for a in check.planned_assets("3.3.1")]
    _touch_all(tmp_path, names[1:] + ["e-CALLISTO_FITS_Analyzer_v3.3.1_arm64_Setup.exe"])
    problems = check.check_folder(tmp_path, "3.3.1")
    assert f"{names[0]} is missing." in problems
    assert "e-CALLISTO_FITS_Analyzer_v3.3.1_arm64_Setup.exe is not a planned installer for 3.3.1." in problems
    assert check.main(["v3.3.1", "--dir", str(tmp_path)]) == 1


def test_folder_of_another_version_fails(tmp_path):
    _touch_all(tmp_path, [a["name"] for a in check.planned_assets("3.3.0")])
    problems = check.check_folder(tmp_path, "3.3.1")
    assert len([p for p in problems if p.endswith("is missing.")]) == 10


def test_dir_needs_a_folder(tmp_path):
    assert check.main(["v3.3.1", "--dir"]) == 2
    assert check.main(["v3.3.1", "--dir", str(tmp_path / "nope")]) == 1


def test_from_340_linux_has_an_rpm_and_an_appimage_beside_each_deb():
    names = [a["name"] for a in check.planned_assets("3.4.0-beta")]
    assert len(names) == 18
    for arch in ("amd64", "arm64"):
        for lite in ("", "_lite"):
            for ext in (".deb", ".rpm", ".AppImage"):
                assert f"e-callisto-fits-analyzer_3.4.0-beta{lite}_{arch}{ext}" in names
    # Releases before 3.4.0 have the ten installers only.
    assert len(check.planned_assets("3.3.1")) == 10
    assets = check.planned_assets("3.4.0")
    assert check.check_assets(assets, "3.4.0") == []
    # Old .deb copies still take the .deb, not the AppImage that sorts before it.
    assert check.pick_full_v31(assets, "Linux") == "e-callisto-fits-analyzer_3.4.0_amd64.deb"
    assert check.pick_lite_v32(assets, "Linux") == "e-callisto-fits-analyzer_3.4.0_lite_amd64.deb"
    # An .rpm without Lite's beside it is reported.
    lone = [a for a in assets if a["name"] != "e-callisto-fits-analyzer_3.4.0_lite_arm64.rpm"]
    problems = check.check_assets(lone, "3.4.0")
    assert any("lite_arm64.rpm is missing" in p for p in problems)
    # A published release may still leave them out entirely.
    debs_only = [a for a in assets if not a["name"].endswith((".rpm", ".AppImage"))]
    assert check.check_assets(debs_only, "3.4.0") == []
