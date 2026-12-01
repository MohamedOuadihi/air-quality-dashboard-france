"""Build the analysis dataset from the official LCSQA hourly files (data.gouv.fr).

Source : "Données « temps réel » de mesure des concentrations de polluants atmosphériques réglementés"
         https://www.data.gouv.fr/datasets/5b98b648634f415309d52a50  (Licence Ouverte 2.0)
Input  : one CSV per day, FR_E2_YYYY-MM-DD.csv (~11 MB, ~50,000 hourly measurements)
Output : data/processed/aq_daily.parquet         one row per station x pollutant x day
         data/processed/aq_hourly_profile.parquet mean by station x pollutant x month x hour-of-day
         data/processed/stations.csv              station x pollutant dimension table
         data/processed/build_report.json         data-quality log (files, invalid, duplicates, ...)

Usage  : python scripts/build_dataset.py --years 2024 2025            (download, ~4 GB per year, streamed)
         python scripts/build_dataset.py --local-dir path/to/csv_files (files already downloaded)

Each daily file is downloaded, aggregated in memory and discarded: nothing large is written to disk.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402

COLS = {
    "Date de début": "start",
    "Organisme": "aasqa",
    "code zas": "zas_code",
    "Zas": "zas",
    "code site": "site_code",
    "nom site": "site_name",
    "type d'implantation": "setting",
    "Polluant": "pollutant",
    "type d'influence": "influence",
    "type d'évaluation": "evaluation",
    "valeur": "value",
    "validité": "validity",
}


# ----------------------------------------------------------------------------------------------
# Download
# ----------------------------------------------------------------------------------------------
def fetch(url: str, retries: int = 3) -> bytes | None:
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:  # network hiccup: retry with backoff
            pass
        time.sleep(2 * (attempt + 1))
    return None


def find_base_url(probe_date: date) -> str:
    for base in C.SOURCE_BASE_URLS:
        url = f"{base}/{C.FILE_PATTERN.format(year=probe_date.year, date=probe_date.isoformat())}"
        req = urllib.request.Request(url, headers={"Range": "bytes=0-200"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status in (200, 206) and b"Date de d" in r.read():
                    print(f"Source found: {base}")
                    return base
        except Exception:
            continue
    sys.exit("No source URL answered. Open the dataset page in your browser, click 'Telecharger', go into a year "
             "folder, copy the address of the page WITHOUT the year (ending in /temps-reel) and pass it with "
             "--base-url \"<address>\".")


# ----------------------------------------------------------------------------------------------
# Aggregation of one daily file
# ----------------------------------------------------------------------------------------------
def aggregate_day(raw: bytes | str | Path, day: date) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    src = io.BytesIO(raw) if isinstance(raw, bytes) else raw
    df = pd.read_csv(src, sep=";", encoding="utf-8-sig", usecols=list(COLS), dtype=str).rename(columns=COLS)
    q = {"date": day.isoformat(), "rows_total": len(df)}

    df = df[df["pollutant"].isin(C.POLLUTANTS)].copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["validity"] = pd.to_numeric(df["validity"], errors="coerce")
    df["hour"] = pd.to_datetime(df["start"], format="%Y/%m/%d %H:%M:%S", errors="coerce").dt.hour
    q["rows_kept_pollutants"] = len(df)

    invalid = (df["validity"] <= 0) | df["value"].isna() | df["hour"].isna()
    q["rows_invalid"] = int(invalid.sum())
    df = df[~invalid]
    q["rows_negative_clipped"] = int((df["value"] < 0).sum())
    df["value"] = df["value"].clip(lower=0)  # small negatives = instrument noise around zero

    # several analysers can report the same station x pollutant x hour: average them
    key = ["site_code", "pollutant", "hour"]
    q["rows_duplicate_hours"] = int(df.duplicated(key).sum())

    meta = (df.sort_values("evaluation")
              .groupby(["site_code", "pollutant"], as_index=False)
              .agg(site_name=("site_name", "first"), aasqa=("aasqa", "first"), zas_code=("zas_code", "first"),
                   zas=("zas", "first"), setting=("setting", "first"), influence=("influence", "first"),
                   evaluation=("evaluation", "first")))
    meta["date"] = day.isoformat()

    hourly = df.groupby(key)["value"].mean()
    wide = hourly.unstack("hour").reindex(columns=range(24))  # rows = station x pollutant, cols = hours
    pol = wide.index.get_level_values("pollutant")

    out = pd.DataFrame(index=wide.index)
    out["n_hours"] = wide.notna().sum(axis=1)
    out["mean"] = wide.mean(axis=1)
    out["max_hour"] = wide.max(axis=1)
    # max daily 8-hour running mean (windows inside the day, >= 6 valid hours per window)
    out["max_8h"] = wide.T.rolling(8, min_periods=6).mean().T.max(axis=1)
    for name in ("info", "alert", "limit"):
        thr = np.array([C.HOURLY_THRESHOLDS[p][name] or np.inf for p in pol], dtype=float)
        out[f"h_{name}"] = (wide.values > thr[:, None]).sum(axis=1)
    out = out.reset_index()
    out.insert(0, "date", pd.Timestamp(day))

    prof = hourly.reset_index()
    prof["month"] = day.month
    prof["year"] = day.year
    prof = prof.rename(columns={"value": "sum"})
    prof["count"] = 1
    q["station_pollutant_days"] = len(out)
    return out, prof, meta, q


# ----------------------------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", nargs="+", type=int, default=[2025])
    ap.add_argument("--start", help="first day YYYY-MM-DD (overrides --years)")
    ap.add_argument("--end", help="last day YYYY-MM-DD (overrides --years)")
    ap.add_argument("--local-dir", type=Path, help="read FR_E2_*.csv already on disk instead of downloading")
    ap.add_argument("--base-url", help="override the source URL (folder that contains the year folders)")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    if args.local_dir:
        files = sorted(args.local_dir.glob("FR_E2_*.csv"))
        days = [date.fromisoformat(f.stem.replace("FR_E2_", "")) for f in files]
        jobs = dict(zip(days, files))
        base = str(args.local_dir)
    else:
        if args.start and args.end:
            d0, d1 = date.fromisoformat(args.start), date.fromisoformat(args.end)
        else:
            d0, d1 = date(min(args.years), 1, 1), date(max(args.years), 12, 31)
        d1 = min(d1, date.today() - timedelta(days=1))
        days = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]
        days = [d for d in days if args.start or d.year in args.years]
        base = args.base_url or find_base_url(days[0])
        jobs = {d: f"{base}/{C.FILE_PATTERN.format(year=d.year, date=d.isoformat())}" for d in days}
    print(f"Source: {base}\n{len(jobs)} daily files to process with {args.workers} workers")

    def work(day):
        src = jobs[day]
        raw = src if isinstance(src, Path) else fetch(src)
        if raw is None:
            return day, None
        return day, aggregate_day(raw, day)

    daily, profiles, metas, quality, missing = [], [], [], [], []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = [ex.submit(work, d) for d in jobs]
        for i, fut in enumerate(as_completed(futures), 1):
            day, res = fut.result()
            if res is None:
                missing.append(day.isoformat())
            else:
                daily.append(res[0]); profiles.append(res[1]); metas.append(res[2]); quality.append(res[3])
            if i % 10 == 0 or i == len(jobs):
                el = time.time() - t0
                print(f"  {i}/{len(jobs)} files  ({el/60:.1f} min elapsed, ~{el/i*(len(jobs)-i)/60:.0f} min left)", flush=True)
    if not daily:
        sys.exit("No file could be read.")

    C.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    d = pd.concat(daily, ignore_index=True).sort_values(["date", "site_code", "pollutant"])
    for c in ("site_code", "pollutant"):
        d[c] = d[c].astype("category")
    for c in ("n_hours", "h_info", "h_alert", "h_limit"):
        d[c] = d[c].astype("int16")
    for c in ("mean", "max_hour", "max_8h"):
        d[c] = d[c].astype("float32").round(2)
    d.to_parquet(C.DAILY_FILE, index=False)

    p = pd.concat(profiles, ignore_index=True)
    p = p.groupby(["site_code", "pollutant", "year", "month", "hour"], as_index=False)[["sum", "count"]].sum()
    p["hour"] = p["hour"].astype("int8")
    p.to_parquet(C.PROCESSED_DIR / "aq_hourly_profile.parquet", index=False)

    m = pd.concat(metas, ignore_index=True)
    m = m.sort_values("date").groupby(["site_code", "pollutant"], as_index=False).last()  # latest description
    m = m.rename(columns={"date": "last_seen"})
    m.to_csv(C.STATIONS_FILE, index=False, encoding="utf-8")

    qd = pd.DataFrame(quality).sort_values("date")
    report = {
        "source_page": C.DATASET_PAGE, "source_url": base, "built_at": pd.Timestamp.now().isoformat(timespec="seconds"),
        "period": [min(jobs).isoformat(), max(jobs).isoformat()],
        "files_expected": len(jobs), "files_read": len(qd), "files_missing": sorted(missing),
        "totals": {k: int(qd[k].sum()) for k in qd.columns if k != "date"},
        "per_day": qd.to_dict(orient="records"),
    }
    C.REPORT_FILE.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Done in {(time.time()-t0)/60:.1f} min -> {C.DAILY_FILE} ({len(d):,} rows), "
          f"{len(m):,} station x pollutant series, {len(missing)} missing files")


if __name__ == "__main__":
    main()
