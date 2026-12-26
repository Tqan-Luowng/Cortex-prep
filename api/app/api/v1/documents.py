from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse

from app.core.errors import AssetNotFoundError, DocumentNotFoundError
from app.core.security import get_optional_gemini_key
from app.schemas.document import (
    ChunkOut,
    DocumentDetail,
    DocumentExportBundle,
    DocumentSummary,
    IngestResponse,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/ingest", response_model=IngestResponse)
async def ingest_document(
    request: Request,
    file: UploadFile = File(...),
    x_gemini_key: str | None = Depends(get_optional_gemini_key),
) -> IngestResponse:
    file_bytes = await file.read()
    service = request.app.state.document_service
    saved = await service.ingest_bytes(
        filename=file.filename or "document",
        file_bytes=file_bytes,
        api_key_override=x_gemini_key,
    )
    return IngestResponse(**saved)


@router.get("", response_model=list[DocumentSummary])
async def list_documents(request: Request) -> list[DocumentSummary]:
    repo = request.app.state.repo
    docs = await repo.list_documents()
    return [DocumentSummary(**d) for d in docs]


@router.get("/{doc_id}", response_model=DocumentDetail)
async def get_document(doc_id: str, request: Request) -> DocumentDetail:
    repo = request.app.state.repo
    doc = await repo.get_document(doc_id)
    if doc is None:
        raise DocumentNotFoundError(doc_id)
    return DocumentDetail(**doc)


@router.get("/{doc_id}/chunks", response_model=list[ChunkOut])
async def get_document_chunks(doc_id: str, request: Request) -> list[ChunkOut]:
    repo = request.app.state.repo
    doc = await repo.get_document(doc_id)
    if doc is None:
        raise DocumentNotFoundError(doc_id)
    chunks = await repo.get_chunks(doc_id)
    return [ChunkOut(**c) for c in chunks]


@router.get("/{doc_id}/export-bundle", response_model=DocumentExportBundle)
async def export_document_bundle(doc_id: str, request: Request) -> DocumentExportBundle:
    """Export marked Markdown, chunks, and asset URLs for Agent-authored .cram.json."""
    repo = request.app.state.repo
    file_store = request.app.state.file_store
    doc = await repo.get_document(doc_id)
    if doc is None:
        raise DocumentNotFoundError(doc_id)
    chunks = await repo.get_chunks(doc_id)
    markdown = file_store.read_markdown(doc["markdown_path"])
    return DocumentExportBundle(
        document=DocumentDetail(**doc),
        markdown=markdown,
        chunks=[ChunkOut(**c) for c in chunks],
    )


@router.get("/{doc_id}/assets/{asset_name}")
async def get_document_asset(doc_id: str, asset_name: str, request: Request):
    repo = request.app.state.repo
    file_store = request.app.state.file_store
    doc = await repo.get_document(doc_id)
    if doc is None:
        raise DocumentNotFoundError(doc_id)
    asset_path = file_store.get_asset_path(doc_id, asset_name)
    if asset_path is None:
        raise AssetNotFoundError(doc_id, asset_name)
    return FileResponse(path=str(asset_path))


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, request: Request) -> dict:
    repo = request.app.state.repo
    file_store = request.app.state.file_store
    deleted = await repo.delete_document(doc_id)
    if not deleted:
        raise DocumentNotFoundError(doc_id)
    file_store.delete_document_files(doc_id)
    return {"deleted": True, "doc_id": doc_id}
