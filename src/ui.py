"""Reusable Streamlit UI pieces: global sidebar filters, KPI cards, callouts, page headers."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from src import config as C
from src.data import Filters, load_daily

STATUS_ICON = {"Above annual allowance": "🔴 Above annual allowance",
               "Exceedances within allowance": "🟠 Exceedances within allowance",
               "No exceedance": "🟢 No exceedance"}


def sidebar_filters() -> Filters:
    d = load_daily()
    dmin, dmax = d["date"].min().date(), d["date"].max().date()
    years = sorted(d["year"].unique().tolist())
    with st.sidebar:
        st.markdown("### Filters")
        st.caption("Apply to every page. Year-over-year deltas compare with the same window one year earlier.")
        default_year = years[-1]
        preset = st.selectbox("Period", [f"Year {y}" for y in reversed(years)] + ["Custom range"], key="f_preset",
                              help="Regulatory allowances are defined per calendar year.")
        if preset == "Custom range":
            rng = st.date_input("Date range", value=(pd.Timestamp(default_year, 1, 1).date(), dmax), min_value=dmin,
                                max_value=dmax, key="f_range")
            start, end = (rng if isinstance(rng, (list, tuple)) and len(rng) == 2 else (dmin, dmax))
        else:
            y = int(preset.split()[-1])
            start, end = max(pd.Timestamp(y, 1, 1).date(), dmin), min(pd.Timestamp(y, 12, 31).date(), dmax)
        pollutant = st.segmented_control("Pollutant", C.POLLUTANTS, default="O3", key="f_pol",
                                         help="NO2: traffic · O3: summer photochemistry · PM10/PM2.5: heating, traffic, "
                                              "agriculture · SO2: industry") or "O3"
        standard = st.radio("Standard", list(C.DAILY_RULES), key="f_std", horizontal=False,
                            help="Legal EU/French thresholds, or the stricter health-based WHO 2021 guidelines.")
        regions = st.multiselect("Regions", sorted(d["region"].dropna().unique().tolist()), key="f_reg",
                                 placeholder="All regions")
        infl = st.multiselect("Station type (influence)", ["Traffic", "Background", "Industrial"], key="f_inf",
                              placeholder="All types")
        sett = st.multiselect("Setting", list(C.SETTING_EN.values()), key="f_set", placeholder="All settings")
        overseas = st.toggle("Include overseas territories", value=True, key="f_os")
        r = C.DAILY_RULES[standard][pollutant]
        st.info(f"**Exceedance = {pollutant} {r['label']}**", icon="📏")
    return Filters(pd.Timestamp(start), pd.Timestamp(end), pollutant, standard, tuple(regions), tuple(infl),
                   tuple(sett), overseas)


def page_header(step: str, title: str, question: str) -> None:
    st.caption(step)
    st.title(title)
    st.markdown(f"##### :gray[{question}]")


def fmt(x, digits: int = 0, suffix: str = "") -> str:
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "–"
    return f"{x:,.{digits}f}{suffix}".replace(",", " ")


def delta_str(cur, prev, digits: int = 0, pct: bool = True, pts: bool = False) -> str | None:
    if prev is None or cur is None:
        return None
    try:
        if not (np.isfinite(cur) and np.isfinite(prev)):
            return None
    except TypeError:
        return None
    if pts:
        return f"{cur - prev:+.1f} pts vs previous year"
    if pct and prev:
        return f"{100 * (cur - prev) / prev:+.0f} % vs previous year"
    return f"{cur - prev:+,.{digits}f} vs previous year"


def kpi(col, label: str, value: str, delta: str | None, help_text: str, good_when_down: bool = True) -> None:
    with col:
        st.metric(label, value, delta, delta_color="inverse" if good_when_down else "normal", help=help_text, border=True)


def callout(kind: str, title: str, body: str) -> None:
    icons = {"insight": "💡", "evidence": "📊", "assumption": "⚠️", "action": "✅", "limit": "🧭"}
    box = {"insight": st.info, "evidence": st.container, "assumption": st.warning, "action": st.success, "limit": st.warning}[kind]
    if kind == "evidence":
        with st.container(border=True):
            st.markdown(f"{icons[kind]} **{title}**\n\n{body}")
    else:
        box(f"**{title}**\n\n{body}", icon=icons[kind])


def no_data() -> None:
    st.warning("No measurements match the current filters. Widen the period, regions or station types in the sidebar.")
