import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.api.router import api
from app.core.config import settings
from app.core.errors import http_error_handler, unexpected_error_handler
from app.db.database import initialize_database
from app.repositories.run_repository import run_repository

logging.basicConfig(level=logging.DEBUG if settings.debug_enabled else logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("scholarflow")
@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    run_repository.fail_interrupted()
    yield

app = FastAPI(title=settings.app_name, description="AI-powered academic assignment assistant", version="1.0.0", lifespan=lifespan)
app.mount("/api/v1/assets", StaticFiles(directory=settings.export_assets_dir, check_dir=False), name="export-assets")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(StarletteHTTPException, http_error_handler)
app.add_exception_handler(Exception, unexpected_error_handler)
app.include_router(api, prefix="/api/v1")

@app.get("/")
async def root(): return {"name": settings.app_name, "status": "running", "docs": "/docs"}

@app.get("/health")
async def health(): return {"status": "healthy"}
