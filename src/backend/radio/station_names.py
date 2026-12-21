"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import os
import re

#: Known e-CALLISTO station names, as the analysis exports write them.
CALLISTO_STATIONS: tuple[str, ...] = (
    "ALASKA-ANCHORAGE", "ALASKA-COHOE", "ALASKA-HAARP", "ALGERIA-CRAAG", "ALMATY",
    "Arecibo-observatory", "AUSTRIA-Krumbach", "AUSTRIA-MICHELBACH", "AUSTRIA-OE3FLB",
    "AUSTRIA-UNIGRAZ", "Australia-ASSA", "BRAZIL", "BIR", "Croatia-Visnjan", "DENMARK",
    "EGYPT-Alexandria", "EGYPT-SpaceAgency", "ETHIOPIA", "FINLAND-Siuntio", "FINLAND-Kempele",
    "GERMANY-ESSEN", "GERMANY-DLR", "GLASGOW", "GREENLAND", "HUMAIN", "HURBANOVO",
    "INDIA-GAURI", "INDIA-Nashik", "INDIA-OOTY", "INDIA-UDAIPUR", "INDONESIA",
    "ITALY-Strassolt", "JAPAN-IBARAKI", "KASI", "KRIM", "MEXART",
    "MEXICO-ENSENADA-UNAM", "MEXICO-FCFM-UANL", "MEXICO-FCFM-UNACH", "MEXICO-LANCE-A",
    "MEXICO-LANCE-B", "MEXICO-UANL-INFIERNILLO", "MONGOLIA-UB", "MRO", "MRT1", "MRT3",
    "Malaysia_Banting", "NASA-GSFC", "NORWAY-EGERSUND", "NORWAY-NY-AALESUND", "NORWAY-RANDABERG",
    "PARAGUAY", "POLAND-BALDY", "POLAND-Grotniki", "ROMANIA", "ROSWELL-NM", "RWANDA",
    "SOUTHAFRICA-SANSA", "SPAIN-ALCALA", "SPAIN-PERALEJOS", "SPAIN-SIGUENZA", "SRI-Lanka",
    "SSRT", "SWISS-CalU", "SWISS-FM", "SWISS-HB9SCT", "SWISS-HEITERSWIL", "SWISS-IRSOL",
    "SWISS-Landschlacht", "SWISS-MUHEN", "TAIWAN-NCU", "THAILAND-Pathumthani", "TRIEST",
    "TURKEY", "UNAM", "URUGUAY", "USA-ARIZONA-ERAU", "USA-BOSTON", "UZBEKISTAN",
)

UNKNOWN_STATION = "UNKNOWN"

# The station code an e-CALLISTO filename starts with: ``GAURI_20141105_...``.
_STATION_CODE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9-]*)_\d{8}")


def _short_name(station: str) -> str:
    """``INDIA-GAURI`` -> ``GAURI``; ``Malaysia_Banting`` -> ``Banting``."""
    return re.split(r"[-_]", station)[-1]


def station_from_filename(filename: str | None) -> str:
    """The e-CALLISTO station a file or combined-file name belongs to.

    Archive files are named by station code (``GAURI_20141105_...``) while the
    station list uses the longer names (``INDIA-GAURI``), so both are tried:
    the full name as a prefix first, then the code against each name's last
    part. A code with no known station is returned as it is; a name with no
    code gives ``UNKNOWN``.
    """
    base = os.path.basename(str(filename or "")).strip()
    lower = base.lower()
    if not lower:
        return UNKNOWN_STATION

    # Longest names first, so MEXICO-LANCE-A is not taken for a shorter prefix.
    for station in sorted(CALLISTO_STATIONS, key=len, reverse=True):
        name = station.lower()
        if lower.startswith(name) and (len(lower) == len(name) or not lower[len(name)].isalnum()):
            return station

    match = _STATION_CODE.match(base)
    if not match:
        return UNKNOWN_STATION
    code = match.group(1)
    candidates = [s for s in CALLISTO_STATIONS if _short_name(s).lower() == code.lower()]
    if len(candidates) == 1:
        return candidates[0]
    return code
