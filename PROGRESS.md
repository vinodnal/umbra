# Umbra — Project Progress Tracker

> **Last Updated:** March 11, 2026
> **Current Phase:** Phase 4 (Messenger/Instagram stubs), completed: WhatsApp, Twitter, Docker scripts, health checks, CI/CD audit, Docker uv pin fix
> **Overall Progress:** ██████████████████████░░░░░░░ 67%

---

## Status Legend

| Icon | Status |
|------|--------|
| ⬜ | Not Started |
| 🔵 | In Progress |
| ✅ | Completed |
| â¸ï¸ | Blocked / Paused |
| âŒ | Cancelled |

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
| 0.22 | Create `packages/umbra-web/` (Next.js scaffold) | ✅ | Next.js 14 + Tailwind + Recharts |
| 0.23 | Create package `src/` directories & `__init__.py` files | ✅ | All namespace packages |
| 0.24 | Create `docker/Dockerfile.server` (multi-stage) | ✅ | At root: `Dockerfile.server` |
| 0.25 | Create `docker/Dockerfile.client` | ✅ | At root: `Dockerfile.client` |
| 0.26 | Create `docker/Dockerfile.api` | ✅ | At root: `Dockerfile.api` |
| 0.27 | Create `docker/Dockerfile.web` | ✅ | At root: `Dockerfile.web` |
| 0.28 | Create `docker-compose.yml` | ✅ | |
| 0.29 | Create `docker-compose.dev.yml` | ✅ | |
| 0.30 | Create `.github/workflows/ci.yml` | ✅ | |
| 0.31 | Create `.github/workflows/docker.yml` | ✅ | |
| 0.32 | Create `.github/workflows/release.yml` | ✅ | |
| 0.33 | Create `tests/` directory structure + `conftest.py` | ✅ | |
| 0.34 | Verify `uv sync` works for full workspace | ✅ | Fixed: workspace pkgs in dev group |
| 0.35 | Create sample `umbra.toml` config | ✅ | `umbra.toml.example` |
| 0.36 | Create `docs/development.md` (developer guide) | ✅ | |
| 0.37 | Create `docs/deployment.md` (Docker guide) | ✅ | |
| 0.38 | Add `cliff.toml` (git-cliff changelog config) | ✅ | Maps Conventional Commit types to Keep-a-Changelog sections |
| 0.39 | Add `[tool.commitizen]` to root `pyproject.toml` | ✅ | semver, `major_version_zero`, `version_files` for all 11 packages |
| 0.40 | Add `commitizen>=4.1` to dev deps + `uv sync` | ✅ | `cz bump`, `cz commit`, `cz check` available |
| 0.41 | Add commitizen `commit-msg` hook to `.pre-commit-config.yaml` | ✅ | Validates every local commit against Conventional Commits |
| 0.42 | Create `.github/workflows/bump.yml` (Bump Version workflow) | ✅ | Manual trigger: cz bump → git-cliff → amend + tag → push |
| 0.43 | Rewrite `.github/workflows/release.yml` | ✅ | Tests → build all packages → GitHub Release with artifacts |
| 0.44 | Add `commitlint` job to `.github/workflows/ci.yml` | ✅ | Validates all PR commit messages via `cz check --rev-range` |
| 0.45 | CI/CD audit: healthchecks, pnpm, dependabot, templates | ✅ | Full audit pass — see March 10 2026 changes |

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
| 1.7 | `ConfigManager` — load/save/reload/update singleton + transport config discovery | ✅ | `init_config_manager()` / `get_config_manager()` |
| 1.8 | Tests for `ConfigManager`, `_deep_merge`, `_diff_config`, singleton helpers | ✅ | 37 new tests added |
| 1.9 | Config schema: `HostPort`/`RateLimit`/`SocialEncoding` Annotated types + `Literal` fields + `Field(description, ge, le)` on all fields | ✅ | feat/config-manager |
| 1.10 | Config schema: cross-field `@model_validator` on `UmbraConfig` (server.listen, api_key) | ✅ | feat/config-manager |
| 1.11 | API: `ConfigFieldSchema` extended with `pattern`/`minimum`/`maximum`; fallback PUT validation | ✅ | feat/config-manager |
| 1.12 | Tests: `TestConfigSchema`, `TestCrossFieldValidation` (test_common.py) + `TestSchemaEnrichment` (test_api.py) + smoke scaffold | ✅ | feat/config-manager |
| 1.13 | Settings: `UmbraSettings` (pydantic-settings) replaces `_apply_env_overrides`; nested key support via `UMBRA_<SECTION>__<KEY>` | ✅ | feat/config-manager |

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
| 2.10 | Property-based tests (hypothesis) for crypto + framing | ✅ | |

