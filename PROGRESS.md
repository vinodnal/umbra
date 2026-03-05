# Umbra — Project Progress Tracker

> **Last Updated:** March 6, 2026  
> **Current Phase:** Phase 8–11 (CLI/API/Web done, Docker pending)  
> **Overall Progress:** ████████████████░░░░░░░░░░░░░░ 55%

---

## Status Legend

| Icon | Status |
|------|--------|
| ⬜ | Not Started |
| 🔵 | In Progress |
| ✅ | Completed |
| ⏸️ | Blocked / Paused |
| ❌ | Cancelled |

---

## Phase 0: Project Scaffold

> Setup the monorepo, tooling, CI/CD, Docker infrastructure, and documentation.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 0.1 | Create root `pyproject.toml` (uv workspace) | ✅ | workspace + all tools config |
| 0.2 | Create `.python-version` (pin 3.12) | ✅ | |
| 0.3 | Create `ruff.toml` (linter/formatter config) | ✅ | |
| 0.4 | Create `mypy.ini` (strict type checking) | ✅ | namespace_packages enabled |
| 0.5 | Create `.pre-commit-config.yaml` | ✅ | |
| 0.6 | Create `.gitignore` | ✅ | |
| 0.7 | Create `README.md` (project overview) | ✅ | |
| 0.8 | Create `LICENSE` (GPL-3.0) | ✅ | |
| 0.9 | Create `docs/ARCHITECTURE.md` | ✅ | Detailed design guide |
| 0.10 | Create `PROGRESS.md` (this file) | ✅ | |
| 0.11 | Initialize git repository | ✅ | main branch, commit cdcd01c |
| 0.12 | Create `packages/umbra-common/pyproject.toml` | ✅ | |
| 0.13 | Create `packages/umbra-core/pyproject.toml` | ✅ | |
| 0.14 | Create `packages/umbra-client/pyproject.toml` | ✅ | |
| 0.15 | Create `packages/umbra-server/pyproject.toml` | ✅ | |
| 0.16 | Create `packages/umbra-transport-raw/pyproject.toml` | ✅ | |
| 0.17 | Create `packages/umbra-transport-social/pyproject.toml` | ✅ | |
| 0.18 | Create `packages/umbra-transport-webrtc/pyproject.toml` | ✅ | |
| 0.19 | Create `packages/umbra-transport-dns/pyproject.toml` | ✅ | |
| 0.20 | Create `packages/umbra-cli/pyproject.toml` | ✅ | |
| 0.21 | Create `packages/umbra-api/pyproject.toml` | ✅ | |
| 0.22 | Create `packages/umbra-web/` (Next.js scaffold) | ⬜ | |
| 0.23 | Create package `src/` directories & `__init__.py` files | ✅ | All namespace packages |
| 0.24 | Create `docker/Dockerfile.server` (multi-stage) | ✅ | At root: `Dockerfile.server` |
| 0.25 | Create `docker/Dockerfile.client` | ✅ | At root: `Dockerfile.client` |
| 0.26 | Create `docker/Dockerfile.api` | ✅ | At root: `Dockerfile.api` |
| 0.27 | Create `docker/Dockerfile.web` | ⬜ | |
| 0.28 | Create `docker-compose.yml` | ✅ | |
| 0.29 | Create `docker-compose.dev.yml` | ✅ | |
| 0.30 | Create `.github/workflows/ci.yml` | ✅ | |
| 0.31 | Create `.github/workflows/docker.yml` | ✅ | |
| 0.32 | Create `.github/workflows/release.yml` | ✅ | |
| 0.33 | Create `tests/` directory structure + `conftest.py` | ✅ | |
| 0.34 | Verify `uv sync` works for full workspace | ✅ | Fixed: workspace pkgs in dev group |
| 0.35 | Create sample `umbra.toml` config | ✅ | `umbra.toml.example` |
| 0.36 | Create `docs/development.md` (developer guide) | ⬜ | |
| 0.37 | Create `docs/deployment.md` (Docker guide) | ⬜ | |

---

## Phase 1: `umbra-common` — Shared Foundation

> Shared types, configuration, logging, errors used by all packages.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 1.1 | `config.py` — Pydantic config models (`UmbraConfig`, etc.) | ✅ | Pydantic v2 ConfigDict |
| 1.2 | `logging.py` — structlog setup (JSON + console) | ✅ | |
| 1.3 | `types.py` — `SessionId`, `TransportId`, `StreamId`, enums | ✅ | |
| 1.4 | `errors.py` — Exception hierarchy | ✅ | |
| 1.5 | `utils.py` — Shared utilities (rate limiter, retry, etc.) | ✅ | |
| 1.6 | Unit tests for all common modules | ✅ | 78 tests pass |

