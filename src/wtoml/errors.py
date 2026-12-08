"""Custom exception hierarchy for wtoml."""

from __future__ import annotations


class WtomlError(Exception):
    """Base exception for all wtoml errors."""


class WtomlParseError(WtomlError):
    """Raised when TOML syntax or header directives (`#!define` / `#!script`) fail to parse."""


class WtomlEvalError(WtomlError):
    """Raised when template evaluation, dependency resolution, or script loading fails.

    Args:
        message: Human-readable reason describing why evaluation failed.
        field_path: Dotted path of the field or macro being evaluated, if available.
        expression: Raw template expression text that triggered the failure, if available.
    """

    def __init__(
        self,
        message: str,
        *,
        field_path: str | None = None,
        expression: str | None = None,
    ) -> None:
        """Store the reason, field_path and expression and format the diagnostic."""
        self.reason = message
        self.field_path = field_path
        self.expression = expression

        parts: list[str] = []
        if field_path is not None:
            parts.append(f"field '{field_path}'")
        if expression is not None:
            parts.append(f"expression '${{{expression}}}'")
        prefix = ", ".join(parts)
        full_message = f"{prefix}: {message}" if prefix else message
        super().__init__(full_message)
