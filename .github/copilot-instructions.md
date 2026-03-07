# Umbra — AI Agent Instructions

## Project Overview

Umbra is a modular tunneling system routing TCP/UDP traffic through unconventional transports (WhatsApp, Messenger, Instagram, WebRTC, DNS, raw TCP/TLS) to bypass internet censorship. Architecture follows V2Ray/sing-box's protocol-transport separation pattern.

**Key design docs:** `docs/ARCHITECTURE.md` (full design reference), `PROGRESS.md` (task tracker — check before starting work).

## Monorepo Structure

uv workspace monorepo under `packages/`. All Python packages use the `umbra` implicit namespace (no `__init__.py` in the `umbra/` directory itself — PEP 420).

```
packages/
  umbra-common/src/umbra/common/    # Shared types, config (pydantic), logging (structlog), errors
  umbra-core/src/umbra/core/        # Transport ABC, Noise IK crypto, yamux mux, framing, PT adapter, registry
  umbra-client/src/umbra/client/    # Client daemon: SOCKS5/HTTP proxy → tunnel
  umbra-server/src/umbra/server/    # Server daemon: tunnel → destination relay
  umbra-transport-raw/src/umbra/transport/raw/       # TCP, TLS, WebSocket transports
  umbra-transport-social/src/umbra/transport/social/  # WhatsApp, Messenger, Instagram
  umbra-transport-webrtc/src/umbra/transport/webrtc/  # WebRTC data channel
  umbra-transport-dns/src/umbra/transport/dns/        # DNS tunneling
  umbra-cli/src/umbra/cli/          # typer + rich CLI
  umbra-api/src/umbra/api/          # FastAPI REST API + WebSocket events
  umbra-web/                        # Next.js 14+ / TypeScript web dashboard
```

**Dependency flow:** transports → `umbra-core` → `umbra-common`. Client/server → `umbra-core`. CLI/API → `umbra-common`.

## Critical Patterns & Conventions

### Transport Interface (the central abstraction)

Every transport implements `umbra.core.transport.Transport` (a `typing.Protocol`). The tunnel protocol above is transport-agnostic — it sees only a bidirectional byte stream.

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

Transports register via Python entry points (`umbra.transports` group) in their `pyproject.toml`:
```toml
[project.entry-points."umbra.transports"]
raw-tcp = "umbra.transport.raw.tcp:TcpTransport"
```

### Protocol Stack Order

Data flows: App → SOCKS5 proxy → yamux multiplex → Noise IK encrypt → frame (msgpack + padding) → transport encode → platform delivery. **Always maintain this layering.**

### Async Framework

Use `anyio` (not raw `asyncio`) for all async code. This keeps code portable across asyncio/trio. Use `anyio.create_task_group()` for concurrency, `anyio.connect_tcp()` for connections.

### Error Hierarchy

All exceptions inherit from `UmbraError` in `umbra.common.errors`. Use specific subclasses: `TransportError`, `CryptoError`, `ConfigError`, `ProtocolError`, `AuthError`. Errors carry error codes for API responses.

### Configuration

TOML-based (`umbra.toml`), validated by Pydantic models in `umbra.common.config`. Environment variable overrides use `UMBRA_<SECTION>_<KEY>` pattern. Transport configs live under `[transport.<name>]` sections.

### WhatsApp Bridge Architecture

WhatsApp transport uses **Baileys (TypeScript)** via a Node.js subprocess communicating over stdin/stdout JSON-RPC — not native Python. Bridge code lives in `packages/umbra-transport-social/bridge/whatsapp/`. Do not attempt to use Python WhatsApp libraries (they are abandoned).

## Branch Strategy

- **`main`** — stable, protected. Never commit directly. Only accepts merges via PR from `dev`.
- **`dev`** — integration branch. All day-to-day work commits here or on topic branches merged into `dev`.
- **Topic branches** (`feat/*`, `fix/*`, `chore/*`, etc.) — cut from `dev`, PR back to `dev`.

Flow: `topic → dev (PR) → main (PR/release)`

Pre-commit blocks direct commits to `main`. CI runs on every push to `dev` and every PR targeting `main` or `dev`.

## Commit Message Conventions (Conventional Commits)