---

## Phase 3: `umbra-transport-raw` — Baseline TCP/TLS Transport

> Direct network transports. Development baseline and production fallback.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 3.1 | `tcp.py` — TcpTransport (anyio TCP streams) | ✅ | |
| 3.2 | `tls.py` — TlsTransport (TCP + TLS, SNI override, ALPN) | ✅ | |
| 3.3 | `websocket.py` — WebSocketTransport | ✅ | |
| 3.4 | Entry points registration in `pyproject.toml` | ✅ | |
| 3.5 | Unit tests for all raw transports | ✅ | TCP/TLS/WebSocket (test_raw_transports.py) |
| 3.6 | Integration test: TCP tunnel client ↔ server | ✅ | 4 tests: handshake, multi-stream, auth, sequential clients |

---

## Phase 4: `umbra-transport-social` — Social Media Transports

> WhatsApp, Messenger, Instagram. The headline feature.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 4.1 | `base.py` — SocialTransport base class | ✅ | |
| 4.2 | `encoding.py` — Base65536, FileAttachment encoders | ✅ | In umbra-core encoding.py |
| 4.3 | `rate_limiter.py` — Token bucket with platform presets | ✅ | In umbra-common utils.py |
| 4.4 | `session_store.py` — Persistent session storage | ✅ | |
| 4.5 | WhatsApp: Baileys TypeScript bridge (`bridge/whatsapp/`) | ✅ | package.json, tsconfig, bridge.ts, types.ts |
| 4.6 | WhatsApp: `whatsapp.py` — WhatsAppTransport | ✅ | subprocess IPC + full request/response correlation via anyio.Event |
| 4.7 | WhatsApp: `bridge.py` — Bridge subprocess manager | ✅ | Integrated into whatsapp.py |
| 4.8 | WhatsApp: `config.py` — WhatsApp-specific config | ✅ | |
| 4.9 | Messenger: `messenger.py` — MessengerTransport (stub) | 🔵 | `messenger.py` exists; all methods raise TransportError |
| 4.10 | Instagram: `instagram.py` — InstagramTransport (stub) | 🔵 | `instagram.py` exists; all methods raise TransportError |
| 4.11 | Twitter/X: `twitter.py` — TwitterTransport (twikit) | 🔵 | Full impl; requires `twikit>=2.3`, poll-based recv |
| 4.12 | Twitter/X: `TwitterConfig` + entry point registration | ✅ | `config.py`, `pyproject.toml`, `umbra-common/config.py` |
| 4.13 | Unit tests for encoding, rate limiter, session store | ✅ | |
| 4.14 | Unit tests for TwitterConfig + TwitterTransport | ✅ | `test_social.py` — twikit mocked |
| 4.15 | Integration test: WhatsApp end-to-end (manual) | ⬜ | Requires real accounts |
| 4.16 | Integration test: Twitter/X end-to-end (manual) | ⬜ | Requires real accounts |

---

## Phase 5: `umbra-transport-webrtc` — WebRTC Data Channel

> Low-latency tunneling via WebRTC. Looks like a video call.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 5.1 | `webrtc.py` — WebRTCTransport (aiortc) | ✅ | Full aiortc impl with lazy imports |
| 5.2 | `signaling.py` — WebSocket-based signaling | ✅ | aiohttp HTTP signaling server |
| 5.3 | `config.py` — STUN/TURN configuration | ✅ | |
| 5.4 | Unit tests | ✅ | 20 tests: config models, transport init, error paths |
| 5.5 | Integration test: WebRTC tunnel | ✅ | |

---

## Phase 6: `umbra-transport-dns` — DNS Tunneling

> Classic covert channel. Low bandwidth, hard to block.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 6.1 | `dns.py` — DnsTransport (dnspython) | ✅ | HELO/upstream/downstream/poll impl |
| 6.2 | `server.py` — Authoritative DNS server | ✅ | asyncio UDP, session mgmt, reassembly |
| 6.3 | `encoding.py` — Base32 subdomain encoding | ✅ | |
| 6.4 | `config.py` — DNS transport config | ✅ | |
| 6.5 | Unit tests | ✅ | |
| 6.6 | Integration test: DNS tunnel | ✅ | |

---

## Phase 7: `umbra-client` & `umbra-server` — Daemons

