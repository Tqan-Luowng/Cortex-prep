from fastapi import APIRouter, Request

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live")
async def health_live(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@router.get("/ready")
async def health_ready(request: Request) -> dict:
    settings = request.app.state.settings
    repo = request.app.state.repo
    db_ok = await repo.ping()
    has_gemini_key = bool(settings.gemini_api_key.strip())
    return {
        "status": "ready" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "gemini_key_configured": has_gemini_key,
        "default_model": settings.default_gemini_model,
    }
