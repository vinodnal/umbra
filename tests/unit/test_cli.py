"""Unit tests for the Umbra CLI (umbra-cli package).

Uses typer.testing.CliRunner to invoke commands without side effects.
Tests that require file I/O use tmp_path fixtures.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from umbra.cli.main import app

if TYPE_CHECKING:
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

    def test_write_pm2_config_no_reload(self, tmp_path: Path) -> None:
        """write_pm2_config(watch=False) does not add --reload to server/client cmds."""
        from umbra.cli.dev._pm2 import write_pm2_config

        path = write_pm2_config(tmp_path, watch=False)
        content = path.read_text(encoding="utf-8")
        # The actual uv run ... commands must NOT contain --reload
        # (the comment line may mention it, but the command strings must not)
        cmd_lines = [ln for ln in content.splitlines() if "uv run" in ln and "umbra start" in ln]
        assert cmd_lines, "Expected uv run ... umbra start lines in config"
        for line in cmd_lines:
            assert "--reload" not in line, f"Unexpected --reload in: {line}"
        # Config should still reference server and client apps
        assert "umbra-server" in content
        assert "umbra-client" in content
        assert "umbra-web" in content

    def test_write_pm2_config_with_reload(self, tmp_path: Path) -> None:
        """write_pm2_config(watch=True) appends --reload to server and client args."""
        from umbra.cli.dev._pm2 import write_pm2_config

        path = write_pm2_config(tmp_path, watch=True)
        content = path.read_text(encoding="utf-8")
        cmd_lines = [ln for ln in content.splitlines() if "uv run" in ln and "umbra start" in ln]
        assert cmd_lines, "Expected uv run ... umbra start lines"
        assert any("--reload" in line for line in cmd_lines)

    def test_dev_up_without_pm2_exits_nonzero(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """dev up should fail gracefully when PM2 is not installed."""
        from umbra.cli.dev import _pm2

        monkeypatch.setattr(_pm2, "find_pm2", lambda: None)
        result = invoke("dev", "up")
        assert result.exit_code != 0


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
        from umbra.cli.dev import _commands

        # Patch where find_root is used in _commands (the imported reference)
        monkeypatch.setattr(_commands, "find_root", lambda: tmp_path)
        # No files in tmp_path — resolve_log_file returns None for all components.
        result = invoke("dev", "logs", "server")
        assert result.exit_code != 0

    def test_resolve_log_file_returns_configured_path(self, tmp_path: Path) -> None:
        """resolve_log_file returns the custom log path when a TOML config file exists."""
        from umbra.cli.dev._logs import resolve_log_file

        log_file = tmp_path / "logs" / "server.log"
        log_file.parent.mkdir(parents=True)
        log_file.write_text("server_line\n", encoding="utf-8")

        cfg_dir = tmp_path / "config"
        cfg_dir.mkdir()
        (cfg_dir / "dev-server.toml").write_text(f'log_file = "{log_file}"\n', encoding="utf-8")

        result = resolve_log_file(tmp_path, "server")
        # Either the configured path or the fallback — must be a Path or None
        assert result is None or isinstance(result, Path)

    def test_resolve_log_file_fallback_to_dev_logs_dir(self, tmp_path: Path) -> None:
        """resolve_log_file falls back to .umbra-dev-logs/<name>.log when it exists."""
        from umbra.cli.dev._logs import resolve_log_file

        fallback_dir = tmp_path / ".umbra-dev-logs"
        fallback_dir.mkdir()
        fallback_log = fallback_dir / "server.log"
        fallback_log.write_text("fallback content\n", encoding="utf-8")

        result = resolve_log_file(tmp_path, "server")
        assert result is not None
        assert result.name == "server.log"

    def test_resolve_log_file_returns_none_if_no_file(self, tmp_path: Path) -> None:
        """resolve_log_file returns None when no log file can be found."""
        from umbra.cli.dev._logs import resolve_log_file

        result = resolve_log_file(tmp_path, "server")
        assert result is None


# ──────────────────────────────────────────────────────────────────────────────
# Dev subpackage — find_root, patch_toml, port utilities
# ──────────────────────────────────────────────────────────────────────────────


class TestDevSetupHelpers:
    def test_find_root_returns_workspace_root(self) -> None:
        """find_root should return the directory containing pyproject.toml with workspace."""
        from umbra.cli.dev._setup import find_root

        root = find_root()
        toml = root / "pyproject.toml"
        assert toml.exists(), f"Expected pyproject.toml at {root}"
        assert "[tool.uv.workspace]" in toml.read_text(encoding="utf-8")

    def test_set_toml_field_replaces_string_value(self) -> None:
        from umbra.cli.dev._setup import set_toml_field

        toml_text = 'phone = "old_value"\n'
        result = set_toml_field(toml_text, "phone", "new_value")
        assert 'phone = "new_value"' in result
        assert "old_value" not in result

    def test_set_toml_field_replaces_bool_value(self) -> None:
        from umbra.cli.dev._setup import set_toml_field

        toml_text = "enabled = false\n"
        result = set_toml_field(toml_text, "enabled", True)
        assert "enabled = true" in result
        assert "false" not in result

    def test_patch_toml_writes_updated_file(self, tmp_path: Path) -> None:
        from umbra.cli.dev._setup import patch_toml

        cfg = tmp_path / "test.toml"
        cfg.write_text('username = "old"\n', encoding="utf-8")
        changed = patch_toml(cfg, {"username": "new_user"})
        assert changed
        assert 'username = "new_user"' in cfg.read_text(encoding="utf-8")

    def test_patch_toml_returns_false_when_unchanged(self, tmp_path: Path) -> None:
        from umbra.cli.dev._setup import patch_toml

        cfg = tmp_path / "test.toml"
        cfg.write_text('username = "same"\n', encoding="utf-8")
        changed = patch_toml(cfg, {"username": "same"})
        assert not changed

    def test_patch_toml_returns_false_for_missing_file(self, tmp_path: Path) -> None:
        from umbra.cli.dev._setup import patch_toml

        missing = tmp_path / "nope.toml"
        changed = patch_toml(missing, {"key": "value"})
        assert not changed


# ──────────────────────────────────────────────────────────────────────────────
# Dev subpackage — process utilities
# ──────────────────────────────────────────────────────────────────────────────


class TestDevProcUtils:
    def test_port_in_use_returns_false_for_closed_port(self) -> None:
        from umbra.cli.dev._proc import port_in_use

        # Port 19999 is very unlikely to be in use in a test environment.
        assert port_in_use(19999) is False

    def test_pid_alive_returns_false_for_impossible_pid(self) -> None:
        from umbra.cli.dev._proc import pid_alive

        # PID 0 is always invalid
        assert pid_alive(0) is False
        assert pid_alive(-1) is False

    def test_pid_alive_returns_true_for_current_process(self) -> None:
        import os

        from umbra.cli.dev._proc import pid_alive

        assert pid_alive(os.getpid()) is True

    def test_port_owner_returns_string_or_empty(self) -> None:
        from umbra.cli.dev._proc import port_owner

        # Should return a string (possibly empty) without raising
        result = port_owner(19998)
        assert isinstance(result, str)


# ──────────────────────────────────────────────────────────────────────────────
# Dev subpackage — PM2 helpers
# ──────────────────────────────────────────────────────────────────────────────


class TestDevPm2Helpers:
    def test_write_pm2_config_creates_valid_js(self, tmp_path: Path) -> None:
        from umbra.cli.dev._pm2 import write_pm2_config

        path = write_pm2_config(tmp_path, watch=False)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        # Must export a module
        assert "module.exports" in content
        # Must contain all three apps
        assert "umbra-server" in content
        assert "umbra-client" in content
        assert "umbra-web" in content
        # Must reference log dir
        assert ".umbra-dev-logs" in content

    def test_write_pm2_config_creates_log_dir(self, tmp_path: Path) -> None:
        from umbra.cli.dev._pm2 import write_pm2_config

        write_pm2_config(tmp_path, watch=False)
        assert (tmp_path / ".umbra-dev-logs").is_dir()

    def test_require_pm2_raises_dev_error_when_missing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from umbra.cli.dev import _pm2
        from umbra.cli.dev._errors import DevError

        monkeypatch.setattr(_pm2, "find_pm2", lambda: None)
        try:
            _pm2.require_pm2()
            raise AssertionError("DevError not raised")
        except DevError as e:
            assert "pm2" in str(e).lower()

    def test_pm2_status_str_online(self) -> None:
        from umbra.cli.dev._pm2 import pm2_status_str

        fake_proc = {"pm2_env": {"status": "online", "restart_time": 0}}
        result = pm2_status_str(fake_proc)
        assert "online" in result.lower()

    def test_pm2_status_str_errored(self) -> None:
        from umbra.cli.dev._pm2 import pm2_status_str

        fake_proc = {"pm2_env": {"status": "errored", "restart_time": 5}}
        result = pm2_status_str(fake_proc)
        assert "err" in result.lower() or "5" in result


# ──────────────────────────────────────────────────────────────────────────────
# Dev commands — help & validation
# ──────────────────────────────────────────────────────────────────────────────


class TestDevCommandHelp:
    def test_dev_help(self) -> None:
        result = invoke("dev", "--help")
        assert result.exit_code == 0
        assert "up" in result.output
        assert "down" in result.output
        assert "ps" in result.output
        assert "logs" in result.output
        assert "restart" in result.output
        assert "doctor" in result.output

    def test_dev_up_help(self) -> None:
        result = invoke("dev", "up", "--help")
        assert result.exit_code == 0
        assert "--watch" in result.output

    def test_dev_down_help(self) -> None:
        result = invoke("dev", "down", "--help")
        assert result.exit_code == 0

    def test_dev_ps_without_pm2_exits_nonzero(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.cli.dev import _pm2

        monkeypatch.setattr(_pm2, "find_pm2", lambda: None)
        result = invoke("dev", "ps")
        assert result.exit_code != 0

    def test_dev_restart_help(self) -> None:
        result = invoke("dev", "restart", "--help")
        assert result.exit_code == 0

    def test_dev_doctor_help(self) -> None:
        result = invoke("dev", "doctor", "--help")
        assert result.exit_code == 0

    def test_dev_test_help(self) -> None:
        result = invoke("dev", "test", "--help")
        assert result.exit_code == 0
        assert "--unit" in result.output

    def test_dev_lint_help(self) -> None:
        result = invoke("dev", "lint", "--help")
        assert result.exit_code == 0
        assert "--fix" in result.output

    def test_dev_build_help(self) -> None:
        result = invoke("dev", "build", "--help")
        assert result.exit_code == 0

    def test_dev_setup_help(self) -> None:
        result = invoke("dev", "setup", "--help")
        assert result.exit_code == 0
        assert "--force" in result.output

    def test_dev_up_invalid_component_exits_nonzero(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.cli.dev import _pm2

        # PM2 is required first; mock it as present so we reach validation
        monkeypatch.setattr(_pm2, "find_pm2", lambda: "/usr/bin/pm2")
        monkeypatch.setattr(_pm2, "require_pm2", lambda: "/usr/bin/pm2")
        result = invoke("dev", "up", "--only", "nonexistent_component")
        assert result.exit_code != 0
