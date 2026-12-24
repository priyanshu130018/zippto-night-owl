"""Automated unit and integration tests for Phase 3 data cleaning."""

import pandas as pd
import pytest

from src.clean import clean_orders_dataframe, normalize_city, parse_timestamps_to_ist
from src.config import CLEANED_DIR, REPORTS_DIR


def _sample_raw_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # Original app order (IST)
            {
                "order_id": "O1",
                "customer_id": "C1",
                "store_id": "SBEN00",
                "rider_id": "RBEN000",
                "city": "Bengaluru",
                "created_at": "2026-09-28 00:30:00",
                "source_system": "app",
                "status": "DELIVERED",
                "gmv": 500.0,
                "discount": 50.0,
                "delivery_fee": 0.0,
                "promo_code": "NIGHT15",
                "promised_minutes": 15,
                "delivered_minutes": 12.0,
                "is_test": False,
            },
            # Semantic duplicate from legacy_pos in UTC (19:00:00Z == 00:30:00 IST next day) + messy city
            {
                "order_id": "O1",
                "customer_id": "C1",
                "store_id": "SBEN00",
                "rider_id": "RBEN000",
                "city": "bengaluru ",
                "created_at": "2026-09-27T19:00:00Z",
                "source_system": "legacy_pos",
                "status": "DELIVERED",
                "gmv": 500.0,
                "discount": 50.0,
                "delivery_fee": 0.0,
                "promo_code": "NIGHT15",
                "promised_minutes": 15,
                "delivered_minutes": 12.0,
                "is_test": False,
            },
            # Exact duplicate of O1
            {
                "order_id": "O1",
                "customer_id": "C1",
                "store_id": "SBEN00",
                "rider_id": "RBEN000",
                "city": "Bengaluru",
                "created_at": "2026-09-28 00:30:00",
                "source_system": "app",
                "status": "DELIVERED",
                "gmv": 500.0,
                "discount": 50.0,
                "delivery_fee": 0.0,
                "promo_code": "NIGHT15",
                "promised_minutes": 15,
                "delivered_minutes": 12.0,
                "is_test": False,
            },
            # Refund linked with -R suffix
            {
                "order_id": "O1-R",
                "customer_id": "C1",
                "store_id": "SBEN00",
                "rider_id": "RBEN000",
                "city": "BLR",
                "created_at": "2026-09-28 01:00:00",
                "source_system": "app",
                "status": "REFUNDED",
                "gmv": -500.0,
                "discount": 0.0,
                "delivery_fee": 0.0,
                "promo_code": None,
                "promised_minutes": 15,
                "delivered_minutes": None,
                "is_test": False,
            },
            # Test order
            {
                "order_id": "OTEST",
                "customer_id": "CTEST",
                "store_id": "SMUM00",
                "rider_id": "RMUM000",
                "city": "Bombay",
                "created_at": "2026-09-28 02:00:00",
                "source_system": "app",
                "status": "DELIVERED",
                "gmv": 100.0,
                "discount": 0.0,
                "delivery_fee": 15.0,
                "promo_code": None,
                "promised_minutes": 15,
                "delivered_minutes": 10.0,
                "is_test": True,
            },
            # Cancelled order
            {
                "order_id": "OCANC",
                "customer_id": "C2",
                "store_id": "SGUR00",
                "rider_id": "RGUR000",
                "city": "Gurgaon",
                "created_at": "2026-09-27T18:29:59Z",  # 23:59:59 IST -> pre-launch, day
                "source_system": "legacy_pos",
                "status": "CANCELLED",
                "gmv": 300.0,
                "discount": 0.0,
                "delivery_fee": 15.0,
                "promo_code": None,
                "promised_minutes": 10,
                "delivered_minutes": None,
                "is_test": False,
            },
        ]
    )


def test_normalize_city_handles_variants_and_rejects_unknown():
    s = pd.Series(["bengaluru ", "BLR", "Bangalore", "Bombay", "mumbai", "Gurgaon", "Hyd", "hyderabad "])
    out = normalize_city(s).tolist()
    assert out == [
        "Bengaluru",
        "Bengaluru",
        "Bengaluru",
        "Mumbai",
        "Mumbai",
        "Gurugram",
        "Hyderabad",
        "Hyderabad",
    ]
    with pytest.raises(ValueError, match="Unmapped city"):
        normalize_city(pd.Series(["Gotham"]))


def test_parse_timestamps_to_ist_boundary():
    ts = pd.Series(["2026-09-27T18:30:00Z", "2026-09-27T18:29:59Z", "2026-09-28 00:00:00"])
    src = pd.Series(["legacy_pos", "legacy_pos", "app"])
    ist, is_utc = parse_timestamps_to_ist(ts, src)
    assert ist.iloc[0] == pd.Timestamp("2026-09-28 00:00:00")
    assert ist.iloc[1] == pd.Timestamp("2026-09-27 23:59:59")
    assert ist.iloc[2] == pd.Timestamp("2026-09-28 00:00:00")
    assert is_utc.tolist() == [True, True, False]


def test_clean_orders_dataframe_unit_rules():
    tables, audit = clean_orders_dataframe(_sample_raw_df())
    assert audit["summary"]["raw_rows"] == 6
    assert audit["summary"]["exact_raw_duplicates"] == 1
    assert audit["summary"]["total_duplicates_removed"] == 2
    assert audit["summary"]["unique_test_rows_removed"] == 1
    assert audit["summary"]["delivered_orders"] == 1
    assert audit["summary"]["cancelled_orders"] == 1
    assert audit["summary"]["valid_linked_refunds"] == 1

    deliv = tables["delivered_orders"]
    assert deliv.iloc[0]["order_id"] == "O1"
    assert deliv.iloc[0]["city"] == "Bengaluru"
    assert bool(deliv.iloc[0]["is_night"]) is True
    assert bool(deliv.iloc[0]["is_post_launch"]) is True
    assert bool(deliv.iloc[0]["is_refunded"]) is True
    assert deliv.iloc[0]["net_gmv"] == 0.0

    canc = tables["cancelled_orders"]
    assert canc.iloc[0]["city"] == "Gurugram"
    assert bool(canc.iloc[0]["is_night"]) is False
    assert bool(canc.iloc[0]["is_post_launch"]) is False


def test_real_dataset_cleaning_outputs():
    deliv_path = CLEANED_DIR / "delivered_orders.parquet"
    if not deliv_path.exists():
        pytest.skip("Run `python -m src.clean` first")
    import json

    audit = json.loads((REPORTS_DIR / "cleaning" / "cleaning_audit.json").read_text(encoding="utf-8"))
    s = audit["summary"]
    assert s["raw_rows"] == 340249
    assert s["exact_raw_duplicates"] == 1133
    assert s["additional_duplicates_after_normalization"] == 2569
    assert s["total_duplicates_removed"] == 3702
    assert s["raw_test_rows"] == 917
    assert s["unique_test_rows_removed"] == 900
    assert s["delivered_orders"] == 316981
    assert s["cancelled_orders"] == 8661
    assert s["valid_linked_refunds"] == 10005
    assert s["unmatched_refunds"] == 0
    assert s["raw_utc_rows"] == 102224
    assert s["night_class_changed_by_tz"] == 17710
    assert s["launch_class_changed_by_tz"] == 201
