"""Agents in different processes, talking over HTTP.

In the demo every agent lives in one process and Network.send is a function
call. Here each person's agent can run on its own machine instead. The sending
side still runs its own gate before anything leaves, and the receiving side
runs its agent and its own gate on the reply, exactly as in one process
(Network.send and Network.receive). The only new thing is the wire between them.

Every request and reply is an envelope signed with HMAC-SHA256 by the agent
that sent it, using that agent's key from the team's keyring. The receiver
refuses anything unsigned, signed with the wrong key, more than a minute old,
or seen before, and checks the request against the protocol again, because
nothing that comes over the network is trusted.

A shared keyring means the receiver holds the sender's key too, so it could in
principle forge that sender's messages to others. Per-agent public keys would
close that (Ed25519), but the standard library doesn't have them yet.

A process drives its Network from one thread. A request that arrives while that
thread is waiting on its own send (Omar's agent telling Nina's about a
collision, say) is handled in the gap, the same way a nested send is handled
in one process.

    host = AgentHost(net, keyring, port=8401)   # serves the agents in this process
    net.transport = HTTPTransport({"omar": "http://10.0.0.5:8401"}, keyring)
    net.add_remote("omar", "Omar")

Standard library only. Not part of the browser bundle (no sockets there).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import protocol
from .network import Unreachable, _label

MAX_AGE = 60          # seconds an envelope stays valid
MAX_BYTES = 1 << 20   # biggest request or reply accepted, before any parsing


def _canonical(fields: dict) -> bytes:
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def seal(fields: dict, key: bytes) -> dict:
    """An envelope: the fields, when and a one-time nonce, and a signature over all of it."""
    fields = {**fields, "at": time.time(), "nonce": secrets.token_hex(12)}
    return {**fields, "sig": hmac.new(key, _canonical(fields), hashlib.sha256).hexdigest()}


class Seen:
    """Nonces from the last MAX_AGE seconds, so a captured envelope can't be sent a second time."""

    def __init__(self):
        self._at: dict[str, float] = {}
        self._lock = threading.Lock()

    def first_time(self, nonce: str, now: float) -> bool:
        with self._lock:
            for old in [n for n, at in self._at.items() if now - at > 2 * MAX_AGE]:
                del self._at[old]
            if nonce in self._at:
                return False
            self._at[nonce] = now
            return True


def opened(envelope, keyring: dict, signer: str, seen: Seen | None = None) -> dict:
    """The fields of an envelope `signer` sealed. Raises protocol.Invalid for anything else."""
    if not isinstance(envelope, dict) or not isinstance(envelope.get("sig"), str):
        raise protocol.Invalid("not a signed envelope")
    key = keyring.get(signer)
    if key is None:
        raise protocol.Invalid("unknown sender")
    fields = {k: v for k, v in envelope.items() if k != "sig"}
    expected = hmac.new(key, _canonical(fields), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, envelope["sig"]):
        raise protocol.Invalid("bad signature")
    now = time.time()
    if not isinstance(fields.get("at"), (int, float)) or abs(now - fields["at"]) > MAX_AGE:
        raise protocol.Invalid("too old")
    if seen is not None and not seen.first_time(str(fields.get("nonce")), now):
        raise protocol.Invalid("seen before")
    return fields


class HTTPTransport:
    """Sends requests for remote agents to the process that hosts them, at peers[agent id]."""

    def __init__(self, peers: dict[str, str], keyring: dict, timeout: float = 10.0):
        self.peers = dict(peers)
        self.keyring = keyring
        self.timeout = timeout

    def deliver(self, net, frm: str, to: str, kind: str, body: dict):
        url = self.peers.get(to)
        if url is None:
            raise Unreachable(f"no address for {to}")
        envelope = seal({"frm": frm, "to": to, "kind": kind, "body": body, "t": net.t}, self.keyring[frm])
        request = urllib.request.Request(url.rstrip("/") + "/message", data=_canonical(envelope),
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(MAX_BYTES + 1)
        except (urllib.error.URLError, OSError) as e:
            raise Unreachable(type(e).__name__) from None
        if len(raw) > MAX_BYTES:
            raise protocol.Invalid("reply too large")
        try:
            sealed = json.loads(raw)
        except ValueError:
            raise protocol.Invalid("reply isn't JSON") from None
        fields = opened(sealed, self.keyring, to)  # signed by the agent we asked, not just anyone
        if (fields.get("frm"), fields.get("to"), fields.get("kind")) != (to, frm, kind):
            raise protocol.Invalid("reply to a different request")
        if not isinstance(fields.get("reply"), dict):
            raise protocol.Invalid("reply missing")
        return fields["reply"], bool(fields.get("delivered"))


class AgentHost:
    """Serves the agents in one Network over HTTP: POST /message with a signed envelope."""

    def __init__(self, net, keyring: dict, host: str = "127.0.0.1", port: int = 0):
        self.net = net
        self.keyring = keyring
        self.seen = Seen()
        self.lock = threading.Lock()  # one request at a time through the Network, which isn't thread-safe
        host_self = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                status, payload = host_self.handle(self.path, self.headers.get("Content-Length"), self.rfile)
                data = _canonical(payload)
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass  # the Network's own record is the log

        self.server = ThreadingHTTPServer((host, port), Handler)
        self.url = f"http://{host}:{self.server.server_address[1]}"
        self._thread = None

    def start(self) -> "AgentHost":
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def handle(self, path: str, length, stream) -> tuple[int, dict]:
        if path != "/message":
            return 404, {"error": "not found"}
        try:
            size = int(length or 0)
        except ValueError:
            return 400, {"error": "bad length"}
        if not 0 < size <= MAX_BYTES:
            return 413, {"error": "too large"}
        try:
            envelope = json.loads(stream.read(size))
            frm = envelope.get("frm") if isinstance(envelope, dict) else None
            fields = opened(envelope, self.keyring, frm, self.seen)
            to, kind, body = fields.get("to"), fields.get("kind"), fields.get("body")
            if to not in self.net.agents:
                raise protocol.Invalid("that agent isn't hosted here")
            if not isinstance(body, dict):
                raise protocol.Invalid("body must be an object")
            protocol.check_request(kind, body)
        except (ValueError, protocol.Invalid) as e:
            return 400, {"error": str(e)}
        with self.lock:
            if frm not in self.net.agents and frm not in self.net.remote:
                self.net.add_remote(frm, frm.capitalize())
            if isinstance(fields.get("t"), int) and fields["t"] > self.net.t:
                self.net.advance_to(fields["t"])  # story time follows the sender, so sleep and wake line up
            self.net.record("msg", sender=frm, to=to, kind=kind, label=_label(kind, body),
                            files=[f["path"] for f in body.get("shared", []) if isinstance(f, dict)])
            reply, delivered = self.net.receive(frm, to, kind, body)
        return 200, seal({"frm": to, "to": frm, "kind": kind, "reply": reply, "delivered": delivered},
                         self.keyring[to])


def keyring_for(ids) -> dict[str, bytes]:
    """A fresh key for each agent id. Share it with the team once, out of band, like any secret."""
    return {pid: secrets.token_bytes(32) for pid in ids}
