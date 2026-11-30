"""Exploratory development-only failure detection; no training or geometry edits."""

import argparse
import copy
import csv
import json
import math
import os
from pathlib import Path
import sys

import numpy as np
from jsonschema import Draft202012Validator
from scipy.stats import spearmanr

from inject_errors import ROOT, WORKSPACE, digest, reference_paths, verify_reference_paths
from component_paths import ensure_output_path, inventory_path, ARCHIVE_ROOT
from mask_utils import read_mask
from score_iou import score_masks, LIMITATIONS

SCHEMA = Path(__file__).with_name("feedback.schema.json")
FAMILIES = ["scale", "translation_x", "rotation_z"]
RAW_METRICS = ["iou", "area_ratio", "centroid_displacement_pixels", "precision", "recall"]
VIEW_FIELDS = ["frame_id", "valid", "intersection_pixels", "union_pixels", "silhouette_iou", "area_ratio",
               "centroid_displacement_pixels", "precision", "recall", "source_foreground_pixels", "rendered_foreground_pixels"]


def deduplicate_experiments(experiments):
    """Three family-specific identity runs are one unique negative geometry."""
    controls = [e for e in experiments if e["is_identity"]]
    changed = [e for e in experiments if not e["is_identity"]]
    if not controls:
        raise ValueError("An unchanged control is required")
    for e in experiments:
        identity = np.array_equal(e["world_delta_matrix"], np.eye(4))
        if identity != e["is_identity"]:
            raise ValueError("Injection label disagrees with known transform")
    baseline = copy.deepcopy(controls[0])
    for e in controls[1:]:
        if e["protocols"] != baseline["protocols"] or e["changed_pixels_vs_baseline"] != baseline["changed_pixels_vs_baseline"]:
            raise ValueError("Duplicate identity controls have inconsistent measurements")
    baseline["case_id"] = "unchanged_v6"
    baseline["source_experiment_ids"] = [e["experiment_id"] for e in controls]
    result = [baseline]
    for e in changed:
        item = copy.deepcopy(e)
        item["case_id"], item["source_experiment_ids"] = e["experiment_id"], [e["experiment_id"]]
        result.append(item)
    keys = [tuple(0. if x == 0 else x for row in e["world_delta_matrix"] for x in row) for e in result]
    if len(set(keys)) != len(keys):
        raise ValueError("Additional duplicate geometry configurations require explicit deduplication")
    return result


def metrics_for_scope(protocol, scope):
    views = protocol["per_view"] if scope == "aggregate" else [v for v in protocol["per_view"] if v["frame_id"] == scope]
    if not views or not all(v["valid"] for v in views):
        raise ValueError("Valid development views are required")
    average = lambda key: float(np.mean([v[key] for v in views]))
    return {"iou": average("silhouette_iou"), "area_ratio": average("area_ratio"),
            "centroid_displacement_pixels": average("centroid_displacement_pixels"),
            "precision": average("precision"), "recall": average("recall"),
            "mean_absolute_area_ratio_error": float(np.mean([abs(v["area_ratio"]-1) for v in views])),
            "absolute_mean_area_ratio_error": abs(average("area_ratio")-1),
            "precision_loss": 1-average("precision"), "recall_loss": 1-average("recall"),
            "pooled_iou": sum(v["intersection_pixels"] for v in views)/sum(v["union_pixels"] for v in views)}


def confusion(labels, predictions):
    if len(labels) != len(predictions):
        raise ValueError("Labels and predictions must align")
    tp = sum(bool(y) and bool(p) for y,p in zip(labels,predictions))
    fp = sum(not bool(y) and bool(p) for y,p in zip(labels,predictions))
    tn = sum(not bool(y) and not bool(p) for y,p in zip(labels,predictions))
    fn = sum(bool(y) and not bool(p) for y,p in zip(labels,predictions))
    return {"true_positives":tp,"false_positives":fp,"true_negatives":tn,"false_negatives":fn,
            "precision":tp/(tp+fp) if tp+fp else None,"recall":tp/(tp+fn) if tp+fn else None,
            "specificity":tn/(tn+fp) if tn+fp else None,
            "sample_count":len(labels),"positive_count":tp+fn,"negative_count":tn+fp}


