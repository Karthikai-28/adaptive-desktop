"""Adaptive Link - the server the owner's paired phone talks to.

Listeners, each for one kind of caller:

  the link     TCP, mutual TLS. Only the paired phone can finish a handshake
               (identity.link_context), so nothing below /v1 is reachable by
               anyone else. Not started at all until a phone is paired, and
               stopped when the link is turned off. The phone reaches it
               straight over the local network, or - from elsewhere - through
               a direct tunnel that ends at this same port (rtc.py).
  pairing      TCP, TLS without a client certificate, open only for the
               minutes after the owner asks to pair by code, for one phone.
  control      A Unix socket only this user can open: how the pairing window,
               link-cli and the palette talk to the daemon.

And one thing it reaches out to: the owner's Google account (cloud.py), where
a phone signed in to the same account can find this computer and ask to
connect. Asking is all the account gives; the owner approves here.

What a request may do is decided before any handler runs: the address it
came from (identity.peer_allowed), the certificate it presented (TLS, then
checked again here against the stored fingerprint), and the owner's switches
in config.json. Everything the phone does is written to the audit log.
"""

import asyncio
import contextvars
import hashlib
import json
import os
import signal
import socket
import time
from pathlib import Path

import pydeps  # noqa: F401 - before anything imports cryptography

import aiohttp
from aiohttp import WSMsgType, web

import actions
import ai_usage
import app_workspace
import mobile_session
import office_gateway
import alerts
import camera
import cloud
import companion
import claude_bridge
import desk
import desktop
import identity
import inputs
import machine
import pen
import phone_display
import presenter
import scenes
import screen
import system
import usb_link
import virtual_display

VERSION = 1
CONNECT_NOTICE_EVERY_S = 600
# How long the phone has to say it can still reach the computer after a
# change that may have cut it off.
KEEP_S = int(os.environ.get("ADAPTIVE_LINK_KEEP_S", "45"))
# How often the machine is looked at for something worth telling the phone.
ALERT_EVERY_S = float(os.environ.get("ADAPTIVE_LINK_ALERT_EVERY_S", "30"))
# How long the phone may be gone from the network before the computer locks.
PROXIMITY_GRACE_S = float(os.environ.get("ADAPTIVE_LINK_PROXIMITY_S", "60"))
# What a phone may ask to be told (/v1/events), and the owner's switch (or
# switches) each needs.
EVENT_KINDS = {"notification": "send_notifications", "alert": None, "clipboard": ("sync_clipboard", "allow_input"),
               "approve": "allow_power", "approve-done": "allow_power", "ring": None, "sms-send": None,
               # The phone's own screen shown here: what is done in its window, and being asked to start.
               "phone-input": None, "cast": None,
               # Something the computer offers to do, for the phone to say yes to with one tap.
               "offer": None,
               # The Agent Office's alerts (office_gateway.follow): the office takes the commands switch.
               "office": office_gateway.SWITCH,
               "claude-ask": ("claude", "allow_exec"), "claude-withdraw": "claude",
               "claude-done": "claude", "claude-waiting": "claude", "claude-sessions": "claude"}
# What a phone may ask to be kept told about (/v1/watch): how to read each, and how often to look.
WATCHED = {
    "status": (lambda: desktop.status(), 5), "media": (lambda: {"players": desktop.players(), "volume": desktop.volume()}, 2),
    "network": (system.network, 2), "devices": (lambda: {"usb": system.usb_devices(), "drives": system.drives()}, 3),
    "desktop": (system.desktop_state, 5),
    **{name: (read, 4) for name, read in machine.READ.items()},
}
# How often the situation is looked at for a scene come round again.
SCENE_EVERY_S = float(os.environ.get("ADAPTIVE_LINK_SCENE_EVERY_S", "10"))
EXEC_OUTPUT_CHUNK = 4096
PAIR_ASKS_PER_MINUTE = 60
# How old a request made through the account may be and still be acted on.
SIGNAL_FRESH_S = 120
REQUEST_FRESH_S = 600
# What /v1/do and the palette are told when something that cannot be undone
# was asked for without {"confirm": true}.
NEEDS_CONFIRMING = "this cannot be undone: confirm it first"


# The device whose request is being handled: what it may do can be less than
# what the others may (identity.PHONE_SWITCHES).
CALLER = contextvars.ContextVar("caller", default=None)


class Audit(desktop.Audit):
    """The record, saying which device did each thing when there are several."""

    def __init__(self, path, several):
        super().__init__(path)
        self._several = several

    def write(self, peer, action, detail=""):
        caller = CALLER.get()
        if caller and peer and self._several():
            peer = f"{peer} {caller['name']}"
        super().write(peer, action, detail)


def control_socket_path():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "adaptive-link.sock"


def json_error(status, message):
    return web.json_response({"ok": False, "error": message}, status=status)


async def read_json(request):
    try:
        data = await request.json()
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


# A short shutdown: a link being closed must not stay half-open for the minute
# aiohttp would otherwise give lingering connections. aiohttp 3.9 takes the
# timeout on the runner; 3.8 (Ubuntu 22.04's python3-aiohttp) takes it on each
# site and hands an unknown runner argument to every connection, which then
# fails before it is read - every request reset, nothing logged.
def _aiohttp_at_least(major, minor):
    try:
        return tuple(int(part) for part in aiohttp.__version__.split(".")[:2]) >= (major, minor)
    except ValueError:
        return True


_RUNNER_SHUTDOWN = {"shutdown_timeout": 1.0} if _aiohttp_at_least(3, 9) else {}
_SITE_SHUTDOWN = {} if _RUNNER_SHUTDOWN else {"shutdown_timeout": 1.0}


def make_runner(app):
    return web.AppRunner(app, access_log=None, **_RUNNER_SHUTDOWN)


