import uuid
from fastapi import APIRouter, Depends, Request

from app.core.errors import DocumentNotFoundError, JobNotFoundError, MissingGeminiKeyError
from app.core.security import get_optional_gemini_key
from app.schemas.job import (
    CramPackJobRequest,
    JobCreatedResponse,
    JobStatusResponse,
    SummaryJobRequest,
)

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def _ensure_gemini_key(request: Request, x_gemini_key: str | None) -> None:
    if x_gemini_key or request.app.state.settings.gemini_api_key.strip():
        return
    raise MissingGeminiKeyError()


@router.post("/cram-pack", response_model=JobCreatedResponse, status_code=202)
async def create_cram_pack_job(
    payload: CramPackJobRequest,
    request: Request,
    x_gemini_key: str | None = Depends(get_optional_gemini_key),
) -> JobCreatedResponse:
    _ensure_gemini_key(request, x_gemini_key)
    repo = request.app.state.repo
    doc = await repo.get_document(payload.doc_id)
    if doc is None:
        raise DocumentNotFoundError(payload.doc_id)
    chunks = await repo.get_chunks(payload.doc_id)

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    job_type = "cram_pack_study" if payload.mode == "study_material" else "cram_pack_bank"
    await repo.create_job(job_id, payload.doc_id, job_type, payload.model_dump())

    runner = request.app.state.job_runner
    if payload.mode == "study_material":
        service = request.app.state.study_pack_service
        runner.submit(
            job_id,
            lambda on_progress: service.build_pack(
                doc,
                chunks,
                title=payload.title,
                target_questions=payload.target_questions,
                learner_profile=payload.learner_profile,
                model=payload.model,
                api_key_override=x_gemini_key,
                on_progress=on_progress,
            ),
        )
    else:
        service = request.app.state.bank_pack_service
        runner.submit(
            job_id,
            lambda on_progress: service.build_pack(
                doc,
                chunks,
                title=payload.title,
                learner_profile=payload.learner_profile,
                model=payload.model,
                api_key_override=x_gemini_key,
                on_progress=on_progress,
            ),
        )

    return JobCreatedResponse(job_id=job_id, doc_id=payload.doc_id, job_type=job_type, status="queued")


@router.post("/summary", response_model=JobCreatedResponse, status_code=202)
async def create_summary_job(
    payload: SummaryJobRequest,
    request: Request,
    x_gemini_key: str | None = Depends(get_optional_gemini_key),
) -> JobCreatedResponse:
    _ensure_gemini_key(request, x_gemini_key)
    repo = request.app.state.repo
    doc = await repo.get_document(payload.doc_id)
    if doc is None:
        raise DocumentNotFoundError(payload.doc_id)
    chunks = await repo.get_chunks(payload.doc_id)

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    await repo.create_job(job_id, payload.doc_id, "summary", payload.model_dump())

    service = request.app.state.summary_service
    request.app.state.job_runner.submit(
        job_id,
        lambda on_progress: service.run_summary(
            chunks,
            model=payload.model,
            api_key_override=x_gemini_key,
            on_progress=on_progress,
        ),
    )
    return JobCreatedResponse(job_id=job_id, doc_id=payload.doc_id, job_type="summary", status="queued")


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str, request: Request) -> JobStatusResponse:
    repo = request.app.state.repo
    job = await repo.get_job(job_id)
    if job is None:
        raise JobNotFoundError(job_id)
    return JobStatusResponse(**job)