def threshold_prediction(value, operator, threshold):
    if not math.isfinite(value) or not math.isfinite(threshold):
        raise ValueError("Threshold inputs must be finite")
    if operator == "less_than":
        return value < threshold
    if operator == "greater_than":
        return value > threshold
    raise ValueError("Unknown threshold operator")


def threshold_analysis(cases):
    rows = []
    labels = [not e["is_identity"] for e in cases]
    choices = [
        ("iou","less_than",[0.,.5,.6,.7,.75,.8,.85,.9,.95,.99,1.]),
        ("pooled_iou","less_than",[.5,.6,.7,.75,.8,.85,.9,.95,.99,1.]),
        ("mean_absolute_area_ratio_error","greater_than",[0.,.01,.02,.05,.1,.15,.2,.3,.4]),
        ("absolute_mean_area_ratio_error","greater_than",[0.,.01,.02,.05,.1,.15,.2,.3,.4]),
        ("centroid_displacement_pixels","greater_than",[0.,5.,10.,15.,20.,30.,40.]),
        ("precision_loss","greater_than",[0.,.05,.1,.15,.2,.3,.4]),
        ("recall_loss","greater_than",[0.,.05,.1,.15,.2,.3,.4]),
    ]
    for scope in [0,193,"aggregate"]:
        values = [metrics_for_scope(e["protocols"]["synthetic_controlled"],scope) for e in cases]
        for feature, operator, candidates in choices:
            for threshold in candidates:
                predictions = [threshold_prediction(v[feature],operator,threshold) for v in values]
                rows.append({"target":"synthetic_geometry_difference","data_role":"development_only",
                             "scope":scope,"feature":feature,"operator":operator,"threshold":threshold,
                             **confusion(labels,predictions),
                             "false_negative_case_ids":[e["case_id"] for e,y,p in zip(cases,labels,predictions) if y and not p],
                             "false_positive_case_ids":[e["case_id"] for e,y,p in zip(cases,labels,predictions) if not y and p]})
    return rows


def profiles(experiments):
    result=[]
    for protocol in ["synthetic_controlled","real_source"]:
        for family in FAMILIES:
            cases=sorted([e for e in experiments if e["family"]==family],key=lambda e:e["parameter"])
            identity=1. if family=="scale" else 0.
            magnitude=np.asarray([abs(e["parameter"]-identity) for e in cases])
            base=next(e for e in cases if e["is_identity"])
            for scope in [0,193,"aggregate"]:
                control=metrics_for_scope(base["protocols"][protocol],scope)
                for metric in RAW_METRICS:
                    raw=np.asarray([metrics_for_scope(e["protocols"][protocol],scope)[metric] for e in cases])
                    change=np.abs(raw-control[metric])
                    nonzero=change[magnitude>0]
                    rho=float(spearmanr(magnitude,change).statistic) if np.ptp(change)>0 else None
                    result.append({"protocol":protocol,"family":family,"scope":scope,"metric":metric,
                                   "signed_parameter_units":cases[0]["parameter_units"],"configurations":len(cases),
                                   "distinct_absolute_magnitudes":len(set(magnitude)),"identity_value":control[metric],
                                   "nonzero_raw_min":float(raw[magnitude>0].min()),"nonzero_raw_max":float(raw[magnitude>0].max()),
                                   "mean_absolute_change_from_identity":float(nonzero.mean()),
                                   "min_absolute_change_from_identity":float(nonzero.min()),"max_absolute_change_from_identity":float(nonzero.max()),
                                   "spearman_absolute_magnitude_vs_absolute_change":rho,
                                   "statistical_inference":"descriptive_only; five configs, three magnitude levels, one scene/object"})
    return result


