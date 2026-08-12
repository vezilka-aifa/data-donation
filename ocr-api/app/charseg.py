"""Character-level box segmentation inside an already-detected word box.

Why this exists: docTR cannot produce character boxes. Every detection arch is
binary text/no-text segmentation whose contours are *inflated* by
`unclip_ratio=1.5`, and the CTC-alignment route is blocked because every
pretrained docTR recognition checkpoint uses a Latin-only French vocab (zero
Cyrillic). So we subdivide the word boxes we already have, constrained by the
character count dots.ocr already gives us for that word.

The constraint is what makes this tractable: unconstrained glyph segmentation is
hard, but "cut this box into exactly N pieces, and I can tell you roughly how
wide each should be" is a much smaller problem.

Pure functions — no I/O, no torch, no GPU. cv2 + scipy + numpy only.

IMPORTANT: character accuracy is bounded above by fusion accuracy. `fusion.py`
redistributes a block's tokens across word boxes by width, so ~12% of "words"
on a real page contain an interior space (two visual words in one box). The
cluster count is still right, but the space may not land on the visual gap.
"""
import statistics
import unicodedata
from dataclasses import dataclass

import cv2
import numpy as np
from reportlab.pdfbase import pdfmetrics
from scipy.signal import find_peaks

Box = tuple[float, float, float, float]  # x1, y1, x2, y2

# Segmentation quality, most to least trustworthy.
PROJECTION = "projection"  # every cut landed in a real ink valley
HYBRID = "hybrid"          # some cuts fell back to the font-metric prediction
METRICS = "metrics"        # no usable image signal; pure proportional split
NONE = "none"              # nothing to segment


@dataclass(frozen=True)
class SegConfig:
    """Tuning knobs. Defaults are the interactive-tuning starting point; the
    Gradio tab exposes these as sliders so they can be fitted to real pages."""

    min_box_w: int = 6
    min_box_h: int = 8
    ink_ratio_lo: float = 0.02      # below this the crop is blank (docTR false positive)
    ink_ratio_hi: float = 0.60      # above this it's a stamp/photo, not text
    smooth_frac: float = 0.06       # profile smoothing kernel, as a fraction of crop height
    search_frac: float = 0.45       # cut search window, as a fraction of median advance
    max_valley_depth: float = 0.35  # accept a cut only if profile <= this * peak
    prior_sigma_frac: float = 0.30  # gaussian prior width, fraction of median advance
    min_glyph_frac: float = 0.35    # find_peaks separation, fraction of median advance
    depth_weight: float = 0.65      # score = depth_weight*depth + (1-depth_weight)*prior
    tighten_thresh: float = 0.05    # ink fraction defining the tight bounding box
    tight: bool = False             # tile the word box (False) or tighten each glyph


def glyph_clusters(text: str) -> list[str]:
    """Split text into render clusters: combining marks join their base glyph.

    Whitespace survives as its own cluster — it consumes advance width, which
    keeps the geometry honest, but it emits no character box.
    """
    if not text:
        return []
    clusters: list[str] = []
    for ch in unicodedata.normalize("NFC", text):
        if clusters and unicodedata.combining(ch):
            clusters[-1] += ch
        else:
            clusters.append(ch)
    return clusters


def advance_widths(clusters: list[str], font_name: str) -> list[float]:
    """Per-cluster advance width in font units.

    DejaVu is not the scanned font, but *relative* widths transfer well enough
    to seed a search — Cyrillic ш is wide, і is narrow, in any serif or sans.
    Missing glyphs (width 0) fall back to the median so they still take space.
    """
    widths: list[float] = []
    for cluster in clusters:
        try:
            widths.append(float(pdfmetrics.stringWidth(cluster, font_name, 1000.0)))
        except Exception:
            widths.append(0.0)
    positive = [w for w in widths if w > 0]
    median = statistics.median(positive) if positive else 1.0
    return [w if w > 0 else median for w in widths]


def _metric_cuts(adv: list[float], x_lo: float, x_hi: float) -> list[float]:
    """Proportional split by advance width — the deterministic fallback."""
    span = x_hi - x_lo
    total = sum(adv)
    if total <= 0:
        n = len(adv)
        return [x_lo + span * k / n for k in range(1, n)]
    cuts, acc = [], 0.0
    for a in adv[:-1]:
        acc += a
        cuts.append(x_lo + span * acc / total)
    return cuts


