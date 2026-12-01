"""Step 3 · ANALYSIS: when, where and at which kind of station exceedances happen."""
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

ui.page_header("Step 3 of 6 · Analysis", "When and where do exceedances happen?",
               "Time patterns (season, day, hour), territories, and the type of station that records them.")
if cur.empty:
    ui.no_data(); st.stop()

r = K.rule(f.standard, f.pollutant)
metric_names = {"mean": "Daily mean", "max_hour": "Daily max hourly mean", "max_8h": "Daily max 8-h mean"}

tab_when, tab_where, tab_who = st.tabs(["⏱️ When", "🗺️ Where", "🏭 At which stations"])

# =============================================================== WHEN
with tab_when:
    st.subheader(f"{metric_names[r['metric']]} of {f.pollutant} across all stations, day by day")
    dist = K.daily_distribution(cur, r["metric"])
    st.plotly_chart(CH.daily_band(dist, f.pollutant, r["value"], f"{f.standard}: {r['value']} µg/m³", metric_names[r["metric"]]),
                    use_container_width=True)
    worst = dist.nlargest(3, "max")
    st.caption("Worst days in the selection: " + " · ".join(f"**{x:%d %b %Y}** ({v:.0f} µg/m³)" for x, v in zip(worst["date"], worst["max"]))
               + ". Hover the chart for any day.")

    c1, c2 = st.columns([1.1, 1])
    with c1:
        st.subheader("Seasonality of exceedances, all pollutants")
        allp = K.add_exceedance(D.apply_filters(d, f, pollutant=False), f.standard)
        hm = (allp.groupby(["pollutant", "month"], observed=True)
                  .apply(lambda g: 100 * g["exceed_day"].sum() / max(g["valid_day"].sum(), 1), include_groups=False)
                  .unstack("month").reindex(columns=range(1, 13)))
        hm.columns = pd.to_datetime([f"2000-{m}-01" for m in hm.columns]).strftime("%b")
        st.plotly_chart(CH.season_heatmap(hm), use_container_width=True)
        st.caption("Cell = % of valid station-days above the selected standard. Ozone peaks in summer, particles in winter.")
    with c2:
        st.subheader(f"Hour-of-day profile of {f.pollutant}")
        p = D.load_profile()
        if len(p):
            pf = p[(p["pollutant"] == f.pollutant) & (p["year"].between(f.start.year, f.end.year))]
            if f.regions:
                pf = pf[pf["region"].isin(f.regions)]
            if f.settings:
                pf = pf[pf["setting_en"].isin(f.settings)]
            months = pd.date_range(f.start, f.end, freq="MS").month.unique()
            pf = pf[pf["month"].isin(months)]
            prof = pf.groupby(["influence_en", "hour"], as_index=False)[["sum", "count"]].sum()
            prof["value"] = prof["sum"] / prof["count"]
            st.plotly_chart(CH.hour_profile(prof, f.pollutant), use_container_width=True)
            st.caption("Mean hourly concentration by station type. Traffic NO2 peaks at rush hours; O3 builds up in the afternoon.")

# =============================================================== WHERE
with tab_where:
    reg = K.by_group(cur, f.standard, "region")
    codes = cur.drop_duplicates("region")[["region", "region_code"]]
    reg = reg.merge(codes, on="region", how="left")
    reg["region_code"] = reg["region_code"].astype(str)
    st.subheader(f"Exceedance rate by region, {f.pollutant}")
    c1, c2 = st.columns([1.15, 1])
    with c1:
        mainland = reg[~reg["region_code"].isin(C.OVERSEAS_CODES)]
        st.plotly_chart(CH.region_map(mainland, C.REGIONS_GEOJSON, "exceed_rate", "% station-days"), use_container_width=True)
        os_ = reg[reg["region_code"].isin(C.OVERSEAS_CODES)]
        if len(os_):
            st.caption("Overseas territories (not on the map): " + " · ".join(
                f"**{a}** {b:.1f} %" for a, b in zip(os_["region"], os_["exceed_rate"])))
    with c2:
        show = reg[["region", "stations", "exceed_days", "exceed_rate", "per_station", "level"]].rename(columns={
            "region": "Region", "stations": "Stations", "exceed_days": "Exceedance days", "exceed_rate": "Rate (%)",
            "per_station": "Days per station", "level": "Mean level (µg/m³)"})
        st.dataframe(show, hide_index=True, use_container_width=True, height=440,
                     column_config={"Rate (%)": st.column_config.ProgressColumn(format="%.1f", min_value=0,
                                                                                max_value=float(max(show["Rate (%)"].max(), 1))),
                                    "Days per station": st.column_config.NumberColumn(format="%.1f"),
                                    "Mean level (µg/m³)": st.column_config.NumberColumn(format="%.1f")})
    st.subheader("Drill down: zones within a region")
    reg_pick = st.selectbox("Region", reg["region"].astype(str).tolist(), key="drill_region")
    z = K.by_group(cur[cur["region"] == reg_pick], f.standard, "zone")
    st.plotly_chart(CH.benchmark_bars(z, "zone", float(reg.loc[reg["region"] == reg_pick, "exceed_rate"].iloc[0])),
                    use_container_width=True)
    st.caption(f"Dashed line = {reg_pick} average. Zones are the official monitoring zones (ZAS): large agglomerations, "
               "at-risk zones and the rest of the region.")

# =============================================================== WHO
with tab_who:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("By station influence")
        g = K.by_group(cur, f.standard, "influence_en")
        st.plotly_chart(CH.benchmark_bars(g, "influence_en", 100 * K.add_exceedance(cur, f.standard)["exceed_day"].sum()
                                          / max(cur["valid_day"].sum(), 1)), use_container_width=True)
    with c2:
        st.subheader("By setting")
        g2 = K.by_group(cur, f.standard, "setting_en")
        st.plotly_chart(CH.benchmark_bars(g2, "setting_en", 100 * K.add_exceedance(cur, f.standard)["exceed_day"].sum()
                                          / max(cur["valid_day"].sum(), 1)), use_container_width=True)
    t = K.station_table(cur, f.standard)
    _, who, _ = K.level_metric(f.pollutant)
    st.subheader("Distribution of station levels and outliers")
    st.plotly_chart(CH.distribution(t, f.pollutant, who), use_container_width=True)
    st.caption(f"Each box = stations of one type (median, quartiles, outliers as points; hover for the station name). "
               f"Median station: {t['level'].median():.1f} µg/m³.")
