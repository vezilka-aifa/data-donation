"""Fuse dots.ocr block-level recognition with docTR word-level geometry into
the vezilka per-page word JSON.

dots.ocr gives high-quality text but only block/region boxes; docTR gives tight
word boxes but weaker text. We keep docTR's geometry and map dots.ocr's text
onto it, per block, in reading order.

Phase-1 fusion: reading-order zip of a block's tokens onto its contained word
boxes, with leftover handling so no text is dropped. A Needleman-Wunsch
alignment fallback is a later refinement (see plan).

`fuse_page` returns the word level alone and its output is FROZEN — the vezilka
HITL pipeline consumes it as page_N.json and `word_N` ids are the key user edits
are stored against. `fuse_page_levels` is the superset used by the multi-level
tooling; it re-emits the block geometry this module already computes internally
and hands back the float word boxes that character segmentation needs.
"""
from dataclasses import dataclass, field
from typing import Optional

Box = tuple[float, float, float, float]  # x1, y1, x2, y2


@dataclass(frozen=True)
class PageGeometry:
    """Per-word data that downstream stages (charseg) need, in emission order.

    `boxes` are FLOAT boxes, deliberately not the rounded ints in the word JSON:
    rounding before segmentation throws away sub-pixel edges that matter when a
    box is being cut into individual glyphs.
    """

    boxes: list[Box] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    block_ids: list[Optional[str]] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.boxes)


def _rescale(bbox, sx: float, sy: float) -> Box:
    x1, y1, x2, y2 = bbox[0], bbox[1], bbox[2], bbox[3]
    return (x1 * sx, y1 * sy, x2 * sx, y2 * sy)


def _center(b: Box) -> tuple[float, float]:
    return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)


def _contains(block: Box, cx: float, cy: float) -> bool:
    return block[0] <= cx <= block[2] and block[1] <= cy <= block[3]


def _area(b: Box) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _iou(a: Box, b: Box) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    return inter / (_area(a) + _area(b) - inter)


def _assign_block(word: Box, blocks_std: list[Box]) -> Optional[int]:
    """Index of the block owning this word box: containing block (smallest
    area if several), else max-IoU block, else None."""
    cx, cy = _center(word)
    containing = [i for i, blk in enumerate(blocks_std) if _contains(blk, cx, cy)]
    if containing:
        return min(containing, key=lambda i: _area(blocks_std[i]))
    best_i, best_iou = None, 0.0
    for i, blk in enumerate(blocks_std):
        iou = _iou(word, blk)
        if iou > best_iou:
            best_i, best_iou = i, iou
    return best_i


def _reading_order(word_boxes: list[Box]) -> list[int]:
    """Indices of `word_boxes` in human reading order: group into lines by
    vertical overlap, order lines top→bottom, boxes left→right within a line."""
    order = sorted(range(len(word_boxes)), key=lambda i: _center(word_boxes[i])[1])
    lines: list[list[int]] = []
    for i in order:
        b = word_boxes[i]
        cy = _center(b)[1]
        h = b[3] - b[1]
        placed = False
        for line in lines:
            lb = word_boxes[line[0]]
            lcy = _center(lb)[1]
            if abs(cy - lcy) <= 0.6 * max(h, lb[3] - lb[1]):
                line.append(i)
                placed = True
                break
        if not placed:
            lines.append([i])
    result: list[int] = []
    for line in lines:
        line.sort(key=lambda i: word_boxes[i][0])
        result.extend(line)
    return result


def _tokenize(text: Optional[str]) -> list[str]:
    if not text:
        return []
    return text.split()


def _distribute_tokens(boxes: list[Box], tokens: list[str]) -> list[str]:
    """Monotonic, width-weighted assignment of a block's tokens (reading order)
    onto its word boxes (reading order).

    Boxes carry no text of their own, so a true text-vs-text Needleman-Wunsch is
    impossible here; instead we align by geometry. Each token is placed in the
    box whose cumulative-width bracket contains the token's cumulative-character
    midpoint. Order is preserved, wider boxes absorb more/longer tokens, and no
    token is dropped — a far better spread than "one per box, rest crammed on the
    last box" when docTR under-segments a dense line.
    """
    n = len(boxes)
    if n == 0:
        return []
    if not tokens:
        return [""] * n

    widths = [max(1.0, b[2] - b[0]) for b in boxes]
    total_w = sum(widths)
    box_end: list[float] = []
    acc = 0.0
    for w in widths:
        acc += w
        box_end.append(acc / total_w)
    box_end[-1] = 1.0  # guard against float drift

    weights = [len(t) + 1 for t in tokens]  # +1 approximates the trailing space
    total_c = float(sum(weights))
    out: list[list[str]] = [[] for _ in range(n)]
    cum = 0.0
    bi = 0
    for tok, wt in zip(tokens, weights):
        mid = (cum + wt / 2.0) / total_c
        while bi < n - 1 and mid > box_end[bi]:
            bi += 1
        out[bi].append(tok)
        cum += wt
    return [" ".join(chunk) for chunk in out]


