"""Tests for character segmentation.

Synthetic pages with glyphs drawn at known positions, so "did the cut land in
the gap" is decidable. The adversarial cases mirror the real failure modes:
Cyrillic glyphs with internal white channels (ш, щ, ц, н, и), touching glyphs,
and the ~12% of fusion "words" that contain an interior space.

These prove the boxes are WELL-FORMED and land on the drawn glyphs. They cannot
prove correctness on real scans — that needs the visual overlay in the Gradio tab.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.charseg import (  # noqa: E402
    HYBRID,
    METRICS,
    NONE,
    PROJECTION,
    SegConfig,
    advance_widths,
    glyph_clusters,
    segment_word,
)
from app.vendored.searchable_pdf import register_font  # noqa: E402

FONT = register_font()
CFG = SegConfig()

PAGE_W, PAGE_H = 600, 120
BOX_Y0, BOX_Y1 = 30, 90          # word box vertical extent
GLYPH_PAD_Y = 12                 # ink is inset vertically, as real text is
DUTY = 0.6                       # fraction of each cell the glyph ink occupies


def blank_page() -> np.ndarray:
    return np.full((PAGE_H, PAGE_W), 255, np.uint8)


def draw_glyphs(page: np.ndarray, spans: list[tuple[int, int]]) -> None:
    for x0, x1 in spans:
        page[BOX_Y0 + GLYPH_PAD_Y : BOX_Y1 - GLYPH_PAD_Y, x0:x1] = 0


def layout(text: str, x0: int = 60, x1: int = 520) -> tuple[list[tuple[int, int]], list[str]]:
    """Place glyph ink at DejaVu-proportional positions, with real gaps between.

    Mirrors what the segmenter's font-metric prior expects, so a correct
    implementation should find every gap.
    """
    clusters = glyph_clusters(text)
    adv = advance_widths(clusters, FONT)
    total = sum(adv)
    spans, cursor = [], float(x0)
    for cluster, a in zip(clusters, adv):
        cell = (x1 - x0) * a / total
        if cluster.strip():
            inset = cell * (1.0 - DUTY) / 2.0
            spans.append((int(round(cursor + inset)), int(round(cursor + cell - inset))))
        cursor += cell
    return spans, clusters


def build(text: str, x0: int = 60, x1: int = 520):
    page = blank_page()
    spans, _ = layout(text, x0, x1)
    draw_glyphs(page, spans)
    return page, (float(x0), float(BOX_Y0), float(x1), float(BOX_Y1)), spans


def assert_invariants(entries, box):
    """Must hold for every result regardless of source or input quality.

    Containment is asserted EXACTLY, not within a tolerance: character boxes are
    clipped to the word box precisely so `x + w <= imageWidth` cannot be violated
    at the page edge, which would break the vezilka contract.
    """
    bx1, by1, bx2, by2 = box
    prev_x2 = None
    for _, (x1, y1, x2, y2) in entries:
        assert x2 > x1, "zero or negative width"
        assert y2 > y1, "zero or negative height"
        assert x1 >= bx1 and x2 <= bx2, "escapes the word box in x"
        assert y1 >= by1 and y2 <= by2, "escapes the word box in y"
        if prev_x2 is not None:
            assert x1 >= prev_x2, "boxes are out of order or overlapping"
        prev_x2 = x2


# ---------------------------------------------------------------- clustering

def test_glyph_clusters_basic():
    assert glyph_clusters("abc") == ["a", "b", "c"]
    assert glyph_clusters("") == []
    assert glyph_clusters("а б") == ["а", " ", "б"]


def test_glyph_clusters_merges_combining_marks():
    """Decomposed и + combining grave must be ONE cluster, not two."""
    decomposed = "ѝ"  # и + combining grave -> ѝ
    assert len(glyph_clusters(decomposed)) == 1


def test_advance_widths_are_positive_for_cyrillic():
    clusters = glyph_clusters("шіа")
    widths = advance_widths(clusters, FONT)
    assert all(w > 0 for w in widths)
    # relative widths are the whole point of the prior
    assert widths[0] > widths[1], "ш should be wider than і"


# ------------------------------------------------------------ happy path

def test_clean_separated_glyphs_use_projection():
    page, box, spans = build("абв")
    entries, source = segment_word(page, box, "абв", FONT, CFG)
    assert source == PROJECTION
    assert [c for c, _ in entries] == ["а", "б", "в"]
    assert_invariants(entries, box)


def test_each_box_contains_its_glyph():
    text = "абвгд"
    page, box, spans = build(text)
    entries, _ = segment_word(page, box, text, FONT, CFG)
    assert len(entries) == len(spans)
    for (_, (x1, _, x2, _)), (gx0, gx1) in zip(entries, spans):
        assert x1 <= gx0 + 1, "box starts after its glyph"
        assert x2 >= gx1 - 1, "box ends before its glyph"


def test_cuts_land_in_the_gaps():
    """Every boundary must fall in white space, not through ink."""
    text = "абвг"
    page, box, spans = build(text)
    entries, source = segment_word(page, box, text, FONT, CFG)
    assert source == PROJECTION
    for (_, (_, _, x2, _)), (_, gx1), (gx0_next, _) in zip(
        entries[:-1], spans[:-1], spans[1:]
    ):
        assert gx1 <= x2 <= gx0_next, f"cut at {x2} runs through ink"


# ------------------------------------------------------------ adversarial

def test_single_glyph_is_not_split():
    page = blank_page()
    draw_glyphs(page, [(200, 260)])
    box = (180.0, float(BOX_Y0), 280.0, float(BOX_Y1))
    entries, source = segment_word(page, box, "а", FONT, CFG)
    assert len(entries) == 1
    assert_invariants(entries, box)


def test_internal_valleys_do_not_split_one_glyph():
    """A ш-like glyph is three strokes with two deep white channels. With N=1
    the segmenter must not be tempted to cut it."""
    page = blank_page()
    for x0 in (200, 230, 260):
        draw_glyphs(page, [(x0, x0 + 12)])
    box = (190.0, float(BOX_Y0), 285.0, float(BOX_Y1))
    entries, _ = segment_word(page, box, "ш", FONT, CFG)
    assert len(entries) == 1, "split a single glyph on its internal channels"


def test_internal_valleys_are_suppressed_across_glyphs():
    """Two ш-like glyphs: 6 strokes, 5 valleys, but only ONE is a real boundary.
    The min-separation constraint on candidate valleys is what prevents cutting
    at an intra-glyph channel."""
    page = blank_page()
    strokes = [(120, 132), (150, 162), (180, 192),   # ш #1
               (260, 272), (290, 302), (320, 332)]   # ш #2
    draw_glyphs(page, strokes)
    box = (110.0, float(BOX_Y0), 345.0, float(BOX_Y1))
    entries, _ = segment_word(page, box, "шш", FONT, CFG)
    assert len(entries) == 2
    cut = entries[0][1][2]
    assert 192 <= cut <= 260, f"cut at {cut} fell inside a glyph, not between them"
    assert_invariants(entries, box)


def test_touching_glyphs_fall_back_without_crashing():
    """Solid ink, no gaps: no valley is acceptable, so cuts snap to the metric
    seeds. Result must still be well-formed."""
    page = blank_page()
    draw_glyphs(page, [(100, 400)])
    box = (100.0, float(BOX_Y0), 400.0, float(BOX_Y1))
    entries, source = segment_word(page, box, "абвг", FONT, CFG)
    assert source in (HYBRID, METRICS)
    assert len(entries) == 4
    assert_invariants(entries, box)


def test_interior_space_emits_no_box_and_splits_correctly():
    """The measured 12.4% case: two visual words merged into one fusion box."""
    text = "аб вг"
    page, box, spans = build(text)
    entries, _ = segment_word(page, box, text, FONT, CFG)
    assert [c for c, _ in entries] == ["а", "б", "в", "г"], "space must not emit a box"
    assert_invariants(entries, box)
    # the gap left by the space is real: б->в must be wider than а->б
    gap_within = entries[1][1][0] - entries[0][1][2]
    gap_across = entries[2][1][0] - entries[1][1][2]
    assert gap_across >= gap_within


# ------------------------------------------------------------ degenerate

def test_empty_text_returns_nothing():
    page = blank_page()
    box = (100.0, float(BOX_Y0), 300.0, float(BOX_Y1))
    assert segment_word(page, box, "", FONT, CFG) == ([], NONE)


def test_whitespace_only_text_returns_nothing():
    page = blank_page()
    box = (100.0, float(BOX_Y0), 300.0, float(BOX_Y1))
    assert segment_word(page, box, "   ", FONT, CFG) == ([], NONE)


def test_blank_crop_falls_back_to_metrics():
    """docTR false positive: a box with no ink in it."""
    page = blank_page()
    box = (100.0, float(BOX_Y0), 300.0, float(BOX_Y1))
    entries, source = segment_word(page, box, "абв", FONT, CFG)
    assert source == METRICS
    assert len(entries) == 3
    assert_invariants(entries, box)


def test_solid_ink_crop_falls_back_to_metrics():
    """A stamp or photo region, not text."""
    page = blank_page()
    page[BOX_Y0:BOX_Y1, 100:300] = 0
    box = (100.0, float(BOX_Y0), 300.0, float(BOX_Y1))
    entries, source = segment_word(page, box, "абв", FONT, CFG)
    assert source == METRICS
    assert_invariants(entries, box)


def test_degenerate_box_falls_back_to_metrics():
    page = blank_page()
    box = (100.0, 50.0, 103.0, 53.0)
    entries, source = segment_word(page, box, "аб", FONT, CFG)
    assert source == METRICS
    assert_invariants(entries, box)


def test_box_clamped_to_page_bounds():
    """A box running off the page edge must not produce out-of-page geometry."""
    page = blank_page()
    box = (PAGE_W - 40.0, float(BOX_Y0), PAGE_W + 200.0, float(BOX_Y1))
    entries, _ = segment_word(page, box, "аб", FONT, CFG)
    for _, (_, _, x2, _) in entries:
        assert x2 <= PAGE_W + 0.5


@pytest.mark.parametrize("text", ["а", "аб", "абв", "привет", "аб вг", "1234", "а.б,"])
def test_invariants_hold_across_inputs(text):
    page, box, _ = build(text)
    entries, source = segment_word(page, box, text, FONT, CFG)
    assert source in (PROJECTION, HYBRID, METRICS, NONE)
    assert len(entries) == len([c for c in glyph_clusters(text) if c.strip()])
    assert_invariants(entries, box)


def test_tight_mode_shrinks_boxes_to_ink():
    text = "абв"
    page, box, spans = build(text)
    loose, _ = segment_word(page, box, text, FONT, CFG)
    tight, _ = segment_word(page, box, text, FONT, SegConfig(tight=True))
    assert len(loose) == len(tight)
    for (_, lb), (_, tb) in zip(loose, tight):
        assert (tb[2] - tb[0]) <= (lb[2] - lb[0]) + 0.5
        assert (tb[3] - tb[1]) <= (lb[3] - lb[1]) + 0.5
