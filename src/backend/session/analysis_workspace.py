"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

# Several named analysis sessions on one spectrum, and the band-splitting
# events that use them.
#
# A spectrum can hold several Type II lanes (A1f, A1h, B1, B2 ...). Each lane
# gets its own *named session*: a flat session from analysis_session with its
# own maximum intensities and Analyzer fit. One of them is *active*: the
# Maximum-Intensity and Analyzer windows show it.
#
# The band-splitting block (``type_ii``) is shared by the workspace. Its events
# each choose a named session for the upper and lower band; the sessions are
# offered to it as summaries (``type_ii["sessions"]``) rebuilt here whenever a
# session changes, so they are never stale. The results of every event, not only
# the one on show, are brought up to date at the same time.
#
# The windows still exchange flat sessions: flat_session_for() gives the active
# session with the shared band-splitting block, and absorb_flat_session() takes
# a window's flat session back.

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence
import uuid

import numpy as np

from src.backend.session.analysis_session import (
    TYPE_II_EVENT_FIELDS,
    TYPE_II_SESSION_LIMIT,
    clean_name,
    event_color,
    from_project_payload,
    next_default_name,
    normalize_session,
    normalize_type_ii_block,
    to_project_payload,
    type_ii_session_summary,
    unique_name,
)
from src.backend.session.type_ii_events import refresh_event