> The actual client and server applications.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 7.1 | Client: `daemon.py` — ClientDaemon orchestrator | ✅ | |
| 7.2 | Client: `socks.py` — SOCKS5 proxy server | ✅ | |
| 7.3 | Client: `http_proxy.py` — HTTP CONNECT proxy | ✅ | |
| 7.4 | Client: `transport_manager.py` — Multi-transport failover | ✅ | |
| 7.5 | Client: `__main__.py` — Entry point | ✅ | |
| 7.6 | Server: `daemon.py` — ServerDaemon orchestrator | ✅ | |
| 7.7 | Server: `session.py` — SessionManager | ✅ | |
| 7.8 | Server: `stream_handler.py` — StreamHandler (relay) | ✅ | |
| 7.9 | Server: `access.py` — AccessControl (key allowlist, rate limit) | ✅ | |
| 7.10 | Server: `__main__.py` — Entry point | ✅ | |
| 7.11 | Integration test: full tunnel (SOCKS5 → server → internet) | ✅ | |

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
| 8.6 | `transports` commands (list, enable, disable, restart, stats, configure) | ✅ | Full transport control subcommand group |
| 8.7 | `bridge-line` command | ✅ | outputs Tor PT bridge line |
| 8.8 | `status` command (via API) | ✅ | Rich table + `version` + `logs` commands |
| 8.9 | Rich output formatting (tables, colors) | ✅ | Rich panels, tables, status indicators |
| 8.10 | Unit tests for CLI commands | ✅ | test_cli.py: config/keys/transports/status |
| 8.11 | `umbra dev` subcommand group | ✅ | setup/up/down/ps/logs/restart/test/lint/typecheck/build/doctor; refactored into `dev/` subpackage (`_const`, `_errors`, `_proc`, `_pm2`, `_logs`, `_setup`, `_commands`); PM2 backend for process management with crash-restart; psutil for process/port inspection |
| 8.12 | Unified logging: `_TeeStream` file sink + `umbra logs` redesign | ✅ | `configure_logging(file=)` writes to file+stderr; `umbra logs` supports `--source file\|api\|auto`, `--follow`, `--file`; `umbra dev logs` uses `general.log.file` from TOML with `.umbra-dev-logs` fallback; TTY-aware, ANSI-sanitized, injection-safe output |

---

## Phase 9: `umbra-api` — REST API

> Management API for CLI and web dashboard.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 9.1 | FastAPI app setup + CORS + auth middleware | ✅ | `app.py` + `models.py` complete |
| 9.2 | `GET /api/v1/status` | ✅ | TunnelStatus response |
| 9.3 | `GET /api/v1/stats` | ✅ | StatsResponse with counters |
| 9.4 | `GET /api/v1/transports` + control endpoints | ✅ | list, detail, enable, disable, restart, get/put config |
| 9.5 | `GET /api/v1/sessions` + delete | ✅ | SessionInfo list |
| 9.6 | `GET/PUT /api/v1/config` | ✅ | GET + PUT (edit & save to file) + validate |
| 9.7 | `GET /api/v1/logs` | ✅ | with level + source filters |
| 9.8 | `GET /api/v1/keys/public` | ✅ | public key + fingerprint |
| 9.9 | `GET /api/v1/health` | ✅ | health check |
| 9.10 | `WS /ws/events` — WebSocket events | ✅ | real-time event stream |
| 9.11 | Unit tests for API endpoints | ✅ | test_api.py: all endpoint groups + auth + transport control + config update |

---

## Phase 10: `umbra-web` — Web Dashboard

> Browser-based management UI.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 10.1 | Next.js project scaffold (App Router) | ✅ | Next.js 14+, TypeScript, Tailwind CSS |
| 10.2 | TailwindCSS + Recharts setup | ✅ | custom dark theme, CSS vars |
| 10.3 | Layout: sidebar nav, header, dark theme | ✅ | fixed sidebar, active nav state |
| 10.4 | Dashboard page (status, bandwidth chart, health) | ✅ | stat cards + area chart + transports |
| 10.5 | Transports page (cards with controls) | ✅ | enable/disable/restart buttons + per-transport config dialog |
| 10.6 | Sessions page (table with details) | ✅ | table with 5s auto-refresh |
| 10.7 | Logs page (searchable, filterable) | ✅ | level/source filter, auto-scroll, export |
| 10.8 | Config page (view, validate, edit) | ✅ | JSON view + validate + inline TOML editor with save |
| 10.9 | Keys page (public key, fingerprint) | ✅ | copy buttons, protocol info |
| 10.10 | WebSocket integration for real-time updates | ✅ | `api.ts` event stream + BandwidthChart |
| 10.11 | Responsive mobile layout | ✅ | DashboardShell: hamburger menu, slide-in sidebar, backdrop overlay |

