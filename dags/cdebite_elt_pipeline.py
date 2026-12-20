"""Production Airflow DAG orchestrating CDEBite's end-to-end ELT pipeline.

WorkFlow:
    1. Extract raw data from Postgres (via SSM), Source S3, and 4 static Google Sheets -> Raw S3 Parquet
    2. Load Raw S3 Parquet -> Snowflake RAW schema (idempotent COPY INTO)
    3. Transform & test with dbt (staging -> intermediate -> marts -> data tests)
"""


from __future__ import annotations

import os
from datetime import date, datetime, timedelta

from airflow import DAG
from airflow.models.param import Param
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator
from airflow.utils.task_group import TaskGroup

from dags.task_groups.alerts import notify_task_failure

DBT_BIN = os.getenv("DBT_BIN", "dbt")
DBT_PROJECT_DIR = "/opt/airflow/dbt"
DBT_FLAGS = f"--project-dir {DBT_PROJECT_DIR} --profiles-dir {DBT_PROJECT_DIR}"


def _run_postgres_extract(ds: str, run_id: str, params: dict, **_) -> list[dict]:
    from ingestion.postgres.extractor import extract_all_postgres_tables

    return extract_all_postgres_tables(
        full_refresh=bool(params.get("full_refresh", False)),
        batch_id=run_id,
        ingestion_date=date.fromisoformat(ds),
    )


def _run_s3_extract(ds: str, run_id: str, params: dict, **_) -> list[dict]:
    from ingestion.s3.extractor import extract_all_s3_entities

    return extract_all_s3_entities(
        full_refresh=bool(params.get("full_refresh", False)),
        batch_id=run_id,
        ingestion_date=date.fromisoformat(ds),
    )


def _run_gsheets_extract(ds: str, run_id: str, params: dict, **_) -> list[dict]:
    from ingestion.google_sheets.extractor import extract_all_google_sheets

    return extract_all_google_sheets(
        full_refresh=bool(params.get("full_refresh", False)),
        batch_id=run_id,
        ingestion_date=date.fromisoformat(ds),
    )


def _run_snowflake_load(params: dict, **_) -> list[dict]:
    from ingestion.snowflake.loader import load_all_to_snowflake

    return load_all_to_snowflake(
        full_refresh=bool(params.get("full_refresh", False)),
    )


default_args = {
    "owner": "cdebite-data-engineering",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=15),
    "on_failure_callback": notify_task_failure,
}

with DAG(
    dag_id="cdebite_elt_pipeline",
    description="Unified multi-source ELT pipeline for CDEBite (S3 Raw Lake -> Snowflake -> dbt)",
    default_args=default_args,
    start_date=datetime(2026, 10, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    tags=["cdebite", "elt", "s3", "snowflake", "dbt"],
    params={
        "full_refresh": Param(
            default=False,
            type="boolean",
            description="When true, ignores watermarks and reloads all raw entities from scratch.",
        ),
    },
) as dag:
    with TaskGroup(group_id="extract_raw_to_s3") as extract_group:
        extract_postgres = PythonOperator(
            task_id="extract_postgres_tables",
            python_callable=_run_postgres_extract,
        )
        extract_s3 = PythonOperator(
            task_id="extract_s3_telemetry",
            python_callable=_run_s3_extract,
        )
        extract_gsheets = PythonOperator(
            task_id="extract_google_sheets",
            python_callable=_run_gsheets_extract,
        )

    with TaskGroup(group_id="load_s3_to_snowflake") as load_group:
        load_raw_tables = PythonOperator(
            task_id="load_raw_tables",
            python_callable=_run_snowflake_load,
        )

    with TaskGroup(group_id="dbt_transform_and_test") as dbt_group:
        dbt_staging = BashOperator(
            task_id="dbt_run_staging",
            bash_command=f"{DBT_BIN} run {DBT_FLAGS} --select staging",
        )
        dbt_intermediate = BashOperator(
            task_id="dbt_run_intermediate",
            bash_command=f"{DBT_BIN} run {DBT_FLAGS} --select intermediate",
        )
        dbt_marts = BashOperator(
            task_id="dbt_run_marts",
            bash_command=f"{DBT_BIN} run {DBT_FLAGS} --select marts",
        )
        dbt_test = BashOperator(
            task_id="dbt_test_all",
            bash_command=f"{DBT_BIN} test {DBT_FLAGS}",
        )

        dbt_staging >> dbt_intermediate >> dbt_marts >> dbt_test

    extract_group >> load_group >> dbt_group