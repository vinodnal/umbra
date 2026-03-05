"""DNS transport config — re-exports DnsConfig from umbra.common.config.

Can be imported directly by the DNS transport or the authoritative server::

    from umbra.transport.dns.config import DnsConfig, DnsServerConfig
"""

from __future__ import annotations

from pydantic import Field

from umbra.common.config import BaseTransportConfig


class DnsConfig(BaseTransportConfig):
    """Configuration for the DNS tunneling client transport."""

    domain: str = ""
    """Apex domain delegated to the tunnel server.
    Example: ``"t.example.com"``
    """

    resolver: str = "8.8.8.8"
    """IP of the DNS resolver (upstream) for sending TXT queries.
    Should *not* be the system resolver — use an external one to bypass
    any local DNS-based blocking.
    """

    port: int = 53
    """UDP port of the resolver.  Use 5053 for non-root deployments."""

    poll_interval: float = 0.2
    """Downstream poll interval in seconds (default 200 ms)."""

    connect_timeout: float = 10.0
    """Seconds to wait for a successful HELO before giving up."""

    session_timeout: float = 300.0
    """Seconds before an idle recv() times out."""

    max_retries: int = 3
    """Number of UDP retransmissions per query before giving up."""


class DnsServerConfig(BaseTransportConfig):
    """Configuration for the authoritative DNS tunnel server."""

    domain: str = ""
    """Apex domain this server is authoritative for."""

    listen: str = "0.0.0.0:5053"
    """UDP bind address for the authoritative DNS server.
    Use ``0.0.0.0:53`` in production (requires CAP_NET_BIND_SERVICE or root).
    """

    max_sessions: int = 256
    """Maximum simultaneous DNS tunnel sessions."""

    session_ttl: float = 300.0
    """Seconds of inactivity before a session is cleaned up."""

    downstream_ttl: int = 0
    """TTL on DNS answers (0 = no-cache)."""


__all__ = ["DnsConfig", "DnsServerConfig"]