**Every commit must follow [Conventional Commits v1.0](https://www.conventionalcommits.org/).** This is enforced by a
`commit-msg` pre-commit hook (commitizen) and validated in CI for every PR.

```
<type>(<scope>): <short description>   ← max 72 chars

[optional body — wrap at 100 chars]

[optional footer(s)]
```

**Types that appear in CHANGELOG.md:** `feat` → Added, `fix` → Fixed, `perf`/`refactor` → Changed, `docs` → Documentation, `revert` → Reverted.

**Types that are hidden from changelog:** `test`, `chore`, `build`, `ci`, `style`.

**Scopes:** use the package/area name: `common`, `core`, `client`, `server`, `transport-raw`, `transport-dns`,
`transport-webrtc`, `transport-social`, `cli`, `api`, `web`, `docker`, `ci`.

**Breaking changes** — append `!` after the type or add `BREAKING CHANGE:` footer. Always appear in changelog.

Examples:
```
feat(transport-dns): implement HELO handshake and session tokens
fix(core): handle yamux window exhaustion (#42)
refactor(client): simplify SOCKS5 state machine
chore(deps): bump anyio from 4.3 to 4.5
feat(core)!: replace yamux with smux multiplexer

BREAKING CHANGE: Existing tunnel protocol is incompatible. Update both client and server.
```

## Versioning & Release Flow

- **Versioning:** Semantic Versioning (`MAJOR.MINOR.PATCH`). While `major_version_zero = true`, breaking changes bump MINOR not MAJOR.
- **Tooling:** `commitizen` for version bumping (`uv run cz bump`), `git-cliff` for `CHANGELOG.md` generation (`cliff.toml`).
- **Release:** Triggered by running the **Bump Version** GitHub Actions workflow (manually). It bumps all `pyproject.toml` files, regenerates `CHANGELOG.md`, commits, tags, and pushes. The pushed tag then auto-fires the **Release** workflow which builds packages and creates a GitHub Release.
- **Tags:** Always `v<MAJOR>.<MINOR>.<PATCH>` (e.g. `v0.2.0`). Pre-releases use `v0.2.0-rc.1`.
- **Never** manually edit version numbers or `CHANGELOG.md`. Use `cz bump` + `git-cliff`.

```bash
uv run cz bump --dry-run   # preview next version
uv run cz bump --yes       # bump, commit, tag
uv run git-cliff --output CHANGELOG.md  # regenerate full changelog
```

## Build & Dev Commands

### First-time setup (run once after clone)

```bash
git checkout dev
uv sync
pnpm install
uv run umbra dev setup   # generates keys, patches dev configs, installs all pre-commit hooks
```

> `umbra dev setup` runs both `pre-commit install --install-hooks` and
> `pre-commit install --hook-type commit-msg` automatically.
> The manual two-step in README/CONTRIBUTING is only needed when bypassing `umbra dev setup`.

### Daily dev workflow (`umbra dev` — preferred over raw commands)

```bash
uv run umbra dev up                  # start server + client + web in background
uv run umbra dev ps                  # show PID/status/port per component
uv run umbra dev logs                # follow all logs combined
uv run umbra dev logs server         # follow server only
uv run umbra dev down                # stop everything

uv run umbra dev test                # run all tests
uv run umbra dev test --unit         # unit tests only (fast, no network)
uv run umbra dev lint                # ruff check + format check
uv run umbra dev lint --fix          # auto-fix all lint issues
uv run umbra dev typecheck           # mypy + tsc
uv run umbra dev doctor              # check tools, keys, ports
```

### Direct commands (low-level / CI)

```bash
uv run pytest tests/unit/            # unit tests
uv run pytest tests/integration/     # integration tests
uv run ruff check .                  # lint
uv run ruff format .                 # format
uv run mypy --strict packages/       # type check
docker compose up                    # full stack (server, API, web, monitoring)
docker compose -f docker-compose.dev.yml up  # dev mode with hot reload
```

### Commit & release commands

```bash
uv run cz commit                     # interactive Conventional Commit prompt
uv run cz bump --dry-run             # preview next version (no changes)
uv run cz bump --yes                 # bump all versions, commit, tag (maintainers only)
uv run git-cliff --output CHANGELOG.md  # regenerate CHANGELOG.md from full history
```

## CI Pipeline

| Trigger | Jobs that run |
|---------|---------------|
| Push to `dev` or `main` | `lint` (ruff), `typecheck` (mypy), `test` (pytest unit), `build-packages` |
| Pull request → `dev` or `main` | All of the above + `commitlint` (validates all PR commit messages) |
| Tag `v*.*.*` pushed | `release` — tests → build all packages → GitHub Release with artifacts |
| Manual: "Bump Version" workflow | `bump` — `cz bump` → `git-cliff` → amend + retag → push dev → triggers Release |

## Code Style

- Python 3.12+, strict mypy, ruff for lint+format (config in `ruff.toml`)
- Line length: 100 characters
- All public functions/methods must have type annotations
- Use `structlog` for logging (not `print` or stdlib `logging` directly)
- Config models: Pydantic v2 `BaseModel` with field validators
- Tests: `pytest` + `pytest-asyncio` + `hypothesis` for property-based testing on protocol code (crypto, framing, encoding)

## Task Tracking

Before implementing, check `PROGRESS.md` for current phase and task status. Update task status (`⬜` → `🔵` → `✅`) when starting/completing work. Follow the phase ordering — earlier phases are prerequisites for later ones.

## Current Implementation State

| Area | Status |
|------|--------|
| `umbra-common` — config, logging, errors, types, utils | ✅ Complete |
| `umbra-core` — Noise IK, yamux, framing, transport ABC, registry, PT adapter | ✅ Complete |
| `umbra-client` — SOCKS5/HTTP proxy daemon | ✅ Complete |
| `umbra-server` — relay daemon, access control | ✅ Complete |
| `umbra-transport-raw` — TCP, TLS, WebSocket | ✅ Complete |
| `umbra-transport-webrtc` — WebRTC data channel (aiortc) | ✅ Complete |
| `umbra-transport-dns` — DNS tunneling (dnspython) | ✅ Complete |
| `umbra-transport-social` — WhatsApp (bridge scaffold + IPC), Twitter/X (twikit) | 🔵 In Progress |
| `umbra-transport-social` — Messenger, Instagram | 🔵 Stubs only |
| `umbra-cli` — all commands including `umbra dev` | ✅ Complete |
| `umbra-api` — FastAPI REST + WebSocket | ✅ Complete |
| `umbra-web` — Next.js dashboard (all 6 pages) | ✅ Complete |
| Docker / Compose / Prometheus / Grafana | ✅ Complete |
| Automated versioning (commitizen + git-cliff) | ✅ Complete |

## New Transport Scaffold

```bash
# 1. Create the package
mkdir -p packages/umbra-transport-myproto/src/umbra/transport/myproto
```

Minimal `packages/umbra-transport-myproto/pyproject.toml`:
```toml
[project]
name = "umbra-transport-myproto"
version = "0.1.0"    # kept in sync by `cz bump` — do not edit manually
dependencies = ["umbra-core"]

[project.entry-points."umbra.transports"]
myproto = "umbra.transport.myproto:MyProtoTransport"
```

Implement `BaseTransport` from `umbra.core.transport` — override `connect`, `accept`, `send`, `recv`, `close`, and the `transport_id` property. Use `anyio` throughout. Lazy-import optional third-party libs and raise `TransportError` if they are missing. Add your package to `[tool.uv.sources]` in the root `pyproject.toml`, then run `uv run umbra dev build --python`.

## Key Design Decisions

- **Noise IK** (not TLS) for tunnel encryption — 1-RTT mutual auth, lighter, same foundation as WireGuard
- **Yamux** for stream multiplexing — essential since social media transports can't open multiple connections
- **msgpack** for framing — no schema compilation, compact binary
- **Entry points** for transport discovery — enables third-party transport packages
- **Tor PT 2.1 spec** compliance — every transport is automatically a Tor pluggable transport
- **GPL-3.0** license

## Hard Rules (never violate)

- **Never commit directly to `main`** — pre-commit hook blocks it; always use `dev` or a topic branch.
- **Never manually edit `CHANGELOG.md`** — it is owned by `git-cliff`. Run `uv run git-cliff --output CHANGELOG.md`.
- **Never manually edit version numbers** in any `pyproject.toml` — use `uv run cz bump`. All 11 files update atomically.
- **Never use `asyncio` directly** in transport or protocol code — use `anyio` only.
- **Never use `print()` or stdlib `logging`** — use `structlog` via `umbra.common.logging`.
- **Never raise bare `Exception`** — subclass `UmbraError` from `umbra.common.errors`.
- **Never guess at config** — all config is Pydantic-validated; read `umbra.common.config` first.
- **Never write a WhatsApp transport in Python** — the Baileys (TypeScript) bridge is intentional; Python WA libs are abandoned.
