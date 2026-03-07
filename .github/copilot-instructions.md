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

```bash
git checkout dev                     # Always work on dev, never main
uv sync                              # Install all workspace packages
uv run pytest tests/unit/            # Run unit tests
uv run pytest tests/integration/     # Integration tests
uv run ruff check .                  # Lint
uv run ruff format .                 # Format
uv run mypy --strict packages/       # Type check
docker compose up                    # Full stack (server, API, web, monitoring)
docker compose -f docker-compose.dev.yml up  # Dev mode with hot reload

# Versioning / release
uv run cz commit                     # Interactive Conventional Commit helper
uv run cz bump --dry-run             # Preview next version without committing
uv run cz bump --yes                 # Bump version, commit, and tag
uv run git-cliff --output CHANGELOG.md  # Regenerate CHANGELOG.md from full history
```

## Code Style

- Python 3.12+, strict mypy, ruff for lint+format (config in `ruff.toml`)
- Line length: 100 characters
- All public functions/methods must have type annotations
- Use `structlog` for logging (not `print` or stdlib `logging` directly)
- Config models: Pydantic v2 `BaseModel` with field validators
- Tests: `pytest` + `pytest-asyncio` + `hypothesis` for property-based testing on protocol code (crypto, framing, encoding)

## Task Tracking

Before implementing, check `PROGRESS.md` for current phase and task status. Update task status (`⬜` → `🔵` → `✅`) when starting/completing work. Follow the phase ordering — earlier phases are prerequisites for later ones.

## Key Design Decisions

- **Noise IK** (not TLS) for tunnel encryption — 1-RTT mutual auth, lighter, same foundation as WireGuard
- **Yamux** for stream multiplexing — essential since social media transports can't open multiple connections
- **msgpack** for framing — no schema compilation, compact binary
- **Entry points** for transport discovery — enables third-party transport packages
- **Tor PT 2.1 spec** compliance — every transport is automatically a Tor pluggable transport
- **GPL-3.0** license
