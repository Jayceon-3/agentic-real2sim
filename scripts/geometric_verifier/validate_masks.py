"""Check both manually drawn source masks; exits nonzero on any failure."""

import argparse
from pathlib import Path

from mask_utils import EXPECTED_FRAMES, read_mask
from prepare_views import DEFAULT_OUTPUT


def validate_directory(directory):
    valid = True
    for frame in EXPECTED_FRAMES:
        path = Path(directory) / f"{frame:06d}.png"
        try:
            _, count = read_mask(path)
            print(f"PASS {path}: 574 x 434, binary, {count} foreground pixels")
        except (OSError, ValueError) as exc:
            print(f"FAIL {path}: {exc}")
            valid = False
    return valid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mask-dir", type=Path, default=DEFAULT_OUTPUT / "source_masks")
    args = parser.parse_args()
    raise SystemExit(0 if validate_directory(args.mask_dir) else 1)


if __name__ == "__main__":
    main()
