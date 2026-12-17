"""Loads Parquet files from the Raw AWS S3 Data Lake into Snowflake RAW tables."""

from __future__ import annotations

import argparse
import logging
from typing import Any

import snowflake.connector
from cryptography.hazmat.primitives import serialization

from ingestion.common.config import get_settings

logger = logging.getLogger(__name__)

# All 12 raw entities across our 3 source systems: (source_system, entity_name)
RAW_ENTITIES: list[tuple[str, str]] = [
    ("postgres", "users"),
    ("postgres", "restaurants"),
    ("postgres", "orders"),
    ("postgres", "order_items"),
    ("postgres", "payments"),
    ("postgres", "couriers"),
    ("s3", "app_events"),
    ("s3", "driver_gps_pings"),
    ("google_sheets", "restaurant_commission_contracts"),
    ("google_sheets", "support_refunds_disputes"),
    ("google_sheets", "courier_shifts_incentives"),
    ("google_sheets", "marketing_campaigns_promos"),
]


def load_private_key_der() -> bytes:
    """Read rsa_key.pem and convert it to unencrypted PKCS8 DER bytes for Snowflake."""
    settings = get_settings()
    key_obj = serialization.load_pem_private_key(
        settings.snowflake_private_key_path.read_bytes(),
        password=None,
    )
    return key_obj.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def get_snowflake_connection() -> snowflake.connector.SnowflakeConnection:
    """Open a Key-Pair (JWT) authenticated Snowflake connection."""
    settings = get_settings()
    return snowflake.connector.connect(
        account=settings.snowflake_account,
        user=settings.snowflake_user,
        private_key=load_private_key_der(),
        role=settings.snowflake_role,
        warehouse=settings.snowflake_warehouse,
        database=settings.snowflake_database,
        schema=settings.snowflake_schema,
    )


def _setup_session_stage(cur) -> tuple[str, str]:
    """Create Parquet file format (if needed) and a session-scoped Temporary S3 Stage."""
    settings = get_settings()
    if not settings.aws_access_key_id or not settings.aws_secret_access_key:
        raise ValueError("AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set in .env")

    db = settings.snowflake_database
    schema = settings.snowflake_schema
    file_format = f"{db}.{schema}.PARQUET_FMT"
    stage_name = "TEMP_RAW_S3_STAGE"

    cur.execute(f"CREATE FILE FORMAT IF NOT EXISTS {file_format} TYPE = PARQUET")
    cur.execute(
        f"""
        CREATE OR REPLACE TEMPORARY STAGE {db}.{schema}.{stage_name}
        URL = 's3://{settings.raw_lake_s3_bucket}/raw/'
        CREDENTIALS = (
            AWS_KEY_ID = '{settings.aws_access_key_id}'
            AWS_SECRET_KEY = '{settings.aws_secret_access_key}'
        )
        FILE_FORMAT = (FORMAT_NAME = '{file_format}')
        """
    )
    return stage_name, file_format


def load_entity_to_snowflake(
    cur,
    *,
    source_system: str,
    entity: str,
    stage_name: str,
    file_format: str,
    full_refresh: bool = False,
) -> dict[str, Any]:
    """Auto-infer Parquet schema (if table doesn't exist) and COPY INTO Snowflake RAW."""
    settings = get_settings()
    db = settings.snowflake_database
    schema = settings.snowflake_schema
    table_fqn = f"{db}.{schema}.{entity.upper()}"
    stage_path = f"@{db}.{schema}.{stage_name}/{source_system}/{entity}/"

    if full_refresh:
        cur.execute(f"DROP TABLE IF EXISTS {table_fqn}")

    # 1. Auto-create target table using Parquet schema metadata
    cur.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {table_fqn}
        USING TEMPLATE (
            SELECT ARRAY_AGG(OBJECT_CONSTRUCT(*))
            FROM TABLE(
                INFER_SCHEMA(
                    LOCATION => '{stage_path}',
                    FILE_FORMAT => '{file_format}',
                    IGNORE_CASE => TRUE
                )
            )
        )
        """
    )

    # 2. Load Parquet files idempotently via Snowflake's built-in COPY load history
    cur.execute(
        f"""
        COPY INTO {table_fqn}
        FROM '{stage_path}'
        FILE_FORMAT = (FORMAT_NAME = '{file_format}')
        MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
        PATTERN = '.*\\.parquet'
        """
    )

    copy_rows = cur.fetchall()
    files_loaded = 0
    rows_loaded = 0
    for row in copy_rows:
        # When 0 new files match, Snowflake returns a single status message row
        if len(row) >= 4 and row[1] == "LOADED":
            files_loaded += 1
            rows_loaded += int(row[3] or 0)

    logger.info(
        "%s: loaded %d rows from %d new Parquet file(s)",
        table_fqn,
        rows_loaded,
        files_loaded,
    )
    return {
        "table": table_fqn,
        "source_system": source_system,
        "entity": entity,
        "files_loaded": files_loaded,
        "rows_loaded": rows_loaded,
    }


def load_all_to_snowflake(
    *,
    entities: list[str] | None = None,
    full_refresh: bool = False,
) -> list[dict[str, Any]]:
    """Load all (or selected) Raw S3 Parquet entities into Snowflake RAW."""
    selected = [
        (src, ent)
        for src, ent in RAW_ENTITIES
        if entities is None or ent in entities
    ]
    if not selected:
        raise ValueError(f"No matching entities found for: {entities}")

    conn = get_snowflake_connection()
    results: list[dict[str, Any]] = []
    try:
        with conn.cursor() as cur:
            stage_name, file_format = _setup_session_stage(cur)
            for source_system, entity in selected:
                results.append(
                    load_entity_to_snowflake(
                        cur,
                        source_system=source_system,
                        entity=entity,
                        stage_name=stage_name,
                        file_format=file_format,
                        full_refresh=full_refresh,
                    )
                )
    finally:
        conn.close()

    return results


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Load Raw S3 Parquet files into Snowflake RAW.")
    parser.add_argument("--entity", help="Load a single entity (default: all 12)")
    parser.add_argument(
        "--full-refresh",
        action="store_true",
        help="Drop and recreate target RAW tables before loading",
    )
    args = parser.parse_args()

    selected = [args.entity] if args.entity else None
    for res in load_all_to_snowflake(entities=selected, full_refresh=args.full_refresh):
        print(res)


if __name__ == "__main__":
    main()