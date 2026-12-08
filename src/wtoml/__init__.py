"""Read and write TOML with optional templates and registered resolvers."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from wtoml._core import dumps_raw, parse_raw
from wtoml.errors import WtomlError, WtomlEvalError, WtomlParseError
from wtoml.eval import evaluate
from wtoml.loader import load_resolvers
from wtoml.types import ContextMapping, ResolverMapping

__all__ = [
    "WtomlError",
    "WtomlEvalError",
    "WtomlParseError",
    "dump",
    "dumps",
    "load",
    "loads",
]


class _TextReader(Protocol):
    """Text stream capable of reading its remaining contents."""

    def read(self) -> str:
        """Return the remaining text."""
        ...


class _TextWriter(Protocol):
    """Text stream capable of reporting its written character count."""

    def write(self, text: str, /) -> int:
        """Write text and return the number of characters written."""
        ...


def loads(
    toml: str,
    *,
    context: ContextMapping | None = None,
    resolvers: ResolverMapping | None = None,
    script: str | Path | None = None,
    allow_script: bool = False,
    base_dir: str | Path | None = None,
    none_value: str | None = None,
    resolve: bool = True,
) -> dict[str, object]:
    """Parse TOML text and return its root table.

    Args:
        toml: TOML source text, optionally with header directives.
        context: Template variables that override macros and document fields.
        resolvers: Registered functions that override script and built-in resolvers.
        script: Optional Python resolver file loaded after header scripts.
        allow_script: Permit execution of trusted resolver scripts.
        base_dir: Directory for relative scripts; defaults to the current directory.
        none_value: String marker to read as None.
        resolve: Evaluate templates; when false, return raw data without loading scripts.

    Raises:
        WtomlParseError: The TOML or a header directive is invalid.
        WtomlEvalError: A template or resolver fails, or a script is not authorized.
    """
    try:
        raw_data, macros, script_paths = parse_raw(toml, none_value)
    except ValueError as exc:
        raise WtomlParseError(str(exc)) from exc

    table = load_resolvers(
        script_paths,
        script=script,
        allow_script=allow_script,
        base_dir=Path.cwd() if base_dir is None else Path(base_dir),
        resolvers=resolvers,
        resolve=resolve,
    )
    if not resolve:
        return dict(raw_data)
    return evaluate(raw_data, macros, context, table)


def load(
    file: str | Path | _TextReader,
    *,
    context: ContextMapping | None = None,
    resolvers: ResolverMapping | None = None,
    script: str | Path | None = None,
    allow_script: bool = False,
    none_value: str | None = None,
    resolve: bool = True,
) -> dict[str, object]:
    """Read TOML from a UTF-8 path or an already open text stream and return its root table.

    Args:
        file: File path or a text stream read from its current position.
        context: Template variables that override macros and document fields.
        resolvers: Registered functions that override script and built-in resolvers.
        script: Optional Python resolver file loaded after header scripts.
        allow_script: Permit execution of trusted resolver scripts.
        none_value: String marker to read as None.
        resolve: Evaluate templates; when false, return raw data without loading scripts.

    Relative scripts use the file's parent directory, or the current directory
    for a stream. Caller-owned streams are left open.
    """
    if isinstance(file, (str, Path)):
        path = Path(file)
        text, base_dir = path.read_text(encoding="utf-8"), path.parent
    else:
        text, base_dir = file.read(), None
    return loads(
        text,
        context=context,
        resolvers=resolvers,
        script=script,
        allow_script=allow_script,
        base_dir=base_dir,
        none_value=none_value,
        resolve=resolve,
    )


def dumps(obj: Mapping[str, object], *, pretty: bool = False, none_value: str | None = None) -> str:
    """Return the standard TOML representation of obj.

    Args:
        obj: The root mapping containing TOML-compatible values.
        pretty: Indent arrays for readability.
        none_value: Marker for None. If absent, omit None-valued keys and reject
            None in arrays.
    """
    return dumps_raw(obj, pretty, none_value)


def dump(
    obj: Mapping[str, object],
    file: str | Path | _TextWriter,
    *,
    pretty: bool = False,
    none_value: str | None = None,
) -> int:
    """Write standard TOML and return the number of characters written.

    Args:
        obj: The root mapping containing TOML-compatible values.
        file: A UTF-8 file path to overwrite, or an open text stream to write to.
        pretty: Indent arrays for readability.
        none_value: Marker for None. If absent, omit None-valued keys and reject
            None in arrays.
    """
    text = dumps(obj, pretty=pretty, none_value=none_value)
    if isinstance(file, (str, Path)):
        return Path(file).write_text(text, encoding="utf-8")
    return file.write(text)
