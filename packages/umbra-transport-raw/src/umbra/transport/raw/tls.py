"""TLS transport with SNI spoofing and ALPN for domain fronting.

Address format:  "host:port"  (e.g. "cdn.cloudflare.com:443")

Optional kwargs to connect():
    sni (str):           Override the TLS SNI hostname (domain fronting).
    alpn (list[str]):    ALPN protocols (default: ["h2", "http/1.1"]).
    ca_cert (str):       Path to CA cert file (PEM). Uses system store if None.
    verify (bool):       Verify server certificate (default: True).
"""

from __future__ import annotations

import contextlib
import ssl

import anyio
import anyio.abc

from umbra.common.config import RawTlsConfig
from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

from .tcp import _parse_address

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("raw-tls")


class TlsTransport(BaseTransport):
    """TLS 1.3 transport with SNI hostname spoofing support.

    This is the recommended baseline transport for Umbra. TLS blends in with
    normal HTTPS traffic; SNI spoofing allows domain fronting through CDNs.
    """

    config_model = RawTlsConfig

    def __init__(self) -> None:
        super().__init__(_TRANSPORT_ID)
        self._stream: anyio.abc.ByteStream | None = None

    async def connect(  # type: ignore[override]
        self,
        address: str,
        *,
        sni: str | None = None,
        alpn: list[str] | None = None,
        ca_cert: str | None = None,
        verify: bool = True,
        **kwargs: object,
    ) -> None:
        """Connect to ``host:port`` over TLS.

        Args:
            address: "host:port".
            sni: Override SNI hostname (domain fronting). Defaults to ``host``.
            alpn: ALPN protocols. Defaults to ["h2", "http/1.1"].
            ca_cert: Path to PEM CA bundle. None → system default.
            verify: Enable certificate verification.
        """
        host, port_str = _parse_address(address)
        port = int(port_str)
        server_hostname = sni or host

        ctx = _build_ssl_context(
            is_client=True,
            verify=verify,
            ca_cert=ca_cert,
            alpn=alpn or ["h2", "http/1.1"],
        )

        log.debug("tls.connecting", host=host, port=port, sni=server_hostname)
        try:
            tcp = await anyio.connect_tcp(
                host,
                port,
                tls=True,
                ssl_context=ctx,
                tls_standard_compatible=True,
                tls_hostname=server_hostname,
            )
            self._stream = tcp
        except ssl.SSLError as exc:
            raise TransportError(f"TLS handshake to {address!r} failed: {exc}") from exc
        except OSError as exc:
            raise TransportError(f"TLS connect to {address!r} failed: {exc}") from exc

        self._on_connected()
        log.info("tls.connected", host=host, port=port, sni=server_hostname)

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        assert self._stream is not None
        log.trace("tls.send", data_len=len(data))
        try:
            await self._stream.send(data)
        except anyio.ClosedResourceError as exc:
            self._on_disconnected()
            raise TransportDisconnectedError("TLS connection closed during send") from exc
        self._record_sent(len(data))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        assert self._stream is not None
        try:
            data = await self._stream.receive(max_bytes=max_bytes)
        except (anyio.ClosedResourceError, anyio.EndOfStream):
            self._on_disconnected()
            return b""
        self._record_received(len(data))
        log.trace("tls.recv", data_len=len(data))
        return data

    async def close(self) -> None:
        if self._stream is not None:
            with contextlib.suppress(Exception):
                await self._stream.aclose()
            self._stream = None
        await super().close()
        log.debug("tls.closed")


def _build_ssl_context(
    *,
    is_client: bool,
    verify: bool,
    ca_cert: str | None,
    alpn: list[str],
) -> ssl.SSLContext:
    """Build an SSL context for client or server use."""
    if is_client:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        if not verify:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        if ca_cert:
            ctx.load_verify_locations(ca_cert)
    else:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)

    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    if alpn:
        ctx.set_alpn_protocols(alpn)
    return ctx
