# WebRTC Transport (`webrtc`)

The WebRTC transport tunnels Umbra data over a WebRTC data channel. WebRTC is used
by browsers for real-time communication (video calls, games) and is extremely
difficult to block without breaking large portions of the web.

STUN/TURN servers are used for NAT traversal, allowing connections between peers
behind NAT without a fixed server IP.

## How It Works

```
Client                          Server
  │                               │
  ├── offer SDP  ──(signaling)──► │
  │◄── answer SDP ──              │
  │                               │
  ├── ICE candidates exchanged ──►│
  │◄── ICE candidates ────────────│
  │                               │
  └── DataChannel established ───►└── RTCDataChannel "umbra"
```

1. Client sends an SDP offer to the signaling endpoint.
2. Server responds with an SDP answer.
3. ICE (STUN/TURN) negotiates the best pathway.
4. An `RTCDataChannel` named `"umbra"` carries the tunneled data.

## Address Format

The address is the **signaling server URL**:

```
https://signal.example.com/api/v1/signal
```

## Configuration (`umbra.toml`)

```toml
[transport.webrtc]
signaling_url        = "https://signal.example.com/api/v1/signal"
stun_servers         = ["stun:stun.l.google.com:19302"]
channel_name         = "umbra"
connect_timeout      = 30.0
ice_transport_policy = "all"   # "relay" to force TURN only
```

### Signaling server config

```toml
[server.webrtc]
listen        = "0.0.0.0:8090"
offer_timeout = 60.0
poll_timeout  = 30.0
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `stun_servers` | Google STUN | List of STUN/TURN server URIs |
| `channel_name` | `"umbra"` | RTCDataChannel label |
| `connect_timeout` | `30.0` | ICE negotiation timeout (seconds) |
| `ice_transport_policy` | `"all"` | `"relay"` forces traffic through TURN |

## TURN Server

For environments that block UDP or require relayed connections, configure a TURN
server:

```toml
stun_servers = [
  "turn:turn.example.com:3478?transport=tcp",
  "stun:stun.l.google.com:19302",
]
```

## Usage

```python
from umbra.transport.webrtc.transport import WebRTCTransport

transport = WebRTCTransport()
await transport.connect("https://signal.example.com/api/v1/signal")
await transport.send(b"data")
data = await transport.recv()
await transport.close()
```

## Signaling API

The built-in signaling server exposes:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/offer` | `POST` | Submit SDP offer, receive session ID |
| `/answer/{id}` | `GET` | Poll for SDP answer |
| `/ice/{id}` | `POST` / `GET` | Exchange ICE candidates |

## Limitations

| Feature | Support |
|---------|---------|
| Browser compatibility | ✅ (aiortc is spec-compliant) |
| NAT traversal | ✅ STUN/TURN |
| TURN relay | ✅ |
| Throughput | Medium (~10–50 Mbps) |
| Latency | Low once connected |

## When to Use

Use the WebRTC transport when:
- A public STUN/TURN server is accessible
- You want peer-to-peer connections without a relay server IP
- The environment allows WebRTC (browser-based environments)
