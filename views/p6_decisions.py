"""Step 6 · KEY INSIGHTS + DECISION SUPPORT: three findings, two recommendations, a what-if simulation, limitations.

Findings are computed live from the filtered data (period, regions, station types), all pollutants, so the
numbers always match the evidence shown on the other pages.
"""
import numpy as np
import pandas as pd
import streamlit as st

from src import config as C
from src import data as D
from src import kpis as K
from src import ui

f = st.session_state["filters"]
d = D.load_daily()
allp = D.apply_filters(d, f, pollutant=False)
allp_prev = D.apply_filters(d, f, period="previous", pollutant=False)
EU, WHO = list(C.DAILY_RULES)

ui.page_header("Step 6 of 6 · Insights & decisions", "What should a decision-maker do next?",
               f"Findings computed on {f.start:%d %b %Y} → {f.end:%d %b %Y}, all pollutants, current regional and station filters.")
if allp.empty:
    ui.no_data(); st.stop()


@st.cache_data(show_spinner="Computing findings…")
def findings(start, end, regions, influences, settings, overseas):
    sub = allp
    out = {}
    # ---- F1: pollutant with the most stations breaching the EU allowance, and where/when it happens
    ov = K.overview(sub, EU).set_index("Pollutant")
    binding = [p for p in ov.index if C.DAILY_RULES[EU][p].get("binding", True)]  # only rules in force today
    top = ov.loc[binding, "Stations above allowance"].idxmax()
    x = K.add_exceedance(sub[sub["pollutant"] == top], EU)
    ex = x[x["exceed_day"]]
    by_reg = K.by_group(sub[sub["pollutant"] == top], EU, "region")
    by_reg = by_reg[by_reg["stations"] >= K.MIN_STATIONS]
    peak_months = ex.groupby("month").size().sort_values(ascending=False)
    prev_above = None
    if allp_prev["date"].nunique() >= 0.8 * sub["date"].nunique():
        sy_prev = K.station_years(allp_prev[allp_prev["pollutant"] == top], EU)
        prev_above = int(sy_prev.loc[sy_prev["above_allowance"], "site_code"].nunique())
    peak_day = ex.groupby("date")["site_code"].nunique().sort_values(ascending=False)
    out["f1"] = dict(pol=top, stations_above=int(ov.loc[top, "Stations above allowance"]), stations=int(ov.loc[top, "Stations"]),
                     prev_above=prev_above, peak_day=peak_day.index[0] if len(peak_day) else None,
                     peak_n=int(peak_day.iloc[0]) if len(peak_day) else 0,
                     share_top3_months=100 * peak_months.head(3).sum() / max(len(ex), 1),
                     months=", ".join(pd.to_datetime([f"2000-{m}-01" for m in peak_months.head(3).index]).strftime("%B")),
                     top_regions=by_reg.head(3)[["region", "exceed_rate", "vs_national"]].values.tolist(),
                     share_background=100 * (ex["influence_en"] == "Background").mean() if len(ex) else np.nan)
    # ---- F2: traffic hotspots for NO2
    no2 = sub[(sub["pollutant"] == "NO2") & sub["valid_day"]]
    if len(no2):
        lv = no2.groupby("influence_en", observed=True)["mean"].mean()
        st_lv = no2.groupby(["site_code", "influence_en"], observed=True)["mean"].mean().reset_index()
        traffic = st_lv[st_lv["influence_en"] == "Traffic"]
        hours = sub[sub["pollutant"] == "NO2"].groupby("influence_en", observed=True)["h_limit"].sum()
        zones = (sub[(sub["pollutant"] == "NO2") & (sub["influence_en"] == "Traffic") & sub["valid_day"]]
                 .groupby("zone", observed=True)["mean"].mean().sort_values(ascending=False).head(3))
        out["f2"] = dict(ratio=lv.get("Traffic", np.nan) / lv.get("Background", np.nan), traffic=lv.get("Traffic", np.nan),
                         background=lv.get("Background", np.nan), n_traffic=len(traffic),
                         share_above_2030=100 * (traffic["mean"] > 20).mean() if len(traffic) else np.nan,
                         share_above_2010=100 * (traffic["mean"] > 40).mean() if len(traffic) else np.nan,
                         hours_traffic_share=100 * hours.get("Traffic", 0) / max(hours.sum(), 1), hours_total=int(hours.sum()),
                         zones=[(z, v) for z, v in zones.items()])
    # ---- F3: legal compliance vs health protection for fine particles
    pm = sub[(sub["pollutant"] == "PM2.5") & sub["valid_day"]]
    if len(pm):
        sm = pm.groupby("site_code")["mean"].mean()
        who_days = K.station_table(sub[sub["pollutant"] == "PM2.5"], WHO)
        out["f3"] = dict(n=len(sm), above_eu=100 * (sm > 25).mean(), above_2030=100 * (sm > 10).mean(),
                         above_who=100 * (sm > 5).mean(), median=sm.median(),
                         who_days_breach=100 * who_days["above_allowance"].mean() if len(who_days) else np.nan)
    # ---- anomaly: PM10 exceedances concentrated overseas (desert-dust events)
    p10 = sub[(sub["pollutant"] == "PM10") & sub["valid_day"] & (sub["mean"] > 50)]
    if len(p10):
        os_ = p10["overseas"].astype(bool)
        n_os = sub.loc[sub["pollutant"] == "PM10"].drop_duplicates("site_code")["overseas"].astype(bool).mean()
        po = p10[os_]
        if len(po):
            out["anomaly"] = dict(share_days=100 * os_.mean(), share_stations=100 * n_os,
                                  top=po.groupby("region", observed=True).size().sort_values(ascending=False).head(3).index.tolist(),
                                  max_day=po.loc[po["mean"].idxmax(), "date"], max_val=float(po["mean"].max()),
                                  max_site=str(po.loc[po["mean"].idxmax(), "site_name"]),
                                  max_region=str(po.loc[po["mean"].idxmax(), "region"]))
    return out


