"""Dependency-free version of build_dataset.py (Python standard library only).

Same cleaning and aggregation rules as scripts/build_dataset.py, written without pandas/numpy so it runs on machines
where compiled libraries are blocked (e.g. Windows Smart App Control). It writes CSV files; then run
`python scripts/convert_lite.py` (needs pandas + pyarrow) to produce the parquet files read by the app.

Usage: python scripts/fetch_lite.py --years 2024 2025
       python scripts/fetch_lite.py --local-dir path/to/FR_E2_files
Output: data/processed_lite/aq_daily.csv.gz, aq_hourly_profile.csv.gz, stations.csv, build_report.json
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402  (config.py only uses the standard library)

OUT = C.DATA_DIR / "processed_lite"
POL = set(C.POLLUTANTS)


def fetch(url: str, retries: int = 3) -> bytes | None:
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def find_base_url(probe: date) -> str:
    for base in C.SOURCE_BASE_URLS:
        url = f"{base}/{C.FILE_PATTERN.format(year=probe.year, date=probe.isoformat())}"
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-200"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status in (200, 206) and b"Date de d" in r.read():
                    print(f"Source found: {base}", flush=True)
                    return base
        except Exception:
            continue
    sys.exit("No source URL answered. Open the dataset page, click 'Telecharger', copy the address that ends in "
             "/temps-reel and pass it with --base-url \"<address>\".")


def aggregate_day(text: str, day: date):
    rows = csv.DictReader(io.StringIO(text), delimiter=";")
    q = {"date": day.isoformat(), "rows_total": 0, "rows_kept_pollutants": 0, "rows_invalid": 0,
         "rows_negative_clipped": 0, "rows_duplicate_hours": 0}
    hourly: dict[tuple, list] = {}
    meta: dict[tuple, tuple] = {}
    for r in rows:
        q["rows_total"] += 1
        pol = r["Polluant"]
        if pol not in POL:
            continue
        q["rows_kept_pollutants"] += 1
        try:
            val = float(r["valeur"])
            validity = float(r["validité"])
            hour = int(r["Date de début"][11:13])
        except (ValueError, TypeError):
            q["rows_invalid"] += 1
            continue
        if validity <= 0:
            q["rows_invalid"] += 1
            continue
        if val < 0:
            q["rows_negative_clipped"] += 1
            val = 0.0
        key = (r["code site"], pol, hour)
        if key in hourly:
            q["rows_duplicate_hours"] += 1
            hourly[key].append(val)
        else:
            hourly[key] = [val]
        mk = (r["code site"], pol)
        desc = (r["type d'évaluation"], r["nom site"], r["Organisme"], r["code zas"], r["Zas"],
                r["type d'implantation"], r["type d'influence"])
        if mk not in meta or desc[0] < meta[mk][0]:
            meta[mk] = desc

    series: dict[tuple, list] = {}
    for (site, pol, hour), vals in hourly.items():
        series.setdefault((site, pol), [None] * 24)[hour] = sum(vals) / len(vals)

    daily, prof = [], []
    for (site, pol), h in sorted(series.items()):
        vals = [v for v in h if v is not None]
        win = []
        for end in range(24):  # 8-h running mean, >= 6 valid hours (same as pandas rolling(8, min_periods=6))
            w = [v for v in h[max(0, end - 7):end + 1] if v is not None]
            if len(w) >= 6:
                win.append(sum(w) / len(w))
        thr = C.HOURLY_THRESHOLDS[pol]
        cnt = {k: (sum(v > thr[k] for v in vals) if thr[k] is not None else 0) for k in ("info", "alert", "limit")}
        daily.append([day.isoformat(), site, pol, len(vals), round(sum(vals) / len(vals), 2), round(max(vals), 2),
                      round(max(win), 2) if win else "", cnt["info"], cnt["alert"], cnt["limit"]])
        for hr, v in enumerate(h):
            if v is not None:
                prof.append((site, pol, hr, v))
    q["station_pollutant_days"] = len(daily)
    return daily, prof, meta, q


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", nargs="+", type=int, default=[2025])
    ap.add_argument("--local-dir", type=Path)
    ap.add_argument("--base-url")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()

    if a.local_dir:
        files = sorted(a.local_dir.glob("FR_E2_*.csv"))
        jobs = {date.fromisoformat(f.stem.replace("FR_E2_", "")): f for f in files}
        base = str(a.local_dir)
    else:
        d0, d1 = date(min(a.years), 1, 1), min(date(max(a.years), 12, 31), date.today() - timedelta(days=1))
        days = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1) if (d0 + timedelta(days=i)).year in a.years]
        base = a.base_url or find_base_url(days[0])
        jobs = {d: f"{base}/{C.FILE_PATTERN.format(year=d.year, date=d.isoformat())}" for d in days}
    print(f"{len(jobs)} daily files to process with {a.workers} workers", flush=True)

    def work(day):
        src = jobs[day]
        raw = src.read_bytes() if isinstance(src, Path) else fetch(src)
        return day, (None if raw is None else aggregate_day(raw.decode("utf-8-sig"), day))

    OUT.mkdir(parents=True, exist_ok=True)
    profile: dict[tuple, list] = {}
    metas: dict[tuple, tuple] = {}
    quality, missing, n_rows = [], [], 0
    t0 = time.time()
    with gzip.open(OUT / "aq_daily.csv.gz", "wt", newline="", encoding="utf-8") as fd:
        wd = csv.writer(fd)
        wd.writerow(["date", "site_code", "pollutant", "n_hours", "mean", "max_hour", "max_8h", "h_info", "h_alert", "h_limit"])
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(work, d) for d in jobs]
            for i, fut in enumerate(as_completed(futs), 1):
                day, res = fut.result()
                if res is None:
                    missing.append(day.isoformat())
                else:
                    daily, prof, meta, q = res
                    wd.writerows(daily)
                    n_rows += len(daily)
                    for site, pol, hr, v in prof:
                        acc = profile.setdefault((site, pol, day.year, day.month, hr), [0.0, 0])
                        acc[0] += v
                        acc[1] += 1
                    for k, v in meta.items():
                        if k not in metas or day.isoformat() >= metas[k][0]:
                            metas[k] = (day.isoformat(),) + v
                    quality.append(q)
                if i % 10 == 0 or i == len(jobs):
                    el = time.time() - t0
                    print(f"  {i}/{len(jobs)} files  ({el / 60:.1f} min elapsed, ~{el / i * (len(jobs) - i) / 60:.0f} min left)",
                          flush=True)

    with gzip.open(OUT / "aq_hourly_profile.csv.gz", "wt", newline="", encoding="utf-8") as fp:
        w = csv.writer(fp)
        w.writerow(["site_code", "pollutant", "year", "month", "hour", "sum", "count"])
        for k, (s, c) in sorted(profile.items()):
            w.writerow(list(k) + [round(s, 3), c])
    with open(OUT / "stations.csv", "w", newline="", encoding="utf-8") as fs:
        w = csv.writer(fs)
        w.writerow(["site_code", "pollutant", "site_name", "aasqa", "zas_code", "zas", "setting", "influence", "evaluation", "last_seen"])
        for (site, pol), (seen, ev, name, org, zc, z, sett, infl) in sorted(metas.items()):
            w.writerow([site, pol, name, org, zc, z, sett, infl, ev, seen])
    quality.sort(key=lambda x: x["date"])
    report = {"source_page": C.DATASET_PAGE, "source_url": base, "built_at": datetime.now().isoformat(timespec="seconds"),
              "period": [min(jobs).isoformat(), max(jobs).isoformat()], "files_expected": len(jobs),
              "files_read": len(quality), "files_missing": sorted(missing),
              "totals": {k: sum(x[k] for x in quality) for k in quality[0] if k != "date"} if quality else {},
              "per_day": quality, "builder": "fetch_lite.py"}
    (OUT / "build_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Done in {(time.time() - t0) / 60:.1f} min -> {OUT} ({n_rows:,} rows, {len(missing)} missing files)")
    print("TERMINE : zippe le dossier data\\processed_lite et envoie-le.")


if __name__ == "__main__":
    main()