def feedback_record(case, protocol, *, inputs_valid=True):
    data=case["protocols"][protocol]
    target="synthetic_geometry_difference" if protocol=="synthetic_controlled" else "real_source_acceptability"
    synthetic=target=="synthetic_geometry_difference"
    values=metrics_for_scope(data,"aggregate") if inputs_valid else None
    status="uncertain" if not inputs_valid or not synthetic else ("fail" if values["iou"]<.9 else "pass")
    evidence=[]
    if inputs_valid:
        for view in data["per_view"]:
            frame=view["frame_id"]
            if view["silhouette_iou"]<1:
                evidence.append({"code":"silhouette_disagreement","frame_id":frame,"value":1-view["silhouette_iou"],"unit":"IoU_loss"})
            ratio=view["area_ratio"]
            if ratio!=1:
                evidence.append({"code":"projected_area_excess" if ratio>1 else "projected_area_deficit","frame_id":frame,"value":ratio,"unit":"rendered_over_reference_area"})
            if view["centroid_displacement_pixels"]>0:
                evidence.append({"code":"centroid_separation","frame_id":frame,"value":view["centroid_displacement_pixels"],"unit":"pixels"})
    else:
        evidence=[{"code":"input_invalid","frame_id":None,"value":None,"unit":"none"}]
    aggregate=None if not inputs_valid else {
        "equal_view_mean_iou":values["iou"],"pooled_intersection_over_union":values["pooled_iou"],
        "minimum_view_iou":min(v["silhouette_iou"] for v in data["per_view"]),
        "mean_area_ratio":values["area_ratio"],"mean_absolute_area_ratio_error":values["mean_absolute_area_ratio_error"],
        "mean_centroid_displacement_pixels":values["centroid_displacement_pixels"],"mean_precision":values["precision"],
        "mean_recall":values["recall"],"valid_view_count":2,"invalid_view_count":0}
    return {
        "case_id":case["case_id"],"source_experiment_ids":case["source_experiment_ids"],"evaluation_target":target,
        "reference_kind":"synthetic_rendered_baseline" if synthetic else "independent_manual_source",
        "failure_status":status,
        "status_meaning":"Development-only changed-geometry flag against the unmodified synthetic reference; pass means no flag under this rule, not proven geometric correctness." if synthetic else "Acceptability is undetermined: independent quality labels and an explicit acceptance criterion are unavailable.",
        "input_validity":{"status":"valid" if inputs_valid else "invalid","provenance_verified":inputs_valid,
                          "dimensions_and_binary_values_verified":inputs_valid,"errors":[] if inputs_valid else ["Input verification failed"]},
        "metrics":{"per_view":[{k:v[k] for k in VIEW_FIELDS} for v in data["per_view"]] if inputs_valid else [],"aggregate":aggregate},
        "decision_policy":{"rule_id":"dev_mean_iou_lt_0p90" if synthetic else "no_real_quality_policy",
                           "threshold":.9 if synthetic else None,"deployable":False,"quality_criteria_defined":False,"quality_ground_truth_available":False},
        "mismatch_evidence":evidence,
        "causal_attribution":{"status":"not_inferred","error_type":None,"reason":"Low IoU, area changes and centroid separation are not uniquely attributable to scale, position or rotation errors."},
        "reliability":{"calibration_status":"not_calibrated","confidence_probability":None,
                       "deterministic_repeat_verified":inputs_valid,"view_count":2 if inputs_valid else 0,"independent_scene_object_pairs":1,
                       "held_out_evaluated":False,"annotation_reliability":"not_quantified",
                       "limitations":["One unique unchanged control; 12 related injected geometries", "Two development views; repeat renders are not independent samples", *LIMITATIONS]},
    }


