"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Notes the analysis windows show for points on a spectrum read from an image.
"""

from __future__ import annotations

from typing import Any, Iterable

from src.backend.radio.image_picks import ImagePicks
from src.ui.common.i18n import tr


def image_point_notes(picks: ImagePicks | None, lanes: Iterable[tuple[Any, Any]]) -> list[str]:
    """What to keep in mind about these points. A lane is its times in s and frequencies in MHz."""
    if picks is None:
        return []
    lanes = [(times, freqs) for times, freqs in lanes if len(times)]
    total = sum(len(times) for times, _freqs in lanes)
    if not total:
        return []
    notes = []
    clipped = sum(int(picks.near_clipped(times, freqs).sum()) for times, freqs in lanes)
    if clipped:
        notes.append(
            tr("{count} of {total} points lie where the image is clipped. Their true peak is unknown, and shock speeds "
               "can be 10% off or more.").format(count=clipped, total=total)
        )
    columns = max(picks.columns(times) for times, _freqs in lanes)
    if any(picks.is_fast(times) for times, _freqs in lanes):
        notes.append(
            tr("The points cover only {count} columns of the image, as in a Type III burst. The drift rate is "
               "approximate.").format(count=columns)
        )
    return notes
