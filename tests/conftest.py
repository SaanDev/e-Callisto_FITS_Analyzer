"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(autouse=True)
def _offline_archive_stations(monkeypatch):
    """Keep the downloaders' automatic station lookups off the network.

    Every downloader date picker reads the archive's day listing to learn which
    stations have data. Tests start with an empty cache and a lookup that finds
    no stations; tests that need stations patch ``fetch_stations_for_day``.
    """
    module = sys.modules.get("src.ui.downloads.archive_stations")
    if module is not None:
        monkeypatch.setattr(module, "fetch_stations_for_day", lambda _day, _source_id="ecallisto": [])
        module.clear_station_cache()
    yield


@pytest.fixture(autouse=True)
def _offline_timeline_probe(monkeypatch):
    """No archive lookup for the neighbouring files of every file a test loads.

    The lookup runs on a pool thread and outlives its test. Python's cyclic
    garbage collector then ran on that thread while the next tests were busy,
    destroyed the closed windows of earlier tests there, and crashed the
    process. A test of the lookup removes the variable and stubs the archive.
    """
    monkeypatch.setenv("E_CALLISTO_DISABLE_TIMELINE_PROBE", "1")
    yield


@pytest.fixture(autouse=True)
def _offline_event_context(tmp_path, monkeypatch):
    """No automatic network fetches on data load, and every cache under tmp_path.

    Loading FITS data, selecting a burst or a downloader day would otherwise
    start a geomagnetic (and event-catalog) download in the background of any
    main-window test. Tests of those features re-enable it with a stub loader.
    """
    monkeypatch.setenv("E_CALLISTO_DISABLE_GEOMAGNETIC_AUTOFETCH", "1")
    monkeypatch.setenv("E_CALLISTO_DISABLE_EVENT_CONTEXT_AUTOFETCH", "1")
    monkeypatch.setenv("ECALLISTO_SPACE_WEATHER_CACHE", str(tmp_path / "_space_weather_cache"))
    monkeypatch.setenv("ECALLISTO_PROJECTS_CACHE", str(tmp_path / "_projects_cache"))
    yield


@pytest.fixture(autouse=True)
def _isolate_sunpy_cache(tmp_path, monkeypatch):
    """Point every default SunPy download cache at tmp_path.

    The solar windows' Reset All and Clear Cache empty their cache folder, and
    that folder defaults to the real ``<app data>/sunpy_cache``. A test that
    confirmed Reset All without setting ``cache_dir`` deleted the developer's
    downloaded FITS files (seen 2026-11-15). Patched in every module that holds
    the function, including the name the analysis window imports, so even a
    window built inside a test cannot reach the real folder.
    """
    cache = tmp_path / "_sunpy_cache"

    def _cache_dir():
        cache.mkdir(parents=True, exist_ok=True)
        return cache

    for module_name, attr in (
        ("src.ui.solar.sunpy_solar_viewer", "_default_cache_dir"),
        ("src.ui.solar.solar_data_analysis_window", "_default_cache_dir"),
        ("src.ui.app.gui_workers", "_default_sunpy_cache_dir"),
    ):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, attr):
            monkeypatch.setattr(module, attr, _cache_dir)
    yield


@pytest.fixture(autouse=True)
def _isolate_qsettings(tmp_path, monkeypatch):
    """Redirect QSettings to a per-test temp location.

    Prevents tests from reading or writing the developer's real application
    settings (registry on Windows / plist on macOS / INI on Linux), which would
    make tests order-dependent and pollute the machine. The two-arg
    QSettings(org, app) constructor always uses the native backend, so modules
    that persist settings expose a `_make_settings()` factory we redirect to an
    isolated INI file here.
    """
    try:
        from PySide6.QtCore import QSettings
    except Exception:
        yield
        return

    settings_dir = tmp_path / "_qsettings"
    settings_dir.mkdir(parents=True, exist_ok=True)
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(settings_dir))
    QSettings.setPath(QSettings.IniFormat, QSettings.SystemScope, str(settings_dir))

    ini_path = str(settings_dir / "settings.ini")

    def _temp_settings():
        return QSettings(ini_path, QSettings.IniFormat)

    # Redirect modules that persist settings, but only if already imported, so
    # that pure backend test runs are not forced to import the Qt UI layer.
    for module_name in (
        "src.ui.solar.sunpy_solar_viewer",
        "src.ui.app.main_window",
        "src.ui.space_weather.geomagnetic_response_window",
        "src.ui.space_weather.geomagnetic_controller",
        "src.ui.app.event_context_strip",
        "src.ui.downloads.callisto_downloader",
        "src.ui.radio.dialogs.type_ii_band_splitting_dialog",
    ):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, "_make_settings"):
            monkeypatch.setattr(module, "_make_settings", _temp_settings, raising=False)

    yield