WORKSPACE_SCHEMA_VERSION = 1
#: Array names of the workspace in a project file start with this.
ARRAY_PREFIX = "ws_"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _strip_type_ii(flat: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A flat session without its band-splitting block (the workspace holds that)."""
    normalized = normalize_session(flat)
    if normalized is None:
        return None
    normalized["type_ii"] = {}
    stripped = normalize_session(normalized)
    return stripped


def _session_entry(raw: Mapping[str, Any], index: int) -> dict[str, Any]:
    src = dict(raw or {})
    return {
        "id": str(src.get("id") or "").strip() or uuid.uuid4().hex[:12],
        "name": clean_name(src.get("name")),
        "color": str(src.get("color") or "").strip() or event_color(index),
        "created": str(src.get("created") or _now_iso()),
        "session": _strip_type_ii(src.get("session")),
    }


def empty_workspace() -> dict[str, Any]:
    return {
        "version": WORKSPACE_SCHEMA_VERSION,
        "sessions": [],
        "active_session_id": "",
        "type_ii": normalize_type_ii_block(None),
    }


def _fallback_analyzer(entry: Mapping[str, Any] | None) -> tuple[dict[str, Any], int]:
    flat = dict((entry or {}).get("session") or {})
    analyzer = dict(flat.get("analyzer") or {})
    fold = analyzer.get("fold", 1)
    try:
        fold = max(1, min(4, int(fold)))
    except (TypeError, ValueError):
        fold = 1
    shock = dict(analyzer.get("shock_summary") or {})
    return dict(shock, density_model=analyzer.get("density_model"), t0_s=analyzer.get("t0_s")), fold


def session_summaries(ws: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The named sessions with a complete Analyzer result, as the band-splitting window lists them."""
    out = []
    for entry in ws.get("sessions") or []:
        summary = type_ii_session_summary(
            entry.get("session"),
            session_id=str(entry.get("id")),
            name=str(entry.get("name") or ""),
            color=str(entry.get("color") or ""),
        )
        if summary is not None:
            out.append(summary)
    return out


def _refresh_type_ii(ws: dict[str, Any], raw_type_ii: Mapping[str, Any] | None = None) -> dict[str, Any]:
    block = dict(raw_type_ii if raw_type_ii is not None else ws.get("type_ii") or {})
    block["sessions"] = session_summaries(ws)
    block["active_session_id"] = str(ws.get("active_session_id") or "")
    shock, fold = _fallback_analyzer(active_entry(ws))
    type_ii = normalize_type_ii_block(block, fallback_shock=shock, fallback_fold=fold)
    fit_new = type_ii["fit_mode"] != "manual"
    type_ii["events"] = [refresh_event(event, type_ii["sessions"], fit_new=fit_new) for event in type_ii["events"]]
    for event in type_ii["events"]:
        if event["id"] == type_ii["active_event_id"]:
            # The block repeats the active event's fields for readers from before events.
            type_ii.update({key: deepcopy(event[key]) for key in TYPE_II_EVENT_FIELDS})
    ws["type_ii"] = type_ii
    return ws


def normalize_workspace(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """The workspace in its canonical form; anything unusable is dropped."""
    src = dict(raw or {}) if isinstance(raw, Mapping) else {}
    ws = empty_workspace()
    names: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate((src.get("sessions") or [])[:TYPE_II_SESSION_LIMIT]):
        if not isinstance(item, Mapping):
            continue
        entry = _session_entry(item, index)
        if entry["id"] in seen:
            entry["id"] = uuid.uuid4().hex[:12]
        seen.add(entry["id"])
        entry["name"] = unique_name(entry["name"] or next_default_name(names), names)
        names.append(entry["name"])
        ws["sessions"].append(entry)
    active = str(src.get("active_session_id") or "")
    if ws["sessions"] and active not in seen:
        active = ws["sessions"][0]["id"]
    ws["active_session_id"] = active if ws["sessions"] else ""
    return _refresh_type_ii(ws, src.get("type_ii"))


def workspace_from_flat_session(flat: Mapping[str, Any] | None, *, name: str = "Session 1") -> dict[str, Any]:
    """A workspace holding one session: how a project from before named sessions opens."""
    normalized = normalize_session(flat)
    if normalized is None:
        return empty_workspace()
    has_analysis = bool(
        (normalized.get("max_intensity") or {}).get("time_channels") is not None
        or (normalized.get("analyzer") or {}).get("fit_params") is not None
    )
    sessions = []
    if has_analysis:
        sessions.append({"id": uuid.uuid4().hex[:12], "name": name, "session": normalized})
    ws = normalize_workspace(
        {
            "sessions": sessions,
            "active_session_id": sessions[0]["id"] if sessions else "",
            "type_ii": normalized.get("type_ii"),
        }
    )
    # The one session was the Analyzer source of the one band-splitting analysis.
    if sessions and ws["type_ii"]["events"]:
        session_id = ws["sessions"][0]["id"]
        summaries = {item["id"] for item in ws["type_ii"]["sessions"]}
        if session_id in summaries:
            block = deepcopy(ws["type_ii"])
            for event in block["events"]:
                assignment = dict(event.get("analyzer_assignment") or {})
                if not any(assignment.values()):
                    source = str(event.get("analyzer_source_band") or "upper")
                    assignment[source] = session_id
                    event["analyzer_assignment"] = assignment
            _refresh_type_ii(ws, block)
    return ws


def is_empty(ws: Mapping[str, Any] | None) -> bool:
    if not ws:
        return True
    return not (ws.get("sessions") or (ws.get("type_ii") or {}).get("events"))


def active_entry(ws: Mapping[str, Any]) -> dict[str, Any] | None:
    active = str(ws.get("active_session_id") or "")
    for entry in ws.get("sessions") or []:
        if entry.get("id") == active:
            return entry
    return None


def entry_by_id(ws: Mapping[str, Any], session_id: str) -> dict[str, Any] | None:
    for entry in ws.get("sessions") or []:
        if entry.get("id") == session_id:
            return entry
    return None


def session_names(ws: Mapping[str, Any]) -> list[str]:
    return [str(entry.get("name") or "") for entry in ws.get("sessions") or []]


def flat_session_for(ws: Mapping[str, Any], *, source: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    """The active session as a flat session, with the shared band-splitting block.

    None when there is nothing to show (no session and no band-splitting event).
    """
    entry = active_entry(ws)
    flat = deepcopy(dict((entry or {}).get("session") or {}))
    if source is not None:
        flat["source"] = dict(source)
    flat["type_ii"] = deepcopy(dict(ws.get("type_ii") or {}))
    if not flat.get("max_intensity") and not flat.get("analyzer"):
        flat.setdefault("ui", {"restore_max_window": False, "restore_analyzer_window": False})
    return normalize_session(flat)


def absorb_flat_session(ws: Mapping[str, Any], flat: Mapping[str, Any] | None, *, source: str = "") -> dict[str, Any]:
    """Take a window's flat session back into the workspace.

    The band-splitting window owns the ``type_ii`` block; the other windows own
    the active session's maxima and Analyzer result (their ``type_ii`` copy can
    be stale and is ignored).
    """
    out = deepcopy(dict(ws or {})) or empty_workspace()
    normalized = normalize_session(flat)
    if normalized is None:
        return out
    if source == "type_ii":
        return _refresh_type_ii(out, normalized.get("type_ii"))
    entry = active_entry(out)
    stripped = _strip_type_ii(normalized)
    if entry is None:
        if stripped is None:
            return out
        out, _new_id = add_session(out, stripped)
        return out
    entry["session"] = stripped
    return _refresh_type_ii(out)


def add_session(
    ws: Mapping[str, Any],
    flat: Mapping[str, Any] | None,
    *,
    name: str = "",
    make_active: bool = True,
) -> tuple[dict[str, Any], str]:
    """A new named session from ``flat``; returns the workspace and the new id."""
    out = deepcopy(dict(ws or {})) or empty_workspace()
    taken = session_names(out)
    entry = {
        "id": uuid.uuid4().hex[:12],
        "name": unique_name(name or next_default_name(taken), taken),
        "color": event_color(len(out.get("sessions") or [])),
        "created": _now_iso(),
        "session": _strip_type_ii(flat),
    }
    out.setdefault("sessions", []).append(entry)
    if make_active or not out.get("active_session_id"):
        out["active_session_id"] = entry["id"]
    return _refresh_type_ii(out), entry["id"]


def set_active_session(ws: Mapping[str, Any], session_id: str) -> dict[str, Any]:
    out = deepcopy(dict(ws or {}))
    if entry_by_id(out, session_id) is not None:
        out["active_session_id"] = session_id
    return _refresh_type_ii(out)


def rename_session(ws: Mapping[str, Any], session_id: str, name: str) -> dict[str, Any]:
    out = deepcopy(dict(ws or {}))
    entry = entry_by_id(out, session_id)
    if entry is None:
        return out
    others = [str(item.get("name")) for item in out.get("sessions") or [] if item.get("id") != session_id]
    entry["name"] = unique_name(name or entry.get("name"), others)
    return _refresh_type_ii(out)


def duplicate_session(ws: Mapping[str, Any], session_id: str) -> tuple[dict[str, Any], str]:
    entry = entry_by_id(ws, session_id)
    if entry is None:
        return deepcopy(dict(ws or {})), ""
    return add_session(ws, entry.get("session"), name=f"{entry.get('name')} copy")


def events_using(ws: Mapping[str, Any], session_id: str) -> list[str]:
    """The names of the band-splitting events that chose this session for a band."""
    names = []
    for event in (ws.get("type_ii") or {}).get("events") or []:
        if session_id in (dict(event.get("analyzer_assignment") or {})).values():
            names.append(str(event.get("name") or ""))
    return names


def delete_session(ws: Mapping[str, Any], session_id: str) -> dict[str, Any]:
    """Remove a named session; events that used it lose that band's choice, and their results follow."""
    out = deepcopy(dict(ws or {}))
    sessions = list(out.get("sessions") or [])
    index = next((i for i, entry in enumerate(sessions) if entry.get("id") == session_id), None)
    if index is None:
        return out
    sessions.pop(index)
    out["sessions"] = sessions
    if out.get("active_session_id") == session_id:
        out["active_session_id"] = sessions[min(index, len(sessions) - 1)]["id"] if sessions else ""
    block = deepcopy(dict(out.get("type_ii") or {}))
    events = []
    for event in block.get("events") or []:
        event = dict(event)
        assignment = dict(event.get("analyzer_assignment") or {})
        if session_id in assignment.values():
            event["analyzer_assignment"] = {band: (None if value == session_id else value) for band, value in assignment.items()}
        events.append(event)
    block["events"] = events
    return _refresh_type_ii(out, block)


# --- Project files ---------------------------------------------------------------


def workspace_to_project_payload(ws: Mapping[str, Any]) -> tuple[dict[str, Any] | None, dict[str, np.ndarray]]:
    """Project-meta friendly workspace and its arrays (names start with :data:`ARRAY_PREFIX`)."""
    normalized = normalize_workspace(ws)
    if is_empty(normalized):
        return None, {}
    arrays: dict[str, np.ndarray] = {}
    sessions_meta = []
    for index, entry in enumerate(normalized["sessions"]):
        session_meta, session_arrays = to_project_payload(entry.get("session"))
        for key, value in session_arrays.items():
            arrays[f"{ARRAY_PREFIX}s{index}_{key}"] = value
        sessions_meta.append(
            {
                "id": entry["id"],
                "name": entry["name"],
                "color": entry["color"],
                "created": entry["created"],
                "session": session_meta,
            }
        )
    # The band-splitting block goes through the flat-session writer, which
    # moves its events' points into arrays.
    carrier = {"type_ii": normalized["type_ii"], "ui": {"restore_max_window": False, "restore_analyzer_window": False}}
    type_ii_meta, type_ii_arrays = to_project_payload(carrier)
    for key, value in type_ii_arrays.items():
        arrays[f"{ARRAY_PREFIX}{key}"] = value
    meta = {
        "version": WORKSPACE_SCHEMA_VERSION,
        "sessions": sessions_meta,
        "active_session_id": normalized["active_session_id"],
        "type_ii": dict((type_ii_meta or {}).get("type_ii") or {}),
    }
    return meta, arrays


def workspace_from_project_payload(meta: Mapping[str, Any] | None, arrays: Mapping[str, Any]) -> dict[str, Any] | None:
    """The workspace :func:`workspace_to_project_payload` wrote; None when ``meta`` is not one."""
    if not isinstance(meta, Mapping) or not isinstance(meta.get("sessions"), Sequence):
        return None
    arrays = arrays or {}
    sessions = []
    for index, item in enumerate(meta.get("sessions") or []):
        if not isinstance(item, Mapping):
            continue
        prefix = f"{ARRAY_PREFIX}s{index}_"
        own = {key[len(prefix):]: value for key, value in arrays.items() if str(key).startswith(prefix)}
        sessions.append({**dict(item), "session": from_project_payload(item.get("session"), own)})
    own = {key[len(ARRAY_PREFIX):]: value for key, value in arrays.items() if str(key).startswith(ARRAY_PREFIX) and not str(key).startswith(f"{ARRAY_PREFIX}s")}
    carrier = from_project_payload({"type_ii": dict(meta.get("type_ii") or {})}, own)
    type_ii = dict((carrier or {}).get("type_ii") or {})
    return normalize_workspace(
        {
            "sessions": sessions,
            "active_session_id": meta.get("active_session_id"),
            "type_ii": type_ii,
        }
    )
