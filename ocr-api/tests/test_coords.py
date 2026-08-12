"""Coordinate transform tests.

The pipeline runs in standardized space and derives original space from it, so a
dx/dy swap or an inverted scale would silently put every box in the wrong place
while still producing well-formed output. These catch that.

`Letterbox.fit` duplicates the arithmetic in app/vendored/letterbox.py — the
agreement test below is what keeps the two from drifting.
"""
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.coords import Letterbox, bbox_dict, remap_entry  # noqa: E402
from app.vendored.letterbox import letterbox_image  # noqa: E402

STD_W, STD_H = 2480, 3508

SHAPES = [
    (1240, 1754),   # portrait, exact half scale
    (2480, 3508),   # already standardized, identity
    (3508, 2480),   # landscape
    (1000, 1000),   # square
    (800, 3000),    # very tall
    (4000, 500),    # very wide
]


@pytest.mark.parametrize("orig_w,orig_h", SHAPES)
def test_fit_matches_letterbox_image(orig_w, orig_h):
    """Letterbox.fit must reproduce what letterbox_image actually does."""
    img = Image.new("RGB", (orig_w, orig_h), (255, 255, 255))
    _, scale, dx, dy = letterbox_image(img, STD_W, STD_H)
    lb = Letterbox.fit(orig_w, orig_h, STD_W, STD_H)
    assert lb.scale == pytest.approx(scale)
    assert (lb.dx, lb.dy) == (dx, dy)


@pytest.mark.parametrize("orig_w,orig_h", SHAPES)
def test_round_trip_is_identity(orig_w, orig_h):
    lb = Letterbox.fit(orig_w, orig_h, STD_W, STD_H)
    for box in [
        (0.0, 0.0, float(orig_w), float(orig_h)),
        (10.0, 20.0, 110.0, 60.0),
        (orig_w / 2, orig_h / 2, orig_w / 2 + 5, orig_h / 2 + 5),
    ]:
        back = lb.to_original(lb.to_standard(box))
        assert back == pytest.approx(box, abs=1e-6)


@pytest.mark.parametrize("orig_w,orig_h", SHAPES)
def test_full_page_maps_inside_the_canvas(orig_w, orig_h):
    """The whole image must land within the standardized canvas, centred."""
    lb = Letterbox.fit(orig_w, orig_h, STD_W, STD_H)
    x1, y1, x2, y2 = lb.to_standard((0.0, 0.0, float(orig_w), float(orig_h)))
    assert x1 >= -1 and y1 >= -1
    assert x2 <= STD_W + 1 and y2 <= STD_H + 1
    # centred: equal padding on both axes, within rounding
    assert abs((x1) - (STD_W - x2)) <= 2
    assert abs((y1) - (STD_H - y2)) <= 2


def test_dx_dy_are_not_swapped():
    """A tall image pads horizontally only; a wide one pads vertically only.

    This is the test that actually catches a dx/dy transposition — a square
    canvas or a symmetric image would hide it.
    """
    tall = Letterbox.fit(800, 3000, STD_W, STD_H)
    assert tall.dy == 0, "a tall image should not be padded vertically"
    assert tall.dx > 0

    wide = Letterbox.fit(4000, 500, STD_W, STD_H)
    assert wide.dx == 0, "a wide image should not be padded horizontally"
    assert wide.dy > 0


def test_scale_direction_is_not_inverted():
    """Upscaling a small image must produce scale > 1, not < 1."""
    assert Letterbox.fit(1240, 1754, STD_W, STD_H).scale == pytest.approx(2.0)
    assert Letterbox.fit(4960, 7016, STD_W, STD_H).scale == pytest.approx(0.5)


def test_bbox_dict_is_top_left_plus_size():
    assert bbox_dict((10.0, 20.0, 40.0, 70.0)) == {"x": 10, "y": 20, "w": 30, "h": 50}


def test_remap_entry_preserves_other_fields():
    lb = Letterbox.fit(1240, 1754, STD_W, STD_H)
    entry = {"id": "char_3", "text": "ш", "bbox": {"x": 100, "y": 200, "w": 20, "h": 40},
             "confidence": 55, "source": "projection"}
    out = remap_entry(entry, lb)
    assert out["id"] == "char_3" and out["text"] == "ш"
    assert out["confidence"] == 55 and out["source"] == "projection"
    assert out["bbox"] != entry["bbox"]
    assert entry["bbox"] == {"x": 100, "y": 200, "w": 20, "h": 40}, "input mutated"


def test_remap_entry_none_is_noop():
    entry = {"id": "word_0", "bbox": {"x": 1, "y": 2, "w": 3, "h": 4}}
    assert remap_entry(entry, None) is entry


def test_remap_clamps_to_the_original_image():
    """A box sitting in the letterbox padding maps outside the image; clamping
    keeps emitted geometry inside the page it claims to describe."""
    lb = Letterbox.fit(800, 3000, STD_W, STD_H)
    entry = {"bbox": {"x": 0, "y": 0, "w": 30, "h": 30}}  # inside the left padding
    out = remap_entry(entry, lb)
    assert out["bbox"]["x"] >= 0
    assert out["bbox"]["x"] + out["bbox"]["w"] <= lb.orig_w
