"""Single in-process async worker. Claims queued jobs one at a time
(concurrency=1 — the GPU is the bottleneck) and runs the blocking pipeline in a
thread so the event loop stays responsive for status/download requests.
"""
import asyncio
import logging
from pathlib import Path

from . import jobs
from .ocr_core import process_document

logger = logging.getLogger(__name__)


def _find_input(workdir: Path) -> Path:
    for p in sorted(workdir.glob("input.*")):
        return p
    raise FileNotFoundError(f"no input.* file in {workdir}")


def _run_job(job: dict) -> None:
    job_id = job["id"]
    workdir = Path(job["workdir"])
    try:
        input_path = _find_input(workdir)
        process_document(
            workdir,
            input_path,
            on_page_count=lambda n: jobs.update_job(job_id, page_count=n),
            on_progress=lambda n: jobs.update_job(job_id, processed_pages=n),
        )
        jobs.update_job(job_id, status=jobs.READY)
        logger.info("job %s ready", job_id)
    except Exception as exc:  # noqa: BLE001 - funnel every failure to the row
        logger.exception("job %s failed", job_id)
        jobs.update_job(job_id, status=jobs.FAILED, error=str(exc)[:2000])


async def worker_loop(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    logger.info("worker loop started")
    while not stop.is_set():
        job = jobs.claim_next_queued()
        if job is None:
            try:
                await asyncio.wait_for(stop.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            continue
        logger.info("processing job %s", job["id"])
        await loop.run_in_executor(None, _run_job, job)
    logger.info("worker loop stopped")
