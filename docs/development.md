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
| Docker + Compose | v2 | integration / full-stack dev |

---

## Initial Setup

```bash
# 1. Clone the repository
git clone https://github.com/your-org/umbra.git
cd umbra

# 2. Install all workspace packages and their dependencies
uv sync

# 3. Install Node.js deps for the web dashboard (required for the full dev stack)
pnpm install
```

`uv sync` installs every package declared in `packages/` plus all their
development extras.  A single virtual environment is created at `.venv/`.

---

## Running the Stack Locally

### Quick start (local dev — recommended)

**Step 1 — one-time key & config setup:**

```bash
uv run python scripts/dev_setup.py
```

Generates `keys/server.key` and `keys/client.key`, registers the client public
key with the server, and writes the server public key into
`config/dev-client.toml` automatically.

**Step 2 — start the whole stack:**

*VS Code:* press `Ctrl+Shift+B` (default build task → **Umbra: Dev Stack**) — opens server, client, and web dashboard each in a dedicated terminal panel (the API server is embedded in each daemon).

*PowerShell:*

```powershell
.\scripts\dev.ps1             # opens 3 separate windows (server + client + web)
.\scripts\dev.ps1 -Setup      # run key setup first, then start
.\scripts\dev.ps1 -Only server  # single component
.\scripts\dev.ps1 -Only web   # web dashboard only
.\scripts\dev.ps1 -Only api   # standalone uvicorn (for API-only dev / hot-reload)
.\scripts\dev.ps1 -Stop       # kill all dev processes
```

*Manual (one process at a time):*

```bash
uv run umbra start --config config/dev-server.toml   # tunnel :9000, API :8081 (embedded)
uv run umbra start --config config/dev-client.toml   # SOCKS5 :1080, API :8082 (embedded)
pnpm --filter umbra-web dev                          # web dashboard :3000
# Optional: standalone API with hot-reload (conflicts with embedded API on same port)
# uv run uvicorn umbra.api.app:app --reload --port 8083 --reload-dir packages
```

Dev endpoints once running:

| Service | Address |
|---------|---------|
| Tunnel server | `0.0.0.0:9000` (raw-tcp) |
| SOCKS5 proxy | `127.0.0.1:1080` |
| HTTP proxy | `127.0.0.1:8080` |
| REST API (server) | http://127.0.0.1:8081/docs |
| REST API (client) | http://127.0.0.1:8082/docs || Web dashboard | http://localhost:3000 |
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
| REST API | http://localhost:8081 |
| Umbra server | TCP 9000 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |

---

## Running Tests

```bash
# All unit tests (fast, no network)
uv run pytest tests/unit/ -v

# Integration tests (spins up in-process server)
uv run pytest tests/integration/ -v

# All tests with coverage report
uv run pytest tests/ --cov=packages --cov-report=html
```

> **asyncio_mode = "auto"** is set in `pyproject.toml`; do not add
> `@pytest.mark.asyncio` decorators.

---

## Linting & Formatting

```bash
uv run ruff check .           # lint
uv run ruff check --fix .     # lint + auto-fix
uv run ruff format .          # format (replaces black)
uv run mypy --strict packages/ # type check
```

Ruff and mypy configs live in `ruff.toml` and `pyproject.toml` respectively.
CI requires zero lint errors and zero mypy errors.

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
│   ├── umbra-cli/             # CLI (typer + rich)
│   ├── umbra-api/             # FastAPI REST + WebSocket events
│   └── umbra-web/             # Next.js dashboard
├── tests/
│   ├── unit/                  # Per-module unit tests
│   └── integration/           # Cross-component tests
├── config/                    # Dev configs (dev-server.toml, dev-client.toml)
├── deploy/                    # Docker, Prometheus, Grafana configs
├── docs/                      # Documentation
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
version = "0.1.0"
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
by `packages/*` glob) then run `uv sync`.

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
uv run umbra keys generate
```

---

## WhatsApp Bridge

The WhatsApp transport uses a Node.js Baileys bridge process communicating
over stdin/stdout JSON-RPC.  To develop on it:

```bash
cd packages/umbra-transport-social/bridge/whatsapp
npm install
node index.js   # prints QR code; scan with WhatsApp mobile
```

The bridge exposes three RPC methods: `send`, `recv`, `status`.  The Python
side spawns it with `asyncio.create_subprocess_exec`.