def _binarize(crop: np.ndarray, cfg: SegConfig) -> np.ndarray | None:
    """Otsu on the crop. Returns ink-is-True, or None if the crop isn't text.

    Otsu rather than adaptive: the crop is a single line fragment, so
    illumination across it is effectively constant even in a phone photo. The
    global-vs-local problem that motivates adaptive thresholding lives at page
    scale, and we have already localized. cv2.adaptiveThreshold on a patch this
    small amplifies sensor noise in the inter-glyph gaps — precisely where the
    projection profile must read zero for a cut to be found.
    """
    blurred = cv2.GaussianBlur(crop, (3, 3), 0)
    _, binary = cv2.threshold(
        blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )
    ink = binary > 0
    ratio = float(ink.mean())
    if ratio > 0.5:
        # Dark-on-light was the wrong assumption (inverted region) — flip.
        ink = ~ink
        ratio = float(ink.mean())
    if ratio < cfg.ink_ratio_lo or ratio > cfg.ink_ratio_hi:
        return None
    return ink


def _tight_bounds(ink: np.ndarray, cfg: SegConfig) -> tuple[int, int, int, int] | None:
    """Bounding box of the ink within a binary crop, as (cx1, cy1, cx2, cy2).

    Strips docTR's unclip inflation, which also guarantees the emitted character
    boxes stay inside the word box and therefore inside the page.
    """
    cols = ink.sum(axis=0).astype(float)
    rows = ink.sum(axis=1).astype(float)
    if cols.max() <= 0 or rows.max() <= 0:
        return None
    col_hits = np.flatnonzero(cols >= cfg.tighten_thresh * cols.max())
    row_hits = np.flatnonzero(rows >= cfg.tighten_thresh * rows.max())
    if not len(col_hits) or not len(row_hits):
        return None
    return (
        int(col_hits[0]), int(row_hits[0]),
        int(col_hits[-1]) + 1, int(row_hits[-1]) + 1,
    )


def _smooth(profile: np.ndarray, width: int) -> np.ndarray:
    """Box-filter the profile. Unsmoothed profiles have 1px zeros inside serifs
    and antialiasing that read as false inter-glyph gaps."""
    if width < 3:
        return profile
    width |= 1  # force odd
    kernel = np.ones(width, dtype=float) / width
    return np.convolve(profile, kernel, mode="same")


def _choose_cuts(
    profile: np.ndarray,
    seeds: list[float],
    x_lo: float,
    x_hi: float,
    median_adv: float,
    cfg: SegConfig,
) -> tuple[list[float], int]:
    """Snap each metric seed to the best nearby ink valley.

    Each cut searches an independent window around its own seed, and the windows
    are clamped so they cannot overlap. That makes the result monotonic by
    construction — no ordering DP needed, and no infeasibility when a narrow
    glyph puts two seeds close together.

    Returns (cut positions, number that fell back to their seed).
    """
    if not seeds:
        return [], 0

    peak_max = float(profile.max()) if profile.size else 0.0
    if peak_max <= 0:
        return list(seeds), len(seeds)

    # Intra-glyph valleys are as deep as inter-glyph ones — ш, щ, ц, н, и all
    # have internal white channels. Minimum separation suppresses them.
    distance = max(2, int(cfg.min_glyph_frac * median_adv))
    valleys, _ = find_peaks(-profile, distance=distance)

    sigma = max(1e-6, cfg.prior_sigma_frac * median_adv)
    cuts: list[float] = []
    fallbacks = 0

    for k, seed in enumerate(seeds):
        left = seeds[k - 1] if k > 0 else x_lo
        right = seeds[k + 1] if k + 1 < len(seeds) else x_hi
        # 0.49 keeps adjacent windows strictly disjoint -> cuts stay ordered.
        window = min(
            cfg.search_frac * median_adv,
            0.49 * max(0.0, seed - left),
            0.49 * max(0.0, right - seed),
        )
        best_pos, best_score = None, -1.0
        if window > 0 and valleys.size:
            local = valleys + x_lo  # profile index -> page x
            in_window = np.flatnonzero(np.abs(local - seed) <= window)
            for idx in in_window:
                pos = float(local[idx])
                value = float(profile[valleys[idx]])
                if value > cfg.max_valley_depth * peak_max:
                    continue  # not a real gap, just a thin spot
                depth = 1.0 - value / peak_max
                prior = float(np.exp(-((pos - seed) ** 2) / (2 * sigma * sigma)))
                score = cfg.depth_weight * depth + (1.0 - cfg.depth_weight) * prior
                if score > best_score:
                    best_pos, best_score = pos, score
        if best_pos is None:
            cuts.append(seed)
            fallbacks += 1
        else:
            cuts.append(best_pos)
    return cuts, fallbacks


