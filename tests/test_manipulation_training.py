import numpy as np
from PIL import Image
import torch

from app.services import manipulation_ml
from app.services.manipulation_ml import _is_operationally_validated
from evaluate_manipulation import (
    _counts,
    _image_histograms,
    select_operating_modes,
)
from train_manipulation import (
    ManipulationDataset,
    _dataset_manifest_digest,
    combined_loss,
    find_pairs,
    split_pairs,
)


def test_find_pairs_includes_untouched_originals(tmp_path):
    source_folder = tmp_path / "source-a"
    source_folder.mkdir()
    Image.new("RGB", (16, 12), "white").save(source_folder / "source-a_orig.jpg")
    Image.new("RGB", (16, 12), "black").save(source_folder / "edit_0.jpg")
    Image.new("L", (16, 12), 255).save(source_folder / "edit_0_mask.png")

    pairs = find_pairs(tmp_path)

    assert len(pairs) == 2
    assert sum(mask is None for _, mask in pairs) == 1
    assert sum(mask is not None for _, mask in pairs) == 1


def test_dataset_manifest_digest_changes_when_pair_bytes_change(tmp_path):
    source_folder = tmp_path / "source-a"
    source_folder.mkdir()
    image_path = source_folder / "source-a_orig.png"
    Image.new("RGB", (16, 12), "white").save(image_path)
    pairs = find_pairs(tmp_path)

    original_digest = _dataset_manifest_digest(tmp_path, pairs)
    Image.new("RGB", (16, 12), "black").save(image_path)

    assert _dataset_manifest_digest(tmp_path, pairs) != original_digest


def test_split_keeps_each_source_folder_in_one_partition(tmp_path):
    pairs = [
        (tmp_path / f"source-{folder}" / f"image-{index}.jpg", None)
        for folder in range(10)
        for index in range(2)
    ]

    first = split_pairs(pairs, seed=2026)
    second = split_pairs(pairs, seed=2026)

    assert first == second
    folders = [{image.parent.name for image, _ in partition} for partition in first]
    assert not (folders[0] & folders[1])
    assert not (folders[0] & folders[2])
    assert not (folders[1] & folders[2])


def test_training_crop_forces_overlap_with_annotated_region(tmp_path):
    source_folder = tmp_path / "source-a"
    source_folder.mkdir()
    image_path = source_folder / "edit_0.jpg"
    mask_path = source_folder / "edit_0_mask.png"
    Image.new("RGB", (512, 512), "white").save(image_path)
    mask = Image.new("L", (512, 512), 0)
    mask.paste(255, (400, 400, 480, 480))
    mask.save(mask_path)

    _, cropped_mask = ManipulationDataset(
        [(image_path, mask_path)],
        patch_size=128,
        augment=True,
        positive_crop_probability=1.0,
    )[0]

    assert cropped_mask.sum().item() > 0


def test_threshold_confusion_counts_match_expected_pixels():
    probabilities = np.array([[0.0, 0.6], [0.2, 0.9]], dtype=np.float32)
    mask = np.array([[False, True], [True, False]])
    total, positive = _image_histograms(probabilities, mask)

    counts = _counts(total, positive, threshold=0.5)

    assert counts == {
        "tp": 1,
        "fp": 1,
        "fn": 1,
        "tn": 1,
        "predicted_positive": 2,
        "actual_positive": 2,
    }


def test_operating_modes_require_validation_guardrails():
    curve = [
        {
            "threshold": 0.2,
            "pixel_dice": 0.30,
            "pixel_precision": 0.10,
            "pixel_recall": 0.95,
        },
        {
            "threshold": 0.4,
            "pixel_dice": 0.35,
            "pixel_precision": 0.40,
            "pixel_recall": 0.80,
        },
        {
            "threshold": 0.6,
            "pixel_dice": 0.25,
            "pixel_precision": 0.90,
            "pixel_recall": 0.20,
        },
    ]

    modes = select_operating_modes(
        curve,
        minimum_precision=0.80,
        minimum_recall=0.80,
    )

    assert modes["balanced"]["threshold"] == 0.4
    assert modes["high_recall"] is None
    assert modes["high_precision"] is None

    curve.append({
        "threshold": 0.5,
        "pixel_dice": 0.34,
        "pixel_precision": 0.85,
        "pixel_recall": 0.85,
    })
    modes = select_operating_modes(
        curve,
        minimum_precision=0.80,
        minimum_recall=0.80,
    )
    assert modes["high_recall"]["threshold"] == 0.5
    assert modes["high_precision"]["threshold"] == 0.5


def test_positive_weight_increases_loss_for_missed_positive_pixels():
    logits = torch.zeros((1, 1, 1, 2), requires_grad=True)
    masks = torch.tensor([[[[0.0, 1.0]]]])

    unweighted_loss, _, _ = combined_loss(logits, masks)
    weighted_loss, _, _ = combined_loss(
        logits,
        masks,
        positive_weight=torch.tensor([8.0]),
    )

    assert weighted_loss > unweighted_loss
    weighted_loss.backward()
    assert logits.grad is not None


