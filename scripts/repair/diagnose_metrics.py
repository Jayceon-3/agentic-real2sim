"""Rules that turn Task 2 per-view silhouette metrics into repair diagnoses.

The Task 2 verifier reports measurements and does not attribute a cause. These
rules read them the way the repair policy needs: which kind of correction to
try first, and for scale an estimate of its size.

Measured on EXP-002 v6 `desk_front_1` against masks rendered from the clean
scene (frames 0 and 193):

- A uniform scale error moves the rendered/reference area ratio to the same
  side of 1 in every view, with bounding-box width and height both changing in
  that direction. Projected area goes with the square of length, so the scale
  error is about sqrt(area ratio): +8% gave 1.055 and 1.082, -8% gave 0.934
  and 0.905.
- A 5 cm shift also lowers the area ratio (to 0.90-0.99, through occlusion) and
  moves the centroid, but the bounding box does not grow or shrink in both
  dimensions in both views.

So scale is diagnosed, with a size, only on the full signature. Otherwise the
object is treated as misplaced, with no size: the policy probes. The other kind
is always listed second so the policy can fall through to it.
"""
import math

AREA_TOLERANCE = 0.05   # |area ratio - 1| above this counts as an area change
BBOX_TOLERANCE_PX = 3   # bounding-box change below this is treated as none


def _scale_signature(view, sign):
    """Whether one view looks uniformly larger (sign=+1) or smaller (sign=-1)."""
    ratio = view.get("area_ratio")
    width = view.get("bbox_width_difference_pixels")
    height = view.get("bbox_height_difference_pixels")
    if ratio is None or width is None or height is None:
        return False
    return (sign * (ratio - 1) > AREA_TOLERANCE
            and sign * width >= BBOX_TOLERANCE_PX and sign * height >= BBOX_TOLERANCE_PX)


def scale_estimate(views):
    """Estimated current/true uniform scale if every view shows the scale signature, else None."""
    views = [v for v in views if v.get("valid")]
    for sign in (1, -1):
        if views and all(_scale_signature(v, sign) for v in views):
            return sum(math.sqrt(v["area_ratio"]) for v in views) / len(views)
    return None


def diagnose(views, sizes=True):
    """Diagnoses for a failing object, most likely first.

    With sizes=False the scale estimate is withheld, leaving only the ordering.
    """
    if not any(v.get("valid") for v in views):
        return [{"type": "silhouette_mismatch", "confidence": 0.9}]
    estimate = scale_estimate(views)
    if estimate is None:
        return [{"type": "position_mismatch", "confidence": 0.7},
                {"type": "scale_mismatch", "confidence": 0.5}]
    scale = {"type": "scale_mismatch", "confidence": 0.8}
    if sizes:
        scale["factor"] = [1 / estimate] * 3
    return [scale, {"type": "position_mismatch", "confidence": 0.6}]