def verify_artifacts(root, result):
    """Verify stored metrics against actual masks and repeat-render evidence."""
    for protocol in ["synthetic_controlled","real_source"]:
        expected=reference_paths(root,protocol)
        recorded={int(f):Path(v["path"]) for f,v in result["reference_masks"][protocol].items()}
        verify_reference_paths(root,protocol,recorded)
        for f,path in expected.items():
            if digest(path)!=result["reference_masks"][protocol][str(f)]["sha256"]:
                raise ValueError("Reference mask hash changed")
    count=0
    for experiment in result["experiments"]:
        run=root/"sensitivity/runs"/experiment["experiment_id"]
        report=json.loads((run/"render_report.json").read_text())
        for frame in [0,193]:
            path=run/"rendered_masks"/f"{frame:06d}.png"
            repeat=run/"repeat_masks"/path.name
            if digest(path)!=digest(repeat) or digest(path)!=report["frames"][str(frame)]["mask_sha256"]:
                raise ValueError("Render provenance/determinism mismatch")
            rendered=np.asarray(read_mask(path)[0])==255
            read_mask(repeat)
            count+=2
            for protocol in ["synthetic_controlled","real_source"]:
                reference=np.asarray(read_mask(reference_paths(root,protocol)[frame])[0])==255
                computed=score_masks(reference,rendered,expected_size=(574,434))
                stored=next(v for v in experiment["protocols"][protocol]["per_view"] if v["frame_id"]==frame)
                if any(not np.isclose(computed[k],stored[k],rtol=0,atol=1e-12) for k in ["silhouette_iou","area_ratio","centroid_displacement_pixels","precision","recall","intersection_pixels","union_pixels"]):
                    raise ValueError("Stored metrics do not match actual source/render masks")
    return {"render_masks_verified":count,"protocol_view_measurements_recomputed":60,"repeat_render_checks":30}


def write_csv(path, rows):
    with path.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k:json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items()} for row in rows)


def figures(result, out):
    os.environ["MPLCONFIGDIR"]=str(out/".matplotlib")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for protocol in ["synthetic_controlled","real_source"]:
        fig,axes=plt.subplots(4,3,figsize=(14,12),sharey="row",layout="constrained")
        for column,family in enumerate(FAMILIES):
            cases=sorted([e for e in result["experiments"] if e["family"]==family],key=lambda e:e["parameter"])
            x=[e["parameter"] for e in cases]
            for row,metric in enumerate(["iou","area_ratio","centroid_displacement_pixels"]):
                ax=axes[row,column]
                for scope,color,label in [(0,"#cf7b13","Frame 0"),(193,"#2777b5","Frame 193"),("aggregate","#242d29","View mean")]:
                    ax.plot(x,[metrics_for_scope(e["protocols"][protocol],scope)[metric] for e in cases],"o-",color=color,label=label)
                ax.set_ylabel({"iou":"IoU","area_ratio":"Rendered/reference area","centroid_displacement_pixels":"Centroid displacement (px)"}[metric])
                if row==0: ax.set_title(family)
                if row==0 and column==0: ax.legend(fontsize=8)
            ax=axes[3,column]
            for key,color in [("precision","#6c4b96"),("recall","#368257")]:
                ax.plot(x,[metrics_for_scope(e["protocols"][protocol],"aggregate")[key] for e in cases],"o-",color=color,label=key+" mean")
                for frame in [0,193]:
                    ax.plot(x,[metrics_for_scope(e["protocols"][protocol],frame)[key] for e in cases],":",alpha=.4,color=color)
            ax.set_ylabel("Precision / recall")
            if column==0: ax.legend(fontsize=8)
            for ax in axes[:,column]:
                ax.axvline(1. if family=="scale" else 0.,color="gray",linestyle=":",linewidth=1)
                ax.set_xticks(x); ax.grid(alpha=.2)
            axes[3,column].set_xlabel({"scale":"Uniform factor","translation_x":"World X (uncalibrated scene units)","rotation_z":"World Z (degrees)"}[family])
        fig.suptitle(("A: Synthetic controlled geometry sensitivity" if protocol=="synthetic_controlled" else "B: Real-source measurements; acceptability unlabeled")+" — development data only")
        fig.savefig(out/("synthetic_metric_sensitivity.png" if protocol=="synthetic_controlled" else "real_source_metric_sensitivity.png"),dpi=145)
        plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(13,4.8),layout="constrained")
    for scope,label in [(0,"Frame 0"),(193,"Frame 193"),("aggregate","Mean IoU")]:
        rows=[r for r in result["threshold_candidates"] if r["feature"]=="iou" and r["scope"]==scope]
        axes[0].plot([r["threshold"] for r in rows],[r["recall"] for r in rows],"o-",label=label)
    axes[0].set(xlabel="Flag changed when IoU < threshold",ylabel="Development recall",ylim=(-.03,1.03),title="Same 13 geometries; two views are not independent")
    axes[0].legend(); axes[0].grid(alpha=.2)
    selected=result["illustrative_operating_points"]
    axes[1].axis("off")
    cells=[[r["description"],r["true_positives"],r["false_positives"],r["true_negatives"],r["false_negatives"]] for r in selected]
    table=axes[1].table(cellText=cells,colLabels=["Development-only candidate","TP","FP","TN","FN"],loc="center",colWidths=[.64,.09,.09,.09,.09])
    table.auto_set_font_size(False);table.set_fontsize(9);table.scale(1,1.8)
    axes[1].set_title("12 injected positives / ONE unique unchanged negative")
    fig.suptitle("Exploratory thresholds — no held-out evaluation or deployment calibration")
    fig.savefig(out/"threshold_tradeoffs.png",dpi=160);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(11,4.8),layout="constrained")
    for family,color in zip(FAMILIES,["#b76817","#2679b0","#8c4d97"]):
        cases=[e for e in result["unique_cases"] if not e["is_identity"] and e["family"]==family]
        m=[metrics_for_scope(e["protocols"]["synthetic_controlled"],"aggregate") for e in cases]
        axes[0].scatter([v["mean_absolute_area_ratio_error"] for v in m],[1-v["iou"] for v in m],label=family,color=color)
        axes[1].scatter([v["centroid_displacement_pixels"] for v in m],[1-v["iou"] for v in m],label=family,color=color)
    axes[0].set(xlabel="Mean absolute area-ratio error",ylabel="Mean IoU loss")
    axes[1].set(xlabel="Mean centroid displacement (px)",ylabel="Mean IoU loss")
    for ax in axes: ax.legend();ax.grid(alpha=.2)
    fig.suptitle("Known injection families shown for analysis only; feature responses overlap")
    fig.savefig(out/"feature_overlap.png",dpi=160);plt.close(fig)


