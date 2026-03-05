"""Root pytest configuration and fixtures for Umbra tests."""

from __future__ import annotations

import pytest


# Mark all tests in tests/unit/ as unit tests
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        path = str(item.fspath)
        if "/unit/" in path or "\\unit\\" in path:
            item.add_marker(pytest.mark.unit)
        elif "/integration/" in path or "\\integration\\" in path:
            item.add_marker(pytest.mark.integration)
        elif "/e2e/" in path or "\\e2e\\" in path:
            item.add_marker(pytest.mark.e2e)