class Link:
    def __init__(self, link_dir=None, state_dir=None):
        self.link_dir = Path(link_dir or identity.LINK_DIR)
        self.state_dir = Path(state_dir or identity.STATE_DIR)
        self.config = identity.load_config(self.link_dir)
        self.key_path, self.cert_path, self.fingerprint = identity.server_identity(self.link_dir)
        self.phones = identity.load_phones(self.link_dir)
        self.audit = Audit(self.state_dir / "link.log", lambda: len(self.phones) > 1)
        self.notifications = desktop.Notifications()
        self.input = inputs.Input()
        self.pen = pen.Pen()

        self._link_runner = None
        self._pair_runner = None
        self._control_runner = None
        self._pairing = {"state": "idle"}
        self._pair_reached = {"hellos": 0, "alerts": []}
        self._pair_decided = asyncio.Event()
        self._pair_timer = None
        # The owner's Google account (cloud.Account), once their project is
        # set up; what this computer does there is in restart_cloud().
        self.account = None
        self.cloud_state = "not set up"
        self._cloud_task = None
        self._tunnel = None
        self._signin = {"state": "idle"}
        self._signin_task = None
        self._answered = set()   # direct-connection requests already handled
        self._decided = {}       # requests of the account already answered: phone id -> when it asked
        self._last_notice = {}
        self.problem = ""
        self._sessions = 0
        self._children = set()
        # Every open socket to the phone, so that switching the link off or
        # unpairing ends what the phone is doing now, not at its next request.
        self._sockets = set()
        self._undo = None   # a change waiting for the phone to keep it
        # What the computer tells the phone without being asked (alerts.py).
        self.events = alerts.Events()
        self.claude = claude_bridge.Bridge(self.events, self.config, lambda: self.phones)
        self.presenter = presenter.PresenterEngine(input_sender=self.input.send, events_notifier=self.events.add)
        self._watchers = []
        # The owner's relay, if they run one, and the screen as video (media.py).
        self.relay = identity.load_relay(self.link_dir)
        self._media = None
        # The phone and the computer as a pair (companion.py).
        self.approvals = companion.Approvals(self.events)
        # The checks say the phone is really gone without waiting for a
        # network to stop answering.
        probing = os.environ.get("ADAPTIVE_LINK_PROXIMITY_PROBE") != "0"
        self.presence = companion.Presence(PROXIMITY_GRACE_S, self._phone_gone,
                                           companion.reachable if probing else (lambda _address: False))
        self.phonebook = companion.PhoneBook()
        self._clip_from_phone = ""
        self._clipboard_item = None
        self._camera_ws = None
        self._camera_webcam = None
        self._camera_lock = asyncio.Lock()
        self._texts = {}   # texts the phone has been asked to send: id -> whether it did
        self._phone_screen = None   # a phone's screen being shown here (phone_screen.py)
        # One way in to everything (actions.py), and the situations that come round again (scenes.py).
        self.book = actions.Book(self.link_dir)
        self.scenes = scenes.Scenes(self.link_dir)
        self._nearby = None   # this computer saying it is here, while it waits to be paired with
        self._pair_asks = {}
        self.workspace = app_workspace.Workspace(self)
        self.mobile = mobile_session.MobileDesktop(self)
        self.office = office_gateway.OfficeGateway(self)

    # ------------------------------------------------------------ listeners

    @property
    def port(self):
        return int(os.environ.get("ADAPTIVE_LINK_PORT") or self.config["port"])

    @property
    def pairing_port(self):
        return int(os.environ.get("ADAPTIVE_LINK_PAIRING_PORT") or identity.PAIRING_PORT)

    async def start(self):
        await self.input.start()
        loop = asyncio.get_running_loop()
        # A display made or taken away changes the size of the whole screen,
        # which is what a touch is placed on.
        phone_display.on_change(lambda: loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self.input.start())))
        await self._start_control()
        await self.restart_link()
        await self.restart_cloud()
        self._watchers = [asyncio.create_task(self.mobile.watch()), asyncio.create_task(self.workspace.expire()),
                          asyncio.ensure_future(alerts.watch_notifications(self.events)),
                          asyncio.ensure_future(alerts.watch_machine(self.events, ALERT_EVERY_S)),
                          asyncio.ensure_future(companion.watch_clipboard(
                              self.events, lambda: desktop.clipboard_read(feedback=True),
                              lambda: self.config["sync_clipboard"] and self.events.listening("clipboard"),
                              lambda: self._clip_from_phone, self._publish_clipboard)),
                          asyncio.ensure_future(self._watch_scenes()),
                          asyncio.ensure_future(self.office.follow()),
                          asyncio.ensure_future(usb_link.watch(self.port, lambda what: self.audit.write("-", "usb", what)))]

    async def stop(self):
        self.claude.close()
        await self.mobile.close()
        await self.office.close()
        await self.workspace.close()
        for watcher in self._watchers:
            watcher.cancel()
        await asyncio.to_thread(phone_display.unextend_all)
        self.pen.close()
        if self._media is not None:
            await self._media.close_all()
        if self._cloud_task is not None:
            self._cloud_task.cancel()
        if self._tunnel is not None:
            await self._tunnel.close()
        if self.account is not None:
            await self.account.close()
        for process in list(self._children):
            self._kill(process)
        await self.input.stop()
        for runner in (self._link_runner, self._pair_runner, self._control_runner):
            if runner is not None:
                await runner.cleanup()
        try:
            control_socket_path().unlink()
        except OSError:
            pass

    @property
    def phone(self):
        """The device paired last, for what speaks of "the phone"."""
        return self.phones[-1] if self.phones else None

    async def restart_link(self):
        """Start, or restart, the link listener for the devices paired now.

        The trust store is the paired devices' certificates, fixed when the
        listener starts, so pairing, unpairing and switching the link on or
        off all come through here.
        """
        await self.workspace.close()
        if self._media is not None:
            await self._media.close_all()
        if self._phone_screen is not None:
            await self._phone_screen.close()
        if self._link_runner is not None:
            for ws in list(self._sockets):
                # A phone that has stopped reading (a screen it no longer
                # takes in) leaves the close frame queued behind the frames it
                # has not read; the runner's short shutdown drops it instead.
                try:
                    await asyncio.wait_for(ws.close(code=1001, message=b"link closed"), 1.0)
                except Exception:  # noqa: BLE001 - it is going away either way
                    pass
            self._sockets.clear()
            await self._link_runner.cleanup()
            self._link_runner = None
        if not self.config["enabled"] or not self.phones:
            return False

        app = web.Application(middlewares=[self._guard], client_max_size=1024 ** 2)
        self._routes(app)
        runner = make_runner(app)
        await runner.setup()
        context = identity.link_context(self.key_path, self.cert_path, [phone["cert_pem"] for phone in self.phones])
        try:
            await web.TCPSite(runner, host="0.0.0.0", port=self.port, ssl_context=context, **_SITE_SHUTDOWN).start()
        except OSError as error:
            # Something else has the port (a second copy of this daemon,
            # usually). Say so and stay up: the control socket still works.
            await runner.cleanup()
            self.problem = f"cannot listen on port {self.port}: {error.strerror or error}"
            self.audit.write("", "error", self.problem)
            print(f"Adaptive Link: {self.problem}", flush=True)
            return False
        self.problem = ""
        self._link_runner = runner
        return True

    @property
    def listening(self):
        return self._link_runner is not None

    # ---------------------------------------------------------------- guard

    @web.middleware
    async def _guard(self, request, handler):
        peer = request.transport.get_extra_info("peername") if request.transport else None
        address = peer[0] if peer else ""
        if not identity.peer_allowed(address, self.config["allow_public"]):
            self.audit.write(address, "refused", "address is not on a private network")
            return json_error(403, "this network is not allowed")

        # TLS has already required a paired certificate. Compare it again
        # with what is stored, so a mistake in building the TLS context could
        # never by itself let a different certificate through. It is also
        # what says which of the paired devices this is.
        ssl_object = request.transport.get_extra_info("ssl_object")
        der = ssl_object.getpeercert(binary_form=True) if ssl_object else None
        digest = identity.fingerprint(der) if der else ""
        caller = next((phone for phone in self.phones if phone["fingerprint"] == digest), None)
        if caller is None:
            self.audit.write(address, "refused", "certificate is not a paired phone's")
            return json_error(403, "not a paired phone")

        request["peer"] = address
        request["phone"] = caller
        CALLER.set(caller)
        self._notice(address, caller)
        input_paths = {"/v1/launch", "/v1/open", "/v1/open-url", "/v1/input", "/v1/machine/windows"}
        if request.path in input_paths and (request.method == "POST" or request.path == "/v1/input"):
            if self.workspace.control_owner and self.workspace.control_owner != digest:
                return json_error(409, "another phone owns input; take control first")
        serialized = input_paths | {"/v1/do", "/v1/exec"}
        if request.path in serialized and self.workspace.input_lock.locked():
            return json_error(409, "a control is running; wait or stop it first")
        return await handler(request)

    def _notice(self, address, caller):
        now = time.monotonic()
        if now - self._last_notice.get(caller["fingerprint"], -CONNECT_NOTICE_EVERY_S - 1) > CONNECT_NOTICE_EVERY_S:
            self.audit.write(address, "connected", "direct tunnel" if identity.is_tunnel(address)
                             else "USB cable" if identity.is_loopback(address) else "local network")
            if self.config["notify_on_connect"]:
                desktop.notify(f"{caller['name']} connected",
                               "Your phone is connected to this computer.")
        self._last_notice[caller["fingerprint"]] = now

    def _track(self, ws):
        self._sockets = {open_ws for open_ws in self._sockets if not open_ws.closed}
        self._sockets.add(ws)

    def _allowed(self, switch):
        """Whether the device asking may: the owner's switch for all of them,
        and nothing held back from this one."""
        caller = CALLER.get()
        return bool(self.config.get(switch)) and not (caller and switch in caller.get("deny", ()))

    # --------------------------------------------------------------- routes

    def _routes(self, app):
        add = app.router
        self.workspace.routes(add)
        self.mobile.routes(add)
        self.office.routes(add)
        add.add_get("/v1/status", self.h_status)
        add.add_get("/v1/screen", self.h_screen)
        add.add_get("/v1/input", self.h_input)
        add.add_post("/v1/rtc", self.h_rtc)
        add.add_post("/v1/rtc/close", self.h_rtc_close)
        add.add_get("/v1/exec", self.h_exec)
        add.add_get("/v1/camera", self.h_camera)
        add.add_get("/v1/media", self.h_media_get)
        add.add_post("/v1/media", self.h_media_post)
        add.add_get("/v1/presenter", self.h_presenter_get)
        add.add_post("/v1/presenter", self.h_presenter_post)
        add.add_post("/v1/presenter/action", self.h_presenter_action)
        add.add_post("/v1/presenter/deck", self.h_presenter_deck)
        add.add_post("/v1/presenter/notes", self.h_presenter_notes)
        add.add_post("/v1/volume", self.h_volume)
        add.add_get("/v1/clipboard", self.h_clipboard_get)
        add.add_post("/v1/clipboard", self.h_clipboard_set)
        add.add_get("/v1/clipboard/content", self.h_clipboard_content_get)
        add.add_post("/v1/clipboard/content", self.h_clipboard_content_set)
        add.add_post("/v1/notify", self.h_notify)
        add.add_post("/v1/notify/dismiss", self.h_notify_dismiss)
        add.add_post("/v1/power", self.h_power)
        add.add_get("/v1/apps", self.h_apps)
        add.add_post("/v1/launch", self.h_launch)
        add.add_get("/v1/files", self.h_files)
        add.add_get("/v1/file", self.h_file)
        add.add_post("/v1/upload", self.h_upload)
        add.add_post("/v1/open", self.h_open)
        add.add_post("/v1/open-url", self.h_open_url)
        add.add_get("/v1/log", self.h_log)
        add.add_get("/v1/events", self.h_events)
        add.add_post("/v1/approve", self.h_approve)
        add.add_get("/v1/claude/sessions", self.h_claude_sessions)
        add.add_post("/v1/claude/answer", self.h_claude_answer)
        add.add_get("/v1/focus", self.h_focus)
        add.add_post("/v1/focus", self.h_focus)
        add.add_get("/v1/desk", self.h_desk)
        add.add_post("/v1/desk", self.h_desk)
        add.add_post("/v1/phone/state", self.h_phone_state)
        add.add_post("/v1/phone/sms", self.h_phone_sms)
        add.add_post("/v1/phone/call", self.h_phone_call)
        add.add_post("/v1/phone/sent", self.h_phone_sent)
        add.add_get("/v1/mic", self.h_mic)
        add.add_get("/v1/phone/audio", self.h_phone_audio)
        add.add_post("/v1/ask", self.h_ask)
        add.add_post("/v1/do", self.h_do)
        add.add_get("/v1/actions", self.h_actions)
        add.add_post("/v1/chains", self.h_chains)
        add.add_get("/v1/watch", self.h_watch)
        add.add_get("/v1/doctor", self.h_doctor)
        add.add_get("/v1/front", self.h_front)
        add.add_get("/v1/ai-usage", self.h_ai_usage)
        add.add_post("/v1/phone/screen", self.h_phone_screen)
        add.add_post("/v1/phone/screen/close", self.h_phone_screen_close)
        add.add_get("/v1/tasks", self.h_tasks)
        add.add_post("/v1/tasks/signal", self.h_task_signal)
        add.add_get("/v1/devices", self.h_devices)
        add.add_post("/v1/devices", self.h_device_action)
        add.add_get("/v1/network", self.h_network)
        add.add_post("/v1/network", self.h_network_action)
        add.add_post("/v1/keep", self.h_keep)
        add.add_get("/v1/machine/services/log", self.h_service_log)
        add.add_get("/v1/machine/{what}", self.h_machine)
        add.add_post("/v1/machine/{what}", self.h_machine_action)
        add.add_get("/v1/desktop", self.h_desktop)
        add.add_get("/v1/desktop/report", self.h_desktop_report)
        add.add_post("/v1/desktop", self.h_desktop_action)

    async def h_status(self, request):
        info = await asyncio.to_thread(desktop.status)
        info.update({
            "version": VERSION,
            "capabilities": {"app_workspaces": 1, "control_profiles": 1, "control_runs": 1,
                             "continuity": 1, "ai_usage": 1,
                             "clipboard": {"version": 2, "kinds": ["text", "link", "image"],
                                           "mime_types": ["text/plain", "text/uri-list", "image/png", "image/jpeg"],
                                           "max_text": desktop.CLIPBOARD_MAX,
                                           "max_bytes": desktop.CLIPBOARD_IMAGE_MAX,
                                           "max_pixels": desktop.CLIPBOARD_PIXEL_MAX, "protected": True},
                             "mobile_desktop": self.mobile.capabilities(), "office": 1},
            # From this machine itself: the direct tunnel, or the USB cable.
            "via": "direct" if identity.is_tunnel(request["peer"])
                   else "usb" if identity.is_loopback(request["peer"]) else "lan",
            # Where this computer can be reached now. The phone keeps these,
            # so a changed address at home does not mean pairing again.
            "hosts": [address for address, _kind in await asyncio.to_thread(identity.local_addresses)],
            "screen": list(self.input.screen),
            # Where to send the packet that wakes this computer; kept by the
            # phone for when the computer is asleep and cannot say.
            "wake": await asyncio.to_thread(system.wake_addresses),
            # The owner's relay, for a phone that cannot reach the computer
            # directly from where it is. Said only here, to a paired phone.
            "relay": self.relay,
            "can": {"control": self._allowed("allow_input"),
                    "exec": self._allowed("allow_exec"), "files": self._allowed("allow_files"),
                    "power": self._allowed("allow_power"), "input": self.input.available,
                    "camera": camera.find_device() is not None},
        })
        return web.json_response(info)

    async def h_ai_usage(self, request):
        """Plan-limit usage already shown by the shell, projected for the phone."""
        return web.json_response(await asyncio.to_thread(ai_usage.snapshot))

    # ----------------------------------------------------- screen and input

    async def _read_input(self, ws, region=None, workspace_id="", owner=""):
        """Apply the input events arriving on a socket until it closes.

        With input turned off the socket is still read (so a close is seen)
        and what arrives is dropped: the phone may watch, not act. A key or
        button still held when the socket closes is let go of, so that a
        phone going out of reach never leaves one stuck down.
        """
        held = frozenset()
        async def release():
            nonlocal held
            for event in inputs.release(held):
                await self.input.send(event)
            held = frozenset()
        try:
            while not ws.closed:
                permitted = self._allowed("allow_input") and (not self.workspace.control_owner or self.workspace.control_owner == owner)
                if not permitted or self.workspace.input_lock.locked():
                    await release()
                try:
                    message = await ws.receive(timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                # CLOSING too: while a close is under way aiohttp 3.8 returns it at once,
                # and reading on would spin without ever yielding.
                if message.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                    break
                if message.type != WSMsgType.TEXT or not permitted or self.workspace.input_lock.locked():
                    continue
                try:
                    event = json.loads(message.data)
                except ValueError:
                    continue
                async with self.workspace.input_lock:
                    if workspace_id:
                        try:
                            session = await self.workspace.focus(workspace_id, owner, fresh=False)
                            region = session["region"] if region is not None else None
                        except (ValueError, PermissionError):
                            await release()
                            continue
                    placed = inputs.in_region(event, region, self.input.screen)
                    if isinstance(placed, dict) and placed.get("t") == "pen":
                        if not await asyncio.to_thread(self.pen.send, placed, self.input.screen):
                            for instead in inputs.pen_as_pointer(placed):
                                if await self.input.send(instead):
                                    held = inputs.held_after(held, instead)
                    elif await self.input.send(placed):
                        held = inputs.held_after(held, event)
        finally:
            await release()

    async def _region(self, request):
        """The one display the phone asked for (?display=NAME), or None for
        the whole screen."""
        if request.query.get("workspace"):
            try:
                return await self.workspace.region(request.query["workspace"], self.workspace.owner(request), request.query.get("whole") == "1")
            except (ValueError, PermissionError) as error:
                raise web.HTTPBadRequest(text=str(error))
        name = request.query.get("display", "")
        return await asyncio.to_thread(machine.region, name) if name else None

    async def _have_screen(self):
        # The daemon can start before the graphical session is up; look again
        # rather than staying blind until it is restarted.
        return self.input.available or await self.input.start()

    async def h_screen(self, request):
        if not await self._have_screen():
            return json_error(503, "there is no screen to show")
        region = await self._region(request)
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=64 * 1024)
        await ws.prepare(request)
        self._track(ws)
        made = phone_display.display_named(request.query.get("display", ""))
        capture = (screen.MadeCapture(made, request.query.get("preset", "medium")) if made is not None
                   else screen.Capture(self.input.screen, request.query.get("preset", "medium"), region))
        self.audit.write(request["peer"], "screen", capture.preset)
        self._sessions += 1
        try:
            await asyncio.to_thread(capture.start)
            reader = asyncio.ensure_future(self._read_input(ws, region, request.query.get("workspace", ""), self.workspace.owner(request)))
            while not ws.closed and not reader.done():
                frame = await asyncio.to_thread(capture.next_frame, 1.0)
                if frame is not None:
                    await ws.send_bytes(frame)
            reader.cancel()
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self._sessions -= 1
            await asyncio.to_thread(capture.stop)
        return ws

    async def h_rtc(self, request):
        """The screen as video, with the computer's sound: the phone's offer
        comes in, the answer goes back, and the pictures then travel on a
        connection of their own between the two (media.py)."""
        if not await self._have_screen():
            return json_error(503, "there is no screen to show")
        body = await read_json(request)
        try:
            if body.get("workspace"):
                region = await self.workspace.region(body["workspace"], self.workspace.owner(request), body.get("whole", False))
            else:
                region = await asyncio.to_thread(machine.region, str(body["display"])) if body.get("display") else None
            if self._media is None:
                import media
                self._media = media.MediaServer(
                    relay=self.relay, report=lambda what: self.audit.write("-", "screen-video", what))
            self._media.relay = self.relay
            made = phone_display.display_named(str(body.get("display", "")))
            started = await asyncio.wait_for(self._media.answer(
                body.get("offer"), self.input.screen, str(body.get("preset", "medium")), body.get("sound") is not False,
                region, made), 30)
        except ImportError:
            return json_error(503, "video is not installed on the computer (see docs/ADAPTIVE_LINK.md)")
        except (ValueError, asyncio.TimeoutError) as error:
            return json_error(400, str(error) or "the video could not be started")
        self.audit.write(request["peer"], "screen", f"video {body.get('preset', 'medium')}" + (" with sound" if started["sound"] else ""))
        return web.json_response({"ok": True, **started})

    async def h_rtc_close(self, request):
        session = (await read_json(request)).get("id")
        return web.json_response({"ok": self._media is not None and await self._media.close(session)})

    async def h_input(self, request):
        """Trackpad, keyboard, remote and presenter: input with no picture."""
        if not self._allowed("allow_input"):
            return json_error(403, "pointer and keyboard are turned off on the computer")
        if not await self._have_screen():
            return json_error(503, "there is no screen to control")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=64 * 1024)
        await ws.prepare(request)
        self._track(ws)
        self.audit.write(request["peer"], "input")
        await self._read_input(ws, await self._region(request), request.query.get("workspace", ""), self.workspace.owner(request))
        return ws

    # ------------------------------------------------------------- commands

    def _kill(self, process):
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass

    async def h_exec(self, request):
        """Run a command for the owner and stream what it prints.

        One socket, one command: {"cmd": "...", "cwd": "~", "detach": false}.
        Output comes back as {"o": text}, then {"exit": code}. {"kill": true}
        stops it. A detached command (a player, an app) is started and left
        running; anything else ends with the socket.
        """
        if not self._allowed("allow_exec"):
            return json_error(403, "running commands is turned off on the computer")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=64 * 1024)
        await ws.prepare(request)
        self._track(ws)

        first = await ws.receive()
        try:
            order = json.loads(first.data) if first.type == WSMsgType.TEXT else {}
        except ValueError:
            order = {}
        command = order.get("cmd") if isinstance(order, dict) else None
        if not isinstance(command, str) or not command.strip() or len(command) > 8000:
            await ws.send_json({"error": "no command"})
            await ws.close()
            return ws

        cwd = desktop.resolve(order.get("cwd"))
        if not cwd.is_dir():
            cwd = Path.home()
        self.audit.write(request["peer"], "exec", "command started")

        if order.get("detach"):
            process = await asyncio.create_subprocess_exec(
                "bash", "-lc", command, cwd=str(cwd), start_new_session=True,
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL)
            await ws.send_json({"started": process.pid})
            await ws.close()

            async def finished():
                code = await process.wait()
                self.events.add("alert", "Finished" if code == 0 else f"Ended with an error ({code})", command[:200])

            asyncio.ensure_future(finished())
            return ws

        process = await asyncio.create_subprocess_exec(
            "bash", "-lc", command, cwd=str(cwd), start_new_session=True,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT)
        self._children.add(process)

        async def pump():
            while True:
                chunk = await process.stdout.read(EXEC_OUTPUT_CHUNK)
                if not chunk:
                    break
                await ws.send_json({"o": chunk.decode("utf-8", "replace")})
            await ws.send_json({"exit": await process.wait()})

        async def listen():
            async for message in ws:
                if message.type == WSMsgType.TEXT and '"kill"' in message.data:
                    self._kill(process)

        pumping = asyncio.ensure_future(pump())
        listening = asyncio.ensure_future(listen())
        try:
            await asyncio.wait({pumping, listening}, return_when=asyncio.FIRST_COMPLETED)
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            if process.returncode is None:
                self._kill(process)
            for task in (pumping, listening):
                task.cancel()
            self._children.discard(process)
            if not ws.closed:
                await ws.close()
        return ws

    # --------------------------------------------------------------- camera

    async def h_camera(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        device = camera.find_device()
        if device is None:
            return json_error(503, "the virtual camera is not installed (scripts/install-link-camera.sh)")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=4 * 1024 * 1024)
        await ws.prepare(request)
        self._track(ws)

        async with self._camera_lock:
            if self._camera_ws is not None and not self._camera_ws.closed:
                try:
                    await self._camera_ws.close()
                except Exception:
                    pass
            if self._camera_webcam is not None:
                try:
                    await asyncio.to_thread(self._camera_webcam.stop)
                except Exception:
                    pass
                self._camera_webcam = None

            webcam = camera.Webcam(device)
            self._camera_ws = ws
            self._camera_webcam = webcam

        self.audit.write(request["peer"], "camera", device)
        try:
            await asyncio.to_thread(webcam.start)
            async for message in ws:
                if message.type == WSMsgType.BINARY:
                    webcam.push(message.data)
        except Exception as error:
            self.audit.write(request["peer"], "camera-error", str(error))
        finally:
            async with self._camera_lock:
                if self._camera_ws is ws:
                    self._camera_ws = None
                    self._camera_webcam = None
                await asyncio.to_thread(webcam.stop)
        return ws

    # ------------------------------------------------- media, sound, clipboard

    async def h_media_get(self, _request):
        return web.json_response({"players": await asyncio.to_thread(desktop.players),
                                  "volume": await asyncio.to_thread(desktop.volume)})

    async def h_media_post(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        data = await read_json(request)
        ok = await asyncio.to_thread(desktop.media, data.get("action"), str(data.get("player") or ""),
                                     data.get("seconds", 0))
        return web.json_response({"ok": bool(ok)})

    async def h_volume(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        data = await read_json(request)
        ok = await asyncio.to_thread(desktop.set_volume, data.get("action"))
        return web.json_response({"ok": bool(ok), "volume": await asyncio.to_thread(desktop.volume)})

    async def h_presenter_get(self, _request):
        if not self.presenter.slides:
            await asyncio.to_thread(self.presenter.auto_detect_or_default)
        return web.json_response(self.presenter.status())

    async def h_presenter_post(self, request):
        return await self.h_presenter_action(request)

    async def h_presenter_action(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        data = await read_json(request)
        act = data.get("action", "")
        send_key = bool(data.get("send_key", True))
        if act == "next":
            status = await self.presenter.next(send_key=send_key)
        elif act == "prev":
            status = await self.presenter.prev(send_key=send_key)
        elif act == "goto":
            slide = int(data.get("slide", 1))
            status = await self.presenter.goto(slide, send_key=send_key)
        elif act == "start":
            status = await self.presenter.start(send_key=send_key)
        elif act == "blank":
            status = await self.presenter.blank(send_key=send_key)
        elif act == "exit":
            status = await self.presenter.exit(send_key=send_key)
        elif act == "timer":
            running_val = data.get("running")
            if running_val is not None:
                running_val = bool(running_val)
            self.presenter.set_timer(running=running_val, reset=bool(data.get("reset")))
            status = self.presenter.status()
        elif act == "detect":
            await asyncio.to_thread(self.presenter.auto_detect_or_default)
            status = self.presenter.status()
        else:
            status = self.presenter.status()
        return web.json_response({"ok": True, **status})

    async def h_presenter_deck(self, request):
        data = await read_json(request)
        path = data.get("path") or data.get("file")
        if not path:
            return json_error(400, "no deck path provided")
        ok = await asyncio.to_thread(self.presenter.load_deck, path)
        if not ok:
            return json_error(404, "could not load presentation deck")
        return web.json_response({"ok": True, **self.presenter.status()})

    async def h_presenter_notes(self, request):
        data = await read_json(request)
        slide = int(data.get("slide", 1))
        notes = str(data.get("notes", ""))
        ok = self.presenter.update_notes(slide, notes)
        return web.json_response({"ok": ok, **self.presenter.status()})

    # The clipboard goes with pointer and keyboard: what a phone that may not
    # type could otherwise read (a password just copied) or paste.

    async def h_clipboard_get(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the clipboard is turned off on the computer")
        self.audit.write(request["peer"], "clipboard-read")
        item = await asyncio.to_thread(desktop.clipboard_read)
        if item and item.get("kind") == "image":
            self._clipboard_item = item
        public = self._clipboard_public(item)
        return web.json_response({"text": item.get("text", "") if item else "", "item": public})

    async def h_clipboard_set(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the clipboard is turned off on the computer")
        data = await read_json(request)
        if isinstance(data.get("text"), str):
            raw = data["text"].encode("utf-8")
            if len(data["text"]) > desktop.CLIPBOARD_MAX:
                return json_error(413, "clipboard text is too large")
            digest = hashlib.sha256(raw).hexdigest()
            if data.get("hash") and data["hash"] != digest:
                return json_error(400, "clipboard text hash does not match")
            kind = data.get("kind", "text")
            mime = data.get("mime", "text/plain")
            if kind not in ("text", "link") or mime not in ("text/plain", "text/uri-list"):
                return json_error(400, "invalid clipboard text metadata")
            self._clip_from_phone = digest
            ok = await asyncio.to_thread(desktop.clipboard_set, data.get("text"))
            item = {"kind": kind, "mime": mime, "size": len(raw), "hash": digest, "text": data["text"]}
            if ok:
                self._clipboard_item = item
            return web.json_response({"ok": ok, "item": self._clipboard_public(item)})
        return web.json_response({"ok": False})

    @staticmethod
    def _clipboard_public(item):
        if not item or item.get("kind") == "sensitive":
            return None
        return {key: item[key] for key in ("kind", "mime", "size", "width", "height", "hash") if key in item} | \
            ({"text": item["text"]} if item.get("kind") in ("text", "link") else {})

    def _publish_clipboard(self, item):
        self._clipboard_item = item
        public = self._clipboard_public(item)
        data = {"item": public}
        if item.get("kind") in ("text", "link"):
            data["text"] = item["text"]  # legacy phone clients
        self.events.add("clipboard", "", keep=False, data=data)

    async def h_clipboard_content_get(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the clipboard is turned off on the computer")
        item = self._clipboard_item
        if not item or item.get("kind") != "image" or request.query.get("id") != item.get("hash"):
            return json_error(404, "clipboard image is no longer available")
        self.audit.write(request["peer"], "clipboard-read", f"image {item['size']} bytes")
        return web.Response(body=item["data"], content_type=item["mime"])

    async def h_clipboard_content_set(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the clipboard is turned off on the computer")
        if request.headers.get("X-Clipboard-Sensitive", "").lower() == "true":
            return json_error(400, "sensitive clipboard content is not synchronized")
        mime = request.content_type
        if mime not in desktop.CLIPBOARD_IMAGE_TYPES:
            return json_error(415, "clipboard image must be PNG or JPEG")
        data = await request.content.read(desktop.CLIPBOARD_IMAGE_MAX + 1)
        try:
            declared = int(request.headers.get("X-Clipboard-Size", "-1"))
        except ValueError:
            declared = -1
        if declared != len(data) or (request.content_length is not None and request.content_length != len(data)):
            return json_error(400, "clipboard image size does not match")
        item = await asyncio.to_thread(desktop.clipboard_item_from_bytes, data, mime)
        if item is None:
            return json_error(413 if len(data) > desktop.CLIPBOARD_IMAGE_MAX else 400, "invalid or oversized clipboard image")
        claimed = request.headers.get("X-Clipboard-Hash", "")
        if len(claimed) != 64 or any(char not in "0123456789abcdef" for char in claimed.lower()) or claimed.lower() != item["hash"]:
            return json_error(400, "clipboard image hash does not match")
        self._clip_from_phone = item["hash"]
        ok = await asyncio.to_thread(desktop.clipboard_set_image, data, mime)
        if ok:
            self._clipboard_item = item
        return web.json_response({"ok": ok, "item": self._clipboard_public(item)})

    # -------------------------------------------------------- notifications

    async def h_notify(self, request):
        data = await read_json(request)
        ok = await asyncio.to_thread(self.notifications.show, data.get("key", ""), data.get("app", ""),
                                     data.get("title", ""), data.get("text", ""))
        return web.json_response({"ok": ok})

    async def h_notify_dismiss(self, request):
        data = await read_json(request)
        return web.json_response({"ok": await asyncio.to_thread(self.notifications.dismiss, data.get("key", ""))})

    # ---------------------------------------------------- power, apps, files

    async def h_power(self, request):
        if not self._allowed("allow_power"):
            return json_error(403, "power actions are turned off on the computer")
        action = (await read_json(request)).get("action")
        if action not in desktop.POWER_ACTIONS:
            return json_error(400, "unknown action")
        self.audit.write(request["peer"], "power", action)
        return web.json_response({"ok": await asyncio.to_thread(desktop.power, action)})

    # ------------------------------------- the machine, and the desktop's own

    async def h_tasks(self, request):
        # Command lines can carry anything; seeing them goes with running them.
        if not self._allowed("allow_exec"):
            return json_error(403, "commands are turned off on the computer")
        sort = "memory" if request.query.get("sort") == "memory" else "cpu"
        found = await asyncio.to_thread(system.processes, sort, request.query.get("q", "")[:80])
        return web.json_response({"summary": await asyncio.to_thread(system.summary), "processes": found})

    async def h_task_signal(self, request):
        if not self._allowed("allow_exec"):
            return json_error(403, "commands are turned off on the computer")
        body = await read_json(request)
        pid, action, tree = body.get("pid"), body.get("action"), body.get("tree") is True
        done, why = await asyncio.to_thread(system.signal_process, pid, action, tree)
        self.audit.write(request["peer"], "task",
                         f"{action} {pid}" + (" and what it started" if tree else "") + ("" if done else f" - {why}"))
        return web.json_response({"ok": done, "error": why})

    async def h_devices(self, _request):
        return web.json_response({"usb": await asyncio.to_thread(system.usb_devices),
                                  "drives": await asyncio.to_thread(system.drives)})

    async def h_device_action(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        body = await read_json(request)
        action, target = str(body.get("action", ""))[:20], str(body.get("target", ""))[:80]
        change = None
        if action in ("usb-on", "usb-off"):
            done, text, change = await asyncio.to_thread(system.usb_switch, target, action == "usb-on")
        else:
            done, text = await asyncio.to_thread(system.drive_action, target, action)
        self.audit.write(request["peer"], "device", f"{action} {target}" + ("" if done else f" - {text}"))
        return web.json_response({"ok": done, "text" if done else "error": text, "keep": self._hold(change)})

    async def h_network(self, _request):
        return web.json_response(await asyncio.to_thread(system.network))

    async def h_network_action(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        body = await read_json(request)
        action, value = str(body.get("action", ""))[:20], str(body.get("value", ""))[:80]
        # One change at a time: the one before is settled, kept, first.
        self._hold(None)
        done, text, change = await asyncio.to_thread(system.network_action, action, value, body.get("secret", ""))
        if action != "scan":
            self.audit.write(request["peer"], "network", f"{action} {value}".strip() + ("" if done else f" - {text}"))
        return web.json_response({"ok": done, "text" if done else "error": text, "keep": self._hold(change)})

    # A change that may have cut the phone off is undone unless the phone
    # comes back, over the link, to say it can still reach the computer.

    def _hold(self, change):
        """Wait for the phone to keep `change`. Returns how long it has."""
        if self._undo is not None:
            self._undo.cancel()   # what was waiting is kept: the phone got through to ask for this
            self._undo = None
        if change is None:
            return 0
        self._undo = asyncio.get_running_loop().create_task(self._undo_later(change))
        return KEEP_S

    async def _undo_later(self, change):
        await asyncio.sleep(KEEP_S)
        self._undo = None
        said = await asyncio.to_thread(system.undo, change)
        self.audit.write("-", "undone", f"{said}: the phone did not come back")

    async def h_keep(self, _request):
        waiting = self._undo is not None
        self._hold(None)
        return web.json_response({"ok": True, "kept": waiting})

    # Bluetooth, displays, sound devices, services, power and the windows.

    async def h_machine(self, request):
        what = request.match_info["what"]
        if what == "summary":
            # Advisory numbers only. Process lists remain behind allow_exec.
            return web.json_response(await asyncio.to_thread(system.summary))
        if what not in machine.READ:
            return json_error(404, "nothing by that name")
        switch = machine.SWITCH.get(what, (None, "allow_input"))[0]
        if switch and not self._allowed(switch):
            return json_error(403, "that is turned off on the computer")
        found = await asyncio.to_thread(machine.READ[what])
        if what == "display":
            # The displays made for phones, and which is the asker's own.
            found["made"] = phone_display.made(request["phone"]["fingerprint"])
            found["can_make"] = virtual_display.capacity()
        return web.json_response(found)

    async def h_machine_action(self, request):
        what = request.match_info["what"]
        if what not in machine.ACT:
            return json_error(404, "nothing by that name")
        if not self._allowed(machine.SWITCH.get(what, (None, "allow_input"))[1]):
            return json_error(403, "that is turned off on the computer")
        body = await read_json(request)
        action, target, value = (str(body.get(key, ""))[:200] for key in ("action", "target", "value"))
        if what == "display":
            done, text = await asyncio.to_thread(machine.display_action, action, target, value,
                                                 request["phone"]["fingerprint"])
        else:
            done, text = await asyncio.to_thread(machine.ACT[what], action, target, value)
        self.audit.write(request["peer"], what, f"{action} {target} {value}".strip() + ("" if done else f" - {text}"))
        return web.json_response({"ok": done, "text" if done else "error": text})

    async def h_service_log(self, request):
        if not self._allowed("allow_exec"):
            return json_error(403, "commands are turned off on the computer")
        done, text = await asyncio.to_thread(machine.service_log, request.query.get("name", ""))
        return web.json_response({"ok": done, "text": text})

    async def h_desktop(self, _request):
        return web.json_response(await asyncio.to_thread(system.desktop_state))

    async def h_desktop_report(self, request):
        done, text = await asyncio.to_thread(system.desktop_report, request.query.get("name", ""))
        return web.json_response({"ok": done, "text": text})

    async def h_desktop_action(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "pointer and keyboard are turned off on the computer")
        body = await read_json(request)
        action, value = str(body.get("action", ""))[:40], body.get("value", "")
        done, text = await asyncio.to_thread(system.desktop_action, action, value)
        shown = "" if action == "note" else str(value)[:60]   # what was noted is the owner's, not the log's
        self.audit.write(request["peer"], "desktop", f"{action} {shown}".strip())
        return web.json_response({"ok": done, "text": text})

    async def h_apps(self, _request):
        apps, windows = await self.workspace.apps()
        return web.json_response({"apps": apps, "windows": windows})

    async def h_launch(self, request):
        if not self._allowed("allow_input"):
            return json_error(403, "pointer and keyboard are turned off on the computer")
        body = await read_json(request)
        if body.get("workspace"):
            return await self.workspace.guarded(self.workspace.change_session)(request)
        app_id = body.get("id")
        self.audit.write(request["peer"], "launch", app_id)
        return web.json_response({"ok": await asyncio.to_thread(desktop.launch, app_id)})

    async def h_files(self, request):
        if not self._allowed("allow_files"):
            return json_error(403, "file access is turned off on the computer")
        try:
            listing = await asyncio.to_thread(desktop.list_directory, request.query.get("path"))
        except OSError as error:
            return json_error(404, error.strerror or "cannot read that folder")
        return web.json_response(listing)

    async def h_file(self, request):
        if not self._allowed("allow_files"):
            return json_error(403, "file access is turned off on the computer")
        path = desktop.resolve(request.query.get("path"))
        if not path.is_file():
            return json_error(404, "no such file")
        self.audit.write(request["peer"], "download", path)
        return web.FileResponse(path)

    async def h_upload(self, request):
        if not self._allowed("allow_files"):
            return json_error(403, "file access is turned off on the computer")
        kind = request.query.get("to", "")
        project = ""
        if kind == "scans":
            project = next((p["path"] for p in await asyncio.to_thread(system.projects) if p["active"]), "")
        folder = desktop.upload_folder(kind, project)
        folder.mkdir(parents=True, exist_ok=True)
        # Made only if it is not there yet: two files of one name sent at
        # once each get a name of their own instead of writing over each other.
        for _ in range(20):
            target = desktop.upload_target(request.query.get("name"), folder)
            try:
                handle = target.open("xb")
                break
            except FileExistsError:
                continue
        else:
            return json_error(409, "could not find a free name for that file")
        size, looked = 0, None
        try:
            with handle:
                async for chunk in request.content.iter_chunked(256 * 1024):
                    # Never fill the disk: what is sent has no size limit of its own.
                    if looked is None or size - looked >= 32 * 1024 * 1024:
                        looked = size
                        if not desktop.room_for_upload(folder):
                            raise OSError(28, "the computer's disk is nearly full")
                    handle.write(chunk)
                    size += len(chunk)
        except OSError as error:
            target.unlink(missing_ok=True)
            if error.errno == 28:
                self.audit.write(request["peer"], "upload", f"{target}: stopped, the disk is nearly full")
                return json_error(507, "the computer's disk is nearly full")
            raise
        except asyncio.CancelledError:
            target.unlink(missing_ok=True)
            raise
        self.audit.write(request["peer"], "upload", f"{target} ({size} bytes)")
        return web.json_response({"ok": True, "path": str(target), "size": size})

    async def h_open(self, request):
        if not self._allowed("allow_files"):
            return json_error(403, "file access is turned off on the computer")
        path = (await read_json(request)).get("path")
        # A file whose default application runs it (a .exe and mono, a
        # .desktop, a script set to run) is running a program, whatever the
        # path says: that goes with allow_exec, not allow_files.
        if await asyncio.to_thread(desktop.opens_as_program, path) and not self._allowed("allow_exec"):
            self.audit.write(request["peer"], "refused", f"open {path}: it would run a program")
            return json_error(403, "that file would run as a program, and running commands is turned off")
        self.audit.write(request["peer"], "open", path)
        return web.json_response({"ok": await asyncio.to_thread(desktop.open_path, path)})

    async def h_open_url(self, request):
        """A web address shared from the phone, opened in the computer's browser."""
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        url = desktop.web_address((await read_json(request)).get("url"))
        if not url:
            return json_error(400, "not a web address")
        self.audit.write(request["peer"], "open-url", url)
        return web.json_response({"ok": await asyncio.to_thread(desktop.open_url, url)})

    async def h_log(self, _request):
        return web.json_response({"entries": self.audit.tail(100)})

    async def h_claude_sessions(self, request):
        if not self._allowed("claude"):
            return json_error(403, "Claude link is off")
        return web.json_response({"sessions": self.claude.snapshot()})

    async def h_claude_answer(self, request):
        if not self._allowed("claude") or not self._allowed("allow_exec"):
            return json_error(403, "Claude approvals are off")
        data = await read_json(request)
        ok = self.claude.answer(data, request["phone"])
        if ok:
            self.audit.write(request["peer"], "claude-answer", str(data.get("choice", "")))
        return web.json_response({"ok": ok})

    async def h_focus(self, request):
        action, seconds = "read", 1500
        if request.method == "POST":
            if not self._allowed("allow_input"):
                return json_error(403, "the computer is view-only")
            data = await read_json(request)
            action, seconds = data.get("action"), data.get("seconds", 1500)
            if action not in ("start", "stop") or type(seconds) is not int or not 60 <= seconds <= 14400:
                return json_error(400, "invalid focus action")
            self.audit.write(request["peer"], "focus", action)
        return web.json_response(await asyncio.to_thread(desk.focus, action, seconds))

    async def h_desk(self, request):
        if request.method == "POST":
            if not self._allowed("allow_exec"):
                return json_error(403, "configuration changes are off")
            try:
                result = desk.write(self.link_dir, await read_json(request))
            except ValueError as error:
                return json_error(400, str(error))
        else:
            result = desk.read(self.link_dir)
        return web.json_response({**result, "locked": await asyncio.to_thread(desktop.locked)})

    async def h_events(self, request):
        """The computer's notifications and alerts, as they happen.

        ?after=<id> first sends what was said since then, so a phone that was
        out of reach misses nothing that is still remembered. Without a
        socket (?once=1) the same list comes back as one answer.
        """
        def may(kind):
            # Looked at each time, so a switch turned off takes effect on
            # what is already being listened to.
            if kind not in EVENT_KINDS:
                return False
            needs = EVENT_KINDS[kind]
            return all(self._allowed(switch) for switch in ((needs,) if isinstance(needs, str) else needs or ()))

        wanted = {kind for kind in request.query.get("kinds", "notification,alert").split(",") if may(kind)}
        try:
            after = int(request.query.get("after", "0"))
        except ValueError:
            after = 0
        missed = [item for item in self.events.since(after) if item["kind"] in wanted]
        if request.query.get("once"):
            return web.json_response({"events": missed})
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=4 * 1024)
        await ws.prepare(request)
        self._track(ws)
        queue = self.events.listen(wanted)
        if "claude-ask" in wanted:
            self.claude.listeners[queue] = request["phone"]["fingerprint"]
        # A phone that says it is here, and is on the computer's own network
        # or its USB cable (not reaching in from elsewhere), counts as present.
        caller = request["phone"]
        present = request.query.get("present") == "1" and not identity.is_tunnel(request["peer"])
        if present:
            self.presence.arrive(caller["fingerprint"], request["peer"])
            if self.presence.locked_here:
                asyncio.ensure_future(self._offer_unlock())
        closing = waiting = None
        try:
            for item in missed:
                await ws.send_json(item)
            closing = asyncio.ensure_future(ws.receive())   # nothing is expected; it ends when the phone goes
            while not ws.closed:
                waiting = asyncio.ensure_future(queue.get())
                done, _pending = await asyncio.wait({waiting, closing}, return_when=asyncio.FIRST_COMPLETED)
                if waiting not in done:
                    break
                item = waiting.result()
                if may(item["kind"]):
                    await ws.send_json(item)
                    self.claude.delivered(item, caller["fingerprint"])
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            # A phone that drops mid-wait cancels this handler: its helper tasks go with it,
            # instead of being destroyed pending ("cannot reuse already awaited coroutine").
            for task in (waiting, closing):
                if task is not None and not task.done():
                    task.cancel()
            self.events.leave(queue)
            self.claude.listeners.pop(queue, None)
            self.claude.revoke()
            if present:
                self.presence.leave(caller["fingerprint"])
        return ws

    # ------------------------------------------ the phone and the computer

    async def _phone_gone(self):
        """No paired phone is on the network any more."""
        if not self.config["proximity_lock"] or await asyncio.to_thread(desktop.locked):
            return
        if await asyncio.to_thread(desktop.power, "lock"):
            self.presence.locked_here = True
            self.audit.write("-", "locked", "the phone left the network")

    async def _offer_unlock(self):
        """The phone is back and the computer was locked for its leaving:
        ask it, and unlock on its fingerprint."""
        if not self.config["allow_power"]:
            return
        answer = await self.approvals.ask("unlock", f"Unlock {socket.gethostname()}?", self.phones)
        if answer["ok"] and self.presence.locked_here:
            self.presence.locked_here = False
            await asyncio.to_thread(desktop.power, "unlock")
            self.audit.write("-", "unlocked", "the phone came back and approved it")

    async def h_approve(self, request):
        if not self._allowed("allow_power"):
            return json_error(403, "power actions are turned off on the computer")
        data = await read_json(request)
        taken = self.approvals.answer(data.get("ask"), data.get("ok") is True, data.get("signature", ""), request["phone"])
        self.audit.write(request["peer"], "approval", "yes" if data.get("ok") is True else "no")
        return web.json_response({"ok": taken})

    async def h_phone_state(self, request):
        kept = self.phonebook.set_state(request["phone"]["fingerprint"], await read_json(request))
        return web.json_response({"ok": True, **kept})

    async def h_phone_sms(self, request):
        data = await read_json(request)
        entry = self.phonebook.add_message(request["phone"]["name"], data.get("from"), data.get("name"), data.get("text"))
        code = companion.find_code(entry["text"])
        if code and self.config["sync_clipboard"]:
            await asyncio.to_thread(desktop.clipboard_set, code)
            self._clip_from_phone = hashlib.sha256(code.encode()).hexdigest()
        note = entry["text"] + (f"\n\nThe code {code} is on the clipboard." if code and self.config["sync_clipboard"] else "")
        await asyncio.to_thread(self.notifications.show, f"sms:{entry['from']}", "Messages",
                                entry["name"] or entry["from"] or "Text message", note)
        # Who wrote, not what: the message is the owner's, not the log's.
        self.audit.write(request["peer"], "sms", entry["name"] or entry["from"])
        return web.json_response({"ok": True, "code": code})

    async def h_phone_call(self, request):
        data = await read_json(request)
        who = str(data.get("name") or data.get("from") or "Unknown caller")[:60]
        if data.get("state") == "ringing":
            await asyncio.to_thread(self.notifications.show, "call", "Phone", f"{who} is calling",
                                    str(data.get("from") or "")[:40])
            self.audit.write(request["peer"], "call", who)
        else:
            await asyncio.to_thread(self.notifications.dismiss, "call")
        return web.json_response({"ok": True})

    async def h_phone_sent(self, request):
        data = await read_json(request)
        waiting = self._texts.get(str(data.get("id")))
        if waiting is not None and not waiting.done():
            waiting.set_result(data.get("ok") is True)
        return web.json_response({"ok": waiting is not None})

    async def send_text(self, number, text):
        """Ask a listening phone to send a text message. (done, what to say)."""
        number, text = companion.clean_number(number), str(text or "").strip()[:1000]
        if not number or not text:
            return False, "a phone number and something to say"
        if not self.events.listening("sms-send"):
            return False, "no phone is listening (turn on calls and messages in the app)"
        ident = companion.secrets.token_hex(6)
        self._texts[ident] = asyncio.get_running_loop().create_future()
        self.events.add("sms-send", "", keep=False, data={"send": ident, "to": number, "body": text})
        try:
            sent = await asyncio.wait_for(self._texts[ident], 30)
        except asyncio.TimeoutError:
            return False, "the phone did not answer"
        finally:
            self._texts.pop(ident, None)
        self.audit.write("", "sms-sent" if sent else "sms-failed", number)
        return sent, "Sent" if sent else "the phone could not send it"

    async def h_phone_screen(self, request):
        """The phone offers its own screen, to be shown in a window here."""
        body = await read_json(request)
        caller = request["phone"]
        try:
            import phone_screen
            if self._phone_screen is None:
                self._phone_screen = phone_screen.PhoneScreen(
                    relay=self.relay,
                    # What is done in the window goes to the phone it is showing, and to no other.
                    on_input=lambda event: self.events.add("phone-input", "", keep=False, data={"input": event}),
                    on_closed=lambda: self.events.add("cast", "stop", keep=False),
                    show=os.environ.get("ADAPTIVE_LINK_PHONE_WINDOW") != "0")
            self._phone_screen.relay = self.relay
            answer = await asyncio.wait_for(self._phone_screen.answer(body.get("offer"), caller["name"]), 30)
        except ImportError:
            return json_error(503, "video is not installed on the computer (see docs/ADAPTIVE_LINK.md)")
        except (ValueError, asyncio.TimeoutError) as error:
            return json_error(400, str(error) or "the phone's screen could not be shown")
        self.audit.write(request["peer"], "phone-screen", "shown on the computer")
        return web.json_response({"ok": True, "answer": answer})

    async def h_phone_screen_close(self, _request):
        showing = self._phone_screen is not None and self._phone_screen.showing
        if showing:
            await self._phone_screen.close()
        return web.json_response({"ok": showing})

    # ----------------------------------------------- one way in, and scenes

    async def h_ask(self, request):
        """What was asked, as the few things it could mean."""
        text = str((await read_json(request)).get("text", ""))[:300]
        matches = await asyncio.to_thread(self.book.ask, text, self._allowed)
        # A scene asked for by its name is one of the things it could mean.
        for scene in self.scenes.scenes:
            if actions.closeness(text, scene["name"]) >= 0.7:
                matches.insert(0, {"id": "scene", "args": {"name": scene["name"]}, "risk": "changes", "sure": True,
                                   "say": f"Set things as for “{scene['name']}”"})
        return web.json_response({"matches": matches[:actions.MATCHES], "undo": any(e["back"] for e in self.book.journal)})

    def _risk(self, ident, args):
        """What doing this risks, the worst of its steps for a scene or a chain."""
        known = self.book.actions()
        if ident == "scene":
            scene = self.scenes.find(str(args.get("name")))
            steps = scene["do"] if scene else []
        elif ident == "chain":
            steps = self.book.chains.get(str(args.get("name")), [])
        else:
            return known[ident].risk if ident in known else "safe"
        return max((known[step["id"]].risk for step in steps if step.get("id") in known),
                   key=actions.RISKS.index, default="safe")

    async def _do(self, ident, args, who, confirmed=False):
        """Do one action, by whoever asked. Returns (done, what to say, how
        long the phone has to keep a change that may have cut it off).

        What cannot be undone (restarting, shutting down) is done only when
        the asker says the owner confirmed it: words that happen to match it
        ("restart firefox") are never enough to lose unsaved work.
        """
        args = args if isinstance(args, dict) else {}
        if self._risk(ident, args) == "destroys" and not confirmed:
            return False, NEEDS_CONFIRMING, 0
        if ident == "scene":
            scene = self.scenes.find(str(args.get("name")))
            if scene is None:
                return False, "no such scene", 0
            said, keep = [], 0
            for step in scene["do"]:
                done, text, held = await self._do_one(step["id"], step.get("args", {}), who)
                keep = held or keep
                if not done:
                    said.append(text)
            self.audit.write(who, "scene", scene["name"])
            return True, scene["name"] + (f" (but: {'; '.join(said)})" if said else ""), keep
        if ident == "chain":
            # Step by step here rather than in the book, so that a step that
            # may cut the phone off gets the same care as when done alone.
            steps = self.book.chains.get(str(args.get("name")), [])
            if not steps:
                return False, "no such chain", 0
            said, keep = [], 0
            for step in steps:
                done, text, held = await self._do_one(step["id"], step.get("args", {}), who)
                keep = held or keep
                said.append(text or ("done" if done else "it did not work"))
                if not done:
                    return False, "; ".join(said), keep
            return True, "; ".join(said), keep
        return await self._do_one(ident, args, who)

    async def _do_one(self, ident, args, who):
        action = self.book.actions().get(ident)
        args = args if isinstance(args, dict) else {}
        caller = CALLER.get()
        if action is not None and action.switch == "allow_input" and caller and self.workspace.control_owner and self.workspace.control_owner != caller["fingerprint"]:
            return False, "another phone owns input; take control first", 0

        def say():
            try:
                return action.say(args) if action is not None else ident
            except (KeyError, TypeError, ValueError):
                return ident

        if action is not None and ident in ("wifi", "join"):
            if action.switch and not self._allowed(action.switch):
                return False, "that is turned off on the computer", 0
            # Asked by a phone, the same care as the Network screen takes:
            # undone unless the phone comes back. Asked at the computer
            # (the palette, link-cli), it is the owner's, and it stays.
            from_phone = CALLER.get() is not None
            if from_phone:
                self._hold(None)
            how = ("wifi", args.get("state", "")) if ident == "wifi" else ("join", args.get("network", ""))
            done, text, change = await asyncio.to_thread(system.network_action, *how)
            self.audit.write(who, "do", ident + (" completed" if done else " failed"))
            return done, text or say(), self._hold(change) if from_phone else 0
        done, text = await asyncio.to_thread(self.book.run, ident, args, self._allowed)
        self.audit.write(who, "do", ident + (" completed" if done else " failed"))
        return done, text, 0

    async def h_do(self, request):
        body = await read_json(request)
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        done, text, keep = await self._do(str(body.get("id", ""))[:60], args, request["peer"],
                                          confirmed=body.get("confirm") is True)
        return web.json_response({"ok": done, "text" if done else "error": text, "keep": keep,
                                  "confirm": text == NEEDS_CONFIRMING})

    async def h_actions(self, _request):
        return web.json_response({"actions": await asyncio.to_thread(self.book.catalogue),
                                  "chains": sorted(self.book.chains),
                                  "scenes": [{"name": scene["name"], "auto": scene.get("auto", False)} for scene in self.scenes.scenes],
                                  "recent": [entry["say"] for entry in self.book.journal[-5:]]})

    async def h_chains(self, request):
        """Keep the last few things done as one thing with a name, or forget one."""
        body = await read_json(request)
        if body.get("forget"):
            return web.json_response({"ok": self.book.forget(str(body["forget"]))})
        try:
            done = self.book.remember(body.get("name"), int(body.get("count", 2)))
        except (TypeError, ValueError):
            done = False
        self.audit.write(request["peer"], "chain", str(body.get("name", ""))[:60])
        return web.json_response({"ok": done})

    async def h_watch(self, request):
        """The phone is kept told: it names the parts it is looking at, and
        each is sent when it changes rather than asked for over and over."""
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=8 * 1024)
        await ws.prepare(request)
        self._track(ws)
        wanted, last, due = set(), {}, {}
        watched = dict(WATCHED)
        owner = self.workspace.owner(request)
        watched.update({
            "mobile-sessions": (lambda: {"sessions": [s.public() for s in list(self.mobile.sessions.values()) if s.owner == owner]}, 1),
            "control-profiles": (lambda: {"revision": self.workspace.profiles.data["revision"]}, 1),
            "app-sessions": (lambda: {"sessions": [self.workspace.public(s) for s in list(self.workspace.sessions.values()) if s["owner"] == owner]}, 1),
            "control-runs": (lambda: {"runs": [self.workspace.run_public(r) for r in list(self.workspace.runs.values()) if r["owner"] == owner]}, 0.5),
            "presenter": (lambda: self.presenter.status(), 1),
        })

        async def listen():
            async for message in ws:
                if message.type != WSMsgType.TEXT:
                    continue
                try:
                    named = json.loads(message.data).get("watch", [])
                except (ValueError, AttributeError):
                    continue
                now = {name for name in named if name in watched} if isinstance(named, list) else set()
                for name in now - wanted:
                    last.pop(name, None)   # newly looked at: told at once, changed or not
                    due[name] = 0
                wanted.clear()
                wanted.update(now)

        listening = asyncio.ensure_future(listen())
        try:
            while not ws.closed and not listening.done():
                moment = time.monotonic()
                for name in list(wanted):
                    read, every = watched[name]
                    if moment < due.get(name, 0):
                        continue
                    due[name] = moment + every
                    switch = machine.SWITCH.get(name, (None, None))[0]
                    if switch and not self._allowed(switch):
                        continue
                    try:
                        data = await asyncio.to_thread(read)
                    except Exception:  # noqa: BLE001 - a part that cannot be read now is read again later
                        continue
                    # The same but for the clock is the same: time and traffic counters are not news by themselves.
                    seen = json.dumps({key: value for key, value in data.items() if key not in ("time", "uptime", "elapsed")}
                                      if isinstance(data, dict) else data, sort_keys=True)
                    if seen != last.get(name):
                        last[name] = seen
                        await ws.send_json({"part": name, "data": data})
                await asyncio.sleep(0.5)
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            listening.cancel()
        return ws

    async def h_doctor(self, _request):
        return web.json_response({"checks": await asyncio.to_thread(scenes.doctor, self.describe())})

    async def h_front(self, _request):
        """What is in front on the computer now: for the phone to carry on with."""
        windows = await asyncio.to_thread(machine.windows) if self._allowed("allow_input") else []
        front = next((window for window in windows if window["active"]), None)
        players = await asyncio.to_thread(desktop.players)
        playing = next((player for player in players if player["status"] == "Playing"), None)
        project = next((p for p in await asyncio.to_thread(system.projects) if p["active"]), None)
        return web.json_response({
            "window": {"title": front["title"], "app": front["app"]} if front else None,
            "playing": {key: playing[key] for key in ("title", "artist", "url", "position")} if playing else None,
            "project": {"name": project["name"], "path": project["path"]} if project else None})

    async def _watch_scenes(self):
        """Look at the situation now and then. A scene come round again is
        applied if its owner said to, and otherwise offered to the phone."""
        drives = None
        while True:
            await asyncio.sleep(SCENE_EVERY_S)
            try:
                now = await asyncio.to_thread(scenes.context, self.presence.anyone)
                for scene in self.scenes.entered(now):
                    if scene.get("auto"):
                        await self._do("scene", {"name": scene["name"]}, "-")
                    else:
                        self.events.add("offer", f"{scene['name']}?", "Set things the way you have them there", keep=False,
                                        data={"do": {"id": "scene", "args": {"name": scene["name"]}}})
                # A drive just plugged in, and a chain called "backup": the next step is offered.
                mounted = {drive["mount"]: drive["name"] for drive in await asyncio.to_thread(system.drives)
                           if drive["removable"] and drive["mount"]}
                if drives is not None and "backup" in self.book.chains:
                    for mount in mounted.keys() - drives.keys():
                        self.events.add("offer", f"Back up to {mounted[mount] or mount}?", "Run your backup", keep=False,
                                        data={"do": {"id": "chain", "args": {"name": "backup"}}})
                drives = mounted
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a look that fails is taken again
                continue

    async def h_mic(self, request):
        """The phone's microphone: 16 kHz, 16-bit, one channel, as it comes."""
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=256 * 1024)
        microphone = companion.Microphone()
        if not await asyncio.to_thread(microphone.start):
            await asyncio.to_thread(microphone.stop)
            return json_error(503, "the computer has no sound server to give the microphone to")
        await ws.prepare(request)
        self._track(ws)
        self.audit.write(request["peer"], "microphone")
        try:
            async for message in ws:
                if message.type == WSMsgType.BINARY:
                    microphone.push(message.data)
        finally:
            await asyncio.to_thread(microphone.stop)
        return ws

    async def h_phone_audio(self, request):
        """The phone as a selectable microphone and speaker for computer apps.

        Phone-to-computer binary frames are 16 kHz mono S16LE microphone PCM;
        computer-to-phone frames are 48 kHz stereo S16LE speaker PCM.
        """
        if not self._allowed("allow_input"):
            return json_error(403, "the computer is view-only")
        # One phone is the meeting headset at a time: the devices have fixed names.
        if getattr(self, "_phone_audio_busy", False):
            return json_error(409, "another phone is the meeting microphone and speaker")
        self._phone_audio_busy = True
        try:
            return await self._phone_audio(request)
        finally:
            self._phone_audio_busy = False

    async def _phone_audio(self, request):
        loop = asyncio.get_running_loop()
        outgoing = asyncio.Queue(maxsize=8)
        open_connection = True
        in_use = False

        def enqueue(pcm):
            def put():
                # Sound goes to the phone only while an app plays to Phone Speaker.
                if not open_connection or not in_use:
                    return
                if outgoing.full():
                    try:
                        outgoing.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                outgoing.put_nowait(pcm)
            loop.call_soon_threadsafe(put)

        audio = companion.MeetingAudio(enqueue)
        if not await asyncio.to_thread(audio.start):
            await asyncio.to_thread(audio.stop)
            return json_error(503, "the computer has no sound server to provide phone audio")
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=256 * 1024)
        try:
            await ws.prepare(request)
        except Exception:
            open_connection = False
            await asyncio.to_thread(audio.stop)
            raise
        self._track(ws)
        self.audit.write(request["peer"], "phone audio")

        async def send_speaker():
            while True:
                await ws.send_bytes(await outgoing.get())

        async def report_use():
            # The phone opens its microphone and speaker only while an app here uses them:
            # no wake lock, no call audio mode and no stream while nobody is in a meeting.
            nonlocal in_use
            last = None
            while True:
                now = await asyncio.to_thread(companion.meeting_audio_in_use)
                if now != last:
                    in_use = now
                    await ws.send_json({"use": now})
                    last = now
                await asyncio.sleep(1.5)

        writer = asyncio.create_task(send_speaker())
        watcher = asyncio.create_task(report_use())
        try:
            async for message in ws:
                if message.type == WSMsgType.BINARY:
                    audio.push_microphone(message.data)
        finally:
            open_connection = False
            for task in (writer, watcher):
                task.cancel()
            # aiohttp (3.9+) cancels this handler when the phone goes: the
            # devices are removed whatever interrupts the wait for the tasks
            try:
                await asyncio.gather(writer, watcher, return_exceptions=True)
            finally:
                await asyncio.shield(asyncio.to_thread(audio.stop))
        return ws

    # -------------------------------------------------------------- pairing

    def pairing_state(self):
        state = dict(self._pairing)
        for private in ("token", "cert_pem", "ui", "cloud_id"):
            state.pop(private, None)
        if state.get("expires"):
            state["seconds_left"] = max(0, int(state["expires"] - time.time()))
        state["reached"] = dict(self._pair_reached)
        return state

    def _show_pairing_request(self):
        """Put the request in front of the owner.

        A request that only raised a notification could not be answered: a
        notification has nowhere to press Pair. Unless the pairing window is
        already open (it shows the request itself), open it now, attached to
        this pairing rather than starting another.
        """
        if self._pairing.get("ui"):
            return
        try:
            import subprocess
            import sys
            subprocess.Popen([sys.executable, str(Path(__file__).with_name("pair_window.py")), "--attach"],
                             start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._pairing["ui"] = True
        except OSError:
            pass

    async def _open_pair_listener(self):
        """The port a phone pairing by code talks to. Idempotent."""
        if self._pair_runner is not None:
            return
        app = web.Application(client_max_size=64 * 1024)
        app.router.add_post("/pair", self.h_pair)
        app.router.add_get("/pair/wait", self.h_pair_wait)
        runner = make_runner(app)
        await runner.setup()
        context = identity.pairing_context(self.key_path, self.cert_path)
        # A phone that cannot pair shows up here first: whether anything
        # reached the port at all, and what TLS said about it. A handshake
        # that fails never becomes a request, so it is counted at this level.
        self._pair_reached = {"hellos": 0, "alerts": []}

        def tls_event(_conn, direction, _version, content_type, msg_type, _data):
            name = getattr(msg_type, "name", str(msg_type))
            if direction == "read" and name == "CLIENT_HELLO":
                self._pair_reached["hellos"] += 1
            elif getattr(content_type, "name", "") == "ALERT":
                self._pair_reached["alerts"] = (self._pair_reached["alerts"] + [f"{direction} {name}"])[-5:]

        if hasattr(context, "_msg_callback"):
            context._msg_callback = tls_event
        try:
            await web.TCPSite(runner, host="0.0.0.0", port=self.pairing_port, ssl_context=context, **_SITE_SHUTDOWN).start()
        except OSError as error:
            await runner.cleanup()
            self.problem = f"cannot listen on port {self.pairing_port}: {error.strerror or error}"
            return
        self._pair_runner = runner

    async def _close_pair_listener(self, delay):
        runner, self._pair_runner = self._pair_runner, None
        if runner is not None:
            # A moment for the phone to collect the answer it is waiting on.
            await asyncio.sleep(delay)
            await runner.cleanup()

    async def start_pairing(self, seconds=None, ui=False):
        """Start pairing by code. Returns what the QR code holds.

        Two minutes by default. A typed code takes longer than a scan, so the
        owner can ask for up to ten.
        """
        try:
            window = max(30, min(int(seconds), identity.PAIRING_WINDOW_MAX_S))
        except (TypeError, ValueError):
            window = identity.PAIRING_WINDOW_S
        await self.cancel_pairing()
        token = identity.new_pairing_token()
        hosts = [address for address, _kind in identity.local_addresses()]
        await self._open_pair_listener()

        self._pairing = {"state": "waiting", "token": token, "attempts": 0, "ui": bool(ui),
                         "expires": time.time() + window}
        await self._say_nearby(token)
        self._pair_decided = asyncio.Event()
        self._arm_pair_timer(window)
        payload = identity.pairing_payload(socket.gethostname(), hosts, self.port,
                                           self.pairing_port, self.fingerprint, token)
        return {
            "payload": payload, "text": identity.pairing_text(payload),
            "hosts": hosts, "fingerprint": self.fingerprint,
            "seconds": window,
        }

    def _arm_pair_timer(self, seconds):
        if self._pair_timer is not None:
            self._pair_timer.cancel()
        self._pair_timer = asyncio.get_running_loop().call_later(
            seconds, lambda: asyncio.ensure_future(self._expire_pairing()))

    async def _expire_pairing(self):
        if self._pairing.get("state") in ("waiting", "pending"):
            await self._close_pairing("expired")

    async def _say_nearby(self, token=None):
        """While it waits to be paired with, the computer says on its own
        network that it is here and how to ask (what the QR code holds), so a
        phone on that network can offer it without scanning anything. It
        still pairs only when the owner compares the digits and presses
        Pair. Called with nothing, it stops saying so."""
        if self._nearby is not None:
            try:
                self._nearby.terminate()
            except ProcessLookupError:
                pass
            self._nearby = None
        if token is None or os.environ.get("ADAPTIVE_LINK_NEARBY") == "0":
            return
        try:
            self._nearby = await asyncio.create_subprocess_exec(
                "avahi-publish-service", f"Adaptive Link on {socket.gethostname()}"[:60], "_adaptivelink._tcp",
                str(self.pairing_port), f"n={socket.gethostname()}", f"f={self.fingerprint}", f"t={token}", f"p={self.port}",
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        except OSError:
            self._nearby = None   # no avahi here: the code is still there to scan

    async def _close_pairing(self, state):
        await self._say_nearby(None)
        if self._pair_timer is not None:
            self._pair_timer.cancel()
            self._pair_timer = None
        # The answer is kept for the phone that asked by code, and nobody else.
        self._pairing = {"state": state, "token": self._pairing.get("token", "")}
        self._pair_decided.set()
        await self._close_pair_listener(0.5 if state in ("idle", "expired") else 3)

    async def cancel_pairing(self):
        if self._pairing.get("state") != "idle" or self._pair_runner is not None:
            await self._close_pairing("idle")

    def _too_many(self, address):
        """Whether this address has asked the pairing port too often.

        The port answers devices that are not trusted yet; this bounds what
        answering them can cost.
        """
        now = time.monotonic()
        recent = [t for t in self._pair_asks.get(address, []) if now - t < 60]
        recent.append(now)
        self._pair_asks[address] = recent[-PAIR_ASKS_PER_MINUTE - 1:]
        if len(self._pair_asks) > 500:
            self._pair_asks = {address: self._pair_asks[address]}
        return len(recent) > PAIR_ASKS_PER_MINUTE

    def _pair_peer(self, request):
        peer = request.transport.get_extra_info("peername") if request.transport else None
        return (peer[0], peer[1]) if peer else ("", 0)

    def _request_pairing(self, name, pem, digest, origin, account="", cloud_id="", token=""):
        """A device has asked to be trusted: hold the request for the owner.

        However it arrived - by a pairing code on the local network, or
        through the owner's account - it ends up here, and the same thing
        happens: the owner is shown the device and six digits, and decides.
        Returns the six digits.
        """
        name = identity.clean_name(name)
        code = identity.pairing_code(self.fingerprint, digest)
        ui = self._pairing.get("ui", False) if self._pairing.get("state") == "waiting" else False
        self._pairing = {"state": "pending", "name": name, "code": code, "ui": ui,
                         "cert_pem": pem.decode() if isinstance(pem, bytes) else pem,
                         "fingerprint": digest, "from": origin, "account": account,
                         "cloud_id": cloud_id, "token": token,
                         "expires": time.time() + identity.PAIRING_WINDOW_S}
        self._pair_decided = asyncio.Event()
        self._arm_pair_timer(identity.PAIRING_WINDOW_S)
        who = f"{name} ({account})" if account else name
        self.audit.write(origin, "pairing-requested", who)
        return code

    def _announce_request(self):
        pending = self._pairing
        who = f"{pending['name']} ({pending['account']})" if pending.get("account") else pending["name"]
        code = pending["code"]
        desktop.notify("A phone wants to connect", f"{who} - check that it shows {code[:3]} {code[3:]}")
        self._show_pairing_request()

    async def h_pair(self, request):
        address, _port = self._pair_peer(request)
        if not identity.peer_allowed(address, self.config["allow_public"]):
            return json_error(403, "this network is not allowed")
        if self._too_many(address):
            return json_error(429, "too many requests; wait a minute")
        state = self._pairing.get("state")
        if state == "pending":
            return json_error(409, "another device is waiting to be answered")
        if state != "waiting":
            return json_error(409, "not waiting for a phone")

        data = await read_json(request)
        if not identity.tokens_match(data.get("t"), self._pairing["token"]):
            self._pairing["attempts"] += 1
            self.audit.write(address, "pairing-refused", "wrong code")
            if self._pairing["attempts"] >= identity.PAIRING_MAX_ATTEMPTS:
                asyncio.ensure_future(self._close_pairing("expired"))
            return json_error(403, "wrong pairing code")
        try:
            pem, _der, digest = identity.check_phone_certificate(data.get("cert", ""))
        except identity.BadCertificate as error:
            return json_error(400, str(error))

        code = self._request_pairing(data.get("name"), pem, digest, address, token=self._pairing["token"])
        self._announce_request()
        return web.json_response({"ok": True, "code": code, "host": socket.gethostname()})

    async def h_pair_wait(self, request):
        """The phone waits here for the owner's answer on the computer."""
        address, _port = self._pair_peer(request)
        if self._too_many(address):
            return json_error(429, "too many requests; wait a minute")
        if not identity.tokens_match(request.query.get("t"), self._pairing.get("token", "")):
            return json_error(403, "wrong pairing code")
        try:
            await asyncio.wait_for(self._pair_decided.wait(), 25)
        except asyncio.TimeoutError:
            pass
        return web.json_response({"state": self._pairing.get("state", "idle")})

    async def decide_pairing(self, accept):
        if self._pairing.get("state") != "pending":
            return False
        pending = self._pairing
        if accept:
            try:
                identity.save_phone(pending["name"], pending["cert_pem"], self.link_dir)
            except identity.TooManyPhones as error:
                accept = False
                self.audit.write(pending.get("from", ""), "pairing-refused", str(error))
                desktop.notify("The phone was not paired", str(error).capitalize() + " (link-cli.py unpair NAME).")
            else:
                self.phones = identity.load_phones(self.link_dir)
                self.audit.write(pending.get("from", ""), "paired", pending["name"])
                await self.restart_link()
        else:
            self.audit.write(pending.get("from", ""), "pairing-rejected", pending["name"])
        if pending.get("cloud_id") and self.account is not None and self.account.signed_in:
            # Tell the phone, through the account, what the owner decided.
            # (Signed out since it asked: there is nowhere to tell it.)
            self._decided[pending["cloud_id"]] = pending.get("cloud_at")
            await self._cloud_try(self.account.put(f"computers/{self.cloud_id}/accepted/{pending['cloud_id']}",
                                                   bool(accept)))
        await self._close_pairing("paired" if accept else "rejected")
        return True

    async def unpair(self, which=None):
        """Forget every paired device, or the one named (or marked by the
        start of its fingerprint)."""
        gone = self.phones
        if which:
            one = identity.find_phone(self.phones, which)
            if one is None:
                return False
            gone = [one]
        removed = identity.forget_phone(self.link_dir, gone[0]["fingerprint"] if which else None)
        self.phones = identity.load_phones(self.link_dir)
        self._decided.clear()
        await self.restart_link()
        if removed:
            self.audit.write("", "unpaired", ", ".join(phone["name"] for phone in gone))
            if self.account is not None and self.account.signed_in:
                for phone in gone:
                    await self._cloud_try(self.account.delete(
                        f"computers/{self.cloud_id}/accepted/{cloud.device_id(phone['fingerprint'])}"))
        return bool(removed)

    async def set_phone_switch(self, which, switch, allowed):
        """Let one device do something, or keep it from it."""
        one = identity.find_phone(self.phones, which)
        if one is None or not identity.deny_phone(one["fingerprint"], switch, not allowed, self.link_dir):
            return False
        # In place, so that what the device has open now follows at once.
        fresh = {phone["fingerprint"]: phone for phone in identity.load_phones(self.link_dir)}
        for phone in self.phones:
            phone["deny"] = fresh.get(phone["fingerprint"], phone)["deny"]
        self.claude.revoke()
        self.audit.write("", "phone-allowed" if allowed else "phone-denied", f"{one['name']}: {switch}")
        return True

    async def set_enabled(self, enabled):
        self.config["enabled"] = bool(enabled)
        self.claude.revoke()
        identity.save_config(self.config, self.link_dir)
        await self.restart_link()
        await self.restart_cloud()
        self.audit.write("", "enabled" if enabled else "disabled")

    # ------------------------------------------------------------ the account

    @property
    def cloud_id(self):
        return cloud.device_id(self.fingerprint)

    async def _cloud_try(self, awaitable):
        """Something for the account's space that may fail without mattering:
        it will be put right the next time the space is reached."""
        try:
            await awaitable
        except (cloud.CloudError, aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
            self.cloud_state = f"cannot reach the account: {error}"

    async def restart_cloud(self):
        """Start, or stop, this computer's presence in the owner's account.

        Present when: the owner's project is set up, they are signed in, the
        link is on and account_enroll is on. Then the computer keeps its name,
        fingerprint and addresses in the account's space and listens there for
        its own devices.
        """
        if self._cloud_task is not None:
            self._cloud_task.cancel()
            self._cloud_task = None
        if self._tunnel is not None:
            await self._tunnel.close()
            self._tunnel = None
        if self.account is not None:
            await self.account.close()

        project = cloud.load_project(self.link_dir)
        if project is None:
            self.account, self.cloud_state = None, "not set up"
            return
        self.account = cloud.Account(project, self.link_dir)
        if not self.account.signed_in:
            self.cloud_state = "signed out"
        elif not self.config["enabled"] or not self.config["account_enroll"]:
            self.cloud_state = "off"
        else:
            self.cloud_state = "connecting"
            self._cloud_task = asyncio.ensure_future(self._cloud_loop())

    async def _publish(self):
        hosts = [a for a, _kind in await asyncio.to_thread(identity.local_addresses)]
        await self.account.patch(f"computers/{self.cloud_id}", {
            "name": socket.gethostname(), "fingerprint": self.fingerprint,
            "hosts": hosts, "port": self.port, "at": int(time.time())})

    async def _republish(self):
        """Keep what the account says about this computer true: again every
        ten minutes, and at once when it moves to another network."""
        known, since = None, time.time()
        while True:
            await asyncio.sleep(20)
            hosts = [a for a, _kind in await asyncio.to_thread(identity.local_addresses)]
            if (known is not None and hosts != known and hosts) or time.time() - since > 600:
                await self._publish()
                since = time.time()
            known = hosts or known

    async def _cloud_loop(self):
        wait = 2
        while True:
            tasks = []
            try:
                await self._publish()
                self.cloud_state = "connected"
                wait = 2
                tasks = [asyncio.ensure_future(t) for t in (
                    self.account.watch(f"signals/{self.cloud_id}", self._on_signals),
                    self.account.watch("phones", self._on_phones),
                    self._republish())]
                # The streams end when the hourly token lapses, or on an
                # error; either way start again from a fresh publish.
                done, _pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            except asyncio.CancelledError:
                raise
            except cloud.CloudError as error:
                self.cloud_state = str(error)
                if not self.account.signed_in:
                    return
                wait = min(wait * 2, 120)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
                self.cloud_state = f"cannot reach the account: {error.__class__.__name__}"
                wait = min(wait * 2, 120)
            finally:
                for task in tasks:
                    task.cancel()
            await asyncio.sleep(wait)

    @staticmethod
    def _entries(path, data):
        """What a change in the space says, as {name: value} of whole
        entries. Changes inside an entry (this computer's own answers) are
        not entries and give nothing."""
        parts = [part for part in path.split("/") if part]
        if not parts:
            return data if isinstance(data, dict) else {}
        if len(parts) == 1:
            return {parts[0]: data}
        return {}

    async def _on_signals(self, path, data):
        """A phone of the account asks for a direct connection."""
        for session, value in self._entries(path, data).items():
            if isinstance(value, dict) and isinstance(value.get("report"), str):
                # The phone's side of a connection that could not be made:
                # this side only knows what reached it.
                if abs(time.time() - float(value.get("at") or 0)) <= SIGNAL_FRESH_S:
                    self.audit.write("account", "tunnel-phone", value["report"][:300])
                await self._cloud_try(self.account.delete(f"signals/{self.cloud_id}/{session}"))
                continue
            if not isinstance(value, dict) or session in self._answered:
                continue
            self._answered.add(session)
            if len(self._answered) > 500:
                self._answered = {session}
            offer = value.get("offer")
            stale = abs(time.time() - float(value.get("at") or 0)) > SIGNAL_FRESH_S
            if stale or value.get("answer") or not isinstance(offer, str) or not self.listening:
                # Old, already answered, or nothing to connect to: clear it away.
                await self._cloud_try(self.account.delete(f"signals/{self.cloud_id}/{session}"))
                continue
            if self._tunnel is None:
                import rtc
                self._tunnel = rtc.TunnelServer(
                    self.port, report=lambda what: self.audit.write("account", "tunnel-state", what),
                    relay=self.relay)
            try:
                answer = await asyncio.wait_for(self._tunnel.answer(offer), 30)
            except Exception as error:  # noqa: BLE001 - one bad offer must not stop the listener
                self.audit.write("account", "tunnel-refused", str(error)[:120])
                continue
            self.audit.write("account", "tunnel", "a direct connection was set up")
            await self._cloud_try(self.account.patch(f"signals/{self.cloud_id}/{session}", {"answer": answer}))

    async def _on_phones(self, path, data):
        """A phone signed in to the account says it wants this computer."""
        for phone_id, value in self._entries(path, data).items():
            if not isinstance(value, dict) or value.get("want") != self.cloud_id:
                continue
            try:
                pem, _der, digest = identity.check_phone_certificate(value.get("cert", ""))
            except identity.BadCertificate:
                continue
            if cloud.device_id(digest) != phone_id:
                continue   # the entry does not belong to the certificate in it

            try:
                asked = float(value.get("at") or 0)
            except (TypeError, ValueError):
                continue
            # Each request is answered once; asking again later is a new one.
            if self._decided.get(phone_id) == asked:
                continue
            if any(phone["fingerprint"] == digest for phone in self.phones):
                # Already one of this computer's devices: say so.
                self._decided[phone_id] = asked
                await self._cloud_try(self.account.put(f"computers/{self.cloud_id}/accepted/{phone_id}", True))
                continue
            if abs(time.time() - asked) > REQUEST_FRESH_S or self._pairing.get("state") == "pending":
                continue

            self._request_pairing(value.get("name"), pem, digest, "account",
                                  account=self.account.email, cloud_id=phone_id)
            self._pairing["cloud_at"] = asked
            if self.config["auto_approve_account"]:
                await self.decide_pairing(True)
            else:
                self._announce_request()

    # -- signing in (from the control socket)

    async def setup_project(self, values):
        try:
            cloud.save_project(values, self.link_dir)
        except (KeyError, TypeError):
            return False
        if cloud.load_project(self.link_dir) is None:
            return False
        await self.restart_cloud()
        return True

    async def begin_sign_in(self):
        if self.account is None:
            return {"ok": False, "error": "the Google project is not set up (link-cli.py setup)"}
        try:
            started = await self.account.begin_sign_in()
        except (cloud.CloudError, aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
            return {"ok": False, "error": str(error) or error.__class__.__name__}
        self._signin = {"state": "waiting", "code": started["user_code"], "url": started["verification_url"]}

        async def finish():
            try:
                email = await self.account.finish_sign_in(started)
                self._signin = {"state": "done", "email": email}
                self.audit.write("", "signed-in", email)
                await self.restart_cloud()
            except (cloud.CloudError, aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
                self._signin = {"state": "failed", "error": str(error) or error.__class__.__name__}

        self._signin_task = asyncio.ensure_future(finish())
        return {"ok": True, "code": started["user_code"], "url": started["verification_url"]}

    async def sign_out(self):
        if self.account is None or not self.account.signed_in:
            return False
        await self._cloud_try(self.account.delete(f"computers/{self.cloud_id}"))
        self.account.sign_out()
        self.audit.write("", "signed-out")
        await self.restart_cloud()
        return True

    # -------------------------------------------------------------- control

    def describe(self):
        addresses = identity.local_addresses()
        return {
            "enabled": self.config["enabled"],
            "listening": self.listening,
            "problem": self.problem,
            "port": self.port,
            "phone": {"name": self.phone["name"], "paired_at": self.phone["paired_at"],
                      "fingerprint": self.phone["fingerprint"]} if self.phone else None,
            "phones": [{"name": phone["name"], "paired_at": phone["paired_at"], "fingerprint": phone["fingerprint"],
                        "deny": phone["deny"], "state": self.phonebook.state.get(phone["fingerprint"])}
                       for phone in self.phones],
            "present": self.presence.anyone,
            "phone_screen": {"showing": self._phone_screen.showing, "frames": self._phone_screen.frames,
                             "size": list(self._phone_screen.size)} if self._phone_screen is not None else None,
            "addresses": [{"address": a, "kind": k} for a, k in addresses],
            "fingerprint": self.fingerprint,
            "viewing": self._sessions + (self._media.viewers if self._media is not None else 0),
            "relay": self.relay["url"] if self.relay else "",
            "config": {k: self.config[k] for k in identity.DEFAULT_CONFIG},
            "camera": camera.find_device(),
            "pairing": self.pairing_state(),
            "account": self.account.email if self.account is not None else "",
            "cloud": self.cloud_state,
            "signin": dict(self._signin),
            "direct": self._tunnel.connected if self._tunnel is not None else 0,
        }

    async def _start_control(self):
        """The owner's side: a Unix socket in the user's runtime directory,
        which only this user can open."""
        app = web.Application()

        async def status(_request):
            return web.json_response(self.describe())

        async def pair_start(request):
            data = await read_json(request)
            return web.json_response(await self.start_pairing(data.get("seconds"), ui=bool(data.get("ui"))))

        async def pair_state(_request):
            return web.json_response(self.pairing_state())

        async def pair_decide(request):
            data = await read_json(request)
            return web.json_response({"ok": await self.decide_pairing(bool(data.get("accept")))})

        async def pair_cancel(_request):
            await self.cancel_pairing()
            return web.json_response({"ok": True})

        async def enable(request):
            await self.set_enabled(bool((await read_json(request)).get("enabled")))
            return web.json_response(self.describe())

        async def unpair(request):
            return web.json_response({"ok": await self.unpair((await read_json(request)).get("phone"))})

        async def phone(request):
            data = await read_json(request)
            done = await self.set_phone_switch(data.get("phone"), ("claude" if data.get("what") == "claude" else f"allow_{data.get('what')}"), bool(data.get("allowed")))
            return web.json_response({"ok": done, **self.describe()})

        async def configure(request):
            data = await read_json(request)
            for key in ("allow_input", "allow_exec", "allow_files", "allow_power", "allow_public", "notify_on_connect",
                        "account_enroll", "auto_approve_account", "send_notifications", "sync_clipboard",
                        "proximity_lock", "claude", "claude_away_only", "claude_preview", "claude_auth_all"):
                if isinstance(data.get(key), bool):
                    self.config[key] = data[key]
            self.claude.revoke()
            identity.save_config(self.config, self.link_dir)
            if "account_enroll" in data:
                await self.restart_cloud()
            return web.json_response(self.describe())

        async def wake(request):
            data = await read_json(request)
            if isinstance(data.get("on"), bool):
                done, text = await asyncio.to_thread(system.wake_enable, data["on"])
                return web.json_response({"ok": done, "text": text, **await asyncio.to_thread(system.wake_state)})
            return web.json_response({"ok": True, "addresses": await asyncio.to_thread(system.wake_addresses),
                                      **await asyncio.to_thread(system.wake_state)})

        async def approve(request):
            # Something on this computer wants the phone's yes: sudo, by way
            # of scripts/link-approve.py. The answer carries the phone's
            # signature, which the asker checks for itself.
            data = await read_json(request)
            what = str(data.get("what", ""))[:20]
            if what not in ("sudo", "unlock") or not self.config["allow_power"]:
                return web.json_response({"ok": False, "why": "not something the phone is asked"})
            answer = await self.approvals.ask(what, str(data.get("text", ""))[:200], self.phones, data.get("nonce", ""))
            self.audit.write("", "approval-asked", f"{what}: {'yes' if answer['ok'] else answer.get('why', 'no')}")
            return web.json_response(answer)

        async def ask(request):
            data = await read_json(request)
            allowed = lambda switch: bool(self.config.get(switch))   # noqa: E731 - the owner, at the computer
            if "id" in data:
                done, text, _keep = await self._do(str(data["id"]), data.get("args") or {}, "",
                                                   confirmed=data.get("confirm") is True)
                return web.json_response({"ok": done, "text": text, "confirm": text == NEEDS_CONFIRMING})
            return web.json_response({"matches": await asyncio.to_thread(self.book.ask, str(data.get("text", "")), allowed)})

        async def scene(request):
            data = await read_json(request)
            if data.get("save"):
                now = await asyncio.to_thread(scenes.context, self.presence.anyone)
                kept = self.scenes.save(data["save"], now, await asyncio.to_thread(scenes.arrangement), data.get("auto") is True)
                self.scenes.active.add(kept["name"]) if kept else None
                return web.json_response({"ok": kept is not None, "scene": kept})
            if data.get("forget"):
                return web.json_response({"ok": self.scenes.forget(str(data["forget"]))})
            if data.get("apply"):
                done, text, _keep = await self._do("scene", {"name": str(data["apply"])}, "")
                return web.json_response({"ok": done, "text": text})
            return web.json_response({"ok": True, "scenes": self.scenes.scenes,
                                      "now": await asyncio.to_thread(scenes.context, self.presence.anyone)})

        async def doctor(_request):
            return web.json_response({"checks": await asyncio.to_thread(scenes.doctor, self.describe())})

        async def cast(request):
            # Ask a listening phone to show its screen here (its owner is asked on the phone), or stop one that is.
            data = await read_json(request)
            if data.get("stop"):
                showing = self._phone_screen is not None and self._phone_screen.showing
                if showing:
                    await self._phone_screen.close()
                return web.json_response({"ok": showing})
            if "input" in data:
                # Something to do on the phone, as if done in its window (a script's own tap, or a check's).
                import phone_screen
                event = phone_screen.clean_input(data["input"])
                showing = self._phone_screen is not None and self._phone_screen.showing
                if event and showing:
                    self.events.add("phone-input", "", keep=False, data={"input": event})
                return web.json_response({"ok": bool(event and showing)})
            heard = self.events.listening("cast")
            self.events.add("cast", "start", keep=False)
            return web.json_response({"ok": heard})

        async def ring(_request):
            heard = self.events.listening("ring")
            self.events.add("ring", "", keep=False)
            return web.json_response({"ok": heard})

        async def sms(request):
            data = await read_json(request)
            if data.get("to"):
                done, text = await self.send_text(data.get("to"), data.get("text"))
                return web.json_response({"ok": done, "text": text})
            return web.json_response({"ok": True, "messages": self.phonebook.messages})

        async def relay(request):
            data = await read_json(request)
            if "url" in data:
                kept = identity.save_relay(data if data.get("url") else None, self.link_dir)
                if data.get("url") and kept is None:
                    return web.json_response({"ok": False, "error": "a relay is a TURN server's address: turn:host:3478"})
                self.relay = kept
                if self._tunnel is not None:
                    self._tunnel.relay = kept
                self.audit.write("", "relay", kept["url"] if kept else "none")
            return web.json_response({"ok": True, "relay": self.relay["url"] if self.relay else ""})

        async def cloud_setup(request):
            return web.json_response({"ok": await self.setup_project(await read_json(request))})

        async def cloud_signin(_request):
            return web.json_response(await self.begin_sign_in())

        async def cloud_signout(_request):
            return web.json_response({"ok": await self.sign_out()})

        async def log(_request):
            return web.json_response({"entries": self.audit.tail(200)})

        app.router.add_get("/status", status)
        app.router.add_post("/pair/start", pair_start)
        app.router.add_get("/pair/state", pair_state)
        app.router.add_post("/pair/decide", pair_decide)
        app.router.add_post("/pair/cancel", pair_cancel)
        app.router.add_post("/enable", enable)
        app.router.add_post("/unpair", unpair)
        app.router.add_post("/phone", phone)
        app.router.add_post("/configure", configure)
        app.router.add_get("/log", log)
        app.router.add_post("/wake", wake)
        app.router.add_post("/relay", relay)
        async def claude_event(request):
            self.claude.event(await read_json(request))
            return web.json_response({"ok": True})

        async def claude_ask(request):
            return web.json_response(await self.claude.ask(await read_json(request)))

        app.router.add_post("/claude/event", claude_event)
        app.router.add_post("/claude/ask", claude_ask)
        app.router.add_post("/approve", approve)
        app.router.add_post("/ring", ring)
        app.router.add_post("/cast", cast)
        app.router.add_post("/ask", ask)
        app.router.add_post("/scene", scene)
        app.router.add_get("/doctor", doctor)
        app.router.add_post("/sms", sms)
        app.router.add_post("/cloud/setup", cloud_setup)
        app.router.add_post("/cloud/signin", cloud_signin)
        app.router.add_post("/cloud/signout", cloud_signout)

        path = control_socket_path()
        try:
            path.unlink()
        except OSError:
            pass
        runner = make_runner(app)
        await runner.setup()
        old_mask = os.umask(0o177)  # the socket is created 0600
        try:
            await web.UnixSite(runner, str(path), **_SITE_SHUTDOWN).start()
        finally:
            os.umask(old_mask)
        self._control_runner = runner


async def serve():
    link = Link(os.environ.get("ADAPTIVE_LINK_DIR"), os.environ.get("ADAPTIVE_LINK_STATE_DIR"))
    await link.start()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)
    state = "listening" if link.listening else ("off" if not link.config["enabled"] else "no phone paired")
    print(f"Adaptive Link: {state} (port {link.port})", flush=True)
    await stop.wait()
    await link.stop()


if __name__ == "__main__":
    asyncio.run(serve())
