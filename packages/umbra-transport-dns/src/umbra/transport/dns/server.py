"""DNS tunnel server — authoritative DNS server for the Umbra DNS transport.

Listens on UDP/TCP port 53 and handles the Umbra DNS tunnel protocol:
  - HELO queries → assign session tokens
  - Upstream data queries → decode and enqueue for the tunnel
  - Downstream poll queries → drain the downstream queue into TXT answers
  - FIN queries → clean up session

Usage:
    from umbra.transport.dns.server import DnsTunnelServer

    server = DnsTunnelServer(
        domain="tunnel.example.com",
        bind_host="0.0.0.0",
        bind_port=5053,
    )
    await server.start()

Requirements: dnspython >= 2.4
"""

from __future__ import annotations

import asyncio  # Required for compatibility with dnspython and UDP protocol classes.
import base64
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import anyio

else:
    anyio = None  # type: ignore

from dataclasses import dataclass, field
import os
import time
from typing import Any

import dns.exception
import dns.flags
import dns.message
import dns.name
import dns.rdata
import dns.rdataclass
import dns.rdataset
import dns.rdatatype
import dns.rrset
from umbra.common.logging import get_logger

log = get_logger(__name__)

_SESSION_TTL = 300  # seconds before idle session expires


def _b32enc(data: bytes) -> str:
    return base64.b32hexencode(data).decode().lower().rstrip("=")


def _b32dec(s: str) -> bytes:
    s = s.upper()
    pad = (8 - len(s) % 8) % 8
    return base64.b32hexdecode(s + "=" * pad)


def _txt_rrset(name: str, *strings: str) -> dns.rrset.RRset:
    """Build a TXT RRset with the given strings."""
    rname = dns.name.from_text(name)
    rrset = dns.rrset.RRset(rname, dns.rdataclass.IN, dns.rdatatype.TXT)
    for s in strings:
        [s.encode()]
        rdata = dns.rdata.from_text(dns.rdataclass.IN, dns.rdatatype.TXT, f'"{s}"')
        rrset.add(rdata, ttl=1)
    return rrset


@dataclass
class _Session:
    token: str
    created: float = field(default_factory=time.monotonic)
    last_active: float = field(default_factory=time.monotonic)
    upstream_queue: anyio.abc.ObjectSendStream[bytes] | None = None
    downstream_queue: anyio.abc.ObjectSendStream[bytes] | None = None
    # Use anyio streams for portability.
    # NOTE: asyncio.Queue is retained only for compatibility with dnspython event loop integration.
    upstream_buf: dict[int, dict[int, str]] = field(default_factory=dict)  # seq→{idx→label}

    def touch(self) -> None:
        self.last_active = time.monotonic()

    def expired(self) -> bool:
        return time.monotonic() - self.last_active > _SESSION_TTL


