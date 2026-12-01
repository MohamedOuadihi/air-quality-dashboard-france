# Air Quality in France: Monitoring Pollutant Threshold Exceedances by Station and Territory

A Streamlit business-intelligence dashboard that turns the official hourly air-quality measurements published on
data.gouv.fr into decision-ready indicators: **where, when and at which stations pollution thresholds are exceeded,
how each territory compares with the national benchmark and with last year, and what should be done next.**

BDML3 individual project · Data Visualization, Data Storytelling & Business Intelligence

**Live app: https://air-quality-france-ouadihi.streamlit.app/** (Streamlit Community Cloud) ·
Code: https://github.com/MohamedOuadihi/air-quality-dashboard-france

---

## 1. Problem, audience and questions

| | |
|---|---|
| **Problem** | About 40 000 deaths a year in mainland France are attributable to fine particles (PM2.5) and about 7 000 to NO2 (Santé publique France, 2016-2019). EU law sets limit values that stations must not exceed more than a set number of times a year; the WHO 2021 guidelines are much stricter. |
| **Decision-maker** | A regional air-quality decision-maker (DREAL / prefecture), who triggers pollution-episode procedures and reports compliance, with the regional monitoring association (AASQA) and the regional health agency (ARS). |
| **Decision supported** | Which stations and territories need action first, for which pollutant, and when. |

**Analytical questions (one per dashboard page):**
1. *What is happening?* Exceedances, stations above their annual allowance, episode days, levels vs WHO.
2. *When and where?* Season, day, hour of day; regions and monitoring zones; traffic vs background stations.
3. *Better or worse than what?* Region vs national benchmark; this year vs last year; EU law vs WHO guidance.
4. *Which stations need attention?* Top/bottom N, composite Station Attention Score, drill-down.
5. *What should be done next?* Three findings, two recommendations, a what-if simulation, limitations.

## 2. Data

| | |
|---|---|
| **Dataset** | *Données « temps réel » de mesure des concentrations de polluants atmosphériques réglementés*, LCSQA / Geod'air |
| **Portal** | data.gouv.fr: https://www.data.gouv.fr/datasets/5b98b648634f415309d52a50 |
| **Licence** | Licence Ouverte / Open Licence 2.0 |
| **Raw files** | One CSV per day `FR_E2_YYYY-MM-DD.csv` (~11 MB, ~50 000 validated hourly values), year folders 2021-2026 |
| **Used here** | 2024 and 2025 (two full years, so year-over-year comparisons are possible) |
| **Grain after processing** | one row per station × pollutant × day (`data/processed/aq_daily.parquet`) |

The raw files (~4 GB a year) are **not** stored in the project: `scripts/build_dataset.py` streams them from the official
source and keeps only the aggregated tables (a few MB). The processed files are included so the app runs immediately.

![Executive KPIs page](docs/screenshot_kpis.png)

## 3. Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Rebuild the data from the official source (optional, ~10-60 min depending on the connection):

```bash
python scripts/build_dataset.py --years 2024 2025
# or from daily files already downloaded:
python scripts/build_dataset.py --local-dir path/to/FR_E2_files
```

On machines that block compiled libraries (e.g. Windows Smart App Control), use the standard-library version, which
applies exactly the same rules (checked row by row against `build_dataset.py`), then convert on any machine with pandas:

```bash
python scripts/fetch_lite.py --years 2024 2025     # -> data/processed_lite/*.csv.gz (used for the data shipped here)
python scripts/convert_lite.py                      # -> data/processed/*.parquet
```

Run the tests: `python -m pytest -q`

## 4. Project structure

```
app.py                     entry point: page config, navigation, global sidebar filters
views/                     one file per step of the story
  p1_hook.py               1 · Hook & context (problem, audience, questions, data)
  p2_kpis.py               2 · Executive KPIs (6 KPI cards with YoY deltas, monthly comparison, all-pollutant table)
  p3_analysis.py           3 · When & where (daily band, seasonality heatmap, hour profile, map, zone drill-down, station types)
  p4_benchmark.py          4 · Benchmarks (regions vs national, YoY dumbbell, EU vs WHO compliance gap)
  p5_ranking.py            5 · Station ranking (weighted scorecard, Top/Bottom N, interactive table, drill-down, CSV export)
  p6_decisions.py          6 · Insights & decisions (3 findings, 2 recommendations, what-if, evidence vs assumptions, limitations)
  p7_quality.py            Reference · data quality, pipeline, KPI dictionary, thresholds, exports
src/
  config.py                paths, thresholds with legal sources, region mapping, colours
  data.py                  cached loading, enrichment, filters
  kpis.py                  all KPI logic (pure pandas, unit-tested)
  charts.py
