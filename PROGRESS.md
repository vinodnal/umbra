# Umbra â€” Project Progress Tracker

> **Last Updated:** March 6, 2026  
> **Current Phase:** Phase 8â€“11 (CLI/API/Web done, Docker pending)  
> **Overall Progress:** â–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–ˆâ–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘â–‘ 55%

---

## Status Legend

| Icon | Status |
|------|--------|
| â¬œ | Not Started |
| ðŸ”µ | In Progress |
| âœ… | Completed |
| â¸ï¸ | Blocked / Paused |
| âŒ | Cancelled |

---

## Phase 0: Project Scaffold

> Setup the monorepo, tooling, CI/CD, Docker infrastructure, and documentation.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 0.1 | Create root `pyproject.toml` (uv workspace) | âœ… | workspace + all tools config |
| 0.2 | Create `.python-version` (pin 3.12) | âœ… | |
| 0.3 | Create `ruff.toml` (linter/formatter config) | âœ… | |
| 0.4 | Create `mypy.ini` (strict type checking) | âœ… | namespace_packages enabled |
| 0.5 | Create `.pre-commit-config.yaml` | âœ… | |
| 0.6 | Create `.gitignore` | âœ… | |
| 0.7 | Create `README.md` (project overview) | âœ… | |
| 0.8 | Create `LICENSE` (GPL-3.0) | âœ… | |
| 0.9 | Create `docs/ARCHITECTURE.md` | âœ… | Detailed design guide |
| 0.10 | Create `PROGRESS.md` (this file) | âœ… | |
| 0.11 | Initialize git repository | âœ… | main branch, commit cdcd01c |
| 0.12 | Create `packages/umbra-common/pyproject.toml` | âœ… | |
| 0.13 | Create `packages/umbra-core/pyproject.toml` | âœ… | |
| 0.14 | Create `packages/umbra-client/pyproject.toml` | âœ… | |
| 0.15 | Create `packages/umbra-server/pyproject.toml` | âœ… | |
| 0.16 | Create `packages/umbra-transport-raw/pyproject.toml` | âœ… | |
| 0.17 | Create `packages/umbra-transport-social/pyproject.toml` | âœ… | |
| 0.18 | Create `packages/umbra-transport-webrtc/pyproject.toml` | âœ… | |
| 0.19 | Create `packages/umbra-transport-dns/pyproject.toml` | âœ… | |
| 0.20 | Create `packages/umbra-cli/pyproject.toml` | âœ… | |
| 0.21 | Create `packages/umbra-api/pyproject.toml` | âœ… | |
| 0.22 | Create `packages/umbra-web/` (Next.js scaffold) | âœ… | Next.js 14 + Tailwind + Recharts |
| 0.23 | Create package `src/` directories & `__init__.py` files | âœ… | All namespace packages |
| 0.24 | Create `docker/Dockerfile.server` (multi-stage) | âœ… | At root: `Dockerfile.server` |
| 0.25 | Create `docker/Dockerfile.client` | âœ… | At root: `Dockerfile.client` |
| 0.26 | Create `docker/Dockerfile.api` | âœ… | At root: `Dockerfile.api` |
| 0.27 | Create `docker/Dockerfile.web` | âœ… | At root: `Dockerfile.web` |
| 0.28 | Create `docker-compose.yml` | âœ… | |
| 0.29 | Create `docker-compose.dev.yml` | âœ… | |
| 0.30 | Create `.github/workflows/ci.yml` | âœ… | |
| 0.31 | Create `.github/workflows/docker.yml` | âœ… | |
| 0.32 | Create `.github/workflows/release.yml` | âœ… | |
| 0.33 | Create `tests/` directory structure + `conftest.py` | âœ… | |
| 0.34 | Verify `uv sync` works for full workspace | âœ… | Fixed: workspace pkgs in dev group |
| 0.35 | Create sample `umbra.toml` config | âœ… | `umbra.toml.example` |
| 0.36 | Create `docs/development.md` (developer guide) | ✅ | |
| 0.37 | Create `docs/deployment.md` (Docker guide) | ✅ | |

---

## Phase 1: `umbra-common` â€” Shared Foundation

