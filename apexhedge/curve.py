"""Par-yield curve helpers and key-rate DV01 for par bonds.

The curve has eight key tenors (1, 2, 3, 5, 7, 10, 20, 30 years); the bond book carries
key-rate risk at all eight nodes while only four futures (2y, 5y, 10y, 30y) can hedge it.
"""

from __future__ import annotations

KEY_TENORS = (1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0)
HEDGE_TENORS = (2.0, 5.0, 10.0, 30.0)


def make_curve(yields):
    """Piecewise-linear par curve (percent) through the key tenors; flat beyond the ends."""
    y = [float(v) for v in yields]
    nodes = KEY_TENORS

    def curve(t):
        if t <= nodes[0]:
            return y[0]
        if t >= nodes[-1]:
            return y[-1]
        for k in range(1, len(nodes)):
            if t <= nodes[k]:
                t0, t1 = nodes[k - 1], nodes[k]
                return y[k - 1] + (y[k] - y[k - 1]) * (t - t0) / (t1 - t0)
        return y[-1]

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
    """Key-rate DV01 per 100 face at every key tenor (currency per bp).

    The coupon is fixed at the par coupon of the un-bumped curve, then each key tenor is
    bumped by ``bump_bp`` (0.01 = 1 bp) in turn; the price change is the key-rate
    sensitivity at that tenor.  Returns a len(KEY_TENORS) vector.
    """
    curve = make_curve(yields)
    coupon = curve(maturity)
    base = price_par_bond(yields, maturity, coupon=coupon)
    out = []
    for k in range(len(KEY_TENORS)):
        bumped = list(yields)
        bumped[k] += bump_bp
        out.append(base - price_par_bond(bumped, maturity, coupon=coupon))
    return out
