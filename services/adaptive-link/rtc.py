"""Adaptive Link - a direct connection between the phone and the computer
when they are not on the same network.

The two devices agree on a peer-to-peer connection (WebRTC: each tells the
other, through the account's space, where it can be reached, and they connect
straight to each other through their routers). Over it runs a plain tunnel:
every data channel the phone opens is joined to one TCP connection to the
link's own port on this machine.

So nothing about the link changes. What travels through the tunnel is the
same mutual TLS as on Wi-Fi, between the same two certificates; the tunnel
only carries its bytes. Whoever helped the two devices find each other - the
account's space, the public server that tells each its own address - sees
none of it, and could not use the tunnel if they reached it: its far end is
the link's port, which accepts the paired phone's certificate and nothing
else.

By default there is no relay. On networks that do not allow a direct
connection at all (some mobile carriers) the tunnel cannot be made, and the
phone says so - unless the owner runs a relay of their own (a TURN server)
and tells the link about it (link-cli.py relay). Then the two meet there
when they cannot meet directly. The relay carries the bytes and can read
none of them: it is the same tunnel, and the same mutual TLS inside it.
"""

import asyncio

import pydeps  # noqa: F401 - the peer-to-peer library and what it needs, first on the path

from identity import TUNNEL_SOURCE  # noqa: E402
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription  # noqa: E402
from aioice.ice import CandidatePair  # noqa: E402

# Tells each device its own public address; it carries none of the traffic.
STUN = "stun:stun.l.google.com:19302"
CHUNK = 16 * 1024
# How much may wait in a channel before the sender pauses reading.
HIGH_WATER = 1024 * 1024
MAX_PEERS = 4
SDP_MAX = 64 * 1024


def configuration(stun=STUN, relay=None):
    """Where a connection may look for a way through: the server that tells
    each device its own address, and the owner's relay if there is one
    ({"url", "username", "credential"}, identity.load_relay)."""
    servers = [RTCIceServer(urls=stun)] if stun else []
    if relay:
        servers.append(RTCIceServer(urls=relay["url"], username=relay.get("username") or None,
                                    credential=relay.get("credential") or None))
    return RTCConfiguration(iceServers=servers)


def _kinds(sdp):
    """Which kinds of address a description carries, without the addresses:
    'host' is on its own network, 'srflx' is as the internet sees it."""
    found = {}
    for line in sdp.splitlines():
        if line.startswith("a=candidate:") and " typ " in line:
            parts = line.split()
            kind = parts[parts.index("typ") + 1] + ("6" if ":" in parts[4] else "")
            found[kind] = found.get(kind, 0) + 1
    return ", ".join(f"{count} {kind}" for kind, count in sorted(found.items())) or "no addresses"


def _addresses(sdp, kind):
    found = []
    for line in sdp.splitlines():
        parts = line.split()
        if line.startswith("a=candidate:") and "typ" in parts and parts[parts.index("typ") + 1] == kind:
            found.append(parts[4])
    return found


def _relation(offer, answer):
    """Where the two devices are in relation to each other, in words: it is
    what decides whether a direct connection can be made at all."""
    public = set(_addresses(offer, "srflx")) & set(_addresses(answer, "srflx"))
    mine = {a.rsplit(".", 1)[0] for a in _addresses(answer, "host") if "." in a}
    near = any(a.rsplit(".", 1)[0] in mine for a in _addresses(offer, "host") if "." in a)
    if near:
        return "the phone is on this computer's own network"
    if public:
        return "both are behind the same router, on different networks of it"
    # Which networks it is on, by the start of each address only.
    where = sorted({".".join(a.split(".")[:2]) + ".x" for a in _addresses(offer, "host") if "." in a})
    return "the phone is on another network" + (f" ({', '.join(where)})" if where else "")


def _family(address):
    return "IPv6" if ":" in address else "IPv4"


