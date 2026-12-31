"""Apex Hedge -- key-rate DV01 hedge optimiser (research build).

The study hedges a book of Treasury exposures with four futures contracts (2y, 5y,
10y, 30y) by minimising the variance of the residual P&L under a covariance matrix
estimated from daily yield changes, and compares it with the per-bond, single-future
"nearest bucket" baseline.
"""

from .curve import KEY_TENORS, krd_per_100, price_par_bond
from .book import make_book
from .optimiser import (
    baseline_single_future,
    optimise_integer,
    quad,
    solve4,
)

__all__ = [
    "KEY_TENORS",
    "krd_per_100",
    "price_par_bond",
    "make_book",
    "baseline_single_future",
    "optimise_integer",
    "quad",
    "solve4",
]
