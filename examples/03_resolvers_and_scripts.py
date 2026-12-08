"""Example 3: Custom resolvers, authorized #!script loading, and batch config generation."""

from __future__ import annotations

from pathlib import Path

import wtoml


def format_name(tag: str, batch_size: int) -> str:
    """Build a canonical run identifier."""
    return f"train_{tag}_bs{batch_size}"


def main() -> None:
    """Load a template with #!script + caller resolvers and render a hyperparameter sweep."""
    template_path = Path(__file__).resolve().parent / "configs" / "train_template.toml"

    # 1. Without allow_script=True, header #!script directives are blocked for safety.
    try:
        wtoml.load(template_path)
    except wtoml.WtomlEvalError as exc:
        print("Blocked unauthorized script as expected:", exc)

    # 2. Batch-generate concrete TOML configs across a parameter grid.
    sweep_grid = [
        {"run_tag": "small", "batch_size": 32, "width_exp": 8, "base_lr": 0.001},
        {"run_tag": "large", "batch_size": 128, "width_exp": 10, "base_lr": 0.002},
    ]

    for params in sweep_grid:
        resolved = wtoml.load(
            template_path,
            context=params,
            resolvers={"format_name": format_name},
            allow_script=True,
            none_value="null",
        )
        rendered_toml = wtoml.dumps(resolved, pretty=True, none_value="null")
        print(f"\n=== Rendered config for {params['run_tag']} ===")
        print(rendered_toml.strip())


if __name__ == "__main__":
    main()