class _Checks:
    """What happens on one connection's way through, from this side.

    It also answers a phone's check at once. This computer starts checking
    as soon as it has made its answer, before the phone has even read it, so
    its first checks are lost at the phone's router (nothing has left the
    phone yet to let them in) and it then waits longer and longer between
    tries. When a check from the phone does arrive, the way through is open
    now: aioice would leave a check it has under way to its next try, up to
    sixteen seconds later, by when the phone may have given up. It is
    started again at once instead (RFC 8445, 7.3.1.4).
    """

    def __init__(self, peer):
        self.heard = {}
        transport = peer.sctp.transport.transport if peer.sctp else None
        self.connection = getattr(transport, "_connection", None)
        if self.connection is None:
            return
        connection, original = self.connection, self.connection.check_incoming

        def check_incoming(message, addr, protocol):
            family = _family(addr[0])
            self.heard[family] = self.heard.get(family, 0) + 1
            for pair in connection._check_list:
                if (pair.protocol is protocol and pair.remote_addr == tuple(addr[:2])
                        and pair.state == CandidatePair.State.IN_PROGRESS and pair.task is not None):
                    pair.task.cancel()
                    pair.task = None
                    pair.state = CandidatePair.State.WAITING
            original(message, addr, protocol)

        connection.check_incoming = check_incoming

    def describe(self):
        """In words, without any address: what was heard from the phone,
        which of this computer's checks it answered, and the way in use."""
        if self.connection is None:
            return ""
        heard = ", ".join(f"{count} over {family}" for family, count in sorted(self.heard.items()))
        answered = sorted({_family(pair.remote_candidate.host) for pair in self.connection._check_list
                           if pair.state == CandidatePair.State.SUCCEEDED})
        words = [f"heard from the phone {heard}" if heard else "heard nothing from the phone",
                 f"it answered over {' and '.join(answered)}" if answered else "it answered none of this computer's checks"]
        chosen = self.connection._nominated.get(1)
        if chosen is not None:
            words.append(f"through {_family(chosen.remote_candidate.host)} "
                         f"({chosen.local_candidate.type} to {chosen.remote_candidate.type})")
        return "; ".join(words)


async def _send_all(channel, data):
    """Send bytes on a data channel in pieces, waiting while it is backed up."""
    for start in range(0, len(data), CHUNK):
        while channel.readyState == "open" and channel.bufferedAmount > HIGH_WATER:
            await asyncio.sleep(0.01)
        if channel.readyState != "open":
            return False
        channel.send(data[start:start + CHUNK])
    return True


async def _join(channel, reader, writer, early=()):
    """Carry bytes both ways between a data channel and a TCP connection
    until either side ends."""
    for message in early:
        writer.write(message)

    @channel.on("message")
    def to_tcp(message):
        if isinstance(message, bytes) and not writer.is_closing():
            writer.write(message)

    @channel.on("close")
    def closed():
        if not writer.is_closing():
            writer.close()

    try:
        while True:
            data = await reader.read(CHUNK)
            if not data or not await _send_all(channel, data):
                break
    except (ConnectionError, OSError):
        pass
    finally:
        if not writer.is_closing():
            writer.close()
        if channel.readyState == "open":
            channel.close()


