"""Build the resolver table and isolate execution of explicitly authorized Python files."""

from __future__ import annotations

import math
import os
import sys
from collections.abc import Mapping, Sequence
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import cast
from uuid import uuid4

from wtoml.errors import WtomlEvalError
from wtoml.types import ResolverFn, ResolverMapping


def _env(name: str, default: object = None) -> object:
    """Return the environment variable named by name, or default if it is absent."""
    return os.environ.get(name, default)


def _path(*parts: str | os.PathLike[str]) -> str:
    """Join path parts using the host platform and return the resulting string."""
    return os.path.join(*parts) if parts else "."


_BUILTINS: ResolverMapping = {
    "env": _env,
    "path": _path,
    "int": int,
    "float": float,
    "str": str,
    "bool": bool,
    "len": len,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "abs": abs,
    "pow": pow,
    "ceil": math.ceil,
    "floor": math.floor,
    "trunc": math.trunc,
    "gcd": math.gcd,
    "lcm": math.lcm,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "log": math.log,
    "log2": math.log2,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "hypot": math.hypot,
    "radians": math.radians,
    "degrees": math.degrees,
    "fabs": math.fabs,
    "copysign": math.copysign,
    "isclose": math.isclose,
    "isfinite": math.isfinite,
    "isinf": math.isinf,
    "isnan": math.isnan,
}


def _load_script(path: Path) -> dict[str, ResolverFn]:
    """Execute the authorized .py file at path and return its declared callable exports."""
    module_name = f"_wtoml_resolvers_{uuid4().hex}"
    try:
        # Keep importlib and untyped module attributes at this boundary.
        if path.suffix != ".py":
            raise ValueError("Expected a .py file")
        spec = spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError("No Python loader is available")
        module = module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        namespace = cast("Mapping[str, object]", vars(module))

        exports: Mapping[object, object]
        if "RESOLVERS" in namespace:
            declared = namespace["RESOLVERS"]
            if not isinstance(declared, Mapping):
                raise TypeError("RESOLVERS must be a mapping")
            exports = cast("Mapping[object, object]", declared)
        elif "__all__" in namespace:
            names = namespace["__all__"]
            if not isinstance(names, Sequence) or isinstance(names, (str, bytes, bytearray)):
                raise TypeError("__all__ must be a sequence of names")
            exports = {}
            for name in cast("Sequence[object]", names):
                if not isinstance(name, str) or name not in namespace:
                    raise ValueError(f"Unknown or invalid __all__ entry: {name!r}")
                exports[name] = namespace[name]
        else:
            exports = {
                name: value
                for name, value in namespace.items()
                if not name.startswith("_") and callable(value)
            }

        resolvers: dict[str, ResolverFn] = {}
        for name, value in exports.items():
            if not isinstance(name, str) or not name.isidentifier():
                raise TypeError(f"Invalid resolver name: {name!r}")
            if not callable(value):
                raise TypeError(f"Resolver {name!r} is not callable")
            resolvers[name] = cast("ResolverFn", value)
        return resolvers
    except Exception as exc:
        # Script code and dynamically supplied exports may raise arbitrary exceptions.
        sys.modules.pop(module_name, None)
        raise WtomlEvalError(f"Could not load resolver script {str(path)!r}: {exc}") from exc


def load_resolvers(
    script_paths: Sequence[str],
    *,
    script: str | Path | None,
    allow_script: bool,
    base_dir: Path,
    resolvers: ResolverMapping | None,
    resolve: bool,
) -> ResolverMapping:
    """Authorize scripts, then overlay the header paths, explicit script, and caller resolvers.

    Relative header paths and script are relative to base_dir. Without resolve,
    return an empty table without authorizing or executing scripts.
    """
    if not resolve:
        return {}
    if script_paths and not allow_script:
        raise WtomlEvalError("Header resolver scripts require allow_script=True")
    if script is not None and not allow_script:
        raise WtomlEvalError("The explicit resolver script requires allow_script=True")
    table = dict(_BUILTINS)
    for path in script_paths:
        table.update(_load_script(base_dir / path))
    if script is not None:
        table.update(_load_script(base_dir / script))
    if resolvers is not None:
        table.update(resolvers)
    return table
