# How does source-frame selection affect SAM 3D reconstruction?

Changing the source image changed recognizable details in all three objects
we examined. For the rear chair, a held-out image supports the raised brace
recovered from the highest-ranked frame. The monitor and divider comparisons
provide insufficient evidence for an overall quality ranking.

## Paired comparison

We used the team's 750-frame clip from TUM's Freiburg 3 long office household
sequence. For each object we traced its visible extent in five candidate images
and refined the masks with GrabCut. The selector gives equal weight to two
within-pool percentiles: foreground area as a fraction of the image, and variance
of the grayscale Laplacian inside the eroded mask. The highest-scoring view is
compared with the temporal median and a uniform random choice. Resetting seed
442 for each five-frame pool made both controls select the middle frame for all
three objects. This produced six distinct RGB/mask inputs. Each was reconstructed
once with SAM 3D Objects on an NVIDIA A40 using inference seed 42.

| Object | Highest-ranked frame (score) | Shared control (score) | Held-out frame IDs |
| --- | --- | --- | --- |
| Rear wooden chair | 1350 (1.000) | 1530 (0.625) | 1380, 1590 |
| Far black monitor | 1440 (0.625) | 1410 (0.500) | 1365, 1395, 1425, 1455 |
| Divider between desk rows | 1470 (0.750) | 1590 (0.500) | 1500, 1560, 1620, 1680 |

The divider's frames 1470 and 1530 tied for first. The selector breaks ties
by taking the earlier frame. The scores describe the source images. Reconstruction
quality was assessed separately by visual comparison with the reserved images.

## Observations

**Rear chair.** Frame 1350 exposes more of the legs. Its mesh has separate feet
and raised braces, while the 1530 mesh joins the supports near the floor.
Held-out frame 1380 shows a thin raised brace beneath the seat. The foreground
chair and bear obscure the feet, and frame 1590 mainly shows the back, so actual
floor contacts remain unresolved.

![Projections of the two chair meshes](figures/chair_pair_preview.jpg)

![Reserved views of the chair](figures/chair_heldout_rgb.jpg)

**Monitor.** Both meshes recover the screen, central stand and oval base.
The whole-object depth-to-width ratio is 0.380 for frame 1440 and 0.302 for
frame 1410. The selected mesh has a deeper base profile. The reserved images
show the base but crop the top of the panel and supply no calibrated depth.

![Monitor mesh comparison and reserved views](figures/monitor_2.jpg)

**Divider.** Frame 1470 preserves the attached print also visible in held-out
frame 1500. The frame-1590 mesh has pronounced rectangular framing on one face
and a thinner profile. Whole-mesh depth divided by height is 0.108 and 0.039
for frames 1470 and 1590 respectively. The edge appears slender in the images,
but its physical thickness is unknown.

![Divider mesh comparison and reserved views](figures/divider.jpg)

## Scope

These are three within-object comparisons from one scene, with one inference
seed and a separately prepared mask for each input. They show sensitivity to the
source RGB/mask pair. They cannot isolate image choice from mask variation or
establish a general advantage for the scoring rule. The ten reserved images
support the qualitative checks above. Registered held-out silhouette IoU remains
pending the geometric verifier. The [replay instructions](README.md) reproduce
all 15 candidate scores and ranks on CPU.
