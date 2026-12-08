"""Helper resolvers loaded by examples/configs/train_template.toml."""

from __future__ import annotations

import math


def linear_scale_lr(base_lr: float, batch_size: int, ref_batch: int = 32) -> float:
    """Scale learning rate linearly with batch size."""
    return base_lr * (batch_size / ref_batch)


def power_of_two_hidden(scale: int) -> int:
    """Return a power-of-two hidden width from an integer exponent."""
    return int(math.pow(2, scale))


# Explicit export table takes priority over __all__ and top-level public callables.
RESOLVERS = {
    "scale_lr": linear_scale_lr,
    "hidden_dim": power_of_two_hidden,
}
