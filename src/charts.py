"""Plotly figure builders sharing one visual language: recessive grid, one colour per pollutant,
threshold lines annotated in text (never colour alone), hover on every mark."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src import config as C

INK, INK2, GRID = "#1E2A3A", "#5B6676", "#ECEFF3"
FONT = dict(family="Inter, Segoe UI, Arial, sans-serif", size=13, color=INK)


def style(fig: go.Figure, height: int = 380, legend: bool = True) -> go.Figure:
    fig.update_layout(
        template="plotly_white", height=height, font=FONT, margin=dict(l=10, r=10, t=40, b=10),
        hoverlabel=dict(bgcolor="white", font_size=12), showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        title_font=dict(size=15, color=INK),
    )
    fig.update_xaxes(showgrid=False, linecolor="#C9CFD8", title_font=dict(color=INK2))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, title_font=dict(color=INK2))
    return fig


def threshold_line(fig: go.Figure, y: float, text: str, color: str = C.BAD) -> None:
    fig.add_hline(y=y, line=dict(color=color, width=1.5, dash="dash"),
                  annotation=dict(text=text, font=dict(color=color, size=12), xanchor="left", x=0, yanchor="bottom"))


# ----------------------------------------------------------------------------------------------
def daily_band(dist: pd.DataFrame, pollutant: str, threshold: float | None, thr_label: str, metric_label: str) -> go.Figure:
    col = C.POLLUTANT_COLORS[pollutant]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=dist["date"], y=dist["p90"], line=dict(width=0), hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=dist["date"], y=dist["p10"], fill="tonexty", fillcolor="rgba(37,125,224,0.15)",
                             line=dict(width=0), name="10th–90th percentile of stations",
                             hovertemplate="%{x|%d %b %Y}<br>P10: %{y:.1f} µg/m³<extra></extra>"))
    fig.add_trace(go.Scatter(x=dist["date"], y=dist["median"], line=dict(color=col, width=2), name="Median station",
                             hovertemplate="%{x|%d %b %Y}<br>Median: %{y:.1f} µg/m³<extra></extra>"))
    fig.add_trace(go.Scatter(x=dist["date"], y=dist["max"], line=dict(color=INK2, width=1, dash="dot"), name="Worst station",
                             hovertemplate="%{x|%d %b %Y}<br>Worst station: %{y:.1f} µg/m³<extra></extra>"))
    if threshold:
        threshold_line(fig, threshold, thr_label)
    fig.update_yaxes(title=f"{metric_label} (µg/m³)")
    return style(fig, 400)


def monthly_bars(m: pd.DataFrame, prev: pd.DataFrame | None, pollutant: str) -> go.Figure:
    fig = go.Figure()
    if prev is not None and len(prev):
        fig.add_trace(go.Bar(x=m["date"].dt.strftime("%b"), y=prev["exceed_rate"].values[:len(m)], name="Previous year",
                             marker_color="#C8D3E0", hovertemplate="%{x} (previous year): %{y:.1f} %<extra></extra>"))
    fig.add_trace(go.Bar(x=m["date"].dt.strftime("%b"), y=m["exceed_rate"], name="Selected period",
                         marker_color=C.POLLUTANT_COLORS[pollutant],
                         customdata=m[["exceed_days", "stations"]],
                         hovertemplate="%{x}: %{y:.1f} % of station-days<br>%{customdata[0]} exceedances, "
                                       "%{customdata[1]} stations<extra></extra>"))
    fig.update_layout(barmode="group", bargap=0.25)
    fig.update_yaxes(title="Exceedance rate (% of station-days)")
    return style(fig, 340)


def season_heatmap(t: pd.DataFrame) -> go.Figure:
    """Rows = pollutant, columns = month, value = exceedance rate."""
    fig = px.imshow(t, color_continuous_scale=C.ALERT_SCALE, aspect="auto", text_auto=".1f",
                    labels=dict(color="% station-days"))
    fig.update_traces(hovertemplate="%{y} · %{x}<br>%{z:.1f} % of station-days above standard<extra></extra>")
    fig.update_xaxes(side="top", title=None)
    fig.update_yaxes(title=None)
    return style(fig, 260, legend=False)


def hour_profile(p: pd.DataFrame, pollutant: str) -> go.Figure:
    fig = go.Figure()
    for inf, g in p.groupby("influence_en"):
        fig.add_trace(go.Scatter(x=g["hour"], y=g["value"], name=inf, mode="lines+markers", marker=dict(size=5),
                                 line=dict(color=C.INFLUENCE_COLORS.get(inf, "#888888"), width=2),
                                 hovertemplate=f"{inf} · %{{x}}:00<br>%{{y:.1f}} µg/m³<extra></extra>"))
    fig.update_xaxes(title="Hour of day", dtick=3)
    fig.update_yaxes(title=f"Mean {pollutant} (µg/m³)")
    return style(fig, 340)


def region_map(r: pd.DataFrame, geojson_path, value: str, label: str) -> go.Figure:
    gj = json.loads(open(geojson_path, encoding="utf-8").read())
    fig = px.choropleth(r, geojson=gj, locations="region_code", featureidkey="properties.code", color=value,
                        color_continuous_scale=C.ALERT_SCALE, hover_name="region",
                        hover_data={"region_code": False, "stations": True, value: ":.1f"}, labels={value: label})
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(coloraxis_colorbar=dict(title=label, thickness=12, len=0.7))
    return style(fig, 460, legend=False).update_layout(margin=dict(l=0, r=0, t=10, b=0))


def benchmark_bars(g: pd.DataFrame, key: str, national: float, label_col: str = "exceed_rate") -> go.Figure:
    g = g.sort_values(label_col)
    colors = np.where(g[label_col] > national, C.BAD, "#9AA7B6")
    fig = go.Figure(go.Bar(x=g[label_col], y=g[key].astype(str), orientation="h", marker_color=colors,
                           customdata=g[["stations", "exceed_days"]],
                           hovertemplate="%{y}: %{x:.1f} %<br>%{customdata[0]} stations · %{customdata[1]} exceedance days"
                                         "<extra></extra>"))
    fig.add_vline(x=national, line=dict(color=INK, dash="dash", width=1.5))
    fig.add_annotation(x=national, y=1, yref="paper", yanchor="bottom", xanchor="left", showarrow=False,
                       text=f" Benchmark {national:.1f} %", font=dict(size=12, color=INK))
    fig.update_xaxes(title="% of station-days above standard")
    return style(fig, max(320, 26 * len(g) + 80), legend=False).update_layout(margin=dict(t=30))


def yoy_dumbbell(cur: pd.DataFrame, prev: pd.DataFrame, key: str) -> go.Figure:
    m = cur[[key, "exceed_rate"]].merge(prev[[key, "exceed_rate"]], on=key, suffixes=("", "_prev")).dropna()
    m = m.sort_values("exceed_rate")
    fig = go.Figure()
    for _, r in m.iterrows():
        better = r["exceed_rate"] <= r["exceed_rate_prev"]
        fig.add_trace(go.Scatter(x=[r["exceed_rate_prev"], r["exceed_rate"]], y=[str(r[key])] * 2, mode="lines",
                                 line=dict(color=C.GOOD if better else C.BAD, width=3), showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=m["exceed_rate_prev"], y=m[key].astype(str), mode="markers", name="Previous year",
                             marker=dict(color="#9AA7B6", size=10), hovertemplate="%{y} · previous year: %{x:.1f} %<extra></extra>"))
    fig.add_trace(go.Scatter(x=m["exceed_rate"], y=m[key].astype(str), mode="markers", name="Selected period",
                             marker=dict(color=INK, size=10), hovertemplate="%{y} · selected period: %{x:.1f} %<extra></extra>"))
    fig.update_xaxes(title="% of station-days (green = improved, red = worse)")
    return style(fig, max(320, 26 * len(m) + 90))


def distribution(t: pd.DataFrame, pollutant: str, who: float | None, x: str = "level") -> go.Figure:
    fig = px.box(t, x=x, y="influence_en", points="outliers", color="influence_en",
                 color_discrete_map=C.INFLUENCE_COLORS, hover_name="site_name",
                 labels={x: f"Station level ({pollutant}, µg/m³)", "influence_en": ""})
    if who:
        fig.add_vline(x=who, line=dict(color=C.BAD, dash="dash"), annotation=dict(text=f"WHO {who}", font=dict(color=C.BAD)))
    return style(fig, 300, legend=False)


def score_bars(t: pd.DataFrame) -> go.Figure:
    t = t.sort_values("score")
    fig = go.Figure()
    for comp, name, col in (("c_freq", "Frequency", C.POLLUTANT_COLORS["NO2"]), ("c_level", "Chronic level", C.POLLUTANT_COLORS["PM10"]),
                            ("c_peak", "Peaks", C.POLLUTANT_COLORS["O3"])):
        fig.add_trace(go.Bar(y=t["site_name"].astype(str) + " (" + t["zone"].astype(str) + ")", x=t[f"w_{comp}"], name=name,
                             orientation="h", marker_color=col,
                             hovertemplate=f"{name}: %{{x:.1f}} points<extra></extra>"))
    fig.update_layout(barmode="stack")
    fig.update_xaxes(title="Score (0–100) by component", range=[0, 100])
    return style(fig, max(340, 28 * len(t) + 80))


def station_drill(s: pd.DataFrame, reg: pd.DataFrame, metric: str, threshold: float, thr_label: str, name: str,
                  pollutant: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=reg["date"], y=reg["median"], name="Regional median", line=dict(color="#9AA7B6", width=1.5),
                             hovertemplate="%{x|%d %b %Y}<br>Regional median: %{y:.1f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=s["date"], y=s[metric], name=name, line=dict(color=C.POLLUTANT_COLORS[pollutant], width=2),
                             hovertemplate="%{x|%d %b %Y}<br>" + name + ": %{y:.1f}<extra></extra>"))
    ex = s[s[metric] > threshold]
    fig.add_trace(go.Scatter(x=ex["date"], y=ex[metric], mode="markers", name="Exceedance",
                             marker=dict(color=C.BAD, size=7, line=dict(color="white", width=1)),
                             hovertemplate="%{x|%d %b %Y}<br>Exceedance: %{y:.1f}<extra></extra>"))
    threshold_line(fig, threshold, thr_label)
    fig.update_yaxes(title="µg/m³")
    return style(fig, 360)


def quality_bars(q: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(x=q["date"], y=q["invalid_pct"], marker_color="#9AA7B6",
                           hovertemplate="%{x|%d %b %Y}: %{y:.1f} % invalid hourly values<extra></extra>"))
    fig.update_yaxes(title="% invalid hourly values")
    return style(fig, 260, legend=False)