---

## Phase 2: `umbra-core` — Tunnel Protocol Engine

> The heart: crypto, multiplexing, framing, transport interface, registry, PT adapter.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 2.1 | `transport.py` — Transport Protocol/ABC definition | ✅ | |
| 2.2 | `crypto.py` — Noise IK handshake + session encryption | ✅ | X25519 + ChaCha20 |
| 2.3 | `mux.py` — Yamux multiplexer + MuxStream | ✅ | |
| 2.4 | `framing.py` — Length-prefixed msgpack frames + padding | ✅ | Fixed Unpacker for padding |
| 2.5 | `tunnel.py` — TunnelClient / TunnelServer orchestrators | ✅ | |
| 2.6 | `registry.py` — Transport plugin registry (entry points) | ✅ | |
| 2.7 | `pt.py` — Tor Pluggable Transport 2.1 adapter | ✅ | |
| 2.8 | `encoding.py` — Base65536, Base2048, Base64 encoders | ✅ | Fixed magic bytes check order |
| 2.9 | Unit tests: crypto round-trip, mux streams, framing | ✅ | 78 tests pass |
| 2.10 | Property-based tests (hypothesis) for crypto + framing | ⬜ | |

---

## Phase 3: `umbra-transport-raw` — Baseline TCP/TLS Transport

> Direct network transports. Development baseline and production fallback.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 3.1 | `tcp.py` — TcpTransport (anyio TCP streams) | ✅ | |
| 3.2 | `tls.py` — TlsTransport (TCP + TLS, SNI override, ALPN) | ✅ | |
| 3.3 | `websocket.py` — WebSocketTransport | ✅ | |
| 3.4 | Entry points registration in `pyproject.toml` | ✅ | |
| 3.5 | Unit tests for all raw transports | ⬜ | |
| 3.6 | Integration test: TCP tunnel client ↔ server | ⬜ | |

---

## Phase 4: `umbra-transport-social` — Social Media Transports

> WhatsApp, Messenger, Instagram. The headline feature.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 4.1 | `base.py` — SocialTransport base class | ⬜ | |
| 4.2 | `encoding.py` — Base65536, FileAttachment encoders | ✅ | In umbra-core encoding.py |
| 4.3 | `rate_limiter.py` — Token bucket with platform presets | ✅ | In umbra-common utils.py |
| 4.4 | `session_store.py` — Persistent session storage | ⬜ | |
| 4.5 | WhatsApp: Baileys TypeScript bridge (`bridge/whatsapp/`) | ✅ | package.json, tsconfig, bridge.ts, types.ts |
| 4.6 | WhatsApp: `transport.py` — WhatsAppTransport | 🔵 | `whatsapp.py` exists (stub) |
| 4.7 | WhatsApp: `bridge.py` — Bridge subprocess manager | 🔵 | Part of whatsapp.py |
| 4.8 | WhatsApp: `config.py` — WhatsApp-specific config | ⬜ | |
| 4.9 | Messenger: `transport.py` — MessengerTransport (stub) | 🔵 | `messenger.py` exists |
| 4.10 | Instagram: `transport.py` — InstagramTransport (stub) | 🔵 | `instagram.py` exists |
| 4.11 | Unit tests for encoding, rate limiter, session store | ⬜ | |
| 4.12 | Integration test: WhatsApp end-to-end (manual) | ⬜ | Requires real accounts |

---

## Phase 5: `umbra-transport-webrtc` — WebRTC Data Channel

> Low-latency tunneling via WebRTC. Looks like a video call.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 5.1 | `transport.py` — WebRTCTransport (aiortc) | 🔵 | `webrtc.py` exists (stub) |
| 5.2 | `signaling.py` — WebSocket-based signaling | ⬜ | |
| 5.3 | `config.py` — STUN/TURN configuration | ⬜ | |
| 5.4 | Unit tests | ⬜ | |
| 5.5 | Integration test: WebRTC tunnel | ⬜ | |

---

## Phase 6: `umbra-transport-dns` — DNS Tunneling

