"""Unit tests for the cleaning step and KPI rules. Run: python -m pytest -q"""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_dataset import aggregate_day  # noqa: E402
from src import kpis as K  # noqa: E402
from src.data import pretty_zone  # noqa: E402

EU, WHO = "EU / French regulation", "WHO 2021 guidelines"
HEADER = ("Date de début;Date de fin;Organisme;code zas;Zas;code site;nom site;type d'implantation;Polluant;"
          "type d'influence;discriminant;Réglementaire;type d'évaluation;procédure de mesure;type de valeur;valeur;"
          "valeur brute;unité de mesure;taux de saisie;couverture temporelle;couverture de données;code qualité;validité")


def raw_line(h, site, pol, val, validity=1, disc="1"):
    return (f"2025/01/15 {h:02d}:00:00;2025/01/15 {h + 1:02d}:00:00;AIRPARIF;FR11ZAG01;ZAG PARIS;{site};Test;Urbaine;{pol};"
            f"Trafic;{disc};Oui;mesures fixes;x;moyenne horaire validée;{val};{val};µg-m3;;;;A;{validity}")


def test_aggregate_day_cleaning(tmp_path):
    lines = [HEADER]
    lines += [raw_line(h, "S1", "NO2", 250 if h == 8 else 20) for h in range(24)]      # one hour above 200
    lines += [raw_line(8, "S1", "NO2", 250, disc="0")]                                  # duplicate analyser
    lines += [raw_line(h, "S1", "PM10", "" if h < 10 else 60, validity=-1 if h < 10 else 1) for h in range(24)]
    lines += [raw_line(h, "S1", "NO", 5) for h in range(24)]                            # dropped pollutant
    f = tmp_path / "FR_E2_2025-01-15.csv"
    f.write_text("﻿" + "\n".join(lines), encoding="utf-8")
    daily, prof, meta, q = aggregate_day(f, date(2025, 1, 15))
    no2 = daily[daily["pollutant"] == "NO2"].iloc[0]
    pm = daily[daily["pollutant"] == "PM10"].iloc[0]
    assert q["rows_duplicate_hours"] == 1 and q["rows_invalid"] == 10
    assert no2["n_hours"] == 24 and no2["h_limit"] == 1 and no2["max_hour"] == 250
    assert pm["n_hours"] == 14 and pm["mean"] == pytest.approx(60)
    assert "NO" not in set(daily["pollutant"])


def frame(pol, means, n_hours=24, max_hour=None, h_limit=0, influence="Background"):
    n = len(means)
    return pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=n), "site_code": "S1", "pollutant": pol, "n_hours": n_hours,
        "mean": means, "max_hour": max_hour if max_hour is not None else np.array(means) * 1.5,
        "max_8h": np.array(means) * 1.2, "h_info": 0, "h_alert": 0, "h_limit": h_limit, "year": 2025,
        "valid_day": np.array([n_hours] * n if np.isscalar(n_hours) else n_hours) >= 18, "influence_en": influence})


def test_pm10_daily_rule_and_allowance():
    d = frame("PM10", [55] * 36 + [10] * 10)
    t = K.station_years(d, EU)
    assert t["units"].iloc[0] == 36 and bool(t["above_allowance"].iloc[0])        # 36 > 35 days allowed
    assert not bool(K.station_years(frame("PM10", [55] * 35), EU)["above_allowance"].iloc[0])


def test_incomplete_days_do_not_count():
    d = frame("PM10", [80] * 5, n_hours=12)
    assert K.add_exceedance(d, EU)["units"].sum() == 0


def test_no2_counts_hours_under_eu_and_days_under_who():
    d = frame("NO2", [30, 30], max_hour=[250, 150], h_limit=[3, 0])
    assert K.add_exceedance(d, EU)["units"].tolist() == [3, 0]                     # hours above 200
    assert K.add_exceedance(d, WHO)["units"].tolist() == [1, 1]                    # daily mean 30 > 25


def test_what_if_full_cut_removes_everything():
    d = frame("PM10", [70] * 40, influence="Traffic")
    w = K.what_if(d, EU, 100, 100)
    assert w["base_days"] == 40 and w["sim_days"] == 0 and w["sim_above"] == 0


def test_score_is_bounded():
    t = pd.DataFrame({"exceed_rate": [0, 5, 10], "level": [5, 10, 20], "p98_mean": [20, 40, 80]})
    s = K.attention_score(t, "PM10", EU, 1, 1, 1)
    assert s["score"].between(0, 100).all() and s["score"].max() == pytest.approx(100)


def test_pretty_zone():
    assert pretty_zone("VALLEE-DE-L-ARVE") == "Vallee de l'Arve"
    assert pretty_zone("NANTES-SAINT-NAZAIRE") == "Nantes-Saint-Nazaire"
