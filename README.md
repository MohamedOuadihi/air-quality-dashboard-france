# Air Quality in France: Monitoring Pollutant Threshold Exceedances by Station and Territory

A Streamlit business-intelligence dashboard that turns the official hourly air-quality measurements published on
data.gouv.fr into decision-ready indicators: **where, when and at which stations pollution thresholds are exceeded,
how each territory compares with the national benchmark and with last year, and what should be done next.**

BDML3 individual project · Data Visualization, Data Storytelling & Business Intelligence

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
  charts.py                Plotly figure builders (one visual language)
  ui.py                    sidebar filters, KPI cards, callouts
scripts/build_dataset.py   ingestion + cleaning + aggregation + quality log (pandas)
scripts/fetch_lite.py      same pipeline, Python standard library only; convert_lite.py turns its CSV into parquet
data/processed/            aq_daily.parquet, aq_hourly_profile.parquet, stations.csv, build_report.json
data/reference/            regions.geojson (French regions, github.com/gregoiredavid/france-geojson)
tests/test_kpis.py         cleaning and KPI unit tests
```

## 5. Data preparation and quality

| Step | What is done | Why |
|---|---|---|
| Select | keep NO2, O3, PM10, PM2.5, SO2 | pollutants with health limit values; NO/NOx (no health limit), CO and benzene (very few hourly sites) dropped |
| Validate | drop hourly values with validity ≤ 0 or empty | flagged invalid by the network (failure, calibration, maintenance) |
| Clean | clip small negative values to 0 | instrument noise around zero; no effect on threshold counts |
| De-duplicate | average two analysers reporting the same station × pollutant × hour | avoids double counting |
| Harmonise | `µg-m3` and `µg/m3` treated as the same unit | two spellings in the source |
| Aggregate | per station × pollutant × day: valid hours, mean, max hourly, max 8-h running mean, hours above info/alert/limit thresholds | EU rules are defined on these statistics |
| Completeness rule | a daily statistic counts only with ≥ 18 valid hours | EU 75 % rule |
| Enrich | monitoring body → region (INSEE code), zone (ZAS) → zone type, labels → English | map, territorial benchmarks |

Every build writes `build_report.json` (files read/missing, rows invalid, clipped, duplicated per day), shown on the
*Data quality & method* page.

## 6. KPIs

| KPI | Definition | Decision use |
|---|---|---|
| Exceedance station-days (hours for NO2 under EU rules) | Σ station-days whose daily metric is above the standard | Frequency of breaches |
| Exceedance rate | exceedance station-days ÷ valid station-days | Comparable across regions and network sizes |
| Stations above annual allowance | stations whose exceedances in a calendar year exceed the allowance | Legal compliance |
| Pollution-episode days | days with ≥ 1 station above the information threshold (O3 180, NO2 200, SO2 300 hourly; PM10 50 daily) | Crisis management |
| Mean level vs WHO | mean over stations of the annual-type metric ÷ WHO guideline | Chronic exposure |
| Data completeness | valid hours ÷ (stations × days × 24) | Trust in the other KPIs |
| Station Attention Score | weighted mean of min-max normalised frequency, level/WHO and P98/threshold (weights set by the user) | Prioritisation |

**Thresholds** (µg/m³). EU/FR: NO2 hourly 200 (max 18 h/yr); O3 max daily 8-h mean 120 (max 25 d/yr); PM10 daily 50
(max 35 d/yr); SO2 daily 125 (max 3 d/yr); PM2.5 daily 25 (EU 2030 limit, max 18 d/yr, **not yet binding**). WHO 2021:
24-h guidelines NO2 25, PM10 45, PM2.5 15, SO2 40, O3 8-h 100 (4 days a year tolerated). Sources: Directive 2008/50/EC,
Décret 2010-1250, arrêté du 7 avril 2016, Directive (EU) 2024/2881, WHO Global Air Quality Guidelines 2021.

**Scorecard weights are a choice, not a truth:** default 4 / 3 / 3 (frequency / chronic level / peaks), adjustable in the app;
each component is min-max normalised across the stations in the current filter, so scores are relative to the selection.

## 7. Key findings and recommendations

Figures for **2025** (all territories, EU/French rules unless stated), as shown on the *Insights & decisions* page.
They are recomputed live from the filters; the numbers below were also checked with an independent pandas calculation.

**① Ozone is the pollutant that breaks EU rules at the most stations, in a few summer weeks and a few regions.**
46 of 299 O3 stations recorded more than 25 days above 120 µg/m³ (8-h mean), against 2 in 2024; exceedance station-days
rose from 1 194 to 4 033 and information-threshold episode days from 7 to 23. 84 % of exceedance days fall in June-August
(worst day: 19 June 2025, 227 stations above the threshold at once). Provence-Alpes-Côte d'Azur runs at 2.0× the national
rate, and with Auvergne-Rhône-Alpes it accounts for 33 of the 46 stations. 99.6 % of exceedances are at background stations.
*Interpretation:* a regional, heat-driven problem, not a roadside one.

**② NO2 is a traffic problem, and the 2030 limit will reveal it.** Traffic stations average 21.8 µg/m³ vs 10.8 µg/m³ at
background stations (2.0×). The hourly limit (200 µg/m³) was exceeded only 3 hours in the whole network, but 56 % of the
97 traffic stations are above the EU 2030 annual limit (20 µg/m³) and 6 % above today's 40 µg/m³ (highest: Paris A1
Saint-Denis, 48.7 µg/m³). Highest roadside zones: Perpignan, Montpellier, Paris.

**③ Fine particles comply with EU law but not with health guidance.** Across 259 PM2.5 stations (median 8.9 µg/m³),
0 % exceed today's annual limit (25), 23 % the 2030 limit (10) and 97 % the WHO guideline (5).

**Anomaly to investigate.** 40 % of PM10 exceedance days are recorded overseas although overseas sites are only 8 % of
the PM10 network (Mayotte, Martinique, Guadeloupe). *Assumption to verify:* Saharan dust, a natural contribution
that local measures cannot reduce.

**Recommendation 1. Prepare ozone episodes regionally, before June.** Focus forecasting, public alerts and anticipatory
precursor (NOx/VOC) measures on Provence-Alpes-Côte d'Azur, Auvergne-Rhône-Alpes and Occitanie for June-August.
KPI to track: stations above the annual allowance and episode days, year on year.

**Recommendation 2. Target roadside NO2 hotspots against the 2030 limit.** Low-emission zones, fleet renewal and traffic
rules in Perpignan, Montpellier and Paris, using the Station ranking to choose the sites to follow.
KPI to track: share of traffic stations above 20 µg/m³ annual mean (56 % in 2025).

*What-if (simulation, not an observation):* a uniform 15 % cut in ozone at background stations would bring the number of
stations above the target from 46 to 0 in 2025, a sign that many stations sit just above the threshold.

## 8. Assumptions and limitations

- **Real-time (E2) data**: validated hourly values that may still be revised in the final annual dataset (E1); official
  compliance reports can differ slightly.
- **Annual allowances** are compared with the count inside each calendar year of the selection; on a partial year the
  number of stations above allowance is a lower bound.
- **O3 8-hour windows** are computed within each day (not carried over midnight): slight underestimate of peaks.
- **Uneven coverage**: urban areas are over-represented and some regions have few PM2.5 / SO2 sites; regions with fewer
  than 3 stations are shown but not benchmarked. The KPIs describe monitoring sites, not population exposure.
- **Weather** drives much of the year-to-year variation; two years do not make a trend.
- **What-if** results are simulations (uniform proportional cut of concentrations), not observed outcomes.

## 9. Engineering notes

- `st.cache_data` on every load (parquet + station table + quality log) and on the findings computation.
- Columnar parquet with categorical columns; pages filter in memory (< 0.5 s per view on ~900 000 rows).
- All KPI logic is in `src/kpis.py`, separate from the UI, and covered by `tests/test_kpis.py`.
- Global filters live in the sidebar (`src/ui.py`) and are shared by every page through `st.session_state`.
