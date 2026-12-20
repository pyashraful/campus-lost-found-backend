from fastapi import APIRouter

from app.api.v1.admin.controllers import router as admin_router
from app.api.v1.auth.controllers import router as auth_router
from app.api.v1.claims.controllers import router as claims_router
from app.api.v1.health.controllers import router as health_router
from app.api.v1.notifications.controllers import router as notifications_router
from app.api.v1.reports.controllers import router as reports_router
from app.api.v1.users.controllers import router as users_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(reports_router)
router.include_router(notifications_router)
router.include_router(claims_router)
router.include_router(admin_router)
