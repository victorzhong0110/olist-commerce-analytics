"""Covariate balance diagnostics — standardized mean differences (SMD).

The rigor layer's first job: prove matching actually balanced the confounders.
Convention: |SMD| < 0.1 after matching is considered well-balanced.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def smd(a, b) -> float:
    """Standardized mean difference using pooled SD."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    pooled = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    if pooled == 0:
        return 0.0
    return float((a.mean() - b.mean()) / pooled)


def balance_table(t_pre, c_pre, t_post, c_post, covariates) -> pd.DataFrame:
    """SMD per covariate, before vs after matching."""
    rows = []
    for cov in covariates:
        rows.append({
            "covariate": cov,
            "smd_before": smd(t_pre[cov], c_pre[cov]),
            "smd_after": smd(t_post[cov], c_post[cov]),
        })
    out = pd.DataFrame(rows)
    out["abs_after"] = out["smd_after"].abs()
    return out
