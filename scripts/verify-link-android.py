#!/usr/bin/env python3
"""Adaptive Link on Android, for real: an emulator, the app's own client and
this device's keystore, against the real daemon and a stand-in for Google.

verify-link.py plays the phone in Python. This runs the Android code itself:
it starts the daemon in a sandbox, opens pairing, and runs the app's
instrumented test on a running emulator (or a connected phone), pressing
"Pair" on the computer's side when the phone asks.

    scripts/verify-link-android.py

Skips if no Android device is attached to adb or the SDK is not installed.
Start the emulator with: scripts/link-emulator.sh
"""

import base64
import json
import os
import shutil
import site
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SDK = REPO / ".local" / "android-sdk"
APP = REPO / "apps" / "adaptive-link-android"
LINK = REPO / "services" / "adaptive-link"
PORT, PAIRING_PORT, CLOUD_PORT = 47933, 47934, 47953
PIN = "2580"
# How an Android emulator reaches the machine it runs on.
EMULATOR_HOST = "10.0.2.2"


def gradle():
    found = sorted(Path.home().glob(".gradle/wrapper/dists/gradle-8.13-bin/*/gradle-8.13/bin/gradle"))
    return str(found[0]) if found else shutil.which("gradle")


def stop_sandbox(daemon, sandbox):
    """Stop everything started for this run.

    dbus-run-session starts the daemon in a session of its own, so signalling
    the wrapper's process group does not reach it. Every process of this run
    carries the sandbox path in its environment; that is what is looked for.
    """
    import signal
    marker = str(sandbox).encode()
    for entry in os.listdir("/proc"):
        if not entry.isdigit() or int(entry) == os.getpid():
            continue
        try:
            with open(f"/proc/{entry}/environ", "rb") as handle:
                if marker in handle.read():
                    os.kill(int(entry), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            continue
    try:
        os.killpg(daemon.pid, signal.SIGTERM)
        daemon.wait(timeout=10)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        pass
    # The sandbox session mounts a gvfs folder in its runtime directory,
    # which has to be unmounted before the directory can be removed.
    subprocess.run(["fusermount", "-uz", str(Path(sandbox) / "run" / "gvfs")],
                   capture_output=True, check=False)


ABIS = "-Pabi=arm64-v8a,x86_64"   # the app is built for phones; the emulator is x86_64


def stand_in(email="me@example.com"):
    """What tells the app where the stand-in for Google is, as the emulator sees it."""
    base = f"http://{EMULATOR_HOST}:{CLOUD_PORT}"
    return base64.urlsafe_b64encode(json.dumps({
        "api_key": "test-key", "database_url": base, "web_client_id": "web-client",
        "sign_in": f"{base}/signin", "refresh": f"{base}/refresh",
        "test_identity": f"google:{email}", "stun": ""}).encode()).decode()


# How long the daemon waits for the phone to keep a change to the network.
KEEP_S = 12


def screens(check, adb, device, control, build_env, sandbox):
    """Use the app itself, the way its owner does: every button.

    The app is installed fresh, paired through its own pairing screen (with
    the code typed, since an emulator cannot be shown a QR code), and then
    every screen is opened and every control on it pressed. Each screen is
    read back as text through the accessibility tree, and the device log is
    checked for a crash after every step - the first version of this check
    opened the screens and pressed nothing, and missed a crash on the very
    first button.
    """
    import re
    import xml.etree.ElementTree as ET

    def sh(*args, timeout=60):
        return subprocess.run([str(adb), "-s", device, *args], capture_output=True, text=True, timeout=timeout).stdout

    built = subprocess.run([gradle(), "--no-daemon", "-q", "assembleDebug", "assembleDebugAndroidTest", ABIS],
                           cwd=APP, env=build_env, capture_output=True, text=True, timeout=1500)
    if built.returncode != 0:
        check(False, "the app builds")
        print(built.stderr[-2000:])
        return
    sh("uninstall", "com.karthi.adaptivelink")
    # Installed as a person installs it: no permissions granted in advance.
    sh("install", "-r", str(APP / "app/build/outputs/apk/debug/app-debug.apk"), timeout=180)
    on_emulator = device.startswith("emulator-")
    if on_emulator:
        sh("shell", "dumpsys", "battery", "unplug")
        # Beside it, the test's own package: it is what tells the app to use
        # the stand-in for Google. Nothing outside the app can tell it that.
        sh("install", "-r", "-t", str(APP / "app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk"), timeout=180)

    def signed_in_as(email):
        """Whose Google account the phone's account picker will hand the app."""
        sh("shell", "am", "instrument", "-w", "-e", "class",
           "com.karthi.adaptivelink.LinkInstrumentedTest#pointAtStandIn",
           "-e", "cloud", stand_in(email), "com.karthi.adaptivelink.test/androidx.test.runner.AndroidJUnitRunner")

    def nodes():
        """[(label, x, y)] for every piece of text or described control on screen."""
        sh("shell", "uiautomator", "dump", "/sdcard/ui.xml")
        raw = sh("shell", "cat", "/sdcard/ui.xml")
        found = []
        try:
            for node in ET.fromstring(raw[raw.index("<?xml"):]).iter("node"):
                box = re.findall(r"\d+", node.get("bounds", ""))
                if len(box) != 4:
                    continue
                centre = ((int(box[0]) + int(box[2])) // 2, (int(box[1]) + int(box[3])) // 2)
                for label in (node.get("text"), node.get("content-desc")):
                    if label:
                        found.append((label, *centre))
        except (ValueError, ET.ParseError):
            pass
        return found

    def has(*wanted):
        labels = [label for label, _x, _y in nodes()]
        return all(any(w in label for label in labels) for w in wanted)

    # The home screen's tiles: more of them than fit, so one may need scrolling to.
    TILES = {"Apps", "Screen", "Trackpad", "Media", "Presenter", "Run", "Files", "Webcam", "Tasks", "Devices", "Network", "Desktop",
             "Controls", "Scan", "Windows", "Display", "Bluetooth", "Services", "More", "Laptop tools", "Control Center", "Office"}

    def tap(label, wait=1.5, exact=True):
        for attempt in range(2):
            for found, x, y in nodes():
                # Android's own dialogs spell their buttons differently between
                # versions ("While using the app", "WHILE USING THE APP").
                if found.casefold() == label.casefold() or (not exact and label.casefold() in found.casefold()):
                    sh("shell", "input", "tap", str(x), str(y))
                    time.sleep(wait)
                    return True
            if attempt or label not in TILES or not reach(label):
                return False
        return False

    def reach(label):
        """Scroll until `label` is on screen: down, then back up, as a page can
        reopen where it was left, past what is wanted now."""
        for start, end in [("1500", "700")] * 6 + [("700", "1500")] * 10:
            if has(label):
                return True
            sh("shell", "input", "swipe", "540", start, "540", end, "300")
            time.sleep(1)
        return has(label)

    def back(wait=1.2):
        sh("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(wait)

    def until(done, seconds=20):
        for _ in range(seconds):
            if done():
                return True
            time.sleep(1)
        return done()

    def focused():
        return sh("shell", "dumpsys", "window", "displays").split("mCurrentFocus=")[-1].split("\n")[0]

    def crashed():
        # The app's own crashes only: the test tools log theirs in the same place.
        return "Process: com.karthi.adaptivelink" in sh("logcat", "-d", "-s", "AndroidRuntime:E")

    def step(ok, message):
        """A check that also fails if the app has crashed since the last one."""
        dead = crashed()
        check(ok and not dead, message + (" - THE APP CRASHED" if dead else ""))
        if not ok and not dead:
            # What was on screen instead, to make the failure readable.
            print("     on screen:", [label[:28] for label, _x, _y in nodes()][:14], "| focus:", focused().strip()[-50:])
        if dead:
            crash_log = sh("logcat", "-d", "-s", "AndroidRuntime:E")
            print(crash_log[:3500] + "\n...\n" + crash_log[-1500:])
            sh("logcat", "-c")
            sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
            time.sleep(3)

    def shell_home():
        """Back to the mobile desktop's Home, from wherever the last step ended."""
        for _ in range(6):
            if "adaptivelink" not in focused():
                sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
                unlock_app()
            if has("Home", "Running"):
                # The navigation bar's, the last on screen: a page can have its own "Home",
                # as Network does for the Wi-Fi of that name, and that one asks to join it.
                _label, x, y = [node for node in nodes() if node[0] == "Home"][-1]
                sh("shell", "input", "tap", str(x), str(y))
                time.sleep(.5)
                return reach("Pinned")
            back()
        return False

    def home():
        """To the laptop tools (the screens below are opened from there),
        through the mobile desktop's Home."""
        if has("Webcam", "Presenter"):
            return True
        return shell_home() and tap("Laptop tools", wait=2) and has("Webcam", "Presenter")

    def allow_permission():
        for label in ("While using the app", "Allow", "Only this time"):
            if tap(label, wait=1.5):
                return True
        return False

    # A real screen lock, so the app's own lock is exercised as it is on a
    # phone: with none set, the app has nothing to ask for and stays open.
    sh("shell", "locksettings", "set-pin", PIN)
    sh("shell", "svc", "power", "stayon", "true")
    # A fresh device shows a one-time "Viewing full screen" notice over the first
    # immersive screen (the trackpad); mark it as already seen.
    sh("shell", "settings", "put", "secure", "immersive_mode_confirmations", "confirmed")

    def unlock_app():
        """Answer the app's unlock prompt with the PIN, if it is showing."""
        time.sleep(2)
        if not has("airing code") and not has("Connected") and not has("Not connected"):
            sh("shell", "input", "text", PIN)
            sh("shell", "input", "keyevent", "KEYCODE_ENTER")
            time.sleep(3)

    # The computer's owner, pressing Pair when the phone asks.
    def approve():
        """The owner's part, done here on the computer's side: wait for the
        phone's request, check the phone shows the same digits, press Pair.
        Returns (digits matched, the account the computer saw)."""
        for _ in range(120):
            state = control.call("GET", "/pair/state")
            if state.get("state") == "pending":
                time.sleep(1.5)
                matched = has(state["code"][:3])
                control.call("POST", "/pair/decide", {"accept": True})
                return matched, state.get("account", "")
            time.sleep(0.5)
        return False, ""

    def empty_field():
        """Tap the first empty text box. A placeholder drawn behind one (the
        Office chat's "Message") is not in the dump, so it cannot be tapped."""
        sh("shell", "uiautomator", "dump", "/sdcard/ui.xml")
        raw = sh("shell", "cat", "/sdcard/ui.xml")
        try:
            for node in ET.fromstring(raw[raw.index("<?xml"):]).iter("node"):
                box = re.findall(r"\d+", node.get("bounds", ""))
                if node.get("class") == "android.widget.EditText" and not node.get("text") and len(box) == 4:
                    sh("shell", "input", "tap", str((int(box[0]) + int(box[2])) // 2), str((int(box[1]) + int(box[3])) // 2))
                    time.sleep(1)
                    return True
        except (ValueError, ET.ParseError):
            pass
        return False

    def type_into(placeholder, text):
        if not tap(placeholder, wait=1):
            empty_field()
        for start in range(0, len(text), 40):   # in pieces: adb drops long input (120 at a time still lost some)
            sh("shell", "input", "text", text[start:start + 40].replace(" ", "%s"))   # adb types up to the first space
        sh("shell", "input", "keyevent", "KEYCODE_BACK")   # hide the keyboard
        time.sleep(1)

    def pair_by_code():
        control.call("POST", "/unpair")
        started = control.call("POST", "/pair/start")
        offer = json.loads(started["payload"])
        if on_emulator:
            offer["h"] = [EMULATOR_HOST]
        text_code = "ALINK1." + base64.urlsafe_b64encode(json.dumps(offer).encode()).decode().rstrip("=")
        type_into("ALINK1\u2026", text_code)
        tap("Pair with this code", wait=1)
        matched, _account = approve()
        for _ in range(40):
            if has("Connected"):
                break
            time.sleep(1)
        return matched and has("Connected")

    def open_app():
        sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
        unlock_app()

    sh("logcat", "-c")
    # LINK_ANDROID_ONLY=office: pair by code and go straight to the office.
    office_only = os.environ.get("LINK_ANDROID_ONLY") == "office"
    if os.environ.get("LINK_ANDROID_ONLY") == "tools":
        # Paired by code, the shorter way: this run is about the bar and Laptop tools.
        open_app()
        tap("Use a pairing code instead")
        step(pair_by_code(), "code: a typed pairing code pairs the phone")
    elif on_emulator and not office_only and os.environ.get("LINK_ANDROID_ONLY") != "desk":
        # ------------------------------------------ by account, no code
        signed_in_as("someone-else@example.com")
        open_app()
        step(has("Sign in with Google", "Use a pairing code instead"),
             "first run: unlocked with the screen lock, then sign-in first and a pairing code as the other way")
        tap("Sign in with Google", wait=6)
        step(has("No computer is signed in as someone-else@example.com"),
             "sign-in: a phone on another account finds no computer there, and gets no further")
        step(control.call("GET", "/pair/state").get("state") != "pending", "sign-in: and the computer's owner is not asked")

        signed_in_as("me@example.com")
        open_app()
        step(tap("Sign out of", exact=False, wait=2) and has("Sign in with Google"),
             "sign-in: the phone signs out of that account")
        tap("Sign in with Google", wait=1)
        matched, account = approve()
        for _ in range(40):
            if has("Connected"):
                break
            time.sleep(1)
        step(matched and account == "me@example.com",
             "sign-in: with the computer's account the phone asks without a code, and shows the same six digits")
        step(has("Connected", "Pinned", "Running"), "sign-in: approved on the computer, connected, at the mobile desktop")
    else:
        open_app()
        step(has("Use a pairing code instead") or has("Scan pairing code"), "first run: unlocked with the screen lock")
        tap("Use a pairing code instead")
        step(pair_by_code(), "code: a typed pairing code pairs the phone")

    if os.environ.get("LINK_ANDROID_ONLY") == "desk":
        from concurrent.futures import ThreadPoolExecutor
        layout = sandbox / "home/.config/adaptive-desktop/link/desk.json"
        layout.parent.mkdir(parents=True, exist_ok=True)
        layout.write_text(json.dumps({"tiles": ["claude", "usage"], "night_start": 7, "night_end": 7, "idle_seconds": 120}))
        control.call("POST", "/configure", {"claude": True, "allow_exec": True})
        sh("shell", "dumpsys", "battery", "set", "ac", "1")
        step(until(lambda: "DeskActivity" in focused(), 25), "desk: charging and connected opens the panel")
        step(has("Claude") and has("Usage"), "desk: configured tiles render")
        with ThreadPoolExecutor(max_workers=1) as pool:
            for choice, button in (("deny", "Deny"), ("allow", "Allow"), ("session", "For session")):
                pending = pool.submit(control.call, "POST", "/claude/ask", {
                    "session_id": "desk-fixture", "cwd": "/tmp/desk-fixture", "tool_name": "Bash",
                    "tool_input": {"command": "echo desk-fixture"}, "at": time.time(),
                    "permission_suggestions": [{"type": "addRules", "behavior": "allow", "destination": "localSettings",
                                               "rules": [{"toolName": "Bash", "ruleContent": "echo desk-fixture"}]}]}, timeout=125)
                step(until(lambda: has("echo desk-fixture", "Allow", "Deny"), 20), "claude: permission card renders")
                tap(button, exact=True, wait=2)
                if choice != "deny":
                    sh("shell", "input", "text", PIN)
                    sh("shell", "input", "keyevent", "KEYCODE_ENTER")
                result = pending.result(timeout=125)
                step(result.get("behavior") == ("deny" if choice == "deny" else "allow"), f"claude: {choice} returns the signed decision")
                if choice == "session":
                    step(result.get("updatedPermissions", [{}])[0].get("destination") == "session", "claude: permission is session scoped")
                step(until(lambda: not has("echo desk-fixture")), "claude: answered card is withdrawn")
        sh("shell", "dumpsys", "battery", "unplug")
        step(until(lambda: "DeskActivity" not in focused()), "desk: unplug returns to the previous screen")
        sh("shell", "locksettings", "clear", "--old", PIN)
        sh("shell", "dumpsys", "battery", "reset")
        return

    if not office_only:
        # ------------------------------------------------ the mobile desktop
        # Opening the app lands on the laptop's mobile desktop, not a dashboard.
        step(shell_home() and has("Home", "Apps", "Running") and reach("Laptop tools") and has("Files", "Control", "Laptop tools"),
             "mobile desktop: the app opens at Home, with its pins and Home, All Apps and Running")
        if os.environ.get("LINK_ANDROID_ONLY") == "tools":
            # The bottom bar holds every place without scrolling, Laptop tools among them;
            # it opens on the full screen, which takes the whole phone, bar and all.
            def tools_shot(name):
                # The app's window is secure (no screencap from inside the phone); the
                # emulator can still take the picture from the host's side.
                folder = os.environ.get("LINK_ANDROID_SHOTS")
                if folder and on_emulator:
                    taken = Path(tempfile.mkdtemp())
                    sh("emu", "screenrecord", "screenshot", str(taken))
                    Path(folder).mkdir(parents=True, exist_ok=True)
                    for png in taken.glob("*.png"):
                        shutil.move(str(png), str(Path(folder) / f"{name}.png"))
                    shutil.rmtree(taken, ignore_errors=True)
            bar = ("Home", "Apps", "Running", "Laptop tools", "Desk", "Office", "Files", "Control")
            step(has(*bar), "bar: all eight places are on screen at once, Laptop tools included")
            tools_shot("bar-home")
            step(tap("Laptop tools", wait=3) and has("Full screen control", "Screen", "Trackpad", "Presenter", "Webcam"),
                 "laptop tools: the full screen first, the tools in the hand under it, the rest below")
            tools_shot("laptop-tools")
            tap("Full screen control", wait=2)
            tools_shot("full-screen-rail")
            # The buttons tuck away after a few seconds; the tab on the edge brings them back.
            until(lambda: not has("Connecting"), 15)
            tap("Show screen controls", wait=1)
            step(has("Keyboard", "Scroll mode", "Leave full screen") and not has("Running"),
                 "full screen: the laptop's screen fills the phone, the buttons on the right, no bar under it")
            tools_shot("full-screen")
            tap("Show screen controls", wait=1)
            tap("Keyboard", wait=1.5)
            step(has("Type, then send", "Leave full screen"), "full screen: the keyboard opens without leaving it")
            tools_shot("full-screen-keyboard")
            back()
            step(until(lambda: has("Full screen control", "Running"), 10), "full screen: back leaves it for Laptop tools, bar and all")
            sh("shell", "locksettings", "clear", "--old", PIN)
            return
        if os.environ.get("LINK_ANDROID_ONLY") == "refresh":
            # Home is scrollable; return to its visible connection actions.
            for _ in range(3):
                sh("shell", "input", "swipe", "540", "700", "540", "1700", "250")
            step(tap("Refresh", wait=2) and until(lambda: has("Connected", "AI usage"), 30),
                 "refresh: the visible button reloads status and leaves usage available")
            step(tap("Reconnect", wait=2) and until(lambda: has("Connected", "AI usage"), 45),
                 "reconnect: the visible button rebuilds transport without unpairing")
            step(not has("Could not load usage") and not has("Usage unavailable"), "usage: the live response is rendered after reconnect")
            sh("shell", "locksettings", "clear", "--old", PIN)
            return
        tap("All Apps", wait=3)
        step(has("Search your apps", "All apps", "Favorites"),
             "mobile desktop: the drawer lists the laptop's installed apps beside the phone's own tools")
        # Typed straight in: Back, to hide the keyboard, would leave the drawer.
        tap("Search your apps", wait=1)
        sh("shell", "input", "text", "Pocket")
        time.sleep(1.5)
        step(has("Pocket fixture") and not has("Laptop tools"), "mobile desktop: the drawer is searched by name")
        sh("shell", "input", "keyevent", "KEYCODE_HOME")
        time.sleep(2)
        sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
        time.sleep(2)
        # The search field's placeholder goes once something is typed; the query itself stays.
        step(has("Pocket fixture") and any(label == "Pocket" for label, _x, _y in nodes()),
             "navigation: launcher resume keeps the current destination and search")
        sh("shell", "settings", "put", "system", "user_rotation", "1")
        sh("shell", "settings", "put", "system", "accelerometer_rotation", "0")
        time.sleep(2)
        sh("shell", "settings", "put", "system", "user_rotation", "0")
        time.sleep(2)
        step(has("Pocket fixture"), "navigation: rotation preserves the selected drawer state")
        sh("shell", "am", "force-stop", "com.karthi.adaptivelink")
        sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
        unlock_app()
        step(has("Pocket fixture") and not has("Laptop tools"),
             "navigation: process recreation restores the destination and filter")
        tap("Pocket fixture", wait=8)
        started = sandbox / "home" / "pocket-started.txt"
        step(until(started.exists, 20) and "ADAPTIVE_MOBILE_ROOT" in started.read_text()
             and has("Windows", "Controls"),
             "mobile desktop: an app opens in the phone's own session, filling the screen with its controls on demand")
        tap("Controls", wait=2)
        step(has("Edit layouts"), "mobile desktop: an app's saved controls open beside it when asked for")
        tap("Running", wait=3)
        step(has("Pocket fixture", "End session"), "mobile desktop: Running lists the apps running on the phone")
        tap("Home", wait=2)
        step(has("Phone workspace"), "mobile desktop: Home keeps private phone-session apps separate")
        tap("Control Center", wait=2)
        step(has("Network & Wi-Fi", "Sound & displays", "Power & accessories"), "control center: the laptop's settings, natively")
        tap("Sound & displays", wait=5)
        step(has("Displays", "Sound comes out of"), "control center: a section opens on the laptop's own services")
        back(2)
        step(has("Network & Wi-Fi", "Sound & displays"), "navigation: Back returns to the preceding Control Center screen")
        shell_home()
        back(2)
        step("adaptivelink" not in focused(), "navigation: Back at Home backgrounds the task normally")
        sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
        time.sleep(2)
        tap("Running", wait=2)
        tap("End session", wait=1.5)
        tap("Close normally", wait=6)
        closed = until((sandbox / "home" / "pocket-closed.txt").exists, 10)
        tap("Running", wait=3)
        step(closed and has("No phone applications are open"), "mobile desktop: ending the session closes its apps normally")
        home()

    # ------------------------------------------------------------ the agent office
    # A throwaway office (main() starts it) that cannot reach Gemini or Claude: every request is real,
    # and an agent's turn fails at once instead of spending quota.
    shots = os.environ.get("LINK_ANDROID_SHOTS")
    hold = os.environ.get("LINK_ANDROID_HOLD")
    if office_only and hold:
        # Leave everything up for driving by hand until the file named is deleted.
        Path(hold).write_text(str(os.getpid()))
        while Path(hold).exists():
            time.sleep(2)
        sh("shell", "locksettings", "clear", "--old", PIN)
        return

    def shot(name):
        if shots:
            Path(shots).mkdir(parents=True, exist_ok=True)
            png = subprocess.run([str(adb), "-s", device, "exec-out", "screencap", "-p"], capture_output=True, timeout=30).stdout
            (Path(shots) / f"{name}.png").write_bytes(png)

    shell_home()
    step(has("Office"), "office: pinned on the mobile desktop's Home")
    tap("Office", wait=5)
    step(until(lambda: has("Manager", "Team", "Maya", "Claude"), 20), "office: the team, live from the computer, with their states")
    shot("office-team")
    tap("Maya", wait=3)
    step(has("Chat", "Work", "Speak"), "office: an agent's page opens on the conversation")
    type_into("Message", "Hello from the phone")
    tap("Send", wait=3)
    step(until(lambda: has("Hello from the phone"), 15), "office: a message to an agent is sent and shown")
    step(until(lambda: has("couldn't") or has("Maya ·") or has("problem"), 40), "office: the agent's answer comes back live")
    shot("office-chat")
    tap("Work", wait=3)
    step(has("Assign a task"), "office: the agent's work and activity")
    back()
    tap("Tasks", wait=2)
    tap("+ New", wait=2)
    step(has("New task", "WHO", "WHAT"), "office: a task is written on the phone")
    type_into("Title", "Phone test task")
    step(reach("Assign to Maya") and tap("Assign to Maya", wait=4), "office: the assignment button is reachable and submits")
    tap("All", wait=2)
    step(until(lambda: has("Phone test task") and not has("New task"), 15), "office: it is assigned and appears on the board")
    shot("office-tasks")
    tap("Phone test task", exact=False, wait=3)
    # Section headings are drawn in capitals.
    step(has("Task #", "BRIEF") or has("Task #", "PROBLEM") or has("Task #", "ACTIVITY"), "office: a task opens with its report and activity")
    back()
    tap("Meeting", wait=2)
    step(has("CALL A MEETING", "WHO"), "office: a meeting is called from the phone")
    tap("Zoe", wait=1)
    reach("Start meeting")   # below the whole team
    tap("Start meeting", wait=4)
    step(until(lambda: has("Meeting started", "End"), 15), "office: it starts, with the room's transcript and hands-free")
    shot("office-meeting")
    tap("End", wait=6)
    step(until(lambda: has("CALL A MEETING"), 30), "office: and ends, with notes written")
    tap("More", wait=2)
    step(has("Autopilot", "Pause all work", "Agents working at once"), "office: the office's settings")
    shot("office-more")
    tap("Workspace", wait=3)
    step(has("projects") or has("meetings"), "office: the workspace's files are browsed")
    back()
    back()
    step(not has("Autopilot"), "office: Back leaves the office")
    if office_only:
        sh("shell", "locksettings", "clear", "--old", PIN)   # as the full run leaves it
        return

    # Power buttons are pressed below. With power turned off on the computer
    # they are refused, which is what is checked - a real lock or suspend
    # here would act on the machine running this test.
    control.call("POST", "/configure", {"allow_power": False})

    # ------------------------------------------------------------ screen
    def audited(action):
        return [e["detail"] for e in control.call("GET", "/log")["entries"] if e["action"] == action]

    home()
    tap("Screen", wait=4)
    for _ in range(15):
        if not has("Connecting"):
            break
        time.sleep(1)
    # "Connecting" goes only when a frame of video has been decoded and drawn.
    step(not has("Connecting") and not has("could not be started")
         and "video connected" in audited("screen-video"), "screen: the picture arrives, as video")
    tap("Picture and sound", wait=1.5)
    step(has("Low quality", "High quality") and has("Video: on", "Sound: on") and has("Use this phone as another display"),
         "screen: quality, video, sound and which display are chosen in one place")
    tap("Use this phone as another display", wait=5)
    import virtual_display
    if virtual_display.capacity() == 0:
        step(has("no display to spare"), "screen: says so when the computer has no output to make another display of")
    else:
        # This machine has a card to make one with; the test desktop (Xvfb) cannot show it.
        step(has("the desktop did not see it"), "screen: says so when the display it made is not taken up by the desktop")
    tap("Picture and sound", wait=1.5)
    tap("Low quality", wait=3, exact=False)   # "Low quality (Data saver)"
    for _ in range(10):
        if not has("Connecting"):
            break
        time.sleep(1)
    step(not has("Connecting") and not has("could not be started") and any("video low" in d for d in audited("screen")),
         "screen: another quality starts the video again at that size")
    tap("Picture and sound", wait=1.5)
    tap("Video: on (less data)", wait=6)
    step(has("The computer's screen") and not has("Connecting") and audited("screen")[-1] == "low",
         "screen: with video off it arrives a picture at a time, as before")
    tap("Picture and sound", wait=1.5)
    tap("Video: off (a picture at a time)", wait=6)
    for label in ("Keyboard", "Scroll mode", "Scroll mode", "Keyboard"):
        tap(label, wait=1.2)
    step(has("Screen") and not has("could not be started"), "screen: video again, with the keyboard and scroll mode")
    sh("shell", "input", "tap", "540", "900")
    sh("shell", "input", "swipe", "400", "800", "700", "1000", "300")
    time.sleep(1)
    step(has("Screen"), "screen: a tap and a drag on the picture")
    home()

    # ---------------------------------------------------------- trackpad
    tap("Trackpad")
    time.sleep(2)
    sh("shell", "input", "swipe", "300", "700", "600", "900", "300")
    sh("shell", "input", "tap", "400", "800")
    step(has("Show trackpad controls", "Move"), "trackpad: an edge-to-edge surface, held upright")
    if on_emulator:
        # Turned by the (emulated) accelerometer, as a hand turns it, with
        # auto-rotate off: the trackpad follows, and is still the trackpad.
        sh("emu", "sensor", "set", "acceleration", "9.8:0:0")
        time.sleep(3)
        turned = "mCurrentRotation=ROTATION_0" not in sh("shell", "dumpsys", "window", "displays")
        sh("shell", "input", "swipe", "300", "400", "600", "500", "300")
        sh("shell", "input", "tap", "400", "400")
        step(turned and has("Show trackpad controls", "Move"), "trackpad: turns sideways with the phone and keeps working")
        sh("emu", "sensor", "set", "acceleration", "0:9.8:0")
        time.sleep(3)
        upright = "mCurrentRotation=ROTATION_0" in sh("shell", "dumpsys", "window", "displays")
        step(upright and has("Show trackpad controls", "Move"), "trackpad: turns upright again and keeps working")
    tap("Show trackpad controls")
    for label in ("Left", "Middle", "Right"):
        tap(label, wait=0.8)
    tap("Show keyboard")
    for label in ("Esc", "Enter"):
        tap(label, wait=0.8)
    step(has("Trackpad", "Hide keyboard"), "trackpad: pointer, mouse buttons, Air, Ink and keyboard remain available")
    tap("Hide keyboard", wait=1)
    home()
    # With auto-rotate off (the navigation checks turn it off), Android keeps the
    # trackpad's last rotation as the locked one after the app lets go of it, so
    # once it has (not before), lock it back to portrait through the window manager,
    # which overrides the user_rotation setting.
    sh("shell", "wm", "user-rotation", "-d", "0", "lock", "0")
    time.sleep(2)
    home()

    # ------------------------------------------------------------- media
    tap("Media", wait=3)
    for label in ("Louder", "Quieter", "Mute"):
        tap(label, wait=0.8)
    step(has("Nothing is playing"), "media: the volume buttons, with nothing playing")
    home()

    # --------------------------------------------------------- presenter
    tap("Presenter")
    for label in ("Next", "Previous", "Start (F5)", "Blank", "End (Esc)", "Pause", "Reset"):
        tap(label, wait=0.7)
    sh("shell", "input", "keyevent", "KEYCODE_VOLUME_DOWN")
    sh("shell", "input", "keyevent", "KEYCODE_VOLUME_UP")
    time.sleep(1)
    step(has("Next", "Previous"), "presenter: every button, the timer, and the volume keys")
    home()

    # --------------------------------------------------------------- run
    tap("Run")
    if tap("A command to run on the computer", wait=1):
        sh("shell", "input", "text", "echo%sscreen-check")
        sh("shell", "input", "keyevent", "KEYCODE_ENTER")
        time.sleep(4)
    step(has("screen-check", "finished: 0"), "run: a command typed on the phone runs and its output is shown")
    tap("Save", wait=1.5)
    if tap("A name for its button", wait=1):
        sh("shell", "input", "text", "Greet")
        time.sleep(1)
    tap("Keep", wait=1.5)
    sh("shell", "input", "keyevent", "KEYCODE_BACK")   # the keyboard, if it is still up
    time.sleep(1)
    step(has("Greet") and not has("Keep"), "run: a command is kept as a button")
    control.call("POST", "/configure", {"allow_exec": True})
    before = len([e for e in control.call("GET", "/log")["entries"] if e["action"] == "exec"])
    tap("Greet", wait=4)
    after = len([e for e in control.call("GET", "/log")["entries"] if e["action"] == "exec"])
    step(after == before + 1 and has("finished: 0"), "run: and runs again with one tap")
    home()

    # ------------------------------------------------------------- files
    tap("Files", wait=3)
    step(tap("Downloads", wait=2.5) and has("movie.mkv"), "files: a folder opens")
    tap("movie.mkv", wait=1.5)
    step(has("Open on computer", "Download to phone"), "files: a file offers open and download")
    tap("Download to phone", wait=4)
    step(has("is in this phone"), "files: a file downloads to the phone")
    tap("Send a file to the computer", wait=3)
    step("adaptivelink" not in focused(), f"files: the picker for sending a file opens ({focused().strip()[-50:]})")
    back(2)
    step(home(), "files: back in the app after the picker")

    # ---------------------------------- tasks, devices, network, desktop
    tap("Tasks", wait=4)
    step(has("Memory", "Processor") and has("Load"), "tasks: the machine's load and its processes")
    tap("Memory", wait=2)
    if tap("Find a process", wait=1):
        sh("shell", "input", "text", "xvfb")
        sh("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(5)
    step(reach("xvfb-run"), "tasks: a process is found by name")
    tap("xvfb-run", wait=1.5)
    step(has("End", "Kill", "Pause"), "tasks: a process can be paused, ended or killed")
    step(has("Priority", "And everything it started"), "tasks: its priority, and whether to act on what it started")
    tap("Low", wait=5)
    step(has("low priority"), "tasks: a process is made less important from the phone")
    home()

    tap("Devices", wait=4)
    step(has("USB") and reach("Drives"), "devices: USB devices and drives")   # below this machine's USB list
    for _ in range(4):   # the mounted drive is further down the list
        if has("Browse"):
            break
        sh("shell", "input", "swipe", "540", "1700", "540", "700", "300")
        time.sleep(1)
    tap("Browse", wait=3)
    step(has("Send a file to the computer"), "devices: a drive opens in Files")
    home()

    def network_now():
        return json.loads((sandbox / "tools/network.json").read_text())

    tap("Network", wait=5)
    step(has("Received", "Sent"), "network: the connections and what they carry")
    step(reach("Look for networks") and has("Wi-Fi on the computer", "Cafe: Open", "Other"),
         "network: Wi-Fi and the networks in range")
    tap("Cafe: Open", wait=1.5)
    step(has("Join Cafe: Open?", "puts it back"), "network: a change that could cut the phone off is asked about first")
    tap("Go ahead", wait=6)
    time.sleep(KEEP_S + 3)
    step(network_now()["active"] == "Cafe: Open",
         "network: a network is joined from the phone, and kept because the phone still reaches the computer")
    reach("Other")
    tap("Other", wait=1.5)
    if tap("Password", wait=1):
        sh("shell", "input", "text", "correct-horse")
        time.sleep(1)
    tap("Join", wait=8)
    step(network_now()["active"] == "Other", "network: a network is joined with its password")
    reach("Work VPN")
    step(reach("DNS"), "network: the VPNs and the DNS servers")
    home()

    def machine_now():
        return json.loads((sandbox / "tools/machine.json").read_text())

    tap("Tasks", wait=5)
    step(has("Balanced", "Power saver"), "tasks: the power profile, beside the load")
    tap("Power saver", wait=4)
    step(machine_now()["profile"] == "balanced" and has("turned off on the computer"),
         "tasks: the power profile is not changed while the computer has power actions turned off")
    control.call("POST", "/configure", {"allow_power": True})   # the profile only: suspend and the rest are stand-ins here
    tap("Power saver", wait=4)
    control.call("POST", "/configure", {"allow_power": False})
    step(machine_now()["profile"] == "power-saver", "tasks: the power profile is changed from the phone")
    home()

    reach("Services")
    tap("Bluetooth", wait=5)
    step(has("Bluetooth on the computer", "Check Headphones", "Check Mouse"), "bluetooth: the devices the computer knows")
    tap("Connect", wait=5)
    step(len(machine_now()["connected"]) == 1 and has("Disconnect"), "bluetooth: a device is connected from the phone")
    home()

    reach("Services")
    tap("Display", wait=5)
    step(has("Displays", "Sound comes out of") and has("Check Speakers"), "display and sound: the displays and the sound devices")
    reach("Check Headset")
    tap("Use", wait=4)
    step(machine_now()["sink"] == "headset.check", "sound: another output is chosen from the phone")
    home()

    reach("Services")
    tap("Services", wait=5)
    step(has("sync", "backup") and has("running", "stopped"), "services: the owner's services and whether each runs")
    tap("backup", wait=1.5)
    tap("Start", wait=4)
    step("backup.service" in machine_now()["running"], "services: one is started from the phone")
    home()

    reach("Services")
    tap("Windows", wait=5)
    step(has("No windows are open"), "windows: says so when none are open (the checks' screen has no window manager)")
    home()

    tap("Desktop", wait=4)
    step(has("Quick note", "Focus") and has("Project"), "desktop: projects, notes, focus and windows")
    if tap("A line for the project's inbox", wait=1):
        sh("shell", "input", "text", "phone-note-check")
        sh("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(1)
    tap("Add note", wait=3)
    inbox = sandbox / "home/.local/share/adaptive-desktop/notes/General/Inbox.md"
    step(has("Noted in General") and inbox.exists() and "phone-note-check" in inbox.read_text(),
         "desktop: a note typed on the phone lands in the inbox on the computer")
    tap("Git", wait=3)
    step(has("Close"), "desktop: a report opens")
    tap("Close", wait=1)
    home()

    # ------------------------------------------------------------ webcam
    tap("Webcam", wait=3)
    allow_permission()
    time.sleep(4)
    # Whether the machine running this has the virtual camera decides which
    # of the two the app should say.
    installed = Path("/dev/video10").exists()
    step(has("Webcam") and has("virtual camera is not installed") != installed,
         "webcam: the camera opens, and says so if the computer has no virtual camera")
    tap("Switch camera", wait=3)
    step(has("Webcam"), "webcam: switching cameras")
    sh("shell", "pm", "grant", "com.karthi.adaptivelink", "android.permission.RECORD_AUDIO")
    for label, _x, y in nodes():
        if label.startswith("This phone's microphone as well"):
            sh("shell", "input", "tap", "980", str(y))
            break
    time.sleep(4)
    step(has("no sound server"), "microphone: offered, and says so when the computer has nowhere to give it")
    home()

    # ------------------------------------------------------------- share
    def share(text):
        sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.ShareActivity", "-a", "android.intent.action.SEND",
           "-t", "text/plain", "--es", "android.intent.extra.TEXT", text)
        time.sleep(4)

    def logged(action):
        return [e["detail"] for e in control.call("GET", "/log")["entries"] if e["action"] == action]

    share("https://example.org/shared-page")
    step(has("Send to", "Open on the computer", "Copy to its clipboard"), "share: a link shared from another app offers the computer")
    tap("Open on the computer", wait=4)
    step(has("Opened on the computer") and logged("open-url")[-1:] == ["https://example.org/shared-page"],
         "share: the link is opened on the computer")
    tap("Done", wait=1.5)
    share("remember-the-milk")
    step(has("Add to the project's notes") and not has("Open on the computer"), "share: plain text is not offered as a link")
    tap("Add to the project's notes", wait=4)
    inbox = sandbox / "home/.local/share/adaptive-desktop/notes/General/Inbox.md"
    step(has("Added to the project's inbox") and "remember-the-milk" in inbox.read_text(), "share: text is added to the computer's notes")
    tap("Done", wait=1.5)
    home()

    # -------------------------------------------------------------- more
    reach("More")
    tap("More", wait=2)
    tap("Get from computer", wait=2)
    tap("Send to computer", wait=2)
    step(reach("How the link is"), "more: how the link is, as the computer sees itself")
    home()
    reach("More")
    tap("More", wait=2)
    step(has("Clipboard"), "more: clipboard both ways")
    tap("Lock", wait=2)
    step(has("turned off on the computer"), "more: a power action is refused when the computer has it turned off")
    # The power buttons scroll sideways; on a narrow screen Suspend is past the edge.
    for label, _x, y in nodes():
        if label == "Screen off":
            sh("shell", "input", "swipe", "900", str(y), "200", str(y), "300")
            time.sleep(1)
            break
    tap("Suspend", wait=1.5)
    step(has("Cancel", "Yes"), "more: suspend asks first")
    tap("Cancel", wait=1)
    reach("Show them on the computer")
    # The switch sits at the right-hand end of its label's row.
    for label, _x, y in nodes():
        if label == "Show them on the computer":
            sh("shell", "input", "tap", "980", str(y))
            break
    time.sleep(3)
    step("adaptivelink" not in focused() or has("Allow Adaptive Link"),
         "more: the notifications switch opens Android's notification access")
    if "adaptivelink" not in focused():
        back(2)
    home()
    reach("More")
    tap("More", wait=2)
    reach("The computer's own notifications as well")
    for label, _x, y in nodes():
        if label.startswith("Alerts on this phone"):
            sh("shell", "input", "tap", "980", str(y))
            break
    time.sleep(2)
    allow_permission()
    time.sleep(4)
    step("EventsService" in sh("shell", "dumpsys", "activity", "services", "com.karthi.adaptivelink"),
         "alerts: the phone stays listening once the owner turns them on")
    machine = json.loads((sandbox / "tools/machine.json").read_text())
    (sandbox / "tools/machine.json").write_text(json.dumps(dict(machine, failed=["sync.service"])))
    for _ in range(15):
        if "A service has failed" in sh("shell", "dumpsys", "notification", "--noredact"):
            break
        time.sleep(2)
    step("A service has failed" in sh("shell", "dumpsys", "notification", "--noredact"),
         "alerts: something going wrong on the computer is shown on the phone")

    # ------------------------------- the phone and the computer together
    def switch(label):
        """Flip the switch at the end of a row in More, found by how its label starts."""
        reach(label)
        for found, _x, y in nodes():
            if found.startswith(label):
                sh("shell", "input", "tap", "980", str(y))
                time.sleep(2)
                return True
        return False

    def notified(text):
        return text in sh("shell", "dumpsys", "notification", "--noredact")

    step(has("Use this phone's microphone and speaker for meetings"),
         "meeting audio: offered as a background phone-and-computer feature")
    switch("Find this phone")
    time.sleep(5)
    rang = control.call("POST", "/ring")["ok"]
    step(rang and until(lambda: notified("is looking for this phone")), "find: the computer makes the phone ring")
    step(until(lambda: (control.status()["phones"][-1].get("state") or {}).get("battery") is not None),
         "phone: its battery is known to the computer")

    # Approving sudo: the helper, as root would run it, with root's copy of this phone's key.
    control.call("POST", "/configure", {"allow_power": True})   # the lock, the suspend and the rest are stand-ins here
    switch("Approve with this phone")
    time.sleep(5)
    paired = json.loads((sandbox / "home/.config/adaptive-desktop/link/phones.json").read_text())["phones"]
    keys = sandbox / "approvers"
    keys.mkdir()
    (keys / "phone.pem").write_bytes(subprocess.run(["openssl", "x509", "-pubkey", "-noout"],
                                                    input=paired[-1]["cert_pem"].encode(), capture_output=True).stdout)
    helper = subprocess.Popen([sys.executable, str(REPO / "scripts/link-approve.py")],
                              env=dict(os.environ, LINK_SOCKET=str(sandbox / "run/adaptive-link.sock"), LINK_APPROVERS=str(keys),
                                       # The sandbox's paired phones, not this machine's own.
                                       HOME=str(sandbox / "home")))
    asked = until(lambda: notified("Allow administrator rights"))
    sh("shell", "cmd", "statusbar", "expand-notifications")
    time.sleep(2)
    tap("Allow administrator rights on", exact=False, wait=4)
    step(asked and has("Approve", "Refuse") and has("Say yes only if you asked"), "approvals: sudo's question is put to the owner on the phone")
    tap("Approve", wait=3)
    sh("shell", "input", "text", PIN)
    sh("shell", "input", "keyevent", "KEYCODE_ENTER")
    try:
        verdict = helper.wait(timeout=45)
    except subprocess.TimeoutExpired:
        helper.kill()
        verdict = None
    step(verdict == 0, f"approvals: the owner's screen lock, then the phone's signature, is what sudo's helper accepts ({verdict})")
    control.call("POST", "/configure", {"allow_power": False})
    sh("shell", "cmd", "statusbar", "collapse")
    time.sleep(2)

    # Texts and calls, with the emulator's own telephone.
    for permission in ("RECEIVE_SMS", "SEND_SMS", "READ_PHONE_STATE", "READ_CALL_LOG"):
        sh("shell", "pm", "grant", "com.karthi.adaptivelink", f"android.permission.{permission}")
    home()
    reach("More")
    tap("More", wait=2)
    switch("Calls and text messages")
    time.sleep(5)
    sh("emu", "sms", "send", "5550100", "Your login code is 482913")
    step(until(lambda: any("482913" in m["text"] for m in control.call("POST", "/sms", {})["messages"])),
         "texts: a message arriving on the phone is shown on the computer")
    sent = control.call("POST", "/sms", {"to": "5550123", "text": "On my way"}, 45)
    step(sent["ok"], f"texts: one written on the computer is sent by the phone ({sent.get('text')})")
    sh("emu", "gsm", "call", "5550111")
    step(until(lambda: "call" in [e["action"] for e in control.call("GET", "/log")["entries"]]),
         "calls: a call to the phone is shown on the computer")
    sh("emu", "gsm", "cancel", "5550111")

    # ------------------------------------------------ the owner's own buttons
    home()
    reach("Services")
    tap("Controls", wait=3)
    step(has("A page of buttons of your own"), "controls: an empty page says what it is for")
    tap("Add a button", wait=1.5)
    for field, text in (("What the button says", "Quiet"),):
        tap(field, wait=1)
        sh("shell", "input", "text", text)
    tap("Action", wait=1)
    tap("lock, play-pause, next, mute or focus", wait=1)
    sh("shell", "input", "text", "mute")
    sh("shell", "input", "keyevent", "KEYCODE_BACK")
    time.sleep(1)
    tap("Add", wait=2)
    before = machine_now()["muted"]
    tap("Quiet", wait=5)
    step(machine_now()["muted"] != before, "controls: a button of the owner's own does what it was made for")
    sh("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", "adaptivelink://do/mute")
    step(until(lambda: machine_now()["muted"] == before, 12), "tags: a tag, or a link, for a one-tap action does it")
    sh("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", "'adaptivelink://do/control/Quiet?k=wrong'")
    time.sleep(6)
    step(machine_now()["muted"] == before, "tags: one of the owner's buttons is pressed only by a tag this phone wrote")
    tap("Game pad", wait=2)
    step(has("WASD", "Arrows") and has("A", "B"), "game pad: a stick and buttons that hold keys down")
    home()

    # ------------------------------------------------------- app layouts
    tap("Apps", wait=5)
    step(has("Search apps", "Refresh"), "apps: searchable application library opens")
    tap("Layouts", wait=3)
    step(has("Global layouts", "My controls"), "layouts: legacy buttons migrate to a global layout")
    tap("New", wait=2)
    step(has("Edit layout", "Layout name", "Add button"), "layouts: new layout opens the editor")
    tap("Add button", wait=2)
    step(has("Edit button", "Label", "Step 1"), "layouts: button editor exposes explicit action steps")
    tap("Done", wait=2)
    tap("Save", wait=4)
    step(has("New layout", "1 controls"), "layouts: custom layout is saved and listed")
    tap("New", wait=2)
    tap("Save", wait=3)
    home()
    tap("Apps", wait=3)
    tap("Layouts", wait=3)
    step(has("New layout", "My controls"), "layouts: several layouts survive leaving and reopening Apps")
    home()

    # ------------------------------------------------------------- scan
    reach("Services")
    tap("Scan", wait=3)
    allow_permission()
    time.sleep(4)
    tap("Photograph the page", wait=8)
    step(has("Use this page", "Take it again") and has("Drag the corners"), "scan: a page is photographed, and its corners can be set")
    tap("Use this page", wait=2)
    tap("Send as PDF", wait=10)
    scans = list((sandbox / "home/Documents/Scans").glob("*.pdf"))
    step(len(scans) == 1 and scans[0].read_bytes().startswith(b"%PDF") and has("On the computer"),
         "scan: the pages arrive on the computer as one PDF")
    home()

    # ------------------------------ the phone's own screen, on the computer
    sh("shell", "settings", "put", "secure", "enabled_accessibility_services",
       "com.karthi.adaptivelink/com.karthi.adaptivelink.PhoneControl")
    sh("shell", "settings", "put", "secure", "accessibility_enabled", "1")
    reach("More")
    tap("More", wait=2)
    switch("This phone's screen in a window")
    reach("Show it there now")
    tap("Show it there now", wait=4)
    # Android's own question. Newer versions offer one app first; the whole screen is what is wanted.
    if tap("A single app", wait=1.5):
        tap("Entire screen", wait=1.5)
    for label in ("Start", "Start now", "Start recording", "Share screen"):
        if tap(label, wait=3):
            break
    # A screen that is not changing sends nothing new: one picture is the whole of it.
    step(until(lambda: (control.status().get("phone_screen") or {}).get("frames", 0) >= 1, 30),
         f"phone screen: this phone's screen is shown on the computer ({control.status().get('phone_screen')})")
    open_app()
    def phone_frames():
        return (control.status().get("phone_screen") or {}).get("frames", 0)

    seen = phone_frames()
    step(until(lambda: "adaptivelink" in focused(), 8) and control.call("POST", "/cast", {"input": {"t": "key", "k": "home"}})["ok"]
         and until(lambda: "adaptivelink" not in focused(), 12),
         "phone screen: what is done in its window on the computer is done on the phone (its home key)")
    step(until(lambda: phone_frames() > seen, 15),
         "phone screen: and what the phone then shows is sent as it changes")
    step(control.call("POST", "/cast", {"stop": True})["ok"]
         and until(lambda: "CastService" not in sh("shell", "dumpsys", "activity", "services", "com.karthi.adaptivelink"), 15),
         "phone screen: closed on the computer, the phone stops sending")
    home()

    # --------------------------------------------- asking for it in words
    def ask(words):
        tap("Ask the computer", exact=False, wait=1)
        sh("shell", "input", "text", words.replace(" ", "%s"))
        time.sleep(4)

    ask("mute")
    step(has("Mute, or unmute, the sound"), "ask: what is typed is answered with what it would do")
    hushed = machine_now()["muted"]
    tap("Mute, or unmute, the sound", wait=4)
    step(machine_now()["muted"] != hushed and has("Undo"), "ask: something harmless is done at once, and can be undone")
    tap("Undo", wait=4)
    step(machine_now()["muted"] == hushed, "ask: Undo puts it back")
    ask("turn bluetooth off")
    # The answer, not the field the same words were typed into: told apart by how it is written.
    for found, x, y in nodes():
        if found == "Turn Bluetooth off":
            sh("shell", "input", "tap", str(x), str(y))
            break
    time.sleep(2)
    step(has("Do it", "Cancel") and machine_now()["bluetooth"], "ask: something that changes the computer is shown before it is done")
    tap("Do it", wait=5)
    step(not machine_now()["bluetooth"], "ask: and done when the owner says so")
    ask("flibber the wotsit")
    step(has("Nothing the computer knows how to do"), "ask: what means nothing says so")
    sh("shell", "input", "keyevent", "KEYCODE_BACK")
    home()

    # ----------------------------------------------- more than one computer
    tap("Computers", wait=1.5)
    step(has("Pair another computer"), "computers: the ones paired, and pairing another")
    tap("Pair another computer", wait=3)
    step(has("Pair another computer") and (has("airing code") or has("Sign in with Google")),
         "computers: pairing another opens beside the one there already is")
    back(2)
    home()
    reach("More")
    tap("More", wait=2)
    reach("Unpair this phone")
    step(tap("Unpair this phone", wait=1.5) and has("Unpair this phone?"), "more: unpairing asks first")
    tap("Unpair", wait=3)
    step(has("airing code") and not has("Sign out of"),
         "more: unpaired, the app is back at pairing and signed out of the account")

    # ------------------------------------------------- by pairing code
    if has("Use a pairing code instead"):
        step(tap("Use a pairing code instead"), "code: the other way to pair is offered")
    tap("Scan pairing code", wait=3)
    if "permission" in focused().lower():
        allow_permission()
    for _ in range(10):
        if "CaptureActivity" in focused():
            break
        time.sleep(1)
    step("CaptureActivity" in focused(), "code: Scan pairing code opens the camera scanner")
    back(2)
    step("MainActivity" in focused() and has("Scan pairing code"),
         "code: coming back from the scanner, the app is still open where it was (not locked, nothing lost)")

    # A phone that is not signed in to the account can still pair by code.
    step(pair_by_code(), "code: a typed pairing code pairs a phone that is not on the account")

    # ------------------------------------------------------ the app lock
    # Ordinary task switching does not relock the app, no matter how long it
    # was away. A real Android device-lock transition does.
    sh("shell", "input", "keyevent", "KEYCODE_HOME")
    time.sleep(18)
    sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
    time.sleep(3)
    # The app comes back where it was left (not necessarily Home); "Connected" is
    # on every screen of it and on none of the lock's, as unlock_app() relies on.
    step(has("Connected"), "lock: ordinary app switching resumes immediately")
    sh("shell", "input", "keyevent", "KEYCODE_POWER")
    time.sleep(2)
    sh("shell", "input", "keyevent", "KEYCODE_WAKEUP")
    sh("shell", "input", "swipe", "540", "1800", "540", "500", "300")
    sh("shell", "input", "text", PIN)
    sh("shell", "input", "keyevent", "KEYCODE_ENTER")
    time.sleep(2)
    sh("shell", "am", "start", "-n", "com.karthi.adaptivelink/.MainActivity")
    time.sleep(3)
    step(not has("Connected"), "lock: a device-lock transition hides app content")
    sh("shell", "input", "text", PIN)
    sh("shell", "input", "keyevent", "KEYCODE_ENTER")
    time.sleep(3)
    step(has("Connected"), "lock: one device-credential confirmation opens it")

    sh("shell", "am", "force-stop", "com.karthi.adaptivelink")
    sh("shell", "locksettings", "clear", "--old", PIN)


def main():
    adb = SDK / "platform-tools" / "adb"
    if not adb.exists() or not gradle():
        print("SKIP Android link: the Android SDK or Gradle is not installed")
        return 0
    devices = [line.split()[0] for line in subprocess.run(
        [str(adb), "devices"], capture_output=True, text=True).stdout.splitlines()[1:] if line.endswith("\tdevice")]
    requested = os.environ.get("LINK_ANDROID_DEVICE", "")
    if not devices and not requested:
        print("SKIP Android link: no emulator or phone is attached (scripts/link-emulator.sh)")
        return 0
    if requested:
        if requested not in devices:
            print(f"FAIL Android link: requested device {requested} is not attached")
            return 1
        device = requested
    else:
        # This suite uninstalls the app and temporarily changes the target's
        # lock credential. Prefer a disposable emulator whenever one is
        # available so an attached owner's phone keeps its pairing and data.
        device = next((candidate for candidate in devices if candidate.startswith("emulator-")), devices[0])

    failures = []

    def check(ok, message):
        print(f"{'OK  ' if ok else 'FAIL'} {message}")
        if not ok:
            failures.append(message)

    sandbox = Path(tempfile.mkdtemp(prefix="adaptive-link-android."))
    (sandbox / "run").mkdir(mode=0o700)
    (sandbox / "home" / "Downloads").mkdir(parents=True)
    (sandbox / "home" / "Downloads" / "movie.mkv").write_bytes(b"x" * 2048)
    # An app for the phone's own session to open: it notes where it ran, and
    # that it was closed rather than killed.
    applications = sandbox / "home" / ".local" / "share" / "applications"
    applications.mkdir(parents=True)
    (sandbox / "pocket.py").write_text(
        "import os, tkinter as tk\nfrom pathlib import Path\nhome = Path.home()\n"
        "(home / 'pocket-started.txt').write_text(''.join(k + '\\n' for k in os.environ if k.startswith('ADAPTIVE_MOBILE')))\n"
        "root = tk.Tk(className='PocketFixture')\nroot.title('Pocket fixture')\nroot.mainloop()\n"
        "(home / 'pocket-closed.txt').write_text('closed')\n")
    (applications / "pocket-fixture.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Pocket fixture\nExec={sys.executable} {sandbox / 'pocket.py'}\n"
        "StartupWMClass=PocketFixture\nCategories=Utility;\n")
    env = dict(os.environ, HOME=str(sandbox / "home"), XDG_RUNTIME_DIR=str(sandbox / "run"),
               ADAPTIVE_LINK_PORT=str(PORT), ADAPTIVE_LINK_PAIRING_PORT=str(PAIRING_PORT),
               PYTHONPATH=site.getusersitepackages())
    # The network the app turns off and on is a stand-in, not this machine's.
    import fake_system_tools
    tools = sandbox / "tools"
    env.update(PATH=f"{fake_system_tools.install(tools / 'bin')}:{env['PATH']}", FAKE_TOOLS_DIR=str(tools),
               ADAPTIVE_LINK_KEEP_S=str(KEEP_S), ADAPTIVE_LINK_ALERT_EVERY_S="2", ADAPTIVE_LINK_NEARBY="0",
               # No sound server here, and none is to be started by asking for one.
               PULSE_SERVER="unix:/nonexistent/pulse")
    # The agent office, as a throwaway: its own state and port, no study sessions, and a home of its own
    # without agy or claude (the office builds its agents' PATH from the home folder), so nothing
    # reaches Gemini or Claude: an agent's turn fails at once. The daemon carries it to the phone.
    office_port = 47960
    env["OFFICE_PORT"] = str(office_port)
    office = subprocess.Popen(
        [sys.executable, str(REPO / "services/agent-office/server.py")],
        env=dict(os.environ, HOME=str(sandbox / "office-home"), OFFICE_STATE=str(sandbox / "office"),
                 OFFICE_PORT=str(office_port), OFFICE_NO_STUDY="1",
                 PATH="/usr/bin:/bin", PYTHONPATH=str(REPO / ".local/office-pydeps")),
        stdout=open(sandbox / "office.log", "w"), stderr=subprocess.STDOUT)

    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    daemon = subprocess.Popen(
        ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", "dbus-run-session", "--",
         sys.executable, str(LINK / "server.py")],
        env=env, stdout=open(sandbox / "daemon.log", "w"), stderr=subprocess.STDOUT,
        # Its own process group: stopping it has to reach the daemon inside
        # xvfb-run and dbus-run-session, not just the outermost wrapper.
        start_new_session=True)

    # Google, as far as this goes (scripts/fake_cloud.py). The emulator
    # reaches it, like the daemon, on the machine's own loopback.
    subprocess.Popen([sys.executable, str(REPO / "scripts/fake_cloud.py"), str(CLOUD_PORT)],
                     env=env, stdout=subprocess.DEVNULL, stderr=open(sandbox / "cloud.log", "w"))

    os.environ["XDG_RUNTIME_DIR"] = str(sandbox / "run")
    sys.path.insert(0, str(LINK))
    sys.path.insert(0, str(REPO / "scripts"))
    import control
    import fake_cloud
    try:
        for _ in range(100):
            try:
                control.status()
                break
            except control.NotRunning:
                time.sleep(0.2)
        # The computer signs in to its owner's account.
        on_emulator = device.startswith("emulator-")
        cloud_url = f"http://127.0.0.1:{CLOUD_PORT}"
        control.call("POST", "/cloud/setup", fake_cloud.project(cloud_url))
        control.call("POST", "/cloud/signin")
        import urllib.request
        urllib.request.urlopen(urllib.request.Request(
            f"{cloud_url}/_test/approve", data=json.dumps({"email": "me@example.com"}).encode(),
            headers={"Content-Type": "application/json"}), timeout=10).read()
        for _ in range(100):
            if control.status().get("cloud") == "connected":
                break
            time.sleep(0.2)
        check(control.status().get("account") == "me@example.com", "the computer is signed in to its owner's account")

        build_env = dict(os.environ, ANDROID_HOME=str(SDK), ANDROID_SERIAL=device)
        build_env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
        # The Android Gradle plugin needs JDK 17; use the same private one as build-link-app.sh.
        if (REPO / ".local" / "jdk-17" / "bin" / "java").exists():
            build_env["JAVA_HOME"] = str(REPO / ".local" / "jdk-17")
        # Built before pairing opens: a rebuild takes minutes, longer than the pairing window.
        subprocess.run([gradle(), "--no-daemon", "-q", "assembleDebug", "assembleDebugAndroidTest", ABIS],
                       cwd=APP, env=build_env, capture_output=True, text=True, timeout=1500)

        offer = json.loads(control.call("POST", "/pair/start")["payload"])
        offer["h"] = [EMULATOR_HOST] if on_emulator else offer["h"]
        encoded = base64.urlsafe_b64encode(json.dumps(offer).encode()).decode()
        # LINK_ANDROID_ONLY=office: the screens below pair through the app itself; the full
        # instrumented run is left out.
        if os.environ.get("LINK_ANDROID_ONLY") not in ("office", "refresh", "desk", "tools"):
            # The owner's part: when the phone asks, compare and press Pair.
            seen = {}

            def owner():
                for _ in range(600):
                    state = control.call("GET", "/pair/state")
                    if state.get("state") == "pending":
                        seen.update(state)
                        control.call("POST", "/pair/decide", {"accept": True})
                        return
                    time.sleep(0.5)

            threading.Thread(target=owner, daemon=True).start()

            done = subprocess.run(
                [gradle(), "--no-daemon", "-q", "connectedDebugAndroidTest", ABIS,
                 "-Pandroid.testInstrumentationRunnerArguments.class="
                 "com.karthi.adaptivelink.LinkInstrumentedTest#pairThenUseTheLink",
                 f"-Pandroid.testInstrumentationRunnerArguments.offer={encoded}"]
                + ([f"-Pandroid.testInstrumentationRunnerArguments.cloud={stand_in()}"] if on_emulator else []),
                cwd=APP, env=build_env, capture_output=True, text=True, timeout=1500)

            check(seen.get("name") == "Test Phone", f"the phone asked to pair, by name ({seen.get('name')})")
            check(done.returncode == 0, "the app paired with its keystore key, connected over mutual TLS, "
                  "received the screen, ran a command, reached the computer through a direct connection "
                  "set up by the account, and refused an impostor - on Android")
            if done.returncode != 0:
                print((done.stdout + done.stderr)[-3000:])
                print((sandbox / "daemon.log").read_text()[-3000:])
            state = control.status()
            check(state["phone"] is not None and state["phone"]["name"] == "Test Phone", "the computer holds the phone's certificate")
            log = control.call("GET", "/log")["entries"]
            actions = [entry["action"] for entry in log]
            check("exec" in actions and "screen" in actions, "the computer's audit log shows what the phone did")
            if on_emulator:
                check("tunnel" in actions, "the computer's audit log shows the direct connection being set up")
            check(daemon.poll() is None, "the daemon stayed up throughout")

        screens(check, adb, device, control, build_env, sandbox)
        text = (sandbox / "daemon.log").read_text()
        check("Traceback" not in text, "no exceptions in the daemon's log")
        if "Traceback" in text:
            print(text[-2500:])
    finally:
        office.terminate()
        stop_sandbox(daemon, sandbox)
        shutil.rmtree(sandbox, ignore_errors=True)

    print()
    print(f"{len(failures)} check(s) failed" if failures else "Android link checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
