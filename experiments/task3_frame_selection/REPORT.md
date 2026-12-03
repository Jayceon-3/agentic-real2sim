# How does source-frame selection affect SAM 3D reconstruction?

We built a [CPU frame selector](select_frames.py) and used it to choose inputs for SAM 3D Objects. Across three paired reconstructions, input choice changed the chair’s lower supports, the monitor’s base depth and the divider’s surface detail and profile. The clearest geometric improvement was the chair brace: the highest-ranked view exposed more of the legs and produced a raised brace visible again in a held-out photograph. For the divider, the selected view preserved a printed detail also visible from a reserved view.

## Paired comparison

We used the team's 750-frame clip from TUM's Freiburg 3 long office household sequence. For each object we traced its visible extent in five candidate images and refined the masks with GrabCut. The selector gives equal weight to two within-pool percentiles: foreground area as a fraction of the image, and variance of the grayscale Laplacian inside the eroded mask. The highest-scoring view is compared with the temporal median and a uniform random choice. Resetting seed 442 for each five-frame pool made both controls select the middle frame for all three objects. This produced six distinct RGB/mask inputs. Each was reconstructed once with SAM 3D Objects on an NVIDIA A40 using inference seed 42.

| Object | Highest-ranked frame (score) | Shared control (score) | Held-out frame IDs |
| --- | --- | --- | --- |
| Rear wooden chair | 1350 (1.000) | 1530 (0.625) | 1380, 1590 |
| Far black monitor | 1440 (0.625) | 1410 (0.500) | 1365, 1395, 1425, 1455 |
| Divider between desk rows | 1470 (0.750) | 1590 (0.500) | 1500, 1560, 1620, 1680 |

The divider's frames 1470 and 1530 tied for first. The selector breaks ties by taking the earlier frame. The scores describe the source images. Reconstruction quality was assessed separately by visual comparison with the reserved images.

## Observations

**Rear chair.** Frame 1350 exposes more of the legs. Its mesh has separate feet and raised braces, while the 1530 mesh joins the supports near the floor.
Held-out frame 1380 shows a thin raised brace beneath the seat. The foreground chair and bear obscure the feet, and frame 1590 mainly shows the back, so actual floor contacts remain unresolved.

![Projections of the two chair meshes](figures/chair_pair_preview.jpg)

![Reserved views of the chair](figures/chair_heldout_rgb.jpg)

**Monitor.** Both meshes recover the screen, central stand and oval base.
The whole-object depth-to-width ratio is 0.380 for frame 1440 and 0.302 for frame 1410. The selected mesh has a deeper base profile. The reserved images
show the base but crop the top of the panel and supply no calibrated depth.

![Monitor mesh comparison and reserved views](figures/monitor_2.jpg)

**Divider.** Frame 1470 preserves the attached print also visible in held-out frame 1500. The frame-1590 mesh has pronounced rectangular framing on one face and a thinner profile. Whole-mesh depth divided by height is 0.108 and 0.039 for frames 1470 and 1590 respectively. The edge appears slender in the images, but its physical thickness is unknown.

![Divider mesh comparison and reserved views](figures/divider.jpg)

## What the experiment establishes

The chair comparison shows a practical reason to rank source frames before reconstruction: a view that exposes a distinguishing part can give the model enough image evidence to recover it. The monitor illustrates the limit of this rule. Its selected input produced a deeper base, but none of the reserved views establishes the true depth. These findings apply to three objects in one scene, with one inference seed and a separate visible-object mask for each input. An overall silhouette comparison awaits registered held-out IoU from the geometric verifier. The [CPU replay](README.md) reproduces all 15 candidate scores and ranks.
