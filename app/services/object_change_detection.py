"""Compare common detected objects between aligned image pairs."""

from functools import lru_cache
import logging
from pathlib import Path
from urllib.parse import urlparse

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.services.image_comparison import ImageComparisonError, _align_to_reference


PROJECT_DIR = Path(__file__).resolve().parents[2]
DETECTION_SCORE_THRESHOLD = 0.55
MIN_VALID_BOX_FRACTION = 0.75
MAX_FINDINGS = 8
LOGGER = logging.getLogger(__name__)


class ObjectDetectorUnavailable(RuntimeError):
    """Raised when the pretrained common-object detector cannot be loaded."""


@lru_cache(maxsize=1)
def _load_detector():
    """Load cached COCO weights without initiating a network download."""
    try:
        import torch
        from torchvision.models.detection import (
            FasterRCNN_MobileNet_V3_Large_320_FPN_Weights,
            fasterrcnn_mobilenet_v3_large_320_fpn,
        )
    except (ImportError, RuntimeError) as error:
        raise ObjectDetectorUnavailable(
            "The object detection dependencies are unavailable."
        ) from error

    weights = FasterRCNN_MobileNet_V3_Large_320_FPN_Weights.DEFAULT
    checkpoint_name = Path(urlparse(weights.url).path).name
    checkpoint_path = Path(torch.hub.get_dir()) / "checkpoints" / checkpoint_name
    if not checkpoint_path.is_file():
        raise ObjectDetectorUnavailable(
            "The common-object detector is not installed on this computer. Other comparison results are still available."
        )

    model = fasterrcnn_mobilenet_v3_large_320_fpn(weights=weights)
    model.eval().to(torch.device("cpu"))
    return torch, model, weights.meta["categories"]


def _valid_fraction(box: np.ndarray, valid: np.ndarray) -> float:
    height, width = valid.shape
    left, top, right, bottom = box.astype(int)
    left, right = max(0, left), min(width, right)
    top, bottom = max(0, top), min(height, bottom)
    if right <= left or bottom <= top:
        return 0.0
    return float(valid[top:bottom, left:right].mean())


def _detect(
    torch,
    model,
    categories: list[str],
    image: np.ndarray,
    valid: np.ndarray | None = None,
) -> list[dict]:
    tensor = torch.from_numpy(image.transpose(2, 0, 1).copy()).float().div_(255.0)
    with torch.inference_mode():
        detections = model([tensor])[0]

    height, width = image.shape[:2]
    results = []
    for box, label, score in zip(
        detections["boxes"],
        detections["labels"],
        detections["scores"],
    ):
        confidence = float(score.item())
        if confidence < DETECTION_SCORE_THRESHOLD:
            continue
        coordinates = box.cpu().numpy().astype(np.float32)
        if valid is not None and _valid_fraction(coordinates, valid) < MIN_VALID_BOX_FRACTION:
            continue
        class_id = int(label.item())
        if class_id >= len(categories):
            continue
        results.append({
            "class_id": class_id,
            "name": str(categories[class_id]),
            "confidence": confidence,
            "box": coordinates,
        })
    return results


def _box_iou(first: np.ndarray, second: np.ndarray) -> float:
    left = max(float(first[0]), float(second[0]))
    top = max(float(first[1]), float(second[1]))
    right = min(float(first[2]), float(second[2]))
    bottom = min(float(first[3]), float(second[3]))
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    first_area = max(0.0, float(first[2] - first[0])) * max(0.0, float(first[3] - first[1]))
    second_area = max(0.0, float(second[2] - second[0])) * max(0.0, float(second[3] - second[1]))
    return intersection / max(1.0, first_area + second_area - intersection)