> Shared types, configuration, logging, errors used by all packages.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 1.1 | `config.py` â€” Pydantic config models (`UmbraConfig`, etc.) | âœ… | Pydantic v2 ConfigDict |
| 1.2 | `logging.py` â€” structlog setup (JSON + console) | âœ… | |
| 1.3 | `types.py` â€” `SessionId`, `TransportId`, `StreamId`, enums | âœ… | |
| 1.4 | `errors.py` â€” Exception hierarchy | âœ… | |
| 1.5 | `utils.py` â€” Shared utilities (rate limiter, retry, etc.) | âœ… | |
| 1.6 | Unit tests for all common modules | âœ… | 78 tests pass |

---

## Phase 2: `umbra-core` â€” Tunnel Protocol Engine

> The heart: crypto, multiplexing, framing, transport interface, registry, PT adapter.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 2.1 | `transport.py` â€” Transport Protocol/ABC definition | âœ… | |
| 2.2 | `crypto.py` â€” Noise IK handshake + session encryption | âœ… | X25519 + ChaCha20 |
| 2.3 | `mux.py` â€” Yamux multiplexer + MuxStream | âœ… | |
| 2.4 | `framing.py` â€” Length-prefixed msgpack frames + padding | âœ… | Fixed Unpacker for padding |
| 2.5 | `tunnel.py` â€” TunnelClient / TunnelServer orchestrators | âœ… | |
| 2.6 | `registry.py` â€” Transport plugin registry (entry points) | âœ… | |
| 2.7 | `pt.py` â€” Tor Pluggable Transport 2.1 adapter | âœ… | |
| 2.8 | `encoding.py` â€” Base65536, Base2048, Base64 encoders | âœ… | Fixed magic bytes check order |
| 2.9 | Unit tests: crypto round-trip, mux streams, framing | âœ… | 78 tests pass |
| 2.10 | Property-based tests (hypothesis) for crypto + framing | â¬œ | |

---

## Phase 3: `umbra-transport-raw` â€” Baseline TCP/TLS Transport

> Direct network transports. Development baseline and production fallback.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 3.1 | `tcp.py` â€” TcpTransport (anyio TCP streams) | âœ… | |
| 3.2 | `tls.py` â€” TlsTransport (TCP + TLS, SNI override, ALPN) | âœ… | |
| 3.3 | `websocket.py` â€” WebSocketTransport | âœ… | |
| 3.4 | Entry points registration in `pyproject.toml` | âœ… | |
| 3.5 | Unit tests for all raw transports | â¬œ | |
| 3.6 | Integration test: TCP tunnel client â†” server | â¬œ | |

---

## Phase 4: `umbra-transport-social` â€” Social Media Transports

> WhatsApp, Messenger, Instagram. The headline feature.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 4.1 | `base.py` â€” SocialTransport base class | â¬œ | |
| 4.2 | `encoding.py` â€” Base65536, FileAttachment encoders | âœ… | In umbra-core encoding.py |
| 4.3 | `rate_limiter.py` â€” Token bucket with platform presets | âœ… | In umbra-common utils.py |
| 4.4 | `session_store.py` â€” Persistent session storage | â¬œ | |
| 4.5 | WhatsApp: Baileys TypeScript bridge (`bridge/whatsapp/`) | âœ… | package.json, tsconfig, bridge.ts, types.ts |
| 4.6 | WhatsApp: `transport.py` â€” WhatsAppTransport | ðŸ”µ | `whatsapp.py` exists (stub) |
| 4.7 | WhatsApp: `bridge.py` â€” Bridge subprocess manager | ðŸ”µ | Part of whatsapp.py |
| 4.8 | WhatsApp: `config.py` â€” WhatsApp-specific config | â¬œ | |
| 4.9 | Messenger: `transport.py` â€” MessengerTransport (stub) | ðŸ”µ | `messenger.py` exists |
| 4.10 | Instagram: `transport.py` â€” InstagramTransport (stub) | ðŸ”µ | `instagram.py` exists |
| 4.11 | Unit tests for encoding, rate limiter, session store | â¬œ | |
| 4.12 | Integration test: WhatsApp end-to-end (manual) | â¬œ | Requires real accounts |

---

## Phase 5: `umbra-transport-webrtc` â€” WebRTC Data Channel

