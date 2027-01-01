import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any

from app.database import SessionFactory, engine
from app.domains.escrow import service as escrow_service
from app.domains.fraud import service as fraud_service
from app.domains.matching import service as matching_service
from app.domains.payments import service as payments_service
from app.workers.celery_app import celery_app

logger = logging.getLogger("goan.workers")


def _run(coro_factory: Callable[..., Coroutine[Any, Any, Any]]) -> Any:
    async def runner() -> Any:
        from app.redis_client import close_redis

        try:
            async with SessionFactory() as db:
                return await coro_factory(db)
        finally:
            await engine.dispose()
            await close_redis()

    return asyncio.run(runner())


@celery_app.task(name="app.workers.tasks.release_wallet_pending", bind=True, max_retries=5)
def release_wallet_pending(self) -> int:
    try:
        return _run(payments_service.release_pending_balances)
    except Exception as exc:
        raise self.retry(exc=exc) from exc


@celery_app.task(name="app.workers.tasks.daily_reconciliation", bind=True, max_retries=5)
def daily_reconciliation(self) -> str:
    try:
        report = _run(payments_service.run_daily_reconciliation)
        return report.report_date.isoformat()
    except Exception as exc:
        raise self.retry(exc=exc) from exc


@celery_app.task(name="app.workers.tasks.scan_off_app_signals")
def scan_off_app_signals() -> int:
    flagged = _run(fraud_service.scan_off_app_payment_signals)
    return len(flagged)


@celery_app.task(name="app.workers.tasks.process_escrow_refunds", bind=True, max_retries=5)
def process_escrow_refunds(self) -> int:
    try:
        return _run(escrow_service.process_due_refunds)
    except Exception as exc:
        raise self.retry(exc=exc) from exc


@celery_app.task(name="app.workers.tasks.expire_stale_matching")
def expire_stale_matching() -> int:
    return _run(matching_service.expire_stale_matching_trips)


@celery_app.task(name="app.workers.tasks.expire_stale_approvals")
def expire_stale_approvals() -> int:
    from app.domains.approvals import service as approvals_service

    async def run(db):
        return await approvals_service.expire_due(db)

    return _run(run)


@celery_app.task(name="app.workers.tasks.close_stale_chat_conversations")
def close_stale_chat_conversations() -> int:
    from app.domains.chat import service as chat_service

    async def run(db):
        return await chat_service.close_stale_trip_conversations(db)

    return _run(run)


@celery_app.task(name="app.workers.tasks.escalate_overdue_tickets")
def escalate_overdue_tickets() -> int:
    from app.domains.support import service as support_service

    async def run(db):
        return await support_service.escalate_overdue(db)

    return _run(run)


@celery_app.task(name="app.workers.tasks.release_offline_agent_tickets")
def release_offline_agent_tickets() -> int:
    from app.domains.support import service as support_service

    async def run(db):
        return await support_service.release_offline_agents(db)

    return _run(run)


@celery_app.task(name="app.workers.tasks.purge_orphan_attachments")
def purge_orphan_attachments() -> int:
    from app.domains.chat import service as chat_service

    async def run(db):
        return await chat_service.purge_orphan_attachments(db)

    return _run(run)


@celery_app.task(name="app.workers.tasks.deliver_chat_push")
def deliver_chat_push(message_id: str, user_id: str) -> int:
    import uuid as _uuid

    from app.domains.chat import service as chat_service

    async def run(db):
        return await chat_service.deliver_offline_push(
            db, _uuid.UUID(message_id), _uuid.UUID(user_id)
        )

    return _run(run)


@celery_app.task(name="app.workers.tasks.anonymize_expired_chat")
def anonymize_expired_chat() -> int:
    from app.domains.chat import service as chat_service
    from app.domains.company.marketing import inbox

    async def run(db):
        hidden = await chat_service.anonymize_expired_conversations(db)
        await inbox.purge(db)
        return hidden

    return _run(run)


@celery_app.task(name="app.workers.tasks.keep_zalo_token")
def keep_zalo_token() -> bool:
    from app.integrations import zalo

    async def run(_db):
        return await zalo.keep_warm()

    return _run(run)


@celery_app.task(name="app.workers.tasks.shrink_handover_photos")
def shrink_handover_photos(trip_id: str) -> int:
    from uuid import UUID

    from app.domains.safety import service as safety_service

    async def run(db):
        return await safety_service.shrink_photos(db, UUID(trip_id))

    return _run(run)


@celery_app.task(name="app.workers.tasks.purge_selfie_evidence")
def purge_selfie_evidence() -> int:
    from app.domains.fraud import selfie

    async def run(db):
        return await selfie.purge_evidence(db)

    return _run(run)


@celery_app.task(name="app.workers.tasks.dispatch_scheduled_trips")
def dispatch_scheduled_trips() -> int:
    from app.domains.trips import service as trips_service
    from app.redis_client import close_redis, get_redis

    async def job(db):
        try:
            return await trips_service.dispatch_due_scheduled(db, get_redis())
        finally:
            await close_redis()

    return _run(job)


@celery_app.task(name="app.workers.tasks.remind_company_papers")
def remind_company_papers() -> int:
    from app.core import alerts
    from app.domains.company import service as company_service

    lines = _run(company_service.due_reminders)
    if lines:
        alerts.notice("[GoAn] Giấy tờ công ty sắp hết hạn", lines)
    return len(lines)


@celery_app.task(name="app.workers.tasks.remind_inspections")
def remind_inspections() -> int:
    from app.domains.users import reminders

    return _run(reminders.remind_inspections)


@celery_app.task(name="app.workers.tasks.check_server_health")
def check_server_health() -> int:
    from app.core import alerts, watch

    problems = watch.problems()
    if problems:
        logger.error("server_health problems=%d", len(problems))
        alerts.notice("[GoAn] Máy chủ cần được xem", problems)
    return len(problems)


@celery_app.task(name="app.workers.tasks.publish_posts")
def publish_posts() -> int:
    from app.domains.company.marketing import posts

    return _run(posts.publish_due)


@celery_app.task(name="app.workers.tasks.sync_company_ledger")
def sync_company_ledger() -> int:
    from app.domains.company import ledger

    return _run(ledger.sync)


@celery_app.task(name="app.workers.tasks.send_offers")
def send_offers() -> int:
    from app.domains.company.marketing import campaigns

    return _run(campaigns.send_due)


@celery_app.task(name="app.workers.tasks.refresh_post_stats")
def refresh_post_stats() -> int:
    from app.domains.company.marketing import posts

    return _run(posts.refresh_stats)
