"""Deterministic synthetic book of Treasury exposures for the Apex Hedge study."""

from __future__ import annotations

import hashlib
import json

#: Maturities (years) deliberately include both key tenors and between-tenor points.
MATURITIES = (1.5, 2.5, 3.0, 4.0, 5.5, 6.0, 7.0, 8.0, 9.0, 12.0, 15.0, 20.0, 25.0)
DEFAULT_SEED = 0x4150455848454447  # "APEXHEDG"
DEFAULT_COUNT = 24


def _xorshift(state):
    x = state
    x ^= (x << 13) & 0xFFFFFFFFFFFFFFFF
    x ^= x >> 7
    x ^= (x << 17) & 0xFFFFFFFFFFFFFFFF
    return x & 0xFFFFFFFFFFFFFFFF


def make_book(count=DEFAULT_COUNT, seed=DEFAULT_SEED):
    """Return a deterministic list of (maturity, face_usd, side) positions."""
    state = seed
    book = []
    for _ in range(count):
        state = _xorshift(state)
        maturity = MATURITIES[state % len(MATURITIES)]
        state = _xorshift(state)
        face = 1_000_000 * (1 + state % 9)
        state = _xorshift(state)
        side = 1 if (state & 1) else -1
        book.append((float(maturity), float(face), int(side)))
    return book


def book_fingerprint(book):
    payload = json.dumps([[m, f, s] for m, f, s in book], sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()
