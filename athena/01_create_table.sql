-- FinPulse: Athena table over the curated Parquet files.
-- Run in the Athena console with workgroup = "finpulse" (one statement at a time),
-- or: python athena/run_sql.py athena/01_create_table.sql
--
-- Note: Athena stores table definitions in the Glue Data *Catalog* (free metadata
-- store, first 1M objects free). That is not a Glue ETL job - no Glue compute is used.

CREATE DATABASE IF NOT EXISTS finpulse;

-- Partition projection: Athena computes partition paths (dt=YYYY-MM-DD) itself,
-- so there is no crawler and no MSCK REPAIR TABLE to run after each daily load.
CREATE EXTERNAL TABLE IF NOT EXISTS finpulse.nav_daily (
  scheme_code       bigint,
  scheme_name       string,
  amc               string,
  scheme_type       string,
  scheme_category   string,
  plan_type         string,
  option_type       string,
  isin_growth       string,
  isin_reinvestment string,
  nav               double,
  nav_date          date,
  ingested_at       timestamp
)
PARTITIONED BY (dt string)
STORED AS PARQUET
LOCATION 's3://finpulse-naman-2026-curated/nav/'
TBLPROPERTIES (
  'projection.enabled'          = 'true',
  'projection.dt.type'          = 'date',
  'projection.dt.format'        = 'yyyy-MM-dd',
  'projection.dt.range'         = '2025-01-01,NOW',
  'projection.dt.interval'      = '1',
  'projection.dt.interval.unit' = 'DAYS',
  'storage.location.template'   = 's3://finpulse-naman-2026-curated/nav/dt=${dt}/'
);
