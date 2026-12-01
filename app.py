"""Air Quality in France: Monitoring Pollutant Threshold Exceedances by Station and Territory.

Entry point. Run with:  streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Air Quality Exceedance Monitor · France", page_icon="🌫️", layout="wide",
                   initial_sidebar_state="expanded")

from src import config as C  # noqa: E402
from src import data as D  # noqa: E402
from src import ui  # noqa: E402

st.markdown("""
<style>
  [data-testid="stMetricValue"] { font-size: 1.9rem; }
  [data-testid="stMetricLabel"] p { font-size: 0.92rem; font-weight: 600; }
  .block-container { padding-top: 2.2rem; max-width: 1400px; }
  h1 { font-size: 2.1rem !important; }
</style>""", unsafe_allow_html=True)

if not D.data_available():
    st.error("Processed data not found in `data/processed/`.")
    st.markdown(f"Build it from the official source ({C.DATASET_PAGE}):\n\n"
                "```\npython scripts/build_dataset.py --years 2024 2025\n```\nSee README.md for details.")
    st.stop()

story = [
    st.Page("views/p1_hook.py", title="1 · Why it matters", icon="🎯", default=True),
    st.Page("views/p2_kpis.py", title="2 · Executive KPIs", icon="📊"),
    st.Page("views/p3_analysis.py", title="3 · When & where", icon="🗺️"),
    st.Page("views/p4_benchmark.py", title="4 · Benchmarks", icon="⚖️"),
    st.Page("views/p5_ranking.py", title="5 · Station ranking", icon="🏁"),
    st.Page("views/p6_decisions.py", title="6 · Insights & decisions", icon="✅"),
]
reference = [st.Page("views/p7_quality.py", title="Data quality & method", icon="🧪")]
pg = st.navigation({"Story": story, "Reference": reference})

st.session_state["filters"] = ui.sidebar_filters()
with st.sidebar:
    st.caption(f"Source: LCSQA / Geod'air hourly measurements, [data.gouv.fr]({C.DATASET_PAGE}) · Licence Ouverte 2.0")
pg.run()
