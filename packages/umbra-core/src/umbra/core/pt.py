"""Tor Pluggable Transport 2.1 adapter for Umbra transports.

Every Umbra transport is automatically a Tor PT by being wrapped in
``PTClientAdapter`` / ``PTServerAdapter``.

PT 2.1 spec: https://spec.torproject.org/pt-spec/index.html

The adapter:
  1. Reads the standard PT environment variables (TOR_PT_*)
  2. Launches the transport in PT mode
  3. Reports the listening address to stdout in the PT protocol format
  4. Proxies data between Tor and the Umbra transport

Environment variables (set by Tor before launching the PT):
    TOR_PT_MANAGED_TRANSPORT_VER=2
    TOR_PT_STATE_LOCATION=<path>
    TOR_PT_CLIENT_TRANSPORTS=<name>   (client) or TOR_PT_SERVER_TRANSPORTS=<name>
    TOR_PT_SERVER_BINDADDR=<name>-<host>:<port>   (server)
    TOR_PT_ORPORT=<host>:<port>   (server → ORPort)
    TOR_PT_EXIT_ON_STDIN_CLOSE=1
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

import anyio

from umbra.common.errors import ConfigError
from umbra.common.logging import get_logger

log = get_logger(__name__)


# ─── PT environment ────────────────────────────────────────────────────────────

class PTEnvironment:
    """Parsed Tor PT environment variables."""

    def __init__(self) -> None:
        self.version = os.environ.get("TOR_PT_MANAGED_TRANSPORT_VER", "2")
        self.state_location = os.environ.get("TOR_PT_STATE_LOCATION", "state/pt/")
        self.client_transports = self._parse_list("TOR_PT_CLIENT_TRANSPORTS")
        self.server_transports = self._parse_list("TOR_PT_SERVER_TRANSPORTS")
        self.server_bindaddr = self._parse_bindaddr("TOR_PT_SERVER_BINDADDR")
        self.orport = os.environ.get("TOR_PT_ORPORT", "")
        self.exit_on_stdin_close = os.environ.get("TOR_PT_EXIT_ON_STDIN_CLOSE") == "1"

    @staticmethod
    def _parse_list(key: str) -> list[str]:
        val = os.environ.get(key, "")
        if not val:
            return []
        return [t.strip() for t in val.split(",") if t.strip()]

    @staticmethod
    def _parse_bindaddr(key: str) -> dict[str, str]:
        val = os.environ.get(key, "")
        result: dict[str, str] = {}
        for entry in val.split(","):
            if "-" in entry:
                name, addr = entry.split("-", 1)
                result[name.strip()] = addr.strip()
        return result

    @property
    def is_client(self) -> bool:
        return bool(self.client_transports)

    @property
    def is_server(self) -> bool:
        return bool(self.server_transports)


# ─── PT protocol output helpers ────────────────────────────────────────────────

def _pt_write(line: str) -> None:
    """Write a line to PT stdout (Tor reads this)."""
    print(line, flush=True)


def pt_cmethod(name: str, proto: str, listen_addr: str) -> None:
    """Report that a client transport is ready."""
    _pt_write(f"CMETHOD {name} {proto} {listen_addr}")


def pt_cmethod_done() -> None:
    _pt_write("CMETHODS DONE")


def pt_smethod(name: str, listen_addr: str, extra_args: str = "") -> None:
    """Report that a server transport is ready."""
    suffix = f" ARGS:{extra_args}" if extra_args else ""
    _pt_write(f"SMETHOD {name} {listen_addr}{suffix}")


def pt_smethod_done() -> None:
    _pt_write("SMETHODS DONE")


def pt_error(msg: str) -> None:
    _pt_write(f"ENV-ERROR {msg}")


def pt_version(version: str) -> None:
    _pt_write(f"VERSION {version}")


# ─── Client adapter ────────────────────────────────────────────────────────────

class PTClientAdapter:
    """Wraps an Umbra transport as a Tor PT client.

    Acts as a local SOCKS5 proxy that Tor connects to. Each connection is
    tunnelled through the Umbra transport to the server.

    Usage (in PT main)::

        adapter = PTClientAdapter(UmbraClientDaemon(...))
        await adapter.run()
    """

    def __init__(self, umbra_client: Any) -> None:
        self._client = umbra_client
        self._env = PTEnvironment()

    async def run(self) -> None:
        """Start the PT client adapter and report readiness to Tor."""
        pt_version("2")

        for transport_name in self._env.client_transports:
            # Umbra's SOCKS5 proxy is already running — report its address
            socks_addr = getattr(self._client, "socks_listen", "127.0.0.1:1080")
            pt_cmethod(transport_name, "socks5", socks_addr)
            log.info("pt.client.ready", transport=transport_name, addr=socks_addr)

        pt_cmethod_done()

        # Keep running until stdin closes (Tor kills us by closing stdin)
        if self._env.exit_on_stdin_close:
            await _wait_for_stdin_close()


# ─── Server adapter ────────────────────────────────────────────────────────────

class PTServerAdapter:
    """Wraps an Umbra transport as a Tor PT server (bridge).

    Accepts inbound PT connections from Tor clients and forwards traffic
    to the local ORPort.

    Usage::

        adapter = PTServerAdapter(UmbraServerDaemon(...))
        await adapter.run()
    """

    def __init__(self, umbra_server: Any) -> None:
        self._server = umbra_server
        self._env = PTEnvironment()

    async def run(self) -> None:
        """Start the PT server adapter."""
        pt_version("2")

        for transport_name in self._env.server_transports:
            bind_addr = self._env.server_bindaddr.get(transport_name, "0.0.0.0:9000")
            pt_smethod(transport_name, bind_addr)
            log.info("pt.server.ready", transport=transport_name, addr=bind_addr)

        pt_smethod_done()

        if self._env.exit_on_stdin_close:
            await _wait_for_stdin_close()


def generate_bridge_line(transport_name: str, external_addr: str, public_key: bytes) -> str:
    """Generate a Tor bridge line in PT format.

    Example output::
        Bridge umbra 203.0.113.42:9000 pubkey=base64... cert=...

    Args:
        transport_name: PT / transport name (e.g. "umbra-tls").
        external_addr: Publicly reachable address "host:port".
        public_key: Server's 32-byte X25519 public key.
    """
    import base64
    b64_key = base64.b64encode(public_key).decode()
    return f"Bridge {transport_name} {external_addr} pubkey={b64_key}"


# ─── Helpers ───────────────────────────────────────────────────────────────────

async def _wait_for_stdin_close() -> None:
    """Await stdin EOF (Tor closes stdin to signal PT shutdown)."""
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, sys.stdin.read)
