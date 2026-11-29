# Reproducing the Task 3 frame selections

[select_frames.py](select_frames.py) ranks candidate RGB/mask pairs for one
object and writes their scores and ranked previews. [replay.py](replay.py)
runs that selector for the three study objects and checks the policy choices.

See the [experiment report](REPORT.md) for the reconstruction comparisons and
[run inventory](reconstructions.csv) for the six mesh checksums. Each object's
`heldout/manifest.csv` lists the timestamps and reference masks reserved for evaluation.

From the repository root, use Python 3.13 and the extracted TUM RGB-D sequence
`rgbd_dataset_freiburg3_long_office_household`. Pass the directory containing
the original full `rgb.txt` and `rgb/` folder. Frame IDs are zero-based indices
in the full timestamp-sorted sequence.

```sh
python -m pip install -r experiments/task3_frame_selection/requirements.txt
python experiments/task3_frame_selection/replay.py data/local/rgbd_dataset_freiburg3_long_office_household
```

Each object's manifest contains five timestamps and relative paths to its
reviewed candidate masks. The replay invokes the repository's CPU selector,
recomputes all 15 scores from RGB pixels and masks, and checks each frame ID,
timestamp, score and rank against the original run in the object's
`expected.csv`. It also verifies these policy choices:

| Object | Highest score | Temporal median | Seeded random |
| --- | ---: | ---: | ---: |
| Rear chair | 1350 | 1530 | 1530 |
| Monitor 2 | 1440 | 1410 | 1410 |
| Divider | 1470 | 1590 | 1590 |

The selector averages the within-object percentile ranks of foreground area
fraction and masked-interior sharpness, using the earlier frame to break score
ties. The median uses chronological order. The random policy resets Python's
seed to 442 for each five-frame pool. The replay exits with a nonzero status on
a mismatch. It uses temporary output directories and requires only CPU inference
dependencies for image measurement. Mesh reconstruction and held-out evaluation
are separate experiments.

## Ranking masks from Direction 1

For each candidate frame of the same physical object, select a SAM3 variant with
Direction 1's `review-mask` command. Supply the selected stage directory from
each case (containing `source.json`, `review.json` and `mask.png`). Keep the
same object ID across cases and include candidate views only. From this
experiment directory, for example:

```sh
python import_reviews.py /data/videos/tum_fr3_office_1350_2100_frames.json rear-wooden-chair chair.csv /data/case-A/stages/review-mask-001 /data/case-B/stages/review-mask-001
python select_frames.py /data/rgbd_dataset_freiburg3_long_office_household chair-ranking --manifest chair.csv
```

Replace the example ID and directories with the actual reviewed cases. The
importer checks the review receipt and uses the original frame map and video
identity from the team's videos.zip. Clip frame 0 maps to TUM frame 1350.
Scores use the original TUM RGB pixels with the reviewed masks in native image
coordinates. Keep review folders in place while using the manifest. The
published pilot used the masks supplied in this experiment.
