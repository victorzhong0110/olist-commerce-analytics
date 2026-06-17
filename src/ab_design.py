"""Stage 5 — A/B experiment design acting on the stage-4 causal finding.

Stage 4: late delivery causes ~ -1.73 stars, robust to confounding. So: for orders
at high *predicted* risk of lateness (using the stage-4 propensity model), send a
proactive delay notice + small compensation, and test whether it recovers review
score. Sample size is powered with the REAL outcome variance in that segment.

Run: python src/ab_design.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from statsmodels.stats.power import TTestIndPower

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from causal_psm import build_design, clean, load_frame, propensity  # noqa: E402

RISK_QUANTILE = 0.80          # target top 20% most late-risk orders
ALPHA = 0.05
POWER = 0.80
MDES = [0.05, 0.10, 0.15, 0.20, 0.30]   # detectable lift in stars
WEEKS_PER_MONTH = 4.345


def main() -> int:
    df = clean(load_frame())
    t = df["is_late"].values.astype(int)

    # Reuse stage-4 propensity model to score late-risk, then target the high-risk segment.
    ps = propensity(build_design(df, use_distance=True), t)
    thr = np.quantile(ps, RISK_QUANTILE)
    seg = df[ps >= thr]

    base_mean = seg["review_score"].mean()
    base_sd = seg["review_score"].std()
    seg_late_rate = seg["is_late"].mean()
    overall_late_rate = t.mean()
    n_months = df["purchase_month"].nunique()
    seg_per_week = len(seg) / (n_months * WEEKS_PER_MONTH)

    analysis = TTestIndPower()

    print("\n" + "=" * 72)
    print("STAGE 5 — A/B design: proactive delay notice + compensation for at-risk orders")
    print("=" * 72)
    print("HYPOTHESIS")
    print("  Stage 4 ATT = -1.73 stars (late -> review, robust). A proactive delay")
    print("  notice + small coupon on high-risk orders recovers part of that loss.")
    print("-" * 72)
    print("TARGETING (reuses stage-4 propensity model)")
    print(f"  segment       : top {round((1-RISK_QUANTILE)*100)}% predicted late-risk "
          f"(propensity >= {thr:.3f})")
    print(f"  segment size  : {len(seg):,} orders over {n_months} months "
          f"(~{seg_per_week:,.0f}/week)")
    print(f"  late rate     : {seg_late_rate*100:.1f}% in segment vs {overall_late_rate*100:.1f}% overall")
    print(f"  baseline rev. : mean {base_mean:.3f}, sd {base_sd:.3f} (powering variance)")
    print("-" * 72)
    print("DESIGN")
    print("  unit          : order (repeat rate ~3% -> clustering negligible)")
    print("  arms          : control (status quo) vs treatment, 50/50")
    print("  primary metric: review score (1-5)")
    print("  guardrails    : compensation cost / recovered star, complaint & contact rate")
    print("  variance red. : CUPED on pre-period customer/category mean review")
    print("-" * 72)
    print(f"POWER  (two-sample t, alpha={ALPHA}, power={POWER}, 50/50)")
    print(f"  {'MDE (stars)':>12} | {'d':>6} | {'n/arm':>9} | {'total N':>9} | {'weeks @segment':>14}")
    for mde in MDES:
        d = mde / base_sd
        n_arm = analysis.solve_power(effect_size=d, alpha=ALPHA, power=POWER,
                                     ratio=1.0, alternative="two-sided")
        n_arm = int(np.ceil(n_arm))
        total = 2 * n_arm
        weeks = total / seg_per_week
        print(f"  {mde:>12.2f} | {d:>6.3f} | {n_arm:>9,} | {total:>9,} | {weeks:>14.1f}")
    print("-" * 72)
    print("DECISION RULE")
    print("  ship if primary lift >= pre-registered MDE at p<0.05 AND guardrails in bound.")
    print("VALIDITY (pre-register)")
    print("  fixed horizon (no peeking) or sequential test; SRM check on assignment;")
    print("  compensation-cost cap as a hard guardrail.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
