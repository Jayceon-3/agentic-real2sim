"""Replay the three CPU frame-selection comparisons against their recorded results."""
import argparse
import csv
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SELECTOR = HERE.parents[1] / "scripts" / "select_frames.py"
# Values recorded for the six completed reconstructions, in policy order.
EXPECTED = {
    "rear_chair": (1350, 1530, 1530),
    "monitor_2": (1440, 1410, 1410),
    "divider": (1470, 1590, 1590),
}


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def replay(dataset):
    with TemporaryDirectory() as work:
        for obj, expected_picks in EXPECTED.items():
            output = Path(work) / obj
            subprocess.run([
                sys.executable, str(SELECTOR), str(dataset), str(output),
                "--manifest", str(HERE / obj / "candidates.csv"), "--label", obj,
            ], check=True)
            rows = read_rows(output / "candidates.csv")
            expected = read_rows(HERE / obj / "expected.csv")
            if len(rows) != 5 or len(expected) != 5:
                raise ValueError(f"{obj}: expected five candidates")
            for actual, reference in zip(rows, expected):
                for key in ("timestamp", "frame_id", "score", "rank"):
                    if actual[key] != reference[key]:
                        raise ValueError(f"{obj} {reference['frame_id']}: {key} "
                                         f"expected {reference[key]}, got {actual[key]}")
            frames = sorted(int(row["frame_id"]) for row in rows)
            best = min(rows, key=lambda row: int(row["rank"]))
            picks = (int(best["frame_id"]), frames[len(frames) // 2],
                     random.Random(442).choice(frames))
            if picks != expected_picks:
                raise ValueError(f"{obj}: expected {expected_picks}, got {picks}")
            print(f"{obj}: best={picks[0]} median={picks[1]} random={picks[2]}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Extracted TUM fr3 long office household directory")
    replay(parser.parse_args().dataset)
