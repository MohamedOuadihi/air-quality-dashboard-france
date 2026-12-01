"""Reference · DATA QUALITY & METHOD: where the data comes from, what was cleaned, how KPIs are defined, export."""
import pandas as pd
import streamlit as st

from src import charts as CH
from src import config as C
from src import data as D
from src import kpis as K
from src import ui

f = st.session_state["filters"]
d = D.load_daily()
rep = D.load_report()
cur = D.apply_filters(d, f)

ui.page_header("Reference", "Data quality & method", "Source, cleaning steps, quality checks, KPI definitions and data export.")

# --------------------------------------------------------------- quality KPIs from the build log
tot = rep.get("totals", {})
c = st.columns(5)
c[0].metric("Daily files read", f"{rep.get('files_read', 0)} / {rep.get('files_expected', 0)}", border=True,
            help=f"{len(rep.get('files_missing', []))} missing file(s).")
c[1].metric("Hourly values", ui.fmt(tot.get("rows_kept_pollutants")), border=True,
            help="Rows of NO2, O3, PM10, PM2.5 and SO2 out of all rows in the files.")
inv = 100 * tot.get("rows_invalid", 0) / max(tot.get("rows_kept_pollutants", 1), 1)
c[2].metric("Invalid removed", ui.fmt(inv, 2, " %"), border=True,
            help="Validity flag −1 or empty value (analyser failure, calibration, maintenance).")
c[3].metric("Negatives clipped", ui.fmt(tot.get("rows_negative_clipped")), border=True,
            help="Small negatives are instrument noise around zero; clipping does not affect threshold counts.")
c[4].metric("Duplicates averaged", ui.fmt(tot.get("rows_duplicate_hours")), border=True,
            help="Two analysers reporting the same station × pollutant × hour.")

c1, c2 = st.columns([1.4, 1])
with c1:
    st.subheader("Share of invalid hourly values, day by day")
    q = pd.DataFrame(rep.get("per_day", []))
    if len(q):
        q["date"] = pd.to_datetime(q["date"])
        q["invalid_pct"] = 100 * q["rows_invalid"] / q["rows_kept_pollutants"].clip(lower=1)
        st.plotly_chart(CH.quality_bars(q), use_container_width=True)
        hi = q.nlargest(1, "invalid_pct").iloc[0]
        st.caption(f"Anomaly check: the worst day is {hi['date']:%d %b %Y} ({hi['invalid_pct']:.1f} % invalid). "
                   + (f"Missing files: {', '.join(rep['files_missing'][:8])}{'…' if len(rep['files_missing']) > 8 else ''}."
                      if rep.get("files_missing") else "No missing file."))
with c2:
    st.subheader("Completeness of station series")
    t = K.station_table(cur, f.standard)
    if len(t):
        share_ok = 100 * (t["completeness"] >= 90).mean()
        st.metric(f"{f.pollutant} stations with ≥ 90 % valid hours", f"{share_ok:.0f} %", border=True)
        bins = (pd.cut(t["completeness"], [0, 50, 75, 90, 101], labels=["< 50 %", "50–75 %", "75–90 %", "≥ 90 %"])
                .value_counts().reindex(["< 50 %", "50–75 %", "75–90 %", "≥ 90 %"]).fillna(0))
        fig = CH.go.Figure(CH.go.Bar(x=bins.values, y=bins.index, orientation="h", marker_color="#257DE0",
                                     text=bins.values.astype(int), textposition="outside",
                                     hovertemplate="%{y} valid hours: %{x} stations<extra></extra>"))
        fig.update_xaxes(title="Stations", range=[0, max(bins.max(), 1) * 1.18])
        st.plotly_chart(CH.style(fig, 230, legend=False), use_container_width=True)
        st.caption("Station-days with fewer than 18 valid hours are excluded from daily statistics (EU 75 % rule).")

st.divider()
st.subheader("Pipeline and assumptions")
st.markdown(f"""
1. **Ingest**: `scripts/build_dataset.py` (or its dependency-free twin `scripts/fetch_lite.py`, used for this build, then
   `scripts/convert_lite.py`) downloads each daily file `FR_E2_YYYY-MM-DD.csv` from the official source
   ([dataset page]({C.DATASET_PAGE}); files: `{rep.get('source_url', '')}`), aggregates it in memory and discards it.
2. **Clean**: keep NO2, O3, PM10, PM2.5, SO2 (pollutants with health limits); drop values with validity ≤ 0 or empty;
   clip small negatives to 0; average duplicate analysers for the same station-hour; units harmonised (`µg-m3` = `µg/m3`).
3. **Transform** to one row per station × pollutant × day: valid hours, daily mean, max hourly mean, max 8-hour running mean,
   and the number of hours above information, alert and hourly limit thresholds.
4. **Validate**: a daily value counts only with ≥ 18 valid hours; build log of rows read, invalid, clipped, duplicated, missing files.
5. **Enrich** (in the app): monitoring body → region (INSEE code for the map), monitoring zone (ZAS) → zone type, French labels
   → English; join with the station table (`stations.csv`, latest description of each station × pollutant).

**Assumptions**: real-time validated data is used as published (it may be revised later); the annual allowance is compared with the
count inside each calendar year of the selection; the O3 8-hour windows stay within the day.
""")

st.subheader("KPI dictionary")
kd = pd.DataFrame([
    ["Exceedance station-days (hours for NO2/EU)", "Σ station-days whose daily metric is above the standard's threshold", "Frequency of breaches"],
    ["Exceedance rate", "Exceedance station-days ÷ valid station-days", "Comparable across regions and network sizes"],
    ["Stations above annual allowance", "Stations whose exceedances in a calendar year exceed the legal / WHO allowance", "Compliance"],
    ["Pollution-episode days", "Days with ≥ 1 station above the information threshold (O3 180, NO2 200, SO2 300 h; PM10 50 d)", "Crisis management"],
    ["Mean level vs WHO", "Mean over stations of the annual-type metric ÷ WHO guideline", "Chronic exposure"],
    ["Data completeness", "Valid hours ÷ (stations × days × 24)", "Trust in the other KPIs"],
    ["Station Attention Score", "Weighted mean of min-max normalised frequency, level/WHO and P98/threshold", "Prioritisation (weights are user choices)"],
], columns=["KPI", "Definition", "Decision use"])
st.dataframe(kd, hide_index=True, use_container_width=True)

st.subheader("Thresholds used")
th = pd.DataFrame([{"Standard": s, "Pollutant": p, "Rule": r["label"], "Allowance": f"{r['allowed']} {r['allowed_unit']}/yr"}
                   for s, rules in C.DAILY_RULES.items() for p, r in rules.items()])
st.dataframe(th, hide_index=True, use_container_width=True)
st.caption("Sources: Directive 2008/50/EC, Décret 2010-1250 and arrêté du 7 avril 2016 (information/alert thresholds); "
           "Directive (EU) 2024/2881 (2030 limits); WHO Global Air Quality Guidelines 2021.")

st.divider()
st.subheader("Export")
c1, c2 = st.columns(2)
c1.download_button("⬇️ Filtered daily data (CSV)", D.to_csv_bytes(cur.drop(columns=["valid_day"])),
                   f"aq_daily_{f.pollutant}_{f.start:%Y%m%d}_{f.end:%Y%m%d}.csv", "text/csv", use_container_width=True)
c2.download_button("⬇️ Build / quality log (JSON)", C.REPORT_FILE.read_bytes() if C.REPORT_FILE.exists() else b"{}",
                   "build_report.json", "application/json", use_container_width=True)
