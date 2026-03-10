# Deployment Guide

This guide explains how to run Umbra in production using Docker Compose, manage
TLS certificates, configure transports, and operate the monitoring stack.

---

## Quick Start (single host)

```bash
git clone https://github.com/vinodnal/umbra.git
cd umbra
cp umbra.toml.example umbra.toml   # edit to taste
docker compose up -d
```

The default compose file starts **four containers**: `server` (tunnel + embedded REST API),
`umbra-web`, `prometheus`, and `grafana`. An optional `client` service is enabled via
`--profile client`. For production TLS termination, overlay `docker-compose.tls.yml` (see
[TLS / HTTPS in Production](#tls--https-in-production) below).

---

## Environment Variables

All variables can be placed in a `.env` file at the project root and are loaded
automatically by Docker Compose.

### Core

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_GENERAL_MODE` | `server` | Operating mode (`client` or `server`) |
| `UMBRA_GENERAL_PRIVATE_KEY` | `keys/umbra.key` | Path to Noise IK private key file |
| `UMBRA_GENERAL_LOG__LEVEL` | `info` | `debug` / `info` / `warning` / `error` |
| `UMBRA_GENERAL_LOG__FORMAT` | `json` | `json` or `console` |

### API

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_API_LISTEN` | `127.0.0.1:8081` | API bind address — set to `0.0.0.0:8081` in Docker |
| `UMBRA_API_API_KEY` | *(empty)* | Required header value for all `/api/v1/*` endpoints |
| `UMBRA_API_CORS_ORIGINS` | `http://localhost:3000` | Allowed CORS origins for the web dashboard |

### DNS Transport

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_TRANSPORT_DNS_DOMAIN` | *(required)* | Apex domain for DNS tunnel |
| `UMBRA_TRANSPORT_DNS_DNS_LISTEN` | `0.0.0.0:53` | UDP listen address (server only; use 0.0.0.0:5053 behind NAT) |
| `UMBRA_TRANSPORT_DNS_POLL_INTERVAL` | `200` | Milliseconds between downstream polls (integer) |

### WebRTC Transport

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_TRANSPORT_WEBRTC_SIGNALING_URL` | `http://localhost:9000` | Signaling server base URL |
| `UMBRA_TRANSPORT_WEBRTC_ICE_SERVERS` | *(optional)* | JSON array of ICE server objects |

### Monitoring

| Variable | Default | Description |
|----------|---------|-------------|
| `GRAFANA_PASSWORD` | `admin` | Grafana admin password — **change in production** |
| `GRAFANA_ADMIN_USER` | `admin` | Grafana admin username |

### Social Transports

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_TRANSPORT_WHATSAPP_BRIDGE_CMD` | `node bridge/whatsapp/index.js` | Bridge start command |
| `UMBRA_TRANSPORT_WHATSAPP_TARGET_JID` | *(required)* | WhatsApp JID of the relay bot |

---

## Key Management

### Generate server keys

```bash
# One-time setup — generates keys/server.key and keys/client.key,
# registers the client public key, and patches dev configs:
uv run umbra dev setup

# Or generate a key manually:
uv run umbra keys generate --output keys/server.key
```

The server loads the key from the path set in `[general] private_key` (default `keys/umbra.key`).
Distribute the **public key** fingerprint to clients. The private key file must never leave the server.

### Client configuration

```toml
# umbra.toml (client side)
[general]
mode = "client"
private_key = "keys/client.key"

[client]
server_public_key = "base64:<server-public-key-b64>"
socks_listen      = "127.0.0.1:1080"

[transport.raw-tcp]
enabled = true
address = "your-server.example.com:9000"
```

---

## TLS / HTTPS in Production

The default `docker-compose.yml` does **not** include a TLS termination proxy — it is
intentionally left out so you can bring your own (Nginx, Caddy, Traefik, or a cloud load
balancer).

A ready-made optional overlay is provided at `docker-compose.tls.yml`. It adds a
[Caddy](https://caddyserver.com/) v2 service that automatically provisions Let's Encrypt
certificates via the ACME HTTP-01 challenge.

**Usage:**

```bash
# Set your domain names in .env before starting
UMBRA_API_DOMAIN=api.example.com
UMBRA_WEB_DOMAIN=app.example.com

docker compose -f docker-compose.yml -f docker-compose.tls.yml up -d
```

Edit `deploy/Caddyfile` to match your domain names:

```
api.example.com {
  reverse_proxy server:8081
}

app.example.com {
  reverse_proxy umbra-web:3000
}
```

The overlay also mounts a persistent `caddy_data` volume so certificates survive
container restarts. Ports 80 and 443 must be reachable from the internet for ACME to work.

> **Note:** When running behind Caddy you should set `UMBRA_API_CORS_ORIGINS` to your
> web domain (e.g. `https://app.example.com`) so the API permits cross-origin requests
> from the dashboard.

---

## DNS Transport: Authoritative NS Setup

1. Delegate a subdomain (e.g. `t.example.com`) to your server's IP:

   ```
   t    NS   ns1.example.com.
   ns1  A    <YOUR_SERVER_IP>
   ```

2. Run the DNS server on UDP 53 (or use port 5053 + iptables DNAT):

   ```bash
   iptables -t nat -A PREROUTING -p udp --dport 53 -j REDIRECT --to-port 5053
   ```

3. Set `UMBRA_TRANSPORT_DNS_DOMAIN=t.example.com`.

---

## Prometheus & Grafana

Prometheus scrapes `/metrics` from `server` (port 9100 for daemon metrics, port 8081 for API metrics) every 15 s.
Grafana is pre-provisioned with the "Umbra Overview" dashboard.

- Prometheus: http://your-host:9090
- Grafana: http://your-host:3000 (default login `admin` / `admin` — change via `GRAFANA_PASSWORD` env var)
- Web dashboard: http://your-host:3001

To add alerting rules, edit `deploy/prometheus.yml` and add an `alerting:` block
+ rule files.

---

## Scaling

### Horizontal (multiple server nodes)

Each node runs an independent Umbra server.  Clients choose a server by public
key.  There is no shared state; sessions are tied to a single node.

### High availability

Run two nodes behind a TCP load balancer (e.g. HAProxy / Caddy L4) using the
same key pair and an external Redis session store (future feature, track in
PROGRESS.md Phase 12).

---

## Upgrading

```bash
git pull
docker compose build --no-cache
docker compose up -d
```

Review `CHANGELOG.md` before upgrading across minor versions.

---

## Logs

```bash
# Service logs
docker compose logs -f server

# Structured JSON logs → pipe through jq
docker compose logs server | jq .
```

Structured fields included in every log line: `timestamp`, `level`, `service`,
`transport`, `session_id`, `event`.

---

## Backup & Recovery

The only persistent state is the `caddy_data` Docker volume (TLS certificates, only present
when using the TLS overlay) and whatever path your server key pair lives at.
All other container data is ephemeral.  Back up `umbra.toml` and your server key pair.
