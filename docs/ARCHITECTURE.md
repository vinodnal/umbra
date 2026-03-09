# Umbra — Architecture & Design Guide

> **Version:** 0.1.0-alpha
> **Last Updated:** March 6, 2026
> **Status:** Pre-implementation

---

## Table of Contents

> **Quick reference:** [`docs/design-diagram.md`](design-diagram.md) — single-page Mermaid diagram of the full system.

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Architecture Overview](#3-architecture-overview)
4. [Data Flow & Protocol Stack](#4-data-flow--protocol-stack)
5. [Sub-Packages](#5-sub-packages)
6. [Core Protocol Design](#6-core-protocol-design)
7. [Transport Layer](#7-transport-layer)
8. [Client Architecture](#8-client-architecture)
9. [Server Architecture](#9-server-architecture)
10. [Tor Pluggable Transport Integration](#10-tor-pluggable-transport-integration)
11. [Security Model](#11-security-model)
12. [Configuration System](#12-configuration-system)
13. [Management Interfaces](#13-management-interfaces)
14. [Docker & Deployment](#14-docker--deployment)
15. [CI/CD Pipeline](#15-cicd-pipeline)
16. [Testing Strategy](#16-testing-strategy)
17. [Technology Stack](#17-technology-stack)
18. [Transport-Specific Details](#18-transport-specific-details)
19. [Traffic Analysis Resistance](#19-traffic-analysis-resistance)
20. [Legal & Ethical Considerations](#20-legal--ethical-considerations)
21. [Glossary](#21-glossary)

---

## 1. Project Overview

**Umbra** (Latin for "shadow") is a modular tunneling system that routes arbitrary TCP/UDP traffic through unconventional transport layers — including social media platforms (WhatsApp, Facebook Messenger, Instagram), WebRTC data channels, DNS queries, and traditional TCP/TLS connections — to bypass internet restrictions on censored networks.

### Core Philosophy

- **Transport agnosticism:** The tunnel protocol is constant; only the transport changes. A user's traffic looks identical whether it travels over WhatsApp messages or a TLS connection.
- **Pluggable architecture:** New transports can be added as independent packages without modifying core code, using Python's entry point system.
- **Tor interoperability:** Every Umbra transport implements the Tor Pluggable Transport 2.1 specification, making them usable directly with Tor for maximum anonymity.
- **Defense in depth:** End-to-end encryption (Noise Protocol IK) is independent of any platform's encryption. Even if a social media account is compromised, tunnel contents remain secret.
- **Operational simplicity:** One config file (`umbra.toml`), one CLI tool, Docker Compose deployment.

### What Umbra Is NOT

- **Not a VPN:** Umbra is a SOCKS5/HTTP proxy tunnel, not a full network-layer VPN (though TUN device support is planned).
- **Not anonymous by itself:** Umbra provides censorship circumvention, not anonymity. For anonymity, use Umbra as a Tor pluggable transport.
- **Not a production social media API client:** The social media transports reverse-engineer platform protocols and may break when platforms update. They are inherently fragile.

---

## 2. Problem Statement

### The Censorship Landscape

Internet censorship operates at multiple layers:

| Layer | Technique | Example |
|-------|-----------|---------|
| **DNS** | DNS poisoning, blocking resolvers | China (GFW), Iran |
| **IP** | Blacklisting IP ranges | Blocking Tor relay IPs |
| **Protocol** | Deep Packet Inspection (DPI) | Detecting and blocking OpenVPN, Tor, Shadowsocks handshakes |
| **SNI** | TLS SNI inspection | Blocking specific domains at the TLS handshake level |
| **Application** | App store removal, device-level restrictions | Corporate MDM, school networks, some national firewalls |

### Why Social Media Transports?

Traditional circumvention tools (Tor, Shadowsocks, V2Ray) can be detected and blocked by DPI. Social media platforms, however, present unique advantages:

1. **Collateral damage:** Blocking WhatsApp (2B+ users) or Facebook has massive political and economic costs. Censors are reluctant to block them entirely.
2. **Encrypted by default:** WhatsApp uses Signal Protocol (E2EE), making content inspection impossible for the censor.
3. **Indistinguishable traffic:** Tunnel traffic mixed with legitimate social media usage looks identical on the wire.
4. **Always available:** If users can chat on WhatsApp, they can tunnel through it.

### Limitations

- **Bandwidth:** Social media transports are low-bandwidth (10 kbps – 1 Mbps depending on method).
- **Latency:** Message-based transports add 500ms–5s of latency.
- **Reliability:** Platforms aggressively detect automation and ban accounts.
- **Terms of Service:** Using platforms as data transports violates their ToS.

Umbra is designed for scenarios where **any internet access is better than no access** — not for streaming video over WhatsApp messages.

---

## 3. Architecture Overview

### High-Level Topology

```
                        ┌─────────────────────────────────────┐
                        │          CENSORED NETWORK           │
                        │                                     │
 ┌──────────┐    ┌──────┴───────┐    ┌──────────────────┐     │
 │ User App │───▶│ Umbra Client │───▶│ Social Media /   │     │
 │ (Browser)│    │ (SOCKS5      │    │ Covert Transport │     │
 └──────────┘    │  Proxy)      │    └────────┬─────────┘     │
                 └──────────────┘             │               │
                        │                     │               │
                        └─────────────────────┼───────────────┘
                                              │
                          ════════════════════════════════════
                              INTERNET / PLATFORM SERVERS
                          ════════════════════════════════════
                                              │
                        ┌─────────────────────┼───────────────┐
                        │      FREE NETWORK   │               │
                        │                     │               │
                        │    ┌────────────────▼──────────┐    │
                        │    │     Umbra Server           │    │
                        │    │     (Relay/Bridge)         │    │
                        │    └────────────┬───────────────┘    │
                        │                 │                    │
                        │    ┌────────────▼───────────────┐    │
                        │    │   Destination Internet     │    │
                        │    │   (websites, services)     │    │
                        │    └────────────────────────────┘    │
                        └──────────────────────────────────────┘
```

### Component Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      UMBRA CLIENT                           │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │ SOCKS5 Proxy │  │ HTTP Proxy   │  │ PT Client Mode   │  │
│  │ :1080        │  │ :8080        │  │ (Tor IPC)        │  │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────────┘  │
│         └──────────────────┼─────────────────┘              │
│                            ▼                                │
│  ┌─────────────────────────────────────────────────────┐    │
│  │              TUNNEL ORCHESTRATOR                     │    │
│  │  ┌─────────┐  ┌──────────┐  ┌───────────────────┐  │    │
│  │  │ Noise   │  │ Yamux    │  │ Frame Encoder     │  │    │
│  │  │ Crypto  │  │ Mux/     │  │ (msgpack +        │  │    │
│  │  │ (IK)    │  │ Demux    │  │  padding)         │  │    │
│  │  └────┬────┘  └────┬─────┘  └────────┬──────────┘  │    │
│  │       └─────────────┼────────────────┘              │    │
│  └─────────────────────┼───────────────────────────────┘    │
│                        ▼                                    │
│  ┌─────────────────────────────────────────────────────┐    │
│  │           TRANSPORT REGISTRY                        │    │
│  │  ┌────────┐ ┌─────────┐ ┌────────┐ ┌───────────┐   │    │
│  │  │Raw TCP │ │WhatsApp │ │WebRTC  │ │  DNS      │   │    │
│  │  │Raw TLS │ │Messenger│ │DataCh. │ │  Tunnel   │   │    │
│  │  │WebSock │ │Instagram│ │        │ │           │   │    │
│  │  └────────┘ └─────────┘ └────────┘ └───────────┘   │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

### Service Architecture (Deployment View)

```
┌──────────────────────────────────────────────────────────────┐
│                    Docker Compose Stack                       │
│                                                              │
│  ┌────────────────────────────┐  ┌─────────────────────────┐ │
│  │ server (Python)            │  │ umbra-web               │ │
│  │ tunnel :9000               │  │ (Next.js + Nginx) :3000 │ │
│  │ REST API :8081 (embedded)  │  └─────────────────────────┘ │
│  │ metrics  :9100             │                              │
│  └──────────────┬─────────────┘                              │
│                 ▼                                            │
│  ┌──────────────────────────┐  ┌────────────────────────┐    │
│  │ Prometheus               │  │ Grafana                │    │
│  │ :9090                    │  │ :3001                   │    │
│  └──────────────────────────┘  └────────────────────────┘    │
│                                                              │
│  Network: umbra-net (bridge)                                 │
│  Volumes: umbra-keys, umbra-state, umbra-config              │
└──────────────────────────────────────────────────────────────┘
```

---

## 4. Data Flow & Protocol Stack

### Protocol Stack (Bottom to Top)

```
┌─────────────────────────────────────┐
│  Layer 4: Application Data          │  ← Raw TCP/UDP from user apps
├─────────────────────────────────────┤
│  Layer 3: SOCKS5/HTTP Proxy         │  ← Connection metadata (dest host:port)
├─────────────────────────────────────┤
│  Layer 2: Yamux Multiplexing        │  ← Stream IDs, flow control, keepalive
├─────────────────────────────────────┤
│  Layer 1: Noise IK Encryption       │  ← E2EE, forward secrecy, auth
├─────────────────────────────────────┤
│  Layer 0: Transport Framing         │  ← Length-prefix + padding + msgpack
├─────────────────────────────────────┤
│  Transport: WhatsApp/TCP/WebRTC/DNS │  ← Platform-specific encoding & delivery
└─────────────────────────────────────┘
```

### Detailed Data Flow (Client → Server)

```
1. Browser sends HTTP request to SOCKS5 proxy at 127.0.0.1:1080
   │
2. SOCKS5 proxy receives: CONNECT example.com:443
   │
3. Tunnel Orchestrator opens a new yamux stream (stream_id=7)
   │  Sends stream header: {type: CONNECT, host: "example.com", port: 443}
   │
4. Yamux frames the data:
   │  ┌──────────────────────────────────────┐
   │  │ ver(1) │ type(1) │ flags(2) │        │
   │  │ stream_id(4)     │ length(4)│ DATA   │
   │  └──────────────────────────────────────┘
   │
5. Noise IK encrypts the yamux frame:
   │  ┌──────────────────────────────────────┐
   │  │ nonce(8) │ encrypted_payload │ tag(16)│
   │  └──────────────────────────────────────┘
   │
6. Frame encoder wraps it:
   │  ┌──────────────────────────────────────┐
   │  │ length(4) │ padded_ciphertext        │
   │  └──────────────────────────────────────┘
   │
7. Transport encodes it for the platform:
   │
   │  [Raw TCP]     → send raw bytes over TCP socket
   │  [WhatsApp]    → base65536 encode → send as chat message
   │  [WebRTC]      → send over data channel
   │  [DNS]         → base32 encode → DNS TXT query to tunnel.example.com
   │
8. Platform delivers to Umbra Server
   │
9. Server reverses the stack: decode → deframe → decrypt → demux → connect to example.com:443
```

### Message Format (Wire Format)

```
Outer Frame (on the wire):
┌────────────┬─────────────────────────────────────────────┐
│ length: u32│              payload                        │
│ (4 bytes)  │  (variable, up to 65535 bytes)              │
└────────────┴─────────────────────────────────────────────┘

Payload (after Noise decryption):
┌────────────────────────────────────────────────────────────┐
│  msgpack-encoded message:                                  │
│  {                                                         │
│    "type": 0x01,           // HANDSHAKE|DATA|CONTROL|PING  │
│    "stream_id": 7,         // yamux stream ID              │
│    "flags": 0x00,          // SYN|ACK|FIN|RST              │
│    "data": <bytes>,        // payload                      │
│    "padding": <bytes>      // random padding to bucket size│
│  }                                                         │
└────────────────────────────────────────────────────────────┘
```

---

## 5. Sub-Packages

The project is organized as a **uv workspace monorepo** with 11 sub-packages under `packages/`. All Python packages share the `umbra` namespace using implicit namespace packages (PEP 420).

### Package Dependency Graph

```
umbra-web (Next.js) ───HTTP──▶ server/:8081  (API embedded in daemon)
                                  │
umbra-cli ──────────────────────▶ umbra-common
                                  │
umbra-api (library) ────────────▶ umbra-common
                                  │
umbra-client ───────────────────▶ umbra-core
umbra-server ───────────────────▶ umbra-core
                                  │
umbra-core ─────────────────────▶ umbra-common
                                  │
umbra-transport-raw ────────────▶ umbra-core
umbra-transport-social ─────────▶ umbra-core
umbra-transport-webrtc ─────────▶ umbra-core
umbra-transport-dns ────────────▶ umbra-core
```

### Package Details

#### `umbra-common` — Shared Foundation

**Purpose:** Types, configuration models, logging setup, error hierarchy shared across all packages.

**Key modules:**
| Module | Description |
|--------|-------------|
| `config.py` | Pydantic models for `umbra.toml` configuration. `UmbraConfig` as root, with `ServerConfig`, `ClientConfig`, `TransportConfig`, `ApiConfig`, `LogConfig` sub-models. Supports environment variable overrides (`UMBRA_*`). |
| `logging.py` | Structured logging via `structlog`. JSON output in production, colored console in dev. Context-bound loggers carry transport name, session ID, stream ID automatically. |
| `types.py` | Typed newtypes: `SessionId(str)`, `TransportId(str)`, `StreamId(int)`. Dataclasses: `TunnelStats`, `TransportInfo`. Enums: `TransportStatus`, `TunnelState`, `LogLevel`. |
| `errors.py` | Exception hierarchy: `UmbraError` → `TransportError`, `CryptoError`, `ConfigError`, `ProtocolError`, `AuthError`. Each carries error codes for API responses. |
| `utils.py` | Shared utilities: timing helpers, byte formatting, rate limiters, retry decorators. |

**Dependencies:** `pydantic>=2.0`, `structlog>=24.0`, `tomli>=2.0` (for Python <3.11 TOML).

---

#### `umbra-core` — Tunnel Protocol Engine

**Purpose:** The heart of Umbra. Implements the tunnel protocol (crypto, mux, framing), transport interface, transport registry, and Tor PT adapter. No transport implementations live here — only the interfaces and protocol machinery.

**Key modules:**

| Module | Description |
|--------|-------------|
| `transport.py` | Abstract transport interface. Defines the `Transport` Protocol class that all transports must implement. |
| `crypto.py` | Noise Protocol IK handshake and session encryption. `NoiseSession`, `KeyPair`, `HandshakeState`. |
| `mux.py` | Yamux-style stream multiplexer. `Multiplexer`, `MuxStream`. Manages multiple logical streams over one transport connection. |
| `framing.py` | Wire format: length-prefixed msgpack frames with padding. `FrameEncoder`, `FrameDecoder`. |
| `tunnel.py` | Tunnel orchestrator: `TunnelClient` and `TunnelServer` coordinate crypto + mux + transport. |
| `registry.py` | Transport plugin registry using Python entry points (`umbra.transports` group). |
| `pt.py` | Tor Pluggable Transport 2.1 adapter. `PTClientAdapter`, `PTServerAdapter`. |
| `encoding.py` | Data encoding strategies for text-based transports: `Base64Encoder`, `Base65536Encoder`, `Base2048Encoder`. |

**Transport Interface (the key abstraction):**

```python
from typing import Protocol, runtime_checkable
from umbra.common.types import TransportId, TransportStats

@runtime_checkable
class Transport(Protocol):
    """
    The Transport interface is Umbra's central abstraction.

    Every transport — whether it sends bytes over raw TCP, encodes them
    as WhatsApp messages, or embeds them in DNS queries — implements
    this same interface. The tunnel protocol doesn't know or care
    which transport is in use.

    Transports are BIDIRECTIONAL BYTE STREAMS. They accept bytes in
    and deliver bytes out. How those bytes travel between client and
    server is the transport's business.

    Lifecycle:
        1. Create transport instance with config
        2. Client calls connect(), server calls accept()
        3. send()/recv() for data transfer
        4. close() when done

    Thread safety:
        send() and recv() may be called concurrently from different
        tasks/coroutines. Implementations must handle this safely.
    """

    @property
    def transport_id(self) -> TransportId:
        """Unique identifier for this transport type (e.g., 'raw-tcp', 'whatsapp')."""
        ...

    @property
    def is_connected(self) -> bool:
        """Whether the transport has an active connection."""
        ...

    @property
    def stats(self) -> TransportStats:
        """Current transport statistics (bytes sent/recv, latency, errors)."""
        ...

    async def connect(self, address: str, **kwargs) -> None:
        """
        Client-side: establish connection to the given address.

        The address format is transport-specific:
        - Raw TCP: "host:port"
        - WhatsApp: "+1234567890" (phone number of relay account)
        - DNS: "tunnel.example.com" (tunnel domain)
        - WebRTC: signaling server URL

        Raises TransportError on failure.
        """
        ...

    async def accept(self, **kwargs) -> 'Transport':
        """
        Server-side: wait for and accept an incoming connection.
        Returns a new Transport instance for the accepted connection.

        Raises TransportError on failure.
        """
        ...

    async def send(self, data: bytes) -> None:
        """
        Send data through the transport. May buffer internally.

        For message-based transports (WhatsApp, DNS), the transport
        handles chunking large data into platform-appropriate message sizes.

        Raises TransportError if the transport is disconnected.
        """
        ...

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """
        Receive up to max_bytes of data from the transport.
        Returns empty bytes b'' on EOF / clean close.

        Blocks until data is available.

        Raises TransportError on error.
        """
        ...

    async def close(self) -> None:
        """
        Gracefully close the transport connection.
        Flushes any buffered data before closing.
        Idempotent — safe to call multiple times.
        """
        ...
```

**Why this interface works for all transports:**

- **Raw TCP/TLS:** Trivially maps to socket send/recv.
- **WhatsApp/Messenger:** `send()` encodes bytes and posts as a message. `recv()` polls for new messages and decodes them. The transport manages message ordering, chunking, and reassembly internally.
- **WebRTC:** Maps to data channel send/receive.
- **DNS:** `send()` encodes as DNS query subdomains. `recv()` polls for DNS responses.

The transport handles all platform-specific concerns (authentication, rate limiting, encoding, message ordering) behind this interface. The tunnel protocol above it sees only a byte stream.

---

#### `umbra-transport-raw` — Baseline Transports

**Purpose:** Direct network transports. No obfuscation, no social media — just tunnel bytes over TCP, TLS, or WebSocket. Used as:
- Baseline for development and testing
- Fallback when social media transports are unavailable
- Production transport when direct connections are possible but need encryption/multiplexing

**Modules:**

| Module | Description |
|--------|-------------|
| `tcp.py` | `TcpTransport` — Raw TCP. Thin wrapper over `anyio.connect_tcp()`. Simplest possible transport. |
| `tls.py` | `TlsTransport` — TCP + TLS. Supports custom CA certs, client certificates, SNI override (for domain fronting), ALPN negotiation (`h2` to look like HTTP/2). |
| `websocket.py` | `WebSocketTransport` — Tunnel over WebSocket. Useful for traversing HTTP proxies. Based on `websockets` library. Can be deployed behind CDNs (Cloudflare, AWS CloudFront) for domain fronting. |

**Entry points registration:**
```toml
[project.entry-points."umbra.transports"]
raw-tcp = "umbra.transport.raw.tcp:TcpTransport"
raw-tls = "umbra.transport.raw.tls:TlsTransport"
raw-ws = "umbra.transport.raw.websocket:WebSocketTransport"
```

---

#### `umbra-transport-social` — Social Media Transports

**Purpose:** The headline feature. Tunnels data through social media platforms. Grouped into one package because WhatsApp, Messenger, and Instagram share:
- Encoding strategies (base65536, file attachments)
- Rate limiting patterns
- Account management (login, session persistence, rotation)
- Ban detection and recovery

**Structure:**
```
umbra/transport/social/
├── __init__.py
├── base.py           # SocialTransport base class (extends Transport ABC)
├── encoding.py       # Shared encoders: Base65536, FileAttachment, Base2048
├── rate_limiter.py   # Token bucket rate limiter with platform presets
├── session_store.py  # Persistent session storage (login state, cookies)
├── whatsapp/
│   ├── __init__.py
│   ├── transport.py  # WhatsAppTransport
│   ├── bridge.py     # Baileys TypeScript bridge manager (subprocess + JSON-RPC)
│   └── config.py     # WhatsApp-specific config (phone, encoding, rate limits)
├── messenger/
│   ├── __init__.py
│   ├── transport.py  # MessengerTransport
│   └── config.py
├── instagram/
│   ├── __init__.py
│   ├── transport.py  # InstagramTransport
│   └── config.py
└── bridge/
    └── whatsapp/     # TypeScript Baileys bridge
        ├── package.json
        ├── tsconfig.json
        ├── src/
        │   └── bridge.ts
        └── dist/     # Compiled JS (gitignored, built in Docker)
```

**WhatsApp Transport — Detailed Design:**

The WhatsApp transport uses **Baileys** (TypeScript), the most maintained WhatsApp Web API reimplementation, bridged to Python via IPC:

```
┌─────────────────────┐           ┌─────────────────────┐
│  Python Process     │  JSON-RPC │  Node.js Process     │
│  (WhatsAppTransport)│◄─────────▶│  (Baileys Bridge)    │
│                     │  stdin/   │                       │
│  - Tunnel logic     │  stdout   │  - WhatsApp Web API  │
│  - Encoding         │           │  - Signal Protocol   │
│  - Rate limiting    │           │  - Message send/recv │
└─────────────────────┘           └─────────────────────┘
```

**Why Baileys over Python libs?**
- `yowsup` (Python): Abandoned since 2020, protocol outdated.
- `neonize` (Python bindings to whatsmeow via CGo): Experimental, complex build.
- `Baileys` (TypeScript): Actively maintained (WhiskeySockets/Baileys), 10K+ GitHub stars, full WhatsApp Web protocol support, handles E2EE via libsignal.

**Bridge JSON-RPC protocol:**
```json
// Python → Node.js (request)
{"jsonrpc": "2.0", "method": "send_message", "params": {"to": "+1234567890", "text": "encoded_data"}, "id": 1}

// Node.js → Python (response)
{"jsonrpc": "2.0", "result": {"message_id": "ABC123", "timestamp": 1709654400}, "id": 1}

// Node.js → Python (notification — incoming message)
{"jsonrpc": "2.0", "method": "on_message", "params": {"from": "+1234567890", "text": "encoded_data", "timestamp": 1709654401}}
```

**Encoding strategies (configurable per-transport):**

| Strategy | Encoding | Overhead | Max payload/msg | Appearance |
|----------|----------|----------|-----------------|------------|
| `base65536` | Unicode chars (CJK, Hangul ranges) | ~1.4 bytes/char | ~91 KB (65K chars) | Looks like Asian text |
| `base2048` | Curated Unicode set | ~1.1 bytes/char | ~71 KB | Mixed Unicode |
| `file_attachment` | Raw binary as document | 0% overhead | 2 GB (WhatsApp) | Looks like a file share |
| `base64` | ASCII base64 | 33% overhead | ~48 KB | Obviously encoded (not recommended) |

**Recommended:** `file_attachment` for maximum bandwidth, `base65536` for chat-only scenarios.

**Rate limiting presets:**

| Platform | Default Rate | Burst | Cool-down on Warning |
|----------|-------------|-------|---------------------|
| WhatsApp (personal) | 6 msg/min | 10 msg burst | 5 min pause |
| WhatsApp (business) | 60 msg/min | 80 msg burst | 30 sec pause |
| Messenger | 15 msg/min | 20 msg burst | 2 min pause |
| Instagram | 3 msg/min | 5 msg burst | 10 min pause |

---

#### `umbra-transport-webrtc` — WebRTC Data Channel Transport

**Purpose:** Low-latency tunneling over WebRTC data channels. This is the most promising transport for call-based tunneling — WebRTC data channels provide reliable, ordered binary delivery with decent bandwidth (250 kbps – 1 Mbps).

**How it works:**

```
┌─────────────────┐     SDP Signaling      ┌──────────────────┐
│  Umbra Client   │◄─────────────────────▶ │  Umbra Server    │
│  (aiortc)       │    (via any channel:   │  (aiortc)        │
│                 │     WebSocket, social   │                  │
│  Data Channel   │◄════════════════════▶ │  Data Channel    │
│  "umbra-tunnel" │    DTLS + SCTP         │  "umbra-tunnel"  │
└─────────────────┘                        └──────────────────┘
```

**Signaling:** The SDP offer/answer exchange (WebRTC handshake) needs a signaling channel. Options:
1. **Dedicated WebSocket signaling server** (simplest, included in umbra-server)
2. **Piggyback on social media transport** — exchange SDP via WhatsApp/Messenger messages, then switch to WebRTC data channel for actual data (hybrid approach)
3. **Manual copy-paste** — for maximum resistance to detection

**Key advantage:** WebRTC traffic is indistinguishable from a normal video call on the network.

---

#### `umbra-transport-dns` — DNS Tunneling Transport

**Purpose:** Classic DNS tunneling. Encode data in DNS queries (subdomains) and responses (TXT records). Very low bandwidth (~50 kbps) but extremely difficult to block — DNS is required for all internet activity.

**How it works:**

```
Client sends:    aGVsbG8gd29ybGQ.tunnel.example.com  (base32 in subdomain)
Server responds: TXT "d29ybGQgaGVsbG8"                (base64 in TXT record)

DNS resolver chain:
[Client] → [Local DNS] → [ISP DNS] → [Root] → [.com] → [example.com NS] → [Umbra DNS Server]
```

**Server requirement:** The Umbra server must run an authoritative DNS server for a domain (e.g., `tunnel.example.com`). The domain's NS records must point to the Umbra server's IP.

**Encoding constraints:**
- DNS labels: max 63 characters each, max 253 characters total hostname
- Base32 encoding: 5 bits per character → ~30 bytes per label, ~120 bytes per query
- TXT records: max 255 characters per string, multiple strings per record → ~500 bytes per response

**Polling model:** DNS is request-response, not streaming. Client must poll:
```
Client → Server:  "Any data for me?"  (encoded as DNS query)
Server → Client:  "Here's a chunk"    (encoded as DNS response)
```

---

#### `umbra-client` — Client Daemon

**Purpose:** Runs on the user's device (censored side). Exposes a local SOCKS5/HTTP proxy and tunnels traffic through the configured transport(s) to the Umbra server.

**Key components:**

| Component | Description |
|-----------|-------------|
| `ClientDaemon` | Main orchestrator. Loads config, initializes transports, starts proxy servers, manages lifecycle. |
| `SocksProxy` | SOCKS5 server (RFC 1928) on `127.0.0.1:1080`. Handles CONNECT (TCP) and UDP ASSOCIATE commands. |
| `HttpProxy` | HTTP CONNECT proxy on `127.0.0.1:8080`. For applications that only support HTTP proxies. |
| `TransportManager` | Manages multiple transports. Handles failover: if WhatsApp transport drops, switch to DNS transport. |
| `ConnectionPool` | Pool of tunnel connections across transports. Reuse mux sessions to avoid repeated handshakes. |

**Multi-transport support:** The client can maintain simultaneous connections over multiple transports:
```toml
# In umbra.toml
[client]
strategy = "failover"  # or "round-robin", "lowest-latency", "bandwidth-split"

[[client.transports]]
name = "raw-tls"
priority = 1  # Primary

[[client.transports]]
name = "whatsapp"
priority = 2  # Fallback

[[client.transports]]
name = "dns"
priority = 3  # Last resort
```

---

#### `umbra-server` — Server Daemon

**Purpose:** Runs on the free side of the network. Accepts incoming transport connections, decrypts/demuxes traffic, and forwards it to destination servers on the internet.

**Key components:**

| Component | Description |
|-----------|-------------|
| `ServerDaemon` | Main orchestrator. Listens on all configured transports simultaneously. |
| `SessionManager` | Manages authenticated client sessions. Tracks per-session stats, rate limits. |
| `StreamHandler` | For each mux stream: parse CONNECT request → resolve DNS → connect to destination → bidirectional relay. |
| `AccessControl` | Allowed public keys list. Rate limiting per key. Bandwidth quotas. |
| `OutboundResolver` | DNS resolver for destination lookups. Supports DoH (DNS-over-HTTPS) and DoT (DNS-over-TLS) to prevent DNS leaks. |

**Server modes:**
1. **Standalone:** Direct deployment on a VPS. Listens on configured ports.
2. **PT Server:** Launched by Tor as a pluggable transport server process. Communicates via Tor's PT IPC protocol.
3. **Bridge:** Embedded REST API (`umbra-api` library) enables remote management.

---

#### `umbra-cli` — Command Line Interface

**Purpose:** The primary user-facing management tool. Built with `typer` for type-safe CLI building and `rich` for beautiful terminal output.

**Command tree:**

```
umbra
├── client
│   ├── start          # Start client daemon (foreground or --daemon)
│   ├── stop           # Stop running client daemon
│   └── status         # Show client status
├── server
│   ├── start          # Start server daemon
│   ├── stop           # Stop running server daemon
│   └── status         # Show server status
├── keygen             # Generate Noise key pair
│   ├── --output DIR   # Output directory for keys
│   └── --force        # Overwrite existing keys
├── config
│   ├── init           # Generate sample umbra.toml
│   ├── validate       # Validate config file
│   └── show           # Display current effective config
├── transports
│   ├── list           # List all registered transports
│   └── test NAME      # Test connectivity of a transport
├── bridge-line        # Generate Tor bridge line for this server
├── status             # Overall system status (via API)
└── version            # Show version info
```

**Example outputs:**

```
$ umbra status
╭─────────────────── Umbra Status ───────────────────╮
│                                                     │
│  State:       🟢 Connected                          │
│  Uptime:      2h 34m 12s                           │
│  Transport:   whatsapp (primary)                    │
│               raw-tls (standby)                     │
│                                                     │
│  ┌──────────┬────────┬──────────┬─────────────┐    │
│  │Transport │ Status │ Latency  │ Throughput   │    │
│  ├──────────┼────────┼──────────┼─────────────┤    │
│  │whatsapp  │ 🟢 Up  │ 1.2s     │ 45 KB/s ↑↓  │    │
│  │raw-tls   │ 🟡 Idle│ —        │ —            │    │
│  │dns       │ 🔴 Down│ —        │ —            │    │
│  └──────────┴────────┴──────────┴─────────────┘    │
│                                                     │
│  Total: ↑ 12.4 MB  ↓ 45.2 MB                      │
│  Sessions: 3 active                                 │
╰─────────────────────────────────────────────────────╯
```

---

#### `umbra-api` — REST API & WebSocket Events

**Purpose:** Programmatic management interface, implemented as a library (`umbra.api`) that is **embedded inside the server and client daemons** at startup (not a separate process). The daemon passes itself to `create_app(daemon=self)` so the API always has a live reference and can report real state. The web dashboard and CLI both communicate through this API. Built with FastAPI for auto-generated OpenAPI docs and WebSocket support.

**Endpoints:**

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/status` | Overall tunnel status, uptime, transport info |
| `GET` | `/api/v1/stats` | Bandwidth, latency, connection statistics |
| `GET` | `/api/v1/transports` | List configured transports with status |
| `POST` | `/api/v1/transports/{id}/restart` | Restart a specific transport |
| `POST` | `/api/v1/transports/{id}/enable` | Enable a disabled transport |
| `POST` | `/api/v1/transports/{id}/disable` | Disable a transport |
| `GET` | `/api/v1/sessions` | Active tunnel sessions |
| `DELETE` | `/api/v1/sessions/{id}` | Terminate a session |
| `GET` | `/api/v1/config` | Current effective configuration |
| `PUT` | `/api/v1/config` | Update configuration (hot-reload) |
| `POST` | `/api/v1/config/reload` | Hot-reload log level, API key, CORS origins |
| `POST` | `/api/v1/config/validate` | Validate `umbra.toml` on disk |
| `GET` | `/api/v1/config/schema` | JSON schema for all core config sections |
| `GET` | `/api/v1/config/section/{section}` | Current values + field schema for one section |
| `PUT` | `/api/v1/config/section/{section}` | Partial-update one config section |
| `GET` | `/api/v1/logs` | Recent log entries (paginated) |
| `GET` | `/api/v1/keys` | List authorized public keys |
| `POST` | `/api/v1/keys` | Add a new authorized key |
| `DELETE` | `/api/v1/keys/{fingerprint}` | Remove an authorized key |
| `GET` | `/health` | Health check (for Docker/load balancers) |
| `GET` | `/api/v1/metrics` | Prometheus metrics endpoint |
| `WS` | `/api/v1/events` | WebSocket stream of real-time events |

**Authentication:** API key in `Authorization: Bearer <key>` header. Key configured in `umbra.toml`.

**WebSocket events:**
```json
{"event": "transport.connected", "transport": "whatsapp", "timestamp": "2026-03-05T12:00:00Z"}
{"event": "session.opened", "session_id": "abc123", "client_key": "base64:...", "timestamp": "..."}
{"event": "stats.update", "bytes_up": 1024, "bytes_down": 4096, "active_streams": 5, "timestamp": "..."}
{"event": "transport.error", "transport": "whatsapp", "error": "rate_limited", "timestamp": "..."}
```

---

#### `umbra-web` — Web Dashboard

**Purpose:** Browser-based management UI. Real-time monitoring, transport control, configuration editing.

**Tech stack:** Next.js 14+ (App Router), TypeScript, React 18+, TailwindCSS, ShadCN/UI, Recharts.

**Pages:**

| Page | Description |
|------|-------------|
| **Dashboard** | Overview: tunnel status card, live bandwidth chart (line chart, 60s window), transport health indicators (colored dots), active session count, total bytes transferred. |
| **Transports** | Card per transport: status badge, latency gauge, throughput sparkline, start/stop/restart buttons, last error message. |
| **Sessions** | Table: session ID, client key fingerprint, transport, uptime, bytes ↑↓, active streams. Click to view stream details. |
| **Logs** | Searchable, filterable log viewer. Severity color-coding. Auto-scroll with pause button. |
| **Config** | TOML editor with syntax highlighting (Monaco editor). Validate button. Apply & reload button. Diff view for changes. |
| **Keys** | Authorized keys list. Add/remove keys. Show key fingerprint, usage stats. QR code for client key distribution. |

**Design:** Dark mode primary (fitting the "Umbra" / shadow theme). Minimal, functional UI. Responsive for mobile management.

---

## 6. Core Protocol Design

### 6.1 Noise Protocol IK Handshake

Umbra uses the **Noise_IK** handshake pattern:
- **I (initiator static known to responder):** Server already knows which clients are authorized (by public key).
- **K (responder static known to initiator):** Client knows the server's public key before connecting (pre-shared via config).

```
Handshake Pattern: Noise_IK(s, rs):
  ← s                          (server's static public key is pre-shared to client)
  → e, es, s, ss               (client sends ephemeral + encrypted static key)
  ← e, ee, se                  (server responds with ephemeral key)
```

Where:
- `e` = ephemeral X25519 key pair
- `s` = static X25519 key pair
- `es` = DH(initiator_ephemeral, responder_static)
- `ss` = DH(initiator_static, responder_static)
- `ee` = DH(initiator_ephemeral, responder_ephemeral)
- `se` = DH(responder_ephemeral, initiator_static)

**Properties gained:**
- **Mutual authentication:** Both sides prove identity.
- **Forward secrecy:** Ephemeral keys are destroyed after handshake. Past sessions can't be decrypted even if static keys are compromised.
- **Identity hiding:** Client's static key is encrypted in the first message (only the server can read it).
- **1-RTT:** Full handshake completes in one round-trip.

**Symmetric cipher:** ChaCha20-Poly1305 (or AES-256-GCM on hardware-accelerated platforms).
**Hash:** BLAKE2s (or SHA-256).

### 6.2 Yamux Multiplexer

Umbra multiplexes multiple logical streams over a single transport connection. This is essential because:
1. Social media transports can't "open new connections" — there's one chat conversation.
2. Each user TCP connection (browser tab, app) needs its own stream.
3. The transport setup (handshake, authentication) is expensive and should be amortized.

**Yamux frame format:**

```
 0                   1                   2                   3
 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1
├───────────────┼───────────────┼───────────────────────────────────┤
│    Version    │     Type      │             Flags                 │
├───────────────────────────────────────────────────────────────────┤
│                         Stream ID                                 │
├───────────────────────────────────────────────────────────────────┤
│                         Length                                     │
├───────────────────────────────────────────────────────────────────┤
│                         Data ...                                  │
└───────────────────────────────────────────────────────────────────┘
```

| Field | Size | Description |
|-------|------|-------------|
| Version | 1 byte | Protocol version (0x01) |
| Type | 1 byte | 0x00=DATA, 0x01=WINDOW_UPDATE, 0x02=PING, 0x03=GO_AWAY |
| Flags | 2 bytes | 0x01=SYN (new stream), 0x02=ACK, 0x04=FIN, 0x08=RST |
| Stream ID | 4 bytes | Stream identifier. Client uses odd IDs, server uses even. |
| Length | 4 bytes | Payload length (or window delta for WINDOW_UPDATE) |
| Data | variable | Payload bytes |

**Flow control:** Window-based. Initial window: 256 KB. WINDOW_UPDATE frames grant more send capacity. Prevents a fast sender from overwhelming a slow transport.

**Keepalive:** PING frames every 30 seconds. If no PONG within 15 seconds, connection is considered dead.

---

## 7. Transport Layer

### Transport Lifecycle

```
                    ┌──────────┐
                    │  INIT    │
                    └────┬─────┘
                         │ connect() / accept()
                         ▼
                    ┌──────────┐
             ┌─────│CONNECTING│
             │     └────┬─────┘
             │          │ success
        error│          ▼
             │     ┌──────────┐
             │     │CONNECTED │◄──── recv()/send()
             │     └────┬─────┘
             │          │ error / degradation
             │          ▼
             │     ┌──────────┐
             ├────▶│DEGRADED  │──── auto-recovery attempts
             │     └────┬─────┘
             │          │ close() / fatal error
             │          ▼
             │     ┌──────────────┐
             └────▶│DISCONNECTED  │
                   └──────────────┘
```

### Transport Registry & Plugin System

Transports are discovered at runtime via Python's entry point mechanism:

```toml
# In a transport package's pyproject.toml:
[project.entry-points."umbra.transports"]
raw-tcp = "umbra.transport.raw.tcp:TcpTransport"
```

```python
# In umbra-core's registry.py:
from importlib.metadata import entry_points

class TransportRegistry:
    def __init__(self):
        self._transports: dict[str, type[Transport]] = {}

    def discover(self) -> None:
        """Load all installed transport plugins."""
        eps = entry_points(group="umbra.transports")
        for ep in eps:
            self._transports[ep.name] = ep.load()

    def get(self, name: str) -> type[Transport]:
        """Get a transport class by name."""
        return self._transports[name]

    def list(self) -> list[str]:
        """List all registered transport names."""
        return list(self._transports.keys())
```

**Third-party transports:** Anyone can create an `umbra-transport-xyz` package, implement the `Transport` protocol, and register it as an entry point. It will be automatically discovered and usable.

---

## 8. Client Architecture

### Startup Flow

```
1. Load umbra.toml configuration
2. Validate config (pydantic)
3. Load/generate client key pair
4. Discover available transports (registry)
5. Initialize configured transports
6. Establish tunnel connection:
   a. Transport.connect()
   b. Noise IK handshake with server
   c. Start yamux multiplexer
7. Start SOCKS5 proxy on 127.0.0.1:1080
8. Start HTTP proxy on 127.0.0.1:8080 (optional)
9. Enter main loop: accept proxy connections → open mux streams → relay data
```

### Connection Handling

```
Browser CONNECT example.com:443
         │
         ▼
    SOCKS5 Proxy
         │
         ▼
    Open MuxStream(id=7)
         │ Send: {type: CONNECT, host: "example.com", port: 443}
         │
         ▼
    Server opens TCP to example.com:443
    Server sends: {type: CONNECTED}
         │
         ▼
    Bidirectional relay:
    Browser ←→ MuxStream ←→ Transport ←→ Server ←→ example.com
```

### Reconnection Strategy

```
Transport disconnected
    │
    ▼
Attempt reconnect (same transport):
    Wait 1s → try → fail
    Wait 2s → try → fail
    Wait 4s → try → fail
    Wait 8s → try → fail (max 60s backoff)
    │
    ▼ (after N failures)
Failover to next transport:
    WhatsApp failed → try Raw TLS
    Raw TLS failed → try DNS
    │
    ▼ (all transports exhausted)
Enter standby mode:
    Retry all transports every 5 minutes
    Notify user via API/CLI
```

---

## 9. Server Architecture

### Multi-Transport Listener

The server listens on ALL configured transports simultaneously:

```python
async def serve(self):
    async with anyio.create_task_group() as tg:
        for transport_name, transport_config in self.config.transports.items():
            transport_cls = self.registry.get(transport_name)
            transport = transport_cls(transport_config)
            tg.start_soon(self._listen_transport, transport)

async def _listen_transport(self, transport: Transport):
    while True:
        conn = await transport.accept()
        self.task_group.start_soon(self._handle_connection, conn)

async def _handle_connection(self, conn: Transport):
    # 1. Noise IK handshake (authenticate client)
    noise = NoiseSession(self.server_keypair)
    await noise.handshake_responder(conn)

    # 2. Check client key against allowed list
    if noise.remote_static_key not in self.allowed_keys:
        await conn.close()
        return

    # 3. Start multiplexer
    mux = Multiplexer(conn, noise)

    # 4. Handle streams
    async for stream in mux.accept_streams():
        self.task_group.start_soon(self._handle_stream, stream)
```

### Stream Handling

```python
async def _handle_stream(self, stream: MuxStream):
    # Read CONNECT request
    request = await stream.recv_message()
    host, port = request["host"], request["port"]

    # Connect to destination
    dest = await anyio.connect_tcp(host, port)

    # Send CONNECTED response
    await stream.send_message({"type": "CONNECTED"})

    # Bidirectional relay
    async with anyio.create_task_group() as tg:
        tg.start_soon(relay, stream, dest)  # stream → destination
        tg.start_soon(relay, dest, stream)  # destination → stream
```

---

## 10. Tor Pluggable Transport Integration

### PT 2.1 Specification

Umbra implements the Tor PT 2.1 spec, making every transport usable as a Tor pluggable transport:

**Environment variables (set by Tor):**
```
TOR_PT_MANAGED_TRANSPORT_VER=2    # PT spec version
TOR_PT_STATE_LOCATION=/tmp/pt/    # State directory
TOR_PT_CLIENT_TRANSPORTS=whatsapp,raw-tls  # Requested transports (client)
TOR_PT_SERVER_TRANSPORTS=whatsapp,raw-tls  # Requested transports (server)
TOR_PT_SERVER_BINDADDR=whatsapp-0.0.0.0:9000  # Bind addresses (server)
TOR_PT_ORPORT=127.0.0.1:9001     # Tor's OR port (server)
```

**Stdout protocol (Umbra → Tor):**
```
VERSION 2
CMETHOD whatsapp socks5 127.0.0.1:23000    # Client: SOCKS5 endpoint
CMETHOD raw-tls socks5 127.0.0.1:23001
CMETHODS DONE

SMETHOD whatsapp 0.0.0.0:9000              # Server: listening address
SMETHOD raw-tls 0.0.0.0:9001
SMETHODS DONE
```

**Usage with Tor (`torrc`):**
```
UseBridges 1
Bridge whatsapp <server-address> <fingerprint>
ClientTransportPlugin whatsapp exec /path/to/umbra pt-client
```

### Why PT Compatibility Matters

1. **Instant Tor integration:** Users get the anonymity of Tor + the censorship resistance of Umbra's transports.
2. **BridgeDB distribution:** Tor's BridgeDB can distribute Umbra bridge lines.
3. **Ecosystem leverage:** Tor Browser can use Umbra without modification.
4. **Credibility:** Implementing a well-known spec signals engineering maturity.

---

## 11. Security Model

### Threat Model

| Threat | Mitigation |
|--------|-----------|
| **Network observer (ISP/censor) sees tunnel traffic** | Transport obfuscation: traffic looks like WhatsApp/HTTP/DNS |
| **Network observer correlates traffic patterns** | Padding, chaff messages, timing jitter |
| **Social media platform detects automation** | Rate limiting, behavioral mimicry, account rotation |
| **Social media account compromised** | E2E Noise encryption — account compromise reveals nothing |
| **Server compromised** | Forward secrecy — past sessions can't be decrypted. Ephemeral keys. |
| **Client device seized** | Key derivation from password (optional). No plaintext logs. |
| **Man-in-the-middle** | Noise IK mutual authentication with pre-shared server public key |
| **Replay attack** | Nonce-based AEAD (ChaCha20-Poly1305), monotonic nonce counter |
| **Traffic volume analysis** | Constant-rate mode (optional): fixed bandwidth regardless of actual usage |

### Key Management

```
Key Generation:
  $ umbra keygen --output keys/
  Generated key pair:
    Public:  base64:MCowBQYDK2VuAyEA...
    Private: keys/umbra.key (encrypted with passphrase)

Key Distribution:
  Server → Client: server public key shared via config file, QR code, or bridge line
  Client → Server: client public key added to server's allowed_keys list

Key Storage:
  Private keys: PKCS8 format, optionally encrypted with passphrase (scrypt KDF)
  Public keys: Raw X25519 base64-encoded
```

### Encryption Layers

```
Layer 1: Transport encryption (platform-provided)
  - WhatsApp: Signal Protocol E2EE (AES-256-CBC + HMAC-SHA256)
  - TLS: TLS 1.3 (AES-256-GCM or ChaCha20-Poly1305)
  - WebRTC: DTLS 1.2+ (same ciphers)
  - DNS: None (plaintext)
  - Raw TCP: None

Layer 2: Tunnel encryption (Umbra-provided, ALWAYS active)
  - Noise IK: ChaCha20-Poly1305 AEAD
  - Per-message nonce (8 bytes, monotonic counter)
  - 16-byte authentication tag

Total: Double encryption for most transports. Even DNS tunnel
       (no platform encryption) has Noise encryption.
```

---

## 12. Configuration System

### Config File: `umbra.toml`

> **Note:** Log settings live under `[general.log]`, not as flat keys in `[general]`.
> Use `level` and `format` sub-keys.

```toml
[general.log]
level = "info"    # trace | debug | info | warn | error
format = "console"  # "console" | "json"
```

### Schema Metadata

Every field in every config model carries `Field(description=..., ge=..., le=...)` metadata.
`ConfigManager.section_schema(section)` returns Pydantic JSON schema dicts that include:

- `description` — human-readable field explanation
- `enum` — for `Literal[...]` fields (`mode`, `log.format`)
- `pattern` — for `HostPort`, `RateLimit`, `SocialEncoding` Annotated types
- `minimum` / `maximum` — for numeric fields with bounds  (`max_sessions`, `reconnect_*`, etc.)

The API endpoint `GET /api/v1/config/section/{section}` exposes this schema so the
web dashboard can auto-generate dropdowns, validation hints, and input constraints.

### Environment Variable Overrides (`UmbraSettings`)

Env-var overrides are applied via `umbra.common.settings.UmbraSettings` (pydantic-settings).
The format uses **double-underscore `__`** as the section-to-field delimiter, including for
nested keys:

```
UMBRA_<SECTION>__<KEY>=value
UMBRA_<SECTION>__<NESTED>__<KEY>=value
```

Examples:

```bash
UMBRA_GENERAL__MODE=server
UMBRA_GENERAL__LOG__LEVEL=debug       # nested key — works correctly
UMBRA_API__API_KEY=my-secret-key
UMBRA_SERVER__MAX_SESSIONS=500
```

Env vars are applied on top of TOML data with higher priority (env wins).
The old single-underscore format (`UMBRA_GENERAL_MODE`) is deprecated — it could
not reach nested keys like `general.log.level`.

> **Limitation:** Transport names containing hyphens (`raw-tcp`, `raw-tls`) cannot
> be overridden via env vars because hyphens are not valid in variable names.

### ConfigManager

`umbra.common.config.ConfigManager` is a process-wide singleton that tracks the
source TOML path and routes all writes back to it.

```
ConfigManager
├── path          → absolute Path to the loaded TOML file
├── load()        → read file + apply env overrides; return self
├── reload()      → re-read from disk; return list of changed dotted paths
├── save()        → write in-memory config back to path (preserves comments)
├── get()         → return UmbraConfig (auto-loads on first call)
├── validate()    → (ok: bool, errors: list[str])  — validates on-disk TOML
├── update(section, updates)
│     deep-merge *updates* into a core section; saves to disk;
│     raises ConfigError for unknown sections
├── update_transport(name, updates)
│     deep-merge *updates* into transport[name]; saves to disk
├── section_schema(section)   → Pydantic JSON schema dict (includes description,
│                               enum, pattern, minimum, maximum)
├── transport_schema(name)    → Pydantic JSON schema dict
└── get_transport_config_class(name)
      discovery order:
      1. umbra.transport.configs entry points (no heavy deps)
      2. config_model class attr on the transport class
      3. hardcoded _TRANSPORT_CONFIG_CLASSES fallback
```

**Lifecycle:**
```
Daemon startup  →  init_config_manager(path)  →  ConfigManager loaded
                                                        │
                    get_config_manager()  ──────────────┘  (anywhere in process)
```

CLI commands that are not running inside a daemon (e.g., `umbra config set`)
instantiate `ConfigManager` directly and do not use the singleton.

### Transport Config Discovery

Every transport can expose a rich config model by:

1. **Entry-point declaration** in `pyproject.toml`:

```toml
[project.entry-points."umbra.transport.configs"]
raw-tcp = "umbra.transport.raw.tcp_config:RawTcpConfig"
```

2. **`config_model` class attribute** on the transport class:

```python
class TcpTransport(BaseTransport):
    config_model = RawTcpConfig
```

3. **Hardcoded fallback** in `_TRANSPORT_CONFIG_CLASSES` (always available).

This three-tier discovery means third-party transport packages can declare
rich config schemas without any special registration beyond a `pyproject.toml`
entry point.

```toml
# ═══════════════════════════════════════════════════════════════
# Umbra Configuration
# ═══════════════════════════════════════════════════════════════

[general]
# Mode this instance operates in: "client", "server", or "bridge" (both)
mode = "client"
# Path to the private key file
private_key = "keys/umbra.key"
# Log level: trace, debug, info, warn, error
log_level = "info"
# Log format: "json" (production) or "console" (development)
log_format = "console"

# ─── CLIENT CONFIGURATION ─────────────────────────────────────
[client]
# Server's public key (base64-encoded X25519)
server_public_key = "base64:MCowBQYDK2VuAyEA..."
# Local SOCKS5 proxy address
socks_listen = "127.0.0.1:1080"
# Local HTTP CONNECT proxy address (optional)
http_listen = "127.0.0.1:8080"
# Transport selection strategy
strategy = "failover"  # failover | round-robin | lowest-latency

# ─── SERVER CONFIGURATION ─────────────────────────────────────
[server]
# Address to listen on (for raw transports)
listen = "0.0.0.0:9000"
# Directory containing allowed client public keys
allowed_keys_dir = "keys/allowed/"
# Maximum concurrent sessions
max_sessions = 100
# Outbound DNS resolver
dns_resolver = "https://1.1.1.1/dns-query"  # DoH

# ─── TRANSPORT: Raw TCP ───────────────────────────────────────
[transport.raw-tcp]
enabled = true
# Client: server address. Server: bind address.
address = "relay.example.com:9000"

# ─── TRANSPORT: Raw TLS ──────────────────────────────────────
[transport.raw-tls]
enabled = true
address = "relay.example.com:443"
# TLS-specific options
sni = "cdn.example.com"        # SNI spoofing (domain fronting)
alpn = ["h2", "http/1.1"]     # ALPN protocols
ca_cert = "certs/ca.pem"      # Custom CA (optional)
verify = true                   # TLS certificate verification

# ─── TRANSPORT: WebSocket ─────────────────────────────────────
[transport.raw-ws]
enabled = false
address = "wss://relay.example.com/ws"
headers = { "Host" = "cdn.example.com" }  # Custom headers

# ─── TRANSPORT: WhatsApp ──────────────────────────────────────
[transport.whatsapp]
enabled = true
# Phone number of the relay WhatsApp account
phone = "+1234567890"
# Session state directory (Baileys auth files)
session_dir = "state/whatsapp/"
# Encoding strategy for messages
encoding = "base65536"  # base65536 | base2048 | base64 | file_attachment
# Rate limiting
rate_limit = "6/minute"
# Maximum message size (characters, for text encoding)
max_message_size = 60000
# Baileys bridge Node.js path
bridge_node_path = "node"
bridge_script = "bridge/whatsapp/dist/bridge.js"

# ─── TRANSPORT: Messenger ────────────────────────────────────
[transport.messenger]
enabled = false
username = "relay@example.com"
password_env = "UMBRA_MESSENGER_PASSWORD"  # Read from environment
session_dir = "state/messenger/"
encoding = "base65536"
rate_limit = "15/minute"

# ─── TRANSPORT: Instagram ────────────────────────────────────
[transport.instagram]
enabled = false
username = "relay_account"
password_env = "UMBRA_INSTAGRAM_PASSWORD"
session_dir = "state/instagram/"
encoding = "base65536"
rate_limit = "3/minute"

# ─── TRANSPORT: WebRTC ───────────────────────────────────────
[transport.webrtc]
enabled = false
signaling_url = "wss://relay.example.com/signaling"
stun_servers = ["stun:stun.l.google.com:19302"]
turn_servers = []

# ─── TRANSPORT: DNS ──────────────────────────────────────────
[transport.dns]
enabled = false
# Client: tunnel domain. Server: authoritative domain.
domain = "tunnel.example.com"
# Server: bind address for DNS server
dns_listen = "0.0.0.0:53"
# Client: DNS resolver to use (must reach the authoritative server)
resolver = "8.8.8.8"
# Polling interval (milliseconds)
poll_interval = 200

# ─── API CONFIGURATION ───────────────────────────────────────
[api]
enabled = true
listen = "127.0.0.1:8081"
api_key_env = "UMBRA_API_KEY"
cors_origins = ["http://localhost:3000"]

# ─── METRICS ─────────────────────────────────────────────────
[metrics]
enabled = true
listen = "127.0.0.1:9100"
```

### Environment Variable Overrides

Every config field can be overridden via environment variables:
```
UMBRA_GENERAL_MODE=server
UMBRA_CLIENT_SOCKS_LISTEN=0.0.0.0:1080
UMBRA_TRANSPORT_WHATSAPP_ENABLED=true
```

Pattern: `UMBRA_<SECTION>_<KEY>` with nesting separated by `_`.

---

## 13. Management Interfaces

### Three Interfaces, One API

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  umbra-cli  │     │  umbra-web  │     │  Third Party│
│  (Terminal) │     │  (Browser)  │     │  (Scripts)  │
└──────┬──────┘     └──────┬──────┘     └──────┬──────┘
       │                   │                   │
       └───────────────────┼───────────────────┘
                           ▼
          ┌────────────────────────────────┐
          │  server / client daemon        │
          │                                │
          │  ┌──────────────────────────┐  │
          │  │  umbra-api (FastAPI)      │  │
          │  │  embedded · :8081        │  │
          │  └──────────────────────────┘  │
          │  ┌──────────────────────────┐  │
          │  │  tunnel / SOCKS5 logic   │  │
          │  └──────────────────────────┘  │
          └────────────────────────────────┘
```

All management goes through the embedded API. The CLI and web dashboard are both just API clients. This means:
- Any action possible in the web UI is also possible via CLI or curl.
- Third-party tools can integrate via the REST API.
- The server/client can run headlessly with only the API.

---

## 14. Docker & Deployment

### Dockerfile Pattern (Multi-Stage)

```dockerfile
# ─── Builder Stage ────────────────────────────────────
FROM python:3.12-slim AS builder

# Install uv for fast dependency management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages/ packages/

# Install all packages in the workspace
RUN uv sync --frozen --no-dev

# ─── Runtime Stage ────────────────────────────────────
FROM python:3.12-slim AS runtime

# Create non-root user
RUN groupadd -r umbra && useradd -r -g umbra umbra

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Copy config templates
COPY docker/umbra.toml.template /etc/umbra/umbra.toml

# Create directories for state
RUN mkdir -p /var/lib/umbra/keys /var/lib/umbra/state /var/log/umbra \
    && chown -R umbra:umbra /var/lib/umbra /var/log/umbra

USER umbra

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD ["python", "-m", "umbra.healthcheck"]

ENTRYPOINT ["python", "-m", "umbra.server"]
```

### Docker Compose Services

| Service | Image | Ports | Purpose |
|---------|-------|-------|---------|
| `server` | `umbra/server` | 9000 (tunnel), 8081 (API), 9100 (metrics) | Tunnel relay + embedded REST API |
| `umbra-web` | `umbra/web` | 3000 | Web dashboard |
| `prometheus` | `prom/prometheus` | 9090 | Metrics collection |
| `grafana` | `grafana/grafana` | 3001 | Dashboards |

### Production Deployment Checklist

- [ ] TLS certificates for API and web dashboard (Let's Encrypt via Traefik/Caddy)
- [ ] Generate server key pair (`umbra keygen`)
- [ ] Configure allowed client keys
- [ ] Set API key (strong random: `openssl rand -hex 32`)
- [ ] Configure firewall: only expose necessary ports
- [ ] Set up log rotation
- [ ] Configure monitoring alerts (Grafana)
- [ ] Domain setup for DNS transport (if used)
- [ ] WhatsApp account paired (if used)
- [ ] Backup strategy for keys and state

---

## 15. CI/CD Pipeline

### GitHub Actions Workflow

```
Push/PR to main
    │
    ├─▶ Lint (ruff check .) ─────────────────── ~5s
    ├─▶ Format check (ruff format --check .) ── ~5s
    ├─▶ Type check (mypy --strict) ──────────── ~30s
    │
    ├─▶ Detect changed packages ─────────────── ~2s
    │       │
    │       ├─▶ Test umbra-common ───────────── ~10s
    │       ├─▶ Test umbra-core ─────────────── ~30s
    │       ├─▶ Test umbra-transport-raw ────── ~20s
    │       ├─▶ Test umbra-transport-social ──── ~20s
    │       ├─▶ Test umbra-client ───────────── ~20s
    │       └─▶ Test umbra-server ───────────── ~20s
    │
    ├─▶ Integration tests (Docker) ──────────── ~2min
    │
    └─▶ Docker build (verify images build) ──── ~3min

Tag (v*):
    │
    ├─▶ All above (CI) ─────────────────────────
    ├─▶ Build & push Docker images to GHCR ─────
    └─▶ Publish packages to PyPI ───────────────
```

### Tools

| Tool | Purpose | Config |
|------|---------|--------|
| `ruff` | Lint + format | `ruff.toml` |
| `mypy` | Type checking | `mypy.ini` (strict mode) |
| `pytest` | Testing | `pyproject.toml` [tool.pytest] |
| `pre-commit` | Git hooks | `.pre-commit-config.yaml` |
| `uv` | Package management | `pyproject.toml` workspace |

---

## 16. Testing Strategy

### Test Pyramid

```
          ╱╲
         ╱  ╲         E2E Tests
        ╱ E2E╲        - Full tunnel: client → transport → server → internet
       ╱──────╲       - Docker-based (testcontainers)
      ╱        ╲      - Slow, run in CI only
     ╱Integration╲
    ╱──────────────╲   Integration Tests
   ╱                ╲  - Cross-package: core + transport
  ╱   Unit Tests     ╲ - Real network (localhost)
 ╱────────────────────╲
╱                      ╲ Unit Tests
╱                        ╲ - Per-module, mocked dependencies
╱──────────────────────────╲ - Fast (<1s each)
```

### What To Test

| Component | Unit Tests | Integration Tests |
|-----------|-----------|-------------------|
| **Noise crypto** | Handshake round-trip, decrypt(encrypt(x)) == x, wrong key rejection, nonce overflow | Full handshake over TCP transport |
| **Yamux mux** | Stream open/close, data transfer, flow control, concurrent streams, GO_AWAY | Multiple streams over encrypted transport |
| **Framing** | Encode/decode round-trip, padding correctness, max frame size | Frame over transport byte stream |
| **Config** | TOML parsing, validation errors, env var overrides, defaults | Config loading in daemon startup |
| **Transport (TCP)** | Connect, send, recv, close, error handling | Client → server data transfer |
| **Transport (WhatsApp)** | Encoding/decoding, rate limiter, bridge IPC mocking | N/A (requires real WhatsApp) |
| **SOCKS5 proxy** | Protocol parsing, CONNECT command, UDP ASSOCIATE | Browser → proxy → tunnel → internet |
| **API** | Endpoint responses, auth, validation | API → server control commands |

### Property-Based Testing (Hypothesis)

Critical for protocol correctness:
```python
from hypothesis import given, strategies as st

@given(st.binary(min_size=0, max_size=65535))
def test_frame_roundtrip(data: bytes):
    """Any binary data survives framing encode/decode."""
    encoder = FrameEncoder()
    decoder = FrameDecoder()
    encoded = encoder.encode(data)
    decoded = decoder.decode(encoded)
    assert decoded == data

@given(st.binary(min_size=0, max_size=65535))
def test_encryption_roundtrip(data: bytes):
    """Any data survives encrypt/decrypt."""
    client_keys = KeyPair.generate()
    server_keys = KeyPair.generate()
    # ... handshake ...
    ciphertext = client_session.encrypt(data)
    plaintext = server_session.decrypt(ciphertext)
    assert plaintext == data
```

---

## 17. Technology Stack

### Python Packages

| Package | Version | Purpose |
|---------|---------|---------|
| **anyio** | ≥4.0 | Async framework (works with asyncio + uvloop) |
| **uvloop** | ≥0.21 | Fast event loop (Linux/macOS, optional) |
| **cryptography** | ≥44.0 | X25519, ChaCha20-Poly1305, AES-GCM, Ed25519 |
| **PyNaCl** | ≥1.5 | libsodium bindings (complementary to cryptography) |
| **msgpack** | ≥1.0 | Binary serialization for wire format |
| **pydantic** | ≥2.0 | Config validation, API models |
| **structlog** | ≥24.0 | Structured logging |
| **typer** | ≥0.15 | CLI framework |
| **rich** | ≥13.0 | Terminal UI (tables, progress, colors) |
| **fastapi** | ≥0.115 | REST API |
| **uvicorn** | ≥0.34 | ASGI server |
| **websockets** | ≥14.0 | WebSocket transport + API real-time events |
| **aiortc** | ≥1.9 | WebRTC data channels |
| **dnspython** | ≥2.7 | DNS query/response for DNS transport |
| **prometheus-client** | ≥0.21 | Metrics export |
| **python-socks** | ≥2.0 | SOCKS5 proxy (client-side, for testing) |

### Dev Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| **ruff** | ≥0.9 | Linter + formatter |
| **mypy** | ≥1.14 | Static type checker |
| **pytest** | ≥8.0 | Test runner |
| **pytest-asyncio** | ≥0.25 | Async test support |
| **hypothesis** | ≥6.0 | Property-based testing |
| **pytest-cov** | ≥6.0 | Coverage reporting |
| **pre-commit** | ≥4.0 | Git hooks |

### TypeScript (umbra-web + WhatsApp bridge)

| Package | Purpose |
|---------|---------|
| **Next.js** 14+ | Web framework |
| **React** 18+ | UI library |
| **TailwindCSS** 3+ | Styling |
| **ShadCN/UI** | Component library |
| **Recharts** | Charts (bandwidth, latency) |
| **@whiskeysockets/baileys** | WhatsApp Web API |

---

## 18. Transport-Specific Details

### Bandwidth & Latency Comparison

```
Transport         Latency      Bandwidth     Reliability   Detectability
─────────────────────────────────────────────────────────────────────────
Raw TCP           <10ms        100+ Mbps     ★★★★★        ★★★★★ (blocked by DPI)
Raw TLS           <10ms        100+ Mbps     ★★★★★        ★★★☆☆ (if SNI spoofed)
WebSocket         <10ms        50+ Mbps      ★★★★★        ★★★☆☆ (behind CDN)
WebRTC DataCh.    50-200ms     250K-1Mbps    ★★★★☆        ★★☆☆☆ (looks like call)
WhatsApp (text)   500ms-2s     10-100 kbps   ★★★☆☆        ★☆☆☆☆ (looks like chat)
WhatsApp (file)   1-5s         100-500 kbps  ★★★☆☆        ★☆☆☆☆ (looks like sharing)
Messenger         500ms-2s     10-80 kbps    ★★☆☆☆        ★☆☆☆☆
Instagram         1-5s         5-30 kbps     ★☆☆☆☆        ★☆☆☆☆
DNS               200ms-1s     ~50 kbps      ★★★★☆        ★★☆☆☆

Detectability: ★★★★★ = easily blocked, ★☆☆☆☆ = very hard to block
```

### WhatsApp Transport Deep Dive

**Message flow for a single HTTP request:**

```
Browser: GET /index.html HTTP/1.1

1. SOCKS5 proxy receives CONNECT
2. MuxStream opened (stream_id=7)
3. HTTP request bytes (200 bytes) enter tunnel
4. Noise encrypts: 200 → 232 bytes (nonce + tag)
5. Yamux frames: 232 → 244 bytes (12-byte yamux header)
6. Frame wraps: 244 → 260 bytes (length prefix + padding to 256 bucket)
7. Base65536 encodes: 260 bytes → 186 characters
8. WhatsApp sends message: "뀓뀨놈닃닑닻된랚럯럽..." (186 chars)
9. Server's WhatsApp receives message
10. Reverse decode → decrypt → demux → forward to example.com
11. Response travels back the same way
12. Total visible on WhatsApp: 2-3 messages of "Asian-looking" text
```

---

## 19. Traffic Analysis Resistance

### Padding Strategy

All frames are padded to power-of-2 size buckets:
```
Actual data    Padded to    Wire size
0-128 bytes    128 bytes    128 + overhead
129-256        256          256 + overhead
257-512        512          512 + overhead
513-1024       1024         1024 + overhead
...
32769-65536    65536        65536 + overhead
```

This prevents size-based correlation attacks.

### Timing Obfuscation

```toml
[client.obfuscation]
# Add random delay to each message (milliseconds)
jitter_min = 50
jitter_max = 500
# Batch small packets for up to N ms before sending
batch_window = 200
# Send fake "chaff" messages at random intervals
chaff_enabled = true
chaff_interval_min = 5000   # ms
chaff_interval_max = 30000  # ms
```

### Constant-Rate Mode (Optional)

For maximum traffic analysis resistance, maintain a constant message rate:
```toml
[client.obfuscation]
constant_rate = true
rate = "2/second"  # Exactly 2 messages per second, always
```

When there's no real data, send chaff. When there's excess data, buffer it. This makes the tunnel indistinguishable from idle vs. active.

---

## 20. Legal & Ethical Considerations

### Terms of Service

Using social media platforms as data transports **violates their Terms of Service:**
- WhatsApp: Prohibits automated messaging, reverse engineering, and non-personal use.
- Facebook: Prohibits automated access, scraping, and unauthorized API use.
- Instagram: Same restrictions.

**Account bans are expected.** The social media transports should be treated as ephemeral — accounts will be detected and banned. Plan for account rotation.

### Legal Status

| Jurisdiction | Status | Notes |
|-------------|--------|-------|
| **Most Western countries** | Legal (gray area) | ToS violation ≠ criminal offense in most cases. CFAA (US) risk low after *Van Buren* (2021). |
| **China, Iran, Russia** | Illegal to use | Circumvention tools are restricted. Using them carries risk. |
| **Egypt, Turkey, UAE** | Gray area | VPN use restricted but enforcement varies. |
| **EU** | Legal | Digital rights protections. No anti-circumvention criminal law for personal use. |

### Ethical Guidelines

1. **Open source:** Full transparency. Users can verify there are no backdoors.
2. **Documentation:** Clearly state Umbra is for anti-censorship, not for:
   - Command & control (C2) malware infrastructure
   - Spam/bot operations
   - Harassment or illegal activity
3. **Harm reduction:** Include warnings about ToS violations and account bans.
4. **Responsible disclosure:** If platform vulnerabilities are found during development, consider responsible disclosure.

---

## 21. Glossary

| Term | Definition |
|------|-----------|
| **Transport** | The mechanism for delivering bytes between client and server (TCP, WhatsApp, DNS, etc.) |
| **Tunnel** | The complete encrypted, multiplexed connection between Umbra client and server |
| **Mux / Multiplexer** | System for running multiple logical streams over one transport connection |
| **Stream** | A single logical connection within the multiplexer (maps to one user TCP connection) |
| **Noise Protocol** | Cryptographic framework for building encrypted channels. Used by WireGuard and WhatsApp. |
| **IK Pattern** | Noise handshake pattern where initiator knows responder's static key |
| **Yamux** | Yet Another Multiplexer — stream multiplexing protocol by HashiCorp |
| **Pluggable Transport (PT)** | Tor's specification for swappable obfuscation layers |
| **Bridge** | A Tor relay that's not listed publicly; used to bypass censorship |
| **DPI** | Deep Packet Inspection — technique censors use to identify and block protocols |
| **Domain Fronting** | Using a CDN's domain in TLS SNI while actually connecting to a different backend |
| **Base65536** | Encoding that maps binary data to CJK/Hangul Unicode characters (~1.4 bytes/char) |
| **SOCKS5** | Proxy protocol (RFC 1928) supporting TCP CONNECT and UDP ASSOCIATE |
| **AEAD** | Authenticated Encryption with Associated Data (ChaCha20-Poly1305, AES-GCM) |
| **Forward Secrecy** | Property where compromising long-term keys doesn't reveal past session keys |
| **Chaff** | Fake messages sent to mask traffic patterns |
| **Entry Point** | Python's plugin discovery mechanism (`importlib.metadata.entry_points`) |

---

*This document is the living design reference for Umbra. Update it as the architecture evolves.*
