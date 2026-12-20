FROM apache/airflow:2.10.5-python3.12

USER airflow

# install ingestion python dependencies
RUN pip install --no-cache-dir \
    "boto3>=1.35.0" \
    "google-auth>=2.35.0" \
    "gspread>=6.1.0" \
    "pandas>=2.2.0" \
    "psycopg2-binary>=2.9.9" \
    "pyarrow>=18.0.0" \
    "pydantic-settings>=2.6.0" \
    "python-dotenv>=1.0.1" \
    "tenacity>=9.0.0" \
    "snowflake-connector-python>=3.12.0" \
    "cryptography>=43.0.0"

# install dbt-snowflake in an isolated virtual enviroment to avoid airflow dependency
RUN python -m venv /opt/airflow/dbt_venv && \
    /opt/airflow/dbt_venv/bin/pip install --no-cache-dir "dbt-snowflake>=1.9.0"

# package all project code in reproducible image (ingestion, DAGs, dbt)
COPY --chown=airflow:root ingestion/ /opt/airflow/ingestion/
COPY --chown=airflow:root dags/ /opt/airflow/dags/
COPY --chown=airflow:root dbt/ /opt/airflow/dbt/

ENV PYTHONPATH="/opt/airflow"
ENV DBT_BIN="/opt/airflow/dbt_venv/bin/dbt"