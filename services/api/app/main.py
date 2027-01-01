import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy import text
from starlette.exceptions import HTTPException

from app.api import AUDIENCES, build_audience_routers
from app.config import settings
from app.core.audit_middleware import AuditMiddleware
from app.core.exceptions import NotFoundError, UnauthorizedError, register_exception_handlers
from app.core.idempotency import IdempotencyMiddleware
from app.core.logging import setup_logging
from app.core.metrics import MetricsMiddleware
from app.core.metrics import render as render_metrics
from app.core.middleware import RateLimitMiddleware
from app.core.observability import RequestIdMiddleware, setup_sentry, setup_tracing
from app.database import engine
from app.deps import reject_nul_path
from app.domains.approvals.router import router as approvals_router
from app.domains.auth.router import router as auth_router
from app.domains.calls.router import ops_router as ops_calls_router
from app.domains.calls.router import router as calls_router
from app.domains.chat.public_router import router as chat_file_router
from app.domains.chat.router import router as chat_router
from app.domains.company.accounting import router as accounting_router
from app.domains.company.files import router as company_files_router
from app.domains.company.invoice_router import router as invoices_router
from app.domains.company.marketing import inbox_router
from app.domains.company.marketing import page_router as marketing_page_router
from app.domains.company.marketing import public_router as marketing_public_router
from app.domains.company.marketing import rider_router as offers_router
from app.domains.company.marketing import router as marketing_router
from app.domains.company.payroll_router import router as payroll_router
from app.domains.company.router import router as company_router
from app.domains.contracts.router import router as contracts_router
from app.domains.escrow.router import router as escrow_router
from app.domains.fraud.driver_router import router as violations_router
from app.domains.fraud.router import router as fraud_router
from app.domains.geo.router import router as geo_router
from app.domains.iam.router import router as iam_router
from app.domains.incentives.router import router as incentives_router
from app.domains.loyalty.router import router as membership_router
from app.domains.matching.router import router as matching_router
from app.domains.matching.sweeper import run_forever as sweep_forever
from app.domains.notifications import service as notifications_service
from app.domains.notifications.router import router as notifications_router
from app.domains.onboarding.legal import info_router
from app.domains.onboarding.legal import router as legal_router
from app.domains.onboarding.router import ops_router as ops_onboarding_router
from app.domains.onboarding.router import public_router as onboarding_public_router
from app.domains.onboarding.router import router as onboarding_router
from app.domains.ops.finance_router import router as ops_finance_router
from app.domains.ops.risk_router import router as ops_risk_router
from app.domains.ops.router import router as ops_router
from app.domains.ops.system_router import router as ops_system_router
from app.domains.parties.router import ops_router as ops_parties_router
from app.domains.parties.router import page_router as party_page_router
from app.domains.parties.router import router as parties_router
from app.domains.partners.driver_points import page_router as qr_point_page_router
from app.domains.partners.driver_points import router as qr_points_router
from app.domains.partners.ops_router import router as ops_partners_router
from app.domains.partners.portal import page_router as partner_portal_router
from app.domains.partners.router import router as partners_router
from app.domains.payments.bank import public_router as bank_public_router
from app.domains.payments.bank import router as bank_router
from app.domains.payments.driver_bank import router as driver_bank_router
from app.domains.payments.router import router as payments_router
from app.domains.places.router import router as places_router
from app.domains.places.venues import ops_router as ops_venues_router
from app.domains.places.venues import public_router as venue_photo_router
from app.domains.places.venues import router as venues_router
from app.domains.pricing.ops_router import router as ops_pricing_router
from app.domains.pricing.router import router as pricing_router
from app.domains.promotions.router import ops_router as ops_promotions_router
from app.domains.promotions.router import router as promotions_router
from app.domains.promotions.router import vouchers_router
from app.domains.safety.ops_router import router as ops_safety_router
from app.domains.safety.public_router import page_router as track_page_router
from app.domains.safety.public_router import router as public_safety_router
from app.domains.safety.router import router as safety_router
from app.domains.site.api import router as site_api_router
from app.domains.site.layout import STATIC_DIR, SiteFiles
from app.domains.site.router import not_found_page
from app.domains.site.router import page_router as site_router
from app.domains.support.ops_router import chat_router as ops_chat_router
from app.domains.support.ops_router import router as ops_support_router
from app.domains.support.router import router as support_router
from app.domains.trips.router import ops_router as trips_ops_router
from app.domains.trips.router import router as trips_router
from app.domains.users.customers import router as customers_router
from app.domains.users.home_mode import router as home_mode_router
from app.domains.users.ops_router import router as ops_users_router
from app.domains.users.pickup_range import router as pickup_range_router
from app.domains.users.router import router as users_router
from app.domains.wallets.router import public_router as zalopay_public_router
from app.domains.wallets.router import router as payment_methods_router
from app.domains.weather.router import router as weather_router
from app.redis_client import close_redis, get_redis
from app.websocket.connection_manager import manager
from app.websocket.ops_fleet import broadcaster as fleet_broadcaster
from app.websocket.router import router as ws_router

logger = logging.getLogger("goan")


