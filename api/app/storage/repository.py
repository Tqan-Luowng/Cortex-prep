import asyncio
import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TutorRepository:
    """Thread-safe async repository backed by SQLite (swappable for MS SQL Server)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.Lock()

    async def ping(self) -> bool:
        def _ping() -> bool:
            with self._lock:
                self._conn.execute("SELECT 1").fetchone()
                return True

        return await asyncio.to_thread(_ping)

    async def create_document(
        self,
        doc: dict[str, Any],
        chunks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        def _insert() -> dict[str, Any]:
            with self._lock:
                now = doc.get("created_at") or utc_now_iso()
                self._conn.execute(
                    """
                    INSERT INTO documents (
                        doc_id, filename, file_type, file_hash, markdown_path,
                        page_count, ocr_pages_count, asset_count, char_count, word_count,
                        chunk_count, suggested_mode, outline_json, assets_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc["doc_id"],
                        doc["filename"],
                        doc["file_type"],
                        doc["file_hash"],
                        doc["markdown_path"],
                        int(doc.get("page_count", 0)),
                        int(doc.get("ocr_pages_count", 0)),
                        int(doc.get("asset_count", 0)),
                        int(doc.get("char_count", 0)),
                        int(doc.get("word_count", 0)),
                        len(chunks),
                        doc.get("suggested_mode", "study_material"),
                        json.dumps(doc.get("outline", []), ensure_ascii=False),
                        json.dumps(doc.get("assets", []), ensure_ascii=False),
                        now,
                    ),
                )
                self._conn.executemany(
                    """
                    INSERT INTO chunks (
                        chunk_id, doc_id, order_idx, heading_path, content,
                        char_count, word_count, page_start, page_end,
                        has_marked_answers, asset_ids_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ch["chunk_id"],
                            doc["doc_id"],
                            int(ch["order_idx"]),
                            ch.get("heading_path", ""),
                            ch["content"],
                            int(ch.get("char_count", len(ch["content"]))),
                            int(ch.get("word_count", len(ch["content"].split()))),
                            ch.get("page_start"),
                            ch.get("page_end"),
                            1 if ch.get("has_marked_answers") else 0,
                            json.dumps(ch.get("asset_ids", []), ensure_ascii=False),
                        )
                        for ch in chunks
                    ],
                )
                self._conn.commit()
            return {
                **doc,
                "chunk_count": len(chunks),
                "created_at": now,
            }

        return await asyncio.to_thread(_insert)

    async def list_documents(self) -> list[dict[str, Any]]:
        def _list() -> list[dict[str, Any]]:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT * FROM documents ORDER BY created_at DESC"
                ).fetchall()
                return [self._row_to_document(r) for r in rows]

        return await asyncio.to_thread(_list)

    async def get_document(self, doc_id: str) -> dict[str, Any] | None:
        def _get() -> dict[str, Any] | None:
            with self._lock:
                row = self._conn.execute(
                    "SELECT * FROM documents WHERE doc_id = ?", (doc_id,)
                ).fetchone()
                return self._row_to_document(row) if row else None

        return await asyncio.to_thread(_get)

    async def get_chunks(self, doc_id: str) -> list[dict[str, Any]]:
        def _get() -> list[dict[str, Any]]:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT * FROM chunks WHERE doc_id = ? ORDER BY order_idx ASC",
                    (doc_id,),
                ).fetchall()
                return [self._row_to_chunk(r) for r in rows]

        return await asyncio.to_thread(_get)

    async def delete_document(self, doc_id: str) -> bool:
        def _delete() -> bool:
            with self._lock:
                cur = self._conn.execute(
                    "DELETE FROM documents WHERE doc_id = ?", (doc_id,)
                )
                self._conn.commit()
                return cur.rowcount > 0

        return await asyncio.to_thread(_delete)

    async def create_job(
        self,
        job_id: str,
        doc_id: str,
        job_type: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        def _create() -> dict[str, Any]:
            now = utc_now_iso()
            with self._lock:
                self._conn.execute(
                    """
                    INSERT INTO jobs (
                        job_id, doc_id, job_type, status, progress_pct, stage, message,
                        params_json, warnings_json, usage_json, created_at, updated_at
                    ) VALUES (?, ?, ?, 'queued', 0, 'queued', '', ?, '[]', '{}', ?, ?)
                    """,
                    (
                        job_id,
                        doc_id,
                        job_type,
                        json.dumps(params, ensure_ascii=False),
                        now,
                        now,
                    ),
                )
                self._conn.commit()
                row = self._conn.execute(
                    "SELECT * FROM jobs WHERE job_id = ?", (job_id,)
                ).fetchone()
                return self._row_to_job(row)

        return await asyncio.to_thread(_create)

    async def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress_pct: int | None = None,
        stage: str | None = None,
        message: str | None = None,
        result: Any | None = None,
        warnings: list[str] | None = None,
        usage: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        completed_at: str | None = None,
    ) -> None:
        fields: list[str] = ["updated_at = ?"]
        values: list[Any] = [utc_now_iso()]
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if progress_pct is not None:
            fields.append("progress_pct = ?")
            values.append(max(0, min(100, int(progress_pct))))
        if stage is not None:
            fields.append("stage = ?")
            values.append(stage)
        if message is not None:
            fields.append("message = ?")
            values.append(message)
        if result is not None:
            fields.append("result_json = ?")
            values.append(json.dumps(result, ensure_ascii=False))
        if warnings is not None:
            fields.append("warnings_json = ?")
            values.append(json.dumps(warnings, ensure_ascii=False))
        if usage is not None:
            fields.append("usage_json = ?")
            values.append(json.dumps(usage, ensure_ascii=False))
        if error_code is not None:
            fields.append("error_code = ?")
            values.append(error_code)
        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)
        if completed_at is not None:
            fields.append("completed_at = ?")
            values.append(completed_at)
        values.append(job_id)

        def _update() -> None:
            with self._lock:
                self._conn.execute(
                    f"UPDATE jobs SET {', '.join(fields)} WHERE job_id = ?",
                    values,
                )
                self._conn.commit()

        await asyncio.to_thread(_update)

    async def get_job(self, job_id: str) -> dict[str, Any] | None:
        def _get() -> dict[str, Any] | None:
            with self._lock:
                row = self._conn.execute(
                    "SELECT * FROM jobs WHERE job_id = ?", (job_id,)
                ).fetchone()
                return self._row_to_job(row) if row else None

        return await asyncio.to_thread(_get)

    async def mark_stale_jobs_failed(self) -> int:
        def _recover() -> int:
            now = utc_now_iso()
            with self._lock:
                cur = self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed',
                        stage = 'failed',
                        error_code = 'SERVER_RESTARTED',
                        error_message = 'Server khởi động lại khi tác vụ chưa hoàn tất.',
                        updated_at = ?,
                        completed_at = ?
                    WHERE status IN ('queued', 'running')
                    """,
                    (now, now),
                )
                self._conn.commit()
                return cur.rowcount

        return await asyncio.to_thread(_recover)

    @staticmethod
    def _row_to_document(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "doc_id": row["doc_id"],
            "filename": row["filename"],
            "file_type": row["file_type"],
            "file_hash": row["file_hash"],
            "markdown_path": row["markdown_path"],
            "page_count": row["page_count"],
            "ocr_pages_count": row["ocr_pages_count"],
            "asset_count": row["asset_count"],
            "char_count": row["char_count"],
            "word_count": row["word_count"],
            "chunk_count": row["chunk_count"],
            "suggested_mode": row["suggested_mode"],
            "outline": json.loads(row["outline_json"] or "[]"),
            "assets": json.loads(row["assets_json"] or "[]"),
            "created_at": row["created_at"],
        }

    @staticmethod
    def _row_to_chunk(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "chunk_id": row["chunk_id"],
            "doc_id": row["doc_id"],
            "order_idx": row["order_idx"],
            "heading_path": row["heading_path"],
            "content": row["content"],
            "char_count": row["char_count"],
            "word_count": row["word_count"],
            "page_start": row["page_start"],
            "page_end": row["page_end"],
            "has_marked_answers": bool(row["has_marked_answers"]),
            "asset_ids": json.loads(row["asset_ids_json"] or "[]"),
        }

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "job_id": row["job_id"],
            "doc_id": row["doc_id"],
            "job_type": row["job_type"],
            "status": row["status"],
            "progress_pct": row["progress_pct"],
            "stage": row["stage"],
            "message": row["message"],
            "params": json.loads(row["params_json"] or "{}"),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "warnings": json.loads(row["warnings_json"] or "[]"),
            "usage": json.loads(row["usage_json"] or "{}"),
            "error_code": row["error_code"],
            "error_message": row["error_message"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }
