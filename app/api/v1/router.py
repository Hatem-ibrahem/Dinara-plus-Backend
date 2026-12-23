from fastapi import APIRouter
from app.api.v1.endpoints import (admin, auth, capacity, files, listings, messages, notifications, oem, orders,
                                  organizations, public, rfqs, scrap)

router = APIRouter(prefix="/api/v1")
for module in (auth, public, organizations, listings, rfqs, oem, capacity, scrap, messages, orders, notifications,
               files, admin):
    router.include_router(module.router)
