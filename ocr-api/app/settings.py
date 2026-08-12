"""Environment-driven configuration for the OCR engine.

All knobs read from the environment so switching the recognition backend
(vLLM direct today, LiteLLM later) or the exposure is a config change, not a
code change.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # ~/ocr-api
DATA_DIR = Path(os.getenv("OCR_DATA_DIR", str(BASE_DIR / "data")))
JOBS_DIR = DATA_DIR / "jobs"
DB_PATH = Path(os.getenv("OCR_DB_PATH", str(BASE_DIR / "ocr-api.db")))

# --- Standardized page canvas (must match vezilka's 2480x3508 @300dpi) ---
STANDARD_W = int(os.getenv("OCR_STANDARD_W", "2480"))
STANDARD_H = int(os.getenv("OCR_STANDARD_H", "3508"))
RASTER_DPI = int(os.getenv("OCR_RASTER_DPI", "300"))

# --- Recognition backend (OpenAI-compatible: vLLM now, LiteLLM later) ---
# DotsOCRParser connects by ip/port; swap these to point at a LiteLLM proxy.
LLM_IP = os.getenv("OCR_LLM_IP", "127.0.0.1")
LLM_PORT = int(os.getenv("OCR_LLM_PORT", "8000"))
LLM_MODEL = os.getenv("OCR_LLM_MODEL", "model")
LLM_API_KEY = os.getenv("OCR_LLM_API_KEY", "") or None   # None => no auth (vLLM direct)
PROMPT_MODE = os.getenv("OCR_PROMPT_MODE", "prompt_layout_all_en")

# --- Geometry (docTR word detector, CPU) ---
DOCTR_ARCH = os.getenv("OCR_DOCTR_ARCH", "db_resnet50")

# --- Blank-page gate ---
# A page whose best docTR detection scores below this (0-100) is treated as
# having no text, and recognition is skipped entirely. Without the gate a VLM
# handed a blank page has nothing to condition on and confabulates: observed
# real pages score 46-66 here, blank versos 31.
BLANK_PAGE_MIN_CONFIDENCE = int(os.getenv("OCR_BLANK_PAGE_MIN_CONFIDENCE", "40"))

# --- Searchable-PDF background image ---
# Lossless PNG is the wrong codec for a scan: Flate cannot compress scanner
# noise, so pages embed at 4-5 MB each. JPEG (DCTDecode) is where the whole
# size win lives. Colour is kept -- dropping it saves only ~9% more and this
# corpus contains colour manuscript photographs and blue eArchive signature
# blocks. Set OCR_PDF_IMAGE_GRAYSCALE=1 only for a known-bitonal collection.
PDF_IMAGE_QUALITY = int(os.getenv("OCR_PDF_IMAGE_QUALITY", "80"))
# Cap on the background raster's long edge (200 dpi A4). Not a target: pages
# smaller than this are left alone, since uploads are not standardized.
PDF_IMAGE_MAX_DIM = int(os.getenv("OCR_PDF_IMAGE_MAX_DIM", "2339"))
PDF_IMAGE_GRAYSCALE = os.getenv("OCR_PDF_IMAGE_GRAYSCALE", "0") not in ("0", "false", "False")

# --- Upload limits ---
MAX_PAGES = int(os.getenv("OCR_MAX_PAGES", "500"))
MAX_UPLOAD_BYTES = int(os.getenv("OCR_MAX_UPLOAD_BYTES", str(200 * 1024 * 1024)))
MAX_PAGE_PIXELS_PER_DIM = int(os.getenv("OCR_MAX_PAGE_PIXELS_PER_DIM", "10000"))
ACCEPTED_EXTS = {".pdf", ".png", ".jpg", ".jpeg"}

# --- Auth: internal API keys the engine accepts (engine <-> Django) ---
_raw_keys = os.getenv("OCR_API_KEYS", "dev-local-key")
API_KEYS = frozenset(k.strip() for k in _raw_keys.split(",") if k.strip())


def ensure_dirs() -> None:
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
