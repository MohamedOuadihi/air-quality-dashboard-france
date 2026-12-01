"""Shared configuration: paths, pollutants, regulatory thresholds, territorial mappings, colours.

Every threshold is documented with its legal or health source so that KPI definitions are auditable.
"""
import os
from pathlib import Path

# --------------------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PROCESSED_DIR = Path(os.environ.get("AQ_DATA_DIR", DATA_DIR / "processed"))
REFERENCE_DIR = DATA_DIR / "reference"
DAILY_FILE = PROCESSED_DIR / "aq_daily.parquet"
PROFILE_FILE = PROCESSED_DIR / "aq_hourly_profile.parquet"
STATIONS_FILE = PROCESSED_DIR / "stations.csv"
REPORT_FILE = PROCESSED_DIR / "build_report.json"
REGIONS_GEOJSON = REFERENCE_DIR / "regions.geojson"

# --------------------------------------------------------------------------------------
# Source (official LCSQA / Geod'air "real-time" E2 files, published on data.gouv.fr)
# --------------------------------------------------------------------------------------
DATASET_PAGE = "https://www.data.gouv.fr/datasets/5b98b648634f415309d52a50"
SOURCE_BASE_URLS = [  # tried in order by scripts/build_dataset.py
    "https://files.data.gouv.fr/ineris/lcsqa/concentrations-de-polluants-atmospheriques-reglementes/temps-reel",
    "https://files.data.gouv.fr/lcsqa/concentrations-de-polluants-atmospheriques-reglementes/temps-reel",
    "https://object.files.data.gouv.fr/ineris-prod/lcsqa/concentrations-de-polluants-atmospheriques-reglementes/temps-reel",
    "https://object.infra.data.gouv.fr/ineris-prod/lcsqa/concentrations-de-polluants-atmospheriques-reglementes/temps-reel",
]
FILE_PATTERN = "{year}/FR_E2_{date}.csv"  # date = YYYY-MM-DD

# Pollutants kept: the four with health-based EU limits that are actually exceeded in France, plus SO2.
# NO / NOx (no health limit), CO and benzene (very few stations in the hourly feed) are dropped.
POLLUTANTS = ["NO2", "O3", "PM10", "PM2.5", "SO2"]

# Minimum valid hours for a daily statistic to count (EU rule: 75 % of 24 h = 18 h).
MIN_HOURS_DAILY = 18

# --------------------------------------------------------------------------------------
# Thresholds (µg/m³)
#   EU / FR: Directive 2008/50/EC, Décret 2010-1250, arrêté du 7 avril 2016 (episode thresholds)
#   WHO: Global Air Quality Guidelines 2021
# hourly_*: compared with each validated hourly mean (counted at build time)
# --------------------------------------------------------------------------------------
HOURLY_THRESHOLDS = {
    # pollutant: (information/recommendation, alert, EU hourly limit value)
    "NO2": {"info": 200, "alert": 400, "limit": 200},
    "O3": {"info": 180, "alert": 240, "limit": None},
    "SO2": {"info": 300, "alert": 500, "limit": 350},
    "PM10": {"info": None, "alert": None, "limit": None},
    "PM2.5": {"info": None, "alert": None, "limit": None},
}

