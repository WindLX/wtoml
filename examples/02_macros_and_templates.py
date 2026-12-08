"""Example 2: Header macros, template expressions, self-references, and math built-ins."""

from __future__ import annotations

import wtoml

CONFIG_TEMPLATE = """
#!define base_lr = 0.001
#!define warm_lr = "${base_lr * 0.1}"
#!define tag = "baseline"

[experiment]
name = "exp_${tag}_bs${train.batch_size}"
output_dir = "${path('runs', tag, str(train.seed))}"
literal_placeholder = "$${keep_me_as_literal}"

[train]
seed = 42
batch_size = 64
steps = 1000
# Self-reference sibling field without triggering false circular errors.
lr = "${base_lr * (train.batch_size / 32)}"
warmup_lr = "${warm_lr}"
warmup_steps = "${ceil(train.steps * 0.05)}"
cosine_scale = "${0.5 * (1.0 + cos(pi / 4))}"
checkpoint = "${None if tag == 'baseline' else path('ckpt', tag)}"

[physics]
angle_deg = 30.0
angle_rad = "${radians(physics.angle_deg)}"
norm = "${hypot(3, 4)}"
"""


def main() -> None:
    """Demonstrate macro lazy evaluation, context override, and math built-ins."""
    # 1. Evaluate with file-defined default macros.
    default_cfg = wtoml.loads(CONFIG_TEMPLATE)
    print("=== Default evaluation ===")
    print(default_cfg)

    # 2. Override macros via external context (warm_lr recomputes lazily from new base_lr).
    tuned_cfg = wtoml.loads(
        CONFIG_TEMPLATE,
        context={"base_lr": 0.01, "tag": "cosine_v2"},
    )
    print("\n=== Overridden via context ===")
    print("experiment:", tuned_cfg["experiment"])
    print("train:", tuned_cfg["train"])

    # 3. Circular references raise WtomlEvalError with the dependency chain.
    try:
        wtoml.loads('a = "${b}"\nb = "${a}"\n')
    except wtoml.WtomlEvalError as exc:
        print("\nCaught expected cycle error:", exc)


if __name__ == "__main__":
    main()