F = findings(f.start, f.end, f.regions, f.influences, f.settings, f.include_overseas)

# =============================================================== 3 KEY FINDINGS
st.subheader("Three key findings")
f1 = F["f1"]
regions_txt = ", ".join(f"**{r}** ({v:.1f} %, {k:.1f}× national)" for r, v, k in f1["top_regions"])
yoy = (f" (vs **{f1['prev_above']}** the previous year)" if f1["prev_above"] is not None else "")
peak = (f" Worst day: **{f1['peak_day']:%d %B %Y}**, {f1['peak_n']} stations above the threshold at once."
        if f1["peak_day"] is not None else "")
ui.callout("insight", f"① {f1['pol']} breaches EU rules at the most stations, in a few weeks and a few regions",
           f"**Evidence:** {f1['stations_above']} of {f1['stations']} {f1['pol']} stations exceed their annual EU allowance{yoy}. "
           f"{peak} "
           f"{f1['share_top3_months']:.0f} % of exceedance days fall in {f1['months']}. Highest regional rates: {regions_txt}. "
           f"{f1['share_background']:.1f} % of exceedance days are recorded at *background* stations, i.e. the exposure is "
           "widespread, not limited to roadside hotspots.\n\n"
           "**Interpretation:** the problem is regional and weather-driven; local, single-site measures will not fix it.")
if "f2" in F:
    f2 = F["f2"]
    ztxt = ", ".join(f"**{z}** ({v:.0f} µg/m³)" for z, v in f2["zones"])
    ui.callout("insight", "② NO2 is a traffic problem: roadside stations carry most of the burden",
               f"**Evidence:** traffic stations average **{f2['traffic']:.1f} µg/m³** of NO2 vs {f2['background']:.1f} µg/m³ at "
               f"background stations (**{f2['ratio']:.1f}×**). {f2['share_above_2030']:.0f} % of the {f2['n_traffic']} traffic "
               f"stations are above the EU 2030 annual limit (20 µg/m³), {f2['share_above_2010']:.0f} % above today's limit (40). "
               f"Hours above 200 µg/m³: {f2['hours_total']} in total, {f2['hours_traffic_share']:.0f} % at traffic stations. "
               f"Highest roadside zones: {ztxt}.\n\n"
               "**Interpretation:** today's hourly limit is rarely broken, but the 2030 limit will put many roadside sites out of "
               "compliance unless traffic emissions keep falling.")
if "f3" in F:
    f3 = F["f3"]
    ui.callout("insight", "③ Fine particles: compliant with EU law, far from health guidance",
               f"**Evidence:** across {f3['n']} PM2.5 stations (median {f3['median']:.1f} µg/m³), **{f3['above_eu']:.0f} %** exceed "
               f"today's EU annual limit (25), **{f3['above_2030']:.0f} %** the 2030 limit (10) and **{f3['above_who']:.0f} %** "
               f"the WHO guideline (5). {f3['who_days_breach']:.0f} % of stations exceed the WHO 24-h guideline on more than "
               "4 days.\n\n"
               "**Interpretation:** legal compliance hides the main health burden (≈ 40 000 deaths a year attributed to PM2.5); "
               "the 2030 EU target is the realistic next milestone.")

