"""Step 2 · EXECUTIVE KPIs: what is happening, compared with the previous year."""
import pandas as pd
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

ui.page_header("Step 2 of 6 · Executive KPIs", f"What is happening? {f.pollutant}, {f.start:%d %b %Y} → {f.end:%d %b %Y}",
               f"Six indicators against the **{f.standard}**, with the change against the same period one year earlier.")
if cur.empty:
    ui.no_data(); st.stop()

h = K.headline(cur, f.standard, f.pollutant)
hp = K.headline(prev, f.standard, f.pollutant) if has_prev else {}
r = K.rule(f.standard, f.pollutant)
unit = "hours" if r["allowed_unit"] == "hours" else "station-days"
metric, who, level_label = K.level_metric(f.pollutant)

c = st.columns(3)
ui.kpi(c[0], f"Exceedance {unit}", ui.fmt(h["exceed_units"] if unit == "hours" else h["exceed_days"]),
       ui.delta_str(h["exceed_units"] if unit == "hours" else h["exceed_days"],
                    (hp.get("exceed_units") if unit == "hours" else hp.get("exceed_days")) if hp else None),
       f"Sum over stations of {unit} where {f.pollutant} {r['label']}.")
ui.kpi(c[1], "Exceedance rate", ui.fmt(h["exceed_rate"], 2, " %"), ui.delta_str(h["exceed_rate"], hp.get("exceed_rate"), pts=True),
       "Share of valid station-days (≥ 18 valid hours) with at least one exceedance. Normalises for network size.")
ui.kpi(c[2], "Stations above annual allowance", f"{h['stations_above']} / {h['stations']}",
       ui.delta_str(h["stations_above"], hp.get("stations_above"), pct=False) if hp else None,
       f"Stations whose exceedances in a calendar year exceed the allowance ({r['allowed']} {r['allowed_unit']}). "
       "On a partial year this is a lower bound.")
c = st.columns(3)
ui.kpi(c[0], "Pollution-episode days", ui.fmt(h["episode_days"]) if h["episode_days"] is not None else "n/a",
       ui.delta_str(h["episode_days"], hp.get("episode_days"), pct=False) if hp and h["episode_days"] is not None else None,
       "Calendar days on which at least one station crossed the information/recommendation threshold "
       "(O3 180, NO2 200, SO2 300 hourly; PM10 50 daily). Not defined for PM2.5.")
ui.kpi(c[1], "Mean level vs WHO", f"{ui.fmt(h['level'], 1)} µg/m³" + (f" · {h['level'] / who:.1f}× WHO" if who else ""),
       ui.delta_str(h["level"], hp.get("level")) if hp else None,
       f"Average over stations of the {level_label}. Above 1.0× = above the WHO guideline.")
ui.kpi(c[2], "Data completeness", ui.fmt(h["completeness"], 1, " %"),
       ui.delta_str(h["completeness"], hp.get("completeness"), pts=True), "Valid hours / (stations × days × 24). Below 90 % "
       "reduces confidence in counts.", good_when_down=False)

if not has_prev:
    st.caption("No comparable previous-year window in the data: year-over-year deltas are hidden.")

# --------------------------------------------------------------- takeaway
trend = ""
if hp and hp.get("exceed_rate"):
    diff = h["exceed_rate"] - hp["exceed_rate"]
    trend = f"{'down' if diff < 0 else 'up'} {abs(diff):.1f} points on the previous year"
ui.callout("insight", "Takeaway",
           f"{h['stations_above']} of {h['stations']} {f.pollutant} stations exceed their annual allowance under the "
           f"{f.standard}; {h['exceed_rate']:.1f} % of station-days are above the threshold{(', ' + trend) if trend else ''}. "
           + (f"The average station sits at **{h['level'] / who:.1f}× the WHO guideline**." if who else ""))

st.divider()
left, right = st.columns([1.25, 1])
with left:
    st.subheader("Month by month, against the previous year")
    m = K.by_period(cur, f.standard)
    mp = K.by_period(prev, f.standard) if has_prev else None
    st.plotly_chart(CH.monthly_bars(m, mp, f.pollutant), use_container_width=True)
with right:
    st.subheader("All pollutants at a glance")
    ov = K.overview(D.apply_filters(d, f, pollutant=False), f.standard)
    ov_prev = K.overview(D.apply_filters(d, f, period="previous", pollutant=False), f.standard) if has_prev else pd.DataFrame()
    if len(ov_prev):
        ov = ov.merge(ov_prev[["Pollutant", "Exceedance rate (%)"]].rename(columns={"Exceedance rate (%)": "prev"}),
                      on="Pollutant", how="left")
        ov["Δ rate vs previous year (pts)"] = ov["Exceedance rate (%)"] - ov["prev"]
        ov = ov.drop(columns="prev")
    ov["Status"] = ["🔴 Breaches" if s > 0 else ("🟠 Exceedances" if e > 0 else "🟢 Compliant")
                    for s, e in zip(ov["Stations above allowance"], ov["Exceedance station-days"])]
    st.dataframe(ov, hide_index=True, use_container_width=True,
                 column_config={"Exceedance rate (%)": st.column_config.NumberColumn(format="%.2f"),
                                "Mean level (µg/m³)": st.column_config.NumberColumn(format="%.1f"),
                                "Δ rate vs previous year (pts)": st.column_config.NumberColumn(format="%+.2f")})
    st.caption(f"Standard: {f.standard}. Same regional and station-type filters as above. Status refers to the annual allowance.")
