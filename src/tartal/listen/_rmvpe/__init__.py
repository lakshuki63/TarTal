"""Vendored RMVPE (Apache-2.0, see LICENSE in this folder). Weights: scripts/fetch_weights.py."""

from .rmvpe import RMVPE, SAMPLE_RATE, salience_to_cents

__all__ = ["RMVPE", "SAMPLE_RATE", "salience_to_cents"]
