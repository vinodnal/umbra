# Umbra — System Design Diagram

End-to-end view of how traffic flows through Umbra, how transports plug in,
and how the management plane connects to the running daemons.

```mermaid
flowchart TB
    subgraph CENSORED["🔒 Censored Network"]
        direction TB
        APP["User App\n(Browser / curl)"]
        CLIENT_SOCKS["SOCKS5 / HTTP Proxy\n127.0.0.1:1080"]
        CLIENT_STACK["Protocol Stack\n─────────────────\nyamux  multiplexer\nNoise IK  encrypt\nmsgpack + padding\ntransport encoder"]
        APP -->|TCP| CLIENT_SOCKS
        CLIENT_SOCKS -->|streams| CLIENT_STACK
    end

    subgraph TRANSPORTS["📡 Covert Transport Layer  (entry-points plugin system)"]
        direction LR
        T_TCP["raw-tcp\nraw-tls\nraw-ws"]
        T_WA["WhatsApp\nMessenger\nInstagram"]
        T_WEBRTC["WebRTC\nData Channel"]
        T_DNS["DNS\nTunnel"]
    end

    CLIENT_STACK -->|bytes| T_TCP
    CLIENT_STACK -->|"encoded\nmessages"| T_WA
    CLIENT_STACK -->|"DTLS\nframes"| T_WEBRTC
    CLIENT_STACK -->|"query\n/ response"| T_DNS

    subgraph BRIDGE["WhatsApp Bridge (Node.js subprocess)"]
        BAILEYS["Baileys\n(TypeScript)\nSignal Protocol E2EE"]
    end
    T_WA <-->|"JSON-RPC\nstdin/stdout"| BAILEYS
    BAILEYS <-->|WhatsApp Web| WA_SERVERS[("WhatsApp\nServers")]

    subgraph FREE["🌐 Free Network"]
        direction TB
        SERVER_STACK["Protocol Stack\n─────────────────\ntransport decoder\nmsgpack  unframe\nNoise IK  decrypt\nyamux  demux"]
        RELAY["Stream Handler\nrelay → destination\nTCP connect per stream"]
        DEST["Destination\n(websites, services)"]
        SERVER_STACK -->|streams| RELAY
        RELAY -->|TCP| DEST
    end

    T_TCP -->|bytes| SERVER_STACK
    WA_SERVERS -->|messages| BAILEYS
    T_WEBRTC -->|DTLS| SERVER_STACK
    T_DNS -->|encoded| SERVER_STACK

    subgraph MGMT["⚙️ Management Plane"]
        direction LR
        CLI["umbra CLI\n(typer + rich)"]
        WEB["umbra-web\n(Next.js)\nlocalhost:3001"]
        API_EMB["REST API\n(FastAPI — embedded\ninside daemon)\n:8081 / :8082"]
        CLI -->|HTTP| API_EMB
        WEB -->|HTTP| API_EMB
    end

    CLIENT_STACK -. "daemon=self\n(live stats)" .-> API_EMB
    SERVER_STACK -. "daemon=self\n(live stats)" .-> API_EMB

    subgraph OBSERVE["📊 Observability"]
        PROM["Prometheus\n:9090"]
        GRAF["Grafana\n:3001"]
        PROM --> GRAF
    end

    API_EMB -->|/metrics| PROM

    classDef censored fill:#1a1a2e,color:#e0e0ff,stroke:#4444aa
    classDef free fill:#0d2b1a,color:#e0ffe0,stroke:#44aa44
    classDef transport fill:#2b1a0d,color:#ffe0c0,stroke:#aa7744
    classDef mgmt fill:#1a0d2b,color:#f0e0ff,stroke:#8844aa
    classDef observe fill:#2b2b0d,color:#fffff0,stroke:#aaaa44
    classDef bridge fill:#2b0d0d,color:#ffe0e0,stroke:#aa4444

    class CENSORED,APP,CLIENT_SOCKS,CLIENT_STACK censored
    class FREE,SERVER_STACK,RELAY,DEST free
    class TRANSPORTS,T_TCP,T_WA,T_WEBRTC,T_DNS transport
    class MGMT,CLI,WEB,API_EMB mgmt
    class OBSERVE,PROM,GRAF observe
    class BRIDGE,BAILEYS,WA_SERVERS bridge
```

---

## What the diagram shows

### Traffic path (left to right)

1. **User App** makes a normal TCP connection to the local SOCKS5/HTTP proxy.
2. **SOCKS5 Proxy** extracts the destination (`CONNECT example.com:443`) and hands it to the tunnel orchestrator.
3. **Protocol Stack** (client-side) wraps the bytes in three layers — yamux stream frame → Noise IK ciphertext → msgpack+padding envelope — then passes the opaque blob to whichever transport is active.
4. **Transport** carries the blob across the censored network using an unblockable medium:
   - **raw-tcp / raw-tls / raw-ws** — direct socket or WebSocket, optionally via CDN domain fronting
   - **WhatsApp / Messenger / Instagram** — encoded as text messages via the Node.js Baileys bridge
   - **WebRTC** — DTLS data channel between browser peers
   - **DNS** — encoded in query subdomains / TXT responses
5. **Protocol Stack** (server-side) reverses the process: decode → decrypt → demux.
6. **Stream Handler** opens a real TCP connection to the ultimate destination and relays bytes in both directions.

### Protocol stack layers

| Layer | Component | Purpose |
|-------|-----------|---------|
| L3 | SOCKS5 / HTTP proxy | Accept app connections, extract destination |
| L2 | yamux | Multiplex many streams over one transport connection |
| L1 | Noise IK | Mutual authentication + E2EE (1 RTT, WireGuard-style) |
| L0 | msgpack framing | Length-prefix + random padding (traffic analysis resistance) |
| L-1 | Transport encode | Platform-specific encoding (base65536, DNS labels, …) |

### Management plane

The REST API (`umbra-api` library) is **embedded inside the running daemon** —
`create_app(daemon=self)` is called at startup so the `/api/v1/status` endpoint
always has a live reference to the daemon's stats object. No separate API process
is needed or started. The server exposes it on `:8081`; the client on `:8082`
(configurable via `[api] listen` in their respective config files).

### Plugin system

Every transport is a separate Python package that registers itself via a
`umbra.transports` entry-point group in its `pyproject.toml`:

```toml
[project.entry-points."umbra.transports"]
raw-tcp = "umbra.transport.raw.tcp:TcpTransport"
```

The `TransportRegistry` in `umbra-core` discovers all installed transports at
runtime via `importlib.metadata.entry_points()`. Third-party transports work
without touching core code.
