from app.domains.company.marketing import (
    banners,
    campaigns,
    channels,
    consent,
    inbox,
    links,
    posts,
    report,
)
from app.domains.company.marketing.base import page_router, public_router, rider_router, router
from app.domains.company.marketing.inbox import inbox_router

__all__ = [
    "banners",
    "campaigns",
    "channels",
    "consent",
    "inbox",
    "inbox_router",
    "links",
    "page_router",
    "posts",
    "public_router",
    "report",
    "rider_router",
    "router",
]
