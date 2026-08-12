"""Vendored from vezilka-be/donations/ocr_scripts/tesseract_flow.py.

Keep contract-compatible with the source: standardizes a page image to a fixed
canvas via resize-preserving-aspect + white padding. NOTE: no deskew.
"""
import os

from PIL import Image


def letterbox_image(img, target_w: int, target_h: int):
    """Resize while preserving aspect ratio, then pad to a fixed canvas.

    Accepts either a file path (str/PathLike) or a PIL.Image.
    Returns: (PIL.Image, scale, dx, dy)
    """
    if isinstance(img, (str, os.PathLike)):
        img = Image.open(img).convert("RGB")

    orig_w, orig_h = img.size
    scale = min(target_w / orig_w, target_h / orig_h)
    new_w = int(round(orig_w * scale))
    new_h = int(round(orig_h * scale))

    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    out = Image.new("RGB", (target_w, target_h), (255, 255, 255))
    dx = (target_w - new_w) // 2
    dy = (target_h - new_h) // 2
    out.paste(resized, (dx, dy))
    return out, scale, dx, dy