> Low-latency tunneling via WebRTC. Looks like a video call.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 5.1 | `transport.py` â€” WebRTCTransport (aiortc) | âœ… | Full aiortc impl with lazy imports |
| 5.2 | `signaling.py` â€” WebSocket-based signaling | âœ… | aiohttp HTTP signaling server |
| 5.3 | `config.py` â€” STUN/TURN configuration | â¬œ | |
| 5.4 | Unit tests | â¬œ | |
| 5.5 | Integration test: WebRTC tunnel | â¬œ | |

---

## Phase 6: `umbra-transport-dns` â€” DNS Tunneling

> Classic covert channel. Low bandwidth, hard to block.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 6.1 | `transport.py` â€” DnsTransport (dnspython) | âœ… | HELO/upstream/downstream/poll impl |
| 6.2 | `server.py` â€” Authoritative DNS server | âœ… | asyncio UDP, session mgmt, reassembly |
| 6.3 | `encoding.py` â€” Base32 subdomain encoding | â¬œ | |
| 6.4 | `config.py` â€” DNS transport config | â¬œ | |
| 6.5 | Unit tests | â¬œ | |
| 6.6 | Integration test: DNS tunnel | â¬œ | |

---

## Phase 7: `umbra-client` & `umbra-server` â€” Daemons

> The actual client and server applications.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 7.1 | Client: `daemon.py` â€” ClientDaemon orchestrator | âœ… | |
| 7.2 | Client: `socks.py` â€” SOCKS5 proxy server | âœ… | |
| 7.3 | Client: `http_proxy.py` â€” HTTP CONNECT proxy | â¬œ | |
| 7.4 | Client: `transport_manager.py` â€” Multi-transport failover | â¬œ | |
| 7.5 | Client: `__main__.py` â€” Entry point | âœ… | |
| 7.6 | Server: `daemon.py` â€” ServerDaemon orchestrator | âœ… | |
| 7.7 | Server: `session.py` â€” SessionManager | âœ… | |
| 7.8 | Server: `stream_handler.py` â€” StreamHandler (relay) | âœ… | |
| 7.9 | Server: `access.py` â€” AccessControl (key allowlist, rate limit) | â¬œ | |
| 7.10 | Server: `__main__.py` â€” Entry point | âœ… | |
| 7.11 | Integration test: full tunnel (SOCKS5 â†’ server â†’ internet) | â¬œ | |

---

## Phase 8: `umbra-cli` â€” Command Line Interface

> User-facing management tool.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 8.1 | `main.py` â€” Typer app, command groups | âœ… | |
| 8.2 | `client` commands (start, stop, status) | âœ… | start/stop/status with Rich output |
| 8.3 | `server` commands (start, stop, status) | âœ… | start/stop/status with Rich output |
| 8.4 | `keygen` command | âœ… | `keys generate` + `keys show` |
| 8.5 | `config` commands (init, validate, show) | âœ… | `config init` + `config validate` |
| 8.6 | `transports` commands (list, test) | âœ… | `transports` list command |
| 8.7 | `bridge-line` command | âœ… | outputs Tor PT bridge line |
| 8.8 | `status` command (via API) | âœ… | Rich table + `version` + `logs` commands |
| 8.9 | Rich output formatting (tables, colors) | âœ… | Rich panels, tables, status indicators |
| 8.10 | Unit tests for CLI commands | â¬œ | |

---

## Phase 9: `umbra-api` â€” REST API

> Management API for CLI and web dashboard.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 9.1 | FastAPI app setup + CORS + auth middleware | âœ… | `app.py` + `models.py` complete |
| 9.2 | `GET /api/v1/status` | âœ… | TunnelStatus response |
| 9.3 | `GET /api/v1/stats` | âœ… | StatsResponse with counters |
| 9.4 | `GET /api/v1/transports` + control endpoints | âœ… | list installed transports |
| 9.5 | `GET /api/v1/sessions` + delete | âœ… | SessionInfo list |
| 9.6 | `GET/PUT /api/v1/config` | âœ… | GET + validate endpoint |
| 9.7 | `GET /api/v1/logs` | âœ… | with level + source filters |
| 9.8 | `GET /api/v1/keys/public` | âœ… | public key + fingerprint |
| 9.9 | `GET /api/v1/health` | âœ… | health check |
| 9.10 | `WS /ws/events` â€” WebSocket events | âœ… | real-time event stream |
| 9.11 | Unit tests for API endpoints | â¬œ | |

