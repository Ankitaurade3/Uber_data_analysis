"""
etl_pipeline.py
Automated ETL pipeline for Uber Ads campaign data.
Ingests raw CSVs, validates, transforms, loads to SQLite,
and writes a daily summary report.
"""

import pandas as pd
import numpy as np
import sqlite3
import logging
import os
import json
from datetime import datetime, date

# ── Logging ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
log = logging.getLogger(__name__)

BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR    = os.path.join(BASE_DIR, "data")
DB_PATH     = os.path.join(DATA_DIR, "uber_ads.db")
REPORT_DIR  = os.path.join(BASE_DIR, "data", "reports")
os.makedirs(REPORT_DIR, exist_ok=True)


# ── Step 1: Extract ──────────────────────────────────────────
def extract(filename: str) -> pd.DataFrame:
    path = os.path.join(DATA_DIR, filename)
    log.info(f"Extracting {filename}")
    df = pd.read_csv(path)
    log.info(f"  Loaded {len(df):,} rows, {len(df.columns)} columns")
    return df


# ── Step 2: Validate ─────────────────────────────────────────
def validate(df: pd.DataFrame, required_cols: list, name: str) -> pd.DataFrame:
    log.info(f"Validating {name}")
    issues = []

    # Missing required columns
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns in {name}: {missing}")

    # Null checks
    null_counts = df[required_cols].isnull().sum()
    nulls = null_counts[null_counts > 0]
    if not nulls.empty:
        issues.append(f"Nulls found: {nulls.to_dict()}")
        df = df.dropna(subset=required_cols)
        log.warning(f"  Dropped rows with nulls in required columns")

    # Numeric sanity checks for performance data
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    for col in numeric_cols:
        neg = (df[col] < 0).sum()
        if neg > 0:
            issues.append(f"Negative values in {col}: {neg} rows")
            df = df[df[col] >= 0]

    if issues:
        log.warning(f"  Validation issues: {issues}")
    else:
        log.info(f"  Validation passed")

    return df


