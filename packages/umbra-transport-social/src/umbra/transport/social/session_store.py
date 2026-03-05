"""Social transport — persistent session storage.

Stores platform session credentials (cookies, auth tokens, Baileys keys) on
disk so the user does not have to re-authenticate after restarting Umbra.

Each session is stored in a sub-directory under ``state/<platform>/``.
Contents are JSON-encoded and flushed on every write.

Usage::

    store = SessionStore("state/whatsapp/", platform="whatsapp")
    store.save("account", {"jid": "+1234567890@s.whatsapp.net",
                           "creds": {...}})
    data = store.load("account")
    store.delete("account")
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from umbra.common.logging import get_logger

log = get_logger(__name__)


class SessionStore:
    """Simple filesystem-backed key-value store for platform session data.

    Args:
        base_dir: Root directory for this platform's sessions.
        platform:  Short name used in log messages (e.g. ``"whatsapp"``).

    """

    def __init__(self, base_dir: str | Path, platform: str = "social") -> None:
        self._root = Path(base_dir)
        self._root.mkdir(parents=True, exist_ok=True)
        self._platform = platform

    # ───────────────────────────────────────────────── public API ──────────────

    def save(self, key: str, data: dict[str, Any]) -> None:
        """Persist *data* under *key*.

        The value is written atomically using a temp file + rename to avoid
        partial writes corrupt the session on crash.
        """
        path = self._path(key)
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)
            log.debug("session_store.saved", platform=self._platform, key=key)
        except OSError as exc:
            log.error("session_store.save_error", platform=self._platform, key=key, error=str(exc))
            raise

    def load(self, key: str) -> dict[str, Any] | None:
        """Load and return persisted data for *key*, or ``None`` if not found."""
        path = self._path(key)
        if not path.exists():
            return None
        try:
            data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            log.debug("session_store.loaded", platform=self._platform, key=key)
            return data
        except (OSError, json.JSONDecodeError) as exc:
            log.warning(
                "session_store.load_error",
                platform=self._platform,
                key=key,
                error=str(exc),
            )
            return None

    def delete(self, key: str) -> bool:
        """Delete session data for *key*.  Returns ``True`` if it existed."""
        path = self._path(key)
        if path.exists():
            path.unlink()
            log.info("session_store.deleted", platform=self._platform, key=key)
            return True
        return False

    def list_keys(self) -> list[str]:
        """Return all currently stored session keys."""
        return [
            p.stem for p in self._root.iterdir() if p.suffix == ".json" and p.is_file()
        ]

    def exists(self, key: str) -> bool:
        """Return ``True`` if session *key* is stored on disk."""
        return self._path(key).exists()

    def clear(self) -> int:
        """Delete all sessions.  Returns number of sessions removed."""
        count = 0
        for path in self._root.glob("*.json"):
            path.unlink()
            count += 1
        log.info("session_store.cleared", platform=self._platform, count=count)
        return count

    # ───────────────────────────────────────────── internal ──────────────────

    def _path(self, key: str) -> Path:
        # Sanitise key to prevent path traversal
        safe = "".join(c if c.isalnum() or c in "-_+." else "_" for c in key)
        return self._root / f"{safe}.json"


__all__ = ["SessionStore"]
