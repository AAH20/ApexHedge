"""Apex Hedge evidence: re-derive the variance reduction from the committed residuals.

The evidence record stores the two residual vectors and both covariance matrices, so the
metrics can be recomputed without the study: variance = v' S v, and the reduction is
1 - opt/base.  The record is the citation for the README numbers.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"


def _record():
    runs = sorted(EVIDENCE.glob("*/run.json"))
    assert runs, "no Apex Hedge evidence committed"
    return json.loads(runs[-1].read_text(encoding="utf-8"))


def _quad(v, S):
    n = len(v)
    return sum(v[i] * S[i][j] * v[j] for i in range(n) for j in range(n))


def _metrics(record):
    return {m["id"]: m["value"] for m in record["metrics"]}


def test_record_is_a_measured_study_with_its_limits():
    d = _record()
    assert d["claim_kind"] == "measured"
    assert d["status"] == "valid"
    assert d["workload"]["id"] == "apexhedge.krd_hedge.study"
    assert len(d["workload"]["tenors"]) == 8
    assert d["workload"]["book"]["count"] == 24
    assert any("synthetic" in line for line in d["limitations"])


def test_variance_re_derives_from_residuals_and_covariance():
    d = _record()
    m = _metrics(d)
    base = d["residuals"]["baseline"]["vector"]
    opt = d["residuals"]["optimised"]["vector"]
    s_is = d["covariance_in_sample"]
    s_oos = d["covariance_out_of_sample"]

    for name, S in (("in_sample", s_is), ("out_of_sample", s_oos)):
        b = math.sqrt(_quad(base, S))
        o = math.sqrt(_quad(opt, S))
        assert math.isclose(m["hedge.residual_std_daily_usd.%s.baseline" % name], b, rel_tol=1e-9)
        assert math.isclose(m["hedge.residual_std_daily_usd.%s.optimised" % name], o, rel_tol=1e-9)
        reduction = (1.0 - _quad(opt, S) / _quad(base, S)) * 100.0
        assert math.isclose(m["hedge.variance_reduction_pct.%s" % name], reduction, rel_tol=1e-9)


def test_the_optimised_hedge_beats_the_baseline_in_both_samples():
    d = _record()
    m = _metrics(d)
    assert m["hedge.variance_reduction_pct.in_sample"] > 0
    assert m["hedge.variance_reduction_pct.out_of_sample"] > 0


def test_covariance_matrices_are_symmetric_and_positive_on_the_diagonal():
    d = _record()
    for key in ("covariance_in_sample", "covariance_out_of_sample"):
        S = d[key]
        n = len(S)
        for i in range(n):
            assert S[i][i] > 0
            for j in range(n):
                assert math.isclose(S[i][j], S[j][i], rel_tol=1e-9)
