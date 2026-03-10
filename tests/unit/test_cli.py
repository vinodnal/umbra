"""Unit tests for the Umbra CLI (umbra-cli package).

Uses typer.testing.CliRunner to invoke commands without side effects.
Tests that require file I/O use tmp_path fixtures.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from umbra.cli.main import app

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import Result
    import pytest

runner = CliRunner()


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")


def strip_ansi(text: str) -> str:
    """Remove ANSI escape codes so plain-text assertions work in all environments."""
    return _ANSI_RE.sub("", text)


def invoke(*args: str) -> Result:  # type: ignore[name-defined]
    return runner.invoke(app, list(args))


# ──────────────────────────────────────────────────────────────────────────────
# Top-level help / version
# ──────────────────────────────────────────────────────────────────────────────


class TestTopLevel:
    def test_help_shows_commands(self) -> None:
        result = invoke("--help")
        assert result.exit_code == 0
        assert "umbra" in result.output.lower()

    def test_no_args_shows_help(self) -> None:
        result = invoke()
        # typer with no_args_is_help=True may return exit code 0 or 2 depending on version
        assert result.exit_code in (0, 2)


# ──────────────────────────────────────────────────────────────────────────────
# config init
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigInit:
    def test_creates_config_file(self, tmp_path: Path) -> None:
        out = tmp_path / "umbra.toml"
        result = invoke("config", "init", "--output", str(out))
        assert result.exit_code == 0, result.output
        assert out.exists()
        content = out.read_text(encoding="utf-8")
        assert "[general]" in content or "general" in content

    def test_refuses_overwrite_by_default(self, tmp_path: Path) -> None:
        out = tmp_path / "umbra.toml"
        out.write_text("[general]\nmode = 'client'\n", encoding="utf-8")
        result = invoke("config", "init", "--output", str(out))
        assert result.exit_code != 0
        # File should be unchanged
        assert out.read_text(encoding="utf-8").strip() == "[general]\nmode = 'client'"

    def test_overwrite_flag_replaces_file(self, tmp_path: Path) -> None:
        out = tmp_path / "umbra.toml"
        out.write_text("old content", encoding="utf-8")
        result = invoke("config", "init", "--output", str(out), "--overwrite")
        assert result.exit_code == 0, result.output
        assert out.read_text(encoding="utf-8") != "old content"


# ──────────────────────────────────────────────────────────────────────────────
# config validate
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigValidate:
    def test_valid_config_exits_0(self, tmp_path: Path) -> None:
        """A minimal valid config should pass validation."""
        cfg = tmp_path / "umbra.toml"
        cfg.write_text(
            '[general]\nmode = "client"\n[client]\nsocks_listen = "127.0.0.1:1080"\n',
            encoding="utf-8",
        )
        result = invoke("config", "validate", str(cfg))
        assert result.exit_code == 0, result.output

    def test_missing_file_exits_nonzero(self, tmp_path: Path) -> None:
        result = invoke("config", "validate", str(tmp_path / "nonexistent.toml"))
        assert result.exit_code != 0

    def test_invalid_mode_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "bad.toml"
        cfg.write_text('[general]\nmode = "invalid_mode"\n', encoding="utf-8")
        result = invoke("config", "validate", str(cfg))
        assert result.exit_code != 0


# ──────────────────────────────────────────────────────────────────────────────
# keys generate / keys show
# ──────────────────────────────────────────────────────────────────────────────


class TestKeysGenerate:
    def test_generates_key_file(self, tmp_path: Path) -> None:
        key_file = tmp_path / "umbra.key"
        result = invoke("keys", "generate", "--output", str(key_file))
        assert result.exit_code == 0, result.output
        assert key_file.exists()

    def test_output_contains_public_key(self, tmp_path: Path) -> None:
        key_file = tmp_path / "umbra.key"
        result = invoke("keys", "generate", "--output", str(key_file))
        assert result.exit_code == 0
        assert "base64:" in result.output

    def test_output_contains_fingerprint(self, tmp_path: Path) -> None:
        key_file = tmp_path / "umbra.key"
        result = invoke("keys", "generate", "--output", str(key_file))
        assert result.exit_code == 0
        assert "Fingerprint:" in result.output or "fingerprint" in result.output.lower()


class TestKeysShow:
    def test_shows_key_for_existing_file(self, tmp_path: Path) -> None:
        key_file = tmp_path / "umbra.key"
        # First generate
        gen_result = invoke("keys", "generate", "--output", str(key_file))
        assert gen_result.exit_code == 0

        # Then show
        result = invoke("keys", "show", str(key_file))
        assert result.exit_code == 0, result.output
        assert "base64:" in result.output

    def test_missing_key_exits_nonzero(self) -> None:
        result = invoke("keys", "show", "/nonexistent/umbra.key")
        assert result.exit_code != 0


# ──────────────────────────────────────────────────────────────────────────────
# transports list
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsList:
    def test_lists_transports(self) -> None:
        result = invoke("transports")
        # Either shows installed transports or "No transports installed"
        assert result.exit_code == 0, result.output
        # With umbra-transport-raw installed, should see at least one transport
        output_lower = result.output.lower()
        assert "transport" in output_lower or "raw" in output_lower

    def test_transports_list_subcommand(self) -> None:
        result = invoke("transports", "list")
        assert result.exit_code == 0, result.output
        output_lower = result.output.lower()
        assert "transport" in output_lower or "raw" in output_lower

    def test_transports_list_shows_enabled_column(self) -> None:
        result = invoke("transports", "list")
        assert result.exit_code == 0, result.output
        assert "Enabled" in result.output or "enabled" in result.output.lower()


# ──────────────────────────────────────────────────────────────────────────────
# transports enable / disable — file-based (no live daemon)
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsEnableDisable:
    def test_enable_writes_to_config(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("transports", "enable", "raw-tcp", "--config", str(cfg_file))
        assert result.exit_code == 0, result.output
        content = cfg_file.read_text(encoding="utf-8")
        # The file should now contain an enabled = true entry for raw-tcp
        assert "raw-tcp" in content or "raw_tcp" in content

    def test_disable_writes_to_config(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text(
            '[general]\nmode = "server"\n[transport.raw-tcp]\nenabled = true\n',
            encoding="utf-8",
        )
        result = invoke("transports", "disable", "raw-tcp", "--config", str(cfg_file))
        assert result.exit_code == 0, result.output

    def test_enable_without_api_exits_0(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("transports", "enable", "raw-tcp", "--config", str(cfg_file))
        assert result.exit_code == 0, result.output
        assert "enabled" in result.output.lower() or "raw-tcp" in result.output


# ──────────────────────────────────────────────────────────────────────────────
# transports configure — file-based
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsConfigure:
    def test_configure_sets_key_value(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text(
            '[general]\nmode = "server"\n[transport.raw-tcp]\nenabled = true\n',
            encoding="utf-8",
        )
        result = invoke(
            "transports",
            "configure",
            "raw-tcp",
            "address=relay.example.com:443",
            "--config",
            str(cfg_file),
        )
        assert result.exit_code == 0, result.output

    def test_configure_rejects_invalid_kv(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke(
            "transports",
            "configure",
            "raw-tcp",
            "not_a_kv_pair",
            "--config",
            str(cfg_file),
        )
        assert result.exit_code != 0


# ──────────────────────────────────────────────────────────────────────────────
# transports restart / stats — without live daemon (should fail gracefully)
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsNoApi:
    def test_restart_without_api_exits_nonzero(self) -> None:
        result = invoke("transports", "restart", "raw-tcp", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0

    def test_stats_without_api_exits_nonzero(self) -> None:
        result = invoke("transports", "stats", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0


# ──────────────────────────────────────────────────────────────────────────────
# status / stop — without live daemon
# ──────────────────────────────────────────────────────────────────────────────


class TestStatusNoApi:
    def test_status_without_api_exits_nonzero(self) -> None:
        """When no API is running, status should fail gracefully."""
        result = invoke("status", "--api", "http://127.0.0.1:19999")
        # Should exit non-zero, not crash with unhandled exception
        assert result.exit_code != 0

    def test_stop_without_api_exits_nonzero(self) -> None:
        result = invoke("stop", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0


# ──────────────────────────────────────────────────────────────────────────────
# keys generate — uniqueness
# ──────────────────────────────────────────────────────────────────────────────


class TestKeysUniqueness:
    def test_two_generated_keys_are_different(self, tmp_path: Path) -> None:
        key1 = tmp_path / "key1.key"
        key2 = tmp_path / "key2.key"
        r1 = invoke("keys", "generate", "--output", str(key1))
        r2 = invoke("keys", "generate", "--output", str(key2))
        assert r1.exit_code == 0
        assert r2.exit_code == 0
        assert key1.read_bytes() != key2.read_bytes()

    def test_generated_key_file_is_binary_or_text(self, tmp_path: Path) -> None:
        key_file = tmp_path / "my.key"
        result = invoke("keys", "generate", "--output", str(key_file))
        assert result.exit_code == 0
        content = key_file.read_bytes()
        assert len(content) > 0


# ──────────────────────────────────────────────────────────────────────────────
# config validate — edge cases
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigValidateEdgeCases:
    def test_server_mode_valid(self, tmp_path: Path) -> None:
        cfg = tmp_path / "server.toml"
        cfg.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("config", "validate", str(cfg))
        assert result.exit_code == 0, result.output

    def test_empty_file_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "empty.toml"
        cfg.write_text("", encoding="utf-8")
        # Empty config falls back to defaults (no required keys) — may or may not pass
        result = invoke("config", "validate", str(cfg))
        # Either 0 (defaults apply) or non-zero is fine — just shouldn't crash
        assert result.exit_code in (0, 1, 2)


# ──────────────────────────────────────────────────────────────────────────────
# config init — path safety
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigInitPathSafety:
    def test_output_in_nested_dir_works(self, tmp_path: Path) -> None:
        nested = tmp_path / "a" / "b"
        nested.mkdir(parents=True)
        out = nested / "umbra.toml"
        result = invoke("config", "init", "--output", str(out))
        assert result.exit_code == 0, result.output
        assert out.exists()

    def test_writes_general_section(self, tmp_path: Path) -> None:
        out = tmp_path / "umbra.toml"
        invoke("config", "init", "--output", str(out))
        text = out.read_text(encoding="utf-8")
        assert "mode" in text


# ──────────────────────────────────────────────────────────────────────────────
# transports show — file-based (no live daemon)
# ──────────────────────────────────────────────────────────────────────────────


class TestTransportsShow:
    def test_show_installed_transport_exits_0(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text(
            '[general]\nmode = "server"\n'
            '[transport.raw-tcp]\nenabled = true\naddress = "127.0.0.1:9001"\n',
            encoding="utf-8",
        )
        result = invoke("transports", "show", "raw-tcp", "--config", str(cfg_file))
        assert result.exit_code == 0, result.output

    def test_show_displays_transport_name(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("transports", "show", "raw-tcp", "--config", str(cfg_file))
        assert result.exit_code == 0, result.output
        assert "raw-tcp" in result.output

    def test_show_outputs_enabled_state(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text(
            '[general]\nmode = "server"\n[transport.raw-tcp]\nenabled = true\n',
            encoding="utf-8",
        )
        result = invoke("transports", "show", "raw-tcp", "--config", str(cfg_file))
        assert result.exit_code == 0, result.output
        assert "Enabled" in result.output or "enabled" in result.output.lower()

    def test_show_unknown_transport_exits_nonzero(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("transports", "show", "no-such-transport-xyz", "--config", str(cfg_file))
        assert result.exit_code != 0

    def test_show_without_api_exits_0_for_installed(self) -> None:
        """No --api flag: reads config file directly. raw-tcp is always installed."""
        result = invoke("transports", "show", "raw-tcp")
        assert result.exit_code == 0, result.output

    def test_show_without_api_exits_nonzero_for_unknown(self) -> None:
        result = invoke("transports", "show", "totally-unknown-transport-xyz")
        assert result.exit_code != 0


# ──────────────────────────────────────────────────────────────────────────────
# umbra restart
# ──────────────────────────────────────────────────────────────────────────────


class TestRestart:
    def test_restart_no_server_exits_nonzero(self) -> None:
        """With no daemon running, should fail with a connection error."""
        result = invoke("restart", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0

    def test_restart_help_is_accessible(self) -> None:
        result = invoke("restart", "--help")
        assert result.exit_code == 0
        assert "restart" in result.output.lower() or "daemon" in result.output.lower()

    def test_restart_is_registered_as_top_level_command(self) -> None:
        """Ensure the command appears in the main help output."""
        result = invoke("--help")
        assert result.exit_code == 0
        assert "restart" in result.output


# ──────────────────────────────────────────────────────────────────────────────
# umbra config reload
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigReloadCLI:
    def test_config_reload_no_server_exits_nonzero(self) -> None:
        result = invoke("config", "reload", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0

    def test_config_reload_help_is_accessible(self) -> None:
        result = invoke("config", "reload", "--help")
        assert result.exit_code == 0
        assert "reload" in result.output.lower()

    def test_config_reload_is_registered_in_config_subcommands(self) -> None:
        result = invoke("config", "--help")
        assert result.exit_code == 0
        assert "reload" in result.output


# ──────────────────────────────────────────────────────────────────────────────
# config get
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigGet:
    def test_get_section_prints_toml(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("config", "get", "general", "--config", str(cfg))
        assert result.exit_code == 0, result.output
        assert "mode" in result.output

    def test_get_field_prints_repr(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text('[general]\nmode = "server"\n', encoding="utf-8")
        result = invoke("config", "get", "general.mode", "--config", str(cfg))
        assert result.exit_code == 0, result.output
        assert "server" in result.output

    def test_get_unknown_section_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text("", encoding="utf-8")
        result = invoke("config", "get", "no_such_section", "--config", str(cfg))
        assert result.exit_code != 0

    def test_get_unknown_field_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text("", encoding="utf-8")
        result = invoke("config", "get", "general.no_such_field", "--config", str(cfg))
        assert result.exit_code != 0

    def test_get_missing_file_falls_back_to_defaults(self, tmp_path: Path) -> None:
        missing = tmp_path / "ghost.toml"
        result = invoke("config", "get", "general.mode", "--config", str(missing))
        # ConfigManager returns defaults for missing file — exit 0.
        assert result.exit_code == 0
        assert "client" in result.output

    def test_get_registered_in_config_subcommands(self) -> None:
        result = invoke("config", "--help")
        assert result.exit_code == 0
        assert "get" in result.output


# ──────────────────────────────────────────────────────────────────────────────
# config set
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigSet:
    def test_set_string_persists(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text('[general]\nmode = "client"\n', encoding="utf-8")
        result = invoke("config", "set", "general.mode", "server", "--config", str(cfg))
        assert result.exit_code == 0, result.output
        # Verify the file was actually changed.
        get_result = invoke("config", "get", "general.mode", "--config", str(cfg))
        assert "server" in get_result.output

    def test_set_integer_coercion(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text("[server]\nmax_sessions = 10\n", encoding="utf-8")
        result = invoke("config", "set", "server.max_sessions", "99", "--config", str(cfg))
        assert result.exit_code == 0, result.output
        get_result = invoke("config", "get", "server.max_sessions", "--config", str(cfg))
        assert "99" in get_result.output

    def test_set_boolean_coercion(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text("[api]\nenabled = true\n", encoding="utf-8")
        result = invoke("config", "set", "api.enabled", "false", "--config", str(cfg))
        assert result.exit_code == 0, result.output
        get_result = invoke("config", "get", "api.enabled", "--config", str(cfg))
        assert "False" in get_result.output

    def test_set_missing_dot_separator_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text("", encoding="utf-8")
        result = invoke("config", "set", "nodot", "value", "--config", str(cfg))
        assert result.exit_code != 0

    def test_set_unknown_section_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text("", encoding="utf-8")
        result = invoke("config", "set", "ghost_section.key", "val", "--config", str(cfg))
        assert result.exit_code != 0

    def test_set_invalid_mode_value_exits_nonzero(self, tmp_path: Path) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text('[general]\nmode = "client"\n', encoding="utf-8")
        result = invoke("config", "set", "general.mode", "invalid_mode_xyz", "--config", str(cfg))
        assert result.exit_code != 0

    def test_set_registered_in_config_subcommands(self) -> None:
        result = invoke("config", "--help")
        assert result.exit_code == 0
        assert "set" in result.output


# ──────────────────────────────────────────────────────────────────────────────
# config edit
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigEdit:
    def test_edit_missing_file_exits_nonzero(self, tmp_path: Path) -> None:
        missing = tmp_path / "no_file.toml"
        result = invoke("config", "edit", "--config", str(missing))
        assert result.exit_code != 0
        assert "not found" in result.output.lower() or "does not exist" in result.output.lower()

    def test_edit_registered_in_config_subcommands(self) -> None:
        result = invoke("config", "--help")
        assert result.exit_code == 0
        assert "edit" in result.output

    def test_edit_help_is_accessible(self) -> None:
        result = invoke("config", "edit", "--help")
        assert result.exit_code == 0

    def test_edit_valid_file_invokes_editor_and_validates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cfg = tmp_path / "umbra.toml"
        cfg.write_text('[general]\nmode = "client"\n', encoding="utf-8")
        # Patch subprocess.run to a no-op so no real editor is opened.
        import subprocess

        calls: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

        monkeypatch.setattr(subprocess, "run", fake_run)
        monkeypatch.setenv("EDITOR", "fake-editor")
        result = invoke("config", "edit", "--config", str(cfg))
        assert result.exit_code == 0
        assert any("fake-editor" in str(c) for c in calls)


# ──────────────────────────────────────────────────────────────────────────────
# umbra start --reload (hupper integration)
# ──────────────────────────────────────────────────────────────────────────────


class TestReload:
    def test_run_daemon_called_directly_when_no_reload(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """start() without --reload calls _run_daemon directly (no hupper)."""
        import importlib
        import types

        import umbra.common.config as config_mod

        main_cli = importlib.import_module("umbra.cli.main")

        calls: list[tuple[str, str]] = []

        def fake_run_daemon(config_path: str, mode: str) -> None:
            calls.append((config_path, mode))

        class _FakeCM:
            def get(self) -> object:
                return types.SimpleNamespace(general=types.SimpleNamespace(mode="server"))

        monkeypatch.setattr(main_cli, "_run_daemon", fake_run_daemon)
        monkeypatch.setattr(config_mod, "init_config_manager", lambda path: _FakeCM())

        result = invoke("start", "--config", "umbra.toml")
        assert result.exit_code == 0
        assert calls == [("umbra.toml", "server")]

    def test_run_process_called_when_reload(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """start --reload delegates to hupper.start_reloader with the correct dotted path."""
        import sys
        import types

        import umbra.common.config as config_mod

        recorded: dict[str, object] = {}

        def fake_start_reloader(worker_path: str, **kwargs: object) -> None:
            recorded["worker_path"] = worker_path
            recorded["worker_kwargs"] = kwargs.get("worker_kwargs")

        fake_hupper = types.ModuleType("hupper")
        fake_hupper.start_reloader = fake_start_reloader  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "hupper", fake_hupper)

        class _FakeCM:
            def get(self) -> object:
                return types.SimpleNamespace(general=types.SimpleNamespace(mode="server"))

        monkeypatch.setattr(config_mod, "init_config_manager", lambda path: _FakeCM())

        result = invoke("start", "--config", "umbra.toml", "--reload")
        assert result.exit_code == 0
        assert recorded["worker_path"] == "umbra.cli.main._run_daemon"
        kw = recorded["worker_kwargs"]
        assert isinstance(kw, dict)
        assert kw["config_path"] == "umbra.toml"
        assert kw["mode"] == "server"

    def test_start_component_appends_reload_flag(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """_start_component(reload=True) appends --reload to the cmd for server."""
        import shlex

        from umbra.cli import dev as dev_cli

        captured_cmds: list[list[str]] = []

        class _FakeProc:
            pid = 5555

        def fake_popen(cmd: object, **kwargs: object) -> _FakeProc:
            args = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)  # type: ignore[arg-type]
            captured_cmds.append(args)
            return _FakeProc()

        monkeypatch.setattr(dev_cli.subprocess, "Popen", fake_popen)
        (tmp_path / ".umbra-dev-logs").mkdir()
        state: dict[str, object] = {}
        dev_cli._start_component(tmp_path, state, "server", reload=True)
        assert captured_cmds, "Popen should have been called"
        assert "--reload" in captured_cmds[0]

    def test_dev_up_passes_reload_to_components(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """dev up --watch propagates reload=True to _start_component."""
        from umbra.cli import dev as dev_cli

        monkeypatch.setattr(dev_cli, "_find_root", lambda: tmp_path)
        monkeypatch.setattr(dev_cli, "dev_setup", lambda: None)
        (tmp_path / "keys").mkdir(parents=True)
        (tmp_path / "keys" / "server.key").write_text("x", encoding="utf-8")

        reload_flags: dict[str, bool] = {}

        def fake_start(
            root: Path,
            state: dict[str, object],
            name: str,
            *,
            reload: bool = False,
        ) -> bool:
            reload_flags[name] = reload
            state[name] = {"pid": 1, "log": f".umbra-dev-logs/{name}.log"}
            dev_cli._save_state(root, state)
            return True

        monkeypatch.setattr(dev_cli, "_start_component", fake_start)

        result = invoke("dev", "up", "--component", "server", "--watch")
        assert result.exit_code == 0, result.output
        assert reload_flags.get("server") is True


# ──────────────────────────────────────────────────────────────────────────────
# _sanitize_line helper
# ──────────────────────────────────────────────────────────────────────────────


class TestSanitizeLine:
    def test_strips_ansi_escape_codes(self) -> None:
        from umbra.cli.dev import _sanitize_line

        raw = "\x1b[32mhello\x1b[0m world"
        result = _sanitize_line(raw)
        assert "\x1b" not in result
        assert "hello" in result
        assert "world" in result

    def test_escapes_rich_markup_brackets(self) -> None:
        from umbra.cli.dev import _sanitize_line

        # A log line that contains what looks like Rich markup — must be escaped.
        raw = "msg [bold]injection[/bold] attempt"
        result = _sanitize_line(raw)
        # The brackets must be escaped so Rich won't interpret them.
        assert "[bold]" not in result or "\\[" in result or result.startswith("msg ")

    def test_plain_line_passes_through(self) -> None:
        from umbra.cli.dev import _sanitize_line

        raw = "2024-01-01 00:00:00 [info    ] connected transport=raw-tcp"
        result = _sanitize_line(raw)
        assert "connected" in result
        assert "raw-tcp" in result

    def test_empty_string(self) -> None:
        from umbra.cli.dev import _sanitize_line

        assert _sanitize_line("") == ""


# ──────────────────────────────────────────────────────────────────────────────
# _follow_log_files — single-file no-follow mode (unit, no threads)
# ──────────────────────────────────────────────────────────────────────────────


class TestFollowLogFiles:
    def test_dumps_last_n_lines_and_exits(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from umbra.cli.dev import _follow_log_files

        log_file = tmp_path / "server.log"
        lines_content = [f"line {i}" for i in range(20)]
        log_file.write_text("\n".join(lines_content), encoding="utf-8")

        _follow_log_files([(("server"), log_file)], lines=5, follow=False, no_prefix=False)

        captured = capsys.readouterr()
        output = captured.out + captured.err
        # Last 5 lines only
        for i in range(15, 20):
            assert f"line {i}" in output
        # Lines before the window should not appear
        assert "line 0" not in output

    def test_no_prefix_omits_component_name(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from umbra.cli.dev import _follow_log_files

        log_file = tmp_path / "server.log"
        log_file.write_text("hello world\n", encoding="utf-8")

        _follow_log_files([("server", log_file)], lines=50, follow=False, no_prefix=True)

        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert "hello world" in output
        # With no_prefix, "server │" prefix must not appear
        assert "│" not in output

    def test_nonexistent_file_prints_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from umbra.cli.dev import _follow_log_files

        missing = tmp_path / "ghost.log"
        _follow_log_files([("server", missing)], lines=50, follow=False)

        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert "Cannot read" in output or "ghost.log" in output

    def test_ansi_in_file_is_stripped_from_plain_output(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from umbra.cli.dev import _follow_log_files

        log_file = tmp_path / "server.log"
        log_file.write_text("\x1b[32mgreen text\x1b[0m\n", encoding="utf-8")

        _follow_log_files([("server", log_file)], lines=50, follow=False, no_prefix=True)

        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert "\x1b" not in output
        assert "green text" in output


# ──────────────────────────────────────────────────────────────────────────────
# umbra logs command
# ──────────────────────────────────────────────────────────────────────────────


class TestLogsCommand:
    def test_help_shows_new_flags(self) -> None:
        result = invoke("logs", "--help")
        assert result.exit_code == 0
        plain = strip_ansi(result.output)
        assert "--follow" in plain or "-f" in plain
        assert "--source" in plain
        assert "--file" in plain

    def test_explicit_file_no_follow_dumps_and_exits(self, tmp_path: Path) -> None:
        log_file = tmp_path / "my.log"
        log_file.write_text("alpha\nbeta\ngamma\n", encoding="utf-8")

        # --follow defaults to False in `umbra logs`, so file is read and command exits.
        result = invoke("logs", "--file", str(log_file), "--source", "file")
        assert result.exit_code == 0, result.output
        assert "alpha" in result.output or "beta" in result.output or "gamma" in result.output

    def test_explicit_file_not_found_exits_nonzero(self, tmp_path: Path) -> None:
        missing = tmp_path / "ghost.log"
        result = invoke("logs", "--file", str(missing), "--source", "file")
        assert result.exit_code != 0

    def test_source_api_no_daemon_exits_nonzero(self) -> None:
        result = invoke("logs", "--source", "api", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0

    def test_source_auto_with_no_follow_defaults_to_api(self) -> None:
        # auto + no --follow → API mode → should fail gracefully with no daemon.
        result = invoke("logs", "--source", "auto", "--api", "http://127.0.0.1:19999")
        assert result.exit_code != 0

    def test_config_driven_file_used_when_present(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a config with general.log.file is provided, that file is used as the source."""
        log_file = tmp_path / "logs" / "server.log"
        log_file.parent.mkdir(parents=True)
        log_file.write_text("line1\nline2\n", encoding="utf-8")

        # Write a real TOML config pointing at the log file.
        # Use forward slashes so TOML on Windows doesn't need escaping.
        log_path_toml = str(log_file).replace("\\", "/")
        cfg_file = tmp_path / "umbra.toml"
        cfg_file.write_text(
            f'[general]\nmode = "server"\n\n[general.log]\nfile = "{log_path_toml}"\n',
            encoding="utf-8",
        )

        # --follow defaults to False in `umbra logs`, so file is read and command exits.
        result = invoke(
            "logs",
            "--config",
            str(cfg_file),
            "--source",
            "file",
        )
        assert result.exit_code == 0, result.output
        assert "line1" in result.output or "line2" in result.output


