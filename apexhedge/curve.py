"""Par-yield curve helpers and key-rate DV01 for par bonds."""

from __future__ import annotations

KEY_TENORS = (2.0, 5.0, 10.0, 30.0)


def make_curve(yields):
    """Piecewise-linear par curve (percent) through the four key tenors.

    Flat below 2y and above 30y.  ``yields`` is a sequence of four numbers in percent.
    """
    y = [float(v) for v in yields]

    def curve(t):
        if t <= 2.0:
            return y[0]
        if t >= 30.0:
            return y[3]
        if t <= 5.0:
            return y[0] + (y[1] - y[0]) * (t - 2.0) / 3.0
        if t <= 10.0:
            return y[1] + (y[2] - y[1]) * (t - 5.0) / 5.0
        return y[2] + (y[3] - y[2]) * (t - 10.0) / 20.0

    return curve


def price_par_bond(yields, maturity, coupon=None, face=100.0):
    """Price of a semiannual bond on the par curve; coupon defaults to the par yield."""
    curve = make_curve(yields)
    if coupon is None:
        coupon = curve(maturity)
    n = int(round(maturity * 2.0))
    c = coupon / 2.0
    price = 0.0
    for i in range(1, n + 1):
        t = i * 0.5
        df = (1.0 + curve(t) / 200.0) ** (-2.0 * t)
        price += (c if i < n else c + face) * df
    return price


def krd_per_100(yields, maturity, bump_bp=0.01):
    """Key-rate DV01 per 100 face at the four key tenors (currency per bp).

    Each key tenor is bumped by ``bump_bp`` (0.01 = 1 bp) in turn; the change in price
    is the key-rate sensitivity at that tenor.
    """
    base = price_par_bond(yields, maturity)
    out = []
    for k in range(4):
        bumped = list(yields)
        bumped[k] += bump_bp
        out.append(base - price_par_bond(bumped, maturity))
    return out
