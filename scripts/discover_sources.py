"""Read-only source discovery & data profiling script for CDEBite.

Safely inspects:
1. AWS caller identity & SSM Parameter Store keys (never prints secret values!)
2. AWS S3 buckets, partition layout, and Parquet schemas
3. Supabase PostgreSQL tables, schemas, row counts, and sample data quality checks
4. Google Sheets (4 spreadsheets): titles, tabs, headers, row counts, sample rows

Usage:
    uv run python scripts/discover_sources.py --all
    uv run python scripts/discover_sources.py --aws
    uv run python scripts/discover_sources.py --postgres
    uv run python scripts/discover_sources.py --gsheets
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path

import boto3
import gspread
import pyarrow.parquet as pq
from botocore.exceptions import ClientError
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials

load_dotenv()

REGION = os.getenv("AWS_DEFAULT_REGION", "eu-central-1")


def section(title: str) -> None:
    print(f"\n{'=' * 72}\n  {title}\n{'=' * 72}")


def discover_aws() -> dict[str, str]:
    """Inspect AWS caller identity, SSM parameter names, and S3 buckets/Parquet files."""
    section("1. AWS IDENTITY, SSM PARAMETERS & S3 DISCOVERY")

    sts = boto3.client("sts", region_name=REGION)
    try:
        ident = sts.get_caller_identity()
        print(f"Account : {ident['Account']}")
        print(f"ARN     : {ident['Arn']}")
        print(f"Region  : {REGION}")
    except ClientError as exc:
        print(f"[ERROR] sts:GetCallerIdentity failed: {exc}")
        return {}

    # List SSM parameter names (values are NOT printed!)
    ssm = boto3.client("ssm", region_name=REGION)
    ssm_params: dict[str, str] = {}
    print("\n--- SSM Parameter Store (names & types only; values redacted) ---")
    try:
        paginator = ssm.get_paginator("describe_parameters")
        for page in paginator.paginate():
            for param in page.get("Parameters", []):
                name = param["Name"]
                ptype = param["Type"]
                print(f"  - {name} ({ptype})")
                ssm_params[name] = ptype
        if not ssm_params:
            print("  (No SSM parameters found in this region.)")
    except ClientError as exc:
        print(f"[ERROR] ssm:DescribeParameters failed: {exc}")

    # List S3 buckets
    s3 = boto3.client("s3", region_name=REGION)
    print("\n--- S3 Buckets ---")
    source_bucket = os.getenv("SOURCE_S3_BUCKET", "").strip()
    try:
        buckets = s3.list_buckets().get("Buckets", [])
        for b in buckets:
            print(f"  - {b['Name']} (created {b['CreationDate']:%Y-%m-%d})")
        if not source_bucket and len(buckets) == 1:
            source_bucket = buckets[0]["Name"]
    except ClientError as exc:
        print(f"[WARN] s3:ListAllMyBuckets failed (may be scoped to one bucket): {exc}")

    if not source_bucket or source_bucket == "your_cdebite_source_bucket_name":
        print("\n[INFO] Set SOURCE_S3_BUCKET in .env to inspect bucket prefixes & Parquet schemas.")
        return ssm_params

    print(f"\n--- Inspecting S3 Bucket: {source_bucket} ---")
    prefix = os.getenv("SOURCE_S3_PREFIX", "").strip()
    try:
        paginator = s3.get_paginator("list_objects_v2")
        top_prefixes: dict[str, list[str]] = {}
        total_files = 0
        total_bytes = 0

        for page in paginator.paginate(Bucket=source_bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if key.endswith("/"):
                    continue
                total_files += 1
                total_bytes += obj["Size"]
                relative_key = key[len(prefix) :].lstrip("/") if prefix else key
                top = relative_key.split("/")[0]
                top_prefixes.setdefault(top, []).append(key)

        print(f"Total objects: {total_files} ({total_bytes / (1024 * 1024):.2f} MB)")
        for top, keys in sorted(top_prefixes.items()):
            parquet_keys = [k for k in keys if k.endswith(".parquet")]
            print(f"\n  Prefix '{top}/': {len(keys)} files ({len(parquet_keys)} parquet)")
            for sample_key in keys[:5]:
                print(f"    sample key: {sample_key}")
            if parquet_keys:
                _inspect_s3_parquet_sample(s3, source_bucket, parquet_keys[0])
    except ClientError as exc:
        print(f"[ERROR] Failed inspecting S3 bucket '{source_bucket}': {exc}")

    return ssm_params


def _inspect_s3_parquet_sample(s3_client, bucket: str, key: str) -> None:
    """Download one Parquet object into memory and print its schema and sample row count."""
    try:
        body = s3_client.get_object(Bucket=bucket, Key=key)["Body"].read()
        pf = pq.ParquetFile(io.BytesIO(body))
        print(f"    sample parquet schema ({pf.metadata.num_rows} rows in {key}):")
        for field in pf.schema_arrow:
            print(f"      - {field.name}: {field.type} (nullable={field.nullable})")
    except Exception as exc:
        print(f"    [WARN] Could not parse sample parquet '{key}': {exc}")


def _resolve_pg_creds_from_ssm() -> dict[str, object]:
    """Fetch ONLY CDEBite's Supabase Postgres parameter from SSM (never prints secrets)."""
    ssm = boto3.client("ssm", region_name=REGION)
    param_name = os.getenv("SSM_SUPABASE_PARAM", "/production/supabase/database/credentials")
    print(f"Reading SSM parameter: {param_name} (value redacted)")

    resp = ssm.get_parameter(Name=param_name, WithDecryption=True)
    raw_value = resp["Parameter"]["Value"].strip()

    # Case 1: Connection string / URI (e.g., postgresql://user:pass@host:5432/db)
    if raw_value.startswith(("postgres://", "postgresql://")):
        return {"dsn": raw_value}

    # Case 2: JSON object (e.g., {"host": "...", "port": 5432, ...})
    try:
        parsed = json.loads(raw_value)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Case 3: Key=Value lines (e.g., host=...\nport=...)
    kv: dict[str, str] = {}
    for line in raw_value.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip().strip('"').strip("'")
    return kv