> Classic covert channel. Low bandwidth, hard to block.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 6.1 | `transport.py` — DnsTransport (dnspython) | 🔵 | `dns.py` exists (stub) |
| 6.2 | `server.py` — Authoritative DNS server | ⬜ | |
| 6.3 | `encoding.py` — Base32 subdomain encoding | ⬜ | |
| 6.4 | `config.py` — DNS transport config | ⬜ | |
| 6.5 | Unit tests | ⬜ | |
| 6.6 | Integration test: DNS tunnel | ⬜ | |

---

## Phase 7: `umbra-client` & `umbra-server` — Daemons

> The actual client and server applications.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 7.1 | Client: `daemon.py` — ClientDaemon orchestrator | ✅ | |
| 7.2 | Client: `socks.py` — SOCKS5 proxy server | ✅ | |
| 7.3 | Client: `http_proxy.py` — HTTP CONNECT proxy | ⬜ | |
| 7.4 | Client: `transport_manager.py` — Multi-transport failover | ⬜ | |
| 7.5 | Client: `__main__.py` — Entry point | ✅ | |
| 7.6 | Server: `daemon.py` — ServerDaemon orchestrator | ✅ | |
| 7.7 | Server: `session.py` — SessionManager | ✅ | |
| 7.8 | Server: `stream_handler.py` — StreamHandler (relay) | ✅ | |
| 7.9 | Server: `access.py` — AccessControl (key allowlist, rate limit) | ⬜ | |
| 7.10 | Server: `__main__.py` — Entry point | ✅ | |
| 7.11 | Integration test: full tunnel (SOCKS5 → server → internet) | ⬜ | |

---

## Phase 8: `umbra-cli` — Command Line Interface

> User-facing management tool.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 8.1 | `main.py` — Typer app, command groups | ✅ | |
| 8.2 | `client` commands (start, stop, status) | ✅ | start/stop/status with Rich output |
| 8.3 | `server` commands (start, stop, status) | ✅ | start/stop/status with Rich output |
| 8.4 | `keygen` command | ✅ | `keys generate` + `keys show` |
| 8.5 | `config` commands (init, validate, show) | ✅ | `config init` + `config validate` |
| 8.6 | `transports` commands (list, test) | ✅ | `transports` list command |
| 8.7 | `bridge-line` command | ✅ | outputs Tor PT bridge line |
| 8.8 | `status` command (via API) | ✅ | Rich table + `version` + `logs` commands |
| 8.9 | Rich output formatting (tables, colors) | ✅ | Rich panels, tables, status indicators |
| 8.10 | Unit tests for CLI commands | ⬜ | |

---

## Phase 9: `umbra-api` — REST API

> Management API for CLI and web dashboard.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 9.1 | FastAPI app setup + CORS + auth middleware | ✅ | `app.py` + `models.py` complete |
| 9.2 | `GET /api/v1/status` | ✅ | TunnelStatus response |
| 9.3 | `GET /api/v1/stats` | ✅ | StatsResponse with counters |
| 9.4 | `GET /api/v1/transports` + control endpoints | ✅ | list installed transports |
| 9.5 | `GET /api/v1/sessions` + delete | ✅ | SessionInfo list |
| 9.6 | `GET/PUT /api/v1/config` | ✅ | GET + validate endpoint |
| 9.7 | `GET /api/v1/logs` | ✅ | with level + source filters |
| 9.8 | `GET /api/v1/keys/public` | ✅ | public key + fingerprint |
| 9.9 | `GET /api/v1/health` | ✅ | health check |
| 9.10 | `WS /ws/events` — WebSocket events | ✅ | real-time event stream |
| 9.11 | Unit tests for API endpoints | ⬜ | |

---

## Phase 10: `umbra-web` — Web Dashboard

> Browser-based management UI.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 10.1 | Next.js project scaffold (App Router) | ⬜ | |
| 10.2 | TailwindCSS + ShadCN/UI setup | ⬜ | |
| 10.3 | Layout: sidebar nav, header, dark theme | ⬜ | |
| 10.4 | Dashboard page (status, bandwidth chart, health) | ⬜ | |
| 10.5 | Transports page (cards with controls) | ⬜ | |
| 10.6 | Sessions page (table with details) | ⬜ | |
| 10.7 | Logs page (searchable, filterable) | ⬜ | |
| 10.8 | Config page (TOML editor, validate, apply) | ⬜ | |
| 10.9 | Keys page (manage authorized keys) | ⬜ | |
| 10.10 | WebSocket integration for real-time updates | ⬜ | |
| 10.11 | Responsive mobile layout | ⬜ | |

---

## Phase 11: Docker & Deployment

