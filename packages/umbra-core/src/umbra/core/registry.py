"""Transport registry — discover transport plugins via Python entry points.

Transports register themselves in their package's pyproject.toml:

    [project.entry-points."umbra.transports"]
    raw-tcp = "umbra.transport.raw.tcp:TcpTransport"
    whatsapp = "umbra.transport.social.whatsapp:WhatsAppTransport"

At runtime, ``TransportRegistry`` uses ``importlib.metadata.entry_points``
to enumerate all installed transports.  Third-party packages can add new
transports simply by installing a package that declares the entry point.
"""

from __future__ import annotations

import importlib
import importlib.metadata
from typing import Any

from umbra.common.errors import TransportNotFoundError
from umbra.common.logging import get_logger

log = get_logger(__name__)

_ENTRY_POINT_GROUP = "umbra.transports"


class TransportRegistry:
    """Lazy-loading registry of all installed Umbra transports.

    Transport classes are loaded on first access (lazy import), so packages
    that are not installed don't cause import errors at startup.
    """

    def __init__(self) -> None:
        self._discovered: dict[str, str] | None = None  # name → entry point value
        self._loaded: dict[str, type[Any]] = {}

    def _discover(self) -> dict[str, str]:
        """Enumerate all installed transport entry points."""
        result: dict[str, str] = {}
        eps = importlib.metadata.entry_points(group=_ENTRY_POINT_GROUP)
        for ep in eps:
            result[ep.name] = ep.value
        log.info("registry.transports_discovered", count=len(result), names=sorted(result))
        return result

    def _ensure_discovered(self) -> None:
        if self._discovered is None:
            self._discovered = self._discover()

    def available(self) -> list[str]:
        """Return a sorted list of all installed transport names."""
        self._ensure_discovered()
        assert self._discovered is not None
        return sorted(self._discovered.keys())

    def get(self, name: str) -> type[Any]:
        """Return the transport class for ``name``.

        Raises:
            TransportNotFoundError: if no transport with that name is installed.
        """
        if name in self._loaded:
            return self._loaded[name]

        self._ensure_discovered()
        assert self._discovered is not None

        if name not in self._discovered:
            raise TransportNotFoundError(name)

        # Load the class via entry point value string "module:ClassName"
        ep_value = self._discovered[name]
        try:
            module_path, class_name = ep_value.rsplit(":", 1)
            module = importlib.import_module(module_path)
            cls = getattr(module, class_name)
        except (ImportError, AttributeError) as exc:
            # Importing the transport module or locating the class failed.
            from umbra.common.errors import TransportError

            log.error("registry.transport_load_failed", name=name, ep=ep_value, error=str(exc))
            raise TransportError(
                f"Failed to load transport {name!r} from {ep_value!r}: {exc}"
            ) from exc

        log.debug("registry.transport_loaded", name=name, ep=ep_value)
        self._loaded[name] = cls
        return cls  # type: ignore[no-any-return]

    def create(self, name: str, **kwargs: Any) -> Any:  # noqa: ANN401
        """Instantiate a transport by name, passing ``kwargs`` to its constructor."""
        cls = self.get(name)
        return cls(**kwargs)

    def register(self, name: str, cls: type[Any]) -> None:
        """Manually register a transport class (useful in tests)."""
        self._loaded[name] = cls
        if self._discovered is None:
            self._discovered = {}
        self._discovered[name] = f"{cls.__module__}:{cls.__name__}"


# ─── Module-level singleton ────────────────────────────────────────────────────

_registry: TransportRegistry | None = None


def get_registry() -> TransportRegistry:
    """Return the global TransportRegistry singleton."""
    global _registry
    if _registry is None:
        _registry = TransportRegistry()
    return _registry
