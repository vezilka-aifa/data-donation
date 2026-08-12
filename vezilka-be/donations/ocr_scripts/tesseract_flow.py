import os
import re
import subprocess
from pathlib import Path
from PIL import Image


class TesseractTimeout(Exception):
    """Raised when the tesseract subprocess exceeds the per-page timeout.

    Caught by the per-batch OCR task's except branch, which marks the
    submission FAILED with `error_message='tesseract timeout on page N'`.
    A wedged tesseract on a pathological page would otherwise hold the
    worker for the full CELERY_TASK_TIME_LIMIT (30 min) with no signal
    to the rest of the system.
    """


def letterbox_image(img, target_w: int, target_h: int):
    """
    Resize while preserving aspect ratio, then pad to fixed canvas.
    Accepts either a file path (str/PathLike) or PIL.Image.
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


def tesseract_searchable_pdf(
    image_path: str,
    out_pdf_path: str,
    *,
    lang: str = "mkd",
    dpi: int = 300,
    psm: int = 6,
    oem: int = 1,
    extra_configs: list[str] | None = None,
    timeout: float | None = None,
):
    """
    Creates a searchable PDF using Tesseract.
    - image_path: input image (png/jpg/tif...)
    - out_pdf_path: output PDF path
    - timeout: seconds before the tesseract subprocess is killed and
      TesseractTimeout is raised. None disables the timeout.
    """
    image_path = str(image_path)
    out_pdf_path = str(out_pdf_path)

    out_dir = str(Path(out_pdf_path).parent)
    out_base = str(Path(out_pdf_path).with_suffix(""))

    Path(out_dir).mkdir(parents=True, exist_ok=True)

    cmd = [
        "tesseract",
        image_path,
        out_base,
        "-l",
        lang,
        "--dpi",
        str(dpi),
        "--psm",
        str(psm),
        "--oem",
        str(oem),
    ]

    if extra_configs:
        cmd.extend(extra_configs)

    cmd.append("pdf")

    try:
        subprocess.run(cmd, check=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise TesseractTimeout(
            f"tesseract searchable-PDF exceeded {timeout}s on {image_path}"
        ) from exc

    produced = out_base + ".pdf"
    if produced != out_pdf_path:
        Path(produced).replace(out_pdf_path)


def tesseract_debug_hocr(
    image_path: str,
    out_stem: str,
    *,
    lang: str = "mkd",
    dpi: int = 300,
    psm: int = 6,
    oem: int = 1,
    timeout: float | None = None,
):
    """
    Generates only hOCR:
      out_stem.hocr

    - timeout: seconds before the tesseract subprocess is killed and
      TesseractTimeout is raised. None disables the timeout.
    """
    out_stem = str(out_stem)
    cmd = [
        "tesseract",
        str(image_path),
        out_stem,
        "-l",
        lang,
        "--dpi",
        str(dpi),
        "--psm",
        str(psm),
        "--oem",
        str(oem),
        "hocr",
    ]
    try:
        subprocess.run(cmd, check=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise TesseractTimeout(
            f"tesseract hOCR exceeded {timeout}s on {image_path}"
        ) from exc


def natural_key(path: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path.name)]


if __name__ == "__main__":
    in_dir = Path("./images")
    out_dir = Path("./out_tesseract")
    out_dir.mkdir(parents=True, exist_ok=True)

    exts = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

    for p in sorted(in_dir.iterdir(), key=natural_key):
        if not p.is_file():
            continue
        if p.suffix.lower() not in exts:
            continue

        stem = p.stem

        pil_img, scale, dx, dy = letterbox_image(str(p), 2480, 3508)
        standard_png = out_dir / f"{stem}_standard.png"
        pil_img.save(standard_png)

        out_pdf = out_dir / f"{stem}.pdf"

        try:
            tesseract_searchable_pdf(
                str(standard_png),
                str(out_pdf),
                lang="mkd",
                dpi=300,
                psm=6,
                oem=1,
                extra_configs=[
                    "-c",
                    r'tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzČĆŠŽĐčćšžđü0123456789-.,:;!?()[]/" +=',
                ],
            )

            tesseract_debug_hocr(
                str(standard_png),
                str(out_dir / f"{stem}_standard"),
                lang="mkd",
                dpi=300,
                psm=6,
                oem=1,
            )

            print(f"Saved: {out_pdf}")

        except Exception as e:
            print(f"FAILED on {p.name}: {e}")
            continue
