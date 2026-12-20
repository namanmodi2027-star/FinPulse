#!/usr/bin/env bash
# Copy your temporary `aws login` credentials into a file Docker can read.
# They expire (that's the point), so re-run this + `docker compose up -d` when Airflow
# tasks start failing with ExpiredToken.
set -euo pipefail
cd "$(dirname "$0")"
aws configure export-credentials --profile "${AWS_PROFILE:-finpulse}" --format env-no-export > .aws-session.env
chmod 600 .aws-session.env
echo "wrote .aws-session.env (git-ignored) - expires: $(aws configure export-credentials --profile "${AWS_PROFILE:-finpulse}" --query Expiration --output text 2>/dev/null || echo unknown)"
