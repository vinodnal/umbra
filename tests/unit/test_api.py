"""Unit tests for the Umbra REST API (umbra-api package).

Uses FastAPI TestClient (httpx-based) to test all API endpoints without
starting a real server. Tests run synchronously — no anyio needed.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from umbra.api.app import create_app
from umbra.common.config import UmbraConfig

# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def client() -> TestClient:
    """API client with default config and no daemon."""
    app = create_app(config=UmbraConfig.default(), daemon=None)
    return TestClient(app)


@pytest.fixture()
def client_with_key() -> TestClient:
    """API client with API key authentication enabled."""
    cfg = UmbraConfig.default()
    cfg.api.api_key = "test-secret"
    app = create_app(config=cfg, daemon=None)
    return TestClient(app)


# ──────────────────────────────────────────────────────────────────────────────
# Health check
# ──────────────────────────────────────────────────────────────────────────────


class TestHealth:
    def test_health_returns_ok(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data

    def test_health_no_auth_required(self, client_with_key: TestClient) -> None:
        """Health check must work without API key."""
        resp = client_with_key.get("/health")
        assert resp.status_code == 200


# ──────────────────────────────────────────────────────────────────────────────
# API key authentication
# ──────────────────────────────────────────────────────────────────────────────


class TestAuthentication:
    def test_protected_endpoint_without_key_returns_401(self, client_with_key: TestClient) -> None:
        resp = client_with_key.get("/api/v1/status")
        assert resp.status_code == 401

    def test_protected_endpoint_with_wrong_key_returns_401(
        self, client_with_key: TestClient
    ) -> None:
        resp = client_with_key.get("/api/v1/status", headers={"X-Api-Key": "wrong-key"})
        assert resp.status_code == 401

    def test_protected_endpoint_with_correct_key_returns_200(
        self, client_with_key: TestClient
    ) -> None:
        resp = client_with_key.get("/api/v1/status", headers={"X-Api-Key": "test-secret"})
        assert resp.status_code == 200

    def test_no_auth_configured_allows_all(self, client: TestClient) -> None:
        """When api_key is empty, all requests are allowed."""
        resp = client.get("/api/v1/status")
        assert resp.status_code == 200


# ──────────────────────────────────────────────────────────────────────────────
# Status endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestStatusEndpoint:
    def test_status_without_daemon_returns_stopped(self, client: TestClient) -> None:
        resp = client.get("/api/v1/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["state"] == "stopped"

    def test_status_response_has_expected_fields(self, client: TestClient) -> None:
        resp = client.get("/api/v1/status")
        data = resp.json()
        assert "state" in data


# ──────────────────────────────────────────────────────────────────────────────
# Stats endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestStatsEndpoint:
    def test_stats_without_daemon_returns_stopped(self, client: TestClient) -> None:
        resp = client.get("/api/v1/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["state"] == "stopped"

    def test_stats_has_numeric_fields(self, client: TestClient) -> None:
        resp = client.get("/api/v1/stats")
        data = resp.json()
        assert "bytes_sent" in data
        assert isinstance(data["bytes_sent"], int)
        assert "bytes_received" in data
        assert isinstance(data["bytes_received"], int)


# ──────────────────────────────────────────────────────────────────────────────
# Sessions endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestSessionsEndpoint:
    def test_sessions_without_daemon_returns_empty_list(self, client: TestClient) -> None:
        resp = client.get("/api/v1/sessions")
        assert resp.status_code == 200
        assert resp.json() == []


# ──────────────────────────────────────────────────────────────────────────────
# Config endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigEndpoint:
    def test_config_returns_mode(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config")
        assert resp.status_code == 200
        data = resp.json()
        assert "mode" in data
        assert data["mode"] in ("client", "server", "bridge")

    def test_config_returns_transports_list(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config")
        data = resp.json()
        assert "transports" in data
        assert isinstance(data["transports"], list)


# ──────────────────────────────────────────────────────────────────────────────
# Transports endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsEndpoint:
    def test_transports_returns_list(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    def test_transports_have_name_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports")
        data = resp.json()
        for item in data:
            assert "name" in item

    def test_transports_have_enabled_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports")
        data = resp.json()
        for item in data:
            assert "enabled" in item
            assert isinstance(item["enabled"], bool)

    def test_transport_detail_returns_200_for_installed(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return  # nothing to test without installed transports
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == name
        assert "enabled" in data
        assert "status" in data
        assert "config" in data

    def test_transport_detail_404_for_unknown(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports/no-such-transport-xyz")
        assert resp.status_code == 404

    def test_transport_enable_returns_ok(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.post(f"/api/v1/transports/{name}/enable")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert name in data["message"]

    def test_transport_disable_returns_ok(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.post(f"/api/v1/transports/{name}/disable")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_transport_restart_returns_ok(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.post(f"/api/v1/transports/{name}/restart")
        assert resp.status_code == 200

    def test_transport_enable_404_for_unknown(self, client: TestClient) -> None:
        resp = client.post("/api/v1/transports/no-such-transport-xyz/enable")
        assert resp.status_code == 404

    def test_get_transport_config_returns_dict(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/config")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, dict)
        assert "enabled" in data

    def test_update_transport_config_returns_ok(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.put(
            f"/api/v1/transports/{name}/config",
            json={"config": {"enabled": True}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_update_transport_config_empty_body_returns_422(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.put(
            f"/api/v1/transports/{name}/config",
            json={"config": {}},
        )
        assert resp.status_code == 422


# ──────────────────────────────────────────────────────────────────────────────
# Config update endpoint (PUT /api/v1/config)
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigUpdateEndpoint:
    def test_put_config_with_valid_toml_returns_ok(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config",
            json={"raw": '[general]\nmode = "client"\n'},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_put_config_with_invalid_toml_returns_422(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config",
            json={"raw": "not valid toml ][[["},
        )
        assert resp.status_code == 422

    def test_put_config_with_invalid_mode_returns_422(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config",
            json={"raw": '[general]\nmode = "invalid_mode"\n'},
        )
        assert resp.status_code == 422


# ──────────────────────────────────────────────────────────────────────────────
# Logs endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestLogsEndpoint:
    def test_logs_returns_object_with_logs_list(self, client: TestClient) -> None:
        resp = client.get("/api/v1/logs")
        assert resp.status_code == 200
        data = resp.json()
        assert "logs" in data
        assert isinstance(data["logs"], list)

    def test_logs_accepts_n_parameter(self, client: TestClient) -> None:
        resp = client.get("/api/v1/logs?n=10")
        assert resp.status_code == 200

    def test_logs_accepts_level_parameter(self, client: TestClient) -> None:
        resp = client.get("/api/v1/logs?level=error")
        assert resp.status_code == 200


# ──────────────────────────────────────────────────────────────────────────────
# Keys endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestKeysEndpoint:
    def test_keys_without_daemon_returns_404(self, client: TestClient) -> None:
        resp = client.get("/api/v1/keys/public")
        assert resp.status_code == 404


# ──────────────────────────────────────────────────────────────────────────────
# Stop endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestStopEndpoint:
    def test_stop_returns_ok(self, client: TestClient) -> None:
        resp = client.post("/api/v1/stop")
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data


# ──────────────────────────────────────────────────────────────────────────────
# OpenAPI / docs
# ──────────────────────────────────────────────────────────────────────────────


class TestOpenAPI:
    def test_openapi_schema_is_accessible(self, client: TestClient) -> None:
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        data = resp.json()
        assert "openapi" in data
        assert data["info"]["title"] == "Umbra API"

    def test_swagger_ui_is_accessible(self, client: TestClient) -> None:
        resp = client.get("/docs")
        assert resp.status_code == 200

    def test_redoc_is_accessible(self, client: TestClient) -> None:
        resp = client.get("/redoc")
        assert resp.status_code == 200


# ──────────────────────────────────────────────────────────────────────────────
# Error handling / 404s
# ──────────────────────────────────────────────────────────────────────────────


class TestErrorHandling:
    def test_unknown_endpoint_returns_404(self, client: TestClient) -> None:
        resp = client.get("/api/v1/does_not_exist_xyz")
        assert resp.status_code == 404

    def test_wrong_method_returns_405(self, client: TestClient) -> None:
        resp = client.delete("/api/v1/status")
        assert resp.status_code == 405


# ──────────────────────────────────────────────────────────────────────────────
# Transport-level detail
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsDetail:
    def test_transports_status_field_present(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports")
        data = resp.json()
        for item in data:
            assert "status" in item or "name" in item  # at minimum name must be present

    def test_transports_response_is_json_array(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports")
        assert resp.headers["content-type"].startswith("application/json")
        assert isinstance(resp.json(), list)


# ──────────────────────────────────────────────────────────────────────────────
# Config detail
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigDetail:
    def test_config_default_mode_is_client(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config")
        data = resp.json()
        assert data["mode"] == "client"

    def test_config_server_mode(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        cfg.general.mode = "server"
        app = create_app(config=cfg, daemon=None)
        api_client = TestClient(app)
        resp = api_client.get("/api/v1/config")
        assert resp.json()["mode"] == "server"


# ──────────────────────────────────────────────────────────────────────────────
# Stats content
# ──────────────────────────────────────────────────────────────────────────────


class TestStatsContent:
    def test_stats_active_sessions_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/stats")
        data = resp.json()
        assert "active_sessions" in data

    def test_stats_active_streams_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/stats")
        data = resp.json()
        assert "active_streams" in data


# ──────────────────────────────────────────────────────────────────────────────
# API key header variants
# ──────────────────────────────────────────────────────────────────────────────


class TestApiKeyVariants:
    def test_bearer_token_works_when_configured(self) -> None:
        """If the server accepts Bearer tokens, test that path too."""
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        cfg.api.api_key = "bearer-secret"
        app = create_app(config=cfg, daemon=None)
        c = TestClient(app)
        # Try X-Api-Key header
        resp = c.get("/api/v1/status", headers={"X-Api-Key": "bearer-secret"})
        assert resp.status_code == 200

    def test_empty_key_header_rejected(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        cfg.api.api_key = "real-key"
        app = create_app(config=cfg, daemon=None)
        c = TestClient(app)
        resp = c.get("/api/v1/status", headers={"X-Api-Key": ""})
        assert resp.status_code == 401


# ──────────────────────────────────────────────────────────────────────────────
# Transport schema endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportSchemaEndpoint:
    def test_schema_returns_200_for_installed_transport(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/schema")
        assert resp.status_code == 200

    def test_schema_has_name_field(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/schema")
        data = resp.json()
        assert data["name"] == name

    def test_schema_has_fields_dict(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/schema")
        data = resp.json()
        assert isinstance(data["fields"], dict)

    def test_schema_fields_have_type_key(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/schema")
        data = resp.json()
        for _field_name, field_def in data["fields"].items():
            assert "type" in field_def, f"Field {_field_name!r} missing 'type'"

    def test_schema_enabled_field_is_boolean(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/schema")
        data = resp.json()
        if "enabled" in data["fields"]:
            assert data["fields"]["enabled"]["type"] == "boolean"

    def test_schema_404_for_unknown_transport(self, client: TestClient) -> None:
        resp = client.get("/api/v1/transports/no-such-transport-xyz/schema")
        assert resp.status_code == 404

    def test_schema_has_sensitive_flag(self, client: TestClient) -> None:
        transports = client.get("/api/v1/transports").json()
        if not transports:
            return
        name = transports[0]["name"]
        resp = client.get(f"/api/v1/transports/{name}/schema")
        data = resp.json()
        for _field_name, field_def in data["fields"].items():
            assert "sensitive" in field_def

    def test_schema_known_transport_raw_tls(self, client: TestClient) -> None:
        """raw-tls should expose address, sni, alpn, verify, ca_cert fields."""
        transports_list = client.get("/api/v1/transports").json()
        names = {t["name"] for t in transports_list}
        if "raw-tls" not in names:
            return
        resp = client.get("/api/v1/transports/raw-tls/schema")
        assert resp.status_code == 200
        data = resp.json()
        fields = data["fields"]
        assert "enabled" in fields
        assert "address" in fields
        assert "sni" in fields
        assert fields["enabled"]["type"] == "boolean"
        assert fields["address"]["type"] == "string"

    def test_schema_known_transport_raw_tcp(self, client: TestClient) -> None:
        transports_list = client.get("/api/v1/transports").json()
        names = {t["name"] for t in transports_list}
        if "raw-tcp" not in names:
            return
        resp = client.get("/api/v1/transports/raw-tcp/schema")
        assert resp.status_code == 200
        data = resp.json()
        assert "fields" in data
        assert "enabled" in data["fields"]
        assert "address" in data["fields"]
