"""Example 1: Standard TOML I/O, bidirectional none_value, and raw parsing."""

from __future__ import annotations

import io
from datetime import UTC, datetime

import wtoml


def main() -> None:
    """Demonstrate standard TOML parsing, serialization, none_value, and resolve=False."""
    source = """
    title = "wtoml demo"
    ports = [8000, 8001]
    created_at = 2026-12-08T00:00:00Z
    resume_from = "null"

    [database]
    host = "localhost"
    password = "null"
    """

    # Default parsing keeps "null" as a normal string.
    strict_cfg = wtoml.loads(source)
    print("Default loads (none_value=None):", strict_cfg["resume_from"])

    # Bidirectional none_value maps the marker string to None on read and back on write.
    cfg = wtoml.loads(source, none_value="null")
    print("With none_value='null':", cfg["resume_from"], cfg["database"])

    # Serialize with default none_value=None (omits None-valued keys).
    dumped_omit = wtoml.dumps(cfg, pretty=True)
    print("\n--- dumps(pretty=True, none_value=None) ---")
    print(dumped_omit)

    # Serialize with none_value="null" (round-trips None as "null").
    dumped_marker = wtoml.dumps(cfg, pretty=True, none_value="null")
    print("--- dumps(pretty=True, none_value='null') ---")
    print(dumped_marker)

    # Stream-based dump and load using StringIO.
    buffer = io.StringIO()
    written = wtoml.dump(
        {"timestamp": datetime(2026, 12, 8, 12, 0, tzinfo=UTC), "optional": None},
        buffer,
        none_value="null",
    )
    buffer.seek(0)
    reloaded = wtoml.load(buffer, none_value="null")
    print(f"Stream wrote {written} chars, reloaded:", reloaded)

    # Raw inspection without evaluating templates or executing scripts.
    raw = wtoml.loads(
        '#!script ./unused.py\n#!define lr = 0.001\nlr = "${lr * 2}"\n',
        resolve=False,
    )
    print("Raw parse (resolve=False):", raw)


if __name__ == "__main__":
    main()
