"""Prepare the licensed MISD archive as source-grouped development data."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import cv2
import numpy as np
from PIL import Image

from evaluate_misd import (
    MAX_ALIGNMENT_MAE,
    MISD_ARCHIVE_MD5,
    MISD_DOI,
    MISD_LICENSE,
    DisjointSet,
    _index_archive,
    _read_mask,
    _read_rgb,
    _source_ids,
)


def _file_digest(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_groups(index: dict) -> dict[str, str]:
    names = index["authentic"] + index["spliced"]
    disjoint_set = DisjointSet()
    sources_by_name = {}
    members_by_root: dict[str, set[str]] = {}

    for name in names:
        stem = PurePosixPath(name).stem
        source_ids = _source_ids(stem) or [f"file:{stem.casefold()}"]
        sources_by_name[name] = source_ids
        for source_id in source_ids[1:]:
            disjoint_set.union(source_ids[0], source_id)

    for source_ids in sources_by_name.values():
        root = disjoint_set.find(source_ids[0])
        members_by_root.setdefault(root, set()).update(source_ids)

    group_by_root = {}
    for root, source_ids in members_by_root.items():
        canonical_ids = "\n".join(sorted(source_ids)).encode("utf-8")
        group_by_root[root] = (
            "misd_" + hashlib.sha256(canonical_ids).hexdigest()[:16]
        )

    return {
        name: group_by_root[disjoint_set.find(source_ids[0])]
        for name, source_ids in sources_by_name.items()
    }


def prepare_misd_training_data(
    archive_path: Path,
    output_dir: Path,
    expected_md5: str = MISD_ARCHIVE_MD5,
) -> dict:
    archive_path = archive_path.resolve()
    output_dir = output_dir.resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(f"MISD archive does not exist: {archive_path}")
    if output_dir.exists():
        raise FileExistsError(
            f"Output directory already exists; choose a new path: {output_dir}"
        )

    archive_md5 = _file_digest(archive_path, "md5")
    if archive_md5 != expected_md5:
        raise ValueError(
            "The archive does not match the published MISD checksum; "
            "no training data was prepared."
        )

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        "authentic_images": 0,
        "matched_spliced_images": 0,
        "spliced_images_without_exact_mask_pair": [],
        "component_masks": 0,
        "mean_gt_to_spliced_alignment_mae": None,
    }
    alignment_errors = []

    with tempfile.TemporaryDirectory(
        prefix=f".{output_dir.name}-",
        dir=output_dir.parent,
    ) as temporary_directory:
        staging_dir = Path(temporary_directory) / "dataset"
        staging_dir.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            index = _index_archive(archive)
            group_by_name = _source_groups(index)

            for name in index["authentic"]:
                image_bytes = archive.read(name)
                _read_rgb(image_bytes)
                original_name = PurePosixPath(name).name
                image_path = (
                    staging_dir
                    / group_by_name[name]
                    / f"{PurePosixPath(original_name).stem}_orig"
                    f"{PurePosixPath(original_name).suffix.lower()}"
                )
                image_path.parent.mkdir(parents=True, exist_ok=True)
                if image_path.exists():
                    raise ValueError(
                        f"Duplicate output filename while preparing {name}."
                    )
                image_path.write_bytes(image_bytes)
                summary["authentic_images"] += 1

            for name in index["spliced"]:
                stem = PurePosixPath(name).stem
                group = index["gt_image_groups"].get(stem)
                mask_paths = index["masks_by_group"].get(group, []) if group else []
                if not group or not mask_paths:
                    summary["spliced_images_without_exact_mask_pair"].append(
                        PurePosixPath(name).name
                    )
                    continue

                image_bytes = archive.read(name)
                image = _read_rgb(image_bytes)
                height, width = image.shape[:2]
                gt_image_bytes = archive.read(
                    f"{group}/images/{stem}.png"
                )
                gt_image = _read_rgb(gt_image_bytes)
                aligned_gt = cv2.resize(
                    gt_image,
                    (width, height),
                    interpolation=cv2.INTER_AREA,
                )
                alignment_mae = float(
                    np.abs(
                        image.astype(np.float32) - aligned_gt.astype(np.float32)
                    ).mean()
                )
                if alignment_mae > MAX_ALIGNMENT_MAE:
                    raise ValueError(
                        f"Ground-truth reference does not align with {name} "
                        f"(mean absolute difference {alignment_mae:.3f})."
                    )

                union_mask = None
                for mask_path in mask_paths:
                    component_mask = _read_mask(archive.read(mask_path))
                    if component_mask.shape != gt_image.shape[:2]:
                        raise ValueError(
                            f"Ground-truth mask dimensions do not match {group}."
                        )
                    if union_mask is None:
                        union_mask = component_mask.copy()
                    else:
                        union_mask |= component_mask
                if union_mask is None:
                    raise ValueError(f"No usable masks found for {name}.")

                resized_mask = cv2.resize(
                    union_mask.astype(np.uint8),
                    (width, height),
                    interpolation=cv2.INTER_NEAREST,
                )
                image_name = PurePosixPath(name).name
                image_path = staging_dir / group_by_name[name] / image_name
                mask_path = image_path.with_name(f"{stem}_mask.png")
                image_path.parent.mkdir(parents=True, exist_ok=True)
                if image_path.exists() or mask_path.exists():
                    raise ValueError(
                        f"Duplicate output filename while preparing {name}."
                    )
                image_path.write_bytes(image_bytes)
                Image.fromarray(resized_mask * 255, mode="L").save(mask_path)
                summary["matched_spliced_images"] += 1
                summary["component_masks"] += len(mask_paths)
                alignment_errors.append(alignment_mae)

        if not summary["matched_spliced_images"]:
            raise ValueError("No exact mask-matched spliced images were prepared.")

        summary["mean_gt_to_spliced_alignment_mae"] = float(
            np.mean(alignment_errors)
        )
        manifest = {
            "dataset": "Multiple Image Splicing Dataset (MISD)",
            "doi": MISD_DOI,
            "license": MISD_LICENSE,
            "source_archive_md5": archive_md5,
            "source_archive_sha256": _file_digest(archive_path, "sha256"),
            "source_grouping": (
                "Connected components of source IDs parsed from all archive "
                "authentic and spliced filenames, including unmatched splices."
            ),
            "unmatched_splices_excluded": True,
            "summary": summary,
        }
        (staging_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )
        (staging_dir / "DATASET_ATTRIBUTION.txt").write_text(
            "Multiple Image Splicing Dataset (MISD)\n"
            "Creator: Kalyani Dhananjay Kadam\n"
            f"Source: https://doi.org/{MISD_DOI}\n"
            f"License: {MISD_LICENSE}\n"
            "This is a local development-data preparation. Do not redistribute "
            "the images without confirming the dataset terms.\n",
            encoding="utf-8",
        )
        staging_dir.replace(output_dir)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = prepare_misd_training_data(args.archive, args.output)
    print(json.dumps({
        "output": str(args.output.resolve()),
        "summary": summary,
    }, indent=2))


if __name__ == "__main__":
    main()
