"""KPI definitions. Every function takes an already-filtered daily table and returns plain numbers or frames,
so the same logic feeds the cards, the charts, the tests and the insight texts.

Vocabulary
- station-day   : one station x one pollutant x one calendar day with >= 18 valid hours ("valid day")
- exceedance    : a station-day above the selected standard (EU/FR regulation or WHO 2021), see config.DAILY_RULES;
                  for NO2 under EU rules the legal unit is the HOUR above 200 µg/m³ (max 18 h per year)
- allowance     : number of exceedances a station may record in a calendar year before breaching the standard
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import config as C

ATTRS = ["site_name", "region", "region_code", "overseas", "influence_en", "setting_en", "zas_type", "zone"]


# ----------------------------------------------------------------------------------------------
# Row-level flags
# ----------------------------------------------------------------------------------------------
def rule(standard: str, pollutant: str) -> dict:
    return C.DAILY_RULES[standard][pollutant]


def add_exceedance(d: pd.DataFrame, standard: str, scale: pd.Series | float = 1.0) -> pd.DataFrame:
    """Adds `units` (exceedance units: hours or days) and `exceed_day` (bool). `scale` multiplies concentrations
    (used only by the what-if simulator)."""
    d = d.copy()
    units = pd.Series(0, index=d.index, dtype="int32")
    for pol, idx in d.groupby("pollutant", observed=True).groups.items():
        r = rule(standard, pol)
        sub = d.loc[idx]
        k = scale.loc[idx] if isinstance(scale, pd.Series) else scale
        if r["allowed_unit"] == "hours":  # NO2 EU: hours above 200 (counted at build time)
            still = sub["max_hour"] * k > r["value"]
            units.loc[idx] = np.where(still, sub["h_limit"], 0).astype("int32")
        else:
            units.loc[idx] = (sub["valid_day"] & (sub[r["metric"]] * k > r["value"])).astype("int32")
    d["units"] = units
    d["exceed_day"] = d["units"] > 0
    return d


def episode_flag(d: pd.DataFrame) -> pd.Series:
    """Information-threshold breaches (pollution episodes): hourly 180 O3 / 200 NO2 / 300 SO2, daily 50 PM10."""
    flag = pd.Series(False, index=d.index)
    for pol, idx in d.groupby("pollutant", observed=True).groups.items():
        r = C.EPISODE_RULES.get(pol)
        if r is None:
            continue
        sub = d.loc[idx]
        flag.loc[idx] = (sub["h_info"] > 0) if r["metric"] == "h_info" else (sub["valid_day"] & (sub["mean"] > r["value"]))
    return flag


def level_metric(pollutant: str) -> tuple[str, float | None, str]:
    """Concentration KPI and its WHO benchmark: annual mean for NO2/PM, mean daily 8-h max for O3, mean for SO2."""
    if pollutant == "O3":
        return "max_8h", 100, "mean of daily max 8-h (WHO 8-h AQG = 100)"
    if pollutant == "SO2":
        return "mean", 40, "mean concentration (WHO 24-h AQG = 40)"
    return "mean", C.ANNUAL_BENCHMARKS[pollutant]["WHO"], f"mean concentration (WHO annual AQG = {C.ANNUAL_BENCHMARKS[pollutant]['WHO']})"


# ----------------------------------------------------------------------------------------------
# Station-level summaries
# ----------------------------------------------------------------------------------------------
def station_years(d: pd.DataFrame, standard: str) -> pd.DataFrame:
    """One row per station x pollutant x calendar year with exceedance units vs the annual allowance."""
    x = add_exceedance(d, standard)
    g = x.groupby(["site_code", "pollutant", "year"], observed=True)
    out = g.agg(valid_days=("valid_day", "sum"), units=("units", "sum"), exceed_days=("exceed_day", "sum")).reset_index()
    out["allowed"] = [rule(standard, p)["allowed"] for p in out["pollutant"]]
    out["above_allowance"] = out["units"] > out["allowed"]
    return out


def station_table(d: pd.DataFrame, standard: str) -> pd.DataFrame:
    """One row per station x pollutant over the filtered period: the table behind ranking and drill-down."""
    if d.empty:
        return pd.DataFrame()
    x = add_exceedance(d, standard)
    x["episode"] = episode_flag(x)
    v = x[x["valid_day"]]
    g = x.groupby(["site_code", "pollutant"], observed=True)
    t = g.agg(days=("date", "nunique"), valid_days=("valid_day", "sum"), hours=("n_hours", "sum"),
              units=("units", "sum"), exceed_days=("exceed_day", "sum"), episode_days=("episode", "sum"),
              peak_hour=("max_hour", "max")).reset_index()
    lv = v.groupby(["site_code", "pollutant"], observed=True).agg(mean=("mean", "mean"), max8=("max_8h", "mean"),
                                                                  p98_mean=("mean", lambda s: s.quantile(.98)))
    t = t.merge(lv.reset_index(), on=["site_code", "pollutant"], how="left")
    attrs = x.groupby(["site_code", "pollutant"], observed=True)[ATTRS].first().reset_index()
    t = t.merge(attrs, on=["site_code", "pollutant"], how="left")
    sy = station_years(d, standard)
    worst = sy.groupby(["site_code", "pollutant"], observed=True).agg(above_allowance=("above_allowance", "any"),
                                                                     worst_year_units=("units", "max")).reset_index()
    t = t.merge(worst, on=["site_code", "pollutant"], how="left")
    t["allowed"] = [rule(standard, p)["allowed"] for p in t["pollutant"]]
    t["exceed_rate"] = np.where(t["valid_days"] > 0, 100 * t["exceed_days"] / t["valid_days"], np.nan)
    t["completeness"] = 100 * t["hours"] / (24 * t["days"])
    t["level"] = np.where(t["pollutant"].astype(str) == "O3", t["max8"], t["mean"])
    t["status"] = np.select([t["above_allowance"], t["units"] > 0], ["Above annual allowance", "Exceedances within allowance"],
                            "No exceedance")
    return t


# ----------------------------------------------------------------------------------------------
# Headline KPIs
# ----------------------------------------------------------------------------------------------
def headline(d: pd.DataFrame, standard: str, pollutant: str) -> dict:
    """The six executive KPIs for one pollutant over the filtered period."""
    if d.empty:
        return {}
    x = add_exceedance(d, standard)
    valid = x["valid_day"].sum()
    sy = station_years(d, standard)
    stations = d["site_code"].nunique()
    metric, who, _ = level_metric(pollutant)
    v = x[x["valid_day"]]
    station_level = v.groupby("site_code")[metric].mean()
    n_days = d["date"].nunique()
    return {
        "exceed_days": int(x["exceed_day"].sum()),
        "exceed_units": int(x["units"].sum()),
        "exceed_rate": 100 * x["exceed_day"].sum() / valid if valid else np.nan,
        "stations": stations,
        "stations_above": int(sy.loc[sy["above_allowance"], "site_code"].nunique()),
        "share_above": 100 * sy.loc[sy["above_allowance"], "site_code"].nunique() / stations if stations else np.nan,
        "episode_days": int(x.loc[episode_flag(x), "date"].nunique()) if pollutant in C.EPISODE_RULES else None,
        "level": float(station_level.mean()) if len(station_level) else np.nan,
        "who": who,
        "share_above_who": 100 * (station_level > who).mean() if who and len(station_level) else np.nan,
        "completeness": 100 * d["n_hours"].sum() / (24 * stations * n_days) if stations and n_days else np.nan,
        "n_days": n_days,
    }


def overview(d_all: pd.DataFrame, standard: str) -> pd.DataFrame:
    """Headline KPIs for every pollutant (executive summary table)."""
    rows = []
    for pol in C.POLLUTANTS:
        sub = d_all[d_all["pollutant"] == pol]
        if sub.empty:
            continue
        h = headline(sub, standard, pol)
        rows.append({"Pollutant": pol, "Stations": h["stations"], "Exceedance station-days": h["exceed_days"],
                     "Exceedance rate (%)": h["exceed_rate"], "Stations above allowance": h["stations_above"],
                     "Episode days": h["episode_days"], "Mean level (µg/m³)": h["level"], "WHO benchmark": h["who"]})
    return pd.DataFrame(rows)


def pct_change(cur: float, prev: float) -> float | None:
    if prev is None or cur is None or not np.isfinite(prev) or prev == 0:
        return None
    return 100 * (cur - prev) / prev


# ----------------------------------------------------------------------------------------------
# Aggregations for the analysis pages
# ----------------------------------------------------------------------------------------------
def by_period(d: pd.DataFrame, standard: str, freq: str = "MS") -> pd.DataFrame:
    x = add_exceedance(d, standard)
    g = x.groupby(pd.Grouper(key="date", freq=freq))
    out = g.agg(exceed_days=("exceed_day", "sum"), valid=("valid_day", "sum"), stations=("site_code", "nunique")).reset_index()
    out["exceed_rate"] = np.where(out["valid"] > 0, 100 * out["exceed_days"] / out["valid"], np.nan)
    return out


def daily_distribution(d: pd.DataFrame, metric: str) -> pd.DataFrame:
    v = d[d["valid_day"]]
    g = v.groupby("date")[metric]
    return pd.DataFrame({"median": g.median(), "p10": g.quantile(.1), "p90": g.quantile(.9), "max": g.max(),
                         "stations": g.size()}).reset_index()


MIN_STATIONS = 3  # groups with fewer stations are shown but not ranked against the benchmark


def by_group(d: pd.DataFrame, standard: str, key: str) -> pd.DataFrame:
    """Benchmarkable summary by territory or station type, normalised per station so groups of different sizes
    can be compared."""
    x = add_exceedance(d, standard)
    pol = d["pollutant"].iloc[0] if len(d) else None
    metric = level_metric(pol)[0] if pol else "mean"
    g = x.groupby(key, observed=True)
    out = g.agg(stations=("site_code", "nunique"), exceed_days=("exceed_day", "sum"), units=("units", "sum"),
                valid=("valid_day", "sum")).reset_index()
    lv = x[x["valid_day"]].groupby(key, observed=True)[metric].mean().rename("level").reset_index()
    out = out.merge(lv, on=key, how="left")
    out["exceed_rate"] = np.where(out["valid"] > 0, 100 * out["exceed_days"] / out["valid"], np.nan)
    out["per_station"] = out["exceed_days"] / out["stations"]
    nat = 100 * x["exceed_day"].sum() / max(x["valid_day"].sum(), 1)
    out["vs_national"] = out["exceed_rate"] / nat if nat else np.nan
    return out[out["stations"] > 0].sort_values("exceed_rate", ascending=False)


# ----------------------------------------------------------------------------------------------
# Composite scorecard and what-if
# ----------------------------------------------------------------------------------------------
def minmax(s: pd.Series) -> pd.Series:
    rng = s.max() - s.min()
    return (s - s.min()) / rng * 100 if rng and np.isfinite(rng) else pd.Series(0.0, index=s.index)


def attention_score(t: pd.DataFrame, pollutant: str, standard: str, w_freq: float, w_level: float, w_peak: float) -> pd.DataFrame:
    """Station Attention Score (0-100) = weighted mean of three min-max normalised components:
    frequency = exceedance rate, chronic level = level / WHO benchmark, peak = 98th pct of daily mean / threshold."""
    t = t.copy()
    _, who, _ = level_metric(pollutant)
    thr = rule(standard, pollutant)["value"]
    t["c_freq"] = minmax(t["exceed_rate"].fillna(0))
    t["c_level"] = minmax((t["level"] / (who or 1)).fillna(0))
    t["c_peak"] = minmax((t["p98_mean"] / thr).fillna(0))
    tot = w_freq + w_level + w_peak or 1
    t["score"] = (w_freq * t["c_freq"] + w_level * t["c_level"] + w_peak * t["c_peak"]) / tot
    return t.sort_values("score", ascending=False)


def what_if(d: pd.DataFrame, standard: str, cut_traffic: float, cut_other: float) -> dict:
    """SIMULATION: concentrations scaled down by a uniform % (traffic stations vs others). Assumes the reduction
    applies proportionally to every hour; not an observed outcome."""
    scale = pd.Series(np.where(d["influence_en"].astype(str) == "Traffic", 1 - cut_traffic / 100, 1 - cut_other / 100),
                      index=d.index)
    base = add_exceedance(d, standard)
    sim = add_exceedance(d, standard, scale)

    def above(x):
        g = x.groupby(["site_code", "pollutant", "year"], observed=True)["units"].sum().reset_index()
        g["allowed"] = [rule(standard, p)["allowed"] for p in g["pollutant"]]
        return int(g.loc[g["units"] > g["allowed"], "site_code"].nunique())

    return {"base_days": int(base["exceed_day"].sum()), "sim_days": int(sim["exceed_day"].sum()),
            "base_above": above(base), "sim_above": above(sim)}
