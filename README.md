# Uber Ads Analytics & Automation Portfolio
**Author:** Ankita Urade  
**Role Target:** Sr. Data Analyst — Uber Ads  
**Stack:** Python · SQL · Flask · Chart.js · SQLite / BigQuery-compatible

---

## Project Overview

An end-to-end data analytics and automation platform simulating Uber Ads campaign intelligence. Built to demonstrate advanced SQL, Python ETL automation, REST API design, anomaly detection, and dashboard development — directly aligned with Uber Ads Sr. Data Analyst requirements.

---

## Project Structure

```
uber_ads_portfolio/
├── data/
│   ├── campaigns.csv
│   ├── advertisers.csv
│   ├── daily_performance.csv
│   ├── anomalies.csv
│   ├── uber_ads.db              ← SQLite database
│   └── reports/                 ← Auto-generated JSON summaries
├── scripts/
│   ├── generate_data.py         ← Synthetic data generator
│   └── etl_pipeline.py          ← Automated ETL with validation + anomaly detection
├── sql/
│   └── analytics_queries.sql    ← 5 complex portfolio SQL queries
├── api/
│   └── app.py                   ← Flask REST API (7 endpoints)
├── dashboard/
│   └── index.html               ← Interactive analytics dashboard
└── README.md
```

---

## Key Features

### 1. ETL Pipeline (`scripts/etl_pipeline.py`)
- Extract from CSV → Validate → Transform → Load to SQLite
- Automated Z-score anomaly detection on spend data
- Structured logging throughout
- Auto-generates daily JSON summary reports
- Modular, production-style architecture

### 2. SQL Analytics (`sql/analytics_queries.sql`)
Five complex, portfolio-ready queries:
| # | Query | Techniques Used |
|---|-------|----------------|
| 1 | Campaign Performance Scorecard | CTEs, JOINs, Window Functions (NTILE, RANK) |
| 2 | Week-over-Week Spend & ROAS Trend | LAG(), WoW % change, conditional alerting |
| 3 | Advertiser Cohort Analysis | Self-JOIN on aggregates, benchmark comparison |
| 4 | Top-N Campaigns by Vertical | DENSE_RANK(), PARTITION BY |
| 5 | Anomaly Detection via Z-Score | Statistical scoring, inline CASE logic |

### 3. Flask REST API (`api/app.py`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/api/campaigns` | All campaigns (filterable by vertical, objective, status) |
| GET | `/api/campaigns/<id>` | Single campaign detail |
| GET | `/api/performance/summary` | Portfolio-level KPI summary |
| GET | `/api/performance/weekly` | Weekly performance trends |
| GET | `/api/anomalies` | Detected spend anomalies |
| GET | `/api/advertisers` | Advertiser performance with portfolio ROAS |

### 4. Analytics Dashboard (`dashboard/index.html`)
- KPI cards: Total Spend, Revenue, ROAS, Conversions, Anomalies
- Monthly Spend vs Revenue (bar + line combo chart)
- Spend distribution by vertical (donut chart)
- ROAS comparison by vertical (horizontal bar)
- Conversions trend (line chart)
- Top 10 campaigns table with performance tiers
- Anomaly detection table with severity flags

---

## Setup & Run

```bash
# 1. Install dependencies
pip install pandas numpy flask

# 2. Generate synthetic data
python scripts/generate_data.py

# 3. Run ETL pipeline
python scripts/etl_pipeline.py

# 4. Start Flask API
cd api && python app.py
# API available at http://localhost:5000

# 5. Open dashboard
open dashboard/index.html
```

---

## Data Model

```
advertisers ──┐
              ├── campaigns ──── daily_performance
              │                       │
              └───────────────── anomalies
```

| Table | Rows | Description |
|-------|------|-------------|
| `advertisers` | 10 | Advertiser profiles with tier and industry |
| `campaigns` | 40 | Campaign metadata, budget, dates, objectives |
| `daily_performance` | ~2,000 | Daily KPIs: spend, revenue, CTR, CVR, ROAS |
| `anomalies` | 6+ | Auto-detected spend outliers (Z > 2) |

---

## Skills Demonstrated

| Skill | Where |
|-------|-------|
| Advanced SQL (CTEs, Window Functions, Z-score) | `sql/analytics_queries.sql` |
| Python ETL automation | `scripts/etl_pipeline.py` |
| Data validation & quality checks | `etl_pipeline.py → validate()` |
| Anomaly detection algorithm | `etl_pipeline.py → detect_anomalies()` |
| REST API design (Flask) | `api/app.py` |
| Data visualization | `dashboard/index.html` |
| Synthetic data engineering | `scripts/generate_data.py` |
| Digital advertising analytics | Entire project context |

---

## Sample API Calls

```bash
# Portfolio KPI summary
curl http://localhost:5000/api/performance/summary

# Campaigns in grocery vertical
curl "http://localhost:5000/api/campaigns?vertical=grocery"

# High severity anomalies only
curl "http://localhost:5000/api/anomalies?severity=high"

# Weekly trend for a specific campaign
curl "http://localhost:5000/api/performance/weekly?campaign_id=CAMP_0001"
```
