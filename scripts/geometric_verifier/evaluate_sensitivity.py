"""Separate synthetic-control and real-source metrics for fixed perturbations."""

import csv
import json
import os
from pathlib import Path

import numpy as np

from inject_errors import digest, reference_paths, verify_reference_paths
from mask_utils import read_mask
from score_iou import score_masks, aggregate_metrics, DEFINITIONS, LIMITATIONS

PROTOCOL_LABELS = {
    "synthetic_controlled": "A: Synthetic controlled geometry test",
    "real_source": "B: Independent real-source comparison",
}


def load_binary(path):
    image, _ = read_mask(path, allow_empty=True)
    return np.asarray(image) == 255


def evaluate_protocol(reference_masks, rendered_masks, baseline_scores):
    per_view = []
    for frame in [0,193]:
        metrics = score_masks(reference_masks[frame], rendered_masks[frame], expected_size=(574,434))
        per_view.append({"frame_id": frame, **metrics,
                         "delta_iou": metrics["silhouette_iou"] - baseline_scores[frame]["silhouette_iou"]
                         if metrics["valid"] else None})
    aggregate = aggregate_metrics(per_view)
    base_aggregate = aggregate_metrics(list(baseline_scores.values()))
    valid = [v for v in per_view if v["valid"]]
    reference_area = sum(v["source_foreground_pixels"] for v in valid)
    rendered_area = sum(v["rendered_foreground_pixels"] for v in valid)
    aggregate.update({
        "delta_mean_iou": aggregate["equal_view_mean_iou"] - base_aggregate["equal_view_mean_iou"] if valid else None,
        "delta_pooled_iou": aggregate["pooled_intersection_over_union"] - base_aggregate["pooled_intersection_over_union"] if valid else None,
        "equal_view_mean_area_ratio": sum(v["area_ratio"] for v in valid) / len(valid) if valid and all(v["area_ratio"] is not None for v in valid) else None,
        "pooled_area_ratio": rendered_area / reference_area if reference_area else None,
        "equal_view_mean_centroid_displacement_pixels": sum(v["centroid_displacement_pixels"] for v in valid) / len(valid) if valid and all(v["centroid_displacement_pixels"] is not None for v in valid) else None,
    })
    return {"per_view": per_view, "aggregate": aggregate}


def rankings(experiments):
    result = {}
    for family in ["scale", "translation_x", "rotation_z"]:
        cases = [e for e in experiments if e["family"] == family and not e["is_identity"]]
        synthetic = sorted(cases, key=lambda e: e["protocols"]["synthetic_controlled"]["aggregate"]["equal_view_mean_iou"])
        real = sorted(cases, key=lambda e: e["protocols"]["real_source"]["aggregate"]["delta_mean_iou"])
        result[family] = {
            "largest_synthetic_mean_loss": synthetic[0]["experiment_id"],
            "smallest_synthetic_mean_loss": synthetic[-1]["experiment_id"],
            "lowest_real_mean_delta": real[0]["experiment_id"],
            "highest_real_mean_delta": real[-1]["experiment_id"],
            "smallest_absolute_real_mean_change": min(cases, key=lambda e: abs(e["protocols"]["real_source"]["aggregate"]["delta_mean_iou"]))["experiment_id"],
        }
    return result