if "anomaly" in F:
    an = F["anomaly"]
    ui.callout("evidence", "Anomaly to investigate: PM10 peaks overseas",
               f"{an['share_days']:.0f} % of PM10 exceedance days (daily mean > 50 µg/m³) are recorded overseas although overseas "
               f"sites are only {an['share_stations']:.0f} % of the PM10 network (most affected: {', '.join(an['top'])}). "
               f"Highest overseas daily mean: **{an['max_val']:.0f} µg/m³** at {an['max_site']} ({an['max_region']}) "
               f"on {an['max_day']:%d %b %Y}. "
               "*Assumption to verify:* Saharan dust events, a natural source that local emission measures cannot reduce; "
               "EU rules allow such natural contributions to be subtracted.")

st.divider()
# =============================================================== 2 RECOMMENDATIONS
st.subheader("Two recommendations")
c1, c2 = st.columns(2)
with c1:
    ui.callout("action", f"R1 · Prepare {f1['pol']} episodes regionally, before {f1['months'].split(',')[0]}",
               f"Focus forecasting, public alerts and anticipatory precursor-emission measures (industry, traffic, agriculture "
               f"according to the pollutant) on {', '.join(r for r, _, _ in f1['top_regions'])}, during {f1['months']}. "
               "**KPI to track:** stations above the annual allowance and episode days, against last year.\n\n"
               "*Based on findings ① and the Benchmarks page.*")
with c2:
    if "f2" in F:
        ui.callout("action", "R2 · Target roadside NO2 hotspots against the 2030 limit",
                   f"Prioritise traffic measures (low-emission zones, freight and bus fleet renewal, speed and access rules) in "
                   f"{', '.join(z for z, _ in F['f2']['zones'])}, and use the Station ranking to pick the sites to follow. "
                   f"**KPI to track:** share of traffic stations above 20 µg/m³ annual mean (today {F['f2']['share_above_2030']:.0f} %).\n\n"
                   "*Based on finding ② and the ranking page.*")
st.caption("What to investigate next: link stations to exposed population, and to emission inventories (sector, municipality), "
           "to move from where it is measured to who is exposed and what causes it.")

st.divider()
# =============================================================== WHAT-IF
st.subheader(f"What-if simulation: {f.pollutant} under the {f.standard}")
st.warning("**SIMULATION, not an observed outcome.** Assumes a uniform proportional cut of every hourly concentration at the "
           "chosen stations; real policies act unevenly across hours, sources and weather.", icon="🧮")
cur = D.apply_filters(d, f)
c1, c2, c3 = st.columns([1, 1, 2])
cut_t = c1.slider("Cut at traffic stations (%)", 0, 50, 15, 5)
cut_o = c2.slider("Cut at all other stations (%)", 0, 50, 5, 5)
w = K.what_if(cur, f.standard, cut_t, cut_o)
with c3:
    m1, m2 = st.columns(2)
    m1.metric("Exceedance station-days", f"{w['base_days']} → {w['sim_days']}",
              f"{w['sim_days'] - w['base_days']:+d} ({(100 * (w['sim_days'] - w['base_days']) / max(w['base_days'], 1)):+.0f} %)",
              delta_color="inverse", border=True)
    m2.metric("Stations above allowance", f"{w['base_above']} → {w['sim_above']}", f"{w['sim_above'] - w['base_above']:+d}",
              delta_color="inverse", border=True)
st.caption("Under EU rules NO2 is counted in hours above 200 µg/m³; the simulation removes a station-day's hours when its "
           "scaled daily maximum falls below 200, otherwise keeps them (upper bound).")

st.divider()
# =============================================================== evidence vs assumptions + limitations
c1, c2 = st.columns(2)
with c1:
    st.subheader("Evidence vs assumptions")
    st.markdown("""
| Statement type | Examples on this page |
|---|---|
| **Evidence** (measured) | Exceedance counts, rates, levels, regional and station-type differences |
| **Assumption** (chosen) | Thresholds' annual allowance applied to partial periods; score weights; uniform cuts in the what-if |
| **Interpretation** (reasoned) | "Regional and weather-driven", "traffic problem": consistent with the data, not proven causally |
""")
with c2:
    st.subheader("Limitations")
    st.markdown("""
- **Real-time (E2) data**: validated hourly values that can still be revised in the final annual (E1) dataset; official
  compliance reports may differ slightly.
- **Station coverage is uneven** (urban areas over-represented; few SO2 / PM2.5 sites in some regions): counts are about
  *monitoring sites*, not population exposure.
- **O3 8-hour mean** computed within each day (windows not carried over midnight): slight underestimate of peaks.
- **Weather** drives year-to-year variation; two years cannot establish a trend.
- **O3 target value** is legally assessed on a 3-year average of days above 120; the yearly count shown is an early-warning indicator.
""")