def _match_objects(
    reference_objects: list[dict],
    compared_objects: list[dict],
    width: int,
    height: int,
) -> tuple[set[int], set[int]]:
    candidates = []
    diagonal = max(1.0, float(np.hypot(width, height)))
    for reference_index, reference_object in enumerate(reference_objects):
        for compared_index, compared_object in enumerate(compared_objects):
            if reference_object["class_id"] != compared_object["class_id"]:
                continue
            first = reference_object["box"]
            second = compared_object["box"]
            overlap = _box_iou(first, second)
            first_center = ((first[0] + first[2]) / 2, (first[1] + first[3]) / 2)
            second_center = ((second[0] + second[2]) / 2, (second[1] + second[3]) / 2)
            distance = float(np.hypot(
                first_center[0] - second_center[0],
                first_center[1] - second_center[1],
            )) / diagonal
            if overlap >= 0.12 or distance <= 0.035:
                candidates.append(
                    (overlap - distance * 0.25, reference_index, compared_index)
                )

    candidates.sort(reverse=True)
    matched_reference: set[int] = set()
    matched_compared: set[int] = set()
    for _, reference_index, compared_index in candidates:
        if reference_index not in matched_reference and compared_index not in matched_compared:
            matched_reference.add(reference_index)
            matched_compared.add(compared_index)
    return matched_reference, matched_compared


def _finding(
    detection: dict,
    kind: str,
    image_side: str,
    width: int,
    height: int,
) -> dict:
    left, top, right, bottom = detection["box"]
    return {
        "kind": kind,
        "object": detection["name"],
        "image_side": image_side,
        "left_percent": round(float(left) / max(1, width) * 100, 1),
        "top_percent": round(float(top) / max(1, height) * 100, 1),
        "confidence": round(float(detection["confidence"]), 3),
    }


def analyze_object_changes(reference_path: Path, compared_path: Path) -> dict:
    """Flag common object detections found in only one aligned image."""
    try:
        with Image.open(reference_path) as source:
            reference = np.asarray(
                ImageOps.exif_transpose(source).convert("RGB"),
                dtype=np.uint8,
            )
        with Image.open(compared_path) as source:
            compared = np.asarray(
                ImageOps.exif_transpose(source).convert("RGB"),
                dtype=np.uint8,
            )
    except (OSError, Image.DecompressionBombError) as error:
        LOGGER.warning("Could not open images for object comparison: %s", error)
        return {
            "status": "unavailable",
            "findings": [],
            "message": "The object check could not open both images.",
        }

    try:
        aligned, valid, _ = _align_to_reference(reference, compared)
    except (ImageComparisonError, cv2.error, np.linalg.LinAlgError) as error:
        LOGGER.info("Object comparison alignment was unavailable: %s", error)
        return {
            "status": "alignment_unavailable",
            "findings": [],
            "message": "The photos could not be lined up well enough to check for object changes.",
        }

    try:
        torch, model, categories = _load_detector()
        reference_objects = _detect(torch, model, categories, reference)
        compared_objects = _detect(torch, model, categories, aligned, valid)
    except ObjectDetectorUnavailable as error:
        LOGGER.info("Object detector is unavailable: %s", error)
        return {
            "status": "unavailable",
            "findings": [],
            "message": str(error),
        }
    except (OSError, RuntimeError, ValueError) as error:
        LOGGER.exception("Object comparison inference failed")
        return {
            "status": "unavailable",
            "findings": [],
            "message": "The common-object check could not finish. Other comparison results are still available.",
        }

    height, width = reference.shape[:2]
    matched_reference, matched_compared = _match_objects(
        reference_objects,
        compared_objects,
        width,
        height,
    )
    findings = [
        _finding(item, "possibly_missing", "reference", width, height)
        for index, item in enumerate(reference_objects)
        if index not in matched_reference
    ]
    findings.extend(
        _finding(item, "possibly_added", "compared", width, height)
        for index, item in enumerate(compared_objects)
        if index not in matched_compared
    )
    findings = findings[:MAX_FINDINGS]
    return {
        "status": "available",
        "model_name": "Faster R-CNN MobileNetV3 trained on COCO",
        "scope": "Common object categories only",
        "findings": findings,
        "message": (
            "The detector saw common objects in only one photo. A change in angle, crop, lighting, or a missed detection can also explain this; check the images yourself."
            if findings
            else "No added or missing common objects were flagged. Small, hidden, unusual, or partly covered objects can be missed."
        ),
    }
