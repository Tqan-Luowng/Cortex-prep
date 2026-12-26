from fastapi import APIRouter, Depends, Request

from app.core.security import get_optional_gemini_key
from app.schemas.remediation import ExplainWrongRequest, ExplainWrongResponse

router = APIRouter(prefix="/remediation", tags=["Remediation"])


@router.post("/explain-wrong", response_model=ExplainWrongResponse)
async def explain_wrong(
    payload: ExplainWrongRequest,
    request: Request,
    x_gemini_key: str | None = Depends(get_optional_gemini_key),
) -> ExplainWrongResponse:
    service = request.app.state.remediation_service
    return await service.explain_wrong_items(payload, api_key_override=x_gemini_key)
