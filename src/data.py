"""Data access layer: load the processed files once (cached), enrich them, and apply dashboard filters."""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
import streamlit as st

from src import config as C


# ----------------------------------------------------------------------------------------------
# Loading (cached across reruns and users)
# ----------------------------------------------------------------------------------------------
def region_of(aasqa: str, zas: str) -> tuple[str, str]:
    if aasqa in C.AASQA_REGION:
        return C.AASQA_REGION[aasqa]
    return ("99", (zas or "Unknown").replace("ZR ", "").title())


SMALL_WORDS = {"de", "du", "des", "la", "le", "les", "l", "d", "sur", "et"}


def pretty_zone(z: str) -> str:
    """'VALLEE-DE-L-ARVE' -> "Vallee de l'Arve"; 'NANTES-SAINT-NAZAIRE' -> 'Nantes-Saint-Nazaire'."""
    if not isinstance(z, str):
        return "Unknown"
    parts = z.lower().split("-")
    txt = parts[0].capitalize()
    for prev, p in zip(parts, parts[1:]):
        word = p if p in SMALL_WORDS else p.capitalize()
        sep = "'" if prev in ("l", "d") else (" " if (p in SMALL_WORDS or prev in SMALL_WORDS) else "-")
        txt += sep + word
    return txt


@st.cache_data(show_spinner="Loading stations…")
def load_stations() -> pd.DataFrame:
    s = pd.read_csv(C.STATIONS_FILE, dtype=str)
    reg = [region_of(a, z) for a, z in zip(s["aasqa"], s["zas"])]
    s["region_code"] = [r[0] for r in reg]
    s["region"] = [r[1] for r in reg]
    s["overseas"] = s["region_code"].isin(C.OVERSEAS_CODES)
    s["influence_en"] = s["influence"].map(C.INFLUENCE_EN).fillna("Other")
    s["setting_en"] = s["setting"].map(C.SETTING_EN).fillna("Other")
    s["zas_type"] = s["zas"].str.split(" ").str[0].map(C.ZAS_TYPES).fillna("Other")
    s["zone"] = s["zas"].str.replace(r"^(ZAG|ZAR|ZR) ", "", regex=True).map(pretty_zone)
    return s


@st.cache_data(show_spinner="Loading daily measurements…")
def load_daily() -> pd.DataFrame:
    d = pd.read_parquet(C.DAILY_FILE)
    d["site_code"] = d["site_code"].astype(str)
    d["pollutant"] = d["pollutant"].astype(str)
    d["date"] = pd.to_datetime(d["date"])
    s = load_stations()[["site_code", "pollutant", "site_name", "region", "region_code", "overseas",
                         "influence_en", "setting_en", "zas_type", "zone"]]
    d = d.merge(s, on=["site_code", "pollutant"], how="left")
    d["year"] = d["date"].dt.year.astype("int16")
    d["month"] = d["date"].dt.month.astype("int8")
    for c in ("n_hours", "h_info", "h_alert", "h_limit"):  # int16 on disk; widen to avoid overflow in sums
        d[c] = d[c].astype("int32")
    d["valid_day"] = d["n_hours"] >= C.MIN_HOURS_DAILY
    for c in ("site_name", "region", "region_code", "influence_en", "setting_en", "zas_type", "zone", "pollutant"):
        d[c] = d[c].astype("category")
    return d


@st.cache_data
def load_profile() -> pd.DataFrame:
    if not C.PROFILE_FILE.exists():
        return pd.DataFrame()
    p = pd.read_parquet(C.PROFILE_FILE)
    p["site_code"] = p["site_code"].astype(str)
    p["pollutant"] = p["pollutant"].astype(str)
    s = load_stations()[["site_code", "pollutant", "region", "influence_en", "setting_en"]]
    return p.merge(s, on=["site_code", "pollutant"], how="left")


@st.cache_data
def load_report() -> dict:
    return json.loads(C.REPORT_FILE.read_text(encoding="utf-8")) if C.REPORT_FILE.exists() else {}


def data_available() -> bool:
    return C.DAILY_FILE.exists() and C.STATIONS_FILE.exists()


# ----------------------------------------------------------------------------------------------
# Filters
# ----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Filters:
    start: pd.Timestamp
    end: pd.Timestamp
    pollutant: str
    standard: str
    regions: tuple = ()
    influences: tuple = ()
    settings: tuple = ()
    include_overseas: bool = True

    def previous_period(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        """Same calendar window one year earlier (used for year-over-year deltas)."""
        return self.start - pd.DateOffset(years=1), self.end - pd.DateOffset(years=1)


def apply_filters(d: pd.DataFrame, f: Filters, *, period: str = "current", pollutant: bool = True) -> pd.DataFrame:
    start, end = (f.start, f.end) if period == "current" else f.previous_period()
    m = (d["date"] >= start) & (d["date"] <= end)
    if pollutant:
        m &= d["pollutant"] == f.pollutant
    if f.regions:
        m &= d["region"].isin(f.regions)
    if f.influences:
        m &= d["influence_en"].isin(f.influences)
    if f.settings:
        m &= d["setting_en"].isin(f.settings)
    if not f.include_overseas:
        m &= ~d["overseas"].astype(bool)
    return d.loc[m]


def coverage(d: pd.DataFrame) -> dict:
    """Simple descriptors of what the filtered data covers."""
    return {
        "stations": d["site_code"].nunique(),
        "days": d["date"].nunique(),
        "regions": d["region"].nunique(),
        "first": d["date"].min(),
        "last": d["date"].max(),
    }


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def np_safe(x, default=np.nan):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default
