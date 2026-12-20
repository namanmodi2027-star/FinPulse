# 📈 FinPulse

**Track every mutual fund in India, refreshed daily.** A serverless data pipeline on AWS that ingests AMFI's NAV file, cleans and quality-checks it, stores it as Parquet on S3, and serves it through an API and a dashboard. It costs about **$0/month** to run.

[![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![AWS](https://img.shields.io/badge/AWS-Lambda%20%7C%20S3%20%7C%20Athena-FF9900?logo=amazonwebservices&logoColor=white)](https://aws.amazon.com/)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)](https://www.terraform.io/)
[![Airflow](https://img.shields.io/badge/Orchestration-Airflow-017CEE?logo=apacheairflow&logoColor=white)](https://airflow.apache.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## 🏗️ Architecture

```
                 09:00 IST daily (Airflow in Docker, local)
                                  │
 AMFI NAVAll.txt ──► λ finpulse-ingest ──► S3 raw ──► λ finpulse-transform ──► S3 curated (Parquet, dt= partitions)
  (~14.5k rows)       retries, validation    YYYY/MM/DD/nav.txt   parse · clean · 3 DQ checks        │
                                                                   bad rows → rejects/               │
                                                                                                     ▼
                     Streamlit dashboard ◄── FastAPI (3 endpoints) ◄── Athena SQL (100 MB scan cap)
                                                                                                     
 CloudWatch alarm on any Lambda error ──► SNS email          AWS Budgets: $1 and $5 alerts
```

All infrastructure (24 resources) is defined in Terraform: `terraform apply` builds it and `terraform destroy` removes it.

## 📊 Real numbers (first load, Dec 2026)

| | |
|---|---|
| Rows in a daily AMFI file | 14,540 → **8,799 kept** after cleaning |
| Rejected (zero NAV) / stale (dead schemes) | 241 / 5,500, logged and written to `rejects/` |
| 1-year backfill | **2.2M rows**, 370 daily partitions |
| Parquet size per day | ~0.3 MB (vs 1.5 MB raw text) |
| Athena scan for 1-year history of one fund | **8 MB** (sorted data + small row groups → predicate pushdown) |
| Monthly cost | ≈ **$0** (pay-per-use only; no servers, no NAT, no RDS) |

## ✨ Features

| Feature | How |
|---|---|
| 🔄 Daily NAV ingest | Lambda with retries + exponential backoff, payload validation, idempotent S3 key per day |
| 🧹 Cleaning | Header-driven parser handles both AMFI formats; rejects missing / zero / negative / malformed rows with reasons |
| ✅ Data quality gate | NAV not null · NAV not negative · row count > 4,000. A failure fails the Lambda and triggers the alarm email |
| 🔎 Search + top funds | `GET /funds?q=` returns the top 50 by 1-year return |
| 📉 NAV history | `GET /funds/{scheme_code}/history` returns 1 year of daily NAVs |
| ⚠️ Anomalies | `GET /funds/anomalies`: NAV fell >2% in a day, with IDCW payout days flagged |
| 📊 Dashboard | Streamlit + Plotly: search box, NAV chart, table with 1Y return and alerts |

## 💸 Cost guardrails

- Only pay-per-use services: **S3, Lambda, Athena, CloudWatch, SNS, IAM**
- S3: versioning off, all public access blocked, SSE-S3 encryption (free), lifecycle rules (raw 30 days, curated 400 days, Athena results 7 days)
- CloudWatch Logs retention: 7 days
- Athena workgroup **cancels any query that scans more than 100 MB**
- AWS Budgets email at $0.50, $1, $4 and $5
- No long-lived keys for humans: `aws login` (temporary credentials). Each Lambda has its own least-privilege role

## 📁 Project structure

```
ingestion/lambda_ingest.py        download AMFI file → S3 raw
transformation/transform_lambda.py parse → clean → DQ checks → Parquet
transformation/nav_parser.py      header-driven AMFI parser (daily + history formats)
transformation/quality.py         the 3 data quality checks
scripts/backfill_history.py       one-time 1-year history load
athena/                           table DDL (partition projection) + test queries
airflow/                          docker-compose + DAG: ingest → transform → quality_check
api/                              FastAPI app + Athena data layer
dashboard/app.py                  Streamlit dashboard
terraform/                        all AWS infrastructure
tests/                            pytest suite (23 tests)
```

## 🚀 Run it

```bash
# 0. Prereqs: AWS CLI v2, Terraform, Python 3.12
aws login --profile finpulse --region ap-south-1
export AWS_PROFILE=finpulse
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

# 1. Infrastructure
cd terraform && cp terraform.tfvars.example terraform.tfvars   # set bucket name + email
terraform init && terraform plan && terraform apply && cd ..

# 2. Load data
aws lambda invoke --function-name finpulse-ingest out.json && \
aws lambda invoke --function-name finpulse-transform --payload fileb://out.json out2.json
.venv/bin/python scripts/backfill_history.py --bucket <your-curated-bucket>   # optional 1-year history
.venv/bin/python athena/run_sql.py athena/01_create_table.sql

# 3. API + dashboard
.venv/bin/uvicorn api.main:app --port 8000          # http://localhost:8000/docs
.venv/bin/streamlit run dashboard/app.py            # http://localhost:8501

# Tests
.venv/bin/python -m pytest -q
```

## 🗺️ Roadmap

- [x] NAV pipeline: ingest → transform → quality checks (Lambda + S3 + Terraform)
- [x] Athena + FastAPI + Streamlit dashboard
- [x] Airflow DAG (local Docker)
- [ ] Deploy API to Render and dashboard to Streamlit Cloud
- [ ] Expense ratio from AMFI TER disclosures
- [ ] SIP calculator and fund comparison
- [ ] Price alerts

## 👤 Author

**Naman Modi** · [github.com/namanmodi2027-star](https://github.com/namanmodi2027-star)
