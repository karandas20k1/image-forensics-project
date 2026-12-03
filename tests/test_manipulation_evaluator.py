import numpy as np
from PIL import Image

import evaluate_manipulation


class _Model:
    def eval(self):
        return self


def test_evaluate_split_hashes_files_across_multiple_dataset_roots(
    tmp_path,
    monkeypatch,
):
    first_root = tmp_path / "imd"
    second_root = tmp_path / "misd"
    clean_dir = first_root / "source-clean"
    edited_dir = second_root / "misd_source-edit"
    clean_dir.mkdir(parents=True)
    edited_dir.mkdir(parents=True)
    clean_image = clean_dir / "clean_orig.png"
    edited_image = edited_dir / "edited.png"
    edited_mask = edited_dir / "edited_mask.png"
    Image.new("RGB", (16, 12), "white").save(clean_image)
    Image.new("RGB", (16, 12), "black").save(edited_image)
    Image.new("L", (16, 12), 255).save(edited_mask)

    monkeypatch.setattr(
        evaluate_manipulation,
        "_predict_tiled",
        lambda _torch, _model, _device, image, *_args, **_kwargs: np.full(
            image.shape[:2],
            0.75,
            dtype=np.float32,
        ),
    )
    records, manifest = evaluate_manipulation.evaluate_split(
        [(clean_image, None), (edited_image, edited_mask)],
        [first_root, second_root],
        _Model(),
        object(),
        "cpu",
        16,
        "validation",
        1,
    )

    assert len(records) == 2
    assert len(manifest) == 64


def test_fixed_threshold_evaluation_does_not_calibrate_on_external_data(
    tmp_path,
    monkeypatch,
):
    clean_dir = tmp_path / "source-clean"
    edited_dir = tmp_path / "source-edited"
    clean_dir.mkdir()
    edited_dir.mkdir()
    clean_image = clean_dir / "clean_orig.png"
    edited_image = edited_dir / "edited.png"
    edited_mask = edited_dir / "edited_mask.png"
    Image.new("RGB", (16, 12), "white").save(clean_image)
    Image.new("RGB", (16, 12), "black").save(edited_image)
    Image.new("L", (16, 12), 255).save(edited_mask)

    monkeypatch.setattr(
        evaluate_manipulation,
        "_predict_tiled",
        lambda _torch, _model, _device, image, *_args, **_kwargs: np.full(
            image.shape[:2],
            0.75,
            dtype=np.float32,
        ),
    )
    summary, manifest = evaluate_manipulation.evaluate_fixed_threshold(
        [(clean_image, None), (edited_image, edited_mask)],
        [tmp_path],
        _Model(),
        object(),
        "cpu",
        16,
        1,
        0.8,
        2027,
    )

    assert summary["threshold"] == 0.8
    assert summary["pixel_recall"] == 0.0
    assert summary["clean_image_false_positive_rate"] == 0.0
    assert len(summary["cluster_bootstrap_95_percent_ci"]["pixel_recall"]) == 2
    assert len(manifest) == 64
