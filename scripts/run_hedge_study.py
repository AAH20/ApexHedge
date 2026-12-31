#!/usr/bin/env python3
"""Apex Hedge study: key-rate DV01 hedge optimisation vs the per-bond baseline.

Reads the daily par-yield snapshot (FRED DGS2/DGS5/DGS10/DGS30, 2016-2026), estimates the
yield-change covariance in-sample (2016-2021), builds the deterministic 24-bond book,
computes the key-rate DV01 of each bond and of the four futures, and compares:

  * baseline  -- each bond hedged with its best single future (DV01-matched);
  * optimised -- all four futures, integer counts minimising residual variance.

The same residuals are then valued out-of-sample with the 2022-2026 covariance.  Writes
the evidence record under evidence/<date>/run.json.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apexhedge import (  # noqa: E402
    KEY_TENORS,
    baseline_single_future,
    krd_per_100,
    make_book,
    optimise_integer,
    quad,
)
from apexhedge.book import book_fingerprint  # noqa: E402
from apexhedge.optimiser import future_dv01_vectors  # noqa: E402

DATA = ROOT / "data" / "ust_par_yields_8pt_2016_2026.csv"
OUT = ROOT / "evidence" / "2026-12-31" / "run.json"


def load_yields(path=DATA):
    rows = []
    with path.open(newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        for row in reader:
            rows.append((row[0], [float(x) for x in row[1:9]]))
    return header, rows


def yield_changes(rows):
    out = []
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1][1], rows[i][1]
        out.append([(cur[k] - prev[k]) * 100.0 for k in range(len(cur))])  # percent -> bp
    return out


def sample_cov(changes):
    n = len(changes)
    d = len(changes[0])
    mean = [sum(c[k] for c in changes) / n for k in range(d)]
    S = [[0.0] * d for _ in range(d)]
    for c in changes:
        dc = [c[k] - mean[k] for k in range(d)]
        for i in range(d):
            for j in range(d):
                S[i][j] += dc[i] * dc[j]
    return [[S[i][j] / (n - 1) for j in range(d)] for i in range(d)]


def main():
    header, rows = load_yields()
    insample = [r for r in rows if r[0] < "2022-01-01"]
    out_sample = [r for r in rows if r[0] >= "2022-01-01"]
    changes = yield_changes(rows)
    insample_changes = yield_changes(insample)
    out_changes = yield_changes([insample[-1]] + out_sample)

    S_is = sample_cov(insample_changes)
    S_oos = sample_cov(out_changes)

    yields = rows[-1][1]
    book = make_book()
    exposures = []
    for maturity, face, side in book:
        krd = krd_per_100(yields, maturity)
        exposures.append([k * face / 100.0 * side for k in krd])
    b = [sum(v[i] for v in exposures) for i in range(len(exposures[0]))]
    F = future_dv01_vectors(yields)

    base_counts, base_resid, base_var_is = baseline_single_future(exposures, F, S_is)
    opt_counts, opt_resid, opt_var_is = optimise_integer(b, F, S_is, span=1)

    base_var_oos = quad(base_resid, S_oos)
    opt_var_oos = quad(opt_resid, S_oos)

    def std(v):
        return math.sqrt(v) if v > 0 else 0.0

    # solve-time distribution (pure Python, single thread)
    times = []
    reps = 200
    for _ in range(reps):
        t0 = time.perf_counter_ns()
        optimise_integer(b, F, S_is, span=1)
        times.append(time.perf_counter_ns() - t0)
    times.sort()
    p50_us = times[len(times) // 2] / 1000.0
    p99_us = times[max(0, math.ceil(0.99 * len(times)) - 1)] / 1000.0

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(
        subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no", "--", ".",
             ":(exclude)evidence"],
            cwd=ROOT, text=True,
        ).strip()
    )

    metrics = [
        {
            "id": "hedge.residual_std_daily_usd.in_sample.baseline",
            "value": std(base_var_is),
            "unit": "USD/day",
            "statistic": "std",
            "population": "residual daily P&L of the 24-bond book, 2016-2021 covariance",
            "direction": "lower",
        },
        {
            "id": "hedge.residual_std_daily_usd.in_sample.optimised",
            "value": std(opt_var_is),
            "unit": "USD/day",
            "statistic": "std",
            "population": "residual daily P&L of the 24-bond book, 2016-2021 covariance",
            "direction": "lower",
        },
        {
            "id": "hedge.variance_reduction_pct.in_sample",
            "value": (1.0 - opt_var_is / base_var_is) * 100.0 if base_var_is else None,
            "unit": "%",
            "statistic": "reduction",
            "population": "variance of residual P&L, optimised vs baseline",
            "direction": "higher",
        },
        {
            "id": "hedge.residual_std_daily_usd.out_of_sample.baseline",
            "value": std(base_var_oos),
            "unit": "USD/day",
            "statistic": "std",
            "population": "same residuals valued with the 2022-2026 covariance",
            "direction": "lower",
        },
        {
            "id": "hedge.residual_std_daily_usd.out_of_sample.optimised",
            "value": std(opt_var_oos),
            "unit": "USD/day",
            "statistic": "std",
            "population": "same residuals valued with the 2022-2026 covariance",
            "direction": "lower",
        },
        {
            "id": "hedge.variance_reduction_pct.out_of_sample",
            "value": (1.0 - opt_var_oos / base_var_oos) * 100.0 if base_var_oos else None,
            "unit": "%",
            "statistic": "reduction",
            "population": "variance of residual P&L, optimised vs baseline",
            "direction": "higher",
        },
        {
            "id": "hedge.solve_time.p50",
            "value": round(p50_us, 2),
            "unit": "us",
            "statistic": "p50",
            "population": "pure-Python integer hedge solve, 4 futures, 625-point local search",
            "direction": "lower",
        },
        {
            "id": "hedge.solve_time.p99",
            "value": round(p99_us, 2),
            "unit": "us",
            "statistic": "p99",
            "population": "pure-Python integer hedge solve, 4 futures, 625-point local search",
            "direction": "lower",
        },
    ]

    record = {
        "schema_version": "0.1.0",
        "run_id": "apexhedge-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
        "status": "valid",
        "claim_kind": "measured",
        "provenance": {
            "repository_url": "https://github.com/AAH20/ApexHedge",
            "commit": commit,
            "dirty": dirty,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "sources": ["https://fred.stlouisfed.org/series/DGS2", "https://fred.stlouisfed.org/series/DGS5",
                        "https://fred.stlouisfed.org/series/DGS10", "https://fred.stlouisfed.org/series/DGS30"],
        },
        "workload": {
            "id": "apexhedge.krd_hedge.study",
            "version": "0.1.0",
            "kind": "study",
            "semantics": "Key-rate DV01 vector of a 24-bond book hedged with four Treasury futures; "
            "variance of residual daily P&L under a sample covariance of yield changes.",
            "tenors": list(KEY_TENORS),
            "data": {
                "file": "data/ust_par_yields_8pt_2016_2026.csv",
                "rows": len(rows),
                "first": rows[0][0],
                "last": rows[-1][0],
                "in_sample": "2016-01-04..2021-12-31",
                "out_of_sample": "2022-01-03..2026-12-29",
            },
            "book": {
                "count": len(book),
                "fingerprint": book_fingerprint(book),
                "gross_face_usd": float(sum(f for _, f, _ in book)),
                "long_count": sum(1 for _, _, s in book if s > 0),
                "short_count": sum(1 for _, _, s in book if s < 0),
            },
            "model": {
                "curve": "piecewise-linear par curve through DGS2/DGS5/DGS10/DGS30",
                "bond": "semiannual par bond; coupon = curve at maturity",
                "krd": "each key tenor bumped +1 bp; price change per 100 face",
                "future": {"contract_face_usd": 100000.0, "tenors": list(KEY_TENORS)},
            },
        },
        "evidence": {"implementation": "software", "environment": "cpu", "validation": "none"},
        "measurement": {
            "method": "deterministic study; no timing claim beyond the solve-time distribution",
            "sample_count": len(rows),
            "in_sample_days": len(insample_changes),
            "out_of_sample_days": len(out_changes),
        },
        "metrics": metrics,
        "residuals": {
            "baseline": {"counts": base_counts, "vector": base_resid},
            "optimised": {"counts": opt_counts, "vector": opt_resid},
            "book_vector": b,
        },
        "covariance_in_sample": S_is,
        "covariance_out_of_sample": S_oos,
        "limitations": [
            "Key-rate DV01 is the four-point par-curve bump model, not a full curve risk (no 7y/20y nodes).",
            "Futures are modelled as par bonds at the tenors; real CTD baskets and margin are not represented.",
            "The book is synthetic and deterministic (seed 0x4150455848454447); it is not a real portfolio.",
            "The covariance is a sample covariance of daily yield changes; it does not capture spread risk, "
            "basis risk between bonds and futures, or transaction costs.",
            "The in-sample fit and the out-of-sample valuation use the same residuals; the out-of-sample number "
            "is a covariance stress, not a trading backtest.",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({"path": str(OUT), "metrics": metrics}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
