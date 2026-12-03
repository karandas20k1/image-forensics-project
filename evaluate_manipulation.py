"""Calibrate and report full-image manipulation-localization performance."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

from app.services.manipulation_ml import _predict_tiled
from app.services.manipulation_unet import build_model
from train_manipulation import find_pairs, select_device, split_pairs


THRESHOLDS = tuple(round(value, 2) for value in np.arange(0.05, 0.951, 0.05))
BOOTSTRAP_ROUNDS = 1000


def _model_state_digest(state_dict: dict) -> str:
    digest = hashlib.sha256()
    for name in sorted(state_dict):
        tensor = state_dict[name].detach().cpu().contiguous()
        digest.update(name.encode("utf-8"))
        digest.update(str(tensor.dtype).encode("ascii"))
        digest.update(np.asarray(tensor.shape, dtype=np.int64).tobytes())
        digest.update(tensor.numpy().tobytes())
    return digest.hexdigest()


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_pair(image_path: Path, mask_path: Path | None) -> tuple[np.ndarray, np.ndarray]:
    with Image.open(image_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if mask_path is None:
        mask = Image.new("L", image.size, 0)
    else:
        with Image.open(mask_path) as source:
            mask = ImageOps.exif_transpose(source).convert("L")
    if image.size != mask.size:
        raise ValueError(f"Image and mask dimensions differ for {image_path}")
    return np.asarray(image, dtype=np.uint8), np.asarray(mask, dtype=np.uint8) >= 128


def _image_histograms(
    probabilities: np.ndarray,
    mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    scores = np.clip(probabilities * 255.0, 0, 255).astype(np.uint8)
    total = np.bincount(scores.ravel(), minlength=256)
    positive = np.bincount(scores[mask].ravel(), minlength=256)
    return total, positive


def _counts(total: np.ndarray, positive: np.ndarray, threshold: float) -> dict:
    boundary = round(threshold * 255)
    predicted = int(total[boundary:].sum())
    true_positive = int(positive[boundary:].sum())
    actual_positive = int(positive.sum())
    total_pixels = int(total.sum())
    false_positive = predicted - true_positive
    false_negative = actual_positive - true_positive
    true_negative = total_pixels - true_positive - false_positive - false_negative
    return {
        "tp": true_positive,
        "fp": false_positive,
        "fn": false_negative,
        "tn": true_negative,
        "predicted_positive": predicted,
        "actual_positive": actual_positive,
    }


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _summarize_images(records: list[dict], threshold: float) -> dict:
    total_counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    folder_counts: dict[str, dict] = {}
    image_dice = []
    clean_images = 0
    clean_images_with_false_positives = 0

    for record in records:
        counts = _counts(record["total"], record["positive"], threshold)
        for key in total_counts:
            total_counts[key] += counts[key]
        denominator = 2 * counts["tp"] + counts["fp"] + counts["fn"]
        image_dice.append(
            (2 * counts["tp"] / denominator) if denominator else 1.0
        )

        group = folder_counts.setdefault(
            record["folder"],
            {
                "tp": 0,
                "fp": 0,
                "fn": 0,
                "tn": 0,
                "image_dice": [],
                "clean_images": 0,
                "clean_images_with_false_positives": 0,
            },
        )
        for key in total_counts:
            group[key] += counts[key]
        group["image_dice"].append(image_dice[-1])

        if counts["actual_positive"] == 0:
            clean_images += 1
            group["clean_images"] += 1
            if counts["predicted_positive"]:
                clean_images_with_false_positives += 1
                group["clean_images_with_false_positives"] += 1

    tp, fp, fn, tn = (
        total_counts["tp"],
        total_counts["fp"],
        total_counts["fn"],
        total_counts["tn"],
    )
    pixel_dice = _safe_ratio(2 * tp, 2 * tp + fp + fn)
    return {
        "image_count": len(records),
        "source_folder_count": len(folder_counts),
        "threshold": threshold,
        "pixel_precision": _safe_ratio(tp, tp + fp),
        "pixel_recall": _safe_ratio(tp, tp + fn),
        "pixel_specificity": _safe_ratio(tn, tn + fp),
        "pixel_false_positive_rate": _safe_ratio(fp, tn + fp),
        "pixel_dice": pixel_dice,
        "pixel_iou": _safe_ratio(tp, tp + fp + fn),
        "macro_image_dice": float(np.mean(image_dice)) if image_dice else None,
        "clean_image_count": clean_images,
        "clean_image_false_positive_rate": _safe_ratio(
            clean_images_with_false_positives, clean_images
        ),
        "counts": total_counts,
        "_groups": folder_counts,
    }


def select_operating_modes(
    threshold_summaries: list[dict],
    minimum_precision: float,
    minimum_recall: float,
) -> dict[str, dict | None]:
    balanced = max(
        threshold_summaries,
        key=lambda item: (
            item["pixel_dice"] if item["pixel_dice"] is not None else -1,
            -abs(item["threshold"] - 0.5),
        ),
    )
    recall_candidates = [
        item
        for item in threshold_summaries
        if item["pixel_precision"] is not None
        and item["pixel_precision"] >= minimum_precision
        and item["pixel_recall"] is not None
        and item["pixel_recall"] >= minimum_recall
    ]
    precision_candidates = [
        item
        for item in threshold_summaries
        if item["pixel_recall"] is not None
        and item["pixel_recall"] >= minimum_recall
        and item["pixel_precision"] is not None
        and item["pixel_precision"] >= minimum_precision
    ]
    high_recall = (
        max(
            recall_candidates,
            key=lambda item: (
                item["pixel_recall"],
                item["pixel_precision"],
                item["pixel_dice"] or -1,
            ),
        )
        if recall_candidates
        else None
    )
    high_precision = (
        max(
            precision_candidates,
            key=lambda item: (
                item["pixel_precision"],
                item["pixel_recall"],
                item["pixel_dice"] or -1,
            ),
        )
        if precision_candidates
        else None
    )
    return {
        "balanced": balanced,
        "high_recall": high_recall,
        "high_precision": high_precision,
    }


def _bootstrap_intervals(summary: dict, seed: int) -> dict:
    groups = list(summary["_groups"].values())
    if len(groups) < 2:
        return {}
    generator = random.Random(seed)
    samples = {
        name: []
        for name in (
            "pixel_dice",
            "pixel_precision",
            "pixel_recall",
            "pixel_specificity",
            "macro_image_dice",
            "clean_image_false_positive_rate",
        )
    }

    for _ in range(BOOTSTRAP_ROUNDS):
        selected = [groups[generator.randrange(len(groups))] for _ in groups]
        tp = sum(group["tp"] for group in selected)
        fp = sum(group["fp"] for group in selected)
        fn = sum(group["fn"] for group in selected)
        tn = sum(group["tn"] for group in selected)
        image_dice = [
            score for group in selected for score in group["image_dice"]
        ]
        clean_count = sum(group["clean_images"] for group in selected)
        clean_false_positives = sum(
            group["clean_images_with_false_positives"] for group in selected
        )
        values = {
            "pixel_dice": _safe_ratio(2 * tp, 2 * tp + fp + fn),
            "pixel_precision": _safe_ratio(tp, tp + fp),
            "pixel_recall": _safe_ratio(tp, tp + fn),
            "pixel_specificity": _safe_ratio(tn, tn + fp),
            "macro_image_dice": float(np.mean(image_dice)) if image_dice else None,
            "clean_image_false_positive_rate": _safe_ratio(
                clean_false_positives, clean_count
            ),
        }
        for name, value in values.items():
            if value is not None:
                samples[name].append(value)

    return {
        name: [
            round(float(np.percentile(values, 2.5)), 6),
            round(float(np.percentile(values, 97.5)), 6),
        ]
        for name, values in samples.items()
        if values
    }


def evaluate_split(
    pairs: list[tuple[Path, Path | None]],
    roots: list[Path],
    model,
    torch_module,
    device,
    patch_size: int,
    split_name: str,
    batch_size: int,
) -> tuple[list[dict], str]:
    records = []
    manifest = hashlib.sha256()
    model.eval()
    for image_path, mask_path in pairs:
        image, mask = _load_pair(image_path, mask_path)
        probabilities = _predict_tiled(
            torch_module,
            model,
            device,
            image,
            patch_size,
            batch_size=batch_size,
        )[...]
        total, positive = _image_histograms(probabilities, mask)
        records.append({
            "folder": image_path.parent.name,
            "total": total,
            "positive": positive,
        })

        for path in (image_path, mask_path):
            target = path if path is not None else image_path
            for root in roots:
                try:
                    relative = target.relative_to(root).as_posix()
                    break
                except ValueError:
                    continue
            else:
                raise ValueError(f"Dataset file is outside supplied roots: {target}")
            if path is None:
                relative += ":synthetic-empty-mask"
            manifest.update(relative.encode("utf-8"))
            if path is not None:
                manifest.update(bytes.fromhex(_file_digest(path)))

    print(f"Evaluated {split_name}: {len(records)} full-resolution images")
    return records, manifest.hexdigest()


def evaluate_fixed_threshold(
    pairs: list[tuple[Path, Path | None]],
    roots: list[Path],
    model,
    torch_module,
    device,
    patch_size: int,
    batch_size: int,
    threshold: float,
    seed: int,
) -> tuple[dict, str]:
    if not 0 <= threshold <= 1:
        raise ValueError("The fixed threshold must be between 0 and 1.")
    records, manifest = evaluate_split(
        pairs,
        roots,
        model,
        torch_module,
        device,
        patch_size,
        "external test",
        batch_size,
    )
    summary = _summarize_images(records, threshold)
    summary["cluster_bootstrap_95_percent_ci"] = _bootstrap_intervals(
        summary, seed
    )
    summary.pop("_groups", None)
    return summary, manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset",
        type=Path,
        action="append",
        required=True,
        help="Dataset root; repeat for combined datasets.",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=Path("models/manipulation_unet_imd2020_v3.pth"),
    )
    parser.add_argument("--device", choices=("directml", "cuda", "cpu"), default="cpu")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--minimum-precision", type=float, default=0.80)
    parser.add_argument("--minimum-recall", type=float, default=0.80)
    parser.add_argument(
        "--external-test-only",
        action="store_true",
        help="Evaluate every pair at the checkpoint threshold without calibration.",
    )
    parser.add_argument(
        "--assert-independent-external",
        action="store_true",
        help="Assert that this benchmark is independent of model development.",
    )
    parser.add_argument("--external-dataset-name")
    parser.add_argument("--external-license")
    parser.add_argument("--external-source")
    args = parser.parse_args()
    if not args.external_test_only:
        if not 0 <= args.minimum_precision <= 1:
            parser.error("--minimum-precision must be between 0 and 1")
        if not 0 <= args.minimum_recall <= 1:
            parser.error("--minimum-recall must be between 0 and 1")
    external_metadata = (
        args.external_dataset_name,
        args.external_license,
        args.external_source,
    )
    if args.external_test_only:
        if len(args.dataset) != 1:
            parser.error("--external-test-only accepts exactly one --dataset root")
        if not args.assert_independent_external:
            parser.error(
                "--external-test-only requires --assert-independent-external "
                "after checking provenance and overlap."
            )
        if not all(external_metadata):
            parser.error(
                "External evaluation requires --external-dataset-name, "
                "--external-license, and --external-source."
            )
    elif args.assert_independent_external or any(external_metadata):
        parser.error(
            "External metadata and independence assertion require "
            "--external-test-only."
        )

    dataset_roots = [root.resolve() for root in args.dataset]
    checkpoint_path = args.checkpoint
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    seed = int(checkpoint.get("evaluation_summary", {}).get("seed", 2026))
    pairs = [
        pair
        for dataset_root in dataset_roots
        for pair in find_pairs(dataset_root)
    ]

    device, device_name = select_device(args.device)
    model = build_model(
        base_channels=int(checkpoint.get("base_channels", 16)),
        highpass_scales=checkpoint.get("highpass_scales"),
    ).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    patch_size = int(checkpoint.get("patch_size", checkpoint.get("image_size", 128)))

    if args.external_test_only:
        fixed_threshold = float(checkpoint.get("threshold", 0.5))
        external_summary, external_manifest = evaluate_fixed_threshold(
            pairs,
            dataset_roots,
            model,
            torch,
            device,
            patch_size,
            args.batch_size,
            fixed_threshold,
            seed + 1,
        )
        report_path = args.report or checkpoint_path.with_name(
            checkpoint_path.stem + ".external-evaluation.json"
        )
        report = {
            "report_version": 1,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "dataset": {
                "name": args.external_dataset_name,
                "license": args.external_license,
                "source": args.external_source,
                "roots_not_recorded": True,
            },
            "pair_count": len(pairs),
            "clean_image_count": sum(mask is None for _, mask in pairs),
            "model": {
                "name": checkpoint.get("model_name"),
                "quality_status": checkpoint.get("quality_status"),
                "architecture": "project manipulation U-Net",
                "state_sha256": _model_state_digest(
                    checkpoint["model_state_dict"]
                ),
                "checkpoint_file_sha256": _file_digest(checkpoint_path),
                "training_dataset": checkpoint.get("training_dataset"),
                "training_data_manifests": checkpoint.get(
                    "evaluation_summary", {}
                ).get("dataset_manifests"),
                "device": device_name,
                "inference": (
                    "Full-resolution overlapping tiles using application "
                    "inference helper."
                ),
            },
            "threshold_policy": (
                "Fixed checkpoint threshold; no calibration on this benchmark."
            ),
            "threshold": fixed_threshold,
            "summary": external_summary,
            "data_manifest_sha256": external_manifest,
            "test_split_status": (
                "All supplied pairs were evaluated once at the frozen checkpoint "
                "threshold."
            ),
            "test_split_independent_external": True,
            "independence_assertion": (
                "Asserted by the caller; verify source provenance and overlap "
                "before interpreting this report."
            ),
            "limitations": [
                "This benchmark covers only its documented manipulation types and image sources.",
                "A successful result on one benchmark does not establish general forensic reliability.",
                "Masks describe dataset annotations and do not establish image history or intent.",
                "No model output establishes authenticity or manipulation by itself.",
            ],
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps({
            "fixed_threshold": fixed_threshold,
            "external_test": external_summary,
            "report": str(report_path),
        }, indent=2))
        return

    train_pairs, validation_pairs, test_pairs = split_pairs(pairs, seed)
    if not validation_pairs or not test_pairs:
        raise RuntimeError(
            "The deterministic split needs non-empty validation and test sets."
        )

    validation_records, validation_manifest = evaluate_split(
        validation_pairs,
        dataset_roots,
        model,
        torch,
        device,
        patch_size,
        "validation",
        args.batch_size,
    )
    thresholds = [
        _summarize_images(validation_records, threshold)
        for threshold in THRESHOLDS
    ]
    operating_points = select_operating_modes(
        thresholds,
        minimum_precision=args.minimum_precision,
        minimum_recall=args.minimum_recall,
    )
    calibrated_threshold = operating_points["balanced"]["threshold"]

    test_records, test_manifest = evaluate_split(
        test_pairs,
        dataset_roots,
        model,
        torch,
        device,
        patch_size,
        "held-out test",
        args.batch_size,
    )
    validation_summary = _summarize_images(validation_records, calibrated_threshold)
    test_at_default = _summarize_images(test_records, 0.5)
    test_at_calibrated = _summarize_images(test_records, calibrated_threshold)
    seed_for_ci = seed + 1

    for summary in (
        validation_summary,
        test_at_default,
        test_at_calibrated,
    ):
        summary["cluster_bootstrap_95_percent_ci"] = _bootstrap_intervals(
            summary, seed_for_ci
        )
        summary.pop("_groups", None)
    calibration_curve = [
        {
            "threshold": item["threshold"],
            "macro_image_dice": item["macro_image_dice"],
            "pixel_dice": item["pixel_dice"],
            "pixel_precision": item["pixel_precision"],
            "pixel_recall": item["pixel_recall"],
        }
        for item in thresholds
    ]
    operating_modes = {}
    for mode, point in operating_points.items():
        if point is None:
            operating_modes[mode] = {
                "available": False,
                "reason": (
                    "No validation threshold met both "
                    f"pixel precision >= {args.minimum_precision:.2f} and "
                    f"pixel recall >= {args.minimum_recall:.2f}."
                ),
            }
            continue

        validation_mode = _summarize_images(
            validation_records, point["threshold"]
        )
        test_mode = _summarize_images(test_records, point["threshold"])
        for summary in (validation_mode, test_mode):
            summary["cluster_bootstrap_95_percent_ci"] = _bootstrap_intervals(
                summary, seed_for_ci
            )
            summary.pop("_groups", None)
        operating_modes[mode] = {
            "available": True,
            "threshold": point["threshold"],
            "validation": validation_mode,
            "test_exploratory": test_mode,
        }

    report_path = args.report or checkpoint_path.with_name(
        checkpoint_path.stem + ".evaluation.json"
    )
    report = {
        "report_version": 2,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_names": [root.name for root in dataset_roots],
        "dataset_roots_not_recorded": True,
        "split_method": "folder-level deterministic 80/10/10",
        "split_seed": seed,
        "pair_counts": {
            "train": len(train_pairs),
            "validation": len(validation_pairs),
            "test": len(test_pairs),
            "train_clean": sum(mask is None for _, mask in train_pairs),
            "validation_clean": sum(mask is None for _, mask in validation_pairs),
            "test_clean": sum(mask is None for _, mask in test_pairs),
        },
        "split_source_folders": {
            "train": sorted({image.parent.name for image, _ in train_pairs}),
            "validation": sorted({image.parent.name for image, _ in validation_pairs}),
            "test": sorted({image.parent.name for image, _ in test_pairs}),
        },
        "model": {
            "name": checkpoint.get("model_name"),
            "architecture": "project manipulation U-Net",
            "state_sha256": _model_state_digest(checkpoint["model_state_dict"]),
            "checkpoint_file_sha256": _file_digest(checkpoint_path),
            "training_data_manifests": checkpoint.get(
                "evaluation_summary", {}
            ).get("dataset_manifests"),
            "device": device_name,
            "inference": "full-resolution overlapping tiles using application inference helper",
        },
        "threshold_selection": {
            "method": "Validation-only mode selection; see operating_modes for guardrails.",
            "calibrated_threshold": calibrated_threshold,
            "operating_mode_minimum_precision": args.minimum_precision,
            "operating_mode_minimum_recall": args.minimum_recall,
            "validation_manifest_sha256": validation_manifest,
            "curve": calibration_curve,
        },
        "operating_modes": operating_modes,
        "validation": validation_summary,
        "internal_test_at_default_threshold": test_at_default,
        "internal_test_at_balanced_threshold": test_at_calibrated,
        "test_manifest_sha256": test_manifest,
        "test_split_status": (
            "Exploratory only: this split has been reused to compare project "
            "training variants and is not an independent final test."
        ),
        "test_split_independent_external": False,
        "limitations": [
            "This is an internal evaluation on one dataset, not independent external validation.",
            "The internal test split has been reused for model iteration and cannot support an unbiased final performance claim.",
            "Operating-mode guardrails are minimum diagnostic targets, not forensic standards.",
            "The calibrated threshold is an operating point for review, not a forensic decision threshold.",
            "Masks describe dataset annotations and do not establish the history or intent of an image.",
            "No model output establishes authenticity or manipulation by itself.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Validation-calibrated threshold: {calibrated_threshold:.2f}")
    print(json.dumps({
        "test_default_threshold": test_at_default,
        "test_calibrated_threshold": test_at_calibrated,
        "report": str(report_path),
    }, indent=2))


if __name__ == "__main__":
    main()
