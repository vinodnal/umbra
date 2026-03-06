#!/usr/bin/env python3
"""Dev key setup — run once before starting the dev stack.

Generates server and client key pairs if they don't already exist,
registers the client public key with the server, and updates
config/dev-client.toml with the server's public key.

Also patches Twitter/X transport credentials into the dev configs when
the following environment variables are set:

  Client account
    UMBRA_DEV_TWITTER_CLIENT_USERNAME   Twitter username (without @)
    UMBRA_DEV_TWITTER_CLIENT_EMAIL      Account email
    UMBRA_DEV_TWITTER_CLIENT_PASSWORD   Account password
    UMBRA_DEV_TWITTER_CLIENT_PEER_ID    Numeric user-ID of the server relay account

  Server / relay account
    UMBRA_DEV_TWITTER_SERVER_USERNAME   Twitter username (without @)
    UMBRA_DEV_TWITTER_SERVER_EMAIL      Account email
    UMBRA_DEV_TWITTER_SERVER_PASSWORD   Account password

Usage:
    uv run python scripts/dev_setup.py
"""

from __future__ import annotations

import base64
import os
from pathlib import Path
import re
import sys

# ── ensure repo root is on sys.path ──────────────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "packages/umbra-core/src"))
sys.path.insert(0, str(ROOT / "packages/umbra-common/src"))

from umbra.core.crypto import KeyPair  # noqa: E402

# ── TOML patching helpers ─────────────────────────────────────────────────────


def _set_toml_field(text: str, key: str, value: str | bool) -> str:
    """Replace the value of a TOML key in a [transport.twitter] section.

    Handles string values (quoted) and boolean values.
    Only replaces the first occurrence of ``key = ...`` after
    ``[transport.twitter]`` so we don't accidentally touch other sections.
    """
    if isinstance(value, bool):
        replacement = f"{key} = {'true' if value else 'false'}"
        pattern = rf"(?m)^({re.escape(key)}\s*=\s*)(?:true|false)"
    else:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        replacement = f'{key} = "{escaped}"'
        pattern = rf'(?m)^({re.escape(key)}\s*=\s*)"[^"]*"'
    return re.sub(pattern, replacement, text)


def _patch_twitter(cfg_path: Path, fields: dict[str, str | bool]) -> bool:
    """Patch *fields* in the ``[transport.twitter]`` block of *cfg_path*.

    Returns True if any change was written.
    """
    if not cfg_path.exists():
        return False
    original = cfg_path.read_text(encoding="utf-8")
    text = original
    for key, value in fields.items():
        text = _set_toml_field(text, key, value)
    if text != original:
        cfg_path.write_text(text, encoding="utf-8")
        return True
    return False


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

    # ── Patch config/dev-client.toml — Noise key ─────────────────────────────
    client_cfg_path = ROOT / "config" / "dev-client.toml"
    if client_cfg_path.exists():
        original = client_cfg_path.read_text(encoding="utf-8")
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
            print("[dev-client]  server_public_key already current")
    else:
        print(f"[dev-client]  {client_cfg_path} not found — skip patch")

    # ── Twitter/X dev credentials ─────────────────────────────────────────────
    print()
    _setup_twitter(ROOT)

    print()
    print("Setup complete. Start the dev stack:")
    print("  VS Code:  Ctrl+Shift+P → 'Tasks: Run Task' → 'Umbra: Dev Stack'")
    print("  Terminal: see scripts/dev.ps1")


def _setup_twitter(root: Path) -> None:
    """Patch Twitter credentials from env vars into dev configs if provided."""

    # ── Client vars ───────────────────────────────────────────────────────────
    c_user = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_USERNAME", "")
    c_email = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_EMAIL", "")
    c_pass = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_PASSWORD", "")
    c_peer_id = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_PEER_ID", "")

    # ── Server vars ───────────────────────────────────────────────────────────
    s_user = os.environ.get("UMBRA_DEV_TWITTER_SERVER_USERNAME", "")
    s_email = os.environ.get("UMBRA_DEV_TWITTER_SERVER_EMAIL", "")
    s_pass = os.environ.get("UMBRA_DEV_TWITTER_SERVER_PASSWORD", "")

    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"

    client_ready = bool(c_user and c_pass and c_peer_id)
    server_ready = bool(s_user and s_pass)

    # ── Patch client config ───────────────────────────────────────────────────
    if client_ready:
        fields: dict[str, str | bool] = {
            "enabled": True,
            "username": c_user,
            "password": c_pass,
            "address": c_peer_id,
        }
        if c_email:
            fields["email"] = c_email
        changed = _patch_twitter(client_cfg, fields)
        status = "updated" if changed else "already current"
        print(f"[twitter]     client  → {status} (user: @{c_user}, peer_id: {c_peer_id})")
    else:
        missing = []
        if not c_user:
            missing.append("UMBRA_DEV_TWITTER_CLIENT_USERNAME")
        if not c_pass:
            missing.append("UMBRA_DEV_TWITTER_CLIENT_PASSWORD")
        if not c_peer_id:
            missing.append("UMBRA_DEV_TWITTER_CLIENT_PEER_ID")
        print("[twitter]     client  → disabled (set env vars to enable):")
        for var in missing:
            print(f"                         export {var}=<value>")

    # ── Patch server config ───────────────────────────────────────────────────
    if server_ready:
        fields = {
            "enabled": True,
            "username": s_user,
            "password": s_pass,
        }
        if s_email:
            fields["email"] = s_email
        changed = _patch_twitter(server_cfg, fields)
        status = "updated" if changed else "already current"
        print(f"[twitter]     server  → {status} (user: @{s_user})")
        if not c_peer_id and s_user:
            print(
                "[twitter]     NOTE: set UMBRA_DEV_TWITTER_CLIENT_PEER_ID to the "
                f"numeric user-ID of @{s_user}"
            )
    else:
        missing = []
        if not s_user:
            missing.append("UMBRA_DEV_TWITTER_SERVER_USERNAME")
        if not s_pass:
            missing.append("UMBRA_DEV_TWITTER_SERVER_PASSWORD")
        print("[twitter]     server  → disabled (set env vars to enable):")
        for var in missing:
            print(f"                         export {var}=<value>")


if __name__ == "__main__":
    main()