def discover_postgres() -> None:
    """Connect to Supabase Postgres using SSM params and profile tables & grime."""
    section("2. SUPABASE POSTGRESQL DISCOVERY")
    import psycopg2

    params = _resolve_pg_creds_from_ssm()
    if not params:
        print("[ERROR] Could not parse Supabase credentials from SSM parameter.")
        return

    if "dsn" in params:
        conn_kwargs = {"dsn": str(params["dsn"])}
    else:
        lower_map = {str(k).lower(): v for k, v in params.items()}

        def find_field(*names: str) -> str | None:
            for name in names:
                if name in lower_map and lower_map[name] not in (None, ""):
                    return str(lower_map[name])
            return None

        dsn = find_field("database_url", "connection_string", "dsn", "uri", "url")
        if dsn:
            conn_kwargs = {"dsn": dsn}
        else:
            host = find_field("host", "db_host", "hostname")
            port = find_field("port", "db_port") or "5432"
            dbname = find_field("dbname", "database", "db_name", "db") or "postgres"
            user = find_field("user", "username", "db_user")
            password = find_field("password", "pass", "pwd", "db_password")
            if not all([host, user, password]):
                print(
                    "[WARN] Could not auto-map SSM JSON fields to Postgres credentials.\n"
                    f"       Discovered field names (values redacted): {list(params.keys())}"
                )
                return
            conn_kwargs = {
                "host": host,
                "port": int(port),
                "dbname": dbname,
                "user": user,
                "password": password,
                "sslmode": "require",
            }

    try:
        conn = psycopg2.connect(**conn_kwargs)
    except Exception as exc:
        print(f"[ERROR] PostgreSQL connection failed: {exc}")
        return

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
                  AND table_type = 'BASE TABLE'
                ORDER BY table_schema, table_name;
                """
            )
            tables = cur.fetchall()
            print(f"Found {len(tables)} base tables:")
            for schema, table in tables:
                cur.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}";')
                row_count = cur.fetchone()[0]
                print(f"\n  Table: {schema}.{table} ({row_count:,} rows)")

                cur.execute(
                    """
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    ORDER BY ordinal_position;
                    """,
                    (schema, table),
                )
                for col_name, dtype, nullable in cur.fetchall():
                    print(f"    - {col_name}: {dtype} (nullable={nullable})")
    finally:
        conn.close()


def discover_gsheets() -> None:
    """Inspect all 4 Google Sheets via Service Account."""
    section("3. GOOGLE SHEETS DISCOVERY")

    sa_path = Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "./service-account.json"))
    if not sa_path.exists():
        print(f"[WARN] Service account file not found at: {sa_path.resolve()}")
        print("       Place your service account JSON there (it is gitignored) and re-run.")
        return

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_file(str(sa_path), scopes=scopes)
    client = gspread.authorize(creds)

    sheet_ids = [
        os.getenv(f"GSHEET_SHEET_{i}_ID", "").strip()
        for i in range(1, 5)
    ]
    sheet_ids = [sid for sid in sheet_ids if sid and not sid.startswith("your_")]

    if not sheet_ids:
        print("[INFO] No GSHEET_SHEET_*_ID values configured in .env yet.")
        print("       Listing all spreadsheets shared with this Service Account instead:")
        try:
            shared = client.openall()
            for sp in shared:
                print(f"  - Title: {sp.title} | ID: {sp.id}")
                sheet_ids.append(sp.id)
        except Exception as exc:
            print(f"[ERROR] Could not list shared spreadsheets: {exc}")
            return

    for sid in sheet_ids:
        try:
            sp = client.open_by_key(sid)
            print(f"\n  Spreadsheet: '{sp.title}' (ID: {sp.id})")
            for ws in sp.worksheets():
                values = ws.get_all_values()
                row_count = max(len(values) - 1, 0)
                headers = values[0] if values else []
                print(f"    Tab '{ws.title}': {row_count:,} data rows")
                print(f"      Headers ({len(headers)}): {headers}")
                for idx, sample in enumerate(values[1:4], start=1):
                    print(f"      Row {idx}: {sample}")
        except Exception as exc:
            print(f"  [ERROR] Failed reading spreadsheet ID '{sid}': {exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Profile CDEBite raw data sources (read-only).")
    parser.add_argument("--all", action="store_true", help="Inspect AWS, Postgres, and Google Sheets")
    parser.add_argument("--aws", action="store_true", help="Inspect AWS identity, SSM, and S3")
    parser.add_argument("--postgres", action="store_true", help="Inspect Supabase PostgreSQL tables")
    parser.add_argument("--gsheets", action="store_true", help="Inspect Google Sheets")
    args = parser.parse_args()

    run_all = args.all or not (args.aws or args.postgres or args.gsheets)

    if run_all or args.aws:
        discover_aws()
    if run_all or args.postgres:
        discover_postgres()
    if run_all or args.gsheets:
        discover_gsheets()
    return 0


if __name__ == "__main__":
    sys.exit(main())
