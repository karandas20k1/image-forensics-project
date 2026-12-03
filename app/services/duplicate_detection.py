"""Group exact copies, likely photo reuses, and images of similar scenes."""


from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


PHASH_COPY_LIMIT = 8
PHASH_SCENE_LIMIT = 16
MAX_FEATURE_IMAGES = 180


class DuplicateDetectionError(ValueError):
    """Raised when a stored image cannot be inspected."""


def _load_gray_image(path: Path) -> np.ndarray:
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            rgb = np.asarray(image)
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise DuplicateDetectionError(
            f"Could not inspect stored image '{path.name}'."
        ) from error
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def _perceptual_hash(gray: np.ndarray) -> int:
    pixels = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low_frequency = cv2.dct(pixels)[:8, :8].reshape(-1)
    median = float(np.median(low_frequency[1:]))
    result = 0
    for bit in low_frequency > median:
        result = (result << 1) | int(bit)
    return result


def image_fingerprint(path: Path) -> str:
    """Return a stable 64-bit visual fingerprint for reference-library metadata."""
    return f"{_perceptual_hash(_load_gray_image(path)):016x}"


def image_visual_signature(path: Path) -> dict:
    """Build the visual data used to screen an image against another image."""
    gray = _load_gray_image(path)
    orb = cv2.ORB_create(nfeatures=1400, scaleFactor=1.2, nlevels=8)
    keypoints, descriptors = orb.detectAndCompute(gray, None)
    return {
        "hash": _perceptual_hash(gray),
        "keypoints": keypoints or [],
        "descriptors": descriptors,
        "width": gray.shape[1],
        "height": gray.shape[0],
    }


def compare_visual_signatures(first: dict, second: dict) -> dict:
    """Return shared-detail alignment measures for two visual signatures."""
    return _feature_match(first, second)


def _coverage(points: np.ndarray, width: int, height: int) -> float:
    if len(points) < 3 or width <= 0 or height <= 0:
        return 0.0
    hull = cv2.convexHull(points.astype(np.float32))
    return min(1.0, float(cv2.contourArea(hull)) / float(width * height))


def _feature_match(first: dict, second: dict) -> dict:
    """Estimate shared image geometry; this is a screening clue, not identity proof."""
    empty = {
        "good_matches": 0,
        "aligned_details": 0,
        "alignment_ratio": 0.0,
        "overlap_first": 0.0,
        "overlap_second": 0.0,
    }
    first_descriptors = first["descriptors"]
    second_descriptors = second["descriptors"]
    if first_descriptors is None or second_descriptors is None:
        return empty

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    try:
        neighbors = matcher.knnMatch(first_descriptors, second_descriptors, k=2)
    except cv2.error:
        return empty
    good = [pair[0] for pair in neighbors if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance]
    if len(good) < 4:
        return {**empty, "good_matches": len(good)}

    first_points = np.float32([first["keypoints"][item.queryIdx].pt for item in good])
    second_points = np.float32([second["keypoints"][item.trainIdx].pt for item in good])
    try:
        _, inlier_mask = cv2.findHomography(first_points, second_points, cv2.RANSAC, 4.0)
    except cv2.error:
        return {**empty, "good_matches": len(good)}
    if inlier_mask is None:
        return {**empty, "good_matches": len(good)}

    inliers = inlier_mask.ravel().astype(bool)
    aligned_count = int(inliers.sum())
    return {
        "good_matches": len(good),
        "aligned_details": aligned_count,
        "alignment_ratio": aligned_count / len(good),
        "overlap_first": _coverage(first_points[inliers], first["width"], first["height"]),
        "overlap_second": _coverage(second_points[inliers], second["width"], second["height"]),
    }


def _pair_reason(match_type: str, hash_distance: int, features: dict) -> str:
    if match_type == "likely_copy":
        if features["aligned_details"] >= 18:
            return (
                "Many distinctive details line up after geometric alignment. One image may be a "
                "resized, cropped, or re-saved copy of the other."
            )
        return (
            "The overall visual fingerprint is very close. These may be resized or re-saved copies; "
            "review them side by side."
        )
    if features["aligned_details"] >= 8:
        return (
            "Some distinctive details overlap, but the match is not strong enough to identify the "
            "same photo. These may show a similar scene or viewpoint."
        )
    return (
        f"The overall appearance is similar (fingerprint difference: {hash_distance} of 64 bits), "
        "but the system could not confirm that these are the same photo."
    )


