"""Prepare the local image-forensics dataset with source-host-level isolation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from pathlib import Path

from PIL import Image


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_dataset(dataset_root: Path, development_output: Path, test_output: Path) -> dict:
    dataset_root = dataset_root.resolve()
    development_output = development_output.resolve()
    test_output = test_output.resolve()
    metadata_path = dataset_root / "metadata.csv"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Metadata not found: {metadata_path}")
    if development_output.exists():
        raise FileExistsError(f"Output directory already exists: {development_output}")
    if test_output.exists():
        raise FileExistsError(f"Test directory already exists: {test_output}")

    rows = list(csv.DictReader(metadata_path.open("r", newline="", encoding="utf-8-sig")))
    required = {"host", "width", "height", "split", "id", "type", "image", "mask"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("metadata.csv is missing required columns.")

    summary = {
        "dataset_root": str(dataset_root),
        "metadata_sha256": _digest(metadata_path),
        "license": "Not documented in metadata or README; verify before redistribution or deployment",
        "authentic": {"train": 0, "val": 0, "test": 0},
        "copy_move": {"train": 0, "val": 0, "test": 0},
        "splicing": {"train": 0, "val": 0, "test": 0},
        "hosts": {"train": set(), "val": set(), "test": set()},
        "cross_split_hosts": [],
    }

    staging_development = development_output.parent / f".{development_output.name}-staging"
    staging_test = test_output.parent / f".{test_output.name}-staging"
    staging_development.mkdir(parents=True)
    staging_test.mkdir(parents=True)

    try:
        for row in rows:
            split = row["split"].lower()
            if split not in {"train", "val", "test"}:
                raise ValueError(f"Unknown split: {split}")
            output_root = staging_test if split == "test" else staging_development
            host = re.sub(r"[^A-Za-z0-9_.-]+", "_", row["host"].strip())
            host_dir = output_root / f"host_{host}"
            host_dir.mkdir(parents=True, exist_ok=True)
            summary["hosts"][split].add(host_dir.name)

            image_relative = row["image"]
            image_path = dataset_root / image_relative
            if not image_relative or not image_path.is_file():
                raise FileNotFoundError(f"Missing image: {image_relative}")

            pair_id = row["id"]
            image_type = row["type"]
            if image_type not in {"authentic", "copy_move", "splicing"}:
                raise ValueError(f"Unknown image type: {image_type}")

            with Image.open(image_path) as source:
                source.verify()

            if image_type == "authentic":
                output_image = host_dir / f"{pair_id}_orig.png"
                shutil.copy2(image_path, output_image)
            else:
                mask_relative = row["mask"]
                mask_path = dataset_root / mask_relative
                if not mask_relative or not mask_path.is_file():
                    raise FileNotFoundError(f"Missing mask: {mask_relative}")
                with Image.open(image_path) as image, Image.open(mask_path) as mask:
                    if image.size != mask.size:
                        raise ValueError(
                            f"Image/mask dimensions differ for {pair_id}: "
                            f"{image.size} != {mask.size}"
                        )
                output_image = host_dir / f"{pair_id}.png"
                output_mask = host_dir / f"{pair_id}_mask.png"
                shutil.copy2(image_path, output_image)
                shutil.copy2(mask_path, output_mask)

            summary[image_type][split] += 1

        for split in ("train", "val"):
            for host in summary["hosts"][split]:
                if any(
                    host in summary["hosts"][other]
                    for other in ("test",)
                ):
                    summary["cross_split_hosts"].append(host)
        if summary["cross_split_hosts"]:
            raise ValueError(
                "Host leakage detected between development and test partitions."
            )

        def serialize_host_sets() -> dict:
            return {key: sorted(value) for key, value in summary["hosts"].items()}

        manifest = {
            "dataset": "Local Image Forensic Dataset",
            "metadata_sha256": summary["metadata_sha256"],
            "license": summary["license"],
            "source_grouping": "metadata host field",
            "development_split_rule": (
                "train and val retained; train/val source hosts do not enter test"
            ),
            "counts": {
                key: value
                for key, value in summary.items()
                if key in {"authentic", "copy_move", "splicing"}
            },
            "hosts": serialize_host_sets(),
            "warning": (
                "Development-only until provenance and license are verified and "
                "independent external evaluation passes."
            ),
        }
        (staging_development / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )
        staging_development.rename(development_output)
        staging_test.rename(test_output)
    except Exception:
        if staging_development.exists():
            shutil.rmtree(staging_development)
        if staging_test.exists():
            shutil.rmtree(staging_test)
        raise

    summary["hosts"] = serialize_host_sets()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--development-output", type=Path, required=True)
    parser.add_argument("--test-output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(
        prepare_dataset(
            args.dataset,
            args.development_output,
            args.test_output,
        ),
        indent=2,
    ))


if __name__ == "__main__":
    main()
