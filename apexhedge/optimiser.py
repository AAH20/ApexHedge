"""Key-rate DV01 hedge optimisation: baseline vs joint minimum-variance hedge.

``d`` is the number of key-rate nodes of the book (8 here); there are always four
futures (2y, 5y, 10y, 30y).  With fewer instruments than risk factors the optimised
hedge reduces residual variance but cannot eliminate it.
"""

from __future__ import annotations

from itertools import product

from .curve import HEDGE_TENORS, KEY_TENORS, krd_per_100

#: Contract face by future tenor (USD): 2y note is 200k, the rest 100k.
CONTRACT_FACES = (200_000.0, 100_000.0, 100_000.0, 100_000.0)
N_FUTURES = 4


def quad(v, S):
    """v' S v for a d-vector v and a d x d covariance matrix S (yield changes in bp)."""
    d = len(v)
    total = 0.0
    for i in range(d):
        for j in range(d):
            total += v[i] * S[i][j] * v[j]
    return total


def solve(A, b):
    """Solve the n x n linear system A x = b by Gaussian elimination with pivoting."""
    n = len(b)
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


def solve4(A, b):
    """Compatibility alias for the 4x4 system."""
    return solve(A, b)


def future_dv01_vectors(yields, contract_faces=CONTRACT_FACES):
    """Four futures (2y, 5y, 10y, 30y): each a key-rate DV01 vector (USD/bp) over KEY_TENORS."""
    out = []
    for tenor, face in zip(HEDGE_TENORS, contract_faces):
        krd = krd_per_100(yields, tenor)
        out.append([k * face / 100.0 for k in krd])
    return out


def _residual(b, w, F):
    r = list(b)
    for j in range(N_FUTURES):
        for i in range(len(b)):
            r[i] -= w[j] * F[j][i]
    return r


def optimise_integer(b, F, S, span=2):
    """Minimum-variance integer contract counts for the book DV01 vector ``b``.

    Solves the continuous normal equations, rounds, and searches the integer
    neighbourhood; returns (counts, residual, variance).
    """
    d = len(b)
    A = [[0.0] * N_FUTURES for _ in range(N_FUTURES)]
    rhs = [0.0] * N_FUTURES
    for i in range(N_FUTURES):
        for j in range(N_FUTURES):
            A[i][j] = sum(
                F[i][k] * S[k][l] * F[j][l] for k in range(d) for l in range(d)
            )
        rhs[i] = sum(F[i][k] * S[k][l] * b[l] for k in range(d) for l in range(d))
    w_cont = solve(A, rhs)
    base = [int(round(x)) for x in w_cont]
    best = None
    for off in product(range(-span, span + 1), repeat=N_FUTURES):
        w = [base[i] + off[i] for i in range(N_FUTURES)]
        r = _residual(b, w, F)
        cost = quad(r, S)
        if best is None or cost < best[2]:
            best = (w, r, cost)
    return best


def baseline_single_future(exposures, F, S):
    """Per-bond baseline: each exposure hedged with its best single future.

    ``exposures`` is a list of d-vectors (one per bond position, USD/bp).  For each
    position the contract count is DV01-matched on the chosen future; the future is
    the one with the lowest residual variance.  Returns (counts, residual, variance).
    """
    d = len(F[0])
    counts = [0] * N_FUTURES
    total = [0.0] * d
    for v in exposures:
        dv = sum(v)
        best = None
        for j in range(N_FUTURES):
            df = sum(F[j])
            if df == 0:
                continue
            n = int(round(dv / df))
            r = list(v)
            for i in range(d):
                r[i] -= n * F[j][i]
            cost = quad(r, S)
            if best is None or cost < best[0]:
                best = (cost, j, n, r)
        if best is None:
            for i in range(d):
                total[i] += v[i]
            continue
        _, j, n, r = best
        counts[j] += n
        for i in range(d):
            total[i] += r[i]
    return counts, total, quad(total, S)


# re-export for tests
__all__ = [
    "KEY_TENORS",
    "HEDGE_TENORS",
    "CONTRACT_FACES",
    "quad",
    "solve",
    "solve4",
    "future_dv01_vectors",
    "optimise_integer",
    "baseline_single_future",
]
