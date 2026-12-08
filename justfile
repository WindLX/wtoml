# Task runner entrypoints for wtoml (run `just --list` to view public recipes).

set shell := ["bash", "-euo", "pipefail", "-c"]

# List available recipes.
default:
    @just --list

# Sync Python dev environment and build the Rust extension module.
setup:
    uv sync --dev
    just build

# Compile and install the Rust extension module `wtoml._core` in editable mode.
build:
    uv run maturin develop

# Format Rust and Python sources.
fmt: _fmt-rust _fmt-py

# Run formatting, lint, and static type checks for Rust and Python.
check: _check-rust _check-py

# Run Rust unit tests and Python regression tests.
test: _test-rust _test-py

# Synchronize package version in Cargo.toml and pyproject.toml (e.g. `just set-version 0.2.0`).
set-version version:
    uv run python scripts/set_version.py {{ version }}

_fmt-rust:
    cargo fmt

_fmt-py:
    uv run ruff format src tests scripts examples

_check-rust:
    cargo fmt --check
    cargo clippy --all-targets -- -D warnings

_check-py:
    uv run ruff format --check src tests scripts examples
    uv run ruff check src tests scripts examples
    uv run mypy src tests scripts

_test-rust:
    cargo test

_test-py:
    uv run pytest
