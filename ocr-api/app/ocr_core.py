"""Per-document OCR pipeline: ingest -> standardize -> dots.ocr (blocks+text)
-> docTR (word boxes) -> fusion -> per-page word JSON -> searchable PDF.

Heavy deps (torch/doctr/dots_ocr) are imported lazily so the FastAPI process
starts fast and only the worker pays the import cost.
"""
import json
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import pymupdf as fitz
from PIL import Image

from . import settings
from .fusion import fuse_page
from .vendored.letterbox import letterbox_image
from .vendored.searchable_pdf import json_to_searchable_pdf

logger = logging.getLogger(__name__)

_parser = None
_doctr = None


def _get_parser():
    global _parser
    if _parser is None:
        from dots_ocr.parser import DotsOCRParser

        _parser = DotsOCRParser(
            ip=settings.LLM_IP,
            port=settings.LLM_PORT,
            model_name=settings.LLM_MODEL,
            dpi=settings.RASTER_DPI,
        )
    return _parser


def _get_doctr():
    global _doctr
    if _doctr is None:
        import torch
        from doctr.models import detection_predictor

        # CPU-pinned: never competes with dots.ocr's vLLM for GPU VRAM.
        _doctr = detection_predictor(settings.DOCTR_ARCH, pretrained=True).to(
            torch.device("cpu")
        )
    return _doctr


