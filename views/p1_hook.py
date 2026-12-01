"""Step 1 · HOOK + CONTEXT: why the problem matters, for whom, and what the data describes."""
import streamlit as st

from src import config as C
from src import data as D
from src import kpis as K
from src import ui

f = st.session_state["filters"]
d = D.load_daily()
cov = D.coverage(d)

ui.page_header("Step 1 of 6 · Hook & context", "Air Quality in France: where are pollution thresholds exceeded?",
               "Monitoring pollutant threshold exceedances by station and territory, to decide where action is needed first.")

# ---------------------------------------------------------------- hook
latest = d[(d["year"] == d["year"].max())]
pm25 = K.headline(latest[latest["pollutant"] == "PM2.5"], "WHO 2021 guidelines", "PM2.5")
o3 = K.headline(latest[latest["pollutant"] == "O3"], "EU / French regulation", "O3")
prev_year = d[(d["year"] == d["year"].max() - 1)]
o3_prev = K.headline(prev_year[prev_year["pollutant"] == "O3"], "EU / French regulation", "O3") if len(prev_year) else {}
c1, c2, c3 = st.columns(3)
with c1:
    with st.container(border=True):
        st.markdown("### ≈ 40 000")
        st.markdown("deaths a year in mainland France are attributable to fine particles (PM2.5), and about 7 000 to NO2 "
                    "([Santé publique France](https://www.santepubliquefrance.fr/presse/pollution-de-lair-ambiant-nouvelles-"
                    "estimations-de-son-impact-sur-la-sante-des-francais), 2016-2019 estimate).")
with c2:
    with st.container(border=True):
        st.markdown(f"### {ui.fmt(pm25.get('share_above_who'), 0, ' %')}")
        st.markdown(f"of PM2.5 monitoring stations were above the WHO annual guideline (5 µg/m³) in {int(latest['year'].max())}, "
                    "even where EU limits are met.")
with c3:
    with st.container(border=True):
        st.markdown(f"### {ui.fmt(o3.get('stations_above'))} stations")
        st.markdown(f"breached the EU ozone target (more than 25 days above 120 µg/m³ on 8 hours) in {int(latest['year'].max())}"
                    + (f", against **{o3_prev['stations_above']}** the year before." if o3_prev else "."))

st.divider()

# ---------------------------------------------------------------- audience & questions
left, right = st.columns([1.05, 1])
with left:
    st.subheader("Who this dashboard is for")
    st.markdown("""
**Primary user: a regional air-quality decision-maker**: a DREAL officer or a prefecture team that triggers
pollution-episode procedures and must report compliance with EU limit values, working with the regional
monitoring association (AASQA) and the regional health agency (ARS).

**The decision it supports:** *which stations and territories need action first, for which pollutant, and when.*
""")
    st.subheader("Decision questions")
    st.markdown("""
1. **What is happening?** How many threshold exceedances, how many stations breach their annual allowance? *(Executive KPIs)*
2. **When and where?** In which season, hour and territory do exceedances concentrate? *(When & where)*
3. **Better or worse than what?** Each region vs the national benchmark, this year vs last year, EU law vs WHO health guidance. *(Benchmarks)*
4. **Which stations need attention?** Ranking and a transparent composite score. *(Station ranking)*
5. **What should be done next?** Evidence-based findings, recommendations and a what-if simulation. *(Insights & decisions)*
""")
with right:
    st.subheader("What the data describes")
    with st.container(border=True):
        st.markdown(f"""
**Source:** LCSQA / Geod'air, *Données « temps réel » de mesure des concentrations de polluants atmosphériques
réglementés*, [data.gouv.fr]({C.DATASET_PAGE}), Licence Ouverte 2.0.

- **Raw grain:** one validated **hourly** concentration per station × pollutant (~50 000 rows a day, one file a day)
- **Built here:** {ui.fmt(len(d))} station-days · **{cov['stations']} stations** · **{cov['regions']} regions** (incl. overseas)
- **Period:** {cov['first']:%d %b %Y} → {cov['last']:%d %b %Y}
- **Pollutants:** NO2 (traffic), O3 (summer photochemistry), PM10 / PM2.5 (heating, traffic, agriculture), SO2 (industry)
- **Station types:** traffic, urban/suburban background, industrial · urban to rural settings
""")

st.markdown("**How a raw hour becomes a KPI**")
st.graphviz_chart("""
digraph { rankdir=LR; nodesep=0.25; ranksep=0.35; node [shape=box, style="rounded,filled", fillcolor="#EEF4FB", color="#B6D5F8", fontname="Arial", fontsize=14];
  a [label="Daily files\\n(hourly, ~11 MB)"]; b [label="Clean\\nvalid hours only"]; c [label="Station-day\\nmean · max · 8-h max"];
  e [label="Compare with\\nEU / WHO thresholds"]; f [label="KPIs, rankings,\\nbenchmarks"]; a -> b -> c -> e -> f; }""",
                use_container_width=True)

st.divider()
st.subheader("How to read this dashboard")
st.markdown("""
Follow the pages in order: each one answers one question of the story. The **sidebar filters** (period, pollutant,
standard, regions, station type, setting) apply everywhere. Switch the **standard** between *EU / French regulation*
(legally binding) and *WHO 2021 guidelines* (health-based, much stricter) to see the gap between compliance and health protection.
""")
