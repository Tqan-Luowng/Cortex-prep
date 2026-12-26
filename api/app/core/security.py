import secrets
from fastapi import Header, Request
from app.core.errors import UnauthorizedError


def verify_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    settings = request.app.state.settings
    if not settings.auth_enabled:
        return
    if not settings.internal_api_key or not x_api_key:
        raise UnauthorizedError()
    if not secrets.compare_digest(x_api_key, settings.internal_api_key):
        raise UnauthorizedError()


def get_optional_gemini_key(
    x_gemini_key: str | None = Header(default=None, alias="X-Gemini-Key"),
) -> str | None:
    if x_gemini_key and x_gemini_key.strip():
        return x_gemini_key.strip()
    return None