def test_research_checkpoint_cannot_be_used_for_application_inference():
    assert not _is_operationally_validated({
        "quality_status": "experimental",
        "evaluation_summary": {"independent_external_validation": True},
    })
    assert not _is_operationally_validated({
        "quality_status": "validated",
        "evaluation_summary": {},
    })
    assert _is_operationally_validated({
        "quality_status": "validated",
        "evaluation_summary": {"independent_external_validation": True},
    })


def test_saved_research_checkpoint_is_available_without_demo_opt_in():
    checkpoint = {
        "model_name": "Project U-Net (research development)",
        "quality_status": "experimental",
        "training_dataset": ["IMD2020", "misd_development"],
        "evaluation_summary": {"independent_external_validation": False},
    }
    assert manipulation_ml.MODEL_PATH.name == "manipulation_unet_research_v4.pth"
    assert manipulation_ml._checkpoint_is_allowed(checkpoint)
    assert not manipulation_ml._is_supported_research_checkpoint({
        **checkpoint,
        "model_name": "unrecognized checkpoint",
    })


def test_cpu_model_inference_batches_tiles(tmp_path, monkeypatch):
    image_path = tmp_path / "compared.png"
    model_path = tmp_path / "research-v4.pth"
    Image.new("RGB", (300, 200), "white").save(image_path)
    model_path.touch()
    observed = {}
    monkeypatch.setattr(manipulation_ml, "MAX_INFERENCE_DIMENSION", 128)
    monkeypatch.setattr(
        manipulation_ml,
        "_load_model",
        lambda *args: (
            torch,
            object(),
            torch.device("cpu"),
            {"training_mode": "native-resolution-patches", "patch_size": 128},
            "CPU",
        ),
    )

    def predict_tiled(*args, batch_size):
        observed["batch_size"] = batch_size
        observed["input_shape"] = args[3].shape[:2]
        return np.zeros(args[3].shape[:2], dtype=np.float32)

    monkeypatch.setattr(manipulation_ml, "_predict_tiled", predict_tiled)

    image, heatmap, _, _, inference_size = manipulation_ml._run_model(
        image_path, force_cpu=True, model_path=model_path
    )

    assert observed["batch_size"] == manipulation_ml.INFERENCE_TILE_BATCH_SIZE
    assert observed["input_shape"] == (85, 128)
    assert image.size == (300, 200)
    assert heatmap.size == image.size
    assert inference_size == (128, 85)


def test_unrecognized_checkpoint_is_blocked_before_image_loading(tmp_path, monkeypatch):
    checkpoint_path = tmp_path / "research-model.pth"
    torch.save(
        {
            "quality_status": "experimental",
            "evaluation_summary": {},
        },
        checkpoint_path,
    )
    monkeypatch.setattr(manipulation_ml, "MODEL_PATH", checkpoint_path)

    result = manipulation_ml.analyze_manipulation(
        tmp_path / "missing-image.png",
        "comparison",
        tmp_path / "outputs",
    )

    assert result["status"] == "not_validated"
    assert "not approved for application review" in result["message"]
    assert not (tmp_path / "outputs").exists()


def test_available_model_result_includes_version_threshold_and_visuals(tmp_path, monkeypatch):
    checkpoint_path = tmp_path / "research-v4.pth"
    checkpoint_path.touch()
    monkeypatch.setattr(manipulation_ml, "MODEL_PATH", checkpoint_path)
    monkeypatch.setattr(manipulation_ml, "_GPU_DISABLED_FOR_PROCESS", False)
    monkeypatch.setattr(
        manipulation_ml,
        "_run_model",
        lambda *args, **kwargs: (
            Image.new("RGB", (2, 2), "white"),
            Image.fromarray(np.array([[0, 127], [128, 255]], dtype=np.uint8), mode="L"),
            {
                "model_name": "Test U-Net",
                "model_version": "research-v4",
                "quality_status": "experimental",
                "threshold": 0.5,
            },
            "CPU",
            (2, 2),
        ),
    )

    result = manipulation_ml.analyze_manipulation(
        tmp_path / "compared.png",
        "test-comparison",
        tmp_path / "outputs",
    )

    assert result["status"] == "available"
    assert result["model_version"] == "research-v4"
    assert result["threshold"] == 0.5
    assert result["flagged_pixel_percent"] == 50.0
    assert result["inference_resolution"] == {"width": 2, "height": 2}
    assert "independent CSI-IMD test subset" in result["message"]
    assert "1% of labeled edited pixels" in result["message"]
    assert "107 of 133 authentic images" in result["message"]
    assert (tmp_path / "outputs" / "test-comparison_ml_heatmap.png").is_file()
    assert (tmp_path / "outputs" / "test-comparison_ml_overlay.png").is_file()
