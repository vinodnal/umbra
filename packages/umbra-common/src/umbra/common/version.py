"""Runtime version accessor for the Umbra package family."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version


def get_version() -> str:
    """Return the installed version of umbra-common.

    Falls back to ``"0.0.0+dev"`` when the package is not installed (e.g. in
    an editable checkout where the metadata has not been generated yet).
    """
    try:
        return _pkg_version("umbra-common")
    except PackageNotFoundError:
        return "0.0.0+dev"
