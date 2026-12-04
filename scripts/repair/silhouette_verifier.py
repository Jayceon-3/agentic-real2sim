"""Silhouette verifier: the Task 2 geometric verifier behind the repair feedback format.

Renders the visible mask of one object with scripts/geometric_verifier (CPU
ray casting, fixed source cameras), scores it against reference masks with that
component's `score_masks`, and writes verifier feedback (feedback.schema.json).
Task 2 reports measurements only; the diagnoses come from diagnose_metrics.py.

    python3 scripts/repair/silhouette_verifier.py --scene CANDIDATE.blend \\
        --reference REFERENCE_DIR --out NEW_DIR

REFERENCE_DIR holds one binary PNG per source frame, named by the zero-padded
frame number (000000.png, 000193.png): either masks rendered from a trusted
scene (`--render-reference`) or independent manual source masks. The frames
scored are those with a reference mask. The score is the equal-view mean
silhouette IoU. An optional REFERENCE_DIR/ignore/NNNNNN.png marks pixels of that
view (white) that are left out of both masks before scoring.

--object-id names the authored `instance_id` root of the object (default
desk_front_1). The source views come from one of:

    --views DIR   a prepared views directory (views.json, source_frames/ and the
                  cameras.json it names), for any reconstruction
    (default)     the EXP-002 archive: set GEOMETRIC_VERIFIER_BASELINE_ROOT to its
                  `worktree_outputs` directory (scripts/geometric_verifier/README.md)

Set BLENDER_BIN to Blender or pass --blender.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TASK2 = HERE.parent / "geometric_verifier"
sys.path.insert(0, str(HERE))
import diagnose_metrics  # noqa: E402
import feedback as feedback_schema  # noqa: E402

NAME, VERSION = "task2-silhouette", "1"
OBJECT_ID = "desk_front_1"  # default object and frames: the EXP-002 v6 study
FRAMES = (0, 193)
IGNORE_DIR = "ignore"  # optional REFERENCE_DIR/ignore/NNNNNN.png: white pixels are not scored
PASS_IOU = 0.90  # Task 2's development-only cutoff on mean IoU against rendered references
VIEW_METRICS = {  # feedback metric name -> key in score_masks output
    "iou": "silhouette_iou", "area_ratio": "area_ratio", "precision": "precision",
    "recall": "recall", "centroid_dx_px": "centroid_dx_pixels",
    "centroid_dy_px": "centroid_dy_pixels", "bbox_dw_px": "bbox_width_difference_pixels",
    "bbox_dh_px": "bbox_height_difference_pixels",
    "intersection_px": "intersection_pixels", "union_px": "union_pixels",
}


def _task2():
    """Import the Task 2 scoring module (needs numpy and Pillow)."""
    if str(TASK2) not in sys.path:
        sys.path.insert(0, str(TASK2))
    import score_iou
    return score_iou


def mask_name(frame):
    return f"{frame:06d}.png"


def mask_frames(directory):
    """Source frames that have a mask in `directory` (files named NNNNNN.png)."""
    return sorted(int(p.stem) for p in Path(directory).glob("*.png")
                  if p.stem.isdigit() and p.name == mask_name(int(p.stem)))


def score_views(reference_dir, rendered_dir, frames=FRAMES):
    """Task 2 per-view metrics of rendered masks against reference masks."""
    import numpy as np
    from PIL import Image
    score_iou = _task2()
    views = []
    for frame in frames:
        pair = []
        for directory in (reference_dir, rendered_dir):
            with Image.open(Path(directory) / mask_name(frame)) as image:
                pair.append(np.asarray(image.convert("L")) > 0)
        ignore = Path(reference_dir) / IGNORE_DIR / mask_name(frame)
        if ignore.is_file():  # pixels a reviewer could not decide: left out of both masks
            with Image.open(ignore) as image:
                keep = ~(np.asarray(image.convert("L")) > 0)
            pair = [mask & keep for mask in pair]
        views.append({"frame_id": frame, **score_iou.score_masks(*pair)})
    return views, score_iou.aggregate_metrics(views)


def no_diagnosis(views):
    """Without rules that read the metrics, a failure has no known cause."""
    return [{"type": "silhouette_mismatch", "confidence": 0.9}]


def to_feedback(scene, views, aggregate, pass_iou=PASS_IOU, diagnose=no_diagnosis,
                object_id=OBJECT_ID, revision=None):
    """Feedback document for one scored object."""
    score = aggregate["equal_view_mean_iou"]
    record = {"object_id": object_id, "views": [str(v["frame_id"]) for v in views]}
    if score is None:
        record.update(status="unknown", score=0.0, diagnoses=[])
    else:
        passed = score >= pass_iou
        metrics = {"pooled_iou": aggregate["pooled_intersection_over_union"],
                   "min_view_iou": aggregate["minimum_view_iou"]}
        for view in views:
            for name, key in VIEW_METRICS.items():
                if view.get(key) is not None:
                    metrics[f"{name}_f{view['frame_id']}"] = float(view[key])
        record.update(status="pass" if passed else "fail", score=score, metrics=metrics,
                      diagnoses=[] if passed else diagnose(views))
    candidate = {"scene": str(scene)}
    if revision:
        candidate["revision"] = revision
    return feedback_schema.validate({
        "schema_version": 1, "candidate": candidate,
        "verifier": {"name": NAME, "version": VERSION}, "objects": [record]})


class SilhouetteVerifier:
    """Runs the Task 2 renderer on candidate scenes and scores them."""

    def __init__(self, blender, prepared_dir, reference_dir=None, pass_iou=PASS_IOU,
                 diagnose=diagnose_metrics.diagnose, baseline_root=None,
                 object_id=OBJECT_ID, frames=None, views=None, exclude_collections=()):
        """`views` is an already prepared views directory; without it the EXP-002
        archive under `baseline_root` is prepared into `prepared_dir`. `frames`
        defaults to the frames of the reference masks, else FRAMES.
        `exclude_collections`: name prefixes of collections left out of the render."""
        self.exclude_collections = tuple(exclude_collections or ())
        self.blender = str(blender)
        self.views = Path(views).resolve() if views else None
        self.prepared_dir = self.views or Path(prepared_dir).resolve()
        self.reference_dir = Path(reference_dir).resolve() if reference_dir else None
        self.pass_iou, self.diagnose = pass_iou, diagnose
        self.object_id = object_id
        self._frames = tuple(frames) if frames else None
        self.baseline_root = baseline_root or os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
        if self.views is not None:
            if not (self.views / "views.json").is_file():
                raise RuntimeError(f"no views.json in {self.views}")
        elif not self.baseline_root:
            raise RuntimeError("pass a prepared views directory, or set GEOMETRIC_VERIFIER_BASELINE_ROOT "
                               "to the EXP-002 worktree_outputs directory (scripts/geometric_verifier/README.md)")

    @property
    def frames(self):
        if self._frames:
            return self._frames
        found = mask_frames(self.reference_dir) if self.reference_dir else []
        if not found and self.views:
            found = [v["source_frame"] for v in
                     json.loads((self.views / "views.json").read_text())["views"]]
        return tuple(found) or FRAMES

    def _run(self, what, command, run_root):
        env = {**os.environ, "GEOMETRIC_VERIFIER_RUN_ROOT": str(run_root), "BLENDER_BIN": self.blender}
        if self.baseline_root:
            env["GEOMETRIC_VERIFIER_BASELINE_ROOT"] = str(self.baseline_root)
        done = subprocess.run(command, capture_output=True, text=True, env=env)
        if done.returncode != 0:
            tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-8:])
            raise RuntimeError(f"{what} failed:\n{tail}")
        return done

    def prepare(self):
        """Extract the source frames and view manifest the Task 2 renderer checks against."""
        if not (self.prepared_dir / "views.json").is_file():
            self.prepared_dir.mkdir(parents=True, exist_ok=True)
            self._run("prepare_views.py", [sys.executable, "-B", str(TASK2 / "prepare_views.py"),
                                           "--frames", ",".join(map(str, self.frames)),
                                           "--object-id", self.object_id], self.prepared_dir)
        return self.prepared_dir

    def render(self, scene, out_dir):
        """Render the object's visible masks for `scene` into out_dir/rendered_masks."""
        out_dir = Path(out_dir).resolve()
        if (out_dir / "rendered_masks").exists():
            raise RuntimeError(f"output already exists: {out_dir / 'rendered_masks'}")
        self.prepare()
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.prepared_dir / "views.json", out_dir / "views.json")
        shutil.copytree(self.prepared_dir / "source_frames", out_dir / "source_frames")
        command = [self.blender, "--background", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "1", "--python", str(TASK2 / "render_masks_blender.py"),
                   "--", "--scene", str(Path(scene).resolve()), "--object-id", self.object_id,
                   "--frames", ",".join(map(str, self.frames)), "--out", str(out_dir)]
        for prefix in self.exclude_collections:
            command += ["--exclude-collection", prefix]
        cameras = json.loads((self.prepared_dir / "views.json").read_text()).get("cameras")
        if cameras:  # a relative name is beside views.json, so a views folder can be copied
            cameras = self.prepared_dir / cameras
            if cameras.is_file():
                command += ["--cameras", str(cameras.resolve())]
        self._run("render_masks_blender.py", command, out_dir)
        return out_dir / "rendered_masks"

    def verify(self, scene, out_dir, revision=None):
        """Render and score `scene`; returns the feedback document."""
        if self.reference_dir is None:
            raise RuntimeError("no reference masks: pass reference_dir or render them first")
        rendered = self.render(scene, out_dir)
        views, aggregate = score_views(self.reference_dir, rendered, self.frames)
        return to_feedback(scene, views, aggregate, self.pass_iou, self.diagnose,
                           object_id=self.object_id, revision=revision)


