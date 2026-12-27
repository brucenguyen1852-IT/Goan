from __future__ import annotations

import logging
from typing import Any

from app.core.logging import log_event
from app.workers.celery_app import celery_app

logger = logging.getLogger("goan.queue")


def enqueue(task_name: str, *args: Any, countdown: int = 0) -> bool:
    try:
        celery_app.send_task(task_name, args=list(args), countdown=countdown, retry=False)
        return True
    except Exception:
        log_event(logger, "enqueue_failed", task=task_name)
        return False
