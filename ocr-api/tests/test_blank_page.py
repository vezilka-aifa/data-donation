"""Gate tests: a page with no detected text must never reach the recognizer.

The thresholds here are not arbitrary. Across the 14 real pages processed on
the GPU box, genuine text pages scored a best docTR detection of 46-66, while
the two blank versos that produced hallucinations both peaked at 31. The
default floor of 40 sits in that gap.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ocr_core import page_has_text  # noqa: E402

DEFAULT_FLOOR = 40


def boxes(*confs):
    """docTR-shaped output: (N,5) of [x1,y1,x2,y2,conf] in relative coords."""
    return np.array([[0.1, 0.1, 0.2, 0.12, c] for c in confs], dtype=np.float32)


def test_empty_detection_is_blank():
    assert page_has_text(boxes(), DEFAULT_FLOOR) is False
    assert page_has_text(np.zeros((0, 5), dtype=np.float32), DEFAULT_FLOOR) is False


def test_observed_blank_verso_is_blank():
    # The two real incidents: specks at 0.30/0.31 that dots.ocr turned into
    # fluent English boilerplate and invented Russian respectively.
    assert page_has_text(boxes(0.31), DEFAULT_FLOOR) is False
    assert page_has_text(boxes(0.30, 0.30, 0.31), DEFAULT_FLOOR) is False


def test_observed_real_pages_have_text():
    # Weakest real page seen (max 0.46) must still pass, along with typical ones.
    assert page_has_text(boxes(0.46), DEFAULT_FLOOR) is True
    assert page_has_text(boxes(0.35, 0.41, 0.58), DEFAULT_FLOOR) is True
    assert page_has_text(boxes(0.66), DEFAULT_FLOOR) is True


def test_single_confident_word_is_not_blank():
    """One real word is a real page. The gate keys on confidence, not count --
    a stamp-only or title page is sparse but legitimate."""
    assert page_has_text(boxes(0.62), DEFAULT_FLOOR) is True


def test_degenerate_boxes_are_ignored():
    """Zero-area boxes are dropped on the same terms as fusion, so a page whose
    only 'confident' detection is degenerate is still blank."""
    degenerate = np.array([[0.5, 0.5, 0.5, 0.5, 0.99]], dtype=np.float32)
    assert page_has_text(degenerate, DEFAULT_FLOOR) is False
    inverted = np.array([[0.6, 0.6, 0.4, 0.4, 0.99]], dtype=np.float32)
    assert page_has_text(inverted, DEFAULT_FLOOR) is False


def test_boundary_is_inclusive():
    assert page_has_text(boxes(0.40), DEFAULT_FLOOR) is True
    assert page_has_text(boxes(0.399), DEFAULT_FLOOR) is False


def test_missing_confidence_column_counts_as_confident():
    """Matches fusion's `conf = d[4] if len(d) > 4 else 1.0` -- a detector that
    reports no score must not be silently treated as a blank page."""
    assert page_has_text(np.array([[0.1, 0.1, 0.2, 0.12]], dtype=np.float32), DEFAULT_FLOOR) is True


def test_floor_zero_disables_the_gate():
    """OCR_BLANK_PAGE_MIN_CONFIDENCE=0 restores the pre-gate behaviour, so the
    gate can be switched off in config without a deploy."""
    assert page_has_text(boxes(0.31), 0) is True
    assert page_has_text(boxes(0.0), 0) is True
    # Still blank when there is genuinely nothing detected.
    assert page_has_text(boxes(), 0) is False


def test_floor_hundred_demands_a_perfect_score():
    assert page_has_text(boxes(1.0), 100) is True
    assert page_has_text(boxes(0.99), 100) is False