def find_blender(explicit=None):
    blender = explicit or os.environ.get("BLENDER_BIN") or shutil.which("blender")
    if not blender:
        raise RuntimeError("Blender not found; pass --blender or set BLENDER_BIN")
    return blender


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new directory for this verification")
    parser.add_argument("--reference", type=Path, help="directory of reference masks")
    parser.add_argument("--render-reference", action="store_true",
                        help="only render --scene's masks into --out, for use as a reference")
    parser.add_argument("--object-id", default=OBJECT_ID, help="authored instance_id of the object")
    parser.add_argument("--frames", help="comma-separated source frames; default: those of --reference")
    parser.add_argument("--views", type=Path, help="prepared views directory (views.json, source_frames/)")
    parser.add_argument("--exclude-collection", action="append", default=[], metavar="PREFIX",
                        help="treat collections whose name starts with PREFIX as hidden, e.g. reference-only geometry (repeatable)")
    parser.add_argument("--pass-iou", type=float, default=PASS_IOU)
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    frames = [int(f) for f in args.frames.split(",")] if args.frames else None
    try:
        if args.out.exists():
            raise RuntimeError(f"output already exists: {args.out}")
        verifier = SilhouetteVerifier(find_blender(args.blender), args.out / "prepared",
                                      args.reference, args.pass_iou, object_id=args.object_id,
                                      frames=frames, views=args.views,
                                      exclude_collections=args.exclude_collection)
        if args.render_reference:
            print(f"silhouette_verifier: reference masks -> {verifier.render(args.scene, args.out)}")
            return 0
        document = verifier.verify(args.scene, args.out)
    except (RuntimeError, OSError, ValueError) as error:
        print(f"silhouette_verifier: {error}", file=sys.stderr)
        return 1
    (args.out / "feedback.json").write_text(json.dumps(document, indent=1) + "\n")
    record = document["objects"][0]
    print(f"silhouette_verifier: {record['object_id']} {record['status']} "
          f"mean IoU {record['score']:.4f} -> {args.out / 'feedback.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
