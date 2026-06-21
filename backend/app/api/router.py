from fastapi import APIRouter

from app.api.endpoints.articles import router as articles_router
from app.api.endpoints.auth import router as auth_router
from app.api.endpoints.dashboard import router as dashboard_router
from app.api.endpoints.data_availability import router as data_availability_router
from app.api.endpoints.health import router as health_router
from app.api.endpoints.imports import router as imports_router
from app.api.endpoints.risks import router as risks_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(imports_router, tags=["imports"])
api_router.include_router(articles_router, tags=["articles"])
api_router.include_router(risks_router, tags=["risks"])
api_router.include_router(data_availability_router, tags=["data-availability"])
api_router.include_router(dashboard_router, tags=["dashboard"])
