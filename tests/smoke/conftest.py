"""Smoke test fixtures.

Requires a live dev stack:  uv run umbra dev up

To run the smoke tests only:
    uv run pytest tests/smoke/ -v -m smoke

Smoke tests are NOT collected during the regular CI run (``uv run pytest tests/unit/``).
"""

from __future__ import annotations

import httpx
import pytest

_SERVER_API = "http://127.0.0.1:8081"
_CLIENT_API = "http://127.0.0.1:8082"
_METRICS = "http://127.0.0.1:9100"


@pytest.fixture(scope="session")
def server_api() -> httpx.Client:
    return httpx.Client(base_url=_SERVER_API, timeout=10)


@pytest.fixture(scope="session")
def client_api() -> httpx.Client:
    return httpx.Client(base_url=_CLIENT_API, timeout=10)


@pytest.fixture(scope="session")
def metrics_base() -> str:
    return _METRICS
