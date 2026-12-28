"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Saved layouts of the image import window.

A layout holds what pictures of one kind share: where the plot, the ticks and
the colour bar are, the frequency labels and the colour scale. The time labels
and the date belong to one picture and are left out.

Places are stored as fractions of the picture, so that a layout also fits the
same plot saved at another size. Layouts are kept in the settings as JSON.
"""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import QSettings

from src.version import APP_NAME, APP_ORG

SETTINGS_KEY = "image_import/layouts"
# So that a damaged setting cannot fill the window.
MAX_LAYOUTS = 50


def _make_settings() -> QSettings:
    """The persistent settings; tests replace this function."""
    return QSettings(APP_ORG, APP_NAME)


def load_layouts() -> dict[str, dict[str, Any]]:
    """The saved layouts by name. A setting that cannot be read counts as none."""
    try:
        raw = json.loads(str(_make_settings().value(SETTINGS_KEY, "") or "{}"))
    except ValueError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(name): dict(layout) for name, layout in raw.items() if name and isinstance(layout, dict)}


def _store(layouts: dict[str, dict[str, Any]]) -> None:
    settings = _make_settings()
    settings.setValue(SETTINGS_KEY, json.dumps(layouts, ensure_ascii=True))
    settings.sync()


def save_layout(name: str, layout: dict[str, Any]) -> None:
    name = str(name or "").strip()
    if not name:
        raise ValueError("A layout needs a name.")
    layouts = load_layouts()
    layouts.pop(name, None)
    # The newest one last; the oldest goes when there are too many.
    layouts[name] = dict(layout)
    while len(layouts) > MAX_LAYOUTS:
        layouts.pop(next(iter(layouts)))
    _store(layouts)


def delete_layout(name: str) -> None:
    layouts = load_layouts()
    if layouts.pop(str(name), None) is not None:
        _store(layouts)
