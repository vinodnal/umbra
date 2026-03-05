"""DNS tunneling transport — full implementation.

Tunnels data through DNS TXT queries to a custom authoritative server.
This is the last-resort transport when all other methods are blocked.

Data flow (upstream, client → server):
  1. Fragment payload into \u226435-byte chunks, base32hex-encode each
  2. For each fragment send TXT query:
     <b32data>.<frag_idx>.<msg_seq>.<session>.up.<domain>
  3. Server ACKs in answer; last-fragment response may carry downstream data

Data flow (downstream, server → client):
  1. Client polls with: poll.<dn_seq>.<session>.dn.<domain> (every ~200 ms)
  2. Server answers with TXT records: data:<b32data>
  3. Client decodes and enqueues received bytes

Session lifecycle:
  HELO: helo.<nonce>.ctrl.<domain>  → TXT "session:<token>"
  UP:   <b32>.<idx>.<seq>.<session>.up.<domain>  → TXT "ok"
  DN:   poll.<seq>.<session>.dn.<domain>  → TXT "data:<b32>"*
  FIN:  fin.<session>.ctrl.<domain>  → (ignored)

Requirements: dnspython >= 2.4
"""

from __future__ import annotations

import asyncio
import base64
import os
from typing import Any

import dns.exception  # type: ignore[import-untyped]
import dns.flags  # type: ignore[import-untyped]
import dns.message  # type: ignore[import-untyped]
import dns.query  # type: ignore[import-untyped]
import dns.rdatatype  # type: ignore[import-untyped]

from umbra.common.errors import ProtocolError, TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("dns")
_CHUNK_BYTES = 35   # 35 raw bytes → 56 base32hex chars ≤ 63 (DNS label limit)


# ──────────────────────────────────────────────────────────────── Encoding helpers ──

def _b32enc(data: bytes) -> str:
    """Encode bytes as base32hex (lowercase, no padding)."""
    return base64.b32hexencode(data).decode().lower().rstrip("=")


def _b32dec(s: str) -> bytes:
    """Decode base32hex string (case-insensitive, auto-pad)."""
    s = s.upper()
    pad = (8 - len(s) % 8) % 8
    return base64.b32hexdecode(s + "=" * pad)


def _fragment(data: bytes) -> list[str]:
    """Split data into base32hex-encoded DNS label chunks (≤63 chars each)."""
    chunks: list[str] = []
    for i in range(0, len(data), _CHUNK_BYTES):
        enc = _b32enc(data[i : i + _CHUNK_BYTES])
        assert len(enc) <= 63
        chunks.append(enc)
    return chunks or ["0"]


# ──────────────────────────────────────────────────────────────── Transport class ──

