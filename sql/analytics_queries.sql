-- ============================================================
-- Uber Ads Analytics — Portfolio SQL Queries
-- Author: Ankita Urade
-- Dialect: SQLite / BigQuery compatible
-- ============================================================


-- ── Query 1: Campaign Performance Scorecard ─────────────────
-- Aggregates KPIs per campaign with spend efficiency metrics
-- and a performance tier ranking.

WITH campaign_kpis AS (
    SELECT
        dp.campaign_id,
        c.campaign_name,
        c.objective,
        c.vertical,
        c.ad_format,
        c.region,
        a.advertiser_name,
        a.tier                                              AS advertiser_tier,
        COUNT(DISTINCT dp.date)                             AS active_days,
        SUM(dp.impressions)                                 AS total_impressions,
        SUM(dp.clicks)                                      AS total_clicks,
        SUM(dp.conversions)                                 AS total_conversions,
        ROUND(SUM(dp.spend_usd), 2)                         AS total_spend,
        ROUND(SUM(dp.revenue_usd), 2)                       AS total_revenue,
        ROUND(SUM(dp.clicks) * 1.0 / NULLIF(SUM(dp.impressions), 0), 4) AS ctr,
        ROUND(SUM(dp.conversions) * 1.0 / NULLIF(SUM(dp.clicks), 0), 4) AS cvr,
        ROUND(SUM(dp.spend_usd) / NULLIF(SUM(dp.clicks), 0), 2)         AS cpc,
        ROUND(SUM(dp.revenue_usd) / NULLIF(SUM(dp.spend_usd), 0), 4)    AS roas,
        ROUND(SUM(dp.spend_usd) / NULLIF(SUM(dp.conversions), 0), 2)    AS cost_per_conversion,
        c.budget_usd,
        ROUND(SUM(dp.spend_usd) / NULLIF(c.budget_usd, 0) * 100, 1)     AS budget_utilization_pct
    FROM daily_performance dp
    JOIN campaigns c  ON dp.campaign_id  = c.campaign_id
    JOIN advertisers a ON dp.advertiser_id = a.advertiser_id
    GROUP BY dp.campaign_id, c.campaign_name, c.objective, c.vertical,
             c.ad_format, c.region, a.advertiser_name, a.tier, c.budget_usd
),
ranked AS (
    SELECT *,
        NTILE(4) OVER (ORDER BY roas DESC)               AS roas_quartile,
        RANK()   OVER (PARTITION BY vertical ORDER BY roas DESC) AS rank_in_vertical
    FROM campaign_kpis
)
SELECT *,
    CASE
        WHEN roas_quartile = 1 THEN 'Top Performer'
        WHEN roas_quartile = 2 THEN 'Above Average'
        WHEN roas_quartile = 3 THEN 'Below Average'
        ELSE 'Underperformer'
    END AS performance_tier
FROM ranked
ORDER BY roas DESC;


-- ── Query 2: Week-over-Week Spend & ROAS Trend ──────────────
-- Detects WoW changes to flag spend pacing issues early.

WITH weekly AS (
    SELECT
        campaign_id,
        STRFTIME('%Y-W%W', date)                         AS week,
        ROUND(SUM(spend_usd), 2)                         AS weekly_spend,
        ROUND(SUM(revenue_usd), 2)                       AS weekly_revenue,
        ROUND(SUM(revenue_usd) / NULLIF(SUM(spend_usd), 0), 4) AS weekly_roas,
        SUM(impressions)                                 AS weekly_impressions,
        SUM(conversions)                                 AS weekly_conversions
    FROM daily_performance
    GROUP BY campaign_id, week
),
wow AS (
    SELECT *,
        LAG(weekly_spend, 1) OVER (PARTITION BY campaign_id ORDER BY week) AS prev_week_spend,
        LAG(weekly_roas,  1) OVER (PARTITION BY campaign_id ORDER BY week) AS prev_week_roas,
        ROUND(
            (weekly_spend - LAG(weekly_spend,1) OVER (PARTITION BY campaign_id ORDER BY week))
            / NULLIF(LAG(weekly_spend,1) OVER (PARTITION BY campaign_id ORDER BY week), 0) * 100
        , 1) AS spend_wow_pct,
        ROUND(
            (weekly_roas - LAG(weekly_roas,1) OVER (PARTITION BY campaign_id ORDER BY week))
            / NULLIF(LAG(weekly_roas,1) OVER (PARTITION BY campaign_id ORDER BY week), 0) * 100
        , 1) AS roas_wow_pct
    FROM weekly
)
SELECT *,
    CASE
        WHEN spend_wow_pct > 20  THEN 'Spend Spike'
        WHEN spend_wow_pct < -20 THEN 'Spend Drop'
        ELSE 'Normal'
    END AS spend_alert
