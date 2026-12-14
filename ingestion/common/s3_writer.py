from __future__ import annotations

import io
import logging
import uuid
from datetime import UTC, date, datetime

import boto3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import BotoCoreError, ClientError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ingestion.common.config import get_settings

logger = logging.getLogger(__name__)


def add_ingestion_metadata(
    table: pa.Table,
    *,
    source_system: str,
    batch_id: str,
    ingested_at: datetime | None = None,
) -> pa.Table:
    """Append standard pipeline metadata columns to an Arrow table."""
    ts = ingested_at or datetime.now(UTC)
    num_rows = table.num_rows

    table = table.append_column(
        "_ingested_at",
        pa.array([ts] * num_rows, type=pa.timestamp("us", tz="UTC")),
    )
    table = table.append_column(
        "_source_system",
        pa.array([source_system] * num_rows, type=pa.string()),
    )
    table = table.append_column(
        "_batch_id",
        pa.array([batch_id] * num_rows, type=pa.string()),
    )
    return table


def build_raw_s3_key(
    *,
    source_system: str,
    entity: str,
    filename: str,
    ingestion_date: date | None = None,
) -> str:

    run_date = ingestion_date or datetime.now(UTC).date()
    clean_name = filename if filename.endswith(".parquet") else f"{filename}.parquet"
    return f"raw/{source_system}/{entity}/ingestion_date={run_date.isoformat()}/{clean_name}"


class RawS3ParquetWriter:
    """Writes Pandas DataFrames or PyArrow Tables to the Raw S3 Data Lake as Snappy Parquet."""

    def __init__(
        self,
        bucket: str | None = None,
        region: str | None = None,
        s3_client=None,
    ) -> None:
        settings = get_settings()
        self.bucket = bucket or settings.raw_lake_s3_bucket
        self.region = region or settings.aws_default_region
        self.s3_client = s3_client or boto3.client("s3", region_name=self.region)

    @retry(
        retry=retry_if_exception_type((ClientError, BotoCoreError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def _put_bytes(self, key: str, payload: bytes) -> None:
        self.s3_client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=payload,
            ContentType="application/octet-stream",
        )

    def write(
        self,
        data: pd.DataFrame | pa.Table,
        *,
        source_system: str,
        entity: str,
        filename: str | None = None,
        batch_id: str | None = None,
        ingestion_date: date | None = None,
    ) -> dict[str, object]:
        """Tag metadata, serialize to Snappy Parquet, and upload to S3."""
        table = (
            pa.Table.from_pandas(data, preserve_index=False)
            if isinstance(data, pd.DataFrame)
            else data
        )

        run_batch_id = batch_id or str(uuid.uuid4())
        tagged_table = add_ingestion_metadata(
            table,
            source_system=source_system,
            batch_id=run_batch_id,
        )

        buffer = io.BytesIO()
        pq.write_table(tagged_table, buffer, compression="snappy")
        parquet_bytes = buffer.getvalue()

        key = build_raw_s3_key(
            source_system=source_system,
            entity=entity,
            filename=filename or entity,
            ingestion_date=ingestion_date,
        )

        self._put_bytes(key, parquet_bytes)
        logger.info(
            "Uploaded %d rows (%d bytes) to s3://%s/%s",
            tagged_table.num_rows,
            len(parquet_bytes),
            self.bucket,
            key,
        )

        return {
            "bucket": self.bucket,
            "key": key,
            "row_count": tagged_table.num_rows,
            "size_bytes": len(parquet_bytes),
            "batch_id": run_batch_id,
        }