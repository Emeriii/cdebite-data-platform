"""Incremental extractor for CDEBite Supabase PostgreSQL transactional tables."""

from __future__ import annotations

import argparse
import json
import logging
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import boto3
import pandas as pd
import psycopg2
from psycopg2 import sql

from ingestion.common.config import get_settings
from ingestion.common.s3_writer import RawS3ParquetWriter
from ingestion.common.watermarks import S3WatermarkStore

logger = logging.getLogger(__name__)

POSTGRES_SCHEMA = "cde_capstone_project"

# Map each source table to its incremental watermark column
POSTGRES_TABLES: dict[str, str] = {
    "users": "updated_at",
    "restaurants": "updated_at",
    "orders": "updated_at",
    "order_items": "created_at",
    "payments": "updated_at",
    "couriers": "created_at",
}


def fetch_postgres_credentials(ssm_client=None) -> dict[str, Any]:
    """Fetch Supabase Postgres connection parameters from AWS SSM Parameter Store."""
    settings = get_settings()
    ssm = ssm_client or boto3.client("ssm", region_name=settings.aws_default_region)

    resp = ssm.get_parameter(Name=settings.ssm_supabase_param, WithDecryption=True)
    raw_value = resp["Parameter"]["Value"].strip()

    if raw_value.startswith(("postgres://", "postgresql://")):
        return {"dsn": raw_value}

    try:
        parsed = json.loads(raw_value)
        if isinstance(parsed, dict):
            return _normalize_pg_params(parsed)
    except json.JSONDecodeError:
        pass

    kv: dict[str, str] = {}
    for line in raw_value.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip().strip('"').strip("'")
    return _normalize_pg_params(kv)


def _normalize_pg_params(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize varied SSM key names into psycopg2.connect keyword arguments."""
    lower_map = {str(k).lower(): v for k, v in raw.items()}

    def pick(*names: str) -> str | None:
        for name in names:
            if name in lower_map and lower_map[name] not in (None, ""):
                return str(lower_map[name])
        return None

    dsn = pick("database_url", "connection_string", "dsn", "uri", "url")
    if dsn:
        return {"dsn": dsn}

    return {
        "host": pick("host", "db_host", "hostname"),
        "port": int(pick("port", "db_port") or 5432),
        "dbname": pick("dbname", "database", "db_name", "db") or "postgres",
        "user": pick("user", "username", "db_user"),
        "password": pick("password", "pass", "pwd", "db_password"),
        "sslmode": "require",
    }


def _convert_decimals(df: pd.DataFrame) -> pd.DataFrame:
    """Convert Python Decimal objects to float for consistent Parquet typing."""
    for col in df.columns:
        if df[col].dtype == "object" and df[col].dropna().map(lambda v: isinstance(v, Decimal)).any():
            df[col] = df[col].map(lambda v: float(v) if isinstance(v, Decimal) else v)
    return df


def extract_postgres_table(
    table_name: str,
    *,
    conn=None,
    writer: RawS3ParquetWriter | None = None,
    watermark_store: S3WatermarkStore | None = None,
    full_refresh: bool = False,
    batch_id: str | None = None,
    ingestion_date: date | None = None,
) -> dict[str, Any]:
    """Extract a single Supabase table incrementally and write Parquet to the Raw S3 Lake."""
    if table_name not in POSTGRES_TABLES:
        raise ValueError(f"Unknown Postgres table '{table_name}'. Expected one of: {list(POSTGRES_TABLES)}")

    watermark_col = POSTGRES_TABLES[table_name]
    writer = writer or RawS3ParquetWriter()
    watermark_store = watermark_store or S3WatermarkStore()
    run_batch_id = batch_id or str(uuid.uuid4())
    run_date = ingestion_date or datetime.now(UTC).date()

    last_watermark = None
    if not full_refresh:
        saved = watermark_store.get("postgres", table_name)
        if saved:
            last_watermark = saved.get("watermark_value")

    owns_conn = conn is None
    if owns_conn:
        conn = psycopg2.connect(**fetch_postgres_credentials())

    try:
        with conn.cursor() as cur:
            if last_watermark:
                query = sql.SQL("SELECT * FROM {}.{} WHERE {} > %s ORDER BY {} ASC").format(
                    sql.Identifier(POSTGRES_SCHEMA),
                    sql.Identifier(table_name),
                    sql.Identifier(watermark_col),
                    sql.Identifier(watermark_col),
                )
                cur.execute(query, (last_watermark,))
            else:
                query = sql.SQL("SELECT * FROM {}.{} ORDER BY {} ASC").format(
                    sql.Identifier(POSTGRES_SCHEMA),
                    sql.Identifier(table_name),
                    sql.Identifier(watermark_col),
                )
                cur.execute(query)

            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
    finally:
        if owns_conn:
            conn.close()

    if not rows:
        logger.info("postgres.%s: 0 new rows since watermark=%s (skipping upload)", table_name, last_watermark)
        return {"entity": table_name, "row_count": 0, "skipped": True, "watermark": last_watermark}

    df = _convert_decimals(pd.DataFrame(rows, columns=columns))
    max_watermark = df[watermark_col].max()
    max_watermark_iso = (
        max_watermark.isoformat() if hasattr(max_watermark, "isoformat") else str(max_watermark)
    )

    upload_result = writer.write(
        df,
        source_system="postgres",
        entity=table_name,
        filename=table_name,
        batch_id=run_batch_id,
        ingestion_date=run_date,
    )

    # Save watermark ONLY after S3 upload succeeds
    watermark_store.save(
        "postgres",
        table_name,
        {
            "watermark_column": watermark_col,
            "watermark_value": max_watermark_iso,
            "last_row_count": len(df),
            "last_batch_id": run_batch_id,
        },
    )

    return {
        "entity": table_name,
        "skipped": False,
        "watermark": max_watermark_iso,
        **upload_result,
    }


def extract_all_postgres_tables(
    *,
    full_refresh: bool = False,
    batch_id: str | None = None,
    ingestion_date: date | None = None,
) -> list[dict[str, Any]]:
    """Extract all 6 Supabase tables sharing a single DB connection."""
    run_batch_id = batch_id or str(uuid.uuid4())
    writer = RawS3ParquetWriter()
    watermark_store = S3WatermarkStore()
    results: list[dict[str, Any]] = []

    conn = psycopg2.connect(**fetch_postgres_credentials())
    try:
        for table_name in POSTGRES_TABLES:
            result = extract_postgres_table(
                table_name,
                conn=conn,
                writer=writer,
                watermark_store=watermark_store,
                full_refresh=full_refresh,
                batch_id=run_batch_id,
                ingestion_date=ingestion_date,
            )
            results.append(result)
    finally:
        conn.close()

    return results


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Extract CDEBite Supabase Postgres tables to Raw S3.")
    parser.add_argument("--table", help="Extract a single table (default: all 6 tables)")
    parser.add_argument("--full-refresh", action="store_true", help="Ignore watermarks and pull full table")
    args = parser.parse_args()

    if args.table:
        results = [extract_postgres_table(args.table, full_refresh=args.full_refresh)]
    else:
        results = extract_all_postgres_tables(full_refresh=args.full_refresh)

    for res in results:
        print(res)


if __name__ == "__main__":
    main()