@asynccontextmanager
async def lifespan(app_: FastAPI):
    from app.config import assert_production_safe

    assert_production_safe(settings)
    setup_logging()
    sentry_on = setup_sentry()
    tracing_on = setup_tracing(app_)
    logger.info(
        "starting %s (env=%s, sentry=%s, otel=%s, metrics=%s)",
        settings.APP_NAME,
        settings.ENV,
        "on" if sentry_on else "off",
        "on" if tracing_on else "off",
        "on" if settings.METRICS_ENABLED else "off",
    )
    notifications_service.enable_background_push(True)
    sweeper = asyncio.create_task(sweep_forever()) if settings.MATCHING_SWEEP_SECONDS > 0 else None
    yield
    if sweeper is not None:
        sweeper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper
    notifications_service.enable_background_push(False)
    await fleet_broadcaster.shutdown()
    await manager.shutdown()
    await close_redis()
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
    dependencies=[Depends(reject_nul_path)],
)

app.add_middleware(AuditMiddleware)
app.add_middleware(IdempotencyMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestIdMiddleware)
if settings.METRICS_ENABLED:
    app.add_middleware(MetricsMiddleware)
register_exception_handlers(app)
app.add_exception_handler(HTTPException, not_found_page)

api = APIRouter(prefix=settings.API_V1_PREFIX)
for r in (
    auth_router,
    users_router,
    pricing_router,
    trips_router,
    trips_ops_router,
    matching_router,
    escrow_router,
    payments_router,
    partners_router,
    ops_partners_router,
    fraud_router,
    chat_router,
    support_router,
    notifications_router,
    iam_router,
    ops_support_router,
    ops_chat_router,
    ops_users_router,
    approvals_router,
    ops_router,
    ops_risk_router,
    ops_system_router,
    ops_finance_router,
    company_router,
    payroll_router,
    accounting_router,
    invoices_router,
    company_files_router,
    marketing_router,
    marketing_public_router,
    offers_router,
    inbox_router,
    customers_router,
    contracts_router,
    incentives_router,
    violations_router,
    promotions_router,
    ops_promotions_router,
    ops_pricing_router,
    vouchers_router,
    safety_router,
    ops_safety_router,
    public_safety_router,
    venues_router,
    ops_venues_router,
    venue_photo_router,
    places_router,
    home_mode_router,
    pickup_range_router,
    driver_bank_router,
    qr_points_router,
    calls_router,
    ops_calls_router,
    weather_router,
    geo_router,
    membership_router,
    parties_router,
    ops_parties_router,
    payment_methods_router,
    zalopay_public_router,
    info_router,
    chat_file_router,
    bank_router,
    bank_public_router,
    onboarding_router,
    ops_onboarding_router,
    onboarding_public_router,
    legal_router,
    site_api_router,
):
    api.include_router(r)

for route in api.routes:
    if isinstance(route, APIRoute) and route.name in AUDIENCES:
        route.deprecated = True

api_v2 = APIRouter(prefix=settings.API_V1_PREFIX)
for audience_router in build_audience_routers(
    [
        auth_router,
        users_router,
        pricing_router,
        trips_router,
        matching_router,
        escrow_router,
        payments_router,
        partners_router,
        fraud_router,
        chat_router,
        support_router,
        notifications_router,
        contracts_router,
        incentives_router,
        violations_router,
        promotions_router,
        vouchers_router,
        safety_router,
        venues_router,
        places_router,
        home_mode_router,
        pickup_range_router,
        driver_bank_router,
        qr_points_router,
        calls_router,
        weather_router,
        geo_router,
        membership_router,
        parties_router,
        payment_methods_router,
        info_router,
        bank_router,
        onboarding_router,
        offers_router,
        inbox_router,
    ]
).values():
    api_v2.include_router(audience_router)

app.include_router(api)
app.include_router(api_v2)
app.include_router(ws_router)
app.include_router(track_page_router)
app.include_router(qr_point_page_router)
app.include_router(party_page_router)
app.include_router(marketing_page_router)
app.include_router(partner_portal_router)
app.include_router(site_router)
app.mount("/static", SiteFiles(directory=STATIC_DIR), name="static")


@app.get("/health", tags=["ops"])
async def health() -> dict:
    """Liveness: tiến trình còn sống hay không. KHÔNG chạm DB/Redis.

    Load balancer và orchestrator dùng probe này để quyết định có restart container không —
    nếu nó phụ thuộc DB thì một sự cố DB sẽ khiến toàn bộ container bị restart vô ích.
    """
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.ENV}


@app.get("/ready", tags=["ops"])
async def ready(response: Response) -> dict:
    """Readiness: đủ điều kiện nhận traffic chưa (cần cả DB và Redis).

    Trả 503 khi chưa sẵn sàng để LB ngừng đẩy request vào instance này.
    """
    status: dict = {"database": "ok", "redis": "ok"}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        status["database"] = f"error: {type(exc).__name__}"
    try:
        await get_redis().ping()
    except Exception as exc:
        status["redis"] = f"error: {type(exc).__name__}"

    status["ready"] = status["database"] == "ok" and status["redis"] == "ok"
    if not status["ready"]:
        response.status_code = 503
    return status


@app.get("/metrics", tags=["ops"], include_in_schema=False)
async def metrics(request: Request) -> Response:
    if not settings.METRICS_ENABLED:
        raise NotFoundError("Số liệu đang tắt")
    if settings.METRICS_TOKEN and (
        request.headers.get("Authorization", "") != f"Bearer {settings.METRICS_TOKEN}"
    ):
        raise UnauthorizedError("Cần token để đọc số liệu")
    body, content_type = render_metrics()
    return Response(content=body, media_type=content_type)
