"""Failure notification callback for CDEBite Airflow tasks."""

from __future__ import annotations

import json
import logging
import os
from typing import Any
from urllib import request

logger = logging.getLogger(__name__)


def notify_task_failure(context: dict[str, Any]) -> None:
    """Log structured failure details and post to ALERT_WEBHOOK_URL if configured."""
    ti = context.get("task_instance")
    dag_id = ti.dag_id if ti else "unknown_dag"
    task_id = ti.task_id if ti else "unknown_task"
    run_id = context.get("run_id", "unknown_run")
    logical_date = str(context.get("logical_date", "unknown_date"))
    exception = str(context.get("exception", "No exception details"))
    log_url = ti.log_url if ti else ""

    message = (
        f"[CDEBite Pipeline Alert] Task FAILED\n"
        f"• DAG: {dag_id}\n"
        f"• Task: {task_id}\n"
        f"• Run ID: {run_id}\n"
        f"• Logical Date: {logical_date}\n"
        f"• Error: {exception}\n"
        f"• Logs: {log_url}"
    )
    logger.error(message)

    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return

    payload = json.dumps({"text": message, "content": message}).encode("utf-8")
    req = request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=10) as resp:
            logger.info("Sent failure alert webhook (HTTP %s)", resp.status)
    except Exception as exc:
        logger.warning("Failed to send failure alert webhook: %s", exc) 