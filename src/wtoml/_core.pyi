"""Type signatures for the `wtoml._core` Rust extension."""

from __future__ import annotations

from collections.abc import Mapping

from wtoml.types import TomlTable

def parse_raw(
    text: str,
    none_value: str | None = None,
) -> tuple[TomlTable, TomlTable, list[str]]:
    """Return the raw body, macro table, and script paths in declaration order.

    Args:
        text: TOML source. After the header, no line may begin with `#!` after
            leading whitespace, even inside a multiline string.
        none_value: Optional string to replace with None in body and macro values.

    Raises:
        ValueError: The TOML syntax or a header directive is invalid.
    """
    ...

def dumps_raw(
    obj: Mapping[str, object],
    pretty: bool = False,
    none_value: str | None = None,
) -> str:
    """Return the standard TOML serialization of a mapping.

    Args:
        obj: The root mapping to serialize.
        pretty: Indent arrays for readability.
        none_value: Marker string for None. Without it, omit None-valued keys
            and reject None in arrays.

    Raises:
        TypeError: A Python type cannot be serialized as TOML.
        ValueError: A value cannot be represented, such as None in an array without a marker.
    """
    ...
