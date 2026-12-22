# CDEBite Unified Data Platform

A multi-source ELT platform and dimensional analytics warehouse for **CDEBite**, an on-demand food delivery business operating in Lisbon, Porto, Braga and Coimbra, Portugal.

The platform consolidates transactional, telemetry and operational data into a tested Snowflake warehouse, with orchestration, infrastructure as code and CI/CD.

## Architecture

```text
[Sources]
  ├── Supabase PostgreSQL (6 transactional tables; credentials via AWS SSM Parameter Store)
  ├── Source AWS S3 (62 Hive-partitioned Parquet files: app_events, driver_gps_pings)
  └── Google Sheets (4 commercial and operational trackers, via GCP Service Account)
            │
            ▼  Python extractors (incremental watermarks, ETag manifests, SHA-256 content hashes)
[Raw Data Lake: AWS S3, Snappy Parquet]
  └── s3://<raw-lake>/raw/<source>/<entity>/ingestion_date=YYYY-MM-DD/*.parquet
      (metadata: _ingested_at, _source_system, _batch_id)
            │
            ▼  Snowflake temporary stage, INFER_SCHEMA, idempotent COPY INTO
[Data Warehouse: Snowflake + dbt]
  ├── RAW          12 tables (235,793 rows)
  ├── STAGING      12 views: cleaning, typing, deduplication, JSON parsing
  ├── INTERMEDIATE  4 views: payment rollups, SCD2 contracts, Haversine delivery metrics, unit economics
  └── MARTS         7 tables: dim_users, dim_restaurants, dim_couriers, dim_promos,
                    fct_orders, fct_order_items, fct_funnel_events
            │
            ▼
[Orchestration, Infrastructure and CI/CD]
  ├── Apache Airflow: Dockerised ELT DAG with TaskGroups, retries, idempotency and failure alerts
  ├── Terraform: S3 remote state with lockfile; modular AWS S3 and Snowflake RBAC/network resources
  └── GitHub Actions: CI (Ruff, Pytest + Moto, Terraform validate); CD (build and push to Docker Hub)
```

## Technology Stack

| Layer | Tools |
|---|---|
| Ingestion | Python 3.12 (`uv`), `boto3`, `psycopg2`, `pyarrow`, `pandas`, `gspread`, `pydantic-settings`, `tenacity` |
| Raw data lake | AWS S3 (encryption, versioning, HTTPS-only bucket policy, lifecycle rules) |
| Warehouse and modelling | Snowflake (key-pair JWT authentication), `dbt-snowflake` (23 models, 55 data tests) |
| Orchestration and containers | Apache Airflow 2.10, Docker (`emeri1/cdebite-data-platform:latest`) |
| Infrastructure as code | Terraform (`>= 1.10`), S3 remote state backend with native lockfile |
| Testing and CI/CD | `pytest`, `moto`, `ruff`, GitHub Actions, Docker Hub |

## Data Quality Handling

| Issue | Resolution |
|---|---|
| Duplicate telemetry | Removed 832 duplicate `ping_id` records from `driver_gps_pings` using `QUALIFY ROW_NUMBER()`. |
| Inconsistent foreign keys | Normalised uppercase, `#`-prefixed refund `order_id` values in `support_refunds_disputes`; a custom dbt test confirms no orphaned refunds. |
| Inconsistent casing and whitespace | Standardised promo codes (for example, `save20` to `SAVE20`), emails, cities and statuses across sources. |
| Malformed spreadsheet headers and dates | Repaired a blank column header in `marketing_campaigns_promos` (`''` → `col_0` → `campaign_id`) and parsed single-digit hour timestamps (`2026-10-02 4:36`). |
| Payment retries and contract history | Aggregated 17,327 payment attempts to 15,500 orders and joined time-bounded (SCD Type 2) commission contracts without fan-out. |
| Hive partition recovery | Extracted `year/month/day` from S3 object keys and parsed nested `event_properties` JSON (`cart_value`, `item_count`). |

## Repository Structure

```text
├── .github/workflows/   # CI (lint, pytest, terraform validate) and CD (Docker Hub push)
├── dags/                # Airflow DAG (cdebite_elt_pipeline) and failure alert callbacks
├── dbt/                 # dbt-snowflake project (staging, intermediate, marts, macros, tests)
├── docker/              # Dockerfile (isolated dbt venv) and local docker-compose.yml
├── docs/                # Executive insights and recommendations
├── ingestion/           # Extractors (postgres, s3, google_sheets) and Snowflake loader
├── scripts/             # Read-only source discovery and profiling utility
├── terraform/           # Remote state bootstrap, AWS S3 and Snowflake modules, environments
└── tests/               # Offline unit tests (pytest + moto)
```

## Getting Started

### 1. Configure environment and credentials

```bash
cp .env.example .env
# Populate AWS, Google Sheets ID and Snowflake variables in .env
# Place the gitignored service-account.json and rsa_key.pem in the repository root
uv sync --python 3.12 --extra dev --extra warehouse
```

### 2. Provision infrastructure

```bash
set -a && source .env && set +a
cd terraform/bootstrap && terraform init && terraform apply
cd ../environments/dev && terraform init && terraform apply
cd ../../..   # return to the repository root
```

### 3. Run the pipeline

```bash
# Option A: Airflow and Postgres via Docker Compose
docker compose -f docker/docker-compose.yml up -d
# Open http://localhost:8080 and trigger `cdebite_elt_pipeline`

# Option B: run individual stages from the CLI
uv run python -m ingestion.postgres.extractor
uv run python -m ingestion.s3.extractor
uv run python -m ingestion.google_sheets.extractor
uv run python -m ingestion.snowflake.loader
uv run dbt build --project-dir dbt --profiles-dir dbt
```

### 4. Run tests and linting

```bash
uv run ruff check ingestion/ dags/ tests/ scripts/
uv run pytest
```

## Business Insights

See [`docs/business_insights.md`](docs/business_insights.md) for city-level contribution margin, delivery SLA root causes, promotion spend and clickstream instrumentation recommendations.