class DnsTunnelServer:
    """Authoritative DNS server for the Umbra DNS tunnel protocol.

    Handles hostname queries under ``domain`` and routes them
    to the tunnel protocol handler, placing reassembled frames
    into per-session upstream queues.

    Args:
        domain:     Authoritative domain (e.g. "tunnel.example.com").
        bind_host:  IP to bind UDP listener (default "0.0.0.0").
        bind_port:  UDP port to bind (default 5053; use 53 in production).
    """

    def __init__(
        self,
        domain: str,
        bind_host: str = "0.0.0.0",  # noqa: S104
        bind_port: int = 5053,
    ) -> None:
        self._domain = domain.rstrip(".") + "."
        self._bind_host = bind_host
        self._bind_port = bind_port
        self._sessions: dict[str, _Session] = {}
        self._server: asyncio.BaseTransport | None = None
        self._on_frame: Any = None  # callback(session_token, data)

    def set_frame_callback(self, cb: Any) -> None:  # noqa: ANN401
        """Register callback called with (session_token, data_bytes) on each upstream frame."""
        self._on_frame = cb

    async def put_downstream(self, session_token: str, data: bytes) -> None:
        """Queue data to be sent downstream to the client in the next poll response."""
        sess = self._sessions.get(session_token)
        if sess and sess.downstream_queue is not None:
            dq = sess.downstream_queue
            # Prefer asyncio.Queue handling if present
            if isinstance(dq, asyncio.Queue):
                await dq.put(data)
            elif hasattr(dq, "send"):
                await dq.send(data)
            else:
                # Unknown stream type; attempt best-effort put
                try:
                    await dq.put(data)  # type: ignore[attr-defined]
                except Exception:
                    log.warning("dns_server.downstream_put_failed", token=session_token)

    async def start(self) -> None:
        """Start the UDP DNS server."""
        loop = asyncio.get_event_loop()

        transport, _ = await loop.create_datagram_endpoint(
            lambda: _DnsUdpProtocol(self),
            local_addr=(self._bind_host, self._bind_port),
        )
        self._server = transport
        log.info(
            "dns_server.started",
            bind=f"{self._bind_host}:{self._bind_port}",
            domain=self._domain,
        )

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            self._server = None
        log.info("dns_server.stopped")

    # ─────────────────────────────────────────── Internal protocol logic ────

    def handle_query(self, wire: bytes) -> bytes:
        """Parse a DNS query wire packet and return a response wire packet."""
        try:
            request = dns.message.from_wire(wire)
        except dns.exception.DNSException:
            return b""

        response = dns.message.make_response(request)
        response.flags |= dns.flags.AA

        for q in request.question:
            qname = q.name.to_text(omit_final_dot=True).lower()
            self._route(qname, response)

        return response.to_wire()

    def _route(self, qname: str, response: dns.message.Message) -> None:
        """Route a query name to the appropriate tunnel protocol handler."""
        suffix = "." + self._domain.rstrip(".")
        if not qname.endswith(suffix) and qname != self._domain.rstrip("."):
            return

        # Strip the domain suffix to get the tunnel labels
        path = qname[: -len(suffix)] if qname.endswith(suffix) else ""
        labels = path.split(".")

        if not labels:
            return

        # Dispatch on last label (sub-zone)
        zone = labels[-1] if len(labels) >= 1 else ""

        if zone == "ctrl":
            self._handle_ctrl(labels[:-1], qname, response)
        elif zone == "up":
            self._handle_upstream(labels[:-1], qname, response)
        elif zone == "dn":
            self._handle_downstream(labels[:-1], qname, response)

    def _handle_ctrl(
        self,
        labels: list[str],
        qname: str,
        response: dns.message.Message,
    ) -> None:
        if not labels:
            return
        # labels[0] is the command; labels[1] is the argument (nonce or session)
        cmd = labels[0]

        if cmd == "helo" and len(labels) >= 2:
            # helo.<nonce>.ctrl.<domain>
            token = _b32enc(os.urandom(8))
            sess = _Session(token=token)
            self._sessions[token] = sess
            rrset = _txt_rrset(qname, f"session:{token}")
            response.answer.append(rrset)
            log.info("dns_server.session_new", token=token)

        elif cmd == "fin" and len(labels) >= 2:
            # fin.<session>.ctrl.<domain>
            token = labels[1]
            self._sessions.pop(token, None)
            rrset = _txt_rrset(qname, "ok")
            response.answer.append(rrset)
            log.info("dns_server.session_fin", token=token)

    def _handle_upstream(
        self,
        labels: list[str],
        qname: str,
        response: dns.message.Message,
    ) -> None:
        # <b32data>.<idx>-<total>.<msg_seq>.<session>.up.<domain>
        if len(labels) < 4:
            return
        b32data, idx_total_s, msg_seq_s, session_token = (
            labels[0],
            labels[1],
            labels[2],
            labels[3],
        )
        sess = self._sessions.get(session_token)
        if not sess:
            return
        sess.touch()

        # Parse idx and optional total: "idx-total" or legacy "idx"
        if "-" in idx_total_s:
            idx_s, total_s = idx_total_s.split("-", 1)
        else:
            idx_s, total_s = idx_total_s, ""

        try:
            frag_idx = int(idx_s)
            msg_seq = int(msg_seq_s)
            frag_total = int(total_s) if total_s else None
        except ValueError:
            return

        # Buffer fragment
        if msg_seq not in sess.upstream_buf:
            sess.upstream_buf[msg_seq] = {}
        sess.upstream_buf[msg_seq][frag_idx] = b32data

        # Reassemble when all expected fragments present
        frags = sess.upstream_buf[msg_seq]
        if frag_total is not None:
            # Protocol v2: reassemble when we have exactly frag_total fragments
            ready = len(frags) == frag_total and all(i in frags for i in range(frag_total))
        else:
            # Legacy: reassemble when contiguous from 0 (single-fragment only)
            ready = len(frags) == 1 and 0 in frags

        if ready:
            # Reassemble in fragment-index order
            indices = range(frag_total) if frag_total is not None else sorted(frags.keys())
            payload_parts = [_b32dec(frags[i]) for i in indices]
            payload = b"".join(payload_parts)
            del sess.upstream_buf[msg_seq]

            if self._on_frame:
                _task = asyncio.ensure_future(  # noqa: RUF006
                    self._dispatch_frame(session_token, payload)
                )

        response.answer.append(_txt_rrset(qname, "ok"))

    def _handle_downstream(
        self,
        labels: list[str],
        qname: str,
        response: dns.message.Message,
    ) -> None:
        # poll.<dn_seq>.<session>.dn.<domain>
        if len(labels) < 3:
            return
        session_token = labels[2]
        sess = self._sessions.get(session_token)
        if not sess:
            return
        sess.touch()

        # Drain up to 3 chunks from the downstream queue (TXT multi-answer)
        answers: list[str] = []
        for _ in range(3):
            dq = sess.downstream_queue
            if dq is None:
                break
            try:
                if isinstance(dq, asyncio.Queue):
                    data = dq.get_nowait()
                elif hasattr(dq, "receive_nowait"):
                    data = dq.receive_nowait()
                elif hasattr(dq, "get_nowait"):
                    data = dq.get_nowait()
                else:
                    break
                answers.append(f"data:{_b32enc(data)}")
            except asyncio.QueueEmpty:
                break
            except Exception:
                # Any other error from bridge/stream, stop draining for now
                break

        if answers:
            rrset = _txt_rrset(qname, *answers)
            response.answer.append(rrset)
        else:
            response.answer.append(_txt_rrset(qname, "ok"))

    async def _dispatch_frame(self, token: str, data: bytes) -> None:
        if self._on_frame:
            try:
                await self._on_frame(token, data)
            except Exception as exc:
                log.warning("dns_server.frame_dispatch_error", error=str(exc))


class _DnsUdpProtocol(asyncio.DatagramProtocol):
    """asyncio UDP protocol that passes packets to DnsTunnelServer."""

    def __init__(self, server: DnsTunnelServer) -> None:
        self._server = server
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self._transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            response = self._server.handle_query(data)
            if response and self._transport:
                self._transport.sendto(response, addr)
        except Exception as exc:
            log.warning("dns_server.udp_error", error=str(exc))

    def error_received(self, exc: Exception) -> None:
        log.warning("dns_server.socket_error", error=str(exc))
