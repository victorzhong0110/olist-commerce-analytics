"""Sensitivity / robustness checks for the PSM estimate.

- e_value_continuous: how strong an unmeasured confounder would have to be to explain
  away the effect (VanderWeele & Ding 2017, continuous-outcome approximation).
- ipw_att: an independent ATT estimate via inverse-propensity weighting, used as a
  cross-check against nearest-neighbor matching.
"""
from __future__ import annotations

import numpy as np


def e_value_continuous(att: float, sd_outcome: float) -> float:
    """Approximate E-value for a continuous outcome.

    Converts the standardized mean difference d = |ATT| / sd(Y) to an approximate
    risk ratio (Chinn 2000: RR ≈ exp(0.91·d)), then applies the E-value formula.
    """
    d = abs(att) / sd_outcome
    rr = np.exp(0.91 * d)
    return float(rr + np.sqrt(rr * (rr - 1)))


def ipw_att(y, t, ps) -> float:
    """ATT via inverse-propensity weighting (treated weight 1, control weight ps/(1-ps))."""
    y = np.asarray(y, dtype=float)
    t = np.asarray(t, dtype=float)
    ps = np.clip(np.asarray(ps, dtype=float), 1e-6, 1 - 1e-6)
    treated = t == 1
    control = t == 0
    w_c = ps[control] / (1 - ps[control])
    treated_mean = y[treated].mean()
    control_mean = float(np.sum(w_c * y[control]) / np.sum(w_c))
    return float(treated_mean - control_mean)
