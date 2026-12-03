import zipfile

import pytest

from evaluate_misd import DisjointSet, _index_archive, _source_ids


def test_source_ids_normalize_and_group_related_examples():
    ids = _source_ids(
        "Sp_D_ cha_00011_cha_00010_pla_0002_162"
    )

    assert ids == ["cha:11", "cha:10", "pla:2"]

    groups = DisjointSet()
    groups.union(ids[0], ids[1])
    groups.union(ids[1], ids[2])
    assert groups.find(ids[0]) == groups.find(ids[2])


def test_archive_index_links_exact_splice_stem_to_component_masks(tmp_path):
    archive_path = tmp_path / "misd.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("Dataset/Au/Au_ani_00001.jpg", b"authentic")
        archive.writestr("Dataset/Sp/Sp_D_ani_00001_ani_00002_1.jpg", b"spliced")
        archive.writestr(
            "Dataset/Ground Truth Masks/Sp_D_ani_00001_ani_00002_1/"
            "images/Sp_D_ani_00001_ani_00002_1.png",
            b"reference",
        )
        archive.writestr(
            "Dataset/Ground Truth Masks/Sp_D_ani_00001_ani_00002_1/"
            "masks/object_1.png",
            b"mask",
        )

    with zipfile.ZipFile(archive_path) as archive:
        index = _index_archive(archive)

    assert len(index["authentic"]) == 1
    assert len(index["spliced"]) == 1
    group = index["gt_image_groups"]["Sp_D_ani_00001_ani_00002_1"]
    assert index["masks_by_group"][group] == [
        group + "/masks/object_1.png"
    ]


def test_archive_index_rejects_parent_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../outside.png", b"unsafe")

    with zipfile.ZipFile(archive_path) as archive:
        with pytest.raises(ValueError, match="unsafe paths"):
            _index_archive(archive)


def test_archive_index_rejects_windows_path_separators(tmp_path):
    archive_path = tmp_path / "windows-unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(r"Dataset\Au\..\outside.jpg", b"unsafe")

    with zipfile.ZipFile(archive_path) as archive:
        with pytest.raises(ValueError, match="unsafe paths"):
            _index_archive(archive)