def find_duplicate_candidates(
    images: list[Sequence], originals_dir: Path
) -> dict:
    """Group exact copies, likely modified copies, and possible similar scenes.

    SHA-256 confirms byte-identical uploads. Perceptual fingerprints find broad
    visual similarity, while ORB feature alignment adds evidence for resized,
    cropped, or re-saved copies and for images sharing a scene. All visual
    categories are review suggestions, not a finding of misuse.
    """
    records = [
        {
            "id": image[0],
            "original_name": image[1],
            "stored_name": image[2],
            "sha256": image[3],
            "image_format": image[4],
            "width": image[5],
            "height": image[6],
            "size_bytes": image[7],
        }
        for image in images
    ]

    signatures = []
    for record in records:
        signatures.append(image_visual_signature(originals_dir / record["stored_name"]))

    matches = []
    feature_checks = 0
    for first_index in range(len(records)):
        for second_index in range(first_index + 1, len(records)):
            first_record = records[first_index]
            second_record = records[second_index]
            if first_record["sha256"] == second_record["sha256"]:
                matches.append({
                    "first_index": first_index,
                    "second_index": second_index,
                    "match_type": "exact",
                    "hash_distance": 0,
                    "features": None,
                })
                continue

            hash_distance = bin(
                signatures[first_index]["hash"] ^ signatures[second_index]["hash"]
            ).count("1")
            features = {
                "good_matches": 0,
                "aligned_details": 0,
                "alignment_ratio": 0.0,
                "overlap_first": 0.0,
                "overlap_second": 0.0,
            }
            # For larger sessions, run the more expensive geometric check only
            # for visually closer candidates; fingerprints still screen all pairs.
            if len(records) <= MAX_FEATURE_IMAGES or hash_distance <= 20:
                features = compare_visual_signatures(
                    signatures[first_index], signatures[second_index]
                )
                feature_checks += 1

            strong_alignment = (
                features["aligned_details"] >= 18
                and features["alignment_ratio"] >= 0.38
                and max(features["overlap_first"], features["overlap_second"]) >= 0.06
            )
            if hash_distance <= PHASH_COPY_LIMIT or strong_alignment:
                match_type = "likely_copy"
            elif (
                hash_distance <= PHASH_SCENE_LIMIT
                or (
                    features["aligned_details"] >= 8
                    and features["alignment_ratio"] >= 0.22
                )
            ):
                match_type = "similar_scene"
            else:
                continue

            matches.append({
                "first_index": first_index,
                "second_index": second_index,
                "match_type": match_type,
                "hash_distance": hash_distance,
                "features": features,
                "reason": _pair_reason(match_type, hash_distance, features),
            })

    groups = []
    match_types = ("exact", "likely_copy", "similar_scene")
    for match_type in match_types:
        typed_matches = [match for match in matches if match["match_type"] == match_type]
        parent = list(range(len(records)))

        def find(index: int) -> int:
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        for match in typed_matches:
            first_root = find(match["first_index"])
            second_root = find(match["second_index"])
            if first_root != second_root:
                parent[second_root] = first_root

        components: dict[int, list[int]] = {}
        for match in typed_matches:
            for index in (match["first_index"], match["second_index"]):
                root = find(index)
                components.setdefault(root, [])
                if index not in components[root]:
                    components[root].append(index)

        for indexes in components.values():
            member_matches = [
                match for match in typed_matches
                if match["first_index"] in indexes and match["second_index"] in indexes
            ]
            pair_results = []
            for item in member_matches:
                features = item["features"] or {}
                pair_results.append({
                    "first_image_id": records[item["first_index"]]["id"],
                    "second_image_id": records[item["second_index"]]["id"],
                    "match_type": item["match_type"],
                    "hash_bits_different": item["hash_distance"],
                    "aligned_details": features.get("aligned_details", 0),
                    "overlap_first": round(features.get("overlap_first", 0.0) * 100),
                    "overlap_second": round(features.get("overlap_second", 0.0) * 100),
                    "reason": item.get("reason", "The uploaded file contents match exactly."),
                })
            groups.append({
                "match_type": match_type,
                "images": [
                    {
                        key: value
                        for key, value in records[index].items()
                        if key not in {"sha256", "stored_name"}
                    }
                    for index in indexes
                ],
                "matched_pairs": pair_results,
            })

    groups.sort(key=lambda group: (
        match_types.index(group["match_type"]),
        [image["original_name"].casefold() for image in group["images"]],
    ))
    return {
        "method": "SHA-256 exact matching, perceptual image fingerprints, and ORB feature alignment",
        "visual_distance_limit": PHASH_SCENE_LIMIT,
        "feature_comparisons": feature_checks,
        "images_checked": len(records),
        "groups": groups,
    }
