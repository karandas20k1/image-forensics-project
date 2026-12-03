from pathlib import Path

from app.services import official_document_verification as verification


def test_reference_ocr_reads_closed_temporary_image_and_cleans_it_up(monkeypatch):
    observed = {}
    monkeypatch.setattr(verification, "download_reference", lambda _path: b"reference image")

    def read_image(image_path, language):
        image_path = Path(image_path)
        observed["path"] = image_path
        observed["language"] = language
        return {"text": image_path.read_bytes().decode("ascii")}

    monkeypatch.setattr(verification, "extract_text", read_image)

    result = verification._reference_ocr(
        {"storage_path": "references/example", "original_name": "example.jpeg"},
        "eng",
    )

    assert result == {"text": "reference image"}
    assert observed["language"] == "eng"
    assert not observed["path"].exists()


def test_verification_returns_submitted_value_and_marks_unreadable_field_missing(monkeypatch):
    submitted_text = "Email: user@example.com\nID: SYN-DOC-00918"
    official_text = "Email: user@example.com\nDate: 01/02/2025\nID: SYN-DOC-00198"
    monkeypatch.setattr(
        verification,
        "extract_text",
        lambda _path, _language: {
            "text": submitted_text,
            "average_word_confidence": 90.0,
        },
    )
    monkeypatch.setattr(
        verification,
        "_reference_ocr",
        lambda _reference, _language: {"text": official_text},
    )

    result = verification.verify_document_against_official_library(
        Path("submitted.png"),
        [{"storage_path": "private/reference.png"}],
    )

    checks = {check["field"]: check for check in result["field_checks"]}
    assert checks["ID / roll number"]["status"] == "different"
    assert checks["ID / roll number"]["submitted"] == ["SYN-DOC-00918"]
    assert checks["Date"]["status"] == "missing"
    assert checks["Date"]["submitted"] == []
