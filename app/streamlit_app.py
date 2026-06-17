"""Stage 6 — Olist analytics dashboard.

Run: streamlit run app/streamlit_app.py
"""
import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import dashboard_data as dd  # noqa: E402

st.set_page_config(page_title="Olist Commerce Analytics", layout="wide")
st.title("Olist Commerce Analytics")
st.caption("96k delivered orders · metrics → causal → experiment. Every number measured from data.")

# --- KPIs ---
k = dd.kpis()
cols = st.columns(5)
cols[0].metric("GMV", f"R$ {k['gmv']/1e6:.2f}M")
cols[1].metric("AOV", f"R$ {k['aov']:.2f}")
cols[2].metric("Delivered orders", f"{k['orders']:,}")
cols[3].metric("Repeat rate", f"{k['repeat_pct']:.1f}%")
cols[4].metric("Late rate", f"{k['late_pct']:.1f}%")

# --- Monthly GMV ---
st.subheader("Monthly GMV")
st.plotly_chart(px.line(dd.monthly_gmv(), x="month", y="gmv", markers=True),
                use_container_width=True)

# --- Category + state ---
left, right = st.columns(2)
with left:
    st.subheader("Top categories by GMV")
    fig = px.bar(dd.category_gmv(), x="gmv", y="category", orientation="h")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, use_container_width=True)
with right:
    st.subheader("Delivery performance by state")
    st.dataframe(dd.delivery_by_state(), use_container_width=True, hide_index=True)

# --- Cohort retention (stage 3) ---
st.subheader("Cohort retention — % of acquisition cohort active in month k")
ch = dd.cohort_retention()
pivot = ch.pivot(index="cohort", columns="k", values="retention_pct")
st.plotly_chart(
    px.imshow(pivot, aspect="auto", color_continuous_scale="Blues",
              labels=dict(x="months since first order", y="cohort", color="retention %")),
    use_container_width=True,
)
st.caption("Repeat rate ~3% → retention is structurally low (marketplace). The honest story, not a bug.")

# --- Causal panel (stage 4) ---
st.subheader("Causal: does late delivery cause worse reviews?")
cs = dd.causal_summary()
if cs:
    c = st.columns(4)
    c[0].metric("Naive gap", f"{cs['naive']} ★")
    c[1].metric("ATT (PSM)", f"{cs['att']} ★", help=f"95% CI {tuple(cs['ci'])}")
    c[2].metric("E-value", f"{cs['evalue']}")
    c[3].metric("Max |SMD| after", f"{cs['max_smd_after']}")
    st.markdown(
        f"Late delivery causes **{cs['att']} stars** (PSM matching) — barely different from the "
        f"naive {cs['naive']}. Matching balanced confounders (max |SMD| {cs['max_smd_after']}, "
        f"propensity AUC {cs['auc']}) yet the estimate held; IPW cross-check {cs['ipw']}. "
        f"It would take an unmeasured confounder of strength RR≈{cs['evalue']} to overturn it."
    )
else:
    st.info("Run `python src/causal_psm.py` first to generate reports/causal_results.json.")
