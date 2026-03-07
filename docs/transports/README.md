# Transport Overview

Umbra separates the **tunnel protocol** from the **transport layer**. Any transport
that can carry a bidirectional byte stream can be used underneath Noise IK encryption
and yamux multiplexing.

## Available Transports

| Transport ID | Package | Summary | Bypass Level |
|--------------|---------|---------|-------------|
| `raw-tcp` | `umbra-transport-raw` | Plain TCP | ❌ No evasion |
| `raw-tls` | `umbra-transport-raw` | TLS 1.3 + SNI spoof | ✅ Looks like HTTPS |
| `raw-ws` | `umbra-transport-raw` | WebSocket (`ws://`/`wss://`) | ✅ Looks like WebSocket |
| `webrtc` | `umbra-transport-webrtc` | WebRTC DataChannel + STUN/TURN | ✅ P2P, hard to block |
| `dns` | `umbra-transport-dns` | DNS over UDP (53) | ✅ Last resort |
| `whatsapp` | `umbra-transport-social` | WhatsApp messages via Baileys | ✅✅ Social media |
| `twitter` | `umbra-transport-social` | Twitter/X DMs via twikit | ✅✅ Social media |
| `messenger` | `umbra-transport-social` | Messenger — **stub, not yet implemented** | ✅✅ Social media |
| `instagram` | `umbra-transport-social` | Instagram DMs — **stub, not yet implemented** | ✅✅ Social media |

> **Note:** `messenger` and `instagram` are registered entry points but all
> methods raise `TransportError` immediately. They are placeholders for
> future implementation. Do not use them in production.

## Choosing a Transport

```
Is raw TCP/TLS available? ──yes──► Use raw-tls (fastest, recommended)
        │ no
        ▼
Is WebSocket available? ──yes──► Use raw-ws
        │ no
        ▼
Can you use WebRTC? ──yes──► Use webrtc (P2P, NAT traversal)
        │ no
        ▼
Is social media accessible? ──yes──► Use whatsapp / messenger
        │ no
        ▼
Only DNS works? ──yes──► Use dns (slowest, last resort)
```

## Transport Protocol Interface

All transports implement the `umbra.core.transport.Transport` protocol:

```python
class Transport(Protocol):
    async def connect(self, address: str, **kwargs) -> None: ...
    async def accept(self, **kwargs) -> 'Transport': ...
    async def send(self, data: bytes) -> None: ...
    async def recv(self, max_bytes: int = 65535) -> bytes: ...
    async def close(self) -> None: ...

    @property
    def transport_id(self) -> TransportId: ...
    @property
    def is_connected(self) -> bool: ...
```

> **Note:** The `stats: TransportStats` property is provided by `BaseTransport`
> (the convenience ABC), not by the structural `Transport` Protocol. Subclass
> `BaseTransport` instead of implementing the Protocol directly to get `stats`
> tracking, `_ensure_connected()`, and other helpers automatically.

## Transport Discovery

Transports are discovered via Python entry points in the `umbra.transports` group.
To register a custom transport, add an entry point to your `pyproject.toml`:

```toml
[project.entry-points."umbra.transports"]
my-custom = "mypackage.transport:MyTransport"
```

Then register it with the Umbra registry:

```python
from umbra.core.registry import get_registry

registry = get_registry()
registry.register("my-custom", MyTransport)
```

## Per-Transport Documentation

- [TCP](tcp.md) — Raw TCP
- [TLS](tls.md) — TLS 1.3 with SNI spoofing
- [WebSocket](websocket.md) — WebSocket tunnel
- [WebRTC](webrtc.md) — WebRTC data channel
- [DNS](dns.md) — DNS tunneling
- [WhatsApp](whatsapp.md) — WhatsApp-based covert channel
- [Twitter/X](twitter.md) — Twitter DM-based covert channel