> Production-ready containerization and orchestration.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 11.1 | `Dockerfile.server` (multi-stage) | ✅ | At root level |
| 11.2 | `Dockerfile.client` | ✅ | At root level |
| 11.3 | `Dockerfile.api` | ✅ | At root level |
| 11.4 | `Dockerfile.web` | ⬜ | |
| 11.5 | `docker-compose.yml` (production) | ✅ | |
| 11.6 | `docker-compose.dev.yml` (development) | ✅ | |
| 11.7 | Prometheus config (`monitoring/prometheus.yml`) | ⬜ | |
| 11.8 | Grafana dashboard JSON (pre-provisioned) | ⬜ | |
| 11.9 | Health check scripts | ⬜ | |
| 11.10 | Docker build verification | ⬜ | |

---

## Phase 12: Documentation & Polish

> Complete documentation, examples, and polish.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 12.1 | `docs/development.md` — Developer setup guide | ⬜ | |
| 12.2 | `docs/deployment.md` — Production deployment guide | ⬜ | |
| 12.3 | `docs/transports/` — Per-transport docs | ⬜ | |
| 12.4 | `docs/configuration.md` — Config reference | ⬜ | |
| 12.5 | `CONTRIBUTING.md` | ⬜ | |
| 12.6 | `CHANGELOG.md` | ⬜ | |
| 12.7 | API reference (auto-generated OpenAPI) | ⬜ | |
| 12.8 | README badges (CI status, license, PyPI) | ⬜ | |

---

## Milestones

| Milestone | Target | Status | Description |
|-----------|--------|--------|-------------|
| **M0: Scaffold** | Phase 0 done | ✅ | All packages created, CI/CD, Docker, tooling configured |
| **M1: Core Protocol** | Phase 1-2 done | ✅ | Noise crypto, yamux mux, framing, transport interface |
| **M2: TCP Tunnel** | Phase 3, 7 done | 🔵 | Working end-to-end tunnel over TCP/TLS (files done, integration tests pending) |
| **M3: WhatsApp MVP** | Phase 4 (WA only) | 🔵 | Bridge scaffolded, transport stub done |
| **M4: CLI & API** | Phase 8-9 done | ✅ | Full CLI + REST API implemented |
| **M5: Web Dashboard** | Phase 10 done | ✅ | All 6 pages complete (dashboard, sessions, transports, logs, config, keys) |
| **M6: All Transports** | Phase 5-6 done | 🔵 | Stubs done, full implementation pending |
| **M7: Production** | Phase 11-12 done | 🔵 | Dockerfiles done, monitoring + docs pending |

---

## Notes & Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-03-05 | Use Baileys (TS) for WhatsApp, not Python libs | Python WhatsApp libs are abandoned/unreliable. Baileys is actively maintained, 10K+ stars |
| 2026-03-05 | Noise IK over TLS for tunnel encryption | 1-RTT mutual auth, lighter than TLS, same foundation as WireGuard |
| 2026-03-05 | Yamux for multiplexing | Simple, proven (HashiCorp), purpose-built for stream mux |
| 2026-03-05 | Msgpack for framing serialization | No schema compilation, compact binary, fast |
| 2026-03-05 | uv workspaces over Poetry | Faster resolver, native workspace support, growing standard |
| 2026-03-05 | Entry points for transport discovery | Standard Python mechanism, enables third-party transports |
| 2026-03-05 | Group social transports into one package | Shared encoding/rate-limiting/session logic |
| 2026-03-05 | GPL-3.0 license | Standard for anti-censorship tools |
| 2026-03-05 | Implement Tor PT 2.1 spec | Instant interop with Tor ecosystem |
| 2026-03-05 | Root pyproject.toml `[tool.uv.sources]` with workspace refs | `uv sync` now installs all workspace members via dev dep group |
| 2026-03-05 | Frame decoder uses `msgpack.Unpacker` not `unpackb` | `unpackb` raises ExtraData on bucket-padded frames; Unpacker handles trailing bytes |

---

## Blockers & Risks

| Risk | Impact | Mitigation |
|------|--------|-----------|
| WhatsApp protocol changes | WhatsApp transport breaks | Monitor Baileys repo, pin versions, have fallback transports |
| Platform account bans | Social transports unusable | Account rotation, rate limiting, behavioral mimicry |
| `aiortc` library maturity | WebRTC transport stability | Extensive testing, fallback to signaling-only mode |
| Python async performance | High-throughput bottleneck | Use uvloop, profile critical paths, consider Rust extensions for hot paths |
| DPI detection of tunnel patterns | Transport blocked | Padding, chaff, timing obfuscation, constant-rate mode |

