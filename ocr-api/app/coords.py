"""Mapping between original image pixels and the standardized 2480x3508 canvas.

The engine runs everything on the letterboxed canvas, because that is the space
the vezilka word-JSON contract is defined in. For inspection you usually want
boxes back on the image you actually uploaded.

`letterbox_image` already returns (scale, dx, dy), and letterboxing is a pure
similarity transform, so the two spaces are exactly interconvertible. That means
the pipeline runs ONCE, in standardized space (identical to production), and the
original-space view is derived — rather than running detection twice and hoping
the two agree.
"""
from dataclasses import dataclass

Box = tuple[float, float, float, float]  # x1, y1, x2, y2


@dataclass(frozen=True)
class Letterbox:
    """The affine map produced by `letterbox_image`.

    standardized = original * scale + (dx, dy)
    """

    scale: float
    dx: float
    dy: float
    orig_w: int
    orig_h: int
    target_w: int
    target_h: int

    @classmethod
    def fit(cls, orig_w: int, orig_h: int, target_w: int, target_h: int) -> "Letterbox":
        """Recompute the transform `letterbox_image` would apply.

        Mirrors that function exactly — resize preserving aspect ratio, then
        centre on the canvas. Kept in step with app/vendored/letterbox.py.
        """
        scale = min(target_w / orig_w, target_h / orig_h)
        new_w = int(round(orig_w * scale))
        new_h = int(round(orig_h * scale))
        return cls(
            scale=scale,
            dx=(target_w - new_w) // 2,
            dy=(target_h - new_h) // 2,
            orig_w=orig_w,
            orig_h=orig_h,
            target_w=target_w,
            target_h=target_h,
        )

    def to_standard(self, box: Box) -> Box:
        return (
            box[0] * self.scale + self.dx,
            box[1] * self.scale + self.dy,
            box[2] * self.scale + self.dx,
            box[3] * self.scale + self.dy,
        )

    def to_original(self, box: Box) -> Box:
        if self.scale <= 0:
            return box
        return (
            (box[0] - self.dx) / self.scale,
            (box[1] - self.dy) / self.scale,
            (box[2] - self.dx) / self.scale,
            (box[3] - self.dy) / self.scale,
        )

    def clamp_original(self, box: Box) -> Box:
        """Clip to the original image. Boxes touching the letterbox padding can
        land marginally outside it once mapped back."""
        return (
            max(0.0, min(box[0], self.orig_w)),
            max(0.0, min(box[1], self.orig_h)),
            max(0.0, min(box[2], self.orig_w)),
            max(0.0, min(box[3], self.orig_h)),
        )


def bbox_dict(box: Box) -> dict:
    """{x,y,w,h} top-left + size — the vezilka bbox convention."""
    x1, y1, x2, y2 = box
    return {
        "x": int(round(x1)),
        "y": int(round(y1)),
        "w": int(round(x2 - x1)),
        "h": int(round(y2 - y1)),
    }


def remap_entry(entry: dict, lb: Letterbox | None) -> dict:
    """Return a copy of a level entry with its bbox in original-image space.

    `lb=None` means "already in the space you want" and is a no-op.
    """
    if lb is None:
        return entry
    b = entry["bbox"]
    box: Box = (b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"])
    return {**entry, "bbox": bbox_dict(lb.clamp_original(lb.to_original(box)))}