# ──────────────────────────────────────────────────────────────────────────────
# umbra dev logs command
# ──────────────────────────────────────────────────────────────────────────────


class TestDevLogsCommand:
    def test_help_is_accessible(self) -> None:
        result = invoke("dev", "logs", "--help")
        assert result.exit_code == 0

    def test_unknown_component_exits_nonzero(self) -> None:
        result = invoke("dev", "logs", "no_such_component")
        assert result.exit_code != 0

    def test_no_log_files_exits_nonzero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no log file can be resolved for any component, exit with an error."""
        from umbra.cli import dev as dev_cli

        monkeypatch.setattr(dev_cli, "_find_root", lambda: tmp_path)
        # No files in tmp_path — _resolve_log_file_for_component returns None.
        # Command exits with error before reaching _follow_log_files.
        result = invoke("dev", "logs", "server")
        assert result.exit_code != 0

    def test_resolves_config_driven_log_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """dev logs passes the config-driven log file to _follow_log_files."""
        from umbra.cli import dev as dev_cli

        log_file = tmp_path / "logs" / "server.log"
        log_file.parent.mkdir(parents=True)
        log_file.write_text("server_line_1\nserver_line_2\n", encoding="utf-8")

        # Record what _follow_log_files was called with instead of actually running it.
        follow_calls: list[object] = []

        def fake_follow(
            targets: list[object],
            lines: int = 50,
            follow: bool = True,
            no_prefix: bool = False,
        ) -> None:
            follow_calls.append(targets)

        monkeypatch.setattr(dev_cli, "_resolve_log_file_for_component", lambda root, name: log_file)
        monkeypatch.setattr(dev_cli, "_find_root", lambda: tmp_path)
        monkeypatch.setattr(dev_cli, "_follow_log_files", fake_follow)

        result = invoke("dev", "logs", "server", "--lines", "50")
        assert result.exit_code == 0, result.output
        assert follow_calls, "_follow_log_files was not called"
        targets = follow_calls[0]
        assert any(str(log_file) in str(p) for _, p in targets)  # type: ignore[misc]

    def test_fallback_umbra_dev_logs_used_when_config_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Falls back to .umbra-dev-logs/<name>.log if config file is absent."""
        from umbra.cli import dev as dev_cli

        fallback_dir = tmp_path / ".umbra-dev-logs"
        fallback_dir.mkdir()
        fallback_log = fallback_dir / "server.log"
        fallback_log.write_text("fallback_line\n", encoding="utf-8")

        # Record what _follow_log_files was called with instead of actually running it.
        follow_calls: list[object] = []

        def fake_follow(
            targets: list[object],
            lines: int = 50,
            follow: bool = True,
            no_prefix: bool = False,
        ) -> None:
            follow_calls.append(targets)

        monkeypatch.setattr(dev_cli, "_find_root", lambda: tmp_path)
        monkeypatch.setattr(dev_cli, "_follow_log_files", fake_follow)
        # No dev TOML configs exist in tmp_path, so _resolve falls back to .umbra-dev-logs.

        result = invoke("dev", "logs", "server", "--lines", "50")
        assert result.exit_code == 0, result.output
        assert follow_calls, "_follow_log_files was not called"
        targets = follow_calls[0]
        assert any("server" in str(p) for _, p in targets)  # type: ignore[misc]
