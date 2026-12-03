"""Train the project manipulation-localization U-Net on IMD2020-style data."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn
from torch.utils.data import DataLoader, Dataset

from app.services.manipulation_unet import build_model


class ManipulationDataset(Dataset):
    def __init__(
        self,
        pairs: list[tuple[Path, Path | None]],
        patch_size: int,
        augment: bool = False,
        positive_crop_probability: float = 0.75,
    ):
        self.pairs = pairs
        self.patch_size = patch_size
        self.augment = augment
        self.positive_crop_probability = positive_crop_probability

    def __len__(self) -> int:
        return len(self.pairs)

    def __getitem__(self, index: int):
        image_path, mask_path = self.pairs[index]
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        if mask_path is None:
            mask = Image.new("L", image.size, 0)
        else:
            with Image.open(mask_path) as source:
                mask = ImageOps.exif_transpose(source).convert("L")
            if mask.size != image.size:
                raise ValueError(f"Image and mask dimensions differ for {image_path}")

        if self.augment:
            angle = random.choice((0, 90, 180, 270))
            if angle:
                image = image.rotate(angle, expand=True)
                mask = mask.rotate(angle, expand=True)
            if random.random() < 0.5:
                image = ImageOps.mirror(image)
                mask = ImageOps.mirror(mask)
            if random.random() < 0.5:
                image = ImageOps.flip(image)
                mask = ImageOps.flip(mask)

        width, height = image.size
        if width < self.patch_size or height < self.patch_size:
            scale = max(self.patch_size / width, self.patch_size / height)
            new_size = (max(self.patch_size, round(width * scale)), max(self.patch_size, round(height * scale)))
            image = image.resize(new_size, Image.Resampling.BILINEAR)
            mask = mask.resize(new_size, Image.Resampling.NEAREST)
            width, height = image.size

        if self.augment:
            left = random.randint(0, width - self.patch_size)
            top = random.randint(0, height - self.patch_size)
            if (
                mask_path is not None
                and random.random() < self.positive_crop_probability
            ):
                sample_width = min(256, width)
                sample_height = min(256, height)
                sample_mask = mask.resize(
                    (sample_width, sample_height),
                    Image.Resampling.NEAREST,
                )
                positive_y, positive_x = np.nonzero(
                    np.asarray(sample_mask, dtype=np.uint8) >= 128
                )
                if len(positive_x):
                    selected = random.randrange(len(positive_x))
                    center_x = min(
                        width - 1,
                        round(positive_x[selected] * width / sample_width),
                    )
                    center_y = min(
                        height - 1,
                        round(positive_y[selected] * height / sample_height),
                    )
                    left = max(
                        0,
                        min(
                            width - self.patch_size,
                            center_x - random.randrange(self.patch_size),
                        ),
                    )
                    top = max(
                        0,
                        min(
                            height - self.patch_size,
                            center_y - random.randrange(self.patch_size),
                        ),
                    )
        else:
            left = (width - self.patch_size) // 2
            top = (height - self.patch_size) // 2

        image = image.crop((left, top, left + self.patch_size, top + self.patch_size))
        mask = mask.crop((left, top, left + self.patch_size, top + self.patch_size))

        if self.augment:
            quality = random.choice((None, None, 55, 65, 75, 85, 95))
            if quality is not None:
                encoded = io.BytesIO()
                image.save(encoded, format="JPEG", quality=quality)
                encoded.seek(0)
                image = Image.open(encoded).convert("RGB")
            if random.random() < 0.25:
                noise = np.random.normal(0.0, random.uniform(1.0, 5.0), (self.patch_size, self.patch_size, 3))
                image_array = np.asarray(image, dtype=np.float32) + noise
                image = Image.fromarray(np.clip(image_array, 0, 255).astype(np.uint8), mode="RGB")

        image_array = np.asarray(image, dtype=np.float32) / 255.0
        mask_array = np.asarray(mask, dtype=np.float32) / 255.0
        return (
            torch.from_numpy(image_array.transpose(2, 0, 1).copy()),
            torch.from_numpy(mask_array[None, :, :].copy()),
        )


def find_pairs(dataset_dir: Path) -> list[tuple[Path, Path | None]]:
    pairs: list[tuple[Path, Path | None]] = []
    matched_images = set()
    for mask_path in sorted(dataset_dir.rglob("*_mask.png")):
        stem = mask_path.name[:-9]
        image_path = next(
            (
                candidate
                for candidate in (
                    mask_path.with_name(stem + ".jpg"),
                    mask_path.with_name(stem + ".jpeg"),
                    mask_path.with_name(stem + ".png"),
                )
                if candidate.is_file()
            ),
            None,
        )
        if image_path is not None:
            pairs.append((image_path, mask_path))
            matched_images.add(image_path)

    for image_path in sorted(dataset_dir.rglob("*_orig.*")):
        if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        if image_path not in matched_images:
            pairs.append((image_path, None))

    if not pairs:
        raise RuntimeError(f"No IMD2020 images found under {dataset_dir}")
    pairs.sort(key=lambda pair: str(pair[0]).casefold())
    return pairs


def _dataset_manifest_digest(
    dataset_root: Path,
    pairs: list[tuple[Path, Path | None]],
) -> str:
    digest = hashlib.sha256()
    for image_path, mask_path in sorted(
        pairs,
        key=lambda pair: str(pair[0]).casefold(),
    ):
        for label, path in (("image", image_path), ("mask", mask_path)):
            digest.update(label.encode("ascii"))
            if path is None:
                digest.update(b"none")
                continue
            digest.update(path.relative_to(dataset_root).as_posix().encode("utf-8"))
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def _dataset_source_provenance(dataset_root: Path) -> dict | None:
    manifest_path = dataset_root / "manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {
        "doi": manifest.get("doi"),
        "license": manifest.get("license"),
        "source_archive_md5": manifest.get("source_archive_md5"),
        "source_archive_sha256": manifest.get("source_archive_sha256"),
    }


def split_pairs(
    pairs: list[tuple[Path, Path | None]],
    seed: int,
) -> tuple[
    list[tuple[Path, Path | None]],
    list[tuple[Path, Path | None]],
    list[tuple[Path, Path | None]],
]:
    grouped: dict[str, list[tuple[Path, Path | None]]] = {}
    for pair in pairs:
        grouped.setdefault(pair[0].parent.name, []).append(pair)

    folder_names = sorted(grouped)
    random.Random(seed).shuffle(folder_names)
    train_end = int(len(folder_names) * 0.8)
    validation_end = int(len(folder_names) * 0.9)
    train_folders = folder_names[:train_end]
    validation_folders = folder_names[train_end:validation_end]
    test_folders = folder_names[validation_end:]

    train = [pair for folder in train_folders for pair in grouped[folder]]
    validation = [pair for folder in validation_folders for pair in grouped[folder]]
    test = [pair for folder in test_folders for pair in grouped[folder]]
    return train, validation, test


def select_device(requested: str):
    if requested == "directml":
        try:
            import torch_directml

            device = torch_directml.device()
            return device, "DirectML GPU"
        except Exception as error:
            raise RuntimeError(
                "DirectML is unavailable. Install torch-directml and a compatible torch build."
            ) from error
    if requested == "cuda" and torch.cuda.is_available():
        return torch.device("cuda"), "CUDA GPU"
    return torch.device("cpu"), "CPU"


def dice_score(probabilities: torch.Tensor, masks: torch.Tensor) -> float:
    predictions = (probabilities >= 0.5).float()
    intersection = (predictions * masks).sum()
    return float(
        ((2.0 * intersection + 1e-7) /
         (predictions.sum() + masks.sum() + 1e-7)).cpu().item()
    )


def combined_loss(
    logits: torch.Tensor,
    masks: torch.Tensor,
    positive_weight: torch.Tensor | None = None,
) -> tuple[torch.Tensor, float, float]:
    probabilities = torch.sigmoid(logits)
    bce = nn.functional.binary_cross_entropy_with_logits(
        logits,
        masks,
        pos_weight=positive_weight,
    )
    intersection = (probabilities * masks).sum()
    dice = (2.0 * intersection + 1e-7) / (
        probabilities.sum() + masks.sum() + 1e-7
    )
    one = torch.ones((), dtype=dice.dtype, device=dice.device)
    return bce + (one - dice), float(bce.detach().cpu().item()), float(dice.detach().cpu().item())


def evaluate(
    model: nn.Module,
    loader: DataLoader,
    device,
    positive_weight: torch.Tensor,
) -> dict:
    model.eval()
    losses = []
    dice_scores = []
    pixel_scores = []
    with torch.no_grad():
        for images, masks in loader:
            images = images.to(device)
            masks = masks.to(device)
            logits = model(images)
            loss, _, dice = combined_loss(logits, masks, positive_weight)
            probabilities = torch.sigmoid(logits)
            losses.append(float(loss.detach().cpu().item()))
            dice_scores.append(dice)
            pixel_scores.append(dice_score(probabilities, masks))
    return {
        "loss": float(np.mean(losses)),
        "soft_dice": float(np.mean(dice_scores)),
        "pixel_dice": float(np.mean(pixel_scores)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset",
        type=Path,
        action="append",
        required=True,
        help="Dataset root; repeat to combine source-grouped development datasets.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("models/manipulation_unet_research_v4.pth"),
    )
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--patch-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--positive-weight", type=float, default=8.0)
    parser.add_argument("--positive-crop-probability", type=float, default=0.75)
    parser.add_argument("--base-channels", type=int, default=16)
    parser.add_argument("--highpass-scales", type=str, default="3,7")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--device", choices=("directml", "cuda", "cpu"), default="directml")
    args = parser.parse_args()
    if args.positive_weight <= 0:
        parser.error("--positive-weight must be greater than zero")
    if args.base_channels <= 0:
        parser.error("--base-channels must be greater than zero")
    try:
        highpass_scales = tuple(
            int(value.strip())
            for value in args.highpass_scales.split(",")
            if value.strip()
        )
    except ValueError:
        parser.error("--highpass-scales must be comma-separated odd integers")
    if not highpass_scales or any(scale < 3 or scale % 2 == 0 for scale in highpass_scales):
        parser.error("--highpass-scales must contain odd integers of at least 3")
    if not 0 <= args.positive_crop_probability <= 1:
        parser.error("--positive-crop-probability must be between 0 and 1")
    if args.output.exists():
        parser.error(
            f"Output checkpoint already exists; choose a new path: {args.output}"
        )

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    dataset_roots = [root.resolve() for root in args.dataset]
    dataset_pairs = [
        (dataset_root, find_pairs(dataset_root))
        for dataset_root in dataset_roots
    ]
    pairs = [
        pair
        for _, root_pairs in dataset_pairs
        for pair in root_pairs
    ]
    dataset_manifests = [
        {
            "name": dataset_root.name,
            "pair_count": len(root_pairs),
            "pair_data_sha256": _dataset_manifest_digest(dataset_root, root_pairs),
            "source_provenance": _dataset_source_provenance(dataset_root),
        }
        for dataset_root, root_pairs in dataset_pairs
    ]
    train_pairs, validation_pairs, test_pairs = split_pairs(pairs, args.seed)
    if not train_pairs or not validation_pairs:
        raise RuntimeError("The folder split did not produce both training and validation data.")

    device, device_name = select_device(args.device)
    model = build_model(
        base_channels=args.base_channels,
        highpass_scales=highpass_scales,
    ).to(device)
    positive_weight = torch.tensor(
        [args.positive_weight],
        dtype=torch.float32,
        device=device,
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=args.learning_rate)

    train_loader = DataLoader(
        ManipulationDataset(
            train_pairs,
            args.patch_size,
            augment=True,
            positive_crop_probability=args.positive_crop_probability,
        ),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=0,
    )
    validation_loader = DataLoader(
        ManipulationDataset(validation_pairs, args.patch_size),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=0,
    )

    best_validation_loss = float("inf")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for epoch in range(1, args.epochs + 1):
        model.train()
        epoch_losses = []
        for images, masks in train_loader:
            images = images.to(device)
            masks = masks.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss, _, _ = combined_loss(model(images), masks, positive_weight)
            loss.backward()
            optimizer.step()
            epoch_losses.append(float(loss.detach().cpu().item()))

        validation = evaluate(model, validation_loader, device, positive_weight)
        print(
            f"Epoch {epoch}/{args.epochs} "
            f"train_loss={np.mean(epoch_losses):.4f} "
            f"val_loss={validation['loss']:.4f} "
            f"val_soft_dice={validation['soft_dice']:.4f} "
            f"val_pixel_dice={validation['pixel_dice']:.4f}"
        )
        if validation["loss"] < best_validation_loss:
            best_validation_loss = validation["loss"]
            torch.save(
                {
                    "model_name": "Project U-Net (research development)",
                    "quality_status": "experimental",
                    "base_channels": args.base_channels,
                    "highpass_scales": highpass_scales,
                    "image_size": args.patch_size,
                    "patch_size": args.patch_size,
                    "training_mode": "native-resolution-patches",
                    "threshold": 0.5,
                    "training_dataset": [root.name for root in dataset_roots],
                    "evaluation_summary": {
                        "split": (
                            "source-folder 80/10/10 across development datasets; "
                            "the final partition is unused and is not an independent test"
                        ),
                        "dataset_roots": [root.name for root in dataset_roots],
                        "dataset_manifests": dataset_manifests,
                        "training_pairs": len(train_pairs),
                        "validation_pairs": len(validation_pairs),
                        "test_pairs": len(test_pairs),
                        "training_source_groups": len(
                            {image.parent.name for image, _ in train_pairs}
                        ),
                        "validation_source_groups": len(
                            {image.parent.name for image, _ in validation_pairs}
                        ),
                        "training_clean_images": sum(mask is None for _, mask in train_pairs),
                        "validation_clean_images": sum(mask is None for _, mask in validation_pairs),
                        "test_clean_images": sum(mask is None for _, mask in test_pairs),
                        "validation_loss": round(validation["loss"], 6),
                        "validation_soft_dice": round(validation["soft_dice"], 6),
                        "validation_pixel_dice": round(validation["pixel_dice"], 6),
                        "validation_sampling": "deterministic center crop; patch-level only",
                        "positive_weight": args.positive_weight,
                        "positive_crop_probability": args.positive_crop_probability,
                        "learning_rate": args.learning_rate,
                        "batch_size": args.batch_size,
                        "epochs_requested": args.epochs,
                        "best_epoch": epoch,
                        "seed": args.seed,
                        "processing_device": device_name,
                        "independent_external_validation": False,
                    },
                    "deployment_note": (
                        "Research-only development checkpoint. Independent external "
                        "validation is unavailable; this output is not an authenticity verdict."
                    ),
                    "model_state_dict": model.state_dict(),
                },
                args.output,
            )

    print(f"Saved best validation checkpoint to {args.output}")


if __name__ == "__main__":
    main()
