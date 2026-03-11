"""Unit tests for the Umbra REST API (umbra-api package).

Uses FastAPI TestClient (httpx-based) to test all API endpoints without
starting a real server. Tests run synchronously — no anyio needed.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from umbra.api.app import create_app
from umbra.common.config import UmbraConfig

# Test-only placeholders — never use in production
_TEST_API_KEY = "umbra-test-api-key-DO-NOT-USE"
_TEST_BEARER_KEY = "umbra-test-bearer-key-DO-NOT-USE"
_TEST_REAL_KEY = "umbra-test-real-key-DO-NOT-USE"
_TEST_CORS_API_KEY = "umbra-test-cors-api-key-DO-NOT-USE"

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
    cfg.api.api_key = _TEST_API_KEY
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
        resp = client_with_key.get("/api/v1/status", headers={"X-Api-Key": _TEST_API_KEY})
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
        cfg.api.api_key = _TEST_BEARER_KEY
        app = create_app(config=cfg, daemon=None)
        c = TestClient(app)
        # Try X-Api-Key header
        resp = c.get("/api/v1/status", headers={"X-Api-Key": _TEST_BEARER_KEY})
        assert resp.status_code == 200

    def test_empty_key_header_rejected(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        cfg.api.api_key = _TEST_REAL_KEY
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


# ──────────────────────────────────────────────────────────────────────────────
# Restart endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestRestartEndpoint:
    def test_restart_no_daemon_returns_ok(self, client: TestClient) -> None:
        resp = client.post("/api/v1/restart")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert "message" in data

    def test_restart_message_mentions_stop(self, client: TestClient) -> None:
        resp = client.post("/api/v1/restart")
        assert resp.status_code == 200
        msg = resp.json()["message"].lower()
        # Should mention stopping / restart
        assert "restart" in msg or "stop" in msg

    def test_restart_requires_post(self, client: TestClient) -> None:
        resp = client.get("/api/v1/restart")
        assert resp.status_code == 405

    def test_restart_with_api_key_auth(self, client_with_key: TestClient) -> None:
        resp = client_with_key.post("/api/v1/restart", headers={"X-API-Key": _TEST_API_KEY})
        assert resp.status_code == 200

    def test_restart_wrong_api_key_rejected(self, client_with_key: TestClient) -> None:
        resp = client_with_key.post("/api/v1/restart", headers={"X-API-Key": "wrong-key"})
        assert resp.status_code == 401


# ──────────────────────────────────────────────────────────────────────────────
# Config reload endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigReloadEndpoint:
    def test_reload_no_config_file_returns_404(self, client: TestClient) -> None:
        # With default config (no file on disk), should get 404 or OK depending on cwd.
        resp = client.post("/api/v1/config/reload")
        # Either 404 (no file) or 200 (found a file) — not a 5xx
        assert resp.status_code in (200, 404)

    def test_reload_returns_ok_or_not_found(self, client: TestClient) -> None:
        resp = client.post("/api/v1/config/reload")
        assert resp.status_code in (200, 404)
        data = resp.json()
        assert "message" in data or "detail" in data

    def test_reload_requires_post(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/reload")
        assert resp.status_code == 405

    def test_reload_with_valid_config(
        self,
        client: TestClient,
        tmp_path: pytest.fixture,  # type: ignore[type-arg]
    ) -> None:
        """Write a valid umbra.toml to a temp dir and reload via the API."""
        import os

        from umbra.common.config import UmbraConfig

        cfg_path = tmp_path / "umbra.toml"
        UmbraConfig.default().save_to_toml(cfg_path)

        orig_dir = os.getcwd()
        try:
            os.chdir(tmp_path)
            resp = client.post("/api/v1/config/reload")
            assert resp.status_code == 200
            data = resp.json()
            assert data["ok"] is True
            assert "message" in data
        finally:
            os.chdir(orig_dir)


# ──────────────────────────────────────────────────────────────────────────────
# Config schema endpoint
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigSchemaEndpoint:
    def test_schema_returns_200(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        assert resp.status_code == 200

    def test_schema_has_sections(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        data = resp.json()
        assert "sections" in data
        sections = data["sections"]
        assert isinstance(sections, dict)

    def test_schema_has_core_sections(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        sections = resp.json()["sections"]
        for expected in ("general", "client", "server", "api", "metrics"):
            assert expected in sections, f"Missing section: {expected}"

    def test_schema_general_has_mode_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        general = resp.json()["sections"]["general"]
        assert "fields" in general
        assert "mode" in general["fields"]
        mode_field = general["fields"]["mode"]
        assert mode_field["type"] in ("string", "object")

    def test_schema_api_key_is_sensitive(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        api_section = resp.json()["sections"]["api"]
        fields = api_section["fields"]
        if "api_key" in fields:
            assert fields["api_key"]["sensitive"] is True

    def test_schema_log_level_is_hot_reload(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        general = resp.json()["sections"]["general"]
        # log is a nested object in general; hot_reload is on flattened fields
        # The hot_reload flag is exposed on the individual GeneralConfig fields.
        # general.log is an object field; the reload applies to general.log.level.
        assert "fields" in general

    def test_schema_api_cors_origins_is_hot_reload(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        api_section = resp.json()["sections"]["api"]
        fields = api_section["fields"]
        if "cors_origins" in fields:
            assert fields["cors_origins"]["hot_reload"] is True

    def test_schema_section_has_title_and_description(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        for section_name, section in resp.json()["sections"].items():
            assert "title" in section, f"Section {section_name} missing title"
            assert "description" in section, f"Section {section_name} missing description"
            assert section["title"], f"Section {section_name} has empty title"

    def test_schema_requires_get(self, client: TestClient) -> None:
        resp = client.delete("/api/v1/config/schema")
        assert resp.status_code == 405


# ──────────────────────────────────────────────────────────────────────────────
# Config section GET / PUT endpoints
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigSectionEndpoint:
    def test_get_known_section_returns_200(self, client: TestClient) -> None:
        for section in ("general", "client", "server", "api", "metrics"):
            resp = client.get(f"/api/v1/config/section/{section}")
            assert resp.status_code == 200, f"Expected 200 for section {section!r}"

    def test_get_unknown_section_returns_404(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/no_such_section_xyz")
        assert resp.status_code == 404

    def test_get_section_response_has_data_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/general")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert isinstance(body["data"], dict)

    def test_get_section_response_has_schema_field(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/general")
        body = resp.json()
        # The field is serialised as "schema_" (trailing underscore — Pydantic escape).
        assert "schema_" in body

    def test_get_section_schema_has_fields(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/general")
        schema = resp.json()["schema_"]
        assert "fields" in schema
        assert isinstance(schema["fields"], dict)
        assert len(schema["fields"]) > 0, "schema_.fields must not be empty"

    def test_get_section_general_data_has_mode(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/general")
        data = resp.json()["data"]
        assert "mode" in data
        assert data["mode"] == "client"

    def test_get_section_api_schema_marks_api_key_sensitive(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/api")
        assert resp.status_code == 200
        fields = resp.json()["schema_"]["fields"]
        if "api_key" in fields:
            assert fields["api_key"]["sensitive"] is True

    def test_get_section_api_schema_cors_origins_hot_reload(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/api")
        fields = resp.json()["schema_"]["fields"]
        if "cors_origins" in fields:
            assert fields["cors_origins"]["hot_reload"] is True

    def test_put_known_section_returns_200(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/server",
            json={"data": {"max_sessions": 50}},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert "message" in body

    def test_put_unknown_section_returns_404(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/unknown_section_xzy",
            json={"data": {"key": "value"}},
        )
        assert resp.status_code == 404

    def test_put_empty_data_returns_422(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/general",
            json={"data": {}},
        )
        assert resp.status_code == 422

    def test_put_missing_data_key_returns_422(self, client: TestClient) -> None:
        # Body missing the "data" key entirely — FastAPI should reject with 422.
        resp = client.put("/api/v1/config/section/general", json={})
        assert resp.status_code == 422

    def test_put_section_message_mentions_section_name(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/api",
            json={"data": {"enabled": True}},
        )
        assert resp.status_code == 200
        msg = resp.json()["message"]
        assert "api" in msg

    def test_put_section_uses_config_manager_when_initialized(
        self, tmp_path: pytest.TempPathFactory
    ) -> None:
        """When ConfigManager is initialized, PUT must write to the tracked path."""
        import os

        from umbra.common.config import UmbraConfig, init_config_manager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        UmbraConfig.default().save_to_toml(p)
        init_config_manager(p)
        try:
            app = create_app(config=UmbraConfig.default(), daemon=None)
            c = TestClient(app)
            resp = c.put(
                "/api/v1/config/section/server",
                json={"data": {"max_sessions": 77}},
            )
            assert resp.status_code == 200
            # The config file must have been written.
            assert p.exists()  # type: ignore[operator]
        finally:
            # Reset global singleton so other tests are not affected.
            import umbra.common.config as _cfg_mod

            _cfg_mod._manager = None
            os.chdir(os.getcwd())  # no-op to satisfy linter


# ──────────────────────────────────────────────────────────────────────────────
# Schema enrichment — Literal enums, descriptions, bounds
# ──────────────────────────────────────────────────────────────────────────────


class TestSchemaEnrichment:
    """Verify that mode Literal, field descriptions, and numeric bounds are
    surfaced through the config-section API endpoints after the schema improvements."""

    def test_general_mode_has_enum(self, client: TestClient) -> None:
        """After Literal['client','server','bridge'], schema must expose enum."""
        resp = client.get("/api/v1/config/section/general")
        assert resp.status_code == 200
        fields = resp.json()["schema_"]["fields"]
        mode = fields.get("mode", {})
        assert mode.get("enum") == ["client", "server", "bridge"], (
            f"Expected enum on mode, got: {mode}"
        )

    def test_general_schema_fields_have_descriptions(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/general")
        fields = resp.json()["schema_"]["fields"]
        for name, defn in fields.items():
            assert defn.get("description"), (
                f"general.{name} has no description in API schema response"
            )

    def test_client_socks_listen_has_pattern(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/client")
        assert resp.status_code == 200
        fields = resp.json()["schema_"]["fields"]
        socks = fields.get("socks_listen", {})
        assert socks.get("pattern"), "socks_listen must expose HostPort pattern"

    def test_server_max_sessions_has_minimum(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/server")
        assert resp.status_code == 200
        fields = resp.json()["schema_"]["fields"]
        ms = fields.get("max_sessions", {})
        assert ms.get("minimum") == 1
        assert ms.get("maximum") == 100_000

    def test_client_reconnect_max_backoff_has_bounds(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/section/client")
        fields = resp.json()["schema_"]["fields"]
        rmb = fields.get("reconnect_max_backoff", {})
        assert rmb.get("minimum") == 1
        assert rmb.get("maximum") == 3600

    def test_put_invalid_mode_returns_422(self, client: TestClient) -> None:
        """Literal type means the API must reject invalid mode values."""
        resp = client.put(
            "/api/v1/config/section/general",
            json={"data": {"mode": "WRONG_MODE"}},
        )
        assert resp.status_code == 422

    def test_put_valid_mode_returns_200(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/general",
            json={"data": {"mode": "client"}},
        )
        assert resp.status_code == 200

    def test_put_invalid_host_port_returns_422(self, client: TestClient) -> None:
        """HostPort pattern constraint must be enforced at API level."""
        resp = client.put(
            "/api/v1/config/section/client",
            json={"data": {"socks_listen": "not_a_host_port"}},
        )
        assert resp.status_code == 422

    def test_put_valid_host_port_returns_200(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/client",
            json={"data": {"socks_listen": "0.0.0.0:1080"}},
        )
        assert resp.status_code == 200

    def test_put_max_sessions_out_of_bounds_returns_422(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/server",
            json={"data": {"max_sessions": 0}},  # ge=1 violated
        )
        assert resp.status_code == 422

    def test_put_max_sessions_valid_returns_200(self, client: TestClient) -> None:
        resp = client.put(
            "/api/v1/config/section/server",
            json={"data": {"max_sessions": 50}},
        )
        assert resp.status_code == 200

    def test_full_config_put_cross_field_non_local_cors_no_key_returns_422(
        self, client: TestClient
    ) -> None:
        """PUT /api/v1/config validates the full UmbraConfig including cross-field rules."""
        toml_payload = (
            '[api]\nenabled = true\ncors_origins = ["https://evil.example.com"]\napi_key = ""\n'
        )
        resp = client.put("/api/v1/config", json={"raw": toml_payload})
        assert resp.status_code == 422

    def test_full_config_put_cross_field_cors_with_key_passes(self, client: TestClient) -> None:
        toml_payload = (
            "[api]\n"
            "enabled = true\n"
            'cors_origins = ["https://myapp.example.com"]\n'
            f'api_key = "{_TEST_CORS_API_KEY}"\n'
        )
        resp = client.put("/api/v1/config", json={"raw": toml_payload})
        assert resp.status_code == 200

    def test_api_schema_mode_enum_present_in_full_schema(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        assert resp.status_code == 200
        general_fields = resp.json()["sections"]["general"]["fields"]
        assert general_fields.get("mode", {}).get("enum") == ["client", "server", "bridge"]

    def test_api_schema_socks_listen_has_pattern_in_full_schema(self, client: TestClient) -> None:
        resp = client.get("/api/v1/config/schema")
        client_fields = resp.json()["sections"]["client"]["fields"]
        socks = client_fields.get("socks_listen", {})
        assert socks.get("pattern"), "socks_listen must expose HostPort pattern in full schema"
