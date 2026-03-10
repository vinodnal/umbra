# Umbra — Quickstart Guide

Get Umbra running in under five minutes.

---

## Prerequisites

| Tool | Minimum version |
|------|----------------|
| [Docker](https://docs.docker.com/get-docker/) + Compose plugin v2 | 24.x |
| A Linux/macOS server with a public IP | — |
| A client machine (any OS) | — |

---

## Option A — Docker Compose (recommended for servers)

### 1. Clone and deploy

```bash
git clone https://github.com/vinodnal/umbra.git
cd umbra

# One command does everything: creates .env, generates secrets,
# starts all services, and prints access URLs.
bash scripts/deploy.sh
```

Windows:
```powershell
git clone https://github.com/vinodnal/umbra.git
cd umbra
.\scripts\deploy.ps1
```

That's it. The script:
- Checks that Docker Compose is installed
- Copies `.env.example` → `.env` with randomly generated secrets
- Copies `umbra.toml.example` → `umbra.toml`
- Runs `docker compose up -d`
- Waits for the server health check and prints access URLs

### 2. Distribute the server public key to your clients

```bash
# Print the server public key fingerprint:
docker compose exec server umbra keys show
```

Copy the `public_key` value — clients will need it in their config.

### 3. Configure and start the client (censored machine)

```bash
pip install umbra-client umbra-transport-raw
cp umbra.toml.example umbra.toml
```

Edit `umbra.toml`:

```toml
[general]
mode = "client"
private_key = "keys/client.key"

[client]
server_public_key = "base64:<paste-server-public-key-here>"
socks_listen = "127.0.0.1:1080"
http_listen  = "127.0.0.1:8080"

[transport.raw-tcp]
enabled = true
address = "<YOUR_SERVER_IP_OR_DOMAIN>:9000"
```

```bash
umbra keys generate --output keys/client.key
umbra start
```

### 4. Use the proxy

Configure your browser or application to use:
- **SOCKS5** proxy: `127.0.0.1:1080`
- **HTTP** proxy: `127.0.0.1:8080`

Or use curl to test:

```bash
curl --proxy socks5h://127.0.0.1:1080 https://example.com
```

### 5. Access the management interfaces

| Service | URL | Default credentials |
|---------|-----|---------------------|
| Web dashboard | `http://YOUR_SERVER:3001` | API key from `.env` |
| REST API | `http://YOUR_SERVER:8081` | `X-API-Key: <UMBRA_API_API_KEY>` |
| Grafana | `http://YOUR_SERVER:3000` | admin / `GRAFANA_PASSWORD` from `.env` |
| Prometheus | `http://YOUR_SERVER:9090` | *(none)* |

---

## Option B — Python packages (pip install)

### Server

```bash
pip install umbra-server umbra-transport-raw

umbra keys generate --output keys/server.key
cp umbra.toml.example umbra.toml
# Edit umbra.toml: set [general] mode = "server"

umbra start
```

### Client

```bash
pip install umbra-client umbra-transport-raw

umbra keys generate --output keys/client.key
cp umbra.toml.example umbra.toml
# Edit umbra.toml: set mode = "client", server_public_key, and transport address

umbra start
# → SOCKS5 at 127.0.0.1:1080
# → HTTP   at 127.0.0.1:8080
```

---

## Optional: TLS with automatic certificates

Add a Caddy TLS layer on top of the standard stack (auto-provisions Let's Encrypt):

```bash
# In .env, set your domains:
echo "UMBRA_API_DOMAIN=api.example.com" >> .env
echo "UMBRA_WEB_DOMAIN=app.example.com" >> .env

# Deploy with the TLS overlay:
bash scripts/deploy.sh --tls
# or: .\scripts\deploy.ps1 -Tls
```

Edit `deploy/Caddyfile` if you need to customise routing or add headers.

---

## Useful commands

```bash
docker compose ps             # check service status
docker compose logs -f        # stream all logs
docker compose logs -f server # stream server logs only
bash scripts/deploy.sh --update  # pull latest images and redeploy
bash scripts/deploy.sh --down    # stop everything
```

---

## Next steps

- [Full deployment guide](docs/deployment.md) — TLS, DNS transport, scaling, backups
- [Configuration reference](docs/configuration.md) — all `umbra.toml` options
- [Transport docs](docs/transports/README.md) — WhatsApp, WebRTC, DNS, raw TCP/TLS
- [Architecture](docs/ARCHITECTURE.md) — Noise IK, yamux, framing, protocol stack
- [Development guide](docs/development.md) — contributing, testing, running locally
