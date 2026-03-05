# Deployment Guide

This guide explains how to run Umbra in production using Docker Compose, manage
TLS certificates, configure transports, and operate the monitoring stack.

---

## Quick Start (single host)

```bash
git clone https://github.com/your-org/umbra.git
cd umbra
cp umbra.example.toml umbra.toml   # edit to taste
docker compose up -d
```

The compose file starts six containers: `umbra-server`, `umbra-api`, `umbra-web`,
`prometheus`, `grafana`, and a `caddy` reverse proxy for TLS termination.

---

## Environment Variables

All variables can be placed in a `.env` file at the project root and are loaded
automatically by Docker Compose.

### Core

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_SERVER_HOST` | `0.0.0.0` | Bind address for the tunnel server |
| `UMBRA_SERVER_PORT` | `7777` | Tunnel server port |
| `UMBRA_SERVER_SECRET_KEY` | *(required)* | Hex-encoded Noise IK secret key |
| `UMBRA_SERVER_PUBLIC_KEY` | *(required)* | Hex-encoded Noise IK public key |
| `UMBRA_LOG_LEVEL` | `info` | `debug` / `info` / `warning` / `error` |
| `UMBRA_LOG_FORMAT` | `json` | `json` or `pretty` (dev) |

### API

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_API_HOST` | `0.0.0.0` | API bind address |
| `UMBRA_API_PORT` | `8080` | API port |
| `UMBRA_API_SECRET` | *(required)* | Shared secret for API auth |
| `UMBRA_API_CORS_ORIGINS` | `http://localhost:3000` | Allowed CORS origins |

### DNS Transport

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_TRANSPORT_DNS_DOMAIN` | *(required)* | Apex domain for DNS tunnel |
| `UMBRA_TRANSPORT_DNS_PORT` | `53` | UDP port (use 5053 behind NAT) |
| `UMBRA_TRANSPORT_DNS_POLL_INTERVAL` | `0.2` | Poll interval in seconds |

### WebRTC Transport

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_TRANSPORT_WEBRTC_SIGNALING_URL` | `http://localhost:9000` | Signaling server base URL |
| `UMBRA_TRANSPORT_WEBRTC_ICE_SERVERS` | *(optional)* | JSON array of ICE server objects |

### Social Transports

| Variable | Default | Description |
|----------|---------|-------------|
| `UMBRA_TRANSPORT_WHATSAPP_BRIDGE_CMD` | `node bridge/whatsapp/index.js` | Bridge start command |
| `UMBRA_TRANSPORT_WHATSAPP_TARGET_JID` | *(required)* | WhatsApp JID of the relay bot |

---

## Key Management

### Generate server keys

```bash
docker run --rm umbra-server umbra keygen
# Outputs:
#   secret_key = "aabbcc..."
#   public_key = "ddeeff..."
```

Copy the values into `UMBRA_SERVER_SECRET_KEY` and `UMBRA_SERVER_PUBLIC_KEY`.

Distribute the **public key** to clients.  The secret key must never leave the
server.

### Client configuration

```toml
# umbra.toml (client side)
[client]
listen = "127.0.0.1:1080"   # SOCKS5 proxy

[client.server]
address = "your-server.example.com:7777"
public_key = "ddeeff..."    # server's public key

[transport.raw-tcp]
# (no extra config needed for raw TCP)
```

---

## TLS / HTTPS in Production

The default compose file includes a `caddy` service that provisions Let's Encrypt
certificates automatically.

```yaml
# docker-compose.yml (excerpt)
caddy:
  image: caddy:2-alpine
  ports: ["80:80", "443:443"]
  volumes:
    - ./deploy/Caddyfile:/etc/caddy/Caddyfile
    - caddy_data:/data
```

Edit `deploy/Caddyfile`:

```
api.example.com {
  reverse_proxy umbra-api:8080
}

app.example.com {
  reverse_proxy umbra-web:3000
}
```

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

Prometheus scrapes `/metrics` from `umbra-server` and `umbra-api` every 15 s.
Grafana is pre-provisioned with the "Umbra Overview" dashboard.

- Prometheus: http://your-host:9090
- Grafana: http://your-host:3001 (default login `admin` / `umbra`)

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
docker compose logs -f umbra-server
docker compose logs -f umbra-api

# Structured JSON logs → pipe through jq
docker compose logs umbra-server | jq .
```

Structured fields included in every log line: `timestamp`, `level`, `service`,
`transport`, `session_id`, `event`.

---

## Backup & Recovery

The only persistent state is the `caddy_data` Docker volume (TLS certificates).
All other data is ephemeral.  Back up `umbra.toml` and your server key pair.
