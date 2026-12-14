"""Incremental extractor for CDEBite S3 Parquet telemetry streams."""

from __future__ import annotations

import argparse
import io
import logging
import re
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import boto3
import pyarrow as pa
import pyarrow.parquet as pq

from ingestion.common.config import get_settings
from ingestion.common.s3_writer import RawS3ParquetWriter
from ingestion.common.watermarks import S3WatermarkStore

logger = logging.getLogger(__name__)

S3_ENTITIES: tuple[str, ...] = ("app_events", "driver_gps_pings")

PARTITION_PATTERN = re.compile(r"year=(\d{4})/month=(\d{2})/day=(\d{2})")


def parse_partition_from_key(key: str) -> tuple[int | None, int | None, int | None]:
    """Extract (year, month, day) integers from a Hive-partitioned S3 key."""
    match = PARTITION_PATTERN.search(key)
    if not match:
        return None, None, None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def build_output_filename(source_key: str) -> str:
    """Create a deterministic, collision-free Parquet filename from a source S3 key."""
    year, month, day = parse_partition_from_key(source_key)
    # Strip `.snappy.parquet` or `.parquet` cleanly
    stem = Path(source_key).name.replace(".snappy.parquet", "").replace(".parquet", "")
    if year and month and day:
        return f"year={year}_month={month:02d}_day={day:02d}_{stem}"
    return stem


def append_partition_and_lineage(table: pa.Table, source_key: str) -> pa.Table:
    """Add Hive partition columns (year, month, day) and source key lineage to an Arrow table."""
    num_rows = table.num_rows
    year, month, day = parse_partition_from_key(source_key)

    if "year" not in table.column_names:
        table = table.append_column("year", pa.array([year] * num_rows, type=pa.int32()))
    if "month" not in table.column_names:
        table = table.append_column("month", pa.array([month] * num_rows, type=pa.int32()))
    if "day" not in table.column_names:
        table = table.append_column("day", pa.array([day] * num_rows, type=pa.int32()))

    table = table.append_column(
        "_source_s3_key",
        pa.array([source_key] * num_rows, type=pa.string()),
    )
    return table


def extract_s3_entity(
    entity: str,
    *,
    s3_client=None,
    writer: RawS3ParquetWriter | None = None,
    watermark_store: S3WatermarkStore | None = None,
    full_refresh: bool = False,
    batch_id: str | None = None,
    ingestion_date: date | None = None,
) -> dict[str, Any]:
    """Extract new or modified Parquet files for one S3 entity into our Raw S3 Lake."""
    if entity not in S3_ENTITIES:
        raise ValueError(f"Unknown S3 entity '{entity}'. Expected one of: {S3_ENTITIES}")

    settings = get_settings()
    s3 = s3_client or boto3.client("s3", region_name=settings.aws_default_region)
    writer = writer or RawS3ParquetWriter(s3_client=s3)
    watermark_store = watermark_store or S3WatermarkStore(s3_client=s3)
    run_batch_id = batch_id or str(uuid.uuid4())
    run_date = ingestion_date or datetime.now(UTC).date()

    processed_files: dict[str, str] = {}
    if not full_refresh:
        saved = watermark_store.get("s3", entity)
        if saved:
            processed_files = dict(saved.get("processed_files", {}))

    prefix = f"{settings.source_s3_prefix.rstrip('/')}/{entity}/"
    paginator = s3.get_paginator("list_objects_v2")

    pending_objects: list[tuple[str, str]] = []
    for page in paginator.paginate(Bucket=settings.source_s3_bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not key.endswith(".parquet"):
                continue
            etag = obj["ETag"].strip('"')
            if processed_files.get(key) != etag:
                pending_objects.append((key, etag))

    if not pending_objects:
        logger.info("s3.%s: 0 new or modified Parquet files (skipping)", entity)
        return {
            "entity": entity,
            "files_processed": 0,
            "total_rows": 0,
            "skipped": True,
        }

    total_rows = 0
    for source_key, etag in pending_objects:
        body = s3.get_object(Bucket=settings.source_s3_bucket, Key=source_key)["Body"].read()
        table = pq.read_table(io.BytesIO(body))
        enriched = append_partition_and_lineage(table, source_key)

        writer.write(
            enriched,
            source_system="s3",
            entity=entity,
            filename=build_output_filename(source_key),
            batch_id=run_batch_id,
            ingestion_date=run_date,
        )

        total_rows += enriched.num_rows
        processed_files[source_key] = etag

    # Save updated manifest ONLY after all pending files succeed
    watermark_store.save(
        "s3",
        entity,
        {
            "processed_files": processed_files,
            "total_files_tracked": len(processed_files),
            "last_batch_rows": total_rows,
            "last_batch_id": run_batch_id,
        },
    )

    return {
        "entity": entity,
        "files_processed": len(pending_objects),
        "total_rows": total_rows,
        "skipped": False,
        "batch_id": run_batch_id,
    }


def extract_all_s3_entities(
    *,
    full_refresh: bool = False,
    batch_id: str | None = None,
    ingestion_date: date | None = None,
) -> list[dict[str, Any]]:
    """Extract both app_events and driver_gps_pings."""
    run_batch_id = batch_id or str(uuid.uuid4())
    return [
        extract_s3_entity(
            entity,
            full_refresh=full_refresh,
            batch_id=run_batch_id,
            ingestion_date=ingestion_date,
        )
        for entity in S3_ENTITIES
    ]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Extract CDEBite S3 telemetry Parquet to Raw S3.")
    parser.add_argument("--entity", help="Extract a single entity (app_events or driver_gps_pings)")
    parser.add_argument("--full-refresh", action="store_true", help="Ignore manifest and re-extract all files")
    args = parser.parse_args()

    if args.entity:
        results = [extract_s3_entity(args.entity, full_refresh=args.full_refresh)]
    else:
        results = extract_all_s3_entities(full_refresh=args.full_refresh)

    for res in results:
        print(res)


if __name__ == "__main__":
    main()