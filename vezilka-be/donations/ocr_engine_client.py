"""Client for the private dots.ocr engine reached over Tailscale.

The HITL pipeline keeps rasterisation, previews, editing, and final PDF
generation locally. This module replaces only recognition. Engine job ids are
persisted beside each page so Celery redelivery resumes instead of duplicating
GPU work.
"""

import json
import math
import time
from collections.abc import Callable
from pathlib import Path

import requests
from django.conf import settings


class RemoteOCRError(RuntimeError):
    """The remote recognizer could not produce a usable page result."""


def _engine_url(path: str) -> str:
    return settings.OCR_ENGINE_URL.rstrip("/") + path


def _headers() -> dict[str, str]:
    return {"X-API-Key": settings.OCR_ENGINE_INTERNAL_KEY}


def _timeouts() -> tuple[int, int]:
    return (
        int(settings.OCR_ENGINE_CONNECT_TIMEOUT_SECONDS),
        int(settings.OCR_ENGINE_READ_TIMEOUT_SECONDS),
    )


def _sidecar_path(image_path: Path) -> Path:
    return image_path.with_suffix(".remote_job.json")


def _read_job_id(sidecar: Path) -> str | None:
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    job_id = payload.get("jobId") if isinstance(payload, dict) else None
    return job_id if isinstance(job_id, str) and job_id else None


def _write_job_id(sidecar: Path, job_id: str) -> None:
    tmp = sidecar.with_suffix(sidecar.suffix + ".tmp")
    tmp.write_text(json.dumps({"jobId": job_id}), encoding="utf-8")
    tmp.replace(sidecar)


def _response_json(response, operation: str) -> dict:
    try:
        payload = response.json()
    except ValueError as exc:
        raise RemoteOCRError(
            f"OCR engine returned invalid JSON during {operation}."
        ) from exc
    if not isinstance(payload, dict):
        raise RemoteOCRError(
            f"OCR engine returned an invalid payload during {operation}."
        )
    return payload


def _submit_page(image_path: Path) -> str:
    try:
        with image_path.open("rb") as image:
            response = requests.post(
                _engine_url("/v1/jobs"),
                files={"file": (image_path.name, image, "image/png")},
                headers=_headers(),
                timeout=_timeouts(),
            )
    except requests.RequestException as exc:
        raise RemoteOCRError(
            "OCR engine is unreachable while submitting a page."
        ) from exc
    if response.status_code not in (200, 201):
        raise RemoteOCRError(
            f"OCR engine rejected the page submission (HTTP {response.status_code})."
        )
    job_id = _response_json(response, "submission").get("jobId")
    if not isinstance(job_id, str) or not job_id:
        raise RemoteOCRError("OCR engine submission did not return a job id.")
    return job_id


def _validate_page_payload(payload: dict, page_number: int) -> dict:
    pages = payload.get("pages")
    if (
        not isinstance(pages, list)
        or len(pages) != 1
        or not isinstance(pages[0], dict)
    ):
        raise RemoteOCRError("OCR engine result must contain exactly one page.")
    page = pages[0]
    expected_w, expected_h = 2480, 3508
    if page.get("imageWidth") != expected_w or page.get("imageHeight") != expected_h:
        raise RemoteOCRError(
            "OCR engine result uses an incompatible page coordinate space."
        )
    words = page.get("words")
    if not isinstance(words, list):
        raise RemoteOCRError("OCR engine result has no word list.")
    seen_ids: set[str] = set()
    for word in words:
        if not isinstance(word, dict):
            raise RemoteOCRError("OCR engine returned an invalid word entry.")
        word_id = word.get("id")
        bbox = word.get("bbox")
        if not isinstance(word_id, str) or not word_id or word_id in seen_ids:
            raise RemoteOCRError("OCR engine returned invalid or duplicate word ids.")
        seen_ids.add(word_id)
        if not isinstance(word.get("text"), str) or not isinstance(bbox, dict):
            raise RemoteOCRError("OCR engine returned an invalid word payload.")
        try:
            x, y, width, height = (
                float(bbox[name]) for name in ("x", "y", "w", "h")
            )
            confidence = float(word.get("confidence"))
        except (KeyError, TypeError, ValueError) as exc:
            raise RemoteOCRError("OCR engine returned invalid word geometry.") from exc
        if (
            not all(
                math.isfinite(value)
                for value in (x, y, width, height, confidence)
            )
            or width <= 0
            or height <= 0
            or x < 0
            or y < 0
            or x + width > expected_w
            or y + height > expected_h
            or not 0 <= confidence <= 100
        ):
            raise RemoteOCRError(
                "OCR engine returned out-of-bounds word geometry."
            )
    return {**page, "page": page_number}


def recognize_page(
    image_path: str | Path,
    *,
    page_number: int,
    check_cancelled: Callable[[], None] | None = None,
) -> dict:
    """Recognize one standardized PNG and return Vezilka page JSON."""
    image_path = Path(image_path)
    sidecar = _sidecar_path(image_path)
    job_id = _read_job_id(sidecar)
    if job_id is None:
        if check_cancelled:
            check_cancelled()
        job_id = _submit_page(image_path)
        _write_job_id(sidecar, job_id)

    deadline = time.monotonic() + int(settings.OCR_ENGINE_JOB_TIMEOUT_SECONDS)
    while time.monotonic() < deadline:
        if check_cancelled:
            check_cancelled()
        try:
            response = requests.get(
                _engine_url(f"/v1/jobs/{job_id}"),
                headers=_headers(),
                timeout=_timeouts(),
            )
        except requests.RequestException as exc:
            raise RemoteOCRError(
                "OCR engine is unreachable while polling a page."
            ) from exc
        if response.status_code == 404:
            sidecar.unlink(missing_ok=True)
            raise RemoteOCRError("OCR engine lost the persisted page job.")
        if response.status_code != 200:
            raise RemoteOCRError(
                f"OCR engine status failed (HTTP {response.status_code})."
            )
        status_payload = _response_json(response, "status polling")
        engine_status = status_payload.get("status")
        if engine_status == "failed":
            detail = str(status_payload.get("error") or "unknown engine failure")[:500]
            raise RemoteOCRError(f"OCR engine page job failed: {detail}")
        if engine_status == "ready":
            break
        if engine_status not in {"queued", "processing"}:
            raise RemoteOCRError(
                f"OCR engine returned unknown status {engine_status!r}."
            )
        time.sleep(max(1, int(settings.OCR_ENGINE_POLL_INTERVAL_SECONDS)))
    else:
        raise RemoteOCRError("OCR engine page job exceeded its deadline.")

    if check_cancelled:
        check_cancelled()
    try:
        response = requests.get(
            _engine_url(f"/v1/jobs/{job_id}/json"),
            headers=_headers(),
            timeout=_timeouts(),
        )
    except requests.RequestException as exc:
        raise RemoteOCRError(
            "OCR engine is unreachable while fetching page JSON."
        ) from exc
    if response.status_code != 200:
        raise RemoteOCRError(
            f"OCR engine result fetch failed (HTTP {response.status_code})."
        )
    return _validate_page_payload(
        _response_json(response, "result download"), page_number
    )
