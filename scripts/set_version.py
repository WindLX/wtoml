"""Synchronize package version across Cargo.toml and pyproject.toml."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

# Strict X.Y.Z semantic version pattern (optionally accepting a leading 'v' on input).
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
_SECTION_RE = re.compile(r"^\[(?P<name>[^\]]+)\]\s*$")
_VERSION_LINE_RE = re.compile(r'^(version\s*=\s*")([^"]+)(".*)$')


def normalize_version(raw: str) -> str:
    """Normalize and validate a semantic version string.

    Args:
        raw: Version string such as ``0.2.0`` or ``v0.2.0``.

    Returns:
        Normalized ``X.Y.Z`` version string without a leading ``v``.

    Raises:
        ValueError: If the version does not match ``X.Y.Z``.
    """
    cleaned = raw.strip().removeprefix("v")
    if not _SEMVER_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid version {raw!r}; expected X.Y.Z (for example 0.2.0)")
    return cleaned


def update_toml_section_version(path: Path, section: str, new_version: str) -> tuple[str, str]:
    """Update the ``version`` field inside a specific TOML table section.

    Args:
        path: Path to the TOML file to edit.
        section: Target table header name without brackets (for example ``package`` or ``project``).
        new_version: Validated semantic version string to write.

    Returns:
        Tuple of ``(old_version, new_version)``.

    Raises:
        ValueError: If the target section or its ``version`` field cannot be found.
    """
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    in_section = False
    old_version: str | None = None
    updated_lines: list[str] = []

    for line in lines:
        section_match = _SECTION_RE.match(line.strip())
        if section_match is not None:
            in_section = section_match.group("name").strip() == section
            updated_lines.append(line)
            continue

        if in_section and old_version is None:
            version_match = _VERSION_LINE_RE.match(line.rstrip("\r\n"))
            if version_match is not None:
                newline = line[len(line.rstrip("\r\n")) :]
                old_version = version_match.group(2)
                updated_lines.append(
                    f"{version_match.group(1)}{new_version}{version_match.group(3)}{newline}"
                )
                continue

        updated_lines.append(line)

    if old_version is None:
        raise ValueError(f"Could not find 'version' under [{section}] in {path}")

    path.write_text("".join(updated_lines), encoding="utf-8")
    return old_version, new_version


def main() -> int:
    """Parse CLI arguments and update Cargo.toml and pyproject.toml versions."""
    parser = argparse.ArgumentParser(
        description="Set the package version in Cargo.toml and pyproject.toml."
    )
    parser.add_argument(
        "version",
        help="Target semantic version (e.g. 0.2.0 or v0.2.0).",
    )
    args = parser.parse_args()

    try:
        version = normalize_version(args.version)
    except ValueError as exc:
        parser.error(str(exc))

    root = Path(__file__).resolve().parent.parent
    cargo_old, _ = update_toml_section_version(root / "Cargo.toml", "package", version)
    pyproject_old, _ = update_toml_section_version(root / "pyproject.toml", "project", version)

    # Refresh lockfiles so workspace package versions stay in sync.
    subprocess.run(["uv", "lock"], cwd=root, check=True)
    subprocess.run(["cargo", "update", "--workspace", "--offline"], cwd=root, check=True)

    print(f"Cargo.toml:     {cargo_old} -> {version}")
    print(f"pyproject.toml: {pyproject_old} -> {version}")
    print("Lockfiles:      uv.lock and Cargo.lock updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