def report_text(result):
    demo=result["illustrative_operating_points"]
    lines=["# Stage 5: exploratory geometric failure detection analysis","",
           "This report analyzes actual Stage 4 outputs without rendering, repair, model training, or changing any prior experiment. All rules and feedback are development-only.","",
           "## Evaluation units and targets","",
           "Stage 4 contains 15 configurations, including three identical identity cases. We deduplicate the identities: **13 unique geometry configurations = 12 injected positives + 1 unchanged negative**. All configurations concern one scene/object pair and two development views. Neither deterministic repeats nor the two camera views provide independent geometry samples. The 12 positives are related interventions, not independent scene draws.","",
           "- **A: synthetic perturbation detection** asks whether geometry differs from the unmodified rendered reference. Known transform matrices supply binary labels. A pass means only no flag against that synthetic reference under the stated rule.",
           "- **B: real-source acceptability** requires independent acceptable/unacceptable labels or explicit quality criteria. Pixel annotations provide overlap measurements, not an acceptance rubric. Original v6 is not proven geometrically correct. No quality confusion matrix, deployable threshold, or quality pass/fail label can be justified here.","",
           "## Observed sensitivity","",
           "| Family | Nonzero synthetic mean IoU range | Mean absolute area-ratio error range | Mean centroid displacement range (px) | Mean precision range | Mean recall range |",
           "|---|---:|---:|---:|---:|---:|"]
    for family in FAMILIES:
        rows=[metrics_for_scope(e["protocols"]["synthetic_controlled"],"aggregate") for e in result["unique_cases"] if not e["is_identity"] and e["family"]==family]
        values=[f"{min(r[k] for r in rows):.6f}–{max(r[k] for r in rows):.6f}" for k in ["iou","mean_absolute_area_ratio_error","centroid_displacement_pixels","precision","recall"]]
        lines.append("| "+" | ".join([family,*values])+" |")
    lines += ["","- **Scale:** projected area is a direct descriptive response in this sweep: mean ratio rises from 0.664077 at factor 0.8 to 1.328676 at 1.2. Shrinkage primarily reduces recall; enlargement primarily reduces precision. These are observed patterns, not an error-type classifier.",
              "- **Translation:** centroid displacement is large (14.39–37.30 px mean), but changes in visibility and perspective also alter area. Pure translation creates opposing per-view area changes, so neither area nor centroid uniquely identifies translation.",
              "- **Rotation:** IoU and precision/recall show shape disagreement that area can miss. At +10 degrees, mean area ratio is 0.999692 (per-view cancellation), mean absolute per-view area error is 0.008462, while mean IoU is 0.768091. Centroid response is smaller than for the tested translations, but ranges overlap.",
              "- There is no statistically supported universal 'most sensitive metric'. Units differ, tested magnitudes are not commensurate across families, and all nonzero cases are large enough to be separated from exact controls by sufficiently permissive candidate thresholds. The table, per-view figures and metric_profiles.csv describe responses; they do not establish calibrated superiority.","",
              "Profiles report absolute metric changes relative to identity and descriptive Spearman correlation with absolute injection magnitude. Each family has five configurations but only three distinct magnitude levels. No p-values or population confidence claims are made.","",
              "## Development threshold examples","",
              "Rows are evaluated separately on the same 13 unique configurations, never pooled as independent views. Positive = known injected geometry; negative = one unchanged geometry. Operators are strict as written.","",
              "| Candidate | TP | FP | TN | FN | Precision | Recall |","|---|---:|---:|---:|---:|---:|---:|"]
    for row in demo:
        lines.append(f"| {row['description']} | {row['true_positives']} | {row['false_positives']} | {row['true_negatives']} | {row['false_negatives']} | {row['precision']:.6f} | {row['recall']:.6f} |")
    gap=result["mean_iou_development_separation"]
    lines += ["",f"For mean synthetic IoU < t, every t in **({gap['maximum_changed_geometry_mean_iou']:.9f}, 1.0]** separates the observed development geometries. This broad perfect-separation interval does not select or calibrate a threshold. The illustrative 0.90 rule is not chosen as a deployable optimum.","",
              "Frame 0 alone misses translation_x_m0p100 at the 0.90 cutoff (IoU 0.915499); its second-view disagreement brings the mean below the cutoff. Candidate JSON/CSV records list false-positive and false-negative case IDs for traceability.","",
              "The three duplicate controls are not three independent negatives. Zero observed false positives among one unique unchanged geometry cannot meaningfully calibrate false-alarm rates. All controls are noiseless renderer repeats; no camera noise, annotation variability, reference changes, or new objects test nuisance robustness. No meaningful held-out sensitivity/specificity or calibrated confidence probability is available. ROC/PR performance on this sample would be optimistic resubstitution performance.","",
              "## Real-source interpretation","",
              "Original v6 has real-source IoU 0.748689 / 0.765927, mean 0.757308. Applying the synthetic 0.90 rule as a real-quality threshold would flag even this original, but neither 'acceptable' nor 'unacceptable' is known. There is no real-source quality ground truth for any of the 13 geometries; real-quality confusion matrices remain null.","",
              "All tested nonzero real-source IoUs decrease. That observation is not assumed for future perturbations. Some real-source centroid distances **improve while IoU worsens**, including factor 0.9 in frame 193 (6.391 px versus 13.268 px at baseline). Optimizing centroid displacement alone is not a defensible acceptance rule.","",
              "Known confounding factors remain the unmodeled teddy bear in frame 0, tabletop clutter included in source masks, desk boundary/leg/apron differences, estimated cameras, finite rasterization and occlusion. No masks or inconvenient pixels are removed.","",
              "## Structured feedback","",
              "feedback.json has 26 records: both tasks for each of 13 unique geometries. feedback.schema.json validates actual records. It carries per-view/aggregate metrics, input validity, observed mismatch evidence and pass/fail/uncertain status. Current synthetic statuses use the explicitly declared development-only mean-IoU <0.90 rule. All real-source acceptability statuses are uncertain. Invalid inputs must produce uncertain, not an asserted geometric failure.","",
              "Evidence codes describe silhouette disagreement, projected area excess/deficit and centroid separation. No scale_mismatch, position_mismatch, or rotation_mismatch is inferred. Injection families appear only as known development annotations in the analysis, not a predicted cause in feedback. Reliability indicators report actual deterministic repeat checks, one scene/object pair and two views. Confidence probabilities are null; annotation reliability is not quantified.","",
              "## Data needed for credible held-out evaluation","",
              "1. Collect additional independent scenes and furniture instances (including desks with different shapes and other object categories), with multiple camera trajectories, distances, occlusion levels and visibility coverage. Extra frames of this same desk alone do not establish object/scene generalization.",
              "2. Split by scene/object identity **before** selecting thresholds. Use development data to explore features, a separate calibration set to choose policy, and an untouched grouped test set once. Keep perturbation variants, both camera views, duplicate identity renders and annotation variants of a geometry in the same split.",
              "3. Label many independent unchanged/nuisance-only negatives and genuinely changed positives. Include smaller near-zero perturbations, all translation axes, multiple rotation axes, pivot choices, combined changes, and hidden-surface changes that may be unobservable. Retain unobservable positives rather than assuming visibility.",
              "4. Separate nuisance changes (camera estimation error, raster resolution, segmentation noise, occlusion, lighting/appearance where relevant) from injected geometry labels. Deterministic synthetic rerenders do not measure these false-positive sources.",
              "5. Obtain blind independent acceptable/unacceptable/uncertain quality labels under a stated task rubric, or preregister explicit geometric tolerances with independent dimensional/depth/3D measurements. Use multiple annotators and adjudication; quantify annotation uncertainty and visible/amodal policy. Independently annotate any ignore regions before inspecting rendered errors.",
              "6. Report grouped held-out TP/FP/TN/FN, precision/recall, false alarms per scene/object, and uncertainty with justified independent sampling units. Do not bootstrap the two development views or treat repeated renders as new samples. Sample-size/power planning must use the target false-alarm and miss rates and account for clustering; this dataset cannot supply those estimates.","",
              "## Execution and preservation","",
              f"Actual verification: {json.dumps(result['artifact_verification'])}. Candidate rows: {len(result['threshold_candidates'])}. No model was trained and no geometry was rerendered. Commands and input-integrity records are saved alongside this report.","",
              "```bash","python -B scripts/geometric_verifier/analyze_failures.py --audit-inputs",
              "GEOMETRIC_VERIFIER_BROWSER_TEST=1 python -B -m unittest discover -s scripts/geometric_verifier -p 'test_*.py' -v","```","",
              "All results are exploratory development evidence. No geometry repair, tool switching, or original AHa-3D pipeline was run.",""]
    return "\n".join(lines)


