"""Step 4 · COMPARISON: better or worse than what? National benchmark, previous year, EU law vs WHO health guidance."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import charts as CH
from src import config as C
from src import data as D
from src import kpis as K
from src import ui

f = st.session_state["filters"]
d = D.load_daily()
cur = D.apply_filters(d, f)
prev = D.apply_filters(d, f, period="previous")
has_prev = prev["date"].nunique() >= 0.8 * max(cur["date"].nunique(), 1)

ui.page_header("Step 4 of 6 · Comparison", "Better or worse than what?",
               "Three benchmarks: each region against France as a whole, this period against last year, "
               "and legal compliance against health guidance.")
if cur.empty:
    ui.no_data(); st.stop()

national = 100 * K.add_exceedance(cur, f.standard)["exceed_day"].sum() / max(cur["valid_day"].sum(), 1)
reg_all = K.by_group(cur, f.standard, "region")
reg = reg_all[reg_all["stations"] >= K.MIN_STATIONS]
small = reg_all[reg_all["stations"] < K.MIN_STATIONS]

# --------------------------------------------------------------- 1. regions vs national
st.subheader(f"① Regions against the national benchmark, {f.pollutant}")
c1, c2 = st.columns([1.3, 1])
with c1:
    st.plotly_chart(CH.benchmark_bars(reg, "region", national), use_container_width=True)
with c2:
    worse = reg[reg["exceed_rate"] > national]
    ui.callout("evidence", "Reading",
               f"National benchmark: **{national:.1f} %** of station-days above the {f.standard}. "
               f"**{len(worse)} of {len(reg)} regions** do worse. The highest, **{reg.iloc[0]['region']}**, "
               f"runs at **{reg.iloc[0]['vs_national']:.1f}×** the national rate.")
    st.dataframe(reg[["region", "stations", "exceed_rate", "vs_national"]].rename(columns={
        "region": "Region", "stations": "Stations", "exceed_rate": "Rate (%)", "vs_national": "× national"}),
        hide_index=True, use_container_width=True, height=330,
        column_config={"Rate (%)": st.column_config.NumberColumn(format="%.1f"),
                       "× national": st.column_config.NumberColumn(format="%.2f")})
    if len(small):
        st.caption(f"Not ranked (fewer than {K.MIN_STATIONS} stations, too small to benchmark): "
                   + ", ".join(f"{a} ({int(b)} st., {c:.1f} %)" for a, b, c in small[["region", "stations", "exceed_rate"]].values))

st.divider()
# --------------------------------------------------------------- 2. year over year
st.subheader("② This period against the same period last year")
if has_prev:
    reg_prev = K.by_group(prev, f.standard, "region")
    reg_prev = reg_prev[reg_prev["region"].isin(reg["region"])]
    c1, c2 = st.columns([1.3, 1])
    with c1:
        st.plotly_chart(CH.yoy_dumbbell(reg, reg_prev, "region"), use_container_width=True)
    with c2:
        m = reg[["region", "exceed_rate"]].merge(reg_prev[["region", "exceed_rate"]], on="region", suffixes=("", "_prev"))
        m["change"] = m["exceed_rate"] - m["exceed_rate_prev"]
        nat_prev = 100 * K.add_exceedance(prev, f.standard)["exceed_day"].sum() / max(prev["valid_day"].sum(), 1)
        ui.callout("evidence", "Reading",
                   f"Nationally the rate moved from **{nat_prev:.1f} %** to **{national:.1f} %**. "
                   f"**{(m['change'] < 0).sum()} regions improved** and **{(m['change'] > 0).sum()} worsened**. "
                   f"Largest deterioration: **{m.nlargest(1, 'change').iloc[0]['region']}** "
                   f"({m['change'].max():+.1f} pts).")
        ui.callout("assumption", "Caution",
                   "Year-to-year differences are driven largely by weather (heatwaves for ozone, cold anticyclonic "
                   "spells for particles), not only by emission policies. One year is not a trend.")
else:
    st.info("The data does not contain the same window one year earlier. Build the dataset with two years to enable this view.")

st.divider()
# --------------------------------------------------------------- 3. EU vs WHO
st.subheader("③ Legal compliance against health protection, all pollutants")
allp = D.apply_filters(d, f, pollutant=False)
rows = []
for std in C.DAILY_RULES:
    sy = K.station_years(allp, std)
    for pol, g in sy.groupby("pollutant", observed=True):
        n = g["site_code"].nunique()
        rows.append({"standard": std, "pollutant": pol, "share": 100 * g.loc[g["above_allowance"], "site_code"].nunique() / n,
                     "stations": n})
cmp_ = pd.DataFrame(rows)
fig = go.Figure()
for std, col in zip(C.DAILY_RULES, ["#9AA7B6", C.BAD]):
    s = cmp_[cmp_["standard"] == std]
    fig.add_trace(go.Bar(x=s["pollutant"], y=s["share"], name=std, marker_color=col, text=s["share"].round(0).astype(int).astype(str) + " %",
                         textposition="outside", customdata=s["stations"],
                         hovertemplate="%{x} · " + std + "<br>%{y:.0f} % of %{customdata} stations above the annual allowance<extra></extra>"))
fig.update_layout(barmode="group")
fig.update_yaxes(title="% of stations above annual allowance", range=[0, 110])
c1, c2 = st.columns([1.3, 1])
with c1:
    st.plotly_chart(CH.style(fig, 360), use_container_width=True)
with c2:
    eu = cmp_[cmp_["standard"] == "EU / French regulation"].set_index("pollutant")["share"]
    wh = cmp_[cmp_["standard"] == "WHO 2021 guidelines"].set_index("pollutant")["share"]
    gap = (wh - eu).sort_values(ascending=False)
    g0 = gap.index[0]
    eu_rule = "the EU 2030 rule (not yet binding)" if not C.DAILY_RULES["EU / French regulation"][g0].get("binding", True) else "the EU rule"
    ui.callout("insight", "The compliance gap",
               f"The largest gap between legal compliance and health guidance is for **{g0}**: "
               f"{eu.get(g0, 0):.0f} % of stations breach {eu_rule} vs **{wh.get(g0, 0):.0f} %** under WHO. "
               "Meeting the law does not mean protecting health; the 2030 EU limits move closer to WHO values.")
    st.caption("WHO allowance = 4 days a year above the 24-h guideline (99th percentile convention). "
               "EU PM2.5 bar = 2030 daily limit (25 µg/m³, 18 days), not yet binding; other EU bars = rules in force.")
