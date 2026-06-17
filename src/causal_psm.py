"""Stage 4 — causal effect of late delivery on review score via PSM.

Decomposes the naive late-vs-on-time review gap into a causal effect + confounding
bias. Pipeline: build frame -> logistic propensity -> caliper nearest-neighbor
matching (with replacement) -> ATT, with balance / E-value / IPW / no-distance checks.

Run: python src/causal_psm.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval.balance import balance_table  # noqa: E402
from eval.sensitivity import e_value_continuous, ipw_att  # noqa: E402

DB_PATH = ROOT / "data" / "olist.duckdb"
FRAME_SQL = ROOT / "sql" / "40_causal_frame.sql"

NUMERIC = ["price", "freight", "n_items", "n_sellers",
           "weight_g", "volume_cm3", "distance_km", "est_window_days"]
LOG_COLS = ["price", "freight", "weight_g", "volume_cm3"]
TOP_K_CATEGORIES = 15
CALIPER_SD = 0.2
SEED = 42


def load_frame() -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    df = con.execute(FRAME_SQL.read_text()).fetchdf()
    con.close()
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    n0 = len(df)
    df = df.dropna(subset=["review_score", "distance_km"]).copy()
    df["category"] = df["category"].fillna("unknown")
    top = df["category"].value_counts().nlargest(TOP_K_CATEGORIES).index
    df["category"] = np.where(df["category"].isin(top), df["category"], "other")
    print(f"[clean] {n0:,} -> {len(df):,} rows "
          f"(dropped {n0 - len(df):,} for null distance/review)")
    return df.reset_index(drop=True)


def build_design(df: pd.DataFrame, use_distance: bool = True) -> pd.DataFrame:
    num = [c for c in NUMERIC if use_distance or c != "distance_km"]
    X = df[num].copy()
    for c in LOG_COLS:
        X[c] = np.log1p(X[c].clip(lower=0))
    Xs = pd.DataFrame(StandardScaler().fit_transform(X), columns=num, index=df.index)
    cat = pd.get_dummies(df["category"], prefix="cat", drop_first=True).astype(float)
    mon = pd.get_dummies(df["purchase_month"], prefix="m", drop_first=True).astype(float)
    return pd.concat([Xs, cat, mon], axis=1)


def propensity(design: pd.DataFrame, t: np.ndarray) -> np.ndarray:
    lr = LogisticRegression(max_iter=2000, C=1.0)
    lr.fit(design.values, t)
    ps = lr.predict_proba(design.values)[:, 1]
    return np.clip(ps, 1e-6, 1 - 1e-6)


def match_att(df: pd.DataFrame, ps: np.ndarray, caliper: float):
    t = df["is_late"].values.astype(int)
    logit = np.log(ps / (1 - ps))
    treated_mask, control_mask = t == 1, t == 0
    nn = NearestNeighbors(n_neighbors=1).fit(logit[control_mask].reshape(-1, 1))
    dist, idx = nn.kneighbors(logit[treated_mask].reshape(-1, 1))
    within = dist.ravel() <= caliper

    treated_df = df[treated_mask].reset_index(drop=True)
    control_df = df[control_mask].reset_index(drop=True)
    m_treated = treated_df[within]
    m_control = control_df.iloc[idx.ravel()[within]]
    att = m_treated["review_score"].mean() - m_control["review_score"].mean()
    pairs = m_treated["review_score"].values - m_control["review_score"].values
    return float(att), pairs, float(within.mean()), m_treated, m_control


def bootstrap_ci(pairs: np.ndarray, b: int = 2000, seed: int = SEED):
    rng = np.random.default_rng(seed)
    n = len(pairs)
    means = np.array([pairs[rng.integers(0, n, n)].mean() for _ in range(b)])
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def estimate(df: pd.DataFrame, use_distance: bool = True):
    t = df["is_late"].values.astype(int)
    design = build_design(df, use_distance=use_distance)
    ps = propensity(design, t)
    auc = roc_auc_score(t, ps)
    caliper = CALIPER_SD * np.log(ps / (1 - ps)).std()
    att, pairs, match_rate, m_treated, m_control = match_att(df, ps, caliper)
    return {
        "ps": ps, "att": att, "pairs": pairs, "match_rate": match_rate,
        "m_treated": m_treated, "m_control": m_control, "caliper": caliper, "auc": auc,
    }


def main() -> int:
    df = clean(load_frame())
    t = df["is_late"].values.astype(int)
    y = df["review_score"].values
    n_t, n_c = int(t.sum()), int((1 - t).sum())

    naive = y[t == 1].mean() - y[t == 0].mean()

    res = estimate(df, use_distance=True)
    att = res["att"]
    lo, hi = bootstrap_ci(res["pairs"])
    ipw = ipw_att(y, t, res["ps"])
    evalue = e_value_continuous(att, sd_outcome=y.std())

    bal = balance_table(
        df[t == 1], df[t == 0], res["m_treated"], res["m_control"], NUMERIC
    )
    res_nd = estimate(df, use_distance=False)

    bias = naive - att  # confounding bias removed by matching

    print("\n" + "=" * 72)
    print("STAGE 4 — late delivery -> review score (PSM)")
    print("=" * 72)
    print(f"sample: {len(df):,} orders | treated(late)={n_t:,} | control(on-time)={n_c:,}")
    print(f"propensity AUC: {res['auc']:.3f} (model does discriminate -> matching is non-trivial)")
    print(f"caliper (logit units): {res['caliper']:.4f} | match rate: {res['match_rate']*100:.1f}%")
    print(f"outcome sd: {y.std():.3f}")
    print("-" * 72)
    print(f"naive gap (biased)        : {naive:+.3f} stars")
    print(f"ATT  (PSM matching, 1:1)  : {att:+.3f} stars   95% CI [{lo:+.3f}, {hi:+.3f}]")
    print(f"ATT  (IPW cross-check)    : {ipw:+.3f} stars")
    print(f"ATT  (no-distance ablation): {res_nd['att']:+.3f} stars")
    print(f"confounding bias removed  : {bias:+.3f} stars ({bias/naive*100:.0f}% of naive gap)")
    print(f"E-value (continuous approx): {evalue:.2f}")
    print("-" * 72)
    print("covariate balance (SMD before -> after; target |after| < 0.1):")
    with pd.option_context("display.float_format", lambda v: f"{v:+.3f}"):
        print(bal[["covariate", "smd_before", "smd_after"]].to_string(index=False))
    worst = bal["abs_after"].max()
    print(f"max |SMD| after matching: {worst:.3f} "
          f"({'OK < 0.1' if worst < 0.1 else 'WARN >= 0.1'})")

    (ROOT / "reports" / "causal_results.json").write_text(json.dumps({
        "naive": round(float(naive), 3),
        "att": round(att, 3),
        "ci": [round(lo, 3), round(hi, 3)],
        "ipw": round(ipw, 3),
        "ablation_no_distance": round(res_nd["att"], 3),
        "evalue": round(evalue, 2),
        "auc": round(res["auc"], 3),
        "max_smd_after": round(float(worst), 3),
        "n": int(len(df)), "n_treated": n_t, "n_control": n_c,
        "match_rate": round(res["match_rate"], 3),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
