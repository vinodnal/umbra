# Development Guide

This guide covers setting up a local development environment, running tests, and
building new transport plugins for Umbra.

---

## Prerequisites

| Tool | Min Version | Notes |
|------|-------------|-------|
| Python | 3.12 | `pyenv` recommended |
| [uv](https://docs.astral.sh/uv/) | 0.4+ | replaces pip + venv |
| Node.js | 20 LTS | web dashboard + WhatsApp bridge |
| pnpm | 9+ | `npm i -g pnpm` |
| PM2 | 5+ | `pnpm add -g pm2` — manages dev-stack processes |
| Docker + Compose | v2 | integration / full-stack dev |

---

## Initial Setup

```bash
# 1. Clone the repository
git clone https://github.com/vinodnal/umbra.git
cd umbra

# 2. Switch to the development branch
git checkout dev

# 3. Install all workspace packages and their dependencies
uv sync

# 4. Install pre-commit hooks (linting, type-checking, and commit-msg validation)
uv run pre-commit install --install-hooks
uv run pre-commit install --hook-type commit-msg   # enforces Conventional Commits

# 5. Install Node.js deps for the web dashboard (required for the full dev stack)
pnpm install

# 6. Install PM2 globally (used by `umbra dev up` to manage background processes)
pnpm add -g pm2
```

> **Branch strategy:** All work is done on `dev` or short-lived topic branches
> (`feat/*`, `fix/*`, etc.) cut from `dev`. Changes reach `main` only through a
> reviewed pull request. Direct commits to `main` are blocked by the pre-commit
> hook and CI.

`uv sync` installs every package declared in `packages/` plus all their
development extras.  A single virtual environment is created at `.venv/`.

---

## Running the Stack Locally

### Quick start (local dev — recommended)

**Step 1 — one-time key & config setup:**

```bash
uv run umbra dev setup
```

Generates `keys/server.key` and `keys/client.key`, registers the client public
key with the server, and writes the server public key into
`config/dev-client.toml` automatically.

**Step 2 — start the whole stack:**

```bash
uv run umbra dev up          # start server + client + web (via PM2)
uv run umbra dev up --watch  # start with auto-reload (server/client restart on .py changes)
uv run umbra dev ps          # check running components + ports + restart count
uv run umbra dev down        # stop everything
```

`umbra dev up` uses **PM2** to manage the dev stack as background processes.
PM2 provides crash-restart with configurable back-off, per-process log files,
and a clean status view.  Install PM2 once before running `dev up`:

```bash
pnpm add -g pm2   # or: npm install -g pm2
```

When `--watch` is passed, `--reload` is appended to the server and client
commands, enabling [hupper](https://pypi.org/project/hupper/) file-watcher
auto-reload.  The web dashboard is unaffected (Next.js HMR handles that).

*VS Code:* press `Ctrl+Shift+B` (default build task → **Umbra: Dev Stack**) — opens server, client, and web dashboard each in a dedicated terminal panel.

### Per-component commands

```bash
uv run umbra dev up --only server          # start only server
uv run umbra dev up --only client          # start only client
uv run umbra dev up --only server,client   # start server + client only
uv run umbra dev logs                      # follow all components combined
uv run umbra dev logs server               # follow server only
uv run umbra dev logs -n 100               # 100 lines history per component
uv run umbra dev logs --no-follow          # dump last 50 lines and exit
uv run umbra dev restart                   # restart all components
uv run umbra dev restart server            # restart server only
uv run umbra dev doctor                    # check tools, keys, ports, PM2 status
```

### Status & control

```bash
uv run umbra status                    # server daemon (API :8081)
uv run umbra status --role client      # client daemon (API :8082)
uv run umbra logs --role client -n 50  # recent client logs via API
uv run umbra stop --role client        # stop client daemon
```

### Manual (foreground, one process at a time)

```bash
uv run umbra start --config config/dev-server.toml   # tunnel :9000, API :8081
uv run umbra start --config config/dev-client.toml   # SOCKS5 :1080, API :8082
pnpm --filter umbra-web dev                          # web dashboard :3000
```

Dev endpoints once running:

| Service | Address |
|---------|---------|
| Tunnel server | `0.0.0.0:9000` (raw-tcp) |
| SOCKS5 proxy | `127.0.0.1:1080` |
| HTTP proxy | `127.0.0.1:8080` |
| REST API (server) | http://127.0.0.1:8081/docs |
| REST API (client) | http://127.0.0.1:8082/docs |
| Web dashboard | http://localhost:3000 |
### Full Docker Compose

```bash
# Production-like stack: server, API, web, Prometheus, Grafana
docker compose up

# Dev mode with bind-mounts for hot-reload
docker compose -f docker-compose.dev.yml up
```

| Service | URL |
|---------|-----|
| Web dashboard | http://localhost:3001 |
| REST API (server) | http://localhost:8081 |
| REST API (client) | http://localhost:8082 |
| Umbra server | TCP 9000 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |

---

## Running Tests

```bash
umbra dev test                        # all tests
umbra dev test --unit                 # unit tests only (fast, no network)
umbra dev test --integration          # integration tests (in-process server)
umbra dev test --verbose              # verbose pytest output
umbra dev test -- --cov=packages --cov-report=html   # with coverage report
```

> **asyncio_mode = "auto"** is set in `pyproject.toml`; do not add
> `@pytest.mark.asyncio` decorators.

---

## Linting & Formatting

```bash
umbra dev lint                        # ruff check + ruff format --check
umbra dev lint --fix                  # auto-fix all issues
```

Ruff config lives in `ruff.toml`. CI requires zero lint errors.

---

## Type Checking

```bash
umbra dev typecheck                   # mypy (Python) + tsc (TypeScript)
umbra dev typecheck --python          # mypy only
umbra dev typecheck --ts              # tsc only
```

---

## Pre-commit Hooks

Pre-commit hooks run ruff (lint + format), mypy, and a set of file-hygiene
checks **automatically on every `git commit`**, catching issues before they
reach CI.  The `commit-msg` hook validates commit messages against the
[Conventional Commits](https://www.conventionalcommits.org/) specification.

They are installed **automatically** by `umbra dev setup` (which runs both
`pre-commit install --install-hooks` and `pre-commit install --hook-type commit-msg`).
To install manually without running `dev setup`:

```bash
uv run pre-commit install --install-hooks
uv run pre-commit install --hook-type commit-msg
```

To run against all files without committing:

```bash
uv run pre-commit run --all-files
```

To update hook versions to the latest releases:

```bash
uv run pre-commit autoupdate
```

Hook config lives in `.pre-commit-config.yaml`.

---

## Commit Messages

All commits must follow **[Conventional Commits v1.0](https://www.conventionalcommits.org/)**.
This is enforced locally by the `commit-msg` pre-commit hook and validated again
by the `commitlint` job in CI on every pull request.

```
<type>(<scope>): <short description>      ← subject, max 72 chars

[optional body — wrap at 100 chars]

[optional footer(s)]
```

| Type | Changelog section | When to use |
|------|-------------------|--------------|
| `feat` | Added | New user-visible feature |
| `fix` | Fixed | Bug fix |
| `perf` / `refactor` | Changed | Performance or code improvement |
| `docs` | Documentation | Docs only |
| `revert` | Reverted | Reverts a previous commit |
| `test` / `chore` / `build` / `ci` / `style` | *(hidden)* | Maintenance, no user impact |

**Breaking changes** — append `!` to the type or add a `BREAKING CHANGE:` footer:

```
feat(core)!: replace Noise IK with TLS 1.3

BREAKING CHANGE: Existing key pairs are incompatible. Re-run `umbra keys generate`.
```

**Interactive helper** — if you are unsure about the format:

```bash
uv run cz commit
```

This prompts you through type, scope, subject, body, and breaking-change fields
and writes the correctly formatted message for you.

---

## Versioning & Releases

Releases are **fully automated** — maintainers trigger one GitHub Actions workflow;
no manual version editing or changelog authoring is needed.

### Tooling

| Tool | Purpose |
|------|---------|
| [commitizen](https://commitizen-tools.github.io/commitizen/) | `cz bump` — auto-detects next semver, updates all `pyproject.toml` `version` fields atomically |
| [git-cliff](https://git-cliff.org/) | Regenerates `CHANGELOG.md` from the full commit history using `cliff.toml` |

### Release flow

```
Conventional commits accumulate on dev
         ↓
Maintainer triggers "Bump Version" workflow (GitHub Actions → manual)
         ↓   auto-detects: feat → MINOR bump, fix → PATCH bump, ! → MINOR (major_version_zero)
cz bump → all pyproject.toml versions updated → git-cliff regenerates CHANGELOG.md
         ↓   amend + retag + push dev
Tag pushed (e.g. v0.2.0) → "Release" workflow fires automatically
         ↓   unit tests → build all packages → GitHub Release with artifacts
Open PR: dev → main   (keeps main = latest stable tag)
```

### Useful local commands

```bash
# Preview what the next version bump would be (no changes made)
uv run cz bump --dry-run

# Bump version, commit, and tag (maintainers only)
uv run cz bump --yes

# Force a specific increment
uv run cz bump --increment MINOR --yes

# Create a pre-release
uv run cz bump --prerelease rc --yes

# Regenerate CHANGELOG.md in full from scratch
uv run git-cliff --output CHANGELOG.md
```

See [CONTRIBUTING.md](../CONTRIBUTING.md#release-process) for the full
step-by-step release walkthrough.

---

## Full `umbra dev` Command Reference

| Command | Description |
|---------|-------------|
| `umbra dev doctor` | Check all tools and key/config files |
| `umbra dev setup [--force]` | Generate keys, register allowed keys, patch dev configs |
| `umbra dev up [--component ...] [--no-setup] [--watch/--no-watch] [-f] [-n N]` | Start background dev processes; `server`+`client` launched with `--reload` (hupper) by default; `-f` follows logs immediately |
| `umbra dev down [--component ...]` | Stop tracked processes |
| `umbra dev ps` | Show PID / status / port for each component |
| `umbra dev logs [component\|all] [-f] [-n N] [--no-prefix]` | Tail one, several (`server,client`), or all component logs merged into one stream |
| `umbra dev test [--unit] [--integration] [-v]` | Run pytest |
| `umbra dev lint [--fix]` | ruff check + format |
| `umbra dev typecheck [--python] [--ts]` | mypy + tsc |
| `umbra dev build [--python] [--web] [--prod]` | uv sync + pnpm install |

---

## `umbra transports` Command Reference

Manage installed transports at runtime, updating configuration files directly
or delegating to a running daemon via the REST API (`--api`).

| Command | Description |
|---------|-------------|
| `umbra transports list [--config FILE]` | List all installed transports with enabled/disabled status |
| `umbra transports enable <name> [--config FILE] [--api URL]` | Enable a transport (`enabled = true` in config) |
| `umbra transports disable <name> [--config FILE] [--api URL]` | Disable a transport (`enabled = false` in config) |
| `umbra transports restart <name> [--api URL]` | Hot-restart a running transport without daemon restart |
| `umbra transports stats [name] [--api URL]` | Show live traffic statistics for one or all transports |
| `umbra transports configure <name> key=val… [--config FILE] [--api URL]` | Update one or more config keys for a transport |

**Examples:**

```bash
# List all transports and their status
umbra transports list

# Enable the DNS transport in the default config file
umbra transports enable dns

# Disable Twitter transport via a running daemon's API
umbra transports disable twitter --api http://127.0.0.1:8081

# Update the raw-tcp listen address directly in the config file
umbra transports configure raw-tcp listen=0.0.0.0:9001

# Restart a transport after a config change (no daemon restart needed)
umbra transports restart raw-tcp --api http://127.0.0.1:8081

# Show live stats for all transports
umbra transports stats --api http://127.0.0.1:8081
```

> When `--api` is provided, commands call the REST API of the running daemon
> (changes take effect immediately).  Without `--api`, commands edit the config
> file on disk directly (changes take effect after the next daemon restart or
> hot-reload).

---

## Project Layout

```
umbra/
├── packages/
│   ├── umbra-common/          # Shared types, config, logging, errors
│   ├── umbra-core/            # Transport ABC, Noise IK, yamux, framing
│   ├── umbra-client/          # SOCKS5/HTTP proxy daemon
│   ├── umbra-server/          # Server-side relay daemon
│   ├── umbra-transport-raw/   # TCP, TLS, WebSocket
│   ├── umbra-transport-social/# WhatsApp, Messenger, Instagram
│   ├── umbra-transport-webrtc/# WebRTC data channel
│   ├── umbra-transport-dns/   # DNS tunneling
│   ├── umbra-cli/             # CLI (typer + rich)  ← umbra dev lives here
│   ├── umbra-api/             # FastAPI REST + WebSocket events
│   └── umbra-web/             # Next.js dashboard
├── tests/
│   ├── unit/                  # Per-module unit tests
│   └── integration/           # Cross-component tests
├── config/                    # Dev configs (dev-server.toml, dev-client.toml)
├── deploy/                    # Docker, Prometheus, Grafana configs
├── docs/                      # Documentation
├── .umbra-dev.json            # Runtime: tracked process PIDs (auto-generated)
├── .umbra-dev-logs/           # Runtime: per-component log files (auto-generated)
└── PROGRESS.md                # Phase tracker
```

---

## Writing a New Transport

Every transport is a Python package that advertises itself via a
`umbra.transports` entry point.

### 1. Scaffold the package

```bash
mkdir -p packages/umbra-transport-myproto/src/umbra/transport/myproto
```

Create `packages/umbra-transport-myproto/pyproject.toml`:

```toml
[project]
name = "umbra-transport-myproto"
version = "0.1.0"   # kept in sync automatically by `cz bump`
dependencies = ["umbra-core"]

[project.entry-points."umbra.transports"]
myproto = "umbra.transport.myproto:MyProtoTransport"
```

### 2. Implement the Transport protocol

```python
# src/umbra/transport/myproto/__init__.py
from umbra.core.transport import BaseTransport, TransportId
import anyio

class MyProtoTransport(BaseTransport):
    @property
    def transport_id(self) -> TransportId:
        return TransportId("myproto")

    async def connect(self, address: str, **kwargs: object) -> None:
        # establish connection
        ...

    async def accept(self, **kwargs: object) -> "MyProtoTransport":
        # accept incoming connection; return new transport instance
        ...

    async def send(self, data: bytes) -> None:
        ...

    async def recv(self, max_bytes: int = 65535) -> bytes:
        ...

    async def close(self) -> None:
        ...
```

### 3. Register in the workspace

Add the package to `pyproject.toml` (root) workspace members (handled automatically
by the `packages/*` glob), then run:

```bash
umbra dev build --python
```

### 4. Write tests

Place tests under `packages/umbra-transport-myproto/tests/`.  Use the
`loopback_transport_pair` fixture from `tests/conftest.py` to test your
transport against the standard framing stack.

---

## Protocol Stack

```
Application data
    │
    ▼  SOCKS5 / HTTP proxy (umbra-client)
    │
    ▼  yamux stream multiplexer
    │
    ▼  Noise IK encryption  (32-byte static keys)
    │
    ▼  msgpack framing + random padding
    │
    ▼  Transport encode  (base32hex, WebSocket, etc.)
    │
    ▼  Network delivery  (UDP/TCP/HTTP/WebRTC/DNS/Social)
```

When implementing a transport you only touch the bottom layer; all upper
layers are handled by `umbra-core`.

---

## Noise IK Key Generation

```python
from umbra.core.crypto import KeyPair
kp = KeyPair.generate()
print(kp.public.hex())    # share with peers
print(kp.private.hex())   # keep secret
```

Keys can also be generated via the CLI:

```bash
umbra keys generate
umbra keys show keys/umbra.key
```

---

## WhatsApp Bridge

The WhatsApp transport uses a Node.js Baileys bridge process communicating
over stdin/stdout JSON-RPC.  To develop on it:

```bash
cd packages/umbra-transport-social/bridge/whatsapp
npm install
npx tsc              # compile TypeScript to dist/
node dist/bridge.js  # prints QR code; scan with WhatsApp mobile
```

The bridge exposes three RPC methods: `send`, `recv`, `status`.  The Python
side spawns it with `asyncio.create_subprocess_exec`.
