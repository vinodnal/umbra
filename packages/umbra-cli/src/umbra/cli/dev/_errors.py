"""Dev-specific exceptions with actionable error messages."""

from __future__ import annotations


class DevError(RuntimeError):
    """Raised when the dev environment cannot perform a requested operation.

    Always includes an actionable *hint* so the user knows what to do next.
    """

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message)
        self.hint = hint

    def formatted(self) -> str:
        """Return message + hint as a printable string."""
        if self.hint:
            return f"{self}\n  Hint: {self.hint}"
        return str(self)