def ingest_to_pages(input_path: Path, pages_dir: Path) -> list[Path]:
    """Rasterize (PDF) / load (image) and letterbox each page to the fixed
    2480x3508 canvas. Idempotent: skips pages already standardized on disk."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    ext = input_path.suffix.lower()
    std_paths: list[Path] = []

    if ext == ".pdf":
        with fitz.open(str(input_path)) as doc:
            for i in range(doc.page_count):
                std_path = pages_dir / f"page_{i + 1}.png"
                if not std_path.exists():
                    mat = fitz.Matrix(settings.RASTER_DPI / 72, settings.RASTER_DPI / 72)
                    pix = doc[i].get_pixmap(matrix=mat, colorspace=fitz.csRGB)
                    raw = pages_dir / f"raw_{i + 1}.png"
                    pix.save(str(raw))
                    std_img, *_ = letterbox_image(str(raw), settings.STANDARD_W, settings.STANDARD_H)
                    std_img.save(str(std_path), "PNG", dpi=(settings.RASTER_DPI, settings.RASTER_DPI))
                    raw.unlink(missing_ok=True)
                std_paths.append(std_path)
    else:
        std_path = pages_dir / "page_1.png"
        if not std_path.exists():
            std_img, *_ = letterbox_image(str(input_path), settings.STANDARD_W, settings.STANDARD_H)
            std_img.save(str(std_path), "PNG", dpi=(settings.RASTER_DPI, settings.RASTER_DPI))
        std_paths.append(std_path)

    return std_paths


def _recognize_blocks(std_path: Path, tmp_dir: Path) -> tuple[list[dict], int, int]:
    """dots.ocr layout+text for one standardized page. Returns (blocks,
    input_w, input_h) where block bboxes are in model-input pixel space."""
    parser = _get_parser()
    tmp_dir.mkdir(parents=True, exist_ok=True)
    img = Image.open(std_path).convert("RGB")
    results = parser.parse_image(
        input_path=img,
        filename=std_path.stem,
        prompt_mode=settings.PROMPT_MODE,
        save_dir=str(tmp_dir),
        fitz_preprocess=False,
    )
    res = results[0] if results else {}
    blocks: list[dict] = []
    lip = res.get("layout_info_path")
    if lip and os.path.exists(lip):
        with open(lip, encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, list):
            blocks = loaded
    input_w = int(res.get("input_width") or settings.STANDARD_W)
    input_h = int(res.get("input_height") or settings.STANDARD_H)
    return blocks, input_w, input_h


def _detect_words(std_path: Path):
    """docTR word boxes for one standardized page: ndarray (N,5) relative."""
    model = _get_doctr()
    arr = np.array(Image.open(std_path).convert("RGB"))
    out = model([arr])
    first = out[0]
    return first["words"] if isinstance(first, dict) else first


def page_has_text(doctr_words, min_confidence: int) -> bool:
    """Does this page contain anything worth recognizing?

    docTR is a pure geometry detector with no language model, so it cannot
    invent text — which makes it the honest arbiter of whether a page is
    blank. dots.ocr, being a VLM, will confabulate when handed a page with no
    signal to condition on (observed: an empty verso yielding fluent English
    boilerplate, and another yielding invented Russian).

    Degenerate boxes are dropped on the same terms as `fusion.fuse_page_levels`
    so the gate and the fuser always agree about what counts as a box.
    """
    floor = min_confidence / 100.0
    for d in doctr_words:
        if float(d[2]) - float(d[0]) <= 0 or float(d[3]) - float(d[1]) <= 0:
            continue
        conf = float(d[4]) if len(d) > 4 else 1.0
        if conf >= floor:
            return True
    return False


def _process_page(std_path: Path, page_num: int, tmp_dir: Path) -> dict:
    # docTR runs first: it is the cheap CPU stage (~0.7s vs ~9s on the GPU) and
    # gates the expensive one, so a blank page costs detection only.
    doctr_words = _detect_words(std_path)
    if not page_has_text(doctr_words, settings.BLANK_PAGE_MIN_CONFIDENCE):
        logger.info("page %d: no text detected, skipping recognition", page_num)
        return {
            "page": page_num,
            "imageWidth": settings.STANDARD_W,
            "imageHeight": settings.STANDARD_H,
            "words": [],
        }

    blocks, input_w, input_h = _recognize_blocks(std_path, tmp_dir)
    words = fuse_page(
        blocks, input_w, input_h, doctr_words, settings.STANDARD_W, settings.STANDARD_H
    )
    return {
        "page": page_num,
        "imageWidth": settings.STANDARD_W,
        "imageHeight": settings.STANDARD_H,
        "words": words,
    }


def _build_searchable_pdf(page_jsons: list[dict], std_paths: list[Path], out_pdf: Path) -> None:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ocr_pdf_") as td:
        tdp = Path(td)
        page_pdfs: list[Path] = []
        for i, (pj, img_path) in enumerate(zip(page_jsons, std_paths)):
            json_tmp = tdp / f"page_{i + 1}.json"
            with open(json_tmp, "w", encoding="utf-8") as f:
                json.dump(pj, f, ensure_ascii=False)
            page_pdf = tdp / f"page_{i + 1}.pdf"
            # Passed explicitly rather than left to the vendored module's own
            # env defaults, so app/settings.py stays the single config surface
            # for the engine. The module keeps its defaults for vezilka-be,
            # which imports it standalone.
            json_to_searchable_pdf(
                str(json_tmp),
                str(img_path),
                str(page_pdf),
                jpeg_quality=settings.PDF_IMAGE_QUALITY,
                grayscale=settings.PDF_IMAGE_GRAYSCALE,
                image_max_dim=settings.PDF_IMAGE_MAX_DIM,
            )
            page_pdfs.append(page_pdf)

        if len(page_pdfs) == 1:
            shutil.copyfile(str(page_pdfs[0]), str(out_pdf))
        elif page_pdfs:
            merged = fitz.open()
            try:
                for p in page_pdfs:
                    with fitz.open(str(p)) as part:
                        merged.insert_pdf(part)
                merged.save(str(out_pdf))
            finally:
                merged.close()


def process_document(
    workdir: Path,
    input_path: Path,
    on_page_count: Optional[Callable[[int], None]] = None,
    on_progress: Optional[Callable[[int], None]] = None,
) -> Path:
    """Run the full pipeline for one document. Returns the final PDF path.

    Per-page idempotent: an existing pages/page_N.json is reused so a restart
    resumes rather than re-OCRing. Calls the callbacks to surface progress.
    """
    pages_dir = workdir / "pages"
    dots_tmp = workdir / "dots_tmp"

    std_paths = ingest_to_pages(input_path, pages_dir)
    page_count = len(std_paths)
    if on_page_count:
        on_page_count(page_count)

    page_jsons: list[dict] = []
    for i, std_path in enumerate(std_paths):
        pj_path = pages_dir / f"page_{i + 1}.json"
        if pj_path.exists():
            with open(pj_path, encoding="utf-8") as f:
                page_jsons.append(json.load(f))
        else:
            pj = _process_page(std_path, i + 1, dots_tmp)
            with open(pj_path, "w", encoding="utf-8") as f:
                json.dump(pj, f, ensure_ascii=False)
            page_jsons.append(pj)
        if on_progress:
            on_progress(i + 1)

    final_pdf = workdir / "final_searchable.pdf"
    _build_searchable_pdf(page_jsons, std_paths, final_pdf)

    with open(workdir / "result.json", "w", encoding="utf-8") as f:
        json.dump({"pageCount": page_count, "pages": page_jsons}, f, ensure_ascii=False)

    # dots.ocr per-page scratch dir isn't needed past this point.
    shutil.rmtree(dots_tmp, ignore_errors=True)
    return final_pdf
