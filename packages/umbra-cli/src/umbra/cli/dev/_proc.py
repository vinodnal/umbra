"""Cross-platform process management and port utilities.

Uses ``psutil`` for reliable process tree operations. Falls back to
stdlib-only code when psutil is not installed (should be rare; it is a
hard dependency of umbra-cli).
"""

from __future__ import annotations

import contextlib
import socket

import psutil as _psutil

_HAVE_PSUTIL = True  # psutil is a hard dependency of umbra-cli


# ── Process liveness ──────────────────────────────────────────────────────────


def pid_alive(pid: int) -> bool:
    """Return True if a process with *pid* is currently running."""
    if pid <= 0:
        return False
    return bool(_psutil.pid_exists(pid))


def _pid_alive_fallback(pid: int) -> bool:  # pragma: no cover
    import os
    import sys

    if sys.platform == "win32":
        import ctypes
        import ctypes.wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.wintypes.DWORD(0)
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return int(exit_code.value) == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True


# ── Process termination ───────────────────────────────────────────────────────


def kill_pid(pid: int) -> None:
    """Terminate a process and its entire tree.

    Tries graceful termination first (SIGTERM / TerminateProcess), waits up
    to 5 seconds, then force-kills anything still alive (SIGKILL / taskkill).
    """
    if pid <= 0:
        return
    _kill_with_psutil(pid)


def _kill_with_psutil(pid: int) -> None:
    try:
        proc = _psutil.Process(pid)
    except _psutil.NoSuchProcess:
        return

    # Collect the full process tree before terminating anything.
    try:
        children = proc.children(recursive=True)
    except (_psutil.NoSuchProcess, _psutil.AccessDenied):
        children = []

    # Send SIGTERM / TerminateProcess to everyone in the tree.
    for child in children:
        with contextlib.suppress(_psutil.NoSuchProcess, _psutil.AccessDenied):
            child.terminate()
    with contextlib.suppress(_psutil.NoSuchProcess, _psutil.AccessDenied):
        proc.terminate()

    # Wait up to 5 seconds for graceful shutdown.
    try:
        _gone, alive = _psutil.wait_procs([proc, *children], timeout=5)
    except Exception:
        alive = []

    # Force-kill anything still alive.
    for p in alive:
        with contextlib.suppress(_psutil.NoSuchProcess, _psutil.AccessDenied):
            p.kill()


def _kill_fallback(pid: int) -> None:  # pragma: no cover
    """Kill fallback for environments without psutil (Windows + Unix)."""
    import os
    import signal
    import subprocess
    import sys
    import time

    if sys.platform == "win32":
        try:  # noqa: SIM105 — contextlib.suppress crashes on Py3.12+Win (WinError 87 leak)
            os.kill(pid, signal.CTRL_BREAK_EVENT)
        except (OSError, PermissionError, SystemError):
            pass
        for _ in range(50):
            time.sleep(0.1)
            if not pid_alive(pid):
                return
        subprocess.call(  # noqa: S603
            ["taskkill", "/F", "/T", "/PID", str(pid)],  # noqa: S607
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, OSError):
            return
        for _ in range(20):
            time.sleep(0.1)
            if not pid_alive(pid):
                return
        with contextlib.suppress(ProcessLookupError, OSError):
            os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))


# ── Port utilities ────────────────────────────────────────────────────────────


def port_in_use(port: int) -> bool:
    """Return True if something is already listening on *port* on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        try:
            s.connect(("127.0.0.1", port))
            return True
        except (ConnectionRefusedError, OSError):
            return False


def port_owner(port: int) -> str:
    """Best-effort: return 'name (PID n)' or '' if the owner cannot be determined."""
    return _port_owner_psutil(port)


def _port_owner_psutil(port: int) -> str:
    try:
        for conn in _psutil.net_connections(kind="tcp"):
            if conn.laddr and conn.laddr.port == port and conn.pid:
                try:
                    name = _psutil.Process(conn.pid).name()
                    return f"{name} (PID {conn.pid})"
                except (_psutil.NoSuchProcess, _psutil.AccessDenied):
                    return f"PID {conn.pid}"
    except Exception:  # noqa: S110
        pass
    return ""


def _port_owner_fallback(port: int) -> str:  # pragma: no cover
    import subprocess
    import sys

    try:
        if sys.platform == "win32":
            out = subprocess.check_output(
                ["netstat", "-ano"],  # noqa: S607
                stderr=subprocess.DEVNULL,
                text=True,
            )
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and f":{port}" in parts[1]:
                    return f"PID {parts[-1]}"
        else:
            out = subprocess.check_output(  # noqa: S603
                ["lsof", "-ti", f"TCP:{port}"],  # noqa: S607
                stderr=subprocess.DEVNULL,
                text=True,
            )
            first = out.strip().splitlines()[0] if out.strip() else ""
            return f"PID {first}" if first else ""
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        pass
    return ""


def wait_for_port(port: int, timeout: float = 8.0, interval: float = 0.25) -> bool:
    """Poll until *port* on 127.0.0.1 accepts a TCP connection, or *timeout* elapses."""
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if port_in_use(port):
            return True
        time.sleep(interval)
    return False
