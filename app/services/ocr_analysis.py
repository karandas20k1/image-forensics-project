import copy
import hashlib
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from difflib import SequenceMatcher

import pytesseract
from PIL import Image, ImageOps
from pytesseract import Output


SUPPORTED_LANGUAGES = {"eng", "hin", "asm"}
LOW_CONFIDENCE_THRESHOLD = 60.0
OCR_CACHE_MAX_ENTRIES = 64
_OCR_CACHE: OrderedDict[tuple[str, str], dict] = OrderedDict()
_OCR_CACHE_LOCK = threading.Lock()


class OCRAnalysisError(Exception):
    """Raised when OCR cannot process an image or language."""


@lru_cache(maxsize=1)
def _available_languages() -> frozenset[str]:
    try:
        return frozenset(pytesseract.get_languages(config=""))
    except pytesseract.TesseractNotFoundError as error:
        raise OCRAnalysisError(
            "Tesseract was not found. Check that it is installed and available on PATH."
        ) from error


def _extract_text_uncached(image_path: Path, language: str) -> dict:
    try:
        if language not in _available_languages():
            raise OCRAnalysisError(
                f"The Tesseract language data for '{language}' is not installed."
            )
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")

        text = pytesseract.image_to_string(image, lang=language)
        result = pytesseract.image_to_data(
            image,
            lang=language,
            output_type=Output.DICT,
        )

    except OCRAnalysisError:
        raise
    except pytesseract.TesseractNotFoundError as error:
        raise OCRAnalysisError(
            "Tesseract was not found. Check that it is installed and available on PATH."
        ) from error
    except pytesseract.TesseractError as error:
        raise OCRAnalysisError(f"Tesseract could not process this image: {error}") from error
    except Exception as error:
        raise OCRAnalysisError(f"Could not read this image for OCR: {error}") from error

    words = []
    uncertain_words = []
    valid_confidences = []

    for index, raw_word in enumerate(result["text"]):
        word = raw_word.strip()
        if not word:
            continue

        try:
            confidence = float(result["conf"][index])
        except (TypeError, ValueError):
            continue

        # Tesseract uses negative confidence values for non-word layout entries.
        if confidence < 0:
            continue

        item = {
            "text": word,
            "confidence": round(confidence, 1),
        }
        words.append(item)
        valid_confidences.append(confidence)

        if confidence < LOW_CONFIDENCE_THRESHOLD:
            uncertain_words.append(item)

    average_confidence = (
        round(sum(valid_confidences) / len(valid_confidences), 1)
        if valid_confidences
        else None
    )

    return {
        "language": language,
        "text": text.strip(),
        "average_word_confidence": average_confidence,
        "confidence_note": (
            "Tesseract confidence is an OCR estimate, not a verified accuracy score."
        ),
        "uncertain_word_threshold": LOW_CONFIDENCE_THRESHOLD,
        "uncertain_words": uncertain_words,
        "words": words,
    }


def _file_digest(image_path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with image_path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as error:
        raise OCRAnalysisError(f"Could not read this image for OCR: {error}") from error
    return digest.hexdigest()


def extract_text(image_path: Path, language: str = "eng") -> dict:
    """Extract OCR once per image content and language, returning an independent result."""
    if language not in SUPPORTED_LANGUAGES:
        raise OCRAnalysisError(
            "Choose one supported OCR language: English, Hindi, or Assamese."
        )

    cache_key = (_file_digest(image_path), language)
    with _OCR_CACHE_LOCK:
        cached = _OCR_CACHE.get(cache_key)
        if cached is not None:
            _OCR_CACHE.move_to_end(cache_key)
            return copy.deepcopy(cached)

    result = _extract_text_uncached(image_path, language)
    with _OCR_CACHE_LOCK:
        _OCR_CACHE[cache_key] = result
        _OCR_CACHE.move_to_end(cache_key)
        while len(_OCR_CACHE) > OCR_CACHE_MAX_ENTRIES:
            _OCR_CACHE.popitem(last=False)
    return copy.deepcopy(result)


def compare_image_texts(
    reference_path: Path,
    comparison_path: Path,
    language: str = "eng",
) -> dict:
    """OCR two images and report word-level additions, removals, and changes."""

    reference = extract_text(reference_path, language)
    comparison = extract_text(comparison_path, language)
    reference_words = reference["text"].split()
    comparison_words = comparison["text"].split()

    matcher = SequenceMatcher(
        a=reference_words,
        b=comparison_words,
        autojunk=False,
    )
    changes = []
    reference_word_changed = [False] * len(reference_words)
    comparison_word_changed = [False] * len(comparison_words)

    for operation, start_a, end_a, start_b, end_b in matcher.get_opcodes():
        if operation == "equal":
            continue

        reference_word_changed[start_a:end_a] = [True] * (end_a - start_a)
        comparison_word_changed[start_b:end_b] = [True] * (end_b - start_b)

        if operation == "replace":
            action = "changed"
        elif operation == "delete":
            action = "removed"
        else:
            action = "added"

        changes.append({
            "action": action,
            "reference_words": reference_words[start_a:end_a],
            "comparison_words": comparison_words[start_b:end_b],
        })

    return {
        "language": language,
        "reference_text": reference["text"],
        "comparison_text": comparison["text"],
        "reference_word_changed": reference_word_changed,
        "comparison_word_changed": comparison_word_changed,
        "reference_average_confidence": reference["average_word_confidence"],
        "comparison_average_confidence": comparison["average_word_confidence"],
        "confidence_note": (
            "OCR confidence is an engine estimate, not verified accuracy. "
            "Text differences can include OCR errors and do not prove why images changed."
        ),
        "changes": changes,
    }
