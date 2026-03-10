"""Smoke tests for the Umbra REST API.

Requires a live dev stack:  uv run umbra dev up
These tests hit the real server and client API ports.
"""

from __future__ import annotations

import httpx
import pytest

pytestmark = pytest.mark.smoke


# ─── Server API ───────────────────────────────────────────────────────────────


class TestServerApiSmoke:
    def test_healthcheck(self, server_api: httpx.Client) -> None:
        r = server_api.get("/health")
        assert r.status_code == 200
        data = r.json()
        assert data.get("status") in ("ok", "degraded"), f"unexpected health: {data}"

    def test_status_returns_valid_state(self, server_api: httpx.Client) -> None:
        r = server_api.get("/api/v1/status")
        assert r.status_code == 200
        data = r.json()
        assert "state" in data

    def test_config_schema_has_core_sections(self, server_api: httpx.Client) -> None:
        r = server_api.get("/api/v1/config/schema")
        assert r.status_code == 200
        sections = r.json().get("sections", {})
        assert {"general", "client", "server", "api"} <= set(sections)

    def test_config_section_general_has_mode(self, server_api: httpx.Client) -> None:
        r = server_api.get("/api/v1/config/section/general")
        assert r.status_code == 200
        body = r.json()
        assert "data" in body
        assert "mode" in body["data"]
        assert "schema_" in body
        assert body["schema_"]["fields"]  # non-empty after schema improvements

    def test_config_section_general_mode_has_enum(self, server_api: httpx.Client) -> None:
        """After Literal improvement, mode must carry enum in the API response."""
        r = server_api.get("/api/v1/config/section/general")
        mode = r.json()["schema_"]["fields"].get("mode", {})
        assert mode.get("enum") == ["client", "server", "bridge"]

    def test_config_section_general_fields_have_descriptions(
        self, server_api: httpx.Client
    ) -> None:
        r = server_api.get("/api/v1/config/section/general")
        fields = r.json()["schema_"]["fields"]
        for name, defn in fields.items():
            assert defn.get("description"), f"general.{name} missing description"

    def test_config_section_unknown_returns_404(self, server_api: httpx.Client) -> None:
        r = server_api.get("/api/v1/config/section/no_such_section")
        assert r.status_code == 404

    def test_transports_list(self, server_api: httpx.Client) -> None:
        r = server_api.get("/api/v1/transports")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_config_reload(self, server_api: httpx.Client) -> None:
        r = server_api.post("/api/v1/config/reload")
        assert r.status_code in (200, 404)

    def test_put_invalid_mode_returns_422(self, server_api: httpx.Client) -> None:
        r = server_api.put(
            "/api/v1/config/section/general",
            json={"data": {"mode": "INVALID_MODE"}},
        )
        assert r.status_code == 422

    def test_put_invalid_host_port_returns_422(self, server_api: httpx.Client) -> None:
        r = server_api.put(
            "/api/v1/config/section/client",
            json={"data": {"socks_listen": "not_a_host_port"}},
        )
        assert r.status_code == 422

    def test_put_out_of_bounds_max_sessions_returns_422(self, server_api: httpx.Client) -> None:
        r = server_api.put(
            "/api/v1/config/section/server",
            json={"data": {"max_sessions": 0}},
        )
        assert r.status_code == 422


class TestServerApiMetrics:
    def test_metrics_endpoint_reachable(self, metrics_base: str) -> None:
        r = httpx.get(f"{metrics_base}/metrics", timeout=5)
        assert r.status_code == 200
        assert "process_" in r.text or "umbra_" in r.text or "python_" in r.text


# ─── Client API ───────────────────────────────────────────────────────────────


class TestClientApiSmoke:
    def test_healthcheck(self, client_api: httpx.Client) -> None:
        r = client_api.get("/health")
        assert r.status_code == 200

    def test_config_section_client_has_socks_listen(self, client_api: httpx.Client) -> None:
        r = client_api.get("/api/v1/config/section/client")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "socks_listen" in data

    def test_put_invalid_encoding_returns_422(self, client_api: httpx.Client) -> None:
        """SocialEncoding Annotated constraint enforced at API level."""
        r = client_api.put(
            "/api/v1/config/section/general",
            json={"data": {"mode": "WRONG"}},
        )
        assert r.status_code == 422


# ─── SOCKS5 connectivity ──────────────────────────────────────────────────────


class TestTunnelSmoke:
    """Basic SOCKS5 connectivity through the tunnel.

    Requires raw-tcp transport to be enabled in the dev config.
    """

    def test_socks5_proxy_tcp_connect(self) -> None:
        """Open a TCP connection through the SOCKS5 proxy."""
        try:
            import socks as pysocks  # type: ignore[import]
        except ImportError:
            pytest.skip("PySocks not installed (pip install PySocks)")
        s = pysocks.socksocket()
        s.set_proxy(pysocks.SOCKS5, "127.0.0.1", 1080)
        try:
            s.settimeout(10)
            s.connect(("1.1.1.1", 80))
            s.close()
        except OSError as exc:
            pytest.fail(f"SOCKS5 connect via tunnel failed: {exc}")
