# Changelog

All notable changes to Umbra are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- WebRTC signaling server (`umbra-transport-webrtc`) for SDP/ICE exchange via `aiohttp`.
- DNS tunnel authoritative server (`umbra-transport-dns`) with asyncio UDP protocol,
  session management, and upstream fragment reassembly.
- Grafana pre-built "Umbra Overview" dashboard provisioned automatically.
- `docs/development.md` — developer setup, testing, and transport authoring guide.
- `docs/deployment.md` — production deployment, TLS, DNS NS setup, scaling.
- `CONTRIBUTING.md` — contribution workflow, code style, and commit conventions.

### Changed
- DNS transport (`dns.py`): replaced stub with full HELO/upstream/downstream/poll
  implementation using base32hex encoding and direct `dns.query.udp()` calls.
- WebRTC transport (`webrtc.py`): replaced stub with full `aiortc` implementation;
  lazy imports provide clear `TransportError` when `aiortc` is not installed.

---

## [0.1.0] — 2024-01-01

### Added
- **umbra-common**: shared Pydantic v2 config models, `structlog` logging helpers,
  and `UmbraError` exception hierarchy.
- **umbra-core**: `Transport` protocol ABC, `BaseTransport`, Noise IK key exchange
  and session encryption, yamux stream multiplexer, msgpack+padding framing,
  Pluggable Transport 2.1 adapter, and transport registry via entry points.
- **umbra-client**: SOCKS5 and HTTP CONNECT proxy daemon; connects to upstream
  Umbra server over any registered transport.
- **umbra-server**: relay daemon accepting tunnel connections and forwarding to
  destination; TOML config, key management.
- **umbra-transport-raw**: TCP, TLS, and WebSocket transport implementations.
- **umbra-transport-social**: WhatsApp (Baileys Node.js bridge), Messenger, and
  Instagram transport stubs.
- **umbra-transport-webrtc**: WebRTC data channel transport (aiortc, lazy import).
- **umbra-transport-dns**: DNS tunneling transport (dnspython, base32hex encoding,
  direct UDP queries).
- **umbra-cli**: `typer` + `rich` CLI with `start`, `stop`, `status`, `keygen`,
  `config`, and `transport` sub-commands.
- **umbra-api**: FastAPI REST API with WebSocket event stream; endpoints for
  sessions, streams, transports, metrics, and config.
- **umbra-web**: Next.js 14 App Router dashboard with Overview, Tunnels, Transports,
  Logs, Metrics, and Settings pages.
- Docker Compose stack: `umbra-server`, `umbra-api`, `umbra-web`, `prometheus`,
  `grafana`, `caddy`.
- Prometheus scrape config and Grafana datasource + dashboard provisioning.
- 78 unit tests + 4 integration tests (all passing).

---

[Unreleased]: https://github.com/vinodnal/umbra/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/vinodnal/umbra/releases/tag/v0.1.0
[0.1.0]: https://github.com/your-org/umbra/releases/tag/v0.1.0
