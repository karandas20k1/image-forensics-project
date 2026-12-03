"""Server-side verification of a submitted image against private official references."""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

from app.services.duplicate_detection import (
    DuplicateDetectionError,
    compare_visual_signatures,
    image_visual_signature,
)
from app.services.reference_library import download_reference


MAX_FEATURE_CANDIDATES = 12


def _hash_distance(first: int, second: int) -> int:
    return (first ^ second).bit_count()


def _parse_fingerprint(value: object) -> int | None:
    try:
        return int(str(value), 16)
    except (TypeError, ValueError):
        return None


def _aspect_delta(first: dict, second: dict) -> float:
    first_ratio = first["width"] / max(first["height"], 1)
    second_ratio = second["width"] / max(second["height"], 1)
    return abs(math.log(max(first_ratio, 0.001) / max(second_ratio, 0.001)))


def _empty_features() -> dict:
    return {
        "good_matches": 0,
        "aligned_details": 0,
        "alignment_ratio": 0.0,
        "overlap_first": 0.0,
        "overlap_second": 0.0,
    }


def _candidate_result(
    candidate_signature: dict,
    reference_signature: dict,
    hash_distance: int,
    features: dict,
) -> tuple[str, int] | None:
    aligned = features["aligned_details"]
    ratio = features["alignment_ratio"]
    candidate_overlap = features["overlap_first"]
    reference_overlap = features["overlap_second"]
    strong_alignment = aligned >= 18 and ratio >= 0.38
    aspect_delta = _aspect_delta(candidate_signature, reference_signature)

    if strong_alignment and (
        min(candidate_overlap, reference_overlap) < 0.32 or aspect_delta >= 0.10
    ):
        return "cropped", 86 + min(aligned, 14) - min(hash_distance, 10)
    if hash_distance <= 8 or (
        aligned >= 24
        and ratio >= 0.46
        and min(candidate_overlap, reference_overlap) >= 0.22
    ):
        return "saved_differently", 78 + min(aligned, 14) - hash_distance
    if aligned >= 14 and ratio >= 0.30:
        return "altered", 64 + min(aligned, 16) - min(hash_distance, 18)
    if hash_distance <= 16 or (aligned >= 8 and ratio >= 0.22):
        return "similar_scene", 38 + min(aligned, 10) - min(hash_distance, 18)
    return None


def _public_result(category: str, references_checked: int) -> dict:
    messages = {
        "exact": (
            "Official image confirmed",
            "This uploaded file is an exact byte-for-byte match with an image in the institution's private official library.",
            "The official reference image remains private. You can treat this as a confirmed match of the uploaded file.",
            "confirmed",
        ),
        "saved_differently": (
            "Official image found — saved differently",
            "This image strongly matches an official image after normal changes such as resizing, compression, or re-saving.",
            "The file is not an exact copy, so review the submitted version if the source or timing matters.",
            "likely_match",
        ),
        "cropped": (
            "Possible cropped official image",
            "A portion of this upload appears to match an official image in the private library.",
            "It may have been cropped or framed differently. Review the submission in context before making a decision.",
            "review",
        ),
        "altered": (
            "Possible altered official image",
            "Many visual details align with an official image, but the uploaded version also has meaningful visual differences.",
            "This is a review clue, not proof of why the image differs. Compare the source record if a decision is required.",
            "review",
        ),
        "similar_scene": (
            "Similar official scene found",
            "The upload shares some visual details with an official image, but the evidence is not strong enough to confirm it is the same photo.",
            "It could be a separate photo of the same place, event, or subject. Human review is needed.",
            "inconclusive",
        ),
        "no_match": (
            "No official match found",
            "This check did not find an exact or sufficiently strong visual match in the institution's current official image library.",
            "A result of no match does not rule out a heavily edited, very small, or previously unregistered version of an official image.",
            "no_match",
        ),
    }
    title, summary, next_step, outcome = messages[category]
    return {
        "category": category,
        "outcome": outcome,
        "title": title,
        "summary": summary,
        "next_step": next_step,
        "references_checked": references_checked,
        "private_library": True,
    }


def verify_against_official_library(candidate_path: Path, references: list[dict]) -> dict:
    """Compare one local image with private cloud references without returning any reference data."""
    if not references:
        return _public_result("no_match", 0)

    candidate_signature = image_visual_signature(candidate_path)
    candidate_hash = candidate_signature["hash"]
    exact_reference = next(
        (reference for reference in references if reference.get("sha256") == _sha256(candidate_path)),
        None,
    )
    if exact_reference is not None:
        return _public_result("exact", len(references))

    ranked_references = []
    for reference in references:
        fingerprint = _parse_fingerprint(reference.get("perceptual_hash"))
        if fingerprint is None:
            continue
        ranked_references.append((_hash_distance(candidate_hash, fingerprint), reference))
    ranked_references.sort(key=lambda item: item[0])

    best: tuple[int, str, dict] | None = None
    with tempfile.TemporaryDirectory(prefix="official-verification-") as temporary_directory:
        temp_dir = Path(temporary_directory)
        for index, (hash_distance, reference) in enumerate(ranked_references[:MAX_FEATURE_CANDIDATES]):
            storage_path = reference.get("storage_path")
            if not isinstance(storage_path, str):
                continue
            reference_path = temp_dir / f"reference-{index}.image"
            reference_path.write_bytes(download_reference(storage_path))
            try:
                reference_signature = image_visual_signature(reference_path)
            except DuplicateDetectionError:
                continue
            features = compare_visual_signatures(candidate_signature, reference_signature)
            classification = _candidate_result(
                candidate_signature, reference_signature, hash_distance, features
            )
            if classification is None:
                continue
            category, score = classification
            if best is None or score > best[0]:
                best = (score, category, features)

    if best is None:
        return _public_result("no_match", len(references))

    _, category, features = best
    result = _public_result(category, len(references))
    result["review_details"] = {
        "matching_details": features["aligned_details"],
        "candidate_overlap_percent": round(features["overlap_first"] * 100),
        "official_overlap_percent": round(features["overlap_second"] * 100),
    }
    return result


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
