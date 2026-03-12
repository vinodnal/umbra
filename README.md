# Umbra

> *"Shadow" — Latin*

**Umbra** is a modular tunneling system that routes TCP/UDP traffic through unconventional transport layers to bypass internet censorship. It supports social media platforms (WhatsApp, Facebook Messenger, Instagram), WebRTC data channels, DNS tunneling, and classic TCP/TLS as pluggable transports.

[![CI](https://github.com/vinodnal/umbra/actions/workflows/ci.yml/badge.svg)](https://github.com/vinodnal/umbra/actions/workflows/ci.yml)
[![Docker](https://github.com/vinodnal/umbra/actions/workflows/docker.yml/badge.svg)](https://github.com/vinodnal/umbra/actions/workflows/docker.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with mypy](https://www.mypy-lang.org/static/mypy_badge.svg)](https://mypy-lang.org/)
[![codecov](https://codecov.io/gh/vinodnal/umbra/branch/main/graph/badge.svg)](https://codecov.io/gh/vinodnal/umbra)

---

## Overview

```
[User App] → [SOCKS5 Proxy] → [Umbra Client]
    → Noise IK encrypt → yamux multiplex → encode →
    [Transport: WhatsApp / WebRTC / DNS / TCP/TLS]
    → [Umbra Server/Relay] → [Destination Internet]
```

Umbra implements the **Tor Pluggable Transport 2.1 specification**, making every transport automatically usable with Tor.

### Transport Comparison

| Transport | Latency | Bandwidth | Detectability |
|-----------|---------|-----------|---------------|
| Raw TCP/TLS | <10ms | 100+ Mbps | High (blocked by DPI) |
| WebSocket (CDN) | <10ms | 50+ Mbps | Medium |
| WebRTC Data Channel | 50–200ms | 250K–1 Mbps | Low (looks like a call) |
| WhatsApp (file attachment) | 1–5s | 100–500 kbps | Very Low |
| WhatsApp (text/base65536) | 500ms–2s | 10–100 kbps | Very Low |
| DNS Tunnel | 200ms–1s | ~50 kbps | Low (DNS is essential) |

---

## Quickstart

### Server (free-network side)

```bash
# Install
pip install umbra-server umbra-transport-raw

# Generate keys
umbra keys generate

# Configure
cp umbra.toml.example umbra.toml
# Edit umbra.toml: set [general] mode = "server"

# Run
umbra start
```

### Client (censored-network side)

```bash
# Install
pip install umbra-client umbra-transport-raw umbra-transport-social

# Configure
cp umbra.toml.example umbra.toml
# Edit umbra.toml: set server_public_key and transport

# Run
umbra start
# → SOCKS5 proxy at 127.0.0.1:1080
# → HTTP proxy at 127.0.0.1:8080
```

### Docker Compose (full stack)

```bash
git clone https://github.com/vinodnal/umbra
cd umbra
bash scripts/deploy.sh  # checks prereqs, generates secrets, starts everything
# Server: :9000 | API: :8081 | Web: :3001 | Grafana: :3000 | Metrics: :9090
```

See [QUICKSTART.md](QUICKSTART.md) for the full step-by-step guide.

---

## Architecture

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full design document,
or [`docs/design-diagram.md`](docs/design-diagram.md) for a single-page Mermaid diagram.

### Monorepo Structure

```
packages/
  umbra-common/          # Shared types, config (Pydantic), logging, errors
  umbra-core/            # Transport ABC, Noise IK, yamux, framing, PT adapter
  umbra-client/          # Client daemon: SOCKS5/HTTP proxy → tunnel
  umbra-server/          # Server daemon: tunnel → destination relay
  umbra-transport-raw/   # TCP, TLS, WebSocket transports
  umbra-transport-social/# WhatsApp, Messenger, Instagram transports
  umbra-transport-webrtc/# WebRTC data channel transport
  umbra-transport-dns/   # DNS tunneling transport
  umbra-cli/             # typer + rich CLI
  umbra-api/             # FastAPI REST API + WebSocket events
  umbra-web/             # Next.js 14+ web dashboard
```

### Security

- **Noise IK** (same foundation as WireGuard) for end-to-end encryption — independent of transport encryption
- **Forward secrecy** via ephemeral X25519 key pairs per session
- **Mutual authentication** — both client and server prove identity
- Platform encryption *plus* Noise encryption for double-layer protection

---

## Configuration (`umbra.toml`)

```toml
[general]
mode = "client"  # or "server"
private_key = "keys/umbra.key"

[general.log]
level = "info"   # trace | debug | info | warn | error

[client]
server_public_key = "base64:<server-b64-public-key>"
socks_listen = "127.0.0.1:1080"
http_listen  = "127.0.0.1:8080"
strategy     = "failover"  # failover | round-robin | lowest-latency

[transport.raw-tls]
enabled = true
address = "relay.example.com:443"
sni     = "cdn.example.com"
alpn    = ["h2", "http/1.1"]

[transport.whatsapp]
enabled       = true
phone         = "+1234567890"
session_dir   = "state/whatsapp/"
encoding      = "base65536"
bridge_script = "packages/umbra-transport-social/bridge/whatsapp/dist/bridge.js"
```

---

## Tor Pluggable Transport

Every Umbra transport is a Tor PT. Add to your `torrc`:

```
UseBridges 1
Bridge whatsapp <server-ip> <fingerprint>
ClientTransportPlugin whatsapp exec umbra pt-client
```

---

## Development

```bash
# Check all prerequisites (including PM2)
umbra dev doctor

# One-time: generate keys and configure dev configs
umbra dev setup

# Install all dependencies (uv sync + pnpm install)
umbra dev build

# Install PM2 (once, globally)
pnpm add -g pm2

# Start the full dev stack managed by PM2
umbra dev up
# Enable auto-reload (server/client restart on .py changes via hupper)
umbra dev up --watch

# Monitor / inspect
umbra dev ps
umbra dev logs                  # follow all components combined
umbra dev logs server           # follow server only
umbra dev restart server        # restart a single component

# Stop
umbra dev down
```

`umbra dev up` uses **PM2** to manage server, client, and web as persistent
background processes.  PM2 automatically restarts crashed processes and writes
per-component log files to `.umbra-dev-logs/`.  Pass `--watch` to also enable
[hupper](https://pypi.org/project/hupper/) file-watcher auto-reload for the
Python daemons.  The web dashboard uses Next.js HMR regardless.

```bash
# Test, lint, type-check
umbra dev test
umbra dev test --unit
umbra dev lint
umbra dev lint --fix
umbra dev typecheck

# Install git hooks (handled automatically by `umbra dev setup`)
# Run this only if you skipped the dev setup step:
uv run pre-commit install --install-hooks
uv run pre-commit install --hook-type commit-msg
```

All commits must follow **[Conventional Commits](https://www.conventionalcommits.org/)**.
Run `uv run cz commit` for an interactive prompt. Releases are automated via `cz bump` +
git-cliff — see [`CONTRIBUTING.md`](CONTRIBUTING.md#release-process).

See [`docs/development.md`](docs/development.md) for the full developer guide.

---

## Legal

Umbra is intended for **anti-censorship use** — helping people in censored regions access the open internet.

- Using social media transports violates platform Terms of Service. Account bans are expected.
- Legality varies by jurisdiction. Using circumvention tools may be restricted in some countries.
- Umbra does **not** provide anonymity by itself. For anonymity, use Umbra as a Tor pluggable transport.

---

## License

[GNU General Public License v3.0](LICENSE)

Copyright © 2026 Umbra Contributors
