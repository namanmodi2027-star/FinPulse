"""FinPulse daily pipeline: ingest -> transform -> quality_check.

Runs at 09:00 IST every day (AMFI publishes the previous day's NAVs overnight).
Each step retries twice, 5 minutes apart. If a step still fails, an email is sent
(set SMTP_* in airflow/.env) and the failure is logged.

The heavy lifting happens in AWS Lambda; Airflow only orchestrates, so it can
run on a laptop in Docker without needing a server.
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
from datetime import timedelta
from email.message import EmailMessage

import pendulum
from airflow.providers.amazon.aws.operators.lambda_function import LambdaInvokeFunctionOperator
from airflow.sdk import dag, task

log = logging.getLogger(__name__)

CURATED_BUCKET = os.environ.get("CURATED_BUCKET", "finpulse-naman-2026-curated")
ALERT_EMAIL = os.environ.get("ALERT_EMAIL", "")
LAMBDA_CLIENT_CONFIG = {"read_timeout": 300, "connect_timeout": 10, "retries": {"max_attempts": 0}}


def email_on_failure(context) -> None:
    """Failure callback: plain smtplib so it works without extra Airflow config."""
    ti = context.get("task_instance")
    subject = f"[FinPulse] task failed: {ti.dag_id}.{ti.task_id}" if ti else "[FinPulse] task failed"
    body = f"{subject}\n\nError: {context.get('exception')}\nRun: {context.get('run_id')}"
    log.error(body)

    host = os.environ.get("SMTP_HOST")
    if not (host and ALERT_EMAIL):
        log.warning("SMTP_HOST / ALERT_EMAIL not set - skipping failure email")
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ.get("SMTP_USER", ALERT_EMAIL), ALERT_EMAIL
    msg.set_content(body)
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=30) as smtp:
        smtp.starttls()
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(msg)


@dag(
    dag_id="finpulse_daily",
    schedule="0 9 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz="Asia/Kolkata"),
    catchup=False,
    max_active_runs=1,
    tags=["finpulse"],
    default_args={
        "owner": "finpulse",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "on_failure_callback": email_on_failure,
    },
)
def finpulse_daily():
    ingest = LambdaInvokeFunctionOperator(
        task_id="ingest",
        function_name="finpulse-ingest",
        payload="{}",  # the Lambda picks today's IST date itself
        botocore_config=LAMBDA_CLIENT_CONFIG,
    )

    transform = LambdaInvokeFunctionOperator(
        task_id="transform",
        function_name="finpulse-transform",
        payload="{{ ti.xcom_pull(task_ids='ingest') }}",  # {"run_date", "key", ...} from ingest
        botocore_config=LAMBDA_CLIENT_CONFIG,
    )

    @task
    def quality_check(transform_result: str) -> dict:
        """Independent re-check: read the Parquet that was written and verify it."""
        import io

        import boto3
        import pandas as pd
        from quality import run_quality_checks  # mounted from ../transformation

        summary = json.loads(transform_result)
        obj = boto3.client("s3").get_object(Bucket=CURATED_BUCKET, Key=summary["curated_key"])
        df = pd.read_parquet(io.BytesIO(obj["Body"].read()))
        results = run_quality_checks(df)
        log.info("quality checks passed for %s: %s", summary["run_date"], results)
        return results

    ingest >> transform
    quality_check(transform.output)


finpulse_daily()