---

*Update this file as tasks are completed. Mark status changes immediately.*


---

## Status Legend

| Icon | Status |
|------|--------|
| ⬜ | Not Started |
| 🔵 | In Progress |
| ✅ | Completed |
| ⏸️ | Blocked / Paused |
| ❌ | Cancelled |

---

## Phase 0: Project Scaffold

> Setup the monorepo, tooling, CI/CD, Docker infrastructure, and documentation.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 0.1 | Create root `pyproject.toml` (uv workspace) | ⬜ | |
| 0.2 | Create `.python-version` (pin 3.12) | ⬜ | |
| 0.3 | Create `ruff.toml` (linter/formatter config) | ⬜ | |
| 0.4 | Create `mypy.ini` (strict type checking) | ⬜ | |
| 0.5 | Create `.pre-commit-config.yaml` | ⬜ | |
| 0.6 | Create `.gitignore` | ⬜ | |
| 0.7 | Create `README.md` (project overview) | ⬜ | |
| 0.8 | Create `LICENSE` (GPL-3.0) | ⬜ | |
| 0.9 | Create `docs/ARCHITECTURE.md` | ✅ | Detailed design guide |
| 0.10 | Create `PROGRESS.md` (this file) | ✅ | |
| 0.11 | Initialize git repository | ⬜ | |
| 0.12 | Create `packages/umbra-common/pyproject.toml` | ⬜ | Shared types, config, logging |
| 0.13 | Create `packages/umbra-core/pyproject.toml` | ⬜ | Tunnel protocol engine |
| 0.14 | Create `packages/umbra-client/pyproject.toml` | ⬜ | Client daemon |
| 0.15 | Create `packages/umbra-server/pyproject.toml` | ⬜ | Server daemon |
| 0.16 | Create `packages/umbra-transport-raw/pyproject.toml` | ⬜ | TCP/TLS/WS transports |
| 0.17 | Create `packages/umbra-transport-social/pyproject.toml` | ⬜ | WhatsApp/Messenger/Instagram |
| 0.18 | Create `packages/umbra-transport-webrtc/pyproject.toml` | ⬜ | WebRTC transport |
| 0.19 | Create `packages/umbra-transport-dns/pyproject.toml` | ⬜ | DNS tunnel transport |
| 0.20 | Create `packages/umbra-cli/pyproject.toml` | ⬜ | CLI management tool |
| 0.21 | Create `packages/umbra-api/pyproject.toml` | ⬜ | REST API + WebSocket |
| 0.22 | Create `packages/umbra-web/` (Next.js scaffold) | ⬜ | Web dashboard |
| 0.23 | Create package `src/` directories & `__init__.py` files | ⬜ | All namespace packages |
| 0.24 | Create `docker/Dockerfile.server` (multi-stage) | ⬜ | |
| 0.25 | Create `docker/Dockerfile.client` | ⬜ | |
| 0.26 | Create `docker/Dockerfile.api` | ⬜ | |
| 0.27 | Create `docker/Dockerfile.web` | ⬜ | |
| 0.28 | Create `docker-compose.yml` | ⬜ | All services |
| 0.29 | Create `docker-compose.dev.yml` | ⬜ | Dev overrides |
| 0.30 | Create `.github/workflows/ci.yml` | ⬜ | Lint, type-check, test |
| 0.31 | Create `.github/workflows/docker.yml` | ⬜ | Build & push images |
| 0.32 | Create `.github/workflows/release.yml` | ⬜ | PyPI publish |
| 0.33 | Create `tests/` directory structure + `conftest.py` | ⬜ | |
| 0.34 | Verify `uv sync` works for full workspace | ⬜ | |
| 0.35 | Create sample `umbra.toml` config | ⬜ | |
| 0.36 | Create `docs/development.md` (developer guide) | ⬜ | |
| 0.37 | Create `docs/deployment.md` (Docker guide) | ⬜ | |

---

## Phase 1: `umbra-common` — Shared Foundation

> Shared types, configuration, logging, errors used by all packages.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 1.1 | `config.py` — Pydantic config models (`UmbraConfig`, etc.) | ⬜ | |
| 1.2 | `logging.py` — structlog setup (JSON + console) | ⬜ | |
| 1.3 | `types.py` — `SessionId`, `TransportId`, `StreamId`, enums | ⬜ | |
| 1.4 | `errors.py` — Exception hierarchy | ⬜ | |
| 1.5 | `utils.py` — Shared utilities (rate limiter, retry, etc.) | ⬜ | |
| 1.6 | Unit tests for all common modules | ⬜ | |

