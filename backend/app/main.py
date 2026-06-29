from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.services.article_service import ARTICLE_IMAGE_UPLOAD_DIR
from app.services.auth_service import AVATAR_UPLOAD_DIR

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Hospital central-pharmacy decision-support backend.",
)

cors_origins = [origin.strip() for origin in settings.cors_allow_origins.split(",") if origin.strip()]
if not cors_origins:
    cors_origins = ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

AVATAR_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ARTICLE_IMAGE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount(
    "/static/uploads/avatars",
    StaticFiles(directory=AVATAR_UPLOAD_DIR),
    name="uploaded_avatars",
)
app.mount(
    "/static/article-images",
    StaticFiles(directory=ARTICLE_IMAGE_UPLOAD_DIR),
    name="article_images",
)


@app.exception_handler(AppException)
async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.include_router(api_router, prefix=settings.api_v1_prefix)
