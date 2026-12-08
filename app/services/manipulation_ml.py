"""Optional inference for the locally trained manipulation-localization model."""

from functools import lru_cache
import logging
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


PROJECT_DIR = Path(__file__).resolve().parents[2]
MODEL_PATH = PROJECT_DIR / "models" / "manipulation_unet_research_v4.pth"
MODEL_INPUT_SIZE = 128
PIXEL_REVIEW_THRESHOLD = 0.5
INFERENCE_TILE_OVERLAP = 32
INFERENCE_TILE_BATCH_SIZE = 4
MAX_INFERENCE_DIMENSION = 2048
LOGGER = logging.getLogger(__name__)

# A DirectML device-removal error usually leaves that device unusable until the
# app process restarts. Remember the failure so later requests use CPU directly.
_GPU_DISABLED_FOR_PROCESS = False


class ModelNotValidated(ValueError):
    """Raised when a research checkpoint is requested for application inference."""


def _is_operationally_validated(checkpoint: dict) -> bool:
    summary = checkpoint.get("evaluation_summary")
    return (
        checkpoint.get("quality_status") == "validated"
        and isinstance(summary, dict)
        and summary.get("independent_external_validation") is True
    )


def _is_supported_research_checkpoint(checkpoint: dict) -> bool:
    summary = checkpoint.get("evaluation_summary")
    datasets = checkpoint.get("training_dataset")
    return (
        checkpoint.get("model_name") == "Project U-Net (research development)"
        and checkpoint.get("quality_status") == "experimental"
        and isinstance(summary, dict)
        and summary.get("independent_external_validation") is False
        and isinstance(datasets, list)
        and set(datasets) == {"IMD2020", "misd_development"}
    )


def _checkpoint_is_allowed(checkpoint: dict) -> bool:
    return _is_operationally_validated(checkpoint) or (
        _is_supported_research_checkpoint(checkpoint)
    )


@lru_cache(maxsize=2)
def _load_model(
    model_path: str,
    modified_time: float,
    force_cpu: bool = False,
):
    """Load once per app process; the mtime cache key allows checkpoint refresh."""
    import torch

    from app.services.manipulation_unet import build_model

    from app.services.ml_device import select_device

    if force_cpu:
        device, device_name = torch.device("cpu"), "CPU"
    else:
        device, device_name = select_device(torch)
    checkpoint = torch.load(model_path, map_location="cpu", weights_only=True)
    if not _checkpoint_is_allowed(checkpoint):
        raise ModelNotValidated(
            "This checkpoint is not approved for application review. The saved v4 "
            "checkpoint is displayed as an experimental result; other checkpoints "
            "require independent external validation."
        )
    model = build_model(
        base_channels=int(checkpoint.get("base_channels", 16)),
        highpass_scales=checkpoint.get("highpass_scales"),
    ).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    return torch, model, device, checkpoint, device_name


def _tile_starts(length: int, patch_size: int, stride: int) -> list[int]:
    if length <= patch_size:
        return [0]
    starts = list(range(0, length - patch_size + 1, stride))
    final_start = length - patch_size
    if starts[-1] != final_start:
        starts.append(final_start)
    return starts


