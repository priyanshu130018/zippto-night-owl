"""Shared paths, constants, and business definitions for Zippto Night Owl Analytics."""

from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CLEANED_DIR = DATA_DIR / "cleaned"
WAREHOUSE_DIR = DATA_DIR / "warehouse"
DB_PATH = WAREHOUSE_DIR / "zippto_night_owl.duckdb"

SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"

EXPECTED_RAW_FILES = [
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_sheet.json",
    "cost_rider_by_hour.csv",
    "questions.md",
    "README.md",
]

# Business definitions (from questions.md & cost_sheet.json)
IST_TZ = ZoneInfo("Asia/Kolkata")
UTC_TZ = ZoneInfo("UTC")
LAUNCH_TIMESTAMP_IST = "2026-09-28 00:00:00"
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 4  # exclusive: hours 0, 1, 2, 3

# Canonical city spelling map (extended dynamically in audit reporting if unseen variants occur)
CITY_CANONICAL_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "bengalore": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "mum": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "ggn": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "hyderbad": "Hyderabad",
}


def ensure_dirs() -> None:
    """Create generated output directories if missing."""
    for path in [
        CLEANED_DIR,
        WAREHOUSE_DIR,
        SQL_DIR,
        REPORTS_DIR / "exploration",
        REPORTS_DIR / "cleaning",
        REPORTS_DIR / "economics",
        REPORTS_DIR / "questions",
        REPORTS_DIR / "experiment",
        REPORTS_DIR / "behavior",
        REPORTS_DIR / "forecast",
        REPORTS_DIR / "final",
    ]:
        path.mkdir(parents=True, exist_ok=True)
