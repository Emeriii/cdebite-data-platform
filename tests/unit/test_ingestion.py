"""tests for CDEBite ingestion utilities and extractors"""

from __future__ import annotations

import io
from datetime import date

import boto3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from moto import mock_aws

from ingestion.common.s3_writer import RawS3ParquetWriter, build_raw_s3_key
from ingestion.common.watermarks import S3WatermarkStore
from ingestion.google_sheets.extractor import compute_content_hash, sanitize_headers
from ingestion.s3.extractor import (
    append_partition_and_lineage,
    build_output_filename,
    parse_partition_from_key,
)


def test_build_raw_s3_key_is_deterministic() -> None:
    key = build_raw_s3_key(
        source_system="postgres",
        entity="orders",
        filename="orders",
        ingestion_date=date(2026, 12, 14),
    )
    assert key == "raw/postgres/orders/ingestion_date=2026-12-14/orders.parquet"


def test_parse_partition_and_output_filename() -> None:
    src = "cdebite/app_events/year=2026/month=10/day=05/part-001.snappy.parquet"
    assert parse_partition_from_key(src) == (2026, 10, 5)
    assert build_output_filename(src) == "year=2026_month=10_day=05_part-001"


def test_append_partition_and_lineage_adds_columns() -> None:
    src = "cdebite/driver_gps_pings/year=2026/month=10/day=01/part-000.snappy.parquet"
    base_table = pa.table({"ping_id": ["p1", "p2"]})
    enriched = append_partition_and_lineage(base_table, src)

    assert enriched.column("year").to_pylist() == [2026, 2026]
    assert enriched.column("month").to_pylist() == [10, 10]
    assert enriched.column("day").to_pylist() == [1, 1]
    assert enriched.column("_source_s3_key").to_pylist() == [src, src]


def test_sanitize_headers_handles_blanks_spaces_and_duplicates() -> None:
    raw = ["", " Campaign Name ", "promo-code", "promo code", ""]
    assert sanitize_headers(raw) == ["col_0", "campaign_name", "promo_code", "promo_code_2", "col_4"]


def test_compute_content_hash_detects_single_cell_edit() -> None:
    sheet_v1 = [["id", "val"], ["1", "100"]]
    sheet_v2 = [["id", "val"], ["1", "101"]]
    assert compute_content_hash(sheet_v1) == compute_content_hash(sheet_v1)
    assert compute_content_hash(sheet_v1) != compute_content_hash(sheet_v2)


@mock_aws
def test_raw_s3_parquet_writer_uploads_with_metadata() -> None:
    s3 = boto3.client("s3", region_name="eu-central-1")
    bucket = "test-raw-lake"
    s3.create_bucket(
        Bucket=bucket,
        CreateBucketConfiguration={"LocationConstraint": "eu-central-1"},
    )

    writer = RawS3ParquetWriter(bucket=bucket, region="eu-central-1", s3_client=s3)
    df = pd.DataFrame({"order_id": ["ord-1", "ord-2"], "amount": [15.5, 22.0]})

    result = writer.write(
        df,
        source_system="postgres",
        entity="orders",
        batch_id="batch-123",
        ingestion_date=date(2026, 12, 14),
    )

    assert result["row_count"] == 2
    assert result["key"] == "raw/postgres/orders/ingestion_date=2026-12-14/orders.parquet"

    # Read back the Parquet bytes from mocked S3 and verify metadata columns
    body = s3.get_object(Bucket=bucket, Key=result["key"])["Body"].read()
    table = pq.read_table(io.BytesIO(body))
    assert set(["order_id", "amount", "_ingested_at", "_source_system", "_batch_id"]).issubset(
        table.column_names
    )
    assert table.column("_source_system").to_pylist() == ["postgres", "postgres"]
    assert table.column("_batch_id").to_pylist() == ["batch-123", "batch-123"]


@mock_aws
def test_s3_watermark_store_roundtrip() -> None:
    s3 = boto3.client("s3", region_name="eu-central-1")
    bucket = "test-raw-lake"
    s3.create_bucket(
        Bucket=bucket,
        CreateBucketConfiguration={"LocationConstraint": "eu-central-1"},
    )

    store = S3WatermarkStore(bucket=bucket, region="eu-central-1", s3_client=s3)
    assert store.get("postgres", "orders") is None

    store.save("postgres", "orders", {"watermark_value": "2026-10-31T23:59:55+00:00"})
    loaded = store.get("postgres", "orders")
    assert loaded is not None
    assert loaded["watermark_value"] == "2026-10-31T23:59:55+00:00"
    assert loaded["entity"] == "orders"