def _predict_tiled(
    torch_module,
    model,
    device,
    image_array: np.ndarray,
    patch_size: int,
    batch_size: int = INFERENCE_TILE_BATCH_SIZE,
):
    """Predict native-resolution overlapping tiles and average their overlaps."""
    height, width = image_array.shape[:2]
    pad_h = max(0, patch_size - height)
    pad_w = max(0, patch_size - width)
    if pad_h or pad_w:
        pad_mode = "reflect" if min(height, width) > 1 else "edge"
        padded = np.pad(image_array, ((0, pad_h), (0, pad_w), (0, 0)), mode=pad_mode)
    else:
        padded = image_array

    padded_height, padded_width = padded.shape[:2]
    stride = max(1, patch_size - INFERENCE_TILE_OVERLAP)
    coordinates = [
        (top, left)
        for top in _tile_starts(padded_height, patch_size, stride)
        for left in _tile_starts(padded_width, patch_size, stride)
    ]
    probability_sum = np.zeros((padded_height, padded_width), dtype=np.float32)
    count = np.zeros((padded_height, padded_width), dtype=np.float32)

    with torch_module.no_grad():
        for offset in range(0, len(coordinates), batch_size):
            batch_coordinates = coordinates[offset : offset + batch_size]
            tiles = np.stack(
                [
                    padded[top : top + patch_size, left : left + patch_size]
                    for top, left in batch_coordinates
                ]
            ).astype(np.float32) / 255.0
            tensor = torch_module.from_numpy(
                tiles.transpose(0, 3, 1, 2).copy()
            ).to(device)
            probabilities = torch_module.sigmoid(model(tensor)).cpu().numpy()[:, 0]
            for probability, (top, left) in zip(probabilities, batch_coordinates):
                probability_sum[top : top + patch_size, left : left + patch_size] += probability
                count[top : top + patch_size, left : left + patch_size] += 1.0

    probability_map = probability_sum / np.maximum(count, 1.0)
    return probability_map[:height, :width]