FROM wow
WHERE prev_week_spend IS NOT NULL
ORDER BY campaign_id, week;


-- ── Query 3: Advertiser-Level Cohort Analysis ───────────────
-- Compares advertiser performance cohorts (enterprise vs SMB)
-- across verticals to surface upsell opportunities.

WITH adv_summary AS (
    SELECT
        a.advertiser_id,
        a.advertiser_name,
        a.tier,
        a.industry,
        COUNT(DISTINCT c.campaign_id)                        AS total_campaigns,
        ROUND(SUM(dp.spend_usd), 2)                          AS total_spend,
        ROUND(SUM(dp.revenue_usd), 2)                        AS total_revenue,
        ROUND(SUM(dp.revenue_usd) / NULLIF(SUM(dp.spend_usd), 0), 4) AS portfolio_roas,
        ROUND(AVG(dp.ctr), 4)                                AS avg_ctr,
        ROUND(AVG(dp.cvr), 4)                                AS avg_cvr,
        SUM(dp.conversions)                                  AS total_conversions
    FROM advertisers a
    JOIN campaigns c      ON a.advertiser_id = c.advertiser_id
    JOIN daily_performance dp ON c.campaign_id = dp.campaign_id
    GROUP BY a.advertiser_id, a.advertiser_name, a.tier, a.industry
),
tier_benchmarks AS (
    SELECT
        tier,
        ROUND(AVG(portfolio_roas), 4)  AS tier_avg_roas,
        ROUND(AVG(total_spend), 2)     AS tier_avg_spend
    FROM adv_summary
    GROUP BY tier
)
SELECT
    s.*,
    b.tier_avg_roas,
    b.tier_avg_spend,
    ROUND((s.portfolio_roas - b.tier_avg_roas) / NULLIF(b.tier_avg_roas, 0) * 100, 1) AS roas_vs_tier_pct,
    CASE
        WHEN s.portfolio_roas > b.tier_avg_roas * 1.2 THEN 'Upsell Candidate'
        WHEN s.portfolio_roas < b.tier_avg_roas * 0.8 THEN 'At Risk'
        ELSE 'On Track'
    END AS account_health
FROM adv_summary s
JOIN tier_benchmarks b ON s.tier = b.tier
ORDER BY s.portfolio_roas DESC;


-- ── Query 4: Top-N Campaigns by Vertical (Window Function) ──
-- Returns top 3 campaigns per vertical by ROAS using DENSE_RANK.

WITH vertcial_perf AS (
    SELECT
        c.vertical,
        c.campaign_id,
        c.campaign_name,
        c.objective,
        ROUND(SUM(dp.spend_usd), 2)    AS total_spend,
        ROUND(SUM(dp.revenue_usd), 2)  AS total_revenue,
        ROUND(SUM(dp.revenue_usd) / NULLIF(SUM(dp.spend_usd), 0), 4) AS roas,
        SUM(dp.conversions)            AS total_conversions,
        DENSE_RANK() OVER (
            PARTITION BY c.vertical
            ORDER BY SUM(dp.revenue_usd) / NULLIF(SUM(dp.spend_usd), 0) DESC
        ) AS rank_in_vertical
    FROM campaigns c
    JOIN daily_performance dp ON c.campaign_id = dp.campaign_id
    GROUP BY c.vertical, c.campaign_id, c.campaign_name, c.objective
)
SELECT *
FROM vertcial_perf
WHERE rank_in_vertical <= 3
ORDER BY vertical, rank_in_vertical;


-- ── Query 5: Anomaly Detection via Z-Score ──────────────────
-- Flags daily spend outliers per campaign (|z| > 2).
-- Used to feed automated alerting pipeline.

WITH stats AS (
    SELECT
        campaign_id,
        AVG(spend_usd)                                    AS mean_spend,
        -- SQLite doesn't have STDDEV; approximate with variance
        SQRT(AVG(spend_usd * spend_usd) - AVG(spend_usd) * AVG(spend_usd)) AS std_spend
    FROM daily_performance
    GROUP BY campaign_id
),
scored AS (
    SELECT
        dp.date,
        dp.campaign_id,
        dp.spend_usd,
        s.mean_spend,
        s.std_spend,
        ROUND((dp.spend_usd - s.mean_spend) / NULLIF(s.std_spend, 0), 3) AS z_score
    FROM daily_performance dp
    JOIN stats s ON dp.campaign_id = s.campaign_id
)
SELECT *,
    CASE
        WHEN ABS(z_score) > 3 THEN 'HIGH'
        WHEN ABS(z_score) > 2 THEN 'MEDIUM'
        ELSE 'NORMAL'
    END AS anomaly_flag
FROM scored
WHERE ABS(z_score) > 2
ORDER BY ABS(z_score) DESC;
