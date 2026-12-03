"""Pixel comparison and conservative feature alignment for uploaded images."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageOps


PIXEL_DIFFERENCE_THRESHOLD = 20
FEATURE_MAX_DIMENSION = 1600
MIN_GOOD_MATCHES = 12
MIN_INLIER_RATIO = 0.25
MIN_OVERLAP_RATIO = 0.20
MAX_REVIEW_REGIONS = 10


class ImageComparisonError(ValueError):
    """Raised when an image pair cannot be compared reliably."""


def _find_change_regions(
    changed_mask: np.ndarray,
    valid_mask: np.ndarray,
) -> tuple[int, list[dict]]:
    """Group nearby changed pixels into approximate areas for human review."""
    height, width = changed_mask.shape
    valid_pixels = max(1, int(valid_mask.sum()))
    mask = changed_mask.astype(np.uint8)
    # Close tiny gaps so a cluster of nearby changed pixels is easier to review.
    grouping_mask = cv2.morphologyEx(
        mask,
        cv2.MORPH_CLOSE,
        np.ones((5, 5), dtype=np.uint8),
    )
    component_count, _, stats, _ = cv2.connectedComponentsWithStats(
        grouping_mask,
        connectivity=8,
    )
    minimum_region_pixels = max(25, round(valid_pixels * 0.0001))
    regions = []

    for component_index in range(1, component_count):
        x, y, box_width, box_height, grouped_area = map(
            int, stats[component_index]
        )
        if grouped_area < minimum_region_pixels:
            continue

        changed_in_box = int(changed_mask[y:y + box_height, x:x + box_width].sum())
        regions.append({
            "left_percent": round(x / width * 100, 1),
            "top_percent": round(y / height * 100, 1),
            "width_percent": round(box_width / width * 100, 1),
            "height_percent": round(box_height / height * 100, 1),
            "changed_pixel_percent": round(changed_in_box / valid_pixels * 100, 3),
        })

    regions.sort(
        key=lambda region: (
            -region["changed_pixel_percent"],
            region["top_percent"],
            region["left_percent"],
        )
    )
    return len(regions), regions[:MAX_REVIEW_REGIONS]


def _resize_for_features(image: np.ndarray) -> tuple[np.ndarray, float, float]:
    height, width = image.shape[:2]
    scale = min(1.0, FEATURE_MAX_DIMENSION / max(width, height))
    resized_width = max(1, round(width * scale))
    resized_height = max(1, round(height * scale))
    resized = cv2.resize(
        image,
        (resized_width, resized_height),
        interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR,
    )
    return resized, resized_width / width, resized_height / height


def _align_to_reference(
    reference: np.ndarray,
    compared: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """Align a related image to the reference using ORB features and RANSAC."""
    reference_small, ref_scale_x, ref_scale_y = _resize_for_features(reference)
    compared_small, cmp_scale_x, cmp_scale_y = _resize_for_features(compared)
    reference_gray = cv2.cvtColor(reference_small, cv2.COLOR_RGB2GRAY)
    compared_gray = cv2.cvtColor(compared_small, cv2.COLOR_RGB2GRAY)

    detector = cv2.ORB_create(nfeatures=5000)
    ref_keypoints, ref_descriptors = detector.detectAndCompute(reference_gray, None)
    cmp_keypoints, cmp_descriptors = detector.detectAndCompute(compared_gray, None)
    if ref_descriptors is None or cmp_descriptors is None:
        raise ImageComparisonError(
            "Automatic alignment could not find enough visual features. "
            "These images may show different content; compare a related image pair."
        )

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    candidate_matches = matcher.knnMatch(cmp_descriptors, ref_descriptors, k=2)
    good_matches = [
        first
        for pair in candidate_matches
        if len(pair) == 2
        for first, second in [pair]
        if first.distance < 0.75 * second.distance
    ]
    if len(good_matches) < MIN_GOOD_MATCHES:
        raise ImageComparisonError(
            "Automatic alignment found too few matching visual features. "
            "The images may show different content or need a clearer shared view."
        )

    source_points = np.float32(
        [cmp_keypoints[match.queryIdx].pt for match in good_matches]
    ).reshape(-1, 1, 2)
    destination_points = np.float32(
        [ref_keypoints[match.trainIdx].pt for match in good_matches]
    ).reshape(-1, 1, 2)
    small_homography, inlier_mask = cv2.findHomography(
        source_points,
        destination_points,
        cv2.RANSAC,
        5.0,
    )
    inliers = int(inlier_mask.sum()) if inlier_mask is not None else 0
    inlier_ratio = inliers / len(good_matches)
    if (
        small_homography is None
        or inliers < MIN_GOOD_MATCHES
        or inlier_ratio < MIN_INLIER_RATIO
    ):
        raise ImageComparisonError(
            "The images did not produce a stable alignment. Check that they "
            "show the same scene or object before comparing them."
        )

    # Convert the transform from the reduced feature images back to the full
    # displayed image coordinates.
    ref_scale = np.diag([ref_scale_x, ref_scale_y, 1.0])
    cmp_scale = np.diag([cmp_scale_x, cmp_scale_y, 1.0])
    homography = np.linalg.inv(ref_scale) @ small_homography @ cmp_scale
    if not np.isfinite(homography).all():
        raise ImageComparisonError("The alignment transform was not valid.")

    ref_height, ref_width = reference.shape[:2]
    cmp_height, cmp_width = compared.shape[:2]
    aligned = cv2.warpPerspective(
        compared,
        homography,
        (ref_width, ref_height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0),
    )
    source_validity = np.full((cmp_height, cmp_width), 255, dtype=np.uint8)
    aligned_validity = cv2.warpPerspective(
        source_validity,
        homography,
        (ref_width, ref_height),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    valid_pixels = int(cv2.countNonZero(aligned_validity))
    overlap_ratio = valid_pixels / min(ref_width * ref_height, cmp_width * cmp_height)
    if overlap_ratio < MIN_OVERLAP_RATIO:
        raise ImageComparisonError(
            "The aligned images share too little overlapping area to compare "
            "reliably. Use images with a larger common view."
        )

    return aligned, aligned_validity > 0, {
        "alignment_method": "ORB feature alignment with RANSAC",
        "alignment_matches": len(good_matches),
        "alignment_inliers": inliers,
        "overlap_percent": valid_pixels / (ref_width * ref_height) * 100,
    }


def create_comparison(
    reference_path: Path,
    comparison_path: Path,
    comparison_id: str,
    output_dir: Path,
) -> dict:
    """Create a difference map and overlay, aligning only when dimensions differ."""
    try:
        with Image.open(reference_path) as source:
            reference_image = ImageOps.exif_transpose(source).convert("RGB")
        with Image.open(comparison_path) as source:
            comparison_image = ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, Image.DecompressionBombError) as error:
        raise ImageComparisonError(
            "A stored image could not be opened for comparison."
        ) from error

    reference = np.asarray(reference_image, dtype=np.uint8)
    compared = np.asarray(comparison_image, dtype=np.uint8)
    height, width = reference.shape[:2]

    if reference.shape[:2] == compared.shape[:2]:
        aligned = compared
        valid_mask = np.ones((height, width), dtype=bool)
        alignment_details = {
            "alignment_method": "Direct comparison (matching dimensions)",
            "alignment_matches": None,
            "alignment_inliers": None,
            "overlap_percent": 100.0,
        }
    else:
        aligned, valid_mask, alignment_details = _align_to_reference(
            reference,
            compared,
        )

    channel_difference = np.max(
        cv2.absdiff(reference, aligned),
        axis=2,
    )
    threshold_mask = (channel_difference >= PIXEL_DIFFERENCE_THRESHOLD) & valid_mask
    any_difference_mask = (channel_difference > 0) & valid_mask
    total_pixels = int(valid_mask.sum())
    if total_pixels == 0:
        raise ImageComparisonError("The images have no overlapping pixels to compare.")

    changed_pixels = int(threshold_mask.sum())
    any_changed_pixels = int(any_difference_mask.sum())
    change_region_count, change_regions = _find_change_regions(
        threshold_mask,
        valid_mask,
    )
    difference_rgb = cv2.absdiff(reference, aligned)
    difference_rgb[~valid_mask] = 0
    visible_difference = ImageEnhance.Brightness(
        Image.fromarray(difference_rgb, mode="RGB")
    ).enhance(4)

    aligned_for_overlay = aligned.copy()
    aligned_for_overlay[~valid_mask] = 0
    overlay_base = Image.fromarray(aligned_for_overlay, mode="RGB")
    overlay_color = Image.new("RGB", (width, height), (255, 40, 40))
    overlay_alpha = Image.fromarray(
        np.where(threshold_mask, 155, 0).astype(np.uint8),
        mode="L",
    )
    overlay = Image.composite(overlay_color, overlay_base, overlay_alpha)

    output_dir.mkdir(parents=True, exist_ok=True)
    visible_difference.save(output_dir / f"{comparison_id}.png", format="PNG")
    overlay.save(output_dir / f"{comparison_id}_overlay.png", format="PNG")

    return {
        "width": width,
        "height": height,
        "changed_pixels": changed_pixels,
        "total_pixels": total_pixels,
        "changed_pixel_percent": changed_pixels / total_pixels * 100,
        "any_changed_pixels": any_changed_pixels,
        "any_change_percent": any_changed_pixels / total_pixels * 100,
        "change_region_count": change_region_count,
        "change_regions": change_regions,
        "threshold": PIXEL_DIFFERENCE_THRESHOLD,
        **alignment_details,
    }
