-- FinPulse test queries. ALWAYS filter on dt (the partition) - that is what keeps
-- Athena from scanning every file. Workgroup "finpulse" cancels anything > 100 MB.

-- 1) Row count for one day (replace the date with a day you loaded)
SELECT count(*) AS rows_loaded, min(nav_date) AS oldest_nav, max(nav_date) AS newest_nav
FROM finpulse.nav_daily
WHERE dt = '2026-12-20';

-- 2) Top 10 funds by 1-year return (Direct + Growth plans only, to compare like with like)
WITH latest AS (
  SELECT scheme_code, max_by(scheme_name, nav_date) AS scheme_name,
         max_by(nav, nav_date) AS nav, max(nav_date) AS nav_date
  FROM finpulse.nav_daily
  WHERE dt = '2026-12-20'
    AND plan_type = 'Direct Plan' AND lower(option_type) LIKE '%growth%'
  GROUP BY scheme_code
),
year_ago AS (
  SELECT scheme_code, max_by(nav, nav_date) AS nav_1y
  FROM finpulse.nav_daily
  WHERE dt BETWEEN '2025-12-10' AND '2025-12-20'
  GROUP BY scheme_code
)
SELECT l.scheme_code, l.scheme_name, l.nav, y.nav_1y,
       round((l.nav / y.nav_1y - 1) * 100, 2) AS return_1y_pct
FROM latest l JOIN year_ago y ON l.scheme_code = y.scheme_code
ORDER BY return_1y_pct DESC
LIMIT 10;

-- 3) Anomalies: funds whose NAV fell more than 2% vs their previous NAV
WITH daily AS (
  SELECT scheme_code, nav_date,
         max_by(nav, dt) AS nav, max_by(scheme_name, dt) AS scheme_name,
         max_by(option_type, dt) AS option_type
  FROM finpulse.nav_daily
  WHERE dt >= '2026-12-10'
  GROUP BY scheme_code, nav_date
),
w AS (
  SELECT *,
         lag(nav)      OVER (PARTITION BY scheme_code ORDER BY nav_date) AS prev_nav,
         lag(nav_date) OVER (PARTITION BY scheme_code ORDER BY nav_date) AS prev_date,
         row_number()  OVER (PARTITION BY scheme_code ORDER BY nav_date DESC) AS rn
  FROM daily
)
SELECT scheme_code, scheme_name, option_type, prev_date, prev_nav, nav_date, nav,
       round((nav / prev_nav - 1) * 100, 2) AS change_pct
FROM w
WHERE rn = 1 AND prev_nav IS NOT NULL
  AND date_diff('day', prev_date, nav_date) <= 4
  AND nav < prev_nav * 0.98
ORDER BY change_pct;
