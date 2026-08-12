"""Background-raster tests for the searchable PDF.

The background is the entire size story: it embeds losslessly unless we
re-encode it. What must never change while we shrink it is the text layer --
word coordinates come from the JSON and page size from the original image, so
the raster is free to be smaller than either.
"""
import sys
from pathlib import Path

import pymupdf as fitz
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.vendored.searchable_pdf import (  # noqa: E402
    DEFAULT_IMAGE_MAX_DIM,
    _background_image,
    json_to_searchable_pdf,
)

STANDARD = (2480, 3508)


def _page(tmp_path, size=STANDARD, colour=True):
    """A synthetic page: pale background with a dark band, so JPEG has signal."""
    im = Image.new("RGB", size, (250, 248, 242))
    band = Image.new("RGB", (size[0] // 2, size[1] // 20), (180, 30, 30) if colour else (20, 20, 20))
    im.paste(band, (size[0] // 8, size[1] // 4))
    p = tmp_path / "page.png"
    im.save(p, "PNG", dpi=(300, 300))
    return p


def _json(tmp_path, words):
    import json

    p = tmp_path / "page.json"
    p.write_text(json.dumps({"page": 1, "imageWidth": STANDARD[0],
                             "imageHeight": STANDARD[1], "words": words}))
    return p


def _embedded(pdf_path):
    doc = fitz.open(pdf_path)
    try:
        xref = doc[0].get_images(full=True)[0][0]
        return doc.extract_image(xref)
    finally:
        doc.close()


def test_oversized_page_is_capped(tmp_path):
    reader = _background_image(_page(tmp_path), 80, False, DEFAULT_IMAGE_MAX_DIM)
    assert max(reader.getSize()) == DEFAULT_IMAGE_MAX_DIM


def test_small_page_is_not_upscaled(tmp_path):
    """Uploads are not standardized. A page already under the cap must be left
    alone -- upscaling would inflate the file to no visual benefit."""
    small = (800, 1100)
    reader = _background_image(_page(tmp_path, size=small), 80, False, DEFAULT_IMAGE_MAX_DIM)
    assert reader.getSize() == small


def test_cap_of_zero_disables_resizing(tmp_path):
    reader = _background_image(_page(tmp_path), 80, False, 0)
    assert reader.getSize() == STANDARD


def test_colour_is_preserved_by_default(tmp_path):
    out = tmp_path / "out.pdf"
    json_to_searchable_pdf(str(_json(tmp_path, [])), str(_page(tmp_path)), str(out))
    info = _embedded(out)
    assert info["ext"] == "jpeg"
    assert info["colorspace"] == 3, "must stay RGB: the corpus has colour photographs and blue signature blocks"


def test_grayscale_is_opt_in(tmp_path):
    out = tmp_path / "out.pdf"
    json_to_searchable_pdf(str(_json(tmp_path, [])), str(_page(tmp_path)), str(out),
                           grayscale=True)
    assert _embedded(out)["colorspace"] == 1


def test_downsampling_does_not_move_text(tmp_path):
    """The whole safety argument for shrinking the raster, asserted directly."""
    words = [{"id": "word_0", "text": "Obrnuvame", "bbox": {"x": 300, "y": 1100, "w": 420, "h": 52},
              "confidence": 58}]
    jp, ip = _json(tmp_path, words), _page(tmp_path)

    full, capped = tmp_path / "full.pdf", tmp_path / "capped.pdf"
    json_to_searchable_pdf(str(jp), str(ip), str(full), image_max_dim=0)
    json_to_searchable_pdf(str(jp), str(ip), str(capped), image_max_dim=1200)

    a, b = fitz.open(full), fitz.open(capped)
    try:
        assert a[0].get_text() == b[0].get_text()
        assert [round(v, 4) for v in a[0].rect] == [round(v, 4) for v in b[0].rect]
        ra, rb = a[0].search_for("Obrnuvame"), b[0].search_for("Obrnuvame")
        assert ra and rb
        assert max(abs(x - y) for x, y in zip(ra[0], rb[0])) == 0.0
    finally:
        a.close()
        b.close()


def test_capped_pdf_is_substantially_smaller(tmp_path):
    jp, ip = _json(tmp_path, []), _page(tmp_path)
    full, capped = tmp_path / "full.pdf", tmp_path / "capped.pdf"
    json_to_searchable_pdf(str(jp), str(ip), str(full), image_max_dim=0)
    json_to_searchable_pdf(str(jp), str(ip), str(capped))
    assert capped.stat().st_size < full.stat().st_size