class DnsTransport(BaseTransport):
    """DNS tunnel transport.

    Sends data upstream as base32hex-encoded DNS TXT queries;
    receives data downstream via periodic poll queries.

    The Umbra server must be running as an authoritative DNS server
    for ``domain`` and accessible at ``resolver``.

    Args:
        domain:        Base domain authoritative on the Umbra DNS server.
                       E.g. ``"tunnel.example.com"``
        resolver:      ``host[:port]`` of the Umbra DNS server (port 53 default).
                       Queries go directly here, bypassing the OS resolver.
        poll_interval: Milliseconds between downstream poll queries (default 200).
        max_label_wait: Seconds to wait for each individual DNS response.
    """

    def __init__(
        self,
        domain: str = "",
        resolver: str = "127.0.0.1",
        poll_interval: int = 200,
        max_label_wait: float = 5.0,
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._domain = domain.rstrip(".")
        _host, _, _port = resolver.partition(":")
        self._resolver_ip = _host
        self._resolver_port = int(_port) if _port else 53
        self._poll_interval = poll_interval / 1000.0
        self._max_wait = max_label_wait
        self._session: str = ""
        self._upstream_seq: int = 0
        self._downstream_seq: int = 0
        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._poll_task: asyncio.Task[None] | None = None

    # ────────────────────────────── Transport interface ──────────────────────────────

    async def connect(self, address: str, **kwargs: object) -> None:
        """Establish a DNS tunnel session with the Umbra DNS server.

        Args:
            address: Ignored (server config comes from constructor).
        """
        if not self._domain:
            raise TransportError(
                "DnsTransport: 'domain' must be set. "
                "Example: domain='tunnel.example.com'"
            )

        log.info("dns.connecting", resolver=self._resolver_ip, domain=self._domain)
        self._session = await self._helo()
        self._on_connected()

        # Start background downstream poll
        loop = asyncio.get_event_loop()
        self._poll_task = loop.create_task(
            self._poll_loop(), name="dns-downstream-poll"
        )
        log.info("dns.connected", session=self._session)

    async def send(self, data: bytes) -> None:
        """Send bytes upstream as a sequence of DNS TXT queries."""
        self._ensure_connected()
        if not data:
            return

        self._upstream_seq += 1
        seq = self._upstream_seq
        labels = _fragment(data)
        total = len(labels)

        for idx, label in enumerate(labels):
            last = idx == total - 1
            # query: {b32}.{idx}-{total}.{seq}.{session}.up.{domain}
            qname = f"{label}.{idx}-{total}.{seq}.{self._session}.up.{self._domain}"
            try:
                resp = await asyncio.wait_for(
                    self._query(qname, dns.rdatatype.TXT), timeout=self._max_wait
                )
                if last and resp and resp.answer:
                    await self._ingest_txt_answers(resp)
            except TimeoutError:
                log.warning("dns.upstream_timeout", qname=qname)
            except dns.exception.DNSException as exc:
                raise TransportError(f"DNS upstream query failed: {exc}") from exc

        self._record_sent(len(data))
        log.debug("dns.sent", bytes=len(data), seq=seq, fragments=len(labels))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Return next downstream data chunk (blocks until data arrives)."""
        self._ensure_connected()
        try:
            data = await asyncio.wait_for(self._recv_queue.get(), timeout=300.0)
        except TimeoutError as exc:
            raise TransportDisconnectedError("DNS recv timed out (5 min idle)") from exc
        return data

    async def close(self) -> None:
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        self._poll_task = None

        if self.is_connected and self._session:
            try:
                qname = f"fin.{self._session}.ctrl.{self._domain}"
                await asyncio.wait_for(
                    self._query(qname, dns.rdatatype.TXT), timeout=2.0
                )
            except Exception:
                pass

        await super().close()
        log.debug("dns.closed")

    # ────────────────────────────────── Internal helpers ──────────────────────────────────

    async def _helo(self) -> str:
        """Send HELO control query to receive a session token."""
        nonce = _b32enc(os.urandom(6))
        qname = f"helo.{nonce}.ctrl.{self._domain}"
        try:
            resp = await asyncio.wait_for(
                self._query(qname, dns.rdatatype.TXT), timeout=self._max_wait
            )
        except TimeoutError as exc:
            raise TransportError(
                f"DNS HELO timed out — is the server at {self._resolver_ip}:{self._resolver_port} reachable "
                f"and authoritative for {self._domain}?"
            ) from exc
        except dns.exception.DNSException as exc:
            raise TransportError(f"DNS HELO failed: {exc}") from exc

        for rrset in resp.answer:
            for rr in rrset:
                txt = b"".join(rr.strings).decode(errors="replace")
                if txt.startswith("session:"):
                    return txt.split(":", 1)[1].strip()

        raise ProtocolError(
            "DNS server did not return a session token. "
            "Ensure the Umbra DNS server is authoritative for the domain."
        )

    async def _poll_loop(self) -> None:
        """Background task: periodically poll for downstream data."""
        while self.is_connected:
            await asyncio.sleep(self._poll_interval)
            if not self.is_connected:
                return
            try:
                qname = f"poll.{self._downstream_seq}.{self._session}.dn.{self._domain}"
                resp = await asyncio.wait_for(
                    self._query(qname, dns.rdatatype.TXT), timeout=self._max_wait
                )
                if resp and resp.answer:
                    await self._ingest_txt_answers(resp)
            except asyncio.CancelledError:
                return
            except Exception as exc:
                log.warning("dns.poll_error", error=str(exc))

    async def _ingest_txt_answers(self, resp: dns.message.Message) -> None:  # type: ignore[name-defined]
        """Parse TXT answer records and enqueue downstream data."""
        for rrset in resp.answer:
            if rrset.rdtype != dns.rdatatype.TXT:
                continue
            for rr in rrset:
                raw = b"".join(rr.strings).decode(errors="replace").strip()
                if not raw or raw in ("ok", "ack") or raw.startswith("session:"):
                    continue
                if raw.startswith("data:"):
                    try:
                        payload = _b32dec(raw[5:])
                        if payload:
                            self._record_received(len(payload))
                            await self._recv_queue.put(payload)
                            self._downstream_seq += 1
                    except Exception as exc:
                        log.warning("dns.decode_error", raw=raw[:20], error=str(exc))

    async def _query(
        self,
        qname: str,
        rdtype: int = dns.rdatatype.TXT,  # type: ignore[name-defined]
    ) -> dns.message.Message:  # type: ignore[name-defined]
        """Send a single DNS query directly to the configured resolver."""
        request = dns.message.make_query(qname, rdtype)
        request.flags |= dns.flags.RD  # type: ignore[attr-defined]

        loop = asyncio.get_event_loop()
        resp: dns.message.Message = await loop.run_in_executor(
            None,
            lambda: dns.query.udp(
                request,
                self._resolver_ip,
                port=self._resolver_port,
                timeout=self._max_wait,
            ),
        )
        return resp
