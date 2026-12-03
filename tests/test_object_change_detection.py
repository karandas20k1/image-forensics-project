import numpy as np
from PIL import Image

from app.services import object_change_detection


def _detection(name, class_id, box):
    return {
        "name": name,
        "class_id": class_id,
        "confidence": 0.9,
        "box": np.array(box, dtype=np.float32),
    }


def test_match_objects_pairs_same_category_at_same_location():
    reference = [_detection("chair", 1, (10, 10, 40, 50))]
    compared = [_detection("chair", 1, (12, 12, 42, 52))]

    matched_reference, matched_compared = object_change_detection._match_objects(
        reference,
        compared,
        width=100,
        height=100,
    )

    assert matched_reference == {0}
    assert matched_compared == {0}


def test_pair_analysis_reports_possible_object_only_in_compared_image(tmp_path, monkeypatch):
    reference_path = tmp_path / "reference.png"
    compared_path = tmp_path / "compared.png"
    Image.new("RGB", (100, 100), "white").save(reference_path)
    Image.new("RGB", (100, 100), "white").save(compared_path)
    valid = np.ones((100, 100), dtype=bool)
    monkeypatch.setattr(
        object_change_detection,
        "_align_to_reference",
        lambda reference, compared: (compared, valid, {}),
    )
    monkeypatch.setattr(
        object_change_detection,
        "_load_detector",
        lambda: (object(), object(), []),
    )
    detections = iter([
        [],
        [_detection("bicycle", 1, (20, 25, 55, 75))],
    ])
    monkeypatch.setattr(
        object_change_detection,
        "_detect",
        lambda *args, **kwargs: next(detections),
    )

    result = object_change_detection.analyze_object_changes(
        reference_path,
        compared_path,
    )

    assert result["status"] == "available"
    assert result["findings"] == [{
        "kind": "possibly_added",
        "object": "bicycle",
        "image_side": "compared",
        "left_percent": 20.0,
        "top_percent": 25.0,
        "confidence": 0.9,
    }]
    assert "angle" in result["message"]


def test_pair_analysis_reports_when_images_cannot_be_aligned(tmp_path, monkeypatch):
    reference_path = tmp_path / "reference.png"
    compared_path = tmp_path / "compared.png"
    Image.new("RGB", (100, 100), "white").save(reference_path)
    Image.new("RGB", (100, 100), "white").save(compared_path)

    def fail_alignment(*args):
        raise object_change_detection.ImageComparisonError("not enough features")

    monkeypatch.setattr(object_change_detection, "_align_to_reference", fail_alignment)

    result = object_change_detection.analyze_object_changes(
        reference_path,
        compared_path,
    )

    assert result["status"] == "alignment_unavailable"
    assert result["findings"] == []
    assert "lined up" in result["message"]