---

## Phase 11: Docker & Deployment

> Production-ready containerization and orchestration.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 11.1 | `Dockerfile.server` (multi-stage) | ✅ | At root level |
| 11.2 | `Dockerfile.client` | ✅ | At root level |
| 11.3 | `Dockerfile.api` | ✅ | At root level |
| 11.4 | `Dockerfile.web` | ✅ | multi-stage Next.js standalone image |
| 11.5 | `docker-compose.yml` (production) | ✅ | |
| 11.6 | `docker-compose.dev.yml` (development) | ✅ | |
| 11.7 | Prometheus config (`deploy/prometheus.yml`) | ✅ | Scrapes server + api every 15s |
| 11.8 | Grafana dashboard JSON (pre-provisioned) | ✅ | umbra-overview.json auto-provisioned |
| 11.9 | Health check scripts | ✅ | `scripts/healthcheck-{api,server,web,all}.sh` |
| 11.10 | Docker build verification | ✅ | `scripts/verify-docker-builds.sh` + `.ps1` |

---

## Phase 12: Documentation & Polish

> Complete documentation, examples, and polish.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 12.1 | `docs/development.md` — Developer setup guide | ✅ | Updated for unified `umbra dev` CLI |
| 12.2 | `docs/deployment.md` — Production deployment guide | ✅ | |
| 12.3 | `docs/transports/` — Per-transport docs | ✅ | README + tcp/tls/ws/webrtc/dns/whatsapp.md |
| 12.4 | `docs/configuration.md` — Config reference | ✅ | All sections + env vars + security notes |
| 12.5 | `CONTRIBUTING.md` | ✅ | Rewritten Commit Messages + Release Process sections with full automation guide |
| 12.6 | `CHANGELOG.md` | ✅ | Footer fixed; owned by git-cliff going forward — never edit manually |
| 12.7 | API reference (auto-generated OpenAPI) | ✅ | docs/api-reference.md — all endpoints, WebSocket events, examples |
| 12.8 | README badges (CI status, license, PyPI) | ✅ | CI, Docker, GPL, Python, Ruff, mypy, Codecov |
| 12.9 | `docs/development.md` versioning & commit sections | ✅ | Conventional Commits guide, cz/cliff command reference, release flow diagram |

---

## Milestones

| Milestone | Target | Status | Description |
|-----------|--------|--------|-------------|
| **M0: Scaffold** | Phase 0 done | ✅ | All packages created, CI/CD, Docker, tooling configured |
| **M1: Core Protocol** | Phase 1-2 done | ✅ | Noise crypto, yamux mux, framing, transport interface |
| **M2: TCP Tunnel** | Phase 3, 7 done | ✅ | End-to-end TCP/TLS tunnel with SOCKS5 proxy and integration tests completeng) |
| **M3: WhatsApp MVP** | Phase 4 (WA only) | ✅ | Bridge functional; IPC response tracking complete |
| **M4: CLI & API** | Phase 8-9 done | ✅ | Full CLI + REST API implemented |
| **M5: Web Dashboard** | Phase 10 done | ✅ | All 6 pages complete (dashboard, sessions, transports, logs, config, keys) |
| **M6: All Transports** | Phase 5-6 done | 🔵 | Stubs done, full implementation pending |
| **M7: Production** | Phase 11-12 done | ✅ | Health checks, transport docs, config docs, API reference, README badges, Docker verify, mobile layout |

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
| 2026-03-06 | Unified `umbra dev` subcommand group | Replaces scripts/dev.ps1 + scripts/dev_setup.py; handles setup/start/stop/logs/test/lint/build from one entry point |
| 2026-03-07 | Commitizen + git-cliff for automated releases | Eliminates manual version bumps and changelog edits; `cz bump` + `git-cliff` keep all 11 version files in sync from a single command |
| 2026-03-07 | `major_version_zero = true` in commitizen config | Breaking changes bump MINOR (not MAJOR) while project is 0.x; remove when promoting to 1.0.0 |
| 2026-03-07 | `update_changelog_on_bump = false` in commitizen config | git-cliff owns CHANGELOG.md exclusively; avoids dual-tool conflicts |
| 2026-03-07 | Bump Version workflow amends bump commit with changelog | Single atomic commit contains both version bump + changelog; tag always points to the augmented commit |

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
