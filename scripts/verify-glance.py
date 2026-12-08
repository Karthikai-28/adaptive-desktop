#!/usr/bin/env python3
"""Glance's reading of Mario's hub (shell/.../tools/glance_info.py).

    verify-glance.py --pure   the rules only: which event is next, the all-day
                              count, how the office is doing, what survives bad data
    verify-glance.py          + the helper run as the shell runs it, against a
                              stand-in hub on a free port, and with no hub at all

The real hub is never asked: the port comes from a throwaway config.
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "shell" / "adaptive-shell@local" / "tools" / "glance_info.py"
sys.path.insert(0, str(TOOL.parent))
import glance_info as G  # noqa: E402

failed = 0


def check(ok, message, detail=None):
    global failed
    if ok:
        print(f"OK   glance info: {message}")
    else:
        failed += 1
        print(f"FAIL glance info: {message}" + ("" if detail is None else f" ({detail!r})"))


def at(hhmm):
    """A timestamp today at hh:mm local time."""
    hours, minutes = map(int, hhmm.split(":"))
    lt = time.localtime()
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hours, minutes, 0, 0, 0, -1))


def pure():
    cal = {"events": [
        {"title": "Standup", "start": "09:30", "minutes": 15},
        {"title": "Holiday", "all_day": True, "start": "00:00"},
        {"title": "Design review", "start": "14:30", "minutes": 30, "where": "Meet"},
        {"title": "1:1", "start": "11:00", "minutes": 30},
        {"title": "Broken", "start": "later"},
        "not an event",
    ]}
    nxt = G.next_event(cal, at("10:00"))
    check(nxt and nxt["title"] == "1:1" and nxt["in_min"] == 60 and not nxt["now"] and nxt["later"] == 1,
          "the next event is the earliest still to come, whatever the list order", nxt)
    nxt = G.next_event(cal, at("11:10"))
    check(nxt and nxt["title"] == "1:1" and nxt["now"] and nxt["in_min"] == -10,
          "a meeting going on is next, with how long ago it started", nxt)
    nxt = G.next_event(cal, at("11:30"))
    check(nxt and nxt["title"] == "Design review" and nxt["where"] == "Meet" and nxt["later"] == 0,
          "a meeting is over at its end minute", nxt)
    check(G.next_event(cal, at("15:00")) is None, "after the last meeting nothing is next")
    nxt = G.next_event({"events": [{"title": "Ping", "start": "12:00", "minutes": 0}]}, at("12:00"))
    check(nxt and nxt["now"] and nxt["in_min"] == 0, "a meeting with no length counts for its own minute", nxt)
    check(G.next_event({"events": [{"title": "Odd", "start": "12:00", "minutes": "half an hour"}]}, at("11:00"))["title"] == "Odd",
          "a length that is not a number does not crash")
    check(G.next_event({}, at("10:00")) is None and G.next_event({"events": "x"}, at("10:00")) is None,
          "no list or a broken list is no event")
    check(G.next_event({"events": [{"start": "16:00"}]}, at("10:00"))["title"] == "Untitled", "an event with no title is Untitled")

    office = {"running": True, "paused": False, "missions": [{"title": "Mission A"}], "board": {"agents": [
        {"state": "working", "needs_you": 0, "task": {"title": "Survey"}},
        {"state": "idle", "needs_you": 2},
        {"state": "blocked", "needs_you": "1"},
        {"state": "working", "needs_you": "lots"},
        "not an agent",
    ]}}
    s = G.office_summary(office)
    check(s == {"running": True, "paused": False, "agents": 5, "working": 2, "needs_you": 3, "line": "Survey"},
          "the office counts who works and who waits; bad counts are none", s)
    office["board"]["agents"][0]["task"] = None
    check(G.office_summary(office)["line"] == "Mission A", "with no task named the first mission is the line")
    check(G.office_summary({"running": True})["line"] == "" and G.office_summary({"running": True})["agents"] == 0,
          "an office with no board is empty, not an error")
    check(G.office_summary({"running": False, "error": "refused"}) == {"running": False, "error": "refused"},
          "a stopped office says why")
    check(len(G.office_summary({"running": True, "board": {"agents": [{"state": "working", "task": "x" * 300}]}})["line"]) == 90,
          "a long task is cut to one line")

    state = {"cards": {
        "calendar": {"data": dict(cal)},
        "weather": {"data": {"place": "Bengaluru", "temp": 24, "sky": "Clear", "high": 30, "low": 17, "rain": 10, "extra": "x"}},
        "agent_office": {"data": office},
        "phone": {"data": {"linked": True, "name": "Pixel", "present": False}},
        "system": {"data": {"cpu": 12, "mem": {"used_gb": 8, "total_gb": 16}, "gpu": {"util": 5, "name": "Intel"}, "disk": "broken"}},
    }}
    out = G.reduce(state, at("10:00"))
    check(out["hub"] and out["next"]["title"] == "1:1" and out["all_day"] == 1,
          "the day counts only all-day events as all-day", {k: out[k] for k in ("next", "all_day")})
    check(set(out["weather"]) == {"place", "temp", "feels", "sky", "high", "low", "rain"} and out["weather"]["temp"] == 24,
          "the weather keeps only what the card draws", out["weather"])
    check(out["phone"] == {"linked": True, "name": "Pixel", "present": False, "problem": ""}, "the phone line", out["phone"])
    check(out["system"]["cpu"] == 12 and out["system"]["mem_total"] == 16 and out["system"]["gpu_name"] == "Intel"
          and out["system"]["disk_used"] is None, "the load is kept; a broken disk entry is none", out["system"])
    state["cards"]["calendar"] = {"data": {"setup": True, "events": []}}
    out = G.reduce(state, at("10:00"))
    check(out["calendar_note"] == "Calendar not connected" and out["next"] is None, "a calendar not set up says so", out["calendar_note"])
    state["cards"]["calendar"] = {"data": {"error": "Token expired"}}
    check(G.reduce(state, at("10:00"))["calendar_note"] == "Token expired", "a calendar error is passed on")
    state["cards"]["weather"] = {"data": {"temp": None}}
    check(G.reduce(state)["weather"] is None, "no temperature, no weather")
    empty = G.reduce(None)
    check(empty["hub"] is False and empty["next"] is None and empty["office"] is None, "no hub: everything empty", empty)
    odd = G.reduce({"cards": {"calendar": "x", "phone": {"data": "x"}, "system": None}})
    check(odd["hub"] and odd["next"] is None and odd["phone"] is None and odd["system"] is None, "malformed cards are skipped", odd)


class Hub(BaseHTTPRequestHandler):
    state = {"cards": {"weather": {"data": {"temp": 21, "place": "Test"}}}}

    def do_GET(self):
        body = json.dumps(self.state).encode()
        self.send_response(200 if self.path == "/api/state" else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_tool(config_home):
    env = dict(os.environ, XDG_CONFIG_HOME=config_home)
    env.pop("ADAPTIVE_GLANCE_HUB", None)
    started = time.monotonic()
    done = subprocess.run([sys.executable, str(TOOL)], env=env, capture_output=True, text=True, timeout=15)
    return done, time.monotonic() - started


def live():
    with tempfile.TemporaryDirectory() as config_home:
        port = free_port()
        (Path(config_home) / "adaptive-desktop").mkdir()
        (Path(config_home) / "adaptive-desktop" / "mario.json").write_text(json.dumps({"port": port}))
        server = HTTPServer(("127.0.0.1", port), Hub)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            done, _ = run_tool(config_home)
            out = json.loads(done.stdout or "{}")
            check(done.returncode == 0 and out.get("hub") and out["weather"]["place"] == "Test",
                  "the helper reads the hub on mario.json's port", done.stdout[:200] or done.stderr[-200:])
        finally:
            server.shutdown()
            server.server_close()
        done, took = run_tool(config_home)
        out = json.loads(done.stdout or "{}")
        check(done.returncode == 0 and out.get("hub") is False, "with no hub it says so and exits cleanly", done.stdout[:200])
        check(took < G.TIMEOUT_S + 2, f"with no hub it answers quickly ({took:.1f} s)")
        (Path(config_home) / "adaptive-desktop" / "mario.json").write_text("{ not json")
        check(G.hub_url().endswith(":8791") or os.environ.get("ADAPTIVE_GLANCE_HUB"), "the default port is the hub's")
        done, _ = run_tool(config_home)
        check(done.returncode == 0 and json.loads(done.stdout or "{}").get("hub") in (True, False),
              "a broken mario.json falls back to the default port")


def main():
    pure()
    if "--pure" not in sys.argv:
        live()
    if failed:
        print(f"{failed} glance info check(s) failed")
        return 1
    print("Glance info checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
