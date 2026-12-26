import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, log_event, request_id_ctx
from app.llm.client import GeminiAsyncClient
from app.services.bank_pack_service import BankPackService
from app.services.document_service import DocumentService
from app.services.job_runner import JobRunner
from app.services.remediation_service import RemediationService
from app.services.study_pack_service import StudyPackService
from app.services.summary_service import SummaryService
from app.storage.database import connect_sqlite, init_db
from app.storage.file_store import FileStore
from app.storage.repository import TutorRepository

logger = logging.getLogger("smart_tutor.api")


def create_app(
    settings_override: Settings | None = None,
    db_path_override: str | None = None,
    llm_client_override: GeminiAsyncClient | None = None,
) -> FastAPI:
    settings = settings_override or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db_target = db_path_override or str(settings.db_path)
        conn = connect_sqlite(db_target)
        init_db(conn)
        repo = TutorRepository(conn)
        file_store = FileStore(settings.markdown_dir, settings.assets_dir)
        llm_client = llm_client_override or GeminiAsyncClient(settings)
        job_runner = JobRunner(repo)

        recovered = await repo.mark_stale_jobs_failed()
        if recovered:
            log_event(logger, "recovered_stale_jobs", count=recovered)

        app.state.settings = settings
        app.state.db_conn = conn
        app.state.repo = repo
        app.state.file_store = file_store
        app.state.llm_client = llm_client
        app.state.job_runner = job_runner
        app.state.document_service = DocumentService(settings, repo, file_store, llm_client)
        app.state.summary_service = SummaryService(llm_client)
        app.state.study_pack_service = StudyPackService(settings, llm_client)
        app.state.bank_pack_service = BankPackService(settings, llm_client)
        app.state.remediation_service = RemediationService(repo, llm_client)

        log_event(logger, "service_started", version=settings.app_version, db=db_target)
        try:
            yield
        finally:
            await job_runner.shutdown()
            if llm_client_override is None:
                llm_client.close()
            conn.close()
            log_event(logger, "service_stopped")

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="CortexPrep API — AI Knowledge Ingestion, Pack Generation & Remediation Engine for CramEngine (.cram.json v1.0)",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            log_event(
                logger,
                "http_request",
                method=request.method,
                path=request.url.path,
                latency_ms=latency_ms,
            )
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                    "request_id": request_id_ctx.get(),
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Dữ liệu đầu vào không hợp lệ.",
                    "details": {"errors": exc.errors()},
                    "request_id": request_id_ctx.get(),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Đã xảy ra lỗi nội bộ trên server.",
                    "details": {},
                    "request_id": request_id_ctx.get(),
                }
            },
        )

    app.include_router(api_router)
    return app


app = create_app()
