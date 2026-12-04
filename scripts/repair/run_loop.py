"""Run the repair loop on a Blender scene, optionally after injecting errors.

    python3 scripts/repair/run_loop.py --source CLEAN.blend --inject inject.json \\
        --mode sized --out NEW_DIR

The clean scene is the reference. `inject.json` is a plan in apply_repair's
format that corrupts it (for example scales one object by 1.08); the loop then
tries to repair the corrupted copy. Without --inject the loop repairs the
scene as given. Needs Blender: pass --blender, set BLENDER_BIN, or have
`blender` on PATH. Blender runs in the background on the CPU.

--verifier selects who judges a candidate:

    mock        object boxes against the clean scene's boxes (knows the answer)
    silhouette  the Task 2 geometric verifier: rendered masks of one object
                (--object-id, default desk_front_1) against masks rendered from
                the clean scene. Views come from --views DIR (a prepared views
                directory) or the EXP-002 archive under
                GEOMETRIC_VERIFIER_BASELINE_ROOT (see silhouette_verifier.py);
                with the archive, --source defaults to whitebox_v6.blend.
                --reference DIR scores against the masks in DIR (one NNNNNN.png
                per source frame) instead, for example manual source masks.

--mode sets how much of the diagnosis reaches the policy: `sized` (error type
and correction size), `typed` (type only) or `score-only`.

NEW_DIR must not exist. It receives:

    source/room.blend        copy of the clean scene
    truth.json               its boxes (mock verifier)
    reference/               its rendered masks, or a copy of the --reference
                             masks (silhouette verifier)
    candidate-000/           the corrupted scene and the injection log (--inject)
    trial-NNN/               all corrections planned in round NNN
    candidate-NNN/           only the kept ones, written when some were dropped
    verify-*/                boxes.json and feedback.json of each verification,
                             plus silhouette/ with the rendered masks
    plans/                   every plan that was applied
    loop_log.json            rounds, per-object outcome, call counts and timings
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import diagnose_metrics  # noqa: E402
import loop  # noqa: E402
import mock_verifier  # noqa: E402
import policy  # noqa: E402
import silhouette_verifier  # noqa: E402

VERIFIERS = ("mock", "silhouette")
DEFAULT_PASS_IOU = {"mock": 0.95, "silhouette": silhouette_verifier.PASS_IOU}


class BlenderBackend(loop.Backend):
    """Candidates are .blend paths relative to the run directory.

    `verifier(scene_path, verify_dir, boxes)` returns a feedback document.
    """

    def __init__(self, blender, run_dir, verifier):
        self.blender, self.run_dir, self.verifier = blender, Path(run_dir), verifier

    def _blender(self, scene, script, *args):
        command = [self.blender, "-b", str(self.run_dir / scene), "--python", str(HERE / script),
                   "--", *map(str, args)]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode != 0:
            tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-8:])
            raise RuntimeError(f"{script} failed on {scene}:\n{tail}")

    def boxes(self, scene, out):
        self._blender(scene, "scene_boxes.py", "--out", self.run_dir / out)
        return json.loads((self.run_dir / out).read_text())

    def apply(self, candidate, plan, label):
        plan_path = self.run_dir / "plans" / f"{label}.json"
        plan_path.parent.mkdir(exist_ok=True)
        plan_path.write_text(json.dumps(plan, indent=1) + "\n")
        self._blender(candidate, "apply_repair.py", "--plan", plan_path, "--out", self.run_dir / label)
        return f"{label}/room.blend"

    def verify(self, candidate, label):
        boxes = self.boxes(candidate, f"{label}/boxes.json")
        feedback = self.verifier(self.run_dir / candidate, self.run_dir / label, boxes)
        (self.run_dir / label / "feedback.json").write_text(json.dumps(feedback, indent=1) + "\n")
        return feedback, boxes["objects"]


def find_blender(explicit=None):
    blender = explicit or os.environ.get("BLENDER_BIN") or shutil.which("blender")
    if not blender:
        raise SystemExit("run_loop: Blender not found; pass --blender or set BLENDER_BIN")
    return blender


def mock_judge(backend, mode, pass_iou, reference=None, **_):
    truth = backend.boxes("source/room.blend", "truth.json")
    return (lambda scene, verify_dir, boxes: mock_verifier.verify(truth, boxes, mode, pass_iou),
            mock_verifier.NAME)


def silhouette_judge(backend, mode, pass_iou, reference=None, object_id=None, views=None,
                     exclude_collections=()):
    diagnose = {"sized": diagnose_metrics.diagnose,
                "typed": lambda views: diagnose_metrics.diagnose(views, sizes=False),
                "score-only": silhouette_verifier.no_diagnosis}[mode]
    verifier = silhouette_verifier.SilhouetteVerifier(
        backend.blender, backend.run_dir / "prepared", pass_iou=pass_iou, diagnose=diagnose,
        object_id=object_id or silhouette_verifier.OBJECT_ID, views=views,
        exclude_collections=exclude_collections)
    if reference:
        frames = silhouette_verifier.mask_frames(reference)
        if not frames:
            raise ValueError(f"no reference masks (NNNNNN.png) in {reference}")
        verifier.reference_dir = backend.run_dir / "reference"
        verifier.reference_dir.mkdir()
        for frame in frames:
            name = silhouette_verifier.mask_name(frame)
            shutil.copyfile(Path(reference) / name, verifier.reference_dir / name)
            ignore = Path(reference) / silhouette_verifier.IGNORE_DIR / name
            if ignore.is_file():  # the loop must score the same pixels as any other verification
                (verifier.reference_dir / silhouette_verifier.IGNORE_DIR).mkdir(exist_ok=True)
                shutil.copyfile(ignore, verifier.reference_dir / silhouette_verifier.IGNORE_DIR / name)
    else:
        verifier.reference_dir = verifier.render(backend.run_dir / "source/room.blend",
                                                 backend.run_dir / "reference")
    return (lambda scene, verify_dir, boxes: verifier.verify(
                scene, verify_dir / "silhouette", revision=boxes["sha256"][:12]),
            silhouette_verifier.NAME)


def default_source():
    root = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
    if not root:
        raise SystemExit("run_loop: pass --source or set GEOMETRIC_VERIFIER_BASELINE_ROOT")
    return Path(root) / "scenes/tum_office/blender/whitebox_v6.blend"


def run(source, inject, out, mode="sized", blender=None, pass_iou=None,
        limits=policy.Limits(), rule=policy.StopRule(), verifier="mock", reference=None,
        object_id=None, views=None, exclude_collections=()):
    """Inject (if a plan is given), repair and log one run. Returns the log dictionary."""
    if verifier not in VERIFIERS:
        raise ValueError(f"verifier must be one of {VERIFIERS}")
    if reference and verifier != "silhouette":
        raise ValueError("--reference needs --verifier silhouette")
    if not inject and not reference:
        raise ValueError("nothing to repair: pass --inject, --reference or both")
    source = Path(source or default_source()).resolve()
    out = Path(out).resolve()
    if out.exists():
        raise SystemExit(f"run_loop: output already exists: {out}")
    pass_iou = DEFAULT_PASS_IOU[verifier] if pass_iou is None else pass_iou
    plan = json.loads(Path(inject).read_text()) if inject else None
    blender = find_blender(blender)
    started = time.perf_counter()
    (out / "source").mkdir(parents=True)
    shutil.copyfile(source, out / "source" / "room.blend")

    backend = BlenderBackend(blender, out, verifier=None)
    judge = mock_judge if verifier == "mock" else silhouette_judge
    backend.verifier, verifier_name = judge(backend, mode, pass_iou, reference,
                                            object_id=object_id, views=views,
                                            exclude_collections=exclude_collections)
    start = backend.apply("source/room.blend", plan, "candidate-000") if plan else "source/room.blend"
    log = loop.run_loop(backend, start, limits, rule)

    log["run"] = {"source": str(source),
                  "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                  "injected": plan["actions"] if plan else [],
                  "reference": str(Path(reference).resolve()) if reference else "source",
                  "verifier": {"name": verifier_name, "mode": mode, "pass_iou": pass_iou},
                  "blender": blender}
    log["totals"]["wall_s"] = round(time.perf_counter() - started, 3)
    (out / "loop_log.json").write_text(json.dumps(log, indent=1) + "\n")
    return log


def summary(log):
    totals = log["totals"]
    lines = [f"{'object':<24}{'before':>8}{'after':>8}  {'verifications':>13}  outcome"]
    for oid, entry in log["objects"].items():
        lines.append(f"{oid:<24}{entry['initial_score']:>8.3f}{entry['final_score']:>8.3f}"
                     f"  {entry['verifications']:>13}  {entry['outcome']}")
    lines.append(f"rounds {totals['rounds']}, verifier calls {totals['verifier_calls']}, "
                 f"repair calls {totals['apply_calls']}, repaired {totals['repaired']}, "
                 f"still failing {totals['failing']}, {totals['wall_s']} s")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", type=Path, help="clean scene (the reference)")
    parser.add_argument("--inject", type=Path, help="plan that corrupts the scene first")
    parser.add_argument("--reference", type=Path,
                        help="directory of reference masks (silhouette verifier)")
    parser.add_argument("--out", type=Path, required=True, help="new run directory")
    parser.add_argument("--verifier", choices=VERIFIERS, default="mock")
    parser.add_argument("--mode", choices=mock_verifier.MODES, default="sized")
    parser.add_argument("--pass-iou", type=float,
                        help="pass score; default 0.95 (mock) or 0.90 (silhouette)")
    parser.add_argument("--max-verifications", type=int, default=policy.StopRule().max_verifications)
    parser.add_argument("--object-id", help="object to verify (silhouette verifier; default desk_front_1)")
    parser.add_argument("--views", type=Path, help="prepared views directory (silhouette verifier)")
    parser.add_argument("--exclude-collection", action="append", default=[], metavar="PREFIX",
                        help="collections left out of silhouette renders, by name prefix (repeatable)")
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        log = run(args.source, args.inject, args.out, args.mode, args.blender, args.pass_iou,
                  rule=policy.StopRule(max_verifications=args.max_verifications),
                  verifier=args.verifier, reference=args.reference,
                  object_id=args.object_id, views=args.views,
                  exclude_collections=args.exclude_collection)
    except (RuntimeError, OSError, ValueError) as error:
        print(f"run_loop: {error}", file=sys.stderr)
        return 1
    print(summary(log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