def _emit(
    clusters: list[str],
    cuts: list[float],
    x_lo: float,
    x_hi: float,
    y_lo: float,
    y_hi: float,
    ink: np.ndarray | None,
    crop_origin: tuple[int, int],
    clip: Box,
    cfg: SegConfig,
) -> list[tuple[str, Box]]:
    """Turn cut positions into per-cluster boxes, dropping whitespace.

    Everything is clipped to `clip` (the word box). The tight bounds are derived
    from an integer crop whose origin is floor()'d, so without this a glyph could
    sit up to a pixel outside its word box — which at the page edge would break
    the `x + w <= imageWidth` invariant the vezilka contract enforces.
    """
    edges = [x_lo, *cuts, x_hi]
    out: list[tuple[str, Box]] = []
    for i, cluster in enumerate(clusters):
        if not cluster.strip():
            continue  # whitespace consumed advance width but has no glyph
        cx1, cx2 = edges[i], edges[i + 1]
        if cx2 - cx1 <= 0:
            continue
        box: Box = (cx1, y_lo, cx2, y_hi)
        if cfg.tight and ink is not None:
            box = _tighten_span(box, ink, crop_origin, cfg) or box
        box = (
            max(clip[0], box[0]), max(clip[1], box[1]),
            min(clip[2], box[2]), min(clip[3], box[3]),
        )
        if box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
            continue
        out.append((cluster, box))
    return out


def _tighten_span(
    box: Box, ink: np.ndarray, crop_origin: tuple[int, int], cfg: SegConfig
) -> Box | None:
    """Shrink one glyph's box to its own ink. Optional — off by default because
    it turns '.' and ',' into slivers with no baseline reference."""
    ox, oy = crop_origin
    x1 = max(0, int(round(box[0])) - ox)
    x2 = min(ink.shape[1], int(round(box[2])) - ox)
    y1 = max(0, int(round(box[1])) - oy)
    y2 = min(ink.shape[0], int(round(box[3])) - oy)
    if x2 <= x1 or y2 <= y1:
        return None
    bounds = _tight_bounds(ink[y1:y2, x1:x2], cfg)
    if bounds is None:
        return None
    bx1, by1, bx2, by2 = bounds
    return (ox + x1 + bx1, oy + y1 + by1, ox + x1 + bx2, oy + y1 + by2)


def segment_word(
    gray: np.ndarray,
    box: Box,
    text: str,
    font_name: str,
    cfg: SegConfig = SegConfig(),
) -> tuple[list[tuple[str, Box]], str]:
    """Split one word box into character boxes.

    `gray` is the WHOLE page as a 2-D uint8 array; the box is sliced out of it,
    so the page is decoded once per page rather than once per word.

    Returns (entries, source) where entries are (cluster_text, box) in page pixel
    space and `source` reports how the geometry was obtained — see the module
    constants. `metrics` is a lower-quality answer, never a failure: the
    proportional fallback is deterministic and always well-formed.
    """
    clusters = glyph_clusters(text)
    if not clusters or not any(c.strip() for c in clusters):
        return [], NONE

    adv = advance_widths(clusters, font_name)
    height, width = gray.shape[:2]
    x1 = max(0.0, min(float(box[0]), width))
    y1 = max(0.0, min(float(box[1]), height))
    x2 = max(0.0, min(float(box[2]), width))
    y2 = max(0.0, min(float(box[3]), height))

    def metrics_result() -> tuple[list[tuple[str, Box]], str]:
        cuts = _metric_cuts(adv, x1, x2)
        clip = (x1, y1, x2, y2)
        return _emit(clusters, cuts, x1, x2, y1, y2, None, (0, 0), clip, cfg), METRICS

    ix1, iy1 = int(np.floor(x1)), int(np.floor(y1))
    ix2, iy2 = int(np.ceil(x2)), int(np.ceil(y2))
    if ix2 - ix1 < cfg.min_box_w or iy2 - iy1 < cfg.min_box_h:
        return metrics_result()

    ink = _binarize(gray[iy1:iy2, ix1:ix2], cfg)
    if ink is None:
        return metrics_result()

    bounds = _tight_bounds(ink, cfg)
    if bounds is None:
        return metrics_result()
    bx1, by1, bx2, by2 = bounds
    tx1, ty1 = ix1 + bx1, iy1 + by1
    tx2, ty2 = ix1 + bx2, iy1 + by2

    if len(clusters) == 1:
        single = (
            max(x1, float(tx1)), max(y1, float(ty1)),
            min(x2, float(tx2)), min(y2, float(ty2)),
        )
        return [(clusters[0], single)], PROJECTION

    profile = ink[by1:by2, bx1:bx2].sum(axis=0).astype(float)
    profile = _smooth(profile, int(cfg.smooth_frac * (ty2 - ty1)))

    seeds = _metric_cuts(adv, float(tx1), float(tx2))
    median_adv = max(1.0, (tx2 - tx1) / len(clusters))
    cuts, fallbacks = _choose_cuts(
        profile, seeds, float(tx1), float(tx2), median_adv, cfg
    )

    if fallbacks == 0:
        source = PROJECTION
    elif fallbacks < len(cuts):
        source = HYBRID
    else:
        source = METRICS

    entries = _emit(
        clusters, cuts, float(tx1), float(tx2), float(ty1), float(ty2),
        ink, (ix1, iy1), (x1, y1, x2, y2), cfg,
    )
    return entries, source
