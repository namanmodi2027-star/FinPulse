#!/usr/bin/env bash
# FinPulse local runner.
#   ./run.sh check      - am I logged in to AWS?
#   ./run.sh login      - log in (prints a link to open in Chrome)
#   ./run.sh api        - start the API       -> http://localhost:8000/docs
#   ./run.sh dashboard  - start the dashboard -> http://localhost:8501
#   ./run.sh test       - run the test suite
set -euo pipefail
cd "$(dirname "$0")"
export AWS_PROFILE=finpulse AWS_REGION=ap-south-1

case "${1:-}" in
  check)     aws sts get-caller-identity --query Arn --output text ;;
  login)     aws login --remote --profile finpulse --region ap-south-1 ;;
  api)       .venv/bin/uvicorn api.main:app --port 8000 ;;
  dashboard) API_URL="${API_URL:-http://localhost:8000}" .venv/bin/streamlit run dashboard/app.py ;;
  test)      .venv/bin/python -m pytest -q ;;
  *)         sed -n '2,8p' "$0"; exit 1 ;;
esac
