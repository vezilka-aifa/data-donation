"""Vendored from vezilka-be/donations/ocr_scripts/json_to_searchable_pdf.py.

Keep contract-compatible with the source: consumes the per-page word JSON
({words:[{text,bbox:{x,y,w,h}}], imageWidth, imageHeight}) + the page image and
writes a single-page searchable PDF (image background + invisible text layer,
render mode 3, bidi-aware). Needs a Unicode TTF (DejaVuSans / Noto) or OCR_FONT_PATH.
"""
import io
import json
import logging
import os
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from PIL import Image
from bidi.algorithm import get_display


logger = logging.getLogger(__name__)

FONT_NAME = "ocrfont"
FALLBACK_FONT_NAME = "Helvetica"
DEFAULT_DPI = 300
DEFAULT_JPEG_QUALITY = int(os.getenv("OCR_PDF_IMAGE_QUALITY", "80"))
DEFAULT_GRAYSCALE = os.getenv("OCR_PDF_IMAGE_GRAYSCALE", "0") not in ("0", "false", "False")
# 200 dpi on an A4 long edge. The background is read by eyes, not by OCR.
DEFAULT_IMAGE_MAX_DIM = int(os.getenv("OCR_PDF_IMAGE_MAX_DIM", "2339"))
FONT_CANDIDATE_PATHS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
)


def register_font():
    env_font_path = os.getenv("OCR_FONT_PATH")
    candidate_paths = [env_font_path] if env_font_path else []
    candidate_paths.extend(FONT_CANDIDATE_PATHS)

    for font_path in candidate_paths:
        if not font_path:
            continue

        path_obj = Path(font_path)
        if not path_obj.exists():
            continue

        try:
            pdfmetrics.registerFont(TTFont(FONT_NAME, str(path_obj)))
            return FONT_NAME
        except Exception as exc:
            logger.warning(
                "Font registration failed (%s: %s)",
                type(exc).__name__,
                exc,
            )

    logger.warning(
        "Falling back to %s; non-ASCII text may not render correctly.",
        FALLBACK_FONT_NAME,
    )
    return FALLBACK_FONT_NAME


def _background_image(
    image_path: Path, quality: int, grayscale: bool, max_dim: int
) -> ImageReader:
    """The page scan, re-encoded for embedding as the PDF background.

    Two independent savings, both large:

    1. Codec. ReportLab embeds a PNG losslessly as FlateDecode -- ~26 MB raw
       for a 300dpi A4 page and still 4-5 MB after Flate, which cannot model
       scanner noise. JPEG (DCTDecode) is where most of the win comes from.
    2. Resolution. The background is only ever *looked at*; it carries no
       machine-readable text. Its pixel dimensions are decoupled from the word
       coordinates, which come from the JSON, and from the page size, which the
       caller derives from the original image -- so downsampling here shrinks
       the file without moving a single box. 200dpi is visually
       indistinguishable from 300dpi on scanned type; below ~150dpi softening
       becomes visible.

    Colour is KEPT by default. Discarding chroma saves only ~9% on top of the
    JPEG, and this corpus is not monochrome -- it holds colour photographs of
    manuscripts and blue eArchive signature blocks, both of which carry real
    archival information. Set OCR_PDF_IMAGE_GRAYSCALE=1 only for a collection
    known to be bitonal.

    `max_dim` is a cap, not a target: uploads are not standardized, so a page
    already smaller than the cap is left alone rather than upscaled.

    Lossy is the right trade here: this PDF is a derived read/search artifact,
    and the pristine upload is retained separately as the job's input file.
    """
    with Image.open(image_path) as im:
        im = im.convert("L" if grayscale else "RGB")
        if max_dim > 0 and max(im.size) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True, progressive=False)
    buf.seek(0)
    return ImageReader(buf)


def json_to_searchable_pdf(
    json_path: str,
    image_path: str,
    out_pdf_path: str,
    *,
    dpi: int = DEFAULT_DPI,
    jpeg_quality: int = DEFAULT_JPEG_QUALITY,
    grayscale: bool = DEFAULT_GRAYSCALE,
    image_max_dim: int = DEFAULT_IMAGE_MAX_DIM,
):
    json_path = Path(json_path)
    image_path = Path(image_path)
    out_pdf_path = Path(out_pdf_path)
    out_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    words = data.get("words", [])
    image_width = data.get("imageWidth", 2480)
    image_height = data.get("imageHeight", 3508)

    # -- Page size in points --
    im = Image.open(image_path)
    img_w, img_h = im.size
    try:
        dpi = im.info["dpi"][0]
    except Exception:
        pass

    page_w_pt = img_w * 72.0 / dpi
    page_h_pt = img_h * 72.0 / dpi

    font_name = register_font()

    pdf = Canvas(str(out_pdf_path), pageCompression=1)
    pdf.setCreator("vezilka-ocr-pipeline")
    pdf.setPageSize((page_w_pt, page_h_pt))

    pdf.drawImage(
        _background_image(image_path, jpeg_quality, grayscale, image_max_dim),
        0, 0, width=page_w_pt, height=page_h_pt,
    )

    scale_x = page_w_pt / image_width
    scale_y = page_h_pt / image_height

    for word in words:
        text = word.get("text", "").strip()
        if not text:
            continue

        bbox = word.get("bbox", {})
        x = bbox.get("x", 0)
        y = bbox.get("y", 0)
        w = bbox.get("w", 0)
        h = bbox.get("h", 0)

        if w <= 0 or h <= 0:
            continue

        x_pt = x * scale_x
        y_pt = y * scale_y
        w_pt = w * scale_x
        h_pt = h * scale_y

        font_size = h_pt * 0.80
        if font_size < 1:
            continue

        text_draw = get_display(text)

        font_width = pdf.stringWidth(text_draw, font_name, font_size)
        if font_width <= 0:
            continue

        horiz_scale = 100.0 * (w_pt / font_width)
        horiz_scale = max(30.0, min(horiz_scale, 300.0))

        y_pdf = page_h_pt - y_pt - h_pt

        t = pdf.beginText()
        t.setTextRenderMode(3)
        t.setFont(font_name, font_size)
        t.setHorizScale(horiz_scale)
        t.setTextOrigin(x_pt, y_pdf)
        t.textLine(text_draw)
        pdf.drawText(t)

    pdf.showPage()
    pdf.save()
    logger.info("Saved searchable PDF: %s", out_pdf_path)
