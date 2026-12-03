"""Conservative file-level checks to accompany visual image comparisons."""

from pathlib import Path

from PIL import Image, UnidentifiedImageError


EXIF_FIELDS = (
    ("Camera make", 271),
    ("Camera model", 272),
    ("File date/time", 306),
    ("Capture date/time", 36867),
    ("Digitized date/time", 36868),
    ("Editing software", 305),
)


def _read_image_details(path: Path) -> dict:
    with Image.open(path) as image:
        exif = image.getexif()
        return {
            "format": (image.format or "Unknown").upper(),
            "dimensions": f"{image.width} by {image.height}",
            "metadata": {
                label: str(exif[tag]).strip()
                for label, tag in EXIF_FIELDS
                if tag in exif and str(exif[tag]).strip()
            },
            "gps_present": 34853 in exif,
            "icc_present": bool(image.info.get("icc_profile")),
            "jpeg_tables": tuple(
                tuple(values)
                for _, values in sorted(getattr(image, "quantization", {}).items())
            ),
        }


def compare_file_signals(reference_path: Path, comparison_path: Path) -> dict:
    """Compare available metadata and JPEG encoding details for a pair."""
    try:
        reference = _read_image_details(reference_path)
        compared = _read_image_details(comparison_path)
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError):
        return {
            "file_checks": [{
                "name": "File details",
                "status": "unavailable",
                "detail": "File metadata could not be read for both images.",
            }]
        }

    checks = []
    if reference["format"] != compared["format"]:
        checks.append({
            "name": "File format",
            "status": "difference",
            "detail": (
                f"The reference is {reference['format']} and the compared image "
                f"is {compared['format']}. Different formats can result from a "
                "normal export or save operation."
            ),
        })
    else:
        checks.append({
            "name": "File format",
            "status": "same",
            "detail": f"Both files are {reference['format']} images.",
        })

    if reference["dimensions"] != compared["dimensions"]:
        checks.append({
            "name": "Image dimensions",
            "status": "difference",
            "detail": (
                f"The reference is {reference['dimensions']} and the compared "
                f"image is {compared['dimensions']}. Resizing or cropping can "
                "cause this; it is not proof of editing."
            ),
        })
    else:
        checks.append({
            "name": "Image dimensions",
            "status": "same",
            "detail": f"Both files are {reference['dimensions']} pixels.",
        })

    metadata_differences = []
    metadata_matches = []
    metadata_unavailable = []
    for label, _ in EXIF_FIELDS:
        first = reference["metadata"].get(label)
        second = compared["metadata"].get(label)
        if first is None and second is None:
            metadata_unavailable.append(label)
        elif first == second:
            metadata_matches.append(label)
        else:
            metadata_differences.append(label)

    if metadata_differences:
        checks.append({
            "name": "Camera, date, or software metadata",
            "status": "difference",
            "detail": (
                "These metadata fields differ or are present in only one file: "
                + ", ".join(metadata_differences)
                + ". Such differences can be normal when images come from "
                "different devices or editing/export tools."
            ),
        })
    elif metadata_matches:
        checks.append({
            "name": "Camera, date, or software metadata",
            "status": "same",
            "detail": (
                "The available checked fields match: "
                + ", ".join(metadata_matches)
                + ". Matching metadata does not prove an image is original."
            ),
        })
    else:
        checks.append({
            "name": "Camera, date, or software metadata",
            "status": "unavailable",
            "detail": "Neither file contains these common EXIF fields.",
        })

    if reference["gps_present"] != compared["gps_present"]:
        checks.append({
            "name": "Location metadata",
            "status": "difference",
            "detail": (
                "One file contains GPS metadata and the other does not. This "
                "can happen during ordinary sharing or export. GPS values are "
                "not displayed."
            ),
        })
    elif reference["gps_present"]:
        checks.append({
            "name": "Location metadata",
            "status": "same",
            "detail": "Both files contain GPS metadata; the location values are not displayed.",
        })
    else:
        checks.append({
            "name": "Location metadata",
            "status": "unavailable",
            "detail": "Neither file contains GPS metadata.",
        })

    if reference["icc_present"] != compared["icc_present"]:
        checks.append({
            "name": "Color profile",
            "status": "difference",
            "detail": "An embedded color profile is present in only one file.",
        })
    else:
        checks.append({
            "name": "Color profile",
            "status": "same",
            "detail": (
                "Both files have an embedded color profile."
                if reference["icc_present"]
                else "Neither file has an embedded color profile."
            ),
        })

    if reference["format"] == compared["format"] == "JPEG":
        if reference["jpeg_tables"] and compared["jpeg_tables"]:
            same_tables = reference["jpeg_tables"] == compared["jpeg_tables"]
            checks.append({
                "name": "JPEG compression settings",
                "status": "same" if same_tables else "difference",
                "detail": (
                    "The stored JPEG compression tables match. This does not rule out earlier editing or re-saving."
                    if same_tables
                    else "The stored JPEG compression tables differ. This can reflect different cameras, software, or save settings; it does not by itself show local editing. This check cannot detect every compression artifact."
                ),
            })
        else:
            checks.append({
                "name": "JPEG compression settings",
                "status": "unavailable",
                "detail": "The JPEG compression tables could not be read.",
            })
    else:
        checks.append({
            "name": "JPEG compression settings",
            "status": "unavailable",
            "detail": "This check applies only when both files are JPEG images.",
        })

    checks.extend([
        {
            "name": "Noise and sharpness consistency",
            "status": "review",
            "detail": (
                "Review the images at the same zoom. Natural texture, focus, "
                "lighting, and resizing can all change noise and sharpness."
            ),
        },
        {
            "name": "Repeated or copied patterns",
            "status": "review",
            "detail": (
                "Look for repeated objects or textures in the overlay. Repeated "
                "patterns are common in natural scenes too, so they need context."
            ),
        },
        {
            "name": "Edges, lighting, shadows, and perspective",
            "status": "review",
            "detail": (
                "Compare object boundaries, shadows, reflections, and perspective "
                "visually. A general-purpose image comparison cannot reliably "
                "judge whether these make sense without understanding the scene."
            ),
        },
    ])

    return {"file_checks": checks}
