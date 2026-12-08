from PIL import Image

from app.services import ocr_analysis


def test_extract_text_caches_by_content_and_language(tmp_path, monkeypatch):
    first_path = tmp_path / "first.png"
    second_path = tmp_path / "second.png"
    Image.new("RGB", (12, 12), "white").save(first_path)
    first_path_bytes = first_path.read_bytes()
    second_path.write_bytes(first_path_bytes)

    calls = {"string": 0, "data": 0, "languages": 0}
    ocr_analysis._OCR_CACHE.clear()
    ocr_analysis._available_languages.cache_clear()

    def available_languages(config):
        calls["languages"] += 1
        return ["eng"]

    def image_to_string(_image, lang):
        calls["string"] += 1
        assert lang == "eng"
        return "sample text"

    def image_to_data(_image, lang, output_type):
        calls["data"] += 1
        assert lang == "eng"
        assert output_type == ocr_analysis.Output.DICT
        return {"text": ["sample"], "conf": ["90"]}

    monkeypatch.setattr(ocr_analysis.pytesseract, "get_languages", available_languages)
    monkeypatch.setattr(ocr_analysis.pytesseract, "image_to_string", image_to_string)
    monkeypatch.setattr(ocr_analysis.pytesseract, "image_to_data", image_to_data)

    first_result = ocr_analysis.extract_text(first_path)
    first_result["words"].clear()
    second_result = ocr_analysis.extract_text(second_path)

    assert second_result["text"] == "sample text"
    assert second_result["words"] == [{"text": "sample", "confidence": 90.0}]
    assert calls == {"string": 1, "data": 1, "languages": 1}

    ocr_analysis._OCR_CACHE.clear()
    ocr_analysis._available_languages.cache_clear()
