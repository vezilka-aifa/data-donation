"""Assemble the three granularity levels (block / word / character) for a page.

The word level is exactly what the engine has always produced. Blocks come free
from `fusion.fuse_page_levels` — dots.ocr's layout, which fusion already computes
and used to discard. Characters come from `charseg`, which subdivides each word
box constrained by the character count dots.ocr gives us.

Everything is computed once in standardized (2480x3508) space, matching the
engine exactly, and optionally remapped to original-image space on the way out.

The `stats` block is the point of the whole exercise: `sources` tells you whether
character segmentation is working, and `empty_text_words` / `multi_token_words`
tell you whether FUSION is the thing holding it back. On a real page those two
are the dominant error term — see CLAUDE.md.
"""
import time
from collections import Counter

import numpy as np

from .charseg import NONE, SegConfig, glyph_clusters, segment_word
from .coords import Letterbox, bbox_dict, remap_entry
from .fusion import fuse_page_levels

BLOCK, WORD, CHAR = "blocks", "words", "chars"
LEVELS = (BLOCK, WORD, CHAR)


def _page(level: str, entries: list[dict], width: int, height: int, page: int) -> dict:
    return {"page": page, "imageWidth": width, "imageHeight": height, level: entries}


def build_levels(
    blocks: list[dict],
    input_w: int,
    input_h: int,
    doctr_words,
    gray: np.ndarray,
    *,
    target_w: int,
    target_h: int,
    font_name: str,
    cfg: SegConfig | None = None,
    letterbox: Letterbox | None = None,
    page: int = 1,
    want_chars: bool = True,
) -> dict:
    """Build all three levels for one page.

    `gray` is the standardized page as a 2-D uint8 array (the space the boxes are
    computed in). `letterbox`, if given, remaps the emitted geometry back to
    original-image space; pass None to keep standardized coordinates.

    Returns {"blocks": page_dict, "words": page_dict, "chars": page_dict,
             "stats": {...}}.
    """
    cfg = cfg or SegConfig()
    t0 = time.perf_counter()
    fused = fuse_page_levels(blocks, input_w, input_h, doctr_words, target_w, target_h)
    fuse_ms = (time.perf_counter() - t0) * 1000.0

    geom = fused["geometry"]
    conf_by_word = {w["id"]: w["confidence"] for w in fused["words"]}

    chars: list[dict] = []
    sources: Counter = Counter()
    t1 = time.perf_counter()
    if want_chars:
        for box, text, word_id, block_id in zip(
            geom.boxes, geom.texts, geom.ids, geom.block_ids
        ):
            entries, source = segment_word(gray, box, text, font_name, cfg)
            sources[source] += 1
            if source == NONE:
                continue
            for cluster, cbox in entries:
                chars.append(
                    {
                        "id": f"char_{len(chars)}",
                        "text": cluster,
                        "bbox": bbox_dict(cbox),
                        # Characters have no independent confidence — inherit the
                        # parent word's docTR detection score. Segmentation
                        # quality lives in `source`, deliberately kept separate
                        # so `confidence` never means two different things.
                        "confidence": conf_by_word.get(word_id, 0),
                        "wordId": word_id,
                        "blockId": block_id,
                        "source": source,
                    }
                )
    char_ms = (time.perf_counter() - t1) * 1000.0

    out_w, out_h = (
        (letterbox.orig_w, letterbox.orig_h) if letterbox else (target_w, target_h)
    )
    payload = {
        BLOCK: _page(
            BLOCK, [remap_entry(b, letterbox) for b in fused["blocks"]], out_w, out_h, page
        ),
        WORD: _page(
            WORD, [remap_entry(w, letterbox) for w in fused["words"]], out_w, out_h, page
        ),
        CHAR: _page(
            CHAR, [remap_entry(c, letterbox) for c in chars], out_w, out_h, page
        ),
        "stats": _stats(fused, chars, sources, fuse_ms, char_ms),
    }
    return payload


def _stats(
    fused: dict, chars: list[dict], sources: Counter, fuse_ms: float, char_ms: float
) -> dict:
    """Diagnostics. The fusion counters matter as much as the segmentation ones."""
    texts = fused["geometry"].texts
    n_words = len(texts)
    empty = sum(1 for t in texts if not t.strip())
    multi = sum(1 for t in texts if " " in t.strip())
    expected_chars = sum(
        len([c for c in glyph_clusters(t) if c.strip()]) for t in texts
    )
    return {
        "blocks": len(fused["blocks"]),
        "words": n_words,
        "chars": len(chars),
        "expected_chars": expected_chars,
        "sources": dict(sources),
        # A word box fusion gave no text produces no characters at all; a box it
        # gave two tokens produces phantom ones. Both are fusion artefacts and
        # they are symmetric — every merged token is a token stolen from a
        # neighbour. This is the ceiling on character quality.
        "empty_text_words": empty,
        "multi_token_words": multi,
        "fusion_ms": round(fuse_ms, 1),
        "charseg_ms": round(char_ms, 1),
    }


def summarize(stats: dict) -> str:
    """One-glance markdown summary for the UI."""
    n = max(1, stats["words"])
    src = stats["sources"]
    order = ["projection", "hybrid", "metrics", "none"]
    parts = [
        f"`{k}` **{src[k]}** ({100 * src[k] / n:.1f}%)" for k in order if src.get(k)
    ]
    lines = [
        f"**Levels** — blocks **{stats['blocks']}** · words **{stats['words']}** · "
        f"chars **{stats['chars']}** / {stats['expected_chars']} expected",
        "",
        f"**Segmentation quality** — {' · '.join(parts) if parts else 'n/a'}",
        "",
        f"**Fusion limits** — {stats['empty_text_words']} words with no text "
        f"({100 * stats['empty_text_words'] / n:.1f}%, these get no characters) · "
        f"{stats['multi_token_words']} words holding 2+ tokens "
        f"({100 * stats['multi_token_words'] / n:.1f}%, these get phantom characters)",
        "",
        f"*fusion {stats['fusion_ms']} ms · charseg {stats['charseg_ms']} ms*",
    ]
    return "\n".join(lines)