def _run_model(image_path: Path, force_cpu: bool, model_path: Path):
    """Load the checkpoint and infer one image on the selected device."""
    import torch

    torch_module, model, device, checkpoint, device_name = _load_model(
        str(model_path),
        model_path.stat().st_mtime,
        force_cpu,
    )
    with Image.open(image_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    original_size = image.size
    inference_size = original_size
    if force_cpu:
        device_name = "CPU (GPU unavailable)"
    input_size = int(checkpoint.get("patch_size", checkpoint.get("image_size", MODEL_INPUT_SIZE)))
    if checkpoint.get("training_mode") == "native-resolution-patches":
        longest_side = max(image.size)
        if device.type == "cpu" and longest_side > MAX_INFERENCE_DIMENSION:
            scale = MAX_INFERENCE_DIMENSION / longest_side
            inference_size = (
                max(1, round(image.width * scale)),
                max(1, round(image.height * scale)),
            )
            image_for_inference = image.resize(
                inference_size,
                Image.Resampling.LANCZOS,
            )
        else:
            image_for_inference = image
        probabilities = _predict_tiled(
            torch_module,
            model,
            device,
            np.asarray(image_for_inference, dtype=np.uint8),
            input_size,
            batch_size=INFERENCE_TILE_BATCH_SIZE,
        )
        probability_image = Image.fromarray(
            np.clip(probabilities * 255, 0, 255).astype(np.uint8), mode="L"
        )
        if inference_size != original_size:
            probability_image = probability_image.resize(
                original_size,
                Image.Resampling.BILINEAR,
            )
    else:
        # Keep old checkpoints compatible: they were trained on whole images
        # resized to a square and must use the same input transform.
        resized = image.resize((input_size, input_size), Image.Resampling.BILINEAR)
        pixels = np.asarray(resized, dtype=np.float32) / 255.0
        tensor = torch_module.from_numpy(
            pixels.transpose(2, 0, 1).copy()
        ).unsqueeze(0).to(device)
        with torch_module.no_grad():
            logits = model(tensor)
            probabilities = torch_module.sigmoid(logits)[0, 0].cpu().numpy()
        probability_image = Image.fromarray(
            np.clip(probabilities * 255, 0, 255).astype(np.uint8), mode="L"
        ).resize(original_size, Image.Resampling.BILINEAR)
        inference_size = (input_size, input_size)
    return image, probability_image, checkpoint, device_name, inference_size


def analyze_manipulation(image_path: Path, comparison_id: str, output_dir: Path) -> dict:
    """Run the trained model and save an additional review heatmap and overlay."""
    model_path = MODEL_PATH
    if not model_path.is_file():
        return {
            "status": "not_trained",
            "model_name": "Project U-Net (trained from scratch)",
            "message": (
                "The project model has not been trained yet. Existing pixel and "
                "file checks are shown above."
            ),
        }

    global _GPU_DISABLED_FOR_PROCESS
    try:
        force_cpu = _GPU_DISABLED_FOR_PROCESS
        try:
            image, probability_image, checkpoint, device_name, inference_size = _run_model(
                image_path, force_cpu=force_cpu, model_path=model_path
            )
        except RuntimeError as gpu_error:
            if force_cpu:
                raise
            # DirectML can report a suspended/removed GPU device. Discard any
            # cached model tied to that device and retry the same checkpoint on
            # CPU, which is slower but avoids losing the rest of the analysis.
            LOGGER.warning(
                "Accelerated manipulation inference failed; retrying on CPU: %s",
                gpu_error,
                exc_info=True,
            )
            _GPU_DISABLED_FOR_PROCESS = True
            _load_model.cache_clear()
            image, probability_image, checkpoint, device_name, inference_size = _run_model(
                image_path, force_cpu=True, model_path=model_path
            )
            device_name = "CPU (GPU unavailable)"
        probability_map = np.asarray(probability_image, dtype=np.uint8)
        original_size = image.size
        threshold = float(checkpoint.get("threshold", PIXEL_REVIEW_THRESHOLD))
        flagged = probability_map >= round(threshold * 255)
        flagged_percent = float(flagged.mean() * 100)

        base_image = image
        overlay_color = Image.new("RGB", original_size, (240, 55, 65))
        overlay_mask = Image.fromarray(
            np.where(flagged, 145, 0).astype(np.uint8), mode="L"
        )
        overlay = Image.composite(overlay_color, base_image, overlay_mask)
        output_dir.mkdir(parents=True, exist_ok=True)
        probability_image.save(output_dir / f"{comparison_id}_ml_heatmap.png")
        overlay.save(output_dir / f"{comparison_id}_ml_overlay.png")

        deployment_note = str(
            checkpoint.get(
                "deployment_note",
                "The marked area is a visual review cue, not a probability or authenticity verdict.",
            )
        )
        if checkpoint.get("quality_status") == "experimental":
            deployment_note = (
                "Experimental only. On an independent CSI-IMD test subset, the "
                "model highlighted about 1% of labeled edited pixels and produced "
                "at least one highlight on 107 of 133 authentic images. It is not "
                "reliable and cannot determine whether an image is genuine or edited."
            )

        return {
            "status": "available",
            "model_name": checkpoint.get("model_name", "Project U-Net (trained from scratch)"),
            "model_version": str(checkpoint.get("model_version", model_path.stem)),
            "quality_status": checkpoint.get("quality_status", "experimental"),
            "training_dataset": checkpoint.get("training_dataset"),
            "evaluation_summary": checkpoint.get("evaluation_summary", {}),
            "flagged_pixel_percent": round(flagged_percent, 2),
            "threshold": threshold,
            "training_image_size": checkpoint.get("image_size", MODEL_INPUT_SIZE),
            "processing_device": device_name,
            "inference_resolution": {
                "width": inference_size[0],
                "height": inference_size[1],
            },
            "heatmap_url": f"/api/comparisons/{comparison_id}/ml-heatmap",
            "overlay_url": f"/api/comparisons/{comparison_id}/ml-overlay",
            "message": (
                (
                    "The GPU stopped responding, so this review ran on the CPU and "
                    "may take longer. Restart the app to retry the GPU. "
                    if _GPU_DISABLED_FOR_PROCESS
                    else ""
                )
                + deployment_note
            ),
        }
    except ModuleNotFoundError as error:
        if error.name == "torch":
            return {
                "status": "unavailable",
                "model_name": "Project U-Net (trained from scratch)",
                "message": "Install the optional ML dependencies to run the trained model.",
            }
        raise
    except ModelNotValidated as error:
        return {
            "status": "not_validated",
            "model_name": "Project U-Net (trained from scratch)",
            "quality_status": "experimental",
            "message": str(error),
        }
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        LOGGER.exception("The manipulation model could not analyze %s", image_path)
        return {
            "status": "unavailable",
            "model_name": "Project U-Net (trained from scratch)",
            "message": (
                "The model review could not complete, even on CPU. Restart the app "
                "and try again. The existing comparison and file checks are still available."
            ),
        }
