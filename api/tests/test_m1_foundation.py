import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.storage.database import connect_sqlite, init_db
from app.storage.repository import TutorRepository


@pytest.mark.asyncio
async def test_health_live_and_ready(tmp_path):
    settings = Settings(data_dir=str(tmp_path), gemini_api_key="test-key")
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_live = await client.get("/api/v1/health/live")
            assert r_live.status_code == 200
            assert r_live.json()["status"] == "ok"
            assert r_live.headers["X-Request-ID"].startswith("req_")

            r_ready = await client.get("/api/v1/health/ready")
            assert r_ready.status_code == 200
            data = r_ready.json()
            assert data["status"] == "ready"
            assert data["database"] == "ok"
            assert data["gemini_key_configured"] is True


@pytest.mark.asyncio
async def test_sqlite_repository_crud_and_recovery():
    conn = connect_sqlite(":memory:")
    init_db(conn)
    repo = TutorRepository(conn)

    assert await repo.ping() is True

    doc = await repo.create_document(
        {
            "doc_id": "doc_1",
            "filename": "slide.pdf",
            "file_type": "pdf",
            "file_hash": "abc123",
            "markdown_path": "/tmp/doc_1.md",
            "page_count": 3,
            "ocr_pages_count": 0,
            "asset_count": 1,
            "char_count": 100,
            "word_count": 20,
            "suggested_mode": "study_material",
            "outline": ["Chương 1"],
            "assets": [{"asset_id": "img_1.png"}],
        },
        [
            {
                "chunk_id": "ch_1",
                "order_idx": 0,
                "heading_path": "Chương 1",
                "content": "# Chương 1\nNội dung kiểm thử.",
                "page_start": 1,
                "page_end": 1,
                "has_marked_answers": False,
                "asset_ids": ["img_1.png"],
            }
        ],
    )
    assert doc["chunk_count"] == 1

    fetched = await repo.get_document("doc_1")
    assert fetched is not None
    assert fetched["filename"] == "slide.pdf"
    assert fetched["outline"] == ["Chương 1"]

    chunks = await repo.get_chunks("doc_1")
    assert len(chunks) == 1
    assert chunks[0]["asset_ids"] == ["img_1.png"]

    job = await repo.create_job("job_1", "doc_1", "summary", {"model": "gemini-2.5-flash"})
    assert job["status"] == "queued"

    await repo.update_job("job_1", status="running", progress_pct=40, stage="mapping")
    running = await repo.get_job("job_1")
    assert running["status"] == "running"
    assert running["progress_pct"] == 40

    recovered = await repo.mark_stale_jobs_failed()
    assert recovered == 1
    failed = await repo.get_job("job_1")
    assert failed["status"] == "failed"
    assert failed["error_code"] == "SERVER_RESTARTED"

    deleted = await repo.delete_document("doc_1")
    assert deleted is True
    assert await repo.get_document("doc_1") is None
    assert await repo.get_chunks("doc_1") == []
    assert await repo.get_job("job_1") is None
    conn.close()