# Day-level exceedance rules used in the app. "metric" is the daily statistic compared to the value.
DAILY_RULES = {
    "EU / French regulation": {
        "NO2": {"metric": "max_hour", "value": 200, "label": "hourly mean > 200 (limit, max 18 h/yr)", "allowed": 18, "allowed_unit": "hours"},
        "O3": {"metric": "max_8h", "value": 120, "label": "max daily 8-h mean > 120 (target, max 25 d/yr)", "allowed": 25, "allowed_unit": "days"},
        "PM10": {"metric": "mean", "value": 50, "label": "daily mean > 50 (limit, max 35 d/yr)", "allowed": 35, "allowed_unit": "days"},
        "PM2.5": {"metric": "mean", "value": 25, "label": "daily mean > 25 (EU 2030 limit, not yet binding; max 18 d/yr)",
                  "allowed": 18, "allowed_unit": "days", "binding": False},
        "SO2": {"metric": "mean", "value": 125, "label": "daily mean > 125 (limit, max 3 d/yr)", "allowed": 3, "allowed_unit": "days"},
    },
    "WHO 2021 guidelines": {
        "NO2": {"metric": "mean", "value": 25, "label": "daily mean > 25 (WHO 24-h AQG)", "allowed": 4, "allowed_unit": "days"},
        "O3": {"metric": "max_8h", "value": 100, "label": "max daily 8-h mean > 100 (WHO AQG)", "allowed": 4, "allowed_unit": "days"},
        "PM10": {"metric": "mean", "value": 45, "label": "daily mean > 45 (WHO 24-h AQG)", "allowed": 4, "allowed_unit": "days"},
        "PM2.5": {"metric": "mean", "value": 15, "label": "daily mean > 15 (WHO 24-h AQG)", "allowed": 4, "allowed_unit": "days"},
        "SO2": {"metric": "mean", "value": 40, "label": "daily mean > 40 (WHO 24-h AQG)", "allowed": 4, "allowed_unit": "days"},
    },
}
# Annual-mean benchmarks (µg/m³)
ANNUAL_BENCHMARKS = {
    "NO2": {"EU limit": 40, "EU 2030": 20, "WHO": 10},
    "PM10": {"EU limit": 40, "EU 2030": 20, "WHO": 15},
    "PM2.5": {"EU limit": 25, "EU 2030": 10, "WHO": 5},
    "O3": {},
    "SO2": {},
}
# Pollution-episode thresholds (information / alert) applied to the right averaging period
EPISODE_RULES = {
    "NO2": {"metric": "h_info", "label": "hourly > 200"},
    "O3": {"metric": "h_info", "label": "hourly > 180"},
    "SO2": {"metric": "h_info", "label": "hourly > 300"},
    "PM10": {"metric": "mean", "value": 50, "label": "daily mean > 50"},
}

# --------------------------------------------------------------------------------------
# Territories: monitoring body (AASQA) -> region (INSEE region code used by the GeoJSON)
# --------------------------------------------------------------------------------------
AASQA_REGION = {
    "AIRPARIF": ("11", "Île-de-France"),
    "LIG'AIR": ("24", "Centre-Val de Loire"),
    "ATMO BOURGOGNE-FRANCHE-COMTE": ("27", "Bourgogne-Franche-Comté"),
    "ATMO NORMANDIE": ("28", "Normandie"),
    "ATMO HAUTS DE FRANCE": ("32", "Hauts-de-France"),
    "ATMO GRAND EST": ("44", "Grand Est"),
    "AIR PAYS DE LA LOIRE": ("52", "Pays de la Loire"),
    "AIR BREIZH": ("53", "Bretagne"),
    "ATMO NOUVELLE-AQUITAINE": ("75", "Nouvelle-Aquitaine"),
    "ATMO OCCITANIE": ("76", "Occitanie"),
    "ATMO AUVERGNE-RHÔNE-ALPES": ("84", "Auvergne-Rhône-Alpes"),
    "ATMO SUD": ("93", "Provence-Alpes-Côte d'Azur"),
    "QUALITAIR CORSE": ("94", "Corse"),
    "GWAD'AIR": ("01", "Guadeloupe"),
    "MADININAIR": ("02", "Martinique"),
    "ATMO GUYANE": ("03", "Guyane"),
    "ATMO REUNION": ("04", "La Réunion"),
    "HAWA MAYOTTE": ("06", "Mayotte"),
}
# Fallback when a monitoring body is unknown: regional zone name ("ZR <REGION>") found in the ZAS column
OVERSEAS_CODES = {"01", "02", "03", "04", "06"}

# Zone types (ZAS = "zone administrative de surveillance")
ZAS_TYPES = {"ZAG": "Large agglomeration (>250k)", "ZAR": "At-risk zone", "ZR": "Rest of region"}

# English labels for categorical fields
INFLUENCE_EN = {"Fond": "Background", "Trafic": "Traffic", "Industrielle": "Industrial"}
SETTING_EN = {
    "Urbaine": "Urban", "Périurbaine": "Suburban", "Rurale près des villes": "Rural near city",
    "Rurale régionale": "Rural regional", "Rurale nationale": "Rural national",
}

# --------------------------------------------------------------------------------------
# Visual identity (one categorical order, never cycled)
# --------------------------------------------------------------------------------------
POLLUTANT_COLORS = {"NO2": "#257DE0", "O3": "#F47230", "PM10": "#00A383", "PM2.5": "#8E5BD0", "SO2": "#8A8F98"}
INFLUENCE_COLORS = {"Traffic": "#E0475B", "Background": "#257DE0", "Industrial": "#8A8F98"}
SEQ_SCALE = ["#EEF4FB", "#B6D5F8", "#6AABF1", "#257DE0", "#0F4A96"]
ALERT_SCALE = ["#FFF4EC", "#FBC9A6", "#F7965C", "#E0602B", "#A8380F"]
GOOD, WARN, BAD = "#2E9E6A", "#E39B17", "#D64545"
