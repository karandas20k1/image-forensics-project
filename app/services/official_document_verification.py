"""Private-cloud OCR verification for official document images.

The service receives only a submitted image path.  Official originals are
downloaded server-to-server, analysed in memory, and never returned to users.
"""

from __future__ import annotations

import re
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

from app.services.ocr_analysis import OCRAnalysisError, extract_text
from app.services.reference_library import ReferenceLibraryError, download_reference


FIELD_PATTERNS = {
    "Email": r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    "Phone number": r"\b(?:\+?91[- ]?)?[6-9]\d{9}\b",
    "Date": r"\b(?:\d{1,2}[/-]){2}\d{2,4}\b",
    "ID / roll number": r"\b(?=[A-Z0-9/-]{5,20}\b)(?=[A-Z0-9/-]*\d)[A-Z0-9/-]+\b",
}


class OfficialDocumentVerificationError(RuntimeError):
    """Raised when a private official-document verification cannot run."""


def extract_key_fields(text: str) -> dict[str, list[str]]:
    """Extract conservative, display-safe identifier candidates from OCR text."""
    upper_text = text.upper()
    fields: dict[str, list[str]] = {}
    for label, pattern in FIELD_PATTERNS.items():
        values = list(dict.fromkeys(re.findall(pattern, upper_text, flags=re.IGNORECASE)))
        if values:
            fields[label] = values[:5]
    return fields


def _normalise(text: str) -> str:
    return " ".join(re.findall(r"[A-Za-z0-9]+", text.casefold()))


def _reference_ocr(reference: dict, language: str) -> dict:
    try:
        image_bytes = download_reference(reference["storage_path"])
        suffix = Path(reference.get("original_name") or "reference.png").suffix or ".png"
        with tempfile.TemporaryDirectory(prefix="image-forensics-reference-") as directory:
            image_path = Path(directory) / f"reference{suffix}"
            image_path.write_bytes(image_bytes)
            return extract_text(image_path, language)
    except (ReferenceLibraryError, OCRAnalysisError) as error:
        raise OfficialDocumentVerificationError(str(error)) from error


def verify_document_against_official_library(
    submitted_path: Path, references: list[dict], language: str = "eng"
) -> dict:
    """Find the closest official OCR record without exposing the record itself."""
    try:
        submitted = extract_text(submitted_path, language)
    except OCRAnalysisError as error:
        raise OfficialDocumentVerificationError(str(error)) from error

    submitted_text = submitted["text"]
    if not submitted_text:
        return {
            "outcome": "review",
            "title": "Text could not be read clearly",
            "summary": "The uploaded image did not contain enough readable text for a reliable official-record check.",
            "next_step": "Upload a clearer, straight, well-lit document image and try again.",
            "submitted_average_confidence": submitted["average_word_confidence"],
            "extracted_fields": {},
            "field_checks": [],
            "text_similarity": None,
        }

    submitted_normalised = _normalise(submitted_text)
    best: tuple[float, dict, dict] | None = None
    # A small college demo library can be checked fully; the cap avoids an
    # accidental long request if a very large reference library is uploaded.
    for reference in references[:50]:
        result = _reference_ocr(reference, language)
        candidate_text = _normalise(result["text"])
        if not candidate_text:
            continue
        similarity = SequenceMatcher(None, submitted_normalised, candidate_text, autojunk=False).ratio()
        if best is None or similarity > best[0]:
            best = (similarity, result, reference)

    fields = extract_key_fields(submitted_text)
    if best is None:
        return {
            "outcome": "no_record",
            "title": "No readable official record found",
            "summary": "The private library did not contain a readable document that could be compared with this upload.",
            "next_step": "Ask an administrator to check whether the official document has been added to the library.",
            "submitted_average_confidence": submitted["average_word_confidence"],
            "extracted_fields": fields,
            "field_checks": [],
            "text_similarity": None,
        }

    similarity, official, _reference = best
    official_fields = extract_key_fields(official["text"])
    checks = []
    for label, values in fields.items():
        official_values = official_fields.get(label, [])
        if official_values:
            checks.append({
                "field": label,
                "status": "matches" if set(values) & set(official_values) else "different",
                "submitted": values,
            })
    for label in official_fields:
        if label not in fields:
            checks.append({"field": label, "status": "missing", "submitted": []})

    difference_count = sum(check["status"] != "matches" for check in checks)
    similarity_percent = round(similarity * 100, 1)
    if similarity >= 0.92 and difference_count == 0:
        outcome, title = "verified", "Official document match"
        summary = "The submitted document closely matches an official record in the private library."
        next_step = "No action is needed unless a staff member requests a manual review."
    elif similarity >= 0.62:
        outcome, title = "review", "Possible edited or incomplete document"
        summary = "A related official record was found, but some text or key fields differ."
        next_step = "Review the highlighted field checks with the document owner before approving it."
    else:
        outcome, title = "no_record", "No matching official document found"
        summary = "The uploaded text does not closely match the documents currently in the private library."
        next_step = "Check the upload, then ask an administrator to review or add the official record."

    return {
        "outcome": outcome,
        "title": title,
        "summary": summary,
        "next_step": next_step,
        "submitted_average_confidence": submitted["average_word_confidence"],
        "extracted_fields": fields,
        "field_checks": checks,
        "text_similarity": similarity_percent,
    }