---

## Phase 10: `umbra-web` â€” Web Dashboard

> Browser-based management UI.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 10.1 | Next.js project scaffold (App Router) | âœ… | Next.js 14+, TypeScript, Tailwind CSS |
| 10.2 | TailwindCSS + Recharts setup | âœ… | custom dark theme, CSS vars |
| 10.3 | Layout: sidebar nav, header, dark theme | âœ… | fixed sidebar, active nav state |
| 10.4 | Dashboard page (status, bandwidth chart, health) | âœ… | stat cards + area chart + transports |
| 10.5 | Transports page (cards with controls) | âœ… | per-transport stats card grid |
| 10.6 | Sessions page (table with details) | âœ… | table with 5s auto-refresh |
| 10.7 | Logs page (searchable, filterable) | âœ… | level/source filter, auto-scroll, export |
| 10.8 | Config page (view, validate) | âœ… | JSON view per section, validate button |
| 10.9 | Keys page (public key, fingerprint) | âœ… | copy buttons, protocol info |
| 10.10 | WebSocket integration for real-time updates | âœ… | `api.ts` event stream + BandwidthChart |
| 10.11 | Responsive mobile layout | â¬œ | sidebar collapses on mobile pending |

---

## Phase 11: Docker & Deployment

> Production-ready containerization and orchestration.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 11.1 | `Dockerfile.server` (multi-stage) | âœ… | At root level |
| 11.2 | `Dockerfile.client` | âœ… | At root level |
| 11.3 | `Dockerfile.api` | âœ… | At root level |
| 11.4 | `Dockerfile.web` | âœ… | multi-stage Next.js standalone image |
| 11.5 | `docker-compose.yml` (production) | âœ… | |
| 11.6 | `docker-compose.dev.yml` (development) | âœ… | |
| 11.7 | Prometheus config (`deploy/prometheus.yml`) | ✅ | Scrapes server + api every 15s |
| 11.8 | Grafana dashboard JSON (pre-provisioned) | ✅ | umbra-overview.json auto-provisioned |
| 11.9 | Health check scripts | â¬œ | |
| 11.10 | Docker build verification | â¬œ | |

---

## Phase 12: Documentation & Polish

> Complete documentation, examples, and polish.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 12.1 | `docs/development.md` â€” Developer setup guide | âœ… | |
| 12.2 | `docs/deployment.md` â€” Production deployment guide | âœ… | |
| 12.3 | `docs/transports/` â€” Per-transport docs | â¬œ | |
| 12.4 | `docs/configuration.md` â€” Config reference | â¬œ | |
| 12.5 | `CONTRIBUTING.md` | âœ… | |
| 12.6 | `CHANGELOG.md` | âœ… | |
| 12.7 | API reference (auto-generated OpenAPI) | â¬œ | |
| 12.8 | README badges (CI status, license, PyPI) | â¬œ | |

---

## Milestones

| Milestone | Target | Status | Description |
|-----------|--------|--------|-------------|
| **M0: Scaffold** | Phase 0 done | âœ… | All packages created, CI/CD, Docker, tooling configured |
| **M1: Core Protocol** | Phase 1-2 done | âœ… | Noise crypto, yamux mux, framing, transport interface |
| **M2: TCP Tunnel** | Phase 3, 7 done | ðŸ”µ | Working end-to-end tunnel over TCP/TLS (files done, integration tests pending) |
| **M3: WhatsApp MVP** | Phase 4 (WA only) | ðŸ”µ | Bridge scaffolded, transport stub done |
| **M4: CLI & API** | Phase 8-9 done | âœ… | Full CLI + REST API implemented |
| **M5: Web Dashboard** | Phase 10 done | âœ… | All 6 pages complete (dashboard, sessions, transports, logs, config, keys) |
| **M6: All Transports** | Phase 5-6 done | ðŸ”µ | Stubs done, full implementation pending |
| **M7: Production** | Phase 11-12 done | ðŸ”µ | Dockerfiles done, monitoring + docs pending |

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
