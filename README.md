# Apex Hedge

**Cross-instrument key-rate DV01 hedge optimiser.** One bond book, four Treasury futures
(2y, 5y, 10y, 30y), eight key-rate nodes (1, 2, 3, 5, 7, 10, 20, 30 years): choose the
integer contract counts that minimise the variance of the residual daily P&L, and compare
them with the per-bond "nearest future" baseline.

## Measured (31 Dec 2026)

Daily par yields from FRED (DGS1, DGS2, DGS3, DGS5, DGS7, DGS10, DGS20, DGS30),
2,747 observations, 2016-01-04 → 2026-12-29.

| sample | residual std, baseline | residual std, optimised | variance reduction |
|---|---:|---:|---:|
| in-sample (2016–2021 covariance) | $7,811 / day | $6,761 / day | **25.1%** |
| out-of-sample (2022–2026 covariance) | $9,571 / day | $8,312 / day | **24.6%** |

- Book: 24 synthetic Treasury positions, deterministic (seed `0x4150455848454447`).
- Baseline: each position hedged with its best single future, DV01-matched.
- Optimised: all four futures, integer counts from a minimum-variance solve
  (`F' S F w = F' S b`) plus a ±1 contract local search.
- Solve time (pure Python, one thread): p50 1.07 ms, p99 2.2 ms.

The evidence record is [`evidence/2026-12-31/run.json`](evidence/2026-12-31/run.json):
it stores both residual vectors and both covariance matrices, so every number above can be
recomputed with `v' S v`; the tests do exactly that.

## Method

1. Fit a piecewise-linear par curve through the eight key tensors from the daily par yields.
2. For each book bond: coupon = curve at maturity; semiannual par-bond price; key-rate DV01
   = price change per +1 bp at each key node (coupon held fixed).
3. Four futures modelled as par bonds at 2y / 5y / 10y / 30y (faces 200k, 100k, 100k, 100k USD)
   with the same key-rate DV01 vectors.
4. Sample covariance of daily yield changes in basis points, 2016–2021 for the fit, 2022–2026
   for the out-of-sample stress.
5. Baseline: for each position, pick the single future with the lowest residual variance and
   DV01-match it.  Optimised: minimise `(b − F w)' S (b − F w)` over integer contract counts.
6. Valuate the residuals with the out-of-sample covariance.

## What it is not

- Not a curve model: 8-point par curve, no 15y/12y nodes, no spread risk, no basis risk
  between the bond and the futures' CTD basket.
- Not a portfolio risk system: 24 synthetic positions, not a real book.
- The out-of-sample number is a covariance stress on the same residuals, not a trading
  backtest.
- The futures are par-bond proxies: real contract DV01s, margin and CTD switches are not
  modelled.

## Reproduce

```bash
python scripts/run_hedge_study.py          # rewrites evidence/2026-12-31/run.json
python -m pytest tests -q
```

## Files

| path | purpose |
|---|---|
| `apexhedge/curve.py` | par curve, par-bond price, key-rate DV01 |
| `apexhedge/optimiser.py` | covariance quadratic, 4x4 solve, integer hedge solve, baseline |
| `apexhedge/book.py` | deterministic 24-bond book |
| `scripts/run_hedge_study.py` | runs the study, writes the evidence record |
| `tests/test_hedge_evidence.py` | re-derives the variance reduction from the record |
| `data/ust_par_yields_8pt_2016_2026.csv` | FRED par-yield snapshot |

## Licence

Copyright 2026 Ahmed Hassan. AGPL-3.0-or-later (see `LICENSE`, `NOTICE`). Commercial
licence available: aah@a2zsoc.com.