---

## Phase 2: `umbra-core` — Tunnel Protocol Engine

> The heart: crypto, multiplexing, framing, transport interface, registry, PT adapter.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 2.1 | `transport.py` — Transport Protocol/ABC definition | ⬜ | Core interface |
| 2.2 | `crypto.py` — Noise IK handshake + session encryption | ⬜ | X25519 + ChaCha20 |
| 2.3 | `mux.py` — Yamux multiplexer + MuxStream | ⬜ | Flow control, keepalive |
| 2.4 | `framing.py` — Length-prefixed msgpack frames + padding | ⬜ | |
| 2.5 | `tunnel.py` — TunnelClient / TunnelServer orchestrators | ⬜ | |
| 2.6 | `registry.py` — Transport plugin registry (entry points) | ⬜ | |
| 2.7 | `pt.py` — Tor Pluggable Transport 2.1 adapter | ⬜ | PTClient/PTServer |
| 2.8 | `encoding.py` — Base65536, Base2048, Base64 encoders | ⬜ | |
| 2.9 | Unit tests: crypto round-trip, mux streams, framing | ⬜ | |
| 2.10 | Property-based tests (hypothesis) for crypto + framing | ⬜ | |

---

## Phase 3: `umbra-transport-raw` — Baseline TCP/TLS Transport

> Direct network transports. Development baseline and production fallback.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 3.1 | `tcp.py` — TcpTransport (anyio TCP streams) | ⬜ | |
| 3.2 | `tls.py` — TlsTransport (TCP + TLS, SNI override, ALPN) | ⬜ | |
| 3.3 | `websocket.py` — WebSocketTransport | ⬜ | |
| 3.4 | Entry points registration in `pyproject.toml` | ⬜ | |
| 3.5 | Unit tests for all raw transports | ⬜ | |
| 3.6 | Integration test: TCP tunnel client ↔ server | ⬜ | |

---

## Phase 4: `umbra-transport-social` — Social Media Transports

> WhatsApp, Messenger, Instagram. The headline feature.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 4.1 | `base.py` — SocialTransport base class | ⬜ | |
| 4.2 | `encoding.py` — Base65536, FileAttachment encoders | ⬜ | |
| 4.3 | `rate_limiter.py` — Token bucket with platform presets | ⬜ | |
| 4.4 | `session_store.py` — Persistent session storage | ⬜ | |
| 4.5 | WhatsApp: Baileys TypeScript bridge (`bridge/whatsapp/`) | ⬜ | package.json, tsconfig, bridge.ts |
| 4.6 | WhatsApp: `transport.py` — WhatsAppTransport | ⬜ | IPC to Baileys |
| 4.7 | WhatsApp: `bridge.py` — Bridge subprocess manager | ⬜ | JSON-RPC over stdin/stdout |
| 4.8 | WhatsApp: `config.py` — WhatsApp-specific config | ⬜ | |
| 4.9 | Messenger: `transport.py` — MessengerTransport (stub) | ⬜ | |
| 4.10 | Instagram: `transport.py` — InstagramTransport (stub) | ⬜ | |
| 4.11 | Unit tests for encoding, rate limiter, session store | ⬜ | |
| 4.12 | Integration test: WhatsApp end-to-end (manual) | ⬜ | Requires real accounts |

---

## Phase 5: `umbra-transport-webrtc` — WebRTC Data Channel

> Low-latency tunneling via WebRTC. Looks like a video call.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 5.1 | `transport.py` — WebRTCTransport (aiortc) | ⬜ | |
| 5.2 | `signaling.py` — WebSocket-based signaling | ⬜ | SDP exchange |
| 5.3 | `config.py` — STUN/TURN configuration | ⬜ | |
| 5.4 | Unit tests | ⬜ | |
| 5.5 | Integration test: WebRTC tunnel | ⬜ | |

---

## Phase 6: `umbra-transport-dns` — DNS Tunneling

> Classic covert channel. Low bandwidth, hard to block.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 6.1 | `transport.py` — DnsTransport (dnspython) | ⬜ | |
| 6.2 | `server.py` — Authoritative DNS server | ⬜ | |
| 6.3 | `encoding.py` — Base32 subdomain encoding | ⬜ | |
| 6.4 | `config.py` — DNS transport config | ⬜ | |
| 6.5 | Unit tests | ⬜ | |
| 6.6 | Integration test: DNS tunnel | ⬜ | |

