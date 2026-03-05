#!/usr/bin/env python3
"""Dev key setup — run once before starting the dev stack.

Generates server and client key pairs if they don't already exist,
registers the client public key with the server, and updates
config/dev-client.toml with the server's public key.

Usage:
    uv run python scripts/dev_setup.py
"""

from __future__ import annotations

import base64
import shutil
import sys
from pathlib import Path

# ── ensure repo root is on sys.path ──────────────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "packages/umbra-core/src"))
sys.path.insert(0, str(ROOT / "packages/umbra-common/src"))

from umbra.core.crypto import KeyPair  # noqa: E402


def main() -> None:
    keys = ROOT / "keys"
    allowed = keys / "allowed"
    allowed.mkdir(parents=True, exist_ok=True)

    # ── Server key ────────────────────────────────────────────────────────────
    server_key_path = keys / "server.key"
    if server_key_path.exists():
        server_kp = KeyPair.load(server_key_path)
        print(f"[server key]  exists  → {server_key_path}")
    else:
        server_kp = KeyPair.generate_and_save(server_key_path)
        print(f"[server key]  created → {server_key_path}")

    server_pub_b64 = base64.b64encode(server_kp.public).decode()
    print(f"              fingerprint: {server_kp.fingerprint}")

    # ── Client key ────────────────────────────────────────────────────────────
    client_key_path = keys / "client.key"
    if client_key_path.exists():
        client_kp = KeyPair.load(client_key_path)
        print(f"[client key]  exists  → {client_key_path}")
    else:
        client_kp = KeyPair.generate_and_save(client_key_path)
        print(f"[client key]  created → {client_key_path}")

    print(f"              fingerprint: {client_kp.fingerprint}")

    # ── Register client public key with server ────────────────────────────────
    client_pub_path = allowed / "client.pub"
    client_pub_b64 = base64.b64encode(client_kp.public).decode()
    client_pub_path.write_text(f"base64:{client_pub_b64}\n", encoding="utf-8")
    print(f"[allowed key] written  → {client_pub_path}")

    # ── Patch config/dev-client.toml ─────────────────────────────────────────
    client_cfg_path = ROOT / "config" / "dev-client.toml"
    if client_cfg_path.exists():
        original = client_cfg_path.read_text(encoding="utf-8")
        import re
        patched = re.sub(
            r'^server_public_key\s*=\s*"[^"]*"',
            f'server_public_key = "base64:{server_pub_b64}"',
            original,
            flags=re.MULTILINE,
        )
        if patched != original:
            client_cfg_path.write_text(patched, encoding="utf-8")
            print(f"[dev-client]  updated server_public_key in {client_cfg_path.relative_to(ROOT)}")
        else:
            print(f"[dev-client]  server_public_key already current")
    else:
        print(f"[dev-client]  {client_cfg_path} not found — skip patch")

    print()
    print("Setup complete. Start the dev stack:")
    print("  VS Code:  Ctrl+Shift+P → 'Tasks: Run Task' → 'Umbra: Dev Stack'")
    print("  Terminal: see scripts/dev.ps1")


if __name__ == "__main__":
    main()
