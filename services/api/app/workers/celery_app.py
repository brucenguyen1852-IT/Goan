from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging, task_failure

from app.config import settings

celery_app = Celery(
    "goan",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_retry_delay=30,
    task_max_retries=5,
    broker_connection_timeout=1.0,
    broker_connection_retry_on_startup=False,
    broker_transport_options={"socket_connect_timeout": 1, "socket_timeout": 1},
)

celery_app.conf.beat_schedule = {
    "release-wallet-pending": {
        "task": "app.workers.tasks.release_wallet_pending",
        "schedule": crontab(minute="*/15"),
    },
    "dispatch-scheduled-trips": {
        "task": "app.workers.tasks.dispatch_scheduled_trips",
        "schedule": 60.0,
    },
    "expire-stale-matching": {
        "task": "app.workers.tasks.expire_stale_matching",
        "schedule": 60.0,
    },
    "daily-reconciliation": {
        "task": "app.workers.tasks.daily_reconciliation",
        "schedule": crontab(hour=1, minute=0),
    },
    "scan-off-app-signals": {
        "task": "app.workers.tasks.scan_off_app_signals",
        "schedule": crontab(hour=2, minute=0),
    },
    "expire-stale-approvals": {
        "task": "app.workers.tasks.expire_stale_approvals",
        "schedule": crontab(minute="*/30"),
    },
    "close-stale-chat": {
        "task": "app.workers.tasks.close_stale_chat_conversations",
        "schedule": crontab(minute=30),
    },
    "escalate-overdue-tickets": {
        "task": "app.workers.tasks.escalate_overdue_tickets",
        "schedule": crontab(minute="*"),
    },
    "release-offline-agent-tickets": {
        "task": "app.workers.tasks.release_offline_agent_tickets",
        "schedule": crontab(minute="*/5"),
    },
    "purge-orphan-attachments": {
        "task": "app.workers.tasks.purge_orphan_attachments",
        "schedule": crontab(hour=4, minute=0),
    },
    "anonymize-expired-chat": {
        "task": "app.workers.tasks.anonymize_expired_chat",
        "schedule": crontab(hour=4, minute=30),
    },
    "keep-zalo-token": {
        "task": "app.workers.tasks.keep_zalo_token",
        "schedule": crontab(hour="*/6", minute=20),
    },
    "purge-selfie-evidence": {
        "task": "app.workers.tasks.purge_selfie_evidence",
        "schedule": crontab(hour=4, minute=45),
    },
    "remind-company-papers": {
        "task": "app.workers.tasks.remind_company_papers",
        "schedule": crontab(hour=1, minute=5),
    },
    "remind-inspections": {
        "task": "app.workers.tasks.remind_inspections",
        "schedule": crontab(hour=2, minute=10),
    },
    "publish-posts": {
        "task": "app.workers.tasks.publish_posts",
        "schedule": 60.0,
    },
    "sync-company-ledger": {
        "task": "app.workers.tasks.sync_company_ledger",
        "schedule": 60.0,
    },
    "send-offers": {
        "task": "app.workers.tasks.send_offers",
        "schedule": 60.0,
    },
    "refresh-post-stats": {
        "task": "app.workers.tasks.refresh_post_stats",
        "schedule": crontab(hour="*/6", minute=40),
    },
    "check-server-health": {
        "task": "app.workers.tasks.check_server_health",
        "schedule": crontab(hour=1, minute=0),
    },
    "process-escrow-refunds": {
        "task": "app.workers.tasks.process_escrow_refunds",
        "schedule": crontab(hour=3, minute=0),
    },
}


@setup_logging.connect
def _logging(**_: object) -> None:
    from app.core import logging as core_logging

    core_logging.setup_logging()


@task_failure.connect
def _report_failure(sender=None, exception=None, **_: object) -> None:
    from app.core import alerts

    if exception is not None:
        alerts.report_sync(exception, f"job nền {getattr(sender, 'name', '?').rsplit('.', 1)[-1]}")
