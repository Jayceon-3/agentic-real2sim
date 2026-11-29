"""Run the repair loop on a Blender scene with injected errors and the mock verifier.

    python3 scripts/repair/run_loop.py --source CLEAN.blend --inject inject.json \\
        --mode sized --out NEW_DIR

The clean scene is the ground truth. `inject.json` is a plan in apply_repair's
format that corrupts it (for example scales one object by 1.08); the loop then
tries to repair the corrupted copy. Needs Blender: pass --blender, set
BLENDER_BIN, or have `blender` on PATH. Blender runs in the background on the CPU.

NEW_DIR must not exist. It receives:

    source/room.blend        copy of the clean scene
    truth.json               its boxes (scene_boxes)
    candidate-000/           the corrupted scene and the injection log
    trial-NNN/               all corrections planned in round NNN
    candidate-NNN/           only the kept ones, written when some were dropped
    verify-*/                boxes.json and feedback.json of each verification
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
import loop  # noqa: E402
import mock_verifier  # noqa: E402
import policy  # noqa: E402


class BlenderBackend(loop.Backend):
    """Candidates are .blend paths relative to the run directory."""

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
        feedback = self.verifier(boxes)
        (self.run_dir / label / "feedback.json").write_text(json.dumps(feedback, indent=1) + "\n")
        return feedback, boxes["objects"]


def find_blender(explicit=None):
    blender = explicit or os.environ.get("BLENDER_BIN") or shutil.which("blender")
    if not blender:
        raise SystemExit("run_loop: Blender not found; pass --blender or set BLENDER_BIN")
    return blender


def run(source, inject, out, mode="sized", blender=None, pass_iou=0.95,
        limits=policy.Limits(), rule=policy.StopRule()):
    """Inject, repair and log one run. Returns the log dictionary."""
    source, out = Path(source).resolve(), Path(out).resolve()
    if out.exists():
        raise SystemExit(f"run_loop: output already exists: {out}")
    plan = json.loads(Path(inject).read_text())
    blender = find_blender(blender)
    started = time.perf_counter()
    (out / "source").mkdir(parents=True)
    shutil.copyfile(source, out / "source" / "room.blend")

    backend = BlenderBackend(blender, out, verifier=None)
    truth = backend.boxes("source/room.blend", "truth.json")
    backend.verifier = lambda boxes: mock_verifier.verify(truth, boxes, mode, pass_iou)
    corrupted = backend.apply("source/room.blend", plan, "candidate-000")
    log = loop.run_loop(backend, corrupted, limits, rule)

    log["run"] = {"source": str(source),
                  "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                  "injected": plan["actions"],
                  "verifier": {"name": mock_verifier.NAME, "mode": mode, "pass_iou": pass_iou},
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
    parser.add_argument("--source", type=Path, required=True, help="clean scene (ground truth)")
    parser.add_argument("--inject", type=Path, required=True, help="plan that corrupts the scene")
    parser.add_argument("--out", type=Path, required=True, help="new run directory")
    parser.add_argument("--mode", choices=mock_verifier.MODES, default="sized")
    parser.add_argument("--pass-iou", type=float, default=0.95)
    parser.add_argument("--max-verifications", type=int, default=policy.StopRule().max_verifications)
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        log = run(args.source, args.inject, args.out, args.mode, args.blender, args.pass_iou,
                  rule=policy.StopRule(max_verifications=args.max_verifications))
    except (RuntimeError, OSError, ValueError) as error:
        print(f"run_loop: {error}", file=sys.stderr)
        return 1
    print(summary(log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
