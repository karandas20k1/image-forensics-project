"""Transparent visual outlier ranking for one uploaded image collection."""

from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageOps


class AnomalyAnalysisError(ValueError):
    """Raised when collection images cannot be ranked."""


def _color_distribution(image_path: Path) -> np.ndarray:
    try:
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((256, 256), Image.Resampling.LANCZOS)
            rgb = np.asarray(image, dtype=np.uint8)
    except (OSError, Image.DecompressionBombError) as error:
        raise AnomalyAnalysisError(
            f"Could not read a stored image for visual ranking: {image_path.name}."
        ) from error

    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue_saturation = cv2.calcHist(
        [hsv], [0, 1], None, [12, 8], [0, 180, 0, 256]
    ).astype(np.float32)
    value = cv2.calcHist([hsv], [2], None, [8], [0, 256]).astype(np.float32)

    hue_saturation = cv2.normalize(
        hue_saturation, None, alpha=0.7, norm_type=cv2.NORM_L1
    )
    value = cv2.normalize(value, None, alpha=0.3, norm_type=cv2.NORM_L1)
    return np.concatenate((hue_saturation.reshape(-1), value.reshape(-1))).astype(
        np.float32
    )


def rank_collection_outliers(images: list[Sequence], originals_dir: Path) -> list[dict]:
    """Rank images by mean HSV-histogram distance from all session peers."""
    features = [
        _color_distribution(originals_dir / image[2])
        for image in images
    ]
    results = []

    for index, image in enumerate(images):
        distances = [
            cv2.compareHist(
                features[index].reshape(-1, 1),
                features[other_index].reshape(-1, 1),
                cv2.HISTCMP_BHATTACHARYYA,
            )
            for other_index in range(len(images))
            if other_index != index
        ]
        score = float(np.mean(distances))
        results.append({
            "image_id": image[0],
            "original_name": image[1],
            "outlier_score": score,
        })

    results.sort(key=lambda item: (-item["outlier_score"], item["original_name"].casefold()))
    for rank, result in enumerate(results, start=1):
        result["rank"] = rank
    return results
