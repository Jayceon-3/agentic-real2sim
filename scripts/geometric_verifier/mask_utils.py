"""Shared validation for manually annotated PNG masks."""

import numpy as np
from PIL import Image

EXPECTED_SIZE = (574, 434)
EXPECTED_FRAMES = (0, 193)


def read_mask(source, *, allow_empty=False):
    with Image.open(source) as image:
        if image.format != "PNG":
            raise ValueError("Mask must be a PNG")
        if image.size != EXPECTED_SIZE:
            raise ValueError(f"Expected 574 x 434, got {image.width} x {image.height}")
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Animated masks are not supported")
        if image.mode not in ("1", "L", "P", "RGB", "RGBA", "LA"):
            raise ValueError(f"Unsupported mask mode: {image.mode}")
        pixels = np.asarray(image.convert("RGBA"))
    if np.any(pixels[:, :, 3] != 255):
        raise ValueError("Mask must be fully opaque; background must be 0, not transparent")
    if not (np.array_equal(pixels[:, :, 0], pixels[:, :, 1])
            and np.array_equal(pixels[:, :, 0], pixels[:, :, 2])):
        raise ValueError("Mask must be grayscale")
    gray = pixels[:, :, 0].copy()
    if not np.all((gray == 0) | (gray == 255)):
        raise ValueError("Mask is not binary: only 0 and 255 are allowed")
    if not allow_empty and not np.any(gray == 255):
        raise ValueError("Mask foreground is empty")
    return Image.fromarray(gray), int(np.count_nonzero(gray))
