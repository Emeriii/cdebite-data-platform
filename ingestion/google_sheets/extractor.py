"""Incremental extractor for CDEBite Google Sheets trackers."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import uuid
from datetime import UTC, date, datetime
from typing import Any

import gspread
import pandas as pd
from google.oauth2.service_account import Credentials
from gspread.exceptions import APIError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ingestion.common.config import get_settings
from ingestion.common.s3_writer import RawS3ParquetWriter
from ingestion.common.watermarks import S3WatermarkStore

logger = logging.getLogger(__name__)

GSHEETS_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
]


def sanitize_headers(raw_headers: list[str]) -> list[str]:
    """Normalize spreadsheet headers to safe snake_case, handling blanks and duplicates."""
    seen: dict[str, int] = {}
    cleaned: list[str] = []

    for idx, header in enumerate(raw_headers):
        name = re.sub(r"[^a-zA-Z0-9]+", "_", header.strip().lower()).strip("_")
        if not name:
            name = f"col_{idx}"

        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1

        cleaned.append(name)

    return cleaned


def compute_content_hash(values: list[list[str]]) -> str:
    """Compute a deterministic SHA-256 fingerprint of all spreadsheet cell values."""
    serialized = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def build_gspread_client() -> gspread.Client:
    """Authenticate a read-only gspread client using the Google Service Account JSON."""
    settings = get_settings()
    creds = Credentials.from_service_account_file(
        str(settings.google_service_account_file),
        scopes=GSHEETS_SCOPES,
    )
    return gspread.authorize(creds)


@retry(
    retry=retry_if_exception_type(APIError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=15),
    reraise=True,
)
def _fetch_sheet_values(client: gspread.Client, spreadsheet_id: str) -> tuple[str, list[list[str]]]:
    spreadsheet = client.open_by_key(spreadsheet_id)
    worksheet = spreadsheet.sheet1
    return spreadsheet.title, worksheet.get_all_values()


def extract_google_sheet(
    entity: str,
    spreadsheet_id: str,
    *,
    client: gspread.Client | None = None,
    writer: RawS3ParquetWriter | None = None,
    watermark_store: S3WatermarkStore | None = None,
    full_refresh: bool = False,
    batch_id: str | None = None,
    ingestion_date: date | None = None,
) -> dict[str, Any]:
    """Extract a single Google Sheet to Raw S3 Parquet if its content has changed."""
    if not spreadsheet_id:
        raise ValueError(f"Missing spreadsheet ID for entity '{entity}'. Check your .env file.")

    client = client or build_gspread_client()
    writer = writer or RawS3ParquetWriter()
    watermark_store = watermark_store or S3WatermarkStore()
    run_batch_id = batch_id or str(uuid.uuid4())
    run_date = ingestion_date or datetime.now(UTC).date()

    title, values = _fetch_sheet_values(client, spreadsheet_id)
    if len(values) < 2:
        logger.warning("google_sheets.%s ('%s'): no data rows found", entity, title)
        return {"entity": entity, "row_count": 0, "skipped": True}

    content_hash = compute_content_hash(values)
    if not full_refresh:
        saved = watermark_store.get("google_sheets", entity)
        if saved and saved.get("content_hash") == content_hash:
            logger.info(
                "google_sheets.%s: content hash unchanged (%s...) — skipping upload",
                entity,
                content_hash[:12],
            )
            return {"entity": entity, "row_count": 0, "skipped": True, "content_hash": content_hash}

    headers = sanitize_headers(values[0])
    num_cols = len(headers)

    # Pad/trim ragged rows so every row matches the header length, and convert "" -> None
    normalized_rows = []
    for raw_row in values[1:]:
        padded = list(raw_row[:num_cols]) + [""] * max(0, num_cols - len(raw_row))
        normalized_rows.append([cell if cell != "" else None for cell in padded])

    df = pd.DataFrame(normalized_rows, columns=headers, dtype="string")

    upload_result = writer.write(
        df,
        source_system="google_sheets",
        entity=entity,
        filename=entity,
        batch_id=run_batch_id,
        ingestion_date=run_date,
    )

    watermark_store.save(
        "google_sheets",
        entity,
        {
            "spreadsheet_id": spreadsheet_id,
            "spreadsheet_title": title,
            "content_hash": content_hash,
            "last_row_count": len(df),
            "last_batch_id": run_batch_id,
        },
    )

    return {
        "entity": entity,
        "skipped": False,
        "content_hash": content_hash,
        **upload_result,
    }


def extract_all_google_sheets(
    *,
    full_refresh: bool = False,
    batch_id: str | None = None,
    ingestion_date: date | None = None,
) -> list[dict[str, Any]]:
    """Extract all 4 CDEBite Google Sheets sharing one authenticated client."""
    settings = get_settings()
    client = build_gspread_client()
    writer = RawS3ParquetWriter()
    watermark_store = S3WatermarkStore()
    run_batch_id = batch_id or str(uuid.uuid4())

    results: list[dict[str, Any]] = []
    for entity, sheet_id in settings.gsheet_sources.items():
        results.append(
            extract_google_sheet(
                entity,
                sheet_id,
                client=client,
                writer=writer,
                watermark_store=watermark_store,
                full_refresh=full_refresh,
                batch_id=run_batch_id,
                ingestion_date=ingestion_date,
            )
        )
    return results


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Extract CDEBite Google Sheets to Raw S3.")
    parser.add_argument("--entity", help="Extract a single Google Sheet entity (default: all 4)")
    parser.add_argument("--full-refresh", action="store_true", help="Ignore content hash and re-upload")
    args = parser.parse_args()

    settings = get_settings()
    if args.entity:
        if args.entity not in settings.gsheet_sources:
            raise SystemExit(f"Unknown entity '{args.entity}'. Choices: {list(settings.gsheet_sources)}")
        results = [
            extract_google_sheet(
                args.entity,
                settings.gsheet_sources[args.entity],
                full_refresh=args.full_refresh,
            )
        ]
    else:
        results = extract_all_google_sheets(full_refresh=args.full_refresh)

    for res in results:
        print(res)


if __name__ == "__main__":
    main()