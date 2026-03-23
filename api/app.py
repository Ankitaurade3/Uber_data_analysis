"""
app.py
Flask REST API for Uber Ads Analytics.
Exposes campaign KPIs, anomalies, and advertiser summaries.

Endpoints:
  GET /health
  GET /api/campaigns
  GET /api/campaigns/<campaign_id>
  GET /api/performance/summary
  GET /api/performance/weekly?campaign_id=CAMP_0001
  GET /api/anomalies
  GET /api/advertisers
  GET /api/advertisers/<advertiser_id>
"""

from flask import Flask, jsonify, request, abort
import sqlite3
import pandas as pd
import os

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH  = os.path.join(BASE_DIR, "data", "uber_ads.db")


# ── DB Helper ────────────────────────────────────────────────
def query_db(sql: str, params: tuple = ()) -> list:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.execute(sql, params)
        rows = [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()
    return rows


# ── Health ───────────────────────────────────────────────────
@app.route("/health")
def health():
    return jsonify({"status": "ok", "db": DB_PATH})


# ── Campaigns ────────────────────────────────────────────────
@app.route("/api/campaigns")
def get_campaigns():
    vertical  = request.args.get("vertical")
    objective = request.args.get("objective")
    status    = request.args.get("status")

    sql = "SELECT * FROM campaigns WHERE 1=1"
    params = []
    if vertical:
        sql += " AND vertical = ?"; params.append(vertical)
    if objective:
        sql += " AND objective = ?"; params.append(objective)
    if status:
        sql += " AND status = ?"; params.append(status)

    rows = query_db(sql, tuple(params))
    return jsonify({"count": len(rows), "campaigns": rows})


@app.route("/api/campaigns/<campaign_id>")
def get_campaign(campaign_id):
    rows = query_db("SELECT * FROM campaigns WHERE campaign_id = ?", (campaign_id,))
    if not rows:
        abort(404, description=f"Campaign {campaign_id} not found")
    return jsonify(rows[0])


# ── Performance Summary ──────────────────────────────────────
@app.route("/api/performance/summary")
def performance_summary():
    sql = """
        SELECT
            COUNT(DISTINCT campaign_id)                          AS total_campaigns,
            SUM(impressions)                                     AS total_impressions,
            SUM(clicks)                                          AS total_clicks,
            SUM(conversions)                                     AS total_conversions,
            ROUND(SUM(spend_usd), 2)                             AS total_spend_usd,
            ROUND(SUM(revenue_usd), 2)                           AS total_revenue_usd,
            ROUND(SUM(clicks) * 1.0 / NULLIF(SUM(impressions),0), 4) AS avg_ctr,
            ROUND(SUM(conversions) * 1.0 / NULLIF(SUM(clicks),0), 4) AS avg_cvr,
            ROUND(SUM(revenue_usd) / NULLIF(SUM(spend_usd),0), 4)    AS portfolio_roas
        FROM daily_performance
    """
    rows = query_db(sql)
    return jsonify(rows[0])


# ── Weekly Performance ───────────────────────────────────────
@app.route("/api/performance/weekly")
def weekly_performance():
    campaign_id = request.args.get("campaign_id")
    sql = """
        SELECT
            STRFTIME('%Y-W%W', date)        AS week,
            campaign_id,
            ROUND(SUM(spend_usd), 2)        AS weekly_spend,
            ROUND(SUM(revenue_usd), 2)      AS weekly_revenue,
            SUM(impressions)                AS weekly_impressions,
            SUM(clicks)                     AS weekly_clicks,
            SUM(conversions)                AS weekly_conversions,
            ROUND(SUM(revenue_usd)/NULLIF(SUM(spend_usd),0), 4) AS weekly_roas
        FROM daily_performance
    """
    params = []
    if campaign_id:
        sql += " WHERE campaign_id = ?"; params.append(campaign_id)
    sql += " GROUP BY week, campaign_id ORDER BY campaign_id, week"
    rows = query_db(sql, tuple(params))
    return jsonify({"count": len(rows), "data": rows})


# ── Anomalies ────────────────────────────────────────────────
@app.route("/api/anomalies")
def get_anomalies():
    severity = request.args.get("severity")
    sql = "SELECT * FROM anomalies WHERE 1=1"
    params = []
    if severity:
        sql += " AND severity = ?"; params.append(severity)
    sql += " ORDER BY ABS(z_score) DESC"
    rows = query_db(sql, tuple(params))
    return jsonify({"count": len(rows), "anomalies": rows})


# ── Advertisers ──────────────────────────────────────────────
@app.route("/api/advertisers")
def get_advertisers():
    rows = query_db("""
        SELECT
            a.*,
            COUNT(DISTINCT c.campaign_id)                        AS total_campaigns,
            ROUND(SUM(dp.spend_usd), 2)                          AS total_spend,
            ROUND(SUM(dp.revenue_usd)/NULLIF(SUM(dp.spend_usd),0), 4) AS portfolio_roas
        FROM advertisers a
        LEFT JOIN campaigns c      ON a.advertiser_id = c.advertiser_id
        LEFT JOIN daily_performance dp ON c.campaign_id = dp.campaign_id
        GROUP BY a.advertiser_id
        ORDER BY total_spend DESC
    """)
    return jsonify({"count": len(rows), "advertisers": rows})


@app.route("/api/advertisers/<advertiser_id>")
def get_advertiser(advertiser_id):
    rows = query_db("SELECT * FROM advertisers WHERE advertiser_id = ?", (advertiser_id,))
    if not rows:
        abort(404, description=f"Advertiser {advertiser_id} not found")
    campaigns = query_db("SELECT * FROM campaigns WHERE advertiser_id = ?", (advertiser_id,))
    result = rows[0]
    result["campaigns"] = campaigns
    return jsonify(result)


# ── Error Handlers ───────────────────────────────────────────
@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": str(e)}), 404


if __name__ == "__main__":
    app.run(debug=True, port=5000)
