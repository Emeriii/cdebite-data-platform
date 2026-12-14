"""S3-backed watermark / state store for incremental ingestion."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

import boto3
from botocore.exceptions import ClientError

from ingestion.common.config import get_settings

logger = logging.getLogger(__name__)


class S3WatermarkStore:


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

    @staticmethod
    def build_key(source_system: str, entity: str) -> str:
        return f"_metadata/watermarks/{source_system}/{entity}.json"

    def get(self, source_system: str, entity: str) -> dict[str, Any] | None:
        """Return the saved watermark payload, or None if this is the first run."""
        key = self.build_key(source_system, entity)
        try:
            response = self.s3_client.get_object(Bucket=self.bucket, Key=key)
            return json.loads(response["Body"].read().decode("utf-8"))
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("NoSuchKey", "404"):
                logger.info("No existing watermark at s3://%s/%s (full initial load)", self.bucket, key)
                return None
            raise

    def save(self, source_system: str, entity: str, payload: dict[str, Any]) -> str:
        """Persist updated watermark payload to S3."""
        key = self.build_key(source_system, entity)
        record = {
            **payload,
            "source_system": source_system,
            "entity": entity,
            "updated_at": datetime.now(UTC).isoformat(),
        }
        self.s3_client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=json.dumps(record, indent=2, default=str).encode("utf-8"),
            ContentType="application/json",
        )
        logger.info("Saved watermark to s3://%s/%s", self.bucket, key)
        return key