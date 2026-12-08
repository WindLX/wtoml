"""Core type definitions for wtoml.

All core code paths use explicit recursive union types and `Callable` instead of `Any`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, time

# Standard TOML scalar and datetime types plus wtoml's optional None value.
type TomlScalar = str | int | float | bool | datetime | date | time | None

# Recursive TOML value type supporting nested tables and arrays.
type TomlValue = TomlScalar | list[TomlValue] | dict[str, TomlValue]

# Mutable TOML table mapping string keys to TOML values.
type TomlTable = dict[str, TomlValue]

# Read-only input value type accepted by context injection and dumps serialization.
type ContextValue = TomlScalar | Sequence[ContextValue] | Mapping[str, ContextValue]

# Context mapping passed to load/loads.
type ContextMapping = Mapping[str, ContextValue]

# Callable resolver signature exposed inside template expressions.
type ResolverFn = Callable[..., object]

# Mapping from resolver name to callable implementation.
type ResolverMapping = Mapping[str, ResolverFn]
