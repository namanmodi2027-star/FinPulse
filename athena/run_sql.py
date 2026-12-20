"""Run a .sql file in the 'finpulse' Athena workgroup, one statement at a time.

    AWS_PROFILE=finpulse python athena/run_sql.py athena/01_create_table.sql
"""

import sys
import time

import boto3

WORKGROUP = "finpulse"


def statements(sql: str):
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def run(athena, query: str) -> None:
    qid = athena.start_query_execution(QueryString=query, WorkGroup=WORKGROUP)["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = status["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    scanned = status.get("Statistics", {}).get("DataScannedInBytes", 0)
    print(f"{state:9} scanned={scanned / 1e6:.2f} MB  {query.splitlines()[0][:70]}")
    if state != "SUCCEEDED":
        sys.exit(status["Status"].get("StateChangeReason", "query failed"))


if __name__ == "__main__":
    client = boto3.client("athena", region_name="ap-south-1")
    for stmt in statements(open(sys.argv[1]).read()):
        run(client, stmt)
