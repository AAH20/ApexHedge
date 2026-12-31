"""Key-rate DV01 hedge optimisation: baseline vs joint minimum-variance hedge."""

from __future__ import annotations

from itertools import product

from .curve import krd_per_100

#: Contract face for a modelled Treasury future (USD); DV01 per contract follows.
CONTRACT_FACE = 100_000.0


def quad(v, S):
    """v' S v for a 4-vector v and a 4x4 covariance matrix S (in bp^2)."""
    total = 0.0
    for i in range(4):
        for j in range(4):
            total += v[i] * S[i][j] * v[j]
    return total


def solve4(A, b):
    """Solve the 4x4 linear system A x = b by Gaussian elimination with pivoting."""
    n = 4
    m = [list(A[i]) + [b[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-18:
            raise ValueError("singular system")
        m[col], m[pivot] = m[pivot], m[col]
        pv = m[col][col]
        for r in range(col + 1, n):
            factor = m[r][col] / pv
            if factor:
                for c in range(col, n + 1):
                    m[r][c] -= factor * m[col][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = m[i][n] - sum(m[i][c] * x[c] for c in range(i + 1, n))
        x[i] = s / m[i][i]
    return x


def future_dv01_vectors(yields, contract_face=CONTRACT_FACE):
    """Four futures (2y, 5y, 10y, 30y): each a key-rate DV01 vector in USD/bp."""
    out = []
    for tenor in (2.0, 5.0, 10.0, 30.0):
        krd = krd_per_100(yields, tenor)
        out.append([k * contract_face / 100.0 for k in krd])
    return out


def _residual(b, w, F):
    r = list(b)
    for j in range(4):
        for i in range(4):
            r[i] -= w[j] * F[j][i]
    return r


def optimise_integer(b, F, S, span=2):
    """Minimum-variance integer contract counts for the book DV01 vector ``b``.

    Solves the continuous normal equations, rounds, and searches the integer
    neighbourhood; returns (counts, residual, variance).
    """
    A = [[0.0] * 4 for _ in range(4)]
    rhs = [0.0] * 4
    for i in range(4):
        for j in range(4):
            A[i][j] = sum(F[i][k] * S[k][l] * F[j][l] for k in range(4) for l in range(4))
        rhs[i] = sum(F[i][k] * S[k][l] * b[l] for k in range(4) for l in range(4))
    w_cont = solve4(A, rhs)
    base = [int(round(x)) for x in w_cont]
    best = None
    for off in product(range(-span, span + 1), repeat=4):
        w = [base[i] + off[i] for i in range(4)]
        r = _residual(b, w, F)
        cost = quad(r, S)
        if best is None or cost < best[2]:
            best = (w, r, cost)
    return best


def baseline_single_future(exposures, F, S):
    """Per-bond baseline: each exposure hedged with its best single future.

    ``exposures`` is a list of 4-vectors (one per bond position, USD/bp).  For each
    position the contract count is DV01-matched on the chosen future; the future is
    the one with the lowest residual variance.  Returns (counts, residual, variance).
    """
    counts = [0, 0, 0, 0]
    total = [0.0, 0.0, 0.0, 0.0]
    for v in exposures:
        dv = sum(v)
        best = None
        for j in range(4):
            df = sum(F[j])
            if df == 0:
                continue
            n = int(round(dv / df))
            r = list(v)
            for i in range(4):
                r[i] -= n * F[j][i]
            cost = quad(r, S)
            if best is None or cost < best[0]:
                best = (cost, j, n, r)
        if best is None:
            for i in range(4):
                total[i] += v[i]
            continue
        _, j, n, r = best
        counts[j] += n
        for i in range(4):
            total[i] += r[i]
    return counts, total, quad(total, S)
