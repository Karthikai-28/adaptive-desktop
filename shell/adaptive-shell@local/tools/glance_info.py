#!/usr/bin/env python3
"""What Glance (glance.js, Super+I) shows that the shell does not already know.

Mario's hub (services/mario-hub, 127.0.0.1:8791) already collects the day: the
calendar, the weather, the Agent Office board, the phone and this computer's load.
This asks it once for its state and keeps only what Glance draws, as JSON on stdout:

    glance_info.py            {"hub": true, "next": {...}, "weather": {...}, ...}

reduce() is pure, so the rules (which event is next, how the office is doing) are
checked without a hub (scripts/verify-glance.py). Nothing is fetched from the
internet here: the hub does that on its own schedule. With the hub not running,
"hub" is false and the cards say so.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "adaptive-desktop" / "mario.json"
DEFAULT_PORT = 8791
TIMEOUT_S = 3


def hub_url():
    port = DEFAULT_PORT
    try:
        port = int(json.loads(CONFIG.read_text()).get("port") or DEFAULT_PORT)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return os.environ.get("ADAPTIVE_GLANCE_HUB") or f"http://127.0.0.1:{port}"


def _card(state, name):
    card = ((state or {}).get("cards") or {}).get(name) or {}
    data = card.get("data") if isinstance(card, dict) else None
    return data if isinstance(data, dict) else {}


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _minutes_of(hhmm):
    try:
        hours, minutes = hhmm.split(":")
        return int(hours) * 60 + int(minutes)
    except (AttributeError, ValueError):
        return None


def next_event(calendar, now):
    """The event still to come or going on now, from today's list: {title, start,
    in_min (negative: started that long ago), where, now, later} or None. All-day
    events are only counted, never 'next'."""
    events = calendar.get("events") if isinstance(calendar.get("events"), list) else []
    local = time.localtime(now)
    minute_now = local.tm_hour * 60 + local.tm_min
    upcoming = []
    for event in events:
        if not isinstance(event, dict) or event.get("all_day"):
            continue
        start = _minutes_of(event.get("start"))
        if start is None:
            continue
        length = max(0, _int(event.get("minutes")))
        if start + max(length, 1) <= minute_now:
            continue        # over
        upcoming.append((start, length, event))
    upcoming.sort(key=lambda item: item[0])
    if not upcoming:
        return None
    start, length, event = upcoming[0]
    return {
        "title": str(event.get("title") or "Untitled"),
        "start": event.get("start"),
        "in_min": start - minute_now,
        "where": str(event.get("where") or ""),
        "now": start <= minute_now,
        "later": len(upcoming) - 1,
    }


def office_summary(office):
    """How the Agent Office is doing: running, how many agents work, how many need you."""
    if not office.get("running"):
        return {"running": False, "error": str(office.get("error") or "")}
    board = office.get("board") if isinstance(office.get("board"), dict) else {}
    agents = board.get("agents") if isinstance(board.get("agents"), list) else []
    working = [a for a in agents if isinstance(a, dict) and a.get("state") in ("working", "running", "busy")]
    needs = sum(max(0, _int(a.get("needs_you"))) for a in agents if isinstance(a, dict))
    task = next((a.get("task") for a in working if a.get("task")), None)
    line = ""
    if isinstance(task, dict):
        line = str(task.get("title") or task.get("goal") or "")
    elif isinstance(task, str):
        line = task
    if not line:
        missions = office.get("missions") if isinstance(office.get("missions"), list) else []
        line = str(missions[0].get("title") or "") if missions and isinstance(missions[0], dict) else ""
    return {"running": True, "paused": bool(office.get("paused")), "agents": len(agents),
            "working": len(working), "needs_you": needs, "line": line[:90]}


def reduce(state, now=None):
    """The hub's state -> what Glance draws."""
    now = time.time() if now is None else now
    out = {"hub": bool(state), "next": None, "all_day": 0, "calendar_note": "",
           "weather": None, "office": None, "phone": None, "system": None}
    if not state:
        return out

    calendar = _card(state, "calendar")
    out["next"] = next_event(calendar, now)
    events = calendar.get("events") if isinstance(calendar.get("events"), list) else []
    # All-day events are never "next"; the card counts them when nothing else is left.
    out["all_day"] = sum(1 for e in events if isinstance(e, dict) and e.get("all_day"))
    if calendar.get("setup") or calendar.get("waiting") or calendar.get("error"):
        out["calendar_note"] = str(calendar.get("error") or "Calendar not connected")

    weather = _card(state, "weather")
    if weather.get("temp") is not None:
        out["weather"] = {key: weather.get(key) for key in ("place", "temp", "feels", "sky", "high", "low", "rain")}

    office = _card(state, "agent_office")
    if office:
        out["office"] = office_summary(office)

    phone = _card(state, "phone")
    if phone:
        out["phone"] = {"linked": bool(phone.get("linked")), "name": str(phone.get("name") or ""),
                        "present": bool(phone.get("present")), "problem": str(phone.get("problem") or "")}

    system = _card(state, "system")
    if system:
        mem = system.get("mem") if isinstance(system.get("mem"), dict) else {}
        gpu = system.get("gpu") if isinstance(system.get("gpu"), dict) else {}
        disk = system.get("disk") if isinstance(system.get("disk"), dict) else {}
        out["system"] = {"cpu": system.get("cpu"), "mem_used": mem.get("used_gb"), "mem_total": mem.get("total_gb"),
                         "gpu": gpu.get("util"), "gpu_name": gpu.get("name") or "",
                         "disk_used": disk.get("used_gb"), "disk_total": disk.get("total_gb")}
    return out


def fetch(url=None, timeout=TIMEOUT_S):
    try:
        with urllib.request.urlopen((url or hub_url()).rstrip("/") + "/api/state", timeout=timeout) as reply:
            data = json.loads(reply.read().decode("utf-8"))
            return data if isinstance(data, dict) else None
    except (OSError, ValueError, urllib.error.URLError):
        return None


def main():
    print(json.dumps(reduce(fetch())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
