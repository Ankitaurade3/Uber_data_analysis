"""
generate_data.py
Generates synthetic Uber Ads campaign data and saves to CSV + SQLite.
"""

import pandas as pd
import numpy as np
import sqlite3
import os
from datetime import datetime, timedelta
import random

random.seed(42)
np.random.seed(42)

# ── Config ─────────────────────────────────────────────────────────────────
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DB_PATH    = os.path.join(OUTPUT_DIR, "uber_ads.db")
os.makedirs(OUTPUT_DIR, exist_ok=True)

START_DATE = datetime(2024, 1, 1)
END_DATE   = datetime(2024, 12, 31)
N_CAMPAIGNS = 40
N_ADVERTISERS = 10

# ── Reference Data ──────────────────────────────────────────────────────────
AD_FORMATS   = ["banner", "video", "sponsored_listing", "push_notification"]
CHANNELS     = ["in_app", "email", "push", "web"]
REGIONS      = ["US-West", "US-East", "US-South", "US-Midwest", "EMEA", "APAC"]
VERTICALS    = ["restaurants", "grocery", "retail", "entertainment", "travel"]
OBJECTIVES   = ["awareness", "consideration", "conversion", "retention"]

advertisers = [f"Advertiser_{i:02d}" for i in range(1, N_ADVERTISERS + 1)]
campaigns   = [f"CAMP_{i:04d}" for i in range(1, N_CAMPAIGNS + 1)]

# ── 1. Campaigns Table ───────────────────────────────────────────────────────
def generate_campaigns():
    rows = []
    for cid in campaigns:
        start = START_DATE + timedelta(days=random.randint(0, 180))
        end   = start + timedelta(days=random.randint(14, 90))
        rows.append({
            "campaign_id":   cid,
            "advertiser_id": random.choice(advertisers),
            "campaign_name": f"{random.choice(VERTICALS).title()} {random.choice(OBJECTIVES).title()} Campaign",
            "objective":     random.choice(OBJECTIVES),
            "vertical":      random.choice(VERTICALS),
            "ad_format":     random.choice(AD_FORMATS),
            "channel":       random.choice(CHANNELS),
            "region":        random.choice(REGIONS),
            "budget_usd":    round(random.uniform(5000, 200000), 2),
            "start_date":    start.date(),
            "end_date":      end.date(),
            "status":        random.choice(["active", "paused", "completed", "completed", "completed"]),
        })
    return pd.DataFrame(rows)

# ── 2. Daily Performance Table ───────────────────────────────────────────────
def generate_daily_performance(campaigns_df):
    rows = []
    for _, camp in campaigns_df.iterrows():
        start = pd.to_datetime(camp["start_date"])
        end   = min(pd.to_datetime(camp["end_date"]), pd.to_datetime(END_DATE))
        dates = pd.date_range(start, end, freq="D")
        budget_daily = camp["budget_usd"] / max(len(dates), 1)

        for dt in dates:
            spend = round(budget_daily * random.uniform(0.7, 1.1), 2)
            impressions = int(spend * random.uniform(800, 1500))
            clicks      = int(impressions * random.uniform(0.01, 0.06))
            conversions = int(clicks * random.uniform(0.03, 0.15))
            revenue     = round(conversions * random.uniform(8, 45), 2)
            rows.append({
                "date":           dt.date(),
                "campaign_id":    camp["campaign_id"],
                "advertiser_id":  camp["advertiser_id"],
                "impressions":    impressions,
                "clicks":         clicks,
                "conversions":    conversions,
                "spend_usd":      spend,
                "revenue_usd":    revenue,
                "ctr":            round(clicks / impressions, 4) if impressions else 0,
                "cvr":            round(conversions / clicks, 4) if clicks else 0,
                "cpc":            round(spend / clicks, 4) if clicks else 0,
                "roas":           round(revenue / spend, 4) if spend else 0,
            })
    return pd.DataFrame(rows)

# ── 3. Advertiser Table ──────────────────────────────────────────────────────
def generate_advertisers():
    rows = []
    for adv in advertisers:
        rows.append({
            "advertiser_id":   adv,
            "advertiser_name": adv.replace("_", " ").title(),
            "industry":        random.choice(VERTICALS),
            "tier":            random.choice(["enterprise", "mid-market", "smb"]),
            "account_manager": f"AM_{random.randint(1,5):02d}",
            "contract_start":  (START_DATE - timedelta(days=random.randint(0, 365))).date(),
        })
    return pd.DataFrame(rows)

# ── 4. Anomalies Table (for automation demo) ────────────────────────────────
def generate_anomalies(perf_df):
    rows = []
    for cid in perf_df["campaign_id"].unique():
        camp_data = perf_df[perf_df["campaign_id"] == cid].copy()
        mean_spend = camp_data["spend_usd"].mean()
        std_spend  = camp_data["spend_usd"].std()
        for _, row in camp_data.iterrows():
            z = (row["spend_usd"] - mean_spend) / std_spend if std_spend else 0
            if abs(z) > 2.0:
                rows.append({
                    "detected_at":  datetime.now().isoformat(),
                    "campaign_id":  cid,
                    "date":         row["date"],
                    "metric":       "spend_usd",
                    "actual_value": row["spend_usd"],
                    "expected_value": round(mean_spend, 2),
                    "z_score":      round(z, 3),
                    "severity":     "high" if abs(z) > 3 else "medium",
                    "status":       "open",
                })
    return pd.DataFrame(rows)

# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    print("Generating synthetic Uber Ads data...")

    campaigns_df   = generate_campaigns()
    advertisers_df = generate_advertisers()
    perf_df        = generate_daily_performance(campaigns_df)
    anomalies_df   = generate_anomalies(perf_df)

    # Save CSVs
    campaigns_df.to_csv(f"{OUTPUT_DIR}/campaigns.csv", index=False)
    advertisers_df.to_csv(f"{OUTPUT_DIR}/advertisers.csv", index=False)
    perf_df.to_csv(f"{OUTPUT_DIR}/daily_performance.csv", index=False)
    anomalies_df.to_csv(f"{OUTPUT_DIR}/anomalies.csv", index=False)

    # Save SQLite
    conn = sqlite3.connect(DB_PATH)
    campaigns_df.to_sql("campaigns", conn, if_exists="replace", index=False)
    advertisers_df.to_sql("advertisers", conn, if_exists="replace", index=False)
    perf_df.to_sql("daily_performance", conn, if_exists="replace", index=False)
    anomalies_df.to_sql("anomalies", conn, if_exists="replace", index=False)
    conn.close()

    print(f"  campaigns:         {len(campaigns_df):,} rows")
    print(f"  advertisers:       {len(advertisers_df):,} rows")
    print(f"  daily_performance: {len(perf_df):,} rows")
    print(f"  anomalies:         {len(anomalies_df):,} rows")
    print(f"  SQLite DB:         {DB_PATH}")
    print("Done.")

if __name__ == "__main__":
    main()