def _bbox_dict(box: Box) -> dict:
    """{x,y,w,h} top-left + size, integer pixels — the vezilka bbox convention."""
    x1, y1, x2, y2 = box
    return {
        "x": int(round(x1)),
        "y": int(round(y1)),
        "w": int(round(x2 - x1)),
        "h": int(round(y2 - y1)),
    }


def _emit_word(idx: int, text: str, box: Box, conf: float) -> dict:
    return {
        "id": f"word_{idx}",
        "text": text,
        "bbox": _bbox_dict(box),
        "confidence": max(0, min(100, int(round(conf * 100)))),
    }


def fuse_page(
    blocks: list[dict],
    input_w: int,
    input_h: int,
    doctr_words,
    target_w: int,
    target_h: int,
) -> list[dict]:
    """Return the per-page `words` list in `target_w x target_h` pixel space.

    blocks: dots.ocr layout elements, each {"bbox":[x1,y1,x2,y2], "text": str, ...}
            with bbox in model-input (input_w x input_h) space.
    doctr_words: iterable of [x1,y1,x2,y2,conf] in relative [0,1] coords.

    FROZEN output — see module docstring. Guarded by the golden test.
    """
    return fuse_page_levels(
        blocks, input_w, input_h, doctr_words, target_w, target_h
    )["words"]


def fuse_page_levels(
    blocks: list[dict],
    input_w: int,
    input_h: int,
    doctr_words,
    target_w: int,
    target_h: int,
) -> dict:
    """Word + block levels plus the float geometry charseg needs.

    Returns {"words": [...], "blocks": [...], "geometry": PageGeometry}. The
    "words" value is byte-identical to what `fuse_page` has always returned.
    """
    sx = target_w / input_w if input_w else 1.0
    sy = target_h / input_h if input_h else 1.0
    blocks_std = [_rescale(b.get("bbox", [0, 0, 0, 0]), sx, sy) for b in blocks]

    word_boxes: list[Box] = []
    word_confs: list[float] = []
    for d in doctr_words:
        x1 = float(d[0]) * target_w
        y1 = float(d[1]) * target_h
        x2 = float(d[2]) * target_w
        y2 = float(d[3]) * target_h
        conf = float(d[4]) if len(d) > 4 else 1.0
        if x2 - x1 <= 0 or y2 - y1 <= 0:
            continue
        word_boxes.append((x1, y1, x2, y2))
        word_confs.append(conf)

    # Bucket word boxes by owning block.
    buckets: dict[Optional[int], list[int]] = {}
    for wi in range(len(word_boxes)):
        bi = _assign_block(word_boxes[wi], blocks_std) if blocks_std else None
        buckets.setdefault(bi, []).append(wi)

    words: list[dict] = []
    geom = PageGeometry()
    next_id = 0
    # block index -> word ids it owns, in emission order.
    block_word_ids: dict[int, list[str]] = {}

    # NOTE: do not reorder this loop. `word_N` ids are assigned by its iteration
    # order (dict insertion order of `buckets`), and vezilka stores user edits
    # against those ids.
    for bi, wis in buckets.items():
        ordered = [wis[k] for k in _reading_order([word_boxes[w] for w in wis])]
        boxes_ordered = [word_boxes[w] for w in ordered]
        tokens = _tokenize(blocks[bi].get("text")) if bi is not None else []
        texts = _distribute_tokens(boxes_ordered, tokens)
        block_id = f"block_{bi}" if bi is not None else None
        for wi, text in zip(ordered, texts):
            word = _emit_word(next_id, text, word_boxes[wi], word_confs[wi])
            words.append(word)
            geom.boxes.append(word_boxes[wi])
            geom.ids.append(word["id"])
            geom.texts.append(text)
            geom.block_ids.append(block_id)
            if bi is not None:
                block_word_ids.setdefault(bi, []).append(word["id"])
            next_id += 1

    return {
        "words": words,
        "blocks": _emit_blocks(blocks, blocks_std, block_word_ids, words),
        "geometry": geom,
    }


def _emit_blocks(
    blocks: list[dict],
    blocks_std: list[Box],
    block_word_ids: dict[int, list[str]],
    words: list[dict],
) -> list[dict]:
    """Re-emit dots.ocr's layout as the block level, in reading order.

    dots.ocr returns blocks already in reading order, so the list index IS the
    reading order and makes a stable id. Blocks that own no word box (a Picture,
    or a header docTR missed) are still emitted — they carry real layout
    information even with no geometry beneath them.

    `confidence` is DERIVED: the mean docTR detection score of the words the
    block owns. It is a geometry-quality proxy, NOT a recognition confidence —
    dots.ocr gives us no per-block recognition score.
    """
    conf_by_id = {w["id"]: w["confidence"] for w in words}
    out: list[dict] = []
    for i, block in enumerate(blocks):
        word_ids = block_word_ids.get(i, [])
        confs = [conf_by_id[wid] for wid in word_ids]
        out.append(
            {
                "id": f"block_{i}",
                "category": block.get("category"),
                "text": block.get("text") or "",
                "bbox": _bbox_dict(blocks_std[i]),
                "confidence": int(round(sum(confs) / len(confs))) if confs else 0,
                "readingOrder": i,
                "wordIds": word_ids,
            }
        )
    return out
