"""One-time backfill: load ~1 year of NAV history from AMFI into the curated bucket.

NAVAll.txt only has *today's* NAV, so without this the 1-year history chart and
1Y return would be empty for a year. AMFI's history report uses a different
column order, but nav_parser maps columns by header name, so it just works.

Writes one Parquet file per NAV date: s3://<curated>/nav/dt=<nav_date>/nav.parquet
(same layout the daily transform uses, so Athena sees one table).

Runs on your laptop, not in Lambda. Usage:
    AWS_PROFILE=finpulse python scripts/backfill_history.py --bucket finpulse-naman-2026-curated
    python scripts/backfill_history.py --days 10 --dry-run      # parse only, no S3 writes

Cost: ~250 small S3 PUTs (< $0.01).
"""

from __future__ import annotations

import argparse
import logging
import ssl
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "transformation"))

from nav_parser import parse_nav_text  # noqa: E402
from transform_lambda import to_frame, write_curated  # noqa: E402

HISTORY_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt={start}&todt={end}"
log = logging.getLogger("backfill")


def ssl_context() -> ssl.SSLContext:
    """Use certifi's CA bundle when available (python.org builds on macOS ship without CA certs)."""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


SSL_CONTEXT = ssl_context()


def fetch(start: date, end: date, attempts: int = 4) -> str:
    url = HISTORY_URL.format(start=start.strftime("%d-%b-%Y"), end=end.strftime("%d-%b-%Y"))
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "finpulse-backfill/1.0"})
            with urllib.request.urlopen(request, timeout=180, context=SSL_CONTEXT) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001 - retry on anything network-ish
            log.warning("%s..%s attempt %d failed: %s", start, end, attempt, exc)
            time.sleep(2**attempt)
    raise RuntimeError(f"could not download history {start}..{end}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bucket", help="curated bucket name (required unless --dry-run)")
    parser.add_argument("--days", type=int, default=370, help="how far back to load (default 370)")
    parser.add_argument("--chunk-days", type=int, default=10, help="days per AMFI request")
    parser.add_argument("--end", type=date.fromisoformat, default=date.today() - timedelta(days=1))
    parser.add_argument("--dry-run", action="store_true", help="download + parse, but don't write to S3")
    args = parser.parse_args()
    if not args.dry_run and not args.bucket:
        parser.error("--bucket is required unless --dry-run")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    s3 = None
    if not args.dry_run:
        import boto3

        s3 = boto3.client("s3")

    start = args.end - timedelta(days=args.days - 1)
    total_rows = total_files = 0
    chunk_start = start
    while chunk_start <= args.end:
        chunk_end = min(chunk_start + timedelta(days=args.chunk_days - 1), args.end)
        parsed = parse_nav_text(fetch(chunk_start, chunk_end))
        df = to_frame(parsed.records)
        log.info("%s..%s: %s", chunk_start, chunk_end, parsed.stats)

        for nav_date, day_df in df.groupby("nav_date"):
            if not (chunk_start <= nav_date <= chunk_end):
                continue
            day_df = day_df.reset_index(drop=True)
            if not args.dry_run:
                write_curated(day_df, args.bucket, nav_date.isoformat(), s3=s3)
            total_rows += len(day_df)
            total_files += 1
        chunk_start = chunk_end + timedelta(days=1)

    action = "parsed" if args.dry_run else "wrote"
    log.info("done: %s %d rows into %d daily partitions", action, total_rows, total_files)


if __name__ == "__main__":
    main()