def plot_curves(result, out):
    os.environ.setdefault("MPLCONFIGDIR", str(out / ".matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for family, filename, xlabel in [
        ("scale", "scale_vs_iou.png", "Uniform scale factor (pivot: bottom-center)"),
        ("translation_x", "translation_vs_iou.png", "World X translation (Blender scene units; uncalibrated)"),
        ("rotation_z", "rotation_vs_iou.png", "World Z rotation (degrees; positive counterclockwise)"),
    ]:
        cases = sorted([e for e in result["experiments"] if e["family"] == family], key=lambda e:e["parameter"])
        x = [e["parameter"] for e in cases]
        figure, axes = plt.subplots(1,2,figsize=(13,4.8),sharey=True,layout="constrained")
        for ax, protocol in zip(axes, ["synthetic_controlled", "real_source"]):
            for index, frame, color in [(0,0,"#cf7b13"),(1,193,"#2777b5")]:
                ax.plot(x, [e["protocols"][protocol]["per_view"][index]["silhouette_iou"] for e in cases],
                        "o-", color=color, label=f"Frame {frame}")
            ax.plot(x, [e["protocols"][protocol]["aggregate"]["equal_view_mean_iou"] for e in cases],
                    "s-", color="#242d29", linewidth=2, label="Equal-view mean")
            ax.plot(x, [e["protocols"][protocol]["aggregate"]["pooled_intersection_over_union"] for e in cases],
                    "^--", color="#368257", label="Pooled intersection / union")
            ax.axvline(1. if family == "scale" else 0., color="#999999", linestyle=":", linewidth=1)
            ax.set(title=PROTOCOL_LABELS[protocol], xlabel=xlabel, ylabel="Silhouette IoU", ylim=(0,1.025), xticks=x)
            ax.grid(alpha=.2)
            ax.legend(loc="lower center",fontsize=8)
        figure.suptitle(f"EXP-002 v6 / desk_front_1 / {family} sensitivity — fixed cameras", fontsize=13)
        figure.savefig(out/filename,dpi=160)
        plt.close(figure)


def export_csv(result, path):
    base = ["experiment_id", "family", "parameter", "parameter_units", "is_identity", "protocol", "record_type", "frame_id"]
    metrics = ["intersection_pixels", "union_pixels", "silhouette_iou", "delta_iou", "source_foreground_pixels",
               "rendered_foreground_pixels", "area_ratio", "centroid_displacement_pixels", "precision", "recall", "dice_coefficient",
               "equal_view_mean_iou", "minimum_view_iou", "pooled_intersection_over_union", "delta_mean_iou", "delta_pooled_iou",
               "valid_view_count", "invalid_view_count", "equal_view_mean_area_ratio", "pooled_area_ratio",
               "equal_view_mean_centroid_displacement_pixels", "changed_pixels_vs_baseline"]
    with path.open("w",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=base+metrics,extrasaction="ignore")
        writer.writeheader()
        for experiment in result["experiments"]:
            meta = {k:experiment[k] for k in base[:5]}
            for protocol, scores in experiment["protocols"].items():
                for view in scores["per_view"]:
                    writer.writerow({**meta,"protocol":protocol,"record_type":"view",**view,
                                     "changed_pixels_vs_baseline":experiment["changed_pixels_vs_baseline"][str(view["frame_id"])]})
                writer.writerow({**meta,"protocol":protocol,"record_type":"aggregate","frame_id":"all",**scores["aggregate"]})


def make_report(result):
    by_id = {e["experiment_id"]:e for e in result["experiments"]}
    pivot = result["pivot_world"]
    lines = ["# Stage 4: controlled geometric error injection and verifier sensitivity", "",
             "These are controlled, single-object interventions on EXP-002 v6 / desk_front_1. They are not model training, geometry repair, or automatic reconstruction acceptance.", "",
             "## Design and units", "",
             "15 configurations: uniform scale [0.8,0.9,1.0,1.1,1.2]; world X translation [-0.2,-0.1,0,0.1,0.2]; world Z rotation [-20,-10,0,10,20] degrees. Only one parameter changes in each run.", "",
             f"Pivot is the original evaluated desk bounding-box bottom-center: {pivot}. One world transform is applied to the authored instance root; all six mesh components keep their local matrices.", "",
             "Blender settings are METRIC / METERS, scale_length=1.0. However camera/reconstruction provenance explicitly says 'predicted metres; uncalibrated'. Translation is therefore reported in **Blender scene units**, not claimed calibrated physical meters. Positive rotation is counterclockwise viewed from +world Z.", "",
             "Every configuration and repetition reopens the original whitebox_v6.blend; all 82 non-target meshes remain unchanged and participate in first-hit occlusion. The Stage 2 configure_camera, collect_geometry, cast_pixels and PNG encoder functions are reused. Cameras, pixel convention, raster, clipping and opaque first-hit method remain fixed. No .blend is saved.", "",
             "## Separate protocols", "",
             "- **A / synthetic_controlled:** unmodified Blender-rendered masks are synthetic references. This measures response to known geometry interventions in the baseline simulation, not real-world accuracy.",
             "- **B / real_source:** independent manual source masks are references. Delta IoU is relative to unmodified v6, not to a presumed perfect reconstruction. An increase is a descriptive observation, not an accepted repair.", "",
             "## Individual-view and aggregate IoU", "",
             "| Family | Parameter | A frame 0 | A frame 193 | A mean | A pooled | B frame 0 | B frame 193 | B mean | B pooled | B mean delta |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for e in result["experiments"]:
        a,b = e["protocols"]["synthetic_controlled"],e["protocols"]["real_source"]
        values = [a["per_view"][0]["silhouette_iou"],a["per_view"][1]["silhouette_iou"],a["aggregate"]["equal_view_mean_iou"],a["aggregate"]["pooled_intersection_over_union"],
                  b["per_view"][0]["silhouette_iou"],b["per_view"][1]["silhouette_iou"],b["aggregate"]["equal_view_mean_iou"],b["aggregate"]["pooled_intersection_over_union"],b["aggregate"]["delta_mean_iou"]]
        lines.append("| " + " | ".join([e["family"],f"{e['parameter']:g}",*[f"{v:.6f}" for v in values]]) + " |")
    lines += ["", "Per-view intersection/union, area ratio, centroid displacement, precision/recall/Dice and delta IoU are in experiment_results.csv and experiment_results.json. Aggregate CSV rows are explicitly labeled; mean and pooled ratios have distinct field names. All area ratios use rendered area divided by the relevant protocol's reference area.", "",
              "## Relative sensitivity (no detection threshold)", ""]
    for family, ranked in result["relative_sensitivity_rankings"].items():
        small, large = by_id[ranked["smallest_synthetic_mean_loss"]],by_id[ranked["largest_synthetic_mean_loss"]]
        nearest = by_id[ranked["smallest_absolute_real_mean_change"]]
        lines += [f"- **{family}:** among nonzero perturbations, smallest synthetic mean-IoU loss is {small['experiment_id']} ({1-small['protocols']['synthetic_controlled']['aggregate']['equal_view_mean_iou']:.6f}); largest is {large['experiment_id']} ({1-large['protocols']['synthetic_controlled']['aggregate']['equal_view_mean_iou']:.6f}). Smallest absolute real-source mean change is {nearest['experiment_id']} ({nearest['protocols']['real_source']['aggregate']['delta_mean_iou']:+.6f})."]
    improved = [e for e in result["experiments"] if not e["is_identity"] and e["protocols"]["real_source"]["aggregate"]["delta_mean_iou"] > 0]
    lines += ["", "Real-source mean-IoU increases among tested nonzero perturbations: " + (", ".join(f"{e['experiment_id']} ({e['protocols']['real_source']['aggregate']['delta_mean_iou']:+.6f})" for e in improved) or "none") + ".", "",
              "Nonzero perturbations with exactly unchanged pixels in both views: " + (", ".join(result["unobservable_nonzero_experiments"]) or "none") + ".",
              "A zero pixel-change count is an exact finite-raster observation, not a user-selected pass/fail threshold. Changes too small to sample, hidden geometry or different viewpoints may remain unobservable outside these tested cases.", "",
              "## Verification and failures", "",
              "Each of 15 configurations was rendered twice from fresh original scene loads (60 view renders). All three identity configurations reproduce both baseline PNG files byte-for-byte; protocol A identity IoU is exactly 1. Repeated PNG hashes match for all configurations. Six-component world-matrix and evaluated-vertex checks, unchanged local matrices, camera receipt equality, fixed non-target geometry, binary masks and dimensions were checked during execution and are retained in per-run reports.", "",
              f"Immutable-input audit: {json.dumps(result['input_integrity'])}", "",
              f"Execution failures: {result['failures']}. No geometric acceptance threshold was selected.", "",
              "## Limitations", ""]
    lines += ["- " + item for item in LIMITATIONS]
    lines += ["- Controlled transforms may alter intersections and modeled occlusion; no collision repair is applied. Uniform scaling about the bottom-center preserves the original minimum-Z plane, but scales tabletop height as well as its footprint.",
              "- Rotation and translation sensitivity depends on this pivot, world axis, sampled magnitudes, two camera views and opaque pixel-center visibility. The curves do not calibrate a universally applicable detector or establish statistical significance.",
              "- Synthetic controls share the same renderer/cameras on reference and perturbed sides; they demonstrate controlled geometric sensitivity within this system, not independent real-world geometric validation.",
              "- The largest/smallest changes describe only this finite tested set. Real-source IoU improvement does not prove 3D correctness; no selected perturbation is applied back to the reconstruction.",
              "- No ignore masks are generated or used; no annotations or inconvenient mismatch pixels are removed.", "",
              "## Reproduce", "", "```bash", "# Run from the repository root",
              "python -B scripts/geometric_verifier/inject_errors.py --audit-inputs",
              "python -B -m unittest discover -s scripts/geometric_verifier -p 'test_*.py' -v", "```", "",
              "commands.json records the exact child Blender command. blender.log and each runs/<experiment_id>/{render_report,repeat_report}.json record actual rendering and verification. Output plots keep synthetic and real-source curves on separate axes, including each view, mean and pooled IoU.", ""]
    return "\n".join(lines)


def evaluate(root):
    root = Path(root)
    out = root/"sensitivity"
    manifest = json.loads((out/"experiment_manifest.json").read_text())
    references, ref_info, baseline_scores = {},{},{}
    originals = {f:load_binary(root/"rendered_masks"/f"{f:06d}.png") for f in [0,193]}
    for protocol in PROTOCOL_LABELS:
        paths = reference_paths(root,protocol)
        verify_reference_paths(root,protocol,paths)
        references[protocol] = {f:load_binary(p) for f,p in paths.items()}
        ref_info[protocol] = {str(f):{"path":str(p.resolve()),"sha256":digest(p)} for f,p in paths.items()}
        baseline_scores[protocol] = {f:score_masks(references[protocol][f],originals[f],expected_size=(574,434)) for f in [0,193]}
    stage3 = json.loads((root/"evaluation/metrics.json").read_text())
    for index, frame in enumerate([0,193]):
        if baseline_scores["real_source"][frame]["silhouette_iou"] != stage3["per_view"][index]["silhouette_iou"]:
            raise ValueError("Real-source baseline does not reproduce Stage 3")
    experiments = []
    pivot, geometry_fingerprints = None,None
    for config in manifest["experiments"]:
        run = out/"runs"/config["experiment_id"]
        report = json.loads((run/"render_report.json").read_text())
        repeated = json.loads((run/"repeat_report.json").read_text())
        if pivot is None:
            pivot,geometry_fingerprints = report["pivot_world"],report["original_geometry_fingerprints"]
        if report["pivot_world"] != pivot or report["original_geometry_fingerprints"] != geometry_fingerprints:
            raise ValueError("Experiments did not start from identical geometry/pivot")
        rendered = {}
        changes = {}
        for frame in [0,193]:
            file = run/"rendered_masks"/f"{frame:06d}.png"
            if digest(file) != report["frames"][str(frame)]["mask_sha256"] or digest(file) != digest(run/"repeat_masks"/file.name):
                raise ValueError("Missing or nondeterministic render")
            if report["frames"][str(frame)]["camera"] != repeated["frames"][str(frame)]["camera"]:
                raise ValueError("Camera mismatch between repetitions")
            rendered[frame] = load_binary(file)
            changes[str(frame)] = int(np.count_nonzero(rendered[frame] != originals[frame]))
            if config["is_identity"] and changes[str(frame)] != 0:
                raise ValueError("Identity perturbation differs from baseline")
        protocols = {protocol:{"reference_kind":protocol,"reference_masks":ref_info[protocol],
                               **evaluate_protocol(references[protocol],rendered,baseline_scores[protocol])}
                     for protocol in PROTOCOL_LABELS}
        if any(p["aggregate"]["invalid_view_count"] for p in protocols.values()):
            raise ValueError("A requested experiment produced an invalid evaluation view")
        experiments.append({**config,"pivot_world":pivot,"world_delta_matrix":report["world_delta_matrix"],
                            "render_report":str((run/"render_report.json").relative_to(out)),
                            "changed_pixels_vs_baseline":changes,"protocols":protocols})
    result = {"schema_version":1,"object_id":"desk_front_1","frames":[0,193],"image_size_wh":[574,434],
              "experiment_count":len(experiments),"rendered_view_count":len(experiments)*2*2,
              "pivot_world":pivot,"pivot_policy":manifest["pivot_policy"],
              "translation_units":"Blender scene units; physical scale uncalibrated", "translation_axis_world":[1,0,0],
              "protocol_definitions":PROTOCOL_LABELS,"reference_masks":ref_info,
              "metric_definitions":DEFINITIONS,"experiments":experiments,
              "relative_sensitivity_rankings":rankings(experiments),
              "unobservable_nonzero_experiments":[e["experiment_id"] for e in experiments if not e["is_identity"] and not any(e["changed_pixels_vs_baseline"].values())],
              "unobservable_nonzero_view_cases":[{"experiment_id":e["experiment_id"],"frame_id":int(f)} for e in experiments if not e["is_identity"] for f,count in e["changed_pixels_vs_baseline"].items() if count==0],
              "input_integrity":json.loads((out/"input_integrity.json").read_text()),
              "geometric_acceptance_threshold":None,"failures":[]}
    (out/"experiment_results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    export_csv(result,out/"experiment_results.csv")
    plot_curves(result,out)
    (out/"RESULTS.md").write_text(make_report(result))
    for experiment in experiments:
        a = experiment["protocols"]["synthetic_controlled"]["aggregate"]["equal_view_mean_iou"]
        b = experiment["protocols"]["real_source"]["aggregate"]
        print(f"{experiment['experiment_id']}: synthetic mean={a:.6f}; real mean={b['equal_view_mean_iou']:.6f}, delta={b['delta_mean_iou']:+.6f}",flush=True)
    return result
