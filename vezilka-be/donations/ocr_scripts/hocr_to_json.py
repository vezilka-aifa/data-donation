import logging
import re
import json
from pathlib import Path
from lxml import etree, html


logger = logging.getLogger(__name__)


def parse_bbox(title: str):
    m = re.search(r"bbox\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", title)
    if not m:
        return None
    x1, y1, x2, y2 = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return {"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1}


def parse_confidence(title: str):
    m = re.search(r"x_wconf\s+(\d+)", title)
    return int(m.group(1)) if m else 0


def hocr_to_json(hocr_path: str) -> dict:
    hocr_path = Path(hocr_path)
    tree = etree.parse(str(hocr_path), html.XHTMLParser())

    page_el = tree.xpath('//*[contains(@class,"ocr_page")]')
    image_width, image_height = 2480, 3508
    page_num = 1

    if page_el:
        title = page_el[0].attrib.get("title", "")
        m = re.search(r"bbox\s+\d+\s+\d+\s+(\d+)\s+(\d+)", title)
        if m:
            image_width = int(m.group(1))
            image_height = int(m.group(2))
        m_page = re.search(r"ppageno\s+(\d+)", title)
        if m_page:
            page_num = int(m_page.group(1)) + 1

    words = []
    for word_el in tree.xpath('//*[contains(@class,"ocrx_word")]'):
        text = word_el.text_content().strip()
        if not text:
            continue

        title = word_el.attrib.get("title", "")
        bbox = parse_bbox(title)
        if not bbox:
            continue

        words.append(
            {
                "id": word_el.attrib.get("id", f"word_{len(words)}"),
                "text": text,
                "bbox": bbox,
                "confidence": parse_confidence(title),
            }
        )

    return {
        "page": page_num,
        "imageWidth": image_width,
        "imageHeight": image_height,
        "words": words,
    }


def hocr_file_to_json_file(hocr_path: str, out_path: str | None = None) -> str:
    data = hocr_to_json(hocr_path)
    out_path = out_path or str(Path(hocr_path).with_suffix(".json"))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info("Saved JSON: %s", out_path)
    return out_path


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python hocr_to_json.py <file.hocr> [out.json]")
        sys.exit(1)
    hocr_file_to_json_file(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