class TunnelServer:
    """The computer's end: answers a phone's offer, and joins each channel
    the phone opens to the link's port."""

    def __init__(self, port, stun=STUN, report=None, relay=None):
        self.port = port
        self.stun = stun
        self.relay = relay
        self._peers = set()
        # Told how each connection went, for the owner's log: a direct
        # connection that cannot be made is otherwise silent on this side.
        self._report = report or (lambda _what: None)

    async def answer(self, offer_sdp):
        """The answer to send back for a phone's offer."""
        if not isinstance(offer_sdp, str) or not 0 < len(offer_sdp) <= SDP_MAX:
            raise ValueError("not an offer")
        # Bounded: the oldest connection makes room for a new one.
        while len(self._peers) >= MAX_PEERS:
            await self._drop(next(iter(self._peers)))

        peer = RTCPeerConnection(configuration(self.stun, self.relay))
        self._peers.add(peer)

        @peer.on("datachannel")
        def opened(channel):
            if channel.label != "tcp":
                return   # the channel that only holds the connection open
            # Listened to from this very moment: a phone sends its first
            # bytes along with the channel itself, and they arrive before
            # the connection to the link's port has been made.
            early = []
            channel.on("message", lambda message: early.append(message) if isinstance(message, bytes) else None)
            asyncio.ensure_future(self._serve(channel, early))

        checks = None

        @peer.on("connectionstatechange")
        async def changed():
            if peer.connectionState in ("connected", "failed"):
                detail = checks.describe() if checks is not None else ""
                self._report(peer.connectionState + (f": {detail}" if detail else ""))
            if peer.connectionState in ("failed", "closed"):
                await self._drop(peer)

        await peer.setRemoteDescription(RTCSessionDescription(sdp=offer_sdp, type="offer"))
        checks = _Checks(peer)
        await peer.setLocalDescription(await peer.createAnswer())
        self._report(f"phone offers {_kinds(offer_sdp)}; this computer {_kinds(peer.localDescription.sdp)}; "
                     f"{_relation(offer_sdp, peer.localDescription.sdp)}")
        return peer.localDescription.sdp

    async def _serve(self, channel, early):
        try:
            # From an address of its own, so the link can tell the tunnel
            # from the USB cable, which also arrives from this machine.
            reader, writer = await asyncio.open_connection("127.0.0.1", self.port,
                                                           local_addr=(TUNNEL_SOURCE, 0))
        except OSError:
            channel.close()
            return
        channel.remove_all_listeners("message")
        if channel.readyState != "open":
            writer.close()
            return
        await _join(channel, reader, writer, early)

    async def _drop(self, peer):
        self._peers.discard(peer)
        try:
            await peer.close()
        except Exception:  # noqa: BLE001 - it is being thrown away
            pass

    async def close(self):
        for peer in list(self._peers):
            await self._drop(peer)

    @property
    def connected(self):
        return sum(1 for peer in self._peers if peer.connectionState == "connected" or peer.iceConnectionState in ("connected", "completed"))


class TunnelClient:
    """The phone's end, in Python: what the Android app does, for the checks
    (verify-link.py plays the phone with it). It listens on a local port and
    opens a channel for each connection made to it."""

    def __init__(self, stun=STUN):
        self.peer = RTCPeerConnection(configuration(stun))
        self._server = None
        self.port = 0
        # The first channel is made before the offer, so the offer describes
        # a connection that carries data channels at all.
        self._control = self.peer.createDataChannel("control")
        self._last_id = None

    async def offer(self):
        await self.peer.setLocalDescription(await self.peer.createOffer())
        return self.peer.localDescription.sdp

    async def accept(self, answer_sdp, timeout=20):
        await self.peer.setRemoteDescription(RTCSessionDescription(sdp=answer_sdp, type="answer"))
        opened = asyncio.Event()
        if self._control.readyState == "open":
            opened.set()
        self._control.on("open", opened.set)
        await asyncio.wait_for(opened.wait(), timeout)
        self._last_id = self._control.id
        self._server = await asyncio.start_server(self._accepted, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self.port

    async def _accepted(self, reader, writer):
        # Every connection gets a channel number never used before. Left to
        # itself, aiortc gives a closed channel's number out again as soon as
        # this side's half of the close is done, while the computer may still
        # be closing its half; the computer's aiortc then reads the new
        # channel's opening as a second opening of the old one, fails an
        # assertion in its receive loop and drops the whole connection. The
        # Android app's WebRTC waits for both halves before reusing a number;
        # this stand-in for it simply never reuses one. Numbers keep the
        # control channel's parity (one side uses odd, the other even).
        self._last_id += 2
        channel = self.peer.createDataChannel("tcp", id=self._last_id)
        opened = asyncio.Event()
        channel.on("open", opened.set)
        try:
            await asyncio.wait_for(opened.wait(), 15)
        except asyncio.TimeoutError:
            writer.close()
            return
        await _join(channel, reader, writer)

    async def close(self):
        if self._server is not None:
            self._server.close()
        await self.peer.close()
