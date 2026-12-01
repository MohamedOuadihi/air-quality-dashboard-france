"""Convert the CSV output of scripts/fetch_lite.py into the parquet files read by the app (data/processed/)."""
import shutil
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402

SRC = C.DATA_DIR / "processed_lite"


def main() -> None:
    C.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(SRC / "aq_daily.csv.gz", dtype={"site_code": str, "pollutant": str})
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values(["date", "site_code", "pollutant"]).reset_index(drop=True)
    for c in ("site_code", "pollutant"):
        d[c] = d[c].astype("category")
    for c in ("n_hours", "h_info", "h_alert", "h_limit"):
        d[c] = d[c].astype("int16")
    for c in ("mean", "max_hour", "max_8h"):
        d[c] = d[c].astype("float32").round(2)
    d.to_parquet(C.DAILY_FILE, index=False)
    p = pd.read_csv(SRC / "aq_hourly_profile.csv.gz", dtype={"site_code": str, "pollutant": str})
    p["hour"] = p["hour"].astype("int8")
    p.to_parquet(C.PROFILE_FILE, index=False)
    shutil.copy(SRC / "stations.csv", C.STATIONS_FILE)
    shutil.copy(SRC / "build_report.json", C.REPORT_FILE)
    print(f"{len(d):,} daily rows -> {C.DAILY_FILE}")


if __name__ == "__main__":
    main()
