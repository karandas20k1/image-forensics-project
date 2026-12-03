import hashlib
import zipfile

import numpy as np
import pytest
from PIL import Image

from prepare_misd_training import prepare_misd_training_data
from train_manipulation import find_pairs


def _png_bytes(image):
    from io import BytesIO

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_preparation_preserves_source_groups_and_excludes_unmatched_splices(tmp_path):
    archive_path = tmp_path / "misd.zip"
    pixels = np.full((16, 20, 3), 127, dtype=np.uint8)
    reference = Image.fromarray(pixels, mode="RGB")
    mask_a = Image.new("L", (20, 16), 0)
    mask_a.paste(255, (2, 2, 8, 8))
    mask_b = Image.new("L", (20, 16), 0)
    mask_b.paste(255, (12, 8, 18, 14))
    matched_stem = "Sp_D_ani_00001_cha_00001_1"

    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(
            "Dataset/Au/Au_ani_00001.jpg",
            _png_bytes(reference),
        )
        archive.writestr(
            "Dataset/Au/Au_ani_00002.jpg",
            _png_bytes(reference),
        )
        archive.writestr(
            f"Dataset/Sp/{matched_stem}.jpg",
            _png_bytes(reference),
        )
        archive.writestr(
            "Dataset/Sp/Sp_D_cha_00001_ani_00002_2.jpg",
            _png_bytes(reference),
        )
        group = f"Dataset/Ground Truth Masks/{matched_stem}"
        archive.writestr(f"{group}/images/{matched_stem}.png", _png_bytes(reference))
        archive.writestr(f"{group}/masks/object_1.png", _png_bytes(mask_a))
        archive.writestr(f"{group}/masks/object_2.png", _png_bytes(mask_b))

    archive_md5 = hashlib.md5(archive_path.read_bytes()).hexdigest()
    output_dir = tmp_path / "prepared"
    summary = prepare_misd_training_data(
        archive_path,
        output_dir,
        expected_md5=archive_md5,
    )

    pairs = find_pairs(output_dir)
    assert len(pairs) == 3
    assert sum(mask is None for _, mask in pairs) == 2
    assert sum(mask is not None for _, mask in pairs) == 1
    assert len({image.parent for image, _ in pairs}) == 1
    assert summary["authentic_images"] == 2
    assert summary["matched_spliced_images"] == 1
    assert len(summary["spliced_images_without_exact_mask_pair"]) == 1

    splice_image, splice_mask = next((image, mask) for image, mask in pairs if mask)
    assert splice_image.read_bytes() == _png_bytes(reference)
    with Image.open(splice_mask) as result:
        result_array = np.asarray(result)
    assert result_array[3, 3] == 255
    assert result_array[10, 14] == 255
    assert result_array[0, 0] == 0


def test_preparation_rejects_bad_checksum_without_creating_output(tmp_path):
    archive_path = tmp_path / "misd.zip"
    with zipfile.ZipFile(archive_path, "w"):
        pass
    output_dir = tmp_path / "prepared"

    with pytest.raises(ValueError, match="published MISD checksum"):
        prepare_misd_training_data(
            archive_path,
            output_dir,
            expected_md5="not-the-archive-hash",
        )

    assert not output_dir.exists()


def test_preparation_refuses_to_overwrite_an_existing_directory(tmp_path):
    archive_path = tmp_path / "misd.zip"
    with zipfile.ZipFile(archive_path, "w"):
        pass
    output_dir = tmp_path / "prepared"
    output_dir.mkdir()

    with pytest.raises(FileExistsError, match="already exists"):
        prepare_misd_training_data(archive_path, output_dir)
