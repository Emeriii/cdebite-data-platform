"""Centralized configuration for CDEBite ingestion pipelines."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Environment
    environment: str = "dev"

    # AWS
    aws_default_region: str = "eu-central-1"
    source_s3_bucket: str = "cde-capstone-project"
    source_s3_prefix: str = "cdebite/"
    ssm_supabase_param: str = "/production/supabase/database/credentials"
    raw_lake_s3_bucket: str = "group-10-david-emeri-cdebite-raw-dev"

    # Google Sheets
    google_service_account_file: Path = Path("./service-account.json")
    gsheet_restaurant_contracts_id: str = ""
    gsheet_support_refunds_id: str = ""
    gsheet_courier_shifts_id: str = ""
    gsheet_marketing_promos_id: str = ""

    @property
    def gsheet_sources(self) -> dict[str, str]:
        """Map logical entity names to their Google Spreadsheet IDs."""
        return {
            "restaurant_commission_contracts": self.gsheet_restaurant_contracts_id,
            "support_refunds_disputes": self.gsheet_support_refunds_id,
            "courier_shifts_incentives": self.gsheet_courier_shifts_id,
            "marketing_campaigns_promos": self.gsheet_marketing_promos_id,
        }
    gsheet_marketing_promos_id: str = ""

    # AWS credentials (used only for session-scoped Snowflake Temporary Stage)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""

    # Snowflake
    snowflake_organization_name: str = ""
    snowflake_account_name: str = ""
    snowflake_user: str = ""
    snowflake_role: str = "ACCOUNTADMIN"
    snowflake_warehouse: str = "CDEBITE_WH_DEV"
    snowflake_database: str = "CDEBITE_DEV"
    snowflake_schema: str = "RAW"
    snowflake_private_key_path: Path = Path("./rsa_key.pem")


    @property
    def snowflake_account(self) -> str:
        """Combined ORG-ACCOUNT identifier expected by snowflake-connector-python."""
        return f"{self.snowflake_organization_name}-{self.snowflake_account_name}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()