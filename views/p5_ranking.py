"""Step 5 · RANKING & SCORECARD: which stations need attention? Top/bottom N, composite score, drill-down."""
import pandas as pd
import streamlit as st

from src import charts as CH
from src import data as D
from src import kpis as K
from src import ui

f = st.session_state["filters"]
d = D.load_daily()
cur = D.apply_filters(d, f)

ui.page_header("Step 5 of 6 · Ranking & scorecard", "Which stations need attention first?",
               "Rank stations on a transparent composite score, inspect the full table and drill into any station.")
if cur.empty:
    ui.no_data(); st.stop()

t = K.station_table(cur, f.standard)
t = t[t["valid_days"] >= 30]  # avoid ranking stations with too little data
r = K.rule(f.standard, f.pollutant)

# --------------------------------------------------------------- scorecard controls
with st.container(border=True):
    st.markdown("**Station Attention Score: set the weights** (your choice of priorities, not an objective truth)")
    c1, c2, c3, c4 = st.columns([1, 1, 1, 1.2])
    w1 = c1.slider("Frequency of exceedances", 0, 10, 4, help="Exceedance rate (% of valid days above the standard).")
    w2 = c2.slider("Chronic level", 0, 10, 3, help="Mean level ÷ WHO benchmark: long-term exposure.")
    w3 = c3.slider("Peaks", 0, 10, 3, help="98th percentile of daily means ÷ threshold: severity of the worst days.")
    n = c4.slider("Stations to show (Top N / Bottom N)", 5, 30, 12)
    tot = (w1 + w2 + w3) or 1
    st.caption(f"Score = ({w1}·Frequency + {w2}·Chronic + {w3}·Peaks) / {tot}. Each component is min-max normalised to 0-100 "
               "across the stations in the current filter, so scores are relative to this selection.")

s = K.attention_score(t, f.pollutant, f.standard, w1, w2, w3)
for comp, w in (("c_freq", w1), ("c_level", w2), ("c_peak", w3)):
    s[f"w_{comp}"] = s[comp] * w / tot

c1, c2 = st.columns(2)
with c1:
    st.subheader(f"Top {n}: highest attention")
    st.plotly_chart(CH.score_bars(s.head(n)), use_container_width=True)
with c2:
    st.subheader(f"Bottom {n}: lowest attention (benchmarks)")
    st.plotly_chart(CH.score_bars(s.tail(n)), use_container_width=True)

st.divider()
# --------------------------------------------------------------- interactive table + drill-down
st.subheader("All stations: select a row to drill down")
cols = {"site_name": "Station", "zone": "Zone", "region": "Region", "influence_en": "Type", "setting_en": "Setting",
        "score": "Score", "status": "Status", "units": f"Exceedances ({r['allowed_unit']})", "allowed": "Allowance / yr",
        "exceed_rate": "Rate (%)", "level": "Mean level", "p98_mean": "P98 daily mean", "completeness": "Completeness (%)",
        "site_code": "Code"}
view = s[list(cols)].rename(columns=cols)
view["Status"] = view["Status"].map(lambda x: {"Above annual allowance": "🔴 Above allowance",
                                               "Exceedances within allowance": "🟠 Within allowance",
                                               "No exceedance": "🟢 None"}[x])
q = st.text_input("Search a station, zone or region", placeholder="e.g. Paris, Marseille, Traffic…")
if q:
    mask = view.astype(str).apply(lambda col: col.str.contains(q, case=False)).any(axis=1)
    view = view[mask]
ev = st.dataframe(view, hide_index=True, use_container_width=True, height=380, on_select="rerun", selection_mode="single-row",
                  column_config={"Score": st.column_config.ProgressColumn(format="%.0f", min_value=0, max_value=100),
                                 "Rate (%)": st.column_config.NumberColumn(format="%.1f"),
                                 "Mean level": st.column_config.NumberColumn(format="%.1f"),
                                 "P98 daily mean": st.column_config.NumberColumn(format="%.1f"),
                                 "Completeness (%)": st.column_config.NumberColumn(format="%.0f")})
st.download_button("⬇️ Download this table (CSV)", D.to_csv_bytes(view), f"stations_{f.pollutant}_{f.start:%Y%m%d}_{f.end:%Y%m%d}.csv",
                   "text/csv")

rows = ev.selection.rows if ev and ev.selection else []
code = view.iloc[rows[0]]["Code"] if rows else s.iloc[0]["site_code"]
st_row = s[s["site_code"] == code].iloc[0]
st.subheader(f"Drill-down: {st_row['site_name']} ({st_row['zone']}, {st_row['region']}) · {st_row['influence_en']} station")
if not rows:
    st.caption("Showing the top-ranked station. Click a row in the table to change it.")
series = cur[(cur["site_code"] == code) & cur["valid_day"]].sort_values("date")
regional = K.daily_distribution(cur[cur["region"] == st_row["region"]], r["metric"])
c1, c2 = st.columns([2.2, 1])
with c1:
    st.plotly_chart(CH.station_drill(series, regional, r["metric"], r["value"], f"{f.standard}: {r['value']}",
                                     str(st_row["site_name"]), f.pollutant), use_container_width=True)
with c2:
    m1, m2 = st.columns(2)
    m1.metric("Exceedances", f"{int(st_row['units'])} {r['allowed_unit']}", help=f"Allowance: {r['allowed']} {r['allowed_unit']} per year")
    m2.metric("Rank", f"{int((s['site_code'] == code).values.argmax()) + 1} / {len(s)}")
    m1.metric("Mean level", f"{st_row['level']:.1f} µg/m³")
    m2.metric("Completeness", f"{st_row['completeness']:.0f} %")
    st.markdown(f"**Status:** {ui.STATUS_ICON[st_row['status']]}")
    st.caption("Grey line = median of all stations in the same region, the local benchmark. Red dots = exceedance days.")