# ── Step 3: Transform ────────────────────────────────────────
def transform_performance(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Transforming daily_performance")

    df["date"] = pd.to_datetime(df["date"])
    df["year"]  = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["week"]  = df["date"].dt.isocalendar().week.astype(int)
    df["dow"]   = df["date"].dt.day_name()

    # Recalculate derived metrics cleanly
    df["ctr"]  = (df["clicks"]      / df["impressions"].replace(0, np.nan)).round(4)
    df["cvr"]  = (df["conversions"] / df["clicks"].replace(0, np.nan)).round(4)
    df["cpc"]  = (df["spend_usd"]   / df["clicks"].replace(0, np.nan)).round(4)
    df["roas"] = (df["revenue_usd"] / df["spend_usd"].replace(0, np.nan)).round(4)
    df["cpa"]  = (df["spend_usd"]   / df["conversions"].replace(0, np.nan)).round(4)

    df = df.fillna(0)
    log.info(f"  Transformed {len(df):,} rows")
    return df


def transform_campaigns(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Transforming campaigns")
    df["start_date"] = pd.to_datetime(df["start_date"])
    df["end_date"]   = pd.to_datetime(df["end_date"])
    df["duration_days"] = (df["end_date"] - df["start_date"]).dt.days
    df["daily_budget"]  = (df["budget_usd"] / df["duration_days"].replace(0, np.nan)).round(2)
    return df


# ── Step 4: Anomaly Detection ────────────────────────────────
def detect_anomalies(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Running anomaly detection on spend")
    results = []
    for cid, group in df.groupby("campaign_id"):
        mean = group["spend_usd"].mean()
        std  = group["spend_usd"].std()
        if std == 0 or np.isnan(std):
            continue
        for _, row in group.iterrows():
            z = (row["spend_usd"] - mean) / std
            if abs(z) > 2.0:
                results.append({
                    "detected_at":     datetime.now().isoformat(),
                    "campaign_id":     cid,
                    "date":            str(row["date"].date()),
                    "metric":          "spend_usd",
                    "actual_value":    round(row["spend_usd"], 2),
                    "expected_value":  round(mean, 2),
                    "z_score":         round(z, 3),
                    "severity":        "high" if abs(z) > 3 else "medium",
                    "status":          "open",
                })
    anomalies_df = pd.DataFrame(results)
    log.info(f"  Detected {len(anomalies_df)} anomalies")
    return anomalies_df


# ── Step 5: Load ─────────────────────────────────────────────
def load(df: pd.DataFrame, table: str, conn: sqlite3.Connection):
    df.to_sql(table, conn, if_exists="replace", index=False)
    log.info(f"  Loaded {len(df):,} rows into '{table}'")


# ── Step 6: Summary Report ───────────────────────────────────
def generate_summary(perf_df: pd.DataFrame) -> dict:
    log.info("Generating daily summary report")
    summary = {
        "generated_at":       datetime.now().isoformat(),
        "date_range":         {
            "start": str(perf_df["date"].min().date()),
            "end":   str(perf_df["date"].max().date()),
        },
        "total_campaigns":    perf_df["campaign_id"].nunique(),
        "total_impressions":  int(perf_df["impressions"].sum()),
        "total_clicks":       int(perf_df["clicks"].sum()),
        "total_conversions":  int(perf_df["conversions"].sum()),
        "total_spend_usd":    round(perf_df["spend_usd"].sum(), 2),
        "total_revenue_usd":  round(perf_df["revenue_usd"].sum(), 2),
        "avg_ctr":            round(perf_df["ctr"].mean(), 4),
        "avg_cvr":            round(perf_df["cvr"].mean(), 4),
        "avg_roas":           round(perf_df["roas"].mean(), 4),
        "top_campaign_roas":  (
            perf_df.groupby("campaign_id")["roas"]
            .mean().idxmax()
        ),
    }
    report_path = os.path.join(REPORT_DIR, f"summary_{date.today()}.json")
    with open(report_path, "w") as f:
        json.dump(summary, f, indent=2)
    log.info(f"  Report saved to {report_path}")
    return summary


# ── Main Pipeline ────────────────────────────────────────────
def run_pipeline():
    log.info("=" * 50)
    log.info("Uber Ads ETL Pipeline — Starting")
    log.info("=" * 50)

    conn = sqlite3.connect(DB_PATH)

    try:
        # Extract
        perf_raw  = extract("daily_performance.csv")
        camp_raw  = extract("campaigns.csv")
        adv_raw   = extract("advertisers.csv")

        # Validate
        perf_raw = validate(perf_raw,
            ["date", "campaign_id", "impressions", "clicks", "spend_usd", "revenue_usd"],
            "daily_performance")
        camp_raw = validate(camp_raw,
            ["campaign_id", "advertiser_id", "budget_usd", "start_date", "end_date"],
            "campaigns")
        adv_raw  = validate(adv_raw,
            ["advertiser_id", "advertiser_name", "tier"],
            "advertisers")

        # Transform
        perf_clean = transform_performance(perf_raw)
        camp_clean = transform_campaigns(camp_raw)
        anomalies  = detect_anomalies(perf_clean)

        # Load
        load(perf_clean, "daily_performance", conn)
        load(camp_clean, "campaigns", conn)
        load(adv_raw,    "advertisers", conn)
        if not anomalies.empty:
            load(anomalies, "anomalies", conn)

        # Report
        summary = generate_summary(perf_clean)

        log.info("=" * 50)
        log.info("Pipeline completed successfully")
        log.info(f"  Total spend: ${summary['total_spend_usd']:,.2f}")
        log.info(f"  Avg ROAS:    {summary['avg_roas']}")
        log.info(f"  Anomalies:   {len(anomalies)}")
        log.info("=" * 50)

    except Exception as e:
        log.error(f"Pipeline failed: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    run_pipeline()
