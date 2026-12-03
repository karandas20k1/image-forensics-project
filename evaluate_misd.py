"""Evaluate the fixed manipulation checkpoint on the independent MISD archive."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path, PurePosixPath

import cv2
import numpy as np
import torch
from PIL import Image, ImageOps

from app.services.manipulation_ml import _predict_tiled
from app.services.manipulation_unet import build_model
from evaluate_manipulation import (
    THRESHOLDS,
    _bootstrap_intervals,
    _counts,
    _file_digest,
    _image_histograms,
    _model_state_digest,
    _summarize_images,
)
from train_manipulation import select_device


MISD_RECORD_URL = "https://zenodo.org/records/5525829"
MISD_DOI = "10.5281/zenodo.5525829"
MISD_LICENSE = "CC BY 4.0 (as stated by the Zenodo record)"
MISD_ARCHIVE_MD5 = "6dfe4404e6e147babf3877ae43bf885a"
MAX_ALIGNMENT_MAE = 5.0
SOURCE_TOKEN = re.compile(
    r"(?P<category>ani|arc|art|cha|ind|nat|pla|sec|txt)_?0*(?P<index>\d+)",
    re.IGNORECASE,
)


class DisjointSet:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        self.parent.setdefault(item, item)
        if self.parent[item] != item:
            self.parent[item] = self.find(self.parent[item])
        return self.parent[item]

    def union(self, first: str, second: str) -> None:
        first_root = self.find(first)
        second_root = self.find(second)
        if first_root != second_root:
            self.parent[second_root] = first_root


def _source_ids(filename: str) -> list[str]:
    return [
        f"{match.group('category').casefold()}:{int(match.group('index'))}"
        for match in SOURCE_TOKEN.finditer(filename)
    ]


def _read_rgb(data: bytes) -> np.ndarray:
    with Image.open(BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    return np.asarray(image, dtype=np.uint8)


def _read_mask(data: bytes) -> np.ndarray:
    with Image.open(BytesIO(data)) as source:
        mask = ImageOps.exif_transpose(source).convert("L")
    return np.asarray(mask, dtype=np.uint8) >= 128


def _index_archive(archive: zipfile.ZipFile) -> dict:
    names = archive.namelist()
    unsafe = [
        name
        for name in names
        if (
            PurePosixPath(name).is_absolute()
            or "\\" in name
            or ".." in PurePosixPath(name).parts
            or name.split("/", 1)[0].endswith(":")
        )
    ]
    if unsafe:
        raise ValueError(f"Archive contains unsafe paths: {unsafe[:3]}")

    authentic = sorted(
        name
        for name in names
        if name.startswith("Dataset/Au/")
        and name.lower().endswith((".jpg", ".jpeg", ".png"))
    )
    spliced = sorted(
        name
        for name in names
        if name.startswith("Dataset/Sp/")
        and name.lower().endswith((".jpg", ".jpeg", ".png"))
    )
    gt_image_groups: dict[str, list[str]] = {}
    masks_by_group: dict[str, list[str]] = {}
    for name in names:
        if not name.startswith("Dataset/Ground Truth Masks/"):
            continue
        if name.endswith("/") or ".ipynb_checkpoints" in name:
            continue
        if "/images/" in name and name.lower().endswith(".png"):
            group = name.split("/images/", 1)[0]
            gt_image_groups.setdefault(PurePosixPath(name).stem, []).append(group)
        elif "/masks/" in name and name.lower().endswith(".png"):
            group = name.split("/masks/", 1)[0]
            masks_by_group.setdefault(group, []).append(name)

    duplicate_gt_names = {
        stem: groups for stem, groups in gt_image_groups.items() if len(groups) > 1
    }
    if duplicate_gt_names:
        raise ValueError(
            f"Archive has ambiguous ground-truth image names: {list(duplicate_gt_names)[:3]}"
        )
    return {
        "authentic": authentic,
        "spliced": spliced,
        "gt_image_groups": {
            stem: groups[0] for stem, groups in gt_image_groups.items()
        },
        "masks_by_group": masks_by_group,
    }


def _make_records(
    archive: zipfile.ZipFile,
    index: dict,
    model,
    device,
    patch_size: int,
    batch_size: int,
) -> tuple[list[dict], dict]:
    dsu = DisjointSet()
    item_sources: dict[str, list[str]] = {}
    for name in index["authentic"] + index["spliced"]:
        stem = PurePosixPath(name).stem
        ids = _source_ids(stem)
        if not ids:
            ids = [f"file:{stem.casefold()}"]
        item_sources[name] = ids
        for source_id in ids[1:]:
            dsu.union(ids[0], source_id)

    records = []
    summary = Counter()
    manifest = hashlib.sha256()
    model.eval()
    entries = [
        (name, False, None)
        for name in index["authentic"]
    ]
    missing_mask = []
    for name in index["spliced"]:
        stem = PurePosixPath(name).stem
        group = index["gt_image_groups"].get(stem)
        mask_paths = index["masks_by_group"].get(group, []) if group else []
        if not group or not mask_paths:
            missing_mask.append(name)
            continue
        entries.append((name, True, (group, mask_paths)))

    for name, is_tampered, mask_info in entries:
        image_bytes = archive.read(name)
        image = _read_rgb(image_bytes)
        height, width = image.shape[:2]
        if is_tampered:
            group, mask_paths = mask_info
            gt_image_bytes = archive.read(
                f"{group}/images/{PurePosixPath(name).stem}.png"
            )
            gt_image = _read_rgb(gt_image_bytes)
            aligned_gt = cv2.resize(
                gt_image,
                (width, height),
                interpolation=cv2.INTER_AREA,
            )
            alignment_mae = float(
                np.abs(image.astype(np.float32) - aligned_gt.astype(np.float32)).mean()
            )
            if alignment_mae > MAX_ALIGNMENT_MAE:
                raise ValueError(
                    f"MISD mask reference does not align with {name} "
                    f"(resized image mean absolute difference {alignment_mae:.3f})"
                )

            union_mask = None
            for mask_path in mask_paths:
                component_mask = _read_mask(archive.read(mask_path))
                if component_mask.shape != gt_image.shape[:2]:
                    raise ValueError(
                        f"Ground-truth mask dimensions do not match {group}"
                    )
                if union_mask is None:
                    union_mask = component_mask.copy()
                else:
                    union_mask |= component_mask
            if union_mask is None:
                raise ValueError(f"No usable masks found for {name}")
            mask = cv2.resize(
                union_mask.astype(np.uint8),
                (width, height),
                interpolation=cv2.INTER_NEAREST,
            ).astype(bool)
            summary["matched_spliced_images"] += 1
            summary["component_masks"] += len(mask_paths)
            summary["matched_image_alignment_mae_sum"] += alignment_mae
            manifest.update(gt_image_bytes)
            for mask_path in mask_paths:
                manifest.update(mask_path.encode("utf-8"))
                manifest.update(archive.read(mask_path))
        else:
            mask = np.zeros((height, width), dtype=bool)
            summary["authentic_images"] += 1

        with torch.no_grad():
            probabilities = _predict_tiled(
                torch,
                model,
                device,
                image,
                patch_size,
                batch_size=batch_size,
            )
        total, positive = _image_histograms(probabilities, mask)
        ids = item_sources[name]
        group_id = dsu.find(ids[0])
        records.append({
            "folder": group_id,
            "name": PurePosixPath(name).name,
            "is_tampered": is_tampered,
            "total": total,
            "positive": positive,
        })
        manifest.update(name.encode("utf-8"))
        manifest.update(hashlib.sha256(image_bytes).digest())
        summary["evaluated_images"] += 1

    summary["spliced_images_in_archive"] = len(index["spliced"])
    summary["spliced_images_without_exact_mask_pair"] = len(missing_mask)
    summary["missing_mask_examples"] = [
        PurePosixPath(name).name for name in missing_mask[:20]
    ]
    summary["mean_gt_to_spliced_alignment_mae"] = (
        summary["matched_image_alignment_mae_sum"]
        / summary["matched_spliced_images"]
        if summary["matched_spliced_images"]
        else None
    )
    summary.pop("matched_image_alignment_mae_sum", None)
    summary["authentic_images_in_archive"] = len(index["authentic"])
    return records, {
        "dataset_summary": dict(summary),
        "manifest_sha256": manifest.hexdigest(),
    }


def _mode_summary(records: list[dict], threshold: float, seed: int) -> dict:
    result = _summarize_images(records, threshold)
    result["source_cluster_bootstrap_95_percent_ci"] = _bootstrap_intervals(
        result, seed
    )
    result.pop("_groups", None)
    tampered = [item for item in records if item["is_tampered"]]
    authentic = [item for item in records if not item["is_tampered"]]
    tampered_summary = _summarize_images(tampered, threshold)
    authentic_summary = _summarize_images(authentic, threshold)
    result["tampered_pixel_metrics"] = {
        key: tampered_summary[key]
        for key in ("image_count", "pixel_precision", "pixel_recall", "pixel_dice", "macro_image_dice")
    }
    result["authentic_pixel_metrics"] = {
        key: authentic_summary[key]
        for key in (
            "image_count",
            "pixel_specificity",
            "pixel_false_positive_rate",
            "clean_image_false_positive_rate",
        )
    }
    result["image_detection"] = {
        "tampered_image_sensitivity": sum(
            bool(_counts(item["total"], item["positive"], threshold)["predicted_positive"])
            for item in tampered
        ) / len(tampered) if tampered else None,
        "authentic_image_false_alert_rate": sum(
            bool(_counts(item["total"], item["positive"], threshold)["predicted_positive"])
            for item in authentic
        ) / len(authentic) if authentic else None,
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=Path("models/manipulation_unet_imd2020_v3.pth"),
    )
    parser.add_argument("--device", choices=("directml", "cuda", "cpu"), default="cpu")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be at least one")
    if args.threshold is not None and not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1")

    md5 = hashlib.md5()
    with args.archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            md5.update(chunk)
    if md5.hexdigest() != MISD_ARCHIVE_MD5:
        raise ValueError(
            "The archive does not match the Zenodo MISD Dataset.zip checksum. "
            "Download the fixed version linked in the README."
        )

    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    threshold = (
        args.threshold
        if args.threshold is not None
        else float(checkpoint.get("threshold", 0.5))
    )
    device, device_name = select_device(args.device)
    model = build_model(
        base_channels=int(checkpoint.get("base_channels", 16)),
        highpass_scales=checkpoint.get("highpass_scales"),
    ).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    patch_size = int(checkpoint.get("patch_size", checkpoint.get("image_size", 128)))

    with zipfile.ZipFile(args.archive) as archive:
        index = _index_archive(archive)
        records, data_info = _make_records(
            archive,
            index,
            model,
            device,
            patch_size,
            args.batch_size,
        )

    summary = _mode_summary(records, threshold, seed=20261123)
    descriptive_curve = []
    authentic_records = [item for item in records if not item["is_tampered"]]
    for point in THRESHOLDS:
        point_summary = _summarize_images(records, point)
        authentic_alerts = sum(
            _counts(item["total"], item["positive"], point)["predicted_positive"] > 0
            for item in authentic_records
        )
        descriptive_curve.append({
            "threshold": point,
            "pixel_precision": point_summary["pixel_precision"],
            "pixel_recall": point_summary["pixel_recall"],
            "pixel_dice": point_summary["pixel_dice"],
            "authentic_image_false_alert_rate": (
                authentic_alerts / len(authentic_records)
                if authentic_records
                else None
            ),
        })

    report_path = args.report or args.checkpoint.with_name(
        args.checkpoint.stem + ".misd-evaluation.json"
    )
    report = {
        "report_version": 1,
        "evaluation_type": "independent cross-dataset external evaluation",
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "name": "Multiple Image Splicing Dataset (MISD)",
            "doi": MISD_DOI,
            "record_url": MISD_RECORD_URL,
            "license": MISD_LICENSE,
            "archive_md5": md5.hexdigest(),
            "archive_sha256": _file_digest(args.archive),
            **data_info,
        },
        "model": {
            "name": checkpoint.get("model_name"),
            "architecture": "project manipulation U-Net",
            "state_sha256": _model_state_digest(checkpoint["model_state_dict"]),
            "checkpoint_sha256": _file_digest(args.checkpoint),
            "threshold": threshold,
            "threshold_source": (
                "explicit command-line value"
                if args.threshold is not None
                else "fixed checkpoint default; not calibrated on MISD"
            ),
            "device": device_name,
            "inference": "full-resolution overlapping tiles using application inference helper",
        },
        "metrics_at_fixed_threshold": summary,
        "threshold_curve_descriptive_only": {
            "used_to_select_or_tune_threshold": False,
            "points": descriptive_curve,
        },
        "limitations": [
            "MISD is one external synthetic multi-splicing benchmark; it does not represent every manipulation type or real-world distribution.",
            "Only spliced files with exact stem-matched, dimension-validated masks are scored; unmatched spliced files are listed in the dataset summary.",
            "The archive provides separate masks per inserted component; masks were unioned and resized with nearest-neighbor interpolation after checking that the paired reference image matches the spliced image geometry.",
            "Bootstrap clusters are linked using source IDs parsed from filenames; this may not recover every dependency among images.",
            "A single benchmark cannot establish operational or forensic reliability; additional independently sourced datasets and expert-reviewed cases are required.",
            "Mask overlap is not proof of manipulation history, intent, or authenticity.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(report_path),
        "evaluated": data_info["dataset_summary"],
        "fixed_threshold": threshold,
        "pixel_precision": summary["pixel_precision"],
        "pixel_recall": summary["pixel_recall"],
        "pixel_dice": summary["pixel_dice"],
        "authentic_image_false_alert_rate": summary["image_detection"]["authentic_image_false_alert_rate"],
    }, indent=2))


if __name__ == "__main__":
    main()