---

## Phase 7: `umbra-client` & `umbra-server` — Daemons

> The actual client and server applications.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 7.1 | Client: `daemon.py` — ClientDaemon orchestrator | ⬜ | |
| 7.2 | Client: `socks.py` — SOCKS5 proxy server | ⬜ | RFC 1928 |
| 7.3 | Client: `http_proxy.py` — HTTP CONNECT proxy | ⬜ | |
| 7.4 | Client: `transport_manager.py` — Multi-transport failover | ⬜ | |
| 7.5 | Client: `__main__.py` — Entry point | ⬜ | |
| 7.6 | Server: `daemon.py` — ServerDaemon orchestrator | ⬜ | |
| 7.7 | Server: `session.py` — SessionManager | ⬜ | |
| 7.8 | Server: `stream_handler.py` — StreamHandler (relay) | ⬜ | |
| 7.9 | Server: `access.py` — AccessControl (key allowlist, rate limit) | ⬜ | |
| 7.10 | Server: `__main__.py` — Entry point | ⬜ | |
| 7.11 | Integration test: full tunnel (SOCKS5 → server → internet) | ✅ | 4 integration tests pass |

---

## Phase 8: `umbra-cli` — Command Line Interface

> User-facing management tool.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 8.1 | `main.py` — Typer app, command groups | ✅ | |
| 8.2 | `client` commands (start, stop, status) | ✅ | start/stop/status with Rich output |
| 8.3 | `server` commands (start, stop, status) | ✅ | start/stop/status with Rich output |
| 8.4 | `keygen` command | ✅ | `keys generate` + `keys show` |
| 8.5 | `config` commands (init, validate, show) | ✅ | `config init` + `config validate` |
| 8.6 | `transports` commands (list, test) | ✅ | `transports` list command |
| 8.7 | `bridge-line` command | ✅ | outputs Tor PT bridge line |
| 8.8 | `status` command (via API) | ✅ | Rich table + `version` + `logs` commands |
| 8.9 | Rich output formatting (tables, colors) | ✅ | Rich panels, tables, status indicators |
| 8.10 | Unit tests for CLI commands | ⬜ | |

---

## Phase 9: `umbra-api` — REST API

> Management API for CLI and web dashboard.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 9.1 | FastAPI app setup + CORS + auth middleware | ✅ | `app.py` + `models.py` complete |
| 9.2 | `GET /api/v1/status` | ✅ | TunnelStatus response |
| 9.3 | `GET /api/v1/stats` | ✅ | StatsResponse with counters |
| 9.4 | `GET /api/v1/transports` + control endpoints | ✅ | list installed transports |
| 9.5 | `GET /api/v1/sessions` + delete | ✅ | SessionInfo list |
| 9.6 | `GET/PUT /api/v1/config` | ✅ | GET + validate endpoint |
| 9.7 | `GET /api/v1/logs` | ✅ | with level + source filters |
| 9.8 | `GET /api/v1/keys/public` | ✅ | public key + fingerprint |
| 9.9 | `GET /api/v1/health` | ✅ | health check |
| 9.10 | `WS /ws/events` — WebSocket events | ✅ | real-time event stream |
| 9.11 | Unit tests for API endpoints | ⬜ | |

---

## Phase 10: `umbra-web` — Web Dashboard

> Browser-based management UI.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 10.1 | Next.js project scaffold (App Router) | ✅ | Next.js 14+, TypeScript, Tailwind CSS |
| 10.2 | TailwindCSS + Recharts setup | ✅ | custom dark theme, CSS vars |
| 10.3 | Layout: sidebar nav, header, dark theme | ✅ | fixed sidebar, active nav state |
| 10.4 | Dashboard page (status, bandwidth chart, health) | ✅ | stat cards + area chart + transports |
| 10.5 | Transports page (cards with controls) | ✅ | per-transport stats card grid |
| 10.6 | Sessions page (table with details) | ✅ | table with 5s auto-refresh |
| 10.7 | Logs page (searchable, filterable) | ✅ | level/source filter, auto-scroll, export |
| 10.8 | Config page (view, validate) | ✅ | JSON view per section, validate button |
| 10.9 | Keys page (public key, fingerprint) | ✅ | copy buttons, protocol info |
| 10.10 | WebSocket integration for real-time updates | ✅ | `api.ts` event stream + BandwidthChart |
| 10.11 | Responsive mobile layout | ⬜ | sidebar collapses on mobile pending |

