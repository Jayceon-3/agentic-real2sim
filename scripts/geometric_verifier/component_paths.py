"""Repository-relative defaults and read-only resolution of archived provenance."""

import os
from pathlib import Path
import shutil

COMPONENT_DIR = Path(__file__).resolve().parent
WORKSPACE = COMPONENT_DIR.parent.parent


def configured_path(name, default):
    value = Path(os.environ.get(name, str(default))).expanduser()
    return (value if value.is_absolute() else WORKSPACE / value).resolve()


ARCHIVE_ROOT = configured_path("GEOMETRIC_VERIFIER_ARCHIVE_ROOT", WORKSPACE / "experiments")
BASELINE = configured_path(
    "GEOMETRIC_VERIFIER_BASELINE_ROOT",
    ARCHIVE_ROOT / "EXP-002-baseline-tum-office-auto/worktree_outputs",
)
DEFAULT_OUTPUT = configured_path(
    "GEOMETRIC_VERIFIER_RUN_ROOT",
    WORKSPACE / "outputs/geometric-verifier/exp002-v6-desk_front_1",
)
DEFAULT_BLENDER = Path(os.environ.get("BLENDER_BIN") or shutil.which("blender") or "blender")


def ensure_output_path(value):
    path = Path(value).expanduser().resolve()
    allowed = [WORKSPACE / "outputs", DEFAULT_OUTPUT, COMPONENT_DIR]
    if not any(path.is_relative_to(base.resolve()) for base in allowed):
        raise ValueError("Outputs must be under outputs/, the configured run root, or component test fixtures")
    return path


def resolve_input_path(value, run_root=None):
    """Map known legacy prefixes without rewriting the original evidence JSON.

    A matching configured file is preferred. Other absolute/relative inputs keep
    their ordinary meaning; missing files still fail at the caller's read.
    """
    path = Path(value).expanduser()
    text = path.as_posix()
    aliases = [
        ("EXP-002-baseline-tum-office-auto/worktree_outputs/", BASELINE),
        ("verifier_outputs/exp002-v6-desk_front_1/", Path(run_root) if run_root else DEFAULT_OUTPUT),
    ]
    for marker, base in aliases:
        index = text.find(marker)
        if index >= 0:
            candidate = base / text[index + len(marker):]
            if candidate.is_file():
                return candidate.resolve()
    return path.resolve()


def inventory_path(relative):
    """Resolve the old full-archive inventory against explicit local roots."""
    relative = Path(relative)
    parts = relative.parts
    if len(parts) >= 3 and parts[:2] == ("verifier_outputs", "exp002-v6-desk_front_1"):
        return DEFAULT_OUTPUT.joinpath(*parts[2:])
    return ARCHIVE_ROOT / relative
