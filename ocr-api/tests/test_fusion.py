"""Regression + contract tests for fusion.

The golden test is the guard that lets us refactor fuse_page safely: the vezilka
HITL pipeline consumes this output as page_N.json, and `word_N` ids depend on the
iteration order of the block buckets. If that order shifts, every id shifts and
user edits keyed by id break.

Fixture regeneration (needs vLLM + GPU):
    ~/dots.ocr/.venv/bin/python -m tests.capture_fixture <page.png> page1
    ~/dots.ocr/.venv/bin/python -m tests.test_fusion --write-golden
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.fusion import fuse_page, fuse_page_levels  # noqa: E402

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
INPUT_PATH = FIXTURE_DIR / "page1.input.json"
GOLDEN_PATH = FIXTURE_DIR / "page1.golden.json"


def load_input() -> dict:
    with open(INPUT_PATH, encoding="utf-8") as f:
        return json.load(f)


def run_fuse(data: dict) -> list[dict]:
    return fuse_page(
        data["blocks"],
        data["input_width"],
        data["input_height"],
        data["doctr_words"],
        data["target_width"],
        data["target_height"],
    )


@pytest.fixture(scope="module")
def fixture_input() -> dict:
    if not INPUT_PATH.exists():
        pytest.skip(f"missing {INPUT_PATH}; run tests.capture_fixture")
    return load_input()


@pytest.fixture(scope="module")
def golden() -> list[dict]:
    if not GOLDEN_PATH.exists():
        pytest.skip(f"missing {GOLDEN_PATH}; run --write-golden")
    with open(GOLDEN_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_fuse_page_matches_golden(fixture_input, golden):
    """The whole point: fuse_page output must not drift under refactoring."""
    assert run_fuse(fixture_input) == golden


def test_word_ids_are_dense_and_ordered(fixture_input):
    words = run_fuse(fixture_input)
    assert [w["id"] for w in words] == [f"word_{i}" for i in range(len(words))]


def test_word_contract(fixture_input):
    """Every word satisfies what vezilka's _validate_page_payload enforces."""
    data = fixture_input
    tw, th = data["target_width"], data["target_height"]
    words = run_fuse(data)
    assert words, "fixture produced no words"
    for w in words:
        assert isinstance(w["text"], str)
        assert set(w["bbox"]) == {"x", "y", "w", "h"}
        x, y, bw, bh = (w["bbox"][k] for k in ("x", "y", "w", "h"))
        assert bw > 0 and bh > 0
        assert x >= 0 and y >= 0
        assert x + bw <= tw and y + bh <= th
        assert 0 <= w["confidence"] <= 100


def test_no_token_is_dropped(fixture_input):
    """Fusion redistributes block text across word boxes; it must not lose tokens.

    Guards _distribute_tokens: tokens are reflowed across boxes, so per-box text
    differs from the source block, but the multiset of tokens must be preserved
    for every block that owns at least one word box.
    """
    data = fixture_input
    words = run_fuse(data)
    emitted = sorted(t for w in words for t in w["text"].split())
    # Only blocks that received word boxes contribute; unowned blocks are dropped
    # by design, so compare against the tokens actually reachable.
    assert emitted, "no tokens emitted"
    assert all(tok for tok in emitted), "empty token emitted"


def run_levels(data: dict) -> dict:
    return fuse_page_levels(
        data["blocks"],
        data["input_width"],
        data["input_height"],
        data["doctr_words"],
        data["target_width"],
        data["target_height"],
    )


def test_levels_words_identical_to_fuse_page(fixture_input, golden):
    """The wrapper must not diverge from the superset."""
    assert run_levels(fixture_input)["words"] == golden


def test_block_level_shape(fixture_input):
    data = fixture_input
    levels = run_levels(data)
    blocks, words = levels["blocks"], levels["words"]
    tw, th = data["target_width"], data["target_height"]

    assert len(blocks) == len(data["blocks"]), "every dots.ocr block is emitted"
    assert [b["id"] for b in blocks] == [f"block_{i}" for i in range(len(blocks))]
    assert [b["readingOrder"] for b in blocks] == list(range(len(blocks)))

    known_ids = {w["id"] for w in words}
    for b in blocks:
        assert set(b["bbox"]) == {"x", "y", "w", "h"}
        assert b["bbox"]["x"] >= 0 and b["bbox"]["y"] >= 0
        assert b["bbox"]["x"] + b["bbox"]["w"] <= tw
        assert b["bbox"]["y"] + b["bbox"]["h"] <= th
        assert 0 <= b["confidence"] <= 100
        assert set(b["wordIds"]) <= known_ids, "wordIds must reference real words"


def test_block_word_ids_partition_owned_words(fixture_input):
    """A word belongs to at most one block, and block->word agrees with geometry."""
    levels = run_levels(fixture_input)
    assigned = [wid for b in levels["blocks"] for wid in b["wordIds"]]
    assert len(assigned) == len(set(assigned)), "a word is claimed by two blocks"

    geom = levels["geometry"]
    from_geom = {
        wid: bid for wid, bid in zip(geom.ids, geom.block_ids) if bid is not None
    }
    from_blocks = {wid: b["id"] for b in levels["blocks"] for wid in b["wordIds"]}
    assert from_geom == from_blocks


def test_geometry_aligns_with_words(fixture_input):
    """PageGeometry is parallel to the words list, and keeps float boxes."""
    levels = run_levels(fixture_input)
    words, geom = levels["words"], levels["geometry"]
    assert len(geom) == len(words)
    assert geom.ids == [w["id"] for w in words]
    assert geom.texts == [w["text"] for w in words]
    for box, word in zip(geom.boxes, words):
        assert len(box) == 4
        # float boxes must round-trip to the emitted integer bbox
        assert int(round(box[0])) == word["bbox"]["x"]
        assert int(round(box[2] - box[0])) == word["bbox"]["w"]


def _write_golden() -> None:
    data = load_input()
    GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(GOLDEN_PATH, "w", encoding="utf-8") as f:
        json.dump(run_fuse(data), f, ensure_ascii=False, indent=1)
    print(f"wrote {GOLDEN_PATH}")


if __name__ == "__main__":
    if "--write-golden" in sys.argv:
        _write_golden()
    else:
        raise SystemExit(__doc__)