def analyze(root=ROOT, *, audit=False):
    root=Path(root).resolve()
    ensure_output_path(root)
    out=root/"failure_analysis"
    out.mkdir(parents=True,exist_ok=True)
    before={str(p.resolve()):digest(p) for p in root.rglob("*") if p.is_file() and not p.is_relative_to(out)}
    data=json.loads((root/"sensitivity/experiment_results.json").read_text())
    if data["object_id"]!="desk_front_1" or data["frames"]!=[0,193] or len(data["experiments"])!=15:
        raise ValueError("Expected the original 15-case desk_front_1 development experiment")
    verified=verify_artifacts(root,data)
    cases=deduplicate_experiments(data["experiments"])
    if len(cases)!=13 or sum(not e["is_identity"] for e in cases)!=12:
        raise ValueError("Unexpected development labels; revisit sample accounting")
    thresholds=threshold_analysis(cases)
    choices=[("aggregate","iou",.9,"Mean IoU < 0.90"),(0,"iou",.9,"Frame 0 IoU < 0.90"),(193,"iou",.9,"Frame 193 IoU < 0.90"),
             ("aggregate","mean_absolute_area_ratio_error",.05,"Mean |area ratio - 1| > 0.05"),
             ("aggregate","centroid_displacement_pixels",10.,"Mean centroid distance > 10 px"),
             ("aggregate","precision_loss",.1,"Mean precision loss > 0.10"),
             ("aggregate","recall_loss",.1,"Mean recall loss > 0.10")]
    demo=[{**next(r for r in thresholds if r["scope"]==scope and r["feature"]==feature and r["threshold"]==threshold),"description":description}
          for scope,feature,threshold,description in choices]
    rows=profiles(data["experiments"])
    feedback={"schema_version":1,"analysis_scope":"development_only","object_id":data["object_id"],
              "records":[feedback_record(case,protocol) for case in cases for protocol in ["synthetic_controlled","real_source"]]}
    schema=json.loads(SCHEMA.read_text())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(feedback)
    maximum=max(metrics_for_scope(e["protocols"]["synthetic_controlled"],"aggregate")["iou"] for e in cases if not e["is_identity"])
    result={"analysis_scope":"development_only","object_id":data["object_id"],"experiment_count_in_input":15,
            "unique_geometry_count":len(cases),"synthetic_positive_count":12,"synthetic_unique_negative_count":1,
            "independent_scene_object_pairs":1,"view_count":2,"real_quality_labels_available":False,
            "real_quality_criteria_defined":False,"real_quality_confusion_matrix":None,"held_out_evaluation":None,
            "experiments":data["experiments"],"unique_cases":cases,"metric_profiles":rows,
            "threshold_candidates":thresholds,"illustrative_operating_points":demo,
            "mean_iou_development_separation":{"maximum_changed_geometry_mean_iou":maximum,"unchanged_mean_iou":1.,"perfect_threshold_interval":"(maximum_changed_geometry_mean_iou, 1.0] for strict less-than rule","calibrated":False},
            "artifact_verification":verified,"confidence_probability":None}
    (out/"analysis.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    (out/"feedback.json").write_text(json.dumps(feedback,indent=2,allow_nan=False)+"\n")
    (out/"feedback.schema.json").write_text(json.dumps(schema,indent=2)+"\n")
    (out/"threshold_candidates.json").write_text(json.dumps(thresholds,indent=2,allow_nan=False)+"\n")
    write_csv(out/"threshold_candidates.csv",thresholds)
    write_csv(out/"metric_profiles.csv",rows)
    figures(result,out)
    (out/"RESULTS.md").write_text(report_text(result))
    changed=[p for p,h in before.items() if not Path(p).is_file() or digest(p)!=h]
    archive=None
    if audit:
        snapshot=json.loads((root/"stage2_input_hashes.json").read_text())
        modified=[p for p,h in snapshot.items() if not inventory_path(p).is_file() or digest(inventory_path(p))!=h["sha256"]]
        added=[]
        for folder in ["EXP-002-baseline-tum-office-auto/worktree_outputs","EXP-003-baseline-tum-office-auto-r2/worktree_outputs"]:
            added += [str(p.relative_to(ARCHIVE_ROOT)) for p in (ARCHIVE_ROOT/folder).rglob("*") if p.is_file() and str(p.relative_to(ARCHIVE_ROOT)) not in snapshot]
        archive={"files_checked":len(snapshot),"changed_or_missing":modified,"added_archive_files":added}
        changed += modified+added
    integrity={"tracked_prior_experiment_files":len(before),"prior_file_sha256":before,"changed_or_missing":changed,"archive_audit":archive,
               "original_experiments_preserved":not changed}
    (out/"input_integrity.json").write_text(json.dumps(integrity,indent=2)+"\n")
    (out/"commands.json").write_text(json.dumps({"working_directory":str(WORKSPACE),"argv":sys.argv,"python":sys.executable},indent=2)+"\n")
    if changed:
        raise ValueError("Prior experiment inputs changed")
    print(f"Analyzed {len(cases)} unique geometries: 12 injected positives, one unchanged negative; 2 development views.")
    for row in demo: print(row["description"],{k:row[k] for k in ["true_positives","false_positives","true_negatives","false_negatives","precision","recall"]})
    print("Feedback:",len(feedback["records"]),"schema-validated records; all real-source quality statuses uncertain.")
    print("Preserved",len(before),"prior artifact files. Output:",out)
    return result,feedback


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--audit-inputs",action="store_true")
    args=parser.parse_args()
    try:
        analyze(args.root,audit=args.audit_inputs)
    except (ValueError,KeyError,OSError) as exc:
        parser.exit(1,f"Failure analysis could not complete: {exc}\n")


if __name__=="__main__":
    main()
