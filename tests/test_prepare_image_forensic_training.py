import csv
from PIL import Image

from prepare_image_forensic_training import prepare_dataset


def test_prepare_dataset_splits_by_metadata_host(tmp_path):
    dataset = tmp_path / "dataset"
    (dataset / "authentic" / "images").mkdir(parents=True)
    (dataset / "copy_move" / "images").mkdir(parents=True)
    (dataset / "copy_move" / "masks").mkdir(parents=True)

    Image.new("RGB", (32, 24), "white").save(
        dataset / "authentic" / "images" / "auth.png"
    )
    Image.new("RGB", (32, 24), "blue").save(
        dataset / "copy_move" / "images" / "copy.png"
    )
    Image.new("L", (32, 24), 255).save(
        dataset / "copy_move" / "masks" / "copy-mask.png"
    )

    with (dataset / "metadata.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "host", "width", "height", "split", "id", "type", "image", "mask",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "host": "source/a", "width": 32, "height": 24, "split": "train",
            "id": "auth-1", "type": "authentic",
            "image": "authentic/images/auth.png", "mask": "",
        })
        writer.writerow({
            "host": "source/a", "width": 32, "height": 24, "split": "train",
            "id": "copy-1", "type": "copy_move",
            "image": "copy_move/images/copy.png",
            "mask": "copy_move/masks/copy-mask.png",
        })

    summary = prepare_dataset(
        dataset,
        tmp_path / "development",
        tmp_path / "test",
    )

    assert summary["authentic"]["train"] == 1
    assert summary["copy_move"]["train"] == 1
    assert (tmp_path / "development").is_dir()
    assert (tmp_path / "test").is_dir()
    assert len(list((tmp_path / "development").glob("host_*"))) == 1
