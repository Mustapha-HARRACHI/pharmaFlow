from fastapi import APIRouter, Depends

from app.api.dependencies.auth import get_current_user
from app.api.endpoints.articles import router as articles_router
from app.api.endpoints.audit_logs import router as audit_logs_router
from app.api.endpoints.auth import router as auth_router
from app.api.endpoints.dashboard import router as dashboard_router
from app.api.endpoints.data_availability import router as data_availability_router
from app.api.endpoints.exports import router as exports_router
from app.api.endpoints.health import router as health_router
from app.api.endpoints.imports import router as imports_router
from app.api.endpoints.risks import router as risks_router
from app.api.endpoints.settings import router as settings_router
from app.api.endpoints.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(users_router, tags=["users"])
api_router.include_router(settings_router, tags=["settings"])
api_router.include_router(audit_logs_router, tags=["audit-logs"])
authenticated_dependencies = [Depends(get_current_user)]
api_router.include_router(
    imports_router,
    tags=["imports"],
    dependencies=authenticated_dependencies,
)
api_router.include_router(
    articles_router,
    tags=["articles"],
    dependencies=authenticated_dependencies,
)
api_router.include_router(
    risks_router,
    tags=["risks"],
    dependencies=authenticated_dependencies,
)
api_router.include_router(
    data_availability_router,
    tags=["data-availability"],
    dependencies=authenticated_dependencies,
)
api_router.include_router(
    dashboard_router,
    tags=["dashboard"],
    dependencies=authenticated_dependencies,
)
api_router.include_router(
    exports_router,
    tags=["exports"],
    dependencies=authenticated_dependencies,
)
