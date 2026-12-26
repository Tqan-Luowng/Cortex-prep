import asyncio
import logging
from typing import Awaitable, Callable

from app.core.errors import AppError
from app.storage.repository import TutorRepository, utc_now_iso

logger = logging.getLogger("smart_tutor.jobs")

ProgressCallback = Callable[[int, str, str], Awaitable[None]]


class JobRunner:
    """In-process asyncio background job runner persisted in SQLite."""

    def __init__(self, repo: TutorRepository) -> None:
        self._repo = repo
        self._tasks: set[asyncio.Task] = set()

    def submit(
        self,
        job_id: str,
        coro_factory: Callable[[ProgressCallback], Awaitable[dict]],
    ) -> None:
        task = asyncio.create_task(self._execute(job_id, coro_factory), name=f"job-{job_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _execute(
        self,
        job_id: str,
        coro_factory: Callable[[ProgressCallback], Awaitable[dict]],
    ) -> None:
        async def report_progress(pct: int, stage: str, message: str) -> None:
            await self._repo.update_job(
                job_id,
                status="running",
                progress_pct=pct,
                stage=stage,
                message=message,
            )

        await report_progress(2, "starting", "Đang khởi tạo tác vụ...")
        try:
            outcome = await coro_factory(report_progress)
            await self._repo.update_job(
                job_id,
                status="completed",
                progress_pct=100,
                stage="completed",
                message=outcome.get("message", "Hoàn tất."),
                result=outcome.get("result"),
                warnings=outcome.get("warnings", []),
                usage=outcome.get("usage", {}),
                completed_at=utc_now_iso(),
            )
        except AppError as exc:
            logger.warning("Job %s failed with AppError %s: %s", job_id, exc.code, exc.message)
            await self._repo.update_job(
                job_id,
                status="failed",
                stage="failed",
                error_code=exc.code,
                error_message=exc.message,
                completed_at=utc_now_iso(),
            )
        except asyncio.CancelledError:
            await self._repo.update_job(
                job_id,
                status="failed",
                stage="cancelled",
                error_code="SERVER_RESTARTED",
                error_message="Tác vụ bị hủy khi server dừng.",
                completed_at=utc_now_iso(),
            )
            raise
        except Exception as exc:
            logger.exception("Job %s crashed: %s", job_id, exc)
            await self._repo.update_job(
                job_id,
                status="failed",
                stage="failed",
                error_code="INTERNAL_ERROR",
                error_message=str(exc),
                completed_at=utc_now_iso(),
            )
