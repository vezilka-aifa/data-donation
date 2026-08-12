"""Regenerate the fusion test fixture from a real standardized page.

Captures the *inputs* to fuse_page (dots.ocr blocks + docTR word boxes) so the
golden regression test can run offline, without vLLM or the GPU.

Needs vLLM up at OCR_LLM_IP:OCR_LLM_PORT. Run from ocr-api/:

    ~/dots.ocr/.venv/bin/python -m tests.capture_fixture <page.png> [name]
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import settings  # noqa: E402
from app.ocr_core import _detect_words, _recognize_blocks  # noqa: E402

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"


def capture(page_png: Path, name: str) -> Path:
    with tempfile.TemporaryDirectory(prefix="capture_") as td:
        blocks, input_w, input_h = _recognize_blocks(page_png, Path(td))
    doctr_words = np.asarray(_detect_words(page_png), dtype=float)

    payload = {
        "source_page": page_png.name,
        "blocks": blocks,
        "input_width": input_w,
        "input_height": input_h,
        "target_width": settings.STANDARD_W,
        "target_height": settings.STANDARD_H,
        "doctr_words": doctr_words.tolist(),
    }
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    out = FIXTURE_DIR / f"{name}.input.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"blocks={len(blocks)} doctr_words={len(doctr_words)} "
          f"input={input_w}x{input_h} -> {out}")
    return out


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    page_png = Path(sys.argv[1]).resolve()
    name = sys.argv[2] if len(sys.argv) > 2 else "page1"
    capture(page_png, name)


if __name__ == "__main__":
    main()