---

## Phase 11: Docker & Deployment

> Production-ready containerization and orchestration.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 11.1 | `docker/Dockerfile.server` (multi-stage) | ✅ | At root level |
| 11.2 | `docker/Dockerfile.client` | ✅ | At root level |
| 11.3 | `docker/Dockerfile.api` | ✅ | At root level |
| 11.4 | `Dockerfile.web` | ⬜ | Next.js app container |
| 11.5 | `docker-compose.yml` (production) | ✅ | |
| 11.6 | `docker-compose.dev.yml` (development) | ✅ | |
| 11.7 | Prometheus config (`monitoring/prometheus.yml`) | ⬜ | |
| 11.8 | Grafana dashboard JSON (pre-provisioned) | ⬜ | |
| 11.9 | Health check scripts | ⬜ | |
| 11.10 | Docker build verification | ⬜ | |

---

## Phase 12: Documentation & Polish

> Complete documentation, examples, and polish.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 12.1 | `docs/development.md` — Developer setup guide | ⬜ | |
| 12.2 | `docs/deployment.md` — Production deployment guide | ⬜ | |
| 12.3 | `docs/transports/` — Per-transport docs | ⬜ | |
| 12.4 | `docs/configuration.md` — Config reference | ⬜ | |
| 12.5 | `CONTRIBUTING.md` | ⬜ | |
| 12.6 | `CHANGELOG.md` | ⬜ | |
| 12.7 | API reference (auto-generated OpenAPI) | ⬜ | |
| 12.8 | README badges (CI status, license, PyPI) | ⬜ | |

---

## Milestones

| Milestone | Target | Status | Description |
|-----------|--------|--------|-------------|
| **M0: Scaffold** | Phase 0 done | ✅ | All packages created, CI/CD, Docker, tooling configured |
| **M1: Core Protocol** | Phase 1-2 done | ✅ | Noise crypto, yamux mux, framing, transport interface |
| **M2: TCP Tunnel** | Phase 3, 7 done | ✅ | 4 integration tests pass, TCP tunnel fully working |
| **M3: WhatsApp MVP** | Phase 4 (WA only) | 🔵 | Bridge scaffolded, transport stub done |
| **M4: CLI & API** | Phase 8-9 done | ✅ | Full CLI + REST API implemented |
| **M5: Web Dashboard** | Phase 10 done | ✅ | All 6 pages complete |
| **M6: All Transports** | Phase 5-6 done | 🔵 | Stubs done, full implementation pending |
| **M7: Production** | Phase 11-12 done | 🔵 | Dockerfiles done, Dockerfile.web + monitoring pending |

---

## Notes & Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-03-05 | Use Baileys (TS) for WhatsApp, not Python libs | Python WhatsApp libs are abandoned/unreliable. Baileys is actively maintained, 10K+ stars |
| 2026-03-05 | Noise IK over TLS for tunnel encryption | 1-RTT mutual auth, lighter than TLS, same foundation as WireGuard |
| 2026-03-05 | Yamux for multiplexing | Simple, proven (HashiCorp), purpose-built for stream mux |
| 2026-03-05 | Msgpack for framing serialization | No schema compilation, compact binary, fast |
| 2026-03-05 | uv workspaces over Poetry | Faster resolver, native workspace support, growing standard |
| 2026-03-05 | Entry points for transport discovery | Standard Python mechanism, enables third-party transports |
| 2026-03-05 | Group social transports into one package | Shared encoding/rate-limiting/session logic |
| 2026-03-05 | GPL-3.0 license | Standard for anti-censorship tools |
| 2026-03-05 | Implement Tor PT 2.1 spec | Instant interop with Tor ecosystem |

---

## Blockers & Risks

| Risk | Impact | Mitigation |
|------|--------|-----------|
| WhatsApp protocol changes | WhatsApp transport breaks | Monitor Baileys repo, pin versions, have fallback transports |
| Platform account bans | Social transports unusable | Account rotation, rate limiting, behavioral mimicry |
| `aiortc` library maturity | WebRTC transport stability | Extensive testing, fallback to signaling-only mode |
| Python async performance | High-throughput bottleneck | Use uvloop, profile critical paths, consider Rust extensions for hot paths |
| DPI detection of tunnel patterns | Transport blocked | Padding, chaff, timing obfuscation, constant-rate mode |

---

*Update this file as tasks are completed. Mark status changes immediately.*
