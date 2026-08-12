"""FastAPI OCR engine: async submit -> poll -> download searchable PDF.

Private service (reached over Tailscale by the vezilka backend); every route
except /health requires the internal X-API-Key.
"""
import asyncio
import logging
import secrets
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from . import jobs, settings
from .worker import worker_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("ocr-api")

app = FastAPI(title="Vezilka OCR engine", version="0.1.0")

_stop = asyncio.Event()
_worker_task: asyncio.Task | None = None


@app.on_event("startup")
async def _startup() -> None:
    settings.ensure_dirs()
    jobs.init_db()
    requeued = jobs.reset_orphaned()
    if requeued:
        logger.info("requeued %d orphaned job(s)", requeued)
    global _worker_task
    _stop.clear()
    _worker_task = asyncio.create_task(worker_loop(_stop))


@app.on_event("shutdown")
async def _shutdown() -> None:
    _stop.set()
    if _worker_task:
        await _worker_task


def require_api_key(x_api_key: str = Header(default="")) -> None:
    for key in settings.API_KEYS:
        if secrets.compare_digest(x_api_key, key):
            return
    raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


def _job_public(job: dict) -> dict:
    return {
        "jobId": job["id"],
        "status": job["status"],
        "pageCount": job["page_count"],
        "processedPages": job["processed_pages"],
        "error": job["error"],
    }


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/v1/jobs", dependencies=[Depends(require_api_key)])
async def create_job(file: UploadFile = File(...)) -> JSONResponse:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.ACCEPTED_EXTS:
        raise HTTPException(status_code=400, detail=f"unsupported file type: {ext}")

    job_id = uuid.uuid4().hex
    workdir = settings.JOBS_DIR / job_id
    workdir.mkdir(parents=True, exist_ok=True)
    dest = workdir / f"input{ext}"

    size = 0
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.MAX_UPLOAD_BYTES:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail="file too large")
            out.write(chunk)

    jobs.create_job(job_id, str(workdir), file.filename or f"input{ext}")
    logger.info("queued job %s (%s, %d bytes)", job_id, file.filename, size)
    return JSONResponse(status_code=201, content={"jobId": job_id, "status": jobs.QUEUED})


@app.get("/v1/jobs/{job_id}", dependencies=[Depends(require_api_key)])
async def job_status(job_id: str) -> dict:
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job_public(job)


@app.get("/v1/jobs/{job_id}/pdf", dependencies=[Depends(require_api_key)])
async def job_pdf(job_id: str) -> FileResponse:
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job["status"] != jobs.READY:
        raise HTTPException(status_code=409, detail=f"job not ready (status={job['status']})")
    pdf = Path(job["workdir"]) / "final_searchable.pdf"
    if not pdf.exists():
        raise HTTPException(status_code=404, detail="pdf not found")
    return FileResponse(str(pdf), media_type="application/pdf", filename="searchable.pdf")


@app.get("/v1/jobs/{job_id}/json", dependencies=[Depends(require_api_key)])
async def job_json(job_id: str) -> FileResponse:
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job["status"] != jobs.READY:
        raise HTTPException(status_code=409, detail=f"job not ready (status={job['status']})")
    result = Path(job["workdir"]) / "result.json"
    if not result.exists():
        raise HTTPException(status_code=404, detail="json not found")
    return FileResponse(str(result), media_type="application/json", filename="result.json")
